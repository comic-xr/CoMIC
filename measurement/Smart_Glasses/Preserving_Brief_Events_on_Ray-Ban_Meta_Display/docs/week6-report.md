# Week 6 report - held-out comparison of P0, P1 and P2

Evidence labels as before: VERIFIED (observed on the device / in the run logs), TEST VERIFIED (JVM/Python tests),
CODE INSPECTED, INFERRED. Execution log and phase status: `docs/week6-checklist.md`; how to rerun every step:
`docs/week6-reproduce.md`.

Status (2026-11-03): the held-out comparison is **complete**: 144 of 144 replay runs (48 P0, 48 P1, 48 P2) on the 16
test clips finished on the Pixel 10a with the frozen P70 threshold, after a 24-run development dry run. All runs pass
the independent raw-log verification. **Main result:** within the 1 s deadline, P2 reported 7 of 33 event-runs, P0 6 of 33 and
P1 1 of 33. P1 is clearly worse; the P2-P0 difference is one event-run and is not consistent across repeats or clips,
so this data does not show that P2 beats P0. With these 1.7-5.9 s bottle appearances every policy put at least one
event frame through the detector in every run; the misses of P0 and P2 are recognition misses on the frames they did
process, the misses of P1 are caused by its queueing delay.

## 1. Week 6 goal
Compare the three frame-scheduling policies on the 16 held-out Week 5 clips, replayed on the Pixel 10a at their
recorded arrival timing, with everything except the admission rule held fixed:
P0 keep-latest (1 pending slot), P1 FIFO (3 pending slots, drop the new arrival when full) and P2 change-triggered
(protected slot for a frame whose change score exceeds the frozen threshold, plus a latest-frame fallback slot).
Primary question: does P2 report more brief bottle appearances within 1 s than P0 and P1, and at what cost?

## 2. Experimental setup
| Item | Setting | Evidence |
|---|---|---|
| Phone | Google Pixel 10a, Android 16 (CP1A.260305.018), USB-powered, screen kept on (`svc power stayon usb`) | VERIFIED (`experiment_manifest.json`) |
| App build | commit `db36b96` (= Week 5 app code + resumable replay driver); all 168 runs carry this commit | VERIFIED (`stats.json`) |
| Replay | `Week5ReplayTest mode=replay`: `ClipReplayRunner` feeds the recorded compressed frames at the recorded SDK-callback offsets (speed 1.0) into a fresh `LiveDetectionPipeline` per run | CODE INSPECTED, VERIFIED (session 1 and frame_seq 1..n in every run) |
| Decode | hardware HEVC decoder `c2.exynos.hevc.decoder`, 504x896 RGB for the detector | VERIFIED (logcat session summaries) |
| Detector | MediaPipe Tasks ObjectDetector, EfficientDet-Lite0 (`efficientdet_lite0.tflite`, sha256 `0720bf24...`), IMAGE mode, allow-list `bottle`, score >= 0.50, CPU/XNNPACK, one worker | CODE INSPECTED (`BottleDetector.kt`), VERIFIED (max in flight 1 in every run) |
| Memory caps | pool = pending capacity + 3 owned images (P0 4, P1 6, P2 5), 8 images / 32 MiB budget | CODE INSPECTED, VERIFIED (max owned images / pixel MiB below) |
| P2 change score | mean absolute difference of consecutive 96x72 luma thumbnails / 255, strict `>` threshold | CODE INSPECTED, TEST VERIFIED |
| Matrix | 16 test clips x {P0, P1, P2} x 3 repeats = 144 runs, order shuffled (seed 692) so the policies are interleaved in time; development dry run 8 clips x 3 policies x 1 = 24 runs | VERIFIED (`plan.txt`) |
| Resume | runs with `stats.json` are kept, a partial run is deleted and redone (`resume=1`) | CODE INSPECTED |

