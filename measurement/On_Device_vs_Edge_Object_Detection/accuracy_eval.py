"""Measure detection accuracy (mAP) for each configuration in the study.

For edge offloading, frames are JPEG-compressed and resized before inference, so
accuracy is measured on re-encoded copies of the validation set. On-device
configurations are measured on the original images.

Example:
    python accuracy_eval.py --models yolov8n.pt yolov8s.pt yolov8m.pt \
        --imgsz 320 640 --quality 30 50 70 90 --resize 480 640
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import cv2
import yaml
from ultralytics import YOLO

from common import CsvLogger, get_dataset, jpeg_encode, list_images, resize_keep_aspect

WORK = Path("work")


def make_degraded_copy(data: dict, quality: int, long_side: int) -> Path:
    """Re-encode the val images at a JPEG quality / size; reuse the YOLO labels."""
    root = WORK / f"val_q{quality}_r{long_side}"
    img_dir, lbl_dir = root / "images" / "val", root / "labels" / "val"
    if not img_dir.exists():
        img_dir.mkdir(parents=True)
        lbl_dir.mkdir(parents=True)
        src_imgs = Path(data["val"])
        src_lbls = Path(str(src_imgs).replace(f"{Path('images')}", f"{Path('labels')}"))
        for p in list_images(src_imgs):
            img = resize_keep_aspect(cv2.imread(str(p)), long_side)
            (img_dir / f"{p.stem}.jpg").write_bytes(jpeg_encode(img, quality))
            lbl = src_lbls / f"{p.stem}.txt"
            if lbl.exists():  # YOLO labels are normalised, so resizing does not change them
                shutil.copy(lbl, lbl_dir / lbl.name)
    cfg = root / "data.yaml"
    cfg.write_text(yaml.safe_dump({"path": str(root.resolve()), "train": "images/val",
                                   "val": "images/val", "names": data["names"]}))
    return cfg


def evaluate(weights: str, data_yaml: str, imgsz: int) -> tuple[float, float]:
    m = YOLO(weights).val(data=data_yaml, imgsz=imgsz, batch=8, device="cpu",
                          plots=False, verbose=False, project=str(WORK / "val_runs"), exist_ok=True)
    return float(m.box.map50), float(m.box.map)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="coco128.yaml")
    ap.add_argument("--models", nargs="+", default=["yolov8n.pt", "yolov8m.pt"])
    ap.add_argument("--imgsz", nargs="+", type=int, default=[320, 640])
    ap.add_argument("--quality", nargs="+", type=int, default=[30, 50, 70, 90])
    ap.add_argument("--resize", nargs="+", type=int, default=[640])
    ap.add_argument("--out", default="accuracy.csv")
    args = ap.parse_args()

    data = get_dataset(args.dataset)
    log = CsvLogger(args.out)
    for weights in args.models:
        for imgsz in args.imgsz:
            # Original frames (what the on-device model sees).
            m50, m = evaluate(weights, args.dataset, imgsz)
            log.write({"model": weights, "imgsz": imgsz, "jpeg_quality": "original", "resize": "original",
                       "mAP50": round(m50, 4), "mAP50_95": round(m, 4)})
            print(f"{weights} imgsz={imgsz} original      mAP50={m50:.3f} mAP50-95={m:.3f}")
            # Compressed frames (what the edge server sees).
            for size in args.resize:
                for q in args.quality:
                    cfg = make_degraded_copy(data, q, size)
                    m50, m = evaluate(weights, str(cfg), imgsz)
                    log.write({"model": weights, "imgsz": imgsz, "jpeg_quality": q, "resize": size,
                               "mAP50": round(m50, 4), "mAP50_95": round(m, 4)})
                    print(f"{weights} imgsz={imgsz} q={q} r={size}  mAP50={m50:.3f} mAP50-95={m:.3f}")
    log.close()
    print(f"Saved -> {args.out}")


if __name__ == "__main__":
    main()
