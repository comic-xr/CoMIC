# Week 7, T1: image-insertion pilot, replay results (2026-11-10)

Supplementary pilot on synthetic clips. Does not replace the Week 6 held-out result. Pre-registration: D-W7-10 / D-W7-11 in `docs/research-decisions.md`
(written before any replay). Dataset and validation: `docs/week7-insertion-dataset.md`. Commands: `docs/week7-reproduce.md` section 4.

## What ran
- 51 clips (3 base segments x 17), pushed to `files/clips_insertion` (51 of 51 on the phone; the 24 original clips untouched).
- Offline all-frame reference on 27 clips (`~/Downloads/week7_work/phone/week7_insertion_reference`).
- Replay: 51 clips x P0, P1, P2 (P70 = 0.003121) x 3 repeats = 459 runs, 459 with stats.json, shuffle seed 692, 14:25 to 15:20.
- Metrics: `tools/week6/week6_metrics.py` (unchanged Week 6 definitions) into `docs/week7-data/insertion/pilot_metrics/`; condition tables from
  `tools/week7/insertion_analysis.py` into `docs/week7-data/insertion/pilot_analysis/`.
- Compute state: median inference per run 232.6 / 233.4 / 232.7 ms for P0 / P1 / P2 (one P0 run at 105 ms, one P1 run at 150 ms, none below 150 ms for P2). No fast-compute confound as in Week 6.
  Frames lost before the scheduler: 0 in every run. The APK that ran logs git_commit fa08eb3 (the app source is unchanged since; only androidTest changed).

## Detector ceiling (offline reference)
| Clips | Frames recognised by the offline detector |
|---|---|
| `full_frame` bottle, all 3 bases, all durations | every inserted frame (6/12/24/36 of 6/12/24/36) |
| `composite_box` bottle, base 733313 (36 f) | 31 of 36 |
| `composite_box` bottle, base 974103 (36 f) | 36 of 36 |
| `composite_box` bottle, base 873475 (6/12/24/36 f) | **0**, undetectable by construction |
| control and re-encode clips (all) | 0 |
Base 873475 composite clips are kept in every table; their ceiling is 0.

## Results: bottle clips, event-runs (3 bases x 3 repeats = 9 per cell)
On time = first correct result within 1 s of the first inserted frame (Week 6 definition).

| Mode | Event | P0 on time | P1 on time | P2 on time | P0 detected | P1 detected | P2 detected |
|---|---|---:|---:|---:|---:|---:|---:|
| full_frame | 0.25 s (6 f) | 6 | 0 | 5 | 6 | 7 | 5 |
| full_frame | 0.5 s (12 f) | 9 | 0 | 5 | 9 | 9 | 5 |
| full_frame | 1.0 s (24 f) | 9 | 0 | 9 | 9 | 9 | 9 |
| full_frame | 1.5 s (36 f) | 9 | 0 | 9 | 9 | 9 | 9 |
| composite_box | 0.25 s | 3 | 0 | 4 | 3 | 6 | 4 |
| composite_box | 0.5 s | 6 | 0 | 5 | 6 | 6 | 6 |
| composite_box | 1.0 s | 6 | 0 | 6 | 6 | 6 | 6 |
| composite_box | 1.5 s | 6 | 0 | 6 | 6 | 6 | 6 |
Composite ceiling is 6 of 9 (base 873475 undetectable). All 72 event-runs per policy: on time P0 54, P1 0, P2 49; detected 54 / 58 / 50; preserved 66 / 70 / 61.
Per-base cells: `pilot_analysis/by_base.csv`. Raw per-run and per-event tables: `pilot_metrics/`.

False reports: 0 in all 243 negative-clip runs (control 72 and re-encode 9 per policy).

## Pre-registered predictions
- **P-a (the change score reacts to the edit, not to the bottle): confirmed.** In the edit interval P2 had the same share of above-threshold frames for bottle and control
  (full_frame 36/702 vs 36/700; composite 378/700 vs 378/702) and the same protected admissions (full_frame 12 vs 12; composite 36 vs 35).
- **P-b (shorter events lower on-time recall, no clear policy margin): half supported.** On-time falls with shorter events for P0 (full_frame 9 to 6 of 9, composite 6 to 3 of 6 reachable)
  and for P2 on full_frame (9 to 5). The "no clear margin" part is contradicted: P1 is 0 of 72 at every length (its FIFO serves older frames first; median end-to-end latency 1255 ms vs 393 / 410 ms for P0 / P2),
  and on full_frame events of 0.5 s or shorter P0 beat P2 (15 vs 10 of 18). Number of frames dispatched per short event was not measured.
- **P-c (composite recognised less often): confirmed.** 0 of 36 on one base, 31 of 36 on another, against every frame for full_frame.
- **P-d (no false reports on controls): confirmed.** 0 of 243.

## Why P2 misses short full-frame events (observed, one pilot)
In the P2 full_frame 12 f cell, 4 of 9 event-runs preserved no event frame at all. In those runs the onset frame has a change score of about 0.12, far above the threshold,
but the log shows the protected slot already occupied (`p2_protected_occupied` true) and the frame went to the fallback slot and was replaced. In bases 733313 and 873475 the ordinary frames
before the edit already score 0.003 to 0.05 (above 0.003121) because of re-encoding noise and scene motion, so the protected slot is never free. Base 974103, whose ordinary frames score about 0.0015
(below threshold), lets the onset frame in: P2 is 12 of 12 on time there in both modes, against P0 10 to 11 of 12. So the P2 result depends on how often the footage already exceeds the threshold,
the same fact seen in the host-side check (24 to 54 % of unedited re-encoded frames above threshold). Three bases cannot say which is typical for glasses footage.

## Limits
- Three base segments and one still: events are repeated identical stills. Stand-in stills are frames of an existing recording, not new photographs; the real-photograph experiment (T1b) is not done.
- Unit = base x condition. The 3 repeats are not independent. No significance test (pre-registered).
- Synthetic scene-cut or blended stills are not the moving, partly visible bottle of the real data; the result about P2 needs the real photographs and, ideally, a base with low baseline change.
- `insertion_analysis.py` has no unit test; its numbers can be cross-checked against `pilot_metrics/per_event.csv`.
