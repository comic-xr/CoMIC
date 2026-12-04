// YuvToBitmapTest - deterministic checks of the YUV_420_888 -> ARGB_8888 conversion
//
// Layout tests build the SAME logical image in different physical layouts (tight, padded rows,
// interleaved chroma, cropped inside a larger buffer with garbage padding) and require identical
// output. They prove stride/crop handling, not color accuracy; color accuracy against a reference
// decoder is checked in YuvToBitmapFidelityMockTest.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Color
import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import java.util.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class YuvToBitmapTest {

  private fun tightFrame(w: Int, h: Int, y: Int, u: Int, v: Int): OwnedYuvFrame {
    val cw = (w + 1) / 2
    val ch = (h + 1) / 2
    return OwnedYuvFrame().apply {
      setRaw(
          w, h, Rect(0, 0, w, h), 0L,
          ByteArray(w * h) { y.toByte() }, w, 1,
          ByteArray(cw * ch) { u.toByte() }, cw, 1,
          ByteArray(cw * ch) { v.toByte() }, cw, 1,
      )
    }
  }

  @Test
  fun neutralGray_limitedRange() {
    val bmp = YuvToBitmapConverter().convert(tightFrame(4, 4, 128, 128, 128))
    val px = bmp.getPixel(1, 1)
    // (1192 * (128-16)) >> 10 = 130
    assertEquals(130, Color.red(px))
    assertEquals(130, Color.green(px))
    assertEquals(130, Color.blue(px))
    assertEquals(255, Color.alpha(px))
  }

  @Test
  fun blackAndWhite_limitedRange_clamp() {
    val black = YuvToBitmapConverter().convert(tightFrame(2, 2, 16, 128, 128)).getPixel(0, 0)
    assertEquals(0, Color.red(black))
    val white = YuvToBitmapConverter().convert(tightFrame(2, 2, 235, 128, 128)).getPixel(0, 0)
    assertTrue(Color.red(white) >= 254)
    // Over-range input clamps instead of wrapping.
    val over = YuvToBitmapConverter().convert(tightFrame(2, 2, 255, 128, 128)).getPixel(0, 0)
    assertEquals(255, Color.red(over))
  }

  @Test
  fun saturatedRed_BT601() {
    // BT.601 limited red is approximately (Y,U,V) = (81, 90, 240).
    val px =
        YuvToBitmapConverter(YuvColorMatrix.BT601_LIMITED)
            .convert(tightFrame(2, 2, 81, 90, 240))
            .getPixel(0, 0)
    assertTrue("r=${Color.red(px)}", Color.red(px) > 245)
    assertTrue("g=${Color.green(px)}", Color.green(px) < 10)
    assertTrue("b=${Color.blue(px)}", Color.blue(px) < 10)
  }

  /** Logical image with random content; returns planes in tight layout. */
  private class Logical(val w: Int, val h: Int, seed: Long) {
    val cw = (w + 1) / 2
    val ch = (h + 1) / 2
    val y = ByteArray(w * h)
    val u = ByteArray(cw * ch)
    val v = ByteArray(cw * ch)

    init {
      val r = Random(seed)
      r.nextBytes(y)
      r.nextBytes(u)
      r.nextBytes(v)
    }
  }

  @Test
  fun paddedStrides_interleavedChroma_andCrop_matchTightLayout() {
    for (seed in 1L..40L) {
      val rnd = Random(seed)
      // Full coded size, with an even-aligned crop of odd dimensions inside it.
      val fullW = 16 + rnd.nextInt(24)
      val fullH = 16 + rnd.nextInt(24)
      val logical = Logical(fullW, fullH, seed)
      val left = 2 * rnd.nextInt(3)
      val top = 2 * rnd.nextInt(3)
      val cw = 5 + rnd.nextInt(fullW - left - 5)
      val ch = 5 + rnd.nextInt(fullH - top - 5)
      val crop = Rect(left, top, left + cw, top + ch)

      // A) tight, uncropped-buffer layout with the crop rect set.
      val tight = OwnedYuvFrame().apply {
        setRaw(
            fullW, fullH, crop, 0L,
            logical.y, fullW, 1,
            logical.u, logical.cw, 1,
            logical.v, logical.cw, 1,
        )
      }

      // B) padded rows (garbage padding), interleaved chroma (pixelStride 2, NV12-like U/V sharing
      // one buffer offset by one byte) and a different row stride per plane.
      val yRow = fullW + 7
      val yBuf = ByteArray(yRow * fullH) { 0x5A }
      for (r in 0 until fullH) for (c in 0 until fullW) yBuf[r * yRow + c] = logical.y[r * fullW + c]
      val uvRow = 2 * logical.cw + 6
      val uvBuf = ByteArray(uvRow * logical.ch + 1) { 0x33 }
      for (r in 0 until logical.ch) for (c in 0 until logical.cw) {
        uvBuf[r * uvRow + 2 * c] = logical.u[r * logical.cw + c]
        uvBuf[r * uvRow + 2 * c + 1] = logical.v[r * logical.cw + c]
      }
      // U plane starts at byte 0, V plane at byte 1 of the same interleaved buffer.
      val uPlane = uvBuf
      val vPlane = uvBuf.copyOfRange(1, uvBuf.size)
      val padded = OwnedYuvFrame().apply {
        setRaw(
            fullW, fullH, crop, 0L,
            yBuf, yRow, 1,
            uPlane, uvRow, 2,
            vPlane, uvRow, 2,
        )
      }

      val conv = YuvToBitmapConverter()
      val a = conv.convert(tight)
      val ap = IntArray(cw * ch)
      a.getPixels(ap, 0, cw, 0, 0, cw, ch)
      val b = YuvToBitmapConverter().convert(padded)
      val bp = IntArray(cw * ch)
      b.getPixels(bp, 0, cw, 0, 0, cw, ch)
      assertEquals("size", cw, a.width)
      assertEquals("size", ch, a.height)
      for (i in ap.indices) {
        if (ap[i] != bp[i]) fail("seed $seed pixel $i differs: ${ap[i]} vs ${bp[i]} crop=$crop full=${fullW}x$fullH")
      }
    }
  }

  @Test
  fun cropTopLeftPixelUsesCorrectLuma() {
    // 8x8 luma ramp (value = x + 8*y) with neutral chroma; crop from (2,2).
    val w = 8
    val h = 8
    val y = ByteArray(w * h) { (16 + (it % w) + 8 * (it / w)).toByte() }
    val frame = OwnedYuvFrame().apply {
      setRaw(
          w, h, Rect(2, 2, 6, 6), 0L,
          y, w, 1,
          ByteArray(16) { 128.toByte() }, 4, 1,
          ByteArray(16) { 128.toByte() }, 4, 1,
      )
    }
    val bmp = YuvToBitmapConverter().convert(frame)
    assertEquals(4, bmp.width)
    assertEquals(4, bmp.height)
    // Output (0,0) corresponds to source (2,2): luma = 16 + 2 + 16 = 34 -> (1192*18)>>10 = 20.
    assertEquals(20, Color.red(bmp.getPixel(0, 0)))
    // Output (3,3) corresponds to source (5,5): luma = 16 + 5 + 40 = 61 -> (1192*45)>>10 = 52.
    assertEquals(52, Color.red(bmp.getPixel(3, 3)))
  }

  @Test
  fun truncatedPlane_throwsInsteadOfReadingGarbage() {
    val frame = OwnedYuvFrame().apply {
      setRaw(
          8, 8, Rect(0, 0, 8, 8), 0L,
          ByteArray(10), 8, 1, // far too short
          ByteArray(16), 4, 1,
          ByteArray(16), 4, 1,
      )
    }
    try {
      YuvToBitmapConverter().convert(frame)
      fail("expected IllegalArgumentException")
    } catch (e: IllegalArgumentException) {
      assertTrue(e.message!!.contains("too short"))
    }
  }

  /** Straightforward per-pixel conversion, used as the exactness oracle for the optimized loop. */
  private fun naive(frame: OwnedYuvFrame, m: YuvColorMatrix): IntArray {
    val crop = frame.cropRect
    val w = crop.width()
    val h = crop.height()
    val out = IntArray(w * h)
    val yp = frame.planes[0]
    val up = frame.planes[1]
    val vp = frame.planes[2]
    fun clamp(v: Int) = if (v < 0) 0 else if (v > 255) 255 else v
    for (y in 0 until h) for (x in 0 until w) {
      val cx = crop.left + x
      val cy = crop.top + y
      val yy = (yp.data[cy * yp.rowStride + cx * yp.pixelStride].toInt() and 0xFF) - m.yOffset
      val u = (up.data[(cy shr 1) * up.rowStride + (cx shr 1) * up.pixelStride].toInt() and 0xFF) - 128
      val v = (vp.data[(cy shr 1) * vp.rowStride + (cx shr 1) * vp.pixelStride].toInt() and 0xFF) - 128
      val base = m.yScale * yy
      val r = clamp((base + m.rV * v) shr 10)
      val g = clamp((base + m.gU * u + m.gV * v) shr 10)
      val b = clamp((base + m.bU * u) shr 10)
      out[y * w + x] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
    }
    return out
  }

  @Test
  fun optimizedConverterIsPixelExact_vsNaive_acrossRandomLayoutsAndCrops() {
    val matrices = listOf(YuvColorMatrix.BT709_LIMITED, YuvColorMatrix.BT601_LIMITED, YuvColorMatrix.BT601_FULL)
    for (seed in 1L..120L) {
      val rnd = Random(seed)
      val fullW = 8 + rnd.nextInt(40)
      val fullH = 8 + rnd.nextInt(40)
      val logical = Logical(fullW, fullH, seed)
      // Any crop, including odd left/top offsets and odd sizes.
      val left = rnd.nextInt(fullW - 3)
      val top = rnd.nextInt(fullH - 3)
      val cw = 1 + rnd.nextInt(fullW - left)
      val chh = 1 + rnd.nextInt(fullH - top)
      val interleaved = rnd.nextBoolean()
      val frame = OwnedYuvFrame()
      if (interleaved) {
        val uvRow = 2 * logical.cw + rnd.nextInt(5)
        val uv = ByteArray(uvRow * logical.ch + 1)
        for (r in 0 until logical.ch) for (c in 0 until logical.cw) {
          uv[r * uvRow + 2 * c] = logical.u[r * logical.cw + c]
          uv[r * uvRow + 2 * c + 1] = logical.v[r * logical.cw + c]
        }
        frame.setRaw(
            fullW, fullH, Rect(left, top, left + cw, top + chh), 0L,
            logical.y, fullW, 1, uv, uvRow, 2, uv.copyOfRange(1, uv.size), uvRow, 2,
        )
      } else {
        frame.setRaw(
            fullW, fullH, Rect(left, top, left + cw, top + chh), 0L,
            logical.y, fullW, 1, logical.u, logical.cw, 1, logical.v, logical.cw, 1,
        )
      }
      for (m in matrices) {
        val expected = naive(frame, m)
        val bmp = YuvToBitmapConverter(m).convert(frame)
        val actual = IntArray(cw * chh)
        bmp.getPixels(actual, 0, cw, 0, 0, cw, chh)
        for (i in expected.indices) {
          if (expected[i] != actual[i]) {
            fail("seed $seed matrix idx ${matrices.indexOf(m)} pixel $i: expected ${expected[i]} got ${actual[i]} crop=($left,$top,${cw}x$chh) full=${fullW}x$fullH interleaved=$interleaved")
          }
        }
      }
    }
  }

  // Timing report (not a pass/fail performance gate): 540x960 with padded strides, like the decoder.
  @Test
  fun conversionTimingReport_540x960() {
    val w = 540
    val h = 960
    val rnd = Random(7)
    val yBuf = ByteArray(640 * h).also { rnd.nextBytes(it) }
    val uBuf = ByteArray(320 * (h / 2)).also { rnd.nextBytes(it) }
    val vBuf = ByteArray(320 * (h / 2)).also { rnd.nextBytes(it) }
    val frame = OwnedYuvFrame().apply {
      setRaw(w, h, Rect(0, 0, w, h), 0L, yBuf, 640, 1, uBuf, 320, 1, vBuf, 320, 1)
    }
    val conv = YuvToBitmapConverter()
    repeat(5) { conv.convert(frame) } // warm up JIT
    val ms = DoubleArray(40) {
      val t0 = System.nanoTime()
      conv.convert(frame)
      (System.nanoTime() - t0) / 1e6
    }.sorted()
    android.util.Log.i(
        "YuvConvertTiming",
        "540x960 convert ms: median=${"%.2f".format(ms[ms.size / 2])} min=${"%.2f".format(ms.first())} " +
            "max=${"%.2f".format(ms.last())} n=${ms.size}",
    )
    assertTrue(ms[ms.size / 2] < 1000.0)
  }

  @Test
  fun bitmapIsReusedForSameSize() {
    val conv = YuvToBitmapConverter()
    val first = conv.convert(tightFrame(6, 6, 100, 128, 128))
    val redFirst = Color.red(first.getPixel(0, 0))
    val second = conv.convert(tightFrame(6, 6, 200, 128, 128))
    assertTrue("same Bitmap instance expected for same size", first === second)
    assertTrue("content must be overwritten", Color.red(second.getPixel(0, 0)) > redFirst)
  }
}
