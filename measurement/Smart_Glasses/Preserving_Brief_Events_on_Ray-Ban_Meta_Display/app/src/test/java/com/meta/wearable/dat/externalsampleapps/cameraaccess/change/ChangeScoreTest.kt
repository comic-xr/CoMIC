// ChangeScoreTest - thumbnail and change score correctness on synthetic planes (JVM)

package com.meta.wearable.dat.externalsampleapps.cameraaccess.change

import java.util.Random
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class ChangeScoreTest {
  private val W = LumaThumbnail.WIDTH
  private val H = LumaThumbnail.HEIGHT

  private fun plane(w: Int, h: Int, rowStride: Int = w, pixelStride: Int = 1, f: (Int, Int) -> Int): ByteArray {
    val a = ByteArray(rowStride * h + 8)
    for (y in 0 until h) for (x in 0 until w) a[y * rowStride + x * pixelStride] = f(x, y).toByte()
    return a
  }

  private fun thumb(y: ByteArray, w: Int, h: Int, rs: Int = w, ps: Int = 1, left: Int = 0, top: Int = 0): ByteArray {
    val out = ByteArray(LumaThumbnail.SIZE)
    LumaThumbnail.compute(y, rs, ps, left, top, w, h, out, LumaThumbnail.Workspace())
    return out
  }

  /** Independent reference: for each output cell, average the source pixels mapped to it (floor mapping). */
  private fun naive(y: ByteArray, w: Int, h: Int): ByteArray {
    val out = ByteArray(LumaThumbnail.SIZE)
    for (oy in 0 until H) for (ox in 0 until W) {
      var s = 0L; var n = 0L
      for (py in 0 until h) {
        if (py.toLong() * H / h != oy.toLong()) continue
        for (px in 0 until w) if (px.toLong() * W / w == ox.toLong()) { s += y[py * w + px].toInt() and 0xFF; n++ }
      }
      out[oy * W + ox] = ((s + n / 2) / n).toByte()
    }
    return out
  }

  @Test
  fun constantImage_givesConstantThumbnail() {
    for ((w, h) in listOf(96 to 72, 360 to 640, 504 to 896, 640 to 480, 612 to 612, 500 to 375)) {
      val t = thumb(plane(w, h) { _, _ -> 137 }, w, h)
      assertTrue("$w x $h", t.all { (it.toInt() and 0xFF) == 137 })
    }
  }

  @Test
  fun matchesNaiveReference_onRandomImages_andOddSizes() {
    val rnd = Random(5)
    for ((w, h) in listOf(97 to 73, 360 to 640, 501 to 377, 333 to 500)) {
      val y = plane(w, h) { _, _ -> rnd.nextInt(256) }
      assertArrayEquals("$w x $h", naive(y, w, h), thumb(y, w, h))
    }
  }

  @Test
  fun exactDownscaleOfBlocks_isBlockValue() {
    val w = 960; val h = 720 // 10 x 10 pixels per cell
    val y = plane(w, h) { x, yy -> ((x / 10) * 3 + (yy / 10) * 5) % 256 }
    val t = thumb(y, w, h)
    for (oy in 0 until H) for (ox in 0 until W) assertEquals((ox * 3 + oy * 5) % 256, t[oy * W + ox].toInt() and 0xFF)
  }

  @Test
  fun strideAndCrop_areHonoured() {
    val rnd = Random(9)
    val w = 200; val h = 150
    val base = plane(w, h) { _, _ -> rnd.nextInt(256) }
    // Same pixels embedded with padding, a pixel stride of 2 and a crop offset must give the same thumbnail.
    val padded = plane(w, h, rowStride = 2 * w + 40, pixelStride = 2) { x, y -> base[y * w + x].toInt() and 0xFF }
    assertArrayEquals(thumb(base, w, h), thumb(padded, w, h, rs = 2 * w + 40, ps = 2))
    val big = plane(w + 30, h + 20) { x, y -> if (x >= 10 && y >= 7 && x < 10 + w && y < 7 + h) base[(y - 7) * w + (x - 10)].toInt() and 0xFF else 255 }
    assertArrayEquals(thumb(base, w, h), thumb(big, w, h, rs = w + 30, left = 10, top = 7))
  }

  @Test
  fun invalidRegions_areRejected() {
    val y = ByteArray(100 * 100)
    for (bad in listOf<() -> Unit>(
        { thumb(y, 95, 100, rs = 100) }, { thumb(y, 100, 71, rs = 100) },
        { thumb(y, 100, 100, rs = 100, left = 5) }, { thumb(y, 100, 100, rs = 100, top = 1) })) {
      try { bad(); fail("expected rejection") } catch (e: IllegalArgumentException) {}
    }
  }

  @Test
  fun score_identicalIsZero_firstIsNoPrevious_resetWorks() {
    val s = ChangeScorer()
    val a = plane(360, 640) { x, y -> (x + y) % 256 }
    assertEquals(ChangeScorer.NO_PREVIOUS, s.score(a, 360, 1, 0, 0, 360, 640), 0.0)
    assertEquals(0.0, s.score(a, 360, 1, 0, 0, 360, 640), 0.0)
    assertEquals(0.0, s.score(a.copyOf(), 360, 1, 0, 0, 360, 640), 0.0)
    s.reset()
    assertEquals(ChangeScorer.NO_PREVIOUS, s.score(a, 360, 1, 0, 0, 360, 640), 0.0)
  }

  @Test
  fun score_knownValues_symmetric_andInRange() {
    val s = ChangeScorer()
    val black = plane(192, 144) { _, _ -> 0 }
    val white = plane(192, 144) { _, _ -> 255 }
    val grey = plane(192, 144) { _, _ -> 100 }
    s.score(black, 192, 1, 0, 0, 192, 144)
    assertEquals(255.0, s.score(white, 192, 1, 0, 0, 192, 144), 1e-9)
    assertEquals(155.0, s.score(grey, 192, 1, 0, 0, 192, 144), 1e-9)
    val s2 = ChangeScorer(); s2.score(grey, 192, 1, 0, 0, 192, 144)
    assertEquals(155.0, s2.score(white, 192, 1, 0, 0, 192, 144), 1e-9) // symmetric: |100-255|
    // half the picture changes by 100 => mean change 50
    val half = plane(192, 144) { x, _ -> if (x < 96) 100 else 200 }
    val s3 = ChangeScorer(); s3.score(grey, 192, 1, 0, 0, 192, 144)
    assertEquals(50.0, s3.score(half, 192, 1, 0, 0, 192, 144), 1e-9)
  }

  @Test
  fun score_growsWithTheAmountOfChange_andIgnoresSubCellNoiseLessThanBigMotion() {
    val rnd = Random(3)
    val w = 360; val h = 640
    val base = plane(w, h) { x, y -> ((x * 7 + y * 3) / 4) % 256 }
    fun scoreOf(modify: (Int, Int, Int) -> Int): Double {
      val s = ChangeScorer(); s.score(base, w, 1, 0, 0, w, h)
      return s.score(plane(w, h) { x, y -> modify(x, y, base[y * w + x].toInt() and 0xFF) }, w, 1, 0, 0, w, h)
    }
    val noise = scoreOf { _, _, v -> (v + rnd.nextInt(5) - 2).coerceIn(0, 255) }
    val small = scoreOf { x, y, v -> if (x in 100..160 && y in 200..300) 255 - v else v }
    val big = scoreOf { x, y, v -> if (x in 40..300 && y in 100..500) 255 - v else v }
    val all = scoreOf { _, _, v -> 255 - v }
    assertTrue("noise $noise < small $small", noise < small)
    assertTrue("small $small < big $big", small < big)
    assertTrue("big $big < all $all", big < all)
    assertTrue(all <= 255.0 && noise >= 0.0)
  }

  @Test
  fun deterministic_andReusesBuffers() {
    val rnd = Random(1)
    val frames = (0 until 6).map { plane(504, 896) { _, _ -> rnd.nextInt(256) } }
    fun run(): List<Double> { val s = ChangeScorer(); return frames.map { s.score(it, 504, 1, 0, 0, 504, 896) } }
    assertEquals(run(), run())
    val s = ChangeScorer()
    s.score(frames[0], 504, 1, 0, 0, 504, 896)
    val a = s.lastThumbnail()
    s.score(frames[1], 504, 1, 0, 0, 504, 896)
    assertTrue(!a.contentEquals(s.lastThumbnail()))
  }

  @Test
  fun resolutionSwitch_isComparable_thumbnailsStaySameShape() {
    // The same scene at 504x896 and 360x640 should score near zero (this is the live glasses' mid-stream switch).
    fun scene(w: Int, h: Int) = plane(w, h) { x, y -> (((x * 96L / w) * 5 + (y * 72L / h) * 3) % 256).toInt() }
    val s = ChangeScorer()
    s.score(scene(504, 896), 504, 1, 0, 0, 504, 896)
    val sw = s.score(scene(360, 640), 360, 1, 0, 0, 360, 640)
    assertTrue("same scene across sizes should be ~0, got $sw", sw < 2.0)
  }
}
