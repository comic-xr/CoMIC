# Fingerprinting Human-to-GenAI Voice Calls from Encrypted Network Traffic

**Course:** CS 692, Fall 2026  
**Contributors:** [Nithin Akula](https://github.com/nithinakula308) and [Sahithi Thulluri](https://github.com/SahithiThulluri)  
**Assigned CoMIC directory:** `Team3_Fall26`  
**Earlier dataset/report identifier:** Team 15

## Overview

This project investigates whether observable network traffic can distinguish human-to-generative-AI voice calls from human-to-human calls without decrypting the conversation. We study packet payload sizes, traffic rates, direction ratios, transport, and time-ordered traffic sequences. The central evaluation excludes an entire application family from training to examine generalization beyond familiar apps.

## Contributions

- **Both members:** Collected the call dataset and presented the project.
- **Sahithi Thulluri:** Developed the heuristic baseline.
- **Nithin Akula:** Developed the machine learning experiments and comparisons.

Each member must create their own pull request. Shared work is credited to both contributors; Sahithi's verified GitHub account is `SahithiThulluri`.

## Files in this check-in

| File | Purpose |
|---|---|
| `SOURCE_AND_RESULTS.zip` | Recovered Python source, derived packet caches, features, saved predictions, and model artifacts, preserving their original relative paths. |
| `ARCHIVE_CONTENTS.csv` | Sizes and SHA-256 hashes for the files inside the source archive. |
| `requirements.txt` | Dependencies for running the analysis and training scripts. |
| `verify_results.py` | Standard-library check of saved prediction totals and the reported agreement on detected AI calls. |
| `RESULTS_SUMMARY.csv` | Call-count accuracy totals recomputed from the saved predictions. |
| `DATASET_INDEX.csv` | Call-level metadata and Drive links to 100 captures, videos, and timing files. |
| `TIMING_REVIEW_SUMMARY.md` | Recovered annotation method and known exceptions requiring review. |
| `FINAL_REPORT.pdf` | Final IEEE-format report: seven main-content pages, followed by references and supplementary appendices. |
| `FINAL_PRESENTATION.pdf` | Twelve-slide presentation supplied by the authors on December 2, 2026; unchanged PDF copy. |

The final report was updated for the December 10 check-in using the recovered expanded advisor-feedback revision. It has seven main-content pages, references on page eight, and supplementary pooled/frozen tests on page nine. Its title matches the official project title, and recording-derived automatic timing is explicitly qualified. The twelve-slide presentation remains the author-supplied December 2 PDF; the editable PowerPoint can be added if available. The archival code is included as a ZIP to keep this GitHub directory flat under the course's no-new-directories instruction. Extracting it locally for execution is separate from adding new directories to GitHub. Do not commit the extracted `analysis/` directory unless the course staff permits that layout.

## Dataset

The main collection contains **100 calls: 50 human-to-AI and 50 human-to-human**.

| Condition | Class | Calls |
|---|---|---:|
| ChatGPT Free | AI | 10 |
| ChatGPT Paid | AI | 10 |
| Claude Paid | AI | 10 |
| Gemini Free | AI | 10 |
| Grok Free | AI | 10 |
| Google Meet | Human | 10 |
| Instagram | Human | 10 |
| Snapchat | Human | 10 |
| WhatsApp | Human | 10 |
| Zoom | Human | 10 |

Ten conditions represent nine app families because both ChatGPT tiers form one family in the held-out-app experiment.

[Open the shared Team 15 dataset](https://drive.google.com/drive/folders/1hGpMZBAlIB3A8k4w5hTdhoOJWyAQIsx0).

The Drive listing contains 100 `.pcapng` captures, 100 `.MOV` recordings, 100 timing files, ten app-level label CSVs, and four question MP3 files. `DATASET_INDEX.csv` links to each call's three files. Unknown app-version, device, and other-network metadata is left blank. The listing and filename matches were checked during recovery; this does not replace full content validation.

### Capture setup

An Android phone connected to a Mac's Wi-Fi hotspot. The Mac received internet through a wired Ethernet adapter. Wireshark captured the shared interface, and prerecorded question clips provided consistent prompts. Recordings supplied conversation-timing annotations.

### Timing and recording qualifications

Timing files contain automatic speech-based estimates relative to video start, not manually verified or frame-accurate boundaries. See `TIMING_REVIEW_SUMMARY.md` for exceptions. Full-conversation analysis uses recording-assisted boundaries that a passive network observer would not have. The recovered notes describe the Drive videos as compressed copies, with 19 at approximately 24-30 fps; not every uploaded video is 60 fps.

## Methods

The selected stream is sustained traffic with positive payload in both directions, grouped by transport, remote address, and remote port. UDP payload is `udp.length - 8`; TCP payload is `tcp.len`. UDP port-443 packets with payload lengths 1-40 bytes are masked as control-sized traffic before selection.

The six conventional features are log-transformed payload byte rate, log uplink/downlink byte ratio, UDP byte share, log median positive uplink payload, log median positive downlink payload, and log packet rate. Since a selected candidate contains one transport, UDP share is effectively binary. A nearest-profile heuristic is compared with logistic regression and random forest. Sequence models use one-second directional traffic bins with an LSTM or CNN-LSTM.

The transport baseline fits a depth-one decision tree using only UDP share within each training fold. The refined conventional models try feature combinations using inner app-grouped validation. This refinement followed inspection of the UDP baseline and is exploratory.

### Evaluation protocols

- **Primary:** Leave one whole application family out, fit on the remaining families, and test the excluded family. Repeating across nine families yields 100 predictions. Both ChatGPT tiers are excluded together.
- **Familiar apps:** Earliest six calls per condition train and latest four test, giving 60 training and 40 test calls.
- **Opening windows:** First 10, 30, and 60 seconds from capture start, which can include app launch and setup. These are not connected-call detection delays.
- **Supplementary:** Pooled and frozen-model Team 16 checks. The available external set has 25 AI calls only. Its raw captures are not included in this Team 15 Drive folder; supplementary extraction/retraining therefore needs that separate dataset.

## Main saved results

Full-call, whole-app-held-out predictions:

| Method | Correct / total | Accuracy |
|---|---:|---:|
| Always AI | 50/100 | 50% |
| UDP-share rule | 70/100 | 70% |
| Profile heuristic | 40/100 | 40% |
| Logistic regression, original | 51/100 | 51% |
| Random forest, original | 50/100 | 50% |
| Logistic regression, refined | 60/100 | 60% |
| Random forest, refined | 60/100 | 60% |
| LSTM | 55/100 | 55% |
| CNN-LSTM | 60/100 | 60% |

The UDP rule identifies 20/50 AI calls, giving **40% AI recall**, and correctly labels all 50 human calls. Refined LR, refined RF, LSTM, and CNN-LSTM identify those same 20 Claude/Grok AI calls and miss the 30 selected-UDP ChatGPT/Gemini AI calls. Their human-call errors differ. These are classification failures, not missing captures.

Both sequence models score 40/40 on familiar-app full-call tests; that result does not establish unseen-app detection. The nominal independent-call Wilson interval for 60/100 is approximately 50.2-69.1%. Calls from the same app are related, and the interval is not adjusted for that dependence. The main interpretation is limited transfer across apps, consistent with transport-associated application patterns rather than a demonstrated universal AI signature.

## Running the checks and experiments

### 1. Inspect the published predictions without installing packages

From this folder, run:

```bash
python3 verify_results.py
```

This reads JSON directly from the ZIP, checks the 100 unique predictions per method, recomputes accuracy, and verifies the 20 shared AI detections. It does not retrain models or establish that every raw packet was captured correctly.

### 2. Prepare a local analysis workspace

Use Python 3.12 and run the following from this directory in your local copy:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m zipfile -e SOURCE_AND_RESULTS.zip .
```

The archive restores the original `analysis/ml` and `analysis/review_nov01` paths. The packet cache is derived metadata; the raw captures and recordings remain in Drive. Extracting the archive locally is needed for the original scripts, and should not be confused with uploading extra GitHub directories.

### 3. Recompute features and the heuristic from included packet caches

```bash
python analysis/review_nov01/analyze.py
```

The cache supplies packet fields, labels, epoch alignment, and timing events, so this route does not need video downloads or the original Mac's absolute dataset path.

### 4. Conventional models

```bash
python analysis/ml/evaluate.py
python analysis/ml/build_models.py
python analysis/ml/refine_full_calls.py
```

`evaluate.py` compares original LR/RF and the heuristic for the familiar and held-out protocols. `build_models.py` saves the familiar-app 60/40 models. `refine_full_calls.py` evaluates refined LR/RF on full calls with nested app-grouped validation.

### 5. Sequence models and the full held-out comparison

```bash
python analysis/ml/sequence_models.py
python analysis/ml/held_out_all.py
```

The first command trains/saves familiar-app sequence models. The second retrains both sequence models within each held-out-app round and evaluates the constant/transport baselines for all four windows. It takes longer than checking saved predictions. Sequence settings are 40 epochs, batch size 12, seed 42, AdamW learning rate 0.003, LSTM hidden size 16, and 12 convolution filters with kernel width 3 for CNN-LSTM.

### 6. Prediction with conventional saved models

```bash
python analysis/ml/predict.py analysis/review_nov01/features.json --window full
```

This outputs predictions for supplied feature records. Accuracy claims must still use the documented disjoint test set, not all calls supplied to a prediction command.

### Environment and execution qualifications

The recovered conventional model archive records **scikit-learn 1.9.1**. Loading a serialized sklearn model across versions is not a supported reproducibility strategy; match that version when available, or retrain from the included features. The requirements give dependency ranges for fresh execution and are not a recovered lockfile. Exact original NumPy/PyTorch versions were not preserved in the recovered metadata. Numerical results can vary by package version and hardware.

During submission preparation, saved result counts, prediction identity agreement, archive checksums, and Python syntax were checked. Full training has not been rerun during this packaging step. Training commands write result/model files in the extracted workspace; the ZIP retains the recovered originals.

Raw extraction scripts remain in the archive for provenance. `extract.py` expects the original Mac dataset path, phone-address convention, Wireshark location, video metadata, and mapping format. It is not a portable one-command raw-data ingestion tool. Use the included caches for the documented reproduction route; adapting raw extraction requires checking those inputs and revalidating labels and timing alignment. The original `build_pdf.py` additionally uses report-generation dependencies and is not required to run the classification experiments.

## Submission status

Final resource update for Team3_Fall26 on December 10, 2026. The expanded final report and presentation are included, and the raw dataset is linked through Drive. Nithin’s resource submission is PR #97; Sahithi’s heuristic documentation contribution is PR #99. Both README contributions should be retained when integrating the pull requests. Full model retraining has not been repeated during packaging. No historical-archive evaluation is claimed as a completed validated test. Each teammate remains responsible for their own pull request and submission screenshot.
