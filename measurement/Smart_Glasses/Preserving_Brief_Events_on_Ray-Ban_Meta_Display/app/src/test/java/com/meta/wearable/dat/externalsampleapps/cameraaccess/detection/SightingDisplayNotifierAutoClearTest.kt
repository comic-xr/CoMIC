package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.createCoroutine
import kotlin.coroutines.resume
import kotlin.coroutines.suspendCoroutine
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Auto-clear of the glasses card (Week 4 live-testing finding): cleared afterMs after the LAST successful send,
 * restarted by newer sends, never overlapping a send, cancelled by reset(). A tiny hand-driven scheduler replaces
 * coroutines: launched blocks run when the test steps them, and sleep() parks until the fake clock passes it.
 */
class SightingDisplayNotifierAutoClearTest {

  private class Harness(afterMs: Long = 3000, sendOk: Boolean = true) {
    var nowMs = 0L
    val events = ArrayList<String>()
    private val runnable = ArrayDeque<Continuation<Unit>>()
    private val sleeping = ArrayList<Pair<Long, Continuation<Unit>>>()
    var sendOk = sendOk
    var holdSends = false // when true, a send parks until released (simulates an in-flight send)
    private val heldSends = ArrayList<Continuation<Unit>>()

    val notifier =
        SightingDisplayNotifier(
            gate = RateGate(1_000_000_000L) { nowMs * 1_000_000L },
            isReady = { true },
            send = {
              if (holdSends) suspendCoroutine<Unit> { heldSends.add(it) }
              events.add("send@$nowMs")
              sendOk
            },
            launch = { block -> runnable.add(block.createCoroutine(Continuation(EmptyCoroutineContext) { it.getOrThrow() })) },
            autoClear =
                SightingDisplayNotifier.AutoClear(
                    afterMs = afterMs,
                    clear = { events.add("clear@$nowMs"); true },
                    sleep = { ms -> val due = nowMs + ms; suspendCoroutine<Unit> { sleeping.add(due to it) } },
                ),
        )

    /** Runs everything runnable now, then advances the clock to [toMs], waking sleepers in time order. */
    fun advance(toMs: Long) {
      drain()
      while (true) {
        val next = sleeping.filter { it.first <= toMs }.minByOrNull { it.first } ?: break
        sleeping.remove(next)
        nowMs = next.first
        next.second.resume(Unit)
        drain()
      }
      nowMs = toMs
      drain()
    }

    fun releaseSends() {
      val h = ArrayList(heldSends)
      heldSends.clear()
      h.forEach { it.resume(Unit) }
      drain()
    }

    private fun drain() {
      while (runnable.isNotEmpty()) runnable.removeFirst().resume(Unit)
    }

    fun sight() = notifier.onSighting(1, 1, 0.9f)
  }

  @Test
  fun singleSighting_cardClearedAfterDelay() {
    val h = Harness()
    h.sight()
    h.advance(2999)
    assertEquals(listOf("send@0"), h.events)
    h.advance(3000)
    assertEquals(listOf("send@0", "clear@3000"), h.events)
    assertEquals(1L, h.notifier.stats().cleared)
  }

  @Test
  fun continuedSightings_keepCard_clearThreeSecondsAfterLastUpdate() {
    val h = Harness()
    for (t in 0L..4000L step 250) { h.advance(t); h.sight() } // bottle in view for 4 s
    h.advance(4000) // run the send launched by the last sighting
    val sends = h.events.filter { it.startsWith("send") }
    assertEquals("at most one update per second", listOf("send@0", "send@1000", "send@2000", "send@3000", "send@4000"), sends)
    assertTrue("no clear while sightings continue", h.events.none { it.startsWith("clear") })
    h.advance(6999)
    assertTrue(h.events.none { it.startsWith("clear") })
    h.advance(7000)
    assertEquals("clear@7000", h.events.last()) // 3 s after the last update
    assertEquals(1L, h.notifier.stats().cleared)
  }

  @Test
  fun newSightingAfterClear_isShownAgain() {
    val h = Harness()
    h.sight()
    h.advance(3000) // cleared
    h.advance(5000)
    h.sight()
    h.advance(8000)
    assertEquals(listOf("send@0", "clear@3000", "send@5000", "clear@8000"), h.events)
  }

  @Test
  fun clearNeverOverlapsAnInFlightSend_thatSendSchedulesItsOwnClear() {
    val h = Harness()
    h.sight() // send@0 -> clear due at 3000
    h.advance(2500)
    h.holdSends = true
    h.sight() // send starts at 2500, held in flight
    h.advance(3000) // the clear is due, but a send is in flight: skipped
    assertTrue(h.events.none { it.startsWith("clear") })
    h.holdSends = false
    h.advance(3200)
    h.releaseSends() // send completes at 3200 -> new clear due at 6200
    h.advance(6199)
    assertTrue(h.events.none { it.startsWith("clear") })
    h.advance(6200)
    assertEquals("clear@6200", h.events.last())
  }

  @Test
  fun failedSend_stillSchedulesClear_reset_cancelsPendingClear() {
    // A failed replacement leaves the earlier card on the glasses, so a clear is still scheduled after it.
    val h = Harness()
    h.sight() // send@0 ok
    h.advance(1500)
    h.sendOk = false
    h.sight() // send@1500 fails -> clear due at 4500 (the earlier card must not stay up)
    h.advance(4499)
    assertTrue(h.events.none { it.startsWith("clear") })
    h.advance(4500)
    assertEquals("clear@4500", h.events.last())
    val h2 = Harness()
    h2.sight()
    h2.advance(1000)
    h2.notifier.reset() // new stream: the old card's clear must not fire into the new stream
    h2.advance(5000)
    assertTrue(h2.events.none { it.startsWith("clear") })
  }

  @Test
  fun withoutAutoClear_behaviourIsUnchanged() {
    var sends = 0
    val n = SightingDisplayNotifier(RateGate(1_000_000_000L) { 0L }, { true }, { sends++; true }, { b ->
      b.createCoroutine(Continuation(EmptyCoroutineContext) { it.getOrThrow() }).resume(Unit)
    })
    n.onSighting(1, 1, 0.9f)
    assertEquals(1, sends)
    assertEquals(0L, n.stats().cleared)
  }
}
