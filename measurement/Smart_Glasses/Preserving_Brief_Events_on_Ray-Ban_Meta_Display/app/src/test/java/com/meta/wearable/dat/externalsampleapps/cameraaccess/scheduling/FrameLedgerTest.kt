// FrameLedgerTest - the per-frame record is complete, consistent and policy-correct
//
// Drives real P0/P1 schedulers with a manual worker and a fake clock; no device, no detector.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import java.io.File
import java.util.Random
import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class FrameLedgerTest {

  private class Rig(val policy: SchedulingPolicy) {
    val rows = mutableListOf<String>()
    val jobs = mutableListOf<SchedulerJob<Int>>()
    private val clock = AtomicLong(1_000)
    val ledger = FrameLedger<Int>(policy.id, { it.toLong() * 1000 }) { _, row -> rows.add(row) }
    val scheduler =
        policy.createScheduler<Int>(
            dispatch = { jobs.add(it) },
            discard = {},
            clockNs = { clock.addAndGet(10) },
            observer = ledger,
        )

    fun tick(): Long = clock.addAndGet(10)

    /** Worker finishes a job: scheduler completion, then the result row (like LiveDetectionPipeline). */
    fun finish(job: SchedulerJob<Int>, detected: Boolean = false) {
      val start = tick()
      val end = tick()
      val current = scheduler.complete(job)
      ledger.onResult(job.sessionId, job.frameId, current, start, end, tick(), 3.0, 200.0, detected, if (detected) 0.61f else null)
    }
  }

  private fun field(row: String, key: String): String? =
      Regex("\"$key\":(\"[^\"]*\"|[^,}]*)").find(row)?.groupValues?.get(1)?.trim('"')

  private fun long(row: String, key: String): Long? = field(row, key)?.takeIf { it != "null" }?.toLong()

  @Test
  fun p0_overload_everyFrameHasExactlyOneRow_withReplacementAccounting() {
    val r = Rig(SchedulingPolicy.P0)
    r.scheduler.start()
    for (i in 1..6) r.scheduler.offer(i) // 1 in flight, 2..5 replaced, 6 pending
    r.finish(r.jobs[0])
    r.finish(r.jobs[1])
    r.scheduler.stop()
    assertEquals(6, r.rows.size)
    assertEquals((1L..6L).toList(), r.rows.map { long(it, "frame_seq")!! }.sorted())
    val dropped = r.rows.filter { field(it, "outcome") == "dropped" }
    assertEquals(listOf(2L, 3L, 4L, 5L), dropped.map { long(it, "frame_seq")!! }.sorted())
    assertTrue(dropped.all { field(it, "drop_reason") == "latest_replaced" })
    // each replaced frame names the frame that replaced it (the next arrival)
    for (d in dropped) assertEquals(long(d, "frame_seq")!! + 1, long(d, "replaced_by"))
    assertEquals(2, r.rows.count { field(it, "outcome") == "processed" })
    assertEquals("only the live frames remain unfinalized: none", 0, r.ledger.liveCount())
    assertTrue(r.rows.all { field(it, "policy") == "P0" })
  }

  @Test
  fun p1_overload_dropsNewArrivals_withQueueFullRows_andFifoDispatchOrder() {
    val r = Rig(SchedulingPolicy.P1)
    r.scheduler.start()
    for (i in 1..8) r.scheduler.offer(i) // 1 in flight, 2/3/4 retained, 5..8 queue_full
    val full = r.rows.filter { field(it, "drop_reason") == "queue_full" }
    assertEquals(listOf(5L, 6L, 7L, 8L), full.map { long(it, "frame_seq")!! })
    assertTrue(full.all { field(it, "admission") == "queue_full" && long(it, "depth_after") == 3L })
    // drain in worker order
    var i = 0
    while (i < r.jobs.size) r.finish(r.jobs[i++])
    r.scheduler.stop()
    assertEquals(8, r.rows.size)
    val processed = r.rows.filter { field(it, "outcome") == "processed" }
    assertEquals(listOf(1L, 2L, 3L, 4L), processed.map { long(it, "frame_seq")!! }) // FIFO
    val dispatchTimes = processed.map { long(it, "dispatch_ns")!! }
    assertEquals(dispatchTimes.sorted(), dispatchTimes)
    assertTrue(r.rows.none { "latest_replaced" in it })
    // retained frames waited in the queue: arrival < dispatch strictly for the queued ones
    for (p in processed.drop(1)) assertTrue(long(p, "arrival_ns")!! < long(p, "dispatch_ns")!!)
    assertEquals(0, r.ledger.liveCount())
  }

  @Test
  fun processedRows_haveOrderedMonotonicTimestamps_andDetectionFields() {
    for (policy in SchedulingPolicy.entries) {
      val r = Rig(policy)
      r.scheduler.start()
      for (i in 1..5) r.scheduler.offer(i)
      var i = 0
      while (i < r.jobs.size) r.finish(r.jobs[i], detected = r.jobs[i].frame % 2 == 0).also { i++ }
      r.scheduler.stop()
      for (row in r.rows.filter { field(it, "outcome") == "processed" }) {
        val a = long(row, "arrival_ns")!!
        val d = long(row, "dispatch_ns")!!
        val s = long(row, "inference_start_ns")!!
        val e = long(row, "inference_end_ns")!!
        val res = long(row, "result_ns")!!
        assertTrue("$policy: $row", a <= d && d <= s && s <= e && e <= res)
        assertEquals("200.000", field(row, "inference_ms"))
        val det = field(row, "detected")
        assertTrue(det == "true" || det == "false")
        assertEquals(if (det == "true") "0.6100" else "null", field(row, "confidence"))
      }
    }
  }

  @Test
  fun stop_clearsRetained_andInFlightResultIsStale() {
    for (policy in SchedulingPolicy.entries) {
      val r = Rig(policy)
      r.scheduler.start()
      for (i in 1..4) r.scheduler.offer(i)
      r.scheduler.stop()
      val cleared = r.rows.filter { field(it, "drop_reason") == "session_stopped" }
      assertTrue("$policy retained frames cleared", cleared.isNotEmpty())
      assertTrue(cleared.all { field(it, "outcome") == "dropped" && long(it, "depth_after") == 0L })
      r.finish(r.jobs[0]) // the frame that was in flight when stop() ran
      assertEquals("stale", field(r.rows.last(), "outcome"))
      assertEquals(0, r.ledger.liveCount())
      assertEquals(4, r.rows.size) // every offered frame accounted for exactly once
      // frames offered after stop are rejected and recorded
      r.scheduler.offer(99)
      assertEquals("not_running", field(r.rows.last(), "drop_reason"))
    }
  }

  @Test
  fun failedInference_isRecordedAsFailed() {
    val r = Rig(SchedulingPolicy.P1)
    r.scheduler.start()
    r.scheduler.offer(1)
    r.scheduler.complete(r.jobs[0])
    r.ledger.onFailed(r.jobs[0].sessionId, r.jobs[0].frameId, 5)
    assertEquals("failed", field(r.rows.single(), "outcome"))
  }

  @Test
  fun randomRuns_everyFrameFinalizedExactlyOnce_andLiveSetStaysBounded() {
    for (seed in 1L..120L) {
      val rnd = Random(seed)
      val policy = if (seed % 2 == 0L) SchedulingPolicy.P0 else SchedulingPolicy.P1
      val r = Rig(policy)
      r.scheduler.start()
      var offered = 0
      var next = 0
      repeat(400) {
        if (rnd.nextInt(100) < 65) {
          r.scheduler.offer(++offered)
        } else if (next < r.jobs.size) {
          r.finish(r.jobs[next++])
        }
        assertTrue("live set ${r.ledger.liveCount()}", r.ledger.liveCount() <= policy.pendingCapacity + 1)
      }
      while (next < r.jobs.size) r.finish(r.jobs[next++])
      r.scheduler.stop()
      val seqs = r.rows.map { long(it, "frame_seq")!! }
      assertEquals("seed $seed", offered, seqs.size)
      assertEquals("seed $seed: one row per frame", (1L..offered.toLong()).toList(), seqs.sorted())
    }
  }

  @Test
  fun writer_appendsRowsInOrder_oneFilePerSession_andCountsEverything() {
    val dir = File(System.getProperty("java.io.tmpdir"), "ledger-test-${System.nanoTime()}")
    FrameEventWriter(dir, "P1", wallClockMs = { 42L }).use { w ->
      for (i in 1..50) w.append(1, "{\"n\":$i}")
      for (i in 1..30) w.append(2, "{\"n\":$i}")
      w.flush()
      assertEquals(80L, w.written + w.dropped)
      assertEquals(0L, w.dropped)
      val files = w.files()
      assertEquals(2, files.size)
      assertTrue(files[0].name.startsWith("P1-session1-42"))
      assertEquals((1..50).map { "{\"n\":$it}" }, files[0].readLines())
      assertEquals(30, files[1].readLines().size)
    }
    dir.deleteRecursively()
  }

  @Test
  fun writer_capsRowsPerSession_andCountsTheRest() {
    val dir = File(System.getProperty("java.io.tmpdir"), "ledger-cap-${System.nanoTime()}")
    FrameEventWriter(dir, "P0", maxRowsPerSession = 10).use { w ->
      for (i in 1..25) w.append(1, "{\"n\":$i}")
      w.flush()
      assertEquals(10L, w.written)
      assertEquals(15L, w.dropped)
      assertEquals(10, w.files().single().readLines().size)
    }
    dir.deleteRecursively()
  }

  @Test
  fun writer_keepsOnlyTheNewestFiles() {
    val dir = File(System.getProperty("java.io.tmpdir"), "ledger-keep-${System.nanoTime()}")
    FrameEventWriter(dir, "P1", maxFiles = 3).use { w ->
      for (session in 1L..6L) {
        w.append(session, "{\"s\":$session}")
        w.flush()
        w.files().last().setLastModified(1_000_000L + session * 10_000L) // strictly increasing mtimes
      }
      val remaining = dir.listFiles()!!.map { it.name }.sorted()
      assertEquals(3, remaining.size)
      assertTrue(remaining.all { "session4" in it || "session5" in it || "session6" in it })
    }
    dir.deleteRecursively()
  }

  // Week 4: optional extra members are captured at arrival, appear in every row of that frame, and are absent by default.
  @Test
  fun extraMembers_areCapturedAtArrival_andAbsentByDefault() {
    class Fr(val id: Int)
    val withExtra = ArrayList<String>()
    val plain = ArrayList<String>()
    fun run(extra: ((Fr) -> String?)?, out: MutableList<String>) {
      val ledger = FrameLedger<Fr>("P1", { it.id.toLong() }, extra) { _, row -> out.add(row) }
      var t = 0L
      val sched = BoundedFifoScheduler<Fr>(capacity = 1, dispatch = {}, discard = {}, clockNs = { ++t }, log = {}, observer = ledger)
      sched.start()
      sched.offer(Fr(1)) // dispatched, never completed: stays in flight
      sched.offer(Fr(2)) // pending
      sched.offer(Fr(3)) // queue_full -> dropped row, emitted at once
      sched.stop() // clears pending frame 2 -> row
    }
    run({ f -> "\"change_score\":${f.id}.5" }, withExtra)
    run(null, plain)
    assertEquals(2, withExtra.size)
    assertTrue(withExtra.all { it.contains("\"change_score\":") && it.endsWith("}") })
    assertTrue(withExtra.any { it.contains("\"frame_seq\":3") && it.contains("\"change_score\":3.5") })
    assertTrue(withExtra.any { it.contains("\"frame_seq\":2") && it.contains("\"change_score\":2.5") })
    assertTrue(plain.none { it.contains("change_score") })
    assertEquals(plain.map { it.length }.sorted().size, withExtra.size)
  }

  // Week 7 (R003): the scheduler emits events outside its lock, so the worker's DISPATCH_FROM_QUEUE can reach the
  // ledger before the ingest thread's ARRIVAL_PENDING for the same frame. The row must still carry dispatch_ns/slot.
  @Test
  fun dispatchBeforeArrivalEvent_keepsDispatchTimeAndSlot() {
    val rows = ArrayList<String>()
    val ledger = FrameLedger<Int>("P2", { it.toLong() }) { _, row -> rows.add(row) }
    fun ev(kind: SchedulerEvent.Kind, time: Long, slot: String?) =
        SchedulerEvent(kind, 1L, 7L, 7, arrivalNs = 100L, timeNs = time, queueDepth = 1, inFlight = 1, slot = slot, slots = 1)
    ledger.onEvent(ev(SchedulerEvent.Kind.DISPATCH_FROM_QUEUE, 250L, "protected")) // worker thread wins the race
    ledger.onEvent(ev(SchedulerEvent.Kind.ARRIVAL_PENDING, 100L, "protected"))
    ledger.onResult(1L, 7L, true, 260L, 460L, 470L, 2.0, 200.0, false, null)
    assertEquals(1, rows.size)
    assertEquals(250L, long(rows[0], "dispatch_ns"))
    assertEquals("protected", field(rows[0], "p2_dispatch_slot"))
    assertEquals("processed", field(rows[0], "outcome"))
    assertEquals(0, ledger.liveCount())
  }
}
