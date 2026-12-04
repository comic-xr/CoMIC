# Week 6: how to reproduce the P0 / P1 / P2 comparison

All commands run from the repository root on the Mac. Glasses are not needed: the recorded clips are replayed on the
Pixel at their recorded arrival timing. Paths outside git: `~/Downloads/week5_work/` (Week 5 clips and offline
reference) and `~/Downloads/week6_work/` (Week 6 replay logs). Both are also in the shared dataset
(`Dataset_Week_5.zip`: `7_Raw_recordings/` = clips, `8_Detector_results/` = offline reference).

## 1. Prerequisites
- Pixel 10a with USB debugging, `adb devices` shows it as `device`; the 24 clips under the app's `files/clips/`
  (copied there when they were recorded; to restore from the dataset:
  `adb push <clip_dir> /data/local/tmp/` then `adb shell run-as com.meta.wearable.dat.externalsampleapps.cameraaccess cp -r /data/local/tmp/<clip_id> files/clips/`;
  this restore path was not needed in Week 6 and is untested). Check with `sha256sum` against
  `docs/week6-data/dataset_inventory.csv`.
- JDK 21 (Android Studio JBR), Android SDK, Python 3.13 with matplotlib (figures only).

## 2. Build and verify
```bash
./gradlew testDebugUnitTest assembleDebug assembleDebugAndroidTest
for d in week3 week4 week5 week6; do (cd tools/$d && python3 -m unittest discover -p 'test_*.py'); done
```
`bash tools/week6/run_week6.sh dev --build` runs the JVM tests, builds and installs both APKs (`install -r` keeps the
recorded clips) and then the development dry run.

## 3. Check the dataset and the frozen configuration
```bash
W5=~/Downloads/week5_work
python3 -I tools/week6/dataset_inventory.py docs/week5-data/clips_log.csv docs/week5-data/split.json \
  docs/week6-data/annotations_frame_exact.csv docs/week6-data/corrections_frame_exact.csv \
  $W5/clips $W5/phone/reference_all --csv docs/week6-data/dataset_inventory.csv --json docs/week6-data/dataset_inventory.json
cat docs/week5-data/frozen_settings.json          # p2_threshold 0.003121 (P70, development clips only)
adb shell run-as com.meta.wearable.dat.externalsampleapps.cameraaccess cat files/p2_threshold
python3 -I tools/week6/make_manifest.py . docs/week6-data/experiment_manifest.json   # only before a NEW held-out run
```
The runner reads the threshold and the split from the tracked files; nothing is typed by hand.

## 4. Replays on the phone
```bash
bash tools/week6/run_week6.sh dev    # 8 development clips x P0/P1/P2 x 1 = 24 runs, ~14 min
bash tools/week6/run_week6.sh test   # 16 test clips x P0/P1/P2 x 3 = 144 runs, ~85 min, shuffled order (seed 692)
```
If a run is interrupted (cable, phone restart), run the same command again: completed runs (with `stats.json`) are
kept, the partial one is deleted and redone, the order stays the planned one. Progress:
`adb logcat -s Week5ReplayTest:I`. Results are pulled to `~/Downloads/week6_work/phone/week6_<dev|test>/`, one folder per
clip and run (`P0-r1`, `P1-r2`, `P2-t0.003121-r3`, ...) with `frame_events/*.jsonl` (one row per frame), `run-*.json` and
`stats.json`; the run order is in `plan.txt`.

## 5. Metrics, tables and figures
```bash
W=~/Downloads/week6_work; W5=~/Downloads/week5_work
python3 -I tools/week6/week6_metrics.py docs/week6-data/annotations_frame_exact.csv $W5/clips $W/phone/week6_test \
  docs/week6-data/test --reference $W5/phone/reference_all --expect-runs 48
python3 -I tools/week6/plot_week6.py docs/week6-data/test/week6_metrics.json docs/week6-data/test/figures
```
Independent raw-log verification (configuration per run, fresh scheduler, accounting, timestamp order, run matrix,
calibration leakage, metrics vs raw rows):
```bash
python3 -I tools/week6/verify_runs.py $W/phone/week6_test docs/week5-data/split.json docs/week5-data/frozen_settings.json \
  --set test --calib $W5/phone/calib_dev --calib $W5/phone/score_dev --metrics docs/week6-data/test/week6_metrics.json \
  --json docs/week6-data/test/verify_test.json
```
`--expect-runs 48` makes the metrics script fail unless each policy has exactly 48 complete runs. Outputs:
`week6_metrics.json` (everything), `summary.csv` (one row per policy), `per_run.csv`, `per_event.csv`,
`per_clip.csv` (paired clip x policy table), and `figures/fig1..fig6`. Definitions are in the docstrings of
`tools/week5/event_metrics.py` (unchanged from Week 5) and `tools/week6/week6_metrics.py`.

## 6. What identifies a result
Run folder name = clip id + policy + threshold + repeat; every `stats.json` carries `git_commit` (APK build) and its
position in the shuffled order; `docs/week6-data/experiment_manifest.json` holds the threshold, detector model hash,
annotation-file hash, dataset hash, split, device and timing/matching rules frozen before the held-out runs.
