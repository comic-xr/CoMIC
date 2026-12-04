// DecodedReplayRunner - plays a DecodedWorkload into a LiveDetectionPipeline (evaluation only)
//
// Pixels are prepared before the clock starts (one DecodedFrame per workload frame sharing its image's
// arrays), then ReplayDriver delivers frame i at start + arrivalOffset_i on the monotonic clock and
// hands it to pipeline.offerPreDecoded(). Inference never pauses the source; lateness is measured per
// frame. Nothing is dropped by the harness: every workload frame reaches the scheduler, so the
// scheduler-entering sequence is exactly the workload. Writes inputs.jsonl (what was offered and when)
// and truth.jsonl (ground truth) next to the run manifest.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.LiveDetectionPipeline
import java.io.File

class DecodedRunResult(
    val manifest: RunManifest,
    /** Indices of frames offered to the scheduler, in order. */
    val offeredIndices: List<Int>,
    val poolMisses: Long,
    val inputsFile: File,
    val truthFile: File,
)

class DecodedReplayRunner(
    private val gitCommit: String,
    private val clockNs: () -> Long = System::nanoTime,
) {
  /**
   * [images] maps image id to its decoded pixels; [workload] picks them per frame. [pipeline] must be a
   * fresh instance for the policy under test. [workloadId] names the workload in manifests.
   */
  fun run(
      workloadId: String,
      workload: List<WorkloadFrame>,
      images: Map<String, I420>,
      pipeline: LiveDetectionPipeline,
      outDir: File,
      drainTimeoutMs: Long = 15_000,
  ): DecodedRunResult {
    outDir.mkdirs()
    val crcByImage = HashMap<String, Long>()
    val decoded =
        workload.map { wf ->
          val img = images[wf.imageId] ?: error("missing image ${wf.imageId}")
          DecodedFrame(wf.index, wf.ptsUs, img.width, img.height, img.y, img.u, img.v, wf.imageId).also {
            crcByImage.getOrPut(wf.imageId) { it.pixelCrc() }
          }
        }
    val offered = ArrayList<Int>(decoded.size)
    val inputs = StringBuilder()
    val startWall = System.currentTimeMillis()
    pipeline.startSession()
    val stats =
        ReplayDriver(clockNs).runTimed(decoded.asSequence(), { workload[it.index].arrivalOffsetNs }) { f, lateness ->
          val ok = pipeline.offerPreDecoded(f)
          if (ok) offered.add(f.index)
          inputs.append(
              "{\"frame_index\":${f.index},\"pts_us\":${f.ptsUs},\"scheduled_offset_ns\":${workload[f.index].arrivalOffsetNs}," +
                  "\"image_id\":\"${f.imageId}\",\"pixel_crc\":${crcByImage[f.imageId]},\"offered\":$ok,\"lateness_ns\":$lateness}\n"
          )
        }
    val end = clockNs() + drainTimeoutMs * 1_000_000
    while (clockNs() < end && pipeline.stats().scheduler.inFlight > 0) Thread.sleep(20)
    pipeline.stopSession()
    pipeline.flushFrameEvents()
    val inputsFile = File(outDir, "inputs.jsonl").also { it.writeText(inputs.toString()) }
    val truthFile = File(outDir, "truth.jsonl").also { it.writeText(DecodedWorkload.truthJsonl(workload)) }
    val manifest =
        RunManifest(
            runId = "$workloadId-${pipeline.policy.id}-$startWall",
            clipId = workloadId,
            policy = pipeline.policy.id,
            startWallMs = startWall,
            gitCommit = gitCommit,
            framesDelivered = stats.frames,
            replaySpanNs = stats.spanNs,
            maxReplayLatenessNs = stats.maxLatenessNs,
            lateOver10msFrames = stats.lateOver10msFrames,
            replaySpeed = 1.0,
            resultFiles = pipeline.frameEventFiles().map { it.name },
            config = RunManifest.CONFIG + "; input=PRE-DECODED (no MediaCodec/ImageReader)",
        )
    manifest.writeTo(outDir)
    return DecodedRunResult(manifest, offered, pipeline.preDecodedPoolMisses(), inputsFile, truthFile)
  }
}
