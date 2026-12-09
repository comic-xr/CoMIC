package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/** App-owned image / pixel-byte cap from the proposal: 8 images and 32 MiB, whichever first. */
class PixelBudgetTest {
  @Test
  fun defaultsMatchTheProposal() {
    val b = PixelBudget()
    assertEquals(32L * 1024 * 1024, b.maxBytes)
    assertEquals(8, b.maxImages)
  }

  @Test
  fun imageCap_isEnforcedAtRegistration_forEveryPolicyPool() {
    for (p in SchedulingPolicy.entries) {
      val b = PixelBudget()
      b.registerImages(p.poolSize) // must fit
      assertTrue(b.registeredImages <= 8)
    }
    val b = PixelBudget(maxImages = 8)
    b.registerImages(6)
    try {
      b.registerImages(3)
      fail("ninth image accepted")
    } catch (_: PixelBudget.Exceeded) {}
    assertEquals(6, b.registeredImages)
  }

  @Test
  fun byteCap_refusesGrowthPastLimit_allowsShrink_tracksPeak() {
    val b = PixelBudget(maxBytes = 1000)
    assertTrue(b.tryChange(600))
    assertFalse(b.tryChange(401)) // would be 1001
    assertEquals(1L, b.refusedGrowths)
    assertTrue(b.tryChange(400)) // exactly at the cap
    assertEquals(1000L, b.allocatedBytes)
    assertTrue(b.tryChange(-300)) // shrinking is always allowed
    assertEquals(700L, b.allocatedBytes)
    assertEquals(1000L, b.peakBytes)
    try {
      b.change(301, "x")
      fail("change() must throw when refused")
    } catch (_: PixelBudget.Exceeded) {}
    assertEquals(700L, b.allocatedBytes)
  }

  @Test
  fun worstCaseLiveSizes_fitTheByteCap() {
    // 504x896 YUV420 frame copies (no padding) for the largest pool, plus conversion scratch (IntArray +
    // Bitmap, 8 B/px) and two thumbnails. Real strides add padding; the runtime budget measures it.
    val frame = 504L * 896 * 3 / 2
    val worst = SchedulingPolicy.entries.maxOf { it.poolSize } * frame + 8L * 504 * 896 + 2L * 96 * 72
    assertTrue("worst case $worst", worst < PixelBudget.DEFAULT_MAX_BYTES)
  }
}
