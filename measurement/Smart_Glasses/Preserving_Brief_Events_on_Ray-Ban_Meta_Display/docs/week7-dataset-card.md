# Dataset card: RayBanScheduler recordings and short-event insertion clips (Week 7)

Prepared for the report (supervisor request: the dataset is a contribution). Build the package with
`python3 -I tools/week7/package_dataset.py build OUT_DIR` and check it with `... verify OUT_DIR` (see `docs/week7-reproduce.md`).
Nothing here is a benchmark claim: the sizes are small and the labels were made by one person.

## 1. Two datasets, kept apart
| | A. Real-glasses recordings (Week 5) | B. Insertion clips (Week 7, supplementary; three versions) |
|---|---|---|
| What | 24 recordings of a bottle seen through Ray-Ban Meta glasses, compressed SDK frames with callback timing | 51 synthetic clips per version: a still picture inserted into 6.25 s segments of bottle-absent development recordings. Versions: `stand_in` (two frames of an existing recording), `own_photo` (the owner's glasses photographs; private), `scene2` (stand-in stills from another recording) |
| Purpose | Replay of scheduling policies P0 / P1 / P2 on identical input | Events of exactly 0.25 / 0.5 / 1.0 / 1.5 s (6 / 12 / 24 / 36 frames at 24 fps) with negative controls |
| Labels | `annotations_frame_exact.csv` (first and last frame with the bottle visible, by hand, frame-exact) | `annotations_insertion.csv` (exact by construction: the replaced frames) |
| Split | development = session S2 (8 clips), held-out test = S1 + S3 (16 clips: 11 positive, 5 negative), seed 692 | none; every clip is derived from development footage only |
| In the package | annotations, inventory (SHA-256, frame counts), split; clips only with `--include-original-clips` | clips, annotations, manifest, plan, validation |

## 2. Clip file format (both datasets)
`frames.rbf`: 8 bytes `RBCLIP01`, then records, all big-endian: `arrival_offset_ns` int64, `pts_us` int64, `flags` int8 (bit 0 = codec-config record, not a picture),
`width` int32, `height` int32, `length` int32, then `length` bytes of one HEVC (H.265) access unit. `manifest.json`: clip id, frame count, size, duration.
Frames are 504 x 896 (portrait), about 24.1 fps with jitter (dataset A) or an exact 24-fps grid (dataset B, `timing: regular_24fps`, D-W7-11).
A reader: `tools/week5/clip_tool.py` (`read_clip`). Frames are decoded in the app by Android MediaCodec; libavcodec (ffmpeg) cannot decode about one third of the
frames of dataset A because the SDK stream has transport losses (references missing), which is why dataset B uses only clean contiguous segments.

## 3. Dataset B construction (see `docs/week7-insertion-dataset.md`)
- 3 base segments of 150 frames x (1 re-encode-only clip + 2 modes x 2 contents x 4 durations) = 51 clips; insertion starts at frame 60.
- Modes: `full_frame` (the still replaces the whole frame, a scene cut) and `composite_box` (only the box around the bottle is blended in, 12 px feather). They are not equivalent and must be reported separately.
- Contents: `bottle` (positive) and `control` (same scene, no bottle; negative, same insertion code).
- Re-encoding: libx265 crf 16, preset fast, keyint 48, no B-frames. Frames outside the edit have PSNR 41.5 dB or more against the original footage (median 42.9). The build is deterministic (rebuild gives identical SHA-256).
- Stills in v1 are stand-ins: two frames of an existing real recording, not new photographs. A photograph version (`w7_insertion_photo_v1`, 51 clips from the owner's own glasses photographs; box set by hand and the no-bottle photo shifted to line up, see `docs/week7-photo-results.md`) is built with `tools/week7/photo_plan.py`; its composite clips are almost never recognised by the detector.

## 4. Known limits (state these in the report)
- Dataset A: one bottle, one wearer, few environments, 24 clips; few real events are as short as the 0.25 s target (only 2 held-out clips are in tolerance), which is why dataset B exists. Labels by one person.
- Dataset B: three base clips and one still, so events are identical repeated pictures; a scene cut (`full_frame`) is a much stronger change than a real object entering; the detector never recognises the composite on one base (`undetectable by construction`, kept in the data).
- Detector ceiling: some events have no frame the detector recognises, so no scheduler can detect them (Week 7 report, 4 of 11 held-out events).
- Real recordings contain the wearer's surroundings; check them before sharing outside the project (faces, screens, rooms).

## 4b. Annotation schema
- Dataset A, `recordings/annotations_frame_exact.csv`: `clip_id, session (S1-S3), target (pos|neg), duration_class (nominal 0.5|1.5), view (stationary|head_turn|hand|lighting), event_start_pts_us, event_end_pts_us` (first and last frame with the bottle visible, presentation time in microseconds). `dataset_inventory.csv`: frames, records, duration, size, SHA-256, set (dev|test), visible seconds.
- Dataset B, `insertion/<version>/annotations_insertion.csv`: same columns; `target` is `pos` for bottle insertions (the replaced frames are the event: exact by construction) and `neg` for control and re-encode clips; `duration_class` = frames / 24 s; `view` = insertion mode (`full_frame`, `composite_box`, `reencode_only`).
  `insertion_manifest.csv`: base clip and record range, mode, content, replaced frame count, start/end index and pts, source frame, SHA-256 of base and output. Timeline: arrival offsets are the exact grid floor(i x 1e9 / 24) ns; the pts keep the base footage's own jitter (up to about 9 ms over 36 frames), so the annotation interval in pts differs from the grid interval by that much (`tools/final/verify_pilots.py` checks both).
- Replay results: `results/*per_event.csv`, `per_run.csv` (one row per event-run / run); live logs are summarised in `results/live_sessions_summary.csv`; raw frame ledgers and logcat (29 MB + 340 MB of videos) are not part of the package.

## 5. Provenance and integrity
Every file in the package is listed in `SHA256SUMS`; `verify` recomputes them. Dataset A hashes are also in `docs/week6-data/dataset_inventory.csv` (24 of 24 matched on 2026-11-10).
Dataset B hashes of inputs and outputs are in `insertion_manifest.csv` and `meta/*.insertion.json`.

## 6. Licence and sharing
No licence has been chosen. The owner (Pranav) and the supervisor decide whether to publish dataset B (derived from the owner's own recordings) and under which licence; dataset A clips stay private unless they decide otherwise. The distributable package (`tools/week7/package_dataset.py`) is **metadata only by default**: annotations, manifests, hashes, plans, validation, result tables and figures. All clips (originals, stand-in and second-scene insertions, own-photo insertions) are derived from private recordings or photographs and need an explicit opt-in flag; the complete private data set is assembled separately by `tools/final/build_private_package.py` and described in `docs/final/data_access.md`. No credentials, tokens or personal data are written to the package.
