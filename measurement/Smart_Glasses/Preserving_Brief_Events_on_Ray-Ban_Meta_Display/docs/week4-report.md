# Week 4 report - Week 3 re-verification, memory accounting, P2 change-triggered scheduler

Evidence labels (as in Week 3): VERIFIED = observed on the device; TEST VERIFIED = JVM/Python tests run;
CODE INSPECTED; INFERRED; UNKNOWN. Week 4 results are TEST VERIFIED (JVM, Python) and, since the follow-up run in §5.4, VERIFIED on the
Pixel 10a with the MOCK stream (Gradle build, 102 unit tests, 9 instrumented tests). Nothing here was measured on the real
glasses; those checks are listed in section 7.

Baseline: `507afe5` (GitHub `krxa14/RayBanScheduler` = local working copy, clean). Requirements authority:
`rayban_meta_display_scheduler_proposal.md` (sections 1-6).

## 0. Build environment used this session (read first)
Google Maven, Maven Central and the Gradle distribution server were not reachable from the work environment.
`./gradlew` could not run, so **no APK was built and no Gradle task was run**. As a substitute:
- **JVM unit tests**: every Android-free main source + every file under `app/src/test` compiled with the Kotlin 2.0.21
  compiler that ships inside Gradle 8.14.3, then run with JUnit 4.13.2. The project itself uses Kotlin 2.2.21 and AGP.
- **Android-dependent sources** (`LiveDetectionPipeline`, `OwnedYuvFrame`, `YuvToBitmap`, `PixelBudget`, `FrameChange`,
  `DecodedReplayRunner`, `ClipReplayRunner`): compiled against small hand-written stubs for `Rect`, `Bitmap`, `Image`, `Log`
  and the HEVC decoder API. Then the REAL pipeline was run end to end on the JVM, with a fake detector (section 5.3). The stubs
  are not in the repo.
- **Not compiled at all**: `CameraViewModel.kt` and the instrumented tests (`androidTest`). They need the SDK.

=> Done afterwards on the user's Mac: Gradle build + 102 unit tests + 9 instrumented tests on the Pixel all pass (§5.4).

## 1. Week 3 verification (proposal requirement -> implementation -> evidence)
"prev" = implemented before this session; "now" = changed this session.

