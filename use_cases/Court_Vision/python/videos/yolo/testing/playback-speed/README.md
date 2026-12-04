# videos/yolo/testing/playback-speed

Speed tests of the object detector on footage. All three load
[`runs/detect/train2-final/weights/best.pt`](../../../../runs/detect/train2-final/README.md)
(the YOLO26x detector; its weights are not distributed, so substitute
`runs/detect/train/weights/best.pt` from the release to run them) and use
paths relative to `python/`.

| Script | Clip | What it does |
|---|---|---|
| `frame-skipper.py` | `videos/train5/burnside6.MOV` | plays the clip with detection boxes drawn, running the detector on every other frame (`quantize="fp16"`); `q` quits. Same file as `../../yolo-videos.py` |
| `full-pipeline-bench.py` | `videos/train5/burnside7.MOV` | times each frame of detection plus drawing on GPU 0 and prints the average processing time and achieved FPS against the clip's own FPS ("TEST D RESULTS") |
| `obj-detector-bench.py` | `videos/train5/burnside7.MOV` | loads 120 frames resized to 1280x720, warms up for 20 inferences, then tests detection rates from 10 to 60 per second in steps of 2 and reports the highest rate that is maintainable with a 20% safety margin |

```bash
cd python
python videos/yolo/testing/playback-speed/obj-detector-bench.py
```

The settings (`TEST_FRAMES`, `START_FPS`, `FPS_STEP`, `MAX_TEST_FPS`,
`SAFETY_MARGIN`, `VIDEO_PATH`, `MODEL_PATH`) are constants at the top of each
file. The `burnside` clips are not distributed; point `VIDEO_PATH` (or the
`cv2.VideoCapture` path) at `videos/train3/burkelake8.MOV` from
`./scripts/fetch-demo-assets.sh` instead.
