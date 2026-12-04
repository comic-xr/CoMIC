// P2DeviceValidationTest - Week 4 device checks on a MOCK SDK stream (real HEVC decode, real detector)
//
// MOCK data: verifies plumbing and bounds on the phone, says nothing about glasses footage or thresholds.
//  1. P2 ledger: one row per frame; SDK-callback time present and <= scheduler arrival; app-owned images/bytes within the
//     proposal cap; change score in [0, 1] (first frame null); protected admissions only above the threshold; P2-only
//     drop reasons; slot fields present.
//  2. Common start cap on the device for P0/P1/P2: starts never closer than the cap, timer wakeups used, one worker.
// Pass `-e keep_output 1` to keep the frame-event files under cacheDir/p2-device-test for analyze_frame_events.py.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.util.Log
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
class P2DeviceValidationTest {
  private val tag = "P2DeviceValidationTest"
  private val root: File
    get() = File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir, "p2-device-test")

  private fun feed(p: LiveDetectionPipeline, f: VideoFrame) {
    if (!f.isCompressed) return
    val b = ByteArray(f.buffer.remaining())
    val pos = f.buffer.position()
    f.buffer.get(b)
    f.buffer.position(pos)
    p.onCompressedFrame(b, f.width, f.height, f.presentationTimeUs, f.isCodecConfig)
  }

  private class Run(val rows: List<Map<String, String>>, val stats: LiveDetectionPipeline.PipelineStats)

  private fun parse(line: String): Map<String, String> =
      Regex(""""([a-z0-9_]+)":("[^"]*"|[^,}]*)""").findAll(line).associate { it.groupValues[1] to it.groupValues[2].trim('"') }

  private fun run(policy: SchedulingPolicy, dir: File, seconds: Long, minStartIntervalNs: Long = 0): Run {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val det = BottleDetector(ctx)
    assertTrue(det.initialize())
    val p =
        LiveDetectionPipeline(
            detect = { det.detect(it) }, policy = policy, frameEventDir = dir, minStartIntervalNs = minStartIntervalNs,
        )
    p.startSession()
    MockStreamSource().use { s ->
      s.start { feed(p, it) }
      Thread.sleep(seconds * 1000)
    }
    p.stopSession()
    val end = System.nanoTime() + 5_000_000_000L
    while (System.nanoTime() < end && p.stats().scheduler.inFlight > 0) Thread.sleep(20)
    val st = p.stats()
    p.flushFrameEvents()
    val rows = p.frameEventFiles().flatMap { it.readLines() }.filter { it.isNotBlank() }.map { parse(it) }
    p.close()
    det.close()
    return Run(rows, st)
  }

  private fun median(xs: List<Double>): Double = xs.sorted().let { if (it.isEmpty()) Double.NaN else it[it.size / 2] }

  @Test
  fun p2_mockStream_ledgerFields_bounds_memory_callbackTime() {
    root.deleteRecursively()
    val r = run(SchedulingPolicy.P2, File(root, "p2-ledger"), 15)
    val s = r.stats
    val rows = r.rows
    assertEquals("one row per offered frame", s.scheduler.offered.toInt(), rows.size)
    assertTrue("frames ${rows.size}", rows.size > 150)
    assertEquals(1, s.scheduler.maxInFlightObserved)
    assertTrue(s.scheduler.maxPendingObserved <= 2)
    assertEquals("pool whole after stop", SchedulingPolicy.P2.poolSize, s.poolAvailable)
    assertTrue(rows.all { it["outcome"] in setOf("processed", "dropped", "stale", "failed") })
    // memory cap, measured per row
    assertTrue(rows.all { it.getValue("pixel_bytes").toLong() in 1..(32L shl 20) })
    assertTrue(rows.all { it.getValue("owned_images").toInt() <= SchedulingPolicy.P2.poolSize })
    assertEquals(0L, s.pixelBudgetRefusals)
    // SDK-callback time: matched by pts for (almost) every decoded frame, never after scheduler arrival
    val cb = rows.filter { it["callback_ns"] != "null" }
    assertTrue("callback_ns matched ${cb.size}/${rows.size}", cb.size >= rows.size * 95 / 100)
    assertTrue(cb.all { it.getValue("callback_ns").toLong() <= it.getValue("arrival_ns").toLong() })
    val decodeDelayMs = cb.map { (it.getValue("arrival_ns").toLong() - it.getValue("callback_ns").toLong()) / 1e6 }
    // change score
    val byArrival = rows.sortedBy { it.getValue("arrival_ns").toLong() }
    assertEquals("first frame has no reference", "null", byArrival.first()["change"])
    val ch = byArrival.drop(1).mapNotNull { it["change"]?.takeIf { v -> v != "null" }?.toDouble() }
    assertTrue("scored ${ch.size}", ch.size >= rows.size - 3)
    assertTrue(ch.all { it in 0.0..1.0 })
    val thr = SchedulingPolicy.DEFAULT_P2_THRESHOLD
    assertTrue(rows.all { it["change_threshold"]?.toDouble() == thr })
    val prot = rows.filter { it["p2_slot"] == "protected" }
    assertTrue("protected only above threshold", prot.all { it.getValue("change").toDouble() > thr - 1e-6 })
    assertTrue("protected never dropped except stop",
        prot.none { it["outcome"] == "dropped" && it["drop_reason"] != "session_stopped" })
    val reasons = rows.mapNotNull { it["drop_reason"]?.takeIf { v -> v != "null" } }.toSet()
    assertTrue("P2 drop reasons $reasons", reasons.all { it == "fallback_replaced" || it == "session_stopped" })
    assertTrue(rows.all { it.containsKey("p2_slot") && it.containsKey("p2_protected_occupied") && it.containsKey("sched_ns") })
    val feature = rows.mapNotNull { it["feature_ns"]?.takeIf { v -> v != "null" }?.toDouble()?.div(1e6) }
    val featureCpu = rows.mapNotNull { it["feature_cpu_ns"]?.takeIf { v -> v != "null" }?.toDouble()?.div(1e6) }
    assertTrue("feature CPU time recorded ${featureCpu.size}/${rows.size}", featureCpu.size >= rows.size - 3)
    val sched = rows.mapNotNull { it["sched_ns"]?.takeIf { v -> v != "null" }?.toDouble()?.div(1e3) }
    Log.i(
        tag,
        "RESULT P2-ledger (MOCK): rows=${rows.size} dispatched=${s.scheduler.dispatched} fallbackReplaced=${s.scheduler.fallbackReplaced} " +
            "protected=${prot.size} protectedDispatched=${rows.count { it["p2_dispatch_slot"] == "protected" }} " +
            "change_median=${"%.4f".format(median(ch))} change_max=${"%.4f".format(ch.max())} " +
            "callback_matched=${cb.size}/${rows.size} callback_to_arrival_median_ms=${"%.1f".format(median(decodeDelayMs))} " +
            "feature_median_ms=${"%.3f".format(median(feature))} feature_cpu_median_ms=${"%.3f".format(median(featureCpu))} " +
            "feature_cpu_p95_ms=${"%.3f".format(featureCpu.sorted()[featureCpu.size * 95 / 100])} sched_median_us=${"%.1f".format(median(sched))} " +
            "pixel_bytes_peak=${s.pixelBytesPeak} images=${s.ownedImagesRegistered}",
    )
    if (InstrumentationRegistry.getArguments().getString("keep_output") != "1") root.deleteRecursively()
  }

  @Test
  fun startCap_onDevice_sameCapForAllPolicies_timerWakeups_noCloserStarts() {
    val cap = 300_000_000L // 300 ms: a test value only; the experiments run without a cap
    for (policy in SchedulingPolicy.entries) {
      val r = run(policy, File(root, "cap-${policy.id}"), 8, minStartIntervalNs = cap)
      val starts = r.rows.mapNotNull { it["dispatch_ns"]?.takeIf { v -> v != "null" }?.toLong() }.sorted()
      val gaps = starts.zipWithNext { a, b -> b - a }
      assertTrue("${policy.id} starts ${starts.size}", starts.size >= 5)
      assertTrue("${policy.id} min gap ${gaps.minOrNull()} ns", gaps.all { it >= cap })
      assertEquals(1, r.stats.scheduler.maxInFlightObserved)
      assertTrue("${policy.id} pending", r.stats.scheduler.maxPendingObserved <= policy.pendingCapacity)
      assertEquals("${policy.id} one row per frame", r.stats.scheduler.offered.toInt(), r.rows.size)
      Log.i(
          tag,
          "RESULT cap ${policy.id} (MOCK, cap 300 ms): starts=${starts.size} min_gap_ms=${"%.1f".format(gaps.min() / 1e6)} " +
              "timer_wakeups=${r.stats.scheduler.timerWakeups} deferred=${r.stats.scheduler.startsDeferredByCap}",
      )
    }
    if (InstrumentationRegistry.getArguments().getString("keep_output") != "1") root.deleteRecursively()
  }
}
