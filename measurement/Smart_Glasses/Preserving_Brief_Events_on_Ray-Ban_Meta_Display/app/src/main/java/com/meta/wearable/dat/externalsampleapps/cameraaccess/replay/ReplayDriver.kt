// ReplayDriver - delivers recorded frames at their recorded times
//
// Frame i is scheduled at start + offset_i / speed on a monotonic clock and handed to [sink] on the
// calling thread. The driver never waits for downstream work: the sink must return quickly (the
// pipeline's hand-off does). If the sink is slow, later frames are delivered late and the lateness is
// measured, not hidden. Pure JVM so the timing logic is testable with a fake clock.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.util.concurrent.atomic.AtomicBoolean

data class ReplayStats(
    val frames: Int,
    val spanNs: Long, // scheduled time of the last frame minus the first
    val maxLatenessNs: Long,
    val meanLatenessNs: Double,
    val lateOver10msFrames: Int,
    val cancelled: Boolean,
)

class ReplayDriver(
    private val clockNs: () -> Long = System::nanoTime,
    private val sleepNs: (Long) -> Unit = { ns -> if (ns > 0) Thread.sleep(ns / 1_000_000, (ns % 1_000_000).toInt()) },
) {
  private val cancelled = AtomicBoolean(false)

  fun cancel() = cancelled.set(true)

  /** [speed] 1.0 reproduces the recorded timing. */
  fun run(frames: Sequence<ClipFrame>, speed: Double = 1.0, sink: (ClipFrame) -> Unit): ReplayStats =
      runTimed(frames, { it.arrivalOffsetNs }, speed) { f, _ -> sink(f) }

  /**
   * Generic form: item i is delivered at start + offsetNs(i) / speed. [sink] also receives the measured
   * lateness (actual minus scheduled delivery time, ns, never negative) for that item.
   */
  fun <T> runTimed(frames: Sequence<T>, offsetNs: (T) -> Long, speed: Double = 1.0, sink: (T, Long) -> Unit): ReplayStats {
    require(speed > 0.0) { "speed must be > 0" }
    val start = clockNs()
    var n = 0
    var maxLate = 0L
    var sumLate = 0.0
    var late10 = 0
    var lastScheduled = 0L
    for (f in frames) {
      if (cancelled.get()) return ReplayStats(n, lastScheduled, maxLate, if (n > 0) sumLate / n else 0.0, late10, true)
      val off = (offsetNs(f) / speed).toLong()
      val scheduled = start + off
      val wait = scheduled - clockNs()
      if (wait > 0) sleepNs(wait)
      val lateness = (clockNs() - scheduled).coerceAtLeast(0)
      sink(f, lateness)
      n++
      sumLate += lateness
      if (lateness > maxLate) maxLate = lateness
      if (lateness > 10_000_000L) late10++
      lastScheduled = off
    }
    return ReplayStats(n, lastScheduled, maxLate, if (n > 0) sumLate / n else 0.0, late10, false)
  }
}
