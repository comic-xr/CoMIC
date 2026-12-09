// DecodedWorkload - deterministic, labelled, pre-decoded frame sequence for POLICY EVALUATION ONLY
//
// This is NOT natural video and NOT the production path. A workload is a fixed list of frames; each has
// a frame index, a logical arrival time on an exact 24 fps grid, a reference to a labelled source image
// and ground truth (bottle_present, event_id). Pixels are decoded once, before timing starts, and the
// very same arrays are offered to P0 and to P1, so both policies see identical pixels, frame order and
// scheduled arrival times. Detector output is never used as ground truth. Pure JVM.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.util.zip.CRC32

/** Tightly packed planar 4:2:0 pixels (I420) for one source image. Even width and height. */
class DecodedFrame(
    val index: Int,
    val ptsUs: Long,
    val width: Int,
    val height: Int,
    val y: ByteArray,
    val u: ByteArray,
    val v: ByteArray,
    val imageId: String,
) {
  /** CRC32 over Y, U, V: proves two runs were given identical pixels. */
  fun pixelCrc(): Long = CRC32().also { it.update(y); it.update(u); it.update(v) }.value
}

/** Ground truth and timing for one workload frame. */
data class WorkloadFrame(
    val index: Int,
    val ptsUs: Long,
    val arrivalOffsetNs: Long,
    val imageId: String,
    val bottlePresent: Boolean,
    /** 0 = no event; otherwise 1-based id of the ground-truth bottle event this frame belongs to. */
    val eventId: Int,
    /** "0.5s", "1.5s" or "none" (background). */
    val durationClass: String = "none",
)

/** One run of identical consecutive frames: a background stretch or one bottle event. */
data class WorkloadSegment(val imageId: String, val bottlePresent: Boolean, val frames: Int, val durationClass: String = "none")

object DecodedWorkload {
  const val FPS = 24

  /** Exact integer grid: frame i arrives at i * 1e9 / 24 ns (rounded down). */
  fun arrivalNs(index: Int): Long = index * 1_000_000_000L / FPS

  fun ptsUs(index: Int): Long = index * 1_000_000L / FPS

  fun framesFor(seconds: Double): Int = Math.round(seconds * FPS).toInt()

  fun build(segments: List<WorkloadSegment>): List<WorkloadFrame> {
    val out = ArrayList<WorkloadFrame>()
    var event = 0
    var i = 0
    for (seg in segments) {
      require(seg.frames > 0) { "empty segment" }
      // Each bottle segment is one ground-truth event.
      if (seg.bottlePresent) event++
      for (k in 0 until seg.frames) {
        out.add(WorkloadFrame(i, ptsUs(i), arrivalNs(i), seg.imageId, seg.bottlePresent, if (seg.bottlePresent) event else 0, seg.durationClass))
        i++
      }
    }
    return out
  }

  /** Ground-truth events: [firstIndex, lastIndex] per event id, in id order. */
  fun events(frames: List<WorkloadFrame>): List<Pair<Int, Int>> =
      frames.filter { it.eventId > 0 }.groupBy { it.eventId }.toSortedMap().map { (_, fs) -> Pair(fs.first().index, fs.last().index) }

  /** One JSON object per line; written next to the results so metrics never depend on the detector. */
  fun truthJsonl(frames: List<WorkloadFrame>): String =
      frames.joinToString("\n", postfix = "\n") {
        "{\"frame_index\":${it.index},\"pts_us\":${it.ptsUs},\"arrival_offset_ns\":${it.arrivalOffsetNs}," +
            "\"image_id\":\"${it.imageId}\",\"bottle_present\":${it.bottlePresent},\"event_id\":${it.eventId},\"duration_class\":\"${it.durationClass}\"}"
      }
}

class I420(val width: Int, val height: Int, val y: ByteArray, val u: ByteArray, val v: ByteArray)

/** RGB to I420 with BT.709 limited range, the inverse of the app's default YuvToBitmapConverter matrix. */
object RgbToI420 {
  /** [argb] is row-major ARGB_8888. Odd width/height lose their last column/row. */
  fun convert(argb: IntArray, srcW: Int, srcH: Int): I420 {
    val w = srcW and 1.inv()
    val h = srcH and 1.inv()
    require(w > 0 && h > 0) { "image too small" }
    val y = ByteArray(w * h)
    val u = ByteArray(w * h / 4)
    val v = ByteArray(w * h / 4)
    for (row in 0 until h) {
      for (col in 0 until w) {
        val p = argb[row * srcW + col]
        val r = (p shr 16) and 0xFF
        val g = (p shr 8) and 0xFF
        val b = p and 0xFF
        y[row * w + col] = clamp(16 + (0.2126 * 219 / 255 * r + 0.7152 * 219 / 255 * g + 0.0722 * 219 / 255 * b)).toByte()
      }
    }
    for (row in 0 until h / 2) {
      for (col in 0 until w / 2) {
        var r = 0
        var g = 0
        var b = 0
        for (dy in 0..1) for (dx in 0..1) {
          val p = argb[(row * 2 + dy) * srcW + col * 2 + dx]
          r += (p shr 16) and 0xFF
          g += (p shr 8) and 0xFF
          b += p and 0xFF
        }
        val rf = r / 4.0
        val gf = g / 4.0
        val bf = b / 4.0
        val yl = 0.2126 * rf + 0.7152 * gf + 0.0722 * bf
        u[row * (w / 2) + col] = clamp(128 + (bf - yl) / 1.8556 * 224 / 255).toByte()
        v[row * (w / 2) + col] = clamp(128 + (rf - yl) / 1.5748 * 224 / 255).toByte()
      }
    }
    return I420(w, h, y, u, v)
  }

  private fun clamp(d: Double): Int = Math.round(d).toInt().coerceIn(0, 255)
}
