import csv
import wave
from pathlib import Path

import numpy as np

from src.calibration.generator import (
    BARCODE_BITS,
    BARCODE_BLOCK_WIDTH,
    BARCODE_HEIGHT,
    BARCODE_MARGIN,
    BRIGHTNESS_ROW_MARGIN,
    chirp_waveform,
    import_cv2,
)
from src.common.caveats import SOURCE_TIMING_CAVEAT
from src.common.errors import ValidationInputError
from src.common.fsutil import project_root, read_json, utc_iso


def make_check(name, status, expected, measured, deviation, detail=""):
    return {
        "name": name,
        "status": status,
        "expected": expected,
        "measured": measured,
        "deviation": deviation,
        "detail": detail,
    }


def resolve_file(path_text):
    path = Path(path_text)
    return path if path.is_absolute() else project_root() / path


def read_timestamps_csv(path):
    if not path.is_file():
        raise ValidationInputError("Timestamps file not found: {}".format(path))
    rows = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"frame_index", "timestamp_ms", "flash_start", "chirp_start"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValidationInputError(
                "Timestamps file {} is missing columns: {}".format(
                    path, ", ".join(sorted(required - set(reader.fieldnames or [])))
                )
            )
        for row in reader:
            try:
                rows.append(
                    {
                        "frame_index": int(row["frame_index"]),
                        "timestamp_ms": float(row["timestamp_ms"]),
                        "flash_start": int(row["flash_start"]),
                        "chirp_start": int(row["chirp_start"]),
                    }
                )
            except ValueError:
                raise ValidationInputError("Timestamps file {} has a malformed row: {}".format(path, row))
    return rows


def check_frame_count(rows, manifest):
    expected = manifest["expected_frame_count"]
    measured = len(rows)
    status = "pass" if measured == expected else "fail"
    return make_check("timestamp_row_count", status, expected, measured, measured - expected)


def check_index_sequence(rows):
    indices = [row["frame_index"] for row in rows]
    expected = list(range(len(rows)))
    bad = sum(1 for a, b in zip(indices, expected) if a != b)
    return make_check(
        "frame_index_sequence",
        "pass" if bad == 0 else "fail",
        "0..{}".format(len(rows) - 1),
        "{} mismatches".format(bad),
        bad,
    )


def check_timestamp_order(rows):
    stamps = [row["timestamp_ms"] for row in rows]
    violations = sum(1 for a, b in zip(stamps, stamps[1:]) if b <= a)
    return make_check(
        "timestamp_strictly_increasing",
        "pass" if violations == 0 else "fail",
        "0 violations",
        "{} violations".format(violations),
        violations,
    )


def check_nominal_cadence(rows, manifest):
    stamps = np.array([row["timestamp_ms"] for row in rows])
    if len(stamps) < 2:
        return make_check("source_frame_cadence", "unavailable", None, None, None, "Fewer than 2 frames")
    nominal = manifest["nominal_frame_interval_ms"]
    tolerance = manifest["tolerances"]["timestamp_tolerance_ms"]
    intervals = np.diff(stamps)
    worst = float(np.max(np.abs(intervals - nominal)))
    mean_interval = float(np.mean(intervals))
    status = "pass" if worst <= tolerance else "fail"
    return make_check(
        "source_frame_cadence",
        status,
        "{:.4f} ms (tolerance {} ms)".format(nominal, tolerance),
        "mean {:.4f} ms, max abs deviation {:.6f} ms".format(mean_interval, worst),
        round(worst, 6),
        "Generated source timestamps only; not a displayed frame rate.",
    )


def check_marker_intervals(rows, manifest, column, label, expected_interval_s):
    stamps = [row["timestamp_ms"] for row in rows if row[column]]
    if len(stamps) < 2:
        return make_check(label, "unavailable", None, None, None, "Fewer than 2 markers")
    intervals = np.diff(np.array(stamps))
    expected_ms = expected_interval_s * 1000.0
    tolerance = manifest["tolerances"]["marker_interval_tolerance_ms"]
    worst = float(np.max(np.abs(intervals - expected_ms)))
    return make_check(
        label,
        "pass" if worst <= tolerance else "fail",
        "{:.3f} ms (tolerance {} ms)".format(expected_ms, tolerance),
        "{} markers, mean interval {:.3f} ms".format(len(stamps), float(np.mean(intervals))),
        round(worst, 6),
    )


