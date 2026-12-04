# videos/yolo/training/object-detection

Training and validation scripts for the object detector (classes Backboard,
Basketball, Net, Player, Rim, plus the export's placeholder
`FollowThroughDataSet`).

## train.py

Fine-tunes `yolo26n.pt` on
`./data-sets/object-detection/train3-data-set.yolo26/data.yaml` for 75 epochs
on GPU 0 with `workers=0`, all other arguments at the Ultralytics defaults.

As committed it trains at `imgsz=480`: it was last used for an experiment in
training at a lower resolution so the detector could run at a smaller input
size. The detector the app uses, [runs/detect/train](../../../../runs/detect/train/README.md),
is this script with `imgsz=640`. The 480-pixel run's output is not kept in
`runs/`.

```bash
cd python
python videos/yolo/training/object-detection/train.py
```

The three `-final` runs in [runs/detect/](../../../../runs/detect/README.md)
used the same call with `yolo26x.pt` and other datasets; their READMEs give
the arguments.

## validation.py

Loads `runs/detect/train/weights/best.pt` (`WEIGHTS_PATH`) and runs
`model.val()` on the train3 dataset at each size in `VAL_IMGSZ_VALUES`
(1280, 640, 480), then prints a table of overall mAP50-95 and the Basketball
class's mAP50-95 per size. It assumes Basketball is class index 1.

```bash
cd python
python videos/yolo/training/object-detection/validation.py
```

Needs `best.pt` (`FETCH_PT=1 ./scripts/fetch-demo-assets.sh` from the
repository root) and the dataset in `python/data-sets/object-detection/train3-data-set.yolo26/`,
which is not distributed.
