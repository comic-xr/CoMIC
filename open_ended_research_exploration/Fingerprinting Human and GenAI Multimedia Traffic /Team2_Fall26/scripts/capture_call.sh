#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

label="${1:-}"
phone_ip="${2:-}"
if [ -z "$label" ]; then
  echo "usage: bash scripts/capture_call.sh <label> [phone_ip]" >&2
  exit 2
fi

port="${PCAPDROID_PORT:-8080}"
capture_dir="${CAPTURE_DIR:-data/captures}"
bt_dir="${BT_DIR:-$capture_dir/bt}"
out="$capture_dir/${label}.pcap"
if [ -e "$out" ] || [ -e "$out.txt" ] || ls "$bt_dir/${label}"* >/dev/null 2>&1; then
  echo "Refusing to overwrite an existing capture named '$label' (choose another label or move the files)." >&2
  exit 1
fi

tshark_bin=""
for c in tshark /Applications/Wireshark.app/Contents/MacOS/tshark; do
  if command -v "$c" >/dev/null 2>&1; then tshark_bin="$c"; break; fi
done

pcapdroid_ctl="com.emanuelef.remote_capture/.activities.CaptureCtrl"
have_adb=0
device_desc=""
if command -v adb >/dev/null 2>&1; then
  if [ -n "${ANDROID_SERIAL:-}" ]; then
    if adb devices 2>/dev/null | awk -v s="$ANDROID_SERIAL" '$1==s && $2=="device"{f=1} END{exit f?0:1}'; then n=1; else
      n=0; echo "warning: ANDROID_SERIAL=$ANDROID_SERIAL is not attached and authorised (adb devices); continuing without adb." >&2
    fi
  else
    n="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device"{c++} END{print c+0}')"
  fi
  if [ "$n" -eq 1 ]; then
    have_adb=1
    model="$(adb shell getprop ro.product.model 2>/dev/null | tr -d '\r')"
    release="$(adb shell getprop ro.build.version.release 2>/dev/null | tr -d '\r')"
    device_desc="${model:-Android} (Android ${release:-?})"
  elif [ "$n" -gt 1 ]; then
    echo "More than one Android device is attached; leave only the phone connected (or set ANDROID_SERIAL)." >&2
    exit 1
  fi
fi

if [ "$have_adb" -eq 1 ]; then
  echo "Phone over adb: $device_desc"
  if [ -z "$phone_ip" ]; then
    phone_ip="$(adb shell ip -4 -o addr show wlan0 2>/dev/null | tr -d '\r' | awk '{print $4}' | cut -d/ -f1 | head -1)"
    [ -n "$phone_ip" ] || { echo "Could not read the phone's Wi-Fi address (is Wi-Fi on?). Pass it as the second argument." >&2; exit 1; }
    echo "Phone Wi-Fi address: $phone_ip"
  fi
  bt_on="$(adb shell settings get global bluetooth_on 2>/dev/null | tr -d '\r')"
  [ "$bt_on" = "1" ] || echo "warning: Bluetooth looks OFF on the phone (bluetooth_on=$bt_on); the glasses will not be connected." >&2
  if [ "${SKIP_BT:-0}" != "1" ]; then
    snoop_mode="$(adb shell getprop persist.bluetooth.btsnooplogmode 2>/dev/null | tr -d '\r')"
    if [ -z "$snoop_mode" ] && [ "$(adb shell getprop 2>/dev/null | grep -c '^\[persist\.bluetooth\.' || true)" = "0" ]; then
      snoop_mode="unreadable"
    fi
    case "${snoop_mode:-unset}" in
      full) echo "Bluetooth HCI snoop log: full" ;;
      unreadable) echo "note: the HCI snoop log mode cannot be read over adb on this phone (Android 15 and newer block it). Make sure Developer options > Enable Bluetooth HCI snoop log is 'Enabled' and Bluetooth was turned off and on afterwards; the bug report at the end of the session shows whether the full btsnoop_hci.log exists." ;;
      filtered) echo "Bluetooth HCI snoop log: filtered (audio payloads will be missing)" ;;
      *) echo "warning: Bluetooth HCI snoop log is OFF (mode '${snoop_mode:-unset}'). Enable it in Developer options and toggle Bluetooth before the call, or the Bluetooth side of this run will be empty." >&2 ;;
    esac
    mkdir -p "$bt_dir"
    adb shell dumpsys bluetooth_manager > "$bt_dir/${label}_bluetooth_manager_start.txt" 2>/dev/null || true
  fi
