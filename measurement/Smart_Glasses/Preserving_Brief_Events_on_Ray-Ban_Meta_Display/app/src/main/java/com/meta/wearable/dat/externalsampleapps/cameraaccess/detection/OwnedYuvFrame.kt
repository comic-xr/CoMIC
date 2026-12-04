// OwnedYuvFrame - decoder-independent copy of one decoded YUV_420_888 frame
//
// The planes are copied verbatim from the android.media.Image (padding included), together with the
// row/pixel strides and crop rectangle needed to interpret them. Interpretation (cropping,
// stride/chroma handling, color conversion) is deferred to YuvToBitmap, so the per-frame cost before
// the P0 scheduler is only a memcpy. Instances are pooled and reused to keep allocations bounded.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Rect
import android.media.Image
import java.util.concurrent.ArrayBlockingQueue

class OwnedYuvFrame {
  var width = 0
    private set
  var height = 0
    private set
  var cropRect = Rect()
    private set
  var presentationTimeUs = 0L
    private set

  /** Set by the detector decoder when gating is disabled (tests only); always false in the app. */
  @Volatile internal var suspect = false

  /** Change score of this frame vs the previous one (Week 4 observer); NaN when not computed. Set by the pipeline only. */
  @Volatile internal var changeScore = Double.NaN

  /** Normalized-score compute time for this frame (thumbnail + difference), ns; -1 when not computed. */
  @Volatile internal var featureNs = -1L

  /** Same computation measured as CPU time of the computing thread, ns (excludes preemption); -1 when not computed. */
  @Volatile internal var featureCpuNs = -1L

  /** Monotonic phone time of the SDK camera callback that delivered this frame's access unit; -1 if unknown. */
  @Volatile internal var callbackNs = -1L

  /** True while the frame sits in a [Pool]; guards against double release. */
  @Volatile internal var pooled = true

  /** Pixel budget that every plane (re)allocation of this frame is charged to; null = unaccounted (tests). */
  internal var budget: PixelBudget? = null

  /** Bytes currently allocated for this frame's three plane copies. */
  val allocatedBytes: Long
    get() = planes.sumOf { it.data.size.toLong() }

  /**
   * Charges the growth needed to hold planes of [sizes] bytes to the budget BEFORE allocating, so an
   * over-budget frame is refused without touching memory. Throws PixelBudget.Exceeded when refused.
   */
  private fun reserve(sizes: IntArray) {
    val b = budget ?: return
    var delta = 0L
    for (i in 0 until 3) if (planes[i].data.size < sizes[i]) delta += sizes[i] - planes[i].data.size
    if (delta > 0) b.change(delta, "frame planes")
  }

  // Plane 0 = Y, plane 1 = U (Cb), plane 2 = V (Cr), as exposed by Image.getPlanes().
  val planes = Array(3) { PlaneCopy() }

  class PlaneCopy {
    var data = ByteArray(0)
      internal set
    var length = 0
      internal set
    var rowStride = 0
      internal set
    var pixelStride = 0
      internal set
  }

  /** Copies [image] into this frame, reusing existing array capacity when large enough. */
  fun copyFrom(image: Image, presentationTimeUs: Long) {
    width = image.width
    height = image.height
    cropRect = Rect(image.cropRect)
    this.presentationTimeUs = presentationTimeUs
    val src = image.planes
    require(src.size == 3) { "expected 3 planes, got ${src.size}" }
    reserve(IntArray(3) { src[it].buffer.remaining() })
    for (i in 0 until 3) {
      val buf = src[i].buffer
      val dst = planes[i]
      val n = buf.remaining()
      if (dst.data.size < n) dst.data = ByteArray(n)
      // Absolute reads: do not disturb the Image's buffer position.
      buf.duplicate().get(dst.data, 0, n)
      dst.length = n
      dst.rowStride = src[i].rowStride
      dst.pixelStride = src[i].pixelStride
    }
  }

  /**
   * Evaluation path only: fills this frame from tightly packed planar 4:2:0 (I420) arrays by copying,
   * reusing existing capacity. Width and height must be even. Never used by the live decoder path.
   */
  internal fun copyFromPlanar(width: Int, height: Int, presentationTimeUs: Long, y: ByteArray, u: ByteArray, v: ByteArray) {
    require(width > 0 && height > 0 && width % 2 == 0 && height % 2 == 0) { "need even size, got ${width}x$height" }
    require(y.size == width * height && u.size == width * height / 4 && v.size == u.size) { "bad plane sizes" }
    this.width = width
    this.height = height
    cropRect = Rect(0, 0, width, height)
    this.presentationTimeUs = presentationTimeUs
    suspect = false
    val src = arrayOf(y, u, v)
    reserve(IntArray(3) { src[it].size })
    for (i in 0 until 3) {
      val dst = planes[i]
      if (dst.data.size < src[i].size) dst.data = ByteArray(src[i].size)
      System.arraycopy(src[i], 0, dst.data, 0, src[i].size)
      dst.length = src[i].size
      dst.rowStride = if (i == 0) width else width / 2
      dst.pixelStride = 1
    }
  }

  /** Fills this frame from raw planes (used by tests to build exact layouts). */
  internal fun setRaw(
      width: Int,
      height: Int,
      cropRect: Rect,
      presentationTimeUs: Long,
      y: ByteArray, yRowStride: Int, yPixelStride: Int,
      u: ByteArray, uRowStride: Int, uPixelStride: Int,
      v: ByteArray, vRowStride: Int, vPixelStride: Int,
  ) {
    this.width = width
    this.height = height
    this.cropRect = Rect(cropRect)
    this.presentationTimeUs = presentationTimeUs
    val data = arrayOf(y, u, v)
    val rows = intArrayOf(yRowStride, uRowStride, vRowStride)
    val pixels = intArrayOf(yPixelStride, uPixelStride, vPixelStride)
    for (i in 0 until 3) {
      planes[i].data = data[i]
      planes[i].length = data[i].size
      planes[i].rowStride = rows[i]
      planes[i].pixelStride = pixels[i]
    }
  }

  /**
   * Fixed-size pool. Never grows: when empty, acquire() returns null and the caller drops. With a
   * [budget], the pool's frames are registered as app-owned images (construction fails beyond the
   * image cap) and every plane allocation is charged to the budget's byte cap.
   */
  class Pool(val size: Int, val budget: PixelBudget? = null) {
    private val free = ArrayBlockingQueue<OwnedYuvFrame>(size)

    init {
      budget?.registerImages(size)
      repeat(size) { free.add(OwnedYuvFrame().also { f -> f.budget = budget }) }
    }

    fun acquire(): OwnedYuvFrame? =
        free.poll()?.also {
          it.pooled = false
          it.changeScore = Double.NaN
          it.featureNs = -1L
          it.featureCpuNs = -1L
          it.callbackNs = -1L
        }

    /** Returns [frame] to the pool. A second release of the same frame is ignored. */
    fun release(frame: OwnedYuvFrame) {
      synchronized(frame) {
        if (frame.pooled) return
        frame.pooled = true
      }
      free.offer(frame)
    }

    val available: Int
      get() = free.size

    /** Frames currently owned outside the pool (being filled, held back, pending or in flight). */
    val inUse: Int
      get() = size - free.size
  }
}
