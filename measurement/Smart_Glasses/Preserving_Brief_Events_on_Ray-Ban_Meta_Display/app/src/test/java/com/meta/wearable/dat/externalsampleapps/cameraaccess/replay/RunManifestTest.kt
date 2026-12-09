// RunManifestTest - run manifest JSON content and file placement (JVM)

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class RunManifestTest {
  @Test
  fun json_hasAllKeysAndConfig_andIsWrittenToTheRunDir() {
    val m = RunManifest("r1", "clipA", "P1", 42L, "abc", 720, 30_000_000_000L, 5_000_000L, 2, 1.0, listOf("p1-session1-1.jsonl"))
    val j = m.toJson()
    for (k in listOf("run_id", "clip_id", "policy", "start_wall_ms", "git_commit", "frames_delivered",
        "replay_span_ns", "max_replay_lateness_ns", "late_over_10ms_frames", "replay_speed", "config", "result_files")) {
      assertTrue("missing $k in $j", "\"$k\":" in j)
    }
    assertTrue("EfficientDet-Lite0" in j && "1 detector worker" in j)
    assertTrue("\"result_files\":[\"p1-session1-1.jsonl\"]" in j)
    val dir = File(System.getProperty("java.io.tmpdir"), "runmf-${System.nanoTime()}")
    val f = m.writeTo(dir)
    assertEquals("run-r1.json", f.name)
    assertEquals(j + "\n", f.readText())
    dir.deleteRecursively()
  }
}