else
  if [ -z "$phone_ip" ]; then
    cat >&2 <<'MSG'
No phone is reachable over adb, so the phone's address is needed: bash scripts/capture_call.sh <label> <phone_ip>
(Phone: Settings > About phone > IP address. Or plug the phone in with USB debugging allowed to automate everything.)
MSG
    exit 1
  fi
  echo "No adb device: manual mode. On the phone open PCAPdroid, set Traffic dump = HTTP server, and press Start."
fi

stream_url="http://$phone_ip:$port/"
via=""
local_port="${LOCAL_FORWARD_PORT:-18080}"
if [ "$have_adb" -eq 1 ]; then
  if adb forward "tcp:$local_port" "tcp:$port" >/dev/null 2>&1; then
    stream_url="http://127.0.0.1:$local_port/"
    via=" via USB (adb forward)"
  else
    echo "warning: adb forward failed; trying the phone's Wi-Fi address instead." >&2
  fi
fi
cleanup_forward() { [ -n "$via" ] && adb forward --remove "tcp:$local_port" >/dev/null 2>&1 || true; }

server_answers() {
  local code
  if [ -n "$via" ]; then
    code="$(curl -s -m 1 -o /dev/null -w '%{http_code}' "$stream_url" 2>/dev/null || true)"
    case "$code" in 200|30[1278]) return 0 ;; esac
    return 1
  fi
  nc -z -G 2 "$phone_ip" "$port" >/dev/null 2>&1
}
capture_service_running() {
  [ -n "$(adb shell dumpsys activity services com.emanuelef.remote_capture 2>/dev/null | grep 'ServiceRecord{.*CaptureService' || true)" ]
}

if [ "$have_adb" -eq 1 ]; then
  if server_answers; then
    echo "PCAPdroid is already capturing in HTTP server mode on port $port; using that capture."
  else
    if capture_service_running; then
      echo "PCAPdroid is capturing without the HTTP server; stopping it first (tap Allow on the phone if asked)."
      adb shell am start -n "$pcapdroid_ctl" -e action stop >/dev/null 2>&1 || true
      for _ in $(seq 1 15); do capture_service_running || break; sleep 1; done
      capture_service_running && echo "warning: PCAPdroid did not stop within 15 s; the start below may be ignored." >&2
    fi
    args=(-n "$pcapdroid_ctl" -e action start -e pcap_dump_mode http_server)
    [ -n "${APP_FILTER:-}" ] && args+=(-e app_filter "$APP_FILTER")
    adb shell am start "${args[@]}" >/dev/null 2>&1 || true
    echo "Asked PCAPdroid to start. If the phone shows a PCAPdroid permission or VPN dialog, tap Allow/OK."
  fi
fi

echo -n "Waiting for PCAPdroid's HTTP server at $phone_ip:$port$via "
reached=0
for _ in $(seq 1 60); do
  if server_answers; then reached=1; break; fi
  echo -n "."
  sleep 1
done
echo
if [ "$reached" -ne 1 ]; then
  cat >&2 <<MSG
PCAPdroid is not answering on $phone_ip:$port$via after 60 s. Check that:
  - PCAPdroid is capturing with Traffic dump = "HTTP server" on port $port (a capture started by hand
    in another dump mode is stopped by this script and must then be started again by it),
  - the first adb start was allowed on the phone (PCAPdroid asks once),
  - without USB: the phone and this Mac are on the same Wi-Fi and no VPN on the Mac hides the LAN.
Nothing was written.
MSG
  cleanup_forward
  rm -f "$bt_dir/${label}_bluetooth_manager_start.txt"
  exit 1
fi

