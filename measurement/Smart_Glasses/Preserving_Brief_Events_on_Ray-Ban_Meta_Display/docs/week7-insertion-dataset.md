# Week 7 T1: image-insertion dataset for genuinely short events (supplementary pilot)

Supervisor request T1: create short events by taking a picture and inserting it into 24-FPS footage, durations 6 / 12 / 24 / 36 frames
(0.25 / 0.5 / 1.0 / 1.5 s), with negative controls for editing artefacts, kept separate from the real-glasses dataset.
Pre-registered as D-W7-10, amended before any replay as D-W7-11 (`docs/research-decisions.md`).

**Status:** pipeline built, 51 clips generated and validated (below); 459 replays were run on 2026-11-10 after the phone was unlocked
(results: `docs/week7-insertion-results.md`). **No new photograph exists:** the stills are stand-ins from an existing recording, so the results are a pilot and
no general policy conclusion is drawn.

## 1. What is inserted (two modes, not equivalent)
| Mode | Meaning | What it tests | Artefact risk |
|---|---|---|---|
| `full_frame` | the still replaces the whole frame (a scene cut) for N consecutive frames | a brief, large, global event | global change at the first and last inserted frame can trigger the change-triggered policy (P2) whatever the picture shows |
| `composite_box` | only the rectangle `box` of the still (the bottle's detector box, 12 px feathered edge) is blended into the original frame at the same position | a brief, local object appearance | smaller change; the pasted region is a rectangle, not a segmented bottle |
| `reencode_only` | no insertion | codec effect of the pipeline | baseline |
Control clips use the same code with a bottle-ABSENT still (same scene, bottle not in view) so that any trigger of P2 caused by the edit itself
(not by the bottle) appears in the control too. Insertion REPLACES frames: the frame count and pts (frame identity) of the base footage are
kept; arrival times are a regular 24-fps grid (D-W7-11), so 6 / 12 / 24 / 36 frames last exactly 250 / 500 / 1000 / 1500 ms.

## 2. Provenance (honest labelling)
- **No new photograph.** The two stand-in stills are frames of an existing REAL development recording (session S2, `live-1793249525029`):
  frame 226 (bottle on the table, offline detector score 0.699) and frame 120 (same scene, no bottle; the detector reports nothing).
  They are glasses video frames, not photographs: same optics and codec as the footage, static content, no motion blur.
- **Base footage:** three bottle-absent DEVELOPMENT recordings, 150-frame segments (6.25 s): `live-1793313733313` records 720-869 (neg-hand),
  `live-1793313873475` records 80-229 (neg-hand), `live-1793313974103` records 150-299 (neg-lighting). Chosen because libavcodec decodes them
  without error (about one third of the frames of every SDK recording are undecodable by libavcodec: missing references from transport
  losses; the phone's hardware decoder conceals them). No Week 6 held-out clip and none of the 24 original recordings is modified.
- **Insertion point:** segment frame 60 (2.5 s), 90 frames after the last 36-frame edit, so every event has a 2.5 s lead and at least 2.1 s tail.
- **Hashes and settings:** every clip has `docs/week7-data/insertion/meta/<clip>.insertion.json` (base clip + records, SHA-256 of base, source and
  output `frames.rbf`, replaced frame range, pts, interval, encoder settings: libx265 crf 16, preset fast, keyint 48, no B-frames, repeat headers).
- **Location:** clips are generated into `~/Downloads/week7_work/insertion_clips/` (not in git; `source: insert` in each manifest) and on the
  phone into `files/clips_insertion/`, never `files/clips/`. `Week5ReplayTest` got a `clips_dir` argument for this (default unchanged).

## 3. Design (51 clips)
Per base clip: 1 re-encode-only + 2 modes x 2 contents (bottle, control) x 4 durations = 17; 3 bases = 51 clips. Bottle clips are annotated `pos`
with the replaced frames as the frame-exact event (`annotations_insertion.csv`, same columns as the Week 6 annotations, `view` = mode,
`duration_class` = frames / 24); control and re-encode clips are `neg`. `insertion_manifest.csv` lists the edit interval of every clip including controls.
Planned replay: P0, P1, P2 (frozen P70 = 0.003121, same detector and settings), 3 repeats, shuffle seed 692 = 459 runs, plus an offline all-frame
reference run on a subset (`tools/week7/run_insertion.sh`).

## 4. Validation executed (`tools/week7/insert_event.py validate`, `docs/week7-data/insertion/validation.json`)
- 51 of 51 clips pass (`all_ok: True`): frame count 150 = base segment; offsets equal the regular 24-fps grid and pts equal the base segment's; `frames.rbf` SHA-256 equals the provenance record; the base recording hash is unchanged; every output frame decodes (0 undecodable); annotation pts equal the first/last replaced frame.
- Edit intervals (offset of frame after the edit minus offset of the first replaced frame): 6 frames 250.0 ms, 12 frames 500.0 ms, 24 frames 1000.0 ms, 36 frames 1500.0 ms in all clips.
- Fidelity of non-edited frames after re-encoding (PSNR against the originally decoded footage): median 42.85 dB, worst clip minimum 41.46 dB.
- Inserted `full_frame` frames: maximum absolute pixel difference between the inserted frames of one clip 11 grey levels (encoder variation of identical stills). `composite_box`: PSNR of the box region against the original frame 8.2-16.7 dB (the region really changes).
- Determinism: rebuilding two clips (`ins-873475-full_frame-bottle-12f`, `ins-974103-composite_box-control-24f`) from the committed plan gave `frames.rbf` files with identical SHA-256.
- Unit tests `tools/week7/test_insert_event.py`: 11 pass (access-unit splitting, feathered composite, regular-grid timing, clip round trip); a mutation of the splitter makes one fail.

## 5. Host-side check of editing artefacts (approximate, not a result)
`tools/week7/change_score_host.py` replicates the app's 96x72 luma change score on the ffmpeg-decoded clips (`host_change_scores.csv`).
It is an approximation: on two original development clips its values differ from the phone's logged ones (median absolute difference
0.0004 to 0.0005, above-threshold agreement 86 % and 92 %), because the phone uses a different decoder. Read only the order of magnitude:
- Frozen threshold: 0.003121. Re-encode-only baseline clips: median change 0.0016-0.0033, 24%-54% of unedited frames already exceed the threshold (the P70 threshold admits many frames in motion; Week 6 finding F2).
- `full_frame`: change at the first replaced frame 0.077-0.145 (bottle still) and 0.051-0.180 (control still), at the first frame after the edit 0.063-0.158 / 0.048-0.191: about 16-60x the threshold (mean onset per base clip, bottle vs control: 0.144 vs 0.164, 0.145 vs 0.180, 0.077 vs 0.051); the control is larger than the bottle in two of three base clips.
- `composite_box`: onset 0.014-0.031 (bottle) vs 0.006-0.033 (control), offset 0.013-0.028 / 0.006-0.038: about 2-12x the threshold (mean onset per base clip, bottle vs control: 0.031 vs 0.033, 0.014 vs 0.025, 0.023 vs 0.006): the sign of the bottle - control difference changes with the base clip, i.e. the edit, not the bottle, sets the size.
- Every onset and offset of every edited clip (48/48 onsets, 48/48 offsets) exceeds the threshold.
This supports prediction P-a of D-W7-10 (the edit, not the bottle, moves the change score) but it is NOT a measurement of the policies; the
replay logs will supply the actual values.

## 6. Limits
- Static repeated stills, not a moving bottle; one bottle, one scene, three base clips; development footage only.
- Stand-in frames are not photographs; photographs have different optics, noise and colour.
- Regular 24-fps arrival timing is not what the glasses deliver (jitter).
- The composite is a feathered rectangle, not a segmented object.
- Re-encoding changes every pixel slightly (PSNR below); controls and the `reencode_only` clips carry the same change.
- libavcodec-clean segments are short (6.25 s); P2's change score needs the previous frame, so the first frame of each clip has none.

## 7. What the user needs to provide for the intended experiment (photographs)
1. Photograph the bottle in a scene, portrait, with the glasses if possible (same optics) or the phone. Keep the bottle fully in frame and away from the
   frame edges (the image is centre-cropped to 9:16).
2. Without moving the camera or changing the light, photograph the **same scene without the bottle** (control).
3. Save as `~/Downloads/week7_work/photos/bottle.jpg` and `control.jpg` (not committed: private photographs).
4. Copy `docs/week7-data/insertion/plan.json` to `plan_photo.json`, replace the two `sources` entries by `{"image": "~/Downloads/week7_work/photos/bottle.jpg", "box": [l, t, r, b]}` and the control
   image, give the dataset a new name, run `insert_event.py preview` to check the box by eye, then build / validate / replay as in `docs/week7-reproduce.md`.
