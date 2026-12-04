package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerDecision as Decision
import java.util.Random
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/** P2 change-triggered protected slot: deterministic sequences, ownership and bounds. */
class ChangeTriggeredSchedulerTest {

  /** A frame with a normalized change score; [released] guards exactly-once release and use-after-release. */
  private class F(val id: Int, val change: Double) {
    var released = 0
    var dispatched = 0
  }

  private class Harness(threshold: Double = 0.2, minStartIntervalNs: Long = 0, replaceProtected: Boolean = false) {
    val jobs = ArrayList<SchedulerJob<F>>()
    val releasedOrder = ArrayList<Int>()
    val events = ArrayList<SchedulerEvent<F>>()
    val logs = ArrayList<String>()
    var now = 0L
    val timers = ArrayList<Pair<Long, () -> Unit>>()
    val s =
        ChangeTriggeredScheduler<F>(
            threshold = threshold,
            changeOf = { it.change },
            dispatch = { j ->
              check(j.frame.released == 0) { "dispatched a released frame ${j.frame.id}" }
              j.frame.dispatched++
              jobs.add(j)
            },
            discard = { f ->
              f.released++
              check(f.released == 1) { "double release of ${f.id}" }
              releasedOrder.add(f.id)
            },
            clockNs = { now },
            log = { logs.add(it) },
            observer = { e -> check(e.frame.released == 0) { "event after release for ${e.frame.id}" }; events.add(e) },
            minStartIntervalNs = minStartIntervalNs,
            timer = if (minStartIntervalNs > 0) StartTimer { d, a -> timers.add(Pair(now + d, a)) } else null,
            replaceProtected = replaceProtected,
        )

    fun lastJob() = jobs.last()

    fun completeLast(): Boolean = s.complete(jobs.last())

    fun dispatchedIds() = jobs.map { it.frame.id }

    fun slotOf(id: Int): String? =
        events.lastOrNull {
          it.frame.id == id &&
              (it.kind == SchedulerEvent.Kind.ARRIVAL_PENDING || it.kind == SchedulerEvent.Kind.ARRIVAL_DISPATCHED)
        }?.slot
  }

  private val hi = 0.9 // above the test threshold 0.2
  private val lo = 0.01

  // ---------- admission ----------

  @Test
  fun idleWorker_dispatchesImmediately_slotDirect() {
    val h = Harness()
    h.s.start()
    assertEquals(Decision.DISPATCHED, h.s.offer(F(1, hi)))
    assertEquals(listOf(1), h.dispatchedIds())
    assertEquals("direct", h.slotOf(1))
    assertEquals(0, h.s.stats().pending)
  }

