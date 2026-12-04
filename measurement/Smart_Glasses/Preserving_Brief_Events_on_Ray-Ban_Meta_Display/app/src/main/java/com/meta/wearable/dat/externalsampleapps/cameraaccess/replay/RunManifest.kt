// RunManifest - one JSON file describing a replay run, written next to its frame-event files
//
// Records what was run (clip, policy, fixed configuration), when, and where the per-frame results
// are, so a P0 run and a P1 run on the same clip can be compared and traced back to a commit.
// Pure JVM.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.io.File

data class RunManifest(
    val runId: String,
    val clipId: String,
    val policy: String,
    val startWallMs: Long,
    val gitCommit: String,
    val framesDelivered: Int,
    val replaySpanNs: Long,
    val maxReplayLatenessNs: Long,
    val lateOver10msFrames: Int,
    val replaySpeed: Double,
    val resultFiles: List<String>,
    val config: String = CONFIG,
    val version: Int = 1,
) {
  fun toJson(): String =
      "{\"version\":$version,\"run_id\":${q(runId)},\"clip_id\":${q(clipId)},\"policy\":${q(policy)}," +
          "\"start_wall_ms\":$startWallMs,\"git_commit\":${q(gitCommit)},\"frames_delivered\":$framesDelivered," +
          "\"replay_span_ns\":$replaySpanNs,\"max_replay_lateness_ns\":$maxReplayLatenessNs," +
          "\"late_over_10ms_frames\":$lateOver10msFrames,\"replay_speed\":$replaySpeed," +
          "\"config\":${q(config)},\"result_files\":[${resultFiles.joinToString(",") { q(it) }}]}"

  fun writeTo(dir: File): File {
    dir.mkdirs()
    return File(dir, "run-$runId.json").also { it.writeText(toJson() + "\n") }
  }

  companion object {
    /** The fixed configuration shared by every policy (see docs/week3-continuation.md). */
    const val CONFIG =
        "MEDIUM 24fps HEVC compressVideo=true; EfficientDet-Lite0 bottle thr=0.5 IMAGE CPU/XNNPACK; 1 detector worker"

    private fun q(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""
  }
}
