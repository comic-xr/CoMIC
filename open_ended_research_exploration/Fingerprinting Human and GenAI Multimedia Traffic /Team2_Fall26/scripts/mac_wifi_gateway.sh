#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

action="${1:-}"
case "$action" in start|stop|status) ;; *) echo "usage: bash scripts/mac_wifi_gateway.sh start|status|stop" >&2; exit 2 ;; esac

ANCHOR="com.apple/smartglasses_nat"
STATE="${TMPDIR:-/tmp}/smartglasses_wifi_gateway.state"

iface="$(route -n get default 2>/dev/null | awk '/interface:/{print $2}')"
router="$(route -n get default 2>/dev/null | awk '/gateway:/{print $2}')"
mac_ip=""
[ -z "$iface" ] || mac_ip="$(ipconfig getifaddr "$iface" 2>/dev/null || true)"

find_phone() {
  command -v adb >/dev/null 2>&1 || { echo "adb not found. Install it with: brew install --cask android-platform-tools" >&2; return 1; }
  local attached serial
  attached="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device"{print $1}')"
  if [ -n "${ANDROID_SERIAL:-}" ]; then
    printf '%s\n' "$attached" | grep -qx "$ANDROID_SERIAL" || { echo "ANDROID_SERIAL=$ANDROID_SERIAL is not attached and authorised (adb devices)." >&2; return 1; }
    phone="$ANDROID_SERIAL"
    return 0
  fi
  phone=""
  for serial in $attached; do
    if [ "$(adb -s "$serial" shell pm list packages com.emanuelef.remote_capture 2>/dev/null < /dev/null | grep -c . || true)" -gt 0 ]; then
      [ -z "$phone" ] || { echo "More than one attached phone has PCAPdroid; set ANDROID_SERIAL to the companion phone's serial." >&2; return 1; }
      phone="$serial"
    fi
  done
  [ -n "$phone" ] || { echo "No attached phone with PCAPdroid found. Plug in the companion phone (unlocked, USB debugging allowed), or set ANDROID_SERIAL." >&2; return 1; }
}
phone_wifi() {
  local addr
  addr="$(adb -s "$phone" shell ip -4 -o addr show wlan0 2>/dev/null < /dev/null | tr -d '\r' | awk '{print $4}' | head -1)"
  phone_ip="${addr%%/*}"
  phone_prefix="${addr##*/}"
  phone_gw="$(adb -s "$phone" shell ip -4 route show table all 2>/dev/null < /dev/null | tr -d '\r' | awk '$1=="default" && / dev wlan0 /{for (i = 1; i < NF; i++) if ($i == "via") print $(i + 1)}' | head -1)"
  phone_v6="$(adb -s "$phone" shell ip -6 -o addr show wlan0 scope global 2>/dev/null < /dev/null | tr -d '\r' | awk '{print $4}' | tr '\n' ' ')"
}

if [ "$action" = "stop" ]; then
  echo "Turning the Wi-Fi gateway off (type your Mac password if asked)..."
  sudo pfctl -a "$ANCHOR" -F all >/dev/null 2>&1 || true
  prev_forwarding=0
  prev_redirect=1
  token=""
  # shellcheck disable=SC1090
  [ ! -f "$STATE" ] || . "$STATE"
  [ -z "$token" ] || sudo pfctl -X "$token" >/dev/null 2>&1 || true
  sudo sysctl -w net.inet.ip.forwarding="$prev_forwarding" net.inet.ip.redirect="$prev_redirect" >/dev/null
  rm -f "$STATE"
  echo "Off: NAT rule removed, forwarding=$prev_forwarding, redirect=$prev_redirect."
  echo "Now set the companion phone back: Wi-Fi settings > this network > edit > Advanced > IP settings: DHCP."
  exit 0
fi

[ -n "$iface" ] && [ -n "$mac_ip" ] || { echo "This Mac has no Internet connection (no default route). Join the Wi-Fi network first." >&2; exit 1; }
find_phone
phone_wifi
[ -n "$phone_ip" ] || { echo "The companion phone ($phone) has no Wi-Fi address. Join the same Wi-Fi network as this Mac." >&2; exit 1; }
phone_route="$(route -n get "$phone_ip" 2>/dev/null | awk '/interface:/{print $2}')"

echo "This Mac:        $mac_ip on $iface, router $router"
echo "Companion phone: $phone, Wi-Fi $phone_ip/$phone_prefix, sends its Internet traffic to ${phone_gw:-?}"
if [ "$phone_route" != "$iface" ] || route -n get "$phone_ip" 2>/dev/null | grep -q 'gateway:'; then
  echo "The phone is not on the same Wi-Fi network as this Mac (the Mac reaches $phone_ip via ${phone_route:-nothing}, not directly on $iface). Put both on the same network." >&2
  exit 1
fi

