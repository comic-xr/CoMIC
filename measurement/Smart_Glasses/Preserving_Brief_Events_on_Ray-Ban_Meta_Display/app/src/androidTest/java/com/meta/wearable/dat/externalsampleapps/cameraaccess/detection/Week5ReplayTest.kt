// Week5ReplayTest - replays recorded GLASSES clips (files/clips/<id>) on the phone for Week 5 and Week 6
//
// Not a unit test: a driver for the experiment, run on demand with `am instrument` arguments. With no `mode`
// argument it does nothing (so a plain connectedAndroidTest run is unaffected).
//
// mode=reference  Offline recognition reference: every frame of each clip is decoded by the app's detector decode
//                 path (hardware HEVC decoder, same suspect-frame gate as live) and run through the fixed
//                 detector, one frame at a time with no scheduling. Writes <out>/<clip>/reference.jsonl (one row
//                 per decoded frame: clip index, pts, detected, top score, box) and, with thumbs=1, a small JPEG of
//                 every decoded frame (<out>/<clip>/thumbs/f<idx>.jpg) for manual labelling. Frames the decoder
//                 drops are reported in summary.json, not hidden.
// mode=replay     Replays each clip at its recorded callback timing (ClipReplayRunner) into a fresh
//                 LiveDetectionPipeline per run: policies (P0,P1,P2), P2 thresholds, repeats. Writes
//                 <out>/<clip>/<policy>[-t<thr>]-r<k>/ with frame_events/*.jsonl, run-*.json and stats.json.
//                 log_change=1 adds the 96x72 change score of every frame (threshold calibration input).
//
// Arguments (-e key value):  mode, clips (comma list of clip ids, or "all"), label (output folder name under
// files/week5/, default = mode), policies (default P0,P1,P2), thresholds (P2, comma list, default the app's
// temporary default), repeats (default 1), log_change (0/1), thumbs (0/1), speed (default 1.0),
// shuffle_seed (replay: run order shuffled with this seed; default: fixed order), resume (replay, 0/1: keep runs
// that already have stats.json and run only the rest, in the same planned order; Week 6), start_cap_ms (replay: common
// inference-start cap, minimum ms between two dispatches, identical for every policy; default 0 = off; Week 7),
// p2_variant (replay: strict = Week 6 P2 (default), recent = a newer high-change frame replaces the waiting protected frame; Week 7 R016),
// clips_dir (folder under files/ holding the clips, default "clips"; Week 7 T1 keeps the supplementary image-insertion clips in
// "clips_insertion" so they never mix with the 24 original recordings).
// Pull results with: adb exec-out run-as <app> tar cf - files/week5/<label>

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Bitmap
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.BuildConfig
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipReader
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipReplayRunner
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.DetectorFrameDecoder
import java.io.File
import java.io.FileOutputStream
import java.util.Locale
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class Week5ReplayTest {
  private val tag = "Week5ReplayTest"
  private val args = InstrumentationRegistry.getArguments()
  private val ctx = InstrumentationRegistry.getInstrumentation().targetContext

  private fun arg(key: String): String? = args.getString(key)?.takeIf { it.isNotBlank() }

  private fun clipDirs(): List<File> {
    val dir = arg("clips_dir") ?: "clips"
    assertTrue("clips_dir must be a plain folder name: $dir", Regex("[A-Za-z0-9_]+").matches(dir))
    val root = File(ctx.filesDir, dir)
    val want = arg("clips") ?: "all"
    val all = root.listFiles { f -> File(f, "frames.rbf").exists() && File(f, "manifest.json").exists() }.orEmpty()
        .filter { ClipReader(it).manifest.frameCount > 0 }
        .sortedBy { it.name }
    if (want == "all") return all
    return want.split(",").map { it.trim() }.filter { it.isNotEmpty() }.map { id ->
      File(root, id).also { assertTrue("clip $id not found under ${root.path}", File(it, "frames.rbf").exists()) }
    }
  }

  private fun outRoot(defaultLabel: String): File =
      File(ctx.filesDir, "week5/" + (arg("label") ?: defaultLabel)).also { it.mkdirs() }

  private fun q(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

  private fun fmt(d: Double) = String.format(Locale.ROOT, "%.6f", d)

  @Test
  fun week5() {
    val mode = arg("mode")
    assumeTrue("Week5ReplayTest runs only with -e mode reference|replay", mode == "reference" || mode == "replay")
    val det = BottleDetector(ctx)
    assertTrue("detector init", det.initialize())
    try {
      if (mode == "reference") reference(det) else replay(det)
    } finally {
      det.close()
    }
  }

  // ---------------------------------------------------------------------------------------- reference
  private fun reference(det: BottleDetector) {
    val out = outRoot("reference")
    val thumbs = arg("thumbs") == "1"
    for (clipDir in clipDirs()) {
      val t0 = System.nanoTime()
      val s = referenceClip(clipDir, File(out, clipDir.name), thumbs, det)
      Log.i(tag, "reference ${clipDir.name}: $s in ${(System.nanoTime() - t0) / 1_000_000} ms")
    }
  }

  private fun referenceClip(clipDir: File, out: File, thumbs: Boolean, det: BottleDetector): String {
    out.mkdirs()
    val frames = ClipReader(clipDir).frames().toList()
    val idxByPts = HashMap<Long, Int>()
    frames.forEachIndexed { i, f -> if (!f.isCodecConfig) idxByPts.putIfAbsent(f.ptsUs, i) }
    val firstOffset = frames.firstOrNull()?.arrivalOffsetNs ?: 0L
    val first = frames.first { !it.isCodecConfig }
    val pool = OwnedYuvFrame.Pool(6)
    val queue = LinkedBlockingQueue<OwnedYuvFrame>()
    val decoder =
        DetectorFrameDecoder(pool, allowFrameDrop = false, gateSuspectFrames = true, preferHardware = { true }) {
          queue.put(it)
        }
    val converter = YuvToBitmapConverter()
    val thumbDir = File(out, "thumbs").also { if (thumbs) it.mkdirs() }
    val seen = HashSet<Int>()
    var processed = 0
    var detectedFrames = 0
    var unknownPts = 0
    File(out, "reference.jsonl").bufferedWriter().use { w ->
      fun handle(fr: OwnedYuvFrame) {
        try {
          val idx = idxByPts[fr.presentationTimeUs]
          if (idx == null) {
            unknownPts++
            return
          }
          val bmp = converter.convert(fr)
          val res = det.detect(bmp)
          val top = res?.bottles?.maxByOrNull { it.score }
          val detected = res?.bottleDetected == true
          if (detected) detectedFrames++
          seen.add(idx)
          val box = top?.boundingBox?.let { "[${fmt(it.left.toDouble())},${fmt(it.top.toDouble())},${fmt(it.right.toDouble())},${fmt(it.bottom.toDouble())}]" } ?: "null"
          w.write(
              "{\"clip\":${q(clipDir.name)},\"idx\":$idx,\"pts_us\":${fr.presentationTimeUs}," +
                  "\"offset_ms\":${fmt((frames[idx].arrivalOffsetNs - firstOffset) / 1e6)},\"decoded\":true," +
                  "\"detected\":$detected,\"score\":${top?.score?.let { fmt(it.toDouble()) } ?: "null"},\"box\":$box," +
                  "\"img_w\":${bmp.width},\"img_h\":${bmp.height},\"infer_ms\":${res?.inferenceTimeMs?.let { fmt(it) } ?: "null"}}\n",
          )
          if (thumbs) {
            val tw = 168
            val th = (bmp.height.toLong() * tw / bmp.width).toInt().coerceAtLeast(1)
            val small = Bitmap.createScaledBitmap(bmp, tw, th, true)
            FileOutputStream(File(thumbDir, String.format(Locale.ROOT, "f%05d.jpg", idx))).use {
              small.compress(Bitmap.CompressFormat.JPEG, 75, it)
            }
            if (small !== bmp) small.recycle()
          }
          processed++
        } finally {
          pool.release(fr)
        }
      }
      decoder.start(first.width, first.height)
      var fed = 0
      var givenUp = 0 // frames assumed lost by the decoder (no output within the wait); reported via missing_frames
      for (f in frames) {
        decoder.feed(f.data, f.ptsUs)
        if (!f.isCodecConfig) fed++
        // Back-pressure: keep at most 3 frames between feed and detector. The decoder holds one frame back until the
        // NEXT image appears (or 120 ms pass), so allowing one extra frame in the codec lets it release the held frame at
        // once instead of after the flush delay (dry run 2026-10-26 with "- 2": 0.32-0.49 s per frame).
        val deadline = System.nanoTime() + 800_000_000L
        while (processed + unknownPts + givenUp < fed - 3 && System.nanoTime() < deadline) {
          queue.poll(20, TimeUnit.MILLISECONDS)?.let { handle(it) }
        }
        val behind = fed - 3 - (processed + unknownPts + givenUp)
        if (behind > 0) givenUp += behind
      }
      val end = System.nanoTime() + 3_000_000_000L
      while (System.nanoTime() < end) {
        val fr = queue.poll(100, TimeUnit.MILLISECONDS)
        if (fr != null) handle(fr) else if (processed + unknownPts + givenUp >= fed) break
      }
      val st = decoder.stats()
      decoder.stop()
      while (true) handle(queue.poll() ?: break)
      val nonConfig = frames.count { !it.isCodecConfig }
      val summary =
          "{\"clip\":${q(clipDir.name)},\"git_commit\":${q(BuildConfig.GIT_COMMIT)},\"frames\":$nonConfig," +
              "\"decoded_frames\":${seen.size},\"missing_frames\":${nonConfig - seen.size},\"detected_frames\":$detectedFrames," +
              "\"unknown_pts\":$unknownPts,\"suspect_dropped\":${st.suspectDropped},\"pool_drops\":${st.poolExhaustedDrops}," +
              "\"decoder\":${q(st.core?.toString() ?: "")},\"thumbs\":$thumbs," +
              "\"detector\":${q("EfficientDet-Lite0 bottle thr=0.5 IMAGE")}}"
      File(out, "summary.json").writeText(summary + "\n")
      return summary
    }
  }

  // ------------------------------------------------------------------------------------------- replay
  private data class Job(val clip: File, val policy: SchedulingPolicy, val threshold: Double?, val rep: Int)

  private fun replay(det: BottleDetector) {
    val out = outRoot("replay")
    val policies = (arg("policies") ?: "P0,P1,P2").split(",").map { SchedulingPolicy.valueOf(it.trim()) }
    val thresholds = arg("thresholds")?.split(",")?.map { it.trim().toDouble() } ?: listOf(SchedulingPolicy.DEFAULT_P2_THRESHOLD)
    thresholds.forEach { assertTrue("threshold $it outside [0,1]", it in 0.0..1.0) }
    val repeats = arg("repeats")?.toInt() ?: 1
    val logChange = arg("log_change") == "1"
    val speed = arg("speed")?.toDouble() ?: 1.0
    val startCapMs = arg("start_cap_ms")?.toLong() ?: 0L
    assertTrue("start_cap_ms $startCapMs < 0", startCapMs >= 0)
    val p2Variant = arg("p2_variant") ?: "strict" // Week 7 R016: strict = Week 6 P2, recent = protected slot keeps the newest high-change frame
    assertTrue("p2_variant $p2Variant", p2Variant == "strict" || p2Variant == "recent")
    val jobs = ArrayList<Job>()
    for (clip in clipDirs()) for (rep in 1..repeats) for (p in policies) {
      if (p == SchedulingPolicy.P2) thresholds.forEach { jobs.add(Job(clip, p, it, rep)) } else jobs.add(Job(clip, p, null, rep))
    }
    arg("shuffle_seed")?.toLong()?.let { jobs.shuffle(java.util.Random(it)) }
    val resume = arg("resume") == "1"
    File(out, "plan.txt").writeText(jobs.joinToString("\n") { "${it.clip.name} ${it.policy.id} ${it.threshold ?: "-"} r${it.rep}" } + "\n")
    for ((n, j) in jobs.withIndex()) {
      val name = j.policy.id + (j.threshold?.let { "-t" + fmt(it) } ?: "") + "-r" + j.rep
      val dir = File(out, "${j.clip.name}/$name")
      if (resume && File(dir, "stats.json").exists()) {
        Log.i(tag, "replay ${n + 1}/${jobs.size} ${j.clip.name} $name already complete, skipped (resume)")
        continue
      }
      dir.deleteRecursively() // a partial run (no stats.json) is never kept
      val p =
          LiveDetectionPipeline(
              detect = { det.detect(it) },
              preferHardwareDecoder = { true },
              policy = j.policy,
              frameEventDir = File(dir, "frame_events"),
              logChangeScore = logChange,
              p2Threshold = j.threshold ?: SchedulingPolicy.DEFAULT_P2_THRESHOLD,
              p2ReplaceProtected = p2Variant == "recent",
              minStartIntervalNs = startCapMs * 1_000_000L,
          )
      val m = ClipReplayRunner(BuildConfig.GIT_COMMIT).run(j.clip, p, dir, speed)
      val s = p.stats()
      p.close()
      File(dir, "stats.json").writeText(
          "{\"clip\":${q(j.clip.name)},\"policy\":${q(j.policy.id)},\"threshold\":${j.threshold?.let { fmt(it) } ?: "null"}," +
              "\"repeat\":${j.rep},\"order\":$n,\"frames_delivered\":${m.framesDelivered},\"offered\":${s.scheduler.offered}," +
              "\"dispatched\":${s.scheduler.dispatched},\"completed\":${s.scheduler.completed},\"max_pending\":${s.scheduler.maxPendingObserved}," +
              "\"max_inflight\":${s.scheduler.maxInFlightObserved},\"detections\":${s.detections},\"failed\":${s.failedInferences}," +
              "\"pixel_bytes_peak\":${s.pixelBytesPeak},\"owned_images_registered\":${s.ownedImagesRegistered}," +
              "\"suspect_dropped\":${s.decoder.suspectDropped},\"max_replay_lateness_ns\":${m.maxReplayLatenessNs}," +
              "\"late_over_10ms_frames\":${m.lateOver10msFrames},\"speed\":$speed,\"log_change\":$logChange," +
              "\"p2_variant\":${q(p2Variant)},\"start_cap_ms\":$startCapMs,\"starts_deferred_by_cap\":${s.scheduler.startsDeferredByCap}," +
              "\"git_commit\":${q(BuildConfig.GIT_COMMIT)}}\n",
      )
      Log.i(tag, "replay ${n + 1}/${jobs.size} ${j.clip.name} $name offered=${s.scheduler.offered} detections=${s.detections}")
      assertTrue("one worker", s.scheduler.maxInFlightObserved <= 1)
      assertTrue("${j.policy.id} pending ${s.scheduler.maxPendingObserved}", s.scheduler.maxPendingObserved <= j.policy.pendingCapacity)
    }
  }
}
