// KeepLatestScheduler - P0 "keep only latest" frame scheduling
//
// Invariant: at most ONE in-flight frame and ONE pending frame exist at any time. When the single
// worker is busy, a newly offered frame replaces the pending frame (reason "latest_replaced"); the
// in-flight frame is never cancelled or replaced. There is no queue, list or channel: the only
// storage is one pending slot. Everything that is not the pending-slot rule lives in PolicyScheduler.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

class KeepLatestScheduler<F : Any>(
    dispatch: (SchedulerJob<F>) -> Unit,
    discard: (F) -> Unit = {},
    clockNs: () -> Long = System::nanoTime,
    log: (String) -> Unit = {},
    observer: SchedulerObserver<F>? = null,
    minStartIntervalNs: Long = 0,
    timer: StartTimer? = null,
) : PolicyScheduler<F>("P0", dispatch, discard, clockNs, log, observer, minStartIntervalNs, timer) {

  private var slot: Pending<F>? = null

  override fun admitLocked(p: Pending<F>): Admission<F> {
    val old = slot
    slot = p
    return if (old != null) Admission(SchedulerDecision.REPLACED_PENDING, old)
    else Admission(SchedulerDecision.PENDING)
  }

  override fun takeNextLocked(): Pending<F>? = slot.also { slot = null }

  override fun clearLocked(): List<Pending<F>> = listOfNotNull(slot).also { slot = null }

  override fun pendingCountLocked(): Int = if (slot != null) 1 else 0
}
