# Preserving Brief Events on Ray-Ban Meta Display: A Comparison of Lightweight Frame Scheduling Policies

CS 692 (Mobile Immersive Computing), George Mason University, Fall 2026.
Authors: **Samay Salveru** and **Pranav Goriparthi**. Supervisor: **Tingting Yao**.

An Android companion app for Ray-Ban Meta Display glasses. It receives the glasses' camera stream, decodes it, lets one of three **frame-scheduling policies** choose which frames reach a single bottle detector, logs the fate of every frame, and sends a "Recent sighting: bottle" card request to the glasses. The package also holds the replay and analysis tools, the weekly research reports, the shareable data and result tables, the final report and the final slides. The project started from Meta's Camera Access sample (Wearables Device Access Toolkit).

## What this package contains (one copy of each deliverable)
| Deliverable | Where |
|---|---|
| **Code** (Android app, build files, tests, Python tools) | `app/`, `build.gradle.kts`, `settings.gradle.kts`, `gradle/`, `gradlew`, `tools/` |
| **Datasets** (shareable: clip inventory with SHA-256, annotations, split, insertion plans, result tables) | `data/` (hash-verified export) and the same tables under `docs/week5-data/`, `docs/week6-data/`, `docs/week7-data/` that the scripts read |
| **README** | this file |
| **Final report** (PDF) and its editable IEEE LaTeX source | `report/Preserving_Brief_Events_RayBan_Meta_Display.pdf`, `report/source/` |
| **Final slides** (PPTX with speaker notes) | `slides/RayBan_Final_Presentation.pptx` |
| Research log (weekly reports, decisions, reproduction guides) | `docs/` |
| Number tracing | `docs/final/results_trace.csv` (headline numbers and their sources), `docs/final/data_map.csv` (which files each table and figure needs) |

## Research question
The glasses stream about 24 frames/s; the phone's detector analyses far fewer (about 3.3 frames/s in the recorded replays, about 9.7 frames/s in the live sessions). Which frames should the scheduler keep so that a brief appearance of a bottle is recognised in time? The study follows each sighting through three stages: **frame availability** (did a recognisable frame arrive in the first second?), **scheduler dispatch** (was it sent to the detector?) and **detection** (did the detector report the bottle within 1 s?). This shows what an average frame rate hides: the three policies processed frames at almost the same rate, yet detected the bottle in time in very different numbers of event-runs.

| Policy | Rule (as implemented in `app/src/main/java/com/meta/wearable/dat/externalsampleapps/cameraaccess/scheduling/`) |
|---|---|
| **P0** keep-latest | one pending slot; every new frame replaces it (`latest_replaced`) |
| **P1** FIFO of 3 | three pending slots in arrival order; when full the *new* frame is dropped (`queue_full`); oldest runs first |
| **P2** change-triggered | one protected slot + one latest-frame fallback; a frame whose 96x72 grey change score is **strictly above** the threshold takes the protected slot (kept until dispatched), every other frame replaces the fallback (`fallback_replaced`); when both slots are full dispatch alternates, protected first |

Fixed for all policies: EfficientDet-Lite0 (MediaPipe tasks-vision 0.10.26), class `bottle`, score >= 0.5, image mode, CPU, one detector worker, hardware HEVC decoding, 24 frames/s requested at 504x896, app-owned pixel memory capped at 8 images / 32 MiB.

**Experimental P2 threshold: 0.003121** (70th percentile of 6,052 scored development frames; `docs/week5-data/frozen_settings.json`), frozen before the held-out runs. The constant `DEFAULT_P2_THRESHOLD = 0.05` in `SchedulingPolicy.kt` is a temporary functional-test default that applies when no threshold is supplied. Replays pass the threshold explicitly (`tools/week6/run_week6.sh` reads it from `frozen_settings.json` and runs the test with `-e thresholds 0.003121`); live sessions use the text file `files/p2_threshold` (`echo 0.003121 > files/p2_threshold`; the app logs `threshold_source=file`). Saved run records that show 0.003121 was used: every P2 row of `docs/week6-data/test/per_run.csv` (48 of 48; also the 1000 ms cap, development and insertion runs), the per-run verification record `docs/week6-data/test/verify_test.json` (`passed: true`, 144 runs), and the live P2 sessions `docs/week7-data/live/s01-P2`, `s02-P2`, `s05-P2`.

## Reproduce the paper's main table (no phone, no raw data)
Requires only Python 3.9+ (standard library). From this folder:
```bash
python3 tools/final/reproduce_main_table.py
```
It reads the included result tables, re-derives the paired statistics with `tools/week7/paired_stats.py` (bootstrap, seed 692) and checks them against the saved file, checks the 0.003121 run records, compares everything with the table printed in the report, and prints **Table I**:

| Policy (the same 11 held-out event clips, each replayed 3 times) | Detected within 1 s | Detected at any time | Paired difference vs P0 [95% interval] | Events better / worse / tied |
|---|---|---|---|---|
| P0 keep-latest | 6/33 | 26/33 | reference | - |
| P1 FIFO of 3 | 1/33 | 26/33 | -0.15 [-0.30, -0.03] | 0 / 4 / 7 |
| P2 change-triggered | 7/33 | 24/33 | +0.03 [-0.12, +0.21] | 2 / 2 / 7 |

**24 clips versus 33 event-runs.** The 24 recorded clips (17,139 frames) are 8 development clips (5 events + 3 negative) and 16 held-out clips (11 events + 5 negative). Each policy was replayed on the same 11 held-out event clips three times each: 11 x 3 = **33 event-runs per policy** (99 over three policies). With the 5 negative clips the held-out replay has 16 x 3 x 3 = 144 runs. The 33 are repeats of 11 recordings, so the comparison is made on the 11 events. On time within 1 s: P0 6/33, P1 1/33, P2 7/33. **The study did not establish a difference between P0 and P2**; P1 was detected later than both.

