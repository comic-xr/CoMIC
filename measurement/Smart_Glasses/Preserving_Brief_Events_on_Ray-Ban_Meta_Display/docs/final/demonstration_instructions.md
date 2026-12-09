# Demonstration: glasses camera -> phone detector -> glasses card

What exists, what does not, and how to record the missing piece. Evidence classes are kept apart: a log line that a card was **sent** is not proof that it was **visible**.

## What exists (verified)
| Evidence | Where | What it proves |
|---|---|---|
| Nine two-minute live sessions (P0, P1, P2 x 3), ledger checks pass | `docs/week7-live-results.md`, `docs/week7-data/live/` | camera -> phone -> detector -> scheduler works live under each policy; frames bounded and logged |
| Three 70 s display recordings: logs (12 / 3 / 10 card sends for P0 / P1 / P2, no display error, successful clears) + phone-screen video | `docs/week7-display-evidence.md`, `docs/week7-data/display/`; videos in `~/Downloads/week7_work_display/live/*/phone_screen.mp4` (outside git) | the phone sent cards for detections under each policy |
| Demonstration video with log overlay (P0 recording, 60 s, 12 card sends marked) | `~/Downloads/week7_work_display/live/s04-P0/demo_P0_overlay.mp4`; tool `tools/week7/demo_overlay.py` | the bottle in the real preview and the logged card sends at the same times; the overlay is drawn from the log |
| Wearer's recollection of cards seen: about 2, 1-2, 1-2 | `docs/week7-display-evidence.md` | weak human observation; not a measurement |

## What is missing
A recording in which **the card is visible on the glasses**. Needs a second camera pointed at the glasses lens or display while the wearer holds the bottle in front of the glasses.
The Mac's camera ("MacBook Air Camera") can serve; the first capture triggers a macOS camera-permission dialog that only the user can accept.

## Status of the physical recording (2026-11-12, closure pass)
**Not recorded.** Two things block it, both outside the software: (1) the Pixel is not connected (`adb devices` lists nothing since 22:39); (2) macOS has not granted camera access to the process that runs the commands (a 2-second `ffmpeg -f avfoundation` capture waited 12 s with no frame and no error, which is what an unanswered permission dialog looks like). Permission is not assumed granted.

**Camera permission (user action).** Run the test capture once from your own Terminal window (`bash tools/week7/webcam_record.sh 5 /tmp/cam_test.mp4`) and click **Allow** in the dialog, or enable Terminal / the Claude app under System Settings > Privacy & Security > Camera. The capture is confirmed only when `/tmp/cam_test.mp4` exists and is longer than 0 s.

**Acceptance check (automatic part + one human step).** After a recording run `python3 -I tools/final/demo_verify.py SESSION_DIR POLICY VIDEO.mp4 OUT_DIR [--video-offset-s S]`. It checks the policy label, detections in the ledger, display_update lines tied to detected frames with no display error, a whole-session log, a playable video, and writes `OUT_DIR/contact_sheet.png` (frames at each logged card time).
Look at the contact sheet and the video: only if the card is visible on the glasses at those times add `--visual-confirmed` to get `PASS`. Without it the verdict is "display sent, visibility not verified". Applied to the existing P0 phone-screen recording the verdict is exactly that (the demo verdict file of the earlier review package (not part of this package)).

## How to record it (about 10 minutes)
1. Phone unlocked, plugged in, Pixel and glasses connected in the Meta AI app (Developer Mode on).
2. `bash tools/week7/live_session.sh prepare 4` (P0; use `1` for P2, `3` for P1) with `WEEK7_WORK=~/Downloads/week7_work_display` so the result is kept apart from the nine sessions. This sets the policy, restarts the app and now also records the **whole** logcat.
3. Open the app, **Connect**, check the preview. Sit facing the Mac with the glasses on; the glasses camera must see the bottle (hold it beside the Mac), and the Mac camera must see your face and the lens.
4. Test the camera first: `bash tools/week7/webcam_record.sh 5 /tmp/cam_test.mp4`. If it waits, accept the camera permission dialog, then rerun.
5. Start `bash tools/week7/webcam_record.sh 70 ~/Downloads/week7_work_display/webcam_P0.mp4` and, at once, **start the stream once** in the app. Open `tools/week7/live_timer.html?s=rec` and press START; hold the bottle steady for 5 s at the red cues (0:08, 0:23, 0:38).
6. At 1:10 stop the stream. `bash tools/week7/live_session.sh finish 4` (checks the ledger and the display chain).
7. Check the video: a card ("Recent sighting: bottle") must be visible at the times of `display_update` lines in the log (`logcat.txt`). Only then call the display validated.
8. Repeat for P1 (`3`) and P2 (`1`) if time allows; one policy is enough for a demonstration, the log evidence covers the others.

## Demonstration script (what the video should show, in order)
1. Glasses on and connected; app showing "Session: started / Stream: streaming". 2. The selected policy (marker file) and the P2 threshold 0.003121 if P2. 3. The bottle held into view; the phone preview shows it. 4. The phone log line `live event=display_update ... confidence=0.5x`. 5. The card on the glasses. 6. The card clearing after 5 s.

## Claims allowed and not allowed
Allowed: the card was sent (log), the preview video, the wearer's report. Only with step 7 satisfied: the card was visible on the glasses. Never: display latency, scene-to-display delay, battery or thermal results.
