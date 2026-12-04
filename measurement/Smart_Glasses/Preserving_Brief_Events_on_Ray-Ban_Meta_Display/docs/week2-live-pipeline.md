# Week 2: live detection pipeline

Camera frames from the Ray-Ban glasses reach one bottle detector through a bounded "keep only latest"
(P0) scheduler. This document records the design, the fixed configuration and what has (and has not)
been demonstrated.

## Evidence levels used here

| Tag | Meaning |
|---|---|
| **HW** | Observed on the real Ray-Ban glasses and Pixel 10a |
| **MOCK** | Observed on the Pixel with the SDK's `MockDeviceKit` (a mock device playing a bundled video). Real SDK frames, but not live glasses imagery |
| **TEST** | A deterministic automated test passes (logic only, no live data) |
| **SRC** | Read from SDK/Android source or bytecode |
| **UNKNOWN** | Not established |

## Pipeline

```
Ray-Ban camera -> SDK compressed HEVC VideoFrame
  -> CameraViewModel.handleVideoFrame (camera thread; unchanged FPS counter)
       |-- existing preview HevcDecoder -> preview Surface            (unchanged)
       `-- LiveDetectionPipeline.onCompressedFrame (hand-off only)
             -> DetectorHevcDecoder  (own thread; software HEVC decode)
             -> ImageReader YUV_420_888 (3 images) -> owned pooled YUV copy, Image closed at once
             -> KeepLatestScheduler  (P0: <= 1 in-flight + 1 pending; newest pending replaces older)
             -> ONE DetectorWorker thread:
                  YuvToBitmapConverter -> BottleDetector.detect -> structured log
             -> SightingDisplayNotifier (<= 1 glasses update/s, 1 send in flight, rest coalesced)
