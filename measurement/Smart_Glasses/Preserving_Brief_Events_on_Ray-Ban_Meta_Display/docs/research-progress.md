# Research progress log

Chronological, newest last. Times local (EST). Branch `research/week7`. Raw outputs outside git: `~/Downloads/week7_work/`.
Every entry names the command or file that reproduces it.

## 2026-11-05 Week 7 session

### R001 / R002 - audit and reproduction (done)
- Repo state: `main` = `origin/main` = `8a3389f`; phone `63261JEA315196` connected; 71 clip folders under `files/clips` (24 Week 5 + others);
  `files/p2_threshold` = 0.003121; branch `research/week7` created from `8a3389f`.
- Read this session: `FrameScheduler.kt`, `ChangeTriggeredScheduler.kt`, `FrameLedger.kt`, `Week5ReplayTest.kt`, `LiveDetectionPipeline.kt`
  (wiring), `ChangeScorer.kt`, `LumaThumbnail.kt`, `PixelBudget.kt`, `SchedulingPolicy.kt`, `BottleDetector.kt` (config); Week 2-6 reports.
- Reproduction (scratch dir, not the repo): `tools/week6/week6_metrics.py ... --expect-runs 48` regenerated `summary.csv`, `per_run.csv`,
  `per_event.csv`, `per_clip.csv`, `week6_metrics.json`: all five byte-identical to `docs/week6-data/test/`. `verify_runs.py` passed
  (144/144, 2 warnings). `dataset_inventory.py` CSV identical. Independent raw row count: P0 4750 processed + 27264 dropped, P1 5142 + 26906,
  P2 5140 + 26549 = report. Python tests 11 + 5 + 11 + 19 = 46 OK.
- Result: `docs/research-audit.md`.

### R003 - FrameLedger race fix (done, commit `174044c`)
- Cause (code read): `PolicyScheduler.offer()` emits `ARRIVAL_PENDING` after releasing the lock (FrameScheduler.kt, observer block) so a
  worker-thread `DISPATCH_FROM_QUEUE` for the same frame can reach `FrameLedger.onEvent` first; `live[key]?.let` then did nothing and the row
  kept `dispatch_ns = null`.
- Fix: `FrameLedger` keeps early dispatches in a bounded map (`earlyDispatch`, <= 64) and applies them when the arrival event comes. No scheduler change.
- Test: `FrameLedgerTest.dispatchBeforeArrivalEvent_keepsDispatchTimeAndSlot` (new). `./gradlew testDebugUnitTest assembleDebug
  assembleDebugAndroidTest`: BUILD SUCCESSFUL, JVM tests 109, failures 0 (108 + 1 new).
- Not re-run: Week 6 held-out runs (they keep their 2 warnings). The on-device effect of the fix is only observable in new runs.

### R006 - threshold sensitivity on development data (done)
- Command: `week6_metrics.py docs/week6-data/annotations_frame_exact.csv $W5/clips $W5/phone/calib_dev docs/week7-data/threshold_sensitivity --reference $W5/phone/reference_all`.
- Development clips only (8 clips, 5 events x 3 repeats = 15 event-runs per threshold), frame-exact labels:

| P2 threshold | on time | detected | preserved | protected admissions | processed |
|---|---|---|---|---|---|
| P70 0.003121 | 4/15 | 15/15 | 15/15 | 751 | 2694 |
| P85 0.006204 | 4/15 | 15/15 | 15/15 | 476 | 2670 |
| P95 0.017834 | 4/15 | 15/15 | 15/15 | 220 | 2602 |

  The Week 5 table (v1 labels) gave 6/5/5; the labels, not the threshold, changed the counts. On development data the threshold does not
  change on-time recall; P95 admits 71 % fewer frames to the protected slot (220 vs 751). **No held-out run was used for any threshold decision.**

### R004 - failure analysis (done)
Scripts (`tools/week7/`): `event_timeline.py` (per-frame timeline of an event in a run), `p2_blocking.py`, `detector_hit_rate.py`, `detector_bound.py`.
Outputs: `docs/week7-data/p2_blocking.json`, `detector_hit_rate_test.csv`, `detector_bound.csv`.
- **Detector hit rate in the first second of each Week 6 test event** (offline reference, every frame, no scheduling): 0.0 - 0.56
  (stationary events 0.12 - 0.56, head-turn events 0.0 - 0.04); one head-turn event is never detected (0 of 56 frames).