| Proposal requirement | Implementation | Verification | Result | Status | Remaining |
|---|---|---|---|---|---|
| P1: 3 pending, append while space, oldest first, drop NEW when full (`queue_full`), in-flight never touched | prev `BoundedFifoScheduler`, `FrameScheduler` | `BoundedFifoSchedulerTest` 12 (empty, FIFO order, fill, drop-new, busy, completion->next, discard release, concurrent producers, stop/restart, capacity); Week 3 live session §17 | 12/12 pass; live: max depth 3, 550 `queue_full`, 0 `latest_replaced` | VERIFIED | - |
| P0: 1 pending, replace (`latest_replaced`), never overwrite in-flight, dispatch latest | prev `KeepLatestScheduler` | `KeepLatestSchedulerTest` 11 + SIMSWEEP regression | pass; SIMSWEEP P0/P1 rows identical to Week 3 report §8 after all changes | TEST VERIFIED (no regression) | re-run device P0 test |
| Same detector / stream / resolution / cap for all policies | prev `LiveDetectionPipeline`, `RunManifest.CONFIG`; now cap is a single shared parameter | code inspected; `commonStartCap_appliesIdenticallyToAllPolicies` | pass | TEST VERIFIED | - |
| Ledger row for every observed frame (ids, arrival, action/reason, depth, dispatch, result, detection) | prev `FrameLedger`, `FrameEventWriter` | `FrameLedgerTest` 9 | pass | VERIFIED (live §17) | - |
| **Phone arrival time taken at the SDK callback** | prev: `arrival_ns` = scheduler admission time, i.e. after HEVC decode and the decoder's 1-frame hold-back. **now**: `callback_ns` added (monotonic, at `onCompressedFrame`, matched to the decoded frame by pts). `arrival_ns` unchanged | stub-JVM run: `callback_ns <= arrival_ns` on every processed row | pass | **GAP FIXED (now)**, TEST VERIFIED | device check of the pts match rate |
| **Allocated pixel bytes + queue occupancy logged at each decision** | prev: occupancy only. **now**: `owned_images`, `pixel_bytes` in every row; `sched_ns` (admission overhead) in every row | stub-JVM run + analyzer | pass | **GAP FIXED (now)**, TEST VERIFIED | - |
| Ingress replacement separated from scheduler drops | prev: implicit only (ImageReader `acquireLatestImage`). **now**: `ingress_replaced_derived = codec_outputs - images_acquired` in summaries | code inspected | - | IMPLEMENTED BUT NOT TESTED | device check. Per-frame rows are impossible for these frames (never copied, no frame id) |
| Log writes off capture/inference paths | prev bounded queue + writer thread | `FrameLedgerTest` writer tests | pass | TEST VERIFIED | - |
| SDK timestamps not mixed with the phone clock | prev: pts used only as an id; latencies use `System.nanoTime` | code inspected | - | CODE INSPECTED | - |
| Lightweight callback; no unbounded image-task queue | prev: callback copies the HEVC access unit and enqueues it (bounded). One worker task per dispatch only | code inspected | - | CODE INSPECTED | - |
| One-slot ingress mailbox with latest replacement | prev: `ImageReader.acquireLatestImage` + 1 held-back frame | code inspected | - | IMPLEMENTED (deviation, see §3) | - |
| Scheduler state on one executor; features there; recognition on a separate worker | prev: lock-serialized scheduler shared by the decoder and worker threads; feature runs on the decoder thread before admission; one `DetectorWorker` | code inspected; concurrency tests | pass | IMPLEMENTED (deviation, see §3) | - |
| **<= 8 app-owned images and <= 32 MiB of pixels, whichever first; counted and logged** | prev: pool count bounded (4/6) by construction; **bytes not counted, enforced or logged**. **now**: `PixelBudget` (8 images registered at pool construction, byte growth refused past 32 MiB) on pool frames, conversion scratch and thumbnails | `PixelBudgetTest` 4; stub-JVM `pixelBudget_refusesOverCap_frameAndConverter`; stub-JVM replay peaks P0 6.03 / P1 7.32 / P2 6.69 MiB | pass | **GAP FIXED (now)**, TEST VERIFIED | device peak bytes (real strides add padding) |
| Replaced / dropped / failed / stopped frames released; no reconnect leak | prev exactly-once release | scheduler tests; stub-JVM "pool whole" after stop for P0/P1/P2 | pass | TEST VERIFIED (+ VERIFIED live P1 §17) | - |
| Capture SDK clips with frame ids + callback timing; replay at recorded intervals; bounded; lateness logged; same scheduler/detector | prev `ClipRecorder`, `ClipFormat`, `ReplayDriver`, `ClipReplayRunner` | `ClipReplayTest` 7; device `ClipReplayMockTest` with a MOCK clip (Week 3 §13) | pass | IMPLEMENTED; **real glasses clip never recorded** | **REQUIRES PHYSICAL HARDWARE**: record ≥ 1 real clip and replay it |
| COCO deterministic replay (1116 frames, 46.5 s, 11 events, 3 runs each) | prev | Week 3 §16 | historical | VERIFIED (pre-decoded stills; **not** a captured SDK clip) | - |
| EfficientDet-Lite0, bottle, 0.5, IMAGE, one worker, no training/switching/cloud | prev `BottleDetector` | code inspected | - | VERIFIED (config) | - |
| Text card "Recent sighting: bottle"; ≤ 1 update/s; same dedup for all policies; recognition logged before display; old session rejected | prev `SightingDisplayNotifier`, `RateGate` | device `SightingDisplayNotifierTest`, `CameraViewModelDisplayMockTest` (Week 2/3) | pass | IMPLEMENTED; **coalesces with 0 pending cards** (proposal: one pending, see §3) | **REQUIRES PHYSICAL HARDWARE**: card never observed on the glasses from a real detection |
| Start/Stop controls; detailed frames only in recording mode | prev | code inspected | - | CODE INSPECTED | - |
| Dispatch on arrival, completion, and cap-timer expiry | prev: arrival + completion. **now**: optional common start cap with a one-shot timer wakeup (default OFF) | `startCap_*` tests (3) + all-policy cap simulation | pass | TEST VERIFIED (timer) | cap stays OFF: live P1 dispatched ~14.5/s < ~21 fps arriving, so inference did not keep up and the proposal's condition for a cap was not met |
| Worker failure releases frame and resets busy; session ids reject stale results | prev | `failingDispatch_*`, `workerFailure_*`, `stop_*`, `restart_*` tests | pass | TEST VERIFIED | - |

