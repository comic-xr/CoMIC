// YuvToBitmap - converts an OwnedYuvFrame (YUV_420_888 plane copies) to an ARGB_8888 Bitmap
//
// Honors cropRect, each plane's rowStride and pixelStride, and 4:2:0 chroma subsampling (one chroma
// sample per 2x2 luma pixels, indexed from the uncropped image so odd crop offsets stay aligned).
// Planes are never assumed tightly packed. Out-of-range reads throw rather than produce garbage.
//
// The Bitmap and pixel array are reused between calls when the size is unchanged, so the returned
// Bitmap is only valid until the next convert() on the same instance. Not thread-safe.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Bitmap

/** Integer YUV->RGB coefficients, scaled by 1024. */
class YuvColorMatrix(
    val yOffset: Int,
    val yScale: Int,
    val rV: Int,
    val gU: Int,
    val gV: Int,
    val bU: Int,
) {
  companion object {
    /** ITU-R BT.601, limited (16-235) range. */
    val BT601_LIMITED = YuvColorMatrix(16, 1192, 1634, -400, -833, 2066)

    /** ITU-R BT.709, limited (16-235) range. */
    val BT709_LIMITED = YuvColorMatrix(16, 1192, 1836, -218, -546, 2163)

    /** ITU-R BT.601, full (0-255) range. */
    val BT601_FULL = YuvColorMatrix(0, 1024, 1436, -352, -731, 1815)
  }
}

// Default is BT.709 limited range: on real decoder output of the mock stream it matched the
// platform's reference decode best (mean abs diff 0.51/255 vs 1.05 for BT.601 limited). The live
// Ray-Ban stream's color space has not been measured.
class YuvToBitmapConverter(
    private val matrix: YuvColorMatrix = YuvColorMatrix.BT709_LIMITED,
    /** App-owned pixel budget the conversion scratch (IntArray + Bitmap) is charged to; null = unaccounted. */
    private val budget: PixelBudget? = null,
) {

  private var bitmap: Bitmap? = null
  private var pixels = IntArray(0)
  /** Scratch bytes currently charged to [budget]: IntArray + Bitmap, 4 bytes per pixel each. */
  private var chargedBytes = 0L

  fun convert(frame: OwnedYuvFrame): Bitmap {
    val crop = frame.cropRect
    val w = crop.width()
    val h = crop.height()
    require(w > 0 && h > 0) { "empty crop ${crop.toShortString()}" }
    require(crop.left >= 0 && crop.top >= 0 && crop.right <= frame.width && crop.bottom <= frame.height) {
      "crop ${crop.toShortString()} outside ${frame.width}x${frame.height}"
    }
    if (pixels.size != w * h) {
      // Charge the new scratch size (IntArray + same-size ARGB Bitmap) before allocating; refused growth
      // throws, which the worker reports as a failed inference (the frame is still released).
      val newBytes = 8L * w * h
      budget?.change(newBytes - chargedBytes, "conversion scratch ${w}x$h")
      chargedBytes = newBytes
      pixels = IntArray(w * h)
      bitmap = null // re-created below at the new size
    }

    val yp = frame.planes[0]
    val up = frame.planes[1]
    val vp = frame.planes[2]
    // Bounds of the highest sample each plane will be asked for.
    checkPlane("Y", yp, crop.top + h - 1, yp.rowStride, crop.left + w - 1, yp.pixelStride)
    checkPlane("U", up, (crop.top + h - 1) shr 1, up.rowStride, (crop.left + w - 1) shr 1, up.pixelStride)
    checkPlane("V", vp, (crop.top + h - 1) shr 1, vp.rowStride, (crop.left + w - 1) shr 1, vp.pixelStride)

    val yData = yp.data
    val uData = up.data
    val vData = vp.data
    val yRowStride = yp.rowStride
    val yPixelStride = yp.pixelStride
    val uRowStride = up.rowStride
    val uPixelStride = up.pixelStride
    val vRowStride = vp.rowStride
    val vPixelStride = vp.pixelStride
    val yOffset = matrix.yOffset
    val yScale = matrix.yScale
    val rVc = matrix.rV
    val gUc = matrix.gU
    val gVc = matrix.gV
    val bUc = matrix.bU
    val out = pixels
    var o = 0
    for (y in 0 until h) {
      val cy = crop.top + y
      val yRow = cy * yRowStride
      val uRow = (cy shr 1) * uRowStride
      val vRow = (cy shr 1) * vRowStride
      var x = 0
      var cx = crop.left
      while (x < w) {
        // One chroma sample covers the luma pixels cx and cx+1 when cx is even; its color terms are
        // computed once and shared by both pixels.
        val ci = cx shr 1
        val u = (uData[uRow + ci * uPixelStride].toInt() and 0xFF) - 128
        val v = (vData[vRow + ci * vPixelStride].toInt() and 0xFF) - 128
        val rT = rVc * v
        val gT = gUc * u + gVc * v
        val bT = bUc * u

        var base = yScale * ((yData[yRow + cx * yPixelStride].toInt() and 0xFF) - yOffset)
        out[o++] = pack(base + rT, base + gT, base + bT)
        x++
        cx++
        if ((cx and 1) == 0 && x < w) {
          // cx is now even: it belongs to the next chroma sample, so stop sharing.
          continue
        }
        if (x < w) {
          base = yScale * ((yData[yRow + cx * yPixelStride].toInt() and 0xFF) - yOffset)
          out[o++] = pack(base + rT, base + gT, base + bT)
          x++
          cx++
        }
      }
    }

    var bmp = bitmap
    if (bmp == null || bmp.width != w || bmp.height != h) {
      bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
      bitmap = bmp
    }
    bmp!!.setPixels(pixels, 0, w, 0, 0, w, h)
    return bmp
  }

  private fun checkPlane(
      name: String,
      p: OwnedYuvFrame.PlaneCopy,
      maxRow: Int,
      rowStride: Int,
      maxCol: Int,
      pixelStride: Int,
  ) {
    require(rowStride > 0 && pixelStride > 0) { "$name plane has invalid strides" }
    val last = maxRow.toLong() * rowStride + maxCol.toLong() * pixelStride
    require(last < p.length) { "$name plane too short: need index $last, have ${p.length}" }
  }

  private fun pack(r: Int, g: Int, b: Int): Int =
      (0xFF shl 24) or (clamp(r shr 10) shl 16) or (clamp(g shr 10) shl 8) or clamp(b shr 10)

  private fun clamp(v: Int): Int = if (v < 0) 0 else if (v > 255) 255 else v
}
