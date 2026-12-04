#!/bin/bash
# Week 7 T4b: records the PHONE screen (adb screenrecord) from the moment a new live stream starts, for display-evidence sessions where no second camera is available.
#   bash tools/week7/display_screenrec.sh N SECONDS     (after `live_session.sh prepare N` with the same WEEK7_WORK)
# Output: $WEEK7_WORK/live/sNN-POLICY/phone_screen.mp4. Shows the app (preview, detections); it does NOT show the glasses display.
set -u
N=${1:?session}; SECS=${2:-80}
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
W="${WEEK7_WORK:-$HOME/Downloads/week7_work}"
D=$(ls -d "$W"/live/s$(printf %02d "$N")-* | head -1)
BEFORE=$(sort "$D/before.txt" | tr -d '\r')
while :; do
  NOW=$("$ADB" shell "run-as $APP ls files/frame_events" </dev/null | tr -d '\r' | sort)
  [ "$(comm -13 <(echo "$BEFORE") <(echo "$NOW") | wc -l | tr -d ' ')" -gt 0 ] && break
  sleep 0.3
done
echo "stream detected $(date +%T)"
"$ADB" shell screenrecord --time-limit "$SECS" /sdcard/Download/display_rec_$N.mp4 </dev/null
sleep 1
"$ADB" pull /sdcard/Download/display_rec_$N.mp4 "$D/phone_screen.mp4" && "$ADB" shell rm /sdcard/Download/display_rec_$N.mp4
echo "saved $D/phone_screen.mp4"
