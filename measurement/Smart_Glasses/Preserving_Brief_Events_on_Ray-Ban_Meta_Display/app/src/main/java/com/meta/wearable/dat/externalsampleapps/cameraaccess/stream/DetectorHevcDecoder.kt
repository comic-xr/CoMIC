// DetectorHevcDecoder - lean HEVC decoder for the detector path (renders to an ImageReader Surface)
//
// Why not reuse HevcDecoder: measured on the SDK's mock stream, the first video access unit is an IDR
// that starts with an EMPTY NAL (00 00 00 01 00 00 00 01 ...). HevcDecoder reads the NAL header at
// start+3, mistypes that access unit, and only starts decoding at the next IDR. This decoder strips
// leading empty NALs, feeds whole access units, and begins at the first IRAP.
//
// Integrity: the codec can silently produce no output for an input. DecodeIntegrityTracker follows
// every queued input's PTS; outputs decoded after a lost input are marked suspect until the next IRAP
// output, and isSuspect(pts) lets the consumer discard them (see that class for its assumptions).
//
// Threading: feed()/stop() are called from the camera frame thread and never block; creating and
// driving the MediaCodec happens on this class's own thread. The input queue is bounded; on overflow
// the access unit is dropped and non-IRAP input is refused until the next IRAP.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.stream

