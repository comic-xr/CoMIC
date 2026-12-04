# Week 7: how to reproduce the supplementary analyses and the image-insertion pilot

Run from the repository root on the Mac. Raw logs are outside git: `~/Downloads/week5_work/` (clips, offline reference),
`~/Downloads/week6_work/phone/week6_test` (Week 6 held-out replays), `~/Downloads/week7_work/` (Week 7 runs and generated clips).
Week 6 steps are in `docs/week6-reproduce.md`; nothing here modifies Week 6 data.

## 1. Tests and build (no phone)
```bash
for d in week3 week4 week5 week6 week7; do (cd tools/$d && python3 -I -m unittest discover -p 'test_*.py' 2>&1 | grep -E '^(Ran|OK|FAILED)'); done
./gradlew --console=plain testDebugUnitTest assembleDebug assembleDebugAndroidTest      # JDK 21; JVM tests
```

## 2. T3: independent recomputation and paired per-clip table (no phone)
```bash
W6=~/Downloads/week6_work/phone/week6_test; W5=~/Downloads/week5_work
python3 -I tools/week7/paired_clip_report.py docs/week6-data/annotations_frame_exact.csv $W5/clips $W6 $W5/phone/reference_all \
  docs/week7-data/paired_clip --published-csv docs/week6-data/test/per_event.csv        # expect: rows compared 99 mismatches 0
python3 -I tools/week7/paired_stats.py docs/week6-data/test/per_event.csv docs/week7-data/paired_stats_week6.json
```

## 3. T2: failure classification and timelines (no phone)
```bash
python3 -I tools/week7/failure_classify.py docs/week6-data/annotations_frame_exact.csv $W5/clips $W6 $W5/phone/reference_all docs/week7-data/failure_analysis
python3 -I tools/week7/representative_cases.py docs/week6-data/annotations_frame_exact.csv $W5/clips $W6 $W5/phone/reference_all \
  docs/week7-data/failure_analysis/representative_cases.md live-1793252077256:P2:1 live-1793315581044:P0:1 live-1793315581044:P2:1 \
  live-1793315383314:P0:1 live-1793251332461:P1:1 live-1793251471408:P0:1 live-1793251471408:P2:1 live-1793251579538:P0:3
python3 -I tools/week7/plot_failure_timelines.py docs/week6-data/annotations_frame_exact.csv $W5/clips $W6 $W5/phone/reference_all \
  docs/week7-data/failure_analysis/figures/timelines_representative.png "live-1793252077256:P2:1:A. ..." "live-1793315581044:P0:1:B. ..."
```

## 4. T1: image-insertion pilot (generate and validate on the Mac; replays need the unlocked phone)
Needs ffmpeg/ffprobe (tested with ffmpeg 8.1, libx265), Python with numpy, Pillow, opencv.
```bash
W7=~/Downloads/week7_work; mkdir -p $W7/insertion_clips
python3 -I tools/week7/insert_event.py build    docs/week7-data/insertion/plan.json $W7/insertion_clips docs/week7-data/insertion/meta
python3 -I tools/week7/insert_event.py validate docs/week7-data/insertion/plan.json $W7/insertion_clips docs/week7-data/insertion/meta docs/week7-data/insertion/validation.json
python3 -I tools/week7/insertion_annotations.py docs/week7-data/insertion/plan.json docs/week7-data/insertion/meta docs/week7-data/insertion
python3 -I tools/week7/change_score_host.py edit-table docs/week7-data/insertion/meta $W7/insertion_clips docs/week7-data/insertion/host_change_scores.csv
python3 -I tools/week7/insert_event.py preview  docs/week7-data/insertion/plan.json /tmp/stills.png     # look at the stills and the box
```
On the phone (unlock it once after any reboot, otherwise `run-as` cannot read app storage):
```bash
bash tools/week7/run_insertion.sh push                 # clips -> files/clips_insertion (never files/clips)
bash tools/week7/run_insertion.sh reference            # offline reference on a subset (about 15 min)
bash tools/week7/run_insertion.sh replay 3             # 51 clips x P0,P1,P2 x 3 = 459 runs, shuffle seed 692, resumable
python3 -I tools/week6/week6_metrics.py docs/week7-data/insertion/annotations_insertion.csv $W7/insertion_clips \
  $W7/phone/week7_insertion_pilot docs/week7-data/insertion/pilot_metrics
python3 -I tools/week7/insertion_analysis.py docs/week7-data/insertion/pilot_metrics $W7/phone/week7_insertion_pilot docs/week7-data/insertion docs/week7-data/insertion/pilot_analysis
```
Using a real photograph instead of the stand-in stills: copy `docs/week7-data/insertion/plan.json` to a new plan, replace the two
`sources` entries by `{"image": "~/Downloads/week7_work/photos/bottle.jpg", "box": [l, t, r, b]}` (and `control.jpg`), run `preview`
to check the box, then build under a new `dataset` name. See `docs/week7-insertion-dataset.md`.