```

Expensive steps (YUV to ARGB, Bitmap, inference) run only for frames the scheduler dispatches. HEVC
decode runs for every frame, because predicted frames cannot be skipped; it is followed by a plain
memcpy into one of four pooled buffers (in-flight, pending, held back one frame by the decoder, being
filled). See `week2-continuation.md` for the current status and open problems.

## Fixed configuration

| Area | Value | Basis |
|---|---|---|
| Camera quality / requested FPS | `VideoQuality.MEDIUM`, 24 fps | code |
| `compressVideo` | `true` (compressed HEVC) | code |
| Measured arrival rate | about 24 FPS (23.5-24.5) | HW, earlier session |
| Nominal size for MEDIUM | 504x896 | SRC (bytecode) |
| Actual live width/height | UNKNOWN until the live run | see below |
| Detector | EfficientDet-Lite0, target `bottle`, threshold 0.5, `RunningMode.IMAGE`, CPU/XNNPACK | unchanged since Step 3 |
| Scheduler | P0 keep-latest, max 1 in-flight, max 1 pending, one detector worker | TEST + MOCK |
| Display text | `Recent sighting: bottle`, at most one update per second | code, TEST + MOCK |

## Findings that shaped the design

- A Surface-configured `MediaCodec` returns no CPU-readable output (SRC), hence a second decode
  into an `ImageReader`. `ImageReader` is the documented way to get raw decoded frames.
- `VideoFrame` has no frame id (SRC). `frame_seq` in the logs is a local counter of frames
  delivered by the detector decoder's `ImageReader`, not an SDK id. `presentationTimeUs` is carried
  through and equals the Image timestamp / 1000 exactly (MOCK).
- **Header size is not the decoded size (MOCK).** The mock stream reported 504x896 in
  `VideoFrame.width/height` while the decoded images were 540x960, which is the source file's own
  size. The Image's own width, height, crop and strides are used, never the header.
- **Decoded layout (MOCK):** `YUV_420_888`, three planes, Y rowStride 640 for width 540, U and V
  planar with pixelStride 1 and rowStride 320. Rows are padded, so planes are never assumed packed.
- **First access unit (MOCK):** it is an IDR preceded by an empty NAL (`00 00 00 01 00 00 00 01`).
  The sample's `HevcDecoder` reads the NAL header at start+3, mistypes it and only starts at the next
  IDR, losing the first ~12 frames. `DetectorHevcDecoder` strips leading empty NALs and starts at the
  first IRAP. (The preview decoder is intentionally untouched.)
- **Silent codec loss under CPU load (MOCK):** the software HEVC decoder (`c2.android.hevc.decoder`)
  sometimes accepts inputs and never outputs them. With the real detector running concurrently it
  lost **bursts of 6-12 consecutive inputs**: 55 of 1317 inputs in one 45 s run, 11-66 per ~1200 in
  others, and 958 of 17,455 (5.5%) during the 10-minute soak. With no load it lost 0-2 per 1200.
  After a loss, later frames decode against a wrong reference until the next IDR (an IDR arrived
  every 12 frames in the mock stream). `DecodeIntegrityTracker` detects an input that never produced
  an output and marks later outputs suspect; they are dropped before reaching the detector.
  Measured against the platform's reference decode: frames the tracker flagged were truly corrupted
  (mean error 7-20, all above 2 in the sampled sets). Sampled frames it did not flag were intact
  (max 0.54) in the two cleanest runs, but earlier runs had a few unflagged outliers: one at error
  ~64 that sits exactly on the mock file's loop seam (PTS about n x 8866 ms, where the reference
  frame cannot match), and a handful at 6-13 that I could not explain (some also sit shortly after a
  seam). In a later 19-run repetition (5 mock sessions each) 17 runs passed and 2 failed after the
  gate also flagged the output just before a loss, so undetected bad frames still occur; in one
  failing session the bad frames matched the reference exactly at an offset of 1-2 frames earlier
  (right pixels, late PTS label). So undetected corruption is not ruled out. In the soak, 526 of 16,366 acquired Images
  (3.2%) were gated.
- **Hardware decoder experiment (MOCK; later adopted after live validation):** `c2.exynos.hevc.decoder` under the same
  concurrent inference load lost **0 of 1175** inputs (software: 11-55) and delivered 99.6% of
  frames. Its non-flagged frames included a few moderate mismatches (error 3-8) that I could not
  attribute. The sample warns hardware decoders can corrupt this stream, which a mock cannot test.
  After the two recorded live zero-loss runs below, the production detector default is hardware;
  `files/detector_decoder_sw` selects a software baseline at the start of the next stream session.
- Color: BT.709 limited range matched the platform's reference decode best on the mock source
  (mean absolute difference 0.51/255 vs 1.05 for BT.601 limited). The live stream's color space is
  UNKNOWN.
- Conversion cost: `YuvToBitmapConverter` takes ~9 ms for 540x960 in isolation (MOCK) but 12-150 ms
  (median ~75 ms) inside the running pipeline, from CPU contention. It reduces dispatch throughput
  but is bounded by P0.
- `Display.sendContent` is a suspend call and can wait up to 5 s for the device; the notifier keeps
  that off the detector worker (MOCK display: a send timed out when the preview view was absent).

## Limitations that must not be hidden

- **Model:** the Step 4 acceptance criterion (bottle score >= 0.5 on a ground-truth bottle) was not
  met on any image tried; see `step4-detector-validation.md`. A live run may therefore never produce
  a genuine detection above threshold.
- **Startup display text:** `CameraViewModel` still sends `Recent sighting: bottle` unconditionally
  when the display starts (the verified Step 1 behavior). The glasses showing that text therefore
  does NOT, by itself, prove a detection-triggered update. Detection-triggered updates are visible
  in the log as `live event=display_update`.
- All pipeline results below the "Live run" heading are MOCK until that section is filled in.

## Tests (instrumented; run with `adb install -r -t` then `am instrument`, not `connectedAndroidTest`)

`am instrument -w -e class <pkg>.<Class> <pkg>.test/androidx.test.runner.AndroidJUnitRunner`

| Class | What it shows |
|---|---|
| `scheduling.KeepLatestSchedulerTest` | P0 semantics (TEST) |
| `stream.DecodeIntegrityTrackerTest` | lost-input detection and suspect gating logic (TEST) |
| `detection.YuvToBitmapTest` | conversion exact vs a naive oracle over random strides/crops (TEST) |
| `detection.SightingDisplayNotifierTest` | rate limit, single in-flight, coalescing (TEST) |
| `detection.DetectorFrameDecoderMockTest`, `...FrameIntegrityMockTest`, `...YuvToBitmapFidelityMockTest` | decoder images, intact frames, conversion vs reference decode (MOCK) |
| `detection.LiveDetectionPipelineMockTest` | pipeline bounds, one worker, stale discard, restart (MOCK); `soak_...` needs `-e soakSeconds N` |
| `camera.CameraViewModelLiveDetectionMockTest`, `...DisplayMockTest` | real ViewModel wiring and display path with a FAKE detector (MOCK) |

The existing Compose UI tests (`InstrumentationTest`) cannot run on this Android 16 phone because the
bundled Espresso fails to inject input, and fixing that needs a dependency upgrade (not done).

## Mock soak (10 minutes, real detector, software decoder, no preview Surface)

`LiveDetectionPipelineMockTest#soak_mockStream_realDetector_staysBounded` with `-e soakSeconds 600`,
sampled by `tools/week2/live_capture.py` (MOCK data, 30 fps source):

