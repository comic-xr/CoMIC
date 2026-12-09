package com.meta.wearable.dat.externalsampleapps.cameraaccess.change

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The proposal's P2 score: change = mean(abs(current_gray - previous_gray)) / 255, in [0, 1]. */
class ChangeNormalizeTest {
  @Test
  fun normalize_mapsGrayLevelsToUnitRange_andNoScoreToNaN() {
    assertEquals(0.0, ChangeScorer.normalize(0.0), 0.0)
    assertEquals(1.0, ChangeScorer.normalize(255.0), 0.0)
    assertEquals(0.2, ChangeScorer.normalize(51.0), 1e-12)
    assertTrue(ChangeScorer.normalize(ChangeScorer.NO_PREVIOUS).isNaN())
    assertTrue(ChangeScorer.normalize(Double.NaN).isNaN())
  }

  @Test
  fun scorerOutput_normalized_isInUnitRange_firstFrameHasNone_andPreviousUpdatesEveryCall() {
    val w = 192
    val h = 144
    val s = ChangeScorer()
    val black = ByteArray(w * h)
    val white = ByteArray(w * h) { 255.toByte() }
    val gray = ByteArray(w * h) { 100 }
    fun sc(y: ByteArray) = ChangeScorer.normalize(s.score(y, w, 1, 0, 0, w, h))
    assertTrue("first frame: no reference", sc(black).isNaN())
    assertEquals(1.0, sc(white), 0.0) // black -> white
    assertEquals(0.0, sc(white), 0.0) // identical consecutive
    assertEquals(155.0 / 255, sc(gray), 1e-12) // compares with the PREVIOUS delivered frame (white)
    assertEquals(100.0 / 255, sc(black), 1e-12)
    // invalid image: rejected without disturbing the previous thumbnail
    try {
      s.score(ByteArray(10), w, 1, 0, 0, w, h)
    } catch (_: IllegalArgumentException) {}
    assertEquals(0.0, sc(black), 0.0)
    assertEquals(LumaThumbnail.SIZE, s.lastThumbnail().size)
    assertEquals(96 * 72, LumaThumbnail.SIZE)
  }
}
