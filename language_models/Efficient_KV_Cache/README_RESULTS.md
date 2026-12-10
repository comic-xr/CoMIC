# D-REAL: Experimental Results and Final Artifacts

**Project:** Efficient KV Cache Management for Vision-Language Models  
**Course:** CS 692, George Mason University  
**Professor:** Dr. Bo Han

**Team contributors**
- Shreya Thaniparthi
- Bavithirai Vasugui Mathiazhagan

## Overview

D-REAL investigates region-aware KV-cache retention for visual question answering with Qwen2.5-VL-3B-Instruct. The project compares a REAL-inspired attention-selection baseline with spatial and attention-ranked retention policies.

The baseline is an adaptation inspired by REAL, rather than a reproduction of every component of the published method. The goal is to study which image and text positions should remain when the available cache budget is limited.

## Submission Organization

This README documents the experimental results and final artifacts submitted by Bavithirai in [PR #98](https://github.com/comic-xr/CoMIC/pull/98).

The jointly developed implementation, evaluation scripts, validation scripts, dependencies, and main setup documentation are submitted by Shreya in [PR #82](https://github.com/comic-xr/CoMIC/pull/82). Until both pull requests are merged, the code and results are available through their respective pull requests and forks.

All files in this submission are directly inside `language_models/Efficient_KV_Cache/`. The CSV and JSON files are recorded experiment outputs; they are not the input image dataset.

## Final Artifacts

- [Final report](CS692_final_report.pdf)
- [Final presentation](DREAL_Final_Project_Presentation.pptx)

## Main Result Files

| File | Contents |
|---|---|
| `dreal_50_cap64.csv` | Development evaluation of Full KV and the REAL-inspired baseline at capacity 64 |
| `dreal_50_cap64_yellow_blank.csv` | Yellow blank-panel control evaluation |
| `dreal_region_full50.csv` | Spatial region-retention evaluation |
| `dreal_region_ranked_full50.csv` | Attention-ranked region-retention evaluation |
| `dreal_50_cap128.csv` | Baseline capacity-128 evaluation |
| `dreal_region_ranked_cap128.csv` | Original ranked-policy capacity-128 evaluation |
| `dreal_fullkv_holdout50.csv` | Full KV holdout reference |
| `dreal_baseline_holdout50.csv` | Compressed baseline holdout evaluation |
| `dreal_region_ranked_holdout50.csv` | Original ranked-policy holdout evaluation |
| `dreal_region_ranked_quota8_dev50.csv` | Original-image reservation quota of 8 |
| `dreal_region_ranked_quota16_dev50.csv` | Original-image reservation quota of 16 |
| `dreal_region_ranked_quota28_dev50.csv` | Original-image reservation quota of 28 |

Additional files record adaptive policies, V5-V9 experiments, matched comparisons, pilot runs, capacity-256 experiments, and numerical validation. Filenames identify separate configurations; these should not be combined into a single accuracy score. JSON summaries are included where available.

## Experimental Setup

- Model: Qwen2.5-VL-3B-Instruct.
- Source dataset: TextVQA validation split.
- Development sample: 50 examples.
- Holdout sample: 50 separate examples.
- Image conditions: clean/white blank, yellow blank, and irrelevant-text distractor, as applicable to each experiment.
- Environment: GMU Hopper cluster with an NVIDIA A100 80 GB GPU.
- Evaluation: normalized exact-match accuracy, not the official TextVQA consensus scoring metric.

For the original capacity-64 policy, 32 recent positions and 32 selected older positions are retained per KV head. The attention-ranked region policy reserves up to 24 older original-image positions within that older-position budget and fills remaining slots from other eligible candidates.

Capacity refers to retained positions immediately after prompt-cache compression. Generated tokens subsequently extend the cache.

## Main Findings

The following figures refer to the original ranked-policy experiments under the distractor condition.

| Method | Development, capacity 64 | Holdout, capacity 64 |
|---|---:|---:|
| Full KV reference | 74% | 86% |
| REAL-inspired baseline | 54% | 66% |
| Attention-ranked D-REAL | 62% | 66% |

On the development set, the original ranked policy recovers four baseline errors without introducing a regression: an eight-percentage-point gain. The two-sided exact McNemar p-value is 0.125, so this small-sample gain does not establish statistical significance.

At capacity 128, the original baseline and ranked policy both reach 72% development accuracy, compared with 74% for Full KV. The lack of an improvement on the independent capacity-64 holdout sample limits claims about generalization.

Later policy variants and matched controls are recorded separately in the V7, Q48, and matched-comparison files. Their outcomes should be interpreted using the corresponding settings in the implementation documentation.

## Inspecting the Saved Results

The saved CSV files can be opened in a spreadsheet application or inspected with Python's standard library. For example, run this from the assigned project directory:

```python
import csv

with open("dreal_region_ranked_holdout50.csv", newline="", encoding="utf-8") as handle:
    reader = csv.DictReader(handle)
    print("Columns:", reader.fieldnames)
    for index, row in enumerate(reader):
        print(row)
        if index == 4:
            break
```

When comparing predictions, match example identifiers, image conditions, and methods. Some files include multiple methods or conditions for each example, so a row count alone is not the number of unique questions.

## Reproducing Model Experiments

Use the implementation and installation instructions in [PR #82](https://github.com/comic-xr/CoMIC/pull/82). A compatible CUDA GPU environment and the model dependencies are required; the CSV inspection above does not require a GPU.

Once the implementation is available locally, the original experiment entry points include:

```bash
python scripts/evaluate_dreal_50_cap64.py
python scripts/evaluate_region_ranked_full50.py
python scripts/evaluate_region_ranked_cap128.py
python scripts/evaluate_fullkv_holdout50.py
python scripts/evaluate_baseline_holdout50.py
python scripts/evaluate_region_ranked_holdout50.py
```

Check model, dataset, output, and cluster paths before running. Scripts may write new outputs into a local `results/` directory; the archived outputs linked in this README are stored directly in the assigned repository directory.

## Dataset Source and Preparation

Source: [lmms-lab/TextVQA](https://huggingface.co/datasets/lmms-lab/textvqa).

The companion implementation includes dataset preparation scripts:

```bash
python scripts/create_distractor_pairs_50.py
python scripts/create_distractor_pairs_holdout.py
python scripts/create_yellow_blank.py
```

The first 50 selected validation examples form the development sample, and the next 50 form the holdout sample. The scripts construct the image-panel conditions used for evaluation.

Generated input images and their metadata are not included in this results submission. Source access and generation instructions are provided through the companion implementation. This availability note does not assert that generation instructions replace the course requirement to submit datasets.

## Limitations

These experiments use a small sample and one model. Development improvements do not necessarily transfer to holdout examples. The method uses known image-region boundaries. Retained-position reductions should not be interpreted as measured end-to-end speedups or equivalent reductions in total GPU memory.

Both team members contributed to the project. The separate pull requests organize the submitted materials and do not imply exclusive authorship of jointly developed work.
