import os

import numpy as np
import pytest

from src.analysis.synthetic import generate_packets, write_synthetic_pcap
from src.common.errors import InvalidCaptureError, MissingDependencyError, ProjectError
from src.network.analyzer import analyze_capture
from src.network.metrics import epoch_rate_summary, interarrival_summary, window_series
from src.network.pcap_reader import detect_capture_format, read_capture
from src.network.rtp import parse_rtp_header


def make_capture(tmp_path, name="synthetic_case.pcap", pcapng=False, **kwargs):
    packets = generate_packets(kwargs.pop("duration", 10), kwargs.pop("mbps", 1.0), **kwargs)
    return write_synthetic_pcap(tmp_path / name, packets, use_pcapng=pcapng), packets


def test_window_rates_with_explicit_synthetic_fixture():
    times = [0.0, 0.5, 1.0, 1.5, 1.9, 2.5]
    lengths = [100, 100, 200, 200, 200, 50]
    windows = window_series(times, lengths, 1.0, start=0.0, end=3.0)
    assert [w["packets"] for w in windows] == [2, 3, 1]
    assert [w["bytes"] for w in windows] == [200, 600, 50]
    assert windows[0]["packets_per_second"] == pytest.approx(2.0)
    assert windows[1]["bits_per_second"] == pytest.approx(4800.0)
    assert not any(w["partial"] for w in windows)


def test_partial_final_window_is_flagged_and_uses_its_width():
    windows = window_series([0.0, 1.2], [100, 100], 1.0, start=0.0, end=1.5)
    assert windows[-1]["partial"]
    assert windows[-1]["width_s"] == pytest.approx(0.5)
    assert windows[-1]["bits_per_second"] == pytest.approx(800 / 0.5)


def test_interarrival_summary_and_gaps():
    summary = interarrival_summary([0.0, 0.01, 0.02, 0.5], 200.0)
    assert summary["gaps_over_threshold"] == 1
    assert summary["max"] == pytest.approx(480.0)
    assert not interarrival_summary([1.0], 200.0)["available"]


def test_epoch_rate_summary_matches_synthetic_known_rates():
    times = np.concatenate([np.linspace(0, 9.99, 100), np.linspace(10, 19.99, 50)])
    lengths = np.full(times.size, 1000.0)
    epochs = [{"index": 0, "start_s": 0, "end_s": 10, "target_bandwidth_mbps": 1.0}, {"index": 1, "start_s": 10, "end_s": 20, "target_bandwidth_mbps": 0.5}]
    summary = epoch_rate_summary(times, lengths, epochs, 1.0)
    assert summary[0]["mean_bits_per_second"] == pytest.approx(100 * 8000 / 10)
    assert summary[1]["mean_bits_per_second"] == pytest.approx(50 * 8000 / 10)
    assert all(s["capture_covers_epoch"] for s in summary)


@pytest.mark.parametrize("pcapng", [False, True])
def test_analysis_of_synthetic_capture_both_formats(tmp_path, pcapng):
    path, packets = make_capture(tmp_path, "synthetic_x.pcapng" if pcapng else "synthetic_x.pcap", pcapng=pcapng)
    assert detect_capture_format(path) == ("pcapng" if pcapng else "pcap")
    result = analyze_capture(path, 1.0)
    assert result["synthetic"]
    assert result["capture"]["packets"] == len(packets)
    assert result["capture"]["mean_bits_per_second"] / 1e6 == pytest.approx(1.0, rel=0.1)
    assert result["rtp"]["identified"]
    assert result["flows"]["total_udp_tcp_flows"] == 1


def test_rtp_timestamp_cadence_from_synthetic_30fps(tmp_path):
    path, _ = make_capture(tmp_path, fps=30)
    result = analyze_capture(path, 1.0, rtp_clock_hz=90000)
    stream = list(result["rtp"]["flows"][0]["ssrc_streams"].values())[0]
    cadence = stream["timestamp_cadence"]
    assert cadence["timestamp_delta_ticks"]["median"] == pytest.approx(3000)
    assert cadence["implied_timestamp_rate_per_second"] == pytest.approx(30.0)
    assert cadence["distinct_timestamps"] == 300


def test_rtp_clock_unavailable_without_clock_rate(tmp_path):
    path, _ = make_capture(tmp_path)
    result = analyze_capture(path, 1.0)
    stream = list(result["rtp"]["flows"][0]["ssrc_streams"].values())[0]
    assert stream["timestamp_cadence"]["timestamp_delta_ms"] is None
    assert any("milliseconds" in item for item in result["unavailable_metrics"])


