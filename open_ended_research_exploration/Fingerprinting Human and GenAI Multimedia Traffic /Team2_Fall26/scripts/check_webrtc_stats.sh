#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

target="${1:-}"
[ -n "$target" ] || { echo "usage: bash scripts/check_webrtc_stats.sh <session label | session folder | logcat file>" >&2; exit 2; }

companion_log=""
sender_log=""
if [ -f "$target" ]; then
  companion_log="$target"
else
  dir="$target"
  [ -d "$dir" ] || dir="${SESSIONS_DIR:-data/captures/sessions}/$target"
  [ -d "$dir" ] || { echo "Not a logcat file, a session folder or a session label: $target" >&2; exit 2; }
  companion_log="$dir/logcat.txt"
  [ -f "$companion_log" ] || { echo "No logcat.txt in $dir" >&2; exit 2; }
  [ ! -f "$dir/sender/sender_logcat.txt" ] || sender_log="$dir/sender/sender_logcat.txt"
fi

count() { grep -a -c -E "$2" "$1" || true; }
span() {
  grep -a -E "$2" "$1" | awk 'NR==1{first=$1" "$2} {last=$1" "$2} END{if (NR) printf "%s -> %s", first, last}' || true
}
count_stats() { grep -a -E "$2" "$1" | grep -a -v ' rtcplatform: ' | grep -a -c . || true; }

RECV='VideoReceiveStream[A-Za-z]* stats:'
SEND='VideoSendStream stats:'
MONITOR_RECV='Hera\.MediaQualityMonitor.*recv bitrate:'
MONITOR_SEND='Hera\.MediaQualityMonitor.*enc bitrate:'
CODEC='InitEncode\(\)|Warp\.NdkVideoDecoder|Warp\.NdkVideoEncoder|CCodecConfig'
ADAPT='UnifiedScalingVideoEncoder\.cpp|Hera\.BitrateVideoScaler|FlexFpsScalerLadder\.cpp|video_adapter\.cc|Hera\.VideoBweV1'

check_file() {
  local file="$1" role="$2" required="$3" missing=0
  local lines recv send
  lines="$(wc -l < "$file" | tr -d ' ')"
  echo
  echo "$role: $file ($lines lines)"
  if [ "$lines" -eq 0 ]; then
    echo "  MISSING  the file is empty"
    [ "$required" = "1" ] && return 1 || return 0
  fi
  recv="$(count_stats "$file" "$RECV")"
  send="$(count_stats "$file" "$SEND")"
  if [ "$recv" -gt 0 ]; then
    echo "  ok       receive statistics (VideoReceiveStream... stats): $recv lines, $(span "$file" "$RECV")"
    local sample field absent=""
    sample="$(grep -a -E "$RECV" "$file" | tail -1)"
    for field in frameWidth frameHeight total_bps decode_fps render_fps decode_ms jitterBufferDelay; do
      case "$sample" in *"$field"*) ;; *) absent="$absent $field" ;; esac
    done
    if [ -n "$absent" ]; then
      echo "  MISSING  the receive statistics line has no field(s):$absent"
      missing=1
    else
      echo "           fields present: resolution (frameWidth/frameHeight), bitrate (total_bps), FPS (decode_fps/render_fps), decoding (decode_ms), buffering (jitterBufferDelay)"
    fi
  else
    echo "  MISSING  receive statistics (no 'VideoReceiveStream... stats:' line)"
    missing=1
  fi
  if [ "$send" -gt 0 ]; then
    echo "  ok       send statistics (VideoSendStream stats): $send lines, $(span "$file" "$SEND")"
    local sample field absent=""
    sample="$(grep -a -E "$SEND" "$file" | tail -1)"
    for field in encode_fps target_bps media_bps width height bw_adapted_res; do
      case "$sample" in *"$field"*) ;; *) absent="$absent $field" ;; esac
    done
    if [ -n "$absent" ]; then
      echo "  MISSING  the send statistics line has no field(s):$absent"
      missing=1
    fi
  else
    echo "  MISSING  send statistics (no 'VideoSendStream stats:' line)"
    missing=1
  fi
  local n
  n="$(count "$file" "$MONITOR_RECV")"
  [ "$n" -gt 0 ] && echo "  ok       quality monitor, receive side (recv bitrate / recv fps / dec fps / freezes): $n lines" || echo "  warning  no Hera.MediaQualityMonitor receive lines"
  n="$(count "$file" "$MONITOR_SEND")"
  [ "$n" -gt 0 ] && echo "  ok       quality monitor, send side (enc bitrate / enc fps): $n lines" || echo "  warning  no Hera.MediaQualityMonitor send lines"
  n="$(count "$file" "$CODEC")"
  [ "$n" -gt 0 ] && echo "  ok       codec lines (encoder/decoder setup): $n lines" || echo "  warning  no codec lines (InitEncode, NdkVideoDecoder/Encoder, CCodecConfig)"
  n="$(count "$file" "$ADAPT")"
  [ "$n" -gt 0 ] && echo "  ok       adaptation lines (scaler, bitrate estimate, output format): $n lines" || echo "  warning  no adaptation lines (scaler / bitrate estimator)"
  if [ "$required" = "1" ]; then return "$missing"; fi
  [ "$missing" -eq 0 ] || echo "  note     this file does not decide the result; look at it by hand."
  return 0
}

result=0
check_file "$companion_log" "Companion (receiving) phone" 1 || result=1
if [ -n "$sender_log" ]; then
  check_file "$sender_log" "Sender phone" 0 || true
elif [ ! -f "$target" ]; then
  echo
  echo "Sender phone: no sender/sender_logcat.txt in this session (SENDER_SERIAL was not set), not checked."
fi

echo
if [ "$result" -eq 0 ]; then
  echo "OK: the WebRTC send and receive statistics are in the companion phone's logcat."
else
  echo "FAILED: required WebRTC statistics are missing from the companion phone's logcat."
  echo "Do not record the remaining sessions yet. Things to check: the logcat covers the call (the times"
  echo "above), the call was a VIDEO call that connected, and the app still logs these lines"
  echo "(search the file for 'stats:')."
fi
exit "$result"
