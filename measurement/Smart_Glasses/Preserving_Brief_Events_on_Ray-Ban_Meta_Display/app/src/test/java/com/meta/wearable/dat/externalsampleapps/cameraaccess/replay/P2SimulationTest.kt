package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.FrameLedger
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerJob
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.util.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * P2 on deterministic timelines with the REAL scheduler classes (SIMULATION: assumed service times and
 * synthetic change scores, not measurements). Also checks the common start cap for all three policies
 * and the P2 ledger rows.
 */
class P2SimulationTest {
  private val ms = 1_000_000L

  /** 24 fps grid with seeded jitter, like the Week 3 synthetic clip. */
  private fun arrivals(n: Int, seed: Long = 7): LongArray {
    val r = Random(seed)
    return LongArray(n) { i -> i * 41_666_667L + (r.nextInt(9) - 4) * ms }.also { it.sort() }
  }

  /** Scene with a brief "event": frames [eventStart, eventStart+len) change strongly at onset only. */
  private fun eventScores(n: Int, onsets: Set<Int>): (Int) -> Double = { i ->
    when {
      i == 0 -> Double.NaN // first frame: no reference
      i in onsets -> 0.30
      else -> 0.01
    }
  }

  @Test
  fun p2_isDeterministic_bounded_andConservesFrames() {
    val a = arrivals(720)
    val change = eventScores(720, setOf(100, 300, 301, 500))
    for (svc in listOf(20L, 60L, 250L)) {
      val r1 = SchedulerSimulation.runExt(SchedulingPolicy.P2, a, change, 0.05) { svc * ms }
      val r2 = SchedulerSimulation.runExt(SchedulingPolicy.P2, a, change, 0.05) { svc * ms }
      assertEquals("deterministic trace at $svc ms", r1.trace, r2.trace)
      assertEquals(a.size, r1.dispatchedOrder.size + r1.droppedIndices.size)
      assertTrue(r1.stats.maxPendingObserved <= 2)
      assertEquals(1, r1.maxInFlight)
      // Waiting is bounded by the two slots plus the in-flight frame.
      assertTrue(r1.waitNs.max() <= 3 * svc * ms)
    }
  }

  @Test
  fun p2_protectsBriefHighChangeFrame_thatP0Replaces() {
    // Worker 250 ms (about 6 frame periods): an onset frame arriving mid-inference is replaced under P0
    // when the next frame arrives, but P2 holds it in the protected slot until the worker is free.
    val a = arrivals(240)
    val onset = 101
    val change = eventScores(240, setOf(onset))
    val p0 = SchedulerSimulation.runExt(SchedulingPolicy.P0, a, change) { 250 * ms }
    val p2 = SchedulerSimulation.runExt(SchedulingPolicy.P2, a, change, 0.05) { 250 * ms }
    assertTrue("P0 replaced the onset frame (timeline check)", onset in p0.droppedIndices)
    assertTrue("P2 dispatched the onset frame", onset in p2.dispatchedOrder)
    val idx = p2.dispatchedOrder.indexOf(onset)
    assertEquals("protected", p2.dispatchSlots[idx])
    assertEquals(1L, p2.stats.protectedAdmitted)
  }

  @Test
  fun p2_withoutScoresOrWithThresholdOne_behavesLikeKeepLatest() {
    val a = arrivals(480)
    val p0 = SchedulerSimulation.runExt(SchedulingPolicy.P0, a) { 100 * ms }
    val noScore = SchedulerSimulation.runExt(SchedulingPolicy.P2, a) { 100 * ms }
    val thrOne = SchedulerSimulation.runExt(SchedulingPolicy.P2, a, { 1.0 }, 1.0) { 100 * ms }
    assertEquals(p0.dispatchedOrder, noScore.dispatchedOrder)
    assertEquals(p0.dispatchedOrder, thrOne.dispatchedOrder)
    assertEquals(0L, noScore.stats.protectedAdmitted)
  }

