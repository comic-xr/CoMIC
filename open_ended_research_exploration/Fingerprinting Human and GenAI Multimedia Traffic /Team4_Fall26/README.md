# Reducing GenAI Voice-Call Fingerprinting with Traffic Shaping

CS 692 individual research project, Fall 2026, George Mason University.
**Author:** Purna Adithya Akula (individual project).

- Final report (IEEE format): [`CS692_Final_Report_IEEE.pdf`](CS692_Final_Report_IEEE.pdf)
- Presentation: [`CS692_Final_Presentation.pptx`](CS692_Final_Presentation.pptx)

> **Submission status (initial check-in, 3 Dec 2026).** This initial pull request contains the final report, the presentation and this README. The experiment code, derived Dataset A traces, result tables and figures will be added in the final pull request once the course's directory requirements are confirmed.

## 1. Research objective

GenAI voice assistants (ChatGPT, Claude, Gemini, Meta AI, Grok) use the same encrypted transports as voice calls between people. The project asks two questions:

1. **Fingerprinting.** Can a passive observer who sees only the sizes and timing of encrypted packets tell a GenAI voice call from a human voice call?
2. **Defense.** Can traffic shaping hide that signal at an acceptable cost in bandwidth and delay?

**Threat model.** A passive on-path observer can isolate one device's voice media flow but cannot decrypt it. The observer trains a classifier on labeled calls. When we test defenses, the observer retrains on shaped traffic, so the attacker is adaptive.

## 2. Methodology

- **Voice-flow selection.** For each capture, the highest-scoring long-lived two-way flow is selected automatically.
- **Features (16).**
  - Per direction: packet rate, byte rate, median and 95th-percentile payload size, median and 95th-percentile inter-arrival time, and 1-second burstiness.
  - Plus the uplink/downlink packet ratio and byte ratio.
  - Computed on whole calls and on 10-second windows. No address, port, transport or application field is used as a feature.
- **Classifiers.** Logistic regression and random forest (200 trees), from scikit-learn.
  - Fixed settings, seed 692, no tuning or feature selection.
  - Preprocessing is fitted on training data only.
  - All windows of a call stay on one side of a split.
- **Splits.** Metric: balanced accuracy (chance = 0.50).
  - call-grouped 5-fold within a dataset;
  - whole-application holdout;
  - cross-dataset (train on one dataset, test on the other).
- **Shaping.** Trace-driven **offline** simulation with an attacker that retrains on shaped traffic.
  - Every real packet is delivered exactly once, never before its capture time.
  - Costs: extra payload bytes and simulated queueing delay.
  - Screening budget: 150 ms on the worst call's 95th-percentile delay.
- **Defenses.**
  - fixed-size padding (RFC 6562 principle);
  - adaptive dummy packets (own simulator and the Maybenot simulator);
  - padding + dummies;
  - constant rate (1,400 B every 10 ms per direction);
  - an independent UDP adaptation of PriVA-C's published parameters.
- **Playback-duration pacing.** Each answer's downlink bytes are released at the answer's estimated playback rate. Answer boundaries are **automated estimates** (Silero VAD, energy VAD, faster-whisper word timestamps), not ground truth.

## 3. Datasets

| | Dataset A | Dataset B |
|---|---|---|
| Collected by | The author | Nithin Akula's CS 692 team (Team 15), independently |
| Calls | 50 (25 GenAI / 25 human), 9 applications | 100 (50 GenAI / 50 human), 10 calls per condition |
| Use | All experiments | Cross-dataset evaluation only |
| Public release | Derived per-packet traces of the selected voice flow (final PR) | **Not redistributed** |

**Confound.** In both datasets every application is entirely GenAI or entirely human. The results therefore measure **application fingerprinting**, not application-independent detection of AI speech.

**Never published:**
- raw packet captures;
- call videos and audio;
- transcripts;
- any Dataset B data.

**Timestamp limitation.** The Dataset A traces keep absolute packet timestamps, which reveal when the calls were made. Converting them to relative times was tested, and it changed the simulation outputs, so the absolute values are kept to preserve exact reproducibility.

