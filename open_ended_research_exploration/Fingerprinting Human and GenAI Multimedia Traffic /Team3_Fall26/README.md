# Fingerprinting Human-GenAI Multimedia Traffic

**Authors:** Nithin Akula, Sahithi Thulluri

## Heuristic baseline

This contribution documents the heuristic baseline for our project,
Fingerprinting Human-to-GenAI Voice Calls from Encrypted Network Traffic.

The heuristic compares each call with typical AI and human traffic profiles
learned from the training calls, without decrypting speech. It uses six
features: log payload byte rate, log uplink/downlink byte ratio, UDP share,
log median positive uplink and downlink payload sizes, and log packet rate.

Each class profile contains the median feature values. Differences are
scaled using the training data's interquartile ranges, with a minimum scale
of 0.1. The call is assigned to the profile with the smaller mean absolute
scaled distance. Profiles and scales are fitted using training calls only.

## Evaluation and interpretation

The heuristic correctly classified 36/40 familiar-app test calls (90%).
That experiment trained on the earliest six calls and tested on the latest
four calls in each of ten conditions.

When entire application families were excluded from training, the heuristic
correctly classified 40/100 calls (40%). Both ChatGPT tiers were excluded
together. The large difference between the two evaluations shows limited
transfer to unseen applications; a high familiar-app score does not
establish general AI-call detection.

For comparison, the transport rule achieved 70/100 overall, identifying
20/50 AI calls and all 50 human calls. The detected AI calls were Claude Paid
and Grok Free, whose selected streams used TCP. The 30 ChatGPT/Gemini AI
calls had selected UDP streams and were missed. These were classification
errors, not missing packet captures. Transport refers to the selected
filtered stream, not necessarily every connection an app makes.

Calls from the same application are related, so these call-level results
should not be treated as independent evidence from 100 different apps.

## Reproducing the heuristic

The project resource submission is tracked in
[PR #97](https://github.com/comic-xr/CoMIC/pull/97). Its source archive
preserves the analysis scripts and derived packet caches.

After downloading and extracting `SOURCE_AND_RESULTS.zip` locally and
installing its documented dependencies, run from the extraction directory:

```bash
python analysis/review_nov01/analyze.py
python analysis/ml/evaluate.py
```

The first script recomputes features and heuristic results from the included
caches. The second compares the heuristic and original conventional models
under the familiar-app and held-out-app protocols. This documentation
addition does not introduce a new training run.

## Team contributions

- **Sahithi Thulluri:** Implemented the heuristic baseline.
- **Nithin Akula:** Implemented the machine learning experiments.
- **Both members:** Collected data and presented the project.
