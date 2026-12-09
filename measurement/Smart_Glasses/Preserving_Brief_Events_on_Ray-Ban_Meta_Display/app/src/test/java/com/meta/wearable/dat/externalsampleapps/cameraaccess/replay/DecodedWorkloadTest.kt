// DecodedWorkloadTest - workload timing grid, ground truth, RGB->I420 and generic replay (JVM)

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DecodedWorkloadTest {

  private val spec =
      listOf(
          WorkloadSegment("bg", false, 48),
          WorkloadSegment("bottleA", true, DecodedWorkload.framesFor(0.5)),
          WorkloadSegment("bg", false, 48),
          WorkloadSegment("bottleB", true, DecodedWorkload.framesFor(1.5)),
          WorkloadSegment("bg", false, 24),
      )

  @Test
  fun build_isExactAndDeterministic() {
    val a = DecodedWorkload.build(spec)
    val b = DecodedWorkload.build(spec)
    assertEquals(a, b)
    assertEquals(48 + 12 + 48 + 36 + 24, a.size)
    assertEquals((0 until a.size).toList(), a.map { it.index })
    assertEquals(0L, a[0].arrivalOffsetNs)
    assertEquals(41_666_666L, a[1].arrivalOffsetNs) // floor(1e9 / 24)
    assertEquals(1_000_000_000L, a[24].arrivalOffsetNs) // exactly one second at frame 24
    assertEquals(1_000_000L, a[24].ptsUs)
    assertTrue(a.zipWithNext().all { (x, y) -> y.arrivalOffsetNs > x.arrivalOffsetNs })
  }

  @Test
  fun groundTruth_events() {
    val f = DecodedWorkload.build(spec)
    assertEquals(listOf(Pair(48, 59), Pair(108, 143)), DecodedWorkload.events(f))
    assertEquals(1, f[48].eventId)
    assertEquals(2, f[143].eventId)
    assertEquals(0, f[144].eventId)
    assertTrue(f.filter { it.eventId > 0 }.all { it.bottlePresent })
    assertTrue(f.filter { it.eventId == 0 }.none { it.bottlePresent })
    assertEquals(48 + 12 + 48 + 36 + 24, DecodedWorkload.truthJsonl(f).lines().filter { it.isNotEmpty() }.size)
  }

  @Test
  fun rgbToI420_knownColours_andOddSizeCrop() {
    fun px(r: Int, g: Int, b: Int) = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
    val white = RgbToI420.convert(IntArray(16) { px(255, 255, 255) }, 4, 4)
    assertEquals(235, white.y[0].toInt() and 0xFF)
    assertEquals(128, white.u[0].toInt() and 0xFF)
    assertEquals(128, white.v[0].toInt() and 0xFF)
    val black = RgbToI420.convert(IntArray(16) { px(0, 0, 0) }, 4, 4)
    assertEquals(16, black.y[0].toInt() and 0xFF)
    val red = RgbToI420.convert(IntArray(16) { px(255, 0, 0) }, 4, 4)
    assertTrue("red V high", (red.v[0].toInt() and 0xFF) > 200)
    assertTrue("red U low", (red.u[0].toInt() and 0xFF) < 128)
    val odd = RgbToI420.convert(IntArray(5 * 3) { px(10, 20, 30) }, 5, 3)
    assertEquals(4, odd.width)
    assertEquals(2, odd.height)
    assertEquals(8, odd.y.size)
    assertEquals(2, odd.u.size)
    // Pure function: same input, same bytes.
    val a = RgbToI420.convert(IntArray(64) { px(it * 3, it * 2, it) }, 8, 8)
    val b = RgbToI420.convert(IntArray(64) { px(it * 3, it * 2, it) }, 8, 8)
    assertTrue(a.y.contentEquals(b.y) && a.u.contentEquals(b.u) && a.v.contentEquals(b.v))
  }

  @Test
  fun pixelCrc_changesWithPixels() {
    val y = ByteArray(16) { it.toByte() }
    val a = DecodedFrame(0, 0, 4, 4, y, ByteArray(4), ByteArray(4), "a").pixelCrc()
    val y2 = y.copyOf().also { it[5] = 99 }
    val b = DecodedFrame(0, 0, 4, 4, y2, ByteArray(4), ByteArray(4), "a").pixelCrc()
    assertTrue(a != b)
    assertEquals(a, DecodedFrame(1, 9, 4, 4, y, ByteArray(4), ByteArray(4), "other").pixelCrc())
  }

  @Test
  fun runTimed_usesWorkloadGrid_andReportsLateness() {
    val now = AtomicLong(0)
    val d = ReplayDriver(clockNs = { now.get() }, sleepNs = { now.addAndGet(it) })
    val f = DecodedWorkload.build(spec)
    val times = ArrayList<Long>()
    val s = d.runTimed(f.asSequence(), { it.arrivalOffsetNs }) { _, late -> times.add(now.get()); assertEquals(0L, late) }
    assertEquals(f.map { it.arrivalOffsetNs }, times)
    assertEquals(f.size, s.frames)
    assertEquals(0L, s.maxLatenessNs)
  }
}
