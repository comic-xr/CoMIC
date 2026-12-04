# Week 7, T4b: detection-to-glasses-display evidence (2026-11-12)

Question: when the detector sees the bottle, does the phone send a card to the glasses under each policy? What exists, and what does not.

## What was recorded (one recording per policy)
Each: the wearer holds the bottle steady in view for about 5 s at three timed moments (0:08, 0:23, 0:38 on the timer `tools/week7/live_timer.html`, mode `rec`), bottle out of view otherwise,
about 70 s of stream; the phone screen was recorded from the Mac (`tools/week7/display_screenrec.sh`, `adb screenrecord`, 80 s) and the phone log and frame ledger were saved and checked
(`tools/week7/live_session_check.py`, 9 checks). These are **separate from the 9 live sessions** (own folder `~/Downloads/week7_work_display/`) and are not part of their counts. No second camera was available, so **the glasses' display itself was not filmed**.

| Recording | Policy | Stream | Cards sent (bursts) | Display errors | Clears ok | Phone-screen video |
|---|---|---|---|---|---|---|
| 1 | P2 | restarted once (a 29 s stream, then 71 s) | 10 (5, 3, 2) | 0 | 3 | 69 MB, covers holds 1 and 2 (hold 1 verified by frames at 58-60 s) |
| 2 | P1 | restarted once (a 33 s stream, then 73 s) | 3 (2, 1) | 0 | 2 | 128 MB, starts in the first stream, covers the first part of the real run |
| 3 | P0 | one stream, 72 s | 12 (4, 4, 4) | 0 | 3 | 144 MB, one stream, covers the whole run |
Check files and the card log lines: `docs/week7-data/display/rec{1_P2,2_P1,3_P0}/`. Videos (341 MB) stay outside git in `~/Downloads/week7_work_display/live/*/phone_screen.mp4`.
A card is sent at most once per second; a burst is the cards sent during one hold, and each burst ended with the card cleared 5 s later (`display_cleared ok=true`). In recording 2 only two bursts exist for three intended holds
(the cause is unknown: the hold may have been missed or the detector may not have reached 0.5).

## What this shows
- For each of P0, P1 and P2 the log shows detections reaching the glasses-display call: every card attempt maps to a processed frame the detector reported as a bottle, no display error was logged, and every burst was followed by a successful clear.
- The phone-screen video shows the app preview and the bottle held in view at the times the log shows the cards.

## What it does not show
- **The card on the glasses.** The app does not log a success line per send, and the phone screen does not mirror the glasses display, so "the glasses displayed a card" rests on the log (no error, successful clear) and on the wearer's report. **The wearer kept no count during the recordings.** Afterwards, from memory and explicitly as a rough guess, the wearer reported seeing about 2 cards in recording 1 (P2), 1 or 2 in recording 2 (P1) and 1 or 2 in recording 3 (P0). This is a recollection, not an observation record, and is not used as a measurement.
For comparison, the phone log shows 3 bursts of cards (one per hold) in recording 1, 2 bursts in recording 2 and 3 bursts in recording 3, so the wearer's recollection is the same order but is a little lower in each case, which is what missed or forgotten cards would give; it does not confirm the log exactly. A card seen on the glasses is therefore reported by the wearer as appearing at least once under every policy, but not verified on video. The card counts in the table are the phone's log of cards sent.
- Display latency (no instrument) is not measured and must not be claimed.
- A glasses point-of-view recording (the glasses camera, from the app's Record button) was not made; it would show the bottle but not the display.

## Added 2026-11-12 (second pass)
- **Correction (log retention) - supersedes an earlier hypothesis.** The Android logcat ring buffer was dumped only after each 120 s session and, because the app logs every inference, it kept only the **last 30-97 s** of the app's log in the nine live sessions
  (first retained app line at 82, 45, 43, 32, 49, 30, 29, 51 and 33 s of sessions 1-9). Therefore (a) the "cards attempted" counts in `week7-live-results.md` are **lower bounds**, (b) "no display error" holds only for the retained window, and (c) the earlier statement that
  cards arrived 18-83 s after the first detection, and the hypothesis of a display-readiness delay, were an artefact of the lost log, not a finding. For session 7 (P1) both detections (at about 11 s) fall before the retained window (from 29 s), so whether a card was sent for them is **unknown**, not "no card".
  The ledger (frames, detections, scheduling) is complete in every session because it is written by the app, not by logcat. The three display recordings (70 s) are complete or nearly so (first retained app line at 0, 13 and 6 s; recording 2 may have lost its first card or two).
  `tools/week7/live_session.sh` now streams logcat to a file for the whole session, so future sessions keep the full log.
- **Demonstration video.** `tools/week7/demo_overlay.py` makes a 60 s video from the clean P0 recording (one stream) with a "CARD SENT TO GLASSES (phone log)" banner at each logged card (12 cards, within about 0.5 s; checked by the bottle's appearance in the video against the detections). It is derived from real footage and the log; the glasses display is not in it. File: `~/Downloads/week7_work_display/live/s04-P0/demo_P0_overlay.mp4` (2.3 MB, outside git).
- **Filming the glasses display:** `tools/week7/webcam_record.sh` records the Mac's own camera ("MacBook Air Camera"); the first capture waits for the macOS camera permission, which needs the user. Not done.

## Status for the requirement "detection-to-display validation and demonstration"
Partially completed: log evidence for all three policies and phone-screen video; **no video of the glasses display**.
