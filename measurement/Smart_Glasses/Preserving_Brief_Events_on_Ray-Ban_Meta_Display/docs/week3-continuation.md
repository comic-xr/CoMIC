# Week 3 continuation (handoff between Claude sessions)

Read this first. Evidence tags: **VERIFIED** = observed on hardware or device, **TEST VERIFIED** =
deterministic automated test, **CODE INSPECTED**, **INFERRED**, **UNKNOWN**.

## WEEK 3 OBJECTIVE

From the project proposal (`~/Downloads/rayban_meta_display_scheduler_proposal.md`, week 3 row:
"Add P1 and frame-level logs; capture/replay a few clips; verify ownership and queue behavior"):

1. **P1 bounded FIFO scheduler**: three pending slots; append while there is space; when full,
   discard the newly arriving frame and log `queue_full`; dispatch the oldest retained frame; one
   in-flight frame is never cancelled; drop-new rule fixed. (Proposal section "P1: Short FIFO queue".)
2. Selectable P0/P1 in the existing pipeline, identical detector and workload.
3. Frame-level experiment logging (frame/session id, arrival, action + reason, dispatch, result,
   detections, queue occupancy).
4. Capture/replay so the SAME recorded input can be run under P0 and P1.
5. Initial, controlled P0 vs P1 comparison only if valid input exists. No P2 and no Week 4 work.

## STARTING COMMIT

`0363b8ea808d6029fab2e5c038debf7ce57ae135` (`main`, equal to `origin/main`, clean).

## WEEK 2 BASELINE (do not rebuild)

Real glasses stream: HEVC, MEDIUM, 24 requested FPS, `compressVideo=true`, live arrival ~24 FPS,
frames 504x896. Pipeline: SDK frame -> preview `HevcDecoder` (unchanged) and `DetectorHevcDecoder`
(hardware codec by default) -> `ImageReader` -> owned pooled YUV (pool 4) -> `KeepLatestScheduler`
(P0) -> one `DetectorWorker` (`YuvToBitmapConverter` -> `BottleDetector`) -> `SightingDisplayNotifier`.
Details and measurements: `week2-live-pipeline.md`, `week2-report.md`, `week2-continuation.md`.

## FIXED CONFIGURATION (identical for P0 and P1)

Camera MEDIUM / 24 fps / HEVC / compressVideo=true. Detector EfficientDet-Lite0, target `bottle`,
threshold 0.5, `RunningMode.IMAGE`, CPU/XNNPACK. Exactly one detector worker. Same display behavior.
Proposal memory cap: at most 8 app-owned images / 32 MiB of pixels (a 504x896 YUV copy is ~0.68 MB).

## KNOWN LIMITATIONS (carried over, do not hide)

- Step 4: no ground-truth still image reached bottle >= 0.5. Live runs did cross 0.5, but those were
  not accuracy experiments.
- A single uninterrupted real detection -> notifier -> visible glasses card was not observed.
- The mock frame-integrity test is intermittent; live frames were never pixel-compared.
- No device was attached when Week 3 started (instrumented/hardware tests cannot run); pure scheduler
  logic must be tested on the JVM.

## CHECKPOINT PLAN

0 handoff + baseline; 1 P1 scheduler + tests; 2 policy selection + pipeline integration; 3 frame-level
logging; 4 capture/replay; 5 replay determinism; 6 initial P0 vs P1 experiment; 7 optional live P1;
8 Week 3 report.

## COMPLETED CHECKPOINTS

> STATUS UPDATE (final): the PENDING labels in the checkpoint headings below describe the state at the end of the overnight run (no device). Device verification was done later: CP2/CP3/CP4 in report sections 13 and 15, CP5 device determinism in section 15 (input identical on the pre-decoded path; HEVC replay is not input-deterministic), CP6 real experiment in section 16, CP7 live P1 in section 17. Headings are kept as written for history.

### Checkpoint 0 - handoff reconciliation + Week 3 baseline: COMPLETE (commit `680807f`)
- Reconciled the stale Week 2 handover sections; created this file; read the proposal
  (`~/Downloads/rayban_meta_display_scheduler_proposal.md`).
- Build verified. No device was attached, so no on-device regression was run (docs only).

### Checkpoint 1 - P1 bounded FIFO scheduler: COMPLETE (TEST VERIFIED on the JVM; commit below)
- Objective: P1 per the proposal (3 pending slots, drop NEW arrival when full, log `queue_full`,
  dispatch OLDEST, in-flight never cancelled), without touching the live pipeline's behavior.
