# runs/pose/train

The first court-keypoint run: YOLO26 medium pose (`yolo26m-pose.pt`) with
the AdamW optimizer. It reached a keypoint mAP50-95 of 0.585 against
0.915 for the MuSGD run on the same data, and the app uses
[train-MuSGD-1](../train-MuSGD-1/README.md) instead. Kept for comparison.

## Configuration (args.yaml)

| Argument | Value |
|---|---|
| task | pose |
| model | `yolo26m-pose.pt` |
| data | `./data-sets/pose-model/train2-data-set.yolo26/data.yaml` |
| epochs | 150 (patience 25; ran all 150) |
| imgsz | 1280 |
| batch | 8 (`nbs` 32) |
| optimizer | AdamW (`lr0` 0.002, `cos_lr` true) |
| rect | true (rectangular batches) |
| loss weights | `pose` 25.0, `kobj` 2.0, `box` 1.5 |
| augmentation | geometric off (`mosaic` 0, `mixup` 0, `degrees` 0, `perspective` 0, `fliplr` 0, `flipud` 0); colour on (`hsv_h` 0.015, `hsv_s` 0.7, `hsv_v` 0.4) |
| warmup / lrf / workers | 4.0 epochs / 0.01 / 0 |
| original run name | `train` |

## Final metrics (results.csv, epoch 150)

| | precision | recall | mAP50 | mAP50-95 |
|---|---|---|---|---|
| keypoints (P) | 0.709 | 0.658 | 0.731 | 0.585 |
| boxes (B) | 0.839 | 0.619 | 0.792 | 0.507 |

`val/pose_loss` 3.274, `val/kobj_loss` 0.353. The run took 3,003 s. The
highest `metrics/mAP50-95(P)` in the file is 0.610 at epoch 119.

Columns of `results.csv`: `epoch`, `time` (cumulative seconds), the
training losses (`train/box_loss`, `train/pose_loss`, `train/kobj_loss`,
`train/cls_loss`, `train/l1_loss`, `train/rle_loss`), box metrics
`metrics/precision(B)`, `metrics/recall(B)`, `metrics/mAP50(B)`,
`metrics/mAP50-95(B)`, keypoint metrics `metrics/precision(P)`,
`metrics/recall(P)`, `metrics/mAP50(P)`, `metrics/mAP50-95(P)` (OKS-based),
the matching `val/*` losses, and the learning rate of each parameter group
(`lr/pg*`).

## Files

Tracked: `args.yaml`, `results.csv`, `results.png`, `BoxP_curve.png`,
`BoxR_curve.png`, `BoxF1_curve.png`, `BoxPR_curve.png`, `PoseP_curve.png`,
`PoseR_curve.png`, `PoseF1_curve.png`, `PosePR_curve.png`,
`confusion_matrix.png`, `confusion_matrix_normalized.png`, `labels.jpg`. The
batch mosaics (`train_batch*.jpg`, `val_batch*.jpg`) and `weights/` are
git-ignored; see [../../README.md](../../README.md).

## Weights

`weights/` (`best.pt`, `last.pt`) is not in git and not on the
`v1-local` release.

## Reproducing

No script for this run is tracked. Its `args.yaml` differs from
[train-MuSGD-1](../train-MuSGD-1/README.md)'s only in `optimizer`, `lr0`,
`cos_lr` and `rect`, so it is
[train-pose-MuSGD.py](../../../videos/yolo/training/README.md) with
`optimizer="AdamW"`, `lr0=0.002`, `cos_lr=True` and `rect=True` in the
`model.train()` call. From `python/`:

```bash
python videos/yolo/training/pose-model/train-pose-MuSGD.py   # after those four edits
```

It needs `python/data-sets/pose-model/train2-data-set.yolo26/` (see
[../../README.md](../../README.md#datasets)).