Metric definitions (unchanged from Week 5, `tools/week5/event_metrics.py`): the event starts at the first received
frame whose pts is inside the labelled interval; its replay arrival time is reconstructed from the run's own callback
times. A run reports the event **on time** if a processed frame inside the interval is detected and its result is at
most 1 s after that arrival (`<=`). **Preserved** = at least one event frame reached inference. A **false report** is a
detected processed frame outside every labelled interval, grouped within 0.5 s. Added in Week 6
(`tools/week6/week6_metrics.py`, defined before any test result was read): end-to-end latency per processed frame
(result - SDK callback), scheduler latency (result - arrival at the scheduler), queue wait (dispatch - arrival), time
from the first event frame to the first inference on an event frame, failure class per event (on time / late / not
preserved / processed but not recognised / replay error), frames lost before the scheduler, and the offline-reference
ceiling (detector on every decoded frame, Week 5). Percentiles are nearest rank. Repeats are pooled per event-run and
also reported separately; the 3 repeats of a clip are not independent bottle appearances.

## 3. Dataset and configuration
- Dataset: the 24 Week 5 clips (17,139 frames). `tools/week6/dataset_inventory.py` checks every clip (readable,
  manifest frame count = records, arrival offsets non-decreasing, unique pts, labels on received frames, frame-index
  labels = pts labels, offline reference present): 24/24 OK. The phone copies are byte-identical to the Mac copies
  (sha256, 24/24). VERIFIED (`docs/week6-data/dataset_inventory.csv`).
- Split (unchanged, `docs/week5-data/split.json`, seed 692): development = session S2 (5 positive, 3 negative);
  test = sessions S1 + S3 (**11 positive, 5 negative**). No clip and no session is in both sets. The test set therefore
  has 11 bottle events, not 16. VERIFIED.
- Labels: the frame-exact labels from the Week 5 recheck (`docs/week6-data/annotations_frame_exact.csv`; first and last
  frame with any part of the bottle visible, +-1 frame). They were fixed in Week 5, before any replay of a test clip;
  the earlier every-2nd-frame labels stay unchanged in `docs/week5-data/annotations.csv`. Visible duration 1.2-6.0 s.
- P2 threshold: **0.003121 (P70)**, frozen in Week 5 from development clips only. Consistency check: repo
  `frozen_settings.json` 0.003121, phone `files/p2_threshold` 0.003121, Week 5 report P70, dataset `START_HERE.md` P70
  (P95 "open for confirmation"). The 2026-11-01 email to the supervisor proposed P95 = 0.017834 (with the frame-exact
  labels all three candidates tie at 4/15 on development and P95 protects fewest frames), but no approval was on record
  when the held-out runs started, so by the Week 6 decision rule (case B) the pre-existing P70 value is the primary
  frozen setting. Any later P95 run will be reported as a separate follow-up, never as a replacement. VERIFIED
  (`docs/week6-data/experiment_manifest.json`, frozen 2026-11-03 17:06:38 before the first test run).
- Leakage check: the Week 5 calibration replays (`calib_dev`, `score_dev`) contain development clips only; no test
  result was read before the manifest and all metric definitions were fixed (`run_log.txt` timestamps). VERIFIED
  (`verify_runs.py --calib`).

## 4. P0 / P1 / P2 comparison (held-out, 16 clips x 3 repeats) - VERIFIED
Data: `docs/week6-data/test/` (`summary.csv`, `per_event.csv`, `per_clip.csv`, `per_run.csv`, `week6_metrics.json`),
figures in `docs/week6-data/test/figures/`. Each policy: 48 runs, 11 positive events x 3 repeats = 33 event-runs,
5 negative clips x 3 = 15 negative runs (6.70 min), 20.89 min of bottle-absent footage, 22.54 min of footage.

