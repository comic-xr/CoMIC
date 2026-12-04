// ChangeTriggeredScheduler - P2 "change-triggered protected slot" frame scheduling (Week 4)
//
// Per the project proposal (section 3): TWO pending slots in addition to the single in-flight frame.
//   protected candidate  - one high-change frame, kept until it is dispatched (never overwritten)
//   latest fallback      - the most recent frame that was not admitted to the protected slot
// Admission while the worker is busy:
//   change > threshold AND protected slot empty -> protected slot
//   anything else (incl. the first frame, an unscored frame, or a high-change frame while the
//   protected slot is occupied) -> fallback slot, replacing and releasing its previous frame
//   ("fallback_replaced")
// Dispatch when the worker is free: if only one slot is occupied it goes; if both are occupied the
// slots alternate, starting with protected. Alternation state = the slot of the previous dispatch out
// of a slot in this session (initially "fallback", so the first both-occupied choice is protected);
// a frame dispatched straight on arrival (idle worker, no slot) does not change it.
//
// The change score is supplied by [changeOf] as a normalized value in [0, 1]
// (mean |current_gray - previous_gray| / 255 over 96x72 thumbnails of consecutive DELIVERED frames,
// computed before admission by the caller). NaN or a negative value means "no score" (first frame,
// invalid image) and never qualifies for protection. The threshold is compared with a strict ">".
// No importance model, ranking, prediction-based expiry or extra queue. Everything that is not the
// two-slot rule lives in PolicyScheduler.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

class ChangeTriggeredScheduler<F : Any>(
    /** Normalized change threshold in [0, 1]; a frame qualifies when change > threshold. */
    val threshold: Double,
    private val changeOf: (F) -> Double,
    dispatch: (SchedulerJob<F>) -> Unit,
    discard: (F) -> Unit = {},
    clockNs: () -> Long = System::nanoTime,
    log: (String) -> Unit = {},
    observer: SchedulerObserver<F>? = null,
    minStartIntervalNs: Long = 0,
    timer: StartTimer? = null,
    /**
     * Week 7 recency variant (R016, default false = the Week 6 policy): a frame that qualifies always takes
     * the protected slot and releases an older protected frame instead of being sent to the fallback slot.
     */
    private val replaceProtected: Boolean = false,
) : PolicyScheduler<F>("P2", dispatch, discard, clockNs, log, observer, minStartIntervalNs, timer) {

  companion object {
    const val PENDING_CAPACITY = 2
    const val SLOT_PROTECTED = "protected"
    const val SLOT_FALLBACK = "fallback"
    const val SLOT_DIRECT = "direct"

    /** True when [change] is a valid score above [threshold] (strict). */
    fun qualifies(change: Double, threshold: Double): Boolean = !change.isNaN() && change >= 0.0 && change > threshold
  }

  init {
    require(!threshold.isNaN() && threshold >= 0.0 && threshold <= 1.0) { "threshold must be in [0, 1], got $threshold" }
  }

  private var protectedSlot: Pending<F>? = null
  private var fallbackSlot: Pending<F>? = null
  private var lastSlotDispatched = SLOT_FALLBACK // so the first both-occupied dispatch is protected
  private var lastTaken: String? = null
  private var protectedAdmitted = 0L
  private var fallbackReplaced = 0L

  override fun admitLocked(p: Pending<F>): Admission<F> {
    if (qualifies(changeOf(p.frame), threshold)) {
      val held = protectedSlot
      if (held == null) {
        protectedSlot = p
        protectedAdmitted++
        return Admission(SchedulerDecision.PENDING, slot = SLOT_PROTECTED)
      }
      if (replaceProtected) {
        protectedSlot = p
        protectedAdmitted++
        return Admission(SchedulerDecision.PROTECTED_REPLACED, held, SLOT_PROTECTED)
      }
    }
    val old = fallbackSlot
    fallbackSlot = p
    return if (old != null) {
      fallbackReplaced++
      Admission(SchedulerDecision.FALLBACK_REPLACED, old, SLOT_FALLBACK)
    } else {
      Admission(SchedulerDecision.PENDING, slot = SLOT_FALLBACK)
    }
  }

  override fun takeNextLocked(): Pending<F>? {
    val pr = protectedSlot
    val fb = fallbackSlot
    val takeProtected =
        when {
          pr == null && fb == null -> {
            lastTaken = null
            return null
          }
          pr != null && fb == null -> true
          pr == null -> false
          else -> lastSlotDispatched == SLOT_FALLBACK // both occupied: alternate
        }
    return if (takeProtected) {
      protectedSlot = null
      lastSlotDispatched = SLOT_PROTECTED
      lastTaken = SLOT_PROTECTED
      pr
    } else {
      fallbackSlot = null
      lastSlotDispatched = SLOT_FALLBACK
      lastTaken = SLOT_FALLBACK
      fb
    }
  }

  override fun lastTakenSlotLocked(): String? = lastTaken

  override fun directSlotLocked(frame: F): String = SLOT_DIRECT

  override fun clearLocked(): List<Pending<F>> =
      listOfNotNull(protectedSlot, fallbackSlot).also {
        protectedSlot = null
        fallbackSlot = null
      }

  override fun pendingCountLocked(): Int = (if (protectedSlot != null) 1 else 0) + (if (fallbackSlot != null) 1 else 0)

  override fun resetPolicyStateLocked() {
    lastSlotDispatched = SLOT_FALLBACK
    lastTaken = null
  }

  override fun resetCountersLocked() {
    protectedAdmitted = 0
    fallbackReplaced = 0
  }

  override fun slotsLocked(): Int = (if (protectedSlot != null) 1 else 0) or (if (fallbackSlot != null) 2 else 0)

  override fun extraStatsLocked(s: SchedulerStats): SchedulerStats =
      s.copy(fallbackReplaced = fallbackReplaced, protectedAdmitted = protectedAdmitted)

}
