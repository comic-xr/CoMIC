from pathlib import Path

from src.common.errors import ProjectError
from src.common.fsutil import read_json
from src.network.analyzer import analyze_capture, strip_private

UNAVAILABLE = "unavailable"


def primary_rtp_stream(rtp):
    best = None
    for flow in rtp.get("flows", []):
        for ssrc, stream in flow.get("ssrc_streams", {}).items():
            if best is None or stream["packets"] > best[1]["packets"]:
                best = ((flow["flow"], ssrc), stream)
    return best


def summarize_for_comparison(label, analysis):
    capture = analysis["capture"]
    sizes = analysis["packet_sizes_bytes"]
    windows = [w["bits_per_second"] for w in analysis["windows"] if not w["partial"] and w["bits_per_second"] is not None]
    primary = primary_rtp_stream(analysis["rtp"])
    ticks = None
    distinct = None
    implied = None
    if primary:
        cadence = primary[1]["timestamp_cadence"]
        distinct = cadence["distinct_timestamps"]
        if cadence["timestamp_delta_ticks"]:
            ticks = cadence["timestamp_delta_ticks"]["median"]
        implied = cadence["implied_timestamp_rate_per_second"]
    import numpy as np

    return {
        "label": label,
        "synthetic": bool(analysis["synthetic"]),
        "duration_s": capture["duration_s"],
        "packets": capture["packets"],
        "bytes": capture["bytes"],
        "mean_packets_per_second": capture["mean_packets_per_second"],
        "mean_bits_per_second": capture["mean_bits_per_second"],
        "median_window_bits_per_second": float(np.median(windows)) if windows else None,
        "p95_window_bits_per_second": float(np.percentile(windows, 95)) if windows else None,
        "packet_size_mean": sizes["mean"],
        "packet_size_median": sizes["median"],
        "packet_size_p95": sizes["p95"],
        "interarrival_median_ms": analysis["interarrival"].get("median") if analysis["interarrival"]["available"] else None,
        "rtp_identified": analysis["rtp"]["identified"],
        "rtp_primary_stream": "{} {}".format(*primary[0]) if primary else None,
        "rtp_distinct_timestamps": distinct,
        "rtp_median_timestamp_delta_ticks": ticks,
        "rtp_implied_timestamp_rate_per_second": implied,
    }


def load_source_info(generated_dir):
    info = {}
    index = Path(generated_dir) / "e2_index.json"
    if index.is_file():
        for clip in read_json(index).get("clips", []):
            info[clip["content_category"]] = {
                "resolution": clip["resolution"],
                "fps": clip["fps"],
                "duration_seconds": clip["duration_seconds"],
                "source_mean_abs_frame_difference": clip.get("source_mean_abs_frame_difference"),
                "run_id": clip["run_id"],
            }
    return info


def compare_captures(entries, window_seconds, ip_filter=None, udp_only=False, rtp_clock_hz=None, generated_dir=None):
    if len(entries) < 2:
        raise ProjectError("Provide at least two label=path captures to compare.")
    analyses = {}
    rows = []
    for label, path in entries:
        analysis = analyze_capture(path, window_seconds, ip_filter, udp_only, rtp_clock_hz)
        analyses[label] = analysis
        rows.append(summarize_for_comparison(label, analysis))
    source = load_source_info(generated_dir) if generated_dir else {}
    return {"rows": rows, "analyses": {k: strip_private(v) for k, v in analyses.items()}, "source_info": source, "raw": analyses}
