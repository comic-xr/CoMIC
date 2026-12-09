// ClipReplayMockTest - record a MOCK stream to a clip, then replay the same clip under P0, P1 and P2
//
// MOCK data only: it checks the record/replay plumbing and that both policies see the identical
// input timeline. It makes no claim about glasses imagery. Compile-only in Week 3 (no device).

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.BuildConfig
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockStreamSource
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipRecorder
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipReader
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipReplayRunner
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipWriter
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ClipReplayMockTest {

  @Test
  fun recordMockClip_thenReplayUnderP0AndP1_seeIdenticalInput() {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val root = File(ctx.cacheDir, "clip-replay-test").also { it.deleteRecursively() }
    val clipDir = File(root, "clip")

    val recorder = ClipRecorder(ClipWriter(clipDir, "mock-clip", "mock", BuildConfig.GIT_COMMIT))
    MockStreamSource().use { source ->
      source.start { f ->
        if (!f.isCompressed) return@start
        val bytes = ByteArray(f.buffer.remaining())
        val pos = f.buffer.position()
        f.buffer.get(bytes)
        f.buffer.position(pos)
        recorder.offer(bytes, f.width, f.height, f.presentationTimeUs, f.isCodecConfig)
      }
      Thread.sleep(8_000)
    }
    val clip = recorder.finish()
    assertTrue("recorded frames ${clip.frameCount}", clip.frameCount > 50)

    val detector = BottleDetector(ctx)
    assertTrue("detector init", detector.initialize())
    val results = mutableMapOf<SchedulingPolicy, Pair<Int, Long>>()
    // Each policy is replayed twice (fresh pipeline each time) so run-to-run input variation is measurable.
    for ((runIndex, policy) in listOf(SchedulingPolicy.P0, SchedulingPolicy.P0, SchedulingPolicy.P1, SchedulingPolicy.P1, SchedulingPolicy.P2, SchedulingPolicy.P2).withIndex()) {
      val out = File(root, "run${runIndex + 1}-${policy.id}")
      val pipeline =
          LiveDetectionPipeline(
              detect = { detector.detect(it) },
              policy = policy,
              frameEventDir = File(out, "frame_events"),
          )
      val m = ClipReplayRunner(BuildConfig.GIT_COMMIT).run(clipDir, pipeline, out)
      val s = pipeline.stats()
      pipeline.close()
      assertEquals("every recorded frame delivered", clip.frameCount, m.framesDelivered)
      assertEquals(policy.id, m.policy)
      assertTrue("manifest written", File(out, "run-${m.runId}.json").exists())
      val rows = File(out, "frame_events").listFiles { f -> f.name.endsWith(".jsonl") }.orEmpty().sumOf { it.readLines().size }
      assertTrue("frame-event rows $rows for ${policy.id}", rows > 0)
      assertEquals("one row per offered frame", s.scheduler.offered.toInt(), rows)
      results[policy] = Pair(m.framesDelivered, s.scheduler.offered)
      assertEquals("one worker", 1, s.scheduler.maxInFlightObserved)
      assertTrue("${policy.id} pending ${s.scheduler.maxPendingObserved}", s.scheduler.maxPendingObserved <= policy.pendingCapacity)
      assertTrue("${policy.id} pixel cap", s.pixelBytesPeak <= 32L * 1024 * 1024)
    }
    detector.close()
    // Same clip -> same number of frames handed to both pipelines.
    assertEquals(results[SchedulingPolicy.P0]!!.first, results[SchedulingPolicy.P1]!!.first)
    assertEquals(results[SchedulingPolicy.P0]!!.first, results[SchedulingPolicy.P2]!!.first)
    assertEquals(clip.frameCount, ClipReader(clipDir).frames().count())
    // Pass `-e keep_output 1` to inspect clip, manifests and frame events with run-as afterwards.
    if (InstrumentationRegistry.getArguments().getString("keep_output") != "1") root.deleteRecursively()
  }
}