| Measure | Value |
|---|---|
| frames offered to P0 / dispatched / replaced | 15,840 / 2,014 / 13,825 |
| completed (current) / stale / failed | 2,013 / 1 (the job running at stop) / 0 |
| max in-flight / max pending (counters) | 1 / 1 |
| Images acquired = closed | 16,366 = 16,366 |
| arrival (fed) per 5 s window | median 29.1 fps (26.4-30.1) |
| dispatch = completion rate | median 3.4 per second |
| inference, warm (n=2000) | median 236.8 ms, p95 294.8, min 49.3, max 363.1; first 215.6 |
| derived detector capacity | 1000 / 236.8 = 4.2 FPS (DERIVED) |
| codec inputs / lost / frames gated | 17,455 / 958 / 526 |
| process PSS | 189 MB first, 204 MB last, 210 MB max (+1.4 MB/min; not conclusive) |
| process CPU (top) | median 152% of one core (131-182) |
| threads | 65-89 |
| crashes / ANRs | none |

Ten minutes does not show long-term stability; the slow PSS rise is unexplained.

## Live run (real Ray-Ban glasses)

Capture and analyze with the tools in `tools/week2/`:

```bash
python3 tools/week2/live_capture.py /tmp/live --serial <serial> --minutes 30   # leave running
# on the phone: start session, start preview, ~60 s, stop preview, end session
python3 tools/week2/analyze_live_log.py /tmp/live/live.log /tmp/live/resources.csv
```

### Results — 2026-10-07 (HW)

The committed `a2a3302` build was reinstalled with `adb install -r` on Pixel 10a
`63261JEA315196`. An initial software session, two hardware-marker sessions, and one no-marker
hardware-default session ran against
connected Ray-Ban glasses. No crash or ANR occurred.
The user controlled the normal preview, but visual smoothness was not independently observed, so
this run establishes continued operation rather than a smoothness claim.

| Measurement | Software detector decoder | Hardware detector decoder |
|---|---:|---:|
| Detector codec | `c2.android.hevc.decoder` | `c2.exynos.hevc.decoder` |
| Session duration | 114 s | 201 s |
| SDK frame / decoded Image size | 504x896 / 504x896 | 504x896 / 504x896 |
| Image layout | `YUV_420_888`; Y 512/1, U 256/1, V 256/1 | `YUV_420_888`; Y 512/1, U 512/2, V 512/2 |
| Periodic median camera arrival | 23.95 FPS | 23.97 FPS |
| Periodic median ImageReader delivery | 15.11 FPS | 23.97 FPS |
| Codec inputs / outputs / lost | 2,430 / 1,758 / 627 | 4,675 / 4,674 / 0 |
| Images acquired / closed | 1,740 / 1,740 | 4,661 / 4,661 |
| P0 offered / dispatched / replaced | 1,740 / 962 / 778 | 4,660 / 1,608 / 3,051 |
| P0 maximum in-flight / pending | 1 / 1 | 1 / 1 |
| Warm inference median / p95 | 61.27 / 102.46 ms | 68.33 / 166.81 ms |
| Bottle detections at fixed 0.5 threshold | 0 / 962 | 0 / 1,607 |

Both decoded layouts used the full crop `[0,0][504,896]`; their timestamp divided by 1,000 matched
the propagated microsecond PTS. No resolution change, Image acquisition error, pool drop, or
decoder queue-full event was reported. Hardware P0 invariants all passed; one stale result appeared
at stop, which is within the documented expected bound. The software final summary had no stale
result. The short hardware resource sample reported PSS 249 MB first, 238 MB last, 279 MB maximum;
CPU median 142% and 77–90 threads. It is not a long-run stability measurement.

