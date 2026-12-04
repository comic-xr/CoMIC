// ChangeObserverMockTest - the opt-in change-score observer, end to end on a MOCK SDK stream
//
// MOCK data: checks plumbing only (rows carry change_score + size when enabled, nothing extra when disabled, the
// scheduler is unaffected). Says nothing about glasses footage or thresholds.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.camera.types.VideoFrame
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockStreamSource
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ChangeObserverMockTest {

  private fun feed(p: LiveDetectionPipeline, f: VideoFrame) {
    if (!f.isCompressed) return
    val b = ByteArray(f.buffer.remaining())
    val pos = f.buffer.position()
    f.buffer.get(b)
    f.buffer.position(pos)
    p.onCompressedFrame(b, f.width, f.height, f.presentationTimeUs, f.isCodecConfig)
  }

  private fun run(logChange: Boolean, dir: File): List<String> {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val det = BottleDetector(ctx)
    assertTrue(det.initialize())
    val p = LiveDetectionPipeline(detect = { det.detect(it) }, policy = SchedulingPolicy.P1, frameEventDir = dir, logChangeScore = logChange)
    p.startSession()
    MockStreamSource().use { s ->
      s.start { feed(p, it) }
      Thread.sleep(10_000)
    }
    p.stopSession()
    val end = System.nanoTime() + 5_000_000_000L
    while (System.nanoTime() < end && p.stats().scheduler.inFlight > 0) Thread.sleep(20)
    val st = p.stats()
    p.flushFrameEvents()
    val rows = p.frameEventFiles().flatMap { it.readLines() }
    p.close()
    det.close()
    assertEquals("one detector worker", 1, st.scheduler.maxInFlightObserved)
    assertTrue("pending bounded", st.scheduler.maxPendingObserved <= 3)
    assertEquals("one row per offered frame", st.scheduler.offered.toInt(), rows.size)
    return rows
  }

  @Test
  fun enabled_rowsCarryScoreAndSize_disabled_rowsDoNot() {
    val root = File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir, "change-observer-test").also { it.deleteRecursively() }
    val on = run(true, File(root, "on"))
    val off = run(false, File(root, "off"))
    assertTrue("frames ${on.size}", on.size > 100)
    assertTrue("no change keys when disabled", off.none { it.contains("change_score") || it.contains("\"w\":") })
    val scores = on.mapNotNull { Regex(""""change_score":([0-9.]+)""").find(it)?.groupValues?.get(1)?.toDouble() }
    assertTrue("rows with a score ${scores.size} of ${on.size}", scores.size >= on.size - 3) // first frame(s) have none
    assertTrue(on.all { it.contains("\"w\":") && it.contains("\"h\":") })
    assertTrue("scores in range", scores.all { it in 0.0..255.0 })
    assertTrue("mock video moves, so some scores are non-zero", scores.any { it > 0.0 })
    val s = scores.sorted()
    android.util.Log.i("ChangeObserverMockTest", "mock scores n=${s.size} min=${s.first()} median=${s[s.size / 2]} max=${s.last()}")
    if (InstrumentationRegistry.getArguments().getString("keep_output") != "1") root.deleteRecursively()
  }
}
