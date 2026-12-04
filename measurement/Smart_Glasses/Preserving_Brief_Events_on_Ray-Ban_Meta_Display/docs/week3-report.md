# Week 3 report - P1 bounded FIFO, policy selection, frame logging, capture/replay

Evidence labels: VERIFIED (observed on a device/tool this week), TEST VERIFIED (JVM/Python tests run),
CODE INSPECTED, INFERRED, UNKNOWN. Nothing below is a device measurement unless it says VERIFIED.

## FINAL STATUS - WEEK 3 FROZEN at commit `6666392`
- Controlled P0-vs-P1 experiment (pre-decoded COCO image sequence): **COMPLETE** (section 16).
- Live P1 on real Ray-Ban glasses: **VERIFIED**, one 81.8 s session (section 17).
- The overnight sections (1-12) were written with no device attached; their "pending" wording is superseded by
  sections 13-17. Evidence classes stay separate: real glasses (17), mock HEVC pipeline (13), HEVC replay (13),
  deterministic pre-decoded comparison (15, 16), JVM simulation (8).
- No Week 3 result, image, threshold or workload is to be changed. Week 4 work lives in `docs/week4-continuation.md`.

## 1. Scope
Done: P1 scheduler, selectable P0/P1, per-frame logging, clip capture/replay, decision-determinism test.
Not done by design: P2, change detection, thumbnails, threshold calibration, Week 4.

## 2. Fixed configuration (identical for both policies)
MEDIUM, 24 fps, HEVC (`compressVideo=true`); EfficientDet-Lite0, `bottle`, threshold 0.5, `IMAGE`,
CPU/XNNPACK; exactly one detector worker; same display behaviour. Hardware HEVC decoder is the
production default (Codex, Week 2; not re-verified by me). Recorded verbatim in `RunManifest.CONFIG`.

## 3. Policies
| | P0 keep-latest | P1 bounded FIFO |
|---|---|---|
| in-flight | 1 | 1 |
| pending slots | 1 | 3 |
| when full | replace the pending frame with the new one (`latest_replaced`) | drop the NEW frame (`queue_full`) |
| dispatch | the newest retained | the oldest retained |
| in-flight frame | never cancelled | never cancelled |
| decoded-frame pool | 4 | 6 |

Both share `PolicyScheduler` (session generations, stale-result rejection, exactly-once release).
CODE INSPECTED + TEST VERIFIED. Pool 6 x 504x896 YUV is inside the proposal's 8 images / 32 MiB cap
(INFERRED from frame size; not measured).

## 4. Selection
Marker file `files/scheduler_policy_p1` selects P1, absent means P0, fixed per app process.
Logged as `live event=policy_selected`. CODE INSPECTED; selection on a device UNVERIFIED.

## 5. Frame-level logging
One JSON row per final frame (`FrameLedger` -> `FrameEventWriter`, files `<policy>-session<N>-<ms>.jsonl`):
outcome (processed/stale/failed/dropped/unfinalized), drop reason, `replaced_by`, arrival/dispatch/
inference/result timestamps, queue depth at arrival, convert and inference ms, detection, confidence.
Bounded: 20,000-row queue, 20 files, 120,000 rows/session; drops are counted. Analyzer:
`tools/week3/analyze_frame_events.py`. TEST VERIFIED (JVM `FrameLedgerTest` 9, mutation-checked;
Python 3). Rows produced by the real pipeline on a device: UNVERIFIED.

## 6. Capture / replay
`replay/`: bounded clip format (4,000 frames / 64 MiB, then `truncated`), non-blocking `ClipRecorder`,
`ReplayDriver` (frame i at start + offset/speed, never waits for inference, measures lateness),
`ClipReplayRunner` (fresh pipeline per policy), `RunManifest` (run id, clip, policy, time, git commit,
frames, lateness, result files, configuration). Live recording is opt-in via marker `files/record_clip`.
Clips stay on the device, not in Git. TEST VERIFIED on the JVM (`ClipReplayTest` 7, `RunManifestTest` 1).
Instrumented `ClipReplayMockTest` compiled but was not run overnight (no device); it was run later on the Pixel and passed (section 13).

## 7. Determinism
TEST VERIFIED (JVM simulation, real scheduler classes, fake clock): the same timeline gives an identical
decision trace, dispatch order and queue waits on repeated runs, for both policies. UNKNOWN (device):
decoder output determinism for a replayed clip and detector numeric determinism. Not assumed.

