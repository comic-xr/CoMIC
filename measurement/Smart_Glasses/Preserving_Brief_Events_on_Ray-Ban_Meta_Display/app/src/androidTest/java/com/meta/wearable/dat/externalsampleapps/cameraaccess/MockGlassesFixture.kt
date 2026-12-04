// MockGlassesFixture - pairs a MockDeviceKit device that plays a bundled video as its camera feed
//
// For tests that drive the app's own ViewModels (which create their own session/camera) against a
// MOCK device. The returned handle disables the mock kit on close.

package com.meta.wearable.dat.externalsampleapps.cameraaccess

import android.content.Context
import android.net.Uri
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.mockdevice.MockDeviceKit
import com.meta.wearable.dat.mockdevice.api.GlassesModel
import com.meta.wearable.dat.mockdevice.api.MockDeviceKitConfig
import com.meta.wearable.dat.mockdevice.api.MockGlasses
import java.io.File
import java.io.FileOutputStream

object MockGlassesFixture {

  class Handle(val glasses: MockGlasses, private val onClose: () -> Unit) : AutoCloseable {
    override fun close() = onClose()
  }

  fun pair(
      feedAsset: String = "plant.mp4",
      model: GlassesModel = GlassesModel.RAYBAN_META,
  ): Handle {
    val ctx: Context = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext
    Wearables.initialize(ctx)
    val kit = MockDeviceKit.getInstance(ctx)
    kit.enable(MockDeviceKitConfig(initialPermissionsGranted = true))
    kit.permissions.set(Permission.CAMERA, PermissionStatus.Granted)
    val device = kit.pairGlasses(model).getOrThrow()
    device.powerOn()
    device.don()
    device.unfold()
    device.services.camera.setCameraFeed(assetUri(ctx, feedAsset))
    return Handle(device) {
      try {
        MockDeviceKit.getInstance(ctx).disable()
      } catch (_: Throwable) {}
    }
  }

  private fun assetUri(ctx: Context, name: String): Uri {
    val out = File(ctx.cacheDir, name)
    InstrumentationRegistry.getInstrumentation().context.assets.open(name).use { input ->
      FileOutputStream(out).use { input.copyTo(it) }
    }
    return Uri.fromFile(out)
  }
}