Other checks (all use only included files):
```bash
python3 -I tools/final/trace_results.py docs/final/results_trace.csv   # 50 headline numbers recomputed from the result tables
python3 -I tools/final/crosscheck.py OUT.json                          # report/README/table consistency
python3 -I tools/final/make_table.py && python3 -I tools/final/make_figures.py   # comparison table and figures
python3 -I report/source/build_assets.py report/source                 # regenerate the report's tables and figure (needs matplotlib)
for d in week3 week4 week5 week6 week7 final; do (cd tools/$d && python3 -I -m unittest discover -p 'test_*.py'); done   # Python tests
```

## Build the app and run the unit tests
Requirements: JDK 17+ (21 used), Android SDK (compileSdk/targetSdk 36, minSdk 31); Gradle wrapper 8.14.1, Kotlin 2.2.21, Meta Wearables Device Access Toolkit `mwdat` 1.0.0 and MediaPipe tasks-vision 0.10.26 are pinned in `gradle/libs.versions.toml` and resolve from Google and Maven Central (no GitHub token needed). Create `local.properties` (it is git-ignored and not part of this package) with one line `sdk.dir=/path/to/Android/sdk`.
```bash
./gradlew testDebugUnitTest assembleDebug      # 112 JVM unit tests, debug APK
```
Python 3.13 with `numpy`, `matplotlib`, `Pillow`, `opencv-python` is needed only for the figure and insertion tools; `ffmpeg` with libx265 only for the insertion tools.

## What is included, and what rests on saved summaries
- **Included and recomputable here:** the clip inventory, annotations and split; per-event, per-run and per-clip result tables of the 144 held-out runs; the paired statistics; the failure classification; the insertion and live-session summaries. Table I, the stage counts, the frame accounting (delivered, offered, lost, processed, dropped), the paired analysis, the slow/fast-state split, the insertion tables and the live-session summaries are recomputed from these by `trace_results.py` (47 of 50 items; the other 3 are listed as saved outputs).
- **Rests on saved summaries:** the queue-wait medians (24.3 / 874.2 / 36.4 ms) come from `docs/week6-data/test/summary.csv`; the first-second slot-blocking counts of P2 (`docs/week7-data/p2_blocking.json`) and the agreement of the run-time detector with the offline reference (`docs/week7-data/failure_analysis/failure_summary.json`) are saved outputs of the raw analysis. Their inputs (frame-level ledgers, recordings, the offline reference) are private and are not in this package; they were not recomputed here and the report does not rely on the last two.
- **Not included (private):** the 24 glasses recordings, derived clips, photographs and raw replay logs (they show the wearer's surroundings; see `docs/final/data_access.md`). No credentials or `local.properties` are included.
- **Hardware-dependent, not re-run for this package:** the instrumented tests, the live sessions with the glasses, the 144 and 459 replays (`docs/week6-reproduce.md`, `docs/week7-reproduce.md`). A replay on another phone would give different timings.

## Run a live session (hardware)
1. Meta AI app: Developer Mode on; glasses connected.
2. Select the policy with marker files, then force-stop the app:
   ```bash
   A=com.meta.wearable.dat.externalsampleapps.cameraaccess
   adb shell am force-stop $A
   adb shell "run-as $A rm -f files/scheduler_policy_p1 files/scheduler_policy_p2"                              # P0
   adb shell "run-as $A touch files/scheduler_policy_p1"                                                        # P1
   adb shell "run-as $A touch files/scheduler_policy_p2; run-as $A sh -c 'echo 0.003121 > files/p2_threshold'"  # P2
   ```
3. Launch, tap Connect, Start Session and the preview. A card request is sent at most once per second when the detector reports a bottle. Per-frame logs: `files/frame_events/<policy>-session<N>-<ms>.jsonl`; `tools/week7/live_session.sh prepare|finish N` automates the nine-session script and runs the nine phone-side checks (`tools/week7/live_session_check.py`: ledger rows present, intended policy, unique frames, all finalised, dispatch times set, timestamps ordered, queue within capacity, every logged card request matches a processed frame with a detected bottle, no display error logged).

| Marker file | Effect |
|---|---|
| (none) | P0 |
| `scheduler_policy_p1` / `scheduler_policy_p2` | P1 / P2 |
| `p2_threshold` | P2 threshold in [0, 1] |
| `log_change_score` | also log the change score for P0 and P1 |
| `record_clip` | record the compressed stream with callback timing to `files/clips/` |
| `detector_decoder_sw` | software HEVC decoder (hardware is the default) |

## Limitations
Eleven distinct events from two recording sessions, one wearer, one room, one bottle, one phone; repeats are not independent. Natural events lasted 1.67-5.95 s, so sub-second behaviour rests on inserted pictures, which are not natural appearances. Inference speed switched between a slow state (median 239 ms in 130 runs) and a faster state (116 ms in 14 runs) during the held-out run. No energy or thermal measurements were made.

## Contributions
All 87 commits of the project repository are under one GitHub account and the weekly reports do not name who did what, so this package does not attribute components to individual team members. Both authors are named on the report and the slides.

## Licence and attribution
Derived from Meta's Camera Access sample; `LICENSE` and `NOTICE` are Meta's Wearables Device Access Toolkit terms and third-party notices and apply to the toolkit and the sample code. The course project code and documents carry no separate licence.
