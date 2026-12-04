// CocoWorkloadExperimentTest - ONE run of the controlled labelled image-sequence workload under ONE policy
//
// Evidence class: DETERMINISTIC PRE-DECODED (COCO val2017 stills, 24 fps logical arrival). Not glasses, not HEVC,
// not natural video. Run once per process so each run starts from fresh process state:
//   am instrument -w -e policy P0|P1|P2 -e run N -e class ...CocoWorkloadExperimentTest <runner>
// Reads images + roles.csv from <filesDir>/coco_subset, writes <cacheDir>/coco-exp/run<N>-<policy>/ (inputs,
// truth, frame events, manifest, reference.json, env.json). Ground truth comes from the COCO-derived roles only.
// Model, threshold, delegate, images, durations and layout are fixed (see docs/week3-report.md); nothing here
// reads or reacts to detector results except the logged offline reference.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.BitmapFactory
import android.os.Build
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.BuildConfig
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.CocoWorkloadPlan
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.DecodedReplayRunner
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.DecodedWorkload
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.I420
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.RgbToI420
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CocoWorkloadExperimentTest {

  @Test
  fun runOnePolicy() {
    val args = InstrumentationRegistry.getArguments()
    val policyArg = requireNotNull(args.getString("policy")) { "-e policy P0|P1|P2 required" }
    val policy: SchedulingPolicy = requireNotNull(SchedulingPolicy.parse(policyArg)) { "unknown policy $policyArg" }
    val run = requireNotNull(args.getString("run")) { "-e run N required" }
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val data = File(ctx.filesDir, "coco_subset")
    val roles = CocoWorkloadPlan.parseRoles(File(data, "roles.csv").readText())
    assertEquals(17, roles.size)

    // Decode every image once, before any timing starts.
    val images = HashMap<String, I420>()
    for (r in roles) {
      val bmp = requireNotNull(BitmapFactory.decodeFile(File(data, r.fileName).path)) { "decode failed ${r.fileName}" }
      val px = IntArray(bmp.width * bmp.height)
      bmp.getPixels(px, 0, bmp.width, 0, 0, bmp.width, bmp.height)
      images[r.imageId] = RgbToI420.convert(px, bmp.width, bmp.height)
      bmp.recycle()
    }
    val workload = DecodedWorkload.build(CocoWorkloadPlan.segments(roles))
    assertEquals(1116, workload.size)

    val out = File(ctx.cacheDir, "coco-exp/run$run-${policy.id}").also { it.deleteRecursively(); it.mkdirs() }
    File(data, "roles.csv").copyTo(File(out, "roles.csv"))

    val detector = BottleDetector(ctx)
    assertTrue("detector init", detector.initialize())
    val converter = YuvToBitmapConverter()
    val pool = OwnedYuvFrame.Pool(1)
    fun offline(imageId: String): BottleDetectionResult {
      val img = images.getValue(imageId)
      val f = requireNotNull(pool.acquire())
      f.copyFromPlanar(img.width, img.height, 0, img.y, img.u, img.v)
      val res = requireNotNull(detector.detect(converter.convert(f)))
      pool.release(f)
      return res
    }
    // Constant warm-up, identical for every run; its results are discarded.
    repeat(3) { offline(roles.first().imageId) }
    // Offline reference: the fixed detector on each distinct source image through the same conversion path.
    val ref = StringBuilder()
    for (r in roles) {
      val res = offline(r.imageId)
      ref.append(
          "{\"image_id\":\"${r.imageId}\",\"label\":\"${r.label}\",\"rank\":${r.rank},\"detected\":${res.bottleDetected}," +
              "\"top_score\":${res.topScore ?: "null"},\"inference_ms\":${"%.2f".format(res.inferenceTimeMs)}}\n"
      )
    }
    File(out, "reference.json").writeText(ref.toString())

    val pipeline = LiveDetectionPipeline(detect = { detector.detect(it) }, policy = policy, frameEventDir = File(out, "frame_events"))
    val result = DecodedReplayRunner(BuildConfig.GIT_COMMIT).run("coco-v1", workload, images, pipeline, out)
    val s = pipeline.stats()
    pipeline.close()
    detector.close()

    File(out, "env.json").writeText(
        "{\"policy\":\"${policy.id}\",\"run\":$run,\"git_commit\":\"${BuildConfig.GIT_COMMIT}\",\"device\":\"${Build.MODEL}\"," +
            "\"sdk\":${Build.VERSION.SDK_INT},\"scheduler_offered\":${s.scheduler.offered},\"dispatched\":${s.scheduler.dispatched}," +
            "\"replaced\":${s.scheduler.replaced},\"queue_full\":${s.scheduler.queueFull},\"max_pending\":${s.scheduler.maxPendingObserved}," +
            "\"completed\":${s.completedResults},\"failed\":${s.failedInferences},\"stale\":${s.staleResults}}\n"
    )
    assertEquals("every workload frame offered", workload.size, result.offeredIndices.size)
    assertEquals("pool never ran dry", 0L, result.poolMisses)
    assertEquals("one detector worker", 1, s.scheduler.maxInFlightObserved)
    assertEquals("no inference failures", 0L, s.failedInferences)
  }
}