## 2. Changes this session to Week 3 functionality (all additive; P0/P1 decisions unchanged)
1. `callback_ns` (SDK-callback arrival) in each ledger row. `arrival_ns` keeps its Week 3 meaning, so Week 3 analyses are unchanged.
   For Week 6 the proposal's latency is `result_ns - callback_ns`. The analyzer prints both (`callback_to_result_ms`).
2. `PixelBudget`: app-owned image/byte accounting and enforcement. A refused growth drops that frame
   (decoder "copy failed" path) or fails that inference (worker path). In both cases the frame is released.
3. Optional common start cap + timer (`minStartIntervalNs`, default 0). With 0, every P0/P1 code path is the Week 3 one.
   SIMSWEEP output is identical.
4. Summary-line counters: pixel bytes and peak, budget refusals, `ingress_replaced_derived`, timer wakeups.

## 3. Documented deviations / interpretations (please confirm with Ting Ting)
- **Image definition.** "Images" = frame buffers that can hold a distinct received frame (the pool: ingress/being filled,
  decoder hold-back, pending, in-flight). The conversion bitmap of the in-flight frame and the two 96x72 thumbnails count
  in **bytes**, not as extra images. P1 = 6 images, P2 = 5, P0 = 4.
- **SDK-side buffers.** The SDK delivers HEVC, not decoded frames. The app's own MediaCodec/ImageReader buffers (max 3,
  each closed immediately after the copy) are treated as the SDK-delivery stage, outside the 8/32 budget. Counting them
  would put P1 at 6 + 3 = 9 > 8.
- **Executor.** The scheduler is lock-serialized, not a single executor. The decoder thread admits and the worker
  completes, both under one lock. There is no per-frame task, and the semantics match the proposal's control flow. Not changed.
- **Ingress mailbox.** Provided by `acquireLatestImage` plus one held-back frame, not by a separate one-slot object.
  Replacements are counted (derived), not logged per frame.
- **Display.** Coalescing keeps **zero** pending cards rather than one. The card text is constant, so a pending card
  would only re-send the same text. It is identical for every policy.

## 4. Week 4: P2 implementation
**Change score.** `LumaThumbnail` (Week 4 step 3, unchanged) stretches the whole crop of the Y plane to 96x72 by area
averaging. Orientation and aspect handling are the same for every frame. `ChangeScorer` compares each thumbnail with
the previous **delivered** frame's (every frame offered to the scheduler, not only dispatched ones). It updates
the reference after every comparison and does not allocate per call. `ChangeScorer.normalize` = gray levels / 255 = the
proposal's `change` in [0, 1]. The first frame of a session (and an invalid image) has no score (NaN). An invalid image
leaves the previous thumbnail untouched. The score never uses detector output, labels or future frames.
For P2 it is computed on the decoder thread before admission. The row records `feature_ns`.

**Slots** (`scheduling/ChangeTriggeredScheduler.kt`, behind the common `PolicyScheduler`):
- The worker is busy and `change > threshold` (strict) and the protected slot is empty -> **protected**. That frame stays
  until it is dispatched (it is never overwritten).
- Everything else -> **fallback**: the first frame, unscored frames, and high-change frames while the protected slot
  is full. A frame already in the fallback is replaced and released (`fallback_replaced`).
- Pending frames are never more than 2. There is no ranking, no expiry and no extra queue.