if [ "$action" = "status" ]; then
  echo "forwarding=$(sysctl -n net.inet.ip.forwarding) (needs 1), redirect=$(sysctl -n net.inet.ip.redirect) (needs 0)"
  [ -f "$STATE" ] && echo "started by this script: yes ($STATE)" || echo "started by this script: no"
  if [ "$phone_gw" = "$mac_ip" ]; then echo "phone gateway: this Mac (ok)"; else echo "phone gateway: ${phone_gw:-?}, NOT this Mac ($mac_ip)"; fi
  [ -z "$phone_v6" ] && echo "phone IPv6: none (ok)" || echo "phone IPv6: $phone_v6 -> must be blocked during a session (run_session.sh checks it while PCAPdroid captures)"
  echo "The NAT rule itself needs sudo to read: sudo pfctl -a $ANCHOR -s nat"
  exit 0
fi

echo
echo "Turning the Wi-Fi gateway on (type your Mac password if asked)..."
sudo -v
if [ ! -f "$STATE" ]; then
  printf 'prev_forwarding=%s\nprev_redirect=%s\n' "$(sysctl -n net.inet.ip.forwarding)" "$(sysctl -n net.inet.ip.redirect)" > "$STATE"
fi
sudo sysctl -w net.inet.ip.forwarding=1 net.inet.ip.redirect=0 >/dev/null
if ! grep -q '^token=' "$STATE"; then
  token="$(sudo pfctl -E 2>&1 | sed -n 's/.*Token *: *\([0-9]*\).*/\1/p' | head -1)"
  printf 'token=%s\n' "$token" >> "$STATE"
fi
if ! sudo pfctl -s nat 2>/dev/null | grep -q 'nat-anchor "com.apple/\*"'; then
  echo "The running pf rules have no 'nat-anchor \"com.apple/*\"' line, so the NAT rule would be ignored." >&2
  echo "Load the standard macOS rules once with: sudo pfctl -f /etc/pf.conf   and run this command again." >&2
  exit 1
fi
rule="nat on $iface inet from ! ($iface) to any -> ($iface)"
printf '%s\n' "$rule" | sudo pfctl -a "$ANCHOR" -f - 2>/dev/null
sudo pfctl -a "$ANCHOR" -s nat 2>/dev/null | grep -q "^nat on $iface " || { echo "The NAT rule did not load: $rule" >&2; exit 1; }
echo "Mac side ready: forwarding on, redirects off, rule: $rule"

if [ "$phone_gw" != "$mac_ip" ]; then
  cat <<MSG

Now on the COMPANION phone (the Pixel paired with the glasses):
  Settings > Network & internet > Internet > tap the gear next to the connected Wi-Fi network
  > pencil (edit) at the top > Advanced options > IP settings: Static, then type exactly:
      IP address             $phone_ip
      Gateway                $mac_ip
      Network prefix length  $phone_prefix
      DNS 1                  8.8.8.8
      DNS 2                  1.1.1.1
  Save, wait until the Wi-Fi shows "Connected", keep mobile data off.
Press Enter here when that is done.
MSG
  if [ -t 0 ]; then read -r _; else echo "(not a terminal: run 'bash scripts/mac_wifi_gateway.sh status' after changing the phone)"; exit 0; fi
  phone_wifi
fi

problems=0
if [ "$phone_gw" = "$mac_ip" ]; then
  echo "ok: the phone sends its Internet traffic to this Mac ($mac_ip)."
else
  echo "NOT OK: the phone's Wi-Fi still uses ${phone_gw:-?} as its gateway, not this Mac ($mac_ip). The static settings were not saved: IP settings must say Static and Gateway must be $mac_ip. Then run this command again." >&2
  problems=1
fi
if [ "$problems" -ne 0 ]; then
  :
elif adb -s "$phone" shell ping -c 3 -W 2 1.1.1.1 < /dev/null 2>/dev/null | grep -Eq ' [1-3] received'; then
  echo "ok: the phone reaches the Internet through this Mac."
else
  echo "NOT OK: the phone cannot reach the Internet (ping 1.1.1.1). If the gateway line above is ok, the router probably isolates Wi-Fi clients from each other; use another Wi-Fi network or a phone hotspot." >&2
  problems=1
fi
if [ -n "$phone_v6" ]; then
  echo "note: the phone has a global IPv6 address ($phone_v6). IPv6 comes straight from the router and would bypass this Mac. PCAPdroid's capture blocks IPv6 on the phone while it runs; run_session.sh verifies that at the start of every session and stops if IPv6 still works. Switching IPv6 off on the router removes the question entirely."
fi
[ "$problems" -eq 0 ] || exit 1
echo
echo "Next: bash scripts/go.sh check     (must print 'OK: Loss path verified' before any session is recorded)"
echo "When you are done for the day: bash scripts/mac_wifi_gateway.sh stop"
