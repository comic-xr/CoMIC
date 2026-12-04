#!/bin/bash
# Week 7 supplementary experiment T1: image-insertion pilot replays on the phone (P0, P1, P2 at the frozen P70 threshold).
#
#   bash tools/week7/run_insertion.sh push                 copy the generated clips to the phone (files/clips_insertion/, or files/clips_<INS_VARIANT>/)
#   bash tools/week7/run_insertion.sh reference [--build]  offline all-frame detector reference on a subset of the clips
#   bash tools/week7/run_insertion.sh replay REPEATS       replay of every clip x P0,P1,P2 x REPEATS (resumable, shuffle seed 692)
#
# Clips are SYNTHETIC derivatives of DEVELOPMENT recordings (tools/week7/insert_event.py); the 24 original clips are not used and are
# never touched. They live under files/clips_insertion on the phone, never in files/clips. Output: $W/phone/<label>/, log $W/run_log.txt,
# W = ~/Downloads/week7_work. Pre-registered in docs/research-decisions.md (D-W7-10) before the first replay.
set -u
CMD=${1:-}; ARG=${2:-}
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"
# INS_VARIANT=photo runs the same steps on the photograph dataset (clips in $W/photo_clips -> files/clips_photo, labels week7_photo_*).
V=${INS_VARIANT:-}
if [ -n "$V" ]; then SRC="$W/${V}_clips"; PDIR="clips_$V"; PILOT="week7_${V}_pilot"; REF="week7_${V}_reference"
else SRC="$W/insertion_clips"; PDIR="clips_insertion"; PILOT="week7_insertion_pilot"; REF="week7_insertion_reference"; fi
mkdir -p "$W/phone"
log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" | tee -a "$W/run_log.txt"; }
[ "$("$ADB" get-state 2>/dev/null)" = "device" ] || { log "BLOCKED: phone not connected"; exit 1; }
# After a reboot the app's credential-encrypted storage (/data/user/0) is not readable until the user has unlocked the phone once.
"$ADB" shell "run-as $APP ls files" </dev/null >/dev/null 2>&1 || { log "BLOCKED: app storage not readable (run-as failed). Unlock the phone once (PIN) after a reboot, then rerun."; exit 1; }
THR=$(python3 -I -c "import json,sys;print('%.6f'%json.load(open(sys.argv[1]))['p2_threshold'])" "$REPO/docs/week5-data/frozen_settings.json")
ALL=$(ls "$SRC" | tr '\n' ',' | sed 's/,$//')
instr() { # label, extra args...
  local label=$1; shift
  "$ADB" shell am instrument -w -r -e class $APP.detection.Week5ReplayTest -e clips_dir $PDIR -e label "$label" "$@" \
    $APP.test/androidx.test.runner.AndroidJUnitRunner </dev/null >> "$W/phone/instr_$label.log" 2>&1
  grep -E "^OK|FAILURES" "$W/phone/instr_$label.log" | tail -1
}
pull() { "$ADB" exec-out run-as $APP sh -c "cd files/week5 && tar cf - $1" </dev/null | tar xf - -C "$W/phone/"; }
case "$CMD" in
  push)
    "$ADB" shell "run-as $APP mkdir -p files/$PDIR" </dev/null
    for c in $(ls "$SRC"); do
      "$ADB" shell "rm -rf /data/local/tmp/ins_$c && mkdir -p /data/local/tmp/ins_$c" </dev/null
      "$ADB" push "$SRC/$c/frames.rbf" "$SRC/$c/manifest.json" /data/local/tmp/ins_$c/ </dev/null >/dev/null || { log "push failed for $c"; exit 1; }
      "$ADB" shell "run-as $APP rm -rf files/$PDIR/$c; run-as $APP mkdir -p files/$PDIR/$c; run-as $APP cp /data/local/tmp/ins_$c/frames.rbf /data/local/tmp/ins_$c/manifest.json files/$PDIR/$c/; rm -rf /data/local/tmp/ins_$c" </dev/null
    done
    HAVE=$("$ADB" shell "run-as $APP ls files/$PDIR" </dev/null | wc -l | tr -d ' ')
    log "pushed $(ls "$SRC" | wc -l | tr -d ' ') insertion clips; on phone: $HAVE"
    [ "$HAVE" = "$(ls "$SRC" | wc -l | tr -d ' ')" ] || { log "PUSH INCOMPLETE"; exit 1; }
    ;;
  reference)
    SUB=$(ls "$SRC" | grep -E '^ins-873475-' | tr '\n' ',' ; ls "$SRC" | grep -E '^ins-(733313|974103)-.*-(bottle|control)-36f$|^ins-(733313|974103)-reencode$' | tr '\n' ',')
    SUB=${SUB%,}
    log "reference run on $(echo "$SUB" | tr ',' '\n' | wc -l | tr -d ' ') clips (label $REF)"
    log "instrumentation: $(instr $REF -e mode reference -e clips "$SUB")"
    pull $REF; log "pulled $REF"
    ;;
  replay)
    REPEATS=${ARG:-3}
    "$ADB" shell svc power stayon usb </dev/null >/dev/null 2>&1
    log "replay start label=$PILOT clips=$(ls "$SRC" | wc -l | tr -d ' ') threshold=$THR repeats=$REPEATS (resume=1, shuffle_seed=692, battery $("$ADB" shell dumpsys battery </dev/null | sed -n 's/^ *temperature: //p' | tr -d '\r') dC)"
    log "instrumentation: $(instr $PILOT -e mode replay -e clips "$ALL" -e policies P0,P1,P2 -e thresholds "$THR" -e repeats "$REPEATS" -e shuffle_seed 692 -e resume 1)"
    pull $PILOT
    "$ADB" shell svc power stayon false </dev/null >/dev/null 2>&1
    N=$(find "$W/phone/$PILOT" -name stats.json | wc -l | tr -d ' ')
    P=$(grep -c . "$W/phone/$PILOT/plan.txt" 2>/dev/null || echo 0)
    log "pulled $PILOT: $N of $P planned runs have stats.json"
    [ "$N" = "$P" ] && [ "$P" -gt 0 ]
    ;;
  *) echo "usage: run_insertion.sh push|reference|replay [REPEATS]"; exit 2 ;;
esac
