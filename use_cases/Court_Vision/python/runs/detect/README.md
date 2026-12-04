# runs/detect

Object-detection training runs. Every run trains a YOLO26 detector on frames
from the training footage to find the backboard, basketball, net, player and
rim. All four use the Ultralytics defaults apart from the model, dataset and
epoch count: `imgsz` 640, `batch` 16, `optimizer` auto, `workers` 0, one GPU.

| Run | Base model | Dataset | Epochs | Final mAP50 (B) | Final mAP50-95 (B) | Used by |
|---|---|---|---|---|---|---|
| [train](train/README.md) | `yolo26n.pt` | `object-detection/train3-data-set` | 75 | 0.821 | 0.722 | the app (C++ live and batch pipelines) |
| [train1-final](train1-final/README.md) | `yolo26x.pt` | first dataset (`FollowThroughDataSet.yolo26`) | 100 | 0.991 | 0.787 | none |
| [train1.25-final](train1.25-final/README.md) | `yolo26x.pt` | `train1.25-data-set` | 100 | 0.990 | 0.833 | none |
| [train2-final](train2-final/README.md) | `yolo26x.pt` | `train2-data-set` | 75 | 0.826 | 0.746 | the Python benchmark scripts in [../../videos/yolo/testing/](../../videos/yolo/testing/README.md) |

Metrics are the last row of each `results.csv`, measured on that run's own
validation split. The datasets differ (see [../README.md](../README.md#datasets)),
so the numbers are not comparable across rows.

The detector the app loads is `train`, the nano model; the three `-final`
runs are extra-large models on earlier datasets and are kept for reference.
How model size and training resolution trade latency against accuracy is
measured in the research study ([../../../research/](../../../research/README.md)).

See [../README.md](../README.md) for the files in each run folder, the
datasets and where weights come from.
