// DetectorFrameDecoder - second HEVC decode path that yields CPU-readable frames
//
// Decodes the same compressed HEVC stream as the preview, but into an ImageReader (YUV_420_888)
// instead of the preview Surface, using DetectorHevcDecoder. The preview decoder is not touched. A
// Surface-configured MediaCodec exposes no CPU-readable output, which is why a separate decoder is
// needed. Frames the decoder flags as suspect (decoded against a lost reference) are discarded.
//
// Every decoded image is handled the same way: acquireLatestImage() (older queued images are
// dropped by the ImageReader), a plain copy into a pooled OwnedYuvFrame, and the Image is closed
// right away. No Image is retained, and no work or queue is created per frame.
//
// One frame is held back until the NEXT image arrives (or FLUSH_DELAY_MS passes) before it is
// forwarded: a loss is only detected when the output after it appears, and the output just before a
// loss must still be droppable. The holding costs one frame of latency and one pooled buffer.
//
// start()/feed()/stop() are called from the camera frame thread; onFrame is invoked on this class's
// ImageReader thread and receives ownership of the frame (the receiver must release it to the pool).

package com.meta.wearable.dat.externalsampleapps.cameraaccess.stream

import android.graphics.ImageFormat
import android.media.Image
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.OwnedYuvFrame
import java.util.concurrent.atomic.AtomicLong

