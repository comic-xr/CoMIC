"""Measure per-frame latency of object detection running locally ("on-device").

A phone is emulated by limiting the number of CPU threads (default 2) and using
small models / input sizes. Every frame is logged to a CSV for later analysis.

Example:
    python on_device_benchmark.py --models yolov8n.pt yolov8s.pt --imgsz 320 640 --threads 2
"""
from __future__ import annotations

import argparse
import statistics

import cv2
import torch
from ultralytics import YOLO

from common import CsvLogger, default_images, device_info, list_images, now_ms


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", default=["yolov8n.pt"], help="Ultralytics weights")
    ap.add_argument("--imgsz", nargs="+", type=int, default=[320, 640], help="model input sizes")
    ap.add_argument("--threads", type=int, default=2, help="CPU threads (emulates a mobile SoC)")
    ap.add_argument("--images", default=None, help="folder of test images (default: COCO128 val)")
    ap.add_argument("--limit", type=int, default=100, help="max images")
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--out", default="on_device_latency.csv")
    args = ap.parse_args()

    torch.set_num_threads(args.threads)
    imgs = list_images(args.images, args.limit) if args.images else default_images(args.limit)
    frames = [cv2.imread(str(p)) for p in imgs]
    print(f"Loaded {len(frames)} images | {device_info()}")

    log = CsvLogger(args.out)
    for weights in args.models:
        model = YOLO(weights)
        for imgsz in args.imgsz:
            for f in frames[: args.warmup]:
                model.predict(f, imgsz=imgsz, device="cpu", verbose=False)

            totals = []
            for path, frame in zip(imgs, frames):
                t0 = now_ms()
                res = model.predict(frame, imgsz=imgsz, device="cpu", verbose=False)[0]
                total = now_ms() - t0
                totals.append(total)
                log.write({
                    "mode": "on_device",
                    "model": weights,
                    "imgsz": imgsz,
                    "threads": args.threads,
                    "image": path.name,
                    "preprocess_ms": round(res.speed["preprocess"], 3),
                    "inference_ms": round(res.speed["inference"], 3),
                    "postprocess_ms": round(res.speed["postprocess"], 3),
                    "total_ms": round(total, 3),
                    "num_detections": len(res.boxes),
                })
            print(f"{weights:12s} imgsz={imgsz:4d}  median={statistics.median(totals):7.1f} ms  "
                  f"p95={sorted(totals)[int(0.95 * (len(totals) - 1))]:7.1f} ms")
    log.close()
    print(f"Saved -> {args.out}")


if __name__ == "__main__":
    main()
