# runs/detect/train1-final

A YOLO26 extra-large detector fine-tuned from `yolo26x.pt` on the first detection dataset. Classes
(from `weights/model_artifacts.json`): Backboard, Basketball, Net, Player, Rim. The app does not load this
model; it is kept for comparison with [train](../train/README.md). The local copy of its dataset is most likely `data-sets/object-detection/train1-data-set.yolo26/` (the same five classes; 278 training images).

## Configuration (args.yaml)

| Argument | Value |
|---|---|
| task | detect |
| model | `yolo26x.pt` |
| data | `./FollowThroughDataSet.yolo26/data.yaml` |
| epochs | 100 (patience 100, so no early stop) |
| imgsz | 640 |
| batch | 16 |
| optimizer | auto (Ultralytics picks; `lr0` 0.01) |
| workers / device | 0 / GPU 0 |
| augmentation | defaults (mosaic 1.0, fliplr 0.5, scale 0.5) |
| original run name | `train-18` |

## Final metrics (results.csv, epoch 100)

| precision(B) | recall(B) | mAP50(B) | mAP50-95(B) | val/box_loss | val/cls_loss |
|---|---|---|---|---|---|
| 0.993 | 0.976 | 0.991 | 0.787 | 0.751 | 0.232 |

The run took 1,691 s. The highest `metrics/mAP50-95(B)` in the file is 0.790 at epoch 78.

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

See [weights/](weights/README.md). Only `model_artifacts.json` is in git;
these weights are not on the `v1-local` release.

## Reproducing

No script for this run is tracked. The call below is the
[train.py](../../../videos/yolo/training/README.md) call with the values this
run's `args.yaml` records; every other argument in `args.yaml` is the
Ultralytics default. Run from `python/`:

```python
from ultralytics import YOLO
YOLO("yolo26x.pt").train(data="./FollowThroughDataSet.yolo26/data.yaml", epochs=100, imgsz=640, batch=16, device=0, workers=0)
```

The dataset path is as recorded; locally the exports now sit under
`data-sets/object-detection/` (see [../../README.md](../../README.md#datasets)),
so adjust `data=` to where the export is. The datasets are not distributed.
