# Week 2 continuation (handover checkpoint)

Written when work stopped on a usage limit. Read this first. Evidence tags: **HW** = real glasses,
**MOCK** = SDK `MockDeviceKit` stream (a mock device playing `plant.mp4`; real SDK frames but not
live glasses imagery), **TEST** = deterministic logic test, **UNKNOWN** = not established.
Design details and mock results: `week2-live-pipeline.md`. Step 4 record: `step4-detector-validation.md`.

## LIVE-HARDWARE UPDATE — 2026-10-07

This update supersedes the earlier checkpoint statements that the new pipeline had not run on
glasses. The committed build at `a2a3302` was installed with `adb install -r` on Pixel 10a
`63261JEA315196`; targeted quick suites passed (scheduler 11/11, integrity tracker 9/9, YUV 9/9,
display notifier 5/5, pipeline mock 5/5, both ViewModel mock tests, and detector-decoder mock).

Five real Ray-Ban sessions completed. Software detector decode (`c2.android.hevc.decoder`, 114 s)
had real camera arrival median 23.95 FPS, 1,740 acquired/closed Images, and bounded P0
(`max_inflight=1`, `max_pending=1`), but recorded 627 lost codec inputs and decoded-frame delivery
was variable (periodic median 15.11 FPS). Hardware detector decode (`c2.exynos.hevc.decoder`,
201 s, then a 96 s repeat, then a 101 s no-marker default-path run, then a 12-minute soak) had
zero recorded lost inputs in all four runs, zero acquisition errors, and bounded P0
(`max_inflight=1`, `max_pending=1`).
The first hardware run had arrival and
ImageReader-delivered medians both 23.97 FPS with 4,661 acquired/closed Images; the repeat had
23.97 / 23.43 FPS and 1,930 acquired/closed Images. The no-marker default-path run selected
`c2.exynos.hevc.decoder`, processed 2,104 codec inputs/outputs with 2,075 acquired/closed Images,
and had periodic median arrival / ImageReader delivery of 23.94 / 23.61 FPS. No run crashed or
ANR'd. The soak logged 22,327 codec inputs/outputs, 22,104 acquired/closed Images, 10,134
dispatched P0 jobs, and 54 `bottle_detected=true` results at 0.50–0.66 confidence; its display
sends all failed after the glasses disconnected. Full evidence is in `week2-live-pipeline.md`.

The hardware result validates the comparison path on this device, but it is not a broad integrity
guarantee: the mock integrity test remains intermittent and the real stream was not pixel-compared
with an independent reference. Based on the two zero-loss hardware runs, the app now defaults to
the hardware detector decoder. Create `files/detector_decoder_sw` to run a temporary software
baseline comparison. The Step 4 ground-truth limitation remains, but the soak did log live-frame
results at or above the fixed 0.5 threshold.

For the separate display-connection issue, the DEBUG build now has a **Send display test** control
while a session is active. It sends a labelled transport test directly to the display and must not
be interpreted as a detector result.

After reconnecting the Display link, the test returned `accepted=true` and the user confirmed the
card was visible on the real glasses. The earlier soak's failed display sends therefore reflect the
glasses disconnect during that run, rather than a persistent app display-path problem.

A later 10.5-minute hardware-default repeat logged 127 live threshold crossings and 55 correctly
rate-limited notifier update attempts (all spaced at least 1.047 s), while retaining zero codec
losses and bounded P0. Each send failed after the glasses disconnected. Thus detector → notifier is
verified on hardware; real notifier → display still requires a qualifying detection while the
glasses stay connected. The standalone labelled display test remains the verified transport check.

## CURRENT STATUS

(Reconciled on 2026-10-08 with the hardware update above and `week2-report.md`; the earlier text of
this section said no live run had happened, which is no longer true.)

- Steps 1-3 verified on hardware (HW): camera + glasses display together, ~24 FPS arrival, detector
  initializes (EfficientDet-Lite0, `bottle`, 0.5, `IMAGE`, CPU/XNNPACK).
- Step 4 closed with a documented limitation: bottle confidence >= 0.5 was **not** reached on any
  ground-truth still image (2 personal photos, 4 COCO images). Do not change the detector settings.
- Steps 5-6 validated on the real glasses (HW) by the Codex session: live 504x896 frames reach the
  detector at ~24 FPS; P0 stayed bounded (max in-flight 1, max pending 1); hardware detector decode
  had 0 recorded lost inputs in every long run; no crash or ANR.
- Step 7 mostly done: detector -> notifier verified on hardware (54 and 127 live threshold crossings,
  55 rate-limited notifier updates); the labelled debug display card was visible on the glasses. A
  single uninterrupted real detection -> notifier -> visible card was **not** observed (the glasses
  disconnected during the sessions with detections). See `week2-report.md`.
- Latest code on `main` at the time of this reconciliation: `0363b8e`.

