// SightingDisplayNotifier - bounded, non-blocking glasses update for a detected sighting
//
// Recognition is already logged by the caller before this runs. This class only decides whether a
// display update is sent: at most one per RateGate interval, and never while a previous send is
// still in flight. Sightings that do not pass are coalesced (counted, not queued), so there is no
// display backlog and the detector worker never waits for the glasses.
//
// Optional auto-clear (Week 4, live-testing finding): the glasses keep the last content until it is
// replaced, so a card that is never cleared hides later sightings. With [autoClear], the card is
// cleared [AutoClear.afterMs] after the LAST successful send; a newer send restarts the wait, so the
// card stays while sightings keep coming and disappears shortly after they stop. A clear uses the same
// single in-flight slot as sends (never overlaps one) and is skipped if a send is in progress (that send
// schedules its own clear, also when it fails). Identical for every policy.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

class SightingDisplayNotifier(
    private val gate: RateGate,
    private val isReady: () -> Boolean,
    private val send: suspend () -> Boolean,
    private val launch: (suspend () -> Unit) -> Unit,
    private val log: (String) -> Unit = {},
    private val autoClear: AutoClear? = null,
) {
  /** Clear the card [afterMs] after the last successful send. [sleep] suspends (coroutine delay in the app). */
  class AutoClear(val afterMs: Long, val clear: suspend () -> Boolean, val sleep: suspend (Long) -> Unit)

  private val busy = AtomicBoolean(false)
  private val generation = AtomicLong() // bumped on every successful send and on reset(); stale clears skip
  private val cleared = AtomicLong()
  private val clearFailed = AtomicLong()
  private val sent = AtomicLong()
  private val failed = AtomicLong()
  private val coalescedByRate = AtomicLong()
  private val coalescedByBusy = AtomicLong()
  private val notReady = AtomicLong()

  data class Stats(
      val sent: Long,
      val failed: Long,
      val coalescedByRate: Long,
      val coalescedByBusy: Long,
      val notReady: Long,
      val cleared: Long = 0,
      val clearFailed: Long = 0,
  )

  fun stats() =
      Stats(
          sent.get(), failed.get(), coalescedByRate.get(), coalescedByBusy.get(), notReady.get(),
          cleared.get(), clearFailed.get(),
      )

  fun reset() {
    gate.reset()
    generation.incrementAndGet() // cancels any pending clear from an earlier stream
  }

  /** Called from any thread. Returns true if an update was started. */
  fun onSighting(session: Long, frameSeq: Long, confidence: Float): Boolean {
    if (!isReady()) {
      notReady.incrementAndGet()
      return false // does not consume the rate interval
    }
    // Claim the single in-flight slot first so a sighting dropped for being busy does not consume
    // the rate interval; the interval is only used up when a send actually starts.
    if (!busy.compareAndSet(false, true)) {
      coalescedByBusy.incrementAndGet()
      return false
    }
    if (!gate.tryPass()) {
      busy.set(false)
      coalescedByRate.incrementAndGet()
      return false
    }
    log(
        "live event=display_update session=$session frame_seq=$frameSeq " +
            "confidence=${"%.3f".format(confidence)}"
    )
    launch {
      var ok = false
      try {
        ok = send()
      } catch (t: Throwable) {
        log("live event=display_update_error error=$t")
      } finally {
        busy.set(false) // free the slot first, then account for the result
      }
      if (ok) {
        sent.incrementAndGet()
        scheduleClear()
      } else {
        failed.incrementAndGet()
        // An earlier card may still be on the glasses: a failed replacement must not leave it there forever.
        scheduleClear()
      }
    }
    return true
  }

  private fun scheduleClear() {
    val ac = autoClear ?: return
    val g = generation.incrementAndGet()
    launch {
      ac.sleep(ac.afterMs)
      if (generation.get() != g) return@launch // a newer card was sent (or reset): its clear will handle it
      if (!busy.compareAndSet(false, true)) return@launch // a send is in flight; it schedules its own clear
      try {
        if (generation.get() != g) return@launch
        val ok =
            try {
              ac.clear()
            } catch (t: Throwable) {
              log("live event=display_clear_error error=$t")
              false
            }
        if (ok) cleared.incrementAndGet() else clearFailed.incrementAndGet()
        log("live event=display_cleared ok=$ok after_ms=${ac.afterMs}")
      } finally {
        busy.set(false)
      }
    }
  }
}