- **P2 protected-slot blocking** (33 P2 event-runs, first 1000 ms after the first visible frame): 792 scored frames reached the scheduler while the worker was busy;
  626 (79 %) exceeded the P70 threshold; only 60 of those were admitted to the protected slot, 559 found it occupied. Of the 559, 196 were blocked
  by a protected frame from BEFORE the labelled start (30 of 33 event-runs had at least one such block) and 363 by a frame inside the event.
  Every event-run still got >= 1 protected admission inside the event in this window. Example (clip ...581044, P2 repeat 1): a protected pre-event frame
  waited 613 ms, so the event-onset frames (change 0.02-0.03, ten times the threshold) went to the fallback slot and were replaced.
- **Detector-bound null model** (`detector_bound.py`): if the k results that reached the app before the deadline were independent draws at the event's measured
  window hit rate, expected on-time would be 10.97 (P0), 9.40 (P2), 1.37 (P1) event-runs vs observed 6, 7, 1. The model overstates (consecutive frames are
  correlated); it says the detector alone leaves little room for any scheduler to raise on-time recall above ~1/3 in this data.
- **Why P1 is slow** (Week 6 numbers): P1 queue wait median 874 ms vs service cycle median ~306 ms; 874 / 306 = 2.9 queue slots ahead of a typical frame, consistent with a
  capacity-3 FIFO that is almost always full.

### R008 - event-level statistics for Week 6 (done)
`tools/week7/paired_stats.py docs/week6-data/test/per_event.csv docs/week7-data/paired_stats_week6.json` (11 events; repeats averaged within event; 20000 bootstrap resamples over events, seed 692):

| Policy | mean on-time fraction | 95 % bootstrap CI |
|---|---|---|
| P0 | 0.182 | 0.030 - 0.333 |
| P1 | 0.030 | 0.000 - 0.091 |
| P2 | 0.212 | 0.091 - 0.333 |

| Pair | mean difference | 95 % CI | events better / worse / tied | exact sign test p |
|---|---|---|---|---|
| P1 - P0 | -0.152 | -0.303 to -0.030 | 0 / 4 / 7 | 0.125 |
| P2 - P0 | +0.030 | -0.121 to +0.212 | 2 / 2 / 7 | 1.000 |
| P2 - P1 | +0.182 | +0.061 to +0.303 | 5 / 0 / 6 | 0.0625 |

### R014 / R007 - unexplained compute variation, found (partly explained)
- Week 6 reported "P0 completed 7.6 % fewer inferences, cause not identified". From the raw rows (`docs/week7-data/run_compute_state_week6.json`):
  inference time is **bimodal across the experiment**. 113 of 144 runs have no inference below 150 ms; 14 consecutive runs (run order 75-88, started
  about 17:44-17:52 on 2026-11-03) have 25-94 % of their inferences below 150 ms (about 60-80 ms, the live-app value of Weeks 3-4). In every other 24-run block the fraction is 0.0-1.5 %.
  That window contained 3 P0, 5 P1 and 6 P2 runs, so P0 got fewer fast runs by chance of the shuffle; short-inference share overall is 6.8 % (P0), 15.9 % (P1), 19.0 % (P2).
- The overall median inference is 237.6 / 236.6 / 235.8 ms (P0 / P1 / P2), so the per-policy difference in mean inference (224.8 / 212.1 / 207.7 ms) is the share of
  fast inferences, not a property of the policy.
- Outcomes stratified by compute state (event-runs, descriptive only): runs with < 30 % fast inferences (130 of 144 runs, the slow state): P0 6/31, P1 0/28, P2 4/27 on time. Runs with >= 30 % fast inferences: P0 0/2,
  P1 1/5, P2 3/6. **Three of P2's seven on-time events came from the fast window.** Without it P2 is 4/27 (14.8 %) against P0 6/31 (19.4 %).
- The cause of the fast episode is not identified. Foreground pilot (D-W7-06) could not test the main hypothesis (app in `top-app` while replaying) because the phone was locked.
  Other observations: during a replay core clocks were low (cpu7 about 700 MHz of 3105 MHz max, `sched_pixel` governor); Week 3's still-image `am instrument` runs also took ~245 ms vs 59 ms in the live app.

### R005 - restricted-compute experiment (in progress at the time of writing)
- Pre-registration D-W7-03 committed in `174044c` before any capped run.
- Development dry run `week7_cap1000_dev`: 24/24 runs, `verify_runs.py` passed; dispatch gaps min 1000.17 ms, median 1000.8 ms (n = 760); processed 261 / 262 / 261 frames
  (P0 / P1 / P2); on time P0 2/5, P1 0/5, P2 0/5 (one repeat). Built from `8a3389f` + uncommitted working tree (stats show commit `8a3389f`).