def check_marker_alignment(rows):
    flash = [row["frame_index"] for row in rows if row["flash_start"]]
    chirp = [row["frame_index"] for row in rows if row["chirp_start"]]
    return make_check(
        "flash_and_chirp_alignment_in_source",
        "pass" if flash == chirp else "fail",
        "flash and chirp start on the same frames",
        "{} flash starts, {} chirp starts".format(len(flash), len(chirp)),
        0 if flash == chirp else len(set(flash) ^ set(chirp)),
    )


def decode_frame_id(gray_or_bgr):
    frame = gray_or_bgr
    if frame.ndim == 3:
        frame = frame.mean(axis=2)
    value = 0
    for bit in range(BARCODE_BITS):
        x0 = BARCODE_MARGIN + bit * BARCODE_BLOCK_WIDTH
        block = frame[4 : BARCODE_HEIGHT - 4, x0 + 4 : x0 + BARCODE_BLOCK_WIDTH - 4]
        value = (value << 1) | int(block.mean() > 127.5)
    return value


def frame_is_flash(frame, row_margin=BRIGHTNESS_ROW_MARGIN):
    region = frame[row_margin : frame.shape[0] - row_margin, :, :]
    return float(region.mean()) > 128.0


def inspect_video(video_path, manifest):
    cv2 = import_cv2()
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValidationInputError("OpenCV could not open video file: {}".format(video_path))
    container_fps = float(capture.get(cv2.CAP_PROP_FPS))
    decoded_ids = []
    flash_flags = []
    positions_ms = []
    size = None
    row_margin = manifest["flash"].get("brightness_row_margin_px", BRIGHTNESS_ROW_MARGIN)
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if size is None:
            size = [int(frame.shape[1]), int(frame.shape[0])]
        positions_ms.append(float(capture.get(cv2.CAP_PROP_POS_MSEC)))
        decoded_ids.append(decode_frame_id(frame))
        flash_flags.append(frame_is_flash(frame, row_margin))
    capture.release()
    return {
        "container_fps": container_fps,
        "decoded_ids": decoded_ids,
        "flash_flags": flash_flags,
        "positions_ms": positions_ms,
        "size": size,
    }


def check_video(video_path, manifest):
    checks = []
    warnings = []
    if not video_path.is_file():
        checks.append(make_check("video_file_present", "fail", str(video_path), "missing", None))
        return checks, warnings
    info = inspect_video(video_path, manifest)
    expected_count = manifest["expected_frame_count"]
    decoded = len(info["decoded_ids"])
    checks.append(
        make_check(
            "video_decoded_frame_count",
            "pass" if decoded == expected_count else "fail",
            expected_count,
            decoded,
            decoded - expected_count,
        )
    )
    if info["size"] is not None:
        expected_size = manifest["resolution"]
        checks.append(
            make_check(
                "video_resolution",
                "pass" if info["size"] == expected_size else "fail",
                expected_size,
                info["size"],
                None,
            )
        )
    nominal_fps = manifest["nominal_fps"]
    fps_dev = info["container_fps"] - nominal_fps
    checks.append(
        make_check(
            "container_declared_fps",
            "pass" if abs(fps_dev) < 0.01 else "fail",
            nominal_fps,
            round(info["container_fps"], 4),
            round(fps_dev, 4),
            "Container metadata only; not a displayed frame rate.",
        )
    )
    id_mismatch = sum(1 for index, value in enumerate(info["decoded_ids"]) if value != index)
    checks.append(
        make_check(
            "frame_identifier_decoded_from_pixels",
            "pass" if id_mismatch == 0 and decoded > 0 else "fail",
            "decoded id equals decode order",
            "{} mismatches of {}".format(id_mismatch, decoded),
            id_mismatch,
        )
    )
    expected_flash = set(manifest["flash"]["active_frames"])
    measured_flash = {i for i, flag in enumerate(info["flash_flags"]) if flag}
    flash_diff = len(expected_flash ^ measured_flash)
    checks.append(
        make_check(
            "flash_frames_detected_in_video",
            "pass" if flash_diff == 0 else "fail",
            "{} flash frames".format(len(expected_flash)),
            "{} flash frames".format(len(measured_flash)),
            flash_diff,
        )
    )
    positions = np.array(info["positions_ms"])
    if len(positions) >= 2 and float(positions.max()) > 0.0:
        intervals = np.diff(positions)
        nominal = manifest["nominal_frame_interval_ms"]
        tolerance = manifest["tolerances"]["container_interval_tolerance_ms"]
        worst = float(np.max(np.abs(intervals - nominal)))
        checks.append(
            make_check(
                "container_frame_interval",
                "pass" if worst <= tolerance else "fail",
                "{:.4f} ms (tolerance {} ms)".format(nominal, tolerance),
                "mean {:.4f} ms, max abs deviation {:.4f} ms".format(float(intervals.mean()), worst),
                round(worst, 4),
                "Decoder-reported presentation positions; not a displayed frame rate.",
            )
        )
    else:
        checks.append(
            make_check(
                "container_frame_interval",
                "unavailable",
                None,
                None,
                None,
                "The decoder did not report presentation positions.",
            )
        )
        warnings.append("Container presentation positions were unavailable from the decoder.")
    return checks, warnings


