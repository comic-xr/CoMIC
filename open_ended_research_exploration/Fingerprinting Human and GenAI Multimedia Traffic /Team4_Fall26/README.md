# Reducing GenAI Voice-Call Fingerprinting with Traffic Shaping

CS 692 individual research project, Fall 2026, George Mason University.
**Author:** Purna Adithya Akula.

## Submission contents

| File | Contents |
|---|---|
| [`CS692_Final_Report_IEEE.pdf`](CS692_Final_Report_IEEE.pdf) | Final research report (IEEE format) |
| [`CS692_Final_Presentation.pptx`](CS692_Final_Presentation.pptx) | Final presentation |
| `CODE_AND_RESULTS.zip` | All experiment code, derived Dataset A traces, the reproduction script, final result tables and the report figures (layout in Section 11) |
| [`requirements.txt`](requirements.txt) | Python dependencies |
| [`DATA_AND_PRIVACY.md`](DATA_AND_PRIVACY.md) | What data is published, what was redacted, and every change made to the published copies |
| [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) | Third-party software, licenses and data sources |
| `README.md` | This file |

## 1. Research objective

GenAI voice assistants (ChatGPT, Claude, Gemini, Meta AI, Grok) use the same encrypted transports as voice calls between people. The project asks two questions:

1. **Fingerprinting.** Can a passive observer who sees only the sizes and timing of encrypted packets tell a GenAI voice call from a human voice call?
2. **Defense.** Can traffic shaping hide that signal at an acceptable cost in bandwidth and delay?

**Threat model.** A passive on-path observer can isolate one device's voice media flow but cannot decrypt it. The observer trains a classifier on labeled calls. When we test defenses, the observer retrains on shaped traffic, so the attacker is adaptive.

## 2. Methodology

Code paths are relative to the extracted `CODE_AND_RESULTS/` folder (Section 4).

| Step | What is done | Code |
|---|---|---|
| Voice-flow selection | For each capture, the highest-scoring long-lived two-way flow is selected automatically | `code/phase4_preparation/p4lib.py`, `code/phase6_full50_shaping/p6common.py`, `code/cross_dataset/xd_common.py` |
| Features (16) | Per direction: packet rate, byte rate, median and 95th-percentile payload size, median and 95th-percentile inter-arrival time, 1-second burstiness. Plus uplink/downlink packet ratio and byte ratio. Computed on whole calls and on 10-second windows. No address, port, transport or application field is a feature | `code/final_research_nov11/fr_common.py` (`setb`), `code/cross_dataset/xd_common.py` (`features`) |
| Classifiers | Logistic regression (median imputation, standard scaling) and random forest (200 trees), scikit-learn, fixed settings, seed 692, no tuning or feature selection. Imputation and scaling are fitted on training data only; all windows of a call stay on one side of a split | same files |
| Splits | (i) call-grouped 5-fold within a dataset; (ii) whole-application holdout; (iii) cross-dataset (train on one dataset, test on the other). Metric: balanced accuracy (chance = 0.50) | `code/final_mentor_submission/fm_eval.py`, `fm_whole_app_holdout.py`, `code/cross_dataset/cross_eval.py` |
| Confound tests | All 63 two-group splits of the 7 shared applications; 7-way application identification; metadata-only classifier; single-feature rules (e.g. uplink byte rate) | `code/PROJECT_COMPLETION_AUDIT/scripts/audit_science.py`, `code/cross_dataset/cross_eval.py` |
| Shaping simulation | Trace-driven **offline** simulation. Every real packet is delivered exactly once, never before its capture time, in its original direction. Costs: extra payload bytes and simulated per-packet queueing delay. Screening budget: 150 ms on the worst call's 95th-percentile delay (simulated queueing delay only) | `code/final_research_nov11/fr_shaper.py` |
| Defenses | Fixed-size padding (RFC 6562 principle); adaptive dummy packets (own simulator and the Maybenot simulator); padding + dummies; constant rate (1,400 B every 10 ms per direction); independent UDP adaptation of PriVA-C's published parameters, plus a 4×-rate approximation of our own | `code/final_research_nov11/fr_shaper.py`, `code/mentor_aligned_extension/privac_udp.py`, `code/mentor_aligned_extension/maybenot_run/` |
| Answer boundaries (for pacing) | Three detectors on the call recordings (Silero VAD, energy VAD, faster-whisper word timestamps), median as the central estimate, earliest–latest as the plausible range. **Automated estimates, not ground truth** | `code/PROJECT_COMPLETION_AUDIT/scripts/d3est_transcribe.py`, `d3est_build_estimates.py` |
| Playback-duration pacing | Each answer's downlink packets are released at (answer bytes ÷ estimated playback duration). 45 UDP calls × 5 timing scenarios × 2 modes = 450 simulated calls; 132 classifier evaluations | `code/PROJECT_COMPLETION_AUDIT/scripts/d3est_sensitivity.py` |

