#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

label="${1:-}"
zip_in="${2:-}"
if [ -z "$label" ]; then
  echo "usage: bash scripts/collect_bt_snoop.sh <label> [bugreport.zip]" >&2
  exit 2
fi

capture_dir="${CAPTURE_DIR:-data/captures/bt}"
mkdir -p "$capture_dir"
notes="$capture_dir/${label}.txt"
if [ -e "$notes" ] || ls "$capture_dir/${label}"_btsnoo* >/dev/null 2>&1; then
  echo "Refusing to overwrite existing collection: $capture_dir/${label}* (choose another label or move the files)" >&2
  exit 1
fi

tshark_bin=""
for c in tshark /Applications/Wireshark.app/Contents/MacOS/tshark; do
  if command -v "$c" >/dev/null 2>&1; then tshark_bin="$c"; break; fi
done

device_desc="unknown device"
snoop_mode="unknown"
source_desc=""
delete_zip=0

if [ -n "$zip_in" ]; then
  [ -f "$zip_in" ] || { echo "Bug report not found: $zip_in" >&2; exit 1; }
  zip="$zip_in"
  source_desc="bug report file $zip_in"
else
  command -v adb >/dev/null 2>&1 || {
    echo "adb not found. Install it with:  brew install --cask android-platform-tools" >&2; exit 1; }
  if [ -n "${ANDROID_SERIAL:-}" ]; then
    if adb devices 2>/dev/null | awk -v s="$ANDROID_SERIAL" '$1==s && $2=="device"{f=1} END{exit f?0:1}'; then n=1; else
      echo "Device ANDROID_SERIAL=$ANDROID_SERIAL is not attached and authorised (check: adb devices)." >&2; exit 1
    fi
  else
    n="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device"{c++} END{print c+0}')"
  fi
  if [ "$n" -eq 0 ]; then
    cat >&2 <<'MSG'
No authorised Android device is attached. On the phone:
  1. Settings > About phone > tap "Build number" 7 times (unlocks Developer options).
  2. Settings > System > Developer options > turn on "USB debugging".
  3. Plug the phone into this Mac with a data cable, unlock it, and tap "Allow" on the USB debugging prompt.
Check with:  adb devices     (the state must read "device", not "unauthorized" or "offline")
MSG
    exit 1
  fi
  if [ "$n" -gt 1 ]; then
    echo "More than one device is attached; leave only the phone connected (or set ANDROID_SERIAL)." >&2
    exit 1
  fi
  model="$(adb shell getprop ro.product.model 2>/dev/null | tr -d '\r')"
  release="$(adb shell getprop ro.build.version.release 2>/dev/null | tr -d '\r')"
  device_desc="${model:-Android} (Android ${release:-?})"
  snoop_mode="$(adb shell getprop persist.bluetooth.btsnooplogmode 2>/dev/null | tr -d '\r')"
  if [ -z "$snoop_mode" ] && [ "$(adb shell getprop 2>/dev/null | grep -c '^\[persist\.bluetooth\.' || true)" = "0" ]; then
    snoop_mode="unreadable"
  fi
  snoop_mode="${snoop_mode:-unset}"
  case "$snoop_mode" in
    full) ;;
    unreadable)
      echo "note: the HCI snoop log mode cannot be read over adb on this phone (Android 15 and newer block it). Make sure Developer options > Enable Bluetooth HCI snoop log is 'Enabled' and Bluetooth was turned off and on afterwards; the bug report at the end of the session shows whether the full btsnoop_hci.log exists." >&2 ;;
    filtered)
      echo "note: snoop mode is 'filtered' (Enabled Filtered): audio/media payloads are stripped from the log." >&2 ;;
    *)
      cat >&2 <<MSG
warning: persist.bluetooth.btsnooplogmode is '$snoop_mode', so HCI snooping is probably OFF on the phone.
         The bug report will then only contain the small always-on 'btsnooz' summary log.
         Enable: Developer options > "Enable Bluetooth HCI snoop log" > Enabled, then turn Bluetooth off and on,
         and repeat the call before collecting. Continuing anyway.
