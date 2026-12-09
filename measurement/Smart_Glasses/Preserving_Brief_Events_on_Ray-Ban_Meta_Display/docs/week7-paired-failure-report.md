# Week 7: paired per-clip results (T3) and failure classification (T2)

Supervisor requests T2 and T3. Everything here is computed from the raw Week 6 held-out replay logs (`~/Downloads/week6_work/phone/week6_test`, 144 runs, outside git) and the Week 5 all-frame offline reference (`~/Downloads/week5_work/phone/reference_all`). Week 6 results are unchanged; this is analysis only. Reproduce with `docs/week7-reproduce.md`.

## 1. Independent verification of the Week 6 totals (T3)
`tools/week7/paired_clip_report.py` re-implements the Week 6 definitions from the raw frame-event rows without importing `tools/week5/event_metrics.py` or `tools/week6/week6_metrics.py`.

| Metric | P0 | P1 | P2 | Published (Week 6) |
|---|---:|---:|---:|---|
| On-time event-runs | 6/33 (18.2 %) | 1/33 (3.0 %) | 7/33 (21.2 %) | 6, 1, 7 |
| Detected at any time | 26/33 (78.8 %) | 26/33 (78.8 %) | 24/33 (72.7 %) | 26, 26, 24 |
| Preserved (>= 1 event frame inferred) | 33/33 | 33/33 | 33/33 | 33, 33, 33 |

