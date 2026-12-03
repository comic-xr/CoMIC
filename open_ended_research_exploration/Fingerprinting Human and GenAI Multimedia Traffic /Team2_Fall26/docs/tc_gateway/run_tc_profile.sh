#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 3 || $# -gt 4 ]]; then
  echo 'Usage: sudo bash run_tc_profile.sh INTERFACE PROFILE NEW_OUTPUT_DIR [--dry-run]' >&2
  echo 'Profiles: baseline, 1mbit, 500kbit, 250kbit, repeat500' >&2
  exit 2
fi
trial_if=$1
trial_profile=$2
trial_out=$3
trial_dry=${4:-}
case "$trial_profile" in
  baseline) trial_rates=(10mbit); trial_waits=(300) ;;
  1mbit|500kbit|250kbit)
    trial_rates=(10mbit "$trial_profile" 10mbit); trial_waits=(60 60 180) ;;
  repeat500)
    trial_rates=(10mbit 500kbit 10mbit 500kbit 10mbit); trial_waits=(60 30 30 30 150) ;;
  *) echo 'Unknown profile' >&2; exit 2 ;;
esac
if [[ -n "$trial_dry" && "$trial_dry" != --dry-run ]]; then
  echo 'Optional fourth argument must be --dry-run' >&2; exit 2
fi
if [[ "$trial_dry" == --dry-run ]]; then
  trial_at=0
  for trial_i in "${!trial_rates[@]}"; do
    printf 't=%ss rate=%s duration=%ss\n' "$trial_at" "${trial_rates[$trial_i]}" "${trial_waits[$trial_i]}"
    trial_at=$((trial_at + trial_waits[trial_i]))
  done
  printf 'Total=%ss; no commands executed and no files created\n' "$trial_at"
  exit 0
fi
[[ $(uname -s) == Linux ]] || { echo 'Run on the Linux gateway' >&2; exit 2; }
[[ $EUID -eq 0 ]] || { echo 'Run with sudo' >&2; exit 2; }
command -v tc >/dev/null
command -v ip >/dev/null
ip link show dev "$trial_if" >/dev/null
tc qdisc show dev "$trial_if" | grep -Eq '^qdisc tbf 1: root' || {
  echo 'Install the initial root handle 1: TBF from the guide before running.' >&2
  exit 2
}
mkdir -- "$trial_out"
trial_events="$trial_out/events.tsv"
printf 'utc_time\tevent\trate\tburst\tlatency\n' > "$trial_events"
tc -s -d qdisc show dev "$trial_if" > "$trial_out/tc_before.txt"
ip -details link show dev "$trial_if" > "$trial_out/interface.txt"
tc -V > "$trial_out/tc_version.txt"
uname -sr > "$trial_out/kernel.txt"
printf 'interface=%s\nprofile=%s\n' "$trial_if" "$trial_profile" > "$trial_out/run.txt"

trial_stats_pid=''
trial_success=0
trial_log() {
  printf '%s\t%s\t%s\t%s\t100ms\n' "$(date -u '+%Y-%m-%dT%H:%M:%S.%3NZ')" "$1" "$2" "$3" | tee -a "$trial_events"
}
trial_set_rate() {
  local trial_rate=$1 trial_burst=4kb
  [[ "$trial_rate" != 10mbit ]] || trial_burst=16kb
  trial_log change_requested "$trial_rate" "$trial_burst"
  tc -s -d qdisc show dev "$trial_if" >> "$trial_out/tc_transitions.txt"
  tc qdisc change dev "$trial_if" root handle 1: tbf rate "$trial_rate" burst "$trial_burst" latency 100ms
  trial_log change_completed "$trial_rate" "$trial_burst"
  tc -s -d qdisc show dev "$trial_if" >> "$trial_out/tc_transitions.txt"
}
trial_cleanup() {
  local trial_rc=$?
  trap - EXIT
  if [[ -n "$trial_stats_pid" ]]; then
    kill "$trial_stats_pid" 2>/dev/null || true
    wait "$trial_stats_pid" 2>/dev/null || true
  fi
  if [[ "$trial_success" != 1 ]]; then
    trial_log interrupted_restore_requested 10mbit 16kb
    if tc qdisc change dev "$trial_if" root handle 1: tbf rate 10mbit burst 16kb latency 100ms; then
      trial_log interrupted_restore_completed 10mbit 16kb
    else
      echo 'Restore failed; manually apply the high-rate command from the guide.' >&2
      trial_rc=1
    fi
  fi
  tc -s -d qdisc show dev "$trial_if" > "$trial_out/tc_after.txt" || true
  exit "$trial_rc"
}
trap trial_cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

(
  while true; do
    date -u '+%Y-%m-%dT%H:%M:%S.%3NZ'
    tc -s -d qdisc show dev "$trial_if"
    sleep 1
  done
) >> "$trial_out/tc_every_second.txt" &
trial_stats_pid=$!

for trial_i in "${!trial_rates[@]}"; do
  trial_set_rate "${trial_rates[$trial_i]}"
  sleep "${trial_waits[$trial_i]}"
done
trial_log measured_run_finished 10mbit 16kb
trial_success=1
echo 'Run complete. High-bandwidth 10 Mbps setting remains active; stop captures after this point.'
