import re

from src.common.caveats import DRY_RUN_CAVEAT, NETWORK_CAVEAT
from src.reporting.network_report import fmt, mbps


def plot_stem(manifest):
    label = manifest.get("session_label") or "{}_{}".format(manifest["profile_id"], manifest["run_id"])
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", label)


def run_title(manifest):
    label = manifest.get("session_label")
    base = "{} / {}".format(manifest["profile_id"], manifest["content_category"])
    return "{} ({})".format(label, base) if label else base


def restriction_text(cap_mbps, loss_percent, none="unrestricted"):
    parts = []
    if cap_mbps is not None:
        parts.append("{}".format(cap_mbps))
    if loss_percent is not None:
        parts.append("loss {:g}%".format(loss_percent))
    return " + ".join(parts) if parts else none


def render_batch_coverage(batch, coverage):
    lines = ["## Session batch coverage", ""]
    required = batch["sessions_per_profile"]
    total = required * len(batch["profile_ids"])
    done = sum(min(coverage.get(p, 0), required) for p in batch["profile_ids"])
    lines.append("Batch `{}`: {} of {} sessions have real evidence (two sessions per condition are required).".format(batch["name"], done, total))
    lines.extend(["", "| Profile | Sessions with real evidence | Required |", "|---|---|---|"])
    for profile_id in batch["profile_ids"]:
        lines.append("| {} | {} | {} |".format(profile_id, coverage.get(profile_id, 0), required))
    lines.append("")
    return lines


