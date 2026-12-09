// MockStreamSource - UI-free source of SDK VideoFrames from the Meta MockDeviceKit
//
// Mirrors the session/camera setup in CameraViewModel (same StreamConfiguration) but without any
// UI, so it works while the phone is locked and without Compose/Espresso input injection (which is
// broken on this Android version). The frames are real SDK VideoFrames, but they come from a MOCK
// device playing a bundled video file: results are NOT evidence about live Ray-Ban behavior.

package com.meta.wearable.dat.externalsampleapps.cameraaccess

import android.content.Context
import android.net.Uri
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.camera.Camera
import com.meta.wearable.dat.camera.addCamera
import com.meta.wearable.dat.camera.types.StreamConfiguration
import com.meta.wearable.dat.camera.types.StreamState
import com.meta.wearable.dat.camera.types.VideoFrame
import com.meta.wearable.dat.camera.types.VideoQuality
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.selectors.AutoDeviceSelector
import com.meta.wearable.dat.core.session.DeviceSession
import com.meta.wearable.dat.core.session.DeviceSessionState
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.mockdevice.MockDeviceKit
import com.meta.wearable.dat.mockdevice.api.GlassesModel
import com.meta.wearable.dat.mockdevice.api.MockDeviceKitConfig
import java.io.File
import java.io.FileOutputStream
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout

class MockStreamSource(private val feedAsset: String = "plant.mp4") : AutoCloseable {

  private val context: Context
    get() = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext

  private val scope = CoroutineScope(Dispatchers.Default.limitedParallelism(1))
  private var session: DeviceSession? = null
  private var camera: Camera? = null
  private var collectJob: Job? = null

  /** Starts a session and a compressed stream; [onFrame] runs on a single collector thread. */
  fun start(onFrame: (VideoFrame) -> Unit) {
    val ctx = context
    Wearables.initialize(ctx)
    val kit = MockDeviceKit.getInstance(ctx)
    kit.enable(MockDeviceKitConfig(initialPermissionsGranted = true))
    kit.permissions.set(Permission.CAMERA, PermissionStatus.Granted)
    val device = kit.pairGlasses(GlassesModel.RAYBAN_META).getOrThrow()
    device.powerOn()
    device.don()
    device.unfold()
    device.services.camera.setCameraFeed(assetUri(feedAsset))

    val selector = AutoDeviceSelector()
    runBlocking { withTimeout(20_000) { selector.activeDeviceFlow().first { it != null } } }

    val created = Wearables.createSession(selector).getOrThrow()
    session = created
    created.start()
    runBlocking {
      withTimeout(20_000) { created.state.first { it == DeviceSessionState.STARTED } }
    }

    val cam =
        created
            .addCamera(
                StreamConfiguration(
                    videoQuality = VideoQuality.MEDIUM,
                    frameRate = 24,
                    compressVideo = true,
                ),
            )
            .getOrThrow()
    camera = cam
    val stream = cam.stream
    collectJob = scope.launch { stream.videoStream.collect { onFrame(it) } }
    stream.start().getOrThrow()
    runBlocking {
      withTimeout(20_000) { stream.state.first { it == StreamState.STREAMING } }
    }
  }

  override fun close() {
    collectJob?.cancel()
    try {
      camera?.close()
    } catch (_: Throwable) {}
    try {
      session?.stop()
    } catch (_: Throwable) {}
    camera = null
    session = null
    scope.cancel()
    try {
      MockDeviceKit.getInstance(context).disable()
    } catch (_: Throwable) {}
  }

  private fun assetUri(name: String): Uri {
    val out = File(context.cacheDir, name)
    InstrumentationRegistry.getInstrumentation().context.assets.open(name).use { input ->
      FileOutputStream(out).use { input.copyTo(it) }
    }
    return Uri.fromFile(out)
  }
}
