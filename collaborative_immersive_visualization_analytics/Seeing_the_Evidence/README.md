# Recovering Explorable Data from XR Analysis Videos

**Team:** Sai Shreyas Venishetty (svenishe@gmu.edu) · Yashwanth Karthikeya Settem (ysettem@gmu.edu)
Department of Computer Science, George Mason University, Fairfax, VA
Course folder: `collaborative_immersive_visualization_analytics/Seeing_the_Evidence`

## 1. Introduction

A collaborator who watches a recording of an analyst working in extended reality (XR) cannot ask the data a new
question when the original application or dataset is not available. This project asks: **how much of the data shown
in an XR session can be recovered from the headset video alone?**

We build 3D charts with the [DxR](https://github.com/ronellsicat/DxR) toolkit in Unity, show them on a **Meta Quest 2**,
and record them with the headset. Eight frames of each recording go to the vision-language model **Qwen3.5-9B**,
fine-tuned with **LoRA**, which writes the chart's complete data table as CSV. Every answer is scored value by value
against the true table.

```
DxR chart spec + CSV ──Unity (DxR on Quest 2)──► headset recording (.mp4)
                                                   │ sample_real_videos.py: 8 frames
                                                   ▼
synthetic charts (our generator) ──LoRA──► Qwen3.5-9B + LoRA ──► data table (CSV) ──► scorer vs. true table
```

**Fair testing.** The model is trained **only on synthetic charts** made by our own code. The names of every test chart
are banned from training (`--strict`), the test charts use random values fixed before recording, and the true tables
are read only by the scorer after the model has answered.

### Results

| Chart type | Test set (never seen in training) | Untrained Qwen3.5-9B | Fine-tuned (ours) |
|---|---|---|---|
| Line, Gapminder | 48 values, within 5 % | 50 % | **100 %** (run 4) |
| Line, new axes D / E / F | 120 random values, within 5 % | 0–81 % (run 4 model) | **58–94 %** (run 6); chart F **94.4 %** |
| Pie, 4 pies (3 new topics) | 30 slices, within 2 percentage points | 67 % | **93 %** (28 / 30), average miss 0.90 pp |
| 3D bar, tested bar chart N | 8 bars, within 5 % relative error | 50 % | **75 %** (6 / 8), average miss 0.18 points |

Details: [`results/line_run4/`](results/line_run4/compare_line.md) (Gapminder line) ·
[`results/line_control/`](results/line_control/README.md) (any line chart) ·
[`results/pie_run2/`](results/pie_run2/README.md) (pie charts) ·
[`results/bar_run1/`](results/bar_run1/README.md) (3D bar chart).

### Team contributions

| Member | Part of the project | Pull request contents |
|---|---|---|
| **Sai Shreyas Venishetty** | **Line charts** (Gapminder line, any-line runs 4–6, test charts A–F) and **3D bar charts** (redesign, generator, DxR test chart, bar run 1), plus the shared pipeline (Unity DxR package, data preparation, training and evaluation code) and this README | `UnityPackage/`, `data_prep/`, `vlm_eval/`, `finetune/`, `finetune_video/`, `control_test/` (line and bar), `ground_truth/` (line and bar), `notebooks/` (line and bar), `results/line_*`, `results/bar_run1/`, `docs/`, `tests/`, `real_clips/`, `README.md` |
| **Yashwanth Karthikeya Settem** | **Pie charts** (pies about any topic, exploded and 3D-disc pies, test pies G–J, pie run 2), plus the final report and presentations | `control_test/` (pie), `ground_truth/control/` (pie), `notebooks/Pie_run2_TEST.ipynb`, `results/pie_run2/`, `report/`, `slides/` |

## 2. Project structure

```
Seeing_the_Evidence/
├── README.md                      this file
├── UnityPackage/com.vlm.dxrcharts/
│   ├── Runtime/DxR/               DxR ported to Unity OpenXR for Quest 2 (grammar, scales, marks, axes, legend)
│   ├── Runtime/App/               chart viewer app: one chart in front of the user, nothing else in view
│   ├── Editor/                    Unity menu "DxR Charts": copy charts, build and run on Quest
│   └── Charts~/                   DxR chart specs (DxRSpecs/) and their data (DxRData/)
├── data_prep/                     downloads public datasets and turns them into DxR specs + true tables
├── ground_truth/                  true tables (CSV), used only for scoring
│   └── control/                   test charts: line A–F, pie G–J, bar N (+ seeds and sha256 in MANIFEST*.json)
├── vlm_eval/                      frame extraction, prompts, scoring, baseline study (untrained VLMs)
├── finetune/                      runs 1–2: Qwen3-VL-8B + LoRA on single images (documentation)
├── finetune_video/                runs 3+: synthetic 8-frame video datasets (line, DxR-like 3D line, pie,
│                                  exploded / 3D-disc pie, 3D grouped bars), LoRA training, evaluation, median voting
├── control_test/                  test-chart generators, DxR spec makers, proof videos and result images
├── notebooks/                     Colab / Kaggle notebooks for each chart type
├── real_clips/                    index of the 8-frame clips sampled from the Quest recordings
├── results/                       result tables, raw model answers and proof images for every run
├── docs/                          step-by-step documentation of every stage
├── tests/                         headless DxR renderer for chart previews
├── report/                        final project report (IEEE format, .pdf and .docx)
└── slides/                        final presentation (.pdf and .pptx with speaker notes) and the bar-chart slides
```

| Key file | Role |
|---|---|
| `finetune_video/make_video_dataset.py` | generates synthetic training clips; `--charts line|linexy|pieany|bar3d`, `--strict` bans all test-chart names |
| `finetune_video/train_video_lora.py` | LoRA fine-tuning of Qwen3.5-9B (Unsloth); checkpoints every 15 steps, resumes after a disconnect |
| `finetune_video/sample_real_videos.py` | turns Quest recordings into 8-frame test clips |
| `finetune_video/eval_median.py` | reads each test clip 9 times (whole clip + 8 leave-one-out clips), takes the median, scores it |
| `control_test/make_dxr_specs.py`, `make_dxr_pie_specs.py`, `make_dxr_bar_tests.py` | write the test charts into the Unity package as DxR specs |
| `control_test/make_proof_video.py` | proof video and result image: recording, the 8 frames, true vs recovered values |

## 3. Quick start

### Install

* **Unity 2022.3** with Android build support and OpenXR, a **Meta Quest 2** in developer mode, and `adb`
  (Android platform tools).
* **Python 3.10+** with `numpy`, `matplotlib` and `pillow`, plus `ffmpeg`:
  ```bash
  pip install numpy matplotlib pillow
  brew install ffmpeg            # macOS; on Linux: sudo apt install ffmpeg
  ```
* **Google Colab** with a GPU for training and testing (L4 or A100 recommended; T4 works with 4-bit loading).
  The notebooks install `unsloth`, `trl` and `torch` themselves.

### Run

1. **Show a chart on the Quest.** Copy `UnityPackage/com.vlm.dxrcharts` into `<your Unity project>/Packages/`.
   Add the test charts:
   ```bash
   python3 control_test/make_dxr_specs.py      --package <project>/Packages/com.vlm.dxrcharts   # line charts
   python3 control_test/make_dxr_pie_specs.py  --package <project>/Packages/com.vlm.dxrcharts   # pie charts
   python3 control_test/make_dxr_bar_tests.py  --package <project>/Packages/com.vlm.dxrcharts   # 3D bar chart N
   ```
   In Unity: **DxR Charts → Copy charts to StreamingAssets**, then **DxR Charts → 4. Build and Run on Quest**.
2. **Record** each chart with the Quest's video capture: a slow 20-second walk-around, chart filling 60–80 % of the view.
   Copy the videos to the computer and name each one after its test chart:
   ```bash
   adb shell ls -t /sdcard/Oculus/VideoShots/ | head -4
   adb pull /sdcard/Oculus/VideoShots/<file>.mp4 bar3d_control_N.mp4
   ```
3. **Train and test in Colab.** Open the notebook for the chart type and run the cells in order; each one generates the
   synthetic training set, trains the LoRA adapter, takes the recordings as test input, reads the tables and scores
   them:

   | Chart | Notebook |
   |---|---|
   | Line, Gapminder | `notebooks/Run4_line_colab.ipynb` (or `Run4_line_kaggle.ipynb`) |
   | Line, any axes | `notebooks/Control_any_line_test.ipynb` |
   | Pie | `notebooks/Pie_run2_TEST.ipynb` |
   | 3D bar | `notebooks/Bar3D_run1c.ipynb` |

**Model and training settings:** Qwen3.5-9B, LoRA rank 16 on vision and language layers (Unsloth), batch 1 with
8-step gradient accumulation, learning rate 2e-4, AdamW 8-bit; 4-bit on T4 / L4, 16-bit bf16 on A100; 640–800 px frames.
More detail: [docs/7_compute_and_reproduce.md](docs/7_compute_and_reproduce.md).

## 4. References

1. R. Sicat, J. Li, J. Choi, M. Cordeil, W.-K. Jeong, B. Bach and H. Pfister, "DXR: A Toolkit for Building Immersive
   Data Visualizations," *IEEE Transactions on Visualization and Computer Graphics*, 25(1), 2019.
   Code: https://github.com/ronellsicat/DxR (ported to OpenXR / Quest 2 in `UnityPackage/`).
2. Qwen Team, Qwen3.5 and Qwen3-VL vision-language models, https://github.com/QwenLM.
3. E. J. Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models," *ICLR*, 2022.
4. Unsloth, fast LoRA fine-tuning, https://github.com/unslothai/unsloth.
5. Public datasets used for the first charts: Gapminder life expectancy, Kaggle video game sales, diamonds,
   air passengers and Palmer penguins (see `data_prep/`).

The full reference list is in the report.

## 5. Notes

* **Not included** (too large for GitHub): the raw Quest recordings, the generated training data and the trained LoRA
  adapters. All training data is regenerated by the scripts, and every adapter can be retrained with the notebooks.
* **Metrics.** *Within 5 %*: share of true values read within 5 % of the true value; a missing value counts as wrong.
  For pies we use *within 2 percentage points* of the true share, because 5 % of a small slice is a fraction of a point.
  We chose that threshold after seeing the results, so we also report the strict 5 % score (47 % fine-tuned, 27 %
  untrained). See [docs/6_scoring_and_metrics.md](docs/6_scoring_and_metrics.md).
* **Compute.** Long runs on free Colab GPUs can be cut off; training therefore saves a checkpoint to Google Drive every
  15 steps. On an A100, pie run 2 took 26 minutes instead of about 6 hours on a T4.
* **Limitations.** The test sets are small (one recording per chart). Line charts D and E still read slightly high
  because of 3D parallax. All results use one model family (Qwen3.5-9B, LoRA rank 16).
