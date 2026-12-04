from collections import defaultdict

import numpy as np

RTCP_TYPES = {
    200: "SR",
    201: "RR",
    202: "SDES",
    203: "BYE",
    204: "APP",
    205: "RTPFB",
    206: "PSFB",
    207: "XR",
}
MIN_RTP_PACKETS_PER_FLOW = 20
MIN_VERSION_FRACTION = 0.9
MIN_DOMINANT_SSRC_FRACTION = 0.8
MIN_SEQUENCE_CONTINUITY = 0.8


def parse_rtp_header(prefix, payload_length):
    if payload_length < 12 or len(prefix) < 12:
        return None
    if prefix[0] >> 6 != 2:
        return None
    second = prefix[1]
    if second in RTCP_TYPES:
        return {
            "kind": "rtcp",
            "rtcp_type": RTCP_TYPES[second],
            "ssrc": int.from_bytes(prefix[4:8], "big"),
        }
    return {
        "kind": "rtp",
        "marker": bool(second & 0x80),
        "payload_type": second & 0x7F,
        "sequence": int.from_bytes(prefix[2:4], "big"),
        "timestamp": int.from_bytes(prefix[4:8], "big"),
        "ssrc": int.from_bytes(prefix[8:12], "big"),
    }


def flow_key(packet):
    return (packet.protocol, packet.src, packet.sport, packet.dst, packet.dport)


def unwrap(values, modulus):
    unwrapped = []
    offset = 0
    previous = None
    for value in values:
        if previous is not None:
            delta = value - previous
            if delta < -modulus // 2:
                offset += modulus
            elif delta > modulus // 2:
                offset -= modulus
        unwrapped.append(value + offset)
        previous = value
    return unwrapped


def describe(values):
    if len(values) == 0:
        return None
    array = np.asarray(values, dtype=float)
    return {
        "min": float(array.min()),
        "mean": float(array.mean()),
        "median": float(np.median(array)),
        "p95": float(np.percentile(array, 95)),
        "max": float(array.max()),
    }


def classify_flow(entries):
    total = len(entries)
    headers = [e["header"] for e in entries if e["header"] is not None]
    rtp = [h for h in headers if h["kind"] == "rtp"]
    result = {"likely_rtp": False, "reason": ""}
    if total < MIN_RTP_PACKETS_PER_FLOW:
        result["reason"] = "fewer than {} UDP packets in flow".format(MIN_RTP_PACKETS_PER_FLOW)
        return result
    if len(headers) / total < MIN_VERSION_FRACTION:
        result["reason"] = "most payloads do not start with an RTP version 2 header"
        return result
    if len(rtp) < MIN_RTP_PACKETS_PER_FLOW:
        result["reason"] = "too few non-RTCP packets with RTP-like headers"
        return result
    counts = defaultdict(int)
    for header in rtp:
        counts[header["ssrc"]] += 1
    if max(counts.values()) / len(rtp) < MIN_DOMINANT_SSRC_FRACTION and len(counts) > 8:
        result["reason"] = "SSRC values look random rather than stable"
        return result
    steady = 0
    comparisons = 0
    last_by_ssrc = {}
    for header in rtp:
        previous = last_by_ssrc.get(header["ssrc"])
        if previous is not None:
            comparisons += 1
            if 0 < (header["sequence"] - previous) % 65536 <= 100:
                steady += 1
        last_by_ssrc[header["ssrc"]] = header["sequence"]
    if comparisons == 0 or steady / comparisons < MIN_SEQUENCE_CONTINUITY:
        result["reason"] = "sequence numbers are not mostly increasing within an SSRC"
        return result
    result["likely_rtp"] = True
    result["reason"] = "RTP version 2 headers with stable SSRC and increasing sequence numbers"
    return result


