// BottleDetectorValidationTest - still-image validation of the bottle detector
//
// Runs the real EfficientDet-Lite0 detector on still images: a positive image that contains a bottle
// and a negative control (bundled plant.png) that does not. Requires only the device; no glasses.
// The positive photo is NOT stored in the repo. Push it into the app's private files dir first:
//   adb push photo.jpg /data/local/tmp/bottle_positive.jpg
//   adb shell run-as <app package> sh -c \
//     'mkdir -p files/validation && cp /data/local/tmp/bottle_positive.jpg files/validation/'
// Without that file the positive test is skipped (assumption failure), not passed.
// The positive test asserts the original criterion (bottle score >= 0.5). It FAILED on every
// ground-truth bottle image tried (see docs/step4-detector-validation.md); do not weaken it to pass.
// Warm median is the true median of WARM_RUNS samples.
// Run via adb (not connectedAndroidTest, which uninstalls the app and wipes its registration):
//   adb shell am instrument -w -e class \
//     com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.BottleDetectorValidationTest \
//     com.meta.wearable.dat.externalsampleapps.cameraaccess.test/androidx.test.runner.AndroidJUnitRunner

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.After
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class BottleDetectorValidationTest {

  companion object {
    private const val TAG = "BottleValidation"
    private const val POSITIVE_FILE = "validation/bottle_positive.jpg"
    private const val NEGATIVE_ASSET = "plant.png"
    private const val WARM_RUNS = 10
  }

  private lateinit var detector: BottleDetector

  @Before
  fun setUp() {
    // targetContext owns efficientdet_lite0.tflite (main assets).
    detector = BottleDetector(InstrumentationRegistry.getInstrumentation().targetContext)
    assertTrue("Detector failed to initialize", detector.initialize())
  }

  @After
  fun tearDown() {
    detector.close()
  }

  @Test
  fun positiveImage_bottleDetected() {
    val file = File(InstrumentationRegistry.getInstrumentation().targetContext.filesDir, POSITIVE_FILE)
    assumeTrue("Positive photo not found at $file", file.exists())
    val result = runAndLog("POSITIVE", file.name, loadFile(file))
    assertTrue("Expected a bottle in ${file.name}", result.bottleDetected)
    assertTrue(
        "Expected score >= ${BottleDetector.SCORE_THRESHOLD}, got ${result.topScore}",
        (result.topScore ?: 0f) >= BottleDetector.SCORE_THRESHOLD,
    )
  }

  @Test
  fun negativeControl_noBottleDetected() {
    val result = runAndLog("NEGATIVE", NEGATIVE_ASSET, loadAsset(NEGATIVE_ASSET))
    assertTrue("Expected no bottle in $NEGATIVE_ASSET, got ${result.bottles}", !result.bottleDetected)
  }

  /** First call is the cold run (includes lazy warm-up); then [WARM_RUNS] warm runs, median logged. */
  private fun runAndLog(label: String, assetName: String, bitmap: Bitmap): BottleDetectionResult {
    val cold = detector.detect(bitmap)
    assertNotNull("detect() returned null for $assetName", cold)
    val warmMs =
        List(WARM_RUNS) { detector.detect(bitmap)!!.inferenceTimeMs }.sorted()
    Log.i(
        TAG,
        "$label asset=$assetName image=${cold!!.imageWidth}x${cold.imageHeight} " +
            "bottleDetected=${cold.bottleDetected} " +
            "scores=${cold.bottles.map { "%.3f".format(it.score) }} " +
            "boxes=${cold.bottles.map { it.boundingBox.toShortString() }} " +
            "coldMs=${"%.2f".format(cold.inferenceTimeMs)} " +
            "warmMedianMs=${"%.2f".format((warmMs[WARM_RUNS / 2 - 1] + warmMs[WARM_RUNS / 2]) / 2)} " +
            "warmMinMs=${"%.2f".format(warmMs.first())} warmMaxMs=${"%.2f".format(warmMs.last())}",
    )
    return cold
  }

  // ImageDecoder applies EXIF orientation and yields a software ARGB_8888 bitmap.
  private fun loadAsset(name: String): Bitmap {
    val assets = InstrumentationRegistry.getInstrumentation().context.assets
    return decode(ImageDecoder.createSource(assets, name))
  }

  private fun loadFile(file: File): Bitmap = decode(ImageDecoder.createSource(file))

  private fun decode(source: ImageDecoder.Source): Bitmap =
      ImageDecoder.decodeBitmap(source) { decoder, _, _ ->
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
      }
}
