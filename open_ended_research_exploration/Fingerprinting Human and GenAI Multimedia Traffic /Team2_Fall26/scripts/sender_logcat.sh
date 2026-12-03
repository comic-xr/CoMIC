#!/bin/bash
set -euo pipefail

label="${1:-}"
[ -n "$label" ] || { echo "usage: bash scripts/sender_logcat.sh <label>" >&2; exit 2; }
case "$label" in *[!A-Za-z0-9_.-]*) echo "The label may only contain letters, digits, '_', '.' and '-'." >&2; exit 2 ;; esac
command -v adb >/dev/null 2>&1 || { echo "adb not found." >&2; exit 1; }
[ -t 0 ] || { echo "sender_logcat.sh waits for Enter; run it in a terminal." >&2; exit 2; }

attached="$(adb devices | awk 'NR>1 && $2=="device"{print $1}')"
if [ -n "${ANDROID_SERIAL:-}" ]; then
  printf '%s\n' "$attached" | grep -qx "$ANDROID_SERIAL" || { echo "ANDROID_SERIAL=$ANDROID_SERIAL is not attached and authorised." >&2; exit 1; }
  serial="$ANDROID_SERIAL"
elif [ "$(printf '%s\n' "$attached" | grep -c . || true)" -eq 1 ]; then
  serial="$attached"
else
  echo "Exactly one authorised Android device (the sender phone) must be attached, or set ANDROID_SERIAL." >&2
  exit 1
fi

out="${OUT_DIR:-sender_$label}"
[ ! -e "$out" ] || { echo "Refusing to reuse $out; choose another label or move the folder." >&2; exit 1; }
mkdir -p "$out"
model="$(adb -s "$serial" shell getprop ro.product.model | tr -d '\r')"
release="$(adb -s "$serial" shell getprop ro.build.version.release | tr -d '\r')"
printf '%s\n' "label=$label" "role=sender" "device=$model (Android $release) serial=$serial" "logcat_started_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$out/sender.txt"

adb -s "$serial" shell logcat -c >/dev/null 2>&1 || true
adb -s "$serial" exec-out logcat -v threadtime -b main,system,events,radio,crash < /dev/null > "$out/sender_logcat.txt" 2> "$out/sender_logcat.err" &
logcat_pid=$!
trap 'kill "$logcat_pid" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$logcat_pid" 2>/dev/null || { echo "logcat did not start: $(cat "$out/sender_logcat.err")" >&2; exit 1; }

echo "Sender logcat is recording -> $out/sender_logcat.txt ($model)."
echo "Run the session now. Press Enter here AFTER the call has ended."
read -r _
kill -TERM "$logcat_pid" 2>/dev/null || true
wait "$logcat_pid" 2>/dev/null || true
printf '%s\n' "logcat_ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$out/sender.txt"
echo "Taking the bug report (1 to 5 minutes; keep the phone unlocked and plugged in)..."
if adb -s "$serial" bugreport "$out/${label}_sender_bugreport.zip"; then
  printf '%s\n' "bugreport=collected" >> "$out/sender.txt"
else
  printf '%s\n' "bugreport=failed" >> "$out/sender.txt"
  echo "The bug report failed. Retry: adb -s $serial bugreport $out/${label}_sender_bugreport.zip" >&2
  exit 1
fi
echo "Done. Copy the folder $out into the receiver's session folder as data/captures/sessions/$label/sender/."
