// ClipReplayRunner - replays a recorded clip into a LiveDetectionPipeline at its recorded timing
//
// The replay thread only hands compressed frames to the pipeline (cheap, never inference), so
// inference cannot pause the source; lateness against the recorded timeline is measured by
// ReplayDriver and reported in the run manifest. The same clip fed to P0 and P1 pipelines is the
// controlled-input comparison. Detector numeric behaviour on the same input is checked separately
// (CP5), not assumed. Runtime behaviour on a device is PENDING VERIFICATION in Week 3.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.LiveDetectionPipeline
import java.io.File

class ClipReplayRunner(
    private val gitCommit: String,
    private val clockNs: () -> Long = System::nanoTime,
) {
  /**
   * Replays [clipDir] into [pipeline] (which must be a fresh instance for the policy under test).
   * Waits up to [drainTimeoutMs] for the in-flight frame, then stops the session. Frame-event files
   * are flushed before the manifest is written. Returns the manifest (also written to [outDir]).
   */
  fun run(
      clipDir: File,
      pipeline: LiveDetectionPipeline,
      outDir: File,
      speed: Double = 1.0,
      drainTimeoutMs: Long = 10_000,
  ): RunManifest {
    val reader = ClipReader(clipDir)
    val startWall = System.currentTimeMillis()
    pipeline.startSession()
    val driver = ReplayDriver(clockNs)
    val stats =
        driver.run(reader.frames(), speed) { f ->
          pipeline.onCompressedFrame(f.data, f.width, f.height, f.ptsUs, f.isCodecConfig)
        }
    val end = clockNs() + drainTimeoutMs * 1_000_000
    while (clockNs() < end && pipeline.stats().scheduler.inFlight > 0) Thread.sleep(20)
    pipeline.stopSession()
    pipeline.flushFrameEvents()
    val manifest =
        RunManifest(
            runId = "${reader.manifest.clipId}-${pipeline.policy.id}-$startWall",
            clipId = reader.manifest.clipId,
            policy = pipeline.policy.id,
            startWallMs = startWall,
            gitCommit = gitCommit,
            framesDelivered = stats.frames,
            replaySpanNs = stats.spanNs,
            maxReplayLatenessNs = stats.maxLatenessNs,
            lateOver10msFrames = stats.lateOver10msFrames,
            replaySpeed = speed,
            resultFiles = pipeline.frameEventFiles().map { it.name },
        )
    manifest.writeTo(outDir)
    return manifest
  }
}
