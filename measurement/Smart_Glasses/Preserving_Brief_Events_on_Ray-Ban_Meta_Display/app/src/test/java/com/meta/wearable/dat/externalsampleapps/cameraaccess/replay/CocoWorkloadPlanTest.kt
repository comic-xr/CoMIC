// CocoWorkloadPlanTest - the frozen workload layout (JVM)

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CocoWorkloadPlanTest {
  private val csv =
      "label,rank,image_id,file_name\n" +
          (0..10).joinToString("\n") { "positive,$it,${100 + it},p$it.jpg" } + "\n" +
          (0..5).joinToString("\n") { "control,$it,${200 + it},c$it.jpg" } + "\n"

  private val frames = DecodedWorkload.build(CocoWorkloadPlan.segments(CocoWorkloadPlan.parseRoles(csv)))

  @Test
  fun layout_isTheFrozenOne() {
    assertEquals(12 * 72 + 6 * 12 + 5 * 36, frames.size) // 1116 frames = 46.5 s
    val events = DecodedWorkload.events(frames)
    assertEquals(11, events.size)
    val lens = events.map { it.second - it.first + 1 }
    assertEquals(listOf(12, 36, 12, 36, 12, 36, 12, 36, 12, 36, 12), lens) // even rank 0.5 s, odd 1.5 s
    assertEquals(6, lens.count { it == 12 })
    assertEquals(5, lens.count { it == 36 })
    assertTrue(lens.all { it == 12 || it == 36 }) // no 1.0 s events
  }

  @Test
  fun backgrounds_cycleControls_andEventsUsePositiveRank() {
    val bgImages = frames.filter { it.eventId == 0 }.map { it.imageId }.distinct()
    assertEquals(listOf("200", "201", "202", "203", "204", "205"), bgImages.take(6))
    assertEquals(setOf("200", "201", "202", "203", "204", "205"), bgImages.toSet())
    val evImg = frames.filter { it.eventId > 0 }.groupBy { it.eventId }.toSortedMap().map { it.value.first().imageId }
    assertEquals((0..10).map { (100 + it).toString() }, evImg)
    // Event r is followed by control (r+1) mod 6.
    val events = DecodedWorkload.events(frames)
    for ((r, e) in events.withIndex()) {
      val next = frames[e.second + 1]
      assertEquals((200 + (r + 1) % 6).toString(), next.imageId)
    }
  }

  @Test
  fun everyFrameHasTruthFields_andIsReproducible() {
    assertTrue(frames.all { it.bottlePresent == (it.eventId > 0) })
    assertEquals("0.5s", frames.first { it.eventId == 1 }.durationClass)
    assertEquals("1.5s", frames.first { it.eventId == 2 }.durationClass)
    assertEquals("none", frames[0].durationClass)
    assertEquals((0 until frames.size).toList(), frames.map { it.index })
    val again = DecodedWorkload.build(CocoWorkloadPlan.segments(CocoWorkloadPlan.parseRoles(csv)))
    assertEquals(frames, again)
    assertTrue(DecodedWorkload.truthJsonl(frames).contains("\"duration_class\":\"1.5s\""))
  }
}