The hardware decoder is now the detector path's default, based on its two zero-loss live runs.
Create `files/detector_decoder_sw` only for a temporary software-baseline comparison; it is read
when the next stream session starts. Hardware's zero recorded lost inputs is compelling evidence,
but does not resolve the intermittent mock frame-integrity limitation or prove pixel integrity of
the live stream. The lack of a detection is consistent with the documented Step 4 model limitation;
the startup glasses text is still not evidence of a detection-triggered update.

A second hardware-marker run independently reproduced zero recorded codec losses: 1,977 inputs and 1,977
outputs, 1,930 acquired/closed Images, no acquisition error/pool drop/queue-full event, and P0
maxima of one in-flight and one pending frame. Its periodic median arrival and ImageReader delivery
were 23.97 and 23.43 FPS, respectively; warm inference median was 82.32 ms. One stale result at
stop was within the expected bound. This repeat strengthens the hardware comparison result but does
not provide the independent pixel reference needed to declare live-frame integrity guaranteed.

Finally, the production-default build was installed with `adb install -r` and run with neither
decoder marker present. It selected `c2.exynos.hevc.decoder` as intended and recorded 2,104 codec
inputs/outputs with zero losses; every one of 2,075 acquired Images was closed. P0 again stayed at
one in-flight and one pending frame (2,074 offered, 608 dispatched, 1,466 replaced), with all
automated invariants passing. Its periodic median arrival / ImageReader delivery was 23.94 / 23.61
FPS. This confirms the code-policy change itself on real hardware; it does not alter the remaining
pixel-integrity limitation.

### Hardware-default soak — 2026-10-07 (HW)

An approximately 12-minute no-marker soak of the production-default build completed without a
crash or ANR. `c2.exynos.hevc.decoder` recorded 22,327 inputs and 22,327 outputs with zero lost
inputs. The pipeline acquired and closed 22,104 Images; P0 offered 22,103 frames, dispatched
10,134, replaced 11,969, and never exceeded one in-flight or one pending job. All analyzer
invariants passed. Periodic median camera arrival / ImageReader delivery was 23.99 / 23.78 FPS;
the warm inference median / p95 was 82.34 / 92.53 ms. Process PSS was 276 MB first, 227 MB last,
282 MB maximum over the captured 714 s; process CPU median was 155% and thread count 77–87.

The detector logged `bottle_detected=true` for 54 of 9,569 current inference results, with
confidence 0.50–0.66 (median 0.52). These are genuine pipeline threshold crossings on live frames,
but no independently labelled reference was available, so they do not overturn Step 4's
ground-truth-image limitation. The notifier produced 17 rate-limited display-update attempts, all
of which failed because the glasses became disconnected during the operation. That is a separate
glasses connection failure, not a pipeline crash; the camera/decode/inference path continued until
the session was deliberately stopped.

To diagnose that transport separately from the detector's variable threshold crossings, DEBUG
builds expose **Send display test** while a session is active. It sends the visibly labelled
`Display connection test` card directly to the current display and logs
`live event=display_test_*`; it deliberately bypasses the detector and notifier, so it is never
evidence of a bottle detection or a notifier-rate-limit result.

The test was run on the real glasses after reconnecting the Display link. `sendContent` returned
`accepted=true`, and the user visually confirmed the **Display connection test** card. Therefore
the earlier soak's 17 failed notifier sends are attributed to that run's glasses disconnection, not
to a persistent display-transport failure.

### Detector-to-notifier repeat — 2026-10-07 (HW)

A subsequent 10.5-minute hardware-default session recorded 15,016 codec inputs/outputs with zero
losses, 14,867 acquired/closed Images, and bounded P0 (14,866 offered, 6,119 dispatched, 8,746
replaced; maxima one in-flight and one pending). It produced 127 `bottle_detected=true` results
among 6,118 current inferences (confidence 0.50–0.59), which in turn produced 55 rate-limited
`display_update` events with valid spacing (minimum 1.047 s). Every display send failed because
the glasses disconnected during that session. This verifies live camera → detector → notifier;
the remaining unverified link for a real detection is notifier → display *while the glasses remain
connected*. The separately verified DEBUG transport test shows the display accepts content after
reconnection.
