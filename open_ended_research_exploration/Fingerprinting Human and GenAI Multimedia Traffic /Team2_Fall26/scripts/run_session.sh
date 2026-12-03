#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

label="${1:-}"
profile="${2:-}"
if [ -z "$label" ] || [ -z "$profile" ]; then
  echo "usage: bash scripts/run_session.sh <label> <profile>" >&2
  echo "profiles: baseline_4min loss_1pct loss_3pct loss_5pct loss_7pct loss_10pct loss_20pct" >&2
  exit 2
fi
case "$label" in *[!A-Za-z0-9_.-]*) echo "The label may only contain letters, digits, '_', '.' and '-'." >&2; exit 2 ;; esac
if [ ! -t 0 ]; then
  echo "run_session.sh is interactive (it waits for you to start and end the call); run it in a terminal." >&2
  exit 2
fi

PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"
batch_profiles="$("$PY" -c 'import json; print(" ".join(json.load(open("config/experiments.json"))["e3"]["session_batch"]["profile_ids"]))')"
case " $batch_profiles " in
  *" $profile "*) ;;
  *) echo "Unknown batch profile '$profile'. Choose one of: $batch_profiles" >&2; exit 2 ;;
esac

method="${METHOD:-gateway}"
case "$method" in gateway|adb) ;; *) echo "METHOD must be 'gateway' or 'adb' (got '$method')." >&2; exit 2 ;; esac
read -r needs_loss pf_anchor pf_pipe schedule_seconds <<< "$("$PY" -c '
import json, sys
e3 = json.load(open("config/experiments.json"))["e3"]
p = [x for x in e3["profiles"] if x["id"] == sys.argv[1]][0]
print(int(any(e.get("loss_percent") is not None for e in p["epochs"])), e3["pf_anchor"], e3["dummynet_pipe_number"], int(sum(e["duration_seconds"] for e in p["epochs"])))
' "$profile")"
if [ "$method" = "adb" ] && [ "$needs_loss" = "1" ]; then
  echo "Profile '$profile' adds packet loss, which Android cannot do by itself. Use the default METHOD=gateway (this Mac as the phone's Wi-Fi gateway)." >&2
  exit 2
fi

warmup="${WARMUP_SECONDS:-30}"
post="${POST_SECONDS:-10}"
session_dir="${SESSIONS_DIR:-data/captures/sessions}/$label"
if [ -e "$session_dir" ]; then
  echo "Refusing to reuse session '$label': $session_dir already exists. Choose another label or move it away." >&2
  exit 1
fi

command -v adb >/dev/null 2>&1 || { echo "adb not found. Install it with: brew install --cask android-platform-tools" >&2; exit 1; }
[ -z "${ANDROID_SERIAL:-}" ] || export ANDROID_SERIAL
adbc() { adb ${ANDROID_SERIAL:+-s "$ANDROID_SERIAL"} "$@"; }
attached="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device"{print $1}')"
sender_serial="${SENDER_SERIAL:-}"
if [ -n "$sender_serial" ]; then
  printf '%s\n' "$attached" | grep -qx "$sender_serial" || { echo "SENDER_SERIAL=$sender_serial is not attached and authorised (adb devices)." >&2; exit 1; }
  if [ -z "${ANDROID_SERIAL:-}" ]; then
    others="$(printf '%s\n' "$attached" | grep -vx "$sender_serial" || true)"
    if [ "$(printf '%s\n' "$others" | grep -c . || true)" -ne 1 ]; then
      echo "Besides the sender ($sender_serial) exactly one more device, the companion phone, must be attached; or set ANDROID_SERIAL to the companion phone's serial." >&2
      exit 1
    fi
    export ANDROID_SERIAL="$others"
  fi
  [ "$ANDROID_SERIAL" != "$sender_serial" ] || { echo "ANDROID_SERIAL (companion phone) and SENDER_SERIAL are the same device." >&2; exit 1; }
fi
n="$(printf '%s\n' "$attached" | grep -c . || true)"
if [ -n "${ANDROID_SERIAL:-}" ]; then
  adb devices | awk -v s="$ANDROID_SERIAL" '$1==s && $2=="device"{f=1} END{exit f?0:1}' || { echo "Device $ANDROID_SERIAL is not attached and authorised (adb devices)." >&2; exit 1; }
elif [ "$n" -eq 0 ]; then
  cat >&2 <<'MSG'
