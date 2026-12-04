// SchedulingPolicy - identifies the frame scheduling policy of a run and builds its scheduler
//
// P0 keep only latest (one pending slot, replace), P1 short FIFO (three pending slots, drop the new
// arrival) and P2 change-triggered protected slot (one protected + one latest-fallback slot). Only the
// admission/selection rule differs; the detector, worker, optional common start cap and everything
// downstream are shared. A pipeline instance uses one policy for its whole lifetime.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

enum class SchedulingPolicy(val id: String, val pendingCapacity: Int) {
  P0("P0", pendingCapacity = 1),
  P1("P1", pendingCapacity = BoundedFifoScheduler.DEFAULT_CAPACITY),
  P2("P2", pendingCapacity = ChangeTriggeredScheduler.PENDING_CAPACITY);

  /**
   * Owned frame buffers needed so the decoder never starves: 1 in-flight + [pendingCapacity] pending
   * + 1 held back by the detector decoder + 1 being filled. (Proposal cap: 8 images.)
   */
  val poolSize: Int
    get() = pendingCapacity + 3

  /** True when this policy needs a change score for every delivered frame before admission. */
  val needsChangeScore: Boolean
    get() = this == P2

  /**
   * [changeOf] and [p2Threshold] are used by P2 only (normalized change in [0, 1]; see
   * ChangeTriggeredScheduler). [minStartIntervalNs] / [timer] are the common start cap, identical for
   * every policy; 0 = no cap (default).
   */
  fun <F : Any> createScheduler(
      dispatch: (SchedulerJob<F>) -> Unit,
      discard: (F) -> Unit,
      clockNs: () -> Long = System::nanoTime,
      log: (String) -> Unit = {},
      observer: SchedulerObserver<F>? = null,
      changeOf: (F) -> Double = { Double.NaN },
      p2Threshold: Double = DEFAULT_P2_THRESHOLD,
      minStartIntervalNs: Long = 0,
      timer: StartTimer? = null,
      p2ReplaceProtected: Boolean = false,
  ): FrameScheduler<F> =
      when (this) {
        P0 -> KeepLatestScheduler(dispatch, discard, clockNs, log, observer, minStartIntervalNs, timer)
        P1 ->
            BoundedFifoScheduler(
                dispatch = dispatch, discard = discard, clockNs = clockNs, log = log, observer = observer,
                minStartIntervalNs = minStartIntervalNs, timer = timer,
            )
        P2 ->
            ChangeTriggeredScheduler(
                threshold = p2Threshold, changeOf = changeOf, dispatch = dispatch, discard = discard,
                clockNs = clockNs, log = log, observer = observer,
                minStartIntervalNs = minStartIntervalNs, timer = timer, replaceProtected = p2ReplaceProtected,
            )
      }

  companion object {
    /**
     * TEMPORARY functional-test threshold (normalized; 0.05 = 12.75 gray levels). NOT calibrated: it only
     * sits between the mock-stream median (0.018) and the COCO hard scene cuts (>= 0.178) seen in Week 4
     * step 3/4 checks. Week 5 replaces it with one value chosen from development footage
     * (70th/85th/95th percentile candidates) via the `p2_threshold` marker file.
     */
    const val DEFAULT_P2_THRESHOLD = 0.05

    /** Parses "P0"/"P1"/"P2" (case-insensitive); returns null for anything else. */
    fun parse(text: String?): SchedulingPolicy? = entries.firstOrNull { it.id.equals(text?.trim(), ignoreCase = true) }

    /** Parses a normalized threshold in [0, 1]; null when absent or invalid. */
    fun parseThreshold(text: String?): Double? =
        text?.trim()?.toDoubleOrNull()?.takeIf { !it.isNaN() && it >= 0.0 && it <= 1.0 }
  }
}
