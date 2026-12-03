# Accuracy-Latency Trade-offs in On-Device vs. Edge-Offloaded Object Detection for Mobile AR

CS 692 (Mobile Immersive Computing), George Mason University, Prof. Bo Han.
Team: Greeshma Vasudeva Sagar, Aliya Kouser Rafiulla.

## What this project studies
Mobile AR needs object detection that is accurate and on time. A phone can run a small detector locally; an edge server can run a much larger one, but only over a network whose delay varies. We study **when a phone should detect locally and when it should offload**, changing only the network.

## Setup
- **On-device model:** YOLOv8n (mAP 0.447, about 82 ms per frame).
- **Edge model:** YOLOv8x (mAP 0.647; modelled as 25 ms on an edge GPU).
- **Network simulator:** three profiles (stable WiFi, jittery WiFi, LTE-like cellular) with correlated jitter, latency spikes, bandwidth drops and packet loss.
- **Policies:** always-local, always-offload, rule-based (last round-trip time), learned (depth-5 decision tree), oracle (upper bound).
- **Metric:** *on-time mAP*. A result that misses the deadline (default 150 ms) counts as no detection.
- **Experiments:** 3 networks x 5 policies x 5 deadlines (100-250 ms) x 10 seeds = 750 runs of 1,024 frames at 10 Hz.

## Key results (on-time mAP at 150 ms)
| Policy | Stable WiFi | Jittery WiFi | Cellular |
|---|---|---|---|
| Always-local | 0.447 | 0.447 | 0.447 |
| Always-offload | 0.647 | 0.550 | 0.306 |
| Rule-based | 0.647 | 0.584 | 0.473 |
| Learned (tree) | 0.647 | 0.597 | 0.479 |
| Oracle | 0.647 | 0.618 | 0.548 |

Switching beats both fixed strategies on degraded networks; a learned tree adds at most 1.3 points over the rule and does not transfer to an unseen network (0.432); the remaining gap to the oracle comes from latency spikes that cannot be predicted from history.

## Repository contents
```
report/    Final project report (PDF) and LaTeX source
slides/    Final presentation (PPTX, with speaker notes)
figures/   Figures used in the report
demo/      Short animated replay of the benchmark output (MP4)
scripts/   make_figures.py regenerates the bar/sweep/pipeline figures
```
Code for the detectors, the network simulator and the policies: **TODO (add before final pull request).**

## How to reproduce the figures
```bash
cd scripts
pip install matplotlib numpy
python make_figures.py      # writes ../figures/pipeline.png, bars.png, sweep.png
```
`figures/timeline.png` is the 25 s cellular timeline produced by the benchmark run. To rebuild the report, compile `report/report.tex` with pdfLaTeX (figures must be in the same folder or in `figures/`).

## Limitations
Results come from a simulator rather than real LTE/5G traces on a phone; the edge GPU time is modelled; one task only; energy not measured.

## Contributors
- Greeshma Vasudeva Sagar
- Aliya Kouser Rafiulla