def read_wav(path):
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        raw = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValidationInputError("Only 16-bit WAV audio is supported: {}".format(path))
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, rate


def detect_chirp_onsets(audio, sample_rate, manifest, search_radius_s=0.25):
    chirp = manifest["chirp"]
    template = chirp_waveform(sample_rate, chirp["duration_seconds"], chirp["start_hz"], chirp["end_hz"])
    size = len(audio) + len(template)
    fft_size = 1 << (size - 1).bit_length()
    correlation = np.fft.irfft(
        np.fft.rfft(audio, fft_size) * np.conj(np.fft.rfft(template, fft_size)), fft_size
    )[: len(audio)]
    template_norm = float(np.linalg.norm(template))
    results = []
    for expected in chirp["start_times_s"]:
        low = max(0, int((expected - search_radius_s) * sample_rate))
        high = min(len(audio), int((expected + search_radius_s) * sample_rate))
        if high <= low:
            results.append({"expected_s": expected, "measured_s": None, "score": None})
            continue
        window = np.abs(correlation[low:high])
        peak = int(np.argmax(window)) + low
        segment = audio[peak : peak + len(template)]
        denominator = template_norm * float(np.linalg.norm(segment))
        score = float(abs(correlation[peak]) / denominator) if denominator > 0 else 0.0
        results.append(
            {
                "expected_s": expected,
                "measured_s": peak / sample_rate if score >= 0.5 else None,
                "score": round(score, 4),
            }
        )
    return results