No authorised Android device is attached. On the receiving companion phone:
  Settings > About phone > tap "Build number" 7 times; Settings > System > Developer options > USB debugging ON,
  then plug it into this Mac, unlock it and tap "Allow". Check with: adb devices (state must be "device").
MSG
  exit 1
elif [ "$n" -gt 1 ]; then
  echo "More than one Android device is attached. Set SENDER_SERIAL to the sender phone's serial (its logcat is then recorded too), or ANDROID_SERIAL to the companion phone's, or connect only the companion phone. Serials: adb devices" >&2
  exit 1
fi

model="$(adbc shell getprop ro.product.model 2>/dev/null | tr -d '\r')"
release="$(adbc shell getprop ro.build.version.release 2>/dev/null | tr -d '\r')"
sdk="$(adbc shell getprop ro.build.version.sdk 2>/dev/null | tr -d '\r')"
serial="${ANDROID_SERIAL:-$(adb devices | awk 'NR>1 && $2=="device"{print $1; exit}')}"
echo "Companion phone: ${model:-?} (Android ${release:-?}, SDK ${sdk:-?}), serial $serial"
if [ -n "$sender_serial" ]; then
  sender_model="$(adb -s "$sender_serial" shell getprop ro.product.model 2>/dev/null | tr -d '\r')"
  echo "Sender phone:    ${sender_model:-?}, serial $sender_serial (logcat and final bug report will be recorded)"
else
  echo "note: SENDER_SERIAL is not set, so the sender phone's logcat is NOT recorded by this script. Plug the sender into this Mac too and set SENDER_SERIAL, or run scripts/sender_logcat.sh $label on the computer it is plugged into."
fi
if [ "${sdk:-0}" -lt 33 ] 2>/dev/null; then
  echo "warning: the ingress rate limit needs Android 13 (SDK 33) or newer; this phone reports SDK ${sdk:-?}." >&2
fi
bt_on="$(adbc shell settings get global bluetooth_on 2>/dev/null | tr -d '\r')"
[ "$bt_on" = "1" ] || echo "warning: Bluetooth looks OFF (bluetooth_on=$bt_on); the glasses will not be connected." >&2
snoop_mode="$(adbc shell getprop persist.bluetooth.btsnooplogmode 2>/dev/null | tr -d '\r')"
if [ -z "$snoop_mode" ] && [ "$(adbc shell getprop 2>/dev/null | grep -c '^\[persist\.bluetooth\.' || true)" = "0" ]; then
  snoop_mode="unreadable"
fi
snoop_mode="${snoop_mode:-unset}"
case "$snoop_mode" in
  full) echo "Bluetooth HCI snoop log: full" ;;
  unreadable) echo "note: the HCI snoop log mode cannot be read over adb on this phone (Android 15 and newer block it). Make sure Developer options > Enable Bluetooth HCI snoop log is 'Enabled' and Bluetooth was turned off and on afterwards; the bug report at the end of the session shows whether the full btsnoop_hci.log exists." ;;
  filtered) echo "warning: HCI snoop log is 'filtered'; the study asks for the FULL log. Developer options > Enable Bluetooth HCI snoop log > Enabled, then Bluetooth off/on." >&2 ;;
  *) echo "warning: HCI snoop log is OFF (mode '$snoop_mode'). Enable it (Developer options > Enable Bluetooth HCI snoop log > Enabled) and toggle Bluetooth before the call." >&2 ;;
esac
limit_now="$(adbc shell settings get global ingress_rate_limit_bytes_per_second 2>/dev/null | tr -d '\r')"
case "${limit_now:-null}" in
  null|-1) echo "Download limit on the phone: none" ;;
  *)
    echo "warning: a download limit was still set on the phone (${limit_now} bytes/s), probably from an interrupted session; clearing it now." >&2
    adbc shell settings put global ingress_rate_limit_bytes_per_second -1 >/dev/null 2>&1 || true
    limit_check="$(adbc shell settings get global ingress_rate_limit_bytes_per_second 2>/dev/null | tr -d '\r')"
    case "${limit_check:-null}" in
      null|-1) echo "Download limit on the phone: none (cleared)" ;;
      *) echo "Could not clear the download limit (phone still reports ${limit_check}). Fix this before recording." >&2; exit 1 ;;
    esac
    ;;
esac

