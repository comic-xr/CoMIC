#!/bin/bash
# Week 7 supplementary experiment R005: P0 / P1 / P2 under a COMMON restricted inference budget.
#
#   bash tools/week7/run_cap.sh CAP_MS REPEATS [dev|test] [--build]
#
# Same replay driver, clips, detector, frozen P2 threshold and shuffle seed as Week 6; the only change is the common
# inference-start cap (FrameScheduler minStartIntervalNs, via Week5ReplayTest start_cap_ms): two inference starts are
# never closer than CAP_MS, identically for every policy. This is a restricted compute budget imposed in software,
# NOT a measurement of thermal throttling. Pre-registered in docs/research-decisions.md (D-W7-03) before any run.
# Label: week7_cap<CAP_MS>_<set>. Resumable like run_week6.sh (rerun the same command after an interruption).
# Output: $W/phone/<label>/ and $W/run_log.txt, W = ~/Downloads/week7_work. Week 6 outputs are never touched.
set -u
CAP=${1:-}; REPEATS=${2:-}; SET=${3:-test}; BUILD=${4:-}
[[ "$CAP" =~ ^[0-9]+$ && "$CAP" -gt 0 && "$REPEATS" =~ ^[0-9]+$ ]] || { echo "usage: run_cap.sh CAP_MS REPEATS [dev|test] [--build]"; exit 2; }
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"
case "$SET" in
  dev) KEY=development ;;
  test) KEY=test ;;
  *) echo "set must be dev or test"; exit 2 ;;
esac
LABEL=week7_cap${CAP}_$SET
mkdir -p "$W/phone"
log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" | tee -a "$W/run_log.txt"; }
[ "$("$ADB" get-state 2>/dev/null)" = "device" ] || { log "BLOCKED: phone not connected (adb get-state != device)"; exit 1; }
CLIPS=$(python3 -I -c "import json,sys;print(','.join(json.load(open(sys.argv[1]))[sys.argv[2]]))" "$REPO/docs/week5-data/split.json" "$KEY")
THR=$(python3 -I -c "import json,sys;print('%.6f'%json.load(open(sys.argv[1]))['p2_threshold'])" "$REPO/docs/week5-data/frozen_settings.json")
log "label=$LABEL cap_ms=$CAP clips=$(echo "$CLIPS" | tr ',' '\n' | wc -l | tr -d ' ') threshold=$THR repeats=$REPEATS"
for c in $(echo "$CLIPS" | tr ',' ' '); do
  "$ADB" shell "run-as $APP ls files/clips/$c/frames.rbf" </dev/null >/dev/null 2>&1 || { log "BLOCKED: clip $c missing on phone"; exit 1; }
done
if [ "$BUILD" = "--build" ]; then
  JH=$(sed -n 's/^java.home=//p' "$REPO/.gradle/config.properties" 2>/dev/null); [ -d "$JH" ] || JH="$HOME/Library/Java/JavaVirtualMachines/jbr-21.0.11/Contents/Home"
  export JAVA_HOME="$JH" PATH="$JH/bin:$PATH"
  (cd "$REPO" && ./gradlew --console=plain testDebugUnitTest assembleDebug assembleDebugAndroidTest > "$W/build_$LABEL.log" 2>&1) || { log "BUILD FAILED -> $W/build_$LABEL.log"; exit 1; }
  "$ADB" install -r -t "$REPO/app/build/outputs/apk/debug/app-debug.apk" </dev/null >/dev/null &&
    "$ADB" install -r -t "$REPO/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk" </dev/null >/dev/null || { log "INSTALL FAILED"; exit 1; }
  log "built + installed commit $(git -C "$REPO" rev-parse --short HEAD) (dirty: $(git -C "$REPO" status --porcelain | wc -l | tr -d ' ') entries)"
fi
"$ADB" shell svc power stayon usb </dev/null >/dev/null 2>&1
log "start $LABEL (resume=1, shuffle_seed=692, battery: $("$ADB" shell dumpsys battery </dev/null | sed -n 's/^ *temperature: //p' | tr -d '\r') dC)"
"$ADB" shell am instrument -w -r -e class $APP.detection.Week5ReplayTest -e mode replay -e label $LABEL -e clips "$CLIPS" \
  -e policies P0,P1,P2 -e thresholds "$THR" -e repeats "$REPEATS" -e shuffle_seed 692 -e resume 1 -e start_cap_ms "$CAP" \
  $APP.test/androidx.test.runner.AndroidJUnitRunner </dev/null >> "$W/phone/instr_$LABEL.log" 2>&1
RES=$(grep -E "^OK|FAILURES" "$W/phone/instr_$LABEL.log" | tail -1)
log "instrumentation finished: ${RES:-no OK/FAILURES line} (battery: $("$ADB" shell dumpsys battery </dev/null | sed -n 's/^ *temperature: //p' | tr -d '\r') dC)"
"$ADB" exec-out run-as $APP sh -c "cd files/week5 && tar cf - $LABEL" </dev/null | tar xf - -C "$W/phone/"
"$ADB" shell svc power stayon false </dev/null >/dev/null 2>&1
N=$(find "$W/phone/$LABEL" -name stats.json | wc -l | tr -d ' ')
P=$(grep -c . "$W/phone/$LABEL/plan.txt" 2>/dev/null || echo 0)
log "pulled $LABEL: $N of $P planned runs have stats.json"
[ "$N" = "$P" ] && [ "$P" -gt 0 ]