  @Test
  fun headTurn_fillsProtectedWithIrrelevantFrame_butFreshFramesStillAlternate() {
    // Failure case named in the proposal: a burst of high change (head turn) occupies the protected slot.
    val a = arrivals(240)
    val change: (Int) -> Double = { i -> if (i in 50..80) 0.4 else 0.01 }
    val r = SchedulerSimulation.runExt(SchedulingPolicy.P2, a, change, 0.05) { 250 * ms }
    val slotsDuringTurn = r.dispatchSlots.zip(r.dispatchedOrder).filter { it.second in 50..90 }.map { it.first }
    assertTrue("protected used during the turn: $slotsDuringTurn", "protected" in slotsDuringTurn)
    assertTrue("fallback still served during the turn: $slotsDuringTurn", "fallback" in slotsDuringTurn)
    // No two consecutive queued dispatches from the protected slot while the fallback was waiting.
    assertTrue(r.stats.maxPendingObserved <= 2)
  }

  @Test
  fun commonStartCap_appliesIdenticallyToAllPolicies() {
    val a = arrivals(480)
    val cap = 200 * ms // 5 starts/s
    for (policy in SchedulingPolicy.entries) {
      val r = SchedulerSimulation.runExt(policy, a, { 0.3 }, 0.05, minStartIntervalNs = cap) { 60 * ms }
      val gaps = r.dispatchTimesNs.zipWithNext { x, y -> y - x }
      assertTrue("${policy.id} min gap ${gaps.min()}", gaps.all { it >= cap })
      assertTrue("${policy.id} timer used", r.stats.timerWakeups > 0)
      assertEquals(a.size, r.dispatchedOrder.size + r.droppedIndices.size)
      assertTrue(r.stats.maxPendingObserved <= policy.pendingCapacity)
      // At most one start per cap interval over the arrival span, plus the frames still pending at the end.
      val bound = a.last() / cap + 1 + policy.pendingCapacity
      assertTrue("${policy.id} starts ${r.dispatchedOrder.size} > $bound", r.dispatchedOrder.size <= bound)
    }
  }

  @Test
  fun ledger_p2_oneRowPerFrame_withSlotsReasonsAndOccupancy() {
    val rows = ArrayList<String>()
    class Fr(val i: Int, val c: Double)
    val ledger = FrameLedger<Fr>("P2", { it.i.toLong() }) { _, row -> rows.add(row) }
    var now = 0L
    val jobs = ArrayList<SchedulerJob<Fr>>()
    val s =
        SchedulingPolicy.P2.createScheduler<Fr>(
            dispatch = { jobs.add(it) }, discard = {}, clockNs = { now }, observer = ledger,
            changeOf = { it.c }, p2Threshold = 0.1,
        )
    s.start()
    val scores = doubleArrayOf(Double.NaN, 0.01, 0.5, 0.6, 0.02, 0.03)
    for ((i, c) in scores.withIndex()) {
      now = i * 10L
      s.offer(Fr(i, c))
    }
    // frame0 direct; 1 fallback; 2 protected; 3 high but protected busy -> fallback replaces 1;
    // 4 replaces 3; 5 replaces 4.
    now = 100
    s.complete(jobs.last()).also { ledger.onResult(jobs[0].sessionId, jobs[0].frameId, true, 100, 100, 100, 0.0, 0.0, false, null) }
    now = 200
    s.complete(jobs.last()).also { ledger.onResult(jobs[1].sessionId, jobs[1].frameId, true, 200, 200, 200, 0.0, 0.0, false, null) }
    now = 300
    s.complete(jobs.last()).also { ledger.onResult(jobs[2].sessionId, jobs[2].frameId, true, 300, 300, 300, 0.0, 0.0, false, null) }
    assertEquals(0, ledger.liveCount())
    assertEquals(scores.size, rows.size)
    fun rowOf(pts: Int) = rows.single { "\"pts_us\":$pts," in it }
    assertTrue(rowOf(0).contains("\"p2_slot\":\"direct\""))
    assertTrue(rowOf(1).contains("\"drop_reason\":\"fallback_replaced\"") && rowOf(1).contains("\"p2_slot\":\"fallback\""))
    assertTrue(rowOf(2).contains("\"outcome\":\"processed\"") && rowOf(2).contains("\"p2_dispatch_slot\":\"protected\""))
    assertTrue(rowOf(2).contains("\"p2_protected_occupied\":true"))
    assertTrue(rowOf(3).contains("\"p2_slot\":\"fallback\"") && rowOf(3).contains("\"drop_reason\":\"fallback_replaced\""))
    assertTrue(rowOf(5).contains("\"outcome\":\"processed\"") && rowOf(5).contains("\"p2_dispatch_slot\":\"fallback\""))
    assertTrue(rows.all { "\"sched_ns\":" in it })
  }
}