**Dispatch.** Only one slot occupied -> dispatch it. Both occupied -> alternate, starting with protected. State = the slot
of the previous queued dispatch in the session, reset at start/stop. A frame that arrives at an idle worker is dispatched
at once (`p2_slot = "direct"`), exactly like P0/P1, and does not change the alternation. Same worker, detector, release
path, session ids and optional start cap as P0/P1.

**Selection.** App-private marker files, like Week 3:
- `files/scheduler_policy_p2` selects P2. If both P1 and P2 markers exist -> P0 with an error log.
- `files/p2_threshold` holds the normalized threshold.

The threshold is logged in `policy_selected`, `session_start` and every P2 row.

**Temporary threshold.** `DEFAULT_P2_THRESHOLD = 0.05` (12.75 gray levels). It is for functional testing only and **not
calibrated**. It was picked to sit between the Week 4 mock-stream median (4.67 gray = 0.018) and the COCO hard cuts
(≥ 45.5 gray = 0.178). Week 5 replaces it with one value chosen from development footage.

**P2 log fields** (additive to the Week 3 row):
- Score and threshold: `change`, `change_score` (gray levels, Week 4 compatible), `change_threshold`, `feature_ns`.
- Slots: `p2_slot` (protected/fallback/direct), `p2_dispatch_slot`, `p2_protected_occupied`, `p2_fallback_occupied`
  (occupancy after the arrival decision).
- Drop reason `fallback_replaced`.
- Every policy also gets `sched_ns`, `callback_ns`, `owned_images` and `pixel_bytes`.

**Threshold tooling** (Week 5 input): `tools/week4/change_distribution.py` now reports pooled p70/p85/p95 in gray levels
**and normalized** (the units of the `p2_threshold` file). `--csv` exports every scored frame. It selects nothing.

## 5. Test report
### 5.1 Commands and results (this session)
| Suite | Command (substitute for Gradle, see §0) | Result |
|---|---|---|
| Baseline JVM (before any change) | Kotlin 2.0.21 + JUnit over `app/src/test` | **69/69 pass**; SIMSWEEP = Week 3 §8 |
| JVM after changes | same | **102/102 pass**: 69 existing (2 intentionally updated: `P2` now parses; factory bound test includes P2) + `ChangeTriggeredSchedulerTest` 21 + `P2SimulationTest` 6 + `PixelBudgetTest` 4 + `ChangeNormalizeTest` 2 |
| SIMSWEEP regression | `SchedulerSimulationTest` | P0/P1 rows identical to Week 3 report §8 |
| Mutation checks on P2 rules | single-line mutants: protected overwrite, `>=` vs `>`, no release on replace, always-protected, alternation start (reset line) | **5/5 killed**; 1 further mutant (field initializer of the alternation state) survived because it is equivalent: `start()` always overwrites it |
| Stub-backed pipeline replay | real `LiveDetectionPipeline` + `ReplayDriver`, 240 synthetic 504x896 frames at 24 fps, fake 120 ms detector, P0/P1/P2 | **2/2 pass** (below) |
| Analyzer on those ledgers | `tools/week3/analyze_frame_events.py` | **ALL PASS** for P0, P1, P2 |
| Python | `python3 -m unittest` in `tools/week3`, `tools/week4`, `tools/week5` | **7 + 4 + 5 + 3 = 19/19 pass** (Week 3 baseline 3 + 4 + 4 = 11 still pass) |

### 5.2 What the JVM P2 tests cover
- **Score.** First frame, identical frames, known differences, [0, 1] range, comparison with the previous delivered
  frame, invalid image, 96x72 size.
- **Threshold.** Equality, `nextUp`, NaN/negative, threshold 1.0, invalid threshold.
- **Slots.** Protected accepts, is never overwritten, stays valid until dispatch, extra high-change frames go to fallback,
  released after processing. The first frame and ordinary frames go to fallback. Replacement releases the old frame;
  fallback never holds more than one.
- **Dispatch.** Protected only, fallback only, both -> protected first, then alternation (P, F, P, F). Alternation after a
  single-slot dispatch and after a session reset. No double dispatch; one in flight.
