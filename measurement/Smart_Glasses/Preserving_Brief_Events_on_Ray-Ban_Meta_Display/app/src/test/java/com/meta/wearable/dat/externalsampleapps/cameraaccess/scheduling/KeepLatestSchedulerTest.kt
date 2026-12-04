// KeepLatestSchedulerTest - deterministic tests of the P0 scheduler semantics
//
// These validate scheduler logic only. They say nothing about detector accuracy or behavior under a
// real 24 FPS Ray-Ban stream. Plain JVM unit tests (no device needed): ./gradlew testDebugUnitTest

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerDecision as Decision
import java.util.Random
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class KeepLatestSchedulerTest {

  private class TestFrame(val id: Int) {
    val releases = AtomicInteger()
  }

  /** Scheduler wired to record dispatched jobs, released frames and log lines. */
  private class Harness {
    val dispatched = mutableListOf<SchedulerJob<TestFrame>>()
    val discarded = mutableListOf<TestFrame>()
    val logs = mutableListOf<String>()
    private val clock = AtomicLong()
    val scheduler =
        KeepLatestScheduler<TestFrame>(
            dispatch = { synchronized(dispatched) { dispatched.add(it) } },
            discard = {
              it.releases.incrementAndGet()
              synchronized(discarded) { discarded.add(it) }
            },
            clockNs = { clock.incrementAndGet() },
            log = { synchronized(logs) { logs.add(it) } },
        )
  }

  // A. Idle worker: the frame is dispatched immediately.
  @Test
  fun idleWorker_dispatchesImmediately() {
    val h = Harness()
    h.scheduler.start()
    val f1 = TestFrame(1)
    assertEquals(Decision.DISPATCHED, h.scheduler.offer(f1))
    assertEquals(1, h.dispatched.size)
    assertTrue(h.dispatched[0].frame === f1)
    val s = h.scheduler.stats()
    assertEquals(1, s.inFlight)
    assertEquals(0, s.pending)
    assertEquals(0, h.discarded.size)
  }

  // B. Busy worker, empty pending slot: the frame becomes pending, nothing else is dispatched.
  @Test
  fun busyWorker_emptyPending_becomesPending() {
    val h = Harness()
    h.scheduler.start()
    h.scheduler.offer(TestFrame(1))
    assertEquals(Decision.PENDING, h.scheduler.offer(TestFrame(2)))
    assertEquals(1, h.dispatched.size)
    val s = h.scheduler.stats()
    assertEquals(1, s.inFlight)
    assertEquals(1, s.pending)
    assertEquals(0, s.replaced)
    assertEquals(0, h.discarded.size)
  }

  // C + D. Busy worker, full pending slot: the new frame replaces the older pending frame, the older
  // frame is released, the replacement is counted and logged with reason latest_replaced.
  @Test
  fun busyWorker_fullPending_replacesPending_countedAndLogged() {
    val h = Harness()
    h.scheduler.start()
    val f1 = TestFrame(1)
    val f2 = TestFrame(2)
    val f3 = TestFrame(3)
    h.scheduler.offer(f1)
    h.scheduler.offer(f2)
    assertEquals(Decision.REPLACED_PENDING, h.scheduler.offer(f3))
    assertEquals(listOf(f2), h.discarded)
    val s = h.scheduler.stats()
    assertEquals(1, s.replaced)
    assertEquals(1, s.pending)
    assertEquals(1, h.logs.count { it.contains("event=latest_replaced") })
    val line = h.logs.first { it.contains("event=latest_replaced") }
    assertTrue(line, line.contains("frame=2") && line.contains("replaced_by=3"))
  }

  // E. The in-flight frame is never replaced or released while it is running.
  @Test
  fun inFlightFrame_neverReplacedOrReleased() {
    val h = Harness()
    h.scheduler.start()
    val inFlight = TestFrame(1)
    h.scheduler.offer(inFlight)
    for (i in 2..50) h.scheduler.offer(TestFrame(i))
    assertEquals(0, inFlight.releases.get())
    assertFalse(h.discarded.any { it === inFlight })
    assertEquals(1, h.dispatched.size)
    assertTrue(h.dispatched[0].frame === inFlight)
    assertEquals(48, h.scheduler.stats().replaced) // frames 2..49 replaced; 50 is pending
  }

  // F. After completion the latest pending frame (and only it) is dispatched.
  @Test
  fun afterCompletion_latestPendingIsDispatched() {
    val h = Harness()
    h.scheduler.start()
    val f1 = TestFrame(1)
    val f4 = TestFrame(4)
    h.scheduler.offer(f1)
    h.scheduler.offer(TestFrame(2))
    h.scheduler.offer(TestFrame(3))
    h.scheduler.offer(f4)
    assertTrue(h.scheduler.complete(h.dispatched[0]))
    assertEquals(1, f1.releases.get()) // completed frame released by the scheduler
    assertEquals(2, h.dispatched.size)
    assertTrue(h.dispatched[1].frame === f4)
    val s = h.scheduler.stats()
    assertEquals(1, s.inFlight)
    assertEquals(0, s.pending)
    // Completing the last job leaves the scheduler idle.
    assertTrue(h.scheduler.complete(h.dispatched[1]))
    assertEquals(0, h.scheduler.stats().inFlight)
    assertEquals(0, h.scheduler.stats().pending)
  }

  // G. stop() clears (and releases) the pending frame, rejects later frames, and makes the running
  // job stale without leaking or dispatching anything.
  @Test
  fun stop_clearsPending_rejectsNewFrames_staleCompletion() {
    val h = Harness()
    h.scheduler.start()
    val f1 = TestFrame(1)
    val f2 = TestFrame(2)
    h.scheduler.offer(f1)
    h.scheduler.offer(f2)
    h.scheduler.stop()
    assertEquals(1, f2.releases.get())
    assertEquals(0, h.scheduler.stats().pending)
    assertEquals(1, h.scheduler.stats().clearedOnStop)
    val f3 = TestFrame(3)
    assertEquals(Decision.REJECTED_NOT_RUNNING, h.scheduler.offer(f3))
    assertEquals(1, f3.releases.get())
    // The in-flight job finishes after stop: its result is stale, its frame is released, no dispatch.
    assertFalse(h.scheduler.complete(h.dispatched[0]))
    assertEquals(1, f1.releases.get())
    assertEquals(1, h.dispatched.size)
    assertEquals(0, h.scheduler.stats().inFlight)
  }

  // Old session's result must not be reported current after a new session starts.
  @Test
  fun resultFromOldSession_isStale_afterRestart() {
    val h = Harness()
    val s1 = h.scheduler.start()
    h.scheduler.offer(TestFrame(1))
    val oldJob = h.dispatched[0]
    h.scheduler.stop()
    val s2 = h.scheduler.start()
    assertTrue(s2 != s1)
    // Worker is still busy with the old job, so the new session's frame waits as pending.
    assertEquals(Decision.PENDING, h.scheduler.offer(TestFrame(2)))
    assertFalse(h.scheduler.complete(oldJob)) // stale
    assertEquals(2, h.dispatched.size) // pending frame of the NEW session dispatched
    assertEquals(s2, h.dispatched[1].sessionId)
    assertTrue(h.scheduler.complete(h.dispatched[1]))
  }

  @Test
  fun startWhileActive_releasesPending() {
    val h = Harness()
    h.scheduler.start()
    h.scheduler.offer(TestFrame(1))
    val pendingFrame = TestFrame(2)
    h.scheduler.offer(pendingFrame)
    h.scheduler.start()
    assertEquals(1, pendingFrame.releases.get())
    assertEquals(0, h.scheduler.stats().pending)
  }

  @Test
  fun failingDispatch_doesNotWedgeWorker() {
    val released = mutableListOf<Int>()
    var calls = 0
    val scheduler =
        KeepLatestScheduler<TestFrame>(
            dispatch = {
              calls++
              if (calls == 1) throw IllegalStateException("boom")
            },
            discard = { released.add(it.id) },
        )
    scheduler.start()
    scheduler.offer(TestFrame(1)) // dispatch throws -> job treated as finished
    assertEquals(0, scheduler.stats().inFlight)
    assertEquals(Decision.DISPATCHED, scheduler.offer(TestFrame(2)))
    assertEquals(listOf(1), released)
  }

  // H (sequential). Random arrivals/completions never exceed 1 in-flight + 1 pending, and every
  // offered frame is accounted for exactly once.
  @Test
  fun randomSequences_neverExceedOneInFlightOnePending_andConserveFrames() {
    for (seed in 1L..200L) {
      val rnd = Random(seed)
      val h = Harness()
      h.scheduler.start()
      val all = mutableListOf<TestFrame>()
      var running: SchedulerJob<TestFrame>? = null
      var dispatchedSeen = 0
      repeat(500) {
        if (rnd.nextInt(100) < 70) {
          val f = TestFrame(all.size).also { all.add(it) }
          h.scheduler.offer(f)
        } else if (running != null) {
          h.scheduler.complete(running!!)
          running = null
        }
        // Track the (single) running job from the dispatch list.
        synchronized(h.dispatched) {
          while (dispatchedSeen < h.dispatched.size) {
            assertTrue("two jobs running at once (seed $seed)", running == null)
            running = h.dispatched[dispatchedSeen++]
          }
        }
        val s = h.scheduler.stats()
        assertTrue(s.inFlight <= 1 && s.pending <= 1)
        assertEquals(
            "offered != dispatched+replaced+pending (seed $seed)",
            s.offered,
            s.dispatched + s.replaced + s.clearedOnStop + s.pending,
        )
        // A pending frame can only exist while the worker is busy.
        assertTrue(s.pending == 0 || s.inFlight == 1)
      }
      val s = h.scheduler.stats()
      assertEquals(1, s.maxInFlightObserved)
      assertTrue(s.maxPendingObserved <= 1)
      // Drain, then stop: every frame ends up released exactly once.
      running?.let { h.scheduler.complete(it) }
      while (true) {
        val job = synchronized(h.dispatched) { h.dispatched.getOrNull(dispatchedSeen) } ?: break
        dispatchedSeen++
        h.scheduler.complete(job)
      }
      h.scheduler.stop()
      all.forEach { assertEquals("frame ${it.id} released ${it.releases.get()}x (seed $seed)", 1, it.releases.get()) }
    }
  }

  // H (concurrent). Producers offer frames from several threads while one worker thread completes
  // jobs: bounds hold, exactly one job runs at a time, and every frame is released exactly once.
  @Test
  fun concurrentProducers_singleWorker_boundsHold() {
    val producers = 4
    val perProducer = 5000
    val running = AtomicInteger()
    val maxRunning = AtomicInteger()
    val handoffViolations = AtomicInteger() // recorded here; asserted on the test thread
    val frames = java.util.concurrent.ConcurrentLinkedQueue<TestFrame>()
    val handoff = java.util.concurrent.LinkedBlockingQueue<SchedulerJob<TestFrame>>()
    val scheduler =
        KeepLatestScheduler<TestFrame>(
            dispatch = {
              val now = running.incrementAndGet()
              maxRunning.accumulateAndGet(now) { a, b -> maxOf(a, b) }
              handoff.put(it) // worker thread picks it up; unbounded here only because <=1 job exists
            },
            discard = { it.releases.incrementAndGet() },
        )
    scheduler.start()
    val done = java.util.concurrent.atomic.AtomicBoolean(false)
    val worker =
        Thread {
          while (!done.get() || handoff.isNotEmpty()) {
            val job = handoff.poll(5, java.util.concurrent.TimeUnit.MILLISECONDS) ?: continue
            Thread.sleep(0, 200_000) // ~0.2 ms of "inference"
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
              if (handoff.size > 1) handoffViolations.incrementAndGet()
            }
          }
              .also { it.start() }
        }
    start.countDown()
    threads.forEach { it.join() }
    // Let the worker drain whatever is in flight / pending, then stop.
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
    assertEquals(0, handoffViolations.get())
    assertEquals(1, maxRunning.get())
    assertEquals(1, s.maxInFlightObserved)
    assertTrue(s.maxPendingObserved <= 1)
    assertEquals((producers * perProducer).toLong(), s.offered)
    assertEquals(s.offered, s.dispatched + s.replaced + s.clearedOnStop)
    assertEquals(frames.size, frames.count { it.releases.get() == 1 })
    assertNotNull(frames.peek())
  }
}
