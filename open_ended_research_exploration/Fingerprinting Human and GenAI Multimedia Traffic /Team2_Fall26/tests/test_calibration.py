import csv
import json

import numpy as np
import pytest

from src.calibration.generator import (
    chirp_waveform,
    frame_timestamps_ms,
    generate_calibration_clip,
    marker_frame_indices,
)
from src.calibration.validator import (
    decode_frame_id,
    detect_chirp_onsets,
    read_wav,
    validate_calibration,
)
from src.calibration.generator import encode_barcode_bits, BARCODE_BITS
from src.common.errors import ValidationInputError


@pytest.fixture(scope="module")
def clips(tmp_path_factory, base_config):
    folder = tmp_path_factory.mktemp("e1")
    made = {}
    for fps in (10, 15, 30):
        path, manifest = generate_calibration_clip(base_config, fps, folder, duration_seconds=3)
        made[fps] = (path, manifest)
    return made


@pytest.mark.parametrize("fps,interval", [(10, 100.0), (15, 1000 / 15), (30, 1000 / 30)])
def test_frame_count_and_nominal_interval(clips, fps, interval):
    _, manifest = clips[fps]
    assert manifest["expected_frame_count"] == fps * 3
    assert manifest["nominal_frame_interval_ms"] == pytest.approx(interval)
    stamps = frame_timestamps_ms(fps, fps * 3)
    assert len(stamps) == fps * 3
    assert np.diff(stamps) == pytest.approx(interval, abs=1e-5)


@pytest.mark.parametrize("fps", [10, 15, 30])
def test_timestamps_strictly_increasing(clips, fps):
    _, manifest = clips[fps]
    with open(manifest["files"]["timestamps_csv"]) as handle:
        stamps = [float(row["timestamp_ms"]) for row in csv.DictReader(handle)]
    assert all(b > a for a, b in zip(stamps, stamps[1:]))


@pytest.mark.parametrize("fps", [10, 15, 30])
def test_markers_once_per_second(clips, fps):
    _, manifest = clips[fps]
    assert manifest["flash"]["start_frames"] == [0, fps, 2 * fps]
    assert manifest["chirp"]["start_frames"] == manifest["flash"]["start_frames"]
    assert manifest["chirp"]["start_times_s"] == pytest.approx([0.0, 1.0, 2.0])


@pytest.mark.parametrize("fps", [10, 15, 30])
def test_full_validation_passes(clips, fps):
    path, _ = clips[fps]
    report = validate_calibration(path)
    failed = [c for c in report["checks"] if c["status"] == "fail"]
    assert not failed
    assert report["status"] in ("pass", "pass_with_warnings")
    names = {c["name"] for c in report["checks"]}
    assert {"frame_identifier_decoded_from_pixels", "flash_frames_detected_in_video", "audio_chirp_detection"} <= names


def test_validator_detects_wrong_frame_count(clips, tmp_path):
    path, manifest = clips[10]
    data = json.loads(path.read_text())
    data["expected_frame_count"] += 1
    broken = tmp_path / "broken_manifest.json"
    broken.write_text(json.dumps(data))
    report = validate_calibration(broken, decode_video=False, check_audio_markers=False)
    assert report["status"] == "fail"
    assert any(c["name"] == "timestamp_row_count" and c["status"] == "fail" for c in report["checks"])


def test_validator_detects_out_of_order_timestamps(clips, tmp_path):
    path, manifest = clips[10]
    rows = open(manifest["files"]["timestamps_csv"]).read().splitlines()
    rows[3], rows[4] = rows[4], rows[3]
    swapped = tmp_path / "swapped.csv"
    swapped.write_text("\n".join(rows) + "\n")
    data = json.loads(path.read_text())
    data["files"]["timestamps_csv"] = str(swapped)
    broken = tmp_path / "m.json"
    broken.write_text(json.dumps(data))
    report = validate_calibration(broken, decode_video=False, check_audio_markers=False)
    failing = {c["name"] for c in report["checks"] if c["status"] == "fail"}
    assert "timestamp_strictly_increasing" in failing
    assert "source_frame_cadence" in failing


def test_validator_detects_cadence_deviation(clips, tmp_path):
    path, manifest = clips[10]
    rows = open(manifest["files"]["timestamps_csv"]).read().splitlines()
    parts = rows[5].split(",")
    parts[1] = "{:.6f}".format(float(parts[1]) + 7.0)
    rows[5] = ",".join(parts)
    altered = tmp_path / "altered.csv"
    altered.write_text("\n".join(rows) + "\n")
    data = json.loads(path.read_text())
    data["files"]["timestamps_csv"] = str(altered)
    broken = tmp_path / "m.json"
    broken.write_text(json.dumps(data))
    report = validate_calibration(broken, decode_video=False, check_audio_markers=False)
    cadence = [c for c in report["checks"] if c["name"] == "source_frame_cadence"][0]
    assert cadence["status"] == "fail"
    assert cadence["deviation"] == pytest.approx(7.0, abs=0.01)


def test_missing_audio_gives_warning_not_failure(clips, tmp_path):
    path, _ = clips[10]
    data = json.loads(path.read_text())
    data["files"]["audio"] = str(tmp_path / "missing.wav")
    altered = tmp_path / "m.json"
    altered.write_text(json.dumps(data))
    report = validate_calibration(altered, decode_video=False)
    assert report["status"] == "pass_with_warnings"
    assert any("Audio file missing" in w for w in report["warnings"])


def test_missing_timestamps_file_raises(clips, tmp_path):
    path, _ = clips[10]
    data = json.loads(path.read_text())
    data["files"]["timestamps_csv"] = str(tmp_path / "missing.csv")
    altered = tmp_path / "m.json"
    altered.write_text(json.dumps(data))
    with pytest.raises(ValidationInputError):
        validate_calibration(altered)


def test_chirp_detection_finds_shifted_audio(clips):
    path, manifest = clips[10]
    audio, rate = read_wav(manifest["files"]["audio"])
    shifted = np.concatenate([np.zeros(int(0.05 * rate)), audio])
    detections = detect_chirp_onsets(shifted, rate, manifest)
    deviations = [(d["measured_s"] - d["expected_s"]) * 1000 for d in detections]
    assert deviations == pytest.approx([50.0] * 3, abs=1.0)


def test_chirp_not_found_in_silence(clips):
    _, manifest = clips[10]
    detections = detect_chirp_onsets(np.zeros(48000 * 3), 48000, manifest)
    assert all(d["measured_s"] is None for d in detections)


def test_marker_indices_for_fractional_intervals():
    assert marker_frame_indices(15, 45, 1.0) == [0, 15, 30]


def test_barcode_roundtrip():
    from src.calibration.generator import render_frame, import_cv2

    cv2 = import_cv2()
    for index in (0, 1, 255, 12345, 2 ** BARCODE_BITS - 1):
        frame = render_frame(cv2, index, 30, 640, 360, False, 0.0)
        assert decode_frame_id(frame) == index
    assert len(encode_barcode_bits(5)) == BARCODE_BITS


def test_chirp_waveform_length():
    assert len(chirp_waveform(48000, 0.1, 1000, 4000)) == 4800
