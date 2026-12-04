# report/figures

The figures included by [`../main.tex`](../main.tex) (it sets
`\graphicspath{{figures/}}`). They are versions of the sweep figures drawn by
`research/sweep/report.py`, prepared for the paper; the committed originals, in
PNG and SVG, are in [research/sweep/results/](../../research/sweep/results/README.md).

| Figure | What it shows |
| --- | --- |
| `latency_matrix.png` | Rate-setting stage, ms per frame, for every configuration |
| `model_accuracy.png` | mAP50-95 of the 27 models, ranked within each type |
| `shots_detected.png` | Shots found out of five against ms per frame |
| `make_miss.png` | Make/miss accuracy against ms per frame |
| `shot_category.png` | Shot-category accuracy against ms per frame |
| `distance_error.png` | Distance error in feet against ms per frame |
| `top_15_real_time.png` | The 15 best real-time configurations on each metric |
| `final_top_10.png` | The combined ranking |

To regenerate the underlying charts, run `research/sweep/report.py`
(see [research/sweep/results/](../../research/sweep/results/README.md)).
