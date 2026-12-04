#!/bin/bash
# Week 7 T4a/T4b: helper for ONE live glasses session (the wearer follows the cue sheet; this script only sets up and collects).
#
#   bash tools/week7/live_session.sh prepare N        set the markers of session N from the cue sheet, force-stop, clear logcat, open the app, print the cues
#   bash tools/week7/live_session.sh finish N        after the session: save logcat, pull the new ledger files, run the checks
#
# N = session number in docs/week7-data/live_trial_cue_sheet.csv (the policy comes from the sheet; seed 692 order).
# Output: $WEEK7_WORK/live/sNN-POLICY/{before.txt, logcat.txt, ledger/*.jsonl, check.json, check.txt, analyze.txt, stats.txt}, default ~/Downloads/week7_work.
# The wearer starts and stops the stream in the app (Connect, start stream; stop at the end of the 120 s). Nothing here touches the 24 original clips.
set -u
CMD=${1:-}; N=${2:-}
[ -n "$N" ] || { echo "usage: live_session.sh prepare|finish N"; exit 2; }
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"
SHEET="$REPO/docs/week7-data/live_trial_cue_sheet.csv"
POL=$(python3 -I - "$SHEET" "$N" <<'E'
import csv, sys
p = {r["policy"] for r in csv.DictReader(open(sys.argv[1])) if r["session"] == sys.argv[2]}
print(p.pop() if len(p) == 1 else "")
E
)
[ -n "$POL" ] || { echo "session $N not in $SHEET"; exit 2; }
D="$W/live/s$(printf %02d "$N")-$POL"
THR=$(python3 -I -c "import json,sys;print('%.6f'%json.load(open(sys.argv[1]))['p2_threshold'])" "$REPO/docs/week5-data/frozen_settings.json")
[ "$("$ADB" get-state 2>/dev/null)" = "device" ] || { echo "BLOCKED: phone not connected"; exit 1; }
"$ADB" shell "run-as $APP ls files" </dev/null >/dev/null 2>&1 || { echo "BLOCKED: app storage not readable. Unlock the phone."; exit 1; }
ra() { "$ADB" shell "run-as $APP $*" </dev/null; }

case "$CMD" in
  prepare)
    mkdir -p "$D"
    "$ADB" shell am force-stop $APP </dev/null
    ra rm -f files/scheduler_policy_p1 files/scheduler_policy_p2 files/p2_threshold files/record_clip
    case "$POL" in
      P1) ra touch files/scheduler_policy_p1 ;;
      P2) ra touch files/scheduler_policy_p2; "$ADB" shell "run-as $APP sh -c 'echo $THR > files/p2_threshold'" </dev/null ;;
    esac
    ra touch files/log_change_score
    ra ls files/frame_events > "$D/before.txt"
    "$ADB" shell dumpsys battery </dev/null | grep -E "level|temperature" | tr -d '\r' > "$D/battery_before.txt"
    "$ADB" logcat -c </dev/null
    # keep the whole session's log: the app logs every inference, so a dump after the session holds only its last 30-97 s
    nohup "$ADB" logcat -v threadtime > "$D/logcat_stream.txt" 2>/dev/null </dev/null &
    echo $! > "$D/logcat.pid"
    "$ADB" shell am start -n $APP/.MainActivity </dev/null >/dev/null
    echo "markers now: $(ra ls files | tr '\n' ' ')"
    echo "policy $POL, session $N, battery/temp: $(tr '\n' ' ' < "$D/battery_before.txt")"
    echo "Open the app, Connect, start the stream. Then follow the cues (seconds from stream start):"
    python3 -I - "$SHEET" "$N" <<'E'
import csv, sys
for r in csv.DictReader(open(sys.argv[1])):
    if r["session"] == sys.argv[2]:
        print(f'  {r["condition"]:11s} block {r["block_start_s"]:>3s}-{r["block_end_s"]:>3s} s  cue {r["cue"]} at {r["cue_time_s"]:>3s} s: {r["instruction"]}')
E
    echo "Stop the stream after 120 s, then run: bash tools/week7/live_session.sh finish $N"
    ;;
  finish)
    [ -f "$D/before.txt" ] || { echo "no prepare for session $N"; exit 1; }
    mkdir -p "$D/ledger"
    if [ -f "$D/logcat.pid" ]; then sleep 1; kill "$(cat "$D/logcat.pid")" 2>/dev/null; sleep 1; cp "$D/logcat_stream.txt" "$D/logcat.txt"; else "$ADB" logcat -d </dev/null > "$D/logcat.txt"; fi
    "$ADB" shell dumpsys battery </dev/null | grep -E "level|temperature" | tr -d '\r' > "$D/battery_after.txt"
    NEW=0
    for f in $(ra ls files/frame_events | tr -d '\r'); do
      grep -qx "$f" "$D/before.txt" && continue
      "$ADB" exec-out "run-as $APP cat files/frame_events/$f" </dev/null > "$D/ledger/$f"; NEW=$((NEW+1))
    done
    echo "pulled $NEW new ledger file(s) into $D/ledger"
    [ "$NEW" -gt 0 ] || { echo "NOT COMPLETE: no new ledger (was the stream started?)"; exit 1; }
    # The wearer may restart the stream before the real run: every file but the largest is an aborted attempt, kept apart in ledger_aborted/ and not counted.
    MAIN=$(ls -S "$D"/ledger/*.jsonl | head -1); mkdir -p "$D/ledger_aborted"
    for f in "$D"/ledger/*.jsonl; do [ "$f" = "$MAIN" ] || { mv "$f" "$D/ledger_aborted/"; echo "aborted attempt set aside: $(basename "$f")"; }; done
    python3 -I "$REPO/tools/week3/analyze_frame_events.py" "$D"/ledger/*.jsonl > "$D/analyze.txt" 2>&1
    for f in "$D"/ledger/*.jsonl; do echo "== $f"; python3 -I "$REPO/tools/week3/live_ledger_stats.py" "$f" "$D/logcat.txt"; done > "$D/stats.txt" 2>&1
    python3 -I "$REPO/tools/week7/live_session_check.py" "$POL" "$D"/ledger/*.jsonl --log "$D/logcat.txt" --out "$D/check.json" | tee "$D/check.txt"
    ;;
  *) echo "usage: live_session.sh prepare|finish N"; exit 2 ;;
esac
