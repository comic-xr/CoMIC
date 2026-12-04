# Week 7 report: audit, failure analysis, restricted-compute experiment

Branch `research/week7` (pushed to origin 2026-11-05 at `95eb0e9`; no pull request). Base: Week 6 `main` = `8a3389f`, untouched. Week 6 results and the frozen P70 threshold
(0.003121) are unchanged; everything here is supplementary and labelled as such. Task IDs (R001...) are in `docs/research-backlog.md`;
dates and commands in `docs/research-progress.md`; decisions in `docs/research-decisions.md`.

## 1. What was done
| ID | Work | Status |
|---|---|---|
| R001, R002 | Audit of Weeks 1-6; Week 6 tables regenerated from raw logs (byte-identical) | done, `docs/research-audit.md` |
| R003 | FrameLedger dispatch-before-arrival race fixed (logging only) + unit test | done |
| R004 | Failure analysis from existing logs (event timelines, P2 slot blocking, detector hit rate, stale-frame-at-onset) | done |
| R005 | Restricted-compute replay, common 1000 ms inference-start cap: 24 dev runs + 96 held-out runs | done for 1000 ms; 500 ms not run |
| R006 | P70/P85/P95 sensitivity on development data | done |
| R008 | Event-level paired statistics for Week 6 and for R005 | done |
| R007 | Why replay inference is ~4x slower than live | partly explained (compute-state episode); main hypothesis untested (phone locked) |
| R009, R010 | Short-event recording protocol; live glasses trial protocol | prepared, nothing recorded or run |
| R018-R023 | Supervisor requests T1-T4 (see section 4c) | T2, T3 done; T1 partial; T4 prepared |

## 2. Findings that change how Week 6 should be read
**F1. The phone ran in two compute states during Week 6.** Inference per frame was ~237 ms in 130 of 144 runs and 60-80 ms (the Week 3/4 live value)
in a contiguous episode of 14 runs (run order 75-88, 17:44-17:52 on 2026-11-03). The episode held 3 P0, 5 P1, 6 P2 runs, which is why P0 completed 7.6 %
fewer inferences (Week 6 left this unexplained). Slow-state on-time counts: P0 6/31, P1 0/28, P2 4/27; runs with >= 30 % fast inferences: P0 0/2, P1 1/5,
P2 3/6. Three of P2's seven on-time events came from the fast episode, so P2's 7 vs P0's 6 is not evidence of a benefit. (Evidence:
`docs/week7-data/run_compute_state_week6.json`; descriptive, 13 event-runs in the fast state.) The cause of the episode is unknown.

**F2. The P70 threshold admits almost every frame at an event onset.** In the first second after each event began, 626 of the 792 frames that reached the P2 queue
(79 %) exceeded 0.003121. Only 60 got the protected slot; 559 found it occupied, 196 of those by a frame from before the event (30 of 33 event-runs).
(`docs/week7-data/p2_blocking.json`.)

**F3. Under a restricted budget P2 serves stale frames first.** First inference that starts after an event onset used a pre-event frame (no bottle in view) in:
P0 6/22, P1 22/22, P2 18/22 event-runs (cap 1000 ms); P0 20/33, P1 33/33, P2 28/33 (Week 6, no cap). Median age of that frame at inference start under the cap: P0 134 ms,
P2 913 ms, P1 3127 ms. (`docs/week7-data/stale_at_onset.json`.) This is a measurement of what is served, not a proof that serving it caused each miss.

**F4. The detector, not the scheduler, limits recall for most events.** Offline, on the first second of each test event, the detector recognises 0-56 % of frames
(stationary events 12-56 %, head-turn events 0-4 %); one head-turn event is never recognised. The Week 5 reference had already shown 7/11 events on time at best.
(`docs/week7-data/detector_hit_rate_test.csv`.)

**F5. Event-level uncertainty is large.** With the 11 events as the unit (repeats averaged), Week 6 on-time fractions are P0 0.18 (95 % CI 0.03-0.33), P1 0.03 (0.00-0.09),
P2 0.21 (0.09-0.33). P2 - P0: +0.03 (-0.12 to +0.21), 2 events better, 2 worse, 7 tied, sign test p = 1.0. P1 - P0: -0.15 (-0.30 to -0.03), 0/4/7, p = 0.125.
(`docs/week7-data/paired_stats_week6.json`.)

