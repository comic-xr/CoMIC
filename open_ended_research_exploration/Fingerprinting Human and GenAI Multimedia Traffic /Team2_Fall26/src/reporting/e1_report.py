from pathlib import Path

from src.common.fsutil import write_json, write_text


def cell(value):
    if value is None:
        return "n/a"
    return str(value).replace("|", "/")


def fps_label(fps):
    return int(fps) if float(fps).is_integer() else fps


def render_e1_markdown(report):
    lines = [
        "# E1 Calibration Validation: {} FPS".format(fps_label(report["nominal_fps"])),
        "",
        "- Run ID: `{}`".format(report.get("run_id")),
        "- Validated (UTC): {}".format(report["validated_utc"]),
        "- Manifest: `{}`".format(report["manifest"]),
        "- Overall status: **{}**".format(report["status"].upper()),
        "",
        "> {}".format(report["caveat"]),
        "",
        "## Expected values",
        "",
        "- Frame count: {}".format(report["expected"]["frame_count"]),
        "- Nominal frame interval: {:.4f} ms".format(report["expected"]["nominal_frame_interval_ms"]),
        "- Flash marker interval: {} s".format(report["expected"]["flash_interval_seconds"]),
        "- Chirp marker interval: {} s".format(report["expected"]["chirp_interval_seconds"]),
        "",
        "## Checks",
        "",
        "| Check | Status | Expected | Measured | Deviation | Detail |",
        "|---|---|---|---|---|---|",
    ]
    for check in report["checks"]:
        lines.append(
            "| {} | {} | {} | {} | {} | {} |".format(
                check["name"],
                check["status"],
                cell(check["expected"]),
                cell(check["measured"]),
                cell(check["deviation"]),
                cell(check["detail"]),
            )
        )
    lines.extend(["", "## Warnings", ""])
    if report["warnings"]:
        lines.extend("- {}".format(w) for w in report["warnings"])
    else:
        lines.append("None.")
    lines.append("")
    return "\n".join(lines)


def write_e1_report(report, output_dir):
    output_dir = Path(output_dir)
    stem = "e1_validation_{}fps".format(fps_label(report["nominal_fps"]))
    json_path = write_json(output_dir / (stem + ".json"), report)
    markdown_path = write_text(output_dir / (stem + ".md"), render_e1_markdown(report))
    return json_path, markdown_path
