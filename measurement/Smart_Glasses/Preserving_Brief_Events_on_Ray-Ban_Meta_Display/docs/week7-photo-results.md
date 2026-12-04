# Week 7, T1b: image-insertion pilot with your own photographs (2026-11-12)

Supplementary pilot on synthetic clips; it does not replace the Week 6 held-out result. Same design, replay settings and metric definitions as the stand-in
pilot (`docs/week7-insertion-results.md`, pre-registration D-W7-10 / D-W7-11); only the inserted pictures differ. Build and run commands: `docs/week7-reproduce.md` section 4b.

## The photographs (read this before the numbers)
- Taken with the glasses through the app (Share on the preview), 1080 x 1440, cover-cropped to the footage size 504 x 896. They stay out of git.
- **The camera moved between the bottle photo and the no-bottle photo in all four attempts** (a 47 px vertical shift in the pair used), and the phone and the wearer's hand are in the lower left of both, in different positions.
  The automatic box finder (`tools/week7/photo_plan.py`) therefore refused every pair. For the pair used it was overridden: the bottle box was **set by hand** after looking at the cropped photograph, and the no-bottle photograph
  was shifted by (15.6, 46.7) px (ECC translation, score 0.994) so that the table edge lines up. Nothing else in the picture was changed. Both choices are recorded in `docs/week7-data/photo/plan_photo.json`.
- The no-bottle picture is therefore an aligned view of the scene, not an exact same-frame control. The phone and hand sit outside the box.
- One scene, one bottle, so the 3 base clips all insert the same picture.

## What ran
- 51 clips (3 bases x 17), validated 51 of 51 (`docs/week7-data/photo/validation.json`), pushed to `files/clips_photo` on the phone (the 24 original clips untouched).
- Offline all-frame reference on 27 clips; replay of P0, P1, P2 at the frozen P70 = 0.003121, 3 repeats, seed 692 = 459 runs, all 459 with stats.json (17:51 to 18:46).
- Metrics: `tools/week6/week6_metrics.py` into `docs/week7-data/photo/pilot_metrics/`; tables from `tools/week7/insertion_analysis.py` into `docs/week7-data/photo/pilot_analysis/`.
- Compute state: median inference per run 233.5 / 233.9 / 233.4 ms (P0 / P1 / P2); one P1 run (77 ms) and one P2 run (113 ms) were fast. No fast-compute confound. Frames lost before the scheduler: 0.

## Detector ceiling (offline reference)
| Clips | Frames the detector recognised |
|---|---|
| `full_frame` bottle, all 3 bases, 6 / 12 / 24 / 36 frames | every inserted frame (scores 0.57 to 0.59) |
| `composite_box` bottle, base 733313 (36 f) | 2 of 36 |
| `composite_box` bottle, bases 873475 and 974103 | 0 |
| control and re-encode clips | 0 |
**The composite clips are undetectable by construction** (the stand-in stills reached 31/36 and 36/36 on two bases). They are kept in every table, and they say almost nothing about the schedulers.
The results that matter for this version are the `full_frame` ones.

## Results: bottle clips, event-runs (3 bases x 3 repeats = 9 per cell)
On time = first correct result within 1 s of the first inserted frame (Week 6 definition).

| Mode | Event | P0 on time | P1 on time | P2 on time | P0 detected | P1 detected | P2 detected |
|---|---|---:|---:|---:|---:|---:|---:|
| full_frame | 0.25 s (6 f) | 8 | 0 | 7 | 8 | 8 | 7 |
| full_frame | 0.5 s (12 f) | 9 | 0 | 7 | 9 | 9 | 7 |
| full_frame | 1.0 s (24 f) | 9 | 0 | 9 | 9 | 9 | 9 |
| full_frame | 1.5 s (36 f) | 9 | 0 | 9 | 9 | 9 | 9 |
| composite_box | all lengths | 0 | 0 | 0 | 1 (36 f) | 2 (36 f) | 0 |
All 72 event-runs per policy: on time P0 35, P1 0, P2 32; detected 36 / 37 / 32; preserved 68 / 70 / 65. False reports: 0 of 243 negative-clip runs. Per-base cells: `pilot_analysis/by_base.csv`.

Full-frame only (36 event-runs per policy): on time P0 35, P1 0, P2 32. The stand-in stills gave P0 33, P1 0, P2 28.

## What this says (and does not)
- **Same pattern as the stand-in pilot.** P1 is never on time (FIFO serves older frames first; median end-to-end latency 1256 ms vs 396 ms for P0 and 411 ms for P2). P0 has the most on-time event-runs, P2 is behind P0 on events of 0.5 s or less (6 f: 8 vs 7; 12 f: 9 vs 7) and level with it from 1.0 s.
- **Protected-slot behaviour is the same:** in the edit interval P2 admitted the same number of frames to the protected slot for bottle and control clips (full_frame 12 vs 12; composite 36 vs 38), so the change score reacts to the edit, not to the bottle (prediction P-a, again confirmed).
- P2's 12 f misses are on two bases (733313: 10 of 12 on time over all lengths; 873475: 10 of 12), where ordinary frames already exceed the threshold; on base 974103 P2 is 12 of 12. This repeats the stand-in finding and, with the same three bases, is not independent evidence.
- False reports: 0 (P-d, again). Composite recognition is lower than full frame (P-c, again, more strongly).
- **Limits:** one scene and one still, aligned no-bottle control, three bases, repeats not independent, no significance test (pre-registered). Not a replacement for the Week 6 result.
