# Data and privacy

The original captures, recordings and result files were not modified. Every file in this submission is a copy. Any copy whose content differs from its original is listed below.

The `code/` and `results/` paths in this document refer to the contents of `CODE_AND_RESULTS.zip`.

## Shipped

| Data | Location | Content |
|---|---|---|
| Dataset A traces, selected voice flow of the 20 primary-comparison calls | `code/final_research_nov11/cache/*.npz`, `*.json` | Per packet: absolute timestamp, direction, frame bytes, payload bytes, STUN flag. Metadata: server port, local port, selection rule |
| Dataset A traces, selected voice flow of all 50 calls | `code/cross_dataset/cache/datasetA__*.npz`, `*.json` | Per packet: timestamp, direction, frame bytes, payload bytes. Metadata: transport, ports, IP version, flow scores, duration |
| Maybenot input/output traces (20 calls) | `code/mentor_aligned_extension/mb_traces/`, `mb_out_v2/` | Relative time (ns) and direction (plus a padding flag in outputs) |
| Per-call tables derived from Dataset A | `code/**/*.csv` | Features, folds, labels, automated answer and sync timing, results |
| Aggregate results (both datasets) | `results/tables/`, `code/**/*results*.csv` | Accuracies, confusion-matrix counts, costs, per-application summaries. No per-call Dataset B identifiers. The aggregate Dataset B results are published with permission |

## Not shipped

| Data | Reason |
|---|---|
| Raw `.pcapng` captures (Dataset A) | They contain device identifiers and all of the phone's traffic during each call, not only the voice flow. Their SHA-256 hashes are in `code/final_research_nov11/originals_hash_before.csv` |
| Call screen-and-audio recordings, extracted audio, ASR word files, transcripts | They contain the voices of the people on the calls |
| Dataset B raw data (captures, recordings, derived per-call traces, per-call result rows) | It belongs to its collectors (see the README's acknowledgments) and is not redistributed here |
| `analysis/flows.csv` | It lists every flow's endpoint IP addresses. It is needed only when re-parsing raw captures |

## Changes made to shipped copies

| File(s) | Change | Effect on results |
|---|---|---|
| `code/cross_dataset/cache/datasetA__*.json` (50 files) | `local_addrs` (the phone's LAN address) replaced by `REDACTED_LOCAL_ADDRESS`; the list length is kept | None. No analysis reads the address; `inventory.py` only counts the entries |
| `code/PROJECT_COMPLETION_AUDIT/D3_ESTIMATED_TIMESTAMPS/estimated_timestamps.csv` | `asr_first_words`, `asr_last_words` set to `[redacted]` | None. These columns are written by `d3est_build_estimates.py` and read by no analysis |
| `code/meeting_nov5/answer_candidates.csv` | `first_asr_text`, `response_text_excerpt`, `semantic_cue_words` set to `[redacted]` | None (not read by any analysis) |
| `code/meeting_nov5/question_matches.csv` | `asr_observed_text` set to `[redacted]` | None (not read by any analysis) |
| `code/PROJECT_COMPLETION_AUDIT/outputs/flow_sensitivity_results.csv`, `science_audit_checks.csv` | Dataset B call file names (which include recording dates and times) in free-text detail cells replaced by `[Dataset B call]` | None (free-text detail columns only) |
| `code/final_mentor_submission/fm_validate.py`, `fm_validation_checks.csv`, `results/tables/validation_checks.csv` | One provenance note reworded to "previous source backed up locally (not distributed)" | None (free-text note only) |
| `code/` and `results/` (78 text files; 101 file and folder names) | Dataset labels made consistent. The cross-dataset folder became `cross_dataset`; the Dataset B folder and labels became `dataset_b` / `Dataset B`; Dataset A labels became `dataset_a` / `Dataset A`; cache prefixes became `datasetA__` / `datasetB__`; helper names such as `dataset_a_calls` and `DSB_APP` follow suit | None. Labels only; every numeric cell in every table and JSON file was checked unchanged (44,925 CSV cells) |
| `code/cross_dataset/inventory.py`, `xd_common.py`, `validate_xd.py`; `results/tables/validation_checks.csv` | The remaining team-number references in two docstrings, two check names and two table labels were replaced by "Dataset B" | None (text labels only) |
| `code/final_research_nov11/fr_common.py` | `focus_calls()` falls back to the derived cache when the raw captures are absent | None. The same 20 calls are listed, in the same order |
| `code/phase4_preparation/p4lib.py` | `tshark` location read from the `TSHARK` environment variable or `PATH`, with the original Windows default as fallback | None |
| `code/cross_dataset/validate_xd.py` | The Dataset B ZIP folder is read from `DATASET_B_ZIP_DIR` instead of a hard-coded personal path | None |

**Verification.** The rewritten CSVs differ from their originals only in the listed columns or labels. `code/reproduce_dataset_a.py` reruns the experiments from these redacted, cache-only inputs, and on the author's machine every regenerated output was byte-identical to the stored result (27/27 checks). That covers:
- the 20-call baseline and shaping experiment;
- the 450-call pacing simulation;
- both test suites;
- the kbps table;
- the five figures.

## Residual information to be aware of
- **Timestamps are kept absolute, deliberately.** They reveal when each Dataset A call was made (21–22 Oct and 9 Nov 2026). The author, who recorded Dataset A, approved their publication.
  - **What was tested (2 Dec 2026).** In a staged copy, every trace and every epoch column was converted to times relative to a per-call anchor (an integer second; the subtraction is exact). `reproduce_dataset_a.py` was then rerun.
  - **Result.** The 20-call shaping, pacing and kbps outputs were no longer identical to the reported ones. For example, one PriVA-C configuration's worst-call delay moved from 14,941 ms to 14,858 ms, and some classifier scores changed. The simulator's packet scheduling and windowing are evidently sensitive to the absolute time values, so the experiments are not shift-invariant as implemented.
  - **Decision.** To keep the published results exactly reproducible, the absolute timestamps were kept.
  - **What the data does not contain.** The traces cover only the selected voice flow. They have no packet contents, no remote IP addresses, no other traffic and no audio.
- **Server ports.** Remote server ports are kept, because the report's port-leakage finding depends on them. Remote IP addresses are not included.
- **Attribution.** Dataset B is credited to its collectors, Nithin Akula and Sahithi Thulluri, in the README. In code and tables the datasets are labeled `dataset_a` / `dataset_b`. The project mentor, Mohamed, is credited for methodological guidance in the README and in code comments.
