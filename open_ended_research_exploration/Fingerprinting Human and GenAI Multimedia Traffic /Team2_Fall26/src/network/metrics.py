from collections import defaultdict

import numpy as np

from src.network.rtp import flow_key


def describe_values(values):
    if len(values) == 0:
        return None
    array = np.asarray(values, dtype=float)
    return {
        "count": int(array.size),
        "min": float(array.min()),
        "mean": float(array.mean()),
        "median": float(np.median(array)),
        "p95": float(np.percentile(array, 95)),
        "p99": float(np.percentile(array, 99)),
        "max": float(array.max()),
    }


def window_series(times, lengths, window_seconds, start=None, end=None):
    times = np.asarray(times, dtype=float)
    lengths = np.asarray(lengths, dtype=float)
    if times.size == 0:
        return []
    start = float(times.min()) if start is None else float(start)
    end = float(times.max()) if end is None else float(end)
    span = max(end - start, 0.0)
    count = max(1, int(np.ceil(span / window_seconds - 1e-9)))
    selector = (times >= start) & (times <= end)
    indices = np.minimum(((times[selector] - start) // window_seconds).astype(int), count - 1)
    packets = np.bincount(indices, minlength=count)
    byte_totals = np.bincount(indices, weights=lengths[selector], minlength=count)
    windows = []
    for index in range(count):
        window_start = start + index * window_seconds
        window_end = min(start + (index + 1) * window_seconds, end)
        width = window_end - window_start
        partial = width < window_seconds - 1e-9
        windows.append(
            {
                "window_start_s": window_start,
                "window_end_s": window_end,
                "width_s": width,
                "partial": partial,
                "packets": int(packets[index]),
                "bytes": int(byte_totals[index]),
                "packets_per_second": float(packets[index] / width) if width > 0 else None,
                "bits_per_second": float(byte_totals[index] * 8 / width) if width > 0 else None,
            }
        )
    return windows


def interarrival_summary(times, gap_threshold_ms):
    times = np.sort(np.asarray(times, dtype=float))
    if times.size < 2:
        return {"available": False, "reason": "fewer than two packets"}
    gaps_ms = np.diff(times) * 1000.0
    large = gaps_ms[gaps_ms >= gap_threshold_ms]
    summary = describe_values(gaps_ms)
    summary.update(
        {
            "available": True,
            "gap_threshold_ms": gap_threshold_ms,
            "gaps_over_threshold": int(large.size),
            "largest_gaps_ms": [float(g) for g in np.sort(gaps_ms)[::-1][:5]],
            "caveat": (
                "Arrival intervals reflect capture-point timing, including queuing, bursts and "
                "capture-host scheduling. They are not sender timing or application frame timing."
            ),
        }
    )
    return summary


def flow_summaries(packets, top=10):
    grouped = defaultdict(list)
    for packet in packets:
        if packet.protocol in ("UDP", "TCP"):
            grouped[flow_key(packet)].append(packet)
    summaries = []
    for key, items in grouped.items():
        times = [p.time for p in items]
        duration = max(times) - min(times)
        total_bytes = sum(p.length for p in items)
        summaries.append(
            {
                "protocol": key[0],
                "flow": "{}:{} -> {}:{}".format(key[1], key[2], key[3], key[4]),
                "packets": len(items),
                "bytes": total_bytes,
                "duration_s": duration,
                "mean_bits_per_second": (total_bytes * 8 / duration) if duration > 0 else None,
                "mean_packet_size": total_bytes / len(items),
            }
        )
    summaries.sort(key=lambda s: s["bytes"], reverse=True)
    return summaries[:top], len(summaries)


def is_restricted(epoch):
    return epoch.get("target_bandwidth_mbps") is not None or epoch.get("target_loss_percent") is not None


def epoch_rate_summary(times, lengths, epochs, window_seconds):
    times = np.asarray(times, dtype=float)
    lengths = np.asarray(lengths, dtype=float)
    capture_start = float(times.min()) if times.size else None
    capture_end = float(times.max()) if times.size else None
    results = []
    for epoch in epochs:
        start, end = epoch["start_s"], epoch["end_s"]
        duration = end - start
        selector = (times >= start) & (times < end)
        total_bytes = float(lengths[selector].sum())
        covered = (
            capture_start is not None
            and capture_start <= start + window_seconds
            and capture_end >= end - window_seconds
        )
        windows = window_series(times, lengths, window_seconds, start, end) if times.size else []
        full = [w["bits_per_second"] for w in windows if not w["partial"] and w["bits_per_second"] is not None]
        results.append(
            {
                "index": epoch["index"],
                "target_bandwidth_mbps": epoch.get("target_bandwidth_mbps"),
                "target_loss_percent": epoch.get("target_loss_percent"),
                "duration_s": duration,
                "packets": int(selector.sum()),
                "bytes": int(total_bytes),
                "mean_bits_per_second": total_bytes * 8 / duration if duration > 0 else None,
                "median_window_bits_per_second": float(np.median(full)) if full else None,
                "max_window_bits_per_second": float(np.max(full)) if full else None,
                "capture_covers_epoch": bool(covered),
            }
        )
    return results


def mean_rate_bps(times, lengths, start, end):
    width = float(end) - float(start)
    if width <= 0:
        return None
    selector = (times >= start) & (times < end)
    return float(lengths[selector].sum()) * 8 / width


def recovery_summary(times, lengths, epochs, window_seconds, settings):
    times = np.asarray(times, dtype=float)
    lengths = np.asarray(lengths, dtype=float)
    stable = float(settings["stable_window_seconds"])
    fraction = float(settings["recovery_fraction"])
    sustain = int(settings["sustain_windows"])
    capture_end = float(times.max()) if times.size else None
    entries = []
    for position, epoch in enumerate(epochs):
        if not is_restricted(epoch) or position + 1 >= len(epochs):
            continue
        following = epochs[position + 1]
        if is_restricted(following):
            continue
        reference_epoch = None
        for earlier in reversed(epochs[:position]):
            if not is_restricted(earlier):
                reference_epoch = earlier
                break
        entry = {
            "restricted_epoch_index": epoch["index"],
            "restricted_cap_mbps": epoch.get("target_bandwidth_mbps"),
            "restricted_loss_percent": epoch.get("target_loss_percent"),
            "restriction_end_s": epoch["end_s"],
            "reference_epoch_index": None if reference_epoch is None else reference_epoch["index"],
            "reference_window_s": None,
            "reference_bits_per_second": None,
            "restricted_window_s": None,
            "restricted_bits_per_second": None,
            "threshold_bits_per_second": None,
            "observation_window_s": following["end_s"] - following["start_s"],
            "capture_end_offset_s": None if capture_end is None else capture_end - epoch["end_s"],
            "time_to_first_window_s": None,
            "time_to_sustained_s": None,
            "recovery_reached": False,
            "note": None,
        }
        restricted_width = min(stable, epoch["end_s"] - epoch["start_s"])
        entry["restricted_window_s"] = restricted_width
        entry["restricted_bits_per_second"] = mean_rate_bps(times, lengths, epoch["end_s"] - restricted_width, epoch["end_s"])
        if reference_epoch is None:
            entry["note"] = "No earlier unrestricted epoch to use as a reference."
            entries.append(entry)
            continue
        reference_width = min(stable, reference_epoch["end_s"] - reference_epoch["start_s"])
        entry["reference_window_s"] = reference_width
        reference = mean_rate_bps(times, lengths, reference_epoch["end_s"] - reference_width, reference_epoch["end_s"])
        entry["reference_bits_per_second"] = reference
        if not reference:
            entry["note"] = "No traffic in the reference window; recovery cannot be judged."
            entries.append(entry)
            continue
        threshold = fraction * reference
        entry["threshold_bits_per_second"] = threshold
        observation_end = following["end_s"] if capture_end is None else min(following["end_s"], capture_end)
        windows = [w for w in window_series(times, lengths, window_seconds, epoch["end_s"], observation_end) if not w["partial"]]
        above = [w["bits_per_second"] is not None and w["bits_per_second"] >= threshold for w in windows]
        for index, ok in enumerate(above):
            if ok:
                entry["time_to_first_window_s"] = windows[index]["window_end_s"] - epoch["end_s"]
                break
        for index in range(0, len(above) - sustain + 1):
            if all(above[index:index + sustain]):
                entry["time_to_sustained_s"] = windows[index]["window_end_s"] - epoch["end_s"]
                break
        entry["recovery_reached"] = entry["time_to_sustained_s"] is not None
        if not entry["recovery_reached"]:
            entry["note"] = "Sustained recovery to {:.0f}% of the reference was not observed within {:.0f} s after the restriction ended.".format(
                100 * fraction, (observation_end - epoch["end_s"])
            )
        entries.append(entry)
    return entries