## STEP 5 STATUS (live frames to detector)

| Item | Status |
|---|---|
| Detector-side decoder `DetectorHevcDecoder` (own thread, bounded input queue, integrity gating) | implemented; MOCK-tested; **HW-validated**; default is the hardware codec `c2.exynos.hevc.decoder` (create `files/detector_decoder_sw` for a software baseline) |
| `DetectorFrameDecoder`: decoder -> `ImageReader` YUV_420_888, owned pooled copy, Image closed at once | implemented; every acquired Image was closed in mock and hardware soaks |
| Hardware-free tests | passing on the mock (list in `week2-live-pipeline.md`); the Compose UI tests cannot run on this Android 16 phone |
| Live (HW) properties | SDK frame 504x896 and decoded Image 504x896, full crop `[0,0][504,896]`, Image timestamp / 1000 matches the SDK PTS; arrival median ~23.95 FPS, ImageReader delivery ~23.4-23.97 FPS (hardware decoder) |
| Software decoder on real glasses | lost 627 of 2,430 codec inputs in a 114 s run and delivered a variable ~15 FPS, hence the hardware default |
| YUV to ARGB, detector integration | implemented and running live; warm inference median ~61-82 ms on live frames (mock stream: ~237 ms) |
| Still UNKNOWN | live color space; pixel-level integrity of live frames (no independent reference); the mock integrity test remains intermittent |

## STEP 6 STATUS (P0)

- `KeepLatestScheduler` (`00c1311`): 11/11 deterministic tests (TEST), mutation-checked.
- Integrated in `LiveDetectionPipeline`; on real glasses max in-flight stayed 1 and max pending 1 in
  every hardware run (HW); mock soak also showed heavy replacement (13,825 of 15,840 frames).
- `latest_replaced` replacement evidence on the live stream is in the hardware logs summarized in
  `week2-live-pipeline.md`.

## STEP 7 STATUS (end to end)

Done on hardware: camera -> preview + detector decode -> P0 -> one worker -> notifier (verified);
the notifier's display transport verified separately with the labelled debug card (HW).
Not observed: one continuous real detection -> notifier -> visible card with the glasses staying
connected. The glasses show `Recent sighting: bottle` unconditionally when the display starts (Step 1
behavior), so that text proves nothing about detection; detection-triggered updates appear in the log
as `live event=display_update`.

## IMPORTANT ARCHITECTURE DECISIONS (do not redo)

Pipeline: SDK compressed HEVC `VideoFrame` -> existing preview `HevcDecoder` (unchanged) and, in
parallel, `DetectorHevcDecoder` -> `ImageReader` -> owned YUV copy (pool of 4) -> `KeepLatestScheduler`
(P0) -> ONE `DetectorWorker` thread (`YuvToBitmapConverter` -> `BottleDetector.detect`) ->
`SightingDisplayNotifier` (<= 1 glasses update/s, 1 send in flight, rest coalesced).

- **Separate detector decoder, not `HevcDecoder` reuse.** A Surface-configured `MediaCodec` returns
  no pixels. The sample `HevcDecoder` also mistypes the SDK's first IDR (it starts with an empty NAL
  `00 00 00 01 00 00 00 01`, header read at start+3) and lost the first ~12 frames.
- **Never trust `VideoFrame.width/height` as the decoded size**; use the Image's own size/crop/strides.
- **P0 sits after decode** (HEVC predicted frames cannot be skipped), at the owned-YUV stage; the
  expensive steps (YUV to ARGB, Bitmap, inference) run only for dispatched frames.
- Detector config is fixed; no queue, executor backlog or per-frame coroutine anywhere.
- `SightingDisplayNotifier` claims the in-flight slot before the rate interval so a busy drop does
  not consume the interval. `Display.sendContent` can block up to 5 s on the device.
- Compose UI tests are unusable here; tests drive the SDK mock directly (`MockStreamSource`,
  `MockGlassesFixture`). Use `adb install -r -t` + `am instrument`, never `connectedAndroidTest`
  (it uninstalls the app and can wipe registration).
- Mock display needs `fixture.glasses.services.display.createPreviewView(ctx)` to acknowledge sends;
  `META_RAYBAN_DISPLAY` is the display-capable mock model (`RAYBAN_META` has no display).
- Hardware HEVC decoder: production default after zero-loss live runs on the real glasses. Create
  `files/detector_decoder_sw` to opt into a temporary software-baseline comparison session. The
  intermittent integrity caveat remains because live frames lack an independent pixel reference.

## MEASUREMENTS COLLECTED SO FAR

