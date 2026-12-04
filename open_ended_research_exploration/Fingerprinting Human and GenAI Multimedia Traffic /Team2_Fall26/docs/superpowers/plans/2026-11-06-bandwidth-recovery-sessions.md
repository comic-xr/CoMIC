# Bandwidth Recovery Sessions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the project run and record Ruizhe's ten five-minute bandwidth-restriction sessions (five conditions, two each) with phone-side adb rate limiting, collect the full per-session bundle, and report Internet-side recovery.

**Architecture:** The existing E3 machinery (config profiles, `run_profile` with pluggable executors, `report-e3`) is extended rather than replaced: a new profile kind `dip_restriction` carries the five conditions, a new `AdbIngressRateLimitExecutor` applies the Android `ingress_rate_limit_bytes_per_second` setting with read-back verification, and a session shell script wraps capture, logcat, schedule, bugreport and HCI snoop into one bundle. Analysis adds a recovery-time summary per restricted period and batch coverage (n of 10 sessions).

**Tech Stack:** Python 3.9, numpy, matplotlib, pytest (existing); bash + adb + PCAPdroid (existing scripts).

**Spec:** `docs/superpowers/specs/2026-11-06-bandwidth-recovery-sessions.md`

## Global Constraints

- Python 3.9 compatible (no `match`, no `X | Y` types).
- Rate values exactly as the spec: 1 Mbps = 125000 B/s, 500 kbps = 62500, 250 kbps = 31250, -1 removes.
- Timelines exactly: ordinary = 60 s none / 60 s cap / 180 s none; repeated = 60 none / 30 @500k / 30 none / 30 @500k / 150 none; baseline = 300 s none.
- No synthetic captures, btsnoop files or bug reports may be created, not even as test fixtures. Unit tests use inline numeric arrays only (existing pattern in `tests/test_network.py`).
- Nothing changes a phone setting unless `--mode adb` is given; dry-run stays the default and spawns no process.
- Existing commands and profiles keep working (`steady_0p5mbps`, `step_4_0p7_4` remain valid).

## Review Focus

1. A stale limit left on the phone from an interrupted earlier session: the adb executor must set `-1` in `prepare()` and in `cleanup()` even when an epoch fails (test in Task 3).
2. `settings get` returning `null` (never set) must count as "no limit" (test in Task 2).
3. Two sessions of the same profile must not overwrite each other's plots in `report-e3` (test in Task 6).
4. Recovery never reached before the capture ends must be reported as not reached, not as a number (test in Task 5).
5. `run_session.sh` must refuse to reuse a session label so a second run never clobbers a real capture (manual error-path run in Task 7).

---

### Task 1: Configuration for the five conditions

**Files:**
- Modify: `config/experiments.json`
- Modify: `src/common/config.py` (`PROFILE_KINDS`, `validate_profile`, batch validation, `E3_CONTENT_CATEGORIES`)
- Test: `tests/test_config.py`, `tests/test_e3.py`

**Interfaces:**
- Produces: profiles `baseline` (300 s), `moderate_1mbps`, `strong_500kbps`, `severe_250kbps`, `repeated_500kbps` with kind `dip_restriction`; `config["e3"]["session_batch"] = {"name", "sessions_per_profile": 2, "profile_ids": [...5...], "warmup_seconds": 30}`; `config["e3"]["recovery"] = {"stable_window_seconds": 30, "recovery_fraction": 0.8, "sustain_windows": 5}`; `config["e3"]["clip_categories"]` gains `"moving_video"`; `get_batch(config)` returns the batch dict.

- [ ] Write failing tests: `test_dip_profiles_match_ruizhe_timeline` (epoch plans of the four dip profiles equal the spec timelines), `test_baseline_is_300_seconds`, `test_session_batch_lists_five_profiles_twice`, `test_dip_profile_must_start_and_end_unrestricted`, `test_batch_profile_ids_must_exist`.
- [ ] Run: `python -m pytest tests/test_config.py tests/test_e3.py -q` → FAIL.
- [ ] Add profiles, `session_batch`, `recovery` and `moving_video` to the config; add `dip_restriction` to `PROFILE_KINDS`; validate dip profiles (≥3 epochs, first and last `null`, at least one cap); validate the batch (ids exist, `sessions_per_profile` positive int, `warmup_seconds` ≥ 0); drop the "must include every kind" check in favour of "must include a baseline"; add `get_batch`.
- [ ] Update `test_real_baseline_run_waits_for_epoch_duration` to 300.
- [ ] Run the suite → PASS.

