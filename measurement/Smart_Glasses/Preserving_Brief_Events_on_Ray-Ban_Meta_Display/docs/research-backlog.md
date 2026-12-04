# Research backlog

Priority: P1 = decides whether the research question can be answered, P2 = strengthens the answer, P3 = polish.
Status: DONE (acceptance criteria met), PARTIAL, BLOCKED (needs a human or hardware), OPEN. Evidence for DONE items is in
`docs/research-progress.md`. Created 2026-11-05 on `research/week7`.

## Done in Week 7

| ID | Task | Acceptance criteria | Status |
|---|---|---|---|
| R001 | Audit Weeks 1-6 against code and artifacts | `docs/research-audit.md` with per-week status and evidence | DONE |
| R002 | Reproduce Week 6 numbers from raw logs | regenerated `docs/week6-data/test/*` byte-identical; `verify_runs.py` passes | DONE |
| R003 | Fix FrameLedger dispatch-before-arrival race | unit test for the race passes; full JVM suite passes; no scheduling change | DONE (code fixed; Week 6 data unchanged and still carries the 2 warnings) |
| R004 | Failure analysis from existing logs | timelines, P2 slot blocking, detector hit rate, detector-bound model, all scripted and reproducible | DONE |
| R006 | P70/P85/P95 sensitivity on development data only | table from the 24 dev runs per threshold with frame-exact labels | DONE |
| R008 | Event-level paired statistics for Week 6 | unit = event, bootstrap CI + exact sign test, repeats not treated as independent | DONE |
| R011 | Related work positioning (Glimpse, Reducto) | stated in `docs/week7-report.md` sec. 7 with sources | DONE |
| R005 | Restricted-compute replay (common 1000 ms inference-start cap) | pre-registration D-W7-03 followed; 96 held-out runs verified by `verify_runs.py --repeats 2`; metrics + paired statistics reported | DONE for 1000 ms (on time P0 1/22, P1 0/22, P2 0/22); 500 ms cap not run (see R017) |

## Open

| ID | Pri | Task | Dependencies | Acceptance criteria | Status |
|---|---|---|---|---|---|
| R007 | P1 | Explain the replay vs live inference-time gap (replay ~230 ms, live Week 3/4 59-83 ms, same detector) | **unlocked phone, app activity in front** (user) | pilot with app in cpuset `top-app` (`tools/week7/pilot_foreground.sh`) shows whether median inference time changes; result recorded either way | BLOCKED (phone on a secure lock screen; first pilot never reached top-app) |
| R012 | P1 | If R007 shows live-like compute is available during replay: rerun the primary P0/P1/P2 held-out comparison under that condition as a separately labelled experiment (Week 6 stays primary) | R007; D-W7 decision by user/supervisor | 144 runs, verified, same metrics, same frozen P70; compares with Week 6 per event | OPEN |
| R009 | P1 | Short-event dataset (0.25, 0.5, 1.0, 1.5 s; stationary + head turn; target-absent controls) | physical recording with glasses (user) | `tools/week7/short_event_protocol.py validate` exits 0 (every class >= 1 dev and >= 2 held-out clip within +-25 % of the target duration), clips labelled frame-exact, inventory passes | PREPARED (cue sheet `docs/week7-data/short_event_cue_sheet.csv`, protocol `docs/week7-short-event-protocol.md`); recording not done |
| R010 | P2 | Live glasses trial P0/P1/P2, stationary and head motion | glasses worn by the user, phone unlocked | `docs/week7-live-trial-protocol.md` followed; ledger invariants pass for each session; results labelled functional, not a controlled comparison | PREPARED, not run |
| R013 | P2 | P85/P95 held-out run | **supervisor approval of the threshold** and a decision on whether it is reported as a separate experiment | approval recorded in `docs/research-decisions.md`; reported next to, never instead of, P70 | BLOCKED (approval) |
| R014 | P3 | Why P0 completed 7.6 % fewer inferences than P1/P2 in Week 6 | none | cause identified with per-run evidence | DONE: fast-compute episode (run order 75-88) shared unevenly (3 P0 / 5 P1 / 6 P2 runs); cause of the episode itself is R007 |
| R015 | P3 | Second object / second user (generalisation) | Ting Ting's OK, new recordings | per Week 5 notes | OPEN |

