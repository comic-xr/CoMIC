// BottleDetector - MediaPipe EfficientDet-Lite0 object detector setup
//
// Owns a MediaPipe Tasks Vision ObjectDetector configured to report only the "bottle" COCO class.
// Deliberately free of Ray-Ban SDK types so it can be driven from any frame source. Built in IMAGE
// running mode, so detect(Bitmap) is a synchronous call on whichever thread the caller chooses.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.content.Context
import android.graphics.Bitmap
import android.graphics.RectF
import android.os.SystemClock
import android.util.Log
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.objectdetector.ObjectDetector

/** One bottle detection: confidence score and bounding box in input-bitmap pixel coordinates. */
data class BottleDetection(val score: Float, val boundingBox: RectF)

/**
 * Result of one detect() call. [inferenceTimeMs] covers only the ObjectDetector.detect() call (not
 * Bitmap conversion), measured on a monotonic clock.
 */
data class BottleDetectionResult(
    val bottles: List<BottleDetection>,
    val inferenceTimeMs: Double,
    val imageWidth: Int,
    val imageHeight: Int,
) {
  val bottleDetected: Boolean
    get() = bottles.isNotEmpty()

  val topScore: Float?
    get() = bottles.maxOfOrNull { it.score }
}

class BottleDetector(private val context: Context) : AutoCloseable {

  companion object {
    private const val TAG = "CameraAccess:BottleDetector"
    const val MODEL_ASSET_PATH = "efficientdet_lite0.tflite"
    const val TARGET_CLASS = "bottle"
    const val SCORE_THRESHOLD = 0.5f
  }

  private val lock = Any()
  private var detector: ObjectDetector? = null
  private var closed = false

  val isReady: Boolean
    get() = synchronized(lock) { detector != null }

  /** Loads the model and creates the detector. Returns true if the detector is ready. */
  fun initialize(): Boolean =
      synchronized(lock) {
        if (closed) return false
        if (detector != null) return true
        try {
          val options =
              ObjectDetector.ObjectDetectorOptions.builder()
                  .setBaseOptions(BaseOptions.builder().setModelAssetPath(MODEL_ASSET_PATH).build())
                  .setRunningMode(RunningMode.IMAGE)
                  .setScoreThreshold(SCORE_THRESHOLD)
                  .setCategoryAllowlist(listOf(TARGET_CLASS))
                  .build()
          detector = ObjectDetector.createFromOptions(context, options)
          Log.i(
              TAG,
              "Detector initialized: model=$MODEL_ASSET_PATH target=$TARGET_CLASS " +
                  "threshold=$SCORE_THRESHOLD mode=IMAGE",
          )
          true
        } catch (e: Throwable) {
          // Throwable: a native-library load failure is an Error, and must not crash the camera app.
          Log.e(TAG, "Detector initialization failed (model=$MODEL_ASSET_PATH)", e)
          detector = null
          false
        }
      }

  /**
   * Runs synchronous inference on [bitmap]. Returns null if the detector is not ready or inference
   * fails (the cause is logged). The bitmap is not modified or recycled.
   */
  fun detect(bitmap: Bitmap): BottleDetectionResult? =
      synchronized(lock) {
        val activeDetector = detector
        if (activeDetector == null) {
          Log.e(TAG, "detect() called but detector is not ready")
          return null
        }
        try {
          // MediaPipe's BitmapImageBuilder requires ARGB_8888.
          val input =
              if (bitmap.config == Bitmap.Config.ARGB_8888) bitmap
              else bitmap.copy(Bitmap.Config.ARGB_8888, false)
          val mpImage = BitmapImageBuilder(input).build()
          val startNs = SystemClock.elapsedRealtimeNanos()
          val raw = activeDetector.detect(mpImage)
          val inferenceMs = (SystemClock.elapsedRealtimeNanos() - startNs) / 1_000_000.0

          val bottles =
              raw.detections().mapNotNull { detection ->
                val category = detection.categories().firstOrNull { it.categoryName() == TARGET_CLASS }
                category?.let { BottleDetection(it.score(), detection.boundingBox()) }
              }
          val result = BottleDetectionResult(bottles, inferenceMs, bitmap.width, bitmap.height)
          Log.i(
              TAG,
              "detect: bottleDetected=${result.bottleDetected} " +
                  "topScore=${result.topScore?.let { "%.3f".format(it) } ?: "n/a"} " +
                  "count=${bottles.size} inferenceMs=${"%.2f".format(inferenceMs)} " +
                  "image=${bitmap.width}x${bitmap.height}",
          )
          result
        } catch (e: Throwable) {
          Log.e(TAG, "detect() failed for ${bitmap.width}x${bitmap.height} bitmap", e)
          null
        }
      }

  override fun close() {
    synchronized(lock) {
      closed = true
      detector?.close()
      detector = null
    }
    Log.i(TAG, "Detector closed")
  }
}