## 3. Datasets

| | Dataset A | Dataset B |
|---|---|---|
| Collected by | The author | Nithin Akula and Sahithi Thulluri, independently |
| Calls | 50 (25 GenAI / 25 human) | 100 (50 GenAI / 50 human), 10 calls per condition |
| Applications | ChatGPT free + paid (10), Claude, Gemini, Meta AI, WhatsApp, Messenger, Instagram, Google Meet, Snapchat (5 each) | ChatGPT free + paid, Claude, Gemini, Grok, WhatsApp, Instagram, Google Meet, Snapchat, Zoom |
| Capture | One smartphone; simultaneous packet capture and screen-and-audio recording; the same 4 prerecorded questions in every call | Same question protocol, collected independently; no device or OS information |
| Transport of the selected flow | 45 UDP + 5 TCP (Claude) | 79 UDP + 21 TCP (Claude, Grok, 1 Zoom call) |
| **Published here** | **Derived per-packet traces of the selected voice flow**, inside `CODE_AND_RESULTS.zip` | **Aggregate results only** (published with permission); no raw or per-call data |

**Important confound.** In both datasets every application is entirely GenAI or entirely human, and each application was recorded in one block. The results therefore measure **application fingerprinting**, not application-independent detection of AI speech.

**What is published for Dataset A** (`code/final_research_nov11/cache/`, `code/cross_dataset/cache/datasetA__*`, `code/mentor_aligned_extension/mb_traces/`, `mb_out_v2/`):
- For each call's selected voice flow only: packet timestamps, direction, frame size and payload size, plus flow metadata (transport, server port, scores).
- No packet payloads, no other flows, no audio or video.
- The phone's local IP address is redacted.
- The packet timestamps are absolute, so they reveal when the calls were made. They are kept because converting them changes the simulation outputs (see `DATA_AND_PRIVACY.md`).

**Not published:**
- the raw `.pcapng` captures (they contain device identifiers and all other traffic on the phone);
- the call recordings (they contain the voices of the people on the human calls);
- the speech transcripts;
- any Dataset B raw or per-call data.

`code/final_research_nov11/originals_hash_before.csv` lists the SHA-256 of every raw capture, so an authorized copy can be verified.

**Dataset B access.** Dataset B is not redistributed here. To rerun the cross-dataset experiments:
1. Obtain the 100-call package from its collectors (see Section 10).
2. Place it at `code/external_data/dataset_b/<application folder>/*.pcapng`.

## 4. Installation and extraction

Tested with Python 3.12.2 on Windows 11. Run these commands from this folder, the one that contains `CODE_AND_RESULTS.zip`:

```bash
python -m zipfile -e CODE_AND_RESULTS.zip CODE_AND_RESULTS
python -m pip install -r requirements.txt
```

This creates `CODE_AND_RESULTS/code/` and `CODE_AND_RESULTS/results/`. All paths below are relative to `CODE_AND_RESULTS/`.

**Optional tools:**
- **Wireshark `tshark`.** Needed only to re-parse raw captures. Put it on `PATH` or set the `TSHARK` environment variable.
- **Rust (cargo).** Needed only to re-execute Maybenot. From `CODE_AND_RESULTS/`:
  ```bash
  git clone https://github.com/maybenot-io/maybenot code/mentor_aligned_extension/external/maybenot
  git -C code/mentor_aligned_extension/external/maybenot checkout 539f6457830b8d720af2a0c5b68010fe350e4012
  cargo build --release --manifest-path code/mentor_aligned_extension/maybenot_run/Cargo.toml
  ```
  Then run `python code/mentor_aligned_extension/run_maybenot_on_calls_v2.py`. On Linux or macOS, drop the `.exe` suffix in `EXE` in that script.