- A cap makes the experiment independent of the compute-state variation above: with a 1000 ms cap each policy starts one inference per second whether the detector
  takes 70 ms or 240 ms.
- Held-out run `week7_cap1000_test`: 96/96 runs, 16:49:47-17:35:15, clean commit `08e3098`; `verify_runs.py --repeats 2` passed (new `--repeats` option, test added);
  dispatch gaps min 1000.06 ms; 0 processed rows without `dispatch_ns`. Results: on time P0 1/22, P1 0/22, P2 0/22; detected 8/8/6 of 22; preserved 22/22 each; first event inference median
  737 / 3752 / 1438 ms; false reports 0 over 13.9 absent minutes; paired P2 - P0 = -0.045 (CI -0.136 to 0.000), 0 better / 1 worse / 10 tied. Full table: `docs/week7-report.md` sec. 4;
  data: `docs/week7-data/cap1000_test/` (metrics, CSVs, figures, verify.json, paired_stats.json).
- `tools/week7/stale_at_onset.py` (R004/R005): first inference after an event onset used a pre-event frame in P0 6/22, P1 22/22, P2 18/22 (cap) and P0 20/33, P1 33/33, P2 28/33 (Week 6).
  Median age of that frame at inference start under the cap: 134 / 3127 / 913 ms.

### Git sync (2026-11-05, after the R005 commit)
- User authorized the push. `git push -u origin research/week7` created the remote branch (new branch, no force). `git ls-remote --heads origin research/week7` and local `rev-parse` both gave
  `95eb0e9b874f356738a297ba20dfe83f07b9339c`. `origin/main` stayed `8a3389f`. No pull request was opened.
- Earlier text in `docs/research-handoff.md` and `docs/week7-report.md` that said "local only / not pushed" was corrected in the following docs-only commit.

### R016 - recency-aware P2 variant on development clips (done, 2026-11-05 evening)
- Pre-registration D-W7-08 committed before any run. Code commit `5f46368` (opt-in `replaceProtected`, default off = Week 6 P2; new event `DROP_PROTECTED_REPLACED`, drop reason `protected_replaced`; replay arg `p2_variant`). JVM tests 112, 0 failures (109 + 3 new).
- Runs (clean tree, commit `5f46368`, 8 development clips, P0 + P2, 3 repeats, seed 692, no cap): `bash tools/week7/run_p2variant.sh strict 3 --build` then `... recent 3`; 48 runs each, 18:58-19:51.
  Raw logs `~/Downloads/week7_work/phone/week7_p2{strict,recent}_dev/`; derived `docs/week7-data/p2variant_{strict,recent}/` and `docs/week7-data/p2variant_report.json` (`tools/week7/p2variant_report.py`).
- Verification: `verify_runs.py --set dev --repeats 3`: all 48 per-run checks pass in each label; the only FAIL lines are the 24 P1 matrix rows (P1 was not run on purpose); one commit; metrics match raw rows.
  All 96 runs were in the slow compute state (0 runs with >= 30 % inferences under 150 ms), so compute state does not confound this comparison.
- Results (15 event-runs per cell, 5 events x 3 repeats):

| | P0 (strict label) | P2 strict | P0 (recent label) | P2-RP (recent) |
|---|---|---|---|---|
| on time | 4/15 | 1/15 | 4/15 | 3/15 |
| detected / preserved | 15/15 / 15/15 | 15/15 / 15/15 | 15/15 / 15/15 | 15/15 / 15/15 |
| first event inference, median ms | 321.8 | 417.3 | 351.0 | 375.1 |
| end-to-end latency, median ms | 398.0 | 421.7 | 397.9 | 410.4 |
| first post-onset inference used a pre-event frame | 10/15 | 11/15 | 10/15 | 12/15 |
| processed frames | 2596 | 2609 | 2595 | 2620 |
| protected admissions | n/a | 743 | n/a | 5469 (of which 4590 later replaced) |
| false reports | 0 | 0 | 0 | 0 |

  Memory bounds held in every run (pixel peak 7.8 MiB, owned images max 5, pending max 2). The pre-registered prediction (P2-RP behaves close to P0, no large change) matches: the variant admits 7x more frames to the protected slot and replaces 4590 of them, i.e. it becomes
  a newest-high-change policy.
- Rule outcome: D-W7-09 (criterion d fails; not recommended for a held-out test).
- Noise floor: the strict P2 scored 1/15 here and 4/15 in the Week 5 calibration with the same threshold (different session and build, compute state of the calibration not checked), so differences of 1-3 event-runs on this 5-event set cannot be attributed to a policy.