## 3. Threshold sensitivity (development data only, R006)
24 development runs per threshold, 15 event-runs, frame-exact labels: on time 4/15 for P70, P85 and P95; detected and preserved 15/15 for all; protected admissions 751 / 476 / 220;
processed 2694 / 2670 / 2602. The development set cannot separate the thresholds on recall; P95 admits 71 % fewer frames to the protected slot. P70 stays the primary setting.
P95 on held-out clips needs supervisor approval (D-W7-04). Source: `docs/week7-data/threshold_sensitivity/`.

## 4. Restricted-compute experiment (R005; pre-registered as D-W7-03 before any capped run)
Design: same replay driver, 16 held-out clips, frozen P70, shuffle seed 692, 2 repeats, and a common minimum interval of 1000 ms between inference starts for all three policies
(software budget; this is not thermal throttling). The cap removes the compute-state variation of F1, because every policy starts one inference per second whichever state the phone is in.
Verified (`docs/week7-data/cap1000_test/verify.json`): 96/96 runs, one commit (`08e3098`, clean tree), dispatch gaps min 1000.06 ms / median 1000.8 ms (n = 2648), 0 processed rows without
`dispatch_ns` (the R003 fix), metrics match raw logs.

| 1000 ms cap, 11 events x 2 repeats | P0 | P1 | P2 (0.003121) |
|---|---|---|---|
| On time (<= 1 s) | 1/22 | 0/22 | 0/22 |
| Detected at any time | 8/22 | 8/22 | 6/22 |
| Preserved (>= 1 event frame processed) | 22/22 | 22/22 | 22/22 |
| Event frames processed per event-run (mean) | 2.9 | 3.0 | 2.9 |
| First inference on an event frame, median / P90 (ms) | 737 / 1066 | 3752 / 4066 | 1438 / 1880 |
| End-to-end latency, median / P90 (ms) | 435 / 539 | 3384 / 3456 | 492 / 2334 |
| Queue wait median (ms) | 24 | 2976 | 48 |
| Misses: detector-limited / scheduler-limited (of not on time) | 8 / 13 | 0 / 22 | 2 / 20 |
| False reports (13.9 bottle-absent min) | 0 | 0 | 0 |
| Processed / dropped / lost before scheduler | 914 / 20495 / 321 | 914 / 20483 / 331 | 914 / 20322 / 494 |
| Protected admissions | n/a | n/a | 370 |

Paired, event-level (`cap1000_test/paired_stats.json`): P2 - P0 = -0.045 (CI -0.136 to 0.000), 0 events better, 1 worse, 10 tied; P1 - P0 identical; P2 - P1 = 0. **At one inference per second no policy
reaches a useful on-time recall, and P2 is not better than P0 (it is slower to its first event inference: median 1438 vs 737 ms).** With at most ~1 result inside the deadline and a per-frame
detector hit rate of 0-56 %, this is the expected scale of the numbers; the result does not support the hypothesis that change-triggered protection helps when compute is scarce, and F3 gives a
measured candidate reason (the protected slot keeps an old frame and is served first).
Limitations: one phone, one bottle, 11 events, 2 repeats of the same recordings (not independent samples); a 1000 ms cap is far below the live rate (59-83 ms per inference in Weeks 3/4);
the 500 ms cap was not run. The development dry run at the same cap (24 runs, P0 2/5, P1 0/5, P2 0/5) was used only to check the cap and was not used for decisions (D-W7-05).

## 4b. Recency-aware P2 variant on development clips (R016, pre-registered as D-W7-08)
Variant: a high-change frame always takes the protected slot and releases the older protected frame; everything else is Week 6 P2 (P70, fallback slot, alternation). Dev clips only (5 events, 3 repeats, 15 event-runs per cell), same session
for both versions, P0 as in-session baseline, all 96 runs in the slow compute state, clean build `5f46368`, verifier passes (P1 rows absent by design).
On time: P0 4/15 (both labels), strict P2 1/15, variant 3/15; detected and preserved 15/15 everywhere; false reports 0; first post-onset inference used a pre-event frame in 10/15 (P0), 11/15 (strict), 12/15 (variant);
protected admissions 743 (strict) vs 5469 (variant, 4590 replaced). The pre-registered criterion "lowers the stale-at-onset share" is **not met** (D-W7-09), the +2 on-time event-runs come from two events and are inside the run-to-run noise of the strict policy (1/15 here vs 4/15 in the Week 5
calibration). The variant is not recommended for a held-out or new-recording test on this evidence. Data: `docs/week7-data/p2variant_{strict,recent}/`, `p2variant_report.json`.

