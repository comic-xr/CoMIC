#!/bin/bash
set -euo pipefail

condition="${1:-}"
case "$condition" in
  baseline) schedule="300:-1" ;;
  moderate) schedule="60:-1 60:125000 180:-1" ;;
  strong)   schedule="60:-1 60:62500 180:-1" ;;
  severe)   schedule="60:-1 60:31250 180:-1" ;;
  repeated) schedule="60:-1 30:62500 30:-1 30:62500 150:-1" ;;
  cap250)   schedule="60:-1 60:31250 120:-1" ;;
  cap100)   schedule="60:-1 60:12500 120:-1" ;;
  *) echo "usage: bash scripts/adb_bandwidth_schedule.sh baseline|moderate|strong|severe|repeated|cap250|cap100" >&2; exit 2 ;;
esac

setting="ingress_rate_limit_bytes_per_second"
log="${LOG:-schedule_${condition}_$(date -u +%Y%m%dT%H%M%SZ).log}"

say() { echo "$*" | tee -a "$log"; }
stamp() { echo "mac=$(date -u +%Y-%m-%dT%H:%M:%SZ) mac_epoch=$(date +%s) phone_epoch=$(adb shell date +%s 2>/dev/null | tr -d '\r')"; }

set_limit() {
  adb shell settings put global "$setting" "$1" >/dev/null
  local got
  got="$(adb shell settings get global "$setting" | tr -d '\r')"
  if [ "$got" != "$1" ]; then
    say "ERROR: phone reports '$got' for $setting, expected '$1'"
    return 1
  fi
}

cleanup() {
  adb shell settings put global "$setting" -1 >/dev/null 2>&1 || true
  got="$(adb shell settings get global "$setting" 2>/dev/null | tr -d '\r')"
  if [ "$got" = "-1" ]; then
    say "$(stamp) end: limit removed (-1), verified"
  else
    say "WARNING: could not verify removal (phone reports '$got'). Run: adb shell settings put global $setting -1"
  fi
}
trap cleanup EXIT

devices="$(adb devices | awk 'NR>1 && $2=="device"{print $1}')"
count="$(printf '%s\n' "$devices" | grep -c . || true)"
if [ -n "${ANDROID_SERIAL:-}" ]; then
  printf '%s\n' "$devices" | grep -qx "$ANDROID_SERIAL" || { echo "ANDROID_SERIAL=$ANDROID_SERIAL is not attached and authorised." >&2; exit 1; }
elif [ "$count" -ne 1 ]; then
  echo "Exactly one authorised Android device must be attached (found $count). Connect only the receiving companion phone or set ANDROID_SERIAL." >&2
  exit 1
fi

sdk="$(adb shell getprop ro.build.version.sdk | tr -d '\r')"
if [ -z "$sdk" ] || [ "$sdk" -lt 33 ] 2>/dev/null; then
  echo "This phone reports SDK '$sdk'; the ingress rate limit is only enforced on Android 13 (SDK 33) or newer." >&2
  exit 1
fi

say "condition=$condition device=$(adb shell getprop ro.product.model | tr -d '\r') sdk=$sdk log=$log"
say "$(stamp) start"
index=0
for step in $schedule; do
  seconds="${step%%:*}"
  value="${step##*:}"
  set_limit "$value"
  if [ "$value" = "-1" ]; then label="no limit"; else label="$value B/s ($(( value * 8 / 1000 )) kbit/s)"; fi
  say "$(stamp) epoch $index: $label for ${seconds}s"
  sleep "$seconds"
  index=$((index + 1))
done
say "$(stamp) schedule complete"