| R016 | P1 | **PARTIAL (dev runs done, D-W7-09: not recommended for held-out test; new variants or new-clip tests still open)** Recency-aware P2 variant (e.g. a newer high-change frame replaces the waiting protected frame; or P95 once approved) evaluated first on DEVELOPMENT clips, then on new short-event recordings | R009 for a fair test; variant definition pre-registered before any run; supervisor OK for a new policy | variant specified in `docs/research-decisions.md`; dev runs verified; held-out/new-clip run only after the freeze; Week 6 held-out clips never used to tune it | OPEN |
| R017 | P3 | 500 ms cap held-out run | new pre-registration (the 1000 ms result does not motivate it by itself) | as R005 | OPEN, optional |

## Ordering rationale
R007 first: if replay runs with 3-4x less compute than the live app, every Week 6 policy difference was measured in a more
starved regime than the one the glasses use, and R012/R009 would be run in the wrong regime. R009 second: no scheduler can
help an event that is visible for 2-6 s, so the research question needs shorter events.

## Supervisor requests of 2026-11-10 (T1-T4)
| ID | Supervisor item | Task | Acceptance criteria | Status |
|---|---|---|---|---|
| R018 | T1 | Image-insertion short events (6/12/24/36 frames) with negative controls, separate from the original dataset | reproducible pipeline; annotations; validation passes; replays of P0/P1/P2 on the pilot clips; results with controls; real photograph version | PARTIAL: pipeline, 51 clips (development footage, stand-in stills from an existing recording), annotations and validation done (D-W7-10/11); replays NOT run (phone storage locked after reboot: user must unlock once); no real photograph yet Update 2026-11-10: replays DONE (459 runs, `docs/week7-insertion-results.md`); real photograph (T1b) still open Update 2026-11-12: real-photograph version DONE with caveats (`docs/week7-photo-results.md`): hand-set box, shifted control, composite undetectable |
| R019 | T2 | Representative failure analysis against the offline reference | each event-run classified; reference/runtime identity checked; cases with exact IDs and timelines | DONE (`docs/week7-paired-failure-report.md`, `docs/week7-data/failure_analysis/`): 99 event-runs classified, reference vs runtime agree on 15,011/15,011 processed frames |
| R020 | T3 | Independent verification of the Week 6 totals and paired per-clip comparison with confounders | totals recomputed from raw logs; paired table over the 11 events x 3 repeats; confounders listed | DONE: 6/1/7 on time, 26/26/24 detected, 33/33 preserved reproduced, 0 of 99 rows differ; `docs/week7-data/paired_clip/` |
| R021 | T4a | Three two-minute live trials per policy (stationary + head motion), display validation | 9 sessions logged, ledger invariants pass, display evidence | PREPARED (cue sheet, protocol update); NOT run: needs the glasses and the user Update 2026-11-12: 9 sessions DONE, all checks pass (`docs/week7-live-results.md`); display evidence in R022 |
| R022 | T4b | Live or recorded demonstration | a recording showing camera -> detector -> glasses display | NOT STARTED: needs the glasses and the user Update 2026-11-12: PARTIAL: log evidence for all 3 policies + phone-screen video (`docs/week7-display-evidence.md`); glasses display not filmed |
| R023 | T4c | Reproducible code, instructions, manifests, results, documentation | commands in `docs/week7-reproduce.md` run; tests pass | DONE for the software side (tests, scripts, manifests); documentation updated; Week 7 report needs the live/insertion results to be complete |
