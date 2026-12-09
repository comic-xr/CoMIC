# Data access: what is shareable, what is private, and what a reviewer can reproduce

Nothing here is published. No licence has been assigned. The owner (Pranav) decides what is shared, with whom, and under what terms; this page records the exact decision needed.

## Tier A: source-code and analysis package (safe to distribute with the code)
In git (`research/week7`) and, as an archive, `tools/week7/package_dataset.py build OUT` (default = metadata only, 182 files, 1.5 MB):
annotations (`annotations_frame_exact.csv`, `annotations_insertion.csv`), clip inventory with SHA-256 of the 24 recordings, split, insertion manifests/plans/validation, result tables (`per_event.csv`, `per_run.csv`, summaries, paired and failure tables), figures, the comparison table, dataset card, live-session summaries, `SOURCE_COMMIT.txt`, `SHA256SUMS`.
It contains **no video, no photograph and no log with the wearer's surroundings.**

## Tier B: private research-data package (needs the owner's approval to share)
Assembled **locally** by `python3 -I tools/final/build_private_package.py build OUT` (built at `~/Downloads/week7_work/private_dataset_package`: 3,662 files, 318 MB, `SHA256SUMS` + `PRIVATE_MANIFEST.csv` with path, size, SHA-256).
| Category | Files | Why private |
|---|---:|---|
| `recordings_original` (the 24 clips, frames.rbf + manifest.json) | 48 | glasses video of the owner's rooms |
| `reference_offline` (all-frame detector reference) | 24 | derived from the recordings |
| `week6_replay_logs` (144 held-out runs) | 433 | ledgers keyed to the recordings |
| `insertion_clips/{stand_in, own_photo, scene2}` (3 x 51 clips) | 306 | frames of the recordings / the owner's photographs |
| `insertion_logs/*` (two 459-run pilots + reference runs) | 2,810 | raw replay logs |
| `photographs` (bottle, no-bottle, aligned control) | 3 | the owner's photographs (show a hand and a phone) |
| `live_ledgers` (9 sessions + 3 display recordings: frame ledgers and checks) | 36 | live logs |
Excluded on purpose, never copied: logcat dumps (system logs), phone-screen and demonstration videos (335 MB), audio, scratch files. The 24-clip inventory restricts `recordings_original` to the official clips (the working folder also holds earlier discarded takes).

## Decisions needed from the owner
1. May the 24 recordings and their derived files (Tier B, except photographs) be shared with the reviewer(s), and through which channel (for example a private university file share)? Default: not shared.
2. May the own-photograph material be shared? Default: not shared.
3. Which licence, if any, for Tier A? Default: none assigned.
4. May the display and demonstration videos be shared? Default: not shared.

## Reproduction scope (tested 2026-11-12)
| Who has what | What can be reproduced | Tested |
|---|---|---|
| **Tier A only** (fresh clone + metadata package) | all tests (83 Python, 112 JVM (counts re-checked 3 Dec 2026)), the build, the figures and the comparison table from the committed result files (byte-identical), the report's number checks (`crosscheck.py`), link checks | yes (fresh clone) |
| **Tier A + Tier B** | the above plus recomputation of every Week 6/7 table from the raw logs: paired per-clip report, failure classification, pilot verification, pilot metrics; outputs byte-identical to the committed ones | yes: from `private_dataset_package`: 99/99 event-run rows, failure classes, 2 x 51 clips and 2 x 459 runs verified, own-photo metrics identical |
| Tier A + B + the phone and glasses | the replays themselves (144 + 459 + 459 runs) and live sessions | the runs were executed on the owner's Pixel 10a; re-execution on another device would give different timing (the compute state varied between 60-80 ms and 237 ms per inference) |
A reviewer without Tier B can check the arithmetic and the code but **cannot** re-derive the numbers from raw inputs, and cannot run the replays.