def test_sequence_gaps_reported_as_apparent_not_loss(tmp_path):
    path, _ = make_capture(tmp_path, drop_every=50)
    result = analyze_capture(path, 1.0)
    stream = list(result["rtp"]["flows"][0]["ssrc_streams"].values())[0]
    assert stream["sequence"]["apparent_missing"] > 0
    assert "not a packet-loss measurement" in stream["sequence"]["interpretation"]
    assert any("not definitive packet loss" in item for item in result["limitations"])


def test_reordering_is_counted(tmp_path):
    path, _ = make_capture(tmp_path, reorder_pair_at=20)
    result = analyze_capture(path, 1.0)
    stream = list(result["rtp"]["flows"][0]["ssrc_streams"].values())[0]
    assert stream["sequence"]["reordered_arrivals"] == 1


def test_random_udp_is_not_identified_as_rtp(tmp_path):
    from src.analysis.synthetic import build_udp_frame
    from src.network.pcap_reader import import_dpkt

    dpkt = import_dpkt()
    rng = np.random.default_rng(1)
    path = tmp_path / "synthetic_random.pcap"
    with open(path, "wb") as handle:
        writer = dpkt.pcap.Writer(handle)
        for index in range(200):
            payload = bytes(rng.integers(0, 256, size=200, dtype=np.uint8))
            writer.writepkt(build_udp_frame(dpkt, payload, "10.0.0.1", "10.0.0.2", 1, 2), ts=100.0 + index * 0.01)
    result = analyze_capture(path, 1.0)
    assert not result["rtp"]["identified"]
    assert "RTP sequence numbers, RTP timestamps and RTP timestamp cadence" in result["unavailable_metrics"]
    assert "unavailable" in result["rtp"]["status"] or "could not" in result["rtp"]["status"]


def test_rtcp_header_is_recognised():
    prefix = bytes([0x80, 200, 0, 6]) + (0xDEADBEEF).to_bytes(4, "big") + bytes(8)
    parsed = parse_rtp_header(prefix, 28)
    assert parsed["kind"] == "rtcp" and parsed["rtcp_type"] == "SR"
    assert parse_rtp_header(bytes([0x40]) + bytes(15), 16) is None


def test_ip_filter_and_empty_result(tmp_path):
    path, _ = make_capture(tmp_path)
    assert analyze_capture(path, 1.0, ip_filter="10.0.0.1")["capture"]["packets"] > 0
    with pytest.raises(ProjectError, match="No packets remain"):
        analyze_capture(path, 1.0, ip_filter="192.168.9.9")
    with pytest.raises(ProjectError, match="valid IP"):
        analyze_capture(path, 1.0, ip_filter="not-an-ip")


def test_missing_capture_file(tmp_path):
    with pytest.raises(InvalidCaptureError, match="not found"):
        read_capture(tmp_path / "none.pcap")


def test_empty_capture_file(tmp_path):
    path = tmp_path / "empty.pcap"
    path.write_bytes(b"")
    with pytest.raises(InvalidCaptureError, match="empty"):
        read_capture(path)


def test_non_capture_file(tmp_path):
    path = tmp_path / "notes.pcap"
    path.write_text("this is just text, not a capture")
    with pytest.raises(InvalidCaptureError, match="not a PCAP or PCAPNG"):
        read_capture(path)


def test_header_only_capture_has_no_packets(tmp_path):
    path, _ = make_capture(tmp_path)
    header_only = tmp_path / "header_only.pcap"
    header_only.write_bytes(path.read_bytes()[:24])
    with pytest.raises(InvalidCaptureError, match="no readable packets"):
        read_capture(header_only)


def test_truncated_capture_is_flagged(tmp_path):
    path, _ = make_capture(tmp_path)
    data = path.read_bytes()
    cut = tmp_path / "cut.pcap"
    cut.write_bytes(data[: len(data) - 30])
    result = analyze_capture(cut, 1.0)
    assert any("truncated" in item for item in result["limitations"])


def test_missing_dpkt_gives_helpful_error(tmp_path, monkeypatch):
    path, _ = make_capture(tmp_path)
    monkeypatch.setitem(__import__("sys").modules, "dpkt", None)
    with pytest.raises(MissingDependencyError, match="pip install -r requirements.txt"):
        read_capture(path)