- **Failure paths.** Dispatch failure, worker failure, stop (both slots released, stale completion), restart isolation.
- **Start cap.** Deferral + timer + protected-first on wakeup; stale timer from an old session; cap off by default.
- **Bounds.** 300 randomized sequences: ≤ 2 pending, ≤ 1 in flight, exactly-once release, the protected frame is never
  released before dispatch. 4-thread concurrent producers.
- **Simulation.** Deterministic trace; P2 keeps a brief onset frame that P0 replaced; P2 without scores = P0. Head-turn
  burst: protected used but fallback still served. Common cap identical for P0/P1/P2.
- **Ledger.** One row per frame with slot, reason and occupancy fields.

### 5.3 Stub-backed end-to-end replay (SIMULATED input, fake detector; not a measurement)
Synthetic scene, three "bottle" events of 12/36/12 frames, real converter/scorer/budget/ledger/writer, real-time replay:

| | dispatched / 240 | drops | protected | max pending | peak pixel bytes | events with a detection |
|---|---|---|---|---|---|---|
| P0 | 81 | 159 `latest_replaced` | - | 1 | 6.03 MiB | 3/3 |
| P1 | 84 | 156 `queue_full` | - | 3 | 7.32 MiB | 3/3 |
| P2 | 82 | 158 `fallback_replaced` | 6 | 2 | 6.69 MiB | 3/3 |

- **P2 protected exactly the 6 event boundaries**: frames 40, 52, 120, 156, 200 and 212 (each onset and the first frame
  after each event).
- The 3 post-event frames are the proposal's predicted failure case: a protected frame that shows no target.
- Scores are in [0, 1], the first frame is null, and the threshold is recorded on every row.
- `callback_ns <= arrival_ns <= dispatch_ns <= result_ns` holds, and every sighting traces back to its processed frame id.
- The ~0.6 ms median JVM feature time is a container timing, **not** a device number. Device cost is in `docs/week4-continuation.md`
  (0.83 ms at 504x896).

### 5.4 Gradle + Pixel 10a run (2026-10-12, user's Mac, serial 63261JEA315196) - VERIFIED
Run via `~/Downloads/run_week4_checks.sh` (JDK jbr-21.0.11, the project's Android Studio JDK; Gradle 8.14 does not run on
Java 25). App installed with `install -r` (app data kept), tests run with `am instrument`.
- `./gradlew assembleDebug testDebugUnitTest assembleDebugAndroidTest`: BUILD SUCCESSFUL (Kotlin 2.2.21 / AGP).
  **Unit tests 102/102 pass** (14 classes, incl. ChangeTriggeredSchedulerTest 21, P2SimulationTest 6, PixelBudgetTest 4,
  ChangeNormalizeTest 2); SIMSWEEP P0/P1 rows identical to Week 3 §8.
- Instrumented, MOCK stream, real EfficientDet-Lite0: **9 tests, 0 failed** (1 soak test skipped by design: needs
  `-e soakSeconds N`). Includes the new P2 bounds test, the 8-image/32-MiB assertions for P0/P1/P2,
  `DeterministicInputMockTest` now running P0,P0,P1,P1,P2,P2 (identical scheduler input in all six; identical P2 change
  scores in both P2 runs; first frame null; scores in [0,1]), and `ChangeObserverMockTest` (Week 4 observer unchanged).
- Device RESULT lines (MOCK stream, 20 s each, one run; not a policy comparison):

| | fed | delivered/offered | dispatched | drops | max pending | inference median ms |
|---|---|---|---|---|---|---|
| P0 | 582 | 523 | 65 | 457 `latest_replaced` | 1 | 235 |
| P1 | 474 | 434 | 63 | 368 `queue_full` | 3 | 236 |
| P2 | 597 | 557 | 94 | `fallback_replaced` (count in ledger) | 2 | 175 |

  Max in-flight 1 for all; no failed inference; pool whole after stop. Inference times differ between these single runs
  (P2 median 175 ms vs ~235 ms); this is run-to-run device variation on a mock stream, not a P2 effect, and is not used
  as evidence of anything.

