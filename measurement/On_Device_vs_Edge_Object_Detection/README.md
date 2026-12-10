# Accuracy-Latency Trade-offs in On-Device vs. Edge-Offloaded Object Detection for Mobile AR

CS 692 (Mobile Immersive Computing), George Mason University, Prof. Bo Han.
Team: Greeshma Vasudeva Sagar, Aliya Kouser Rafiulla.

## 1. The question
Mobile AR needs object detection that is both **accurate** and **on time**. A phone can run a small detector locally. An edge server can run a much larger and more accurate one, but only over a network whose delay changes. We study **when a phone should detect locally and when it should offload to the edge**, changing only the network.

## 2. What we did
- Compared a small **on-device** detector (YOLOv8n, mAP 0.447, ~82 ms/frame) with a large **edge** detector (YOLOv8x, mAP 0.647, modelled at 25 ms on an edge GPU).
- Built a **network simulator** with three profiles: stable WiFi, jittery WiFi, LTE-like cellular.
- Implemented five **policies**: always-local, always-offload, rule-based (uses the last round-trip time), learned (depth-5 decision tree), and an oracle upper bound.
- Defined **on-time mAP**: a result that misses the deadline (default 150 ms) counts as no detection, so accuracy and latency are scored together.
- Ran **750 experiments**: 3 networks x 5 policies x 5 deadlines (100-250 ms) x 10 seeds, 1,024 frames each at 10 Hz.

## 3. Results (from the Final Report)
On-time mAP at a 150 ms deadline:

| Policy | Stable WiFi | Jittery WiFi | Cellular |
|---|---|---|---|
| Always-local | 0.447 | 0.447 | 0.447 |
| Always-offload | 0.647 | 0.550 | 0.306 |
| Rule-based | 0.647 | 0.584 | 0.473 |
| Learned (tree) | 0.647 | 0.597 | 0.479 |
| Oracle | 0.647 | 0.618 | 0.548 |

**Findings**
1. On a stable network, offloading always wins (0.647 vs 0.447).
2. On cellular, always-offload (0.306) is *worse* than never offloading (0.447) because too many frames arrive late.
3. A simple rule that watches the last RTT recovers most of the gain (0.473 on cellular).
4. A learned decision tree adds at most 1.3 points over the rule, and a tree trained on WiFi scores 0.432 on cellular, so it does not transfer to an unseen network.
5. The remaining gap to the oracle comes from latency spikes that cannot be predicted from history.

Figures: `figures/bars.png`, `figures/sweep.png`, `figures/timeline.png`, `figures/pipeline.png`.

## 4. What we finished
| Deliverable | Status | Location |
|---|---|---|
| Final report (7 pages) | Done | `report/` |
| Final presentation with speaker notes | Done | `slides/` |
| Figures | Done | `figures/`, regenerate with `scripts/make_figures.py` |
| Output replay video | Done | `demo/output_replay.mp4` |
| Simulator, policies and sweep code | Done | `src/` |
| Interactive live demo | Done | `demo/live_demo.py` |
| Results of the code sweep (750 runs) | Done | `results/runs.csv`, `results/summary.csv` |
| Real-device or real-network traces | Not done (future work) | n/a |

## 5. Run it
```bash
pip install -r requirements.txt
python -m src.run_experiments                     # 750 runs -> results/summary.csv
python demo/live_demo.py --switch                 # live demo: network changes mid-run
python demo/live_demo.py --network cellular --deadline 150
```
The live demo streams frames at 10 Hz and prints, per frame, where each policy ran the detector (LOCAL = YOLOv8n on the phone, EDGE = YOLOv8x offloaded), whether it met the deadline (green tick / red cross), and the running on-time mAP.

To regenerate the report figures: `cd scripts && pip install matplotlib numpy && python make_figures.py`.

## 6. Code layout
| File | Purpose |
|---|---|
| `src/detectors.py` | Detector cost model (mAP and latency of YOLOv8n/x); `run_yolo` shows how to run Ultralytics YOLOv8 |
| `src/network.py` | RTT trace simulator for the three network profiles |
| `src/policies.py` | The five offloading policies |
| `src/evaluate.py` | On-time mAP metric |
| `src/run_experiments.py` | The 750-run sweep |
| `demo/live_demo.py` | Live terminal demo |

**How the code relates to the report numbers.** `src/` is a re-implementation of the pipeline. It uses the project's measured mAP and latency values with simulated network profiles whose parameters are modelling assumptions. It reproduces the *pattern* of the report (offloading wins on stable WiFi, the gap shrinks on jittery WiFi, cellular needs adaptive policies, the oracle is the upper bound) but not its exact figures. For example, on cellular at 150 ms it gives always-offload 0.451, rule-based 0.492, learned 0.493, oracle 0.586, against 0.306, 0.473, 0.479, 0.548 in the report. The report's numbers are the headline results.

## 6b. Measurement scripts (Aliya)
These scripts sit at the top of this folder. They measure real per-frame latency and accuracy with Ultralytics YOLOv8, to go alongside the simulator in `src/`.

| File | Purpose |
|---|---|
| `common.py` | Shared helpers: dataset download (COCO128), JPEG encoding, timing, CSV logging, AR frame budgets |
| `on_device_benchmark.py` | Runs YOLOv8 locally with a limited number of CPU threads (standing in for a phone) and logs per-frame latency |
| `edge_server.py` | FastAPI edge server. `POST /detect` takes a JPEG frame and returns detections plus server-side timings |
| `offload_client.py` | Sends frames to the edge server across JPEG-quality and resolution sweeps, and logs encode, network, server and total latency |
| `accuracy_eval.py` | Computes mAP on original frames (on-device) and on JPEG-compressed, resized frames (edge) |
| `analyze_results.py` | Builds summary tables, the latency CDF, the edge latency breakdown, and the accuracy vs. latency plot |

```bash
python on_device_benchmark.py --models yolov8n.pt yolov8s.pt --imgsz 320 640 --threads 2
python edge_server.py --model yolov8m.pt --port 8000          # on the edge machine
python offload_client.py --server http://<EDGE_IP>:8000 --quality 30 50 70 90 --network wifi_5ghz
python accuracy_eval.py --models yolov8n.pt yolov8m.pt --imgsz 320 640 --quality 30 50 70 90
python analyze_results.py
```
Each script saves its CSV logs and figures in this folder.

## 7. Limitations
Results come from a simulator rather than real LTE/5G traces on a phone; edge GPU time is modelled; one task only; energy is not measured. Related systems such as AccuMO, MARVEL, Frugal Following, OverLay, Furion and Coterie are full systems; this project does not claim to outperform them. It is a controlled, reproducible comparison of when offloading helps.

## Contributors
- **Greeshma Vasudeva Sagar:** simulator, offloading policies and experiment sweep (`src/`), figures, final report, slides, live demo
- **Aliya Kouser Rafiulla:** measurement pipeline (on-device benchmark, edge server and offloading client, accuracy evaluation under JPEG compression, analysis scripts)