## 8. P0 vs P1 on identical input - SIMULATION ONLY
**No real experiment was run**: there is no device-measured clip and no ground truth, so no recall,
precision, latency or detection claim is made. The table is a SIMULATION of the production schedulers on a
synthetic 24 fps clip (720 frames, seeded +-4 ms jitter, round-tripped through the clip format) with
CONSTANT ASSUMED service times, not measured inference times.

| service ms | policy | dispatched / 720 | dropped % | mean wait ms | max wait ms |
|---|---|---|---|---|---|
| 20 | P0 / P1 | 720 / 720 | 0 / 0 | 0.0 / 0.0 | 0.0 / 0.0 |
| 40 | P0 / P1 | 720 / 720 | 0 / 0 | 0.8 / 0.8 | 6.1 / 6.1 |
| 60 | P0 / P1 | 501 / 503 | 30.4 / 30.1 | 20.6 / 157.0 | 47.1 / 179.7 |
| 100 | P0 / P1 | 301 / 303 | 58.2 / 57.9 | 20.0 / 275.2 | 45.6 / 300.0 |
| 150 | P0 / P1 | 201 / 203 | 72.1 / 71.8 | 20.8 / 423.7 | 45.2 / 450.0 |
| 250 | P0 / P1 | 121 / 123 | 83.2 / 82.9 | 20.7 / 713.6 | 45.6 / 750.0 |
| 400 | P0 / P1 | 76 / 78 | 89.4 / 89.2 | 20.5 / 1145.3 | 44.3 / 1198.7 |

What it shows (a property of the policies, not of the hardware): throughput is set by the worker, so both
policies process nearly the same number of frames (P1 +2 from its buffer drain). Under overload P0
processes the freshest frame (wait <= about one service time) while P1 processes frames that waited up to
`3 x service` (bounded by 3 queued frames + the in-flight one). Whether P1's older frames help or hurt
detection is unknown without real data. Reproduce: `./gradlew testDebugUnitTest --tests '*SchedulerSimulationTest'`
(prints `SIMSWEEP` rows).

## 9. Live P1 on hardware
(Superseded: see section 17.) At the time of the overnight run `adb devices` was empty; the live validation was
done later with the user present and is recorded in section 17.

## 10. Test inventory
JVM: KeepLatest 11, BoundedFifo 12, SchedulingPolicy 4, FrameLedger 9, ClipReplay 7, RunManifest 1,
SchedulerSimulation 6 = 50, all pass. Python analyzer 3. Instrumented sources compile (assembleDebugAndroidTest):
pipeline P0/P1 bounds, ClipReplayMockTest - not run.

## 11. Known limitations (carried over, not hidden)
- Live colour space and pixel integrity of live frames: no independent reference.
- `DetectorFrameIntegrityMockTest` intermittent (17/19 passes earlier); documented, not fixed.
- No uninterrupted live detection -> notifier -> visible glasses card observed.
- Step 4 ground truth limited (COCO bottle images scored low; accepted, nothing tuned).
- Codex's Week 2 hardware results taken from its docs, not re-verified by me.
- Simulation uses assumed service times; real inference times vary (earlier mock runs ~250 ms, MOCK).
- The recorder bounds a clip at 4,000 frames (about 2.8 min at 24 fps); proposal's 30 s clips fit.

## 12. Plan for the real experiment (needs a phone)
1. Install, set `record_clip`, record clips with the glasses/mock, pull `files/clips/*`.
2. Replay each clip under P0 then P1 (fresh process per policy, same configuration), collect
   `frame_events` + run manifests, run `analyze_frame_events.py`.
3. Check replay lateness in the manifest is small, run each clip twice to measure decoder/detector
   determinism before comparing policies. Ground truth must come from labelled data, not the detector.
4. Run the instrumented P0/P1 tests, then one live P1 session.

## 13. Device verification (added after attaching the Pixel 10a, serial 63261JEA315196)
All data below is from a MOCK SDK stream / MOCK clip (241 frames, 504x896, 7.98 s, recorded at commit
`2df4830`). It says nothing about real glasses imagery or bottle detection (0 detections on this clip).

VERIFIED on device:
- `LiveDetectionPipelineMockTest` P0 and P1 variants: 6/6 tests OK (bounds, accounting, resource release).
- `ClipReplayMockTest`: record a mock clip, replay under P0 and P1: OK. Frame-event rows == scheduler
  `offered` for every run; run manifests written. Analyzer invariant checks ALL PASS for P0 and P1
  (one worker, order, depth <= 1 for P0 and <= 3 for P1, no `latest_replaced` under P1, no `queue_full` under P0).
