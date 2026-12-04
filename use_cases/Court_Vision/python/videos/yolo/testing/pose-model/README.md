# videos/yolo/testing/pose-model

Tests of the court-keypoint model,
[`runs/pose/train-MuSGD-1`](../../../../runs/pose/train-MuSGD-1/README.md), on
footage, and the full Python real-time pipeline. The seven landmarks are
FT-Right, FT-Middle, FT-Left, TopKey, Base-Right, Base-Left and Base-Middle.

| Script | Inputs | What it does |
|---|---|---|
| `keypoint-test.py` | `runs/pose/train-MuSGD-1/weights/best.pt`, `videos/train3/burkelake7.MOV` | draws the detected court keypoints and skeleton on each frame, with confidence thresholds, a duplicate-detection filter and temporal smoothing |
| `distance-calibration.py` | `runs/pose/train-MuSGD-1/weights/best.pt`, `runs/detect/train2-final/weights/best.pt`, `videos/train3/burkelake8.MOV` | fits a court coordinate system (rim centre at the origin, free-throw line 13.9 ft away and 12 ft wide) to the keypoints maps the detected player's ground position onto it and draws the player's court X/Y and distance in feet (`P` pauses, `Q` quits) |
| `obj-plus-keypoint.py` | `python/runs/detect/train/weights/best.engine`, `python/runs/pose/train-MuSGD-1/weights/best.engine`, `python/yolo26n-pose.engine`, `python/videos/train3/burkelake8.MOV` | the complete Python real-time pipeline: ball, rim and player detection, court keypoints and shooter pose (`DETECT_IMGSZ` 640, `COURT_IMGSZ` 640, `POSE_IMGSZ` 480), shot detection and scoring, drawn in a window when `SHOW_DISPLAY_WINDOW` is `True`. The engines need an NVIDIA GPU, so the script's CPU fallback no longer applies. The C++ binaries in [../../../../../cpp/](../../../../../cpp/README.md) are its port |

`keypoint-test.py` and `distance-calibration.py` use paths relative to
`python/`; `obj-plus-keypoint.py` uses paths relative to the repository root:

```bash
cd python
python videos/yolo/testing/pose-model/keypoint-test.py

cd ..   # repository root
python python/videos/yolo/testing/pose-model/obj-plus-keypoint.py
```

`obj-plus-keypoint.py` needs the three TensorRT engines, built from the
release weights on the GPU that will run them:
`FETCH_PT=1 ./scripts/fetch-demo-assets.sh`, then `python export_engines.py`
in `python/` (see [../../../../README.md](../../../../README.md)).
`burkelake8.MOV` is on the release; `burkelake7.MOV` and the `train2-final`
weights are not distributed.
