// DeterministicInputMockTest - the pre-decoded replay path gives identical scheduler input every run
//
// SYNTHETIC seeded images (no dataset, no bottles; labels here only exercise the plumbing). Runs the
// SAME workload under P0, P0, P1, P1 with fresh pipelines and the real detector, and requires the
// scheduler-entering sequence (indices, pts, scheduled offsets, pixel CRCs) to be byte-identical in all
// four runs. Which frames each policy PROCESSES may differ (timing dependent) and is not asserted equal.
// Pass `-e keep_output 1` to keep the outputs for inspection with run-as.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.BuildConfig
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.DecodedReplayRunner
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.DecodedWorkload
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.I420
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.RgbToI420
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.WorkloadSegment
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.io.File
import java.util.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DeterministicInputMockTest {

  private fun syntheticImage(seed: Long): I420 {
    val rnd = Random(seed)
    val w = 640
    val h = 480
    val px = IntArray(w * h) { (0xFF shl 24) or (40 shl 16) or (60 shl 8) or 80 }
    repeat(12) {
      val x0 = rnd.nextInt(w - 80)
      val y0 = rnd.nextInt(h - 80)
      val c = (0xFF shl 24) or rnd.nextInt(0xFFFFFF)
      for (y in y0 until y0 + 20 + rnd.nextInt(60)) for (x in x0 until x0 + 20 + rnd.nextInt(60)) px[y * w + x] = c
    }
    return RgbToI420.convert(px, w, h)
  }

  private fun stripLateness(file: File): List<String> =
      file.readLines().map { it.replace(Regex(""","lateness_ns":\d+"""), "") }

  @Test
  fun sameWorkload_identicalSchedulerInput_acrossP0P0P1P1() {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val root = File(ctx.cacheDir, "deterministic-input-test").also { it.deleteRecursively() }
    val images = mapOf("synth-bg" to syntheticImage(1), "synth-a" to syntheticImage(2), "synth-b" to syntheticImage(3))
    val workload =
        DecodedWorkload.build(
            listOf(
                WorkloadSegment("synth-bg", false, 48),
                WorkloadSegment("synth-a", true, DecodedWorkload.framesFor(0.5)),
                WorkloadSegment("synth-bg", false, 48),
                WorkloadSegment("synth-b", true, DecodedWorkload.framesFor(1.5)),
                WorkloadSegment("synth-bg", false, 48),
            )
        )
    val detector = BottleDetector(ctx)
    assertTrue("detector init", detector.initialize())
    val inputs = ArrayList<List<String>>()
    val enteredPts = ArrayList<List<Long>>()
    val order =
        listOf(SchedulingPolicy.P0, SchedulingPolicy.P0, SchedulingPolicy.P1, SchedulingPolicy.P1, SchedulingPolicy.P2, SchedulingPolicy.P2)
    val p2Changes = ArrayList<List<String>>() // per P2 run: normalized change per frame, in pts order
    for ((n, policy) in order.withIndex()) {
      val out = File(root, "run${n + 1}-${policy.id}")
      val pipeline = LiveDetectionPipeline(detect = { detector.detect(it) }, policy = policy, frameEventDir = File(out, "frame_events"))
      val r = DecodedReplayRunner(BuildConfig.GIT_COMMIT).run("synthetic", workload, images, pipeline, out)
      val s = pipeline.stats()
      pipeline.close()
      assertEquals("every workload frame offered", workload.size, r.offeredIndices.size)
      assertEquals((0 until workload.size).toList(), r.offeredIndices)
      assertEquals("pool never ran dry", 0L, r.poolMisses)
      assertEquals("scheduler saw every frame", workload.size.toLong(), s.scheduler.offered)
      assertEquals("one detector worker", 1, s.scheduler.maxInFlightObserved)
      val rows = out.resolve("frame_events").listFiles { f -> f.name.endsWith(".jsonl") }.orEmpty().flatMap { it.readLines() }
      assertEquals("one ledger row per offered frame", workload.size, rows.size)
      enteredPts.add(rows.map { Regex(""""pts_us":(\d+)""").find(it)!!.groupValues[1].toLong() }.sorted())
      assertTrue("memory cap: images ${s.ownedImagesRegistered}", s.ownedImagesRegistered <= 8)
      assertTrue("memory cap: bytes ${s.pixelBytesPeak}", s.pixelBytesPeak <= 32L * 1024 * 1024)
      if (policy == SchedulingPolicy.P2) {
        assertEquals("P2 pending bound", true, s.scheduler.maxPendingObserved <= 2)
        val byPts =
            rows.map {
              Regex(""""pts_us":(\d+)""").find(it)!!.groupValues[1].toLong() to
                  Regex(""""change":([^,}]+)""").find(it)!!.groupValues[1]
            }.sortedBy { it.first }.map { it.second }
        assertEquals("first frame has no reference", "null", byPts.first())
        assertTrue("scores in [0,1]", byPts.drop(1).all { it != "null" && it.toDouble() in 0.0..1.0 })
        p2Changes.add(byPts)
      }
      inputs.add(stripLateness(r.inputsFile))
    }
    for (k in 1 until inputs.size) {
      assertEquals("inputs.jsonl run1 vs run${k + 1} (minus lateness)", inputs[0], inputs[k])
      assertEquals("scheduler-entering pts run1 vs run${k + 1}", enteredPts[0], enteredPts[k])
    }
    assertEquals(workload.map { it.ptsUs }, enteredPts[0])
    // Byte-identical input -> identical change scores (the score never depends on scheduling or detection).
    assertEquals("P2 change scores run5 vs run6", p2Changes[0], p2Changes[1])
    detector.close()
    if (InstrumentationRegistry.getArguments().getString("keep_output") != "1") root.deleteRecursively()
  }
}
