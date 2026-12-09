// FrameChange - adapter from the app's decoded frame to the pure change scorer (Week 4, P2 design)
//
// Not wired into the live pipeline yet: this step only proves the score itself. Uses plane 0 (Y) and the crop
// rectangle of an OwnedYuvFrame, which is exactly the region the detector converts to a bitmap.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.change

import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.OwnedYuvFrame

fun ChangeScorer.score(frame: OwnedYuvFrame): Double {
  val p = frame.planes[0]
  val c = frame.cropRect
  return score(p.data, p.rowStride, p.pixelStride, c.left, c.top, c.width(), c.height())
}
