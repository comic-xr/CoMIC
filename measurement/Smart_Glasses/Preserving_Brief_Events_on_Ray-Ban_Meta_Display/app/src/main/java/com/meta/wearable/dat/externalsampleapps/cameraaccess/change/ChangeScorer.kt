// ChangeScorer - cheap frame-to-frame change score from 96 x 72 grayscale thumbnails (Week 4, P2 design)
//
// score = mean absolute difference between the thumbnail of this frame and the thumbnail of the previous frame
// passed to score(), in gray levels (0.0 = identical, 255.0 = black vs white). It is computed for EVERY frame given
// to it, so the caller decides which frames those are (the P2 plan is: every arriving frame, before scheduling).
// This class makes NO scheduling decision and applies NO threshold; thresholds come from development data later.
//
// Memory is fixed: two 6,912-byte thumbnails (swapped) and the thumbnail workspace; score() does not allocate.
// The first frame, the first frame after reset(), and the first frame after a plane-geometry change have no
// predecessor to compare with and return NO_PREVIOUS. (A resolution switch, as seen on the live glasses at about 8 s,
// is NOT treated as a reset here, because thumbnails are comparable across sizes; whether it creates a false
// spike is a question for development footage.) Pure Kotlin.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.change

class ChangeScorer {
  companion object {
    const val NO_PREVIOUS = -1.0

    /** App-owned pixel bytes held by a scorer: two 96x72 thumbnails (the workspace holds sums, not pixels). */
    const val PIXEL_BYTES = 2L * LumaThumbnail.SIZE

    /**
     * Proposal definition: change = mean(abs(current_gray - previous_gray)) / 255, in [0, 1].
     * Returns NaN for "no score" (NO_PREVIOUS, NaN, or any negative value).
     */
    fun normalize(grayLevels: Double): Double =
        if (grayLevels.isNaN() || grayLevels < 0.0) Double.NaN else (grayLevels / 255.0).coerceAtMost(1.0)
  }

  private var current = ByteArray(LumaThumbnail.SIZE)
  private var previous = ByteArray(LumaThumbnail.SIZE)
  private val ws = LumaThumbnail.Workspace()
  private var havePrevious = false

  /** Wall time spent in the most recent score() call, ns (thumbnail + difference), for cost tracking. */
  var lastComputeNs = 0L
    private set

  fun reset() {
    havePrevious = false
  }

  /** Scores one frame given as a luma plane region; see [LumaThumbnail.compute] for the parameters. */
  fun score(y: ByteArray, rowStride: Int, pixelStride: Int, left: Int, top: Int, width: Int, height: Int, clockNs: () -> Long = System::nanoTime): Double {
    val t0 = clockNs()
    LumaThumbnail.compute(y, rowStride, pixelStride, left, top, width, height, current, ws)
    var result = NO_PREVIOUS
    if (havePrevious) {
      var sum = 0
      for (i in 0 until LumaThumbnail.SIZE) {
        val d = (current[i].toInt() and 0xFF) - (previous[i].toInt() and 0xFF)
        sum += if (d < 0) -d else d
      }
      result = sum.toDouble() / LumaThumbnail.SIZE
    }
    val tmp = previous
    previous = current
    current = tmp
    havePrevious = true
    lastComputeNs = clockNs() - t0
    return result
  }

  /** Copy of the most recent thumbnail (tests and diagnostics only; allocates). */
  fun lastThumbnail(): ByteArray = previous.copyOf()
}
