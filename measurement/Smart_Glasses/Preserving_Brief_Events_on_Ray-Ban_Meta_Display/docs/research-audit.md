# Research audit, Weeks 1-6

Audit date 2026-11-05, branch `research/week7` (base `main` = `8a3389f`, Week 6). Method: code read in this session
(schedulers, ledger, replay driver, P2 change score, pixel budget), unit tests and builds rerun, Week 6 results recomputed
from the raw replay logs, dataset hashes rechecked. A claim is **verified** only if I reproduced it or read the code that
implements it in this session. Hardware claims from Weeks 1-4 that rest on one-off sessions with the glasses cannot be
re-observed from the repository; for those I only check that the report states the evidence and that the evidence class is
not overstated.

## Status table

| Week | Claim | Evidence checked in this audit | Problems found | Status |
|---|---|---|---|---|
| 1 SDK + hardware | SDK sample builds, glasses connect, camera stream | Git history begins 2026-10-07 with the imported Meta sample (`fae0777`); no Week 1 report exists in the repo; the Week 2 report and later live sessions show the stream, registration and display working | No Week 1 document, so SDK/setup limits (resolution switch 504x896 -> 360x640 mid-session, `Session ended by device` at start) are only recorded later (Week 3 report sec. 17, Week 4 sec. 5.6) | Partially verified (by later evidence, no Week 1 record) |
| 2 Detector + P0 | EfficientDet-Lite0, bounded P0, hardware decoder, display card | `KeepLatestScheduler`/`FrameScheduler.kt` read; `BottleDetector.kt` unchanged since Week 2 (`git log --follow`: 2 commits, Oct 7); Week 2 report lists device runs (22,327 inputs = outputs soak, 0 lost) | `DetectorFrameIntegrityMockTest` intermittent (17/19, documented); no uninterrupted live detection -> notifier -> glasses card observed (Week 2 report, Display validation); no pixel-integrity reference for live frames | Complete with limitations |
| 3 P1 + replay | FIFO capacity 3, ledger, deterministic replay, P0/P1 comparison | `BoundedFifoScheduler.kt`, `FrameLedger.kt` read; JVM suite passes (109 now); Week 3 sec. 8 and 16 results are SIMULATION and COCO still-image workload, labelled as such; live P1 session (sec. 17): 1714 frames, 550 queue_full | FIFO latency increase is real and is explained by queueing (confirmed again in Week 6: P1 queue wait median 874 ms ~ 3 x 291 ms service time) | Complete with limitations |
| 4 P2 | 96x72 grayscale change score, protected + fallback slot, alternation, bounded memory, glasses run | `ChangeTriggeredScheduler.kt`, `ChangeScorer.kt`, `LumaThumbnail.kt` (96x72 area average, stretched), `PixelBudget.kt` (8 images / 32 MiB) read; `SchedulingPolicy.kt` pool = capacity + 3; scheduler tests pass; Week 4 live run on glasses (6,137 frames, analyzer 13/13) | Head-turn segments produced the densest protected admissions in the live session (Week 4 finding); Week 6 confirms (head_turn 46.7/min vs stationary 69.6/min measured on clips, see research-progress R004) | Complete with limitations |
| 5 Dataset + calibration | 24 clips (16 pos, 8 neg), split 8 dev / 16 test by session, P70/P85/P95 on dev only, frozen threshold | `tools/week6/dataset_inventory.py` rerun: 24/24 OK, 17,139 frames, 16 pos, 8 neg, dev = S2 (5 pos), test = S1+S3 (11 pos), identical to the committed inventory; `frozen_settings.json` 0.003121 (P70), phone `files/p2_threshold` read back 0.003121; offline reference 15/16 events detected, 11/16 on time (Week 5 report) | Intended 0.5 s / 1.5 s events were visible 1.7-5.9 s; v1 labels were corrected to frame-exact labels in Week 6 (`docs/week6-data/annotations_frame_exact.csv`); threshold sensitivity among P70/P85/P95 is tiny (R006); dev set has only 5 positive events | Complete with limitations |
| 6 Held-out evaluation | 144 runs, tables, 6 figures, 108 JVM + 46 Python tests, clean build, docs | Reproduced: `week6_metrics.py` output (5 files) is byte-identical to the committed `docs/week6-data/test/*`; `verify_runs.py` passes 144/144 (2 warnings); raw row counts recounted independently (P0 4750 processed / 27264 dropped, P1 5142 / 26906, P2 5140 / 26549 = report); Python tests rerun 11 + 5 + 11 + 19 = 46 OK; JVM 108 at Week 6, 109 now; clean build rerun SUCCESSFUL | Held-out runs and the build were not executed again from scratch (replays take ~85 min); one commit hash (`db36b96`) for all runs; the 2 ledger-race warnings (fixed on this branch, R003); replay compute is ~4x slower than live (R007, see research-progress) | Complete with limitations |

## Claims in the Week 6 report that I re-derived

| Claim | Recomputed from | Result |
|---|---|---|
| On time P0 6/33, P1 1/33, P2 7/33 | `per_event.csv` (regenerated into a scratch folder from the raw logs) | matches |
| 144/144 runs, one commit, matrix complete | `verify_runs.py` | passes |
| Processed / dropped per policy | raw `frame_events/*.jsonl` row counts, independent script | matches |
| Dataset identity | `dataset_inventory.py` | identical CSV |
| Phone threshold 0.003121 | `adb run-as ... cat files/p2_threshold` | 0.003121 |
| "P2 and P0 not distinguishable" | event-level paired test (`docs/week7-data/paired_stats_week6.json`) | 2 events better, 2 worse, 7 tied; sign test p = 1.0; bootstrap CI of the mean difference [-0.12, +0.21] |
| "P1 worst" | same | P1 worse than P0 on 4 events, better on 0; sign test p = 0.125; bootstrap CI of the difference [-0.30, -0.03] (event-level n = 11, so suggestive, not conclusive) |

## What the audit could not verify
- Weeks 1-4 glasses sessions (no raw logs in the repo by design; reports quote them).
- Any property of live behaviour under P2 that is not in the Week 4 session.
- Physical display latency (no instrument for it exists in the project).
- GitHub issues / pull requests: `gh issue list` returns none; no PRs were used (all work is on `main`).
