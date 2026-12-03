#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY=".venv/bin/python"
"$PY" -m pytest -q
"$PY" -m src.cli check-env
"$PY" -m src.cli e1-generate
"$PY" -m src.cli e1-validate
"$PY" -m src.cli e2-generate
scratch="$(mktemp -d -t smartglasses_checks)"
for profile in baseline_4min loss_1pct loss_3pct loss_5pct loss_7pct loss_10pct loss_20pct c1_cap_250kbps c2_cap_100kbps c3_loss_1pct c4_loss_3pct c5_loss_5pct baseline moderate_1mbps strong_500kbps severe_250kbps repeated_500kbps; do
  "$PY" -m src.cli run-e3 --profile "$profile" --label "check_${profile}" --results-dir "$scratch"
done
"$PY" -m src.cli run-e3 --profile steady_0p5mbps --content low_motion --results-dir "$scratch"
"$PY" -m src.cli run-e3 --profile step_4_0p7_4 --content high_motion --interface en0 --target 192.168.2.20 --results-dir "$scratch"
"$PY" -m src.cli plan-sessions --seed 1 --out "$scratch/session_order.json"
for script in scripts/run_session.sh scripts/run_batch.sh scripts/go.sh scripts/check_webrtc_stats.sh scripts/mac_wifi_gateway.sh scripts/sender_logcat.sh scripts/adb_bandwidth_schedule.sh; do bash -n "$script"; done
bash -n scripts/run_session.sh scripts/capture_call.sh scripts/collect_bt_snoop.sh scripts/capture_phone.sh
rm -rf "$scratch"
