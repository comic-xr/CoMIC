// RateGate - leading-edge rate limiter with no queue and no timer
//
// tryPass() returns true at most once per [minIntervalNs] (monotonic clock). Calls inside the
// interval are rejected (coalesced) rather than remembered, so there is no pending state at all.
// Used to keep repeated detections from flooding the glasses display.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

class RateGate(
    private val minIntervalNs: Long,
    private val clockNs: () -> Long = System::nanoTime,
) {
  private val lock = Any()
  private var last = 0L
  private var hasPassed = false

  fun tryPass(): Boolean =
      synchronized(lock) {
        val now = clockNs()
        if (!hasPassed || now - last >= minIntervalNs) {
          hasPassed = true
          last = now
          true
        } else {
          false
        }
      }

  fun reset() =
      synchronized(lock) {
        hasPassed = false
        last = 0L
      }
}