MSG
      ;;
  esac

  zip="$capture_dir/${label}_bugreport.zip"
  source_desc="adb bugreport from $device_desc"
  [ "${KEEP_BUGREPORT:-0}" = "1" ] || delete_zip=1
  echo "Taking a bug report from $device_desc (this usually takes 1 to 5 minutes; keep the phone unlocked)..."
  state="$(adb get-state 2>/dev/null | tr -d '\r')"
  [ "$state" = "device" ] || { echo "No phone reachable over adb (adb get-state: ${state:-none}); 'adb bugreport' would wait forever. Unlock/replug the phone, check 'adb devices', then retry." >&2; exit 1; }
  adb bugreport "$zip"
  [ -f "$zip" ] || { echo "adb did not produce $zip" >&2; exit 1; }
fi

echo "Looking for btsnoop files in $(basename "$zip")..."
members="$(unzip -Z1 "$zip" 2>/dev/null | grep -E '(^|/)btsnoo[pz][A-Za-z0-9_]*\.log(\.last)?$' || true)"
if [ -z "$members" ]; then
  cat >&2 <<MSG
No btsnoop_hci.log / btsnooz_hci.log found inside the bug report.
Most likely the HCI snoop log was not enabled (or Bluetooth was not restarted after enabling it).
The bug report is kept for inspection: $zip
MSG
  exit 1
fi

collected_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
out_files=()
while IFS= read -r m; do
  [ -n "$m" ] || continue
  base="$(basename "$m")"
  out="$capture_dir/${label}_${base}"
  unzip -p "$zip" "$m" > "$out"
  if [ ! -s "$out" ]; then rm -f "$out"; continue; fi
  if ! head -c 8 "$out" | grep -q 'btsnoop'; then
    echo "warning: $out does not start with the btsnoop magic; Wireshark may not open it." >&2
  fi
  out_files+=("$out")
done <<< "$members"

if [ "${#out_files[@]}" -eq 0 ]; then
  echo "btsnoop entries existed but were empty. Bug report kept: $zip" >&2
  exit 1
fi

{
  printf '%s\n' "label=$label" "source=$source_desc" "snoop_mode=$snoop_mode" "collected_utc=$collected_utc"
  for f in "${out_files[@]}"; do printf 'file=%s\n' "$f"; done
  printf '%s\n' "note=btsnoop_hci.log is the current ring buffer, btsnoop_hci.log.last the previous one (older packets). btsnooz_hci.log is the always-on filtered summary without payloads."
} > "$notes"

echo
echo "Collected $(basename "$zip") -> ${#out_files[@]} file(s):"
for f in "${out_files[@]}"; do
  size="$(du -h "$f" | cut -f1)"
  if [ -n "$tshark_bin" ] && [[ "$f" == *btsnoop_hci.log* ]]; then
    stats="$("$tshark_bin" -r "$f" -q -z io,stat,0 2>/dev/null | awk -F'|' '/^\|[ ]*[0-9.]+ <>/{gsub(/ /,"",$3); print $3" packets"}' || true)"
    span="$("$tshark_bin" -r "$f" -T fields -e frame.time_relative 2>/dev/null | tail -1 || true)"
    addrs="$("$tshark_bin" -r "$f" -T fields -e bluetooth.addr -e bthci_evt.bd_addr -e bthci_cmd.bd_addr 2>/dev/null | tr ',\t' '\n\n' | grep -E '^[0-9a-f:]{17}$' | sort | uniq -c | sort -rn | head -5 | awk '{printf "%s(%s) ", $2, $1}' || true)"
    echo "  $f  $size  ${stats:-}  ${span:+${span%.*} s}"
    [ -n "$addrs" ] && echo "      peer addresses (packets): $addrs"
  else
    echo "  $f  $size"
  fi
done
echo "Notes: $notes"

if [ "$delete_zip" -eq 1 ]; then
  rm -f "$zip"
  echo "Deleted the full bug report (set KEEP_BUGREPORT=1 to keep it)."
else
  echo "Full bug report kept: $zip (contains logcat and other personal data; do not share it as-is)."
fi
echo "Next: open -a Wireshark ${out_files[0]}      or:  tshark -r ${out_files[0]} -Y bthfp"
