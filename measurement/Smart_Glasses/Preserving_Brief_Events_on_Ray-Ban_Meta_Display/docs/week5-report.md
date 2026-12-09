# Week 5 report - dataset recording, labels, and the frozen P2 threshold

Evidence labels as before: VERIFIED (observed on the device), TEST VERIFIED (JVM/Python tests), CODE INSPECTED, INFERRED.
Status (2026-10-29): the 24 Week 5 clips are recorded, processed and labelled, the development/test split is made, and
the P2 change threshold is chosen from development clips only and frozen at **0.003121** (p70) in
`docs/week5-data/frozen_settings.json` and on the phone (`files/p2_threshold`, read back 0.003121). No test clip has
been replayed. Week 6 (test replays of P0/P1/P2) is next.

## 1. Proposal requirements (section 5, Week 5) and where they stand
| Requirement | Implementation | Status |
|---|---|---|
| 24 clips of ~30 s from the glasses SDK stream, frame ids + callback timing | `ClipRecorder` + guided recorder (Mac cues, 3 sessions x 8 clips) | VERIFIED: 24 clips, 455-1,155 frames each, 17,139 frames total, none truncated (sec. 5) |
| Annotate actual visible duration in the received frames | phone-decoded thumbnails of every frame (`Week5ReplayTest mode=reference thumbs=1`), checked by eye | VERIFIED: 16 positive spans labelled by hand (sec. 6) |
| 8 dev / 16 test, pos and neg in both, split by session | `dataset_split.py --seed 692` | VERIFIED: dev = session S2 (5 pos, 3 neg), test = S1 + S3 (11 pos, 5 neg) |
| Thresholds from development footage only: p70/p85/p95, select by fixed rule, save before held-out clips | `calibrate.py candidates` / `select` | VERIFIED: 72 dev runs (8 clips x 3 thresholds x 3 repeats), 0 test clips, frozen 0.003121 (sec. 8) |
| Event metrics | `event_metrics.py` | VERIFIED on the dev runs (sec. 8) |
| Offline recognition reference | `Week5ReplayTest mode=reference` | VERIFIED: 15/16 events detected, 11/16 on time (sec. 7) |

## 2. Code (unchanged since the 2026-10-26 build)
- `app/src/androidTest/.../detection/Week5ReplayTest.kt` - experiment driver, only active with `-e mode`
  (`reference`: detector on every frame + thumbnails; `replay`: `ClipReplayRunner` into a fresh `LiveDetectionPipeline`
  per run, asserts one worker and the pending bound).
- `tools/week5/`: `clip_tool.py`, `event_metrics.py`, `calibrate.py`, `make_labels.py`, `dataset_split.py`; tests
  `test_week5_metrics.py` (7), `test_make_labels.py` (1), `test_dataset_split.py` (3).
- Detector, score threshold (0.5), label ("bottle"), policies, caps and shared rules are unchanged (CODE INSPECTED: no
  source change since 6ce86e7 apart from the files above).
- Week 5 data copied into the repo for reproducibility: `docs/week5-data/` (recording log, annotations, label
  corrections, split, candidates, frozen settings, dev metrics). Raw clips stay on the Mac (`~/Downloads/week5_work`).

Mac scripts (outside the repo) - issues found and how they were handled (CODE INSPECTED / VERIFIED):
- `run_week5_record.sh`: `adb shell` inside the `while read` loop consumed the clip plan from stdin, so only clip 1 was
  recorded. Fixed in the copy actually used (`adb ... </dev/null`); the copy also replaced the interactive `/dev/tty`
  reads and added a count-in, 8 s quiet lead-in, 10 s tail and "skip clips already logged".
- `run_week5_calibrate.sh`: the last step wrote `p2_threshold` with `sh -c "echo .. > file"` (the known re-splitting
  problem) and failed ("can't create files/p2_threshold"). Written by hand with
  `adb shell "run-as $APP sh -c 'echo 0.003121 > files/p2_threshold'"`; read back 0.003121 (VERIFIED).
- `clip_tool.py frames` fails with the current Homebrew ffmpeg (no packet `pos` in showinfo output); not needed, all
  labelling used the phone thumbnails.

## 3. Tests (2026-10-29)
- Gradle (fresh run of `testDebugUnitTest`): 108 tests, 0 failures, 0 errors - TEST VERIFIED.
- Python: 11 tests OK (`test_dataset_split` 3, `test_make_labels` 1, `test_week5_metrics` 7) - TEST VERIFIED.
  (An earlier note that `test_dataset_split.py` was missing was wrong; the file exists and is tracked.)

## 4. Dry run (2026-10-26, Week 4 clips) - unchanged, see git history of this file
Summary: the pipeline and tools worked end to end on two Week 4 clips; the clear and black bottles of those clips were
detected rarely (0-3 of 8 appearances), which led to the bottle check below.

