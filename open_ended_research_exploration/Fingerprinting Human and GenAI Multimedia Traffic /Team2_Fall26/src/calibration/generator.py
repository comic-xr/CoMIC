import csv
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from src.common.caveats import SOURCE_TIMING_CAVEAT
from src.common.config import resolve_path
from src.common.errors import MissingDependencyError, ProjectError
from src.common.fsutil import new_run_id, relative_to_root, sha256_file, utc_iso, write_json

BARCODE_BITS = 24
BARCODE_BLOCK_WIDTH = 20
BARCODE_MARGIN = 20
BARCODE_HEIGHT = 40
BRIGHTNESS_ROW_MARGIN = 50


def import_cv2():
    try:
        import cv2
    except ImportError as error:
        raise MissingDependencyError(
            "OpenCV is not installed. Activate the virtual environment and run: "
            "pip install -r requirements.txt ({})".format(error)
        )
    return cv2


def clip_stem(fps):
    return "calibration_{}fps".format(format_fps(fps))


def format_fps(fps):
    return str(int(fps)) if float(fps) == int(fps) else str(fps).replace(".", "p")


def frame_timestamps_ms(fps, frame_count):
    return [round(index * 1000.0 / fps, 6) for index in range(frame_count)]


def marker_frame_indices(fps, frame_count, interval_seconds):
    indices = []
    step = 0
    while True:
        index = int(round(step * interval_seconds * fps))
        if index >= frame_count:
            break
        indices.append(index)
        step += 1
    return indices


def flash_frame_set(fps, frame_count, interval_seconds, duration_seconds):
    length = max(1, int(round(fps * duration_seconds)))
    covered = set()
    for start in marker_frame_indices(fps, frame_count, interval_seconds):
        for offset in range(length):
            if start + offset < frame_count:
                covered.add(start + offset)
    return covered, length


def encode_barcode_bits(frame_index):
    return [(frame_index >> (BARCODE_BITS - 1 - bit)) & 1 for bit in range(BARCODE_BITS)]


