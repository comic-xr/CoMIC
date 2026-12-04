// YuvToBitmapFidelityMockTest - converted decoder output vs the platform's reference decode
//
// Real SDK frames from a MOCK device (bundled plant.mp4) go through the detector decoder, the owned
// copy and YuvToBitmapConverter. The result is compared with MediaMetadataRetriever's decode of the
// same source file at the same presentation time. This checks orientation, crop, size and colors on
// real decoder output. It is still MOCK data, not the live Ray-Ban stream.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Bitmap
import android.graphics.Matrix
import android.media.MediaMetadataRetriever
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockStreamSource
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.DetectorFrameDecoder
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class YuvToBitmapFidelityMockTest {

  private companion object {
    const val TAG = "YuvFidelityMockTest"
    const val CAPTURE = 4
  }

  /** Mean absolute per-channel difference (0..255) between two same-size bitmaps. */
  private fun meanAbsDiff(a: Bitmap, b: Bitmap): Double {
    require(a.width == b.width && a.height == b.height) { "size ${a.width}x${a.height} vs ${b.width}x${b.height}" }
    val n = a.width * a.height
    val pa = IntArray(n)
    val pb = IntArray(n)
    a.getPixels(pa, 0, a.width, 0, 0, a.width, a.height)
    b.getPixels(pb, 0, b.width, 0, 0, b.width, b.height)
    var sum = 0L
    for (i in 0 until n) {
      sum += abs(((pa[i] shr 16) and 0xFF) - ((pb[i] shr 16) and 0xFF))
      sum += abs(((pa[i] shr 8) and 0xFF) - ((pb[i] shr 8) and 0xFF))
      sum += abs((pa[i] and 0xFF) - (pb[i] and 0xFF))
    }
    return sum.toDouble() / (3.0 * n)
  }

  private fun transformed(src: Bitmap, m: Matrix): Bitmap =
      Bitmap.createBitmap(src, 0, 0, src.width, src.height, m, false)

  @Test
  fun convertedFrames_matchReferenceDecode() {
    val pool = OwnedYuvFrame.Pool(CAPTURE + 4)
    val captured = CopyOnWriteArrayList<OwnedYuvFrame>()
    val decoder =
        DetectorFrameDecoder(pool) { frame ->
          // Keep the first few frames out of the pool for comparison; return the rest.
          if (captured.size < CAPTURE && frame.presentationTimeUs > 0) captured.add(frame)
          else pool.release(frame)
        }
    MockStreamSource().use { source ->
      source.start { f ->
        if (f.isCompressed) {
          if (!decoder.isStarted) decoder.start(f.width, f.height)
          val bytes = ByteArray(f.buffer.remaining())
          val pos = f.buffer.position()
          f.buffer.get(bytes)
          f.buffer.position(pos)
          decoder.feed(bytes, f.presentationTimeUs)
        }
      }
      val deadline = System.nanoTime() + 15_000_000_000L
      while (captured.size < CAPTURE && System.nanoTime() < deadline) Thread.sleep(50)
    }
    decoder.stop()
    assertEquals("captured frames", CAPTURE, captured.size)

    val src = File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir, "plant.mp4")
    val retriever = MediaMetadataRetriever()
    retriever.setDataSource(src.absolutePath)

    val matrices =
        mapOf(
            "BT601_LIMITED" to YuvColorMatrix.BT601_LIMITED,
            "BT709_LIMITED" to YuvColorMatrix.BT709_LIMITED,
            "BT601_FULL" to YuvColorMatrix.BT601_FULL,
        )
    val identityErr = mutableMapOf<String, MutableList<Double>>()
    var orientationOk = true
    try {
      for (frame in captured) {
        val ref =
            retriever.getFrameAtTime(frame.presentationTimeUs, MediaMetadataRetriever.OPTION_CLOSEST)
                ?: error("no reference frame at ${frame.presentationTimeUs}")
        val crop = frame.cropRect
        Log.i(
            TAG,
            "frame pts_us=${frame.presentationTimeUs} decoded=${frame.width}x${frame.height} " +
                "crop=${crop.toShortString()} reference=${ref.width}x${ref.height}",
        )
        assertEquals("converted width", ref.width, crop.width())
        assertEquals("converted height", ref.height, crop.height())
        for ((name, m) in matrices) {
          val bmp = YuvToBitmapConverter(m).convert(frame)
          val err = meanAbsDiff(bmp, ref)
          identityErr.getOrPut(name) { mutableListOf() }.add(err)
        }
        // Orientation: the identity transform of the best candidate must beat flips/rotations.
        val best = YuvToBitmapConverter().convert(frame) // production default matrix
        val idErr = meanAbsDiff(best, ref)
        val flipH = transformed(best, Matrix().apply { preScale(-1f, 1f) })
        val flipV = transformed(best, Matrix().apply { preScale(1f, -1f) })
        val rot180 = transformed(best, Matrix().apply { postRotate(180f) })
        val eH = meanAbsDiff(flipH, ref)
        val eV = meanAbsDiff(flipV, ref)
        val e180 = meanAbsDiff(rot180, ref)
        Log.i(
            TAG,
            "orientation pts=${frame.presentationTimeUs}: identity=${"%.2f".format(idErr)} " +
                "flipH=${"%.2f".format(eH)} flipV=${"%.2f".format(eV)} rot180=${"%.2f".format(e180)}",
        )
        if (!(idErr < eH && idErr < eV && idErr < e180)) orientationOk = false
      }
    } finally {
      retriever.release()
      captured.forEach { pool.release(it) }
    }
    for ((name, errs) in identityErr) {
      Log.i(TAG, "matrix $name meanAbsDiff per frame=${errs.map { "%.2f".format(it) }} mean=${"%.2f".format(errs.average())}")
    }
    val defaultMean = identityErr.getValue("BT709_LIMITED").average()
    assertTrue("default matrix mean abs diff too high: $defaultMean", defaultMean < 2.0)
    assertTrue(
        "default (BT709_LIMITED) must not be worse than the alternatives",
        identityErr.all { (_, e) -> defaultMean <= e.average() + 1e-9 },
    )
    assertTrue("identity orientation must have the lowest error", orientationOk)
    assertTrue("pool must be whole", pool.available == CAPTURE + 4)
  }
}