def render_recovery(result):
    entries = result.get("recovery") or []
    if not entries:
        return []
    lines = [
        "### Recovery after restriction (Internet side, from the capture)",
        "",
        "Reference = mean rate over the last part of the preceding unrestricted phase (the reference window); "
        "threshold = the configured fraction of it. Times are seconds after the restriction ended: 'first window' is the "
        "first rate window at or above the threshold, 'sustained' is the first of several consecutive windows at or above it.",
        "",
        "| Restricted epoch | Restriction (cap in Mbit/s, or added loss) | Reference Mbit/s | Restricted Mbit/s | Threshold Mbit/s | First window (s) | Sustained (s) | Recovered |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for e in entries:
        lines.append(
            "| {} | {} | {} | {} | {} | {} | {} | {} |".format(
                e["restricted_epoch_index"],
                restriction_text(e.get("restricted_cap_mbps"), e.get("restricted_loss_percent"), "-"),
                fmt(mbps(e["reference_bits_per_second"]), 3),
                fmt(mbps(e["restricted_bits_per_second"]), 3),
                fmt(mbps(e["threshold_bits_per_second"]), 3),
                "not reached" if e["time_to_first_window_s"] is None else fmt(e["time_to_first_window_s"], 1),
                "not reached" if e["time_to_sustained_s"] is None else fmt(e["time_to_sustained_s"], 1),
                "yes" if e["recovery_reached"] else "no",
            )
        )
    for e in entries:
        if e.get("note"):
            lines.append("")
            lines.append("- Epoch {}: {}".format(e["restricted_epoch_index"], e["note"]))
    lines.append("")
    lines.append("- This is the recovery of the incoming Internet stream only. The glasses-side rendition (Bluetooth HCI log, logcat) is not measured here; compare its recovery time against these values.")
    lines.append("")
    return lines


def render_e3_markdown(results, completion, findings, plot_names, batch=None, coverage=None):
    lines = ["# E3 Network Capacity Report", ""]
    if batch is not None:
        lines.append("**Session batch status: {}**".format("COMPLETE - every condition has the required sessions with real evidence" if completion else "NOT COMPLETE - do not claim the batch was performed"))
    else:
        lines.append("**E3 completion status: {}**".format("EVIDENCE PRESENT FOR ALL PROFILE KINDS" if completion else "NOT COMPLETE - do not claim E3 was performed"))
    lines.extend(["", "Completion is judged only from real, non-synthetic runs whose manifests record a real mode and whose captures were analysed. Findings:", ""])
    lines.extend("- {}".format(f) for f in findings)
    lines.extend(["", "- {}".format(NETWORK_CAVEAT), ""])
    if batch is not None and coverage is not None:
        lines.extend(render_batch_coverage(batch, coverage))
    lines.extend(["## Runs", "", "| Session | Run ID | Profile | Kind | Content | Mode | Evidence class | Restriction confirmed by tool | Status |", "|---|---|---|---|---|---|---|---|---|"])
    for result in results:
        m = result["manifest"]
        lines.append(
            "| {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                m.get("session_label") or "-", m["run_id"], m["profile_id"], m["profile_kind"], m["content_category"], m["mode"], m["evidence_class"], "yes" if m["bandwidth_cap_confirmed"] else "no", m["status"]
            )
        )
    lines.append("")
    for result in results:
        m = result["manifest"]
        lines.extend(["## {}".format(run_title(m)), ""])
        if m["mode"] == "dry_run":
            lines.extend(["> {}".format(DRY_RUN_CAVEAT), ""])
        if result["analysis"]["synthetic"]:
            lines.extend(["> **SYNTHETIC TEST DATA.** Not evidence of a real network experiment.", ""])
        lines.append("- Capture: `{}`; epoch alignment: {}".format(result["capture_path"], result["alignment"]))
        phone = m.get("phone")
        if phone:
            offset = phone.get("clock_offset_s")
            lines.append("- Phone: {} {} (Android {}); clock offset phone minus computer: {}".format(
                phone.get("serial"), phone.get("model"), phone.get("android_release"), "unknown" if offset is None else "{:+.3f} s".format(offset)))
            if offset is not None and abs(offset) > 1.0:
                lines.append("- Warning: the phone clock differs from the computer clock by more than 1 s; an on-phone capture is stamped with the phone clock while the manifest uses the computer clock.")
            if phone.get("warning"):
                lines.append("- Warning: {}".format(phone["warning"]))
        lines.extend("- Warning: {}".format(w) for w in result["warnings"])
        lines.extend(["", "| Epoch | Configured restriction (cap in Mbit/s, or added loss) | Duration (s) | Packets | Mean Mbit/s | Median-window Mbit/s | Max-window Mbit/s | Mean as % of cap | Capture covers epoch |", "|---|---|---|---|---|---|---|---|---|"])
        for e in result["epoch_summaries"]:
            target = e["target_bandwidth_mbps"]
            mean = mbps(e["mean_bits_per_second"])
            ratio = None if target is None or mean is None else 100.0 * mean / target
            lines.append(
                "| {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                    e["index"], restriction_text(target, e.get("target_loss_percent")), fmt(e["duration_s"], 0), e["packets"], fmt(mean, 3), fmt(mbps(e["median_window_bits_per_second"]), 3), fmt(mbps(e["max_window_bits_per_second"]), 3),
                    fmt(ratio, 1), "yes" if e["capture_covers_epoch"] else "no",
                )
            )
        lines.append("")
        lines.extend(render_recovery(result))
    lines.extend(
        [
            "## Interpreting this report",
            "",
            "- The configured cap is the plan recorded in the manifest. It is a cap only if the evidence class says it was applied or reported applied.",
            "- Observed rates depend on where the capture was taken relative to the shaper. A capture on the sender side of a shaper can exceed the cap. An on-phone capture (PCAPdroid) sees traffic after the phone's own ingress limit.",
            "- A rate near the cap suggests, but does not prove, that the cap was binding. Rates far below the cap may just mean the call needed less.",
            "- Added packet loss (dummynet `plr` on the Mac gateway) drops packets before they reach the phone, so an on-phone capture only shows the packets that survived; the loss itself is visible as RTP sequence gaps and in the sender's reaction, not as a rate limit. The Internet-side recovery table is rate-based and may show little or no dip for a loss-only session.",
            "- Rate changes after a step can reflect application adaptation, network behaviour, or both. This report cannot separate them or say anything about displayed quality.",
            "- Recovery times describe the incoming Internet stream at the capture point. Whether the glasses' picture recovered as quickly needs the Bluetooth HCI log and logcat, which this report does not analyse.",
            "",
        ]
    )
    for name in plot_names:
        lines.extend(["![{}]({})".format(name, name), ""])
    return "\n".join(lines)
