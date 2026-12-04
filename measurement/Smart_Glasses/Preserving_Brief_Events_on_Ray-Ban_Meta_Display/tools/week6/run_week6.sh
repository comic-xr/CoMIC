#!/bin/bash
# Week 6 replay comparison on the phone (no glasses needed): P0, P1 and P2 (frozen threshold) on recorded clips.
#
#   bash tools/week6/run_week6.sh dev  [--build]   development dry run: 8 S2 clips x 3 policies x 1 repeat  = 24 runs
#   bash tools/week6/run_week6.sh test [--build]   held-out comparison: 16 test clips x 3 policies x 3 repeats = 144 runs
#
# Split and threshold come from the tracked files docs/week5-data/split.json and frozen_settings.json (never typed by
# hand). Run order is shuffled with seed 692 (Week5ReplayTest shuffle_seed), so policies are interleaved over time and
# phone warm-up/heat does not favour one policy. The run is resumable: runs that already have stats.json on the phone
# are kept and only the rest are executed (Week5ReplayTest resume=1). To start a label from scratch, delete
# files/week5/<label> on the phone first. --build runs the JVM tests, builds and reinstalls both APKs (app data, i.e.
# the recorded clips, is kept by install -r).
# Output: $W/phone/<label>/ (pulled from the phone) and $W/run_log.txt.
set -u
SET=${1:-}; BUILD=${2:-}
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK6_WORK:-$HOME/Downloads/week6_work}"
case "$SET" in
  dev) KEY=development; LABEL=week6_dev; REPEATS=1 ;;
  test) KEY=test; LABEL=week6_test; REPEATS=3 ;;
  *) echo "usage: run_week6.sh dev|test [--build]"; exit 2 ;;
esac
mkdir -p "$W/phone"
log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" | tee -a "$W/run_log.txt"; }
[ "$("$ADB" get-state 2>/dev/null)" = "device" ] || { log "BLOCKED: phone not connected (adb get-state != device)"; exit 1; }
CLIPS=$(python3 -I -c "import json,sys;print(','.join(json.load(open(sys.argv[1]))[sys.argv[2]]))" "$REPO/docs/week5-data/split.json" "$KEY")
THR=$(python3 -I -c "import json,sys;print('%.6f'%json.load(open(sys.argv[1]))['p2_threshold'])" "$REPO/docs/week5-data/frozen_settings.json")
PHONE_THR=$("$ADB" shell "run-as $APP cat files/p2_threshold" </dev/null | tr -d '\r')
log "set=$SET label=$LABEL clips=$(echo "$CLIPS" | tr ',' '\n' | wc -l | tr -d ' ') threshold=$THR phone_p2_threshold=$PHONE_THR repeats=$REPEATS"
[ "$PHONE_THR" = "$THR" ] || log "WARNING: phone files/p2_threshold ($PHONE_THR) differs from frozen $THR (replays pass the threshold explicitly)"
for c in $(echo "$CLIPS" | tr ',' ' '); do
  "$ADB" shell "run-as $APP ls files/clips/$c/frames.rbf" </dev/null >/dev/null 2>&1 || { log "BLOCKED: clip $c missing on phone"; exit 1; }
done
if [ "$BUILD" = "--build" ]; then
  JH=$(sed -n 's/^java.home=//p' "$REPO/.gradle/config.properties" 2>/dev/null); [ -d "$JH" ] || JH="$HOME/Library/Java/JavaVirtualMachines/jbr-21.0.11/Contents/Home"
  export JAVA_HOME="$JH" PATH="$JH/bin:$PATH"
  (cd "$REPO" && ./gradlew --console=plain testDebugUnitTest assembleDebug assembleDebugAndroidTest > "$W/build_$LABEL.log" 2>&1) || { log "BUILD FAILED -> $W/build_$LABEL.log"; exit 1; }
  "$ADB" install -r -t "$REPO/app/build/outputs/apk/debug/app-debug.apk" </dev/null >/dev/null &&
    "$ADB" install -r -t "$REPO/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk" </dev/null >/dev/null || { log "INSTALL FAILED"; exit 1; }
  log "built + installed commit $(git -C "$REPO" rev-parse --short HEAD)"
fi
"$ADB" shell svc power stayon usb </dev/null >/dev/null 2>&1
log "start $LABEL (resume=1, shuffle_seed=692)"
"$ADB" shell am instrument -w -r -e class $APP.detection.Week5ReplayTest -e mode replay -e label $LABEL -e clips "$CLIPS" \
  -e policies P0,P1,P2 -e thresholds "$THR" -e repeats $REPEATS -e shuffle_seed 692 -e resume 1 \
  $APP.test/androidx.test.runner.AndroidJUnitRunner </dev/null >> "$W/phone/instr_$LABEL.log" 2>&1
RES=$(grep -E "^OK|FAILURES" "$W/phone/instr_$LABEL.log" | tail -1)
log "instrumentation finished: ${RES:-no OK/FAILURES line}"
"$ADB" exec-out run-as $APP sh -c "cd files/week5 && tar cf - $LABEL" </dev/null | tar xf - -C "$W/phone/"
"$ADB" shell svc power stayon false </dev/null >/dev/null 2>&1
N=$(find "$W/phone/$LABEL" -name stats.json | wc -l | tr -d ' ')
P=$(grep -c . "$W/phone/$LABEL/plan.txt" 2>/dev/null || echo 0)
log "pulled $LABEL: $N of $P planned runs have stats.json"
[ "$N" = "$P" ] && [ "$P" -gt 0 ]
