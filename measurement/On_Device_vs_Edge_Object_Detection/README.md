# Accuracy-Latency Trade-offs in On-Device vs. Edge-Offloaded Object Detection for Mobile Augmented Reality

**Authors:** Aliya Kouser Rafiulla, Greeshma V Sagar

## Overview

Mobile AR apps need to detect objects in camera frames quickly enough that virtual content stays attached to the real world. There are two ways to do this:

- **On-device:** run a small detector directly on the phone. This avoids the network, but the phone can only handle small models, so accuracy is lower.
- **Edge offloading:** compress each frame, send it to a nearby edge server running a larger model, and receive the detections back. Accuracy is higher, but every frame pays for encoding and network time, and JPEG compression can lower accuracy.

This project measures that trade-off. For each configuration (model size, input resolution, JPEG quality and network condition), we record:

- **Per-frame latency** (median and 95th percentile), with edge latency split into encode, network and server time
- **Detection accuracy** (mAP@0.5 and mAP@0.5:0.95 on COCO)

We compare both against AR frame budgets: about 33 ms per frame at 30 FPS and about 17 ms at 60 FPS.

## Repository contents

| File | Purpose |
|---|---|
| `common.py` | Shared helpers: dataset download, JPEG encoding, timing, CSV logging, AR frame budgets |
| `on_device_benchmark.py` | Runs YOLOv8 locally with a limited number of CPU threads to stand in for a mobile processor, and logs per-frame latency |
| `edge_server.py` | FastAPI edge server. `POST /detect` takes a JPEG frame and returns detections plus server-side timings |
| `offload_client.py` | Sends frames to the edge server across JPEG-quality and resolution sweeps, and logs encode, network, server and total latency |
| `accuracy_eval.py` | Computes mAP for each configuration on the original frames (on-device) and on JPEG-compressed, resized frames (edge) |
| `analyze_results.py` | Builds summary tables and figures: latency CDF, edge latency breakdown, accuracy vs. latency |
| `requirements.txt` | Python dependencies |
| `*.csv`, `fig_*.png` | Measurement logs and figures from our runs, saved next to the scripts (added with the final submission) |
| `Final_Report.pdf`, `Slides.pdf` | Final project report and presentation (added with the final submission) |

Everything is kept flat in this one folder, as the course requires. Running the scripts also creates temporary `work/`, `runs/` and `datasets/` folders and `*.pt` weight files. These are listed in `.gitignore` and should not be uploaded.

## Setup

You need Python 3.9 or newer. The same setup works on the device machine and the edge machine.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

On the first run, the YOLOv8 weights (`yolov8n.pt`, `yolov8s.pt`, `yolov8m.pt`, …) and the COCO128 evaluation set download automatically.

## How to reproduce

### 1. On-device latency

This uses two CPU threads to approximate a phone's processor.

```bash
python on_device_benchmark.py --models yolov8n.pt yolov8s.pt --imgsz 320 640 --threads 2 --limit 100
```

### 2. Edge offloading latency

Start the server on the edge machine. A GPU is used automatically if one is available.

```bash
python edge_server.py --model yolov8m.pt --port 8000
```

From the client machine, run the client once for each network condition:

```bash
python offload_client.py --server http://<EDGE_IP>:8000 --imgsz 640 \
    --quality 30 50 70 90 --resize 480 640 --network wifi_5ghz --limit 100
```

To test different network conditions:

- Repeat on real networks (5 GHz Wi-Fi, 2.4 GHz Wi-Fi, phone hotspot) and change `--network` each time.
- Or add delay and loss artificially:
  - **Windows:** use [clumsy](https://jagt.github.io/clumsy/) (for example, 20 ms lag)
  - **Linux:** `sudo tc qdisc add dev <iface> root netem delay 20ms loss 1%`

Every run appends to `edge_latency.csv`.

### 3. Accuracy

```bash
python accuracy_eval.py --models yolov8n.pt yolov8s.pt yolov8m.pt \
    --imgsz 320 640 --quality 30 50 70 90 --resize 480 640
```

### 4. Analysis and figures

```bash
python analyze_results.py
```

This reads `on_device_latency.csv`, `edge_latency.csv` and `accuracy.csv`, and writes these files to the same folder:

- `latency_summary.csv`
- `tradeoff.csv`
- `fig_latency_cdf.png`
- `fig_edge_breakdown.png`
- `fig_accuracy_vs_latency.png`

## Experiment parameters

| Parameter | Values |
|---|---|
| Models | YOLOv8n, YOLOv8s (on-device); YOLOv8m and larger (edge) |
| Input size | 320, 640 |
| JPEG quality (offloading) | 30, 50, 70, 90 |
| Frame resolution sent (long side) | 480, 640 px |
| Network conditions | local, 5 GHz Wi-Fi, 2.4 GHz Wi-Fi, hotspot, emulated delay/loss |
| Dataset | COCO128 (128 COCO val images, 80 classes) |
| Metrics | Median and p95 end-to-end latency, encode/network/server breakdown, payload size, mAP@0.5, mAP@0.5:0.95 |

## Results

*In progress. Tables and figures from our measurements will be added here for the final submission.*

<!-- After running analyze_results.py, embed figures like:
![Accuracy vs latency](fig_accuracy_vs_latency.png)
-->

## Limitations

- In the main runs, a laptop CPU with limited threads stands in for the phone. Phone processors, NPUs and thermal throttling will produce different absolute numbers.
- COCO128 is a small evaluation set. A larger COCO val subset would give tighter accuracy estimates.

## Contributions

- **Aliya Kouser Rafiulla:** measurement pipeline: on-device benchmark, edge server and offloading client, accuracy evaluation under JPEG compression, and the analysis and plotting scripts.
- **Greeshma V Sagar:** *(to be added by Greeshma in her pull request)*
