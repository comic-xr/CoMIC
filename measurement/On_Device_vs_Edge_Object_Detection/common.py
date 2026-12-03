"""Shared helpers for the on-device vs. edge-offloaded object detection study."""
from __future__ import annotations

import csv
import os
import platform
import time
from pathlib import Path

import cv2
import numpy as np

# Frame budgets used throughout the analysis (milliseconds).
AR_BUDGET_30FPS_MS = 1000 / 30   # ~33.3 ms per frame
AR_BUDGET_60FPS_MS = 1000 / 60   # ~16.7 ms per frame
MOTION_TO_PHOTON_MS = 100        # rough upper bound before AR overlays feel "detached"


def now_ms() -> float:
    return time.perf_counter() * 1000.0


def get_dataset(name: str = "coco128.yaml") -> dict:
    """Download (first run only) and return the Ultralytics dataset dict."""
    from ultralytics.data.utils import check_det_dataset
    return check_det_dataset(name)


def list_images(folder: str | Path, limit: int | None = None) -> list[Path]:
    exts = {".jpg", ".jpeg", ".png", ".bmp"}
    imgs = sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in exts)
    return imgs[:limit] if limit else imgs


def default_images(limit: int | None = None) -> list[Path]:
    data = get_dataset()
    return list_images(data["val"], limit)


def resize_keep_aspect(img: np.ndarray, long_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    scale = long_side / max(h, w)
    if scale >= 1:
        return img
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def jpeg_encode(img: np.ndarray, quality: int) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()


def results_to_dicts(result) -> list[dict]:
    """Convert one Ultralytics Results object into plain JSON-able detections."""
    out = []
    boxes = result.boxes
    if boxes is None:
        return out
    names = result.names
    for xyxy, conf, cls in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist()):
        out.append({
            "box": [round(v, 1) for v in xyxy],
            "conf": round(conf, 4),
            "cls": int(cls),
            "label": names[int(cls)],
        })
    return out


def device_info() -> dict:
    import torch
    return {
        "host": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu": platform.processor() or platform.machine(),
        "torch_threads": torch.get_num_threads(),
        "cuda": torch.cuda.is_available(),
    }


class CsvLogger:
    """Append rows (dicts) to a CSV file, writing the header once."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = None
        self._writer = None

    def write(self, row: dict) -> None:
        if self._writer is None:
            new = not self.path.exists() or os.path.getsize(self.path) == 0
            self._fh = open(self.path, "a", newline="")
            self._writer = csv.DictWriter(self._fh, fieldnames=list(row.keys()))
            if new:
                self._writer.writeheader()
        self._writer.writerow(row)
        self._fh.flush()

    def close(self) -> None:
        if self._fh:
            self._fh.close()
