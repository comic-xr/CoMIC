#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

from=1
dry_run=0
while [ $# -gt 0 ]; do
  case "$1" in
    --from) from="${2:-}"; shift 2 ;;
    --from=*) from="${1#--from=}"; shift ;;
    --dry-run) dry_run=1; shift ;;
    -h|--help) echo "usage: bash scripts/run_batch.sh [--from N] [--dry-run]"; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
done
case "$from" in ''|*[!0-9]*|0) echo "--from needs a session number (1 up to the number of sessions in the saved order)." >&2; exit 2 ;; esac

PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"
batch_name="$("$PY" -c 'import json; print(json.load(open("config/experiments.json"))["e3"]["session_batch"]["name"])')"
order_file="${ORDER_FILE:-data/results/e3/session_order_${batch_name}.json}"
sessions_dir="${SESSIONS_DIR:-data/captures/sessions}"
[ -f "$order_file" ] || { echo "No session order at $order_file. Create it once with: python -m src.cli plan-sessions --seed <number>" >&2; exit 1; }
if [ "$dry_run" -eq 0 ] && [ ! -t 0 ]; then
  echo "run_batch.sh is interactive (run_session.sh waits for Enter at three points per session); run it in a terminal." >&2
  exit 2
fi

plan="$("$PY" -c '
import json, sys
p = json.load(open(sys.argv[1]))
for s in p["sessions"]:
    print("{}\t{}\t{}".format(s["order"], s["label"], s["profile_id"]))
' "$order_file")"
total="$(printf '%s\n' "$plan" | wc -l | tr -d ' ')"
[ "$from" -le "$total" ] || { echo "--from $from but the order only has $total sessions." >&2; exit 2; }

echo "Batch of $total sessions from $order_file (seed $("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["seed"])' "$order_file")), sessions land in $sessions_dir/"
[ "$dry_run" -eq 1 ] && echo "DRY RUN: nothing is recorded."

session_status() {
  local dir="$sessions_dir/$1"
  [ -e "$dir" ] || { echo missing; return; }
  grep -q '^status=finished$' "$dir/session.txt" 2>/dev/null && echo finished || echo unfinished
}
free_label() {
  local base="$1" suffix
  [ -e "$sessions_dir/$base" ] || { echo "$base"; return; }
  for suffix in b c d e f g h; do
    [ -e "$sessions_dir/$base$suffix" ] || { echo "$base$suffix"; return; }
  done
  echo "No free label left for $base (tried b..h); move old folders away." >&2
  return 1
}

done_count=0
while IFS="$(printf '\t')" read -r order label profile <&3; do
  [ "$order" -ge "$from" ] || continue
  status="$(session_status "$label")"
  case "$status" in
    finished)
      echo "[$order/$total] $label ($profile): already finished, skipping."
      continue ;;
    unfinished)
      new_label="$(free_label "$label")"
      echo "[$order/$total] $label ($profile): earlier attempt did not finish; recording again as $new_label." ;;
    missing)
      new_label="$label" ;;
  esac
  if [ "$dry_run" -eq 1 ]; then
    echo "[$order/$total] would run: bash scripts/run_session.sh $new_label $profile"
    continue
  fi
  echo
  echo "============================================================"
  echo "[$order/$total] Session $new_label, condition $profile"
  echo "============================================================"
  echo "Get ready: glasses connected to the companion phone, phone unlocked, on USB and using this Mac as its gateway, sender phone ready to call."
  echo "Press Enter to run this session, 's' + Enter to skip it, or 'q' + Enter to stop the batch."
  read -r answer
  case "$answer" in
    q|Q) echo "Stopped before session $order. Continue later with: bash scripts/run_batch.sh --from $order"; exit 0 ;;
    s|S) echo "Skipped $new_label. Record it later with: bash scripts/run_session.sh $new_label $profile"; continue ;;
  esac
  ran_label="$new_label"
  set +e
  SESSIONS_DIR="$sessions_dir" bash scripts/run_session.sh "$new_label" "$profile"
  rc=$?
  set -e
  if [ "$rc" -ne 0 ]; then
    echo
    echo "Session $new_label ended with exit code $rc (see $sessions_dir/$new_label/session.txt if it exists)." >&2
    echo "Press Enter to retry this condition under a new label, 'c' + Enter to continue with the next session, or 'q' + Enter to stop."
    read -r answer
    case "$answer" in
      q|Q) echo "Stopped at session $order. Continue later with: bash scripts/run_batch.sh --from $order"; exit 1 ;;
      c|C) continue ;;
      *) retry="$(free_label "$label")"
         ran_label="$retry"
         echo "Retrying as $retry."
         set +e
         SESSIONS_DIR="$sessions_dir" bash scripts/run_session.sh "$retry" "$profile"
         rc=$?
         set -e
         [ "$rc" -eq 0 ] || { echo "Retry $retry also failed (exit $rc). Fix the problem, then: bash scripts/run_batch.sh --from $order" >&2; exit 1; }
         ;;
    esac
  fi
  done_count=$((done_count + 1))
  if [ "$rc" -eq 0 ] && ! grep -q '^webrtc_stats_check=ok$' "$sessions_dir/$ran_label/session.txt" 2>/dev/null; then
    echo
    echo "The WebRTC statistics check did not pass for $ran_label (see $sessions_dir/$ran_label/webrtc_stats_check.txt)." >&2
    echo "The remaining sessions should only be recorded once the statistics appear in the logcat."
    echo "Press 'q' + Enter to stop here (recommended), or type 'go' + Enter to continue anyway."
    read -r answer
    case "$answer" in
      go|GO) ;;
      *) echo "Stopped after session $order. Continue later with: bash scripts/run_batch.sh --from $((order + 1))"; exit 1 ;;
    esac
  fi
done 3<<< "$plan"

echo
echo "Batch pass complete ($done_count session(s) recorded in this pass)."
runs=()
while IFS="$(printf '\t')" read -r order label profile; do
  for dir in "$sessions_dir/$label" "$sessions_dir/$label"[b-h]; do
    [ -d "$dir" ] || continue
    grep -q '^status=finished$' "$dir/session.txt" 2>/dev/null || continue
    name="$(basename "$dir")"
    manifest="$(ls -t "$dir"/runs/"$name"_*.json 2>/dev/null | head -1 || true)"
    [ -n "$manifest" ] && [ -s "$dir/$name.pcap" ] && runs+=("--run" "$manifest=$dir/$name.pcap")
  done
done <<< "$plan"
if [ "${#runs[@]}" -gt 0 ]; then
  echo "Combined report over every finished session in $sessions_dir (PCAPdroid records the phone as 10.215.173.1):"
  printf '  %s -m src.cli report-e3 --ip 10.215.173.1 --udp-only' "$PY"
  printf ' \\\n    %s %s' "${runs[@]}" | sed 's/^ \\$//'
  echo
  echo "It must say 'Session batch status: COMPLETE' with 2 of 2 for every condition."
else
  echo "No finished session found in $sessions_dir yet, so no report command to print."
fi
