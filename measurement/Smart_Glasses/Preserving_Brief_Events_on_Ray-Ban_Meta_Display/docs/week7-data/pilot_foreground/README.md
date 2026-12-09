# R007 foreground pilot (2026-11-12)

Command: `bash tools/week7/pilot_foreground.sh live-1793249525029 2` (development clip, P0 only, phone unlocked, screen on, Pixel 10a).
Rounds alternate: replay with the app in the background (`bg`, process cpuset `/foreground`) and with the app's activity launched on top (`fg`, cpuset `/top-app`).
Values are copied from `~/Downloads/week7_work/run_log.txt` (lines of 2026-11-12 16:45-16:46); the per-frame rows stay outside git with the other raw logs.
Result: median inference 234.7 / 233.6 ms in the background rounds and 91.7 / 89.9 ms with the app on top (live value 82-83 ms); 128 / 134 against 213 / 221 processed frames.
Limits: one development clip, P0 only, two rounds per condition; the cpuset is observed, not manipulated, so this shows that the app being on top coincides with live-like
inference time, not why. The Week 6 held-out replays were all run in the background mode (INFERRED from the replay procedure). Cited in `docs/final/report/main.tex`, Table II.
