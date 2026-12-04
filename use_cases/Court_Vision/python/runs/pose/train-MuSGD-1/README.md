# runs/pose/train-MuSGD-1

The court-keypoint model the app uses. YOLO26 medium pose
(`yolo26m-pose.pt`) fine-tuned with the MuSGD optimizer to place the seven
court landmarks the pipeline builds its court homography from.

## Configuration (args.yaml)

| Argument | Value |
|---|---|
| task | pose |
| model | `yolo26m-pose.pt` |
| data | `./data-sets/pose-model/train2-data-set.yolo26/data.yaml` |
| epochs | 150 (patience 25; ran all 150) |
| imgsz | 1280 |
| batch | 8 (`nbs` 32) |
| optimizer | MuSGD (`lr0` 0.01, `cos_lr` false) |
| loss weights | `pose` 25.0, `kobj` 2.0, `box` 1.5 |
| augmentation | geometric off (`mosaic` 0, `mixup` 0, `degrees` 0, `perspective` 0, `fliplr` 0, `flipud` 0); colour on (`hsv_h` 0.015, `hsv_s` 0.7, `hsv_v` 0.4) |
| warmup / lrf / workers | 4.0 epochs / 0.01 / 0 |
| original run name | `train-10` |

## Final metrics (results.csv, epoch 150)

| | precision | recall | mAP50 | mAP50-95 |
|---|---|---|---|---|
| keypoints (P) | 0.896 | 0.911 | 0.951 | 0.915 |
| boxes (B) | 0.884 | 0.902 | 0.933 | 0.720 |

`val/pose_loss` 0.852, `val/kobj_loss` 0.220. The run took 3,789 s. The
highest `metrics/mAP50-95(P)` in the file is 0.939 at epoch 134.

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

`weights/` is not in git. The app loads `weights/best.engine` (TensorRT) or
`weights/best.onnx` (CPU build). `best.onnx` and `best.pt` are attached to
the `v1-local` GitHub release as `court-keypoints-best.onnx` and
`court-keypoints-best.pt`;
[`scripts/fetch-demo-assets.sh`](../../../../scripts/fetch-demo-assets.sh)
puts them here (`FETCH_PT=1` for the `.pt`). See
[../../../README.md](../../../README.md) for building the engine.

## Reproducing

[../../../videos/yolo/training/pose-model/train-pose-MuSGD.py](../../../videos/yolo/training/README.md)
launches this run with exactly these arguments. From `python/`:

```bash
python videos/yolo/training/pose-model/train-pose-MuSGD.py
```

It needs `python/data-sets/pose-model/train2-data-set.yolo26/`, which is not
distributed (see [../../README.md](../../README.md#datasets)).