## 4c. Supervisor requests T1-T4 (2026-11-10)
- **T3 paired per-clip (done):** the Week 6 totals (on time 6/1/7 of 33, detected 26/26/24, preserved 33/33/33) were recomputed independently from the raw logs: 99/99 event-runs equal the published rows. The P2 +1 on-time event-run is 4 P2-only against 3 P0-only event-runs over events 2, 3, 8, 9; 3 of the 4 P2-only ones fall in the fast-compute episode; no event is on time in all repeats under any policy; four events have no recognisable frame in the first second. `docs/week7-paired-failure-report.md`.
- **T2 failure analysis (done):** every event-run classified against the all-frame offline reference (on time 6/1/7, detector limitation 12/12/12, scheduler-selection miss 8/7/6, late detection 7/13/8, mismatch 0, uncertain 0); runtime verdicts equal the reference on all 15,011 processed frames; no policy dispatches recognisable frames preferentially (enrichment 0.83/0.98/0.91). Figure `docs/week7-data/failure_analysis/figures/timelines_representative.png`.
- **T1 image insertion (done with caveats; stand-in pilot 2026-11-10, own-photograph pilot 2026-11-12, `docs/week7-photo-results.md`: on time P0 35, P1 0, P2 32 of 72, composite clips undetectable):** pipeline, 51 validated clips from development footage (stand-in stills from an existing recording, NOT a new photograph), annotations, pre-registration D-W7-10/11. Replays run 2026-11-10 (459 runs): on time P0 54, P1 0, P2 49 of 72 event-runs, 0 false reports; P-a, P-c, P-d confirmed, P-b half (`docs/week7-insertion-results.md`). Host-side check: every edit exceeds the P2 threshold, bottle and control alike (approximate). `docs/week7-insertion-dataset.md`.
- **T4 (prepared):** 9 x 120 s live-trial cue sheet and protocol, reproduction guide `docs/week7-reproduce.md`; no live trial, display validation or demonstration was done (hardware).

## 5. Software changes
`FrameLedger.kt`: early `DISPATCH_FROM_QUEUE` kept and applied at arrival; `FrameLedgerTest.dispatchBeforeArrivalEvent_keepsDispatchTimeAndSlot`. `Week5ReplayTest.kt`: `-e start_cap_ms` (default 0 = unchanged;
recorded in `stats.json` with `starts_deferred_by_cap`). `tools/week6/verify_runs.py`: `--repeats N`; `plot_week6.py`: figure 6 colour scale follows the repeat count (Week 6 figure byte-identical). New tools in `tools/week7/`.
Opt-in P2 variant `replaceProtected` (default off; `DROP_PROTECTED_REPLACED`; replay arg `p2_variant`; 3 new tests). Tests: JVM 112 pass (108 + 1 + 3); Python 49 pass (11 + 5 + 11 + 20 + 2). No scheduler decision logic changed.

## 6. What is still weak
- The recorded events (1.7-5.9 s visible) never test the claim about *brief* events; short-event recordings (R009) are required.
- Replay compute is not the live compute (F1, R007): conclusions about relative policy order under replay may not carry over to the glasses.
- P2 as specified (strict protected slot, FIFO among protected frames, P70) looks mismatched to these data (F2, F3); a recency-aware variant (R016) should be tried on development data first and judged on new recordings, never tuned on the Week 6 held-out clips.
- n = 11 events, one scene family, one bottle.

## 7. Related work (checked against the papers' abstracts/pages in this session)
- Glimpse (Chen et al., SenSys 2015, [MIT DSpace](https://dspace.mit.edu/handle/1721.1/110758)): continuous recognition on mobile devices where recognition runs on a server; an on-device active cache of recent frames and tracking hide the latency, and a trigger-frame mechanism chooses which frames to send, cutting bandwidth.
- Reducto (Li et al., SIGCOMM 2020, [paper](https://www.cs.princeton.edu/~ravian/publications/reducto_sigcomm20.pdf)): on-camera filtering that drops frames using low-level frame-difference features with thresholds adapted to content and query, reporting 51-97 % of frames filtered while meeting an accuracy target.
- Position: both reduce what is sent to a remote analyser. This project schedules frames for a single local detector with a fixed memory bound and a fixed, development-calibrated threshold, and measures whether change-triggered admission improves *timely* recognition of brief events. The data so far do not show that it does; no novelty beyond the measurement is claimed.
