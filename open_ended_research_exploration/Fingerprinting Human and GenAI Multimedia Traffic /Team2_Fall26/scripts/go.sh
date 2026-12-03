#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

what="${1:-batch}"
case "$what" in batch|pilot|check) ;; *) echo "usage: bash scripts/go.sh [pilot|check]" >&2; exit 2 ;; esac
PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"
command -v adb >/dev/null 2>&1 || { echo "adb not found. Install it with: brew install --cask android-platform-tools" >&2; exit 1; }

todo=()
companion=""
sender=""
phone_ip=""
iface=""
attached="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device"{print $1}')"
unauthorized="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="unauthorized"{print $1}')"
[ -z "$unauthorized" ] || todo+=("A phone is plugged in but has not allowed this Mac: unlock it and tap 'Allow' on the USB debugging dialog.")

mac_ips="$(ifconfig 2>/dev/null | awk '$1=="inet"{print $2}')"
echo "Phones on USB:"
for serial in $attached; do
  model="$(adb -s "$serial" shell getprop ro.product.model 2>/dev/null | tr -d '\r')"
  ip="$(adb -s "$serial" shell ip -4 -o addr show wlan0 2>/dev/null | tr -d '\r' | awk '{print $4}' | cut -d/ -f1 | head -1)"
  via=""
  [ -z "$ip" ] || via="$(route -n get "$ip" 2>/dev/null | awk '/interface:/{print $2}')"
  gw="$(adb -s "$serial" shell ip -4 route show table all 2>/dev/null < /dev/null | tr -d '\r' | awk '$1=="default" && / dev wlan0 /{for (i = 1; i < NF; i++) if ($i == "via") print $(i + 1)}' | head -1)"
  behind=0
  case "$via" in bridge*) behind=1 ;; esac
  if [ -n "$gw" ] && printf '%s\n' "$mac_ips" | grep -qx "$gw"; then behind=1; fi
  if [ "$behind" -eq 1 ]; then
    echo "  $serial  ${model:-?}  Wi-Fi $ip, gateway ${gw:-?} = this Mac ($via)"
    if [ -n "$companion" ]; then todo+=("Two phones use this Mac as their gateway. Only the companion phone (the one paired with the glasses) may; the sender phone stays on the normal Wi-Fi with automatic (DHCP) settings."); fi
    companion="$serial"; phone_ip="$ip"; iface="$via"
  else
    echo "  $serial  ${model:-?}  Wi-Fi ${ip:-off}, gateway ${gw:-?} (not this Mac)"
    if [ -n "$sender" ]; then todo+=("More than one attached phone does not use this Mac as its gateway; exactly one of the two phones (the companion) must."); fi
    sender="$serial"
  fi
done
[ -n "$attached" ] || echo "  none"

if [ -z "$companion" ]; then
  todo+=("The companion phone (Pixel paired with the glasses) does not use this Mac as its gateway. No cable needed: put the Mac and the Pixel on the same Wi-Fi, keep the Pixel plugged into the Mac, and run: bash scripts/mac_wifi_gateway.sh start (it tells you what to type into the Pixel's Wi-Fi settings). Alternative with a cable or USB hotspot: Internet Sharing to Wi-Fi, and join that network on the Pixel.")
fi
order="data/results/e3/session_order_$("$PY" -c 'import json; print(json.load(open("config/experiments.json"))["e3"]["session_batch"]["name"])').json"
if [ ! -f "$order" ]; then
  todo+=("The session order is missing. Run once: $PY -m src.cli plan-sessions --seed 42")
fi

if [ "${#todo[@]}" -gt 0 ]; then
  echo
  echo "NOT READY. Fix this, then run the same command again:"
  n=1
  for item in "${todo[@]}"; do echo "  $n. $item"; n=$((n + 1)); done
  exit 1
fi

echo
echo "Ready: companion $companion ($phone_ip via $iface), sender ${sender:-NOT plugged in}."
if [ -z "$sender" ]; then
  echo "note: the sender phone is not plugged into this Mac, so its logcat and bug report are NOT recorded; the companion phone's are. To include them, plug the sender in too (USB debugging on, normal Wi-Fi with automatic settings) and run this command again."
fi
export ANDROID_SERIAL="$companion" SENDER_SERIAL="$sender"
case "$what" in
  check)
    echo "Gateway check (type your Mac password if asked):"
    extra=()
    case "$iface" in
      bridge*) ;;
      *) if [ -n "$(adb -s "$companion" shell ip -6 -o addr show wlan0 scope global 2>/dev/null < /dev/null | tr -d '\r')" ]; then
           extra=(--ipv4-only)
           echo "note: the phone has IPv6 from the router; this check covers IPv4. Each session then verifies that IPv6 is blocked on the phone while PCAPdroid captures."
         fi ;;
    esac
    "$PY" -m src.cli check-gateway --interface "$iface" --target "$phone_ip" --confirm "APPLY $iface $phone_ip" ${extra[@]+"${extra[@]}"} --serial "$companion" ;;
  pilot)
    label="pilot_loss5"
    i=2
    while [ -e "${SESSIONS_DIR:-data/captures/sessions}/$label" ]; do label="pilot_loss5_$i"; i=$((i + 1)); done
    bash scripts/run_session.sh "$label" loss_5pct ;;
  batch)
    bash scripts/run_batch.sh ;;
esac
