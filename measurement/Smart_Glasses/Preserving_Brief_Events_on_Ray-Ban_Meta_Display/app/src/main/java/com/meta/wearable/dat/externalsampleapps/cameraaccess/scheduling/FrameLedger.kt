// FrameLedger - one machine-readable row per observed frame, written when the frame is final
//
// Consumes SchedulerEvents (admission, drops, dispatch) plus the worker's result and assembles ONE
// JSON object per frame when it reaches a terminal state:
//   processed   inference finished in the current session
//   stale       inference finished after its session ended (result discarded)
//   failed      conversion/inference failed
//   dropped     replaced (P0 latest_replaced), queue_full (P1), fallback_replaced (P2), cleared on stop,
//               or rejected
// P2 rows also carry the admission slot ("protected"/"fallback"/"direct"), the slot the frame was
// dispatched from, and the slot occupancy right after the arrival decision. Every row carries the
// scheduler's admission time (sched_ns). These members are additive; older analyzers ignore them.
// so every observed frame ends as processed, deliberately dropped, or failed. All times are
// monotonic nanoseconds from the scheduler clock; latencies are differences computed by the
// analyzer. Only live (non-final) frames are kept in memory, a handful at most. No pixel data.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import java.util.Locale

class FrameLedger<F>(
    private val policy: String,
    private val ptsOf: (F) -> Long,
    /** Optional extra JSON members (e.g. `"change_score":1.2`) captured at arrival, while the frame is valid. */
    private val extra: ((F) -> String?)? = null,
    private val sink: (session: Long, row: String) -> Unit,
) : SchedulerObserver<F> {

  private class Row(
      val session: Long,
      val frameId: Long,
      val ptsUs: Long,
      val arrivalNs: Long,
  ) {
    var admission = "dispatched"
    var depthAtArrival = 0
    var inFlightAtArrival = 0
    var dispatchNs = -1L
    var extra: String? = null
    var slot: String? = null
    var dispatchSlot: String? = null
    var slotsAfterArrival = -1
    var schedNs = -1L
  }

  private val live = LinkedHashMap<Pair<Long, Long>, Row>()

  // The scheduler emits events outside its lock, so a completion on the worker thread can report
  // DISPATCH_FROM_QUEUE for a frame whose ARRIVAL_PENDING the ingest thread has not emitted yet
  // (Week 6: 2 of 144 runs). Such an early dispatch is kept here (time, slot) and applied on arrival.
  private val earlyDispatch = LinkedHashMap<Pair<Long, Long>, Pair<Long, String?>>()

  @Synchronized
  override fun onEvent(e: SchedulerEvent<F>) {
    val key = Pair(e.session, e.frameId)
    when (e.kind) {
      SchedulerEvent.Kind.ARRIVAL_DISPATCHED -> {
        val r = newRow(e)
        r.admission = "dispatched"
        r.dispatchNs = e.timeNs
        put(key, r)
      }
      SchedulerEvent.Kind.ARRIVAL_PENDING -> {
        val r = newRow(e)
        r.admission = "pending"
        earlyDispatch.remove(key)?.let { (ns, slot) ->
          r.dispatchNs = ns
          r.dispatchSlot = slot
        }
        put(key, r)
      }
      SchedulerEvent.Kind.DISPATCH_FROM_QUEUE -> {
        val r = live[key]
        if (r != null) {
          r.dispatchNs = e.timeNs
          r.dispatchSlot = e.slot
        } else {
          earlyDispatch[key] = Pair(e.timeNs, e.slot)
          while (earlyDispatch.size > MAX_LIVE) earlyDispatch.remove(earlyDispatch.keys.first())
        }
      }
      SchedulerEvent.Kind.DROP_REPLACED -> {
        val r = live.remove(key) ?: newRow(e)
        emit(r, outcome = "dropped", reason = "latest_replaced", dropNs = e.timeNs, replacedBy = e.relatedFrameId, depthAfter = e.queueDepth)
      }
      SchedulerEvent.Kind.DROP_FALLBACK_REPLACED -> {
        val r = live.remove(key) ?: newRow(e)
        emit(r, outcome = "dropped", reason = "fallback_replaced", dropNs = e.timeNs, replacedBy = e.relatedFrameId, depthAfter = e.queueDepth)
      }
      SchedulerEvent.Kind.DROP_PROTECTED_REPLACED -> {
        val r = live.remove(key) ?: newRow(e)
        emit(r, outcome = "dropped", reason = "protected_replaced", dropNs = e.timeNs, replacedBy = e.relatedFrameId, depthAfter = e.queueDepth)
      }
      SchedulerEvent.Kind.DROP_QUEUE_FULL -> {
        val r = newRow(e)
        r.admission = "queue_full"
        emit(r, outcome = "dropped", reason = "queue_full", dropNs = e.timeNs, depthAfter = e.queueDepth)
      }
      SchedulerEvent.Kind.REJECTED -> {
        val r = newRow(e)
        r.admission = "rejected"
        emit(r, outcome = "dropped", reason = "not_running", dropNs = e.timeNs, depthAfter = e.queueDepth)
      }
      SchedulerEvent.Kind.CLEARED_ON_STOP -> {
        val r = live.remove(key) ?: newRow(e)
        emit(r, outcome = "dropped", reason = "session_stopped", dropNs = e.timeNs, depthAfter = 0)
      }
    }
  }

  /** The worker finished inference for the frame. [current] = its session was still active. */
  @Synchronized
  fun onResult(
      session: Long,
      frameId: Long,
      current: Boolean,
      inferenceStartNs: Long,
      inferenceEndNs: Long,
      resultNs: Long,
      convertMs: Double,
      inferenceMs: Double,
      detected: Boolean,
      confidence: Float?,
  ) {
    val r = live.remove(Pair(session, frameId)) ?: return
    emit(
        r, outcome = if (current) "processed" else "stale",
        inferenceStartNs = inferenceStartNs, inferenceEndNs = inferenceEndNs, resultNs = resultNs,
        convertMs = convertMs, inferenceMs = inferenceMs, detected = detected, confidence = confidence,
    )
  }

  @Synchronized
  fun onFailed(session: Long, frameId: Long, resultNs: Long) {
    val r = live.remove(Pair(session, frameId)) ?: return
    emit(r, outcome = "failed", resultNs = resultNs)
  }

  /** Frames still live when the ledger is closed (should be none after a clean drain). */
  @Synchronized
  fun finishAll(timeNs: Long) {
    val rest = live.values.toList()
    live.clear()
    for (r in rest) emit(r, outcome = "unfinalized", dropNs = timeNs)
  }

  @Synchronized fun liveCount(): Int = live.size

  private fun newRow(e: SchedulerEvent<F>): Row =
      Row(e.session, e.frameId, ptsOf(e.frame), e.arrivalNs).also {
        it.depthAtArrival = e.queueDepth
        it.inFlightAtArrival = e.inFlight
        it.extra = extra?.invoke(e.frame)
        it.slot = e.slot
        if (it.slot == "direct") it.dispatchSlot = "direct"
        it.slotsAfterArrival = e.slots
        it.schedNs = e.schedNs
      }

  private fun put(key: Pair<Long, Long>, r: Row) {
    live[key] = r
    // Safety bound: a frame that never reaches a terminal state must not accumulate.
    while (live.size > MAX_LIVE) {
      val oldest = live.entries.first()
      live.remove(oldest.key)
      emit(oldest.value, outcome = "unfinalized")
    }
  }

  private fun emit(
      r: Row,
      outcome: String,
      reason: String? = null,
      replacedBy: Long = 0,
      dropNs: Long = -1,
      depthAfter: Int = -1,
      inferenceStartNs: Long = -1,
      inferenceEndNs: Long = -1,
      resultNs: Long = -1,
      convertMs: Double = Double.NaN,
      inferenceMs: Double = Double.NaN,
      detected: Boolean? = null,
      confidence: Float? = null,
  ) {
    sink(r.session, row(r, outcome, reason, replacedBy, dropNs, depthAfter, inferenceStartNs, inferenceEndNs, resultNs, convertMs, inferenceMs, detected, confidence))
  }

  private fun row(
      r: Row, outcome: String, reason: String?, replacedBy: Long, dropNs: Long, depthAfter: Int,
      inferenceStartNs: Long, inferenceEndNs: Long, resultNs: Long, convertMs: Double, inferenceMs: Double,
      detected: Boolean?, confidence: Float?,
  ): String {
    fun num(v: Long) = if (v < 0) "null" else v.toString()
    fun dbl(v: Double) = if (v.isNaN()) "null" else String.format(Locale.ROOT, "%.3f", v)
    return buildString {
      append("{\"v\":1,\"policy\":\"").append(policy).append('"')
      append(",\"session\":").append(r.session)
      append(",\"frame_seq\":").append(r.frameId)
      append(",\"pts_us\":").append(r.ptsUs)
      append(",\"outcome\":\"").append(outcome).append('"')
      append(",\"admission\":\"").append(r.admission).append('"')
      append(",\"drop_reason\":").append(if (reason == null) "null" else "\"$reason\"")
      append(",\"replaced_by\":").append(if (replacedBy == 0L) "null" else replacedBy.toString())
      append(",\"arrival_ns\":").append(r.arrivalNs)
      append(",\"depth_at_arrival\":").append(r.depthAtArrival)
      append(",\"in_flight_at_arrival\":").append(r.inFlightAtArrival)
      append(",\"depth_after\":").append(if (depthAfter < 0) "null" else depthAfter.toString())
      append(",\"drop_ns\":").append(num(dropNs))
      append(",\"dispatch_ns\":").append(num(r.dispatchNs))
      append(",\"inference_start_ns\":").append(num(inferenceStartNs))
      append(",\"inference_end_ns\":").append(num(inferenceEndNs))
      append(",\"result_ns\":").append(num(resultNs))
      append(",\"convert_ms\":").append(dbl(convertMs))
      append(",\"inference_ms\":").append(dbl(inferenceMs))
      append(",\"detected\":").append(detected?.toString() ?: "null")
      append(",\"confidence\":").append(if (confidence == null) "null" else String.format(Locale.ROOT, "%.4f", confidence))
      append(",\"sched_ns\":").append(num(r.schedNs))
      if (r.slot != null || r.slotsAfterArrival >= 0) {
        append(",\"p2_slot\":").append(r.slot?.let { "\"$it\"" } ?: "null")
        append(",\"p2_dispatch_slot\":").append(r.dispatchSlot?.let { "\"$it\"" } ?: "null")
        if (r.slotsAfterArrival >= 0) {
          append(",\"p2_protected_occupied\":").append((r.slotsAfterArrival and 1) != 0)
          append(",\"p2_fallback_occupied\":").append((r.slotsAfterArrival and 2) != 0)
        }
      }
      r.extra?.let { append(',').append(it) }
      append('}')
    }
  }

  private companion object {
    const val MAX_LIVE = 64
  }
}
