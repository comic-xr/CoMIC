// ClipFormat - bounded on-disk format for recorded compressed SDK frames
//
// A clip is a directory:
//   frames.rbf     "RBCLIP01" then, per frame: arrivalOffsetNs(long) ptsUs(long) flags(byte)
//                  width(int) height(int) length(int) bytes     (big-endian, DataOutputStream)
//   manifest.json  flat JSON describing the clip (id, source, git version, counts, duration, caps hit)
// arrivalOffsetNs is the monotonic callback time of the frame minus the first frame's, so a replay can
// reproduce the recorded delivery timing. Frames are the SDK's compressed HEVC access units exactly as
// received (including codec-config frames). Clips are experiment data: keep them out of Git.
//
// Memory and disk are bounded: the writer refuses frames past [maxFrames] / [maxBytes] and marks the
// manifest truncated; the reader streams one frame at a time. Pure Kotlin/JVM.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.replay

import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.EOFException
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.util.Locale

class ClipFrame(
    val arrivalOffsetNs: Long,
    val ptsUs: Long,
    val isCodecConfig: Boolean,
    val width: Int,
    val height: Int,
    val data: ByteArray,
)

data class ClipManifest(
    val clipId: String,
    val source: String, // "live", "mock", "test"
    val createdWallMs: Long,
    val gitCommit: String,
    val frameCount: Int,
    val payloadBytes: Long,
    val durationNs: Long,
    val width: Int,
    val height: Int,
    val truncated: Boolean,
    val notes: String = "",
    val version: Int = 1,
) {
  fun toJson(): String =
      "{\"version\":$version,\"clip_id\":${q(clipId)},\"source\":${q(source)},\"created_wall_ms\":$createdWallMs," +
          "\"git_commit\":${q(gitCommit)},\"frame_count\":$frameCount,\"payload_bytes\":$payloadBytes," +
          "\"duration_ns\":$durationNs,\"width\":$width,\"height\":$height,\"truncated\":$truncated," +
          "\"notes\":${q(notes)}}"

  companion object {
    fun fromJson(json: String): ClipManifest {
      fun str(k: String) = Regex("\"$k\":\"((?:[^\"\\\\]|\\\\.)*)\"").find(json)?.groupValues?.get(1)?.let(::unq) ?: ""
      fun num(k: String) = Regex("\"$k\":(-?\\d+)").find(json)?.groupValues?.get(1)?.toLong() ?: 0L
      fun bool(k: String) = Regex("\"$k\":(true|false)").find(json)?.groupValues?.get(1) == "true"
      return ClipManifest(
          clipId = str("clip_id"), source = str("source"), createdWallMs = num("created_wall_ms"),
          gitCommit = str("git_commit"), frameCount = num("frame_count").toInt(), payloadBytes = num("payload_bytes"),
          durationNs = num("duration_ns"), width = num("width").toInt(), height = num("height").toInt(),
          truncated = bool("truncated"), notes = str("notes"), version = num("version").toInt(),
      )
    }

    private fun q(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\""
    private fun unq(s: String) = s.replace("\\n", "\n").replace("\\\"", "\"").replace("\\\\", "\\")
  }
}

internal const val MAGIC = "RBCLIP01"

class ClipWriter(
    private val dir: File,
    private val clipId: String,
    private val source: String,
    private val gitCommit: String,
    private val createdWallMs: Long = System.currentTimeMillis(),
    private val maxFrames: Int = 4_000, // about 2.7 minutes at 24 fps
    private val maxBytes: Long = 64L * 1024 * 1024,
    private val notes: String = "",
) : AutoCloseable {

  private val out: DataOutputStream
  private var frames = 0
  private var bytes = 0L
  private var firstOffsetBase = Long.MIN_VALUE
  private var lastOffsetNs = 0L
  private var width = 0
  private var height = 0
  var truncated = false
    private set
  private var closed = false

  init {
    dir.mkdirs()
    out = DataOutputStream(BufferedOutputStream(FileOutputStream(File(dir, "frames.rbf"))))
    out.writeBytes(MAGIC)
  }

  val frameCount: Int get() = frames

  /**
   * Appends a frame whose callback time was [arrivalNs] (monotonic). Returns false (and marks the clip
   * truncated) once a cap has been reached; nothing more is written after that.
   */
  fun append(arrivalNs: Long, ptsUs: Long, isCodecConfig: Boolean, w: Int, h: Int, data: ByteArray): Boolean {
    check(!closed) { "clip already finished" }
    if (truncated) return false
    if (frames >= maxFrames || bytes + data.size > maxBytes) {
      truncated = true
      return false
    }
    if (firstOffsetBase == Long.MIN_VALUE) {
      firstOffsetBase = arrivalNs
      width = w
      height = h
    }
    val offset = arrivalNs - firstOffsetBase
    out.writeLong(offset)
    out.writeLong(ptsUs)
    out.writeByte(if (isCodecConfig) 1 else 0)
    out.writeInt(w)
    out.writeInt(h)
    out.writeInt(data.size)
    out.write(data)
    frames++
    bytes += data.size
    lastOffsetNs = offset
    return true
  }

  /** Flushes the frame file and writes manifest.json. */
  fun finish(): ClipManifest {
    if (!closed) {
      closed = true
      out.flush()
      out.close()
    }
    val m = ClipManifest(clipId, source, createdWallMs, gitCommit, frames, bytes, lastOffsetNs, width, height, truncated, notes)
    File(dir, "manifest.json").writeText(m.toJson() + "\n")
    return m
  }

  override fun close() {
    finish()
  }
}

class ClipReader(private val dir: File) {
  val manifest: ClipManifest = ClipManifest.fromJson(File(dir, "manifest.json").readText())

  /** Streams frames in recorded order; stops cleanly at a truncated trailing record. */
  fun frames(): Sequence<ClipFrame> = sequence {
    DataInputStream(BufferedInputStream(FileInputStream(File(dir, "frames.rbf")))).use { input ->
      val magic = ByteArray(MAGIC.length)
      input.readFully(magic)
      require(String(magic) == MAGIC) { "not a clip file: bad magic" }
      while (true) {
        val frame =
            try {
              val offset = input.readLong()
              val pts = input.readLong()
              val flags = input.readByte().toInt()
              val w = input.readInt()
              val h = input.readInt()
              val len = input.readInt()
              require(len in 0..(32 * 1024 * 1024)) { "implausible frame length $len" }
              val data = ByteArray(len)
              input.readFully(data)
              ClipFrame(offset, pts, flags and 1 != 0, w, h, data)
            } catch (e: EOFException) {
              null // end of file, or a record cut short
            }
        if (frame == null) break
        yield(frame)
      }
    }
  }

  fun describe(): String =
      String.format(Locale.ROOT, "clip %s: %d frames, %.2fs, %dx%d, source=%s, truncated=%s",
          manifest.clipId, manifest.frameCount, manifest.durationNs / 1e9, manifest.width, manifest.height,
          manifest.source, manifest.truncated)
}
