// DecodeIntegrityTrackerTest - deterministic checks of lost-input detection and suspect gating
//
// Pure logic; no codec involved. A real codec's silent loss is not reproduced here, only the
// bookkeeping that reacts to it.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.stream

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DecodeIntegrityTrackerTest {

  private fun tracker(vararg inputs: Pair<Long, Boolean>) =
      DecodeIntegrityTracker().also { t -> inputs.forEach { t.onInputQueued(it.first, it.second) } }

  @Test
  fun inOrderOutputs_neverSuspect() {
    val t = tracker(0L to true, 1L to false, 2L to false, 3L to false)
    for (p in 0L..3L) assertFalse("pts $p", t.onOutput(p).suspect)
    assertEquals(0L, t.lostInputs)
    assertFalse(t.reorderSeen)
  }

  @Test
  fun lostPFrame_marksLaterOutputsSuspect_untilNextIrap() {
    // Inputs: IRAP(0) P1 P2 P3 P4 IRAP(5) P6. Input 2 produces no output.
    val t = tracker(0L to true, 1L to false, 2L to false, 3L to false, 4L to false, 5L to true, 6L to false)
    assertFalse(t.onOutput(0).suspect)
    assertFalse(t.onOutput(1).suspect)
    assertTrue("first output after the loss is suspect", t.onOutput(3).suspect)
    assertEquals(1L, t.lostInputs)
    assertTrue(t.onOutput(4).suspect)
    assertFalse("IRAP output is intact and clears the state", t.onOutput(5).suspect)
    assertFalse("frames after the next IRAP are intact", t.onOutput(6).suspect)
    assertEquals(1L, t.lostInputs)
  }

  @Test
  fun lostIrap_leavesSuspectUntilFollowingIrap() {
    // IRAP(0) P1 P2 IRAP(3) P4 P5 IRAP(6); IRAP 3 never produces output.
    val t = tracker(0L to true, 1L to false, 2L to false, 3L to true, 4L to false, 5L to false, 6L to true, 7L to false)
    assertFalse(t.onOutput(0).suspect)
    assertFalse(t.onOutput(1).suspect)
    assertFalse(t.onOutput(2).suspect)
    assertTrue(t.onOutput(4).suspect) // IRAP 3 lost
    assertTrue(t.onOutput(5).suspect)
    assertFalse(t.onOutput(6).suspect) // next IRAP recovers
    assertFalse(t.onOutput(7).suspect)
    assertEquals(1L, t.lostInputs)
  }

  @Test
  fun severalConsecutiveLosses_areCounted() {
    val t = tracker(0L to true, 1L to false, 2L to false, 3L to false, 4L to false)
    assertFalse(t.onOutput(0).suspect)
    assertTrue(t.onOutput(4).suspect)
    assertEquals(3L, t.lostInputs)
  }

  @Test
  fun outputOfUnknownPts_isIgnored() {
    val t = tracker(0L to true, 1L to false)
    assertFalse(t.onOutput(99).suspect)
    assertEquals(0L, t.lostInputs)
    assertFalse(t.onOutput(0).suspect)
    assertFalse(t.onOutput(1).suspect)
  }

  @Test
  fun reordering_disablesDetection_insteadOfFalseAlarms() {
    // B-frame style order: outputs 0, 2, 1 -> backwards PTS; nothing may be flagged afterwards.
    val t = tracker(0L to true, 2L to false, 1L to false, 4L to false, 3L to false)
    assertFalse(t.onOutput(0).suspect)
    assertFalse(t.onOutput(2).suspect)
    assertFalse(t.onOutput(1).suspect) // backwards -> reorderSeen
    assertTrue(t.reorderSeen)
    assertFalse(t.onOutput(3).suspect) // out of queue order, but must not count as loss
    assertFalse(t.onOutput(4).suspect)
    assertEquals(0L, t.lostInputs)
  }

  @Test
  fun loss_namesThePrecedingOutput_soItCanBeDropped() {
    val t = tracker(0L to true, 1L to false, 2L to false, 3L to false, 4L to false)
    assertEquals(null, t.onOutput(0).predecessorPts)
    assertEquals(null, t.onOutput(1).predecessorPts)
    val v = t.onOutput(3) // input 2 was lost; output 1 was the last one before it
    assertTrue(v.suspect)
    assertEquals(1L, v.predecessorPts)
    assertEquals("no predecessor without a new loss", null, t.onOutput(4).predecessorPts)
  }

  @Test
  fun predecessorOfLostIrap_isNamedToo_andIrapOutputItselfIsClean() {
    val t = tracker(0L to true, 1L to false, 2L to true, 3L to false)
    t.onOutput(0)
    t.onOutput(1)
    val v = t.onOutput(3) // IRAP 2 lost
    assertEquals(1L, v.predecessorPts)
    assertTrue(v.suspect)
  }

  @Test
  fun reset_clearsState() {
    val t = tracker(0L to true, 1L to false, 2L to false)
    t.onOutput(0).suspect
    assertTrue(t.onOutput(2).suspect)
    t.reset()
    t.onInputQueued(10L, true)
    t.onInputQueued(11L, false)
    assertFalse(t.onOutput(10).suspect)
    assertFalse(t.onOutput(11).suspect)
  }
}