- Replay timing: max lateness 7.6 ms (P0) and 3.5 ms (P1) in the first pair, 0 frames over 10 ms: the
  replay source was not paused by inference.
- Behaviour under the real detector (about 3.1 processed frames/s, median inference ~236-246 ms, convert
  ~75 ms): P0 arrival-to-dispatch median 22 ms, max 248 ms; P1 median 921 ms, max 1043 ms. This matches
  the simulation's direction (section 8).

Determinism finding (VERIFIED, negative): replaying the same clip into a fresh pipeline is NOT
input-deterministic at the scheduler. Frames entering the scheduler: P0 228 and 234, P1 233 and 234
(clip has 241). Between the two P0 runs 223 entered pts were common, 5 and 11 unique, and the processed
frames share only 3 pts (P1 pair: 2). Cause (INFERRED): the real HEVC decoder + `ImageReader`
(`acquireLatestImage`, integrity gating) drops different frames each run under load. Consequence: a
P0-vs-P1 comparison at frame level (which frame was processed, whether a detection was kept) is not
valid on this path, because run-to-run noise is as large as the policy difference. Count/latency
distributions can be compared with repeated runs only.
Not done: a real P0-vs-P1 detection experiment (needs labelled data and a deterministic scheduler input).
Live P1 on glasses was not part of that experiment (see section 17 for the separate live validation).

Options to fix input determinism (not started, needs a decision): replay pre-decoded YUV frames from a
labelled video directly into the scheduler so both policies see byte-identical frames.

## 14. Two replay paths (evidence classes must not be mixed)
**A. End-to-end HEVC replay** (section 6, 13): recorded compressed frames -> MediaCodec -> ImageReader ->
`OwnedYuvFrame` -> scheduler -> worker. Tests the real system path. NOT input-deterministic (section 13), so
not valid for frame-level policy comparison.

**B. Deterministic pre-decoded replay** (this section): labelled still images are decoded ONCE before timing
(JPEG -> ARGB -> I420 BT.709 limited, `RgbToI420`), then the same pixel arrays are offered at exact logical
arrival times to `LiveDetectionPipeline.offerPreDecoded()`. Used only for controlled scheduler comparison.
It bypasses MediaCodec and ImageReader and nothing else: the pooled `OwnedYuvFrame`, P0/P1 scheduler, the one
detector worker, `YuvToBitmapConverter` (so conversion cost stays in the worker), detector, ledger and
analyzer are the production code. The live path is unchanged (`onCompressedFrame` and the decoder were not
edited; additions are `OwnedYuvFrame.copyFromPlanar`, `LiveDetectionPipeline.offerPreDecoded`).

Injection point: `PolicyScheduler.offer(OwnedYuvFrame)` is the smallest point, because it is exactly where
`DetectorFrameDecoder` hands frames over today. Inputs are preloaded, the pool is sized so it cannot run dry
(a miss is counted and must be 0), and no frame is dropped by the harness: every workload frame reaches the
scheduler.

Timing: frame i is due at `i * 1e9/24` ns on the monotonic clock (`ReplayDriver.runTimed`); lateness is
measured per frame and written to `inputs.jsonl` next to `truth.jsonl` (ground truth per frame) and the run
manifest. What is deterministic: frame order and indices, pixels (CRC), logical arrival grid. What is not:
actual wall-clock delivery (measured lateness), inference time, hence which frames each policy processes.
Workload is a CONTROLLED LABELLED IMAGE-SEQUENCE WORKLOAD (still images held for the event duration),
not natural video. Event durations follow the proposal: about 0.5 s (12 frames) and 1.5 s (36 frames).
Status: TEST VERIFIED on the JVM (`DecodedWorkloadTest` 5); on-device determinism test next.

## 15. Determinism of the pre-decoded path (VERIFIED on device, SYNTHETIC images)
`DeterministicInputMockTest` (Pixel 10a): one 192-frame workload (8 s at 24 fps, seeded synthetic images,
real detector, labels meaningless here) run as P0, P0, P1, P1 with fresh pipelines. Required and observed:
- Scheduler-entering sequence identical in all four runs: frame indices 0..191, pts, scheduled offsets and
  pixel CRCs (compared as text after removing lateness). 192/192 frames offered each time, pool misses 0,
  one ledger row per frame, max in-flight 1.