### 5.5 Phone round 2 (2026-10-19, Pixel 10a, MOCK stream / COCO stills) - VERIFIED
Scripts `run_week4_phone2.sh` and `run_week4_cpu.sh` (build, 102 unit tests, `install -r`, `am instrument`). Not real glasses.
- **P2DeviceValidationTest 2/2 pass** (two runs).
  - P2 ledger: one row per frame (401); `callback_ns` matched 401/401 frames and never after `arrival_ns`; app-owned peak
    8.4 MiB / 5 images; 8 protected admissions, all dispatched, all with change > threshold; only `fallback_replaced` drops;
    analyzer 13/13 checks PASS.
  - **Decode delay (finding):** SDK callback -> scheduler arrival median 67.6-73.4 ms (HEVC decode + 1-frame hold-back).
    Week 3's `arrival_ns` latencies therefore exclude ~70 ms; Week 6 uses `result_ns - callback_ns`.
  - **P2 feature cost (finding):** on the live decoder thread, 540x960 mock frames: wall median 4.7 ms, **CPU time median
    4.26 ms, p95 5.9 ms** (`feature_cpu_ns`, added this round). Real compute, not preemption; about 5x the isolated Week 4
    benchmark (0.83 ms at 504x896), likely core/frequency placement of the decoder thread (INFERRED). About 10% of a
    41.7 ms frame period; P2 delivered/fed 93% vs 90-92% for P0/P1, so no extra input loss observed. Score definition unchanged.
  - **Common start cap 300 ms (test value), all three policies:** min gap between starts 300.2-300.7 ms, timer wakeups
    3-26 per policy, one worker, bounds held. Cap stays OFF for experiments.
- **ClipReplayMockTest pass** (record MOCK clip, replay P0,P0,P1,P1,P2,P2): analyzer ALL PASS on all six; frames entering
  the scheduler 228-234 per run (the known Week 3 HEVC-replay nondeterminism).
- **COCO workload under P2 x3 (DIAGNOSTIC, not the Week 6 comparison):** input identical in all 3 runs (1116 frames,
  17 pixel CRCs). Events preserved 33/33, detected 15/33, on time 15/33 (= the detector's offline reference: 15/15 of
  detectable events, 0/18 of undetectable). Arrival->result median 315.8 ms, p95 523.5 ms; max pending 2; 952-954
  `fallback_replaced` per run. Same detection outcome as Week 3 P0/P1 on this workload (ceiling effect: every event outlasts
  one inference), with P0-like latency. No conclusion about P2's benefit is drawn from this.
- Process note: Android Studio, open with the project, overwrote three synced files once; the rerun copied and checksum-
  verified them with Android Studio closed. Quit Android Studio before syncing files.

### 5.6 Live Ray-Ban glasses (2026-10-20, Meta RB Display + Pixel 10a) - VERIFIED, REAL GLASSES
Evidence class: real glasses, real HEVC stream, hardware decoder, live P2, threshold 0.05 (temporary default; the
`p2_threshold` file write failed in the script, so `threshold_source=temporary_default`, same value). Functional
validation only: no annotations, so no recall/latency claim about P2's benefit.

**Run 1 - guided P2 session (`run_p2_live.sh`):** sessions 3 and 5 (session 1 ended by the device after 1 s).
- 6,137 frames (session 5: 4,963 frames over 210 s, ~24 fps; session 3 switched 504x896 -> 360x640 mid-stream, as in
  Week 3). Analyzer **13/13 PASS**: one row per frame, max pending 2, one worker, protected frames never dropped,
  change in [0,1], protected only above threshold, peak 7.8 MiB / 5 images, no unfinalized frames.
- Inference median 82.9 ms; arrival->result median 125 ms; **callback->result median 203 ms, p95 327 ms**.
- P2 feature CPU time median 3.8 ms, p95 6.6 ms on real frames.
- Bottle detected at 3 moments (11 frames), confidence only 0.50-0.57 (the detector barely recognises this bottle).
- **Finding for Week 5:** all 11 detections came through the fallback slot; the bottle frames had change 0.003-0.035,
  below the 0.05 threshold. Protected admissions (183) clustered in the head-turn segment (9-11 per 5 s): the proposal's
  predicted false-protection case. The threshold must be chosen from development footage before P2 can help here.
