# frames

Still frames sampled from the training footage, which were uploaded to
Roboflow, labelled, and exported as the datasets in `python/data-sets/` (see
[../runs/README.md](../runs/README.md#datasets)).

Only `extract-frames.py` is in git; the frames themselves are ignored
(`.gitignore`: `python/frames/*` with `!python/frames/extract-frames.py`).

## extract-frames.py

Opens one clip and writes 75 frames, evenly spaced from the first frame to
the last, as `frame_0000.jpg` to `frame_0074.jpg`. The clip and output folder
are the `video_path` and `output_dir` constants at the top; as committed they
read `videos/train5/burnside7.MOV` and write
`frames/pose-keypoint/train2-frames/burnside7/`. Edit them per clip and run
from `python/`:

```bash
cd python
python frames/extract-frames.py
```

The output folder is created if missing. The clips are described in
[../videos/README.md](../videos/README.md); only `train3/burkelake8.MOV` is
distributed.

## Layout on the development machine (not in git)

```
python/frames/
├── object-detection/
│   ├── train1-frames/              # frame_*.jpg, no per-clip folders
│   ├── train2-frames/burkelake1-4/
│   └── train3-frames/burkelake5-8/
└── pose-keypoint/
    ├── train1-frames/burkelake1-8/
    └── train2-frames/burnside1-7/
```

Each folder matches a dataset round in `python/data-sets/` (detection
`train1` to `train3`, court keypoints `train1` and `train2`).
