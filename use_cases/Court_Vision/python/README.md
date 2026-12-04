# FollowThrough — Python Environment Setup

Documents the Python side: environment, key packages, model files,
and the supporting scripts. This is the side that *produces* model
artifacts (training, TensorRT export) and runs the original
Python/OpenCV real-time pipeline; the C++ side (see the other
README) *consumes* the exported `.engine` files it never regenerates
on its own.

## Confirmed working configuration

- **Platform**: WSL2, Ubuntu 26.04 LTS
- **GPU**: NVIDIA GeForce RTX 3090
- **Python**: 3.14
- **Virtual environment**: `~/.venvs/courtvision` on the development machine (created before the product was renamed; the system `python3` carries the same packages). `deploy/ec2-setup.sh` creates `~/.venvs/followthrough` on an instance.
- **Ultralytics**: 8.4.121
- **PyTorch**: 2.13.0+cu130
- **TensorRT (Python package)**: 11.2.1.2
- **CUDA (via pip nvidia-cuda-* packages)**: 13.0.x

The CUDA/TensorRT versions here are the ones the C++ side's install
was specifically matched against. If either changes here, the C++
TensorRT install needs re-verifying against the new versions before
assuming existing `.engine` files will still load correctly.

## Virtual environment

```bash
python3 -m venv ~/.venvs/followthrough
source ~/.venvs/followthrough/bin/activate
```

Key packages (install via `pip`, not system apt — this environment
is intentionally isolated from any system-level Python):
- `ultralytics`
- `torch` (CUDA-enabled build matching the CUDA line above)
- `tensorrt` (matching the version above — installs the Python
  bindings and pulls in the `nvidia-cuda-*` runtime packages as
  dependencies; this is a *separate* installation from the C++
  TensorRT SDK, sharing no files with it)
- `opencv-python`
- `numpy`

## Folder structure

```
OpenCV Video Processing/
└── python/
    ├── export_engines.py         # .pt -> .engine export, run on the GPU that will load them
    ├── build_engines.py          # ONNX -> .engine with TensorRT alone (no PyTorch), for a fresh instance
    ├── wrap_fp16_onnx.py         # gives an FP16 ONNX export float32 input/output for the C++ binaries
    ├── videos/
    │   ├── train3/burkelake8.MOV   # sample clip (not in git; fetch-demo-assets.sh)
    │   └── yolo/
    │       ├── training/object-detection/train.py, validation.py
    │       ├── training/pose-model/train-pose-MuSGD.py
    │       └── testing/pose-model/obj-plus-keypoint.py   # Python real-time pipeline
    ├── runs/
    │   ├── detect/train/weights/
    │   │   ├── best.pt
    │   │   └── best.engine
    │   └── pose/train-MuSGD-1/weights/
    │       ├── best.pt
    │       └── best.engine
    └── yolo26n-pose.pt / yolo26n-pose.engine
```

## Folders

| Folder | What it holds |
|---|---|
| [frames/](frames/README.md) | `extract-frames.py`, which samples still frames from a clip for labelling |
| [images/](images/README.md) | a single-image YOLO check |
| [runs/](runs/README.md) | training-run folders: arguments, per-epoch metrics and plots for the detector ([runs/detect/](runs/detect/README.md)) and court-keypoint ([runs/pose/](runs/pose/README.md)) runs |
| [videos/](videos/README.md) | footage (not in git) and, under [videos/yolo/](videos/yolo/README.md), the training, benchmark and Python pipeline scripts |

## Model files — what each one is for

Three models, each with a `.pt` and a matching `.engine`:
1. **detect** — ball / net / player / rim bounding-box detection
   (custom-trained, `runs/detect/train/weights/`)
2. **court** — 7-keypoint court calibration (custom-trained,
   pose-type model, `runs/pose/train-MuSGD-1/weights/`)
3. **pose** — human joint keypoints (off-the-shelf COCO pose model,
   `yolo26n-pose`)

`.pt` files are only ever used by the Python-side training/export
scripts — never loaded at real-time inference time, in Python or
C++. `.engine` files are what the Python pipeline
(`videos/yolo/testing/pose-model/obj-plus-keypoint.py`) runs
against, and what the C++ port loads directly.

**Engines are tied to their exact build environment** (GPU, driver,
CUDA, TensorRT version). Re-export whenever any of those change —
see `export_engines.py`.

## Running the export

```bash
python export_engines.py
```

Exports all three models to `.engine` at the sizes the C++ binaries
were measured with (detector 640, court keypoints 640, shooter pose 480;
`FT_DETECT_IMGSZ` / `FT_COURT_IMGSZ` / `FT_POSE_IMGSZ` override them), in
FP16. Takes a few minutes
per model on first export — TensorRT is profiling kernel
implementations for this exact GPU, not just converting a file
format.

## Training / validation scripts

The detector is trained by `videos/yolo/training/object-detection/train.py`
and compared across inference resolutions by `validation.py` beside it
(`model.val()` at several sizes). Those experiments tested whether a
lower detector resolution could be used for less accuracy cost; the
640-trained model evaluated at 640 remained the best, and it is the one the
app uses (`runs/detect/train`). Note that `train.py` is currently set to
`imgsz=480`; set it back to 640 to reproduce `runs/detect/train`. The court
keypoint model is trained by `videos/yolo/training/pose-model/train-pose-MuSGD.py`.
Each run's arguments and metrics are documented in [runs/](runs/README.md).
The datasets (`data-sets/`) are not in git.

## Running the real-time pipeline

```bash
# from the repository root, not from python/
python python/videos/yolo/testing/pose-model/obj-plus-keypoint.py
```

It reads `python/videos/train3/burkelake8.MOV` and the three `.engine`
files by paths relative to the repository root (hardcoded near the top of
the file); update them if the files move. OpenCV fails silently on a bad
path rather than raising an exception.

`SHOW_DISPLAY_WINDOW` near the top controls whether a local debug
window is shown. Set `True` for local development/testing; the
production target should run with this `False`; what runs live today is
the C++ port, `cpp/follow-through-webrtc.cpp`.
