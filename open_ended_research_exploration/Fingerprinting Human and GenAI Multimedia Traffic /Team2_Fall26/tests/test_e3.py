import os
import socket
import subprocess

import pytest

from src.analysis.e3_analysis import analyze_e3_run, e3_completion_assessment
from src.analysis.synthetic import write_synthetic_profile_capture
from src.common.config import PROFILE_KINDS, get_profile
from src.common.errors import SafetyError
from src.common.fsutil import write_json
from src.network import shaping
from src.network.scheduler import (
    BaselineExecutor,
    DryRunExecutor,
    ExternalOperatorExecutor,
    PfDummynetExecutor,
    build_epoch_plan,
    run_profile,
)


def forbid(*args, **kwargs):
    raise AssertionError("A process or network-setting call was attempted during a dry run")


@pytest.fixture()
def no_side_effects(monkeypatch):
    monkeypatch.setattr(subprocess, "run", forbid)
    monkeypatch.setattr(subprocess, "Popen", forbid)
    monkeypatch.setattr(subprocess, "call", forbid)
    monkeypatch.setattr(subprocess, "check_call", forbid)
    monkeypatch.setattr(subprocess, "check_output", forbid)
    monkeypatch.setattr(os, "system", forbid)
    monkeypatch.setattr(os, "execv", forbid)
    monkeypatch.setattr(os, "popen", forbid)


def test_step_profile_order_and_durations(config):
    plan = build_epoch_plan(get_profile(config, "step_4_0p7_4"))
    assert [e["target_bandwidth_mbps"] for e in plan] == [4.0, 0.7, 4.0]
    assert [e["duration_seconds"] for e in plan] == [60, 60, 60]
    assert [e["planned_offset_s"] for e in plan] == [0, 60, 120]
    assert plan[-1]["planned_end_offset_s"] == 180


def test_steady_and_baseline_profiles(config):
    steady = build_epoch_plan(get_profile(config, "steady_0p5mbps"))
    assert [e["target_bandwidth_mbps"] for e in steady] == [0.5]
    baseline = build_epoch_plan(get_profile(config, "baseline"))
    assert [e["target_bandwidth_mbps"] for e in baseline] == [None]


def test_dry_run_changes_nothing_and_runs_no_processes(config, no_side_effects):
    messages = []

    def forbidden_sleep(seconds):
        raise AssertionError("dry run must not wait in real time")

    for profile in config["e3"]["profiles"]:
        manifest = run_profile(profile, DryRunExecutor(config["e3"], "en0", "192.168.2.20"), "low_motion", sleeper=forbidden_sleep, log=messages.append)
        assert manifest["mode"] == "dry_run"
        assert manifest["status"] == "dry_run_completed_nothing_applied"
        assert manifest["evidence_class"] == "not_evidence_dry_run"
        assert manifest["bandwidth_cap_confirmed"] is False
        assert all(e["cap_confirmed"] is False for e in manifest["epochs"])
        assert len(manifest["epochs"]) == len(profile["epochs"])
        assert manifest["caveat"].startswith("DRY RUN")
        for epoch in manifest["epochs"]:
            assert all(isinstance(c, str) for c in epoch["commands"])


def test_dry_run_manifest_records_required_fields(config):
    manifest = run_profile(get_profile(config, "step_4_0p7_4"), DryRunExecutor(config["e3"]), "high_motion", log=lambda m: None)
    for key in ("profile_id", "profile_kind", "content_category", "start_time_utc", "end_time_utc", "status"):
        assert manifest[key]
    for epoch in manifest["epochs"]:
        for key in ("duration_seconds", "target_bandwidth_mbps", "start_time_utc", "end_time_utc", "status"):
            assert key in epoch


def test_dry_run_default_cli_mode_is_dry_run(config, tmp_path, no_side_effects):
    from src.cli import main

    code = main(["run-e3", "--profile", "step_4_0p7_4", "--content", "low_motion", "--results-dir", str(tmp_path)])
    assert code == 0
    assert list((tmp_path / "runs").glob("*.json"))


def test_pf_executor_requires_confirmation_object(config):
    with pytest.raises(SafetyError):
        PfDummynetExecutor(None, config["e3"])
    with pytest.raises(SafetyError):
        PfDummynetExecutor("yes", config["e3"])


def test_confirmation_with_wrong_phrase_runs_no_privileged_command():
    calls = []

    def runner(argv, input_text=None):
        calls.append(argv)
        return 0, "interface: en0\n", ""

    with pytest.raises(SafetyError, match="did not match"):
        shaping.confirm_shaping_target("en0", "192.168.2.20", lambda prompt: "yes", runner)
    assert all(argv[0] != "sudo" for argv in calls)


def test_confirmation_rejects_interface_mismatch():
    runner = lambda argv, input_text=None: (0, "   interface: bridge100\n", "")
    with pytest.raises(SafetyError, match="routes"):
        shaping.confirm_shaping_target("en0", "192.168.2.20", lambda prompt: "APPLY en0 192.168.2.20", runner)


@pytest.mark.parametrize("target", ["any", "0.0.0.0", "127.0.0.1", "224.0.0.1", "192.168.1.0/24", ""])
def test_unsafe_targets_rejected(target):
    with pytest.raises(SafetyError):
        shaping.validate_target_address(target)


def test_bad_interface_rejected():
    with pytest.raises(SafetyError):
        shaping.validate_interface_name("en0; rm -rf /")


def make_fake_pf_runner(report_kbit=None, fail_on=None):
    calls = []
    state = {"kbit": None}

    def runner(argv, input_text=None):
        calls.append((argv, input_text))
        joined = " ".join(argv)
        if fail_on and fail_on in joined:
            return 1, "", "simulated failure"
        if "pfctl -E" in joined:
            return 0, "", "Token : 4242\n"
        if "dnctl pipe" in joined and " config " in joined:
            state["kbit"] = int(argv[argv.index("bw") + 1].replace("Kbit/s", ""))
            return 0, "", ""
        if "dnctl pipe" in joined and joined.endswith("show"):
            value = report_kbit if report_kbit is not None else state["kbit"]
            if value == 0:
                return 0, "{:05d}: unlimited    0 ms burst 0\n".format(4721), ""
            return 0, "{:05d}: {:.3f} Kbit/s    0 ms burst 0\n".format(4721, value), ""
        return 0, "", ""

    return runner, calls


