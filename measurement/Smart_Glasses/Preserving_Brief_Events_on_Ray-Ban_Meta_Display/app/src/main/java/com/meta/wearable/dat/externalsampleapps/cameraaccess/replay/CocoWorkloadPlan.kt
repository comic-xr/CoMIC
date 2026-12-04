// CocoWorkloadPlan - the frozen layout of the controlled labelled image-sequence workload (pure JVM)
//
// Inputs are the 11 positive and 6 control roles chosen by selection rule v1 (docs/week3-dataset-provenance.md).
// Layout, fixed before any detector result was seen:
//   background(control 0), then for each positive rank r = 0..10: event(positive r), background(control (r+1) mod 6)
// Event length: even rank -> 0.5 s (12 frames), odd rank -> 1.5 s (36 frames); the proposal's two durations only.
// Each background lasts 3 s (72 frames): longer than the worst-case P1 queue wait (about 4 inference times,
// roughly 1.2 s), so one event does not still occupy the queue when the next one starts.
// Ground truth is the label of the source image (COCO annotations); nothing here reads detector output.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

data class RoleImage(val label: String, val rank: Int, val imageId: String, val fileName: String)

object CocoWorkloadPlan {
  const val BACKGROUND_FRAMES = 72 // 3 s at 24 fps
  const val SHORT_FRAMES = 12 // 0.5 s
  const val LONG_FRAMES = 36 // 1.5 s

  /** Lines "label,rank,image_id,file_name" (header and blank lines ignored). */
  fun parseRoles(csv: String): List<RoleImage> =
      csv.lines().map { it.trim() }.filter { it.isNotEmpty() && !it.startsWith("label") }.map {
        val f = it.split(",")
        require(f.size == 4) { "bad role line: $it" }
        RoleImage(f[0], f[1].toInt(), f[2], f[3])
      }

  fun durationClass(rank: Int) = if (rank % 2 == 0) "0.5s" else "1.5s"

  fun segments(roles: List<RoleImage>): List<WorkloadSegment> {
    val pos = roles.filter { it.label == "positive" }.sortedBy { it.rank }
    val ctl = roles.filter { it.label == "control" }.sortedBy { it.rank }
    require(pos.isNotEmpty() && ctl.isNotEmpty())
    require(pos.map { it.rank } == pos.indices.toList() && ctl.map { it.rank } == ctl.indices.toList()) { "ranks must be 0..n-1" }
    val out = ArrayList<WorkloadSegment>()
    out.add(WorkloadSegment(ctl[0].imageId, false, BACKGROUND_FRAMES))
    for (p in pos) {
      val short = p.rank % 2 == 0
      out.add(WorkloadSegment(p.imageId, true, if (short) SHORT_FRAMES else LONG_FRAMES, durationClass(p.rank)))
      out.add(WorkloadSegment(ctl[(p.rank + 1) % ctl.size].imageId, false, BACKGROUND_FRAMES))
    }
    return out
  }
}