phone_rooted=0
root_id="$(adbc shell "su -c id" < /dev/null 2>/dev/null | tr -d '\r' || true)"
case "$root_id" in *uid=0*) phone_rooted=1; echo "Root: available, the Wi-Fi Direct tcpdump (-i any) will be recorded." ;; *) echo "Root: not available on the companion phone, so the optional Wi-Fi Direct tcpdump is skipped." ;; esac

phone_ip=""
gateway_iface=""
confirm_phrase=""
sudo_pid=""
ipv6_guard=0
if [ "$method" = "gateway" ]; then
  phone_ip="$(adbc shell ip -4 -o addr show wlan0 2>/dev/null | tr -d '\r' | awk '{print $4}' | cut -d/ -f1 | head -1)"
  [ -n "$phone_ip" ] || { echo "Could not read the companion phone's Wi-Fi address (is Wi-Fi on?)." >&2; exit 1; }
  gateway_iface="$(route -n get "$phone_ip" 2>/dev/null | awk '/interface:/{print $2}')"
  phone_gw="$(adbc shell ip -4 route show table all 2>/dev/null < /dev/null | tr -d '\r' | awk '$1=="default" && / dev wlan0 /{for (i = 1; i < NF; i++) if ($i == "via") print $(i + 1)}' | head -1)"
  gateway_kind=""
  case "$gateway_iface" in bridge*) gateway_kind="Internet Sharing" ;; esac
  if [ -z "$gateway_kind" ] && [ -n "$phone_gw" ] && ifconfig 2>/dev/null | awk '$1=="inet"{print $2}' | grep -qx "$phone_gw" \
     && [ "$(sysctl -n net.inet.ip.forwarding 2>/dev/null)" = "1" ]; then
    gateway_kind="same Wi-Fi, static gateway + NAT (scripts/mac_wifi_gateway.sh)"
  fi
  if [ -z "$gateway_kind" ]; then
    cat >&2 <<MSG
The companion phone ($phone_ip) is not behind this Mac: it sends its Internet traffic to '${phone_gw:-unknown}', and the Mac
reaches it through '${gateway_iface:-nothing}'. Added packet loss can only be applied when the phone's traffic passes through this Mac.
Without a cable (Mac and phone on the same normal Wi-Fi):
  bash scripts/mac_wifi_gateway.sh start      and follow what it prints (static IP settings on the phone)
With a cable or a phone hotspot over USB for the Mac:
  System Settings > General > Sharing > Internet Sharing: share that connection "to devices using" Wi-Fi,
  and join that Wi-Fi network on the companion phone (other Wi-Fi networks and mobile data off).
Then run this command again.
MSG
    exit 1
  fi
  echo "Gateway: the phone ($phone_ip) is behind this Mac on $gateway_iface ($gateway_kind)."
  echo "Added packet loss uses sudo on this Mac (pfctl, dnctl). Type your Mac password if asked:"
  sudo -v || { echo "sudo is required for the gateway method." >&2; exit 1; }
  ( while true; do sudo -n -v 2>/dev/null || true; sleep 50; done ) &
  sudo_pid=$!
  trap '[ -z "$sudo_pid" ] || kill "$sudo_pid" 2>/dev/null || true' EXIT
  confirm_phrase="APPLY $gateway_iface $phone_ip"
  check_args=()
  phone_v6="$(adbc shell ip -6 -o addr show wlan0 scope global 2>/dev/null < /dev/null | tr -d '\r' | awk '{print $4}' | tr '\n' ' ')"
  case "$gateway_iface" in
    bridge*) ;;
    *) if [ -n "$phone_v6" ]; then
         ipv6_guard=1
         check_args=(--ipv4-only)
         echo "The phone has IPv6 from the router ($phone_v6); it must be blocked during the session, which is verified once the capture runs."
       fi ;;
  esac
  if ! "$PY" -m src.cli check-gateway --interface "$gateway_iface" --target "$phone_ip" --confirm "$confirm_phrase" ${check_args[@]+"${check_args[@]}"} ${ANDROID_SERIAL:+--serial "$ANDROID_SERIAL"}; then
    echo "The gateway check failed, so a restriction applied on this Mac would not be evidence. Nothing was recorded." >&2
    exit 1
  fi
fi

