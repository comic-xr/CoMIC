// FrameScheduler - common contract and shared machinery for the P0, P1 and P2 scheduling policies
//
// All policies share the same flow:
//   offer(frame) -> admit / drop / replace according to the policy -> dispatch when the single worker
//   is idle -> the worker calls complete(job) -> the next retained frame is dispatched.
//
// PolicyScheduler holds everything that is NOT policy specific (sessions, the one in-flight job,
// counters, dispatch/complete/stop, logging, resource release). A policy only decides how an arriving
// frame is admitted while the worker is busy, which retained frame goes next, and how to clear.
//
// Ownership: offer() transfers ownership of the frame to the scheduler. The scheduler either hands it
// to [dispatch] (the consumer must then call complete() exactly once) or releases it through
// [discard]. A dispatched frame is released through [discard] by complete(). [dispatch] and
// [discard] are invoked outside the scheduler's lock.
//
// Sessions: start() begins a new session; stop() ends it, releases retained frames and makes any
// still-running job stale. complete() reports whether the finished job belongs to the current,
// still-active session. A stale job still frees the worker.
//
// Optional common inference-start cap (proposal section 2/4, default OFF): when [minStartIntervalNs] > 0,
// two dispatches are never closer than that interval. A frame that could otherwise start is admitted
// to the policy's pending storage and a one-shot timer wakeup is armed for the next allowed start. The
// same cap applies to every policy. With the cap off (0) the code paths are identical to Week 3.
//
// Pure Kotlin (no Android or detector types) so the semantics are testable on the JVM.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

/** A frame handed to the worker. Times are monotonic nanoseconds from the scheduler's clock. */
class SchedulerJob<F>(
    val sessionId: Long,
    val frameId: Long,
    val frame: F,
    val arrivalNs: Long,
    val dispatchNs: Long,
)

enum class SchedulerDecision {
  /** Worker was idle: the frame was dispatched immediately. */
  DISPATCHED,
  /** Worker busy and the frame was retained for later. */
  PENDING,
  /** P0: worker busy and the pending slot was full; the new frame replaced the older one. */
  REPLACED_PENDING,
  /** P1: worker busy and the FIFO was full; the NEW frame was discarded. */
  QUEUE_FULL,
  /** P2: the frame went to the latest-fallback slot and replaced the frame that was there. */
  FALLBACK_REPLACED,
  /** P2 recency variant (Week 7, off by default): a high-change frame took the protected slot and replaced the older protected frame. */
  PROTECTED_REPLACED,
  /** No active session: the frame was released without being scheduled. */
  REJECTED_NOT_RUNNING,
}

data class SchedulerStats(
    val offered: Long,
    val dispatched: Long,
    val replaced: Long, // P0 latest_replaced
    val queueFull: Long, // P1 queue_full
    val rejected: Long, // offered while no session was active
    val clearedOnStop: Long,
    val completed: Long,
    val inFlight: Int,
    val pending: Int,
    val maxInFlightObserved: Int,
    val maxPendingObserved: Int,
    val fallbackReplaced: Long = 0, // P2 fallback_replaced
    val protectedAdmitted: Long = 0, // P2 frames admitted to the protected slot
    val timerWakeups: Long = 0, // start-cap timer expiries that ran the dispatcher
    val startsDeferredByCap: Long = 0, // dispatch opportunities postponed by the start cap
)

/**
 * Structured scheduler event for one frame, delivered outside the scheduler lock and BEFORE the frame
 * is released, so [frame] is still valid. Times are monotonic nanoseconds from the scheduler clock.
 */
class SchedulerEvent<F>(
    val kind: Kind,
    val session: Long,
    val frameId: Long,
    val frame: F,
    val arrivalNs: Long,
    val timeNs: Long,
    val queueDepth: Int, // pending frames after this event
    val inFlight: Int, // in-flight jobs when the event happened (before a dispatch it causes)
    val relatedFrameId: Long = 0, // DROP_REPLACED / DROP_FALLBACK_REPLACED: the frame that replaced this one
    /** P2 only: "protected" / "fallback" (admission or dispatch slot); "direct" = dispatched on arrival. */
    val slot: String? = null,
    /** Time spent inside the scheduler's admission step for this frame, ns (-1 = not measured). */
    val schedNs: Long = -1,
    /** P2 slot occupancy after this event: bit 0 protected, bit 1 fallback; -1 = not applicable. */
    val slots: Int = -1,
) {
  enum class Kind {
    /** Arrived while idle and was dispatched at once. */
    ARRIVAL_DISPATCHED,
    /** Arrived while busy and was retained. */
    ARRIVAL_PENDING,
    /** P0: this retained frame was replaced by [relatedFrameId]. */
    DROP_REPLACED,
    /** P1: this NEW frame was dropped because the FIFO was full. */
    DROP_QUEUE_FULL,
    /** P2: this retained fallback frame was replaced by [relatedFrameId]. */
    DROP_FALLBACK_REPLACED,
    /** P2 recency variant: this retained protected frame was replaced by [relatedFrameId]. */
    DROP_PROTECTED_REPLACED,
    /** Arrived while no session was active. */
    REJECTED,
    /** A retained frame was handed to the worker after a completion. */
    DISPATCH_FROM_QUEUE,
    /** A retained frame was released by stop()/start(). */
    CLEARED_ON_STOP,
  }
}