- **Real SDK clips recorded:** 1,272 frames (66.7 s) and 4,000 frames (166 s, recorder cap reached). This closes the
  Week 3 "capture a few clips" gap; replaying them is Week 5 work.
- **Card not seen.** Logs: display attached once (first session); after "Session ended by device" the display closed
  and was never re-attached; all 4 card sends failed with "Device is not connected".

**Bug found and fixed (CameraViewModel, pre-existing since Week 2):**
1. The display reference was never cleared, and `attachDisplay()` returns early when it is set, so every session after
   the first sent cards to a closed display. Now released at session end and on display CLOSED; cards are sent only
   while the display reports STARTED.
2. A "Recent sighting: bottle" card was sent when the display started, before any detection. Removed: the card now
   only follows a real detection (proposal: the card describes a past observation).
3. `CameraViewModelDisplayMockTest` now also checks a second session (restart).

**Second bug fixed (FrameEventWriter, pre-existing since Week 3):** `flush()` could return between the writer thread
taking a row off the queue and marking itself busy, so the last rows might not be on disk yet. Seen once on the Mac
(`writer_keepsOnlyTheNewestFiles` failed); not reproduced in the work container (0/200 for old and new code under CPU
load). Now flush() waits on a count of accepted-but-unwritten rows.

**Run 2/3 - display fix check (`run_display_fix.sh`):** build + 102 unit tests pass; mock display test (2 sessions)
OK both runs.
- Run 2 (4 sessions): display attached 4x, released 4x; 3 cards sent, **0 failed**; the one session without a card
  had no detection.
- Run 3 (2 sessions, user observed): **card seen in both sessions**; 5 sends, 0 failed; attached 2x, released 2x.
- Observation: the card stays until the session ends and repeated sightings resend identical text, so updates are not
  visible. Proposal-compliant ("describes a past observation"); options (timestamp / auto-clear) left for a decision.

### 5.7 Card auto-clear on the glasses (2026-10-21) - VERIFIED, REAL GLASSES
Commit `d810a38` adds a 5 s auto-clear of the "Recent sighting: bottle" card (same for every policy). Checked with
`run_card_clear.sh`: build + 108 unit tests pass, mock display test OK, then one live session on the glasses:
- 6 card updates, 5 clears, 0 failed sends, 0 failed clears; display released at session end.
- Each clear came 5.1 s after the last card update (18:44:39.9 -> 18:44:45.0, 18:44:59.0 -> 18:45:04.1,
  18:45:26.2 -> 18:45:31.2, 18:45:33.1 -> 18:45:38.2). A second sighting at 18:45:43.7 refreshed the card and
  restarted the wait (cleared 18:45:48.8).
- User observed: the card disappeared about 5 s after the bottle was put away and came back on the next sighting.
- Detection confidence on this bottle stayed at 0.50-0.55 (the detector barely recognises it).

### 5.8 Still open
Card timing/visibility choice (above); threshold calibration on development footage (Week 5); annotated clips.

## 6. Files
**Added**
- `scheduling/ChangeTriggeredScheduler.kt`, `detection/PixelBudget.kt`
- Tests: `ChangeTriggeredSchedulerTest`, `P2SimulationTest`, `PixelBudgetTest`, `ChangeNormalizeTest`
- `tools/week5/dataset_split.py` + test
- This report

**Modified**
- `FrameScheduler.kt`: start cap + timer, P2 hooks, `sched_ns`, slot events
- `SchedulingPolicy.kt`: P2, threshold parsing, temporary default
- `KeepLatestScheduler.kt`, `BoundedFifoScheduler.kt`: cap pass-through only
- `FrameLedger.kt`: P2 members, `sched_ns`
- `ChangeScorer.kt`: `normalize`, `PIXEL_BYTES`
- `OwnedYuvFrame.kt`: budget, `callbackNs`, `featureNs`
- `YuvToBitmap.kt`: scratch charged to the budget
- `LiveDetectionPipeline.kt`: P2 wiring, callback times, budget, row extras, cap timer, summary counters
- `CameraViewModel.kt`: P2 + threshold markers
- Tests: `SchedulerSimulation(Test)`, `SchedulingPolicyTest`, two instrumented tests
- Tools: analyzer (P2 + memory checks), `change_distribution.py` (normalized, CSV) + tests