class DetectorFrameDecoder(
    private val pool: OwnedYuvFrame.Pool,
    // Experiment knobs; the defaults are the production configuration.
    private val maxImages: Int = 3,
    private val allowFrameDrop: Boolean = true,
    private val gateSuspectFrames: Boolean = true,
    // Evaluated each time the decoder starts. CameraViewModel selects the production default.
    private val preferHardware: () -> Boolean = { false },
    private val onFrame: (OwnedYuvFrame) -> Unit,
) {

  companion object {
    private const val TAG = "CameraAccess:DetectorDecoder"
    private const val LAYOUT_LOG_FRAMES = 3
    private const val FLUSH_DELAY_MS = 120L
  }

  data class Stats(
      val imageAvailableCallbacks: Long,
      val imagesAcquired: Long,
      val imagesClosed: Long,
      val acquireErrors: Long,
      val poolExhaustedDrops: Long,
      val suspectDropped: Long,
      val framesDelivered: Long,
      val core: DetectorHevcDecoder.Stats?,
  )

  private val callbacks = AtomicLong()
  private val acquired = AtomicLong()
  private val closed = AtomicLong()
  private val acquireErrors = AtomicLong()
  private val poolDrops = AtomicLong()
  private val suspectDropped = AtomicLong()
  private val delivered = AtomicLong()

  private val lock = Any()
  private var thread: HandlerThread? = null
  private var reader: ImageReader? = null
  private var decoder: DetectorHevcDecoder? = null

  @Volatile private var layoutLogged = 0

  // Reader-thread only: the frame held back until the next image (see class comment).
  private var candidate: OwnedYuvFrame? = null
  private var readerHandler: Handler? = null
  private val flushRunnable = Runnable { flushCandidate() }
  @Volatile private var lastCoreStats: DetectorHevcDecoder.Stats? = null

  internal fun recentLostForTest(): List<Pair<Long, Boolean>> = synchronized(lock) { decoder?.recentLost() ?: emptyList() }

  /** Zeroes the counters (called at the start of a pipeline session so windows start clean). */
  fun resetStats() {
    callbacks.set(0)
    acquired.set(0)
    closed.set(0)
    acquireErrors.set(0)
    poolDrops.set(0)
    suspectDropped.set(0)
    delivered.set(0)
    lastCoreStats = null
  }

  val isStarted: Boolean
    get() = synchronized(lock) { decoder != null }

  /** The (width, height) this decoder was started with, or null when stopped. */
  var startedSize: Pair<Int, Int>? = null
    private set

  fun stats() =
      Stats(
          callbacks.get(), acquired.get(), closed.get(), acquireErrors.get(), poolDrops.get(),
          suspectDropped.get(), delivered.get(), synchronized(lock) { decoder?.stats() ?: lastCoreStats },
      )

  /** Starts decoding into a new ImageReader of the given nominal size. No-op if already started. */
  fun start(width: Int, height: Int) {
    synchronized(lock) {
      if (decoder != null) return
      // Create the reader first: it can throw (e.g. invalid size) and must not leak the thread.
      val r = ImageReader.newInstance(width, height, ImageFormat.YUV_420_888, maxImages)
      val t = HandlerThread("DetectorFrameReader")
      try {
        t.start()
        readerHandler = Handler(t.looper)
        r.setOnImageAvailableListener({ onImageAvailable(it) }, readerHandler)
      } catch (e: Throwable) {
        r.close()
        t.quitSafely()
        throw e
      }
      val hardware = preferHardware()
      val d = DetectorHevcDecoder(allowFrameDrop, hardware)
      thread = t
      reader = r
      decoder = d
      startedSize = Pair(width, height)
      layoutLogged = 0
      d.start(width, height, r.surface)
      Log.i(TAG, "started: requested ${width}x$height format=YUV_420_888 maxImages=$maxImages preferHardware=$hardware")
    }
  }

  /** Feeds one compressed HEVC access unit (Annex B bytes, as delivered by the SDK). */
  fun feed(data: ByteArray, presentationTimeUs: Long) {
    // feed() only classifies the access unit and enqueues; decoding happens on the decoder thread.
    decoder?.feed(data, presentationTimeUs)
  }

  fun stop() {
    val d: DetectorHevcDecoder?
    val r: ImageReader?
    val t: HandlerThread?
    synchronized(lock) {
      d = decoder
      r = reader
      t = thread
      decoder = null
      reader = null
      thread = null
      startedSize = null
    }
    // Stop the codec first so nothing renders into the reader while it is being closed.
    d?.let {
      lastCoreStats = it.stats()
      it.stop()
    }
    r?.setOnImageAvailableListener(null, null)
    r?.close()
    t?.quitSafely()
    try {
      t?.join(1000)
    } catch (_: InterruptedException) {}
    candidate?.let { pool.release(it) } // the held-back frame is never forwarded after stop
    candidate = null
    readerHandler = null
    if (d != null) Log.i(TAG, "stopped: ${stats()}")
  }

  private fun onImageAvailable(imageReader: ImageReader) {
    callbacks.incrementAndGet()
    val image: Image? =
        try {
          imageReader.acquireLatestImage()
        } catch (e: IllegalStateException) {
          acquireErrors.incrementAndGet()
          Log.e(TAG, "acquireLatestImage failed: ${e.message}")
          null
        }
    if (image == null) return
    acquired.incrementAndGet()
    try {
      val ptsUs = image.timestamp / 1000
      if (layoutLogged < LAYOUT_LOG_FRAMES) {
        layoutLogged++
        logLayout(image)
      }
      val frame = pool.acquire()
      if (frame == null) {
        poolDrops.incrementAndGet()
        return
      }
      try {
        // Image.getTimestamp() is in nanoseconds; the decoder rendered with the buffer's PTS (us).
        frame.copyFrom(image, ptsUs)
      } catch (e: Throwable) {
        pool.release(frame)
        Log.e(TAG, "copy failed: ${e.message}", e)
        return
      }
      // Hold this frame; forward the previous one now that its successor's output was accounted.
      val previous = candidate
      candidate = frame
      if (previous != null) forward(previous)
      readerHandler?.let {
        it.removeCallbacks(flushRunnable)
        it.postDelayed(flushRunnable, FLUSH_DELAY_MS)
      }
    } finally {
      image.close()
      closed.incrementAndGet()
    }
  }

  private fun flushCandidate() {
    val held = candidate ?: return
    candidate = null
    forward(held)
  }

  /** Delivers [frame] unless the decoder has flagged it as decoded against a lost reference. */
  private fun forward(frame: OwnedYuvFrame) {
    // A suspect frame was decoded against a lost reference: never hand it to the detector.
    val suspect = synchronized(lock) { decoder }?.isSuspect(frame.presentationTimeUs) == true
    if (suspect && gateSuspectFrames) {
      suspectDropped.incrementAndGet()
      pool.release(frame)
      return
    }
    frame.suspect = suspect
    delivered.incrementAndGet()
    onFrame(frame)
  }

  private fun logLayout(image: Image) {
    val p = image.planes
    Log.i(
        TAG,
        "image layout: ${image.width}x${image.height} format=${image.format} " +
            "crop=${image.cropRect.toShortString()} ts_ns=${image.timestamp} planes=${p.size} " +
            "Y(row=${p[0].rowStride},px=${p[0].pixelStride},len=${p[0].buffer.remaining()}) " +
            "U(row=${p[1].rowStride},px=${p[1].pixelStride},len=${p[1].buffer.remaining()}) " +
            "V(row=${p[2].rowStride},px=${p[2].pixelStride},len=${p[2].buffer.remaining()})",
    )
  }
}
