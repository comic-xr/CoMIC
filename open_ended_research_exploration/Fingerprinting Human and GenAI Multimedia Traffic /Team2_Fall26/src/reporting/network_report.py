from src.common.caveats import DEVICE_OUTPUT_CAVEAT, NETWORK_CAVEAT, SOURCE_TIMING_CAVEAT


def fmt(value, digits=2, unit=""):
    if value is None:
        return "unavailable"
    if isinstance(value, float):
        return "{:.{d}f}{u}".format(value, d=digits, u=unit)
    return "{}{}".format(value, unit)


def mbps(bits):
    return None if bits is None else bits / 1e6


def render_capture_markdown(analysis, title):
    capture = analysis["capture"]
    sizes = analysis["packet_sizes_bytes"]
    gaps = analysis["interarrival"]
    lines = ["# {}".format(title), ""]
    if analysis["synthetic"]:
        lines.extend(["> **SYNTHETIC TEST DATA - NOT A REAL CAPTURE.** {}".format(analysis["synthetic"].get("note", "")), ""])
    lines.extend(
        [
            "Data kind: captured network measurements. {}".format(NETWORK_CAVEAT),
            "",
            "## Input",
            "",
            "- File: `{}` ({})".format(analysis["input"]["path"], analysis["input"]["file_format"]),
            "- Packets in file: {}; analysed after filters: {}".format(analysis["input"]["packets_in_file"], capture["packets"]),
            "- Filters: {}".format(analysis["input"]["filters"]),
            "- Length basis for bytes: {}".format(analysis["input"]["length_basis"]),
            "",
            "## Capture summary",
            "",
            "- Start (epoch s): {:.6f}".format(capture["start_epoch_s"]),
            "- End (epoch s): {:.6f}".format(capture["end_epoch_s"]),
            "- Duration: {}".format(fmt(capture["duration_s"], 3, " s")),
            "- Packets: {}  Bytes: {}".format(capture["packets"], capture["bytes"]),
            "- Mean packet rate: {}".format(fmt(capture["mean_packets_per_second"], 2, " pkt/s")),
            "- Mean bit rate: {}".format(fmt(mbps(capture["mean_bits_per_second"]), 3, " Mbit/s")),
            "",
            "## Packet sizes (bytes)",
            "",
            "- min {} / mean {} / median {} / p95 {} / max {}".format(
                fmt(sizes["min"], 0), fmt(sizes["mean"], 1), fmt(sizes["median"], 0), fmt(sizes["p95"], 0), fmt(sizes["max"], 0)
            ),
            "",
            "## Packet arrival intervals",
            "",
        ]
    )
    if gaps["available"]:
        lines.append(
            "- median {} ms / p95 {} ms / p99 {} ms / max {} ms; gaps >= {} ms: {}".format(
                fmt(gaps["median"], 3), fmt(gaps["p95"], 3), fmt(gaps["p99"], 3), fmt(gaps["max"], 3), gaps["gap_threshold_ms"], gaps["gaps_over_threshold"]
            )
        )
        lines.append("- Caveat: {}".format(gaps["caveat"]))
    else:
        lines.append("- unavailable: {}".format(gaps["reason"]))
    lines.extend(["", "## Protocols and flows", "", "- Packet counts by protocol: {}".format(analysis["protocol_packet_counts"]), ""])
    lines.extend(["| Flow | Proto | Packets | Bytes | Mean Mbit/s |", "|---|---|---|---|---|"])
    for flow in analysis["flows"]["top_by_bytes"]:
        lines.append(
            "| {} | {} | {} | {} | {} |".format(flow["flow"], flow["protocol"], flow["packets"], flow["bytes"], fmt(mbps(flow["mean_bits_per_second"]), 3))
        )
    rtp = analysis["rtp"]
    lines.extend(["", "## RTP / RTCP", "", "- {}".format(rtp["status"]), ""])
    for flow in rtp["flows"]:
        if not flow["likely_rtp"]:
            continue
        lines.append("### {}".format(flow["flow"]))
        lines.append("- RTCP packets: {} {}".format(flow.get("rtcp_packets", 0), flow.get("rtcp_types", [])))
        for ssrc, stream in flow.get("ssrc_streams", {}).items():
            cadence = stream["timestamp_cadence"]
            sequence = stream["sequence"]
            ticks = cadence["timestamp_delta_ticks"]
            lines.append(
                "- SSRC {}: {} packets, payload types {}, {} distinct RTP timestamps".format(
                    ssrc, stream["packets"], stream["payload_types"], cadence["distinct_timestamps"]
                )
            )
            lines.append(
                "  - Sequence: {} received of span {}, apparent gaps {}, reordered arrivals {}, duplicates {}. {}".format(
                    sequence["unique_received"], sequence["span"], sequence["apparent_missing"], sequence["reordered_arrivals"], sequence["duplicates"], sequence["interpretation"]
                )
            )
            lines.append(
                "  - RTP timestamp step (ticks): median {}, p95 {}".format(
                    fmt(ticks["median"], 1) if ticks else "unavailable", fmt(ticks["p95"], 1) if ticks else "unavailable"
                )
            )
            if cadence["timestamp_delta_ms"]:
                lines.append(
                    "  - With assumed clock {} Hz: median step {} ms, implied timestamp rate {} /s".format(
                        cadence["clock_rate_hz"], fmt(cadence["timestamp_delta_ms"]["median"], 3), fmt(cadence["implied_timestamp_rate_per_second"], 2)
                    )
                )
            else:
                lines.append("  - Millisecond cadence: unavailable (no clock rate supplied)")
    lines.extend(["", "## Unavailable metrics", ""])
    lines.extend("- {}".format(item) for item in analysis["unavailable_metrics"])
    lines.extend(["", "## Limitations", ""])
    lines.extend("- {}".format(item) for item in analysis["limitations"])
    lines.append("")
    return "\n".join(lines)