## 5. Bottle, pose and recording
**Bottle check (2026-10-27, clip `live-1793120471353`, each bottle held still ~6 s)** - VERIFIED on the device that
day; numbers taken from the run notes, not re-computed here: white 0/143 frames, blue 34/141 (24.1 %, max score 0.72),
black 0/139.

**Pose checks (2026-10-28)** - VERIFIED from `bottlecheck_pose1_red_blue/reference.jsonl` and `bottlecheck/reference.jsonl`:

| clip | item / pose | frames in window | detected |
|---|---|---|---|
| live-1793229761306 | red, 30 cm | 90 | 0 |
| | red, arm's length | 117 | 35 (29.9 %, max 0.64) |
| | red, label to camera | 144 | 0 |
| | blue, label to camera | 118 | 6 (5.1 %, max 0.55) |
| live-1793230588638 | blue, arm's length | 90 | 0 |
| | red, arm's length | 90 | 0 |
| | blue, arm's length | 112 | 2 |
| | red, arm's length | 134 | 1 |

Pooled at arm's length red 36/343 (10.5 %) and blue 36/346 (10.4 %, incl. the 10-27 blue run). Decision: keep the blue
bottle, upright, at arm's length (INFERRED from weak, variable evidence). The stream delivered 15-24 fps in these
windows (frames per window), not a steady 24 fps.

**Recording, first attempt (2026-10-28)** - rejected. By-eye review showed the bottle in view far longer than the
nominal event (e.g. ~16-18 s in four clips), bottles left in view at the start or end, and a laptop screen with a chat
window in many frames. All 24 were dropped (Mac copies in the Trash, removed from the phone).

**Recording, final set (2026-10-28 night and 2026-10-29)** - VERIFIED from `docs/week5-data/clips_log.csv`:
- Stricter protocol: bottle fully out of view before and after; voice count-in "three, two, one", Tink = bring in,
  Pop = take out; 8 s quiet before the count-in, 10 s after the Pop; laptop out of view (seven clips that showed the laptop
  were re-recorded); the phone screen lying on the desk is visible in some frames (accepted).
- 24 clips: S1 6 pos + 2 neg, S2 5 + 3, S3 5 + 3; 4 each of 0.5 s still / 1.5 s still / 0.5 s head turn / 1.5 s head
  turn; 4 hand, 4 lighting. Frames 455-1,155 per clip (min >= 300), 17,139 in total, 0 truncated. Cue times logged
  for all 16 positives.

## 6. Labels
Method (VERIFIED, by eye): contact sheets of the phone-decoded thumbnails, every 2nd frame around the event (every 3rd
for clip 18; clip 5 re-checked frame by frame). Label = first and last frame where any recognisable part of the bottle is
visible; precision about +-2 frames (+-0.1 s). Frames destroyed by decoder artefacts count as not visible (clip 17, frames
465-503 show only a smeared ghost of the bottle). All 16 labels were set by hand (`label_source` = corrected; the
detector/cue proposals were only starting points). Negative clips: no bottle in frames sampled every ~1 s, 0 detector hits.

| n | session | nominal | frames | arrival time (s) | span (frames / ms) | reference hits in span | first hit after start |
|---|---|---|---|---|---|---|---|
| 1 | S1 | 0.5 still | 382-438 | 15.77-18.24 | 57 / 2467 | 14 | +358 ms |
| 2 | S1 | 0.5 still | 267-323 | 10.98-13.32 | 57 / 2333 | 26 | +323 ms |
| 3 | S1 | 1.5 still | 312-402 | 12.91-16.63 | 91 / 3726 | 75 | +101 ms |
| 4 | S1 | 1.5 turn | 325-385 | 13.44-15.92 | 61 / 2481 | 6 | +922 ms |
| 5 | S1 | 1.5 turn | 305-448 | 12.52-18.49 | 144 / 5963 | 2 | +5880 ms (late) |
| 6 | S1 | 0.5 turn | 298-350 | 12.30-14.44 | 53 / 2139 | 0 | never |
| 9 | S2 | 0.5 still | 195-261 | 8.14-10.75 | 67 / 2606 | 26 | +1049 ms (late) |
| 10 | S2 | 1.5 still | 182-262 | 7.80-10.75 | 81 / 2950 | 23 | +1388 ms (late) |
| 11 | S2 | 1.5 turn | 494-530 | 20.04-21.52 | 37 / 1484 | 35 | +27 ms |
| 12 | S2 | 0.5 turn | 473-511 | 19.57-21.27 | 39 / 1694 | 8 | +592 ms |
| 13 | S2 | 0.5 turn | 863-893 | 35.90-37.02 | 31 / 1112 | 14 | +172 ms |
| 17 | S3 | 0.5 still | 413-463 | 17.09-19.26 | 51 / 2166 | 32 | +731 ms |
| 18 | S3 | 1.5 still | 704-779 | 29.24-32.34 | 76 / 3096 | 8 | +185 ms |
| 19 | S3 | 1.5 still | 424-496 | 17.57-20.57 | 73 / 3002 | 35 | +308 ms |
| 20 | S3 | 1.5 turn | 438-476 | 18.21-19.79 | 39 / 1578 | 4 | +0 ms |
| 21 | S3 | 0.5 turn | 402-470 | 16.55-19.37 | 69 / 2822 | 8 | +1765 ms (late) |