## 5. How to run each experiment

Every script resolves its inputs relative to `code/` and writes its outputs next to itself. Run each script from its own folder with `python -B <script>`. Script paths below are relative to `CODE_AND_RESULTS/code/`.

| Experiment (report section) | Script | Needs | Main outputs |
|---|---|---|---|
| Shaper unit tests | `final_research_nov11/test_fr_shaper.py` | nothing | `unit_test_results.csv` |
| PriVA-C adaptation tests | `mentor_aligned_extension/test_privac_udp.py` | nothing | `tests_privac_udp.csv` |
| 20-call baseline (Meta AI vs WhatsApp/Messenger/Instagram) and all shaping defenses (IV, V) | `final_mentor_submission/fm_eval.py` | published Dataset A traces | `final_experiment_results.csv`, `fm_classifier_detail.csv`, `fm_cost_per_call.csv` |
| Playback-duration pacing, 5 timing scenarios × 2 modes (VI) | `PROJECT_COMPLETION_AUDIT/scripts/d3est_sensitivity.py --provisional-estimated-timestamps` | published traces and estimated timestamps | `PROJECT_COMPLETION_AUDIT/D3_ESTIMATED_TIMESTAMPS/sensitivity_*.csv` |
| Bandwidth in kbps (slides) | `PRESENTATION_REVISION_NOV19/analysis/constant_rate_residual_signal.py` | published Dataset A traces | `bandwidth_kbps_20calls.csv` (cross-dataset kbps: `bandwidth_kbps_crossdataset.py`, needs Dataset B) |
| Report figures | `PROJECT_COMPLETION_AUDIT/presentation_build/make_figures.py`, `PROJECT_COMPLETION_AUDIT/presentation_build/review_nov18/make_review_figure.py` | stored numbers (`numbers.json`, `review_numbers.json`) | PNG figures |
| Whole-application holdout on Dataset A (IV) | `final_mentor_submission/fm_whole_app_holdout.py` | raw captures, `analysis/flows.csv` and tshark (not published) | `fm_whole_app_holdout*.csv` |
| Cross-dataset, reverse, metadata-only (IV) | `cross_dataset/cross_eval.py` | Dataset B | `cross_dataset_results.csv`, `metadata_leakage.csv` |
| Cross-dataset shaping (V) | `cross_dataset/shaping_xd.py` | Dataset B + Maybenot build | `traffic_shaping_comparison.csv` |
| Arbitrary groupings, 7-way app ID, leave-one-app-out over 150 calls, single-feature rules, headline recompute | `PROJECT_COMPLETION_AUDIT/scripts/audit_science.py` | Dataset B | `PROJECT_COMPLETION_AUDIT/outputs/*.csv` |
| Answer-boundary estimation (III-E) | `PROJECT_COMPLETION_AUDIT/scripts/d3est_transcribe.py`, `d3est_build_estimates.py`, `d3est_checks.py` | call recordings (not published), faster-whisper, silero-vad | `estimated_timestamps.csv`, `estimated_sync_offsets.csv` |

## 6. Reproducing the report's results

After extraction (Section 4):

```bash
cd CODE_AND_RESULTS/code
python reproduce_dataset_a.py
```

The script copies `code/` to a temporary folder, reruns every experiment in category A below, and compares each regenerated file with the published one. It exits 0 only if every output matches. On the author's machine, all 27 checks passed and every output was byte-identical. That run took about 5 minutes and used the versions in `requirements.txt`.

`fm_eval.py` runs in parallel worker processes. Keep about 4 GB of RAM free: with too little memory, Windows kills a worker and the script stops with `BrokenProcessPool`. If that happens, close other applications and rerun.

### What can be reproduced from this submission

