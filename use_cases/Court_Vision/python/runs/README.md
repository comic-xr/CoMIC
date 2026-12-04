# runs

Ultralytics training-run folders: one folder per training run, written by
`model.train()`. Each keeps the run's arguments, per-epoch metrics and plots,
so a run can be compared and reproduced without its weights.

| Folder | Task | What it holds |
|---|---|---|
| [detect/](detect/README.md) | object detection | four runs of the ball / rim / net / backboard / player detector |
| [pose/](pose/README.md) | keypoints | two runs of the seven-landmark court-keypoint model |

## What every run folder contains

Tracked in git:

- `args.yaml`: every argument the run was started with (model, dataset, epochs, image size, batch, optimizer, augmentation).
- `results.csv`: one row per epoch; losses, validation precision/recall/mAP and learning rates.
- `results.png`: the same columns plotted.
- `BoxP_curve.png`, `BoxR_curve.png`, `BoxF1_curve.png`, `BoxPR_curve.png`: box precision, recall, F1 and precision-recall against confidence threshold, per class. Pose runs add the `Pose*_curve.png` equivalents for keypoints.
- `confusion_matrix.png`, `confusion_matrix_normalized.png`: class confusion on the validation split.
- `labels.jpg`: label count and box-size distribution of the training set.

Not tracked (`.gitignore`):

- `train_batch*.jpg`, `val_batch*_labels.jpg`, `val_batch*_pred.jpg`: sample batch mosaics, about 48 MB across the runs.
- `weights/*.pt`, `*.onnx`, `*.engine`, `*.zip`: model files. The two models the app uses are attached to the `v1-local` GitHub release; [`scripts/fetch-demo-assets.sh`](../../scripts/fetch-demo-assets.sh) downloads them into their `weights/` folders (ONNX by default, `.pt` with `FETCH_PT=1`). The other runs' weights are not distributed.

## Which runs the app uses

| Model | Run | Loaded as |
|---|---|---|
| Detector | [detect/train](detect/train/README.md) | `runs/detect/train/weights/best.engine` (TensorRT) or `best.onnx` |
| Court keypoints | [pose/train-MuSGD-1](pose/train-MuSGD-1/README.md) | `runs/pose/train-MuSGD-1/weights/best.engine` or `best.onnx` |

The third model, the shooter's joints, is the off-the-shelf `yolo26n-pose`
and was not trained here. See [../../cpp/README.md](../../cpp/README.md) for
where the binaries look for these files and [../README.md](../README.md) for
exporting `.pt` to `.engine`.

## Datasets

The datasets are Roboflow exports in YOLO26 format, kept in `python/data-sets/`,
which is git-ignored and not distributed:

```
python/data-sets/
├── object-detection/
│   ├── train1-data-set.yolo26/     # 278 train / 79 valid / 39 test images
│   ├── train1.25-data-set.yolo26/  # 830 / 234 / 118
│   ├── train2-data-set.yolo26/     # 740 / 210 / 105
│   └── train3-data-set.yolo26/     # 880 / 250 / 125
└── pose-model/
    ├── train1-data-set.yolo26/     # 140 / 40 / 20
    └── train2-data-set.yolo26/     # 363 / 103 / 52
```

The images are frames sampled from the training footage by
[../frames/extract-frames.py](../frames/README.md) and labelled in Roboflow
(detection project `followthroughdataset`, court project
`courtkeypoints-tcfea`; each export's `data.yaml` records its source). Without
these folders the runs can be inspected but not retrained.

## Reproducing a run

Training scripts live in [../videos/yolo/training/](../videos/yolo/training/README.md)
and use paths relative to `python/`, so run them from there with the
environment in [../README.md](../README.md):

```bash
cd python
python videos/yolo/training/object-detection/train.py
```

Ultralytics writes a new run to `runs/<task>/train<N>/`. The folders here
were renamed afterwards (the original name is the `name:` field in each
`args.yaml`), and the absolute `save_dir` recorded in `args.yaml` is the
development machine's path from before the folders moved under `python/`.
Each run's README gives the exact command and the arguments that differ from
the script as it now stands.