mkdir -p "$capture_dir"
start_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
hdr="$out.http"
rm -f "$hdr"
curl -s -N -D "$hdr" "${stream_url}${label}.pcap" -o "$out" &
curl_pid=$!
sleep 3
status="$(head -1 "$hdr" 2>/dev/null | tr -d '\r' || true)"
if ! kill -0 "$curl_pid" 2>/dev/null || [ "${status#HTTP/1.1 200}" = "$status" ]; then
  echo "The PCAP stream did not start (status '${status:-none}' from ${stream_url}${label}.pcap). Is PCAPdroid in HTTP server mode?" >&2
  kill "$curl_pid" 2>/dev/null || true
  cleanup_forward
  rm -f "$out" "$hdr" "$bt_dir/${label}_bluetooth_manager_start.txt"
  exit 1
fi
rm -f "$hdr"
[ -s "$out" ] || echo "Stream open (HTTP 200); no packets yet because the phone is idle. Packets will arrive with the call."

stopped=0
finish() {
  [ "$stopped" -eq 0 ] || return 0
  stopped=1
  end_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo
  echo "Stopping at $end_utc ..."
  if [ "$have_adb" -eq 1 ]; then
    adb shell am start -n "$pcapdroid_ctl" -e action stop >/dev/null 2>&1 || true
  else
    echo "Press Stop in PCAPdroid on the phone now."
  fi
  for _ in $(seq 1 15); do
    kill -0 "$curl_pid" 2>/dev/null || break
    sleep 1
  done
  kill "$curl_pid" 2>/dev/null || true
  wait "$curl_pid" 2>/dev/null || true

  cleanup_forward
  src="PCAPdroid HTTP server http://$phone_ip:$port$via (on-phone capture${device_desc:+, $device_desc})"
  printf '%s\n' "label=$label" "source=$src" "start_utc=$start_utc" "end_utc=$end_utc" > "$out.txt"
  summary=""
  if [ -n "$tshark_bin" ]; then
    summary="$("$tshark_bin" -r "$out" -q -z io,stat,0 2>/dev/null | awk -F'|' '/^\|[ ]*[0-9.]+ <>/{gsub(/ /,"",$3); print $3" packets"}' || true)"
  fi
  echo "Network capture: $out ($(du -h "$out" | cut -f1)${summary:+, $summary}); notes in $out.txt"

  if [ "$have_adb" -eq 1 ] && [ "${SKIP_BT:-0}" != "1" ]; then
    adb shell dumpsys bluetooth_manager > "$bt_dir/${label}_bluetooth_manager_end.txt" 2>/dev/null || true
    echo "Pulling the Bluetooth HCI snoop log (bug report, 1 to 5 minutes; keep the phone connected and unlocked)..."
    CAPTURE_DIR="$bt_dir" bash scripts/collect_bt_snoop.sh "$label" || echo "Bluetooth log collection failed; retry with: bash scripts/collect_bt_snoop.sh ${label}_retry" >&2
  elif [ "${SKIP_BT:-0}" != "1" ]; then
    echo "Bluetooth: no adb, so collect later: Developer options > Bug report on the phone, copy the zip here, then"
    echo "  bash scripts/collect_bt_snoop.sh $label <bugreport.zip>"
  fi
  echo "Next: python -m src.cli analyze-pcap $out --udp-only"
  echo "      (PCAPdroid records the phone as its VPN address, usually 10.215.173.1, not the Wi-Fi address; use that with --ip.)"
}
trap 'finish; exit 130' INT TERM

echo "Receiving packets -> $out  (started $start_utc)"
if [ -n "${CAPTURE_SECONDS:-}" ]; then
  echo "Start the call now. Capture stops automatically after ${CAPTURE_SECONDS}s."
  sleep "$CAPTURE_SECONDS"
elif [ -t 0 ]; then
  echo "Start the call now. When the call has ended, press Enter here (Ctrl-C also stops)."
  read -r _ || true
else
  echo "No terminal and no CAPTURE_SECONDS: capturing until the PCAPdroid stream ends."
  wait "$curl_pid" || true
fi
finish