| Category | Results (report section) | Reproducible from this submission? | What you get here |
|---|---|---|---|
| **A. Fully reproducible** | Shaper and PriVA-C unit tests; 20-call Meta AI vs human baseline (IV); all shaping defenses on the 20 calls, i.e. padding, dummies, constant rate, PriVA-C adaptation, plus Maybenot from its stored outputs (V); playback-duration pacing, all 450 simulations (VI); kbps table (slides); the five report figures | **Yes**, with `python reproduce_dataset_a.py` | Code, inputs and outputs; regenerated outputs are byte-identical |
| **B. Needs Dataset B (not distributed)** | Cross-dataset 100/100 and reverse 0.98 / 0.90; Grok/Zoom unseen 1.00; metadata-only 0.70 / 0.76; cross-dataset shaping, including constant rate 0.51 / 0.47 and 77 of 79; the 63 arbitrary groupings; 7-way application ID; leave-one-app-out over 150 calls; uplink byte-rate rule 93/100 | **No**, unless you obtain Dataset B (Section 3) | Code and the stored aggregate outputs |
| **C. Needs the original captures or recordings (not distributed)** | Voice-flow selection from raw `.pcapng` files; whole-application holdout on Dataset A, 0.62 / 0.46 (IV); answer-boundary estimation from call audio (III-E) | **No**. They contain personal data and are not shared | Code; the stored outputs; the derived traces and estimated timestamps that category A uses |
| **D. Needs an external build** | Re-executing the Maybenot simulator | Yes, after building Maybenot (Section 4) | Our Rust runner and the stored Maybenot outputs that category A consumes |

**Notes:**
- **Figures.** The figure scripts plot stored numbers (`numbers.json`, `review_numbers.json`), so the figure check confirms that the plots regenerate, not that the numbers were recomputed.
- **Categories B and C.** Their stored outputs were rerun on the author's machine in an isolated copy of the full project: 16/16 scripts exited 0, and 330 output files were byte-identical to the originals. `results/tables/metrics_manifest.csv` traces every reported metric to its source table.

`results/tables/validation_checks.csv` contains 9 FAIL rows. Each one is explained in that file:
- three are implementations that failed validation and were excluded from every result (Maybenot with its default trace bottleneck; Maybenot's blocking machine, two checks);
- six are file-modification-time checks run on the reproduction copy.

## 7. Main findings

All shaping and pacing results come from **offline trace simulation**. No defense was validated on a live network.

- **Applications are fingerprinted, not AI speech.**
  - Meta AI vs three human-call applications: balanced accuracy 1.00 / 1.00 (logistic regression / random forest) on 20 calls.
  - Train on Dataset A, test on Dataset B: 100/100 calls correct.
  - Whole-application holdout: only 0.62 / 0.46.
  - 24 (LR) and 17 (RF) of 63 arbitrary application groupings transfer as well as GenAI vs human.
  - A single threshold on uplink byte rate classifies 93/100 cross-dataset calls correctly.
- **Padding and dummy traffic do not hide the applications.**
  - They stay within the simulated-delay budget.
  - The stronger classifier keeps balanced accuracy at 0.81 or higher.
- **Constant rate lowers measured accuracy, but that is not privacy.**
  - Configuration: 1,400 B every 10 ms, i.e. 1,120 kbps per direction, +3,685% payload bytes.
  - On 20 calls: 0.53 / 0.67, with a simulated worst-call 95th-percentile delay of 107 ms. Both classifiers still label 17 of 20 calls as human.
  - Across datasets: 0.51 / 0.47 at 2,986 ms of simulated delay. Logistic regression labels 77 of 79 test calls as human.
- **Playback-duration pacing adds no bytes but leaves whole-call accuracy unchanged.**
  - It adds 1.3–3.7 s of simulated 95th-percentile delay to every Meta AI call.
  - Of the applications tested, only Gemini delivers answers well ahead of playback.
- **PriVA-C.**
  - With the published rates, our UDP adaptation exceeds the delay budget (462 ms; 4,886 ms).
  - Random forest falls below chance (0.38) across datasets. Dataset shift is a possible, untested explanation.

## 8. Limitations

- **Application confound.** The application determines the class, so AI speech cannot be separated from application, server or session effects.
- **Small samples.**
  - 5–10 calls per application.
  - The primary comparison has 5 Meta AI calls.
  - Reported intervals treat calls as independent, although calls cluster by application.
- **Offline simulation only.**
  - All delays are simulated queueing delays.
  - The applications could not react to shaping.
  - TCP flows (Claude, Grok, 1 Zoom call) were not shaped.
  - No live-network latency was measured.
- **Automated labels.**
  - Voice flows were selected by rule, without per-call protocol-analyzer confirmation.
  - Answer boundaries and video-to-capture offsets are automated ASR/VAD estimates, not manual annotations.
  - The pacing results are therefore exploratory.
- **Cross-dataset, not cross-device.** Dataset B has no device or OS information.
- **Adapted defenses.**
  - PriVA-C is represented by our independent UDP adaptation. Its TCP proxy was not executed.
  - Maybenot was used only for adaptive padding.
- **Untuned models.** Fixed models do not bound what a stronger or tuned attacker could achieve.
- **Partial reproducibility.** Categories B and C in Section 6 cannot be rerun from this submission alone.

## 9. Third-party software and references

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). No third-party source code is included in this submission.