## 2026-11-10 Week 7 continuation: supervisor requests T1-T4

### Baseline captured before any change (2026-11-10)
- Branch `research/week7` = `origin/research/week7` = `fa08eb3`; `origin/main` = `8a3389f` (untouched); `git diff 8a3389f -- docs/week6-data` = 0 lines.
- The 24 original clips: SHA-256 of every `frames.rbf` recomputed and compared with `docs/week6-data/dataset_inventory.csv`: 24/24 match (no original clip altered).
- Hashes (first 16 hex): `docs/week6-data/test/per_event.csv` 4b008434f0469ec3, `per_run.csv` 7c34bd6c371b6f19, `summary.csv` 1f0d98e24ea5bbd1, `annotations_frame_exact.csv` f842ec15610c39d3, `dataset_inventory.csv` d2e88bd7685b3735, `docs/week5-data/frozen_settings.json` 77d2bc2642e1a79a (P70 = 0.003121), `split.json` 3a1fd974a25423a4, `experiment_manifest.json` c565509c42c096dc.
- R016 status confirmed: complete as a development-only experiment (D-W7-09: not recommended for a held-out test); not repeated.
- Phone: Pixel 10a attached, rebooted about 1.5 h before this session started; app storage (`/data/user/0`) unreadable until the user unlocks the phone once (run-as: "couldn't stat"). Detected after the first push attempt; the early line "pushed 51 insertion clips; on phone: 0" in `~/Downloads/week7_work/run_log.txt` is that failed attempt (the runner now checks storage first and verifies the count).

### T3 / T2 (done, no phone needed) - `docs/week7-paired-failure-report.md`
- `tools/week7/paired_clip_report.py` recomputes the Week 6 held-out metrics from the raw rows without the Week 5/6 metric code: on time 6/1/7 of 33, detected 26/26/24, preserved 33/33/33 (P0/P1/P2); 99 of 99 rows equal the published per_event.csv; replay-origin estimator choice changes nothing.
- Paired per event (11 events): P2-only on-time event-runs 4 (events 8 x2, 9, 2), P0-only 3 (event 2 x2, 3); 3 of the 4 P2-only were in the fast-compute episode (run order 75-88). No event is on time in all 3 repeats for any policy. Four events have no recognisable frame in the 1 s window (detector ceiling 7/11).
- Confounders: P2 lost 906 frames before its scheduler vs 581/547 (P0/P1); P2 mean run order 75.1 vs 69.8/69.6 (more runs in the fast episode); inference median equal (238 ms); replay lateness <= 29 ms.
- `tools/week7/failure_classify.py`: classes (P0/P1/P2) on time 6/1/7, detector limitation 12/12/12, scheduler-selection miss 8/7/6, late detection 7/13/8, reference/runtime mismatch 0/0/0, uncertain 0/0/0. Runtime verdict = offline reference verdict on all 15,011 processed frames with a reference row (289 + 14,722 agree, 0 differ; identical scores); no app source change between reference commit `6ce86e7` and Week 6 `db36b96`. No policy dispatches recognisable frames more often than other frames (enrichment 0.83 / 0.98 / 0.91).
- Tests added: `tools/week7/test_failure_classify.py` (2 tests; mutation check: changing the deadline constant makes it fail).

### T1 - image-insertion pilot (pipeline done; replays DONE 2026-11-10; real photograph open)
- Pre-registration D-W7-10 and amendment D-W7-11 (regular 24-fps timing, made before any replay after the first build showed 0.25 s events lasting 183-255 ms under recorded timing).
- Finding: libavcodec decodes only about 2/3 of the frames of every SDK recording (missing references); `tools/week5/clip_tool.py frames` also fails with ffmpeg 8.1 (`showinfo` has no `pos`). The pipeline uses `ffprobe pkt_pos` and clean contiguous segments.
- `tools/week7/insert_event.py` (build / validate / preview), `insertion_annotations.py`, `change_score_host.py`, `run_insertion.sh`; 51 clips; details and validation in `docs/week7-insertion-dataset.md`. Tests: `tools/week7/test_insert_event.py` (11 tests; mutation check on the access-unit splitter).
- `Week5ReplayTest` gained `clips_dir` (androidTest only; default unchanged); APKs rebuilt, JVM tests 112 pass, both APKs installed (`adb install -r`).

### T4 - live trials, demonstration, reproducibility
- Cue sheet and protocol update (9 sessions x 120 s, seed 692), `tools/week7/live_trial_plan.py` (4 tests). Not run: needs the glasses and the user. `docs/week7-reproduce.md` lists every command.

