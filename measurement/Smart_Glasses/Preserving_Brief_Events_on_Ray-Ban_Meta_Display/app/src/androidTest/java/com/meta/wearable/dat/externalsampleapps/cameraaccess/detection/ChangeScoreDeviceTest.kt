// ChangeScoreDeviceTest - cost and sanity of the 96x72 change score on the Pixel (Week 4, step 3)
//
// PRE-DECLARED COST BUDGET (written before the first run), for 504x896 frames:
//   idle phone:                      median <= 2 ms, p99 <= 5 ms per frame (thumbnail + difference)
//   while the detector runs flat out: median <= 4 ms, p99 <= 10 ms
// (the frame period at 24 fps is 41.7 ms). If the budget is missed, the finding is reported and the design
// changes (e.g. sampled thumbnails); the budget is not edited afterwards.
// The COCO stills are used here ONLY to show that the score reacts to a scene change and is exactly 0 for identical
// frames. They are NOT development footage and are never used to pick thresholds.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import android.graphics.BitmapFactory
import com.meta.wearable.dat.externalsampleapps.cameraaccess.change.ChangeScorer
import com.meta.wearable.dat.externalsampleapps.cameraaccess.change.score
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.CocoWorkloadPlan
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.DecodedWorkload
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.I420
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.RgbToI420
import java.io.File
import java.util.Random
import java.util.concurrent.atomic.AtomicBoolean
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ChangeScoreDeviceTest {
  private val tag = "ChangeScoreDeviceTest"

  private fun stats(ns: LongArray): String {
    val s = ns.sorted()
    fun p(q: Double) = s[(Math.ceil(q * s.size).toInt() - 1).coerceAtLeast(0)] / 1e6
    return "n=%d median=%.3f p95=%.3f p99=%.3f max=%.3f ms".format(s.size, p(0.5), p(0.95), p(0.99), s.last() / 1e6)
  }

  private fun p(ns: LongArray, q: Double): Double {
    val s = ns.sorted()
    return s[(Math.ceil(q * s.size).toInt() - 1).coerceAtLeast(0)] / 1e6
  }

  /** Android-style luma plane: row stride padded to 16 like the decoder output (e.g. 504 -> 512). */
  private fun lumaFrames(w: Int, h: Int, count: Int, seed: Long): List<Pair<ByteArray, Int>> {
    val rnd = Random(seed)
    val rs = (w + 15) / 16 * 16
    return List(count) {
      val a = ByteArray(rs * h)
      for (y in 0 until h) for (x in 0 until w) a[y * rs + x] = (((x + it * 13) * 3 + y * 5) % 211 + rnd.nextInt(30)).toByte()
      Pair(a, rs)
    }
  }

  private fun measure(w: Int, h: Int, iterations: Int): LongArray {
    val frames = lumaFrames(w, h, 4, 1)
    val scorer = ChangeScorer()
    repeat(300) { val (a, rs) = frames[it % 4]; scorer.score(a, rs, 1, 0, 0, w, h) } // JIT warm-up
    val out = LongArray(iterations)
    for (i in 0 until iterations) {
      val (a, rs) = frames[i % 4]
      scorer.score(a, rs, 1, 0, 0, w, h)
      out[i] = scorer.lastComputeNs
    }
    return out
  }

  @Test
  fun cost_idleAndUnderDetectorLoad() {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val report = StringBuilder()
    var idle504: LongArray? = null
    for ((w, h) in listOf(360 to 640, 504 to 896, 640 to 480)) {
      val r = measure(w, h, 3000)
      if (w == 504) idle504 = r
      report.append("idle ${w}x$h ${stats(r)}\n")
    }
    // Loaded: the real detector runs flat out on another thread while the score is measured.
    val detector = BottleDetector(ctx)
    assertTrue(detector.initialize())
    val data = File(ctx.filesDir, "coco_subset")
    val bmp = requireNotNull(BitmapFactory.decodeFile(File(data, "000000156643.jpg").path))
    val stop = AtomicBoolean(false)
    val worker = Thread { while (!stop.get()) detector.detect(bmp) }
    worker.start()
    Thread.sleep(1500)
    val loaded504 = measure(504, 896, 3000)
    report.append("loaded 504x896 ${stats(loaded504)}\n")
    stop.set(true)
    worker.join(5000)
    detector.close()
    File(ctx.cacheDir, "change-score").also { it.mkdirs() }.resolve("cost.txt").writeText(report.toString())
    Log.i(tag, "\n$report")
    assertTrue("idle median ${p(idle504!!, .5)} ms", p(idle504, .5) <= 2.0)
    assertTrue("idle p99 ${p(idle504, .99)} ms", p(idle504, .99) <= 5.0)
    assertTrue("loaded median ${p(loaded504, .5)} ms", p(loaded504, .5) <= 4.0)
    assertTrue("loaded p99 ${p(loaded504, .99)} ms", p(loaded504, .99) <= 10.0)
  }

  @Test
  fun scoreReactsToSceneChanges_andIsZeroForIdenticalFrames_viaTheFrameAdapter() {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val data = File(ctx.filesDir, "coco_subset")
    val roles = CocoWorkloadPlan.parseRoles(File(data, "roles.csv").readText())
    val images = HashMap<String, I420>()
    for (r in roles) {
      val bmp = requireNotNull(BitmapFactory.decodeFile(File(data, r.fileName).path))
      val px = IntArray(bmp.width * bmp.height)
      bmp.getPixels(px, 0, bmp.width, 0, 0, bmp.width, bmp.height)
      images[r.imageId] = RgbToI420.convert(px, bmp.width, bmp.height)
    }
    val workload = DecodedWorkload.build(CocoWorkloadPlan.segments(roles))
    val pool = OwnedYuvFrame.Pool(1)
    val scorer = ChangeScorer()
    var transitions = 0
    var withinNonZero = 0
    val trans = StringBuilder()
    var minTransition = Double.MAX_VALUE
    var prevImage: String? = null
    for (wf in workload) {
      val img = images.getValue(wf.imageId)
      val f = requireNotNull(pool.acquire())
      f.copyFromPlanar(img.width, img.height, wf.ptsUs, img.y, img.u, img.v)
      val s = scorer.score(f) // adapter path: plane 0 + crop rect of an OwnedYuvFrame
      pool.release(f)
      if (wf.index == 0) {
        assertEquals(ChangeScorer.NO_PREVIOUS, s, 0.0)
      } else if (wf.imageId == prevImage) {
        if (s != 0.0) withinNonZero++
      } else {
        transitions++
        minTransition = minOf(minTransition, s)
        trans.append("frame ${wf.index} ${prevImage}->${wf.imageId} score=%.2f\n".format(s))
      }
      prevImage = wf.imageId
    }
    File(ctx.cacheDir, "change-score").also { it.mkdirs() }.resolve("transitions.txt").writeText(trans.toString())
    Log.i(tag, "transitions=$transitions minTransition=$minTransition within-nonzero=$withinNonZero\n$trans")
    assertEquals("22 image changes in the workload", 22, transitions)
    assertEquals("identical consecutive frames must score exactly 0", 0, withinNonZero)
    assertTrue("every scene change scores above 0, min=$minTransition", minTransition > 0.0)
  }
}