- Implementation: `scheduling/FrameScheduler.kt` (shared `FrameScheduler` interface, `SchedulerJob`,
  `SchedulerDecision`, `SchedulerStats`, and `PolicyScheduler` base holding sessions, the single
  in-flight job, counters, dispatch/complete/stop and logging); `KeepLatestScheduler` (P0) is now a
  thin subclass with the same one-slot rule; `BoundedFifoScheduler` (P1, capacity 3) is the FIFO rule.
  The pipeline only had its type names updated (`SchedulerJob`, `SchedulerStats`).
- Tests (JVM, `./gradlew testDebugUnitTest`, no device): `KeepLatestSchedulerTest` 11/11 (moved from
  androidTest; passed on the JVM against the UNCHANGED P0 first, then again after the refactor) and
  `BoundedFifoSchedulerTest` 12/12 (idle dispatch, arrival order, FIFO dispatch order, capacity bound,
  drop-new + `queue_full` log, in-flight never replaced, stop releases all, restart/stale, dispatch
  failure, capacity 1/2/5, 300 random sequences, 4-producer stress, exactly-once release).
- Mutation checks (broke one rule, saw failures, restored): P1 drop-oldest (1 failure), LIFO (5),
  capacity+1 (5), stop leaves frames (2), dropped frame not released (3); P0 keep-old (3).
- Added `testImplementation("junit:junit:4.13.2")` (already in the Gradle cache) so scheduler logic is
  testable without a phone.
- Limitations: logic only; P1 is not yet selectable in the live pipeline (checkpoint 2).

### Checkpoint 2 - policy selection + live pipeline integration: IMPLEMENTATION COMPLETE, DEVICE VERIFICATION PENDING
- Objective: run the existing pipeline under P0 or P1 with an identical detector workload.
- Implementation: `scheduling/SchedulingPolicy.kt` (enum P0/P1 with pending capacity, pool size and a
  factory); `LiveDetectionPipeline` takes `policy` (fixed per instance) and builds its scheduler through
  the factory (decoder, conversion, worker, results and notifier are shared and unchanged); pool size
  is `pendingCapacity + 3` (P0 4, P1 6; proposal cap 8 images); `policy=` appears in the
  `session_start`, `sdk_frame`, `inference`, `stale_result` and `summary` lines and `total_queue_full`
  was added to the summary; `queue_full` log lines are sampled like `latest_replaced` (first 20, then
  every 20th, with a running `n=`).
- Selection mechanism (documented, reproducible): create the app-private marker
  `files/scheduler_policy_p1` to run P1; absent = P0. It is read when `CameraViewModel` is created, so
  force-stop and relaunch the app after changing it. The ViewModel logs `live event=policy_selected
  policy=P0|P1`.
  `adb shell run-as com.meta.wearable.dat.externalsampleapps.cameraaccess touch files/scheduler_policy_p1`
  (remove with `rm`). Default (no marker) is P0, so Week 2 behavior is unchanged.
- Tests: JVM `SchedulingPolicyTest` 4/4 (parsing, factory bounds 1 vs 3, overload counters
  `latest_replaced` vs `queue_full`, pool size within the 8-image cap); P0 11/11 and P1 12/12 still
  pass. `LiveDetectionPipelineMockTest` now has a P0 and a new P1 test (same body, policy-aware
  assertions); they COMPILE but were NOT RUN: no device was attached.
- Limitations: pipeline-level P0/P1 behavior on a stream is unverified until a device is available.

### Checkpoint 3 - frame-level experiment logging: IMPLEMENTATION COMPLETE, TEST VERIFIED (JVM + Python); DEVICE VERIFICATION PENDING
- Objective: reconstruct scheduler behavior frame by frame from files, comparable across P0/P1.
- Existing Week 2 logs were inspected first: they sample drops (first 20 then every 20th) and print
  aggregate summaries, so per-frame accounting for a policy comparison was missing.
- Implementation (all in `scheduling/`): `SchedulerEvent`/`SchedulerObserver` (structured events from
  `PolicyScheduler`: arrival+dispatch, arrival+pending, drop replaced, drop queue_full, rejected,
  dispatch from queue, cleared on stop); `FrameLedger` (assembles ONE JSON row per frame when it is
  final: processed / stale / failed / dropped(latest_replaced | queue_full | session_stopped |
  not_running) / unfinalized); `FrameEventWriter` (own thread, bounded queue 20,000 rows; one
  `<policy>-session<N>-<millis>.jsonl` per session in `files/frame_events/`; keeps at most 20 files,
  at most 120,000 rows per session; rows that cannot be queued/written are counted, never block).
  `LiveDetectionPipeline(frameEventDir = ...)` enables it (the ViewModel passes
  `filesDir/frame_events`); `runJob` reports results/failures to the ledger. No pixels are logged.
