# videos/yolo/training/pose-model

## train-pose-MuSGD.py

Trains the court-keypoint model the app uses,
[runs/pose/train-MuSGD-1](../../../../runs/pose/train-MuSGD-1/README.md):
`yolo26m-pose.pt` fine-tuned on
`./data-sets/pose-model/train2-data-set.yolo26/data.yaml` for 150 epochs
(patience 25) at `imgsz=1280`, `batch=8`, `nbs=32`, `workers=0`, with the
MuSGD optimizer (`lr0` 0.01, `lrf` 0.01, 4 warm-up epochs). Keypoint loss is
weighted up (`pose=25.0`, `kobj=2.0`, `box=1.5`). Geometric augmentation is
switched off (mosaic, mixup, rotation, perspective and both flips), because
flipping or warping the court would scramble the keypoint order and the
straight lines; only colour augmentation stays on.

```bash
cd python
python videos/yolo/training/pose-model/train-pose-MuSGD.py
```

The earlier AdamW run, [runs/pose/train](../../../../runs/pose/train/README.md),
is this script with `optimizer="AdamW"`, `lr0=0.002`, `cos_lr=True` and
`rect=True`, as its `args.yaml` records.

The dataset, `python/data-sets/pose-model/train2-data-set.yolo26/`, is not
distributed (see [../../../../runs/README.md](../../../../runs/README.md#datasets)).
