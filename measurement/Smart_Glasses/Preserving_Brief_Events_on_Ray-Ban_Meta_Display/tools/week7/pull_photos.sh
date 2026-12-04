#!/bin/bash
# Week 7 T1b: copy the photos shared from the app's preview screen (Share writes them to the app cache) to the Mac.
#   bash tools/week7/pull_photos.sh           -> ~/Downloads/week7_work/photos/raw/*.jpg (oldest first), listed with time and size
# Then pick the two files and copy them to photos/bottle.jpg and photos/control.jpg (open them first; the order is the order taken).
set -u
ADB="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb"
APP=com.meta.wearable.dat.externalsampleapps.cameraaccess
OUT="${WEEK7_WORK:-$HOME/Downloads/week7_work}/photos/raw"
mkdir -p "$OUT"
LIST=$("$ADB" shell "run-as $APP ls -tr cache/images" </dev/null 2>/dev/null | tr -d '\r')
[ -n "$LIST" ] || { echo "no photos in the app cache: in the app capture a photo and tap Share on its preview, then close the share sheet"; exit 1; }
for f in $LIST; do
  "$ADB" exec-out "run-as $APP cat cache/images/$f" </dev/null > "$OUT/$f"
  echo "$OUT/$f  $(wc -c < "$OUT/$f" | tr -d ' ') bytes"
done
