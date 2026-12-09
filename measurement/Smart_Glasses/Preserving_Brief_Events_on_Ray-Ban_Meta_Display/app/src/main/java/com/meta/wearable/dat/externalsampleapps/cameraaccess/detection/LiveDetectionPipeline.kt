// LiveDetectionPipeline - compressed camera frames -> P0 / P1 / P2 scheduler -> one detector worker
//
//   onCompressedFrame (camera thread; records the callback time per pts)
//     -> DetectorFrameDecoder (second HEVC decode into an ImageReader, owned YUV copy, Image closed)
//     -> [P2, or the Week 4 observer] 96x72 change score of every delivered frame, before admission
//     -> FrameScheduler by policy: P0 keep-latest (<= 1 in-flight + 1 pending; newest replaces older),
//        P1 short FIFO (<= 1 in-flight + 3 pending; a full FIFO drops the NEW frame) or
//        P2 change-triggered (<= 1 in-flight + 1 protected + 1 latest fallback)
//     -> ONE worker thread: YuvToBitmapConverter -> detect(Bitmap) -> structured log -> callback
//
// App-owned pixel storage (pool frames, conversion scratch, thumbnails) is charged to one PixelBudget
// (8 images / 32 MiB, proposal section 2); each frame-event row records the images in use and the
// allocated pixel bytes at arrival.
//
// The expensive steps (YUV->ARGB, Bitmap, inference) run only for frames the scheduler dispatches.
// HEVC decode itself runs for every frame (predicted frames cannot be skipped), and the decoded
// frame is copied into one of three pooled buffers (in-flight, pending, being filled). Nothing here
// creates work per frame: the executor receives a task only when the scheduler dispatches, and the
// scheduler allows one outstanding job.
//
// Session generation = the scheduler's session id. A result whose job belongs to an ended session is
// logged as stale_result and not reported to the callback.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Bitmap
import android.util.Log
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.FrameEventWriter
import com.meta.wearable.dat.externalsampleapps.cameraaccess.change.ChangeScorer
import com.meta.wearable.dat.externalsampleapps.cameraaccess.change.score
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.FrameLedger
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.FrameScheduler
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerJob
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulerStats
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.StartTimer
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.DetectorFrameDecoder
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class LiveDetectionPipeline(
    private val detect: (Bitmap) -> BottleDetectionResult?,
    private val onBottleDetected: (Sighting) -> Unit = {},
    private val preferHardwareDecoder: () -> Boolean = { false },
    /** Fixed for the lifetime of this instance (a running job must complete on its own scheduler). */
    val policy: SchedulingPolicy = SchedulingPolicy.P0,
    /** When set, one JSON row per observed frame is appended to a per-session file in this dir. */
    frameEventDir: java.io.File? = null,
    /**
     * Week 4 development observer, default off: compute the 96x72 change score of every decoded frame BEFORE
     * admission and record it (with the frame size) in the frame-event rows. Requires [frameEventDir]. It makes
     * no scheduling decision; its measured cost is under 1 ms per 504x896 frame.
     */
    logChangeScore: Boolean = false,
    /** P2 only: normalized change threshold in [0, 1] (see SchedulingPolicy.DEFAULT_P2_THRESHOLD). */
    val p2Threshold: Double = SchedulingPolicy.DEFAULT_P2_THRESHOLD,
    /** P2 only, Week 7 research variant (R016): a newer high-change frame replaces the waiting protected frame. Default off. */
    val p2ReplaceProtected: Boolean = false,
    /**
     * Common inference-start cap, identical for every policy: minimum ns between two detector starts,
     * enforced with a timer wakeup. 0 = no cap (default; the Week 2/3 pilot did not need one).
     */
    val minStartIntervalNs: Long = 0,
    private val clockNs: () -> Long = System::nanoTime,
    /** CPU time of the calling thread, ns (wall time on a busy decoder thread includes preemption). -1 if unsupported. */
    private val threadCpuNs: () -> Long = { android.os.Debug.threadCpuTimeNanos() },
    private val logSink: (String) -> Unit = { Log.i(TAG, it) },
) {

  companion object {
    private const val TAG = "CameraAccess:LiveDetection"
    /** 1 in-flight + 1 pending + 1 held back by the decoder + 1 being filled. */
    const val POOL_SIZE = 4 // pool size of the default policy P0; see SchedulingPolicy.poolSize
    private const val SUMMARY_INTERVAL_NS = 5_000_000_000L
    private const val FRAME_LOG_COUNT = 5
    private const val MAX_SAMPLES = 2000
    /** Callback-time entries kept for pts matching; decoder latency is a few frames. */
    private const val CALLBACK_RING = 64
  }

  /** A bottle detection that passed the confidence threshold (>= BottleDetector.SCORE_THRESHOLD). */
  data class Sighting(val session: Long, val frameSeq: Long, val confidence: Float)

  data class InferenceSummary(
      val sampleCount: Int,
      val firstMs: Double?,
      val warmCount: Int,
      val warmMedianMs: Double?,
      val warmMinMs: Double?,
      val warmMaxMs: Double?,
      val warmP95Ms: Double?, // only when warmCount >= 20
      val derivedCapacityFps: Double?, // 1000 / warm median; DERIVED, not measured FPS
  )

  data class PipelineStats(
      val policy: String,
      val session: Long,
      val compressedFramesFed: Long,
      val decoder: DetectorFrameDecoder.Stats,
      val scheduler: SchedulerStats,
      val completedResults: Long,
      val staleResults: Long,
      val failedInferences: Long,
      val detections: Long,
      val poolAvailable: Int,
      val inference: InferenceSummary,
      val ownedImagesInUse: Int = 0,
      val ownedImagesRegistered: Int = 0,
      val pixelBytes: Long = 0,
      val pixelBytesPeak: Long = 0,
      val pixelBudgetRefusals: Long = 0,
  )

  /** App-owned images and pixel bytes (proposal: 8 images / 32 MiB, whichever first). */
  val pixelBudget = PixelBudget()
  private val pool = OwnedYuvFrame.Pool(policy.poolSize, pixelBudget)
  private val converter = YuvToBitmapConverter(budget = pixelBudget)
  private val worker: ExecutorService =
      Executors.newSingleThreadExecutor { r -> Thread(r, "DetectorWorker") }

  private val eventWriter: FrameEventWriter? = frameEventDir?.let { FrameEventWriter(it, policy.id) }
  // P2 needs the score for every delivered frame; the Week 4 observer computes it for P0/P1 when asked.
  private val changeScorer: ChangeScorer? =
      if (policy.needsChangeScore || (logChangeScore && frameEventDir != null)) {
        pixelBudget.change(ChangeScorer.PIXEL_BYTES, "change thumbnails")
        ChangeScorer()
      } else {
        null
      }

  private val ledger: FrameLedger<OwnedYuvFrame>? =
      eventWriter?.let { w ->
        FrameLedger(policy.id, { it.presentationTimeUs }, { f -> extraFields(f) }) { session, row -> w.append(session, row) }
      }

  /**
   * Extra members of a frame-event row, captured at arrival while the frame is valid: callback time,
   * app-owned images in use and allocated pixel bytes (every policy), and the change score fields when
   * scoring is on (P2 always; P0/P1 with the Week 4 observer). change_score keeps its Week 4 meaning
   * (gray levels 0..255); change is the proposal's normalized value (/255, 0..1).
   */
  private fun extraFields(f: OwnedYuvFrame): String {
    val sb = StringBuilder()
    sb.append("\"callback_ns\":").append(if (f.callbackNs < 0) "null" else f.callbackNs.toString())
    sb.append(",\"owned_images\":").append(pool.inUse)
    sb.append(",\"pixel_bytes\":").append(pixelBudget.allocatedBytes)
    if (changeScorer != null) {
      val s = f.changeScore
      val valid = !s.isNaN() && s >= 0
      fun f4(v: Double) = String.format(java.util.Locale.ROOT, "%.4f", v)
      sb.append(",\"change_score\":").append(if (valid) f4(s) else "null")
      sb.append(",\"change\":").append(if (valid) String.format(java.util.Locale.ROOT, "%.6f", ChangeScorer.normalize(s)) else "null")
      sb.append(",\"feature_ns\":").append(if (f.featureNs < 0) "null" else f.featureNs.toString())
      sb.append(",\"feature_cpu_ns\":").append(if (f.featureCpuNs < 0) "null" else f.featureCpuNs.toString())
      sb.append(",\"w\":").append(f.cropRect.width()).append(",\"h\":").append(f.cropRect.height())
      if (policy == SchedulingPolicy.P2) sb.append(",\"change_threshold\":").append(p2Threshold)
    }
    return sb.toString()
  }

  /** Change score on the decoder thread, before admission; never throws and never blocks. */
  private fun observeChange(frame: OwnedYuvFrame) {
    val scorer = changeScorer ?: return
    val cpu0 = threadCpuNs()
    frame.changeScore =
        try {
          scorer.score(frame).also {
            frame.featureNs = scorer.lastComputeNs
            val cpu1 = threadCpuNs()
            frame.featureCpuNs = if (cpu0 >= 0 && cpu1 >= cpu0) cpu1 - cpu0 else -1L
          }
        } catch (t: Throwable) {
          Double.NaN // invalid image: no score, so P2 treats it as an ordinary (fallback) frame
        }
  }

  // Start-cap timer, created only when a cap is configured.
  private val timerExecutor: java.util.concurrent.ScheduledExecutorService? =
      if (minStartIntervalNs > 0) {
        Executors.newSingleThreadScheduledExecutor { r -> Thread(r, "SchedulerStartTimer") }
      } else {
        null
      }

  private val scheduler: FrameScheduler<OwnedYuvFrame> =
      policy.createScheduler(
          dispatch = { job -> worker.execute { runJob(job) } },
          discard = { pool.release(it) },
          clockNs = clockNs,
          log = { schedulerLog(it) },
          observer = ledger,
          changeOf = { f -> ChangeScorer.normalize(f.changeScore) },
          p2Threshold = p2Threshold,
          p2ReplaceProtected = p2ReplaceProtected,
          minStartIntervalNs = minStartIntervalNs,
          timer =
              timerExecutor?.let { ex ->
                StartTimer { delayNs, action -> ex.schedule(Runnable { action() }, delayNs, TimeUnit.NANOSECONDS) }
              },
      )

  // SDK callback times by pts, written on the camera thread and read on the decoder thread. Bounded ring.
  private val callbackLock = Any()
  private val callbackPts = LongArray(CALLBACK_RING) { Long.MIN_VALUE }
  private val callbackTimes = LongArray(CALLBACK_RING)
  private var callbackNext = 0

  private fun recordCallback(ptsUs: Long, ns: Long) {
    synchronized(callbackLock) {
      callbackPts[callbackNext] = ptsUs
      callbackTimes[callbackNext] = ns
      callbackNext = (callbackNext + 1) % CALLBACK_RING
    }
  }

  private fun callbackTimeOf(ptsUs: Long): Long {
    synchronized(callbackLock) {
      for (i in 0 until CALLBACK_RING) if (callbackPts[i] == ptsUs) return callbackTimes[i]
    }
    return -1L
  }

  private val decoder =
      DetectorFrameDecoder(pool, preferHardware = preferHardwareDecoder) { frame ->
        frame.callbackNs = callbackTimeOf(frame.presentationTimeUs)
        observeChange(frame)
        scheduler.offer(frame)
      }

  @Volatile private var running = false
  @Volatile private var decoderFailed = false // latched per session so a failure logs once
  private val admitLogged = AtomicLong()
  private val replacedSeen = AtomicLong()
  private val queueFullSeen = AtomicLong()
  private val fallbackReplacedSeen = AtomicLong()
  private val protectedReplacedSeen = AtomicLong()
  private val fed = AtomicLong()
  private val completedResults = AtomicLong()
  private val staleResults = AtomicLong()
  private val failedInferences = AtomicLong()
  private val detections = AtomicLong()

  private val samplesLock = Any()
  private val warmSamplesMs = ArrayList<Double>() // warm samples only, bounded by MAX_SAMPLES
  private var firstSampleMs: Double? = null // first inference of the session (cold)

  // Camera-thread-only state.
  private var sessionId = 0L
  private var framesLogged = 0
  private var lastSummaryNs = 0L
  private var lastSummaryFed = 0L
  private var lastSummaryDelivered = 0L
  private var lastSummaryDispatched = 0L
  private var lastSummaryCompleted = 0L
  private var lastSummaryReplaced = 0L

  /** Starts a new session (generation). Returns its id. */
  fun startSession(): Long {
    decoder.stop()
    decoder.resetStats()
    changeScorer?.reset()
    synchronized(callbackLock) { callbackPts.fill(Long.MIN_VALUE) }
    sessionId = scheduler.start()
    running = true
    fed.set(0)
    completedResults.set(0)
    staleResults.set(0)
    failedInferences.set(0)
    detections.set(0)
    synchronized(samplesLock) {
      warmSamplesMs.clear()
      firstSampleMs = null
    }
    decoderFailed = false
    admitLogged.set(0)
    replacedSeen.set(0)
    queueFullSeen.set(0)
    fallbackReplacedSeen.set(0)
    protectedReplacedSeen.set(0)
    framesLogged = 0
    val now = clockNs()
    lastSummaryNs = now
    lastSummaryFed = 0
    lastSummaryDelivered = 0
    lastSummaryDispatched = 0
    lastSummaryCompleted = 0
    lastSummaryReplaced = 0
    logSink(
        "live event=session_start session=$sessionId policy=${policy.id}" +
            (if (policy == SchedulingPolicy.P2) " p2_threshold=$p2Threshold" else "") +
            " start_cap_ns=$minStartIntervalNs pool_images=${pool.size} pixel_cap_bytes=${pixelBudget.maxBytes}"
    )
    return sessionId
  }

  /**
   * Feeds one compressed HEVC frame from the camera thread. Cheap: copies nothing beyond what the
   * decoder needs and never runs inference. [csdPrimer] supplies cached VPS/SPS/PPS when the decoder
   * is created after the stream's config frame went by.
   */
  fun onCompressedFrame(
      data: ByteArray,
      width: Int,
      height: Int,
      presentationTimeUs: Long,
      isCodecConfig: Boolean,
      csdPrimer: () -> ByteArray? = { null },
  ) {
    val callbackNs = clockNs() // phone arrival at the SDK callback (monotonic), before any work
    if (!running || decoderFailed) return
    if (width <= 0 || height <= 0) return // not a usable size yet; wait for a valid frame
    if (!isCodecConfig) recordCallback(presentationTimeUs, callbackNs)
    fed.incrementAndGet()
    if (framesLogged < FRAME_LOG_COUNT) {
      framesLogged++
      logSink(
          "live event=sdk_frame session=$sessionId policy=${policy.id} n=$framesLogged width=$width height=$height " +
              "pts_us=$presentationTimeUs codec_config=$isCodecConfig bytes=${data.size}"
      )
    }
    val started = decoder.startedSize
    if (started == null || started.first != width || started.second != height) {
      if (started != null) {
        logSink(
            "live event=resolution_change session=$sessionId from=${started.first}x${started.second} " +
                "to=${width}x$height"
        )
        decoder.stop()
      }
      try {
        decoder.start(width, height)
      } catch (t: Throwable) {
        decoderFailed = true
        decoder.stop()
        logSink("live event=decoder_start_failed session=$sessionId width=$width height=$height error=$t")
        return
      }
      csdPrimer()?.let { decoder.feed(it, 0) }
    }
    decoder.feed(data, presentationTimeUs)
    maybeLogSummary()
  }

  private val preDecodedPoolMisses = AtomicLong()

  /** Pre-decoded frames refused because the pool was empty (a harness error: it must stay 0). */
  fun preDecodedPoolMisses(): Long = preDecodedPoolMisses.get()

  /**
   * EVALUATION ONLY (deterministic policy comparison): offers an already-decoded frame straight to the
   * scheduler, bypassing MediaCodec and ImageReader. Everything after admission (scheduler, the one
   * detector worker, conversion, ledger) is the production code. Must not be used together with
   * [onCompressedFrame] on the same session. Returns false if no session is running or the pool is empty.
   */
  fun offerPreDecoded(f: com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.DecodedFrame): Boolean {
    if (!running) return false
    val owned =
        pool.acquire()
            ?: run {
              preDecodedPoolMisses.incrementAndGet()
              return false
            }
    val arrivalNs = clockNs() // replay delivery time stands in for the SDK callback time
    try {
      owned.copyFromPlanar(f.width, f.height, f.ptsUs, f.y, f.u, f.v)
    } catch (t: Throwable) {
      pool.release(owned)
      preDecodedPoolMisses.incrementAndGet()
      logSink("live event=predecoded_copy_failed error=$t")
      return false
    }
    owned.callbackNs = arrivalNs
    observeChange(owned)
    fed.incrementAndGet()
    scheduler.offer(owned) // takes ownership; releases it itself on every drop path
    return true
  }

  /** Ends the session: stops accepting frames, releases the pending frame and the decoder. */
  fun stopSession() {
    if (!running) return // idempotent: close() after stopSession() must not log twice
    running = false
    decoder.stop()
    scheduler.stop()
    logSummary("session_stop")
  }

  /** Releases the worker thread. The pipeline cannot be used afterwards. */
  fun close() {
    stopSession()
    worker.shutdown()
    try {
      worker.awaitTermination(3, TimeUnit.SECONDS)
    } catch (_: InterruptedException) {}
    timerExecutor?.shutdownNow()
    ledger?.finishAll(clockNs())
    eventWriter?.close()
  }

  /** Per-session frame event files written so far (empty when frame events are disabled). */
  fun frameEventFiles(): List<java.io.File> = eventWriter?.files() ?: emptyList()

  /** Waits for queued frame-event rows to reach disk (tests / end of session). */
  fun flushFrameEvents() = eventWriter?.flush()

  fun stats(): PipelineStats =
      PipelineStats(
          policy = policy.id,
          session = sessionId,
          compressedFramesFed = fed.get(),
          decoder = decoder.stats(),
          scheduler = scheduler.stats(),
          completedResults = completedResults.get(),
          staleResults = staleResults.get(),
          failedInferences = failedInferences.get(),
          detections = detections.get(),
          poolAvailable = pool.available,
          inference = inferenceSummary(),
          ownedImagesInUse = pool.inUse,
          ownedImagesRegistered = pixelBudget.registeredImages,
          pixelBytes = pixelBudget.allocatedBytes,
          pixelBytesPeak = pixelBudget.peakBytes,
          pixelBudgetRefusals = pixelBudget.refusedGrowths,
      )

  // Scheduler events arrive for every frame (~24/s). Log admissions only for the first few and
  // latest_replaced (P0) / queue_full (P1) for the first 20 then every 20th; summary lines carry the
  // exact totals.
  private fun schedulerLog(line: String) {
    when {
      "event=admit" in line -> if (admitLogged.incrementAndGet() <= 10) logSink(line)
      "event=latest_replaced" in line -> {
        val n = replacedSeen.incrementAndGet()
        if (n <= 20 || n % 20 == 0L) logSink("$line n=$n")
      }
      "event=queue_full" in line -> {
        val n = queueFullSeen.incrementAndGet()
        if (n <= 20 || n % 20 == 0L) logSink("$line n=$n")
      }
      "event=protected_replaced" in line -> {
        val n = protectedReplacedSeen.incrementAndGet()
        if (n <= 20 || n % 20 == 0L) logSink("$line n=$n")
      }
      "event=fallback_replaced" in line -> {
        val n = fallbackReplacedSeen.incrementAndGet()
        if (n <= 20 || n % 20 == 0L) logSink("$line n=$n")
      }
      "event=dispatch " in line -> {} // per-frame; dispatch times are in the frame-event rows
      else -> logSink(line)
    }
  }

  // Runs on the single worker thread, once per dispatched job.
  private fun runJob(job: SchedulerJob<OwnedYuvFrame>) {
    var result: BottleDetectionResult? = null
    var convertMs = 0.0
    var startNs = 0L
    var endNs = 0L
    val pts = job.frame.presentationTimeUs
    try {
      val c0 = clockNs()
      val bitmap = converter.convert(job.frame)
      convertMs = (clockNs() - c0) / 1e6
      startNs = clockNs()
      result = detect(bitmap)
      endNs = clockNs()
    } catch (t: Throwable) {
      logSink("live event=inference_error session=${job.sessionId} frame_seq=${job.frameId} error=$t")
    }
    val current = scheduler.complete(job) // releases the frame and dispatches the pending one
    if (result == null) {
      failedInferences.incrementAndGet()
      ledger?.onFailed(job.sessionId, job.frameId, clockNs())
      logSink("live event=inference_failed session=${job.sessionId} frame_seq=${job.frameId} current=$current")
      return
    }
    val inferenceMs = (endNs - startNs) / 1e6
    val top = result.topScore
    ledger?.onResult(
        job.sessionId, job.frameId, current, startNs, endNs, clockNs(), convertMs, inferenceMs,
        result.bottleDetected, top,
    )
    logSink(
        "live event=inference session=${job.sessionId} policy=${policy.id} frame_seq=${job.frameId} pts_us=$pts " +
            "arrival_ns=${job.arrivalNs} dispatch_ns=${job.dispatchNs} inference_start_ns=$startNs " +
            "inference_end_ns=$endNs convert_ms=${"%.2f".format(convertMs)} " +
            "inference_ms=${"%.2f".format(inferenceMs)} bottle_detected=${result.bottleDetected} " +
            "confidence=${top?.let { "%.3f".format(it) } ?: "n/a"} image=${result.imageWidth}x${result.imageHeight} " +
            "current=$current"
    )
    if (!current) {
      staleResults.incrementAndGet()
      logSink("live event=stale_result session=${job.sessionId} policy=${policy.id} frame_seq=${job.frameId}")
      return
    }
    completedResults.incrementAndGet()
    recordInference(inferenceMs)
    if (result.bottleDetected) {
      detections.incrementAndGet()
      onBottleDetected(Sighting(job.sessionId, job.frameId, top ?: 0f))
    }
  }

  private fun recordInference(ms: Double) {
    synchronized(samplesLock) {
      if (firstSampleMs == null) {
        firstSampleMs = ms
      } else {
        warmSamplesMs.add(ms)
        if (warmSamplesMs.size > MAX_SAMPLES) warmSamplesMs.removeAt(0)
      }
    }
  }

  private fun inferenceSummary(): InferenceSummary {
    val warm: List<Double>
    val first: Double?
    synchronized(samplesLock) {
      warm = ArrayList(warmSamplesMs)
      first = firstSampleMs
    }
    val total = warm.size + (if (first != null) 1 else 0)
    if (warm.isEmpty()) {
      return InferenceSummary(total, first, 0, null, null, null, null, null)
    }
    val sorted = warm.sorted()
    val median =
        if (sorted.size % 2 == 1) sorted[sorted.size / 2]
        else (sorted[sorted.size / 2 - 1] + sorted[sorted.size / 2]) / 2
    val p95 = if (sorted.size >= 20) sorted[Math.ceil(0.95 * sorted.size).toInt() - 1] else null
    return InferenceSummary(
        sampleCount = total,
        firstMs = first,
        warmCount = warm.size,
        warmMedianMs = median,
        warmMinMs = sorted.first(),
        warmMaxMs = sorted.last(),
        warmP95Ms = p95,
        derivedCapacityFps = 1000.0 / median,
    )
  }

  private fun maybeLogSummary() {
    val now = clockNs()
    if (now - lastSummaryNs >= SUMMARY_INTERVAL_NS) logSummary("periodic")
  }

  private fun logSummary(kind: String) {
    val now = clockNs()
    val windowS = (now - lastSummaryNs).coerceAtLeast(1L) / 1e9
    val s = stats()
    val delivered = s.decoder.framesDelivered
    val fedFps = (s.compressedFramesFed - lastSummaryFed) / windowS
    val decodedFps = (delivered - lastSummaryDelivered) / windowS
    val dispatchFps = (s.scheduler.dispatched - lastSummaryDispatched) / windowS
    val completeFps = (s.completedResults - lastSummaryCompleted) / windowS
    val replaced = s.scheduler.replaced - lastSummaryReplaced
    val i = s.inference
    logSink(
        "live event=summary kind=$kind policy=${s.policy} session=${s.session} window_s=${"%.1f".format(windowS)} " +
            "arrival_fps=${"%.2f".format(fedFps)} imagereader_delivered_fps=${"%.2f".format(decodedFps)} " +
            "dispatch_fps=${"%.2f".format(dispatchFps)} completion_fps=${"%.2f".format(completeFps)} " +
            "replaced_in_window=$replaced total_offered=${s.scheduler.offered} total_dispatched=${s.scheduler.dispatched} " +
            "total_replaced=${s.scheduler.replaced} total_queue_full=${s.scheduler.queueFull} total_completed=${s.completedResults} " +
            "max_inflight=${s.scheduler.maxInFlightObserved} max_pending=${s.scheduler.maxPendingObserved} " +
            "stale=${s.staleResults} failed=${s.failedInferences} detections=${s.detections} " +
            "images_acquired=${s.decoder.imagesAcquired} images_closed=${s.decoder.imagesClosed} " +
            "acquire_errors=${s.decoder.acquireErrors} pool_drops=${s.decoder.poolExhaustedDrops} " +
            "suspect_dropped=${s.decoder.suspectDropped} codec_inputs=${s.decoder.core?.inputsQueued} " +
            "codec_outputs=${s.decoder.core?.outputs} codec_lost_inputs=${s.decoder.core?.lostInputs} " +
            "codec_queue_full=${s.decoder.core?.queueFullDrops} codec_before_irap=${s.decoder.core?.droppedBeforeIrap} " +
            "codec_reorder_seen=${s.decoder.core?.reorderSeen} codec=${s.decoder.core?.codecName} " +
            "pool_available=${s.poolAvailable} owned_images_in_use=${s.ownedImagesInUse} " +
            "owned_images_registered=${s.ownedImagesRegistered} pixel_bytes=${s.pixelBytes} " +
            "pixel_bytes_peak=${s.pixelBytesPeak} pixel_budget_refusals=${s.pixelBudgetRefusals} " +
            "ingress_replaced_derived=${(s.decoder.core?.outputs ?: 0L) - s.decoder.imagesAcquired} " +
            "total_fallback_replaced=${s.scheduler.fallbackReplaced} total_protected=${s.scheduler.protectedAdmitted} " +
            "timer_wakeups=${s.scheduler.timerWakeups} starts_deferred_by_cap=${s.scheduler.startsDeferredByCap} " +
            "infer_n=${i.sampleCount} infer_first_ms=${fmt(i.firstMs)} " +
            "warm_n=${i.warmCount} warm_median_ms=${fmt(i.warmMedianMs)} warm_min_ms=${fmt(i.warmMinMs)} " +
            "warm_max_ms=${fmt(i.warmMaxMs)} warm_p95_ms=${fmt(i.warmP95Ms)} " +
            "derived_capacity_fps=${fmt(i.derivedCapacityFps)}"
    )
    lastSummaryNs = now
    lastSummaryFed = s.compressedFramesFed
    lastSummaryDelivered = delivered
    lastSummaryDispatched = s.scheduler.dispatched
    lastSummaryCompleted = s.completedResults
    lastSummaryReplaced = s.scheduler.replaced
  }

  private fun fmt(v: Double?): String = v?.let { "%.2f".format(it) } ?: "n/a"
}
