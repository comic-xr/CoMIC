// PixelBudget - app-owned image count and pixel-storage accounting (proposal section 2)
//
// Proposal: "Cap app-owned storage at eight images and 32 MiB of pixels, whichever limit is reached
// first. Count ingress, scratch, pending, and in-flight images together."
//
// Definitions used here (recorded in docs/week4-report.md):
//  * images = frame buffers that can hold a distinct received frame: every OwnedYuvFrame in the pool
//    (ingress/being-filled, held back by the detector decoder, pending, in-flight). They are registered
//    once when the pool is built; a pool that would exceed [maxImages] is refused at construction.
//  * bytes  = every app-owned pixel array: the pooled YUV plane copies, the detector-input conversion
//    scratch (ARGB IntArray + Bitmap of the in-flight frame) and the 96x72 change thumbnails. Bytes are
//    counted when an array is (re)allocated, never per frame; a growth that would pass [maxBytes] is
//    refused, so the caller drops that frame instead of allocating.
//  * Outside this budget (as in the proposal): SDK buffers, the platform decoder's own ImageReader
//    buffers (the stand-in for SDK-delivered decoded frames here) and detector tensors. Total process
//    memory is recorded separately (PSS sampling, see the Week 3 live run).
//
// Thread-safe; pure Kotlin.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

class PixelBudget(
    val maxBytes: Long = DEFAULT_MAX_BYTES,
    val maxImages: Int = DEFAULT_MAX_IMAGES,
) {
  companion object {
    const val DEFAULT_MAX_BYTES = 32L * 1024 * 1024
    const val DEFAULT_MAX_IMAGES = 8
  }

  class Exceeded(message: String) : IllegalStateException(message)

  private val lock = Any()
  private var bytes = 0L
  private var peak = 0L
  private var images = 0
  private var refused = 0L

  /** Registers [n] frame buffers; throws [Exceeded] if the image cap would be passed. */
  fun registerImages(n: Int) {
    require(n >= 0)
    synchronized(lock) {
      if (images + n > maxImages) throw Exceeded("image cap: ${images + n} > $maxImages")
      images += n
    }
  }

  /** Accounts a net change of allocated pixel bytes. Growth past [maxBytes] is refused (returns false). */
  fun tryChange(deltaBytes: Long): Boolean =
      synchronized(lock) {
        if (deltaBytes > 0 && bytes + deltaBytes > maxBytes) {
          refused++
          return false
        }
        bytes += deltaBytes
        if (bytes > peak) peak = bytes
        true
      }

  /** Like [tryChange] but throws [Exceeded] when refused. */
  fun change(deltaBytes: Long, what: String) {
    if (!tryChange(deltaBytes)) throw Exceeded("pixel cap: $what needs +$deltaBytes B, allocated ${allocatedBytes} of $maxBytes")
  }

  val allocatedBytes: Long get() = synchronized(lock) { bytes }
  val peakBytes: Long get() = synchronized(lock) { peak }
  val registeredImages: Int get() = synchronized(lock) { images }
  val refusedGrowths: Long get() = synchronized(lock) { refused }
}