def test_missing_opencv_gives_helpful_error(monkeypatch, config, tmp_path):
    from src.calibration.generator import generate_calibration_clip

    monkeypatch.setitem(__import__("sys").modules, "cv2", None)
    with pytest.raises(MissingDependencyError, match="pip install -r requirements.txt"):
        generate_calibration_clip(config, 10, tmp_path, 1)


def test_unlabelled_capture_is_not_marked_synthetic(tmp_path):
    path, _ = make_capture(tmp_path, "real_looking.pcap")
    os.remove(str(path) + ".synthetic.json")
    assert analyze_capture(path, 1.0)["synthetic"] is None


def dip_timeline(after_rate_pps, restricted_pps=20):
    times = np.concatenate([np.arange(0, 60, 0.01), np.arange(60, 125, 1.0 / restricted_pps), np.arange(125, 300, 1.0 / after_rate_pps)])
    lengths = np.full(times.size, 1000.0)
    epochs = [
        {"index": 0, "start_s": 0.0, "end_s": 60.0, "target_bandwidth_mbps": None},
        {"index": 1, "start_s": 60.0, "end_s": 120.0, "target_bandwidth_mbps": 0.5},
        {"index": 2, "start_s": 120.0, "end_s": 300.0, "target_bandwidth_mbps": None},
    ]
    return times, lengths, epochs


RECOVERY_SETTINGS = {"stable_window_seconds": 30, "recovery_fraction": 0.8, "sustain_windows": 5}


def test_recovery_time_found_after_restriction():
    from src.network.metrics import recovery_summary

    times, lengths, epochs = dip_timeline(after_rate_pps=100)
    summary = recovery_summary(times, lengths, epochs, 1.0, RECOVERY_SETTINGS)
    assert len(summary) == 1
    entry = summary[0]
    assert entry["restricted_epoch_index"] == 1
    assert entry["reference_bits_per_second"] == pytest.approx(800_000, rel=0.01)
    assert entry["restricted_bits_per_second"] == pytest.approx(160_000, rel=0.01)
    assert entry["threshold_bits_per_second"] == pytest.approx(640_000, rel=0.01)
    assert entry["time_to_first_window_s"] == pytest.approx(6.0)
    assert entry["time_to_sustained_s"] == pytest.approx(6.0)
    assert entry["recovery_reached"] is True
    assert entry["observation_window_s"] == pytest.approx(180.0)


def test_recovery_not_reached_is_reported_as_none():
    from src.network.metrics import recovery_summary

    times, lengths, epochs = dip_timeline(after_rate_pps=50)
    entry = recovery_summary(times, lengths, epochs, 1.0, RECOVERY_SETTINGS)[0]
    assert entry["time_to_first_window_s"] is None
    assert entry["time_to_sustained_s"] is None
    assert entry["recovery_reached"] is False
    assert entry["capture_end_offset_s"] == pytest.approx(180.0, abs=0.1)


def test_recovery_sustained_ignores_a_single_spike():
    from src.network.metrics import recovery_summary

    times, lengths, epochs = dip_timeline(after_rate_pps=50)
    spike = np.arange(130.0, 131.0, 0.01)
    times = np.sort(np.concatenate([times, spike]))
    lengths = np.full(times.size, 1000.0)
    entry = recovery_summary(times, lengths, epochs, 1.0, RECOVERY_SETTINGS)[0]
    assert entry["time_to_first_window_s"] == pytest.approx(11.0)
    assert entry["time_to_sustained_s"] is None
    assert entry["recovery_reached"] is False


def test_recovery_summary_handles_two_restriction_periods():
    from src.network.metrics import recovery_summary

    times = np.arange(0, 300, 0.01)
    lengths = np.full(times.size, 1000.0)
    epochs = [
        {"index": 0, "start_s": 0.0, "end_s": 60.0, "target_bandwidth_mbps": None},
        {"index": 1, "start_s": 60.0, "end_s": 90.0, "target_bandwidth_mbps": 0.5},
        {"index": 2, "start_s": 90.0, "end_s": 120.0, "target_bandwidth_mbps": None},
        {"index": 3, "start_s": 120.0, "end_s": 150.0, "target_bandwidth_mbps": 0.5},
        {"index": 4, "start_s": 150.0, "end_s": 300.0, "target_bandwidth_mbps": None},
    ]
    summary = recovery_summary(times, lengths, epochs, 1.0, RECOVERY_SETTINGS)
    assert [e["restricted_epoch_index"] for e in summary] == [1, 3]
    assert summary[1]["reference_epoch_index"] == 2
    assert summary[1]["reference_window_s"] == pytest.approx(30.0)
    assert all(e["recovery_reached"] for e in summary)
