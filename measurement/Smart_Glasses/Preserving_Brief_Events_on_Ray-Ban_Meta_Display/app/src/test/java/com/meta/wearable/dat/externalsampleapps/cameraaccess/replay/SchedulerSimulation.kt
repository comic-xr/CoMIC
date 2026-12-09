// SchedulerSimulation - discrete-event run of the REAL P0/P1/P2 scheduler classes on a fixed timeline
//
// SIMULATION, not a measurement: arrivals come from a recorded or synthetic timeline, service time
// per frame is an input (an assumption, not a device measurement), and one simulated worker runs one
// job at a time. It exercises the production scheduler code (same classes the app uses) with a fake
// clock, so every admit/drop/dispatch decision is a pure function of (policy, arrivals, service).
// Tie rule: a completion (or start-cap timer) at the same instant as an arrival is processed first.
// P2 takes a per-frame normalized change score from [changeOf] (an input, like the service time).

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerEvent
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerJob
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerStats
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.StartTimer
import java.util.PriorityQueue

class SimFrame(val index: Int)

class SimResult(
    val policy: SchedulingPolicy,
    /** One line per scheduler event, in occurrence order (the decision trace). */
    val trace: List<String>,
    val dispatchedOrder: List<Int>,
    val droppedIndices: List<Int>,
    /** Per processed frame: dispatch time minus arrival time (queue wait), ns. */
    val waitNs: List<Long>,
    val stats: SchedulerStats,
    val maxInFlight: Int,
    /** Per dispatched frame (same order as [dispatchedOrder]): P2 slot label, null for P0/P1. */
    val dispatchSlots: List<String?> = emptyList(),
    /** Dispatch times, ns (same order as [dispatchedOrder]). */
    val dispatchTimesNs: List<Long> = emptyList(),
)

object SchedulerSimulation {

  /**
   * [arrivalsNs] must be non-decreasing. [serviceNs] gives the simulated inference time for frame i.
   * The run continues after the last arrival until the worker and queue are drained.
   */
  fun run(policy: SchedulingPolicy, arrivalsNs: LongArray, serviceNs: (Int) -> Long): SimResult =
      runExt(policy, arrivalsNs, serviceNs = serviceNs)

  /** Like [run], with P2 change scores and the optional common start cap (simulated timer). */
  fun runExt(
      policy: SchedulingPolicy,
      arrivalsNs: LongArray,
      changeOf: (Int) -> Double = { Double.NaN },
      p2Threshold: Double = SchedulingPolicy.DEFAULT_P2_THRESHOLD,
      minStartIntervalNs: Long = 0,
      serviceNs: (Int) -> Long,
  ): SimResult {
    var now = 0L
    val slots = ArrayList<String?>()
    val dispatchTimes = ArrayList<Long>()
    val slotOfFrame = HashMap<Int, String?>()
    var seq = 0L
    val timers = PriorityQueue<Triple<Long, Long, () -> Unit>>(compareBy({ it.first }, { it.second }))
    val trace = ArrayList<String>()
    val dispatched = ArrayList<Int>()
    val dropped = ArrayList<Int>()
    val waits = ArrayList<Long>()
    val completions = PriorityQueue<Pair<Long, SchedulerJob<SimFrame>>>(compareBy({ it.first }, { it.second.frameId }))
    var inFlight = 0
    var maxInFlight = 0

    val observer =
        com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerObserver<SimFrame> { e ->
          trace.add("${e.timeNs} ${e.kind} f${e.frame.index} depth=${e.queueDepth} inflight=${e.inFlight}" +
              if (e.relatedFrameId != 0L) " by=${e.relatedFrameId}" else "")
          if (e.kind == SchedulerEvent.Kind.DROP_REPLACED || e.kind == SchedulerEvent.Kind.DROP_QUEUE_FULL ||
              e.kind == SchedulerEvent.Kind.DROP_FALLBACK_REPLACED ||
              e.kind == SchedulerEvent.Kind.DROP_PROTECTED_REPLACED) {
            dropped.add(e.frame.index)
          }
          if (e.kind == SchedulerEvent.Kind.ARRIVAL_DISPATCHED || e.kind == SchedulerEvent.Kind.DISPATCH_FROM_QUEUE) {
            slotOfFrame[e.frame.index] = e.slot
          }
        }
    val scheduler =
        policy.createScheduler<SimFrame>(
            dispatch = { job ->
              inFlight++
              if (inFlight > maxInFlight) maxInFlight = inFlight
              dispatched.add(job.frame.index)
              dispatchTimes.add(job.dispatchNs)
              waits.add(job.dispatchNs - job.arrivalNs)
              completions.add(Pair(now + serviceNs(job.frame.index), job))
            },
            discard = {},
            clockNs = { now },
            log = {},
            observer = observer,
            changeOf = { changeOf(it.index) },
            p2Threshold = p2Threshold,
            minStartIntervalNs = minStartIntervalNs,
            timer = StartTimer { delayNs, action -> timers.add(Triple(now + delayNs, seq++, action)) },
        )
    scheduler.start()

    fun finishNext() {
      val (t, job) = completions.poll()
      now = t
      inFlight--
      scheduler.complete(job)
    }

    fun nextInternal(): Long =
        minOf(completions.peek()?.first ?: Long.MAX_VALUE, timers.peek()?.first ?: Long.MAX_VALUE)

    fun runNextInternal() {
      val c = completions.peek()?.first ?: Long.MAX_VALUE
      val t = timers.peek()?.first ?: Long.MAX_VALUE
      if (c <= t) finishNext() else timers.poll().let { now = it.first; it.third() }
    }

    for ((i, a) in arrivalsNs.withIndex()) {
      while (nextInternal() <= a) runNextInternal()
      now = a
      scheduler.offer(SimFrame(i))
    }
    while (nextInternal() != Long.MAX_VALUE) runNextInternal()
    val stats = scheduler.stats()
    scheduler.stop()
    for (i in dispatched) slots.add(slotOfFrame[i])
    return SimResult(policy, trace, dispatched, dropped, waits, stats, maxInFlight, slots, dispatchTimes)
  }
}