- Row fields: v, policy, session, frame_seq, pts_us, outcome, admission, drop_reason, replaced_by,
  arrival_ns, depth_at_arrival, in_flight_at_arrival, depth_after, drop_ns, dispatch_ns,
  inference_start_ns, inference_end_ns, result_ns, convert_ms, inference_ms, detected, confidence
  (monotonic ns from one clock; latencies are differences). Notifier decisions are not per-frame rows:
  they remain in the `live event=display_update` logs and notifier counters.
- Analyzer: `tools/week3/analyze_frame_events.py FILE.jsonl ...` prints, per policy, outcome and drop
  counts, arrival->dispatch / ->inference start / ->result latency, inference/convert ms, depth,
  detections, rates and invariant checks. Test: `cd tools/week3 && python3 -m unittest`.
- Tests: JVM `FrameLedgerTest` 9/9 (P0 replacement rows with `replaced_by`, P1 `queue_full` rows with
  FIFO dispatch order, ordered timestamps, stop/stale/rejected/failed accounting, 120 random runs with
  exactly one row per frame and a bounded live set, writer file/ordering/caps/retention); mutation
  checked (3 mutants caught). Python analyzer 3/3. All earlier JVM suites still pass (P0 11, P1 12,
  policy 4).
- Not verified: the pipeline emitting these rows on a device (no device attached); the instrumented
  tests do not yet read the event files.

### Checkpoint 4 - capture / replay infrastructure: IMPLEMENTATION COMPLETE, TEST VERIFIED (JVM); DEVICE VERIFICATION PENDING

- Package `replay/`: `ClipFormat.kt` (`ClipWriter`/`ClipReader`/`ClipManifest`; clip = directory with
  `frames.rbf` + `manifest.json`; per frame: callback offset ns relative to the first frame, SDK pts us,
  codec-config flag, width, height, raw HEVC bytes; caps 4,000 frames / 64 MiB, then `truncated=true`),
  `ClipRecorder.kt` (bounded queue + writer thread; `offer()` never blocks, drops are counted),
  `ReplayDriver.kt` (delivers frame i at start + offset_i/speed, never waits for downstream work,
  measures lateness), `ClipReplayRunner.kt` (replays a clip into a fresh `LiveDetectionPipeline`, drains,
  flushes frame events, writes the run manifest), `RunManifest.kt` (run id, clip id, policy, start time,
  git commit, frames delivered, replay span/lateness, speed, result files, fixed configuration string).
- Live capture: marker `files/record_clip` makes `CameraViewModel` record every stream session to
  `files/clips/live-<millis>/` (logs `clip_recording_started/finished`). Off by default. Clips are device
  files, not in Git. `BuildConfig.GIT_COMMIT` (short hash at build time) added for manifests.
- Tests: JVM `ClipReplayTest` 7/7 (byte/pts/flag round trip, caps, truncated file, bad magic, recorder
  never blocks and accounts drops, replay timing on a fake clock incl. lateness with a slow sink, speed,
  cancel) and `RunManifestTest` 1/1. All earlier JVM suites still pass. Instrumented
  `ClipReplayMockTest` (record a MOCK clip, replay under P0 and P1) compiles; NOT run (no device).
- Not verified: recording live SDK frames, replaying through the real decoder/detector, replay lateness
  under real load (all PENDING until a device is attached).

### Checkpoint 5 - replay determinism: INPUT/DECISION DETERMINISM TEST VERIFIED (JVM SIMULATION); DEVICE DETERMINISM PENDING

- Test-side `SchedulerSimulation` runs the REAL `KeepLatestScheduler`/`BoundedFifoScheduler` on a fake
  clock with one simulated worker over a timeline read back from a `ClipWriter` clip. Service times are
  INPUT ASSUMPTIONS, not measurements. Tie rule: completion before arrival at the same instant.
- `SchedulerSimulationTest` 5/5: identical trace/dispatch order/waits across repeated runs for both
  policies (24 fps, seeded jitter, 720 frames); clip round trip preserves arrivals; under 4 fps capacity
  P0 replaces (0 queue_full), P1 drops new (0 replaced), max in-flight 1, all dispatched completed, every
  frame dispatched xor dropped, P0 wait <= 1 service, P1 wait <= 3 services, policies pick different
  frames; under light load both drop nothing and dispatch identically; tie rule. Mutation check: flipping
  the tie rule is caught after strengthening the tie test (first version did not discriminate).