echo
echo "Preflight done. Check the warnings above (Bluetooth, HCI snoop mode) and fix them first if needed."
echo "Press Enter to start recording session '$label' ($profile), or Ctrl-C to abort (nothing has been written yet)."
read -r _
state="$(adbc get-state 2>/dev/null | tr -d '\r')"
if [ "$state" != "device" ]; then
  echo "The phone is no longer reachable over adb (adb get-state: ${state:-none}); it was there during the preflight." >&2
  echo "Unlock it, unplug and replug the cable, check that Developer options > USB debugging is still ON and 'adb devices' says 'device', then run this command again. Nothing was written." >&2
  exit 1
fi

mkdir -p "$session_dir/bt" "$session_dir/runs"
session_notes="$session_dir/session.txt"
started_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [ "$method" = "gateway" ]; then
  method_text="added loss: dummynet plr on this Mac acting as the phone's Internet gateway (gateway setup: $gateway_kind; outgoing interface $gateway_iface -> $phone_ip, pf anchor $pf_anchor, pipe $pf_pipe); Internet side only, only traffic towards the phone; phone-to-glasses Bluetooth/Wi-Fi Direct link untouched; no bandwidth cap (phone ingress limit verified at -1); gateway ping check passed"
else
  method_text="adb ingress_rate_limit_bytes_per_second (phone-side download limit), no Mac gateway"
fi
printf '%s\n' "label=$label" "profile=$profile" "method=$method_text" "sender_serial=${sender_serial:-not_attached_to_this_mac}" \
  "device=${model:-?} (Android ${release:-?}, SDK ${sdk:-?}) serial=$serial" "snoop_mode=$snoop_mode" \
  "warmup_seconds=$warmup" "post_seconds=$post" "session_started_utc=$started_utc" > "$session_notes"