### T1 replay results (2026-11-10, after the phone was unlocked)
- 51 clips pushed (51 on phone), offline reference on 27 clips, 459 replays complete (14:25-15:20). Details: `docs/week7-insertion-results.md`; data `docs/week7-data/insertion/pilot_metrics/`, `pilot_analysis/`; tool `tools/week7/insertion_analysis.py`.
- On time over 72 event-runs per policy: P0 54, P1 0, P2 49; detected 54/58/50; false reports 0 of 243 negative runs. P1 0 at every length (FIFO latency). P0 beats P2 on full_frame events <= 0.5 s (15 vs 10 of 18); P2 12/12 on the one base whose ordinary frames score below the threshold.
- Predictions: P-a confirmed, P-c confirmed, P-d confirmed, P-b half (recall falls with shorter events; the no-clear-margin part is contradicted by P1 and by P0 vs P2). Observed mechanism for P2 misses: protected slot already occupied by earlier above-threshold frames (2 of 3 bases); one pilot, stand-in stills.

### 2026-11-12 - preparation done without hardware (glasses connected to the phone, stream confirmed by the user; no photo or live session recorded yet)
- Live-session tooling: `tools/week7/live_session.sh`, `tools/week7/live_session_check.py` (5 tests); dry run on the phone OK (markers P2 + 0.003121 + log_change_score; `finish` with no stream correctly NOT COMPLETE).
- Photograph pipeline: `tools/week7/pull_photos.sh`, `tools/week7/photo_plan.py` (written by another Claude session, "Publish RayBanScheduler to GitHub", kept as the canonical tool), EXIF-aware `insert_event.load_photo`, `INS_VARIANT=photo` in `run_insertion.sh`. Dry run on synthetic photographs: plan, preview, build and validate of 3 clips OK.
- `tools/week7/insertion_analysis.py` now has a test. Dataset package: `tools/week7/package_dataset.py` (+ test), `docs/week7-dataset-card.md`; trial build 164 files, 35 MB, verify OK.
- Checked, not changed: the app logs no success line per glasses send (see the protocol), so display success is inferred; the video is the direct evidence.

### 2026-11-12 evening - T1b photograph pilot run (459 replays)
- Four photo pairs taken with the glasses; the camera moved in every pair, the automatic box finder refused all four. Pair 4 used with a hand-set box and the no-bottle photo shifted by (15.6, 46.7) px (`photo_plan.py --box ... --align`, 5 tests). 51 clips built and validated; reference run on 27 clips; 459 replays (17:51-18:46).
- On time P0 35, P1 0, P2 32 of 72 event-runs (all 35/0/32 from full_frame); composite clips undetectable by construction (2 of 36 frames on one base, 0 elsewhere). Same pattern as the stand-in pilot. `docs/week7-photo-results.md`, data `docs/week7-data/photo/`.

### 2026-11-12 night - T4a live sessions (9 x 120 s) done
- Round 2 (official) sessions 1-9 in cue-sheet order, all pass `live_session_check.py`; summary `docs/week7-data/live/live_sessions_summary.csv`, report `docs/week7-live-results.md`. Rehearsal and redone attempts archived outside git. No display video and no demonstration yet. Session 7 (P1) sent no card (cause unknown).
- Tooling: `live_session.sh`, `live_session_check.py`, `live_timer.html` (visual and spoken timer), `live_cues.sh` (Mac voice, not used in the end), `live_summary.py`.

### 2026-11-12 late - T4b display evidence recorded
- Three recordings (P2, P1, P0), each ~70 s with three timed 5 s bottle holds, phone-screen video from the Mac (`display_screenrec.sh`), logs checked with `live_session_check.py` (all pass, no display errors). Cards sent 10 / 3 / 12. The glasses display was not filmed (no second device). `docs/week7-display-evidence.md`. Two of the three recordings contain a restarted stream (the recorder started on the first one).

## 2026-11-12 R007 foreground pilot (result recorded 2026-11-16)
- Run: `bash tools/week7/pilot_foreground.sh live-1793249525029 2` (development clip, P0). Summary: `docs/week7-data/pilot_foreground/pilot_summary.csv`.
- Median inference 234.7 / 233.6 ms with the replay in the background (cpuset `/foreground`) against 91.7 / 89.9 ms with the app on top (`/top-app`); processed frames 128 / 134 against 213 / 221.
  This is the likely reason for the replay (about 233 ms) versus live (82-83 ms) gap; it was not recorded in the repository before this entry. One clip, two rounds, cpuset observed not manipulated.
