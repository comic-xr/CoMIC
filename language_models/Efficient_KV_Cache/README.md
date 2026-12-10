# Efficient KV Cache Management for Vision-Language Models

**Authors:** Shreya Thaniparthi, Bavithirai Vasugui Mathiazhagan

**Course:** CS 692 - Mobile Immersive Computing

## Project Overview

In this project, we study how visual distractions affect
KV cache compression in vision-language models. We use
a REAL-inspired baseline and extend it by introducing
region-aware token selection, which we call D-REAL
(Distractor-Aware Region Retention).

The main idea is to retain more relevant tokens from
the original image without increasing the cache budget.
We experimented with different cache capacities, token
quotas and attention scoring methods to understand how
these changes affect model accuracy.

## Project Files

- `real_v/` - Attention capture and KV cache selection methods.
- `scripts/` - Dataset preparation and experiment scripts.
- `results/` - CSV and JSON files containing experiment results.
- `validation/` - Scripts used to verify model and cache behavior.
- `requirements.txt` - Required Python packages.

We also included earlier versions of our implementation
to show the different approaches we experimented with
during the project.

## Experimental Setup

We used the Qwen2.5-VL-3B-Instruct model and the TextVQA
validation dataset for our experiments.

- Development set: 50 examples
- Holdout set: 50 separate examples
- Cache capacities: 64 and 128
- GPU: NVIDIA A100 80GB
- Python: 3.10.13
- CUDA: 12.4
- Flash Attention: 2.7.2.post1

We ran our experiments on the Hopper cluster at
George Mason University.

## Installation

Set up a Python 3.10 environment and install PyTorch
with CUDA 12.4 support.

    python -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124

Install the remaining packages.

    python -m pip install -r requirements.txt

Install Flash Attention.

    python -m pip install packaging ninja einops
    python -m pip install flash-attn==2.7.2.post1 --no-build-isolation

A compatible NVIDIA GPU and CUDA environment are needed
to run the model.

## Dataset Preparation

We used images and questions from the TextVQA validation
dataset. For each example, we added a panel next to the
original image. We used blank panels and panels containing
unrelated text to study the effect of visual distraction.

Dataset:
https://huggingface.co/datasets/lmms-lab/textvqa

The datasets can be generated using the following scripts
from the project directory.

    python scripts/create_distractor_pairs_50.py
    python scripts/create_distractor_pairs_holdout.py
    python scripts/create_yellow_blank.py

The first 50 examples are used for development and the
next 50 examples are used for holdout evaluation.

The local project package includes the generated datasets
and their metadata. Dataset generation scripts are also
provided. Public image redistribution is pending verification.

## Running the Experiments

The following scripts can be used to reproduce the main
experiments in a configured GPU environment.

### Development Set

    python scripts/evaluate_dreal_50_cap64.py
    python scripts/evaluate_region_ranked_full50.py
    python scripts/evaluate_region_v7_b_dev50.py
    python scripts/evaluate_region_ranked_cap128_q48.py

### Holdout Set

    python scripts/evaluate_fullkv_holdout50.py
    python scripts/evaluate_baseline_holdout50.py
    python scripts/evaluate_region_v7_b_holdout50.py
    python scripts/evaluate_region_ranked_cap128_q48_holdout50.py

### Additional Comparisons

    python scripts/evaluate_matched_cap64_holdout50.py
    python scripts/evaluate_matched_cap64_recent_holdout50.py
    python scripts/evaluate_matched_cap128_holdout50.py

We have also included the SLURM scripts used for our
experiments. The account, GPU settings and Python
environment may need to be changed depending on the
cluster being used.

Create a logs directory before submitting SLURM jobs.

    mkdir -p logs

## Results

The following table shows the accuracy for the
distractor condition.

| Method | Development | Holdout |
|---|---:|---:|
| Full KV Cache | 74% | 86% |
| REAL-inspired Baseline (64) | 54% | 66% |
| Original D-REAL (64) | 62% | 66% |
| D-REAL V7-B (64) | 70% | 66% |
| D-REAL Q48 (128) | 74% | 76% |

We also compared different scoring methods and region
quotas using the holdout set.

| Capacity | Scoring | Quota | Accuracy |
|---|---|---:|---:|
| 64 | Recent Mean | 0 | 70% |
| 64 | Question Max | 0 | 64% |
| 64 | Question Max | 32 | 66% |
| 128 | Recent Mean | 0 | 76% |
| 128 | Recent Mean | 48 | 76% |

Accuracy was calculated using normalized exact match
and not the official TextVQA evaluation metric.

## Observations

We observed that reserving cache space for original
image tokens helped improve accuracy on the development
set at a cache capacity of 64.

However, the same improvement was not observed on the
holdout set. The additional comparisons showed that
region-aware selection helped retain more original
image tokens, but this did not always improve accuracy.

At a capacity of 128, the selected D-REAL configuration
achieved 76% accuracy on the holdout set, which was the
same as the matched configuration without a region quota.

## Limitations and Future Work

Our experiments were conducted on a limited number of
examples. The current implementation also uses known
image boundaries to separate the original image from
the distractor panel.

The cache capacities refer to the number of retained
positions after prefill compression. The cache continues
to grow during decoding.

In future work, we would like to evaluate the approach
on larger datasets and explore automatic identification
of relevant image regions.

## Note

We updated the submission scripts to remove personal
filesystem paths. These changes do not modify the recorded results.
