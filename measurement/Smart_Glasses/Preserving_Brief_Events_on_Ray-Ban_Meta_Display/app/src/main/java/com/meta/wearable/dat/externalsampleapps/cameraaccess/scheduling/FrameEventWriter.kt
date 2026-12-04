// FrameEventWriter - appends ledger rows to a per-session JSONL file on its own thread
//
// append() never blocks: rows go into a bounded queue; if it is full the row is dropped and counted
// (the camera and inference paths must not wait for the disk). One file per session, named
// "<policy>-session<id>-<startMillis>.jsonl", in [dir]. Rows are flushed when the queue drains.
// Disk use is bounded: at most [maxFiles] session files are kept (oldest deleted when a new one is
// created) and at most [maxRowsPerSession] rows are written per session (extra rows are counted as
// dropped).

package com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling

import java.io.BufferedWriter
import java.io.File
import java.io.FileWriter
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class FrameEventWriter(
    private val dir: File,
    private val policy: String,
    capacity: Int = 20_000,
    private val wallClockMs: () -> Long = System::currentTimeMillis,
    private val maxFiles: Int = 20,
    private val maxRowsPerSession: Int = 120_000, // about 83 minutes at 24 rows/s
) : AutoCloseable {

  private val queue = ArrayBlockingQueue<Pair<Long, String>>(capacity)
  private val droppedRows = AtomicLong()
  private val writtenRows = AtomicLong()
  // Rows accepted by append() and not yet handled by the writer thread. flush() waits for 0. (A row taken off the
  // queue but not yet written is counted here; the old queue-empty + inFlight check had a gap between poll() and
  // inFlight=true, so flush() could return before the row reached the file.)
  private val pending = AtomicLong()
  @Volatile private var running = true
  private var currentSession = -1L
  private var rowsInSession = 0
  private var writer: BufferedWriter? = null
  private val paths = java.util.concurrent.CopyOnWriteArrayList<File>()
  private val thread = Thread({ loop() }, "FrameEventWriter").also { it.isDaemon = true; it.start() }

  val dropped: Long get() = droppedRows.get()
  val written: Long get() = writtenRows.get()

  /** Files created so far, oldest first. */
  fun files(): List<File> = paths.toList()

  fun append(session: Long, row: String) {
    pending.incrementAndGet()
    if (!queue.offer(Pair(session, row))) {
      pending.decrementAndGet()
      droppedRows.incrementAndGet()
    }
  }

  /** Waits until everything queued has been written (or [timeoutMs] elapsed). */
  fun flush(timeoutMs: Long = 3000) {
    val end = System.nanoTime() + timeoutMs * 1_000_000
    while (System.nanoTime() < end && pending.get() > 0) Thread.sleep(5)
    synchronized(this) { writer?.flush() }
  }

  private fun loop() {
    try {
      while (running || queue.isNotEmpty()) {
        val item = queue.poll(50, TimeUnit.MILLISECONDS)
        if (item == null) {
          synchronized(this) { writer?.flush() }
          continue
        }
        try {
          write(item.first, item.second)
        } finally {
          pending.decrementAndGet()
        }
      }
    } finally {
      synchronized(this) {
        try {
          writer?.flush()
          writer?.close()
        } catch (_: Exception) {}
      }
    }
  }

  private fun write(session: Long, row: String) {
    synchronized(this) {
      if (writer == null || session != currentSession) {
        writer?.let {
          it.flush()
          it.close()
        }
        dir.mkdirs()
        pruneOldFiles()
        rowsInSession = 0
        val file = File(dir, "$policy-session$session-${wallClockMs()}.jsonl")
        writer = BufferedWriter(FileWriter(file, true))
        paths.add(file)
        currentSession = session
      }
      if (rowsInSession >= maxRowsPerSession) {
        droppedRows.incrementAndGet()
        return
      }
      writer!!.write(row)
      writer!!.write("\n")
      rowsInSession++
      writtenRows.incrementAndGet()
    }
  }

  private fun pruneOldFiles() {
    val existing = dir.listFiles { f -> f.name.endsWith(".jsonl") }?.sortedBy { it.lastModified() } ?: return
    // Keep room for the file about to be created.
    for (old in existing.take((existing.size - (maxFiles - 1)).coerceAtLeast(0))) old.delete()
  }

  override fun close() {
    running = false
    thread.join(3000)
  }
}