Mock (30 fps source, real detector; software decoder unless noted):
- Inference (10-min soak, n=2000 warm): median 236.8 ms, p95 294.8; derived capacity 4.2 FPS (DERIVED).
- Soak: 15,840 offered, 2,014 dispatched, 13,825 replaced; max in-flight/pending 1/1; no crash.
- Software decoder under load lost 5.5% of inputs; hardware decoder (mock) lost 0 of 1175.
- YUV to ARGB 9 ms isolated, median ~75 ms inside the mock pipeline.

Real glasses (HW, from the Codex session; see `week2-live-pipeline.md` for the full runs):
- Camera arrival median ~23.95-23.99 FPS; live frames 504x896.
- Software decoder, 114 s: 627 of 2,430 inputs lost; hardware decoder, 201 s: 4,674 of 4,675 outputs.
- Hardware soak ~12 min: 22,327 inputs/outputs, 22,104 Images acquired = closed, max in-flight/pending
  1/1, warm inference median 82.3 ms; 54 results with bottle_detected=true (confidence 0.50-0.66).
- 10.5-minute repeat: 127 threshold crossings, 55 rate-limited notifier updates (spacing >= 1.047 s).

## FILES CHANGED (this effort; all under `app/src/` unless noted)

main: `stream/DetectorHevcDecoder.kt`, `stream/DetectorFrameDecoder.kt`, `stream/DecodeIntegrityTracker.kt`,
`detection/LiveDetectionPipeline.kt`, `detection/OwnedYuvFrame.kt`, `detection/YuvToBitmap.kt`,
`detection/RateGate.kt`, `detection/SightingDisplayNotifier.kt`, `detection/BottleDetector.kt` (detect API),
`scheduling/KeepLatestScheduler.kt`, `camera/CameraViewModel.kt` (hand-off, lifecycle, display notifier,
test hook, hardware marker). androidTest: tests under `scheduling/`, `stream/`, `detection/`, `camera/`,
plus `MockStreamSource.kt`, `MockGlassesFixture.kt`. Repo: `docs/`, `tools/week2/`.

## COMMITS CREATED

`fae0777` project, `574e833` model asset, `065b08c` detector setup, `980b331` Step 4 API + harness,
`00c1311` P0 scheduler, `309758a` detector decode + YUV conversion, `4c3df8e` live pipeline,
`c0ba2f2` wired into `CameraViewModel`, `8637ad8` display notifier, `d7e5e02` checkpoint, `a2a3302`
this document, then the Codex-session commits `41281aa` ... `0363b8e` (hardware validation, hardware
default, debug display test, Week 2 report).

## CURRENT GIT HEAD

`0363b8e` at the time of the 2026-10-08 reconciliation (branch `main`); check `git log -1`.

## EXACT NEXT ACTION

Week 2 work is complete except the uninterrupted real detection -> notifier -> visible card event.
Week 3 (P1 FIFO scheduler, frame-level logging, capture/replay) continues in `week3-continuation.md`.

## PHYSICAL USER ACTION STILL REQUIRED

Only to close the Week 2 gap: with the glasses connected and staying connected, show a bottle until a
`live event=display_update` is logged and confirm the card is visible on the glasses.

## UNVERIFIED ITEMS

Live color space; pixel integrity of live frames (no independent reference); detector behavior vs
ground truth on glasses imagery; one continuous real detection -> visible card; long-run stability
beyond ~12 minutes.

## KNOWN FAILURES / LIMITATIONS

- Model: no bottle >= 0.5 on any ground-truth image (Step 4); a live run may never trigger a detection.
- `DetectorFrameIntegrityMockTest` is **intermittent**: in the final 19-run repetition 17 passed and 2
  failed (each run is 5 mock sessions; a failing run had at least one session with delivered frames that differ from the reference). The gate flags frames after
  a detected loss and the frame before it, yet some bad frames still pass. Observed causes so far
  (MOCK): (a) codec loses bursts of inputs under CPU load (gated); (b) the frame before a loss is
  partly degraded (now also flagged); (c) in one failing session frames matched the reference exactly
  at an offset of 1-2 frames earlier, i.e. correct pixels with a late PTS label (not gated; unexplained);
  (d) the SDK-delivered AU bytes for an identical PTS differed between sessions in 2 of ~30 sessions
  (cause unknown: possible SDK buffer reuse, which would be the "frame lifetime" unknown, or mock
  variation). Do not claim the detector input is guaranteed intact.
- Reference comparisons are invalid beyond the mock file's 8.87 s: the mock loops with growing PTS
  (use `pts % duration`), and frames at the loop seam never match.
- In-pipeline YUV to ARGB (~75 ms median) is slower than isolated (9 ms); inference ~237 ms; derived
  detector capacity ~4 FPS vs ~24-30 FPS arrival, so P0 replaces most frames by design.
- Conversion uses BT.709 limited range chosen on the mock; live color space unknown.
- The startup display text is unconditional (see Step 7 status).
- Stopping the stream joins decoder threads on the calling thread (up to ~1-2 s worst case).
