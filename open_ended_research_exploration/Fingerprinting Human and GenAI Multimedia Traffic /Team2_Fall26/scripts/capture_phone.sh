#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

label="${1:-}"
phone_ip="${2:-}"
iface="${3:-}"
if [ -z "$label" ]; then
  echo "usage: bash scripts/capture_phone.sh <label> [phone_ip] [interface]" >&2
  exit 2
fi

if [ -z "$iface" ]; then
  if ifconfig rvi0 >/dev/null 2>&1; then
    iface="rvi0"
  else
    iface="$(ifconfig | awk '/^[a-z0-9]+:/{i=$1; sub(":","",i)} /inet 192\.168\.2\.1 /{print i; exit}')"
  fi
fi
if [ -z "$iface" ]; then
  cat >&2 <<'MSG'
No capture path to the phone was found on this Mac. Set one up first:
  iPhone over USB : plug in, tap Trust on the phone, then run   rvictl -s <UDID>   (interface rvi0 appears)
  Internet Sharing: turn it on in System Settings > General > Sharing, join the phone to the Mac's
                    Wi-Fi, and an interface with address 192.168.2.1 appears.
Or pass the interface explicitly as the third argument.
MSG
  exit 1
fi

linktype=""
available="$(tcpdump -i "$iface" -L 2>&1 || true)"
if echo "$available" | grep -q '^  EN10MB'; then
  linktype="EN10MB"
elif echo "$available" | grep -q '^  RAW'; then
  linktype="RAW"
fi
if [ -z "$linktype" ]; then
  echo "warning: $iface offers none of the link types this project decodes; capturing with its default." >&2
fi

capture_dir="${CAPTURE_DIR:-data/captures}"
mkdir -p "$capture_dir"
out="$capture_dir/${label}.pcap"
if [ -e "$out" ]; then
  echo "Refusing to overwrite existing capture: $out (choose another label or move the file)" >&2
  exit 1
fi

args=(-i "$iface" -w "$out" -s 0)
[ -n "$linktype" ] && args+=(-y "$linktype")
[ -n "${CAPTURE_MAX_PACKETS:-}" ] && args+=(-c "$CAPTURE_MAX_PACKETS")
filter=()
[ -n "$phone_ip" ] && filter=(host "$phone_ip")

start_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "Capturing on $iface (link type ${linktype:-default}) -> $out"
echo "Filter: ${filter[*]:-none}. Started $start_utc. Press Ctrl-C to stop."
status=0
tcpdump "${args[@]}" ${filter[@]+"${filter[@]}"} || status=$?
end_utc="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%s\n' "label=$label" "interface=$iface" "phone_ip=${phone_ip:-}" "start_utc=$start_utc" "end_utc=$end_utc" > "$out.txt"
echo "Stopped $end_utc. File: $out ($(du -h "$out" | cut -f1)); notes in $out.txt"
echo "Next: python -m src.cli analyze-pcap $out${phone_ip:+ --ip $phone_ip} --udp-only"
exit "$status"