def render_frame(cv2, frame_index, fps, width, height, is_flash, timestamp_ms):
    frame = np.full((height, width, 3), 30, dtype=np.uint8)
    if is_flash:
        frame[BARCODE_HEIGHT:, :, :] = 255
    frame[:BARCODE_HEIGHT, :, :] = 128
    for bit, value in enumerate(encode_barcode_bits(frame_index)):
        x0 = BARCODE_MARGIN + bit * BARCODE_BLOCK_WIDTH
        frame[:BARCODE_HEIGHT, x0 : x0 + BARCODE_BLOCK_WIDTH, :] = 255 if value else 0
    text_color = (0, 0, 0) if is_flash else (255, 255, 255)
    cv2.putText(
        frame,
        "FRAME {:06d}".format(frame_index),
        (BARCODE_MARGIN, height // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.8,
        text_color,
        4,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        "t={:.3f}s  nominal {} FPS".format(timestamp_ms / 1000.0, format_fps(fps)),
        (BARCODE_MARGIN, height // 2 + 60),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        text_color,
        2,
        cv2.LINE_AA,
    )
    if is_flash:
        cv2.putText(
            frame,
            "FLASH",
            (BARCODE_MARGIN, height // 2 - 90),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (0, 0, 255),
            3,
            cv2.LINE_AA,
        )
    position = int((frame_index % max(1, int(round(fps)))) / fps * (width - 60))
    frame[height - 30 : height - 10, position : position + 60, :] = (0, 200, 255)
    return frame


def chirp_waveform(sample_rate, duration_seconds, start_hz, end_hz):
    count = int(round(sample_rate * duration_seconds))
    t = np.arange(count) / sample_rate
    sweep_rate = (end_hz - start_hz) / duration_seconds
    phase = 2 * np.pi * (start_hz * t + 0.5 * sweep_rate * t * t)
    return np.sin(phase) * np.hanning(count)


def build_audio(sample_rate, duration_seconds, chirp_times_s, chirp_duration, start_hz, end_hz, amplitude=0.8):
    total = int(round(sample_rate * duration_seconds))
    audio = np.zeros(total, dtype=np.float64)
    template = chirp_waveform(sample_rate, chirp_duration, start_hz, end_hz)
    for onset in chirp_times_s:
        begin = int(round(onset * sample_rate))
        end = min(total, begin + len(template))
        if begin < total:
            audio[begin:end] += amplitude * template[: end - begin]
    return audio


def write_wav(path, audio, sample_rate):
    pcm = np.clip(audio, -1.0, 1.0)
    pcm = (pcm * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


def write_timestamps_csv(path, timestamps_ms, flash_frames, chirp_frames):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frame_index", "timestamp_ms", "flash_active", "flash_start", "chirp_start"])
        flash_set, flash_starts = flash_frames
        for index, stamp in enumerate(timestamps_ms):
            writer.writerow(
                [
                    index,
                    "{:.6f}".format(stamp),
                    int(index in flash_set),
                    int(index in flash_starts),
                    int(index in chirp_frames),
                ]
            )


def mux_with_ffmpeg(video_path, audio_path, output_path):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return None
    command = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-i",
        str(audio_path),
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-shortest",
        str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return output_path


def generate_calibration_clip(config, fps, output_dir=None, duration_seconds=None):
    cv2 = import_cv2()
    settings = config["e1"]
    width, height = settings["resolution"]
    duration = duration_seconds or settings["duration_seconds"]
    frame_count = int(round(fps * duration))
    if frame_count < 1:
        raise ProjectError("Calibration duration is too short to contain a frame")
    output_dir = Path(output_dir) if output_dir else resolve_path(config, "generated") / "e1"
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = clip_stem(fps)
    video_path = output_dir / (stem + ".mp4")
    audio_path = output_dir / (stem + ".wav")
    timestamps_path = output_dir / (stem + "_timestamps.csv")
    manifest_path = output_dir / (stem + "_manifest.json")

    timestamps = frame_timestamps_ms(fps, frame_count)
    flash_set, flash_length = flash_frame_set(
        fps, frame_count, settings["flash_interval_seconds"], settings["flash_duration_seconds"]
    )
    flash_starts = set(marker_frame_indices(fps, frame_count, settings["flash_interval_seconds"]))
    chirp_frames = marker_frame_indices(fps, frame_count, settings["chirp_interval_seconds"])
    chirp_times_s = [timestamps[i] / 1000.0 for i in chirp_frames]

    writer = cv2.VideoWriter(
        str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (width, height)
    )
    if not writer.isOpened():
        raise MissingDependencyError(
            "OpenCV could not open an MP4 writer for {}. Reinstall opencv-python-headless or "
            "check that the output folder is writable.".format(video_path)
        )
    try:
        for index in range(frame_count):
            writer.write(
                render_frame(cv2, index, fps, width, height, index in flash_set, timestamps[index])
            )
    finally:
        writer.release()

    audio = build_audio(
        settings["audio_sample_rate"],
        frame_count / fps,
        chirp_times_s,
        settings["chirp_duration_seconds"],
        settings["chirp_start_hz"],
        settings["chirp_end_hz"],
    )
    write_wav(audio_path, audio, settings["audio_sample_rate"])
    write_timestamps_csv(timestamps_path, timestamps, (flash_set, flash_starts), set(chirp_frames))

    muxed = mux_with_ffmpeg(video_path, audio_path, output_dir / (stem + "_with_audio.mp4"))

    manifest = {
        "experiment": "E1",
        "measurement_kind": "generated_source",
        "run_id": new_run_id("e1"),
        "created_utc": utc_iso(),
        "nominal_fps": fps,
        "duration_seconds": frame_count / fps,
        "expected_frame_count": frame_count,
        "nominal_frame_interval_ms": 1000.0 / fps,
        "resolution": [width, height],
        "video_codec_fourcc": "mp4v",
        "frame_id_encoding": {
            "visible_text": "FRAME nnnnnn",
            "barcode_bits": BARCODE_BITS,
            "barcode_block_width_px": BARCODE_BLOCK_WIDTH,
            "barcode_margin_px": BARCODE_MARGIN,
            "barcode_height_px": BARCODE_HEIGHT,
            "bit_order": "most_significant_first",
        },
        "flash": {
            "interval_seconds": settings["flash_interval_seconds"],
            "duration_frames": flash_length,
            "start_frames": sorted(flash_starts),
            "active_frames": sorted(flash_set),
            "brightness_row_margin_px": BRIGHTNESS_ROW_MARGIN,
        },
        "chirp": {
            "interval_seconds": settings["chirp_interval_seconds"],
            "duration_seconds": settings["chirp_duration_seconds"],
            "start_hz": settings["chirp_start_hz"],
            "end_hz": settings["chirp_end_hz"],
            "sample_rate": settings["audio_sample_rate"],
            "start_frames": chirp_frames,
            "start_times_s": chirp_times_s,
        },
        "tolerances": {
            "timestamp_tolerance_ms": settings["timestamp_tolerance_ms"],
            "container_interval_tolerance_ms": settings["container_interval_tolerance_ms"],
            "marker_interval_tolerance_ms": settings["marker_interval_tolerance_ms"],
            "audio_onset_tolerance_ms": settings["audio_onset_tolerance_ms"],
        },
        "files": {
            "video": relative_to_root(video_path),
            "audio": relative_to_root(audio_path),
            "timestamps_csv": relative_to_root(timestamps_path),
            "video_with_audio": relative_to_root(muxed) if muxed else None,
        },
        "video_sha256": sha256_file(video_path),
        "audio_note": (
            "Audio is written as a separate WAV file. A combined file is created only when ffmpeg "
            "is installed."
        ),
        "caveat": SOURCE_TIMING_CAVEAT,
    }
    write_json(manifest_path, manifest)
    return manifest_path, manifest


def generate_all_calibration_clips(config, output_dir=None, fps_values=None, duration_seconds=None):
    results = []
    for fps in fps_values or config["e1"]["fps_values"]:
        results.append(generate_calibration_clip(config, fps, output_dir, duration_seconds))
    return results