| Metric | P0 keep-latest | P1 FIFO-3 | P2 change-triggered (0.003121) |
|---|---|---|---|
| **On-time event recall** (<= 1 s) | **6/33 = 18.2 %** | **1/33 = 3.0 %** | **7/33 = 21.2 %** |
| per repeat (r1 / r2 / r3, of 11) | 3 / 1 / 2 | 1 / 0 / 0 | 3 / 4 / 0 |
| on time among the 7 events the offline reference gets on time (of 21) | 6 | 1 | 7 |
| Event preservation (>= 1 event frame inferred) | 33/33 | 33/33 | 33/33 |
| Detected at any time | 26/33 | 26/33 | 24/33 |
| Not on time: late / processed but not recognised / not preserved | 20 / 7 / 0 | 25 / 7 / 0 | 17 / 9 / 0 |
| Not on time caused by: detector / scheduler (see sec. 5.3) | 27 / 0 | 4 / 28 | 26 / 0 |
| Response time of detected events, median / P90 / P95 (ms) | 1,495 / 2,606 / 6,315 | 2,069 / 3,608 / 4,068 | 1,362 / 2,377 / 2,869 |
| First event frame -> first inference on an event frame, median / P90 (ms) | 291 / 396 | 1,108 / 1,290 | 398 / 556 |
| Event frames inferred per event-run (mean) | 10.5 | 12.0 | 12.4 |
| End-to-end latency per processed frame, median / P90 / P95 (ms) | 393 / 497 / 543 | 1,267 / 1,323 / 1,343 | 410 / 910 / 981 |
| Queue wait (dispatch - arrival), median / P90 / P95 (ms) | 24 / 71 / 101 | 874 / 929 / 937 | 36 / 521 / 591 |
| False reports (per bottle-absent minute) | 0 (0.00) | 0 (0.00) | 0 (0.00) |
| Frames delivered by the replay | 32,595 | 32,595 | 32,595 |
| Lost before the scheduler (ImageReader ingress) | 581 (1.8 %) | 547 (1.7 %) | 906 (2.8 %) |
| Offered to the scheduler | 32,014 | 32,048 | 31,689 |
| Processed (inferences completed) | 4,750 | 5,142 | 5,140 |
| Dropped by the policy | 27,264 latest_replaced | 26,906 queue_full | 26,549 fallback_replaced |
| Failed / stale inferences | 0 / 0 | 0 / 0 | 0 / 0 |
| Completed inferences per second of footage (median run) | 3.31 | 3.39 | 3.33 |
| Max pending / in flight | 1 / 1 | 3 / 1 | 2 / 1 |
| Max owned images / pixel memory | 4 / 6.95 MiB | 6 / 8.70 MiB | 5 / 7.83 MiB |
| Protected admissions (inside the bottle interval) | N/A | N/A | 1,328 (159 = 12.0 %) |
| P2 change-score CPU per frame (median) | N/A | N/A | 5.75 ms |

On-time recall by condition (event-runs): P0 0.5 s 3/15, 1.5 s 3/18, head turn 1/15, stationary 5/18; P1 1/15, 0/18,
0/15, 1/18; P2 2/15, 5/18, 1/15, 6/18.

Figures: `fig1_on_time_recall.png` (recall per policy, repeats as dots, offline-reference line),
`fig2_latency.png` (end-to-end median and P90, per-run medians as dots), `fig3_frames.png` (processed / dropped by
reason / lost before the scheduler), `fig4_p2_protected.png` (P2 protected admissions by clip type, inside vs outside
the bottle interval, rate per minute), `fig5_false_reports.png`, `fig6_per_clip.png` (on-time repeats per event and
policy, with the offline-reference outcome). All figures are generated by `tools/week6/plot_week6.py` from
`week6_metrics.json`; the script asserts that the plotted totals equal the summary values.

Per event (on-time repeats of 3; reference = detector on every frame, Week 5):

| Event (clip, condition, visible) | Reference | P0 | P1 | P2 |
|---|---|---|---|---|
| 332461 stationary 0.5, 2.5 s | on time (436 ms) | 1 | 0 | 1 |
| 471408 stationary 0.5, 2.4 s | on time (367 ms) | 2 | 1 | 1 |
| 579538 stationary 1.5, 4.0 s | on time (204 ms) | 2 | 0 | 1 |
| 383314 stationary 0.5, 2.2 s | on time (667 ms) | 0 | 0 | 0 |
| 581044 stationary 1.5, 3.3 s | on time (213 ms) | 0 | 0 | 2 |
| 787325 stationary 1.5, 3.1 s | on time (338 ms) | 0 | 0 | 1 |
| 519085 head turn 1.5, 1.7 s | on time (67 ms) | 1 | 0 | 1 |
| 760849 head turn 1.5, 2.7 s | late (1,012 ms) | 0 | 0 | 0 |
| 969317 head turn 1.5, 5.9 s | late (5,880 ms) | 0 | 0 | 0 |
| 666124 head turn 0.5, 2.9 s | late (1,849 ms) | 0 | 0 | 0 |
| 077256 head turn 0.5, 2.3 s | never detected | 0 | 0 | 0 |

