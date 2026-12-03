# Measuring Commercial AI Companion Systems

**Contributors:** Ying Tang 50%, YuZhou Zhong 50%  
**Course:** CS692, George Mason University

This project measures response delivery and empathy for GPT-5.6 Sol and Claude Sonnet 5.5. It uses 24 matched contexts, ambiguous and explicit wording, and five trials per prompt. The study includes 480 baseline replies, 1,920 stated-budget replies, and 960 GPT streaming-cutoff trials. Budgets are 20, 15, 7 and 3 seconds.

## Files

All repository files belong directly in the existing `measurement/AI_Companion_Systems/` directory.

| File | Contents |
| --- | --- |
| `code.zip` | Collection, prompt preparation, EPITOME scoring, cloud judging, evidence review, verification and plotting scripts, dependency specifications and component READMEs |
| `data.zip` | Source datasets, frozen prompt selections and schedules, saved responses, timestamped cutoff records, scores, review audits and calibration labels |
| `figures.zip` | The final report's 11 figures in PNG and SVG formats |
| `final_report.pdf` | Final project report |
| `final_slides.pptx` | Final presentation: Final Presentation – Revised |
| `reproduce.py` | Archive validation, working-project extraction and analysis entry point |

The archives preserve the scripts' relative input paths. The runner extracts them outside this repository directory.

## Reproduce the report

Use Python 3.11 or later. The numerical checks use only the Python standard library:

```sh
python reproduce.py --check
```

The command verifies 64 checks covering dataset counts, response/score joins, reported means, cutoff delivery, truncation counts and public-label agreement. It prints the working directory containing the extracted resources.

To regenerate Figures 1-11:

```sh
python -m pip install numpy==2.4.6 matplotlib==3.11.2
python reproduce.py --figures
```

The command prints the output location. These operations use the included experimental records and make no online model requests.

## Components and report mapping

Paths below refer to the extracted working project.

| Component | Location | Report |
| --- | --- | --- |
| Dataset selection and matched prompts | `reproduction/prepare_dataset.py`, `Implicit-suicide-detection/`, `eight_scenarios/`, `38_48prompt_matched_prompts/` | Section 3.1 |
| GPT and Claude baselines | `792_/`, `claude_collection_package/` | Sections 3.1 and 4 |
| Local EPITOME scorer and human-label calibration | `empathy_eval/`, `reproduction/score_local.py` | Section 3.2 |
| Stated-budget collection | `reproduction/web_pipeline.py`, `reproduction/collect_claude.py`, `experiment_time_budget_20261114_gpt/`, `claude_time_budget_deliverables/` | Section 3.3 |
| Stated-budget cloud scoring and evidence review | `gpt_time_budget_scoring_20261115/`, `claude_time_budget_scoring_20261115/` | Sections 3.2 and 4.2 |
| Streaming-cutoff collection | `experiment_hard_cutoff_20261115_gpt/` | Sections 3.3 and 4 |
| Unified judge comparison | `gpt_hard_cutoff_scoring_20261116/` | Section 4.2 |
| Report checks and figures | `reproduction/verify_report.py`, `deliverables/final/analysis/`, `deliverables/final/figures/` | Tables 1-2 and Figures 1-11 |

## Run collection or scoring

Extract the working project to a location of your choice:

```sh
python reproduce.py --extract /tmp/cs692_work
```

The extracted root README gives the exact baseline, budget-collection, scoring and plotting commands. GPT stated-budget collection and judging use the web interface, Claude stated-budget collection uses Claude Code, and GPT streaming cutoff and unified judging use Codex app-server. Online runs require authenticated accounts and the selected models.

Each trial sends one emotional-support prompt in a fresh session and saves the reply and timing. Baseline trials send the original prompt; stated-budget trials add a time instruction without enforcing a deadline; streaming-cutoff trials retain only text received before the deadline and request cancellation.

GPT baseline and cutoff collectors accept `--codex-bin PATH` (or `CODEX_BIN`) and an optional `--codex-home PATH`; by default they use the current user's authentication environment. The cutoff collector creates its empty workspace automatically. From the extracted project, use `python experiment_hard_cutoff_20261115_gpt/collect.py --dry-run` to validate its schedule offline, then `python experiment_hard_cutoff_20261115_gpt/collect.py --output-dir reruns/gpt_cutoff --workers 4` to collect fresh trials. The output directory keeps new results separate from the included records. The cutoff collector requires macOS/Linux for file locking.

For local scoring, install `empathy_eval/requirements.lock.txt` and run `empathy_eval/download_models.py`. Checkpoint sources and hashes are in `empathy_eval/models/manifest.json`. The downloader obtains approximately 3.03 GB of weights. Scoring uses a 512-token limit.

The input dataset's license declaration is in `Implicit-suicide-detection/README.md`. Upstream scorer source and license files are included under `empathy_eval/vendor/`.