  @Test
  fun firstFrame_withoutScore_entersFallback_notProtected() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo)) // occupies the worker
    // A "first frame" (no reference) carries NaN / NO_PREVIOUS: never protected.
    assertEquals(Decision.PENDING, h.s.offer(F(1, Double.NaN)))
    assertEquals("fallback", h.slotOf(1))
    assertEquals(Decision.FALLBACK_REPLACED, h.s.offer(F(2, -1.0)))
    // -1 (ChangeScorer.NO_PREVIOUS) is also "no score": frame 2 replaces frame 1 in the fallback.
    assertEquals("fallback", h.slotOf(2))
    assertEquals(0L, h.s.stats().protectedAdmitted)
    assertEquals(1L, h.s.stats().fallbackReplaced)
    assertEquals(listOf(1), h.releasedOrder)
  }

  @Test
  fun highChange_withEmptyProtected_entersProtected() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    assertEquals(Decision.PENDING, h.s.offer(F(1, hi)))
    assertEquals("protected", h.slotOf(1))
    assertEquals(1L, h.s.stats().protectedAdmitted)
    assertEquals(1, h.s.stats().pending)
  }

  @Test
  fun occupiedProtected_isNeverOverwritten_extraHighChangeGoesToFallback() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    val p = F(1, hi)
    h.s.offer(p)
    assertEquals(Decision.PENDING, h.s.offer(F(2, hi))) // high change, protected busy -> fallback
    assertEquals("fallback", h.slotOf(2))
    assertEquals(Decision.FALLBACK_REPLACED, h.s.offer(F(3, hi))) // replaces 2, not 1
    assertEquals(listOf(2), h.releasedOrder)
    assertEquals(0, p.released) // protected frame still valid
    assertEquals(2, h.s.stats().pending)
    assertEquals(1L, h.s.stats().protectedAdmitted)
    // The protected frame is the one dispatched first.
    h.completeLast()
    assertEquals(1, h.lastJob().frame.id)
    assertEquals(0, p.released) // in flight now, still owned
    h.completeLast()
    assertEquals(1, p.released) // released after processing
  }

  @Test
  fun recencyVariant_newHighChangeFrameReplacesWaitingProtectedFrame() {
    val h = Harness(replaceProtected = true)
    h.s.start()
    h.s.offer(F(0, lo))
    val old = F(1, hi)
    h.s.offer(old)
    assertEquals(Decision.PROTECTED_REPLACED, h.s.offer(F(2, hi))) // strict P2 would send frame 2 to the fallback slot
    assertEquals("protected", h.slotOf(2))
    assertEquals(listOf(1), h.releasedOrder) // the older protected frame was released exactly once
    assertEquals(1, old.released)
    assertEquals(2, h.s.stats().protectedAdmitted)
    assertEquals(0L, h.s.stats().fallbackReplaced)
    assertEquals(1, h.s.stats().pending)
    assertEquals(
        1,
        h.events.count { it.kind == SchedulerEvent.Kind.DROP_PROTECTED_REPLACED && it.frame.id == 1 && it.slot == "protected" && it.relatedFrameId != 0L },
    )
    h.completeLast()
    assertEquals(2, h.lastJob().frame.id) // the newer frame is served
  }

  @Test
  fun recencyVariant_lowChangeFramesStillUseFallback_andBothSlotsStayBounded() {
    val h = Harness(replaceProtected = true)
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi))
    assertEquals(Decision.PENDING, h.s.offer(F(2, lo)))
    assertEquals("fallback", h.slotOf(2))
    for (i in 3..40) h.s.offer(F(i, if (i % 3 == 0) hi else lo))
    assertEquals(2, h.s.stats().pending)
    assertTrue(h.s.stats().maxPendingObserved <= ChangeTriggeredScheduler.PENDING_CAPACITY)
  }

  @Test
  fun defaultIsStrict_protectedFrameIsNotReplaced() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi))
    assertEquals(Decision.PENDING, h.s.offer(F(2, hi)))
    assertEquals("fallback", h.slotOf(2))
    assertEquals(0, h.events.count { it.kind == SchedulerEvent.Kind.DROP_PROTECTED_REPLACED })
  }

  @Test
  fun ordinaryFrames_replaceFallback_andReleaseOldOne_fallbackNeverExceedsOne() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    for (i in 1..10) {
      val d = h.s.offer(F(i, lo))
      assertEquals(if (i == 1) Decision.PENDING else Decision.FALLBACK_REPLACED, d)
      assertEquals(1, h.s.stats().pending)
    }
    assertEquals((1..9).toList(), h.releasedOrder)
    assertEquals(9L, h.s.stats().fallbackReplaced)
    assertTrue(h.logs.toString(), h.logs.any { "event=fallback_replaced" in it && "frame=2 " in it && "replaced_by=3" in it }) // scheduler ids start at 1: F(1) is frame 2
    assertEquals(1, h.s.stats().maxPendingObserved)
  }

  @Test
  fun thresholdBoundary_isStrictGreaterThan() {
    val h = Harness(threshold = 0.2)
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, 0.2)) // equal: NOT protected
    assertEquals("fallback", h.slotOf(1))
    h.s.offer(F(2, Math.nextUp(0.2))) // just above: protected
    assertEquals("protected", h.slotOf(2))
    assertTrue(ChangeTriggeredScheduler.qualifies(0.2000001, 0.2))
    assertFalse(ChangeTriggeredScheduler.qualifies(0.2, 0.2))
    assertFalse(ChangeTriggeredScheduler.qualifies(Double.NaN, 0.0))
    assertFalse(ChangeTriggeredScheduler.qualifies(-1.0, 0.0))
    assertTrue(ChangeTriggeredScheduler.qualifies(1.0, 0.999))
    assertFalse(ChangeTriggeredScheduler.qualifies(1.0, 1.0)) // threshold 1.0 disables protection
  }

  @Test
  fun invalidThreshold_isRejected() {
    for (t in listOf(-0.1, 1.5, Double.NaN)) {
      try {
        ChangeTriggeredScheduler<Int>(threshold = t, changeOf = { 0.0 }, dispatch = {})
        fail("threshold $t accepted")
      } catch (_: IllegalArgumentException) {}
    }
  }

  // ---------- dispatch ----------

  @Test
  fun protectedOnly_andFallbackOnly_dispatchTheOccupiedSlot() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi)) // protected only
    h.completeLast()
    assertEquals(1, h.lastJob().frame.id)
    h.s.offer(F(2, lo)) // fallback only
    h.completeLast()
    assertEquals(2, h.lastJob().frame.id)
    h.completeLast()
    assertEquals(3, h.jobs.size) // nothing left
    assertEquals(0, h.s.stats().pending)
    assertEquals(0, h.s.stats().inFlight)
  }

  @Test
  fun bothOccupied_beginsWithProtected_thenAlternates() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, lo)) // fallback
    h.s.offer(F(2, hi)) // protected (arrived later than the fallback)
    h.completeLast()
    assertEquals("protected first even though it arrived later", 2, h.lastJob().frame.id)
    // Refill protected while fallback (1) still waits: both occupied again -> fallback's turn.
    h.s.offer(F(3, hi))
    h.completeLast()
    assertEquals(1, h.lastJob().frame.id)
    // Refill fallback: both occupied -> protected's turn.
    h.s.offer(F(4, lo))
    h.completeLast()
    assertEquals(3, h.lastJob().frame.id)
    h.completeLast()
    assertEquals(4, h.lastJob().frame.id)
    assertEquals(listOf(0, 2, 1, 3, 4), h.dispatchedIds())
    val dispatchSlots = h.events.filter { it.kind == SchedulerEvent.Kind.DISPATCH_FROM_QUEUE }.map { it.slot }
    assertEquals(listOf("protected", "fallback", "protected", "fallback"), dispatchSlots)
  }

  @Test
  fun alternationFollowsLastQueuedDispatch_afterSingleSlotDispatch() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi)) // protected only
    h.completeLast() // dispatches 1 (protected)
    h.s.offer(F(2, hi)) // protected
    h.s.offer(F(3, lo)) // fallback
    h.completeLast() // both occupied, last queued dispatch was protected -> fallback
    assertEquals(3, h.lastJob().frame.id)
  }

  @Test
  fun alternationResetsOnNewSession_startsWithProtectedAgain() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi))
    h.completeLast() // last queued dispatch: protected
    h.s.start() // new session (job for frame 1 becomes stale)
    h.completeLast() // stale completion frees the worker; nothing pending in new session
    h.s.offer(F(10, lo)) // dispatched direct
    h.s.offer(F(11, lo)) // fallback
    h.s.offer(F(12, hi)) // protected
    h.completeLast()
    assertEquals(12, h.lastJob().frame.id)
  }

  @Test
  fun neverMoreThanOneInFlight_noDoubleDispatch() {
    val h = Harness()
    h.s.start()
    repeat(50) { h.s.offer(F(it, if (it % 3 == 0) hi else lo)) }
    assertEquals(1, h.jobs.size)
    assertEquals(1, h.s.stats().maxInFlightObserved)
    while (h.s.stats().inFlight > 0) h.completeLast()
    assertTrue(h.jobs.all { it.frame.dispatched == 1 })
    assertEquals(h.jobs.map { it.frame.id }.toSet().size, h.jobs.size)
  }

  // ---------- failure, stop, restart ----------

  @Test
  fun failingDispatch_releasesFrame_resetsWorker_pendingContinues() {
    val released = ArrayList<Int>()
    var fail = true
    val dispatched = ArrayList<SchedulerJob<F>>()
    lateinit var s: ChangeTriggeredScheduler<F>
    s =
        ChangeTriggeredScheduler(
            threshold = 0.2, changeOf = { it.change },
            dispatch = { j -> if (fail) { fail = false; throw IllegalStateException("boom") } else dispatched.add(j) },
            discard = { released.add(it.id) },
        )
    s.start()
    s.offer(F(1, lo)) // dispatch throws -> treated as finished and released
    assertEquals(listOf(1), released)
    assertEquals(0, s.stats().inFlight)
    s.offer(F(2, hi))
    assertEquals(listOf(2), dispatched.map { it.frame.id })
  }

  @Test
  fun workerFailure_completeReleasesFrame_andDispatchesNext() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi))
    h.s.offer(F(2, lo))
    // The pipeline calls complete() on the same path for failed inference.
    assertTrue(h.completeLast())
    assertEquals(listOf(0), h.releasedOrder)
    assertEquals(1, h.lastJob().frame.id)
    assertEquals(1, h.s.stats().inFlight)
  }

  @Test
  fun stop_releasesBothSlots_rejectsNew_staleCompletion() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi))
    h.s.offer(F(2, lo))
    h.s.stop()
    assertEquals(listOf(1, 2).sorted(), h.releasedOrder.sorted())
    assertEquals(0, h.s.stats().pending)
    assertEquals(Decision.REJECTED_NOT_RUNNING, h.s.offer(F(3, hi)))
    assertFalse("in-flight job of a stopped session is stale", h.completeLast())
    assertEquals(4, h.releasedOrder.size) // 1, 2, 3, then 0 after completion
    assertEquals(1, h.jobs.size) // nothing dispatched after stop
    val cleared = h.events.filter { it.kind == SchedulerEvent.Kind.CLEARED_ON_STOP }.map { it.frame.id }.sorted()
    assertEquals(listOf(1, 2), cleared)
  }

  @Test
  fun restart_isolatesSessions_noOldFrameDispatchedInNewSession() {
    val h = Harness()
    val s1 = h.s.start()
    h.s.offer(F(0, lo))
    h.s.offer(F(1, hi))
    val s2 = h.s.start()
    assertTrue(s2 > s1)
    assertEquals(listOf(1), h.releasedOrder) // retained frame of session 1 released
    assertFalse(h.completeLast()) // job 0 is stale
    h.s.offer(F(5, lo))
    assertEquals(s2, h.lastJob().sessionId)
    assertEquals(5, h.lastJob().frame.id)
    assertEquals(0L, h.s.stats().protectedAdmitted) // per-session counters
  }

  // ---------- randomized bounds / conservation ----------

  @Test
  fun randomSequences_boundsConservationExactlyOnceRelease_protectedHeldUntilDispatch() {
    val rnd = Random(692)
    repeat(300) { round ->
      val h = Harness(threshold = 0.3)
      h.s.start()
      val offered = ArrayList<F>()
      var protectedHeld: F? = null
      repeat(rnd.nextInt(80) + 1) { i ->
        when (rnd.nextInt(10)) {
          in 0..5 -> {
            val f = F(i, if (rnd.nextInt(4) == 0) Double.NaN else rnd.nextDouble())
            offered.add(f)
            h.s.offer(f)
            if (h.slotOf(f.id) == "protected") protectedHeld = f
          }
          in 6..8 -> if (h.s.stats().inFlight > 0) {
            h.completeLast()
            if (protectedHeld != null && h.lastJob().frame === protectedHeld) protectedHeld = null
          }
          else -> if (rnd.nextInt(5) == 0) { h.s.stop(); h.s.start(); protectedHeld = null }
        }
        val st = h.s.stats()
        assertTrue("round $round pending ${st.pending}", st.pending <= 2)
        assertTrue(st.inFlight <= 1)
        protectedHeld?.let { assertEquals("protected frame released before dispatch (round $round)", 0, it.released) }
      }
      h.s.stop()
      while (h.s.stats().inFlight > 0) h.completeLast()
      // Every offered frame released exactly once (checked in discard), none lost.
      assertEquals("round $round", offered.size, h.releasedOrder.size)
      assertTrue(offered.all { it.released == 1 })
      assertTrue(offered.all { it.dispatched <= 1 })
      assertTrue(h.s.stats().maxPendingObserved <= 2)
    }
  }

  @Test
  fun concurrentProducers_singleWorker_boundsHold() {
    val work = LinkedBlockingQueue<SchedulerJob<F>>()
    val released = AtomicInteger()
    val s =
        ChangeTriggeredScheduler<F>(
            threshold = 0.5, changeOf = { it.change }, dispatch = { work.add(it) }, discard = { released.incrementAndGet() },
        )
    s.start()
    val n = 4
    val per = 2000
    val done = CountDownLatch(n)
    repeat(n) { t ->
      Thread {
        val r = Random(t.toLong())
        repeat(per) { s.offer(F(t * per + it, r.nextDouble())) }
        done.countDown()
      }.start()
    }
    val worker = Thread {
      while (true) {
        val j = work.poll(200, TimeUnit.MILLISECONDS) ?: if (done.count == 0L) break else continue
        s.complete(j)
      }
    }
    worker.start()
    assertTrue(done.await(20, TimeUnit.SECONDS))
    worker.join(20_000)
    while (true) { val j = work.poll() ?: break; s.complete(j) }
    val st = s.stats()
    assertTrue(st.maxPendingObserved <= 2)
    assertEquals(1, st.maxInFlightObserved)
    s.stop()
    assertEquals(n * per, released.get())
  }

  // ---------- common start cap (timer wakeup) ----------

  @Test
  fun startCap_defersStart_armsTimer_andWakeupDispatches() {
    val h = Harness(minStartIntervalNs = 200)
    h.s.start()
    h.now = 0
    h.s.offer(F(0, lo)) // first start allowed
    h.now = 50
    h.completeLast() // worker free at 50 but nothing pending
    h.s.offer(F(1, hi)) // idle but cap not ready until 200 -> protected slot + timer
    assertEquals(1, h.jobs.size)
    assertEquals("protected", h.slotOf(1))
    assertEquals(1, h.timers.size)
    assertEquals(200L, h.timers[0].first)
    h.s.offer(F(2, lo)) // still deferred, timer not re-armed
    assertEquals(1, h.timers.size)
    h.now = 200
    h.timers.removeAt(0).second()
    assertEquals(listOf(0, 1), h.dispatchedIds()) // protected first
    assertEquals(200L, h.lastJob().dispatchNs)
    assertEquals(1L, h.s.stats().timerWakeups)
    h.now = 260
    h.completeLast() // cap not ready until 400 -> timer
    assertEquals(400L, h.timers.single().first)
    h.now = 400
    h.timers.removeAt(0).second()
    assertEquals(listOf(0, 1, 2), h.dispatchedIds())
    // Starts were never closer than the cap.
    val starts = h.jobs.map { it.dispatchNs }
    assertTrue(starts.zipWithNext().all { (a, b) -> b - a >= 200 })
  }

  @Test
  fun startCap_staleTimerFromOldSession_doesNotStrandNewSession() {
    val h = Harness(minStartIntervalNs = 100)
    h.s.start()
    h.s.offer(F(0, lo))
    h.now = 10
    h.completeLast()
    h.s.offer(F(1, lo)) // deferred, timer armed for 100
    h.s.start() // new session; frame 1 released
    h.s.offer(F(2, lo)) // still before 100: deferred; the armed flag is still set by the old timer
    h.now = 100
    h.timers.removeAt(0).second() // old timer fires and serves the new session
    assertEquals(listOf(0, 2), h.dispatchedIds())
  }

  @Test
  fun startCap_offByDefault_noTimerNeeded() {
    val h = Harness()
    h.s.start()
    h.s.offer(F(0, lo))
    h.completeLast()
    h.s.offer(F(1, lo))
    assertEquals(listOf(0, 1), h.dispatchedIds())
    assertTrue(h.timers.isEmpty())
    assertNull(h.logs.firstOrNull { "timer_armed" in it })
  }
}
