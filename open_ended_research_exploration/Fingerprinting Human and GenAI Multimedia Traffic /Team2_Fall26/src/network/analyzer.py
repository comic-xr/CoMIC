import ipaddress
from pathlib import Path

import numpy as np

from src.common.caveats import (
    DEVICE_OUTPUT_CAVEAT,
    NETWORK_CAVEAT,
    RTP_IDENTIFICATION_CAVEAT,
    SEQUENCE_GAP_CAVEAT,
    SYNTHETIC_CAVEAT,
)
from src.common.errors import ProjectError
from src.common.fsutil import read_json, relative_to_root, utc_iso
from src.network.metrics import describe_values, flow_summaries, interarrival_summary, window_series
from src.network.pcap_reader import read_capture
from src.network.rtp import analyze_rtp


def synthetic_label(path):
    path = Path(path)
    sidecar = path.with_name(path.name + ".synthetic.json")
    if sidecar.is_file():
        return read_json(sidecar)
    if path.name.startswith("synthetic_"):
        return {"synthetic": True, "note": "Identified as synthetic from the file name."}
    return None


def apply_filters(packets, ip_filter, udp_only):
    selected = packets
    if ip_filter:
        try:
            ipaddress.ip_address(ip_filter)
        except ValueError:
            raise ProjectError("--ip must be a valid IP address, got '{}'".format(ip_filter))
        selected = [p for p in selected if p.src == ip_filter or p.dst == ip_filter]
    if udp_only:
        selected = [p for p in selected if p.protocol == "UDP"]
    if not selected:
        raise ProjectError("No packets remain after applying the requested filters.")
    return selected


def analyze_capture(path, window_seconds=1.0, ip_filter=None, udp_only=False, rtp_clock_hz=None, gap_threshold_ms=200.0):
    capture = read_capture(path)
    total_packets_in_file = len(capture.packets)
    packets = apply_filters(capture.packets, ip_filter, udp_only)
    times = np.array([p.time for p in packets])
    lengths = np.array([p.length for p in packets], dtype=float)
    start, end = float(times.min()), float(times.max())
    duration = end - start
    total_bytes = float(lengths.sum())
    protocol_counts = {}
    for packet in packets:
        protocol_counts[packet.protocol] = protocol_counts.get(packet.protocol, 0) + 1
    top_flows, flow_count = flow_summaries(packets)
    rtp = analyze_rtp(packets, rtp_clock_hz)
    synthetic = synthetic_label(path)
    limitations = [NETWORK_CAVEAT, DEVICE_OUTPUT_CAVEAT, RTP_IDENTIFICATION_CAVEAT]
    if rtp["identified"]:
        limitations.append(SEQUENCE_GAP_CAVEAT)
    if capture.truncated:
        limitations.append("The capture file appears truncated; later traffic may be missing.")
    limitations.extend(capture.notes)
    if synthetic:
        limitations.insert(0, SYNTHETIC_CAVEAT)
    unavailable = []
    if not rtp["identified"]:
        unavailable.append("RTP sequence numbers, RTP timestamps and RTP timestamp cadence")
    if rtp["identified"] and not rtp_clock_hz:
        unavailable.append("RTP timestamp cadence in milliseconds (supply --rtp-clock-hz if the clock rate is known)")
    unavailable.extend(
        ["Displayed frame rate", "Displayed resolution", "End-to-end latency", "Visual quality"]
    )
    return {
        "experiment_data_kind": "captured_network_measurements",
        "analyzed_utc": utc_iso(),
        "synthetic": synthetic,
        "input": {
            "path": relative_to_root(path),
            "file_format": capture.file_format,
            "linktype": capture.linktype,
            "length_basis": capture.length_basis,
            "packets_in_file": total_packets_in_file,
            "filters": {"ip": ip_filter, "udp_only": udp_only},
        },
        "capture": {
            "start_epoch_s": start,
            "end_epoch_s": end,
            "duration_s": duration,
            "packets": len(packets),
            "bytes": int(total_bytes),
            "mean_packets_per_second": len(packets) / duration if duration > 0 else None,
            "mean_bits_per_second": total_bytes * 8 / duration if duration > 0 else None,
        },
        "packet_sizes_bytes": describe_values(lengths),
        "interarrival": interarrival_summary(times, gap_threshold_ms),
        "protocol_packet_counts": protocol_counts,
        "flows": {"total_udp_tcp_flows": flow_count, "top_by_bytes": top_flows},
        "rtp": rtp,
        "window_seconds": window_seconds,
        "windows": window_series(times, lengths, window_seconds),
        "limitations": limitations,
        "unavailable_metrics": unavailable,
        "_times": times,
        "_lengths": lengths,
    }


def strip_private(result):
    return {key: value for key, value in result.items() if not key.startswith("_")}
