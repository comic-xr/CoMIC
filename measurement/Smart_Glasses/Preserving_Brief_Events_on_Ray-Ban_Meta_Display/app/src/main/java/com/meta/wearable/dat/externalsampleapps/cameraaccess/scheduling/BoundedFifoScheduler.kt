// BoundedFifoScheduler - P1 short FIFO frame scheduling
//
// Per the project proposal: [capacity] pending slots (3 by default) in addition to the single
// in-flight frame. Frames are appended while there is space; when the FIFO is full the NEWLY
// ARRIVING frame is discarded and logged as "queue_full" (drop-new, fixed for the whole study); the
// OLDEST retained frame is dispatched next; the in-flight frame is never cancelled or replaced.
// Storage is one bounded array deque; there is no unbounded queue, task or coroutine per frame.
// Everything that is not the FIFO rule lives in PolicyScheduler.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import java.util.ArrayDeque

class BoundedFifoScheduler<F : Any>(
    val capacity: Int = DEFAULT_CAPACITY,
    dispatch: (SchedulerJob<F>) -> Unit,
    discard: (F) -> Unit = {},
    clockNs: () -> Long = System::nanoTime,
    log: (String) -> Unit = {},
    observer: SchedulerObserver<F>? = null,
    minStartIntervalNs: Long = 0,
    timer: StartTimer? = null,
) : PolicyScheduler<F>("P1", dispatch, discard, clockNs, log, observer, minStartIntervalNs, timer) {

  companion object {
    const val DEFAULT_CAPACITY = 3
  }

  init {
    require(capacity >= 1) { "capacity must be >= 1" }
  }

  private val fifo = ArrayDeque<Pending<F>>(capacity)

  override fun admitLocked(p: Pending<F>): Admission<F> =
      if (fifo.size >= capacity) {
        Admission(SchedulerDecision.QUEUE_FULL, p) // drop the NEW frame; retained frames untouched
      } else {
        fifo.addLast(p)
        Admission(SchedulerDecision.PENDING)
      }

  override fun takeNextLocked(): Pending<F>? = fifo.pollFirst() // oldest first

  override fun clearLocked(): List<Pending<F>> = fifo.toList().also { fifo.clear() }

  override fun pendingCountLocked(): Int = fifo.size
}
