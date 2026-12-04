#!/bin/bash
# Week 7 T4a: speaks the cue times of one live session from the Mac. Usage: bash tools/week7/live_cues.sh N
# Waits for the first new ledger file of the session (= the stream started), then counts 120 s from there and says each cue
# ("get ready" 3 s before, "now" at the cue time). Needs the Mac sound on. Run after `live_session.sh prepare N`.
set -u
N=${1:?session number}
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"
D=$(ls -d "$W"/live/s$(printf %02d "$N")-* | head -1)
BEFORE=$(sort "$D/before.txt" | tr -d '\r')
say "Session $N. Start the stream when ready."
while :; do
  NOW=$("$ADB" shell "run-as $APP ls files/frame_events" </dev/null | tr -d '\r' | sort)
  [ "$(comm -13 <(echo "$BEFORE") <(echo "$NOW") | wc -l | tr -d ' ')" -gt 0 ] && break
  sleep 0.4
done
T0=$(python3 -c 'import time;print(time.time())')
echo "stream detected at $(date +%T)"; afplay /System/Library/Sounds/Glass.aiff &
python3 -I - "$REPO/docs/week7-data/live_trial_cue_sheet.csv" "$N" > "$D/cues.txt" <<'P'
import csv, sys
for r in csv.DictReader(open(sys.argv[1])):
    if r["session"] == sys.argv[2]:
        print(r["cue_time_s"], "lift the bottle" if r["condition"] == "stationary" else "turn your head")
P
while read -r t what; do
  python3 -c "import time,sys;time.sleep(max(0,$T0+$t-3-time.time()))"; say "get ready"
  python3 -c "import time,sys;time.sleep(max(0,$T0+$t-time.time()))"; afplay /System/Library/Sounds/Ping.aiff; say "now, $what"
done < "$D/cues.txt"
python3 -c "import time,sys;time.sleep(max(0,$T0+60-time.time()))" ; 
python3 -c "import time,sys;time.sleep(max(0,$T0+120-time.time()))"; afplay /System/Library/Sounds/Glass.aiff; say "Time is up. Stop the stream."
echo done
