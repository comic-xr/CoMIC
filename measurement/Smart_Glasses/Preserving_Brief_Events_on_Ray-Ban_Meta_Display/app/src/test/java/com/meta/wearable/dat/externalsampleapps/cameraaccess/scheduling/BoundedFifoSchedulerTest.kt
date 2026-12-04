// BoundedFifoSchedulerTest - deterministic tests of the P1 (bounded FIFO, drop-new) semantics
//
// Logic only: no detector, no device, no live stream. Plain JVM unit tests:
//   ./gradlew testDebugUnitTest

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import java.util.Random
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BoundedFifoSchedulerTest {

  private class TestFrame(val id: Int) {
    val releases = AtomicInteger()
  }

  private class Harness(capacity: Int = 3) {
    val dispatched = mutableListOf<SchedulerJob<TestFrame>>()
    val discarded = mutableListOf<TestFrame>()
    val logs = mutableListOf<String>()
    private val clock = AtomicLong()
    val scheduler =
        BoundedFifoScheduler<TestFrame>(
            capacity = capacity,
            dispatch = { synchronized(dispatched) { dispatched.add(it) } },
            discard = {
              it.releases.incrementAndGet()
              synchronized(discarded) { discarded.add(it) }
            },
            clockNs = { clock.incrementAndGet() },
            log = { synchronized(logs) { logs.add(it) } },
        )
  }

  private fun offerAll(h: Harness, vararg ids: Int): List<TestFrame> =
      ids.map { TestFrame(it).also { f -> h.scheduler.offer(f) } }

  // A. An idle worker dispatches the frame immediately; nothing is retained.
  @Test
  fun idleWorker_dispatchesImmediately() {
    val h = Harness()
    h.scheduler.start()
    val f1 = TestFrame(1)
    assertEquals(SchedulerDecision.DISPATCHED, h.scheduler.offer(f1))
    assertTrue(h.dispatched.single().frame === f1)
    val s = h.scheduler.stats()
    assertEquals(1, s.inFlight)
    assertEquals(0, s.pending)
    assertEquals("P1", h.scheduler.policy)
  }

  // B. While the worker is busy, frames are retained in arrival order (up to the capacity).
  @Test
  fun busyWorker_framesAreRetainedInArrivalOrder() {
    val h = Harness()
    h.scheduler.start()
    h.scheduler.offer(TestFrame(1))
    assertEquals(SchedulerDecision.PENDING, h.scheduler.offer(TestFrame(2)))
    assertEquals(SchedulerDecision.PENDING, h.scheduler.offer(TestFrame(3)))
    assertEquals(SchedulerDecision.PENDING, h.scheduler.offer(TestFrame(4)))
    assertEquals(3, h.scheduler.stats().pending)
    assertEquals(1, h.dispatched.size) // nothing else was dispatched
    assertEquals(0, h.discarded.size)
  }

  // C + H. Dispatch order is FIFO: each completion hands the worker the OLDEST retained frame.
  @Test
  fun completionsDispatchOldestRetainedFrame_inFifoOrder() {
    val h = Harness()
    h.scheduler.start()
    val frames = offerAll(h, 1, 2, 3, 4)
    for (i in 0 until 3) {
      assertTrue(h.scheduler.complete(h.dispatched[i]))
      assertTrue("dispatch #${i + 1} must be frame ${i + 2}", h.dispatched[i + 1].frame === frames[i + 1])
    }
    assertEquals(listOf(1, 2, 3, 4), h.dispatched.map { it.frame.id })
    assertEquals(listOf(1L, 2L, 3L, 4L), h.dispatched.map { it.frameId })
    assertTrue(h.scheduler.complete(h.dispatched[3]))
    assertEquals(0, h.scheduler.stats().inFlight)
    assertEquals(0, h.scheduler.stats().pending)
  }

  // D + E + F. At capacity the NEWLY ARRIVING frame is dropped, retained frames are untouched, the
  // drop is counted and logged as queue_full, and occupancy never exceeds the capacity.
  @Test
  fun fullFifo_dropsNewArrival_logsQueueFull_neverExceedsCapacity() {
    val h = Harness()
    h.scheduler.start()
    val retained = offerAll(h, 1, 2, 3, 4) // 1 in flight, 2/3/4 pending: FIFO is full
    val newest = TestFrame(5)
    assertEquals(SchedulerDecision.QUEUE_FULL, h.scheduler.offer(newest))
    assertEquals("only the new arrival was released", listOf(newest), h.discarded)
    assertTrue("retained frames untouched", retained.all { it.releases.get() == 0 })
    val another = TestFrame(6)
    assertEquals(SchedulerDecision.QUEUE_FULL, h.scheduler.offer(another))
    val s = h.scheduler.stats()
    assertEquals(2L, s.queueFull)
    assertEquals(0L, s.replaced)
    assertEquals(3, s.pending)
    assertEquals(3, s.maxPendingObserved)
    val line = h.logs.first { "event=queue_full" in it }
    assertTrue(line, "frame=5" in line && "queue_depth=3" in line && "p1 " in line)
    assertEquals(2, h.logs.count { "event=queue_full" in it })
    assertFalse("P1 must never log latest_replaced", h.logs.any { "latest_replaced" in it })
    // the dropped frames never appear in the dispatch order
    for (i in 0 until 3) h.scheduler.complete(h.dispatched[i])
    assertEquals(listOf(1, 2, 3, 4), h.dispatched.map { it.frame.id })
  }

  // G. The in-flight frame is never replaced, cancelled or released while it runs.
  @Test
  fun inFlightFrame_isNeverReplacedOrReleased() {
    val h = Harness()
    h.scheduler.start()
    val inFlight = TestFrame(1)
    h.scheduler.offer(inFlight)
    for (i in 2..60) h.scheduler.offer(TestFrame(i))
    assertEquals(0, inFlight.releases.get())
    assertTrue(h.dispatched.single().frame === inFlight)
    assertEquals(3, h.scheduler.stats().pending)
    assertEquals(56L, h.scheduler.stats().queueFull) // frames 5..60 dropped
  }

  // I. stop() releases every retained frame exactly once, rejects later frames, and the running job
  // becomes stale without leaking or dispatching anything.
  @Test
  fun stop_releasesAllRetainedFrames_rejectsNewOnes_staleCompletion() {
    val h = Harness()
    h.scheduler.start()
    val frames = offerAll(h, 1, 2, 3, 4)
    h.scheduler.stop()
    assertTrue(frames.drop(1).all { it.releases.get() == 1 })
    assertEquals(0, frames[0].releases.get()) // still running
    assertEquals(3L, h.scheduler.stats().clearedOnStop)
    val late = TestFrame(9)
    assertEquals(SchedulerDecision.REJECTED_NOT_RUNNING, h.scheduler.offer(late))
    assertEquals(1, late.releases.get())
    assertFalse(h.scheduler.complete(h.dispatched[0])) // stale
    assertEquals(1, frames[0].releases.get())
    assertEquals(1, h.dispatched.size)
    assertEquals(0, h.scheduler.stats().inFlight)
    assertEquals(0, h.scheduler.stats().pending)
    assertEquals(3, h.logs.count { "event=pending_cleared" in it })
  }

  // J. A result from an old session is stale after restart, new sessions get a new generation and
  // restart their frame numbering, and a stale completion does not disturb the new session's queue.
  @Test
  fun restart_newGeneration_staleResultCannotAffectNewSession() {
    val h = Harness()
    val s1 = h.scheduler.start()
    h.scheduler.offer(TestFrame(1))
    val oldJob = h.dispatched[0]
    h.scheduler.stop()
    val s2 = h.scheduler.start()
    assertTrue(s2 != s1)
    // The worker is still busy with the old job, so the new session's frames wait in the FIFO.
    assertEquals(SchedulerDecision.PENDING, h.scheduler.offer(TestFrame(2)))
    assertEquals(SchedulerDecision.PENDING, h.scheduler.offer(TestFrame(3)))
    assertFalse(h.scheduler.complete(oldJob)) // stale
    assertEquals(2, h.dispatched.size)
    assertEquals(s2, h.dispatched[1].sessionId)
    assertEquals(1L, h.dispatched[1].frameId) // numbering restarted
    assertEquals(2, h.dispatched[1].frame.id) // oldest retained frame of the NEW session first
    assertEquals(1, h.scheduler.stats().pending) // frame 3 still retained
    assertTrue(h.scheduler.complete(h.dispatched[1]))
    assertEquals(3, h.dispatched[2].frame.id)
  }

  @Test
  fun startWhileActive_releasesRetainedFrames() {
    val h = Harness()
    h.scheduler.start()
    val frames = offerAll(h, 1, 2, 3)
    h.scheduler.start()
    assertTrue(frames.drop(1).all { it.releases.get() == 1 })
    assertEquals(0, h.scheduler.stats().pending)
  }

  @Test
  fun failingDispatch_doesNotWedgeWorker_andReleasesTheFrame() {
    val released = mutableListOf<Int>()
    var calls = 0
    val s =
        BoundedFifoScheduler<TestFrame>(
            dispatch = {
              calls++
              if (calls == 1) throw IllegalStateException("boom")
            },
            discard = { released.add(it.id) },
        )
    s.start()
    s.offer(TestFrame(1)) // dispatch throws -> treated as finished, frame released
    assertEquals(0, s.stats().inFlight)
    assertEquals(listOf(1), released)
    assertEquals(SchedulerDecision.DISPATCHED, s.offer(TestFrame(2)))
  }

  @Test
  fun capacityOne_andCustomCapacity_areHonoured() {
    for (cap in listOf(1, 2, 5)) {
      val h = Harness(cap)
      h.scheduler.start()
      offerAll(h, *IntArray(cap + 1) { it + 1 }) // 1 in flight + cap retained
      assertEquals(SchedulerDecision.QUEUE_FULL, h.scheduler.offer(TestFrame(99)))
      assertEquals(cap, h.scheduler.stats().pending)
      assertEquals(cap, h.scheduler.stats().maxPendingObserved)
    }
  }

  // K + L (sequential). Random arrivals/completions: bounds hold at every step, dispatch order is
  // FIFO (frame ids strictly increasing), the books balance, and every frame is released exactly once.
  @Test
  fun randomSequences_boundsFifoOrder_conservation_exactlyOnceRelease() {
    for (seed in 1L..300L) {
      val rnd = Random(seed)
      val h = Harness()
      h.scheduler.start()
      val all = mutableListOf<TestFrame>()
      var running: SchedulerJob<TestFrame>? = null
      var seen = 0
      repeat(600) {
        if (rnd.nextInt(100) < 65) {
          h.scheduler.offer(TestFrame(all.size).also { all.add(it) })
        } else if (running != null) {
          h.scheduler.complete(running!!)
          running = null
        }
        synchronized(h.dispatched) {
          while (seen < h.dispatched.size) {
            assertTrue("two jobs running at once (seed $seed)", running == null)
            running = h.dispatched[seen++]
          }
        }
        val s = h.scheduler.stats()
        assertTrue("seed $seed: ${s.inFlight} in flight", s.inFlight <= 1)
        assertTrue("seed $seed: ${s.pending} pending", s.pending <= 3)
        assertTrue(s.pending == 0 || s.inFlight == 1) // pending only while the worker is busy
        assertEquals(
            "seed $seed: offered != dispatched + queueFull + pending",
            s.offered,
            s.dispatched + s.queueFull + s.clearedOnStop + s.pending,
        )
        assertEquals(0L, s.replaced)
      }
      val s = h.scheduler.stats()
      assertEquals(1, s.maxInFlightObserved)
      assertTrue(s.maxPendingObserved <= 3)
      val ids = h.dispatched.map { it.frameId }
      assertTrue("FIFO order violated (seed $seed): $ids", ids.zipWithNext().all { (a, b) -> b > a })
      // drain and stop: every frame released exactly once
      running?.let { h.scheduler.complete(it) }
      while (true) {
        val job = synchronized(h.dispatched) { h.dispatched.getOrNull(seen) } ?: break
        seen++
        h.scheduler.complete(job)
      }
      h.scheduler.stop()
      all.forEach { assertEquals("frame ${it.id} released ${it.releases.get()}x (seed $seed)", 1, it.releases.get()) }
    }
  }

  // L (concurrent). Several producers and one worker: bounds hold, one job at a time, FIFO order,
  // every frame released exactly once.
  @Test
  fun concurrentProducers_singleWorker_boundsAndOrderHold() {
    val producers = 4
    val perProducer = 4000
    val running = AtomicInteger()
    val maxRunning = AtomicInteger()
    val violations = AtomicInteger()
    val frames = java.util.concurrent.ConcurrentLinkedQueue<TestFrame>()
    val handoff = LinkedBlockingQueue<SchedulerJob<TestFrame>>()
    val order = java.util.Collections.synchronizedList(mutableListOf<Long>())
    val scheduler =
        BoundedFifoScheduler<TestFrame>(
            dispatch = {
              maxRunning.accumulateAndGet(running.incrementAndGet()) { a, b -> maxOf(a, b) }
              handoff.put(it)
            },
            discard = { it.releases.incrementAndGet() },
        )
    scheduler.start()
    val done = AtomicBoolean(false)
    val worker = Thread {
      while (!done.get() || handoff.isNotEmpty()) {
        val job = handoff.poll(5, TimeUnit.MILLISECONDS) ?: continue
        order.add(job.frameId)
        Thread.sleep(0, 100_000)
        running.decrementAndGet()
        scheduler.complete(job)
      }
    }
    worker.start()
    val start = CountDownLatch(1)
    val threads =
        List(producers) { p ->
          Thread {
            start.await()
            repeat(perProducer) { i ->
              val f = TestFrame(p * perProducer + i)
              frames.add(f)
              scheduler.offer(f)
              if (scheduler.stats().pending > 3) violations.incrementAndGet()
            }
          }.also { it.start() }
        }
    start.countDown()
    threads.forEach { it.join() }
    val deadline = System.nanoTime() + 5_000_000_000L
    while (System.nanoTime() < deadline) {
      val s = scheduler.stats()
      if (s.inFlight == 0 && s.pending == 0) break
      Thread.sleep(2)
    }
    done.set(true)
    worker.join(5000)
    scheduler.stop()
    val s = scheduler.stats()
    assertEquals(0, violations.get())
    assertEquals(1, maxRunning.get())
    assertEquals(1, s.maxInFlightObserved)
    assertTrue(s.maxPendingObserved <= 3)
    assertEquals((producers * perProducer).toLong(), s.offered)
    assertEquals(s.offered, s.dispatched + s.queueFull + s.clearedOnStop)
    assertTrue("dispatch order must be increasing frame ids", order.zipWithNext().all { (a, b) -> b > a })
    assertEquals(frames.size, frames.count { it.releases.get() == 1 })
  }
}
