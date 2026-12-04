// ClipReplayTest - clip format round trip, bounds, recorder and replay timing (JVM, no device)

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.io.File
import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ClipReplayTest {

  private fun tmp(name: String) = File(System.getProperty("java.io.tmpdir"), "clip-$name-${System.nanoTime()}")

  private fun payload(i: Int) = ByteArray(10 + i) { (i * 7 + it).toByte() }

  @Test
  fun roundTrip_preservesBytesTimestampsAndFlags() {
    val dir = tmp("rt")
    ClipWriter(dir, "c1", "test", "abc123", createdWallMs = 5L, notes = "hello \"q\"").use { w ->
      w.append(1_000, 0L, true, 504, 896, payload(0))
      for (i in 1..20) w.append(1_000 + i * 41_666_667L, i * 41_666L, false, 504, 896, payload(i))
    }
    val r = ClipReader(dir)
    assertEquals("c1", r.manifest.clipId)
    assertEquals(21, r.manifest.frameCount)
    assertEquals(41_666_667L * 20, r.manifest.durationNs)
    assertEquals("hello \"q\"", r.manifest.notes)
    assertEquals(504, r.manifest.width)
    assertFalse(r.manifest.truncated)
    val frames = r.frames().toList()
    assertEquals(21, frames.size)
    assertTrue(frames[0].isCodecConfig)
    assertEquals(0L, frames[0].arrivalOffsetNs) // offsets are relative to the first frame
    for (i in 1..20) {
      assertEquals(i * 41_666_667L, frames[i].arrivalOffsetNs)
      assertEquals(i * 41_666L, frames[i].ptsUs)
      assertFalse(frames[i].isCodecConfig)
      assertArrayEquals(payload(i), frames[i].data)
    }
    dir.deleteRecursively()
  }

  @Test
  fun caps_stopWritingAndMarkTruncated() {
    val dir = tmp("cap")
    val byFrames = ClipWriter(dir, "c", "test", "g", maxFrames = 5)
    for (i in 0 until 9) byFrames.append(i * 1000L, i.toLong(), false, 1, 1, payload(i))
    val m = byFrames.finish()
    assertEquals(5, m.frameCount)
    assertTrue(m.truncated)
    assertEquals(5, ClipReader(dir).frames().count())
    dir.deleteRecursively()

    val dir2 = tmp("cap2")
    val byBytes = ClipWriter(dir2, "c", "test", "g", maxBytes = 100)
    var accepted = 0
    for (i in 0 until 20) if (byBytes.append(i * 1000L, i.toLong(), false, 1, 1, ByteArray(30))) accepted++
    assertEquals(3, accepted) // 3 * 30 = 90 <= 100 < 120
    assertTrue(byBytes.finish().truncated)
    dir2.deleteRecursively()
  }

  @Test
  fun truncatedFile_isReadAsFarAsItGoes() {
    val dir = tmp("trunc")
    ClipWriter(dir, "c", "test", "g").use { w -> for (i in 0 until 6) w.append(i * 1000L, i.toLong(), false, 1, 1, ByteArray(50)) }
    val f = File(dir, "frames.rbf")
    val bytes = f.readBytes()
    f.writeBytes(bytes.copyOf(bytes.size - 20)) // cut the last record short
    assertEquals(5, ClipReader(dir).frames().count())
    dir.deleteRecursively()
  }

  @Test
  fun badMagic_isRejected() {
    val dir = tmp("bad")
    ClipWriter(dir, "c", "test", "g").use { it.append(0, 0, false, 1, 1, ByteArray(3)) }
    File(dir, "frames.rbf").writeBytes("NOTACLIP".toByteArray() + ByteArray(40))
    try {
      ClipReader(dir).frames().toList()
      assertTrue("expected failure", false)
    } catch (e: IllegalArgumentException) {
      assertTrue(e.message!!.contains("bad magic"))
    }
    dir.deleteRecursively()
  }

  @Test
  fun recorder_neverBlocks_countsDrops_andFinalizesTheClip() {
    val dir = tmp("rec")
    val rec = ClipRecorder(ClipWriter(dir, "c", "test", "g"), queueCapacity = 4)
    val t0 = System.nanoTime()
    for (i in 0 until 2000) rec.offer(ByteArray(2000), 504, 896, i.toLong(), false)
    assertTrue("offer must not block", (System.nanoTime() - t0) < 2_000_000_000L)
    val m = rec.finish()
    assertEquals(2000L, m.frameCount + rec.dropped)
    assertEquals(m.frameCount, ClipReader(dir).frames().count())
    dir.deleteRecursively()
  }

  @Test
  fun replay_deliversAtRecordedTimes_andReportsLatenessWhenTheSinkIsSlow() {
    val now = AtomicLong(0)
    val driver = ReplayDriver(clockNs = { now.get() }, sleepNs = { now.addAndGet(it) })
    val frames = (0 until 10).map { ClipFrame(it * 40_000_000L, it.toLong(), false, 1, 1, ByteArray(1)) }
    val times = mutableListOf<Long>()
    val s = driver.run(frames.asSequence()) { times.add(now.get()) }
    assertEquals((0 until 10).map { it * 40_000_000L }, times) // exactly on schedule, fake clock
    assertEquals(10, s.frames)
    assertEquals(0L, s.maxLatenessNs)
    assertEquals(360_000_000L, s.spanNs)

    // A sink that takes 100 ms per frame cannot keep a 40 ms cadence: lateness grows and is measured.
    now.set(0)
    val slow = driver.run(frames.asSequence()) { now.addAndGet(100_000_000L) }
    assertTrue(slow.maxLatenessNs > 400_000_000L)
    assertTrue(slow.lateOver10msFrames >= 8)
    // The delivery order never changes.
  }

  @Test
  fun replay_speedAndCancel() {
    val now = AtomicLong(0)
    val driver = ReplayDriver(clockNs = { now.get() }, sleepNs = { now.addAndGet(it) })
    val frames = (0 until 5).map { ClipFrame(it * 100_000_000L, it.toLong(), false, 1, 1, ByteArray(1)) }
    val times = mutableListOf<Long>()
    driver.run(frames.asSequence(), speed = 2.0) { times.add(now.get()) }
    assertEquals((0 until 5).map { it * 50_000_000L }, times)
    val seen = mutableListOf<Long>()
    val s = driver.run(frames.asSequence()) { if (seen.add(it.ptsUs) && seen.size == 2) driver.cancel() }
    assertTrue(s.cancelled)
    assertEquals(2, seen.size)
  }
}