- Delivery lateness vs the exact grid: max 1.6-3.8 ms, mean about 0.35 ms, p95 under 1 ms, 0 frames over 10 ms.
- NOT identical, by design: which frames get processed. P0 pair shared 2 of 28/29 processed pts, P1 pair 8 of
  31/31. Dispatch depends on inference time and its phase against arrivals. This is not a harness defect; it
  means a policy comparison must use repeated runs (the proposal uses 3 per policy) and event-level metrics,
  not frame-by-frame agreement. Contrast with section 13, where the INPUT itself differed.
Evidence class: DETERMINISTIC PRE-DECODED, synthetic. Not real glasses, not HEVC.

## 16. Controlled P0-vs-P1 experiment on the COCO image-sequence workload
**Evidence class: DETERMINISTIC PRE-DECODED (COCO val2017 stills). Not real glasses, not HEVC, not natural video.**
Nothing here may be combined with the sections on glasses, mock HEVC, or HEVC replay.

Setup (fixed before any result was seen; nothing was tuned afterwards): selection rule v1 and the 17 images
in `docs/week3-dataset-provenance.md`; workload `CocoWorkloadPlan` (1116 frames, 46.5 s at 24 fps, 11 ground-truth
events: 6 of 0.5 s, 5 of 1.5 s, 3 s control backgrounds); EfficientDet-Lite0, `bottle`, threshold 0.5, IMAGE,
CPU/XNNPACK, one worker; Pixel 10a; commit `1fd91e2`. P0 x3 and P1 x3, interleaved P0,P1,P0,P1,P0,P1, each in a
fresh `am instrument` process, 15 s apart, after an identical 3-image warm-up. No run was discarded.
Ground truth = COCO label of the source image. Raw per-frame files are not committed;
aggregates are in `docs/week3-coco-v1-results.json`. Analysis: `tools/week3/coco_event_metrics.py` (definitions fixed
and unit-tested before the runs).

Input check: truth and scheduler input (frame ids, pts, scheduled offsets, image ids, pixel CRC; measured lateness
excluded) were identical in all six runs: PASS, 1116 frames, 17 distinct pixel CRCs. Measured replay lateness per run:
max 18.6-36.4 ms, 6-9 of 1116 frames (about 0.5-0.8%) later than 10 ms. Small but not zero.

### Scheduler / event preservation (frame reached inference)
| | P0 | P1 |
|---|---|---|
| events preserved, pooled 3 runs | 33/33 (100%) | 33/33 (100%) |
| 0.5 s events | 18/18 | 18/18 |
| 1.5 s events | 15/15 | 15/15 |
| frames of an event reaching inference | 0.5 s: mean 1.72 (1-3); 1.5 s: mean 5.13 (4-6) | 0.5 s: mean 1.72 (1-2); 1.5 s: mean 5.00 (4-6) |
Both policies preserved every event in every run. There is no preservation difference to report: a 0.5 s event spans
12 frames and one inference (about 295 ms incl. conversion) fits inside it, so this workload could not separate the
policies on preservation (a ceiling effect). Events shorter than one inference time, or back-to-back events, were not tested.

### Detector outcome (processed frame with bottle score >= 0.5) - separate from preservation
| | P0 | P1 |
|---|---|---|
| events detected, pooled | 15/33 (45.5%) | 15/33 (45.5%) |
| per run | 5/11, 5/11, 5/11 | 5/11, 5/11, 5/11 |
| 0.5 s / 1.5 s events | 9/18 (50%) / 6/15 (40%) | 9/18 (50%) / 6/15 (40%) |
| detected within 1 s of first event frame (proposal deadline) | 15/33 | 0/33 |
Detection was identical in all six runs and equals the offline reference (the same detector on each image alone, no
scheduling): the model recognises 5 of the 11 COCO bottle images (ids 157418, 293858, 236914, 156643, 102707) and misses
6 (453302, 460841, 536073, 173091, 284991, 346638), so 18 of 33 event instances were preserved but never detected.
That is a DETECTOR LIMITATION, not a scheduling effect; the images were not changed. Image 293858 scores exactly 0.50 in
the offline reference (on the threshold). The detector is configured with threshold 0.5, so sub-threshold scores are
not visible. No false positives were observed: the 123-127 processed control-background frames per run (864 background frames, 12 segments) produced 0
detections in all six runs. Controls are not a random negative sample (see provenance), so this says little about false-positive rate in general.
Response time (first event frame arrival to first correct result), detected events: P0 median 451 ms (320-601 ms);
P1 median 1280 ms (1070-1478 ms).

