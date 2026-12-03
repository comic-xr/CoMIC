from pathlib import Path

from src.common.caveats import DRY_RUN_CAVEAT
from src.common.errors import ProjectError
from src.common.fsutil import read_json
from src.network.analyzer import analyze_capture
from src.network.metrics import epoch_rate_summary, recovery_summary
from src.network.scheduler import REAL_EVIDENCE, TOOL_VERIFIED_EVIDENCE


def epochs_with_absolute_times(manifest, capture_start, align_to_capture_start):
    epochs = []
    use_clock = manifest["mode"] != "dry_run" and not align_to_capture_start
    for record in manifest["epochs"]:
        if use_clock:
            if "epoch_start_s" not in record or "epoch_end_s" not in record:
                continue
            start = record["epoch_start_s"]
            end = record["epoch_end_s"]
        else:
            start = capture_start + record["planned_offset_s"]
            end = capture_start + record["planned_end_offset_s"]
        epochs.append(
            {
                "index": record["index"],
                "target_bandwidth_mbps": record["target_bandwidth_mbps"],
                "target_loss_percent": record.get("target_loss_percent"),
                "start_s": start,
                "end_s": end,
            }
        )
    return epochs, ("capture_start_assumed" if not use_clock else "wall_clock_from_manifest")


def analyze_e3_run(manifest_path, capture_path, window_seconds, align_to_capture_start=False, ip_filter=None, udp_only=False, recovery_settings=None):
    manifest = read_json(manifest_path)
    for key in ("run_id", "profile_id", "profile_kind", "mode", "epochs", "evidence_class"):
        if key not in manifest:
            raise ProjectError("Run manifest {} is missing '{}'".format(manifest_path, key))
    if not capture_path:
        capture_path = manifest.get("capture_file")
    if not capture_path:
        raise ProjectError(
            "No capture file was given for run {}. Pass --capture or record it in the manifest.".format(manifest["run_id"])
        )
    analysis = analyze_capture(capture_path, window_seconds, ip_filter, udp_only)
    capture_start = analysis["capture"]["start_epoch_s"]
    epochs, alignment = epochs_with_absolute_times(manifest, capture_start, align_to_capture_start)
    if not epochs:
        raise ProjectError("The manifest has no completed epochs to align with the capture.")
    summaries = epoch_rate_summary(analysis["_times"], analysis["_lengths"], epochs, window_seconds)
    recovery = recovery_summary(analysis["_times"], analysis["_lengths"], epochs, window_seconds, recovery_settings) if recovery_settings else []
    warnings = []
    if manifest["mode"] == "dry_run":
        warnings.append(DRY_RUN_CAVEAT)
    if alignment == "capture_start_assumed":
        warnings.append(
            "Epoch boundaries are ASSUMED to start at the first captured packet. This is an assumption, "
            "not a measured alignment."
        )
    if not all(s["capture_covers_epoch"] for s in summaries):
        warnings.append("The capture does not cover every epoch; per-epoch rates are partial.")
    if analysis["synthetic"]:
        warnings.append("The capture is labelled SYNTHETIC test data.")
    return {
        "manifest": manifest,
        "capture_path": analysis["input"]["path"],
        "analysis": analysis,
        "epochs": epochs,
        "alignment": alignment,
        "epoch_summaries": summaries,
        "recovery": recovery,
        "warnings": warnings,
        "counts_as_real_experiment": (
            manifest["evidence_class"] in REAL_EVIDENCE and not analysis["synthetic"] and manifest["mode"] != "dry_run"
        ),
    }


def e3_completion_assessment(results, required_kinds):
    findings = []
    complete = True
    for kind in required_kinds:
        candidates = [r for r in results if r["manifest"]["profile_kind"] == kind and r["counts_as_real_experiment"]]
        if not candidates:
            complete = False
            findings.append("No real, non-synthetic run with evidence is available for profile kind '{}'.".format(kind))
        else:
            findings.append("Profile kind '{}' has {} run(s) with real evidence.".format(kind, len(candidates)))
    restricted_unverified = [
        r["manifest"]["run_id"]
        for r in results
        if r["manifest"]["profile_kind"] != "baseline"
        and r["counts_as_real_experiment"]
        and r["manifest"]["evidence_class"] not in TOOL_VERIFIED_EVIDENCE
    ]
    if restricted_unverified:
        findings.append(
            "Runs whose caps rest on operator reports rather than tool verification: {}.".format(", ".join(restricted_unverified))
        )
    return complete, findings


def batch_completion_assessment(results, batch):
    required = int(batch["sessions_per_profile"])
    coverage = {}
    findings = []
    complete = True
    for profile_id in batch["profile_ids"]:
        runs = [r for r in results if r["manifest"]["profile_id"] == profile_id and r["counts_as_real_experiment"]]
        coverage[profile_id] = len(runs)
        if len(runs) < required:
            complete = False
        findings.append("{}: {} of {} session(s) with real evidence{}.".format(profile_id, len(runs), required, "" if runs else " (none yet)"))
    extra = [r["manifest"]["run_id"] for r in results if r["manifest"]["profile_id"] not in batch["profile_ids"]]
    if extra:
        findings.append("Runs outside the batch (not counted): {}.".format(", ".join(extra)))
    not_real = [r["manifest"]["run_id"] for r in results if not r["counts_as_real_experiment"]]
    if not_real:
        findings.append("Runs without real evidence (dry run, synthetic or not completed; not counted): {}.".format(", ".join(not_real)))
    return complete, findings, coverage
