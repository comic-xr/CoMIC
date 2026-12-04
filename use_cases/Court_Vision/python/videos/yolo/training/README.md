# videos/yolo/training

The scripts that launched the training runs in [../../../runs/](../../../runs/README.md).
They take no arguments; the dataset path in each is relative to `python/`,
and Ultralytics writes the new run to `runs/<task>/train<N>/` under the
directory they are started from.

| Folder | Script | What it does |
|---|---|---|
| [object-detection/](object-detection/README.md) | `train.py` | trains the ball / rim / net / backboard / player detector from `yolo26n.pt` |
| | `validation.py` | re-validates a detector's `best.pt` at several image sizes and prints overall and Basketball mAP50-95 |
| [pose-model/](pose-model/README.md) | `train-pose-MuSGD.py` | trains the court-keypoint model from `yolo26m-pose.pt` with MuSGD |

```bash
cd python
python videos/yolo/training/pose-model/train-pose-MuSGD.py
```

The datasets (`python/data-sets/`) are not in git or on the release; see
[../../../runs/README.md](../../../runs/README.md#datasets). The research
study retrains these models at other sizes and resolutions with its own
scripts in [../../../../research/training/](../../../../research/training/README.md).