### Task 2: Shaping helpers for the Android ingress rate limit

**Files:**
- Modify: `src/network/shaping.py`
- Test: `tests/test_e3.py`

**Interfaces:**
- Produces: `INGRESS_SETTING = "ingress_rate_limit_bytes_per_second"`; `ingress_bytes_per_second(mbps) -> int` (None → -1); `parse_ingress_setting(text) -> int` ("null"/"" → -1); `adb_argv(serial, *args) -> list`; `describe_adb_commands(profile_plan, serial) -> list[str]`; `parse_pipe_bandwidth_kbit` returns `0.0` for an `unlimited` pipe line.

- [ ] Write failing tests: `test_ingress_values_match_email` (1.0→125000, 0.5→62500, 0.25→31250, None→-1), `test_parse_ingress_setting_null_means_no_limit`, `test_unlimited_pipe_readback_parses_as_zero`.
- [ ] Run → FAIL. Implement. Run → PASS.

### Task 3: `AdbIngressRateLimitExecutor`

**Files:**
- Modify: `src/network/scheduler.py`
- Test: `tests/test_e3.py`

**Interfaces:**
- Produces: `class AdbIngressRateLimitExecutor(serial=None, runner=shaping.default_runner, clock=time.time)` with `mode = "android_ingress_rate_limit"`, `shaping_method = "android_settings_ingress_rate_limit"`; `EVIDENCE_VERIFIED_ADB = "tool_verified_android_ingress_rate_limit"`; `TOOL_VERIFIED_EVIDENCE = (EVIDENCE_VERIFIED, EVIDENCE_VERIFIED_ADB)`; `DryRunExecutor(e3_config, interface, target, method="adb")`; `run_profile(..., session_label=None)` writes `manifest["session_label"]`, per-epoch `applied_time_utc`/`applied_epoch_s`, and `manifest["phone"]` (model, release, sdk, serial, clock offset) when the executor returns it from `prepare()`.
- Behaviour: `prepare()` requires exactly one adb device (or the given serial), records the previous setting, sets `-1` and verifies; `apply_epoch()` puts the value and verifies the read-back (cap_confirmed True on match, `apply_unverified` otherwise); `cleanup()` always sets `-1` and verifies; SDK < 33 → setup warning text in detail (not a failure).

- [ ] Write failing tests with a fake runner that keeps the setting in a dict: `test_adb_executor_applies_email_values_and_verifies` (strong_500kbps → puts `-1, 62500, -1` in order, all verified, evidence `tool_verified_android_ingress_rate_limit`, `bandwidth_cap_confirmed` True), `test_adb_executor_aborts_when_readback_disagrees` (status `aborted_epoch_not_confirmed`, and cleanup still put `-1`), `test_adb_executor_refuses_two_devices`, `test_adb_baseline_run_is_verified_but_has_no_cap` (`bandwidth_cap_confirmed` False), `test_dry_run_describes_adb_commands_by_default`.
- [ ] Run → FAIL. Implement. Generalise `classify_evidence` and `bandwidth_cap_confirmed` to `TOOL_VERIFIED_EVIDENCE`. Run → PASS.

### Task 4: CLI: `--mode adb`, `--label`, optional `--content`, `plan-sessions`

**Files:**
- Modify: `src/cli.py`
- Test: `tests/test_e3.py`

**Interfaces:**
- `run-e3 --mode adb [--serial S] [--label L] [--content C]`; `--content` default `moving_video`, validated against `clip_categories`; dry run describes adb commands unless `--interface`/`--target` given (then pf). Manifest filename becomes `<label>_<run_id>.json` when a label is given.
- `plan-sessions [--seed N] [--out PATH]` writes `data/results/e3/session_order.json`: two blocks, each a random permutation of the five profile ids, labels `<profile>_r<1|2>`.

- [ ] Tests: `test_cli_run_e3_dry_run_defaults_to_moving_video_and_adb_commands`, `test_plan_sessions_has_ten_sessions_two_per_profile`.
- [ ] Run → FAIL. Implement. Run → PASS.

### Task 5: Recovery analysis and batch completion

**Files:**
- Modify: `src/network/metrics.py` (`recovery_summary`), `src/analysis/e3_analysis.py` (`batch_completion_assessment`, wire recovery), `src/cli.py` (report uses batch)
- Test: `tests/test_network.py`, `tests/test_e3.py`

