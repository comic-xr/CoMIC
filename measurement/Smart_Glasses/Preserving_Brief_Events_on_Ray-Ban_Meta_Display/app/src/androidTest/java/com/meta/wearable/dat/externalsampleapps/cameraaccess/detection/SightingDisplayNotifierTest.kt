// SightingDisplayNotifierTest - rate limit, single in-flight send, coalescing, failure handling
//
// Deterministic (fake clock, controllable send). Shows the bookkeeping only; it does not involve the
// SDK or any glasses.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import androidx.test.ext.junit.runners.AndroidJUnit4
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SightingDisplayNotifierTest {

  private class Rig(var ready: Boolean = true) {
    var now = 0L
    val sendCalls = AtomicInteger()
    val launches = AtomicInteger() // counted synchronously when the notifier starts a send
    var gateOpen = CountDownLatch(0) // send() blocks until this reaches zero
    var result = true
    var throwOnSend = false
    val logs = java.util.concurrent.CopyOnWriteArrayList<String>()
    val notifier =
        SightingDisplayNotifier(
            gate = RateGate(1_000_000_000L) { now },
            isReady = { ready },
            send = {
              sendCalls.incrementAndGet()
              gateOpen.await(5, TimeUnit.SECONDS)
              if (throwOnSend) throw IllegalStateException("boom")
              result
            },
            launch = { block ->
              launches.incrementAndGet()
              Thread { runBlocking { block() } }.start()
            },
            log = { logs.add(it) },
        )

    fun awaitIdle() {
      val end = System.nanoTime() + 3_000_000_000L
      while (System.nanoTime() < end) {
        val s = notifier.stats()
        if (s.sent + s.failed >= launches.get()) return
        Thread.sleep(10)
      }
    }
  }

  @Test
  fun firstSighting_sends_thenRateLimited_untilIntervalPasses() {
    val r = Rig()
    assertTrue(r.notifier.onSighting(1, 1, 0.9f))
    r.awaitIdle()
    r.now += 100_000_000L
    assertFalse("within the interval", r.notifier.onSighting(1, 2, 0.9f))
    r.now += 899_000_000L
    assertFalse("999 ms since the last update", r.notifier.onSighting(1, 3, 0.9f))
    r.now += 1_000_000L
    assertTrue("1000 ms since the last update", r.notifier.onSighting(1, 4, 0.9f))
    r.awaitIdle()
    val s = r.notifier.stats()
    assertEquals(2L, s.sent)
    assertEquals(2L, s.coalescedByRate)
    assertEquals(2, r.sendCalls.get())
  }

  @Test
  fun sightingWhileSendInFlight_isCoalesced_notQueued() {
    val r = Rig()
    r.gateOpen = CountDownLatch(1) // first send stays in flight
    assertTrue(r.notifier.onSighting(1, 1, 0.9f))
    r.now += 2_000_000_000L // rate interval has passed, but the send is still running
    assertFalse(r.notifier.onSighting(1, 2, 0.9f))
    assertEquals(1L, r.notifier.stats().coalescedByBusy)
    r.gateOpen.countDown()
    r.awaitIdle()
    // Nothing was queued: no extra send happens by itself.
    Thread.sleep(200)
    assertEquals(1, r.sendCalls.get())
    // And a later sighting works again.
    assertTrue(r.notifier.onSighting(1, 3, 0.9f))
    r.awaitIdle()
    assertEquals(2, r.sendCalls.get())
  }

  @Test
  fun failedAndThrowingSends_doNotWedgeTheNotifier() {
    val r = Rig()
    r.result = false
    assertTrue(r.notifier.onSighting(1, 1, 0.9f))
    r.awaitIdle()
    r.now += 1_000_000_000L
    r.throwOnSend = true
    assertTrue(r.notifier.onSighting(1, 2, 0.9f))
    r.awaitIdle()
    r.now += 1_000_000_000L
    r.throwOnSend = false
    r.result = true
    assertTrue("busy flag must have been cleared", r.notifier.onSighting(1, 3, 0.9f))
    r.awaitIdle()
    val s = r.notifier.stats()
    assertEquals(1L, s.sent)
    assertEquals(2L, s.failed)
  }

  @Test
  fun notReady_doesNotSend_andDoesNotConsumeTheInterval() {
    val r = Rig(ready = false)
    assertFalse(r.notifier.onSighting(1, 1, 0.9f))
    assertEquals(1L, r.notifier.stats().notReady)
    r.ready = true
    assertTrue("interval must still be free", r.notifier.onSighting(1, 2, 0.9f))
    r.awaitIdle()
  }

  @Test
  fun burstOf1000Sightings_inOneInterval_sendsAtMostOnce() {
    val r = Rig()
    var started = 0
    repeat(1000) {
      r.now += 100_000L // 100 us apart: 100 ms in total
      if (r.notifier.onSighting(1, it.toLong(), 0.9f)) started++
    }
    r.awaitIdle()
    assertEquals(1, started)
    assertEquals(1, r.sendCalls.get())
  }
}