## 4. Main findings

All shaping and pacing results come from **offline trace simulation**. No defense was validated on a live network.

- **Applications are fingerprinted, not AI speech.**
  - Meta AI vs WhatsApp, Messenger and Instagram: balanced accuracy 1.00 / 1.00 (logistic regression / random forest) on 20 calls.
  - Train on Dataset A, test on Dataset B: 100/100 calls correct.
  - With a whole application held out: only 0.62 / 0.46.
  - 24 (LR) and 17 (RF) of 63 arbitrary application groupings transfer as well as GenAI vs human.
  - A single threshold on uplink byte rate classifies 93/100 cross-dataset calls correctly.
- **Padding and dummy traffic do not hide the applications.** They stay within the simulated-delay budget, but the stronger classifier keeps balanced accuracy at 0.81 or higher (1.00 on the 20 calls).
- **Constant rate lowers measured accuracy, but that is not privacy.**
  - Configuration: 1,400 B every 10 ms, i.e. 1,120 kbps per direction, +3,685% payload bytes.
  - Result: 0.53 / 0.67, with a simulated worst-call 95th-percentile delay of 107 ms.
  - Both classifiers still label 17 of 20 calls as human.
  - Across datasets: 0.51 / 0.47 at 2,986 ms of simulated delay. Logistic regression labels 77 of 79 test calls as human.
- **PriVA-C.**
  - With the published rates, our UDP adaptation exceeds the delay budget (462 ms; 4,886 ms).
  - Random forest falls below chance (0.38) across datasets. Dataset shift is a possible, untested explanation.
- **Playback-duration pacing adds no bytes but leaves whole-call accuracy unchanged.**
  - It adds 1.3–3.7 s of simulated 95th-percentile delay to every Meta AI call.
  - Of the applications tested, only Gemini delivers answers well ahead of playback.

## 5. Limitations

- **Application confound.** The application determines the class.
- **Small samples.** 5–10 calls per application.
- **Offline simulation only.** No live-network latency was measured, and TCP flows were not shaped.
- **Automated labels.** Flow selection and answer boundaries are automated, so the pacing results are exploratory.
- **Adapted defenses.** PriVA-C is our independent UDP adaptation; Maybenot was used only for adaptive padding.
- **Untuned models.** Fixed models do not bound what a stronger attacker could achieve.

## 6. Reproducibility (final PR)

The final PR includes `code/reproduce_dataset_a.py`. It reruns everything that needs only the shipped Dataset A data:
- the unit tests;
- the 20-call baseline and all shaping defenses;
- the 450-call pacing simulation;
- the figures.

It compares each regenerated output with the stored results. On the author's machine, all 27 outputs were byte-identical. Experiments that need Dataset B or the original recordings are documented separately.

Dependencies: [`requirements.txt`](requirements.txt).

## 7. Third-party software and references

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

**Software:**
- Maybenot (MIT / Apache-2.0), an external dependency, not bundled.
- PriVA-C (MIT), whose published parameters only were used, in an independent reimplementation.
- scikit-learn, NumPy, SciPy, Matplotlib, faster-whisper, Silero VAD.

**References:**
- C. V. Wright et al., USENIX Security 2007; IEEE S&P 2008.
- RFC 6562.
- K. P. Dyer et al., IEEE S&P 2012.
- D. Ahmed et al., "PriVA-C", PoPETs 2026.
- ITU-T Recommendation G.114 (05/2003).

## 8. Author and acknowledgments

- **Purna Adithya Akula**, author (individual CS 692 project). Dataset A was recorded by the author.
- **Nithin Akula** (CS 692, Team 15, Fall 2026) collected Dataset B, the independent 100-call dataset used for cross-dataset evaluation. Dataset B remains his team's data and is not redistributed here.
- **Mohamed**, the project mentor, provided guidance on the evaluation design, including the primary comparison and the whole-application holdout test, and reviewed the final report.