def check_audio(audio_path, manifest):
    checks = []
    warnings = []
    if audio_path is None or not audio_path.is_file():
        checks.append(
            make_check(
                "audio_markers",
                "unavailable",
                None,
                None,
                None,
                "Audio file not found; audio marker checks were skipped.",
            )
        )
        warnings.append("Audio file missing; audio synchronization markers were not validated.")
        return checks, warnings
    audio, rate = read_wav(audio_path)
    expected_rate = manifest["chirp"]["sample_rate"]
    checks.append(
        make_check("audio_sample_rate", "pass" if rate == expected_rate else "fail", expected_rate, rate, rate - expected_rate)
    )
    duration = len(audio) / rate
    expected_duration = manifest["duration_seconds"]
    checks.append(
        make_check(
            "audio_duration",
            "pass" if abs(duration - expected_duration) < 0.01 else "fail",
            round(expected_duration, 4),
            round(duration, 4),
            round(duration - expected_duration, 4),
        )
    )
    detections = detect_chirp_onsets(audio, rate, manifest)
    missing = [d for d in detections if d["measured_s"] is None]
    tolerance_ms = manifest["tolerances"]["audio_onset_tolerance_ms"]
    deviations = [
        (d["measured_s"] - d["expected_s"]) * 1000.0 for d in detections if d["measured_s"] is not None
    ]
    worst = max((abs(v) for v in deviations), default=None)
    checks.append(
        make_check(
            "audio_chirp_detection",
            "pass" if not missing and len(detections) > 0 else "fail",
            "{} chirps".format(len(detections)),
            "{} detected".format(len(detections) - len(missing)),
            len(missing),
        )
    )
    if worst is not None:
        checks.append(
            make_check(
                "audio_chirp_onset_vs_source_time",
                "pass" if worst <= tolerance_ms else "fail",
                "within {} ms of source time".format(tolerance_ms),
                "max abs deviation {:.3f} ms".format(worst),
                round(worst, 3),
                "Compares the WAV file to its own manifest; not a measured lip-sync of a call.",
            )
        )
    onsets = [d["measured_s"] for d in detections if d["measured_s"] is not None]
    if len(onsets) >= 2:
        intervals = np.diff(np.array(onsets)) * 1000.0
        expected_ms = manifest["chirp"]["interval_seconds"] * 1000.0
        worst_interval = float(np.max(np.abs(intervals - expected_ms)))
        tolerance = manifest["tolerances"]["marker_interval_tolerance_ms"] + 1000.0 / manifest["chirp"]["sample_rate"]
        checks.append(
            make_check(
                "audio_chirp_intervals",
                "pass" if worst_interval <= max(tolerance, 1.0) else "fail",
                "{:.3f} ms".format(expected_ms),
                "mean {:.3f} ms".format(float(intervals.mean())),
                round(worst_interval, 3),
            )
        )
    return checks, warnings


def summarize_status(checks, warnings):
    if any(check["status"] == "fail" for check in checks):
        return "fail"
    if warnings or any(check["status"] == "unavailable" for check in checks):
        return "pass_with_warnings"
    return "pass"


def validate_calibration(manifest_path, decode_video=True, check_audio_markers=True):
    manifest_path = Path(manifest_path)
    manifest = read_json(manifest_path)
    for key in ("expected_frame_count", "nominal_fps", "nominal_frame_interval_ms", "files", "flash", "chirp", "tolerances"):
        if key not in manifest:
            raise ValidationInputError("Manifest {} is missing '{}'".format(manifest_path, key))
    rows = read_timestamps_csv(resolve_file(manifest["files"]["timestamps_csv"]))
    checks = [
        check_frame_count(rows, manifest),
        check_index_sequence(rows),
        check_timestamp_order(rows),
        check_nominal_cadence(rows, manifest),
        check_marker_intervals(rows, manifest, "flash_start", "flash_marker_interval_source", manifest["flash"]["interval_seconds"]),
        check_marker_intervals(rows, manifest, "chirp_start", "chirp_marker_interval_source", manifest["chirp"]["interval_seconds"]),
        check_marker_alignment(rows),
    ]
    warnings = []
    if decode_video:
        video_checks, video_warnings = check_video(resolve_file(manifest["files"]["video"]), manifest)
        checks.extend(video_checks)
        warnings.extend(video_warnings)
    if check_audio_markers:
        audio_checks, audio_warnings = check_audio(resolve_file(manifest["files"]["audio"]), manifest)
        checks.extend(audio_checks)
        warnings.extend(audio_warnings)
    return {
        "experiment": "E1",
        "measurement_kind": "generated_source_validation",
        "validated_utc": utc_iso(),
        "manifest": str(manifest_path),
        "run_id": manifest.get("run_id"),
        "nominal_fps": manifest["nominal_fps"],
        "expected": {
            "frame_count": manifest["expected_frame_count"],
            "nominal_frame_interval_ms": manifest["nominal_frame_interval_ms"],
            "flash_interval_seconds": manifest["flash"]["interval_seconds"],
            "chirp_interval_seconds": manifest["chirp"]["interval_seconds"],
        },
        "checks": checks,
        "warnings": warnings,
        "status": summarize_status(checks, warnings),
        "caveat": SOURCE_TIMING_CAVEAT,
    }