**Interfaces:**
- `recovery_summary(times, lengths, epochs, window_seconds, settings) -> list[dict]`, one dict per restricted epoch followed by an unrestricted epoch: `{"restricted_epoch_index", "reference_bits_per_second" (mean of the last stable_window_seconds of the preceding unrestricted epoch), "restricted_bits_per_second" (mean of the last stable window of the restricted epoch, whole epoch if shorter), "threshold_bits_per_second", "time_to_first_window_s", "time_to_sustained_s", "recovery_reached": bool, "capture_end_offset_s"}`. Times are seconds after the restriction ends; `None` when not reached.
- `batch_completion_assessment(results, batch) -> (complete: bool, findings: list[str], coverage: dict[profile_id -> int])`. Only runs with `counts_as_real_experiment` count; `complete` iff every batch profile has ≥ `sessions_per_profile` such runs.
- `analyze_e3_run(..., recovery_settings=None)` adds `result["recovery"]`.

- [ ] Tests with inline arrays: `test_recovery_time_found_after_restriction` (reference 1000 B/packet at 100 pps for 0-60 s, 20 pps 60-120 s, back to 100 pps from 125 s → first-window ≈ 5 s, sustained ≈ 5 s, reached True), `test_recovery_not_reached_is_reported_as_none`, `test_batch_completion_counts_two_per_profile`.
- [ ] Run → FAIL. Implement. Run → PASS.

### Task 6: Report and plots

**Files:**
- Modify: `src/reporting/e3_report.py`, `src/reporting/plots.py`, `src/cli.py` (`command_report_e3`), `src/cli.py` (`command_demo_synthetic` keeps working)
- Test: `tests/test_e3.py`

- Plot file names use `session_label or run_id`; report gains "Session batch coverage" table (profile, sessions with evidence, required), a "Recovery after restriction" table per run, a line with the phone clock offset when present, and keeps the old kind-based findings only as a secondary note.
- [ ] Test: `test_report_e3_two_runs_same_profile_keep_separate_plots` (dry-run manifests for the same profile with different labels produce two different PNG names) — uses the existing synthetic helper only because the existing test file already does; do not add fixtures.
- [ ] Run → FAIL. Implement. Run → PASS. Also run `python -m src.cli demo-synthetic` → still NOT COMPLETE.

### Task 7: Session bundle script

**Files:**
- Modify: `scripts/capture_call.sh` (honour `CAPTURE_DIR`, `BT_DIR`)
- Create: `scripts/run_session.sh`
- Modify: `scripts/run_software_checks.sh` (dry-run the five profiles)

- `bash scripts/run_session.sh <label> <profile>`; env `WARMUP_SECONDS=30 POST_SECONDS=10 APP_FILTER PCAPDROID_PORT ANDROID_SERIAL`. Output under `data/captures/sessions/<label>/`: `<label>.pcap(.txt)`, `logcat.txt`, `runs/<label>_<run_id>.json`, `bt/<label>_btsnoop_hci.log*`, `bt/<label>_bugreport.zip` (kept), `session.txt`.
- Flow: preflight (one adb device, Bluetooth on, snoop mode, current limit); clear + start logcat; start `capture_call.sh` in the background with `SKIP_BT=1`; wait for the pcap to grow; prompt "start the call, press Enter when connected"; count down warm-up; run `python -m src.cli run-e3 --profile P --mode adb --label L --results-dir <dir>`; wait `POST_SECONDS`; `kill -TERM` the capture; stop logcat; prompt to end the call; `KEEP_BUGREPORT=1 CAPTURE_DIR=<dir>/bt bash scripts/collect_bt_snoop.sh L`; write `session.txt`; print the `report-e3` command.
- On any exit the script restores `-1` on the phone and stops logcat/capture.
- [ ] `bash -n` both scripts; run `run_session.sh` with no args (usage, exit 2), with an existing label dir (refuses, exit 1), with no adb device (clear message, exit 1).

### Task 8: Documentation

**Files:**
- Create: `docs/tc_gateway/TC_STUDENT_GUIDE.md`, `docs/tc_gateway/run_tc_profile.sh`, `docs/tc_gateway/NEXT_10_RUNS_BANDWIDTH.md` (verbatim copies)
- Create: `docs/SESSION_CHECKLIST.md`
- Modify: `README.md`

- README: new section "E3 bandwidth recovery batch (10 sessions)" with the condition table, the timelines, the adb method and its numbers, `run_session.sh` usage, bundle contents, `report-e3` usage and the recovery metric, what the tool does not measure (glasses-side quality), and the tc alternative. Update the profile table and mode table (`adb`), `--content` default, and the `plan-sessions` command.
- [ ] Verify: `bash scripts/run_software_checks.sh` passes end to end.