fun interface SchedulerObserver<F> {
  fun onEvent(event: SchedulerEvent<F>)
}

/** One-shot timer for the optional start cap: run [action] once after [delayNs] (any thread). */
fun interface StartTimer {
  fun schedule(delayNs: Long, action: () -> Unit)
}

interface FrameScheduler<F : Any> {
  /** "P0", "P1" or "P2". */
  val policy: String

  /** Starts a new session and returns its id (the session generation). */
  fun start(): Long

  fun stop()

  fun offer(frame: F): SchedulerDecision

  /** Worker finished [job]; returns true if it belongs to the current active session. */
  fun complete(job: SchedulerJob<F>): Boolean

  fun stats(): SchedulerStats
}

abstract class PolicyScheduler<F : Any>(
    final override val policy: String,
    private val dispatch: (SchedulerJob<F>) -> Unit,
    private val discard: (F) -> Unit,
    private val clockNs: () -> Long,
    private val log: (String) -> Unit,
    private val observer: SchedulerObserver<F>? = null,
    /** Common inference-start cap: minimum ns between two dispatches; 0 = no cap (default). */
    private val minStartIntervalNs: Long = 0,
    /** One-shot timer used only when [minStartIntervalNs] > 0. */
    private val timer: StartTimer? = null,
) : FrameScheduler<F> {

  init {
    require(minStartIntervalNs >= 0) { "minStartIntervalNs must be >= 0" }
    require(minStartIntervalNs == 0L || timer != null) { "a start cap needs a timer for its wakeup" }
  }

  /** A retained frame. */
  protected class Pending<F>(val frameId: Long, val frame: F, val arrivalNs: Long)

  /**
   * Outcome of admitting a frame while the worker is busy; [discarded] is released by the base.
   * [slot] names the P2 slot the frame entered (null for P0/P1).
   */
  protected class Admission<F>(
      val decision: SchedulerDecision,
      val discarded: Pending<F>? = null,
      val slot: String? = null,
  )

  /** Slot the frame returned by the last [takeNextLocked] came from (P2 only). */
  protected open fun lastTakenSlotLocked(): String? = null

  /** Slot label for a frame dispatched on arrival without entering a slot (P2 only). */
  protected open fun directSlotLocked(frame: F): String? = null

  /** Policy-specific counters merged into [stats] (P2 only). */
  protected open fun extraStatsLocked(s: SchedulerStats): SchedulerStats = s

  /** Called at session start/stop, with the lock held, to reset policy state other than pending frames. */
  protected open fun resetPolicyStateLocked() {}

  /** Called at session start, with the lock held, to zero policy-specific counters. */
  protected open fun resetCountersLocked() {}

  /** P2 slot occupancy bitmask (bit 0 protected, bit 1 fallback); -1 for policies without named slots. */
  protected open fun slotsLocked(): Int = -1

  // ---- policy hooks, always called with the scheduler lock held ----
  protected abstract fun admitLocked(p: Pending<F>): Admission<F>

  protected abstract fun takeNextLocked(): Pending<F>?

  protected abstract fun clearLocked(): List<Pending<F>>

  protected abstract fun pendingCountLocked(): Int

  private val tag = policy.lowercase()
  private val lock = Any()

  // All fields below are guarded by [lock].
  private var sessionId = 0L
  private var accepting = false
  private var nextFrameId = 1L
  // Counted at each transition (not derived from the booleans above) so max* can expose an
  // accounting violation.
  private var inFlightCount = 0
  private var offered = 0L
  private var dispatched = 0L
  private var replaced = 0L
  private var queueFull = 0L
  private var rejected = 0L
  private var clearedOnStop = 0L
  private var completed = 0L
  private var maxInFlight = 0
  private var maxPending = 0
  // Start cap state (guarded by [lock]); untouched when minStartIntervalNs == 0.
  private var hasStarted = false
  private var lastStartNs = 0L
  private var timerArmed = false
  private var timerWakeups = 0L
  private var deferredByCap = 0L

  override fun start(): Long {
    if (synchronized(lock) { accepting }) stop()
    val id: Long
    synchronized(lock) {
      sessionId++
      id = sessionId
      accepting = true
      nextFrameId = 1L
      offered = 0; dispatched = 0; replaced = 0; queueFull = 0; rejected = 0
      clearedOnStop = 0; completed = 0
      maxInFlight = inFlightCount
      maxPending = pendingCountLocked()
      timerWakeups = 0; deferredByCap = 0
      resetPolicyStateLocked()
      resetCountersLocked()
    }
    log("$tag event=session_start session=$id policy=$policy")
    return id
  }

  override fun stop() {
    val cleared: List<Pending<F>>
    val endedSession: Long
    synchronized(lock) {
      endedSession = sessionId
      accepting = false
      sessionId++ // invalidate the in-flight job's session
      cleared = clearLocked()
      clearedOnStop += cleared.size
      resetPolicyStateLocked()
    }
    for (c in cleared) {
      log("$tag event=pending_cleared reason=session_stopped session=$endedSession frame=${c.frameId}")
      observer?.onEvent(
          SchedulerEvent(SchedulerEvent.Kind.CLEARED_ON_STOP, endedSession, c.frameId, c.frame, c.arrivalNs, clockNs(), 0, 0)
      )
      discard(c.frame)
    }
    log("$tag event=session_stop session=$endedSession policy=$policy")
  }

  override fun offer(frame: F): SchedulerDecision {
    val arrivalNs = clockNs()
    var decision = SchedulerDecision.REJECTED_NOT_RUNNING
    var toDispatch: SchedulerJob<F>? = null
    var toDiscard: Pending<F>? = null
    var slot: String? = null
    var session = 0L
    var frameId = 0L
    var depth = 0
    var inFlightAtArrival = 0
    var armDelayNs = -1L
    var schedNs = -1L
    var queued: SchedulerJob<F>? = null
    var queuedSlot: String? = null
    var slots = -1
    synchronized(lock) {
      session = sessionId
      inFlightAtArrival = inFlightCount
      if (!accepting) {
        rejected++
      } else {
        offered++
        frameId = nextFrameId++
        // Pending frames only exist while idle when a start cap is waiting for its timer; a new
        // arrival must then go through admission instead of jumping ahead of them.
        if (inFlightCount == 0 && pendingCountLocked() == 0 && capReadyLocked(arrivalNs)) {
          inFlightCount++
          dispatched++
          slot = directSlotLocked(frame)
          val dNs = clockNs()
          markStartLocked(dNs)
          toDispatch = SchedulerJob(sessionId, frameId, frame, arrivalNs, dNs)
          decision = SchedulerDecision.DISPATCHED
        } else {
          val admission = admitLocked(Pending(frameId, frame, arrivalNs))
          decision = admission.decision
          toDiscard = admission.discarded
          slot = admission.slot
          when (decision) {
            SchedulerDecision.REPLACED_PENDING -> replaced++
            SchedulerDecision.QUEUE_FULL -> queueFull++
            else -> {}
          }
          if (inFlightCount == 0) {
            // Only reachable with a start cap: idle, frames waiting for the next allowed start.
            if (capReadyLocked(arrivalNs)) {
              val p = takeNextLocked()
              if (p != null) {
                queuedSlot = lastTakenSlotLocked()
                queued = startLocked(p)
              }
            } else {
              armDelayNs = deferLocked(arrivalNs)
            }
          }
        }
        depth = pendingCountLocked()
        slots = slotsLocked()
        trackBounds()
        schedNs = clockNs() - arrivalNs
      }
    }

    val obs = observer
    if (obs != null) {
      fun ev(kind: SchedulerEvent.Kind, id: Long, f: F, arr: Long, related: Long = 0, sl: String? = slot) =
          obs.onEvent(SchedulerEvent(kind, session, id, f, arr, arrivalNs, depth, inFlightAtArrival, related, sl, schedNs, slots))
      when (decision) {
        SchedulerDecision.REJECTED_NOT_RUNNING ->
            obs.onEvent(SchedulerEvent(SchedulerEvent.Kind.REJECTED, session, 0, frame, arrivalNs, arrivalNs, depth, inFlightAtArrival))
        SchedulerDecision.DISPATCHED -> ev(SchedulerEvent.Kind.ARRIVAL_DISPATCHED, frameId, frame, arrivalNs)
        SchedulerDecision.PENDING -> ev(SchedulerEvent.Kind.ARRIVAL_PENDING, frameId, frame, arrivalNs)
        SchedulerDecision.REPLACED_PENDING -> {
          ev(SchedulerEvent.Kind.ARRIVAL_PENDING, frameId, frame, arrivalNs)
          val old = toDiscard!!
          ev(SchedulerEvent.Kind.DROP_REPLACED, old.frameId, old.frame, old.arrivalNs, related = frameId)
        }
        SchedulerDecision.FALLBACK_REPLACED -> {
          ev(SchedulerEvent.Kind.ARRIVAL_PENDING, frameId, frame, arrivalNs)
          val old = toDiscard!!
          ev(SchedulerEvent.Kind.DROP_FALLBACK_REPLACED, old.frameId, old.frame, old.arrivalNs, related = frameId, sl = "fallback")
        }
        SchedulerDecision.PROTECTED_REPLACED -> {
          ev(SchedulerEvent.Kind.ARRIVAL_PENDING, frameId, frame, arrivalNs)
          val old = toDiscard!!
          ev(SchedulerEvent.Kind.DROP_PROTECTED_REPLACED, old.frameId, old.frame, old.arrivalNs, related = frameId, sl = "protected")
        }
        SchedulerDecision.QUEUE_FULL -> ev(SchedulerEvent.Kind.DROP_QUEUE_FULL, frameId, frame, arrivalNs)
      }
    }

    when (decision) {
      SchedulerDecision.REJECTED_NOT_RUNNING -> {
        log("$tag event=rejected reason=not_running")
        discard(frame)
      }
      SchedulerDecision.DISPATCHED ->
          log("$tag event=admit decision=dispatched session=$session frame=$frameId arrival_ns=$arrivalNs")
      SchedulerDecision.PENDING ->
          log("$tag event=admit decision=pending session=$session frame=$frameId queue_depth=$depth arrival_ns=$arrivalNs" +
              (slot?.let { " slot=$it" } ?: ""))
      SchedulerDecision.REPLACED_PENDING -> {
        val old = toDiscard!!
        log(
            "$tag event=latest_replaced session=$session frame=${old.frameId} " +
                "replaced_by=$frameId queue_depth=$depth arrival_ns=$arrivalNs"
        )
        discard(old.frame)
      }
      SchedulerDecision.FALLBACK_REPLACED -> {
        val old = toDiscard!!
        log(
            "$tag event=fallback_replaced session=$session frame=${old.frameId} " +
                "replaced_by=$frameId queue_depth=$depth arrival_ns=$arrivalNs"
        )
        discard(old.frame)
      }
      SchedulerDecision.PROTECTED_REPLACED -> {
        val old = toDiscard!!
        log(
            "$tag event=protected_replaced session=$session frame=${old.frameId} " +
                "replaced_by=$frameId queue_depth=$depth arrival_ns=$arrivalNs"
        )
        discard(old.frame)
      }
      SchedulerDecision.QUEUE_FULL -> {
        log("$tag event=queue_full session=$session frame=$frameId queue_depth=$depth arrival_ns=$arrivalNs")
        toDiscard?.let { discard(it.frame) }
      }
    }
    queued?.let { emitQueuedDispatch(it, queuedSlot) }
    if (armDelayNs >= 0) armTimer(armDelayNs, session)
    toDispatch?.let { runDispatch(it, slot) }
    queued?.let { runDispatch(it, queuedSlot) }
    return decision
  }

  override fun complete(job: SchedulerJob<F>): Boolean {
    val current: Boolean
    var next: SchedulerJob<F>? = null
    var nextSlot: String? = null
    var armDelayNs = -1L
    var session = 0L
    synchronized(lock) {
      inFlightCount--
      current = accepting && job.sessionId == sessionId
      if (current) completed++
      session = sessionId
      if (accepting) {
        val now = clockNs()
        if (capReadyLocked(now)) {
          val p = takeNextLocked()
          if (p != null) {
            nextSlot = lastTakenSlotLocked()
            next = startLocked(p)
          }
        } else if (pendingCountLocked() > 0) {
          armDelayNs = deferLocked(now)
        }
      }
      trackBounds()
    }
    next?.let { emitQueuedDispatch(it, nextSlot) }
    discard(job.frame)
    if (armDelayNs >= 0) armTimer(armDelayNs, session)
    next?.let { runDispatch(it, nextSlot) }
    return current
  }

  /** Start-cap timer expiry: dispatch the next retained frame if the worker is idle. */
  private fun onTimer(armedInSession: Long) {
    var next: SchedulerJob<F>? = null
    var nextSlot: String? = null
    var armDelayNs = -1L
    synchronized(lock) {
      timerArmed = false
      // A wakeup armed in an ended session is harmless: it only runs the dispatcher for the current one,
      // which also releases the armed flag that session might otherwise wait on.
      if (!accepting) return
      timerWakeups++
      if (inFlightCount != 0) return // a completion will run the dispatcher
      val now = clockNs()
      if (!capReadyLocked(now)) {
        armDelayNs = deferLocked(now) // woke early: re-arm for the remainder
      } else {
        val p = takeNextLocked()
        if (p != null) {
          nextSlot = lastTakenSlotLocked()
          next = startLocked(p)
        }
      }
      trackBounds()
    }
    log("$tag event=timer_wakeup armed_session=$armedInSession dispatched=${next != null}")
    next?.let { emitQueuedDispatch(it, nextSlot) }
    if (armDelayNs >= 0) armTimer(armDelayNs, next?.sessionId ?: armedInSession)
    next?.let { runDispatch(it, nextSlot) }
  }

  // Guarded by [lock]: turns a retained frame into the in-flight job.
  private fun startLocked(p: Pending<F>): SchedulerJob<F> {
    inFlightCount++
    dispatched++
    val dNs = clockNs()
    markStartLocked(dNs)
    return SchedulerJob(sessionId, p.frameId, p.frame, p.arrivalNs, dNs)
  }

  private fun emitQueuedDispatch(job: SchedulerJob<F>, slot: String?) {
    observer?.onEvent(
        SchedulerEvent(
            SchedulerEvent.Kind.DISPATCH_FROM_QUEUE, job.sessionId, job.frameId, job.frame, job.arrivalNs,
            job.dispatchNs, pendingSnapshot(), 0, slot = slot, slots = slotsSnapshot(),
        )
    )
  }

  // ---- start cap (guarded by [lock]) ----
  private fun capReadyLocked(nowNs: Long): Boolean =
      minStartIntervalNs == 0L || !hasStarted || nowNs - lastStartNs >= minStartIntervalNs

  private fun markStartLocked(nowNs: Long) {
    hasStarted = true
    lastStartNs = nowNs
  }

  /** Records a postponed start and returns the timer delay to arm, or -1 if a timer is already armed. */
  private fun deferLocked(nowNs: Long): Long {
    deferredByCap++
    if (timerArmed) return -1
    timerArmed = true
    return (lastStartNs + minStartIntervalNs - nowNs).coerceAtLeast(0L)
  }

  private fun armTimer(delayNs: Long, session: Long) {
    val t = timer ?: return
    log("$tag event=timer_armed session=$session delay_ns=$delayNs")
    try {
      t.schedule(delayNs) { onTimer(session) }
    } catch (e: Throwable) {
      synchronized(lock) { timerArmed = false }
      log("$tag event=timer_arm_failed session=$session error=$e")
    }
  }

  override fun stats(): SchedulerStats =
      synchronized(lock) {
        extraStatsLocked(
            SchedulerStats(
                offered, dispatched, replaced, queueFull, rejected, clearedOnStop, completed,
                inFlight = inFlightCount,
                pending = pendingCountLocked(),
                maxInFlightObserved = maxInFlight,
                maxPendingObserved = maxPending,
                timerWakeups = timerWakeups,
                startsDeferredByCap = deferredByCap,
            )
        )
      }

  private fun pendingSnapshot(): Int = synchronized(lock) { pendingCountLocked() }

  private fun slotsSnapshot(): Int = synchronized(lock) { slotsLocked() }

  // Guarded by [lock].
  private fun trackBounds() {
    if (inFlightCount > maxInFlight) maxInFlight = inFlightCount
    val p = pendingCountLocked()
    if (p > maxPending) maxPending = p
  }

  private fun runDispatch(job: SchedulerJob<F>, slot: String? = null) {
    log("$tag event=dispatch session=${job.sessionId} frame=${job.frameId} dispatch_ns=${job.dispatchNs}" +
        (slot?.let { " slot=$it" } ?: ""))
    try {
      dispatch(job)
    } catch (t: Throwable) {
      // A failed hand-off must not leave the worker marked busy forever: treat the job as finished.
      log("$tag event=dispatch_failed session=${job.sessionId} frame=${job.frameId} error=$t")
      complete(job)
    }
  }
}
