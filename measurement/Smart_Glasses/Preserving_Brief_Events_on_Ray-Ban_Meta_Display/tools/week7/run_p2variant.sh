#!/bin/bash
# Week 7 supplementary experiment R016: P2 variant (strict = Week 6 P2, recent = recency-aware protected slot) vs P0.
#
#   bash tools/week7/run_p2variant.sh strict|recent REPEATS [--build]
#
# DEVELOPMENT clips only (the script has no held-out option on purpose). Same replay driver, detector, frozen P2 threshold
# and shuffle seed as Week 6, no start cap. Policies P0 and P2 (P0 = in-session compute-state baseline).
# Pre-registered in docs/research-decisions.md (D-W7-08) before any run.
# Label: week7_p2<variant>_dev. Resumable like run_week6.sh. Output: $W/phone/<label>/ and $W/run_log.txt,
# W = ~/Downloads/week7_work. Week 6 outputs are never touched.
set -u
VARIANT=${1:-}; REPEATS=${2:-}; BUILD=${3:-}; SET=dev
[[ "$VARIANT" =~ ^(strict|recent)$ && "$REPEATS" =~ ^[0-9]+$ ]] || { echo "usage: run_p2variant.sh strict|recent REPEATS [--build]"; exit 2; }
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"
KEY=development
LABEL=week7_p2${VARIANT}_$SET
mkdir -p "$W/phone"
log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" | tee -a "$W/run_log.txt"; }
[ "$("$ADB" get-state 2>/dev/null)" = "device" ] || { log "BLOCKED: phone not connected (adb get-state != device)"; exit 1; }
CLIPS=$(python3 -I -c "import json,sys;print(','.join(json.load(open(sys.argv[1]))[sys.argv[2]]))" "$REPO/docs/week5-data/split.json" "$KEY")
THR=$(python3 -I -c "import json,sys;print('%.6f'%json.load(open(sys.argv[1]))['p2_threshold'])" "$REPO/docs/week5-data/frozen_settings.json")
log "label=$LABEL p2_variant=$VARIANT clips=$(echo "$CLIPS" | tr ',' '\n' | wc -l | tr -d ' ') threshold=$THR repeats=$REPEATS"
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
  -e policies P0,P2 -e thresholds "$THR" -e repeats "$REPEATS" -e shuffle_seed 692 -e resume 1 -e p2_variant "$VARIANT" \
  $APP.test/androidx.test.runner.AndroidJUnitRunner </dev/null >> "$W/phone/instr_$LABEL.log" 2>&1
RES=$(grep -E "^OK|FAILURES" "$W/phone/instr_$LABEL.log" | tail -1)
log "instrumentation finished: ${RES:-no OK/FAILURES line} (battery: $("$ADB" shell dumpsys battery </dev/null | sed -n 's/^ *temperature: //p' | tr -d '\r') dC)"
"$ADB" exec-out run-as $APP sh -c "cd files/week5 && tar cf - $LABEL" </dev/null | tar xf - -C "$W/phone/"
"$ADB" shell svc power stayon false </dev/null >/dev/null 2>&1
N=$(find "$W/phone/$LABEL" -name stats.json | wc -l | tr -d ' ')
P=$(grep -c . "$W/phone/$LABEL/plan.txt" 2>/dev/null || echo 0)
log "pulled $LABEL: $N of $P planned runs have stats.json"
[ "$N" = "$P" ] && [ "$P" -gt 0 ]
