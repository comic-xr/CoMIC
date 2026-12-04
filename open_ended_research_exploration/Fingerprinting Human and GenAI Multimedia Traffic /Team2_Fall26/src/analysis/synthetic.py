import socket
import struct
from pathlib import Path

import numpy as np

from src.common.caveats import SYNTHETIC_CAVEAT
from src.common.fsutil import write_json
from src.network.pcap_reader import import_dpkt

SYNTHETIC_START_EPOCH_S = 1_700_000_000.0
MAX_PAYLOAD_BYTES = 1100


def build_udp_frame(dpkt, payload, src, dst, sport, dport):
    udp = dpkt.udp.UDP(sport=sport, dport=dport, data=payload)
    udp.ulen = len(udp)
    ip = dpkt.ip.IP(src=socket.inet_aton(src), dst=socket.inet_aton(dst), p=dpkt.ip.IP_PROTO_UDP, data=udp)
    ip.len = len(ip)
    ethernet = dpkt.ethernet.Ethernet(
        src=b"\x02\x00\x00\x00\x00\x01", dst=b"\x02\x00\x00\x00\x00\x02", type=dpkt.ethernet.ETH_TYPE_IP, data=ip
    )
    return bytes(ethernet)


def rtp_packet(sequence, timestamp, ssrc, payload_type, marker, payload_size):
    first = 0x80
    second = (0x80 if marker else 0) | payload_type
    header = struct.pack("!BBHII", first, second, sequence & 0xFFFF, timestamp & 0xFFFFFFFF, ssrc)
    return header + bytes(payload_size)


def synthetic_schedule(duration_seconds, caps_mbps_by_second, nominal_mbps, fps):
    frame_count = int(duration_seconds * fps)
    schedule = []
    for frame in range(frame_count):
        second = int(frame / fps)
        cap = caps_mbps_by_second(second) if caps_mbps_by_second else None
        mbps = nominal_mbps if cap is None else min(nominal_mbps, cap * 0.9)
        schedule.append((frame / fps, mbps * 1e6 / 8 / fps))
    return schedule


def generate_packets(
    duration_seconds,
    nominal_mbps,
    fps=30,
    caps_mbps_by_second=None,
    seed=1,
    drop_every=0,
    reorder_pair_at=None,
    clock_hz=90000,
    ssrc=0x1234ABCD,
):
    rng = np.random.default_rng(seed)
    packets = []
    sequence = 1000
    for frame, (offset, frame_bytes) in enumerate(synthetic_schedule(duration_seconds, caps_mbps_by_second, nominal_mbps, fps)):
        size = max(int(frame_bytes * rng.uniform(0.8, 1.2)), 60)
        count = max(1, int(np.ceil(size / MAX_PAYLOAD_BYTES)))
        timestamp = int(frame * clock_hz / fps)
        for part in range(count):
            payload = size // count
            packets.append(
                {
                    "time": SYNTHETIC_START_EPOCH_S + offset + part * 0.0004,
                    "data": rtp_packet(sequence, timestamp, ssrc, 96, part == count - 1, payload),
                    "sequence": sequence,
                }
            )
            sequence += 1
    if drop_every:
        packets = [p for i, p in enumerate(packets) if (i + 1) % drop_every != 0]
    if reorder_pair_at is not None and reorder_pair_at + 1 < len(packets):
        a, b = packets[reorder_pair_at], packets[reorder_pair_at + 1]
        a["time"], b["time"] = b["time"], a["time"]
        packets[reorder_pair_at], packets[reorder_pair_at + 1] = b, a
    return packets


def write_synthetic_pcap(path, packets, use_pcapng=False):
    dpkt = import_dpkt()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        writer = dpkt.pcapng.Writer(handle) if use_pcapng else dpkt.pcap.Writer(handle)
        for packet in packets:
            frame = build_udp_frame(dpkt, packet["data"], "10.0.0.1", "10.0.0.2", 40000, 50000)
            writer.writepkt(frame, ts=packet["time"])
        writer.close()
    write_json(
        path.with_name(path.name + ".synthetic.json"),
        {"synthetic": True, "note": SYNTHETIC_CAVEAT, "generator": "src.analysis.synthetic"},
    )
    return path


def step_caps(epochs):
    boundaries = []
    elapsed = 0.0
    for epoch in epochs:
        elapsed += epoch["duration_seconds"]
        boundaries.append((elapsed, epoch["bandwidth_mbps"]))

    def lookup(second):
        for end, mbps in boundaries:
            if second < end:
                return mbps
        return boundaries[-1][1]

    return lookup


def write_synthetic_profile_capture(path, profile, nominal_mbps, seed, use_pcapng=False):
    duration = sum(e["duration_seconds"] for e in profile["epochs"])
    packets = generate_packets(
        duration, nominal_mbps, caps_mbps_by_second=step_caps(profile["epochs"]), seed=seed
    )
    return write_synthetic_pcap(path, packets, use_pcapng)