capture_pid=""
logcat_pid=""
sender_logcat_pid=""
wifi_pid=""
wifi_remote="/sdcard/wifi_direct_$label.pcap"
wifi_direct="skipped_phone_not_rooted"
stop_wifi_direct() {
  [ -n "$wifi_pid" ] || return 0
  adbc shell "su -c 'pkill -INT tcpdump'" < /dev/null >/dev/null 2>&1 || true
  for _ in $(seq 1 10); do kill -0 "$wifi_pid" 2>/dev/null || break; sleep 1; done
  kill -TERM "$wifi_pid" 2>/dev/null || true
  wifi_pid=""
  if adbc pull "$wifi_remote" "$session_dir/wifi_direct.pcap" >/dev/null 2>&1 && [ -s "$session_dir/wifi_direct.pcap" ]; then
    wifi_direct="collected"
    adbc shell "su -c 'rm -f $wifi_remote'" < /dev/null >/dev/null 2>&1 || true
  else
    wifi_direct="pull_failed_file_left_on_phone_$wifi_remote"
  fi
}
schedule_status="not_started"
finished=0
cleanup() {
  local rc=$?
  trap - EXIT INT TERM
  if [ -n "$capture_pid" ] && kill -0 "$capture_pid" 2>/dev/null; then
    kill -TERM "$capture_pid" 2>/dev/null || true
    for _ in $(seq 1 30); do kill -0 "$capture_pid" 2>/dev/null || break; sleep 1; done
    kill -KILL "$capture_pid" 2>/dev/null || true
  fi
  if [ -n "$logcat_pid" ] && kill -0 "$logcat_pid" 2>/dev/null; then
    kill -TERM "$logcat_pid" 2>/dev/null || true
    wait "$logcat_pid" 2>/dev/null || true
  fi
  if [ -n "$sender_logcat_pid" ] && kill -0 "$sender_logcat_pid" 2>/dev/null; then
    kill -TERM "$sender_logcat_pid" 2>/dev/null || true
    wait "$sender_logcat_pid" 2>/dev/null || true
  fi
  stop_wifi_direct || true
  if [ "$finished" -ne 1 ]; then
    echo
    echo "Session interrupted; making sure no restriction is left on the phone or on this Mac..." >&2
    adbc shell settings put global ingress_rate_limit_bytes_per_second -1 >/dev/null 2>&1 || true
    if [ "$method" = "gateway" ]; then
      sudo -n pfctl -a "$pf_anchor" -F all >/dev/null 2>&1 || true
      sudo -n dnctl pipe "$pf_pipe" delete >/dev/null 2>&1 || true
    fi
    if [ -d "$session_dir" ]; then
      echo "Partial files are in $session_dir (status in session.txt)." >&2
      printf '%s\n' "status=interrupted" "schedule_status=$schedule_status" "session_ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$session_notes" || true
    else
      echo "Nothing was written for '$label'; the label can be used again." >&2
    fi
  fi
  [ -z "$sudo_pid" ] || kill "$sudo_pid" 2>/dev/null || true
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

adbc shell logcat -c >/dev/null 2>&1 || true
adb ${ANDROID_SERIAL:+-s "$ANDROID_SERIAL"} exec-out logcat -v threadtime -b main,system,events,radio,crash < /dev/null > "$session_dir/logcat.txt" 2> "$session_dir/logcat.err" &
logcat_pid=$!
sleep 1
kill -0 "$logcat_pid" 2>/dev/null || { echo "logcat did not start: $(cat "$session_dir/logcat.err")" >&2; exit 1; }
echo "logcat -> $session_dir/logcat.txt"
if [ -n "$sender_serial" ]; then
  mkdir -p "$session_dir/sender"
  adb -s "$sender_serial" shell logcat -c >/dev/null 2>&1 || true
  adb -s "$sender_serial" exec-out logcat -v threadtime -b main,system,events,radio,crash < /dev/null > "$session_dir/sender/sender_logcat.txt" 2> "$session_dir/sender/sender_logcat.err" &
  sender_logcat_pid=$!
  sleep 1
  kill -0 "$sender_logcat_pid" 2>/dev/null || { echo "The sender phone's logcat did not start: $(cat "$session_dir/sender/sender_logcat.err")" >&2; exit 1; }
  echo "sender logcat -> $session_dir/sender/sender_logcat.txt"
fi

if [ "$phone_rooted" -eq 1 ]; then
  adb ${ANDROID_SERIAL:+-s "$ANDROID_SERIAL"} shell "su -c 'tcpdump -i any -s 0 -U -w $wifi_remote'" < /dev/null > "$session_dir/wifi_direct_tcpdump.log" 2>&1 &
  wifi_pid=$!
  sleep 2
  if kill -0 "$wifi_pid" 2>/dev/null; then
    wifi_direct="running"
    echo "Wi-Fi Direct tcpdump (-i any) -> $wifi_remote on the phone, pulled at the end"
  else
    wifi_pid=""
    wifi_direct="failed_to_start"
    echo "warning: the Wi-Fi Direct tcpdump did not start: $(cat "$session_dir/wifi_direct_tcpdump.log")" >&2
  fi
fi

CAPTURE_DIR="$session_dir" BT_DIR="$session_dir/bt" SKIP_BT=1 \
  bash scripts/capture_call.sh "$label" < /dev/null > "$session_dir/capture_call.log" 2>&1 &
capture_pid=$!
pcap="$session_dir/$label.pcap"
echo -n "Starting the network capture (PCAPdroid; tap Allow/OK on the phone if it asks) "
for _ in $(seq 1 100); do
  if [ -s "$pcap" ]; then break; fi
  if ! kill -0 "$capture_pid" 2>/dev/null; then
    echo
    echo "The capture did not start. capture_call.sh said:" >&2
    cat "$session_dir/capture_call.log" >&2
    exit 1
  fi
  echo -n "."
  sleep 1
done
echo
[ -s "$pcap" ] || { echo "No packets arrived in $pcap after 100 s; see $session_dir/capture_call.log" >&2; exit 1; }
echo "Network capture -> $pcap"
if [ "$ipv6_guard" -eq 1 ]; then
  v6_reply="$(adbc shell ping6 -c 3 -W 2 2606:4700:4700::1111 2>&1 < /dev/null | tr -d '\r' || true)"
  v4_reply="$(adbc shell ping -c 3 -W 2 1.1.1.1 2>&1 < /dev/null | tr -d '\r' || true)"
  if printf '%s\n' "$v6_reply" | grep -Eq ' [1-9][0-9]* received'; then
    echo "IPv6 still works on the phone while PCAPdroid captures, so call traffic could come straight from the router and miss the added loss." >&2
    echo "Switch IPv6 off on the router (or use a Wi-Fi network without IPv6), and do not set APP_FILTER. Nothing valid was recorded." >&2
    printf '%s\n' "ipv6_during_capture=NOT_blocked_session_invalid" >> "$session_notes"
    exit 1
  fi
  if ! printf '%s\n' "$v4_reply" | grep -Eq ' [1-9][0-9]* received'; then
    echo "The phone cannot reach the Internet over IPv4 while PCAPdroid captures (ping 1.1.1.1). Check the phone's Wi-Fi and the Mac gateway." >&2
    exit 1
  fi
  echo "IPv6 on the phone is blocked while the capture runs; IPv4 goes through this Mac."
  printf '%s\n' "ipv6_during_capture=blocked_on_phone_by_pcapdroid_vpn (ping6 from the phone got no reply; ping over IPv4 did)" >> "$session_notes"
fi

cat <<MSG

Everything is recording. Now:
  - start the video call from the SENDER phone and answer it on this companion phone,
  - make sure the glasses show the incoming video and the glasses camera upload stays OFF,
  - keep the phone and the glasses where they are for the whole session.
Press Enter as soon as the video is showing on the glasses (the $warmup s warm-up starts then).
MSG
read -r _
call_connected_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%s\n' "call_connected_utc=$call_connected_utc" >> "$session_notes"
remaining="$warmup"
while [ "$remaining" -gt 0 ]; do
  if [ $((remaining % 10)) -eq 0 ] || [ "$remaining" -le 5 ]; then echo "Warm-up: ${remaining}s left"; fi
  sleep 1
  remaining=$((remaining - 1))
done

if [ "$method" = "gateway" ]; then
  mode_args=(--mode adb-pf --interface "$gateway_iface" --target "$phone_ip" --confirm "$confirm_phrase")
else
  mode_args=(--mode adb)
fi
echo "Schedule starting ($profile, ${schedule_seconds}s). Keep the call running; do not touch the phone."
schedule_started_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%s\n' "schedule_started_utc=$schedule_started_utc" >> "$session_notes"
set +e
"$PY" -u -m src.cli run-e3 --profile "$profile" "${mode_args[@]}" --label "$label" --results-dir "$session_dir" \
  ${ANDROID_SERIAL:+--serial "$ANDROID_SERIAL"} ${NOTES:+--notes "$NOTES"} 2>&1 | tee "$session_dir/run_e3.log"
rc="${PIPESTATUS[0]}"
set -e
if [ "$rc" -eq 0 ]; then
  schedule_status="completed"
else
  schedule_status="failed_exit_$rc"
  echo "warning: the schedule did not complete cleanly (exit $rc); see $session_dir/run_e3.log. Collecting what exists anyway." >&2
fi
printf '%s\n' "schedule_status=$schedule_status" "schedule_ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$session_notes"
manifest="$(ls -t "$session_dir"/runs/"$label"_*.json 2>/dev/null | head -1 || true)"
if [ -n "$manifest" ]; then
  "$PY" - "$manifest" <<'PYCODE' | tee -a "$session_notes"
import json, sys
epochs = json.load(open(sys.argv[1]))["epochs"]
number = 0
def commands(record):
    return " ; ".join(c for c in (record or {}).get("commands", []) if "dnctl" in c or "settings put" in c) or "see_manifest"
for position, epoch in enumerate(epochs):
    cap, loss = epoch.get("target_bandwidth_mbps"), epoch.get("target_loss_percent")
    if cap is None and loss is None:
        continue
    number += 1
    what = " + ".join(([] if cap is None else ["bandwidth cap {:g} kbps".format(cap * 1000)]) + ([] if loss is None else ["added random packet loss {:g}%".format(loss)]))
    following = epochs[position + 1] if position + 1 < len(epochs) else None
    end = following.get("applied_time_utc") if following else epoch.get("end_time_utc")
    print("restriction_{}={}".format(number, what))
    print("restriction_{}_start_utc={}".format(number, epoch.get("applied_time_utc")))
    print("restriction_{}_end_utc={}".format(number, end or "not_removed_by_schedule_see_manifest"))
    print("restriction_{}_enable_commands={}".format(number, commands(epoch)))
    print("restriction_{}_disable_commands={}".format(number, commands(following)))
if number == 0:
    print("restrictions=none (no added loss and no bandwidth restriction for the whole schedule)")
PYCODE
fi

echo "Recording ${post}s more, then stopping the capture..."
sleep "$post"
kill -TERM "$capture_pid" 2>/dev/null || true
for _ in $(seq 1 30); do kill -0 "$capture_pid" 2>/dev/null || break; sleep 1; done
capture_pid=""
kill -TERM "$logcat_pid" 2>/dev/null || true
wait "$logcat_pid" 2>/dev/null || true
logcat_pid=""
if [ -n "$sender_logcat_pid" ]; then
  kill -TERM "$sender_logcat_pid" 2>/dev/null || true
  wait "$sender_logcat_pid" 2>/dev/null || true
  sender_logcat_pid=""
fi
stop_wifi_direct
capture_ended_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%s\n' "capture_ended_utc=$capture_ended_utc" >> "$session_notes"
echo "Capture stopped ($(du -h "$pcap" | cut -f1)); logcat stopped ($(du -h "$session_dir/logcat.txt" | cut -f1))."
if bash scripts/check_webrtc_stats.sh "$session_dir" > "$session_dir/webrtc_stats_check.txt" 2>&1; then
  webrtc_check="ok"
else
  webrtc_check="missing"
fi
sed 's/^/  /' "$session_dir/webrtc_stats_check.txt"
printf '%s\n' "webrtc_stats_check=$webrtc_check" >> "$session_notes"
if [ "$webrtc_check" != "ok" ]; then
  echo "WARNING: the WebRTC statistics check FAILED for this recording (details above and in $session_dir/webrtc_stats_check.txt)." >&2
  echo "Finish this session, but find out why before recording further sessions." >&2
fi
echo
echo "End the call now. Then press Enter to take the bug report(s) and pull the Bluetooth HCI snoop log (1 to 5 minutes; keep the phone(s) unlocked and plugged in)."
read -r _
sender_bug_pid=""
sender_status="not_attached_to_this_mac"
if [ -n "$sender_serial" ]; then
  echo "Taking the sender phone's bug report in the background..."
  adb -s "$sender_serial" bugreport "$session_dir/sender/${label}_sender_bugreport.zip" < /dev/null > "$session_dir/sender/sender_bugreport.log" 2>&1 &
  sender_bug_pid=$!
fi
bt_status="collected"
if ! KEEP_BUGREPORT=1 CAPTURE_DIR="$session_dir/bt" bash scripts/collect_bt_snoop.sh "$label"; then
  bt_status="failed"
  echo "warning: bug report / HCI snoop collection failed. Retry with: KEEP_BUGREPORT=1 CAPTURE_DIR=$session_dir/bt bash scripts/collect_bt_snoop.sh ${label}_retry" >&2
fi

if [ -n "$sender_bug_pid" ]; then
  echo "Waiting for the sender phone's bug report..."
  if wait "$sender_bug_pid" && [ -s "$session_dir/sender/${label}_sender_bugreport.zip" ]; then
    sender_status="logcat_and_bugreport_collected"
  else
    sender_status="logcat_collected_bugreport_failed"
    echo "warning: the sender phone's bug report failed (see $session_dir/sender/sender_bugreport.log). Retry: adb -s $sender_serial bugreport $session_dir/sender/${label}_sender_bugreport.zip" >&2
  fi
fi

limit_end="$(adbc shell settings get global ingress_rate_limit_bytes_per_second 2>/dev/null | tr -d '\r')"
case "${limit_end:-null}" in
  null|-1) ;;
  *) echo "warning: the phone still reports a download limit (${limit_end}); clearing it." >&2
     adbc shell settings put global ingress_rate_limit_bytes_per_second -1 >/dev/null 2>&1 || true ;;
esac
finished=1
{
  printf '%s\n' "bluetooth_collection=$bt_status" "sender_phone=$sender_status" "wifi_direct_capture=$wifi_direct" "final_ingress_rate_limit_bytes_per_second=${limit_end:-null}" "status=finished" "session_ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  for f in "$pcap" "$pcap.txt" "$session_dir/logcat.txt" "$session_dir/webrtc_stats_check.txt" "$manifest" "$session_dir/run_e3.log" "$session_dir"/bt/* "$session_dir"/sender/* "$session_dir/wifi_direct.pcap"; do
    if [ -e "$f" ]; then printf 'file=%s\n' "$f"; fi
  done
} >> "$session_notes"

echo
echo "Session '$label' finished. Files in $session_dir:"
ls -la "$session_dir" "$session_dir/bt" 2>/dev/null | sed 's/^/  /'
echo
if [ -n "$manifest" ]; then
  echo "Report (PCAPdroid records the phone as its VPN address, usually 10.215.173.1):"
  echo "  $PY -m src.cli report-e3 --run $manifest=$pcap --ip 10.215.173.1 --udp-only"
  echo "Add more --run manifest=pcap pairs to compare sessions in one report."
fi
