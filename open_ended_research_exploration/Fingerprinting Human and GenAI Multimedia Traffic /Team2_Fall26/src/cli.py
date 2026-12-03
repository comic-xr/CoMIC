import argparse
import sys
from pathlib import Path

from src.common.config import get_profile, load_config, resolve_path
from src.common.errors import ProjectError, SafetyError
from src.common.fsutil import project_root, read_json, relative_to_root, utc_iso, write_json, write_text


def parse_resolution(text):
    try:
        width, height = text.lower().split("x")
        return [int(width), int(height)]
    except ValueError:
        raise ProjectError("Resolution must look like 1280x720, got '{}'".format(text))


def parse_labelled_paths(items):
    entries = []
    for item in items:
        if "=" not in item:
            raise ProjectError("Captures must be given as label=path, got '{}'".format(item))
        label, path = item.split("=", 1)
        entries.append((label, path))
    return entries


def command_check_env(args, config):
    from src.common.environment import format_environment_report, required_failures, run_environment_check

    results = run_environment_check()
    print(format_environment_report(results))
    failures = required_failures(results)
    if failures:
        print("\nProblems: {}. Run: pip install -r requirements.txt".format(", ".join(failures)))
        return 1
    print("\nAll required checks passed.")
    return 0


def command_validate_config(args, config):
    print("Configuration is valid: {}".format(args.config or "config/experiments.json"))
    return 0


def command_e1_generate(args, config):
    from src.calibration.generator import generate_all_calibration_clips

    results = generate_all_calibration_clips(config, args.out_dir, args.fps, args.duration)
    for manifest_path, manifest in results:
        print("Generated {} FPS clip: {} frames, manifest {}".format(manifest["nominal_fps"], manifest["expected_frame_count"], relative_to_root(manifest_path)))
    print("Generated source timing only; run e1-validate next.")
    return 0


def command_e1_validate(args, config):
    from src.calibration.validator import validate_calibration
    from src.reporting.e1_report import write_e1_report

    source_dir = Path(args.dir) if args.dir else resolve_path(config, "generated") / "e1"
    manifests = [Path(m) for m in args.manifest] if args.manifest else sorted(source_dir.glob("calibration_*_manifest.json"))
    if not manifests:
        raise ProjectError("No calibration manifests found in {}. Run e1-generate first.".format(source_dir))
    report_dir = Path(args.report_dir) if args.report_dir else resolve_path(config, "reports") / "e1"
    overall = 0
    for manifest in manifests:
        report = validate_calibration(manifest, decode_video=not args.skip_video, check_audio_markers=not args.skip_audio)
        json_path, markdown_path = write_e1_report(report, report_dir)
        print("{} FPS: {} (report {})".format(report["nominal_fps"], report["status"].upper(), relative_to_root(markdown_path)))
        for warning in report["warnings"]:
            print("  warning: {}".format(warning))
        for check in report["checks"]:
            if check["status"] == "fail":
                print("  FAIL {}: expected {}, measured {}".format(check["name"], check["expected"], check["measured"]))
        if report["status"] == "fail":
            overall = 1
    return overall


def command_e2_generate(args, config):
    from src.content.generator import generate_content_set

    resolution = parse_resolution(args.resolution) if args.resolution else None
    results, index_path = generate_content_set(config, args.categories, args.out_dir, resolution, args.fps, args.duration, args.seed)
    for manifest_path, manifest in results:
        print("{}: {}x{} {} FPS {}s run {} -> {}".format(manifest["content_category"], manifest["resolution"][0], manifest["resolution"][1], manifest["fps"], manifest["duration_seconds"], manifest["run_id"], manifest["video_file"]))
    print("Index: {}".format(relative_to_root(index_path)))
    return 0


def output_dirs(config, args, name):
    results_dir = Path(args.results_dir) if getattr(args, "results_dir", None) else resolve_path(config, "results") / name
    report_dir = Path(args.report_dir) if getattr(args, "report_dir", None) else resolve_path(config, "reports") / name
    return results_dir, report_dir


