// DetectorFrameDecoderMockTest - second decoder -> ImageReader -> owned YUV, on a MOCK stream
//
// Feeds real SDK compressed VideoFrames (from a MockDeviceKit device playing a bundled file) to the
// detector decoder and checks that CPU-readable images arrive and are closed. This does NOT show
// live Ray-Ban behavior; it only establishes decoder/ImageReader behavior on this phone.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.meta.wearable.dat.camera.types.VideoFrame
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockStreamSource
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.DetectorFrameDecoder
import android.media.MediaMetadataRetriever
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DetectorFrameDecoderMockTest {

  private companion object {
    const val TAG = "DetectorDecoderMockTest"
    const val RUN_MS = 8_000L
  }

  @Test
  fun mockStream_decodesToCpuReadableImages_andClosesThem() {
    val pool = OwnedYuvFrame.Pool(3)
    val delivered = CopyOnWriteArrayList<String>()
    val deliveredCount = AtomicLong()
    val decodedPts = CopyOnWriteArrayList<Long>()
    val sdkPts = CopyOnWriteArrayList<Long>()
    val decoder =
        DetectorFrameDecoder(pool) { frame ->
          deliveredCount.incrementAndGet()
          decodedPts.add(frame.presentationTimeUs)
          if (delivered.size < 3) {
            delivered.add(
                "${frame.width}x${frame.height} crop=${frame.cropRect.toShortString()} " +
                    "pts_us=${frame.presentationTimeUs} " +
                    "Y(row=${frame.planes[0].rowStride},px=${frame.planes[0].pixelStride}) " +
                    "U(row=${frame.planes[1].rowStride},px=${frame.planes[1].pixelStride}) " +
                    "V(row=${frame.planes[2].rowStride},px=${frame.planes[2].pixelStride})"
            )
          }
          pool.release(frame)
        }

    val sdkFrames = AtomicLong()
    val sdkCompressed = AtomicLong()
    val sdkConfig = AtomicLong()
    val sizes = CopyOnWriteArrayList<String>()
    var firstArrivalNs = 0L
    var lastArrivalNs = 0L
    val firstFrames = CopyOnWriteArrayList<String>()

    MockStreamSource().use { source ->
      source.start { f: VideoFrame ->
        val now = System.nanoTime()
        if (firstArrivalNs == 0L) firstArrivalNs = now
        lastArrivalNs = now
        sdkFrames.incrementAndGet()
        if (!f.isCodecConfig) sdkPts.add(f.presentationTimeUs)
        if (f.isCompressed) sdkCompressed.incrementAndGet()
        if (f.isCodecConfig) sdkConfig.incrementAndGet()
        val size = "${f.width}x${f.height}"
        if (!sizes.contains(size)) sizes.add(size)
        if (firstFrames.size < 4) {
          firstFrames.add(
              "size=$size compressed=${f.isCompressed} codecConfig=${f.isCodecConfig} " +
                  "pts_us=${f.presentationTimeUs} bytes=${f.buffer.remaining()}"
          )
        }
        if (f.isCompressed) {
          if (!decoder.isStarted) decoder.start(f.width, f.height)
          val bytes = ByteArray(f.buffer.remaining())
          val pos = f.buffer.position()
          f.buffer.get(bytes)
          f.buffer.position(pos)
          decoder.feed(bytes, f.presentationTimeUs)
        }
      }
      Thread.sleep(RUN_MS)
    }
    decoder.stop()

    val stats = decoder.stats()
    val spanS = (lastArrivalNs - firstArrivalNs) / 1e9
    Log.i(TAG, "MOCK stream first SDK frames: ${firstFrames.toList()}")
    Log.i(TAG, "MOCK stream distinct VideoFrame sizes: ${sizes.toList()}")
    Log.i(
        TAG,
        "MOCK SDK frames=${sdkFrames.get()} compressed=${sdkCompressed.get()} " +
            "codecConfig=${sdkConfig.get()} span_s=${"%.2f".format(spanS)} " +
            "arrival_fps=${"%.2f".format(if (spanS > 0) (sdkFrames.get() - 1) / spanS else 0.0)}",
    )
    Log.i(TAG, "decoder first delivered frames: ${delivered.toList()}")
    Log.i(
        TAG,
        "decoder stats: $stats decoded_fps_approx=${"%.2f".format(stats.imageAvailableCallbacks / (RUN_MS / 1000.0))} " +
            "poolAvailableAfter=${pool.available}",
    )

    // Where were frames lost? Compare decoded PTS against the SDK's payload-frame PTS.
    val sdkSet = sdkPts.toList()
    val decSet = decodedPts.toSet()
    val missing = sdkSet.filter { it !in decSet }
    val unknownTs = decodedPts.filter { it !in sdkSet.toSet() }
    val firstDecoded = decodedPts.firstOrNull() ?: -1L
    val missingBeforeFirst = missing.count { it < firstDecoded }
    val missingAfterFirst = missing.size - missingBeforeFirst
    Log.i(
        TAG,
        "PTS check: sdkPayloadFrames=${sdkSet.size} decoded=${decodedPts.size} missing=${missing.size} " +
            "(before first decoded pts=$firstDecoded: $missingBeforeFirst, after: $missingAfterFirst) " +
            "decodedPtsNotInSdk=${unknownTs.size} " +
            "firstMissingAfter=${missing.filter { it >= firstDecoded }.take(8)}",
    )
    // Native size of the mock's source file, for comparison with the decoded image size.
    run {
      val f = File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir, "plant.mp4")
      val r = MediaMetadataRetriever()
      try {
        r.setDataSource(f.absolutePath)
        Log.i(
            TAG,
            "mock source file plant.mp4: ${r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)}x" +
                "${r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)} " +
                "rotation=${r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)} " +
                "fps=${r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_CAPTURE_FRAMERATE)}",
        )
      } finally {
        r.release()
      }
    }

    assertTrue("no SDK frames arrived", sdkFrames.get() > 0)
    assertTrue("no compressed frames", sdkCompressed.get() > 0)
    assertTrue("ImageReader delivered no images", stats.framesDelivered > 5)
    assertEquals("every acquired Image must be closed", stats.imagesAcquired, stats.imagesClosed)
    assertEquals("acquire errors", 0L, stats.acquireErrors)
    assertEquals("pool must be whole after stop", 3, pool.available)
  }
}
