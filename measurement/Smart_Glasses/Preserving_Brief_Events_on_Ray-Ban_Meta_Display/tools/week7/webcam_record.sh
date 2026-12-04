#!/bin/bash
# Week 7 T4b: records the Mac's own camera (device 0, "MacBook Air Camera") so the glasses display can be filmed without a second phone.
#   bash tools/week7/webcam_record.sh SECONDS OUT.mp4
# Sit in front of the Mac, wear the glasses, and hold the bottle so the glasses camera sees it while the Mac camera sees your face and the lens.
# macOS asks for camera permission the first time (a dialog on the screen); until it is allowed the command waits. Check the picture with a short test first.
set -u
SECS=${1:?seconds}; OUT=${2:?output.mp4}
ffmpeg -v error -y -f avfoundation -framerate 30 -video_size 1280x720 -i "0" -t "$SECS" -c:v libx264 -crf 26 -preset veryfast -an "$OUT" && echo "saved $OUT"
