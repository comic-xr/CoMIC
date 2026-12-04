/*
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 * All rights reserved.
 *
 * This source code is licensed under the license found in the
 * LICENSE file in the root directory of this source tree.
 */

// CameraViewModel - DAT camera lifecycle, capture, and recording
//
// Drives the camera screen by exercising the SDK's camera lifecycle as explicit steps: create and
// start a DeviceSession, add and start a Stream, capture a photo or record video, stop the stream,
// end the session. Owns the screen-scoped pieces — the DeviceSession, its Stream, the on-device
// HEVC preview decoder, and the passthrough video recorder. The UI binds to the SDK's own
// DeviceSessionState / StreamState so the sample shows the real state machine.

package com.meta.wearable.dat.externalsampleapps.cameraaccess.camera

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.util.Log
import android.view.Surface
import androidx.exifinterface.media.ExifInterface
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.meta.wearable.dat.camera.Camera
import com.meta.wearable.dat.camera.Stream
import com.meta.wearable.dat.camera.addCamera
import com.meta.wearable.dat.camera.types.PhotoData
import com.meta.wearable.dat.camera.types.StreamConfiguration
import com.meta.wearable.dat.camera.types.StreamState
import com.meta.wearable.dat.camera.types.VideoFrame
import com.meta.wearable.dat.camera.types.VideoQuality
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.selectors.DeviceSelector
import com.meta.wearable.dat.core.session.DeviceSession
import com.meta.wearable.dat.core.session.DeviceSessionState
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.display.Display
import com.meta.wearable.dat.display.addDisplay
import com.meta.wearable.dat.display.types.DisplayState
import com.meta.wearable.dat.display.views.ContentScope
import com.meta.wearable.dat.display.views.TextStyle
import com.meta.wearable.dat.externalsampleapps.cameraaccess.R
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.BottleDetectionResult
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.BottleDetector
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.LiveDetectionPipeline
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.RateGate
import com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.SightingDisplayNotifier
import com.meta.wearable.dat.externalsampleapps.cameraaccess.BuildConfig
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipRecorder
import com.meta.wearable.dat.externalsampleapps.cameraaccess.replay.ClipWriter
import com.meta.wearable.dat.externalsampleapps.cameraaccess.scheduling.SchedulingPolicy
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.AudioInputHandler
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.HevcDecoder
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.HevcParameterSetCollector
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.RecordingResult
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.StreamingService
import com.meta.wearable.dat.externalsampleapps.cameraaccess.stream.VideoRecorder
import com.meta.wearable.dat.externalsampleapps.cameraaccess.wearables.WearablesViewModel
import java.io.ByteArrayInputStream
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class CameraViewModel(
    application: Application,
    private val wearablesViewModel: WearablesViewModel,
) : AndroidViewModel(application) {

  companion object {
    private const val TAG = "CameraAccess:CameraViewModel"
    private const val FRAME_RATE = 24
    private const val KEYFRAME_WAIT_STEP_MS = 25L
    private const val KEYFRAME_WAIT_MAX_MS = 500L
    private const val DISPLAY_MIN_INTERVAL_NS = 1_000_000_000L
    /** The sighting card is cleared this long after its last update (Week 4 live-testing finding). */
    private const val DISPLAY_CLEAR_AFTER_MS = 5_000L
    /** Opt out of the production hardware decoder for a software-baseline comparison session. */
    private const val DETECTOR_SW_MARKER = "detector_decoder_sw"

    /** Experiment switch: this app-private marker file selects policy P1; absent means P0. */
    private const val POLICY_P1_MARKER = "scheduler_policy_p1"

    /** Experiment switch (Week 4): this app-private marker file selects policy P2. Both P1 and P2 markers = conflict -> P0. */
    private const val POLICY_P2_MARKER = "scheduler_policy_p2"

    /**
     * P2 threshold file (normalized change in [0, 1], e.g. "0.0732"). Absent or invalid -> the TEMPORARY
     * functional-test default SchedulingPolicy.DEFAULT_P2_THRESHOLD. Week 5 writes the value chosen from
     * development footage here and freezes it before held-out evaluation.
     */
    private const val P2_THRESHOLD_FILE = "p2_threshold"

    /** Experiment switch: when this app-private marker exists, each stream session is recorded as a clip. */
    private const val RECORD_CLIP_MARKER = "record_clip"

    /** Week 4 development switch: this marker makes the live pipeline log each frame's change score. Off by default. */
    private const val LOG_CHANGE_MARKER = "log_change_score"
  }

  private class RecorderFrame(
      val data: ByteArray,
      val presentationTimeUs: Long,
      val width: Int,
      val height: Int,
      val isCodecConfig: Boolean,
  )

  private val deviceSelector: DeviceSelector = wearablesViewModel.deviceSelector

  private val _uiState = MutableStateFlow(CameraUiState())
  val uiState: StateFlow<CameraUiState> = _uiState.asStateFlow()

  private var session: DeviceSession? = null
  private var camera: Camera? = null

  @Volatile private var display: Display? = null
  // True only while the attached display reports STARTED; sightings are sent only then.
  @Volatile private var displayReady = false
  private var displayStateJob: Job? = null
  private var stream: Stream? = null
  private var fpsFrameCount = 0
  private var fpsStartTimeMs = System.currentTimeMillis()

  // Object detector and the live pipeline that feeds it: detector-side decode -> P0 keep-latest ->
  // one worker thread. Never runs inference on the camera callback thread.
  private val bottleDetector = BottleDetector(application)
  // Test hook: when set, replaces the detector's result. Always null in the app.
  @Volatile internal var detectOverrideForTest: ((android.graphics.Bitmap) -> BottleDetectionResult?)? = null

  private val selectedPolicy: SchedulingPolicy =
      run {
        val p1 = File(application.filesDir, POLICY_P1_MARKER).exists()
        val p2 = File(application.filesDir, POLICY_P2_MARKER).exists()
        when {
          p1 && p2 -> {
            Log.e(TAG, "live event=policy_selection_conflict markers=$POLICY_P1_MARKER,$POLICY_P2_MARKER using=P0")
            SchedulingPolicy.P0
          }
          p2 -> SchedulingPolicy.P2
          p1 -> SchedulingPolicy.P1
          else -> SchedulingPolicy.P0
        }
      }

  // Read once per process, like the policy. Logged with the policy so every run records its threshold.
  private val p2Threshold: Double =
      run {
        val f = File(application.filesDir, P2_THRESHOLD_FILE)
        val parsed = if (f.exists()) SchedulingPolicy.parseThreshold(runCatching { f.readText() }.getOrNull()) else null
        if (f.exists() && parsed == null) Log.e(TAG, "live event=p2_threshold_invalid file=$P2_THRESHOLD_FILE")
        val value = parsed ?: SchedulingPolicy.DEFAULT_P2_THRESHOLD
        Log.i(
            TAG,
            "live event=policy_selected policy=${selectedPolicy.id}" +
                (if (selectedPolicy == SchedulingPolicy.P2) {
                  " p2_threshold=$value threshold_source=${if (parsed != null) "file" else "temporary_default"}"
                } else ""),
        )
        value
      }

  // Clip recorder for controlled replay experiments; null unless the marker file exists.
  @Volatile private var clipRecorder: ClipRecorder? = null

  private val liveDetection =
      LiveDetectionPipeline(
          detect = { bmp -> detectOverrideForTest?.invoke(bmp) ?: bottleDetector.detect(bmp) },
          onBottleDetected = { sighting ->
            sightingDisplay.onSighting(sighting.session, sighting.frameSeq, sighting.confidence)
          },
          // Hardware decode is the validated production default. The marker opts into a temporary
          // software-baseline comparison and is evaluated at the start of each stream session.
          preferHardwareDecoder = { !File(application.filesDir, DETECTOR_SW_MARKER).exists() },
          // Policy is fixed for this ViewModel's lifetime (force-stop the app to change it).
          policy = selectedPolicy,
          frameEventDir = File(application.filesDir, "frame_events"),
          logChangeScore = File(application.filesDir, LOG_CHANGE_MARKER).exists(),
          p2Threshold = p2Threshold,
      )

  // At most one glasses update per second and one send in flight; detections that arrive meanwhile
  // are coalesced (not queued), so the detector never waits for the glasses.
  private val sightingDisplay =
      SightingDisplayNotifier(
          gate = RateGate(DISPLAY_MIN_INTERVAL_NS),
          isReady = { display != null && displayReady },
          send = { sendSightingToDisplay() },
          launch = { block -> viewModelScope.launch { block() } },
          log = { Log.i(TAG, it) },
          // Clear the card 5 s after the last update so the next sighting is visible (same for every policy).
          autoClear =
              SightingDisplayNotifier.AutoClear(
                  afterMs = DISPLAY_CLEAR_AFTER_MS,
                  clear = { clearDisplayCard() },
                  sleep = { delay(it) },
              ),
      )

  // Recording pieces. The single compressed-HEVC stream feeds both the on-screen decoder and the
  // passthrough MP4 writer.
  private val audioInputHandler = AudioInputHandler(application)
  private val videoRecorder = VideoRecorder(application, viewModelScope)

  // Preview decode runs off the main thread; single-threaded so frames stay in order.
  private val frameDispatcher = Dispatchers.Default.limitedParallelism(1)

  // Recording muxes on a serialized dispatcher fed by an unbounded channel, so it never stalls the
  // live preview and keeps frames in order.
  private val recorderDispatcher = Dispatchers.Default.limitedParallelism(1)
  private val recorderChannel = Channel<RecorderFrame>(Channel.UNLIMITED)

  // Guards decoder create/teardown so a frame can't bind a new decoder to a Surface that
  // setSurface(null) just released — the @Volatile refs alone can't fix that check-then-act.
  private val decoderLock = Any()

  // @Volatile: single refs shared by the frame-collector and main threads, nulled at teardown.
  @Volatile private var hevcDecoder: HevcDecoder? = null
  @Volatile private var decoderSurface: Surface? = null

  // Accumulates the stream's HEVC parameter sets (VPS/SPS/PPS) so a recording (or decoder) started
  // mid-stream can be primed with a complete format. The SDK emits the VPS once at stream start, so
  // a partial set yields an unfinalizable file ("Missing codec specific data"). Internally
  // synchronized.
  private val csdCollector = HevcParameterSetCollector()

  private var sessionStateJob: Job? = null
  private var sessionErrorJob: Job? = null
  private var videoJob: Job? = null
  private var streamStateJob: Job? = null
  private var streamErrorJob: Job? = null

  init {
    videoRecorder.setAudioInputHandler(audioInputHandler)

    // Load the detector model off the main thread.
    viewModelScope.launch(Dispatchers.Default) { bottleDetector.initialize() }

    // Drain recording frames off the preview thread.
    viewModelScope.launch(recorderDispatcher) {
      for (frame in recorderChannel) {
        videoRecorder.writeCompressedFrame(
            frame.data,
            frame.presentationTimeUs,
            frame.width,
            frame.height,
            frame.isCodecConfig,
        )
      }
    }

    // Mirror the recorder's intent/elapsed into UI state.
    viewModelScope.launch {
      videoRecorder.isRecording.collect { recording ->
        _uiState.update { it.copy(isRecording = recording) }
      }
    }
    viewModelScope.launch {
      videoRecorder.recordingElapsedSeconds.collect { seconds ->
        _uiState.update { it.copy(recordingElapsedSeconds = seconds) }
      }
    }
    viewModelScope.launch {
      videoRecorder.audioActive.collect { active ->
        if (!active && videoRecorder.isRecording.value && _uiState.value.includeAudioInStream) {
          _uiState.update { it.copy(includeAudioInStream = false) }
        }
      }
    }

    // Keyed on the same predicate the scaffold navigates on, so a cancelled unregistration — which
    // reverts to REGISTERED — leaves an in-flight session untouched.
    viewModelScope.launch {
      wearablesViewModel.uiState
          .map { it.isRegistered }
          .distinctUntilChanged()
          .collect { isRegistered -> if (!isRegistered) handleUnregistered() }
    }
  }

  // MARK: - Surface

  fun setSurface(surface: Surface?) {
    synchronized(decoderLock) {
      decoderSurface = surface
      if (surface == null) {
        hevcDecoder?.stop()
        hevcDecoder = null
      }
    }
  }

  // MARK: - Lifecycle step 1: session

  /** Creates and starts a [DeviceSession] (no stream yet). */
  fun startSession() {
    if (_uiState.value.hasSession) return
    Wearables.createSession(deviceSelector)
        .onSuccess { created ->
          session = created
          // Subscribe before start() so no initial transitions are missed.
          observeSession(created)
          _uiState.update { it.copy(sessionState = DeviceSessionState.STARTING) }
          created.start()
        }
        .onFailure { error, _ ->
          Log.e(TAG, "Failed to start session: ${error.description}")
          wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
          cleanupSession()
        }
  }

  /**
   * Ends the device session. The stream and any in-progress recording are not torn down here
   * directly — stopping the session drives the SDK's stream to a terminal state, which the
   * stream-state collector observes (see [onStreamTerminated]) to stop recording and release stream
   * resources.
   */
  fun endSession() {
    val current = session ?: return
    _uiState.update { it.copy(sessionState = DeviceSessionState.STOPPING) }
    current.stop()
  }

  private fun observeSession(session: DeviceSession) {
    sessionStateJob = viewModelScope.launch {
      session.state.collect { state ->
        _uiState.update { it.copy(sessionState = state) }
        if (state == DeviceSessionState.STARTED) {
          attachDisplay()
        }
        if (state == DeviceSessionState.STOPPED) {
          cleanupSession()
        }
      }
    }
    sessionErrorJob = viewModelScope.launch {
      session.errors.collect { error ->
        // All session errors surface through the snackbar, including
        // DAT_APP_ON_THE_GLASSES_UPDATE_REQUIRED, which the SDK delivers as a one-shot event.
        Log.e(TAG, "Session error: ${error.description}")
        wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
      }
    }
  }

  private fun cleanupSession() {
    sessionStateJob?.cancel()
    sessionStateJob = null
    sessionErrorJob?.cancel()
    sessionErrorJob = null
    session = null
    // The display belongs to the session: drop it so the next session attaches a fresh one.
    // (Week 4 live finding: a stale display made every later sighting fail with "not connected".)
    releaseDisplay("session_ended")
  }

  private fun releaseDisplay(reason: String) {
    displayStateJob?.cancel()
    displayStateJob = null
    if (display != null) Log.i(TAG, "live event=display_released reason=$reason")
    displayReady = false
    display = null
  }

  // MARK: - Lifecycle step 2: stream (preview)

  /**
   * Starts the camera stream (preview). Requires an active session. Camera permission is checked
   * first (a query, no redirect); if it isn't granted, the actual request — which redirects to the
   * Meta AI app — is deferred to [confirmCameraPermissionRedirect] so the app-switch is confirmed.
   */
  fun startStreaming() {
    if (!_uiState.value.isSessionActive) {
      wearablesViewModel.setRecentError(
          getApplication<Application>().getString(R.string.error_start_session_first),
      )
      return
    }
    if (stream != null || _uiState.value.isStartingStream) return
    _uiState.update { it.copy(isStartingStream = true) }
    viewModelScope.launch {
      try {
        Wearables.checkPermissionStatus(Permission.CAMERA)
            .onSuccess { status ->
              if (status == PermissionStatus.Granted) {
                beginStream()
              } else {
                _uiState.update { it.copy(showCameraPermissionRedirectConfirm = true) }
              }
            }
            .onFailure { error, _ ->
              Log.e(TAG, "Failed to check camera permission: ${error.description}")
              wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
            }
      } finally {
        _uiState.update { it.copy(isStartingStream = false) }
      }
    }
  }

  /** Confirmed from the permission prompt: requests camera access, then starts the stream. */
  fun confirmCameraPermissionRedirect(
      requestPermission: suspend (Permission) -> PermissionStatus,
  ) {
    _uiState.update { it.copy(showCameraPermissionRedirectConfirm = false) }
    if (!_uiState.value.isSessionActive || stream != null) return
    viewModelScope.launch {
      val status = requestPermission(Permission.CAMERA)
      if (status == PermissionStatus.Granted) {
        beginStream()
      } else {
        wearablesViewModel.setRecentError(
            getApplication<Application>().getString(R.string.error_camera_permission_denied),
        )
      }
    }
  }

  fun cancelCameraPermissionRedirect() {
    _uiState.update { it.copy(showCameraPermissionRedirectConfirm = false) }
  }

  private fun beginStream() {
    val current = session ?: return
    if (stream != null) return
    // Foreground service keeps the stream/recording alive while backgrounded.
    StreamingService.start(getApplication())
    current
      .addCamera(
        StreamConfiguration(
          videoQuality = VideoQuality.MEDIUM,
          frameRate = FRAME_RATE,
          // Compressed HEVC so frames feed both the on-screen decoder and the passthrough
          // MP4 writer.
          compressVideo = true,
        ),
      )
      .onSuccess { addedCamera ->
        camera = addedCamera
        val added = addedCamera.stream
        stream = added
        // Subscribe before start() so no initial transitions are missed.
        liveDetection.startSession()
        startClipRecording()
        sightingDisplay.reset()
        setupStreamListeners(added)
        _uiState.update { it.copy(streamState = StreamState.STARTING) }
        added.start().onFailure { error, _ ->
          Log.e(TAG, "Failed to start stream: ${error.description}")
          wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
          // A failed start leaves the stream attached and the FGS running — tear both down so the
          // UI doesn't stick at STARTING, matching the addCamera() failure path below.
          clearStreamResources()
        }
      }
      .onFailure { error, _ ->
        Log.e(TAG, "Failed to add camera: ${error.description}")
        StreamingService.stop(getApplication())
        wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
      }
  }
    private fun attachDisplay() {
      val currentSession = session ?: return
      if (display != null) return

      Log.d(TAG, "Attaching display to existing camera session")

      currentSession
        .addDisplay()
        .onSuccess { addedDisplay ->
          display = addedDisplay
          displayReady = false
          Log.i(TAG, "Display attached successfully")

          displayStateJob?.cancel()
          displayStateJob = viewModelScope.launch {
            addedDisplay.state.collect { state ->
              Log.i(TAG, "Display state: $state")
              // No card is sent here: the card only follows a real detection (SightingDisplayNotifier).
              displayReady = state == DisplayState.STARTED
              if (state == DisplayState.CLOSED && display === addedDisplay) {
                releaseDisplay("display_closed")
              }
            }
          }
        }
        .onFailure { error, _ ->
          Log.e(TAG, "Failed to attach display: ${error.description}")
        }
    }

  /** Stops the camera stream but keeps the [DeviceSession] connected. */
  fun stopStreaming() {
    val current = camera ?: return
    _uiState.update { it.copy(streamState = StreamState.STOPPING) }
    current.stop()
    // The stream-state collector converges teardown when STOPPED/CLOSED arrives.
  }

  private fun setupStreamListeners(stream: Stream) {
    videoJob =
        viewModelScope.launch(frameDispatcher) {
          stream.videoStream.collect { handleVideoFrame(it) }
        }
    streamStateJob = viewModelScope.launch {
      // state replays its current value (STOPPED) on subscribe, and we subscribe before start().
      var hasBeenActive = false
      stream.state.collect { state ->
        _uiState.update { it.copy(streamState = state) }
        val isTerminal = state == StreamState.STOPPED || state == StreamState.CLOSED
        if (!isTerminal) {
          if (!hasBeenActive && _uiState.value.includeAudioInStream) {
            viewModelScope.launch {
              try {
                videoRecorder.prewarmGlassesAudio()
              } catch (e: CancellationException) {
                throw e
              } catch (e: Exception) {
                Log.e(TAG, "stream-active glasses audio prewarm failed", e)
              }
            }
          }
          hasBeenActive = true
        } else if (hasBeenActive) {
          hasBeenActive = false
          onStreamTerminated()
        }
      }
    }
    streamErrorJob = viewModelScope.launch {
      stream.errorStream.collect { error ->
        Log.e(TAG, "Stream error: ${error.description}")
        wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
      }
    }
  }

  private fun handleVideoFrame(videoFrame: VideoFrame) {
    if (!videoFrame.isCompressed) return
    fpsFrameCount++

    val nowMs = System.currentTimeMillis()
    val elapsedMs = nowMs - fpsStartTimeMs

    if (elapsedMs >= 1000) {
      val actualFps = fpsFrameCount * 1000.0 / elapsedMs
      Log.i(TAG, "Measured camera FPS: %.2f".format(actualFps))

      fpsFrameCount = 0
      fpsStartTimeMs = nowMs
    }
    val buffer = videoFrame.buffer
    val width = videoFrame.width
    val height = videoFrame.height
    val presentationTimeUs = videoFrame.presentationTimeUs

    val byteArray = ByteArray(buffer.remaining())
    val originalPosition = buffer.position()
    buffer.get(byteArray)
    buffer.position(originalPosition)

    // Accumulate the parameter sets so a recording (or decoder) started after stream start can be
    // primed with a complete VPS+SPS+PPS set.
    csdCollector.offer(byteArray)

    // Feed the preview decoder first so recorder muxing never delays it.
    // Lazily create the decoder once a Surface is available; it renders directly to it. Prime it
    // with the cached config in case the surface arrived after the config frame. Guarded so a
    // concurrent setSurface(null) can't leave a decoder bound to a released Surface.
    synchronized(decoderLock) {
      val surface = decoderSurface
      if (hevcDecoder == null && surface != null) {
        hevcDecoder =
            HevcDecoder().also { decoder ->
              decoder.start(width, height, surface)
              csdCollector.complete()?.let { decoder.decodeFrame(it, 0) }
            }
      }
      // Feed under the lock so teardown can't null the decoder between check and feed.
      hevcDecoder?.decodeFrame(byteArray, presentationTimeUs)
    }

    // Detector path: cheap hand-off only (classify + bounded enqueue); decoding, P0 scheduling and
    // inference all happen on other threads. Must never disturb the preview or the FPS counter.
    try {
      liveDetection.onCompressedFrame(
          byteArray, width, height, presentationTimeUs, videoFrame.isCodecConfig,
      ) {
        csdCollector.complete()
      }
    } catch (e: Throwable) {
      Log.e(TAG, "live detection hand-off failed", e)
    }

    // Experiment clip (compressed SDK frames incl. codec config); non-blocking, drops when full.
    clipRecorder?.offer(byteArray, width, height, presentationTimeUs, videoFrame.isCodecConfig)

    // Hand off to the recorder thread; never blocks the preview.
    if (videoRecorder.isRecording.value) {
      recorderChannel.trySend(
          RecorderFrame(byteArray, presentationTimeUs, width, height, videoFrame.isCodecConfig),
      )
    }

    if (!videoFrame.isCodecConfig && !_uiState.value.hasReceivedFirstFrame) {
      _uiState.update { it.copy(hasReceivedFirstFrame = true) }
    }
  }

  private fun startClipRecording() {
    if (!File(getApplication<Application>().filesDir, RECORD_CLIP_MARKER).exists()) return
    try {
      val id = "live-" + System.currentTimeMillis()
      val dir = File(getApplication<Application>().filesDir, "clips/$id")
      clipRecorder = ClipRecorder(ClipWriter(dir, id, "live", BuildConfig.GIT_COMMIT))
      Log.i(TAG, "live event=clip_recording_started clip=$id")
    } catch (t: Throwable) {
      Log.e(TAG, "clip recording could not start", t)
    }
  }

  private fun finishClipRecording() {
    val r = clipRecorder ?: return
    clipRecorder = null
    try {
      val m = r.finish()
      Log.i(TAG, "live event=clip_recording_finished clip=${m.clipId} frames=${m.frameCount} dropped=${r.dropped} truncated=${m.truncated} duration_ns=${m.durationNs}")
    } catch (t: Throwable) {
      Log.e(TAG, "clip recording could not finish", t)
    }
  }

  /** Live pipeline counters, for instrumented tests. */
  internal fun liveDetectionStats() = liveDetection.stats()

  internal fun displayNotifierStats() = sightingDisplay.stats()

  /**
   * DEBUG-only UI hook for checking the display transport. This deliberately bypasses the detector
   * and notifier: it must never be mistaken for a detected bottle or affect notifier accounting.
   */
  fun sendDisplayTest() {
    if (display == null) {
      Log.w(TAG, "live event=display_test_not_ready")
      return
    }
    viewModelScope.launch {
      Log.i(TAG, "live event=display_test_send")
      val accepted = sendSightingToDisplay(test = true)
      Log.i(TAG, "live event=display_test_result accepted=$accepted")
    }
  }

  /**
   * Blanks the glasses: each sendContent replaces the previous content (Meta display-access guide), so an
   * empty root view removes the card. Falls back to a blank text view if the empty view is not accepted.
   */
  private suspend fun clearDisplayCard(): Boolean {
    if (!displayReady) return false
    val activeDisplay = display ?: return false
    var accepted = false
    activeDisplay.sendContent { flexBox {} }
        .onSuccess { sent -> accepted = sent }
        .onFailure { error, _ -> Log.e(TAG, "live event=display_clear_failed variant=empty error=${error.description}") }
    if (accepted) return true
    activeDisplay.sendContent { flexBox { text(content = " ", style = TextStyle.BODY) } }
        .onSuccess { sent -> accepted = sent }
        .onFailure { error, _ -> Log.e(TAG, "live event=display_clear_failed variant=blank_text error=${error.description}") }
    return accepted
  }

  private suspend fun sendSightingToDisplay(test: Boolean = false): Boolean {
    val activeDisplay = display ?: return false
    var accepted = false
    val content: ContentScope.() -> Unit = {
      flexBox {
        text(
            content = if (test) "Display connection test" else "Recent sighting: bottle",
            style = TextStyle.BODY,
        )
      }
    }
    activeDisplay
        .sendContent(content)
        .onSuccess { sent -> accepted = sent }
        .onFailure { error, _ ->
          if (test) {
            Log.e(TAG, "live event=display_test_error error=${error.description}")
          } else {
            Log.e(TAG, "Failed to update display: ${error.description}")
          }
        }
    return accepted
  }

  private fun onStreamTerminated() {
    // Finalize an in-progress recording before releasing the foreground service / wake lock, so the
    // MP4 mux on Dispatchers.IO isn't cut off when the stream stops while backgrounded.
    viewModelScope.launch {
      if (_uiState.value.isRecording) {
        stopVideoRecording()
      }
      try {
        videoRecorder.releaseGlassesAudioPrewarm()
      } catch (e: CancellationException) {
        throw e
      } catch (e: Exception) {
        Log.e(TAG, "onStreamTerminated glasses audio release failed", e)
      }
      clearStreamResources()
    }
  }

  private fun clearStreamResources() {
    videoJob?.cancel()
    videoJob = null
    streamStateJob?.cancel()
    streamStateJob = null
    streamErrorJob?.cancel()
    streamErrorJob = null
    synchronized(decoderLock) {
      hevcDecoder?.stop()
      hevcDecoder = null
    }
    csdCollector.reset()
    liveDetection.stopSession()
    finishClipRecording()
    StreamingService.stop(getApplication())
    // STOPPED is restartable, so only stop() detaches the capability; without it the next
    // addCamera() fails with "a capability of this type is already active". Stopping the camera
    // cascades to its stream child.
    stopCamera(camera)
    camera = null
    stream = null
    _uiState.update { it.copy(streamState = StreamState.STOPPED, hasReceivedFirstFrame = false) }
  }

  /**
   * Stops the camera by closing it. Accepting a [java.io.Closeable] parameter satisfies the
   * AutoCloseableUse detector, which skips methods that take an AutoCloseable argument — the camera
   * outlives any single `use {}` block, so it is stopped explicitly here rather than auto-closed.
   */
  private fun stopCamera(capability: java.io.Closeable?) {
    capability?.close()
  }

  // MARK: - Capture

  fun capturePhoto() {
    if (_uiState.value.isCapturingPhoto || !_uiState.value.isStreaming) return
    _uiState.update { it.copy(isCapturingPhoto = true) }
    viewModelScope.launch {
      stream
          ?.capturePhoto()
          ?.onSuccess { photoData ->
            // Decode/rotate is CPU-bound and blocking; keep it off the main thread so capture
            // doesn't jank the UI. Resumes on main for the state update.
            val bitmap = withContext(Dispatchers.Default) { decodePhoto(photoData) }
            if (bitmap != null) {
              _uiState.update {
                it.copy(isCapturingPhoto = false, activePreview = CapturePreview.Photo(bitmap))
              }
            } else {
              _uiState.update { it.copy(isCapturingPhoto = false) }
              wearablesViewModel.setRecentError(
                  getApplication<Application>().getString(R.string.error_photo_capture_failed),
              )
            }
          }
          ?.onFailure { error, _ ->
            Log.e(TAG, "Failed to capture photo: ${error.description}")
            _uiState.update { it.copy(isCapturingPhoto = false) }
            wearablesViewModel.setRecentError(error.getLocalizedDescription(getApplication()))
          } ?: _uiState.update { it.copy(isCapturingPhoto = false) }
    }
  }

  // MARK: - Recording

  fun toggleRecording(requestRecordAudioPermission: suspend () -> Boolean) {
    if (_uiState.value.isRecording) {
      viewModelScope.launch { stopVideoRecording() }
    } else {
      startVideoRecording(requestRecordAudioPermission)
    }
  }

  fun startVideoRecording(requestRecordAudioPermission: suspend () -> Boolean) {
    if (!_uiState.value.isStreaming || _uiState.value.isRecording) return
    viewModelScope.launch {
      // Request the mic permission only when sound-in-video is on; record video-only if it's off or
      // the user declines. The prompt appears in context on the first record with the mic on.
      val includeAudio = _uiState.value.includeAudioInStream && requestRecordAudioPermission()
      if (!_uiState.value.isStreaming || _uiState.value.isRecording) return@launch
      // If the user wanted sound but denied the mic, reflect it so the mic icon doesn't stay "on".
      if (_uiState.value.includeAudioInStream && !includeAudio) {
        _uiState.update { it.copy(includeAudioInStream = false) }
      }
      videoRecorder.setIncludeAudio(includeAudio)
      val audioEnabled = videoRecorder.startRecording(csdCollector.complete())
      // Glasses HFP audio may be unavailable even with the mic on; flip the icon off so it doesn't
      // imply audio is being captured.
      if (includeAudio && !audioEnabled) {
        _uiState.update { it.copy(includeAudioInStream = false) }
      }
    }
  }

  suspend fun stopVideoRecording() {
    if (!_uiState.value.isRecording) return
    // The writer starts on the first keyframe. If stop lands just before that frame, wait briefly
    // so even a quick recording finalizes to a file instead of being discarded.
    var waited = 0L
    while (!videoRecorder.hasStartedWriting.value && waited < KEYFRAME_WAIT_MAX_MS) {
      delay(KEYFRAME_WAIT_STEP_MS)
      waited += KEYFRAME_WAIT_STEP_MS
    }
    when (val result = videoRecorder.stopRecording()) {
      is RecordingResult.Completed ->
          _uiState.update { it.copy(activePreview = CapturePreview.Video(result.uri)) }
      RecordingResult.NoRecording ->
          wearablesViewModel.setRecentError(
              getApplication<Application>().getString(R.string.error_recording_too_short),
          )
      RecordingResult.Failed ->
          wearablesViewModel.setRecentError(
              getApplication<Application>().getString(R.string.error_recording_save_failed),
          )
    }
  }

  fun toggleMic() {
    if (!_uiState.value.isStreaming || _uiState.value.isRecording) return
    val enabled = !_uiState.value.includeAudioInStream
    _uiState.update { it.copy(includeAudioInStream = enabled) }
    viewModelScope.launch {
      try {
        if (enabled) videoRecorder.prewarmGlassesAudio()
        else videoRecorder.releaseGlassesAudioPrewarm()
      } catch (e: CancellationException) {
        throw e
      } catch (e: Exception) {
        Log.e(TAG, "toggleMic glasses audio prewarm/release failed", e)
      }
    }
  }

  // MARK: - Dismissers

  fun dismissCapturePreview() {
    val preview = _uiState.value.activePreview
    _uiState.update { it.copy(activePreview = null) }
    if (preview is CapturePreview.Video) {
      // The clip lives in the cache dir, exposed as a FileProvider content URI; delete through the
      // resolver so it resolves back to the real cache file (the URI's path is the provider
      // mapping,
      // not a filesystem path). Photos are held in memory — nothing on disk to clean up.
      viewModelScope.launch(Dispatchers.IO) {
        runCatching {
          getApplication<Application>().contentResolver.delete(preview.uri, null, null)
        }
            .onFailure { Log.w(TAG, "Failed to delete temp recording", it) }
      }
    }
  }

  // MARK: - Photo decoding

  private fun decodePhoto(photo: PhotoData): Bitmap? =
      when (photo) {
        is PhotoData.Bitmap -> photo.bitmap
        is PhotoData.HEIC -> decodeWithOrientation(photo.data)
      }

  // The glasses store orientation in an EXIF tag that BitmapFactory/ImageDecoder don't apply for
  // HEIC, so read TAG_ORIENTATION and rotate — otherwise the preview and shared image are sideways.
  private fun decodeWithOrientation(data: ByteBuffer): Bitmap? {
    val buffer = data.duplicate().apply { rewind() }
    val bytes = ByteArray(buffer.remaining())
    buffer.get(bytes)

    val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
    if (bitmap == null || bitmap.width == 0 || bitmap.height == 0) {
      bitmap?.recycle()
      Log.e(TAG, "Failed to decode captured photo")
      return null
    }

    val matrix = exifOrientationMatrix(bytes)
    if (matrix.isIdentity) return bitmap

    // Rotating allocates a second full-size bitmap; recycle the source, and fall back to the
    // unrotated image if the device is too low on memory to make the copy.
    return try {
      Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true).also {
        bitmap.recycle()
      }
    } catch (e: OutOfMemoryError) {
      Log.e(TAG, "Failed to rotate captured photo", e)
      bitmap
    }
  }

  private fun exifOrientationMatrix(bytes: ByteArray): Matrix {
    val orientation =
        try {
          ByteArrayInputStream(bytes).use { input ->
            ExifInterface(input)
                .getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
          }
        } catch (e: IOException) {
          Log.w(TAG, "Failed to read EXIF orientation", e)
          ExifInterface.ORIENTATION_NORMAL
        }
    val matrix = Matrix()
    when (orientation) {
      ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> matrix.postScale(-1f, 1f)
      ExifInterface.ORIENTATION_ROTATE_180 -> matrix.postRotate(180f)
      ExifInterface.ORIENTATION_FLIP_VERTICAL -> matrix.postScale(1f, -1f)
      ExifInterface.ORIENTATION_TRANSPOSE -> {
        matrix.postRotate(90f)
        matrix.postScale(-1f, 1f)
      }
      ExifInterface.ORIENTATION_ROTATE_90 -> matrix.postRotate(90f)
      ExifInterface.ORIENTATION_TRANSVERSE -> {
        matrix.postRotate(270f)
        matrix.postScale(-1f, 1f)
      }
      ExifInterface.ORIENTATION_ROTATE_270 -> matrix.postRotate(270f)
    }
    return matrix
  }

  // MARK: - Unregistration

  /**
   * Ends the session once the app is no longer registered. Unregistering does not stop a live
   * [DeviceSession] — the SDK leaves that to the app — and this view model is scoped to the
   * activity rather than the camera screen, so nothing else would tear the session down before the
   * next registration brought the screen back mid-stream.
   *
   * Stopping is enough on its own: it closes the attached capabilities, and the resulting terminal
   * session and stream states drive the existing collectors through [onStreamTerminated] and
   * [cleanupSession].
   */
  private fun handleUnregistered() {
    session?.stop()
  }

  override fun onCleared() {
    super.onCleared()
    clearStreamResources()
    session?.stop()
    cleanupSession()
    audioInputHandler.cleanup()
    videoRecorder.close()
    recorderChannel.close()
    liveDetection.close()
    bottleDetector.close()
  }

  class Factory(
      private val application: Application,
      private val wearablesViewModel: WearablesViewModel,
  ) : ViewModelProvider.Factory {
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
      if (modelClass.isAssignableFrom(CameraViewModel::class.java)) {
        @Suppress("UNCHECKED_CAST")
        return CameraViewModel(application, wearablesViewModel) as T
      }
      throw IllegalArgumentException("Unknown ViewModel class")
    }
  }
}