**Software:**
- Maybenot (MIT / Apache-2.0), used as an external dependency at commit `539f645`.
- PriVA-C (MIT). Only its published parameters were used, in an independent reimplementation.
- scikit-learn, NumPy, SciPy, pandas, Matplotlib.
- faster-whisper and Silero VAD, for answer-boundary estimation.

**References:**
- C. V. Wright et al., USENIX Security 2007; IEEE S&P 2008.
- RFC 6562.
- K. P. Dyer et al., IEEE S&P 2012.
- D. Ahmed et al., "PriVA-C", PoPETs 2026.
- ITU-T Recommendation G.114 (05/2003).

Full citations are in the report.

## 10. Author and acknowledgments

- **Purna Adithya Akula**, author (individual CS 692 project). Dataset A was recorded by the author.

### Acknowledgments
- **Nithin Akula and Sahithi Thulluri** collected Dataset B, the independent 100-call dataset used for every cross-dataset experiment. Dataset B remains their data and is not redistributed here; its aggregate results are published with permission. In the code and result tables it is labeled `dataset_b` (`Dataset B`), and the author's 50-call dataset `dataset_a` (`Dataset A`).
- **Mohamed**, the project mentor, provided guidance on the evaluation design. That includes the payload-size definition, the Meta AI vs WhatsApp/Messenger/Instagram primary comparison, the whole-application holdout test, and the review of the final report. Code comments that cite "Mohamed" refer to this guidance.

## 11. Layout of `CODE_AND_RESULTS.zip`

```
code/                                   scripts and derived Dataset A traces, in the original project layout
code/reproduce_dataset_a.py             one-command reproduction check (Section 6)
code/final_research_nov11/              feature extraction (fr_common.py), shaping simulator (fr_shaper.py), 20-call traces
code/final_mentor_submission/           20-call baseline and shaping evaluation (fm_eval.py), whole-application holdout
code/cross_dataset/                     cross-dataset evaluation and shaping; derived traces of all 50 Dataset A calls
code/mentor_aligned_extension/          PriVA-C UDP adaptation, Maybenot runner and its traces/outputs
code/PROJECT_COMPLETION_AUDIT/          confound tests, answer-boundary estimation, pacing sensitivity, figure scripts
code/PRESENTATION_REVISION_NOV19/       bandwidth (kbps) analysis
code/phase4_preparation/, phase5_corrected_pilot/, phase6_full50_shaping/, phase4_baseline/, meeting_nov5/, D3_PLAYBACK_PACING_FINAL/
                                        helper modules and small input tables used by the scripts above
results/tables/                         final result tables used by the report, plus metrics_manifest.csv
results/figures/                        the five report figures
```

Most folder names under `code/` are kept from the original project, because the scripts locate one another by these relative paths. The cross-dataset folder and the dataset labels were renamed to `cross_dataset`, `dataset_a` and `dataset_b` for consistency (listed in `DATA_AND_PRIVACY.md`).
