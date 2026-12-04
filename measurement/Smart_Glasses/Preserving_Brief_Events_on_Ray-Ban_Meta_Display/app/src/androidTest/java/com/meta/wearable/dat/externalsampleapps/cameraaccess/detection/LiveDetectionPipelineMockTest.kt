// LiveDetectionPipelineMockTest - the live pipeline on a MOCK SDK stream
//
// Drives LiveDetectionPipeline with SDK VideoFrames from a MockDeviceKit device playing a bundled
// file. This exercises decoder -> owned YUV -> P0 -> single worker -> detector with real timing
// (about 25-30 frames/s in, ~250 ms per inference), so replacements really occur. It is MOCK data:
// it says nothing about live Ray-Ban frame properties or bottle detection on glasses imagery.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.detection

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.meta.wearable.dat.camera.types.VideoFrame
import com.meta.wearable.dat.externalsampleapps.cameraaccess.MockStreamSource
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LiveDetectionPipelineMockTest {

  private companion object {
    const val TAG = "LiveDetectionMockTest"
  }

  private fun feed(pipeline: LiveDetectionPipeline, f: VideoFrame) {
    if (!f.isCompressed) return
    val bytes = ByteArray(f.buffer.remaining())
    val pos = f.buffer.position()
    f.buffer.get(bytes)
    f.buffer.position(pos)
    pipeline.onCompressedFrame(bytes, f.width, f.height, f.presentationTimeUs, f.isCodecConfig)
  }

  private fun field(line: String, key: String): String? =
      Regex("""\b$key=(\S+)""").find(line)?.groupValues?.get(1)

  private fun awaitIdle(pipeline: LiveDetectionPipeline, timeoutMs: Long = 5000) {
    val end = System.nanoTime() + timeoutMs * 1_000_000
    while (System.nanoTime() < end) {
      val s = pipeline.stats().scheduler
      if (s.inFlight == 0) return
      Thread.sleep(20)
    }
  }

  @Test
  fun mockStream_realDetector_p0BoundsHold_singleWorker_resourcesReleased() =
      runBoundsTest(SchedulingPolicy.P0)

  @Test
  fun mockStream_realDetector_p1BoundsHold_fifoOrder_queueFull_resourcesReleased() =
      runBoundsTest(SchedulingPolicy.P1)

  @Test
  fun mockStream_realDetector_p2BoundsHold_twoSlots_resourcesReleased() =
      runBoundsTest(SchedulingPolicy.P2)

  private fun runBoundsTest(policy: SchedulingPolicy) {
    val tag = policy.id.lowercase()
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val detector = BottleDetector(ctx)
    assertTrue("detector init", detector.initialize())
    val lines = CopyOnWriteArrayList<String>()
    val sightings = AtomicInteger()
    val pipeline =
        LiveDetectionPipeline(
            detect = { detector.detect(it) },
            onBottleDetected = { sightings.incrementAndGet() },
            policy = policy,
            logSink = {
              lines.add(it)
              Log.i(TAG, it)
            },
        )
    val runMs = 20_000L
    pipeline.startSession()
    MockStreamSource().use { source ->
      source.start { f -> feed(pipeline, f) }
      Thread.sleep(runMs)
    }
    pipeline.stopSession()
    awaitIdle(pipeline)
    val s = pipeline.stats()
    pipeline.close()
    detector.close()

    // --- scheduler bounds and accounting (from the live scheduler counters) ---
    assertEquals("max in-flight", 1, s.scheduler.maxInFlightObserved)
    assertEquals(policy.id, s.policy)
    assertTrue(
        "max pending ${s.scheduler.maxPendingObserved} > ${policy.pendingCapacity}",
        s.scheduler.maxPendingObserved <= policy.pendingCapacity,
    )
    assertTrue("dispatched ${s.scheduler.dispatched}", s.scheduler.dispatched >= 3)
    when (policy) {
      SchedulingPolicy.P0 -> {
        assertTrue("replaced ${s.scheduler.replaced}", s.scheduler.replaced > 0)
        assertEquals(0L, s.scheduler.queueFull)
      }
      SchedulingPolicy.P1 -> {
        assertTrue("queue_full ${s.scheduler.queueFull}", s.scheduler.queueFull > 0)
        assertEquals(0L, s.scheduler.replaced)
      }
      SchedulingPolicy.P2 -> {
        assertTrue("fallback_replaced ${s.scheduler.fallbackReplaced}", s.scheduler.fallbackReplaced > 0)
        assertEquals(0L, s.scheduler.replaced)
        assertEquals(0L, s.scheduler.queueFull)
      }
    }
    assertEquals(
        "offered = dispatched + replaced + queueFull + fallbackReplaced + cleared + pending",
        s.scheduler.offered,
        s.scheduler.dispatched + s.scheduler.replaced + s.scheduler.queueFull + s.scheduler.fallbackReplaced +
            s.scheduler.clearedOnStop + s.scheduler.pending,
    )
    assertEquals("every dispatched job completed", s.scheduler.dispatched, s.completedResults + s.staleResults + s.failedInferences)
    assertEquals("no inference errors", 0L, s.failedInferences)

    // --- resources ---
    assertEquals("every acquired Image closed", s.decoder.imagesAcquired, s.decoder.imagesClosed)
    assertEquals("no acquire errors", 0L, s.decoder.acquireErrors)
    assertEquals("pool whole after stop", policy.poolSize, s.poolAvailable)
    // --- proposal memory cap: <= 8 app-owned images and <= 32 MiB of pixels, measured by the budget ---
    assertTrue("images ${s.ownedImagesRegistered}", s.ownedImagesRegistered <= 8)
    assertTrue("pixel bytes peak ${s.pixelBytesPeak}", s.pixelBytesPeak in 1..(32L * 1024 * 1024))
    assertEquals("no budget refusals at this stream size", 0L, s.pixelBudgetRefusals)

    // --- evidence from the structured logs ---
    when (policy) {
      SchedulingPolicy.P0 -> assertTrue("latest_replaced logged", lines.any { "event=latest_replaced" in it })
      SchedulingPolicy.P1 -> {
        assertTrue("queue_full logged", lines.any { "event=queue_full" in it })
        assertFalse("P1 must not log latest_replaced", lines.any { "event=latest_replaced" in it })
      }
      SchedulingPolicy.P2 -> {
        assertTrue("fallback_replaced logged", lines.any { "event=fallback_replaced" in it })
        assertFalse("P2 must not log latest_replaced", lines.any { "event=latest_replaced" in it })
        assertFalse("P2 must not log queue_full", lines.any { "event=queue_full" in it })
      }
    }
    assertTrue("policy tag in inference lines", lines.filter { "event=inference " in it }.all { "policy=${policy.id}" in it })
    val inf = lines.filter { "event=inference " in it }
    assertTrue("inference lines ${inf.size}", inf.size >= 3)
    val spans =
        inf.map { Triple(field(it, "frame_seq")!!.toLong(), field(it, "inference_start_ns")!!.toLong(), field(it, "inference_end_ns")!!.toLong()) }
    // One worker: inference intervals never overlap, in dispatch order.
    for (i in 1 until spans.size) {
      assertTrue("overlap between ${spans[i - 1]} and ${spans[i]}", spans[i].second >= spans[i - 1].third)
    }
    // P0/P1 dispatch in increasing frame order (P0: newest kept; P1: oldest retained first). P2 may not:
    // a protected frame can be older than the fallback frame dispatched before it.
    if (policy != SchedulingPolicy.P2) {
      for (i in 1 until spans.size) assertTrue("frame_seq not increasing: $spans", spans[i].first > spans[i - 1].first)
    }
    // Dispatch happens after arrival, inference after dispatch.
    for (l in inf) {
      val arr = field(l, "arrival_ns")!!.toLong()
      val dis = field(l, "dispatch_ns")!!.toLong()
      val st = field(l, "inference_start_ns")!!.toLong()
      assertTrue("order arrival<=dispatch<=start: $l", arr <= dis && dis <= st)
    }
    // The only legitimate stale result is the job that was in flight when the session was stopped,
    // and it can only be logged after the stop.
    val staleIdx = lines.indices.filter { "event=stale_result" in lines[it] }
    val stopIdx = lines.indexOfFirst { "$tag event=session_stop" in it }
    assertTrue("at most one stale result, got ${staleIdx.size}", staleIdx.size <= 1)
    assertTrue("stale result logged before session_stop", staleIdx.all { it > stopIdx })

    val i = s.inference
    Log.i(
        TAG,
        "RESULT policy=${policy.id} (MOCK stream, ${runMs / 1000}s): fed=${s.compressedFramesFed} " +
            "imagereader_delivered=${s.decoder.framesDelivered} offered=${s.scheduler.offered} " +
            "dispatched=${s.scheduler.dispatched} replaced=${s.scheduler.replaced} queueFull=${s.scheduler.queueFull} " +
            "completed=${s.completedResults} detections=${s.detections} sightings=${sightings.get()} " +
            "maxInFlight=${s.scheduler.maxInFlightObserved} maxPending=${s.scheduler.maxPendingObserved} " +
            "inference n=${i.sampleCount} first=${i.firstMs} warmN=${i.warmCount} " +
            "median=${i.warmMedianMs} min=${i.warmMinMs} max=${i.warmMaxMs} p95=${i.warmP95Ms} " +
            "derivedCapacityFps=${i.derivedCapacityFps}",
    )
  }

  @Test
  fun stopWhileInFlight_resultIsStale_notReported_andRestartGetsNewGeneration() {
    val lines = CopyOnWriteArrayList<String>()
    val sightings = AtomicInteger()
    val entered = CountDownLatch(1)
    val release = CountDownLatch(1)
    val calls = AtomicInteger()
    // Fake detector: the FIRST call blocks until released and would report a bottle.
    val pipeline =
        LiveDetectionPipeline(
            detect = { bmp ->
              val n = calls.incrementAndGet()
              if (n == 1) {
                entered.countDown()
                release.await(10, TimeUnit.SECONDS)
              }
              BottleDetectionResult(
                  listOf(BottleDetection(0.9f, android.graphics.RectF(0f, 0f, 1f, 1f))),
                  1.0, bmp.width, bmp.height,
              )
            },
            onBottleDetected = { sightings.incrementAndGet() },
            logSink = {
              lines.add(it)
              Log.i(TAG, it)
            },
        )
    val session1 = pipeline.startSession()
    MockStreamSource().use { source ->
      source.start { f -> feed(pipeline, f) }
      assertTrue("detector never entered", entered.await(15, TimeUnit.SECONDS))
      // Stop the session while job #1 is still in flight, then let it finish.
      pipeline.stopSession()
      release.countDown()
      awaitIdle(pipeline)
      Thread.sleep(300)
    }
    val afterStop = pipeline.stats()
    assertTrue("stale_result logged", lines.any { "event=stale_result" in it })
    assertEquals("stale result must not reach the callback", 0, sightings.get())
    assertEquals("pending cleared / nothing running", 0, afterStop.scheduler.pending)
    assertEquals("pool whole", LiveDetectionPipeline.POOL_SIZE, afterStop.poolAvailable)
    assertEquals("one stale result", 1L, afterStop.staleResults)

    // New generation: ids differ, frame sequence restarts, results are reported again.
    val before = calls.get()
    val session2 = pipeline.startSession()
    assertTrue("generation must change: $session1 vs $session2", session2 != session1)
    MockStreamSource().use { source ->
      source.start { f -> feed(pipeline, f) }
      val end = System.nanoTime() + 15_000_000_000L
      while (sightings.get() < 2 && System.nanoTime() < end) Thread.sleep(50)
    }
    pipeline.stopSession()
    awaitIdle(pipeline)
    val s2 = pipeline.stats()
    pipeline.close()
    assertTrue("new session ran inference (${calls.get() - before})", calls.get() > before)
    assertTrue("new session reported detections", sightings.get() >= 1)
    val firstSeqs =
        lines.filter { "event=inference " in it && "session=$session2 " in it }.map { field(it, "frame_seq")!!.toLong() }
    assertTrue("session2 frame_seq starts low: $firstSeqs", firstSeqs.isNotEmpty() && firstSeqs.first() <= 30)
    assertEquals("pool whole at end", LiveDetectionPipeline.POOL_SIZE, s2.poolAvailable)
    assertEquals("images closed", s2.decoder.imagesAcquired, s2.decoder.imagesClosed)
  }

  @Test
  fun invalidFrameSizes_areIgnored_withoutThrowingOrStartingTheDecoder() {
    val pipeline = LiveDetectionPipeline(detect = { null })
    pipeline.startSession()
    pipeline.onCompressedFrame(ByteArray(16), 0, 0, 0, false)
    pipeline.onCompressedFrame(ByteArray(16), -1, 896, 0, false)
    pipeline.onCompressedFrame(ByteArray(16), 504, 0, 0, false)
    val s = pipeline.stats()
    pipeline.close()
    assertEquals(0L, s.compressedFramesFed)
    assertEquals(0L, s.decoder.imagesAcquired)
  }

  // Long-running boundedness check. Skipped unless run with: -e soakSeconds <N>
  @Test
  fun soak_mockStream_realDetector_staysBounded() {
    val secs = InstrumentationRegistry.getArguments().getString("soakSeconds")?.toLongOrNull()
    org.junit.Assume.assumeTrue("pass -e soakSeconds N to run the soak", secs != null)
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val detector = BottleDetector(ctx)
    assertTrue(detector.initialize())
    val pipeline = LiveDetectionPipeline(detect = { detector.detect(it) })
    pipeline.startSession()
    var maxQueueObserved = 0
    MockStreamSource().use { source ->
      source.start { f -> feed(pipeline, f) }
      val end = System.nanoTime() + secs!! * 1_000_000_000L
      while (System.nanoTime() < end) {
        Thread.sleep(1000)
        val s = pipeline.stats().scheduler
        maxQueueObserved = maxOf(maxQueueObserved, s.inFlight + s.pending)
        assertTrue("in-flight + pending exceeded 2: $s", s.inFlight + s.pending <= 2)
        assertTrue("pool exhausted", pipeline.stats().poolAvailable >= 0)
      }
    }
    pipeline.stopSession()
    awaitIdle(pipeline)
    val s = pipeline.stats()
    pipeline.close()
    detector.close()
    Log.i(TAG, "SOAK RESULT ${secs}s: fed=${s.compressedFramesFed} delivered=${s.decoder.framesDelivered} offered=${s.scheduler.offered} dispatched=${s.scheduler.dispatched} replaced=${s.scheduler.replaced} completed=${s.completedResults} failed=${s.failedInferences} maxInFlight=${s.scheduler.maxInFlightObserved} maxPending=${s.scheduler.maxPendingObserved} codecLost=${s.decoder.core?.lostInputs} suspectDropped=${s.decoder.suspectDropped} imagesAcq=${s.decoder.imagesAcquired} imagesClosed=${s.decoder.imagesClosed}")
    assertEquals(1, s.scheduler.maxInFlightObserved)
    assertTrue(s.scheduler.maxPendingObserved <= 1)
    assertEquals(s.decoder.imagesAcquired, s.decoder.imagesClosed)
    assertEquals(LiveDetectionPipeline.POOL_SIZE, s.poolAvailable)
    assertEquals(0L, s.failedInferences)
  }

  @Test
  fun rateGate_allowsOncePerInterval_noPendingState() {
    var now = 0L
    val gate = RateGate(1_000_000_000L) { now }
    assertTrue(gate.tryPass()) // first passes
    now += 10_000_000L
    assertFalse(gate.tryPass()) // inside the interval: coalesced
    now += 900_000_000L
    assertFalse(gate.tryPass()) // 910 ms
    now += 90_000_000L
    assertTrue(gate.tryPass()) // 1000 ms since last pass
    now += 5_000_000L
    assertFalse(gate.tryPass())
    // 100 rapid calls within one interval -> none pass
    var passed = 0
    repeat(100) { now += 1_000_000L; if (gate.tryPass()) passed++ }
    assertEquals(0, passed)
    gate.reset()
    assertTrue(gate.tryPass())
  }
}
