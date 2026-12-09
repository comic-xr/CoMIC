// SchedulerSimulationTest - input determinism and policy behaviour on identical timelines (JVM)
//
// SIMULATION (see SchedulerSimulation): checks that the production schedulers make the same
// decisions every time for the same recorded timeline, and that P0 and P1 differ in the documented
// way. Says nothing about detector numerics or real decoder timing (device-only, pending).

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.io.File
import java.util.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SchedulerSimulationTest {

  /** 24 fps with seeded +-4 ms jitter, 30 s, as a real clip written and read back from disk. */
  private fun syntheticClipArrivals(seed: Long = 7): LongArray {
    val rnd = Random(seed)
    val dir = File(System.getProperty("java.io.tmpdir"), "simclip-${System.nanoTime()}")
    ClipWriter(dir, "synthetic", "test", "g").use { w ->
      var t = 0L
      for (i in 0 until 720) {
        t = i * 41_666_667L + (rnd.nextInt(8_000_001) - 4_000_000L).coerceAtLeast(-t)
        w.append(t, i * 41_666L, i == 0, 504, 896, ByteArray(4))
      }
    }
    val a = ClipReader(dir).frames().map { it.arrivalOffsetNs }.toList().toLongArray()
    dir.deleteRecursively()
    return a
  }

  private val ms = 1_000_000L

  @Test
  fun sameTimeline_sameDecisions_everyRun() {
    val arrivals = syntheticClipArrivals()
    for (policy in SchedulingPolicy.values()) {
      val service = { i: Int -> (200 + (i * 37) % 120) * ms } // deterministic 200-319 ms
      val a = SchedulerSimulation.run(policy, arrivals, service)
      val b = SchedulerSimulation.run(policy, arrivals, service)
      assertEquals("${policy.id} trace differs between runs", a.trace, b.trace)
      assertEquals(a.dispatchedOrder, b.dispatchedOrder)
      assertEquals(a.waitNs, b.waitNs)
    }
  }

  @Test
  fun clipRoundTrip_yieldsTheSameArrivalsAsTheSource() {
    assertTrue(syntheticClipArrivals(7).contentEquals(syntheticClipArrivals(7)))
    assertFalse(syntheticClipArrivals(7).contentEquals(syntheticClipArrivals(8)))
  }

  @Test
  fun overload_p0Replaces_p1DropsNew_bothKeepOneInFlight_andAccountForEveryFrame() {
    val arrivals = syntheticClipArrivals()
    val service = { _: Int -> 250 * ms } // about 4 fps capacity against 24 fps input
    val p0 = SchedulerSimulation.run(SchedulingPolicy.P0, arrivals, service)
    val p1 = SchedulerSimulation.run(SchedulingPolicy.P1, arrivals, service)
    assertTrue(p0.stats.replaced > 0 && p0.stats.queueFull == 0L)
    assertTrue(p1.stats.queueFull > 0 && p1.stats.replaced == 0L)
    for (r in listOf(p0, p1)) {
      assertEquals("one in-flight", 1, r.maxInFlight)
      assertEquals("never cancelled: all dispatched completed", r.stats.dispatched, r.stats.completed)
      assertEquals(arrivals.size.toLong(), r.stats.offered)
      assertEquals(
          "every frame dispatched or dropped",
          arrivals.size,
          r.dispatchedOrder.size + r.droppedIndices.size,
      )
      assertEquals("no frame both dispatched and dropped", 0, r.dispatchedOrder.intersect(r.droppedIndices.toSet()).size)
    }
    assertTrue("P0 pending <= 1", p0.stats.maxPendingObserved <= 1)
    assertTrue("P1 pending <= 3", p1.stats.maxPendingObserved <= 3)
    assertEquals("P1 dispatches in arrival order", p1.dispatchedOrder.sorted(), p1.dispatchedOrder)
    assertEquals("P0 dispatches in arrival order", p0.dispatchedOrder.sorted(), p0.dispatchedOrder)
    // P1 waits behind up to 3 queued frames (about 3 service times); P0 waits at most one service time.
    assertTrue("P1 max wait ${p1.waitNs.max() / ms} ms", p1.waitNs.max() > p0.waitNs.max())
    assertTrue("P0 max wait <= service", p0.waitNs.max() <= 250 * ms)
    assertTrue("P1 max wait bounded by 3 services", p1.waitNs.max() <= 3 * 250 * ms)
    // Same input, different outcomes: the policies must not select identical frames under overload.
    assertNotEquals(p0.dispatchedOrder, p1.dispatchedOrder)
  }

  @Test
  fun underload_noDrops_andIdenticalDispatchSequence() {
    val arrivals = syntheticClipArrivals()
    val service = { _: Int -> 20 * ms }
    val p0 = SchedulerSimulation.run(SchedulingPolicy.P0, arrivals, service)
    val p1 = SchedulerSimulation.run(SchedulingPolicy.P1, arrivals, service)
    assertTrue(p0.droppedIndices.isEmpty() && p1.droppedIndices.isEmpty())
    assertEquals(p0.dispatchedOrder, p1.dispatchedOrder)
    assertEquals((0 until arrivals.size).toList(), p0.dispatchedOrder)
  }

  @Test
  fun completionAtSameInstantAsArrival_isProcessedFirst() {
    // Frame 0 arrives at 0 and finishes at 100 ms; frame 1 arrives at exactly 100 ms and must find an idle worker.
    val r = SchedulerSimulation.run(SchedulingPolicy.P1, longArrayOf(0, 100 * ms), { 100 * ms })
    assertEquals(listOf(0, 1), r.dispatchedOrder)
    assertEquals(listOf(0L, 0L), r.waitNs)
    assertTrue("frame 1 must arrive to an idle worker: ${r.trace}", r.trace.any { "ARRIVAL_DISPATCHED f1" in it })
    assertFalse("frame 1 must not be queued", r.trace.any { "ARRIVAL_PENDING f1" in it })
  }

  /** Prints the SIMULATION sensitivity table used in docs/week3-report.md (constant service times). */
  @Test
  fun sweep_serviceTime_printsTable_andRespectsBounds() {
    val arrivals = syntheticClipArrivals()
    println("SIMSWEEP service_ms policy offered dispatched dropped drop_pct mean_wait_ms max_wait_ms")
    for (svc in listOf(20L, 40L, 60L, 100L, 150L, 250L, 400L)) {
      // Week 3 frozen table: P0 and P1 only (P2 has its own simulation test).
      for (policy in listOf(SchedulingPolicy.P0, SchedulingPolicy.P1)) {
        val r = SchedulerSimulation.run(policy, arrivals) { svc * ms }
        val dropped = r.droppedIndices.size
        println(
            "SIMSWEEP %d %s %d %d %d %.1f %.1f %.1f".format(
                svc, policy.id, arrivals.size, r.dispatchedOrder.size, dropped,
                100.0 * dropped / arrivals.size, r.waitNs.average() / ms, r.waitNs.max() / ms.toDouble(),
            ),
        )
        assertEquals(arrivals.size, r.dispatchedOrder.size + dropped)
        assertTrue(r.waitNs.max() <= (policy.pendingCapacity + 1) * svc * ms)
      }
    }
  }
}