Paired by event, P2 is better than P0 on 2 events, worse on 2 and equal on 7.

Development dry run (8 S2 clips, 1 repeat, `docs/week6-data/dev/`): on time P0 2/5, P1 0/5, P2 1/5; preservation 5/5
for all; no false reports. It was used only to validate the pipeline, not to choose anything.

## 5. Performance results and analysis

### 5.1 Validation of the runs (VERIFIED)
- `tools/week6/verify_runs.py` (independent of the metrics code) on all 144 test runs and 24 dev runs: every
  clip x policy x repeat present exactly once; one build (`db36b96`); P2 threshold 0.003121 in every P2 run, no
  threshold on P0/P1; replay speed 1.0; one scheduler session per run with frame_seq 1..n (fresh state); logged rows =
  frames offered; processed rows = completed inferences; every row's timestamps in order (callback <= arrival <=
  dispatch <= inference start <= end <= result); no negative latency; max pending 1 / 3 / 2 and max in flight 1;
  0 failed and 0 stale inferences; the end-to-end median and the processed count recomputed from the raw rows equal
  the metrics file. Result: PASSED (`docs/week6-data/test/verify_test.json`, `docs/week6-data/dev/verify_dev.json`).
- Two warnings: in 2 of the 144 runs (P0 760849 r2, P2 077256 r1) one processed frame has no `dispatch_ns`. Cause
  (CODE INSPECTED): `FrameScheduler.offer` logs `ARRIVAL_PENDING` after releasing the lock; if the worker dispatches the
  frame in that gap, `FrameLedger` receives `DISPATCH_FROM_QUEUE` before the row exists and drops only the dispatch
  time. The frame was dispatched and processed normally (the scheduler counters include it; its inference times are
  logged). Effect: 2 of about 15,000 queue-wait samples are missing; event, latency and preservation metrics are
  unaffected. The evaluation build was not changed; fix planned for Week 7.
- Replay timing: max lateness of a delivered frame 29 ms; 26 frames delivered more than 10 ms late in 18 of 144 runs
  (`late_over_10ms_frames`), spread over all policies.

### 5.2 Why P1 is worst
P1 keeps the three oldest frames. With about 3.3 inferences per second and about 24 frames per second arriving, the
FIFO is full almost all the time, so each processed frame waits for three inferences (queue wait median 874 ms,
end-to-end 1.27 s). The first event frame typically reaches the detector 1.1 s after it arrived, already after the
deadline: 28 of its 32 not-on-time event-runs had no event frame inferred in time. P1 still detects as many events
eventually (26/33) as P0, and it has no false reports; it is only late.

### 5.3 Scheduler versus detector
For each event-run that is not on time, the analysis checks whether at least one event frame got a detector result
before the deadline. For P0 (27/27) and P2 (26/26) this is always the case: the policy delivered event frames in
time, but the detector did not recognise the bottle on any of them. For P1, 28 of 32 are scheduling misses. No event
was lost by any policy (preservation 33/33). The detector ceiling is low: even with every frame inferred (offline
reference) only 7 of the 11 test events are found within 1 s and 10 of 11 at all; all 4 events the reference misses or
finds late are head turns, and no policy got any of them on time. Week 5 measured why recognition is weak on these
frames: hit scores are close to the 0.50 cut-off (median 0.57) and the bottle is small and often blurred.

### 5.4 P2 versus P0
- On-time recall 7/33 vs 6/33. The difference is one event-run; by repeat P2 is 3, 4, 0 and P0 3, 1, 2 (of 11); paired
  by event P2 wins 2, loses 2, ties 7. This is within the run-to-run variation, so the data do not show an advantage
  of P2. No significance test is claimed: 11 events, 3 repeats of the same clips are not independent.