## 7. Physical validation checklist (to run; nothing below has been done)
1. **Build.**
   - Run `./gradlew assembleDebug testDebugUnitTest` → expect 102 JVM tests pass. Fix any Kotlin 2.2 compile issue first.
   - Then `./gradlew assembleDebugAndroidTest`.
2. **Instrumented tests on the Pixel 10a.** Run:
   `./gradlew connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=...LiveDetectionPipelineMockTest`
   then `...DeterministicInputMockTest`. Expect P2 bounds ≤ 2, `fallback_replaced` logged, pool whole, peak bytes ≤ 32 MiB,
   identical P2 change scores across the two runs.
3. **Install.** `adb install -r app/build/outputs/apk/debug/app-debug.apk`.
4. **Select P2 and set the threshold.**
   - `adb shell run-as com.meta.wearable.dat.externalsampleapps.cameraaccess rm -f files/scheduler_policy_p1`
   - `... touch files/scheduler_policy_p2`
   - Optional: `... sh -c 'echo 0.05 > files/p2_threshold'`
   - Force-stop the app.
   - Logcat must show `policy_selected policy=P2 p2_threshold=0.05 threshold_source=...`.
5. **Start the stream.** Pair and connect the glasses, Start Session, Preview.
   - `session_start ... policy=P2 p2_threshold=... pool_images=5` must appear.
6. **Frames arrive.** `summary` lines show `arrival_fps` ≈ 20+ and `pixel_bytes` ≤ 33554432.
7. **Change scores.** Pull `files/frame_events/P2-*.jsonl` and check `change` values, with null only on the first frame.
8. **Bottle in and out of view** (~0.5 s and ~1.5 s).
   - Expect rows with `p2_slot":"protected"` near the appearance.
   - Expect processed rows with `"detected":true`.
9. **Head turns.**
   - Expect protected admissions without detections. This is the documented failure case.
   - Expect `fallback` dispatches to continue (alternation).
10. **Bounded queue.** Run `python3 tools/week3/analyze_frame_events.py P2-*.jsonl` → ALL PASS (depth ≤ 2, images ≤ 8, bytes ≤ 32 MiB).
11. **Detector + card.** `display_update` lines appear, and "Recent sighting: bottle" shows on the glasses. Record a short
    video for the deliverable.
12. **Stop / restart.**
    - Stop Preview, End Session: expect `pending_cleared reason=session_stopped`, at most one `stale_result`, and `pool_available=5`.
    - Restart: expect a new session id, and no rows from the old session after restart.
13. **Real clip (closes the Week 3 replay gap).**
    - `touch files/record_clip` and record ~30 s.
    - Pull `files/clips/live-*`.
    - Replay it under P0/P1/P2 with `ClipReplayRunner`.

## 8. Week 5-8 preparation (infrastructure only; no Week 5/6 experiment was run)
- **Week 5.** Recording reuses `record_clip` (callback offsets + pts per frame). Then:
  - Annotate `tools/week5` CSV columns (clip, session, pos/neg, 0.5/1.5, view, event start/end pts).
  - `tools/week5/dataset_split.py` validates the design and makes a seeded 8/16 split. It keeps sessions whole where it
    can and needs pos and neg in each split.
  - The development clips go through `log_change_score` + `change_distribution.py` → p70/p85/p95 candidates
    (normalized).
  - Choose one value using development event recall, false reports and overhead.
  - Write it to `files/p2_threshold` and record it here BEFORE any test clip is replayed.
- **Week 6.** The pieces already exist:
  - `DecodedReplayRunner`/`ClipReplayRunner` (fresh pipeline per run).
  - `RunManifest`, plus the ledger fields needed for on-time recall (`callback_ns`, `result_ns`, `detected`, `pts_us`)
    and for queue waiting, inference starts, owned memory and P2 overhead.
  - `coco_event_metrics.py` as the template for event-level metrics.

  Still to write in Week 6: the 144-run driver and the offline all-frames reference.
- **Weeks 7-8.** Not started.
