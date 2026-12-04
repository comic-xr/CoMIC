# videos/yolo

Python scripts built on Ultralytics YOLO: the training scripts for the two
custom models, and the experiments that ran those models over the footage
before the pipeline was ported to C++. None of them is part of the running
app, which uses the C++ binaries in [../../../cpp/](../../../cpp/README.md).

| Item | What it is |
|---|---|
| [training/](training/README.md) | the scripts that train the detector and the court-keypoint model |
| [testing/](testing/README.md) | speed benchmarks, court-keypoint tests, and the full Python real-time pipeline |
| `check-video.py` | prints the FPS, frame count, resolution and duration of `videos/train2/burkelake1.MOV` |
| `yolo-videos.py` | plays `videos/train5/burnside6.MOV` with boxes from [`runs/detect/train2-final`](../../runs/detect/train2-final/README.md), running the detector on every other frame; `q` quits. Identical to `testing/playback-speed/frame-skipper.py` |
| `track-basketball.py` | an early single-file shot tracker: detector ([`runs/detect/train`](../../runs/detect/train/README.md)) plus `yolo26n-pose.pt` on `videos/train3/burkelake8.MOV`, following the ball and the shooter's wrists to detect releases, apex and shot outcome, drawn in a window |

## Running

Every script here has its paths hard-coded relative to `python/` (except
`testing/pose-model/obj-plus-keypoint.py`, which is relative to the
repository root), and takes no arguments. With the environment from
[../../README.md](../../README.md):

```bash
cd python
python videos/yolo/check-video.py
python videos/yolo/track-basketball.py
```

The clip and weights a script names must exist first: `burkelake8.MOV` and
the `runs/detect/train` and `runs/pose/train-MuSGD-1` weights come from
`./scripts/fetch-demo-assets.sh` (`FETCH_PT=1` for the `.pt` files); other
clips and the `train2-final` weights are not distributed (see
[../README.md](../README.md) and [../../runs/](../../runs/README.md)). The
scripts that open a window need a display (WSLg works). OpenCV does not raise
on a missing video: the scripts just end, or print that the video could not
be opened.