- Preservation is not where the policies differ here: every event is visible for at least 1.7 s, i.e. more than five
  inference cycles (about 0.3 s each), so even P0, which always takes the newest frame, puts about 10 event frames
  through the detector per event-run. P2 puts slightly more (12.4); 159 of its 408 inferred event frames (39 %) came
  from the protected slot.
- Cost of P2: when both slots are full, P2 alternates and the protected frame has already waited, so its tail latency
  is higher (end-to-end P90 910 ms vs 497 ms, queue wait P90 521 ms vs 71 ms); the first event frame reaches the
  detector later (median 398 ms vs 291 ms). The change score costs 5.75 ms per frame on the ingest thread, and P2 loses
  more decoded images before the scheduler (906 vs 581 of 32,595). Memory stays within the caps (5 images, 7.83 MiB).
- Detection response of the events it does detect is a little faster for P2 (median 1,362 ms vs 1,495 ms), but P2
  detected fewer events at any time (24 vs 26).

### 5.5 Protected admissions and head motion
P70 is the 70th percentile of the development change scores; on the test clips 26.2 % of P2's scored frames
(8,302 of 31,641) exceed it, so the protected slot is refilled almost every time it is emptied: 1,328 protected admissions in 48 runs, about one per second. Only 159 (12.0 %) fall inside
a bottle interval, while bottle intervals are 7.3 % of the footage, so protection is only weakly selective. Per minute
of footage: stationary clips 69.6, negative hand-wave clips 63.2, negative lighting clips 54.1, head-turn clips 46.7.
Head motion therefore did not cause more protected admissions than the other conditions; the threshold is low enough
that ordinary motion and noise trigger protection everywhere.

### 5.6 Workload
All three policies keep the single worker busy (3.3-3.4 inferences per second, median inference about 237 ms plus
about 70 ms conversion). P0 completed 7.6 % fewer inferences (4,750 vs 5,142 and 5,140); its mean inference time was
higher (224.8 ms vs 212.1 and 207.7 ms) while the medians are equal (236-238 ms). The cause was not identified from the
logs (INFERRED: image content of the frames each policy selects; not tested). No run failed, no inference was stale.

## 6. Key observations
1. P1 (FIFO) is not suitable for the 1 s deadline: its backlog adds about 0.9 s before any frame is inferred
   (3.0 % on time vs 18-21 %). PROVEN by the measurements.
2. P2 and P0 are not distinguishable on on-time recall with this dataset (7/33 vs 6/33, paired 2 better / 2 worse).
   The hypothesis that P2 reports more brief events on time is not supported, and not rejected either.
3. Scheduling is not the bottleneck for P0 and P2 here: all their not-on-time events had event frames inferred before
   the deadline. The limit is recognition by EfficientDet-Lite0 at score >= 0.50 (offline ceiling 7/11 on time).
4. The recorded events (1.7-5.9 s visible on the test set) are long compared with one inference cycle, so frame
   preservation, which P2 is designed to improve, does not decide the outcome. Shorter events (< 0.5 s visible) would
   be needed to test that mechanism.
5. With the frozen P70 threshold, P2 protects about one frame per second regardless of content, and pays for it with a
   higher latency tail (P90 910 ms vs 497 ms) and more ingress losses.
6. No policy produced a false report in 20.9 min of bottle-absent footage per policy.

## 7. Limitations
- 11 test events (16 test clips), one object (blue bottle), one person, one room; 3 repeats of the same clips are not
  independent samples. Results are descriptive; no statistical test.
- The visible durations (1.7-5.9 s) are much longer than the 0.5 / 1.5 s nominal classes, so the "brief event" regime
  of the proposal is not covered.
- Replay on the phone reproduces the arrival timing of the glasses stream but not the live Bluetooth/Wi-Fi jitter or
  the glasses display path.
- The P2 threshold is P70 (0.003121), chosen in Week 5 with the earlier labels. With the frame-exact labels the same
  rule would select P95 (0.017834); P95 has not been run on the test clips.
- Missed detections cannot be explained by confidence scores: the detector only reports scores >= 0.50, so the score of
  a missed bottle is unknown (no score was inferred).
