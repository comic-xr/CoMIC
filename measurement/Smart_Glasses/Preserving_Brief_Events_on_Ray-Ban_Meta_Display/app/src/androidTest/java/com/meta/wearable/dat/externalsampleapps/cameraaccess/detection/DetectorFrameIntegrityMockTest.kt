// DetectorFrameIntegrityMockTest - every frame handed to the detector must be an intact decode
//
// Runs the production DetectorFrameDecoder repeatedly on a MOCK SDK stream (a MockDeviceKit device
// playing a bundled file) and compares each delivered frame, after YUV->ARGB conversion, with the
// platform's reference decode of the same source file at the same PTS. The codec is known to drop
// inputs occasionally (then later frames decode against a wrong reference until the next IDR), so
// the decoder gates such frames; this test requires that none reaches the consumer. It does NOT
// show how often loss occurs on the live Ray-Ban stream.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Bitmap
import android.media.MediaMetadataRetriever
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockStreamSource
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.DetectorFrameDecoder
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DetectorFrameIntegrityMockTest {

  private companion object {
    const val TAG = "FrameIntegrityMockTest"
    const val SESSIONS = 5
    const val FRAMES_PER_SESSION = 45
    const val MAX_MEAN_ABS_DIFF = 2.0
  }

  private fun meanAbsDiff(a: Bitmap, b: Bitmap): Double {
    require(a.width == b.width && a.height == b.height) { "size mismatch" }
    val n = a.width * a.height
    val pa = IntArray(n)
    val pb = IntArray(n)
    a.getPixels(pa, 0, a.width, 0, 0, a.width, a.height)
    b.getPixels(pb, 0, b.width, 0, 0, b.width, b.height)
    var s = 0L
    for (i in 0 until n) {
      s += abs(((pa[i] shr 16) and 255) - ((pb[i] shr 16) and 255))
      s += abs(((pa[i] shr 8) and 255) - ((pb[i] shr 8) and 255))
      s += abs((pa[i] and 255) - (pb[i] and 255))
    }
    return s.toDouble() / (3.0 * n)
  }

  @Test
  fun deliveredFrames_areIntact_acrossRepeatedSessions() {
    val retriever = MediaMetadataRetriever()
    retriever.setDataSource(
        File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir, "plant.mp4").absolutePath
    )
    val conv = YuvToBitmapConverter()
    var totalFrames = 0
    var totalLost = 0L
    var totalSuspect = 0L
    val summary = StringBuilder()
    try {
      repeat(SESSIONS) { session ->
        val pool = OwnedYuvFrame.Pool(FRAMES_PER_SESSION + 4)
        val captured = CopyOnWriteArrayList<OwnedYuvFrame>()
        val fedPts = CopyOnWriteArrayList<Long>() // PTS of payload frames actually fed to the decoder
        val decoder =
            DetectorFrameDecoder(pool) { f ->
              if (captured.size < FRAMES_PER_SESSION) captured.add(f) else pool.release(f)
            }
        // Fresh mock source per session: the first access unit (with its leading empty NAL) is
        // part of what is being exercised.
        MockStreamSource().use { source ->
          source.start { f ->
            if (!f.isCompressed) return@start
            if (!decoder.isStarted) decoder.start(f.width, f.height)
            val bytes = ByteArray(f.buffer.remaining())
            val pos = f.buffer.position()
            f.buffer.get(bytes)
            f.buffer.position(pos)
            if (!f.isCodecConfig) fedPts.add(f.presentationTimeUs)
            decoder.feed(bytes, f.presentationTimeUs)
          }
          val deadline = System.nanoTime() + 15_000_000_000L
          while (captured.size < FRAMES_PER_SESSION && System.nanoTime() < deadline) Thread.sleep(50)
        }
        val lostList = decoder.recentLostForTest()
        decoder.stop()
        val stats = decoder.stats()
        val core = stats.core!!
        assertTrue("session $session delivered only ${captured.size} frames", captured.size >= FRAMES_PER_SESSION)

        var worst = 0.0
        var worstPts = -1L
        val bad = ArrayList<String>()
        for (frame in captured) {
          val ref =
              retriever.getFrameAtTime(frame.presentationTimeUs, MediaMetadataRetriever.OPTION_CLOSEST)
                  ?: error("no reference at ${frame.presentationTimeUs}")
          val e = meanAbsDiff(conv.convert(frame), ref)
          if (e >= MAX_MEAN_ABS_DIFF) {
            // Is it the right picture under the wrong label? Compare against neighbouring frames.
            val converted = conv.convert(frame)
            val near = (-4..4).filter { it != 0 }.joinToString(",") { k ->
              val t = frame.presentationTimeUs + k * 33_333L
              val r2 = retriever.getFrameAtTime(maxOf(t, 0L), MediaMetadataRetriever.OPTION_CLOSEST)
              if (r2 == null) "$k:n/a" else "$k:${"%.1f".format(meanAbsDiff(converted, r2))}"
            }
            bad.add("${frame.presentationTimeUs / 1000}ms:${"%.1f".format(e)} [errVsRefAtOffsetFrames $near]")
          }
          if (e > worst) {
            worst = e
            worstPts = frame.presentationTimeUs
          }
        }
        if (bad.isNotEmpty()) {
          val gaps = fedPts.zipWithNext().filter { (a, b) -> b - a > 45_000 }.map { "${it.first / 1000}->${it.second / 1000}ms" }
          Log.w(TAG, "session $session BAD frames=$bad codecLost=${lostList.map { "${it.first / 1000}${if (it.second) "(IRAP)" else ""}" }} " +
              "feedGaps(>45ms)=$gaps fed=${fedPts.size} codecInputs=${core.inputsQueued} codecOutputs=${core.outputs}")
        }
        summary.append(
            "s$session: firstPts_ms=${captured.first().presentationTimeUs / 1000} worstErr=${"%.2f".format(worst)}@${worstPts / 1000}ms " +
                "lostInputs=${core.lostInputs} suspectDropped=${stats.suspectDropped} " +
                "droppedBeforeIrap=${core.droppedBeforeIrap} codecOutputs=${core.outputs} " +
                "reorderSeen=${core.reorderSeen} codec=${core.codecName}\n"
        )
        totalFrames += captured.size
        totalLost += core.lostInputs
        totalSuspect += stats.suspectDropped
        assertTrue("session $session: delivered frame at ${worstPts / 1000} ms differs by $worst", worst < MAX_MEAN_ABS_DIFF)
        assertEquals("every acquired Image closed", stats.imagesAcquired, stats.imagesClosed)
        captured.forEach { pool.release(it) }
        assertEquals("pool whole", FRAMES_PER_SESSION + 4, pool.available)
      }
    } finally {
      retriever.release()
      Log.i(TAG, "MOCK stream, $SESSIONS sessions x $FRAMES_PER_SESSION frames: delivered=$totalFrames " +
          "codecLostInputs=$totalLost suspectFramesGated=$totalSuspect\n$summary")
    }
  }
}
