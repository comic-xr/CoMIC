from pathlib import Path

import numpy as np

from src.calibration.generator import import_cv2
from src.common.caveats import DEVICE_OUTPUT_CAVEAT
from src.common.config import resolve_path
from src.common.errors import MissingDependencyError, ProjectError
from src.common.fsutil import new_run_id, relative_to_root, sha256_file, utc_iso, write_json
from src.content.scenes import build_scene


def clip_name(category, width, height, fps):
    return "{}_{}x{}_{}fps".format(category, width, height, str(int(fps)) if float(fps).is_integer() else fps)


def generate_content_clip(config, category, output_dir=None, resolution=None, fps=None, duration_seconds=None, seed=None):
    cv2 = import_cv2()
    settings = config["e2"]
    width, height = resolution or settings["resolution"]
    fps = fps or settings["fps"]
    duration = duration_seconds or settings["duration_seconds"]
    seed = settings["seed"] if seed is None else seed
    frame_count = int(round(fps * duration))
    if frame_count < 1:
        raise ProjectError("Clip duration is too short to contain a frame")
    output_dir = Path(output_dir) if output_dir else resolve_path(config, "generated") / "e2"
    output_dir.mkdir(parents=True, exist_ok=True)
    name = clip_name(category, width, height, fps)
    video_path = output_dir / (name + ".mp4")
    manifest_path = output_dir / (name + "_manifest.json")

    scene = build_scene(cv2, category, width, height, fps, seed)
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (width, height))
    if not writer.isOpened():
        raise MissingDependencyError(
            "OpenCV could not open an MP4 writer for {}. Reinstall opencv-python-headless or "
            "check that the output folder is writable.".format(video_path)
        )
    previous = None
    difference_sum = 0.0
    difference_count = 0
    try:
        for index in range(frame_count):
            frame = scene.render(index)
            writer.write(frame)
            small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (width // 4, height // 4)).astype(np.float32)
            if previous is not None:
                difference_sum += float(np.mean(np.abs(small - previous)))
                difference_count += 1
            previous = small
    finally:
        writer.release()

    reproduce = "python -m src.cli e2-generate --categories {} --resolution {}x{} --fps {} --duration {} --seed {}".format(
        category, width, height, fps, duration, seed
    )
    manifest = {
        "experiment": "E2",
        "measurement_kind": "generated_source",
        "run_id": new_run_id("e2"),
        "created_utc": utc_iso(),
        "content_category": category,
        "resolution": [width, height],
        "fps": fps,
        "duration_seconds": frame_count / fps,
        "frame_count": frame_count,
        "seed": seed,
        "video_file": relative_to_root(video_path),
        "video_sha256": sha256_file(video_path),
        "source_mean_abs_frame_difference": (difference_sum / difference_count) if difference_count else None,
        "source_metric_note": (
            "Mean absolute grayscale difference between consecutive generated frames (quarter "
            "resolution, 0-255 scale). It describes the generated source only and is not a "
            "measure of visual quality or of what a call displayed."
        ),
        "reproduce_command": reproduce,
        "reproducibility_note": (
            "Scene content is deterministic for a given seed, resolution and fps. The encoded "
            "bytes can differ between OpenCV builds, so the hash is for identifying this file."
        ),
        "device_output_caveat": DEVICE_OUTPUT_CAVEAT,
    }
    write_json(manifest_path, manifest)
    return manifest_path, manifest


def generate_content_set(config, categories=None, output_dir=None, resolution=None, fps=None, duration_seconds=None, seed=None):
    categories = categories or config["e2"]["categories"]
    results = [
        generate_content_clip(config, category, output_dir, resolution, fps, duration_seconds, seed)
        for category in categories
    ]
    index_dir = Path(output_dir) if output_dir else resolve_path(config, "generated") / "e2"
    index_path = write_json(
        index_dir / "e2_index.json",
        {
            "experiment": "E2",
            "created_utc": utc_iso(),
            "clips": [manifest for _, manifest in results],
        },
    )
    return results, index_path