def render_e2_comparison_markdown(comparison, plot_name=None):
    rows = comparison["rows"]
    synthetic = any(r["synthetic"] for r in rows)
    lines = ["# E2 Video Content Comparison (network measurements)", ""]
    if synthetic:
        lines.extend(["> **SYNTHETIC TEST DATA - NOT A REAL EXPERIMENT.** At least one capture is labelled synthetic.", ""])
    lines.extend(
        [
            "## How to read this report",
            "",
            "- Section A is generated source information (what the test clip contains).",
            "- Section B is captured network measurements (packets seen at the capture point).",
            "- Section C, actual device or application output, is not measured by this project. {}".format(DEVICE_OUTPUT_CAVEAT),
            "- {}".format(NETWORK_CAVEAT),
            "- Differences are only meaningful if every other condition (call app, devices, network, capture point, clip duration) was kept the same.",
            "",
            "## A. Generated source (from E2 manifests)",
            "",
        ]
    )
    source = comparison["source_info"]
    if source:
        lines.extend(["| Category | Resolution | FPS | Duration (s) | Source frame difference | Run ID |", "|---|---|---|---|---|---|"])
        for category, info in source.items():
            lines.append(
                "| {} | {}x{} | {} | {} | {} | {} |".format(
                    category, info["resolution"][0], info["resolution"][1], info["fps"], info["duration_seconds"], fmt(info["source_mean_abs_frame_difference"], 3), info["run_id"]
                )
            )
        lines.append("")
        lines.append("Source frame difference is a pixel-change proxy for the generated clip. " + SOURCE_TIMING_CAVEAT)
    else:
        lines.append("No E2 index file was found, so source information is unavailable.")
    lines.extend(["", "## B. Captured network measurements", "", "| Label | Duration (s) | Packets | Bytes | Mean Mbit/s | Median-window Mbit/s | Packets/s | Median pkt size | p95 pkt size | Median arrival gap (ms) |", "|---|---|---|---|---|---|---|---|---|---|"])
    for r in rows:
        lines.append(
            "| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                r["label"], fmt(r["duration_s"], 1), r["packets"], r["bytes"], fmt(mbps(r["mean_bits_per_second"]), 3), fmt(mbps(r["median_window_bits_per_second"]), 3),
                fmt(r["mean_packets_per_second"], 1), fmt(r["packet_size_median"], 0), fmt(r["packet_size_p95"], 0), fmt(r["interarrival_median_ms"], 3),
            )
        )
    lines.extend(["", "### RTP timestamp cadence", "", "| Label | RTP identified | Primary stream | Distinct timestamps | Median timestamp step (ticks) | Implied timestamp rate (/s) |", "|---|---|---|---|---|---|"])
    for r in rows:
        lines.append(
            "| {} | {} | {} | {} | {} | {} |".format(
                r["label"], "yes (heuristic)" if r["rtp_identified"] else "no", r["rtp_primary_stream"] or "unavailable", fmt(r["rtp_distinct_timestamps"]), fmt(r["rtp_median_timestamp_delta_ticks"], 1), fmt(r["rtp_implied_timestamp_rate_per_second"], 2)
            )
        )
    lines.extend(["", "The implied timestamp rate is only available when an RTP clock rate was supplied, and it is an RTP timestamp rate, not a displayed frame rate.", ""])
    if plot_name:
        lines.extend(["![comparison]({})".format(plot_name), ""])
    lines.extend(["## C. Actual device/application output", "", "Not measured.", "", "## Limitations", ""])
    seen = []
    for analysis in comparison["analyses"].values():
        for item in analysis["limitations"]:
            if item not in seen:
                seen.append(item)
    lines.extend("- {}".format(item) for item in seen)
    lines.append("")
    return "\n".join(lines)