def analyze_ssrc_stream(entries, clock_hz):
    sequences = [e["header"]["sequence"] for e in entries]
    extended = unwrap(sequences, 65536)
    unique = len(set(extended))
    first, last = extended[0], extended[-1]
    span = max(extended) - min(extended) + 1
    reordered = sum(1 for a, b in zip(extended, extended[1:]) if b < a)
    duplicates = len(extended) - unique
    missing = span - unique
    timestamps = unwrap([e["header"]["timestamp"] for e in entries], 2 ** 32)
    seen = {}
    for entry, stamp in zip(entries, timestamps):
        if stamp not in seen:
            seen[stamp] = {"first_arrival": entry["time"], "packets": 0, "bytes": 0}
        seen[stamp]["packets"] += 1
        seen[stamp]["bytes"] += entry["length"]
    ordered_stamps = list(seen.keys())
    tick_deltas = [b - a for a, b in zip(ordered_stamps, ordered_stamps[1:])]
    forward_deltas = [d for d in tick_deltas if d > 0]
    arrivals = [seen[s]["first_arrival"] for s in ordered_stamps]
    arrival_deltas_ms = [(b - a) * 1000.0 for a, b in zip(arrivals, arrivals[1:])]
    per_stamp_packets = [v["packets"] for v in seen.values()]
    per_stamp_bytes = [v["bytes"] for v in seen.values()]
    cadence = {
        "distinct_timestamps": len(ordered_stamps),
        "timestamp_delta_ticks": describe(forward_deltas),
        "non_forward_timestamp_steps": len(tick_deltas) - len(forward_deltas),
        "packets_per_timestamp": describe(per_stamp_packets),
        "bytes_per_timestamp": describe(per_stamp_bytes),
        "arrival_interval_between_timestamps_ms": describe(arrival_deltas_ms),
        "clock_rate_hz": clock_hz,
        "timestamp_delta_ms": None,
        "implied_timestamp_rate_per_second": None,
    }
    if clock_hz and forward_deltas:
        median = float(np.median(forward_deltas))
        cadence["timestamp_delta_ms"] = describe([d * 1000.0 / clock_hz for d in forward_deltas])
        cadence["implied_timestamp_rate_per_second"] = clock_hz / median if median > 0 else None
    return {
        "packets": len(entries),
        "payload_types": sorted({e["header"]["payload_type"] for e in entries}),
        "sequence": {
            "first": first % 65536,
            "last": last % 65536,
            "unique_received": unique,
            "span": span,
            "apparent_missing": missing,
            "reordered_arrivals": reordered,
            "duplicates": duplicates,
            "interpretation": (
                "Apparent gaps in sequence numbers only. This is not a packet-loss measurement."
            ),
        },
        "timestamp_cadence": cadence,
    }


def analyze_rtp(packets, clock_hz=None):
    per_flow = defaultdict(list)
    for packet in packets:
        if packet.protocol != "UDP":
            continue
        per_flow[flow_key(packet)].append(
            {
                "time": packet.time,
                "length": packet.length,
                "header": parse_rtp_header(packet.payload_prefix, packet.payload_length),
            }
        )
    flows = []
    rtcp_packets = 0
    for key, entries in per_flow.items():
        verdict = classify_flow(entries)
        entry = {
            "flow": "{}:{} -> {}:{}".format(key[1], key[2], key[3], key[4]),
            "udp_packets": len(entries),
            "likely_rtp": verdict["likely_rtp"],
            "classification_reason": verdict["reason"],
        }
        if verdict["likely_rtp"]:
            rtcp = [e for e in entries if e["header"] and e["header"]["kind"] == "rtcp"]
            rtcp_packets += len(rtcp)
            entry["rtcp_packets"] = len(rtcp)
            entry["rtcp_types"] = sorted({e["header"]["rtcp_type"] for e in rtcp})
            by_ssrc = defaultdict(list)
            for item in entries:
                if item["header"] and item["header"]["kind"] == "rtp":
                    by_ssrc[item["header"]["ssrc"]].append(item)
            entry["ssrc_streams"] = {
                "0x{:08x}".format(ssrc): analyze_ssrc_stream(items, clock_hz)
                for ssrc, items in by_ssrc.items()
                if len(items) >= 2
            }
        flows.append(entry)
    flows.sort(key=lambda f: f["udp_packets"], reverse=True)
    identified = [f for f in flows if f["likely_rtp"]]
    return {
        "identified": bool(identified),
        "flows_examined": len(flows),
        "flows_likely_rtp": len(identified),
        "rtcp_packets_in_likely_rtp_flows": rtcp_packets,
        "flows": flows[:20],
        "status": (
            "RTP-like flows identified (heuristic)."
            if identified
            else "No RTP flows could be identified. Traffic may be encrypted, tunnelled or use a "
            "proprietary protocol, so RTP-based metrics are unavailable."
        ),
    }
