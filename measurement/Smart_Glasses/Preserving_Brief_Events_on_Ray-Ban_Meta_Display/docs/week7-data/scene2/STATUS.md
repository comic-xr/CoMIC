# Second-scene insertion pilot: status (2026-11-12)

**Built and validated; replay NOT completed (blocked by hardware).**
- Plan `plan_scene2.json` (dataset `w7_insertion_scene2_v1`): same design, bases and timing as the stand-in pilot; stills = frame 529 (bottle, motion-blurred, offline score 0.61) and frame 474 (the same room, different camera angle, no bottle) of development clip `live-1793313289553`; box [338, 378, 433, 674]. No held-out clip is used.
- 51 clips built (24 positive, 27 negative), `validation.json` all_ok true, annotations and manifest written; 51 clips on the phone in `files/clips_scene2`.
- Replay: the offline reference was started on the phone (22:26) but the phone lost its USB connection at 22:39 (`adb: no devices/emulators found`; run_log "BLOCKED: phone not connected"); the instrumentation returned no results. No scene-2 reference or replay data exist, and none is reported.
- Resume (phone connected, unlocked, USB debugging allowed; about 1.5 h, resumable):
  ```bash
  INS_VARIANT=scene2 bash tools/week7/run_insertion.sh reference
  INS_VARIANT=scene2 bash tools/week7/run_insertion.sh replay 3
  W7=~/Downloads/week7_work
  python3 -I tools/week6/week6_metrics.py docs/week7-data/scene2/annotations_insertion.csv $W7/scene2_clips $W7/phone/week7_scene2_pilot docs/week7-data/scene2/pilot_metrics
  python3 -I tools/week7/insertion_analysis.py docs/week7-data/scene2/pilot_metrics $W7/phone/week7_scene2_pilot docs/week7-data/scene2 docs/week7-data/scene2/pilot_analysis
  python3 -I tools/final/verify_pilots.py scene2 docs/week7-data/scene2 $W7/scene2_clips $W7/phone/week7_scene2_pilot docs/review-packages/final/verification/pilot_scene2.json
  python3 -I tools/final/make_figures.py && python3 -I tools/final/summarize_pilots.py docs/final/pilot_tables.md
  ```
  The second scene was generated and validated but never replayed, so the final report does not count it as an evaluated set.

## Closure pass check (2026-11-12 22:56)
`adb devices` still lists no device; the phone has not been reconnected. No scene-2 stage beyond input preparation, validation and the phone transfer is complete (the offline reference run was interrupted; no reference or replay output was pulled). Nothing was run. The Tier B private package contains the scene-2 clips (`insertion_clips/scene2`) so the run can be resumed with the commands above once the phone is connected.