All 99 event-runs were compared field by field with `docs/week6-data/test/per_event.csv`: **0 mismatches** (on_time, detected, preserved, and response time within 0.15 ms). Changing the replay-origin estimator (median of callback offsets vs the first event frame's own callback time) changes no on-time count (6/1/7 either way). The unit of analysis is the **11 unique positive events**; each was replayed 3 times per policy (33 event-runs). Repeats of one recording are not independent events.

## 2. Paired per-event table (T3)
On-time and detected strings give the outcome of repeats 1, 2, 3 (1 = yes). "Offline first 1 s" = frames inside the 1 s deadline window that the all-frame offline detector reference recognised / frames in the window (the ceiling for any scheduler). Duration class is the Week 5 target; actual visible times are 1.7-5.9 s.

| # | Clip | View | Class s | Offline first 1 s | Offline whole event | On time P0 | P1 | P2 | Detected P0 | P1 | P2 | P2-P0 on time | P2-P0 detected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | …251332461 | stationary | 0.5 | 4/22 | 14/60 | 010 | 000 | 010 | 111 | 111 | 111 | 0 | 0 |
| 2 | …251471408 | stationary | 0.5 | 8/25 | 26/60 | 101 | 100 | 010 | 111 | 111 | 111 | -1 | 0 |
| 3 | …251579538 | stationary | 1.5 | 14/25 | 75/97 | 101 | 000 | 100 | 111 | 111 | 111 | -1 | 0 |
| 4 | …251760849 | head turn | 1.5 | 0/24 | 6/65 | 000 | 000 | 000 | 001 | 101 | 111 | 0 | 2 |
| 5 | …251969317 | head turn | 1.5 | 0/24 | 2/144 | 000 | 000 | 000 | 011 | 100 | 010 | 0 | -1 |
| 6 | …252077256 | head turn | 0.5 | 0/26 | 0/56 | 000 | 000 | 000 | 000 | 000 | 000 | 0 | 0 |
| 7 | …315383314 | stationary | 0.5 | 13/25 | 32/53 | 000 | 000 | 000 | 111 | 111 | 111 | 0 | 0 |
| 8 | …315581044 | stationary | 1.5 | 3/27 | 8/81 | 000 | 000 | 110 | 111 | 111 | 110 | 2 | -1 |
| 9 | …315787325 | stationary | 1.5 | 10/26 | 35/75 | 000 | 000 | 010 | 111 | 111 | 111 | 1 | 0 |
| 10 | …316519085 | head turn | 1.5 | 1/25 | 4/41 | 100 | 000 | 100 | 111 | 110 | 100 | 0 | -2 |
| 11 | …316666124 | head turn | 0.5 | 0/25 | 8/70 | 000 | 000 | 000 | 011 | 111 | 110 | 0 | 0 |

Source: `docs/week7-data/paired_clip/per_event_paired.csv` (per-repeat first-detection times in the `*_response_ms_by_repeat` columns), `per_event_run.csv` (99 rows).

Findings:
- **Four events (4, 5, 6, 11) have no frame inside the 1 s window that the offline detector recognises.** No scheduler can be on time for them; the on-time ceiling is 7/11 events. Event 6 is never recognised at all.
- **The P0/P2 on-time difference (+1 event-run) comes from four events.** P2-only on time: event 8 (…315581044) repeats 1 and 2, event 9 (…315787325) repeat 2, event 2 (…251471408) repeat 2. P0-only on time: event 2 repeats 1 and 3, event 3 (…251579538) repeat 3. Net 4 - 3 = +1 for P2. Event-level paired difference P2 - P0 = +0.03 (events better 2: events 8 and 9; worse 2: events 2 and 3; tied 7; sign test p = 1.0; `paired_stats_week6.json`).
- **No event is on time in all three repeats under any policy.** Events on time in >= 1 repeat: P0 4 (2 in one repeat, 2 in two), P1 1, P2 6 (5 in one repeat, 1 in two). The on-time counts are therefore largely a lottery over which frames happened to be dispatched in a given run.
- **P2 detects fewer events overall (24 vs 26) because of four events:** event 4 P2 +2 (111 vs 001), event 5 -1, event 8 -1, event 10 -2; event 11 equal. Net -2. This is the pattern of detection of later event frames, not of the one-second deadline.
- **One additional on-time event-run does not show P2 is better.** The event-level confidence interval for P2 - P0 on-time is -0.12 to +0.21; the 3 repeats of one recording are not independent; and see section 3 (compute state).

## 3. Confounders checked (T3)
Source: `docs/week7-data/paired_clip/confounders.json`, `run_context.csv` (144 rows).

| Quantity | P0 | P1 | P2 |
|---|---:|---:|---:|
| Frames delivered by the replay (identical input) | 32,595 | 32,595 | 32,595 |
| Offered to the scheduler | 32,014 | 32,048 | 31,689 |
| Lost before the scheduler (image ingress; cause of the P2 excess not established, see `tools/final/ingress_loss_analysis.py`) | 581 (1.78 %) | 547 (1.68 %) | **906 (2.78 %)** |
| Frames processed (inferred) | 4,750 | 5,142 | 5,140 |
| Median of run-median inference ms | 238.7 | 238.6 | 238.2 |
| Runs in the fast compute state (>= 30 % of inferences < 150 ms) | 3 | 5 | 6 |
| Event-runs in the fast state / on time | 2 / 0 | 5 / 1 | 6 / 3 |
| Mean run order (shuffled, seed 692) | 69.8 | 69.6 | **75.1** |
| Max replay lateness (ms) | 15.0 | 29.3 | 28.7 |

- **Unequal scheduler inputs:** the replay delivered identical frames to every policy, but P2 lost 906 frames before its scheduler versus 581/547 for P0/P1 (about 1 percentage point more). The cause is not established; the P2 change-feature cost (median 5.8 ms per frame) is a candidate. Frames that arrived in the first second after onset are equal across policies (about 24 per event-run), so this does not explain the event results by itself.
- **Compute state:** 14 of 144 runs ran at 60-80 ms per inference (run order 75-88). P2 had 6 of them, P0 3. Among slow-state event-runs: P0 6/31, P1 0/28, P2 4/27. Three of P2's seven on-time event-runs were in the fast episode (events 8 and 9 repeat 2, event 2 repeat 2). In slow-state runs P0 is ahead of P2 by 2 event-runs.
- **Replay timing:** max lateness 29 ms on any run, no policy-dependent pattern.
- The simplest reading: with 33 event-runs and a bimodal compute state, the 6 vs 7 difference is not distinguishable from noise.

## 4. Failure classification against the offline reference (T2)
`tools/week7/failure_classify.py`; output `docs/week7-data/failure_analysis/failure_classification.csv` (99 rows) and `failure_summary.json`.

Four questions per event-run, answered from the logs: (1) was a recognisable frame (offline detector hit) available in the 1 s window; (2) was one dispatched to inference in this run; (3) did the runtime detector report it; (4) did the result arrive by the deadline.

| Class (first matching rule) | P0 | P1 | P2 |
|---|---:|---:|---:|
| Successful on-time detection | 6 | 1 | 7 |
| Detector limitation (no recognisable frame in the window) | 12 | 12 | 12 |
| Scheduler-selection miss (recognisable frame existed, none dispatched) | 8 | 7 | 6 |
| Late detection (recognisable frame dispatched and detected, result after 1 s) | 7 | 13 | 8 |
| Reference/runtime mismatch | 0 | 0 | 0 |
| Uncertain (reference rows missing) | 0 | 0 | 0 |
| Total | 33 | 33 | 33 |

- The 12 detector-limitation event-runs per policy are the same four events (4, 5, 6, 11) x 3 repeats.
- **Selection:** in the 21 event-runs per policy with at least one recognisable frame in the window, the share of recognisable frames dispatched was P0 19/159 (12 %), P1 25/159 (16 %), P2 25/159 (16 %), against all frames in the window dispatched at 14.5 %, 16.0 % and 17.3 %. The enrichment ratio (recognisable-frame rate / all-frame rate) is 0.83 (P0), 0.98 (P1), 0.91 (P2). **No policy, including P2, preferentially dispatches the frames the detector can recognise;** the dispatch of a recognisable frame is close to a random draw. This is a measurement of selection, not a causal proof.
- **Reference/runtime agreement:** on all 15,011 processed frames of the 144 held-out runs that have a reference row, the runtime verdict equals the offline reference verdict (289 detected in both, 14,722 not detected in both, 0 disagreements) and the confidences are identical to the reference's 6-digit precision (median and max absolute difference 0.0). 21 processed rows have no reference row (the decoder did not output those frames in the reference run) and are excluded.
- **What was and was not verified about reference vs replay:** frame identity is matched on `pts_us` (unique per frame); pixel identity cannot be checked directly because the Week 6 logs store no pixel hashes, but identical verdicts and scores on 15,011 frames are consistent with identical decoded pixels and preprocessing; detector configuration is identical in the manifests (EfficientDet-Lite0, bottle, 0.5, IMAGE, CPU/XNNPACK, 1 worker); the reference (Week 5) ran on commit `6ce86e7` and Week 6 on `db36b96` and `git diff 6ce86e7 db36b96 -- app/src/main` is empty, so no app source changed between them.

Frame-level evidence for representative cases: `docs/week7-data/failure_analysis/representative_cases.md` (exact clip IDs, reference indices, pts, arrival/start/result times). Figure: `docs/week7-data/failure_analysis/figures/timelines_representative.png` (A detector limitation, B scheduler-selection miss and C the same event on time under P2, D late detection, E P1 FIFO).

| Case | Event-run | Class | Evidence |
|---|---|---|---|
| A | …252077256 P2 r1 (head turn, event 6) | detector limitation | 0 of 56 event frames recognised offline; 11 inferences in the first second, all negative (runtime = reference) |
| B | …315581044 P0 r1 (event 8) | scheduler-selection miss | recognisable frames idx 709, 710, 721 arrived at 213, 269, 701 ms; all dropped (`latest_replaced`); first correct detection idx 754 at 2295 ms |
| C | …315581044 P2 r1 (same event) | on time | a recognisable frame was dispatched (response 613 ms) |
| D | …315383314 P0 r1 (event 7) | late detection | recognisable frames dispatched; first positive result 1112 ms after onset |
| E | …251332461 P1 r1 (event 1) | scheduler-selection miss | 4 recognisable frames dropped (`queue_full`); the FIFO served older frames first (first positive result 2445 ms) |
| F | …251471408 P0 r1 vs P2 r1 (event 2) | P0 on time, P2 selection miss | same event, same policy pair reversed in repeat 2 (P2 on time) |

## 5. What this does and does not show
- Measured: the Week 6 totals reproduce exactly; the P2 advantage of one event-run is within noise and is made of 4 P2-only and 3 P0-only on-time event-runs, 3 of the P2-only ones in a fast-compute episode; no event is on time in all repeats; 4 of 11 events cannot be on time because the detector does not recognise the bottle in the first second; the three policies do not preferentially dispatch recognisable frames; the runtime detector reproduces the offline reference exactly.
- Interpretation (not proven): most Week 6 failures are the detector or a random draw over a small number of dispatches per second, not a systematic scheduler benefit or harm; the change score does not mark the frames in which the bottle is recognisable (P2 enrichment 0.91).
- Untested: whether the same holds when events are genuinely short (T1) or compute is live-like (R007).
