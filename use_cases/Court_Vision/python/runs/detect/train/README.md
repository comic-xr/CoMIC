# runs/detect/train

The object detector the app uses. A YOLO26 nano detector fine-tuned from
`yolo26n.pt` to find six classes in the training footage: Backboard,
Basketball, Net, Player, Rim, plus `FollowThroughDataSet`, a placeholder
class the Roboflow export carries.

## Configuration (args.yaml)

| Argument | Value |
|---|---|
| task | detect |
| model | `yolo26n.pt` |
| data | `./data-sets/object-detection/train3-data-set.yolo26/data.yaml` |
| epochs | 75 (patience 100, so no early stop) |
| imgsz | 640 |
| batch | 16 |
| optimizer | auto (Ultralytics picks; `lr0` 0.01) |
| workers / device | 0 / GPU 0 |
| augmentation | defaults (mosaic 1.0, fliplr 0.5, scale 0.5) |

## Final metrics (results.csv, epoch 75)

| precision(B) | recall(B) | mAP50(B) | mAP50-95(B) | val/box_loss | val/cls_loss |
|---|---|---|---|---|---|
| 0.810 | 0.795 | 0.821 | 0.722 | 0.527 | 0.248 |

The run took 2,500 s. The highest `metrics/mAP50-95(B)` in the file is 0.725
at epoch 63.

Columns of `results.csv`: `epoch`, `time` (cumulative seconds),
`train/box_loss`, `train/cls_loss`, `train/l1_loss`, `metrics/precision(B)`,
`metrics/recall(B)`, `metrics/mAP50(B)`, `metrics/mAP50-95(B)`,
`val/box_loss`, `val/cls_loss`, `val/l1_loss`, `lr/pg0`-`lr/pg2`. `(B)` means
box metrics on the validation split.

## Files

Tracked: `args.yaml`, `results.csv`, `results.png`, `BoxP_curve.png`,
`BoxR_curve.png`, `BoxF1_curve.png`, `BoxPR_curve.png`, `confusion_matrix.png`,
`confusion_matrix_normalized.png`, `labels.jpg`. The batch mosaics
(`train_batch*.jpg`, `val_batch*.jpg`) are git-ignored; see
[../../README.md](../../README.md).

## Weights

`weights/` is not in git. The app loads `weights/best.engine` (TensorRT,
built on the GPU that runs it) or `weights/best.onnx` (CPU build).
`best.onnx` and `best.pt` are attached to the `v1-local` GitHub release as
`detect-best.onnx` and `detect-best.pt`;
[`scripts/fetch-demo-assets.sh`](../../../../scripts/fetch-demo-assets.sh)
puts them here (`FETCH_PT=1` for the `.pt`). `../../../export_engines.py`
and `../../../build_engines.py` turn them into `best.engine` (see
[../../../README.md](../../../README.md)).

## Reproducing

The launching script is
[../../../videos/yolo/training/object-detection/train.py](../../../videos/yolo/training/README.md).
It was later edited for a 480-pixel experiment and now passes `imgsz=480`;
set it back to `imgsz=640` to reproduce this run, then from `python/`:

```bash
python videos/yolo/training/object-detection/train.py
```

This needs `python/data-sets/object-detection/train3-data-set.yolo26/`,
which is not distributed (see [../../README.md](../../README.md#datasets)).
[validation.py](../../../videos/yolo/training/README.md) in the same folder
re-validates `weights/best.pt` at several image sizes.
