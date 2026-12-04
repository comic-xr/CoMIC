// LumaThumbnail - fixed 96 x 72 grayscale thumbnail from a luma (Y) plane (Week 4, P2 design)
//
// The proposal's change signal starts from a 96 x 72 grayscale thumbnail "produced with the same fixed
// aspect-ratio handling". Handling chosen here: the whole visible area (crop rectangle) is STRETCHED to 96 x 72 by
// exact area averaging, never letterboxed or cropped further. Glasses frames are portrait (504x896, later 360x640), so
// the stretch is strongly non-uniform; that is acceptable for a change signal because it is applied identically to
// every frame. A frame is the Y plane of YUV, i.e. already grayscale: no colour conversion happens.
//
// Cost is O(visible pixels) with one sequential pass, no allocation per call (the Workspace is reused), and the
// source must be at least 96 x 72. Cell boundaries use integer floor mapping (x * 96 / width), so cell sizes differ
// by at most one pixel and every source pixel contributes to exactly one cell. Pure Kotlin (no Android types).

package com.meta.wearable.dat.externalsampleapps.cameraaccess.change

object LumaThumbnail {
  const val WIDTH = 96
  const val HEIGHT = 72
  const val SIZE = WIDTH * HEIGHT

  /** Reusable scratch space. One per thread of use; not thread-safe. */
  class Workspace {
    internal val sums = IntArray(SIZE)
    internal val rowCounts = IntArray(HEIGHT)
    internal val colCounts = IntArray(WIDTH)
    internal var colMap = IntArray(0)
    internal var mapWidth = -1

    internal fun prepare(width: Int, height: Int) {
      if (mapWidth != width) {
        colMap = IntArray(width) { (it.toLong() * WIDTH / width).toInt() }
        mapWidth = width
      }
      colCounts.fill(0)
      for (c in colMap) colCounts[c]++
      rowCounts.fill(0)
      for (y in 0 until height) rowCounts[(y.toLong() * HEIGHT / height).toInt()]++
      sums.fill(0)
    }
  }

  /**
   * Writes the thumbnail of the [width] x [height] region whose top-left is ([left], [top]) in [y] into [out]
   * (row-major, [SIZE] bytes, unsigned gray levels). [rowStride] and [pixelStride] describe the plane layout as
   * in android.media.Image. Throws if the region is smaller than 96 x 72 or reads outside [y].
   */
  fun compute(
      y: ByteArray,
      rowStride: Int,
      pixelStride: Int,
      left: Int,
      top: Int,
      width: Int,
      height: Int,
      out: ByteArray,
      ws: Workspace,
  ) {
    require(width >= WIDTH && height >= HEIGHT) { "region ${width}x$height is smaller than ${WIDTH}x$HEIGHT" }
    require(out.size >= SIZE) { "out too small" }
    require(pixelStride >= 1 && rowStride >= width * pixelStride - pixelStride + 1) { "bad strides" }
    val last = (top + height - 1).toLong() * rowStride + (left + width - 1).toLong() * pixelStride
    require(left >= 0 && top >= 0 && last < y.size) { "region reads outside the plane" }
    ws.prepare(width, height)
    val sums = ws.sums
    val colMap = ws.colMap
    for (row in 0 until height) {
      val oy = (row.toLong() * HEIGHT / height).toInt() * WIDTH
      var idx = (top + row) * rowStride + left * pixelStride
      for (col in 0 until width) {
        sums[oy + colMap[col]] += y[idx].toInt() and 0xFF
        idx += pixelStride
      }
    }
    for (oy in 0 until HEIGHT) {
      for (ox in 0 until WIDTH) {
        val n = ws.rowCounts[oy] * ws.colCounts[ox]
        out[oy * WIDTH + ox] = ((sums[oy * WIDTH + ox] + n / 2) / n).toByte() // rounded mean
      }
    }
  }
}