**Measured visible time does not match the nominal classes**: 1.1-6.0 s against 0.5 / 1.5 s (bringing a bottle in and out
by hand, or turning the head to it and back, takes longer than the cue window). `dataset_split.py` warns for 12 clips.
The nominal class is kept as the design label; the measured span is what the metrics use. Shortest events: clips 11,
12, 13, 20 (1.1-1.7 s).

## 7. Processing and offline reference (phone, 2026-10-29) - VERIFIED
- 17,103 of 17,139 frames decoded by the phone (99.8 %); 0 frames dropped before the first keyframe; 0-2 missing per clip.
- Detector hits: 317 in total; 0 in all 8 negative clips; 15 of 16 positive clips have hits.
- Offline reference (the ceiling): events detected 15/16, on time (first hit <= 1 s after the first visible frame) 11/16.
  Development only (clips 9-13): detected 5/5, on time 3/5. Reference-undetectable event: clip 6 (test set).
  Late in the reference itself: clips 5, 9, 10, 21.

## 8. Threshold calibration (development = session S2 only) - VERIFIED
- Candidates (`--pool all`, 6,052 scored dev frames from P0 replays with `log_change=1`): p70 **0.003121**, p85
  **0.006204**, p95 **0.017834** (pooled median 0.00182, p99 0.0546). Change at the first bottle-entry frame of the 5 dev
  events: 0.0073-0.0400; all 5 are above p70 and p85, 3 above p95.
- P2 replays: 8 dev clips x 3 thresholds x 3 repeats = 72 runs, seeded order 692, no test clip (checked from the run
  folders). Max replay lateness in the inspected run 5.7 ms.

| threshold | on-time recall (events over 3 repeats) | detected | median response (detected) | false reports / neg-min | protected admissions | queue wait p95 | max owned | P2 feature CPU median |
|---|---|---|---|---|---|---|---|---|
| p70 0.003121 | **6/15 = 0.40** | 15/15 | 1,563 ms | 0.0 | 751 | 593 ms | 5 images / 7.83 MiB | 6.47 ms |
| p85 0.006204 | 5/15 = 0.33 | 15/15 | 1,810 ms | 0.0 | 476 | 567 ms | 5 / 7.83 MiB | 6.47 ms |
| p95 0.017834 | 5/15 = 0.33 | 15/15 | 1,799 ms | 0.0 | 220 | 225 ms | 5 / 7.83 MiB | 6.48 ms |

- **Selected: 0.003121 (p70), decided at rule step 1** (highest on-time recall). The margin is one event-repeat out of 15;
  steps 2-4 were not needed.
- By condition at 0.003121: head turns 6/9 on time, still 0/6 (the reference itself is late on both dev still events),
  0.5 s 3/9, 1.5 s 3/6. No false reports in negative clips at any threshold (1 report outside bottle intervals at p70 and
  p95, 0.08 per absent-minute).
- Frozen: `docs/week5-data/frozen_settings.json` (frozen_at 2026-10-29T21:59:41-0400); phone `files/p2_threshold` =
  0.003121 (read back). The live app had been running with the 0.05 default because the file did not exist.

## 9. Limitations
- Detector: scores 0.50-0.75; one event never detected, four detected late even with every frame checked. Policies are
  capped by this ceiling (11/16 on time).
- Event durations are 1.1-6.0 s, not 0.5 / 1.5 s; "brief" events here are shorter than the bottle-held conditions of the
  first attempt but longer than the proposal assumed.
- One bottle, one room, one person, all clips recorded 2026-10-29 in two sittings; decoder artefacts (smeared blocks
  on the phone) during the event in clips 10, 12 and 17.
- Calibration margin is small (one event-repeat); the dev set has 5 events.
- Head turns trigger P2 protection (751 admissions at p70 over 24 dev runs), as the proposal predicted.

## 10. Open questions for Ting Ting
1. Change-score pool: all dev frames (used, proposal wording) vs bottle-free frames only.
2. Use of the blue bottle and timed audio cues; acceptability of a ~10-24 % frame-level detection rate.
3. Durations: report measured visible time (1.1-6.0 s) instead of the nominal 0.5 / 1.5 s classes?
4. Decoder buffers (up to 3 images) outside the 8-image cap.
5. Optional generalisation set with a second object (needs a detector check first) and external datasets.

## 11. Next (Week 6)
`run_week6_replay.sh`: 16 test clips x P0/P1/P2(0.003121) x 3 repeats = 144 runs, then `event_metrics.py`.
