// DecodeIntegrityTracker - detects inputs a decoder swallowed without producing output
//
// Pure logic (no MediaCodec) so it can be tested deterministically. Inputs are registered in decode
// order; when an output arrives, any earlier input that never produced one is counted as lost, and
// every output after a loss is flagged suspect (decoded against a wrong reference) until an IRAP
// output arrives. The output just BEFORE a loss is flagged too: on the mock stream that frame was
// repeatedly found partly degraded (3 of 3 observed losses), so the verdict names it. Assumes outputs follow input order; if an output PTS ever goes backwards
// (reordering), detection is disabled for the rest of the session because lost and merely-reordered
// inputs can no longer be told apart. Not thread-safe: use from one thread.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.stream

import java.util.ArrayDeque

class DecodeIntegrityTracker {

  private class Rec(val ptsUs: Long, val irap: Boolean)

  private val pending = ArrayDeque<Rec>()
  private var corrupt = false
  private var lastOutputPts = Long.MIN_VALUE
  private var previousOutputPts: Long? = null

  var lostInputs = 0L
    private set

  /** PTS and IRAP flag of the most recent lost inputs (bounded; for diagnostics). */
  val recentLost = ArrayDeque<Pair<Long, Boolean>>()

  var reorderSeen = false
    private set

  fun onInputQueued(ptsUs: Long, irap: Boolean) {
    pending.addLast(Rec(ptsUs, irap))
  }

  /**
   * Result of registering one output. [suspect] says whether that frame itself must be dropped;
   * [predecessorPts], when set, is the previous output, which must also be dropped because a loss
   * was detected right after it.
   */
  data class Verdict(val suspect: Boolean, val predecessorPts: Long? = null)

  fun onOutput(ptsUs: Long): Verdict {
    if (ptsUs < lastOutputPts) reorderSeen = true
    lastOutputPts = maxOf(lastOutputPts, ptsUs)
    val match = pending.firstOrNull { it.ptsUs == ptsUs } ?: return Verdict(false) // unknown PTS
    if (reorderSeen) {
      pending.remove(match)
      previousOutputPts = ptsUs
      return Verdict(false)
    }
    var lossNow = false
    while (true) {
      val head = pending.peekFirst() ?: break
      pending.removeFirst()
      if (head === match) break
      lostInputs++ // an earlier input produced no output
      lossNow = true
      recentLost.addLast(Pair(head.ptsUs, head.irap))
      if (recentLost.size > 200) recentLost.removeFirst()
      corrupt = true
    }
    val predecessor = if (lossNow) previousOutputPts else null
    previousOutputPts = ptsUs
    if (match.irap) {
      corrupt = false
      return Verdict(false, predecessor)
    }
    return Verdict(corrupt, predecessor)
  }

  fun reset() {
    pending.clear()
    corrupt = false
    lastOutputPts = Long.MIN_VALUE
    previousOutputPts = null
  }
}
