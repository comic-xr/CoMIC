// ClipRecorder - records compressed SDK frames to a clip without blocking the camera callback
//
// offer() hands the frame to a bounded queue and returns at once (frames that do not fit are counted
// and dropped, so recording can never stall the stream). A writer thread appends to a ClipWriter.
// The caller must not modify [data] after offer(); the camera path already passes a private copy.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class ClipRecorder(
    private val writer: ClipWriter,
    queueCapacity: Int = 512,
    private val clockNs: () -> Long = System::nanoTime,
) {
  private class Item(val arrivalNs: Long, val pts: Long, val config: Boolean, val w: Int, val h: Int, val data: ByteArray)

  private val queue = ArrayBlockingQueue<Item>(queueCapacity)
  private val droppedFrames = AtomicLong()
  @Volatile private var running = true
  private var manifest: ClipManifest? = null
  private val thread = Thread({ loop() }, "ClipRecorder").also { it.isDaemon = true; it.start() }

  val dropped: Long get() = droppedFrames.get()

  fun offer(data: ByteArray, width: Int, height: Int, ptsUs: Long, isCodecConfig: Boolean) {
    if (!running) return
    if (!queue.offer(Item(clockNs(), ptsUs, isCodecConfig, width, height, data))) droppedFrames.incrementAndGet()
  }

  /** Stops accepting frames, drains the queue, finalizes the clip and returns its manifest. */
  @Synchronized
  fun finish(): ClipManifest {
    running = false
    thread.join(5000)
    return manifest ?: writer.finish().also { manifest = it }
  }

  private fun loop() {
    while (running || queue.isNotEmpty()) {
      val item = queue.poll(50, TimeUnit.MILLISECONDS) ?: continue
      writer.append(item.arrivalNs, item.pts, item.config, item.w, item.h, item.data)
    }
    manifest = writer.finish()
  }
}
