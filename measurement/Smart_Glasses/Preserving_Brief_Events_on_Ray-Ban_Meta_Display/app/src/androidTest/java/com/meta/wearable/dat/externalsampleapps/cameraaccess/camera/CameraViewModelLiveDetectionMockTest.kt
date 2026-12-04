// CameraViewModelLiveDetectionMockTest - the app's own CameraViewModel driving the live pipeline
//
// Uses the real CameraViewModel/WearablesViewModel against a MockDeviceKit device (MOCK stream, no
// glasses, no preview Surface). It checks wiring and lifecycle: session -> stream -> detection runs
// -> stop -> restart gets a new generation -> end session releases everything. It does not show
// anything about live Ray-Ban frames or glasses display behavior.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.camera

import android.app.Application
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockGlassesFixture
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.LiveDetectionPipeline
import com.meta.wearable.dat.externalsampleapps.cameraaccess.wearables.WearablesViewModel
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CameraViewModelLiveDetectionMockTest {

  private companion object {
    const val TAG = "CamVmLiveMockTest"
  }

  private fun waitUntil(timeoutMs: Long, what: String, cond: () -> Boolean) {
    val end = System.nanoTime() + timeoutMs * 1_000_000
    while (System.nanoTime() < end) {
      if (cond()) return
      Thread.sleep(50)
    }
    throw AssertionError("timed out waiting for: $what")
  }

  @Test
  fun viewModelLifecycle_startStopRestart_runsPipelineAndReleasesResources() {
    val app =
        InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as Application
    MockGlassesFixture.pair().use {
      var wearables: WearablesViewModel? = null
      var vm: CameraViewModel? = null
      InstrumentationRegistry.getInstrumentation().runOnMainSync {
        wearables = WearablesViewModel(app)
        vm = CameraViewModel(app, wearables!!)
      }
      val camera = vm!!
      val snap = { camera.uiState.value }

      camera.startSession()
      waitUntil(30_000, "session active") { snap().isSessionActive }
      camera.startStreaming()
      waitUntil(30_000, "streaming") { snap().isStreaming }

      // Run long enough for several inferences (about 250 ms each) and many replacements.
      waitUntil(40_000, "at least 6 live inferences") { camera.liveDetectionStats().completedResults >= 6 }
      val first = camera.liveDetectionStats()
      Log.i(TAG, "RUN1 $first")
      assertTrue("frames fed", first.compressedFramesFed > 30)
      assertTrue("replacements happened", first.scheduler.replaced > 0)
      assertEquals(1, first.scheduler.maxInFlightObserved)
      assertTrue(first.scheduler.maxPendingObserved <= 1)
      val session1 = first.session
      val firstCodec = first.decoder.core?.codecName
      assertTrue("default detector decoder is hardware: $firstCodec", firstCodec != null && !firstCodec.startsWith("c2.android"))

      camera.stopStreaming()
      waitUntil(30_000, "stream stopped") { !snap().isStreaming && snap().streamState.name == "STOPPED" }
      Thread.sleep(800) // let any in-flight inference finish
      val afterStop = camera.liveDetectionStats()
      Log.i(TAG, "AFTER_STOP $afterStop")
      assertEquals("nothing pending after stop", 0, afterStop.scheduler.pending)
      assertEquals("nothing in flight after stop", 0, afterStop.scheduler.inFlight)
      assertEquals("pool whole after stop", LiveDetectionPipeline.POOL_SIZE, afterStop.poolAvailable)
      assertEquals("images closed", afterStop.decoder.imagesAcquired, afterStop.decoder.imagesClosed)

      // Restart with the software-baseline marker present: new generation and a different decoder.
      val marker = File(app.filesDir, "detector_decoder_sw")
      marker.writeText("1")
      camera.startStreaming()
      waitUntil(30_000, "streaming again") { snap().isStreaming }
      waitUntil(40_000, "live inferences in the new session") { camera.liveDetectionStats().completedResults >= 3 }
      val second = camera.liveDetectionStats()
      Log.i(TAG, "RUN2 $second")
      assertTrue("generation changed: $session1 -> ${second.session}", second.session != session1)
      val secondCodec = second.decoder.core?.codecName
      Log.i(TAG, "detector decoder: first=$firstCodec second(software marker)=$secondCodec")
      assertTrue("marker must select the software decoder: $secondCodec", secondCodec?.startsWith("c2.android") == true)
      // Per-session accounting: every frame the decoder delivered was offered to the scheduler. This
      // also fails if decoder counters leak across sessions.
      val gap = second.decoder.framesDelivered - second.scheduler.offered
      assertTrue("session 2 delivered-vs-offered gap $gap", gap in 0..3)

      marker.delete()
      camera.endSession()
      waitUntil(30_000, "session ended") { !snap().hasSession }
      Thread.sleep(800)
      val ended = camera.liveDetectionStats()
      Log.i(TAG, "ENDED $ended")
      assertEquals(0, ended.scheduler.pending)
      assertEquals(0, ended.scheduler.inFlight)
      assertEquals(LiveDetectionPipeline.POOL_SIZE, ended.poolAvailable)
      assertEquals(ended.decoder.imagesAcquired, ended.decoder.imagesClosed)
      InstrumentationRegistry.getInstrumentation().runOnMainSync { /* ViewModel cleared with the process */ }
    }
  }
}
