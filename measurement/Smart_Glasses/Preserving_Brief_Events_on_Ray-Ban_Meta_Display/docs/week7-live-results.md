# Week 7, T4a: live glasses sessions (2026-11-12)

Functional evidence that the path camera -> detector -> scheduler -> glasses display works under each policy. **Not a controlled comparison** of the policies
(live input timing, compute and the wearer's movements differ from the replays and from session to session; see `docs/week7-live-trial-protocol.md`).

## What was run
- 9 sessions of about 120 s, 3 per policy, in the cue-sheet order P2, P2, P1, P0, P2, P1, P1, P0, P0 (seed 692). Each: a 60 s stationary block (bottle lifted into view for about 1 s at 3 cued times)
  then a 60 s head-motion block (head turned across a bottle on a stand at 3 cued times). Cue times differ per session (`docs/week7-data/live_trial_cue_sheet.csv`). Wearer: the project owner.
- Phone: Pixel 10a on charger, app built from the Week 7 branch, policy chosen by marker files set by `tools/week7/live_session.sh prepare N`; P2 at the frozen P70 = 0.003121; change scores logged for every policy.
- Checks per session (`tools/week7/live_session_check.py`, 5 tests): policy matches, one row per frame, all frames finalized, dispatch time on every processed frame, ordered timestamps, queue depth within the policy capacity,
  every glasses card attempt maps to a processed, detected frame, no display error logged. **All 9 sessions pass** (`docs/week7-data/live/sNN-POLICY/check.txt`). Raw ledgers and logcat (29 MB) stay outside git in `~/Downloads/week7_work/live/`.
- Earlier runs are archived and not counted: a rehearsal pass (session 1, session 2 twice, a session 3 set-up that was never started) in `~/Downloads/week7_work/live_rehearsal/`, and one full run of the final session 1 in `live/s01-P2_attempt0/`
  that the wearer redid because of "a slight disturbance during recording". The rule was fixed before the final round: the first complete run of a session counts unless the wearer reports a fault; session 1 was redone for that reason.

## Results (`docs/week7-data/live/live_sessions_summary.csv`)
| Session | Policy | Frames | Span (s) | Processed | Frames detected | Inference median (ms) | Cards attempted | Display errors |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | P2 | 2873 | 120.5 | 1174 | 34 | 82.9 | 3 | 0 |
| 2 | P2 | 3010 | 126.5 | 1245 | 29 | 82.4 | 5 | 0 |
| 3 | P1 | 2888 | 121.1 | 1179 | 6 | 83.1 | 3 | 0 |
| 4 | P0 | 2936 | 123.6 | 1191 | 11 | 83.3 | 3 | 0 |
| 5 | P2 | 2972 | 125.0 | 1211 | 11 | 83.0 | 3 | 0 |
| 6 | P1 | 2974 | 125.3 | 1226 | 6 | 82.0 | 2 | 0 |
| 7 | P1 | 2924 | 123.0 | 1196 | 2 | 83.0 | **0** | 0 |
| 8 | P0 | 2954 | 124.4 | 1204 | 9 | 82.3 | 2 | 0 |
| 9 | P0 | 2915 | 122.7 | 1184 | 7 | 82.6 | 2 | 0 |
Totals per policy (3 sessions each): frames P0 8805, P1 8786, P2 8855; detected frames P0 27, P1 14, P2 74; cards attempted (in the retained log window, lower bounds) P0 7, P1 5, P2 11; display errors 0 in the retained windows.

## Reading it
- The path works for all three policies: every session ran about 2 minutes at about 24 frames per second, one inference worker, decoded size 504 x 896 throughout, no device-ended session, and no display error. Live inference ran at about 83 ms per frame (the replays ran at about 233 ms).
- "Frames detected" counts frames, not events: one lift produces several detected frames. The differences between policies here (P2 74, P0 27, P1 14) mix the policy with how the bottle was held and lit in each session, the cue times, and the wearer's practice; they are **not** evidence that one policy is better, and they do not contradict the replay results.
- Session 7 (P1): 2 detections at about 11 s; **no card is logged, but the logcat kept only the last 95 s of the session (from 29 s), so whether a card was sent is unknown.** Sessions 3 and 6 (P1) have cards logged.
- **Log retention limit.** The logcat dump kept only the last 30-97 s of each session (the app logs every inference), so "cards attempted" and "display errors" cover only that window and the card counts are lower bounds (`week7-display-evidence.md`). The frame ledger is complete.
- The count of "cleared ok" lines can differ from the cards attempted by one (a clear from the end of the previous stream or a clear that fell after the log was read).
- The app logs the attempt and failures but no success line per send, so "the glasses accepted a card" is inferred from no error and a following clear with ok = true; the direct evidence is a video of the display.

## Not done
- **Display video of the glasses.** Three recordings with phone-screen video and logs were made afterwards (`docs/week7-display-evidence.md`); the glasses display itself was not filmed (no second camera), so display validation stands on logs and phone-screen video.
- Display latency is not measured and is not claimed.