def test_pf_executor_confirms_only_when_readback_matches(config):
    confirmation = shaping.ShapingConfirmation("en0", "192.168.2.20")
    runner, calls = make_fake_pf_runner()
    executor = PfDummynetExecutor(confirmation, config["e3"], runner)
    manifest = run_profile(get_profile(config, "step_4_0p7_4"), executor, "low_motion", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert manifest["evidence_class"] == "tool_verified_pf_dummynet_configuration"
    assert manifest["bandwidth_cap_confirmed"] is True
    assert [e["cap_confirmed"] for e in manifest["epochs"]] == [True, True, True]
    configured = [argv[-1] for argv, _ in calls if "config" in argv]
    assert configured == ["4000Kbit/s", "700Kbit/s", "4000Kbit/s"]
    assert all(argv[0] == "sudo" for argv, _ in calls)
    assert manifest["cleanup"]["status"] == "cleaned_up"
    assert any("-X" in argv and "4242" in argv for argv, _ in calls)


def test_pf_executor_does_not_claim_cap_when_readback_disagrees(config):
    confirmation = shaping.ShapingConfirmation("en0", "192.168.2.20")
    runner, _ = make_fake_pf_runner(report_kbit=9999.0)
    manifest = run_profile(get_profile(config, "steady_0p5mbps"), PfDummynetExecutor(confirmation, config["e3"], runner), "low_motion", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["bandwidth_cap_confirmed"] is False
    assert manifest["evidence_class"] == "none_run_did_not_complete"
    assert manifest["status"] == "aborted_epoch_not_confirmed"


def test_pf_executor_setup_failure_is_reported_and_cleaned(config):
    confirmation = shaping.ShapingConfirmation("en0", "192.168.2.20")
    runner, calls = make_fake_pf_runner(fail_on="-f -")
    manifest = run_profile(get_profile(config, "steady_0p5mbps"), PfDummynetExecutor(confirmation, config["e3"], runner), "low_motion", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "setup_failed"
    assert manifest["bandwidth_cap_confirmed"] is False
    assert manifest["epochs"] == []
    assert any("-X" in argv for argv, _ in calls)


def test_external_operator_is_never_tool_verified(config):
    answers = iter(["applied", "applied", "applied"])
    executor = ExternalOperatorExecutor(lambda prompt: next(answers), tell_fn=lambda m: None)
    manifest = run_profile(get_profile(config, "step_4_0p7_4"), executor, "low_motion", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["evidence_class"] == "operator_reported_not_tool_verified"
    assert manifest["bandwidth_cap_confirmed"] is False


def test_external_operator_decline_aborts(config):
    executor = ExternalOperatorExecutor(lambda prompt: "no", tell_fn=lambda m: None)
    manifest = run_profile(get_profile(config, "steady_0p5mbps"), executor, "low_motion", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "aborted_epoch_not_confirmed"
    assert manifest["evidence_class"] == "none_run_did_not_complete"


def test_baseline_executor_rejects_restricted_profile(config):
    with pytest.raises(SafetyError):
        BaselineExecutor().prepare(get_profile(config, "steady_0p5mbps"))


def test_real_baseline_run_waits_for_epoch_duration(config):
    slept = []
    manifest = run_profile(get_profile(config, "baseline"), BaselineExecutor(), "low_motion", sleeper=slept.append, log=lambda m: None)
    assert sum(slept) == pytest.approx(300)
    assert manifest["evidence_class"] == "real_baseline_no_cap_needed"


def test_synthetic_data_never_counts_as_completed_e3(config, tmp_path):
    results = []
    for profile in config["e3"]["profiles"]:
        manifest = run_profile(profile, DryRunExecutor(config["e3"]), "low_motion", log=lambda m: None)
        manifest_path = write_json(tmp_path / (profile["id"] + ".json"), manifest)
        capture = write_synthetic_profile_capture(tmp_path / ("synthetic_" + profile["id"] + ".pcap"), profile, 2.0, 1)
        results.append(analyze_e3_run(manifest_path, capture, 1.0, align_to_capture_start=True))
    assert not any(r["counts_as_real_experiment"] for r in results)
    complete, findings = e3_completion_assessment(results, PROFILE_KINDS)
    assert complete is False
    assert len(findings) >= 3


def test_synthetic_step_capture_shows_rate_drop_in_middle_epoch(config, tmp_path):
    profile = get_profile(config, "step_4_0p7_4")
    manifest = run_profile(profile, DryRunExecutor(config["e3"]), "low_motion", log=lambda m: None)
    manifest_path = write_json(tmp_path / "m.json", manifest)
    capture = write_synthetic_profile_capture(tmp_path / "synthetic_step.pcap", profile, 2.0, 1)
    result = analyze_e3_run(manifest_path, capture, 1.0, align_to_capture_start=True)
    rates = [e["mean_bits_per_second"] for e in result["epoch_summaries"]]
    assert rates[1] < 0.5 * rates[0]
    assert rates[1] < 0.7e6
    assert result["alignment"] == "capture_start_assumed"


def test_report_e3_cli_flags_incomplete(config, tmp_path):
    from src.cli import main

    profile = get_profile(config, "steady_0p5mbps")
    manifest = run_profile(profile, DryRunExecutor(config["e3"]), "low_motion", log=lambda m: None)
    manifest_path = write_json(tmp_path / "m.json", manifest)
    capture = write_synthetic_profile_capture(tmp_path / "synthetic_s.pcap", profile, 2.0, 1)
    code = main(["report-e3", "--run", "{}={}".format(manifest_path, capture), "--align-to-capture-start", "--results-dir", str(tmp_path / "r"), "--report-dir", str(tmp_path / "rep")])
    assert code == 0
    text = (tmp_path / "rep" / "e3_report.md").read_text()
    assert "NOT COMPLETE" in text
    assert "SYNTHETIC" in text


def test_cli_rejects_invalid_capture(tmp_path, capsys):
    from src.cli import main

    bad = tmp_path / "bad.pcap"
    bad.write_text("nope")
    assert main(["analyze-pcap", str(bad)]) == 2
    assert "not a PCAP or PCAPNG" in capsys.readouterr().err


def test_cli_macos_pf_mode_requires_target(capsys):
    from src.cli import main

    assert main(["run-e3", "--profile", "steady_0p5mbps", "--content", "low_motion", "--mode", "macos-pf"]) == 2
    assert "requires both --interface and --target" in capsys.readouterr().err


def test_dry_run_source_contains_no_privileged_execution_path():
    import inspect

    source = inspect.getsource(DryRunExecutor)
    assert "run_privileged" not in source and "subprocess" not in source and "runner" not in source


def test_dip_profiles_match_ruizhe_timeline(config):
    def timeline(profile_id):
        return [(e["target_bandwidth_mbps"], e["duration_seconds"]) for e in build_epoch_plan(get_profile(config, profile_id))]

    assert timeline("moderate_1mbps") == [(None, 60), (1.0, 60), (None, 180)]
    assert timeline("strong_500kbps") == [(None, 60), (0.5, 60), (None, 180)]
    assert timeline("severe_250kbps") == [(None, 60), (0.25, 60), (None, 180)]
    assert timeline("repeated_500kbps") == [(None, 60), (0.5, 30), (None, 30), (0.5, 30), (None, 150)]
    for profile_id in ("moderate_1mbps", "strong_500kbps", "severe_250kbps", "repeated_500kbps"):
        assert get_profile(config, profile_id)["kind"] == "dip_restriction"
        assert build_epoch_plan(get_profile(config, profile_id))[-1]["planned_end_offset_s"] == 300


def test_baseline_is_300_seconds(config):
    plan = build_epoch_plan(get_profile(config, "baseline"))
    assert [(e["target_bandwidth_mbps"], e["duration_seconds"]) for e in plan] == [(None, 300)]


def test_session_batch_lists_seven_profiles_twice(config):
    batch = config["e3"]["session_batch"]
    assert batch["name"] == "loss_recovery_14_sessions"
    assert batch["profile_ids"] == ["baseline_4min", "loss_1pct", "loss_3pct", "loss_5pct", "loss_7pct", "loss_10pct", "loss_20pct"]
    assert batch["sessions_per_profile"] == 2
    assert config["e3"]["recovery"] == {"stable_window_seconds": 30, "recovery_fraction": 0.8, "sustain_windows": 5}
    assert "moving_video" in config["e3"]["clip_categories"]


def test_ingress_values_match_email():
    assert shaping.ingress_bytes_per_second(1.0) == 125000
    assert shaping.ingress_bytes_per_second(0.5) == 62500
    assert shaping.ingress_bytes_per_second(0.25) == 31250
    assert shaping.ingress_bytes_per_second(None) == -1
    assert shaping.INGRESS_SETTING == "ingress_rate_limit_bytes_per_second"


def test_parse_ingress_setting_null_means_no_limit():
    assert shaping.parse_ingress_setting("null\n") == -1
    assert shaping.parse_ingress_setting("") == -1
    assert shaping.parse_ingress_setting("62500\r\n") == 62500
    assert shaping.parse_ingress_setting("-1") == -1
    assert shaping.parse_ingress_setting("garbage") is None


def test_adb_argv_includes_serial_only_when_given():
    assert shaping.adb_argv(None, "shell", "settings", "get", "global", shaping.INGRESS_SETTING) == ["adb", "shell", "settings", "get", "global", "ingress_rate_limit_bytes_per_second"]
    assert shaping.adb_argv("ABC123", "shell", "echo")[:3] == ["adb", "-s", "ABC123"]


def test_describe_adb_commands_follow_the_plan(config):
    plan = build_epoch_plan(get_profile(config, "strong_500kbps"))
    commands = shaping.describe_adb_commands(plan, None)
    assert commands == [
        "adb shell settings put global ingress_rate_limit_bytes_per_second -1",
        "adb shell settings put global ingress_rate_limit_bytes_per_second 62500",
        "adb shell settings put global ingress_rate_limit_bytes_per_second -1",
    ]


def test_unlimited_pipe_readback_parses_as_zero():
    assert shaping.parse_pipe_bandwidth_kbit("04721: unlimited    0 ms burst 0\n", 4721) == 0.0


def make_fake_adb_runner(devices=("1A2B3C\tdevice",), initial="null", readback_override=None, sdk="35"):
    calls = []
    state = {"value": initial}

    def runner(argv, input_text=None):
        calls.append(argv)
        if argv[:2] == ["adb", "devices"]:
            return 0, "List of devices attached\n" + "\n".join(devices) + "\n\n", ""
        rest = argv[3:] if argv[1] == "-s" else argv[1:]
        if rest[:2] == ["shell", "getprop"]:
            return 0, {"ro.product.model": "Pixel 8a", "ro.build.version.release": "16", "ro.build.version.sdk": sdk}[rest[2]] + "\n", ""
        if rest[:4] == ["shell", "settings", "get", "global"]:
            return 0, (readback_override if readback_override is not None else state["value"]) + "\n", ""
        if rest[:4] == ["shell", "settings", "put", "global"]:
            state["value"] = rest[5]
            return 0, "", ""
        if rest[:2] == ["shell", "echo $EPOCHREALTIME"]:
            return 0, "1700000000.250000\n", ""
        return 0, "", ""

    return runner, calls, state


def put_values(calls):
    return [argv[-1] for argv in calls if "put" in argv]


def test_adb_executor_applies_email_values_and_verifies(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, state = make_fake_adb_runner()
    executor = AdbIngressRateLimitExecutor(runner=runner, clock=lambda: 1700000000.0)
    manifest = run_profile(get_profile(config, "strong_500kbps"), executor, "moving_video", sleeper=lambda s: None, log=lambda m: None, clock=lambda: 1700000000.0)
    assert manifest["status"] == "completed"
    assert put_values(calls) == ["-1", "-1", "62500", "-1", "-1"]
    assert [e["cap_confirmed"] for e in manifest["epochs"]] == [True, True, True]
    assert manifest["evidence_class"] == "tool_verified_android_ingress_rate_limit"
    assert manifest["bandwidth_cap_confirmed"] is True
    assert manifest["mode"] == "android_ingress_rate_limit"
    assert manifest["phone"]["model"] == "Pixel 8a"
    assert manifest["phone"]["serial"] == "1A2B3C"
    assert manifest["phone"]["clock_offset_s"] == pytest.approx(0.25)
    assert state["value"] == "-1"
    assert all(argv[0] == "adb" for argv in calls)


def test_adb_executor_aborts_when_readback_disagrees(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, state = make_fake_adb_runner(readback_override="0")
    manifest = run_profile(get_profile(config, "strong_500kbps"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "setup_failed"
    assert manifest["bandwidth_cap_confirmed"] is False
    assert manifest["evidence_class"] == "none_run_did_not_complete"
    assert put_values(calls)[-1] == "-1"


def test_adb_executor_aborts_epoch_when_readback_disagrees_mid_run(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, state = make_fake_adb_runner()
    real_runner = runner

    def flaky(argv, input_text=None):
        code, out, err = real_runner(argv, input_text)
        if "get" in argv and state["value"] == "62500":
            return 0, "null\n", ""
        return code, out, err

    manifest = run_profile(get_profile(config, "strong_500kbps"), AdbIngressRateLimitExecutor(runner=flaky), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "aborted_epoch_not_confirmed"
    assert [e["cap_confirmed"] for e in manifest["epochs"]] == [True, False]
    assert put_values(calls)[-1] == "-1"
    assert manifest["cleanup"]["status"] == "cleaned_up"


def test_adb_executor_refuses_two_devices(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, _ = make_fake_adb_runner(devices=("1A2B3C\tdevice", "9Z8Y7X\tdevice"))
    manifest = run_profile(get_profile(config, "strong_500kbps"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "setup_failed"
    assert "two" in manifest["setup"]["detail"] or "2" in manifest["setup"]["detail"]
    assert put_values(calls) == []


def test_adb_executor_with_serial_selects_that_device(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, _ = make_fake_adb_runner(devices=("1A2B3C\tdevice", "9Z8Y7X\tdevice"))
    manifest = run_profile(get_profile(config, "baseline"), AdbIngressRateLimitExecutor(serial="9Z8Y7X", runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert all(argv[1:3] == ["-s", "9Z8Y7X"] for argv in calls if "shell" in argv)


def test_adb_executor_records_previous_setting(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, _ = make_fake_adb_runner(initial="62500")
    manifest = run_profile(get_profile(config, "baseline"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["phone"]["previous_ingress_rate_limit_bytes_per_second"] == 62500
    assert put_values(calls)[0] == "-1"


def test_adb_baseline_run_is_verified_but_has_no_cap(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, _ = make_fake_adb_runner()
    manifest = run_profile(get_profile(config, "baseline"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert manifest["evidence_class"] == "tool_verified_android_ingress_rate_limit"
    assert manifest["bandwidth_cap_confirmed"] is False
    assert put_values(calls) == ["-1", "-1", "-1"]


def test_adb_executor_refuses_android_below_13(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, _ = make_fake_adb_runner(sdk="31")
    manifest = run_profile(get_profile(config, "strong_500kbps"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "setup_failed"
    assert "Android 13" in manifest["setup"]["detail"]
    assert manifest["epochs"] == []
    assert manifest["bandwidth_cap_confirmed"] is False
    assert manifest["evidence_class"] == "none_run_did_not_complete"
    assert manifest["phone"]["sdk"] == "31"
    assert put_values(calls) and set(put_values(calls)) == {"-1"}


def test_adb_executor_refuses_unreadable_sdk(config):
    from src.network.scheduler import AdbIngressRateLimitExecutor

    runner, calls, _ = make_fake_adb_runner(sdk="")
    manifest = run_profile(get_profile(config, "baseline"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "setup_failed"
    assert manifest["epochs"] == []


def test_dry_run_describes_adb_commands_by_default(config, no_side_effects):
    manifest = run_profile(get_profile(config, "strong_500kbps"), DryRunExecutor(config["e3"]), "moving_video", log=lambda m: None)
    assert manifest["setup"]["commands"] == ["adb shell settings put global ingress_rate_limit_bytes_per_second -1"]
    assert [e["commands"] for e in manifest["epochs"]] == [
        ["adb shell settings put global ingress_rate_limit_bytes_per_second -1"],
        ["adb shell settings put global ingress_rate_limit_bytes_per_second 62500"],
        ["adb shell settings put global ingress_rate_limit_bytes_per_second -1"],
    ]
    assert manifest["cleanup"]["commands"] == ["adb shell settings put global ingress_rate_limit_bytes_per_second -1"]
    assert manifest["shaping_method"] == "none_dry_run"
    pf = run_profile(get_profile(config, "strong_500kbps"), DryRunExecutor(config["e3"], "en0", "192.168.2.20", method="macos-pf"), "moving_video", log=lambda m: None)
    assert pf["setup"]["commands"][0] == "sudo pfctl -E"


def test_run_profile_records_session_label_and_applied_times(config):
    manifest = run_profile(get_profile(config, "strong_500kbps"), DryRunExecutor(config["e3"]), "moving_video", log=lambda m: None, session_label="strong_500kbps_r1")
    assert manifest["session_label"] == "strong_500kbps_r1"
    for epoch in manifest["epochs"]:
        assert epoch["applied_time_utc"]
        assert epoch["applied_epoch_s"] >= epoch["epoch_start_s"]


def test_pf_executor_verifies_unrestricted_epoch_via_unlimited_readback(config):
    confirmation = shaping.ShapingConfirmation("en0", "192.168.2.20")
    runner, calls = make_fake_pf_runner()
    manifest = run_profile(get_profile(config, "strong_500kbps"), PfDummynetExecutor(confirmation, config["e3"], runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert [e["cap_confirmed"] for e in manifest["epochs"]] == [True, True, True]
    assert [argv[-1] for argv, _ in calls if "config" in argv] == ["0", "500Kbit/s", "0"]
    assert manifest["bandwidth_cap_confirmed"] is True


def test_cli_run_e3_dry_run_defaults_to_moving_video_and_adb_commands(config, tmp_path, no_side_effects):
    from src.cli import main
    from src.common.fsutil import read_json

    code = main(["run-e3", "--profile", "strong_500kbps", "--label", "strong_500kbps_r1", "--results-dir", str(tmp_path)])
    assert code == 0
    files = list((tmp_path / "runs").glob("*.json"))
    assert len(files) == 1 and files[0].name.startswith("strong_500kbps_r1_")
    manifest = read_json(files[0])
    assert manifest["content_category"] == "moving_video"
    assert manifest["session_label"] == "strong_500kbps_r1"
    assert manifest["epochs"][1]["commands"] == ["adb shell settings put global ingress_rate_limit_bytes_per_second 62500"]


def test_cli_run_e3_adb_mode_runs_verified_schedule(config, tmp_path, monkeypatch, capsys):
    import time

    from src.cli import main
    from src.common.fsutil import read_json

    runner, calls, state = make_fake_adb_runner()
    monkeypatch.setattr(shaping, "default_runner", runner)
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    code = main(["run-e3", "--profile", "repeated_500kbps", "--mode", "adb", "--label", "repeated_500kbps_r2", "--results-dir", str(tmp_path)])
    assert code == 0
    manifest = read_json(next((tmp_path / "runs").glob("repeated_500kbps_r2_*.json")))
    assert manifest["mode"] == "android_ingress_rate_limit"
    assert manifest["bandwidth_cap_confirmed"] is True
    assert put_values(calls) == ["-1", "-1", "62500", "-1", "62500", "-1", "-1"]
    assert sum(slept) == pytest.approx(300)
    assert "Pixel 8a" in capsys.readouterr().out


def test_cli_rejects_unknown_content(config, capsys):
    from src.cli import main

    assert main(["run-e3", "--profile", "baseline", "--content", "cartoon"]) == 2
    assert "moving_video" in capsys.readouterr().err


def test_plan_sessions_has_fourteen_sessions_two_per_profile(config, tmp_path):
    from src.cli import main
    from src.common.fsutil import read_json

    out = tmp_path / "order.json"
    assert main(["plan-sessions", "--seed", "7", "--out", str(out)]) == 0
    plan = read_json(out)
    sessions = plan["sessions"]
    assert len(sessions) == 14
    assert plan["seed"] == 7
    for profile_id in config["e3"]["session_batch"]["profile_ids"]:
        labels = [s["label"] for s in sessions if s["profile_id"] == profile_id]
        assert labels == [profile_id + "_r1", profile_id + "_r2"]
    for block in (1, 2):
        assert sorted(s["profile_id"] for s in sessions if s["block"] == block) == sorted(config["e3"]["session_batch"]["profile_ids"])
    assert [s["order"] for s in sessions] == list(range(1, 15))
    again = tmp_path / "again.json"
    main(["plan-sessions", "--seed", "7", "--out", str(again)])
    assert read_json(again)["sessions"] == sessions


def fake_result(profile_id, real):
    return {"manifest": {"profile_id": profile_id, "run_id": profile_id + ("_real" if real else "_dry")}, "counts_as_real_experiment": real}


def test_batch_completion_counts_two_per_profile(config):
    from src.analysis.e3_analysis import batch_completion_assessment
    from src.common.config import get_batch

    batch = get_batch(config)
    results = [fake_result("baseline_4min", True), fake_result("baseline_4min", True), fake_result("loss_3pct", True), fake_result("loss_3pct", False)]
    complete, findings, coverage = batch_completion_assessment(results, batch)
    assert complete is False
    assert coverage == {"baseline_4min": 2, "loss_1pct": 0, "loss_3pct": 1, "loss_5pct": 0, "loss_7pct": 0, "loss_10pct": 0, "loss_20pct": 0}
    assert any("loss_3pct" in f and "1 of 2" in f for f in findings)
    full = [fake_result(p, True) for p in batch["profile_ids"] for _ in range(2)]
    complete, findings, coverage = batch_completion_assessment(full, batch)
    assert complete is True
    assert all(v == 2 for v in coverage.values())


def test_plot_stem_uses_label_then_run_id():
    from src.reporting.e3_report import plot_stem

    assert plot_stem({"session_label": "strong_500kbps_r2", "run_id": "e3-x", "profile_id": "strong_500kbps", "content_category": "moving_video"}) == "strong_500kbps_r2"
    assert plot_stem({"session_label": None, "run_id": "e3-20261106T100000Z-abcd1234", "profile_id": "strong_500kbps", "content_category": "moving_video"}) == "strong_500kbps_e3-20261106T100000Z-abcd1234"
    assert plot_stem({"session_label": "a/b c", "run_id": "e3-x", "profile_id": "p", "content_category": "c"}) == "a_b_c"


def inline_result(label, profile_id, real=True, recovery=None, phone=None):
    manifest = {
        "run_id": "e3-" + label,
        "session_label": label,
        "profile_id": profile_id,
        "profile_kind": "dip_restriction" if profile_id != "baseline" else "baseline",
        "content_category": "moving_video",
        "mode": "android_ingress_rate_limit" if real else "dry_run",
        "evidence_class": "tool_verified_android_ingress_rate_limit" if real else "not_evidence_dry_run",
        "bandwidth_cap_confirmed": real and profile_id != "baseline",
        "status": "completed" if real else "dry_run_completed_nothing_applied",
        "phone": phone,
    }
    return {
        "manifest": manifest,
        "capture_path": "data/captures/sessions/{}/{}.pcap".format(label, label),
        "analysis": {"synthetic": None, "windows": [], "capture": {"start_epoch_s": 0.0}},
        "epochs": [{"index": 0, "start_s": 0.0, "end_s": 60.0, "target_bandwidth_mbps": None}],
        "alignment": "wall_clock_from_manifest",
        "epoch_summaries": [{"index": 0, "target_bandwidth_mbps": None, "duration_s": 60.0, "packets": 10, "bytes": 1000, "mean_bits_per_second": 133.3, "median_window_bits_per_second": 100.0, "max_window_bits_per_second": 200.0, "capture_covers_epoch": True}],
        "recovery": recovery or [],
        "warnings": [],
        "counts_as_real_experiment": real,
    }


def test_e3_report_renders_batch_coverage_and_recovery(config):
    from src.analysis.e3_analysis import batch_completion_assessment
    from src.common.config import get_batch
    from src.reporting.e3_report import render_e3_markdown

    reached = {"restricted_epoch_index": 1, "restricted_cap_mbps": 0.5, "restriction_end_s": 120.0, "reference_epoch_index": 0, "reference_window_s": 30.0, "reference_bits_per_second": 800000.0, "restricted_window_s": 30.0, "restricted_bits_per_second": 160000.0, "threshold_bits_per_second": 640000.0, "observation_window_s": 180.0, "capture_end_offset_s": 181.0, "time_to_first_window_s": 6.0, "time_to_sustained_s": 6.0, "recovery_reached": True, "note": None}
    missed = dict(reached, time_to_first_window_s=None, time_to_sustained_s=None, recovery_reached=False, note="Sustained recovery to 80% of the reference was not observed within 180 s after the restriction ended.")
    results = [
        inline_result("loss_5pct_r1", "loss_5pct", recovery=[reached], phone={"serial": "1A2B3C", "model": "Pixel 8a", "android_release": "16", "clock_offset_s": 0.25, "warning": None}),
        inline_result("loss_5pct_r2", "loss_5pct", recovery=[missed]),
        inline_result("loss_3pct_r1", "loss_3pct", real=False, recovery=[dict(reached, restricted_cap_mbps=None, restricted_loss_percent=3)]),
    ]
    batch = get_batch(config)
    complete, findings, coverage = batch_completion_assessment(results, batch)
    text = render_e3_markdown(results, complete, findings, ["strong_500kbps_r1_rates.png"], batch=batch, coverage=coverage)
    assert "NOT COMPLETE" in text
    assert "## Session batch coverage" in text
    assert "| loss_5pct | 2 | 2 |" in text
    assert "| loss_3pct | 0 | 2 |" in text
    assert "| 1 | loss 3% | 0.800 |" in text
    assert "## Recovery after restriction" in text or "Recovery after restriction" in text
    assert "| 1 | 0.5 | 0.800 | 0.160 | 0.640 | 6.0 | 6.0 | yes |" in text
    assert "not reached" in text
    assert "+0.250 s" in text
    assert "strong_500kbps_r1_rates.png" in text


def test_plan_sessions_refuses_to_overwrite_without_force(tmp_path, capsys):
    from src.cli import main
    from src.common.fsutil import read_json

    out = tmp_path / "order.json"
    assert main(["plan-sessions", "--seed", "3", "--out", str(out)]) == 0
    first = read_json(out)
    assert main(["plan-sessions", "--seed", "4", "--out", str(out)]) == 2
    assert "exists" in capsys.readouterr().err
    assert read_json(out) == first
    assert main(["plan-sessions", "--seed", "4", "--out", str(out), "--force"]) == 0
    assert read_json(out)["seed"] == 4


from src.network.scheduler import AdbIngressRateLimitExecutor  # noqa: E402

def make_fake_gateway_runner(readback_loss=None, pings=None):
    adb_runner, adb_calls, adb_state = make_fake_adb_runner()
    calls = []
    state = {"kbit": 0, "plr": 0.0}
    pings = list(pings or [])

    def runner(argv, input_text=None):
        calls.append(argv)
        if argv[0] == "adb" and "ping" in argv or argv[0] == "adb" and "ping6" in argv:
            sent, received = pings.pop(0)
            return 0, "{} packets transmitted, {} received, 0% packet loss, time 2ms\n".format(sent, received), ""
        if argv[0] == "adb":
            return adb_runner(argv, input_text)
        if argv[0] == "ping":
            sent, received = pings.pop(0)
            return (0 if received else 2), "{} packets transmitted, {} packets received, 0.0% packet loss\n".format(sent, received), ""
        joined = " ".join(argv)
        if "pfctl -E" in joined:
            return 0, "", "Token : 4242\n"
        if "dnctl pipe" in joined and " config " in joined:
            bw = argv[argv.index("bw") + 1]
            state["kbit"] = 0 if bw == "0" else int(bw.replace("Kbit/s", ""))
            state["plr"] = float(argv[argv.index("plr") + 1]) if "plr" in argv else 0.0
            return 0, "", ""
        if "dnctl pipe" in joined and joined.endswith("show"):
            plr = state["plr"] if readback_loss is None else readback_loss
            rate = "unlimited" if state["kbit"] == 0 else "{:.3f} Kbit/s".format(state["kbit"])
            return 0, "04721: {}    0 ms   50 sl.{}0 queues (1 buckets) droptail\n".format(rate, "plr {:.6f} ".format(plr) if plr else ""), ""
        return 0, "", ""

    return runner, calls, adb_state


def gateway_executor(config, runner):
    from src.network.scheduler import AdbCapPfLossExecutor

    confirmation = shaping.ShapingConfirmation("bridge100", "192.168.2.5")
    return AdbCapPfLossExecutor(AdbIngressRateLimitExecutor(runner=runner), PfDummynetExecutor(confirmation, config["e3"], runner))


def test_cap_loss_profiles_match_the_request(config):
    def timeline(profile_id):
        return [(e["target_bandwidth_mbps"], e["target_loss_percent"], e["duration_seconds"]) for e in build_epoch_plan(get_profile(config, profile_id))]

    assert timeline("c1_cap_250kbps") == [(None, None, 60), (0.25, None, 60), (None, None, 120)]
    assert timeline("c2_cap_100kbps") == [(None, None, 60), (0.1, None, 60), (None, None, 120)]
    assert timeline("c3_loss_1pct") == [(None, None, 60), (None, 1, 60), (None, None, 120)]
    assert timeline("c4_loss_3pct") == [(None, None, 60), (None, 3, 60), (None, None, 120)]
    assert timeline("c5_loss_5pct") == [(None, None, 60), (None, 5, 60), (None, None, 120)]
    for profile_id in ("c1_cap_250kbps", "c2_cap_100kbps", "c3_loss_1pct", "c4_loss_3pct", "c5_loss_5pct"):
        assert build_epoch_plan(get_profile(config, profile_id))[-1]["planned_end_offset_s"] == 240
    assert shaping.ingress_bytes_per_second(0.1) == 12500


def test_loss_batch_profiles_match_the_request(config):
    def timeline(profile_id):
        return [(e["target_bandwidth_mbps"], e["target_loss_percent"], e["duration_seconds"]) for e in build_epoch_plan(get_profile(config, profile_id))]

    for percent in (1, 3, 5, 7, 10, 20):
        assert timeline("loss_{}pct".format(percent)) == [(None, None, 60), (None, percent, 60), (None, None, 120)]
    assert timeline("baseline_4min") == [(None, None, 240)]
    assert get_profile(config, "baseline_4min")["kind"] == "baseline"
    batch = config["e3"]["session_batch"]
    assert len(batch["profile_ids"]) * batch["sessions_per_profile"] == 14
    for profile_id in batch["profile_ids"]:
        assert build_epoch_plan(get_profile(config, profile_id))[-1]["planned_end_offset_s"] == 240
    assert shaping.pipe_config_command(4721, None, 20) == ["dnctl", "pipe", "4721", "config", "bw", "0", "plr", "0.2000"]
    assert shaping.pipe_config_command(4721, None, 7) == ["dnctl", "pipe", "4721", "config", "bw", "0", "plr", "0.0700"]


def test_gateway_executor_runs_the_baseline_through_the_same_path_without_loss(config):
    runner, calls, state = make_fake_gateway_runner()
    manifest = run_profile(get_profile(config, "baseline_4min"), gateway_executor(config, runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert manifest["evidence_class"] == "tool_verified_android_ingress_rate_limit_and_pf_dummynet_loss"
    assert manifest["bandwidth_cap_confirmed"] is False
    assert [(e["target_bandwidth_mbps"], e["target_loss_percent"]) for e in manifest["epochs"]] == [(None, None)]
    assert not any("plr" in argv for argv in calls)
    assert set(put_values([c for c in calls if c[0] == "adb"])) == {"-1"}
    assert state["value"] == "-1"
    assert manifest["cleanup"]["status"] == "cleaned_up"


def test_pf_rule_only_matches_traffic_entering_the_phone():
    rules = shaping.pf_rules_text("bridge100", "192.168.2.5", 4721)
    assert rules == (
        "dummynet out quick on bridge100 from any to 192.168.2.5 pipe 4721\n"
        "dummynet out quick on bridge100 inet6 from any to any pipe 4721\n"
    )
    assert shaping.pf_rules_text("en0", "192.168.2.5", 4721) == "dummynet out quick on en0 from any to 192.168.2.5 pipe 4721\n"


def test_pipe_loss_command_and_readback():
    assert shaping.pipe_config_command(4721, None, 3) == ["dnctl", "pipe", "4721", "config", "bw", "0", "plr", "0.0300"]
    assert shaping.pipe_config_command(4721, None) == ["dnctl", "pipe", "4721", "config", "bw", "0"]
    assert shaping.parse_pipe_loss_fraction("04721: unlimited    0 ms   50 sl.plr 0.030000 0 queues (1 buckets) droptail\n", 4721) == pytest.approx(0.03)
    assert shaping.parse_pipe_loss_fraction("04721: unlimited    0 ms   50 sl.0 queues (1 buckets) droptail\n", 4721) == 0.0
    assert shaping.parse_pipe_loss_fraction("", 4721) is None


def test_adb_only_mode_refuses_a_loss_profile(config):
    runner, calls, state = make_fake_adb_runner()
    manifest = run_profile(get_profile(config, "c4_loss_3pct"), AdbIngressRateLimitExecutor(runner=runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "aborted_epoch_not_confirmed"
    assert manifest["evidence_class"] == "none_run_did_not_complete"
    assert "adb-pf" in manifest["epochs"][1]["detail"]
    assert state["value"] == "-1"


def test_gateway_executor_applies_loss_on_the_mac_and_keeps_phone_unlimited(config):
    runner, calls, state = make_fake_gateway_runner()
    manifest = run_profile(get_profile(config, "c4_loss_3pct"), gateway_executor(config, runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert manifest["evidence_class"] == "tool_verified_android_ingress_rate_limit_and_pf_dummynet_loss"
    assert manifest["bandwidth_cap_confirmed"] is True
    assert [e["target_loss_percent"] for e in manifest["epochs"]] == [None, 3, None]
    configs = [argv[argv.index("config"):] for argv in calls if "config" in argv]
    assert configs == [["config", "bw", "0"], ["config", "bw", "0"], ["config", "bw", "0", "plr", "0.0300"], ["config", "bw", "0"]]
    assert set(put_values([c for c in calls if c[0] == "adb"])) == {"-1"}
    assert manifest["cleanup"]["status"] == "cleaned_up"
    assert manifest["phone"]["model"] == "Pixel 8a"
    assert any("-X" in argv and "4242" in argv for argv in calls)


def test_gateway_executor_applies_cap_on_the_phone_without_loss(config):
    runner, calls, state = make_fake_gateway_runner()
    manifest = run_profile(get_profile(config, "c2_cap_100kbps"), gateway_executor(config, runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "completed"
    assert put_values([c for c in calls if c[0] == "adb"]) == ["-1", "-1", "12500", "-1", "-1"]
    assert not any("plr" in argv for argv in calls)
    assert state["value"] == "-1"


def test_gateway_executor_aborts_when_loss_readback_disagrees(config):
    runner, calls, state = make_fake_gateway_runner(readback_loss=0.01)
    manifest = run_profile(get_profile(config, "c4_loss_3pct"), gateway_executor(config, runner), "moving_video", sleeper=lambda s: None, log=lambda m: None)
    assert manifest["status"] == "setup_failed"
    assert manifest["evidence_class"] == "none_run_did_not_complete"
    assert manifest["bandwidth_cap_confirmed"] is False
    assert state["value"] == "-1"


def test_check_loss_path_passes_only_when_full_loss_blocks_ping(config):
    from src.network.scheduler import check_loss_path

    confirmation = shaping.ShapingConfirmation("bridge100", "192.168.2.5")
    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (5, 0), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None)
    assert ok is True
    assert ["config", "bw", "0", "plr", "1.0000"] in [argv[argv.index("config"):] for argv in calls if "config" in argv]
    assert any("-X" in argv for argv in calls)

    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (5, 5), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None)
    assert ok is False and "NOT reach the call" in detail
    assert any("-X" in argv for argv in calls)

    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 0)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None)
    assert ok is False and "does not answer ping" in detail
    assert not any(argv[0] == "sudo" for argv in calls)


def test_dry_run_of_a_loss_profile_shows_the_gateway_command(config, no_side_effects):
    manifest = run_profile(get_profile(config, "c5_loss_5pct"), DryRunExecutor(config["e3"]), "moving_video", log=lambda m: None)
    assert manifest["epochs"][1]["commands"] == [
        "adb shell settings put global ingress_rate_limit_bytes_per_second -1",
        "sudo dnctl pipe 4721 config bw 0 plr 0.0500",
    ]
    assert manifest["evidence_class"] == "not_evidence_dry_run"


def test_cli_adb_pf_mode_requires_interface_and_target(capsys):
    from src.cli import main

    assert main(["run-e3", "--profile", "c4_loss_3pct", "--mode", "adb-pf"]) == 2
    assert "--interface" in capsys.readouterr().err


def test_recovery_summary_treats_a_loss_epoch_as_restricted():
    from src.network.metrics import recovery_summary

    times = [t / 10.0 for t in range(0, 2400)]
    lengths = [1000] * len(times)
    epochs = [
        {"index": 0, "start_s": 0.0, "end_s": 60.0, "target_bandwidth_mbps": None, "target_loss_percent": None},
        {"index": 1, "start_s": 60.0, "end_s": 120.0, "target_bandwidth_mbps": None, "target_loss_percent": 3},
        {"index": 2, "start_s": 120.0, "end_s": 240.0, "target_bandwidth_mbps": None, "target_loss_percent": None},
    ]
    entries = recovery_summary(times, lengths, epochs, 1.0, {"stable_window_seconds": 30, "recovery_fraction": 0.8, "sustain_windows": 5})
    assert len(entries) == 1
    assert entries[0]["restricted_epoch_index"] == 1 and entries[0]["restricted_loss_percent"] == 3
    assert entries[0]["recovery_reached"] is True


def test_check_loss_path_with_phone_pings_requires_internet_replies_to_be_blocked(config):
    from src.network.scheduler import check_loss_path

    confirmation = shaping.ShapingConfirmation("bridge100", "192.168.2.5")
    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (3, 3), (3, 3), (5, 0), (3, 0), (3, 0), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None, use_phone=True)
    assert ok is True and "IPv4, IPv6" in detail

    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (3, 3), (3, 3), (5, 0), (3, 0), (3, 3), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None, use_phone=True)
    assert ok is False and "IPv6" in detail

    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (3, 3), (3, 0), (5, 0), (3, 0), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None, use_phone=True)
    assert ok is True and "IPv4" in detail and "IPv6" not in detail

    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (3, 0), (3, 0)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None, use_phone=True)
    assert ok is False and "cannot ping the Internet" in detail
    assert not any(argv[0] == "sudo" for argv in calls)


def test_check_loss_path_ipv4_only_skips_the_ipv6_phone_ping(config):
    from src.network.scheduler import check_loss_path

    confirmation = shaping.ShapingConfirmation("en0", "192.168.1.203")
    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (3, 3), (5, 0), (3, 0), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None, phone_serial="X", use_phone=True, phone_ipv4_only=True)
    assert ok is True and "IPv4" in detail and "IPv6" not in detail
    assert not any("ping6" in argv for argv in calls)
    runner, calls, _ = make_fake_gateway_runner(pings=[(5, 5), (3, 3), (5, 0), (3, 3), (5, 5)])
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"], runner), runner=runner, log=lambda m: None, phone_serial="X", use_phone=True, phone_ipv4_only=True)
    assert ok is False and "IPv4" in detail
