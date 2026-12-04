package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SchedulingPolicyTest {

  @Test
  fun idsParseAndAreCaseInsensitive() {
    assertEquals(SchedulingPolicy.P0, SchedulingPolicy.parse("P0"))
    assertEquals(SchedulingPolicy.P1, SchedulingPolicy.parse(" p1 "))
    assertEquals(SchedulingPolicy.P2, SchedulingPolicy.parse("p2"))
    assertNull(SchedulingPolicy.parse("P3"))
    assertNull(SchedulingPolicy.parse(null))
    assertNull(SchedulingPolicy.parse(""))
  }

  @Test
  fun factoryBuildsTheRightSchedulerWithTheRightBounds() {
    for ((policy, cap) in listOf(SchedulingPolicy.P0 to 1, SchedulingPolicy.P1 to 3, SchedulingPolicy.P2 to 2)) {
      val jobs = mutableListOf<SchedulerJob<Int>>()
      // Every frame scores as high change (ignored by P0/P1) so P2 can fill both of its slots.
      val s = policy.createScheduler<Int>(dispatch = { jobs.add(it) }, discard = {}, changeOf = { 1.0 })
      assertEquals(policy.id, s.policy)
      s.start()
      s.offer(0) // dispatched
      repeat(20) { s.offer(it + 1) }
      assertEquals("pending bound of ${policy.id}", cap, s.stats().pending)
      assertEquals(cap, s.stats().maxPendingObserved)
      assertEquals(1, s.stats().maxInFlightObserved)
    }
  }

  @Test
  fun overloadCountersDifferByPolicy() {
    val p0 = SchedulingPolicy.P0.createScheduler<Int>(dispatch = {}, discard = {}).also { it.start() }
    val p1 = SchedulingPolicy.P1.createScheduler<Int>(dispatch = {}, discard = {}).also { it.start() }
    repeat(10) { p0.offer(it); p1.offer(it) } // worker never completes: pure overload
    assertEquals(8L, p0.stats().replaced)
    assertEquals(0L, p0.stats().queueFull)
    assertEquals(0L, p1.stats().replaced)
    assertEquals(6L, p1.stats().queueFull)
  }

  @Test
  fun poolSizeStaysWithinTheProposalMemoryCap() {
    assertEquals(4, SchedulingPolicy.P0.poolSize)
    assertEquals(6, SchedulingPolicy.P1.poolSize)
    assertEquals(5, SchedulingPolicy.P2.poolSize)
    assertTrue(SchedulingPolicy.entries.all { it.poolSize <= 8 }) // proposal: at most 8 owned images
  }
}