### Policy behaviour (per run; 3 runs each)
| metric | P0 (runs 1,2,3) | P1 (runs 1,2,3) |
|---|---|---|
| input frames | 1116 each | 1116 each |
| admitted on arrival | 1116 each | 161, 161, 162 |
| processed (= dispatched) | 163, 159, 160 | 161, 161, 162 |
| `latest_replaced` | 953, 957, 956 | 0 |
| `queue_full` | 0 | 955, 955, 954 |
| detector completion rate (processed/dispatched) | 1.000 | 1.000 |
| arrival->dispatch median / p95 (ms) | 23.8/38.3, 19.8/40.1, 20.0/39.1 | 865.0/906.0, 870.4/908.5, 865.0/905.2 |
| arrival->result median / p95 (ms) | 316.6/341.9, 316.6/342.4, 316.4/344.0 | 1161.8/1210.3, 1166.1/1211.4, 1158.3/1206.3 |
| inference median / p95 (ms) | 243.8/253.1, 246.2/254.9, 244.2/255.8 | 244.6/256.7, 244.6/254.9, 242.8/252.2 |
| conversion median (ms) | 49.5, 50.6, 49.9 | 50.8, 50.8, 50.6 |
| P1 FIFO depth at arrival | - | 0:1, 1:1, 2:1, 3:1113 frames; max 3 (mean 2.99) |
P0 depth at arrival: 0 for 1 frame, 1 for 1115. Pooled: P0 a2d 21.0/39.6 ms, a2r 316.6/342.4 ms; P1 a2d 866.2/906.9 ms,
a2r 1162.2/1210.3 ms (median/p95). Bounds held: max in-flight 1, P0 pending <= 1, P1 pending <= 3, no failures, no stale results.

### Interpretation (what the data supports)
- Throughput is worker-bound: both policies processed about 160 frames (about 3.5/s) of 1116 (about 14%); discard rate about 85.5%.
- Latency is where they differ: P1 kept the queue full for the whole run (depth 3 at 99.7% of arrivals), so every processed frame
  waited about 4 inference times (median 866 ms in the queue, 1162 ms to result), versus about 21 ms and 317 ms for P0.
- The hypothesis that P1's older frames improve preservation of brief events is NOT supported here (identical preservation).
  The hypothesis that P1 costs latency IS supported, by a large margin, and it misses the proposal's 1 s deadline for every
  detectable event while P0 meets it for every detectable event.
- Post hoc observation (not a pre-defined metric): for 0.5 s events P0 results arrive 323-590 ms after onset and P1 results
  1070-1445 ms, so P1 results always arrive after the event is over, and P0 results often do too.
- Limits: 11 events, one device, one workload, still images (an event is one repeated image), one gap length, 3 runs per policy
  (outcomes were identical across runs, so run-to-run variation here is mostly latency jitter), no thermal control, stale
  frames are not penalised in any metric. Do not extrapolate to live glasses or to other detectors.

## 17. Live P1 validation on real Ray-Ban glasses (REAL-GLASSES EVIDENCE)
**Evidence class: real glasses, real HEVC stream, hardware decoder, live P1. This is a functional validation of P1, NOT a
controlled comparison.** It must not be compared numerically with section 16 (different input, different timing, and the
detector saw different image sizes) or with any other live session.

Setup: commit `0946f0a` debug build, installed with `adb install -r`; policy P1 via marker `files/scheduler_policy_p1`
(log `live event=policy_selected policy=P1`); no `record_clip`, no `detector_decoder_sw` (hardware decoder
`c2.exynos.hevc.decoder`); camera MEDIUM, 24 fps requested, HEVC, `compressVideo=true`; EfficientDet-Lite0, `bottle`,
0.5, IMAGE, CPU/XNNPACK; one worker; P1 capacity 3. The user wore the glasses and ran Start Session, Start Preview,
about 80 s, Stop Preview, End Session. Capture: filtered logcat + full logcat + app resources sampled every 3 s;
per-frame ledger pulled from the app (`frame_events`, 1714 rows). Reproduce the numbers with
`tools/week3/live_ledger_stats.py` and `tools/week3/analyze_frame_events.py`. Raw logs are not committed.