def command_analyze_pcap(args, config):
    from src.network.analyzer import analyze_capture, strip_private
    from src.reporting.network_report import render_capture_markdown
    from src.reporting.plots import plot_rate_timeline
    import csv

    window = args.window or config["e3"]["window_seconds"]
    analysis = analyze_capture(args.pcap, window, args.ip, args.udp_only, args.rtp_clock_hz)
    results_dir, report_dir = output_dirs(config, args, "analysis")
    stem = Path(args.pcap).name.replace(".", "_")
    write_json(results_dir / (stem + "_analysis.json"), strip_private(analysis))
    with open(results_dir / (stem + "_windows.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(analysis["windows"][0].keys()))
        writer.writeheader()
        writer.writerows(analysis["windows"])
    title = "Captured traffic: {}".format(Path(args.pcap).name)
    banner = "SYNTHETIC" if analysis["synthetic"] else None
    plot = plot_rate_timeline(analysis, report_dir / (stem + "_rates.png"), title, banner=banner)
    markdown = render_capture_markdown(analysis, title) + "\n![rates]({})\n".format(plot.name)
    report_path = write_text(report_dir / (stem + "_report.md"), markdown)
    capture = analysis["capture"]
    print("{} packets, {:.3f} s, {} bytes".format(capture["packets"], capture["duration_s"], capture["bytes"]))
    print("RTP: {}".format(analysis["rtp"]["status"]))
    if analysis["synthetic"]:
        print("NOTE: input is labelled SYNTHETIC test data.")
    print("Report: {}".format(relative_to_root(report_path)))
    return 0


def command_compare_e2(args, config):
    from src.analysis.e2_compare import compare_captures
    from src.reporting.network_report import render_e2_comparison_markdown
    from src.reporting.plots import plot_comparison_bars

    entries = parse_labelled_paths(args.capture)
    window = args.window or config["e3"]["window_seconds"]
    comparison = compare_captures(entries, window, args.ip, args.udp_only, args.rtp_clock_hz, resolve_path(config, "generated") / "e2")
    results_dir, report_dir = output_dirs(config, args, "e2")
    synthetic = any(r["synthetic"] for r in comparison["rows"])
    plot = plot_comparison_bars(comparison["rows"], report_dir / "e2_comparison.png", "E2 network measurements by content category", "SYNTHETIC" if synthetic else None)
    write_json(results_dir / "e2_comparison.json", {"rows": comparison["rows"], "source_info": comparison["source_info"]})
    report_path = write_text(report_dir / "e2_comparison.md", render_e2_comparison_markdown(comparison, plot.name))
    print("Report: {}".format(relative_to_root(report_path)))
    return 0


def confirmation_input(args):
    if getattr(args, "confirm", None):
        return lambda prompt: args.confirm
    return input


def command_check_gateway(args, config):
    from src.network import shaping
    from src.network.scheduler import PfDummynetExecutor, check_loss_path

    confirmation = shaping.confirm_shaping_target(args.interface, args.target, confirmation_input(args))
    print("Checking that this Mac can drop packets on their way to {} via {} (uses sudo; about 10 s)...".format(args.target, args.interface))
    ok, detail = check_loss_path(PfDummynetExecutor(confirmation, config["e3"]), phone_serial=args.serial, use_phone=not args.no_phone_ping, phone_ipv4_only=args.ipv4_only)
    print(("OK: " if ok else "FAILED: ") + detail)
    return 0 if ok else 1


def command_run_e3(args, config):
    import time

    from src.network import shaping
    from src.network.scheduler import (
        AdbCapPfLossExecutor,
        AdbIngressRateLimitExecutor,
        BaselineExecutor,
        DryRunExecutor,
        ExternalOperatorExecutor,
        PfDummynetExecutor,
        run_profile,
    )

    profile = get_profile(config, args.profile)
    e3 = config["e3"]
    content = args.content or e3["clip_categories"][0]
    if content not in e3["clip_categories"]:
        raise ProjectError("E3 content must be one of: {}".format(", ".join(e3["clip_categories"])))
    mode = args.mode
    if mode == "dry-run":
        method = "macos-pf" if (args.interface or args.target) else "adb"
        executor = DryRunExecutor(e3, args.interface or "<interface>", args.target or "<target-ip>", method=method, serial=args.serial)
        print("DRY RUN: nothing will be executed and no network or phone setting will change.")
    elif mode == "adb":
        executor = AdbIngressRateLimitExecutor(serial=args.serial, runner=shaping.default_runner)
        print("ADB MODE: the phone's global setting {} will be changed over adb and read back at every step.".format(shaping.INGRESS_SETTING))
    elif mode == "adb-pf":
        if not args.interface or not args.target:
            raise SafetyError("--mode adb-pf requires --interface (this Mac's Internet Sharing interface, usually bridge100) and --target (the phone's Wi-Fi address).")
        confirmation = shaping.confirm_shaping_target(args.interface, args.target, confirmation_input(args))
        executor = AdbCapPfLossExecutor(AdbIngressRateLimitExecutor(serial=args.serial, runner=shaping.default_runner), PfDummynetExecutor(confirmation, e3))
        print("ADB + PF MODE: bandwidth caps are set on the phone ({}); added packet loss is a dummynet pipe on this Mac for packets leaving {} towards {}. Both are read back at every step.".format(shaping.INGRESS_SETTING, args.interface, args.target))
    elif mode == "baseline":
        if profile["kind"] != "baseline":
            raise SafetyError("--mode baseline only runs a baseline profile.")
        executor = BaselineExecutor()
    elif mode == "external":
        executor = ExternalOperatorExecutor(input)
    elif mode == "macos-pf":
        if profile["kind"] == "baseline":
            raise SafetyError("The baseline profile needs no shaping; use --mode baseline.")
        if not args.interface or not args.target:
            raise SafetyError("--mode macos-pf requires both --interface and --target.")
        confirmation = shaping.confirm_shaping_target(args.interface, args.target, confirmation_input(args))
        executor = PfDummynetExecutor(confirmation, e3)
    else:
        raise ProjectError("Unknown mode {}".format(mode))
    manifest = run_profile(profile, executor, content, sleeper=time.sleep, capture_file=args.capture_file, notes=args.notes, session_label=args.label)
    results_dir, _ = output_dirs(config, args, "e3")
    stem = "{}_{}".format(args.label, manifest["run_id"]) if args.label else manifest["run_id"]
    path = write_json(results_dir / "runs" / (stem + ".json"), manifest)
    print("Run manifest: {}".format(relative_to_root(path)))
    print("Status: {}; evidence class: {}; cap confirmed by tool: {}".format(manifest["status"], manifest["evidence_class"], manifest["bandwidth_cap_confirmed"]))
    phone = manifest.get("phone")
    if phone:
        offset = phone.get("clock_offset_s")
        print("Phone: {} {} (Android {}); clock offset phone minus computer: {}".format(phone.get("serial"), phone.get("model"), phone.get("android_release"), "unknown" if offset is None else "{:+.3f} s".format(offset)))
        if phone.get("warning"):
            print("WARNING: {}".format(phone["warning"]))
    if manifest["setup"] and manifest["setup"]["status"] == "setup_failed":
        print("Setup failed: {}".format(manifest["setup"]["detail"]))
    if manifest["mode"] == "dry_run":
        print("Planned commands (NOT executed):")
        for command in manifest["setup"]["commands"]:
            print("  " + command.replace("\n", "\n  "))
        for epoch in manifest["epochs"]:
            for command in epoch["commands"]:
                print("  [epoch {}] {}".format(epoch["index"], command))
        for command in manifest["cleanup"]["commands"]:
            print("  [cleanup] " + command)
        print("This dry run is not evidence of a real network experiment.")
    if manifest["cleanup"] and manifest["cleanup"]["status"] == "cleanup_failed":
        print("WARNING: cleanup failed. Check the shaper state manually: {}".format(manifest["cleanup"]["detail"]))
    return 0 if manifest["status"] in ("completed", "dry_run_completed_nothing_applied") else 1


def command_plan_sessions(args, config):
    import random

    from src.common.config import get_batch

    batch = get_batch(config)
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 1_000_000)
    rng = random.Random(seed)
    sessions = []
    for block in range(1, batch["sessions_per_profile"] + 1):
        order = list(batch["profile_ids"])
        rng.shuffle(order)
        for profile_id in order:
            sessions.append({"order": len(sessions) + 1, "block": block, "profile_id": profile_id, "label": "{}_r{}".format(profile_id, block)})
    plan = {
        "batch": batch["name"],
        "seed": seed,
        "generated_utc": utc_iso(),
        "note": "Run the sessions in this order (each block holds every condition once, shuffled). Keep this file with the data.",
        "sessions": sessions,
    }
    results_dir, _ = output_dirs(config, args, "e3")
    target = Path(args.out) if args.out else results_dir / "session_order_{}.json".format(batch["name"])
    if target.exists() and not args.force:
        raise ProjectError("{} already exists. Keep the saved order, or pass --force to replace it (or --out for another file).".format(relative_to_root(target)))
    path = write_json(target, plan)
    print("Session order (seed {}):".format(seed))
    for session in sessions:
        print("  {:2d}. block {} {:<16} label {}".format(session["order"], session["block"], session["profile_id"], session["label"]))
    print("Saved: {}".format(relative_to_root(path)))
    return 0


def command_report_e3(args, config):
    from src.analysis.e3_analysis import analyze_e3_run, batch_completion_assessment
    from src.common.config import get_batch
    from src.reporting.e3_report import plot_stem, render_e3_markdown, run_title
    from src.reporting.plots import plot_rate_timeline, plot_run_overlay

    pairs = parse_labelled_paths(args.run)
    window = args.window or config["e3"]["window_seconds"]
    recovery_settings = config["e3"]["recovery"]
    results = [analyze_e3_run(manifest, capture, window, args.align_to_capture_start, args.ip, args.udp_only, recovery_settings) for manifest, capture in pairs]
    results_dir, report_dir = output_dirs(config, args, "e3")
    plot_names = []
    for result in results:
        manifest = result["manifest"]
        banner = "DRY RUN / NOT EVIDENCE" if manifest["mode"] == "dry_run" else ("SYNTHETIC" if result["analysis"]["synthetic"] else None)
        name = "{}_rates.png".format(plot_stem(manifest))
        plot_rate_timeline(result["analysis"], report_dir / name, run_title(manifest), result["epochs"], banner, result["epochs"][0]["start_s"])
        plot_names.append(name)
    overlay_banner = "NOT EVIDENCE" if not all(r["counts_as_real_experiment"] for r in results) else None
    plot_run_overlay(results, report_dir / "e3_overlay.png", "Observed rate by run", overlay_banner)
    plot_names.append("e3_overlay.png")
    batch = get_batch(config)
    completion, findings, coverage = batch_completion_assessment(results, batch)
    summary = [
        {
            "run_id": r["manifest"]["run_id"],
            "session_label": r["manifest"].get("session_label"),
            "profile": r["manifest"]["profile_id"],
            "content": r["manifest"]["content_category"],
            "evidence_class": r["manifest"]["evidence_class"],
            "counts_as_real_experiment": r["counts_as_real_experiment"],
            "alignment": r["alignment"],
            "phone": r["manifest"].get("phone"),
            "epoch_summaries": r["epoch_summaries"],
            "recovery": r["recovery"],
            "warnings": r["warnings"],
        }
        for r in results
    ]
    write_json(results_dir / "e3_comparison.json", {"batch": batch["name"], "completion": completion, "coverage": coverage, "findings": findings, "recovery_settings": recovery_settings, "runs": summary})
    report_path = write_text(report_dir / "e3_report.md", render_e3_markdown(results, completion, findings, plot_names, batch=batch, coverage=coverage))
    print("Report: {}".format(relative_to_root(report_path)))
    print("Session batch status: {}".format("COMPLETE" if completion else "NOT COMPLETE"))
    for finding in findings:
        print("  - {}".format(finding))
    for result in results:
        for entry in result["recovery"]:
            label = result["manifest"].get("session_label") or result["manifest"]["run_id"]
            print("  {} epoch {}: recovery {}".format(label, entry["restricted_epoch_index"], "sustained after {:.1f} s".format(entry["time_to_sustained_s"]) if entry["recovery_reached"] else "NOT reached"))
    return 0


def command_demo_synthetic(args, config):
    from src.analysis.e2_compare import compare_captures
    from src.analysis.e3_analysis import analyze_e3_run, e3_completion_assessment
    from src.analysis.synthetic import generate_packets, write_synthetic_pcap, write_synthetic_profile_capture
    from src.common.config import PROFILE_KINDS
    from src.network.scheduler import DryRunExecutor, run_profile
    from src.reporting.e3_report import render_e3_markdown
    from src.reporting.network_report import render_e2_comparison_markdown
    from src.reporting.plots import plot_comparison_bars, plot_rate_timeline, plot_run_overlay

    capture_dir = resolve_path(config, "captures") / "synthetic"
    results_dir = resolve_path(config, "results") / "synthetic"
    report_dir = resolve_path(config, "reports") / "synthetic"
    print("SYNTHETIC DEMO: all inputs below are generated test data, not real captures.")
    entries = []
    for label, mbps, fps in (("low_motion", 0.6, 15), ("high_motion", 2.5, 30), ("screen_content", 1.2, 10)):
        path = write_synthetic_pcap(capture_dir / "synthetic_e2_{}.pcap".format(label), generate_packets(30, mbps, fps=fps, seed=3, drop_every=500))
        entries.append((label, path))
    comparison = compare_captures(entries, 1.0, None, False, 90000, resolve_path(config, "generated") / "e2")
    plot = plot_comparison_bars(comparison["rows"], report_dir / "e2_comparison.png", "SYNTHETIC: E2 comparison demo", "SYNTHETIC")
    write_text(report_dir / "e2_comparison.md", render_e2_comparison_markdown(comparison, plot.name))
    print("Synthetic E2 report: {}".format(relative_to_root(report_dir / "e2_comparison.md")))

    results = []
    for profile in config["e3"]["profiles"]:
        manifest = run_profile(profile, DryRunExecutor(config["e3"]), "low_motion", log=lambda message: None)
        manifest_path = write_json(results_dir / "runs" / (manifest["run_id"] + ".json"), manifest)
        capture_path = write_synthetic_profile_capture(capture_dir / "synthetic_e3_{}.pcap".format(profile["id"]), profile, 2.0, seed=5)
        results.append(analyze_e3_run(manifest_path, capture_path, 1.0, align_to_capture_start=True))
    names = []
    for result in results:
        name = "{}_rates.png".format(result["manifest"]["profile_id"])
        plot_rate_timeline(result["analysis"], report_dir / name, "SYNTHETIC: {}".format(result["manifest"]["profile_id"]), result["epochs"], "SYNTHETIC", result["epochs"][0]["start_s"])
        names.append(name)
    plot_run_overlay(results, report_dir / "e3_overlay.png", "SYNTHETIC: observed rate by run", "SYNTHETIC")
    names.append("e3_overlay.png")
    completion, findings = e3_completion_assessment(results, PROFILE_KINDS)
    write_text(report_dir / "e3_report.md", render_e3_markdown(results, completion, findings, names))
    print("Synthetic E3 report: {}".format(relative_to_root(report_dir / "e3_report.md")))
    print("E3 completion assessment on synthetic data (must be NOT COMPLETE): {}".format("evidence present" if completion else "NOT COMPLETE"))
    return 0 if not completion else 1


def build_parser():
    parser = argparse.ArgumentParser(prog="python -m src.cli", description="Smart glasses video conferencing research tools (E1, E2, E3 only).")
    parser.add_argument("--config", help="Path to an experiments.json file (default: config/experiments.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check-env", help="Check Python, packages and tools")
    sub.add_parser("validate-config", help="Validate the configuration file")

    p = sub.add_parser("e1-generate", help="Generate E1 calibration clips")
    p.add_argument("--fps", nargs="+", type=float, help="Override FPS values, e.g. --fps 10 15 30")
    p.add_argument("--duration", type=float, help="Override clip duration in seconds")
    p.add_argument("--out-dir")
    p.set_defaults(func=command_e1_generate)

    p = sub.add_parser("e1-validate", help="Validate E1 calibration outputs")
    p.add_argument("--manifest", nargs="+")
    p.add_argument("--dir")
    p.add_argument("--report-dir")
    p.add_argument("--skip-video", action="store_true")
    p.add_argument("--skip-audio", action="store_true")
    p.set_defaults(func=command_e1_validate)

    p = sub.add_parser("e2-generate", help="Generate E2 content clips")
    p.add_argument("--categories", nargs="+")
    p.add_argument("--resolution", help="WIDTHxHEIGHT, e.g. 1280x720")
    p.add_argument("--fps", type=float)
    p.add_argument("--duration", type=float)
    p.add_argument("--seed", type=int)
    p.add_argument("--out-dir")
    p.set_defaults(func=command_e2_generate)

    p = sub.add_parser("analyze-pcap", help="Analyze a PCAP/PCAPNG file")
    p.add_argument("pcap")
    p.add_argument("--window", type=float)
    p.add_argument("--ip")
    p.add_argument("--udp-only", action="store_true")
    p.add_argument("--rtp-clock-hz", type=int)
    p.add_argument("--results-dir")
    p.add_argument("--report-dir")
    p.set_defaults(func=command_analyze_pcap)

    p = sub.add_parser("compare-e2", help="Compare captures across E2 content categories")
    p.add_argument("--capture", nargs="+", required=True, help="label=path entries")
    p.add_argument("--window", type=float)
    p.add_argument("--ip")
    p.add_argument("--udp-only", action="store_true")
    p.add_argument("--rtp-clock-hz", type=int)
    p.add_argument("--results-dir")
    p.add_argument("--report-dir")
    p.set_defaults(func=command_compare_e2)

    p = sub.add_parser("run-e3", help="Run an E3 bandwidth profile (dry-run by default)")
    p.add_argument("--profile", required=True)
    p.add_argument("--content", help="Content label for the manifest (default: first of e3.clip_categories, moving_video)")
    p.add_argument("--mode", default="dry-run", choices=["dry-run", "adb", "adb-pf", "baseline", "external", "macos-pf"])
    p.add_argument("--confirm", help='The confirmation phrase "APPLY <interface> <target>" for --mode adb-pf / macos-pf, instead of typing it')
    p.add_argument("--serial", help="adb serial of the receiving companion phone (only needed with several devices attached)")
    p.add_argument("--label", help="Session label, e.g. strong_500kbps_r1; prefixes the manifest file name")
    p.add_argument("--interface")
    p.add_argument("--target")
    p.add_argument("--capture-file")
    p.add_argument("--notes")
    p.add_argument("--results-dir")
    p.set_defaults(func=command_run_e3)

    p = sub.add_parser("check-gateway", help="Verify with ping that this Mac can drop packets on their way to the phone (needed for added packet loss)")
    p.add_argument("--interface", required=True, help="This Mac's Internet Sharing interface, usually bridge100")
    p.add_argument("--target", required=True, help="The phone's Wi-Fi address on the Mac's shared network")
    p.add_argument("--confirm", help='The confirmation phrase "APPLY <interface> <target>" instead of typing it')
    p.add_argument("--serial", help="adb serial of the companion phone (only needed with several devices attached)")
    p.add_argument("--no-phone-ping", action="store_true", help="Skip the pings sent by the phone over adb (only ping the phone from this Mac)")
    p.add_argument("--ipv4-only", action="store_true", help="Only test the phone's IPv4 path. For the same-Wi-Fi gateway, where IPv6 comes straight from the router; run_session.sh then verifies that IPv6 is blocked on the phone while the capture runs")
    p.set_defaults(func=command_check_gateway)

    p = sub.add_parser("plan-sessions", help="Write a randomized order for the current session batch (e3.session_batch)")
    p.add_argument("--seed", type=int, help="Random seed so the order can be reproduced (default: random, recorded in the file)")
    p.add_argument("--out", help="Output file (default: data/results/e3/session_order_<batch name>.json)")
    p.add_argument("--force", action="store_true", help="Replace an existing order file")
    p.add_argument("--results-dir")
    p.set_defaults(func=command_plan_sessions)

    p = sub.add_parser("report-e3", help="Graphs and report from E3 run manifests and captures")
    p.add_argument("--run", nargs="+", required=True, help="manifest.json=capture.pcap entries")
    p.add_argument("--window", type=float)
    p.add_argument("--ip")
    p.add_argument("--udp-only", action="store_true")
    p.add_argument("--align-to-capture-start", action="store_true")
    p.add_argument("--results-dir")
    p.add_argument("--report-dir")
    p.set_defaults(func=command_report_e3)

    p = sub.add_parser("demo-synthetic", help="Offline demo on explicitly SYNTHETIC test data")
    p.set_defaults(func=command_demo_synthetic)
    return parser


COMMANDS_WITHOUT_CONFIG = {"check-env"}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "check-env":
            return command_check_env(args, None)
        config = load_config(args.config)
        if args.command == "validate-config":
            return command_validate_config(args, config)
        return args.func(args, config)
    except ProjectError as error:
        print("Error: {}".format(error), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
