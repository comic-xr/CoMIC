# Week 6 execution checklist and log

Status values: NOT STARTED / IN PROGRESS / PASSED / BLOCKED / FAILED. Times are local (EST, UTC-5), 2026-11-03.
Large outputs live outside git in `~/Downloads/week6_work/` (raw replay logs, 68 MB) and are summarised in
`docs/week6-data/`.

| Phase | Status | Evidence |
|---|---|---|
| 1 Repository and environment | PASSED | branch `main`, local = origin = a180e4d at start; tree clean; Pixel 10a (Android 16, CP1A.260305.018) on adb; JDK 21; Python 3.13.5; 89 GB free on the phone |
| 2 Schedulers and detector | PASSED | code inspected (report sec. 2); no change to `app/src/main` since Week 5 (`git diff a180e4d`) |
| 3 Dataset integrity and split | PASSED | `dataset_inventory.csv`: 24/24 OK; phone = Mac (sha256 24/24), before and after the runs |
| 4 P2 threshold | PASSED | Case B: P70 = 0.003121 (no documented approval of P95); manifest frozen 17:06:38 |
| 5 Replay timing and metrics | PASSED | `week6_metrics.py` reproduces Week 5 dev numbers exactly; metric + verifier unit tests pass |
| 6 Development dry run | PASSED | 24/24 runs, independent verification passed (`docs/week6-data/dev/verify_dev.json`) |
| 7 Held-out runs (144) | PASSED | 48 + 48 + 48 runs, 0 failed attempts, 0 retries; 17:06-18:16 |
| 8 Analysis | PASSED | `docs/week6-data/test/` |
| 9 Figures | PASSED | `docs/week6-data/test/figures/` (fig1-fig6), totals asserted against the summary |
| 10 QA | PASSED | `verify_test.json` passed (2 warnings: ledger race, report sec. 5.1); dataset, labels, threshold unchanged |
| 11 Report | PASSED | `docs/week6-report.md`, `docs/week6-reproduce.md`, README |
| 12 Git | see report / final note | commit as krxa14, push, local == origin/main |

## Log
- 16:49 dev dry run started; build + JVM tests + install of commit db36b96 (resumable replay driver) at 16:51.
- 17:04 dev dry run finished, 24/24 runs. Checked: 2-36 frames per run never reach the scheduler. Logcat session
  summaries show codec outputs = frames delivered, pool_drops 0, suspect 0, codec drops 0: the images are replaced at
  the shared ImageReader ingress while the ingest thread is busy (P2 also computes the change score there, so it
  loses more: dev mean per run 26.8 P2 vs 13.1 P0 / 14.5 P1). Shared pipeline behaviour, not changed; reported as
  `lost_before_scheduler`. Replay lateness: max 28 ms, 0-6 frames > 10 ms late per run.
- 17:06 experiment manifest frozen (`docs/week6-data/experiment_manifest.json`); held-out run started (144 runs).
- 17:07 metric field `lost_before_scheduler` added (accounting only, no definition changed) before any test result.
- 17:19 analysis fields `first_event_inference_ms`, `event_frames_from_protected` added, before any test result.
- 18:16 instrumentation OK (1 test), 144/144 runs pulled.
- 18:18 `verify_runs.py`: 2 runs with one processed row lacking `dispatch_ns`; traced to the FrameScheduler/FrameLedger
  event-ordering race (logging only); verifier reports such rows as warnings. All other checks pass.
- 18:20 analysis fields `miss_cause` and P2 protected admissions per minute by clip type added AFTER reading the test
  results (attribution only; the on-time, preservation, latency and false-report definitions are unchanged).
- Final checks: dataset inventory identical to the pre-run inventory; phone clip hashes 24/24 unchanged; phone
  `p2_threshold` 0.003121; annotations file unchanged.