import android.media.MediaCodec
import android.media.MediaCodecList
import android.media.MediaFormat
import android.util.Log
import android.view.Surface
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class DetectorHevcDecoder(
    private val allowFrameDrop: Boolean = true,
    private val preferHardware: Boolean = false, // CameraViewModel selects the production policy
) {

  companion object {
    private const val TAG = "CameraAccess:DetectorHevc"
    private const val QUEUE_CAPACITY = 30
    private const val MAX_SUSPECT_TRACKED = 64
    // Same exclusion list as HevcDecoder: hardware decoders known to corrupt this stream.
    private val BLOCKED_DECODERS = setOf("OMX.Exynos.hevc.dec", "c2.mtk.hevc.decoder")
  }

  data class Stats(
      val inputsQueued: Long,
      val outputs: Long,
      val droppedBeforeIrap: Long,
      val queueFullDrops: Long,
      val lostInputs: Long,
      val suspectOutputs: Long,
      val reorderSeen: Boolean,
      val codecName: String?,
  )

  private class Au(val data: ByteArray, val ptsUs: Long, val irap: Boolean)

  private val inputsQueued = AtomicLong()
  private val outputs = AtomicLong()
  private val droppedBeforeIrap = AtomicLong()
  private val queueFullDrops = AtomicLong()
  private val suspectOutputs = AtomicLong()
  @Volatile private var lostInputsSnapshot = 0L
  @Volatile private var recentLostSnapshot: List<Pair<Long, Boolean>> = emptyList()
  @Volatile private var reorderSeen = false
  @Volatile private var codecName: String? = null

  private val queue = ArrayBlockingQueue<Au>(QUEUE_CAPACITY)
  @Volatile private var running = false
  private var thread: Thread? = null

  // Written by the camera thread, read by the codec thread after the thread starts.
  @Volatile private var csd: ByteArray? = null
  private var width = 0
  private var height = 0
  private var surface: Surface? = null
  private var started = false // camera-thread state: first IRAP has been accepted
  private var needIrap = true // camera-thread state: refuse non-IRAP input

  // Codec-thread-only state.
  private val tracker = DecodeIntegrityTracker()

  private val suspectLock = Any()
  private val suspectPts = LinkedHashSet<Long>()

  fun start(width: Int, height: Int, surface: Surface) {
    this.width = width
    this.height = height
    this.surface = surface
  }

  fun stats() =
      Stats(
          inputsQueued.get(), outputs.get(), droppedBeforeIrap.get(), queueFullDrops.get(),
          lostInputsSnapshot, suspectOutputs.get(), reorderSeen, codecName,
      )

  /** PTS (us) and IRAP flag of recently lost inputs, for diagnostics. */
  fun recentLost(): List<Pair<Long, Boolean>> = recentLostSnapshot

  /** True (once) if the frame with this PTS was decoded against a wrong reference. */
  fun isSuspect(ptsUs: Long): Boolean = synchronized(suspectLock) { suspectPts.remove(ptsUs) }

  /** Feeds one SDK access unit (Annex B). Never blocks. */
  fun feed(raw: ByteArray, ptsUs: Long) {
    val d = stripLeadingEmptyNals(raw)
    val types = nalTypes(d)
    val hasParams = types.any { it in 32..34 }
    val irap = types.any { it in 16..21 }
    if (hasParams && !irap) {
      csd = d // parameter sets only
      return
    }
    if (types.isEmpty()) return
    if (needIrap && !irap) {
      droppedBeforeIrap.incrementAndGet()
      return
    }
    if (irap) {
      needIrap = false
      if (!started) {
        started = true
        running = true
        thread = Thread({ runCodec() }, "DetectorHevcDecoder").also { it.start() }
      }
    }
    if (!queue.offer(Au(d, ptsUs, irap))) {
      // Dropping an access unit would corrupt everything until the next IRAP, so stop queueing
      // non-IRAP input until one arrives (already-queued earlier units are still valid).
      queueFullDrops.incrementAndGet()
      needIrap = true
    }
  }

  fun stop() {
    running = false
    thread?.join(2000)
    thread = null
    queue.clear()
    synchronized(suspectLock) { suspectPts.clear() }
    started = false
    needIrap = true
    csd = null
  }

  // --- codec thread ---

  private fun runCodec() {
    var codec: MediaCodec? = null
    try {
      val name = pickSoftwareDecoder()
      codecName = name
      val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_HEVC, width, height)
      if (!allowFrameDrop) format.setInteger(MediaFormat.KEY_ALLOW_FRAME_DROP, 0)
      val c = MediaCodec.createByCodecName(name)
      codec = c
      c.configure(format, surface, null, 0)
      c.start()
      csd?.let { feedInput(c, it, 0, MediaCodec.BUFFER_FLAG_CODEC_CONFIG, irap = false, track = false) }
      val info = MediaCodec.BufferInfo()
      while (running) {
        val au = queue.poll(20, TimeUnit.MILLISECONDS)
        if (au != null) {
          feedInput(c, au.data, au.ptsUs, if (au.irap) MediaCodec.BUFFER_FLAG_KEY_FRAME else 0, au.irap, true)
        }
        drain(c, info)
      }
    } catch (t: Throwable) {
      Log.e(TAG, "decoder thread failed: ${t.message}", t)
    } finally {
      try {
        codec?.stop()
      } catch (_: Throwable) {}
      try {
        codec?.release()
      } catch (_: Throwable) {}
      tracker.reset()
    }
  }

  private fun feedInput(c: MediaCodec, d: ByteArray, pts: Long, flags: Int, irap: Boolean, track: Boolean) {
    while (running) {
      val i = c.dequeueInputBuffer(20_000)
      if (i >= 0) {
        val b = c.getInputBuffer(i)!!
        b.clear()
        b.put(d)
        c.queueInputBuffer(i, 0, d.size, pts, flags)
        if (track) {
          inputsQueued.incrementAndGet()
          tracker.onInputQueued(pts, irap)
        }
        return
      }
      drain(c, MediaCodec.BufferInfo()) // free output buffers so the codec can accept input
    }
  }

  private fun drain(c: MediaCodec, info: MediaCodec.BufferInfo) {
    while (true) {
      val o = c.dequeueOutputBuffer(info, 0)
      if (o >= 0) {
        if (info.size > 0) {
          outputs.incrementAndGet()
          account(info.presentationTimeUs) // must run BEFORE rendering: marks suspect PTS first
        }
        c.releaseOutputBuffer(o, info.size > 0)
      } else if (o == MediaCodec.INFO_TRY_AGAIN_LATER) {
        return
      }
      // INFO_OUTPUT_FORMAT_CHANGED / INFO_OUTPUT_BUFFERS_CHANGED: nothing to do for Surface output.
    }
  }

  private fun account(pts: Long) {
    val verdict = tracker.onOutput(pts)
    val suspect = verdict.suspect
    verdict.predecessorPts?.let { markSuspect(it) }
    lostInputsSnapshot = tracker.lostInputs
    if (tracker.recentLost.size != recentLostSnapshot.size) recentLostSnapshot = tracker.recentLost.toList()
    if (tracker.reorderSeen && !reorderSeen) {
      Log.w(TAG, "output PTS went backwards at $pts: loss detection disabled for this session")
    }
    reorderSeen = tracker.reorderSeen
    if (suspect) markSuspect(pts)
  }

  private fun markSuspect(pts: Long) {
    suspectOutputs.incrementAndGet()
    synchronized(suspectLock) {
      suspectPts.add(pts)
      if (suspectPts.size > MAX_SUSPECT_TRACKED) suspectPts.remove(suspectPts.first())
    }
  }

  // --- parsing helpers ---

  /** Drops bytes before the first start code whose NAL header byte is non-zero (empty NALs, junk). */
  private fun stripLeadingEmptyNals(d: ByteArray): ByteArray {
    var i = 0
    while (i + 4 < d.size) {
      if (d[i].toInt() == 0 && d[i + 1].toInt() == 0 && d[i + 2].toInt() == 1 && d[i + 3].toInt() != 0) {
        val start = if (i > 0 && d[i - 1].toInt() == 0) i - 1 else i
        return if (start == 0) d else d.copyOfRange(start, d.size)
      }
      i++
    }
    return d
  }

  /** NAL unit types found in the first part of the access unit (non-empty NALs only). */
  private fun nalTypes(d: ByteArray): List<Int> {
    val out = ArrayList<Int>(8)
    var i = 0
    val limit = minOf(d.size - 4, 4096)
    while (i < limit && out.size < 8) {
      if (d[i].toInt() == 0 && d[i + 1].toInt() == 0 && d[i + 2].toInt() == 1 && d[i + 3].toInt() != 0) {
        out.add((d[i + 3].toInt() and 0x7E) shr 1)
        i += 3
      } else {
        i++
      }
    }
    return out
  }

  private fun pickSoftwareDecoder(): String {
    val mime = MediaFormat.MIMETYPE_VIDEO_HEVC
    val decoders =
        MediaCodecList(MediaCodecList.ALL_CODECS).codecInfos.filter { info ->
          !info.isEncoder &&
              info.name !in BLOCKED_DECODERS &&
              info.supportedTypes.any { it.equals(mime, ignoreCase = true) }
        }
    if (preferHardware) {
      decoders.firstOrNull { it.isHardwareAccelerated && !it.name.contains("secure") }?.let { return it.name }
      Log.w(TAG, "no hardware HEVC decoder available; falling back to software")
    }
    return decoders.firstOrNull { it.isSoftwareOnly }?.name ?: error("no software HEVC decoder")
  }
}
