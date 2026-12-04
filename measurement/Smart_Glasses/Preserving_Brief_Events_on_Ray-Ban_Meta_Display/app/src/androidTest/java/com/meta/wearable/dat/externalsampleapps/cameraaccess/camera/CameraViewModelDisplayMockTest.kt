// CameraViewModelDisplayMockTest - detection -> glasses update path on a MOCK display-capable device
//
// A FAKE detector (test-only hook on the ViewModel) reports a bottle for every dispatched frame, so
// this exercises the real wiring: pipeline -> sighting -> rate-limited display update -> SDK
// sendContent on a mock Ray-Ban Display device. The detections are fabricated by the test and say
// nothing about the real model; the display is a mock, not physical glasses.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.camera

import android.app.Application
import android.graphics.RectF
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockGlassesFixture
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.BottleDetection
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.BottleDetectionResult
import com.meta.wearable.dat.externalsampleapps.cameraaccess.wearables.WearablesViewModel
import com.meta.wearable.dat.mockdevice.api.GlassesModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CameraViewModelDisplayMockTest {

  private fun waitUntil(timeoutMs: Long, what: String, cond: () -> Boolean) {
    val end = System.nanoTime() + timeoutMs * 1_000_000
    while (System.nanoTime() < end) {
      if (cond()) return
      Thread.sleep(50)
    }
    throw AssertionError("timed out waiting for: $what")
  }

  @Test
  fun fakeDetections_produceRateLimitedDisplayUpdates_onMockDisplayGlasses() {
    val app =
        InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as Application
    MockGlassesFixture.pair(model = GlassesModel.META_RAYBAN_DISPLAY).use { fixture ->
      var vm: CameraViewModel? = null
      var previewView: android.view.View? = null
      InstrumentationRegistry.getInstrumentation().runOnMainSync {
        // The mock display may only acknowledge content while its preview view exists.
        previewView = fixture.glasses.services.display.createPreviewView(app)
        vm = CameraViewModel(app, WearablesViewModel(app))
      }
      val camera = vm!!
      camera.detectOverrideForTest = { bmp ->
        BottleDetectionResult(listOf(BottleDetection(0.9f, RectF(0f, 0f, 1f, 1f))), 1.0, bmp.width, bmp.height)
      }
      camera.startSession()
      waitUntil(30_000, "session active") { camera.uiState.value.isSessionActive }
      camera.startStreaming()
      waitUntil(30_000, "streaming") { camera.uiState.value.isStreaming }
      val t0 = System.nanoTime()
      waitUntil(40_000, "at least 2 display updates") { camera.displayNotifierStats().sent >= 2 }
      Thread.sleep(3000) // keep detections coming for a few more seconds
      val elapsedS = (System.nanoTime() - t0) / 1e9
      val d = camera.displayNotifierStats()
      val p = camera.liveDetectionStats()
      Log.i("CamVmDisplayMockTest", "elapsed_s=${"%.1f".format(elapsedS)} display=$d detections=${p.detections} completed=${p.completedResults}")
      assertTrue("detections must far exceed display updates", p.detections > d.sent)
      assertTrue("at most ~1 update/s: sent=${d.sent} in ${elapsedS}s", d.sent <= elapsedS.toLong() + 2)
      assertTrue("rate-limited sightings were coalesced", d.coalescedByRate > 0)
      assertEquals("no failed display sends", 0L, d.failed)
      camera.stopStreaming()
      camera.endSession()
      waitUntil(30_000, "session ended") { !camera.uiState.value.hasSession }

      // Restart (Week 4 live finding): a new session must attach a fresh display and keep sending.
      val sentBefore = d.sent
      camera.startSession()
      waitUntil(30_000, "session 2 active") { camera.uiState.value.isSessionActive }
      camera.startStreaming()
      waitUntil(30_000, "session 2 streaming") { camera.uiState.value.isStreaming }
      waitUntil(40_000, "display updates after restart") { camera.displayNotifierStats().sent >= sentBefore + 2 }
      val d2 = camera.displayNotifierStats()
      Log.i("CamVmDisplayMockTest", "after restart display=$d2")
      assertEquals("no failed display sends after restart", 0L, d2.failed)
      camera.stopStreaming()
      camera.endSession()
      waitUntil(30_000, "session 2 ended") { !camera.uiState.value.hasSession }
    }
  }
}