Session history: pipeline session 1 started 08:32:40 and was ended by the device after 1.1 s
(`STOP_ERROR_SESSION_UNAVAILABLE`, "Session ended by device"; 0 frames; the user then restarted). Pipeline session 3
(08:32:50 to 08:34:15, first frame at 08:32:53) is the validation run. No log line exists for a session 2.

| Item | Result | Evidence |
|---|---|---|
| Real frames entered P1 | 1714 offered to the scheduler | VERIFIED (ledger, summary) |
| Camera arrival rate | 1714 frames in 81.8 s = 20.96 fps average; per second median 20, min 12, max 76; inter-arrival median 33.7 ms, p95 121 ms, max 419 ms; app "Measured camera FPS" median 20.6 | VERIFIED. Bursty and below the 24 fps requested; the SDK pts timeline spans 81.9 s, so no loss is visible between SDK and callback. |
| Frame size | SDK callback reported 504x896 for the whole run. The decoded image was 504x896 for the first 95 inferences, then 360x640: the codec output format changed at SDK pts 68.47 s (about 8 s in) | VERIFIED. The glasses switched the stream resolution mid-session (cause INFERRED: encoder adaptation); the SDK width/height stayed nominal, so no `resolution_change` was logged. |
| Max P1 FIFO depth | 3 (depth at arrival: 0:35, 1:101, 2:282, 3:1296); scheduler `max_pending=3`; never above capacity | VERIFIED |
| `queue_full` | 550 (32.1% of arrivals), new arrivals dropped; 0 `latest_replaced` | VERIFIED. Occurred where arrival exceeded dispatch rate: about 14.5 fps dispatched vs 20-34 fps arriving; in windows with about 15 fps arrival only 3 per 5 s. |
| Max in-flight | 1 | VERIFIED (`max_inflight=1`, no overlapping inference intervals) |
| Completions | 1161 inferences completed (1160 current + 1 stale), dispatched 1162, failed 0 | VERIFIED |
| Inference | median 59.45 ms, min 39.71, max 92.76, p95 67.86; conversion median 8.9 ms | VERIFIED. Detector input was mostly 360x640 (1067 of 1162), so not comparable to section 16 (245 ms on 640x480-class stills, instrumentation runs). |
| Arrival->dispatch | median 156 ms, p95 212, max 258 | VERIFIED (ledger) |
| Arrival->result | median 225 ms, p95 287, max 340 | VERIFIED (ledger) |
| Ledger invariants | ALL PASS (one row per frame, depth <= 3, ordered timestamps, no overlapping inference, FIFO dispatch order, no `latest_replaced`, no unfinalized frames) | VERIFIED |
| Decoder / integrity | codec inputs 1735 = outputs 1735, lost inputs 0, suspect dropped 0, reorder false, acquire errors 0, pool-exhausted drops 0 | VERIFIED |
| Images acquired / closed | 1714 / 1714 | VERIFIED |
| Detections | 0 (no bottle detected; not required, nothing tuned) | VERIFIED |
| Crash / ANR | none: 0 matches for FATAL/ANR/am_anr/am_proc_died/lowmemorykiller; same PID throughout | VERIFIED |
| Stop / end cleanup | at stop: 2 pending frames cleared (`session_stopped`), the one in-flight frame completed afterwards and was rejected as stale (`stale_result`), detector decoder stopped, streaming service and wake lock released | VERIFIED. Pool count after the stale frame completed is not logged (`pool_available=5` at the stop summary while that frame was in flight); return to 6 is INFERRED from exactly-once release (JVM tests). |

Observations that are not P1 faults (kept for honesty):
- A caught `IllegalStateException: codec is released already` from the sample's PREVIEW `HevcDecoder` about 0.8 s after stop
  (not the detector path); the app did not crash.
- Before the session: GATT connect timeouts and `Session ended by device` (session 1).
- Resources: PSS about 145 MB before, 275-281 MB during, 274 MB 20 s after stop; threads 55 before, 84 at the last sample after
  stop (SDK/Bluetooth threads suspected, not attributed). No leak is claimed or excluded: one 80 s session only.
- Color space and pixel integrity of live frames remain unverified (carried over).

Conclusion: P1 operated correctly in the real pipeline. FIFO bounded at 3, `queue_full` under overload, one bounded worker,
inference continued, no crash or ANR, clean stop. LIVE P1 HARDWARE VALIDATION: VERIFIED (one 81.8 s session).
