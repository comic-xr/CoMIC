#!/bin/bash
# Week 7 pilot R007: does replay inference time depend on whether the app is in the foreground (top-app) during `am instrument`?
#
#   bash tools/week7/pilot_foreground.sh CLIP_ID [ROUNDS]     (development clip only; P0 only; no held-out clip is used)
#
# Why: live runs (Week 3: median 59 ms, Week 4: 83 ms per inference) and replay runs (Week 5/6: ~237 ms, offline reference
# 242 ms) use the same detector code (BottleDetector.kt unchanged since Week 2). `am instrument` runs the app process with the
# test runner in front; the process was observed in cpuset "foreground", not "top-app" (ROUNDS alternate: background, then the
# app's activity launched on top during the replay). Result = mean/median inference_ms per round from the per-frame rows, plus
# the cpuset of the process, so the effect (or its absence) is measured, not assumed.
# Output: $W/phone/pilot_fg_<mode>_<n>/  and a summary line per round in $W/run_log.txt.
set -u
CLIP=${1:?clip id}; ROUNDS=${2:-2}
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"; mkdir -p "$W/phone"
log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" | tee -a "$W/run_log.txt"; }
[ "$("$ADB" get-state 2>/dev/null)" = "device" ] || { log "BLOCKED: phone not connected"; exit 1; }
"$ADB" shell svc power stayon usb </dev/null >/dev/null 2>&1
"$ADB" shell input keyevent KEYCODE_WAKEUP </dev/null >/dev/null 2>&1
for n in $(seq 1 "$ROUNDS"); do
  for MODE in bg fg; do
    LABEL=pilot_fg_${MODE}_$n
    "$ADB" shell "run-as $APP rm -rf files/week5/$LABEL" </dev/null >/dev/null 2>&1
    log "pilot $LABEL clip=$CLIP policy=P0 start (temp $("$ADB" shell dumpsys battery </dev/null | sed -n 's/^ *temperature: //p' | tr -d '\r') dC)"
    "$ADB" shell am instrument -w -r -e class $APP.detection.Week5ReplayTest -e mode replay -e label $LABEL -e clips "$CLIP" \
      -e policies P0 -e repeats 1 $APP.test/androidx.test.runner.AndroidJUnitRunner </dev/null >> "$W/phone/instr_$LABEL.log" 2>&1 &
    IPID=$!
    sleep 8
    if [ "$MODE" = fg ]; then "$ADB" shell am start -n $APP/.MainActivity </dev/null >/dev/null 2>&1; sleep 2; fi
    PID=$("$ADB" shell pidof $APP </dev/null | awk '{print $1}')
    CG=$("$ADB" shell "cat /proc/$PID/cgroup" </dev/null | tr -d '\r' | sed -n 's/^3:cpuset:/cpuset=/p')
    log "pilot $LABEL pid=$PID $CG"
    wait $IPID
    "$ADB" exec-out run-as $APP sh -c "cd files/week5 && tar cf - $LABEL" </dev/null | tar xf - -C "$W/phone/"
    python3 -I - "$W/phone/$LABEL" "$LABEL" <<'EOF' | tee -a "$W/run_log.txt"
import glob, json, statistics, sys
rows = [json.loads(l) for f in glob.glob(sys.argv[1] + "/*/*/frame_events/*.jsonl") for l in open(f) if l.strip()]
inf = [r["inference_ms"] for r in rows if r.get("outcome") == "processed" and r.get("inference_ms") is not None]
print("pilot %s processed=%d inference_ms mean=%.1f median=%.1f p90=%.1f" % (
    sys.argv[2], len(inf), statistics.mean(inf), statistics.median(inf), sorted(inf)[int(.9 * len(inf))]))
EOF
    "$ADB" shell input keyevent KEYCODE_HOME </dev/null >/dev/null 2>&1
  done
done
"$ADB" shell svc power stayon false </dev/null >/dev/null 2>&1
