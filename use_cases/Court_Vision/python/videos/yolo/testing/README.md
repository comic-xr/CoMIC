# videos/yolo/testing

Experiments run while the Python pipeline was being built: how fast the
detector can run, whether the court-keypoint model holds its landmarks, and
the combined real-time pipeline. Results were read off the console or the
display window; nothing is written to disk.

| Folder | What it tests |
|---|---|
| [playback-speed/](playback-speed/README.md) | detector throughput: frame skipping, a per-frame timing run and a maximum sustainable detection rate |
| [pose-model/](pose-model/README.md) | the court-keypoint model on footage, court-distance calibration, and the full Python pipeline (detector + court keypoints + shooter pose) |

See [../README.md](../README.md) for how to run these scripts and where the
clips and weights they name come from.
