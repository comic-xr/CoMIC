# Research handoff (for the next Claude Code session)

Written 2026-11-05 at the end of the Week 7 session; updated that evening after R016, and on 2026-11-10 after the supervisor requests T1-T4 (see `docs/week7-paired-failure-report.md`, `docs/week7-insertion-dataset.md`, `docs/review-packages/week7/`). If this file and the repository disagree, investigate; do not assume either is right.

## State
- Repo `~/AndroidStudioProjects/meta-wearables-dat-android/samples/RayBanScheduler`, remote `krxa14/RayBanScheduler` (private).
- `main` = `origin/main` = `8a3389f` (Week 6, untouched). Work branch `research/week7`, pushed to origin on 2026-11-05 (user-authorized; first pushed head `95eb0e9`, docs correction `016f3bd`), then on 2026-11-06 the R016 commits `628052a` (D-W7-08 pre-registration), `5f46368` (variant code) and `a3e972e` (R016 dev results) were pushed with the user's authorization. No PR opened, `main` untouched. Commits after `a3e972e` are LOCAL until the user authorizes another push: compare `git log --oneline origin/research/week7..research/week7`.
- Commits as `krxa14 <<author-email-redacted>>`, no Co-Authored-By line (user memory rule). Push only with explicit authorization; never force-push; never touch `docs/week6-data/`.
- Raw replay logs are outside git: `~/Downloads/week5_work/` (clips, offline reference, calibration runs), `~/Downloads/week6_work/phone/` (Week 6), `~/Downloads/week7_work/phone/` (Week 7). Phone: Pixel 10a serial 63261JEA315196 with the 24 clips under the app's `files/clips`; `files/p2_threshold` = 0.003121.

## Update 2026-11-10 (supervisor requests T1-T4)
Done without hardware: T3 independent recomputation and paired per-clip table (R020), T2 failure classification against the offline reference (R019), T1 pipeline + 51 clips + validation + pre-registration (R018, partial), T4 cue sheet and protocol (R021 prepared), reproduction guide (R023). Tests: Python 66 pass (11+5+11+20+19), JVM 112 pass.
**T1 replays done 2026-11-10** (phone unlocked): 459 runs, results and predictions judged in `docs/week7-insertion-results.md`. Remaining T1 work: real photographs (T1b); then T4a/T4b need the glasses.
Local commits after `fa08eb3` are NOT pushed until the user authorizes (check `git log --oneline origin/research/week7..research/week7`).
Open decisions for the supervisor: P85/P95 (R013), live-trial design interpretation (9 x 120 s sessions, each with a stationary and a head-motion block, or 18 split sessions), photographs for T1b, whether Week 7 conclusions need live compute (R007/R012).

## Constraints (do not change silently)
Frozen: P2 threshold P70 = 0.003121; split (dev = S2, test = S1 + S3, seed 692); frame-exact labels `docs/week6-data/annotations_frame_exact.csv`; detector EfficientDet-Lite0, bottle, 0.5, IMAGE, CPU, 1 worker; metrics definitions in `tools/week5/event_metrics.py` and `tools/week6/week6_metrics.py`. Never tune anything on the Week 6 held-out clips. P95 on held-out clips needs Ting Ting's approval. Do not enter device credentials; ask the user to unlock the phone.

## Read first
`docs/week7-report.md`, `docs/research-audit.md`, `docs/research-backlog.md`, `docs/research-progress.md`, `docs/research-decisions.md`, then `docs/week6-report.md`.

## Rerun to confirm state (about 10 minutes, no phone needed)
```bash
cd ~/AndroidStudioProjects/meta-wearables-dat-android/samples/RayBanScheduler
git status -sb && git log --oneline -6
for d in week3 week4 week5 week6 week7; do (cd tools/$d && python3 -I -m unittest discover -p 'test_*.py' 2>&1 | grep -E '^(Ran|OK|FAILED)'); done   # 11 5 11 20 2 = 49
./gradlew --console=plain testDebugUnitTest assembleDebug assembleDebugAndroidTest                                   # JVM 112
python3 -I tools/week7/paired_stats.py docs/week6-data/test/per_event.csv /tmp/p.json | head -5
```

## Open work in priority order
1. R007 (needs the user): unlock the phone, leave the screen on, run `bash tools/week7/pilot_foreground.sh live-1793249525029 2` (development clip, P0 only) and compare `bg` vs `fg` inference medians; confirm the `cpuset=` line says `top-app` for `fg`. Also ask the user whether they touched the phone around 17:44-17:52 on 2026-11-03 (Week 6 fast-compute episode, run order 75-88).
2. R012: if R007 shows live-like compute can be reproduced, rerun the primary P0/P1/P2 held-out comparison under it as a separate labelled experiment (144 runs, `tools/week6/run_week6.sh` pattern, new label, `verify_runs.py`, same metrics); pre-register first.
3. R009: short-event recordings (user, glasses): `docs/week7-short-event-protocol.md`, cue sheet `docs/week7-data/short_event_cue_sheet.csv`, validator `tools/week7/short_event_protocol.py validate`.
4. R016 (partly done): variant pre-registered (D-W7-08), implemented (`5f46368`) and run on dev clips; outcome D-W7-09 = not recommended for a held-out test (stale-at-onset share did not fall; +2 on-time event-runs inside noise). Next: only with a new, pre-registered design (e.g. an age limit on the protected frame or P95) and supervisor OK (R016c); any test belongs on new short-event clips (R009), never the Week 6 held-out clips.
5. R010 live glasses trial (`docs/week7-live-trial-protocol.md`), R013 P95 (approval), R017 500 ms cap, R015 generalisation.

## Stop conditions
Phone locked or disconnected (`adb get-state`), a verification failure you cannot explain, any step that would modify Week 6 artifacts, or a decision that needs Ting Ting. Write a truthful checkpoint instead of marking tasks done.

## At the end of the session
Update the five `docs/research-*.md` files, commit locally, and produce the 12-section handoff report again.