- NOT verified (device only): decoder output determinism for a replayed clip, detector numeric
  determinism (same bitmap -> same boxes/scores), real replay lateness, real per-frame inference times.

### Checkpoint 6 - controlled P0-vs-P1 comparison: SIMULATION ONLY; REAL EXPERIMENT PENDING DEVICE

- No device-measured same-input data exists, so no real result is claimed. A labelled service-time sweep
  (SIMULATION, assumed constant service) is in `docs/week3-report.md` section 8 and printed by
  `SchedulerSimulationTest.sweep_serviceTime_printsTable_andRespectsBounds` (6 tests in that class).

### Checkpoint 7 - live P1 on hardware: VERIFIED (later, with the user; see report section 17)

- Overnight no device was attached; the live run was done afterwards at commit 0946f0a.

### Checkpoint 8 - report: `docs/week3-report.md` written; this file finalized.

## CURRENT CHECKPOINT

Week 3 complete as far as possible without a device. Next: device verification (see NEXT ACTION).

## LAST COMPLETED CHECKPOINT

8 - report written (CP6 simulation only, CP7 pending device).

## DO NOT REDO

Week 2 pipeline, decoder choice, detector configuration, Step 4 validation, hardware experiments.
Do not implement P2 / change detection / thumbnails / thresholds (Week 4).

## DEVICE RESULTS (Pixel attached after the overnight run)

Pipeline P0/P1 mock tests 6/6 and ClipReplayMockTest pass on device; frame events analyzed, invariants pass.
Replay is NOT input-deterministic at the scheduler (decoder drops differ per run); see report section 13.
No real P0-vs-P1 experiment yet. No live-glasses P1 test yet.

## DETERMINISTIC PRE-DECODED PATH (follow-up to the device results)

Design: report section 14. Code: `replay/DecodedWorkload.kt`, `replay/DecodedReplayRunner.kt`,
`LiveDetectionPipeline.offerPreDecoded`, `OwnedYuvFrame.copyFromPlanar`, `ReplayDriver.runTimed`.
Status: IMPLEMENTATION COMPLETE, JVM TESTED (DecodedWorkloadTest 5; 55 JVM tests total). On-device
determinism test `DeterministicInputMockTest` (P0,P0,P1,P1, synthetic): PASS, input identical (report section 15). Then DATASET DOWNLOAD REQUEST (COCO val2017
annotations + selected JPEGs only; WAIT for approval), then workload, experiment, metrics.

## DATASET AND EXPERIMENT STATE

Stage 1 and Stage 2 approved and done. 17 COCO JPEGs (2,642,899 bytes, all sizes/decodes verified) and
instances_val2017.json live OUTSIDE Git in the session scratchpad; hashes in `docs/week3-dataset-provenance.md`.
Selection rule v1 frozen (detector-blind). Workload frozen (`CocoWorkloadPlan`, 1116 frames, 11 events).
EXPERIMENT DONE: P0 x3 and P1 x3 interleaved, fresh process each, commit 1fd91e2, no run discarded. Results: report
section 16, aggregates `docs/week3-coco-v1-results.json`. Headline: input identical in all 6 runs; preservation 33/33
for both policies (ceiling effect); detection 15/33 for both (model recognises 5/11 images; detector limitation);
P0 median arrival->result 317 ms vs P1 1162 ms; 1 s deadline met by P0 for 15/15 detectable events, P1 0/15.
To redo: push the 17 JPEGs + roles.csv to `files/coco_subset` with run-as, then
`am instrument -w -e policy P0|P1 -e run N -e class ...CocoWorkloadExperimentTest`, pull `cache/coco-exp`, run
`python3 -I tools/week3/coco_event_metrics.py <run dirs>`.

## LIVE P1 VALIDATION (real glasses)

DONE at commit 0946f0a, one session of 81.8 s (report section 17): 1714 real frames, 504x896 then 360x640 decoded,
average 20.96 fps (bursty), max depth 3, queue_full 550, max in-flight 1, 1161 inferences (median 59.45 ms), invariants
PASS, no crash/ANR, clean stop. Session 1 of that attempt was ended by the device (STOP_ERROR_SESSION_UNAVAILABLE) and
the user retried. Not comparable with the COCO experiment.

## NEXT ACTION

Week 3 is complete. Open items (none block Week 4): real-glasses clips for a live-based replay study, workloads with events
shorter than one inference or back-to-back (needs user sign-off), live colour space / pixel integrity, one uninterrupted
live detection -> glasses card. Do not tune the frozen COCO workload, images or threshold. Next planned step: Week 4 P2 (not started).

## GIT STATE

branch main; see the latest commit in `git log`.
