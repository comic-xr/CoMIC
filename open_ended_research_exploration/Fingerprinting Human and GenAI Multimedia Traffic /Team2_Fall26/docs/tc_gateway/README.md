# Linux tc gateway method (alternative, from Ruizhe)

These three files were supplied with the 10-session request on 2026-11-03 and are kept here
unchanged:

- `TC_STUDENT_GUIDE.md`: how to use an Ubuntu laptop as the receiving phone's Wi-Fi gateway and
  shape its downlink with `tc` (TBF), with 10 Mbps as the high-bandwidth reference.
- `run_tc_profile.sh`: automates the five profiles on the gateway (`baseline`, `1mbit`, `500kbit`,
  `250kbit`, `repeat500`) and logs the exact transition times and tc counters.
- `NEXT_10_RUNS_BANDWIDTH.md`: the collection plan and analysis questions behind the batch.

This project's own tooling uses the other method from the same request, the phone-side
`adb shell settings put global ingress_rate_limit_bytes_per_second` limit, driven from the Mac
(see the main README, section "E3 bandwidth recovery batch"). Use one method for all ten sessions.

If you do use the gateway, keep timing with the gateway script and record the session with
`python -m src.cli run-e3 --profile <profile> --mode external --label <label>` so that the manifest
and the report format stay the same; the manifest then records the caps as operator-reported.