- One logging race (2 rows, sec. 5.1) and up to 29 ms replay lateness; neither changes an event outcome.
- The cause of P0's 7.6 % lower inference count is not identified.

## 8. Week 6 status
| Deliverable | Status | Evidence |
|---|---|---|
| P0 / P1 / P2 implementation | verified, unchanged | code inspected; 108 JVM tests |
| Dataset | 24/24 clips verified, unchanged | `dataset_inventory.csv`, sha256 phone = Mac |
| Split | no leakage | `verify_runs.py --calib`, sessions disjoint |
| P2 threshold | frozen P70 0.003121, documented | `experiment_manifest.json` |
| Replay timing | validated | lateness <= 29 ms; fresh session per run |
| Event matching | unit-tested | `tools/week6/test_week6_metrics.py` (deadline boundary, multiple detections, multiple events, negatives, missing timestamps, drops) |
| Development dry run | 24/24 | `docs/week6-data/dev/` |
| Held-out runs | 48 + 48 + 48 = 144/144, 0 failed attempts | `docs/week6-data/test/`, `run_order.txt` |
| Analysis, tables, figures | done from measured data | `docs/week6-data/test/` |
| Tests | 108/108 JVM, 46/46 Python, clean build | sec. 8.1 |

### 8.1 Tests (2026-11-03)
- `./gradlew clean testDebugUnitTest assembleDebug assembleDebugAndroidTest`: BUILD SUCCESSFUL; JVM unit tests 108 run,
  0 failures, 0 errors, 0 skipped (TEST VERIFIED). App code is unchanged since Week 5; the only Kotlin change is the
  `resume` option of the androidTest driver.
- Python: week3 11, week4 5, week5 11, week6 19 (new: 13 metric tests covering the 1 s boundary exactly at and just
  after the deadline, multiple detections of one event, two events in one clip, negative clips with repeated reports,
  missing timestamps, no detections, drops, latency sources, miss attribution, frames lost before the scheduler, run
  completeness; 6 verifier tests covering a complete matrix, wrong threshold, missing run, reused session, timestamps
  out of order, calibration leakage and the ledger-race warning) = 46 tests, all OK (TEST VERIFIED).
- `week6_metrics.py` on the Week 5 calibration replays reproduces the Week 5 development results exactly (P70 6/15,
  P85 5/15, P95 5/15; protected admissions 751 / 476 / 220).
- After the runs: dataset inventory identical to the pre-run inventory, phone clip hashes 24/24 unchanged, phone
  `p2_threshold` 0.003121, no change in `docs/week5-data/` or `app/src/main/` since a180e4d.

### 8.2 Files
- Code: `app/src/androidTest/.../detection/Week5ReplayTest.kt` (`resume=1`), `tools/week6/run_week6.sh`,
  `dataset_inventory.py`, `make_manifest.py`, `week6_metrics.py`, `verify_runs.py`, `plot_week6.py`, tests
  `test_week6_metrics.py`, `test_verify_runs.py`.
- Data: `docs/week6-data/` (`experiment_manifest.json`, `dataset_inventory.csv/json`, `annotations_frame_exact.csv`,
  `corrections_frame_exact.csv`, `dev/`, `test/`).
- Raw replay logs (not in git, 68 MB in total): `~/Downloads/week6_work/phone/week6_dev/` and `.../week6_test/`, with
  `run_log.txt` and `experiment_manifest_frozen.json`.

## 9. Week 7 plan
1. Discuss with Tingting: the P2 = P0 result, whether to run P95 as a clearly labelled follow-up, and whether to record
   shorter events (bottle visible < 0.5 s) that actually test frame preservation.
2. Fix the `FrameLedger` ordering race (record dispatch events that arrive before the arrival row) with a unit test;
   any new runs use the new build and are reported separately.
3. If approved: a short-event recording session (same protocol, new dev/test split) and the P0/P2 comparison on it.
4. Separate the detector limit from scheduling further: log the top score below 0.50 in a diagnostic build (not used for
   decisions), and report recall at the frame level per condition.
5. Investigate P0's lower inference count (per-frame inference time versus frame content).