### 4b. T1b: photograph version (after the two photographs exist)
```bash
bash tools/week7/pull_photos.sh                      # photos shared from the app preview -> $W7/photos/raw/ ; copy the two chosen files to $W7/photos/bottle.jpg and control.jpg
python3 -I tools/week7/photo_plan.py make docs/week7-data/insertion/plan.json $W7/photos/bottle.jpg $W7/photos/control.jpg docs/week7-data/photo/plan_photo.json
python3 -I tools/week7/insert_event.py preview docs/week7-data/photo/plan_photo.json /tmp/photo_preview.png   # LOOK at the box; photo_plan.py refuses if the camera moved
python3 -I tools/week7/insert_event.py build    docs/week7-data/photo/plan_photo.json $W7/photo_clips docs/week7-data/photo/meta
python3 -I tools/week7/insert_event.py validate docs/week7-data/photo/plan_photo.json $W7/photo_clips docs/week7-data/photo/meta docs/week7-data/photo/validation.json
python3 -I tools/week7/insertion_annotations.py docs/week7-data/photo/plan_photo.json docs/week7-data/photo/meta docs/week7-data/photo
INS_VARIANT=photo bash tools/week7/run_insertion.sh push && INS_VARIANT=photo bash tools/week7/run_insertion.sh reference && INS_VARIANT=photo bash tools/week7/run_insertion.sh replay 3
python3 -I tools/week6/week6_metrics.py docs/week7-data/photo/annotations_insertion.csv $W7/photo_clips $W7/phone/week7_photo_pilot docs/week7-data/photo/pilot_metrics
python3 -I tools/week7/insertion_analysis.py docs/week7-data/photo/pilot_metrics $W7/phone/week7_photo_pilot docs/week7-data/photo docs/week7-data/photo/pilot_analysis
```
(Photographs themselves stay out of git. `INS_VARIANT=photo` sends the clips to `files/clips_photo`, never to `files/clips`.)

## 4c. Dataset package (no phone)
```bash
python3 -I tools/week7/package_dataset.py build ~/Downloads/week7_work/dataset_package     # add --include-original-clips to ship the 24 recordings too (privacy: your decision)
python3 -I tools/week7/package_dataset.py verify ~/Downloads/week7_work/dataset_package
```
Dataset card: `docs/week7-dataset-card.md` (also the package README).

## 4d. Reproduction from a fresh clone (done 2026-11-12)
A `git clone -b research/week7` of this repository into an empty folder reproduces, with the raw logs in `~/Downloads/week5_work` and `week6_work`: all 80 Python tests pass; `paired_clip_report.py` and `failure_classify.py`
produce files byte-identical to the committed ones (`cmp`); `./gradlew testDebugUnitTest` passes 112 JVM tests (24 tasks executed); `package_dataset.py build` + `verify` gives 164 files OK.
It does not cover the phone steps (they need the device).

## 5. T4: live trial cue sheet (no phone)
```bash
python3 -I tools/week7/live_trial_plan.py plan docs/week7-data/live_trial_cue_sheet.csv && python3 -I tools/week7/live_trial_plan.py check docs/week7-data/live_trial_cue_sheet.csv
```
One live session (the wearer starts and stops the stream; the script sets the policy markers from the cue sheet, saves logcat, pulls the new ledger and checks it):
```bash
bash tools/week7/live_session.sh prepare 1     # policy and cues of session 1 from the sheet; force-stops the app, clears logcat, opens the app
# wearer: Connect, start the stream, follow the cues for 120 s, stop the stream
bash tools/week7/live_session.sh finish 1      # -> $W7/live/s01-P2/{logcat.txt, ledger/, check.txt, check.json, analyze.txt, stats.txt}
```
`finish` ends with `SESSION COMPLETE` only if the ledger invariants and the display chain pass (`tools/week7/live_session_check.py`).

## 6. Known tooling issues found in Week 7
- `tools/week5/clip_tool.py frames` (Week 5 labelling helper) maps decoded images to clip frames with ffmpeg's `showinfo` `pos` field,
  which ffmpeg >= 7 no longer prints; with ffmpeg 8.1 it fails. `insert_event.py` and `change_score_host.py` use `ffprobe -show_frames`
  (`pkt_pos`) instead. The Week 5 labels were made earlier and are not affected.
- libavcodec cannot decode about one third of the frames of every SDK recording (missing references: transport losses); the phone's
  hardware decoder outputs them. Generated clips therefore use only contiguous segments that decode cleanly.
