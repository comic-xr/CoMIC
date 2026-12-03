import socket
import struct
from dataclasses import dataclass, field
from pathlib import Path

from src.common.errors import InvalidCaptureError, MissingDependencyError

PCAP_MAGICS = {
    b"\xd4\xc3\xb2\xa1": ("<", 1e-6),
    b"\xa1\xb2\xc3\xd4": (">", 1e-6),
    b"\x4d\x3c\xb2\xa1": ("<", 1e-9),
    b"\xa1\xb2\x3c\x4d": (">", 1e-9),
}
PCAPNG_MAGIC = b"\x0a\x0d\x0d\x0a"

LINKTYPE_NULL = 0
LINKTYPE_ETHERNET = 1
LINKTYPE_RAW_VALUES = (12, 14, 101, 228, 229)
LINKTYPE_LINUX_SLL = 113


@dataclass
class PacketRecord:
    time: float
    length: int
    protocol: str
    src: str = ""
    dst: str = ""
    sport: int = 0
    dport: int = 0
    payload_length: int = 0
    payload_prefix: bytes = b""


@dataclass
class CaptureData:
    path: str
    file_format: str
    linktype: int
    length_basis: str
    packets: list = field(default_factory=list)
    truncated: bool = False
    notes: list = field(default_factory=list)


def import_dpkt():
    try:
        import dpkt
    except ImportError as error:
        raise MissingDependencyError(
            "The 'dpkt' package is required to read captures. Activate the virtual environment "
            "and run: pip install -r requirements.txt ({})".format(error)
        )
    return dpkt


def detect_capture_format(path):
    path = Path(path)
    if not path.exists():
        raise InvalidCaptureError("Capture file not found: {}".format(path))
    if not path.is_file():
        raise InvalidCaptureError("Capture path is not a file: {}".format(path))
    size = path.stat().st_size
    if size == 0:
        raise InvalidCaptureError("Capture file is empty: {}".format(path))
    with open(path, "rb") as handle:
        magic = handle.read(4)
    if magic in PCAP_MAGICS:
        return "pcap"
    if magic == PCAPNG_MAGIC:
        return "pcapng"
    raise InvalidCaptureError(
        "File is not a PCAP or PCAPNG capture (unrecognised header bytes): {}. Capture with "
        "'tcpdump -w file.pcap' or Wireshark and try again.".format(path)
    )


def decode_ip_packet(dpkt, ip, record_time, length):
    if isinstance(ip, dpkt.ip.IP):
        family = socket.AF_INET
        fragment_offset = ip.offset
    elif isinstance(ip, dpkt.ip6.IP6):
        family = socket.AF_INET6
        fragment_offset = 0
    else:
        return PacketRecord(time=record_time, length=length, protocol="OTHER")
    src = socket.inet_ntop(family, ip.src)
    dst = socket.inet_ntop(family, ip.dst)
    transport = ip.data
    if fragment_offset:
        return PacketRecord(record_time, length, "IP_FRAGMENT", src, dst)
    if isinstance(transport, dpkt.udp.UDP):
        payload = bytes(transport.data)
        return PacketRecord(
            record_time, length, "UDP", src, dst, transport.sport, transport.dport, len(payload), payload[:16]
        )
    if isinstance(transport, dpkt.tcp.TCP):
        payload = bytes(transport.data)
        return PacketRecord(record_time, length, "TCP", src, dst, transport.sport, transport.dport, len(payload))
    return PacketRecord(record_time, length, "IP_OTHER", src, dst)


def decode_packet(dpkt, record_time, length, data, linktype):
    try:
        if linktype == LINKTYPE_ETHERNET:
            ip = dpkt.ethernet.Ethernet(data).data
        elif linktype == LINKTYPE_NULL:
            family = int.from_bytes(data[:4], "little")
            body = data[4:]
            ip = dpkt.ip.IP(body) if family == socket.AF_INET else dpkt.ip6.IP6(body)
        elif linktype in LINKTYPE_RAW_VALUES:
            ip = dpkt.ip.IP(data) if (data[0] >> 4) == 4 else dpkt.ip6.IP6(data)
        elif linktype == LINKTYPE_LINUX_SLL:
            ip = dpkt.sll.SLL(data).data
        else:
            return PacketRecord(record_time, length, "UNSUPPORTED_LINKTYPE")
        return decode_ip_packet(dpkt, ip, record_time, length)
    except (dpkt.UnpackError, struct.error, ValueError, IndexError, AttributeError):
        return PacketRecord(record_time, length, "UNPARSEABLE")


def read_classic_pcap(path, dpkt):
    capture = CaptureData(str(path), "pcap", 0, "original_wire_length")
    with open(path, "rb") as handle:
        header = handle.read(24)
        if len(header) < 24:
            raise InvalidCaptureError("PCAP file header is truncated: {}".format(path))
        endian, scale = PCAP_MAGICS[header[:4]]
        capture.linktype = struct.unpack(endian + "I", header[20:24])[0] & 0x0FFFFFFF
        record_header = struct.Struct(endian + "IIII")
        while True:
            raw = handle.read(16)
            if not raw:
                break
            if len(raw) < 16:
                capture.truncated = True
                break
            seconds, fraction, included, original = record_header.unpack(raw)
            data = handle.read(included)
            if len(data) < included:
                capture.truncated = True
                break
            capture.packets.append(
                decode_packet(dpkt, seconds + fraction * scale, original, data, capture.linktype)
            )
    return capture


def read_pcapng(path, dpkt):
    capture = CaptureData(str(path), "pcapng", 0, "captured_length")
    capture.notes.append(
        "PCAPNG packet sizes use the captured length. If the capture used a short snap length, "
        "byte counts underestimate the on-wire size."
    )
    with open(path, "rb") as handle:
        try:
            reader = dpkt.pcapng.Reader(handle)
        except (ValueError, dpkt.UnpackError, dpkt.NeedData) as error:
            raise InvalidCaptureError("Could not read PCAPNG file {}: {}".format(path, error))
        capture.linktype = reader.datalink()
        try:
            for stamp, data in reader:
                capture.packets.append(decode_packet(dpkt, stamp, len(data), data, capture.linktype))
        except (ValueError, dpkt.UnpackError, dpkt.NeedData, struct.error):
            capture.truncated = True
    capture.notes.append(
        "Only the link type of the first PCAPNG interface is used for decoding. Captures that "
        "mix interface types may be partly undecodable."
    )
    return capture


def read_capture(path):
    path = Path(path)
    file_format = detect_capture_format(path)
    dpkt = import_dpkt()
    capture = read_classic_pcap(path, dpkt) if file_format == "pcap" else read_pcapng(path, dpkt)
    if capture.truncated:
        capture.notes.append("The capture file ends mid-record; the final partial packet was ignored.")
    if not capture.packets:
        raise InvalidCaptureError("Capture contains no readable packets: {}".format(path))
    return capture
