# research/sweep/ground_truth

The reference the sweep's fidelity metrics are scored against.

| File | What it holds |
| --- | --- |
| `burkelake8.json` | For the sample clip (`videos/train3/burkelake8.MOV`, 60 fps, 1,674 frames): the five shots, each with release frame, result frame, make or miss, distance in feet and range class; the ±60-frame match tolerance; the range classes; and a `source` field describing where the values come from |

Shot count and make or miss are the session's recorded outcomes. Distance
and range class are the output of the reference configuration (the app's
models, detector on every frame, court keypoints every 10 frames, pose near
release), accepted as ground truth; they are not tape measurements.

It is read by `score.py` and `report.py` one folder up; see
[sweep/README.md](../README.md) for the metrics and how to run them.
