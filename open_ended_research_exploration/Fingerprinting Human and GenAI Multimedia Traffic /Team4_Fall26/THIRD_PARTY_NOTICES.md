# Third-party software and data

No third-party source code is copied into this submission. The table lists everything the project depends on or adapts. The `code/` paths refer to the contents of `CODE_AND_RESULTS.zip`.

| Component | Use in this project | License | Source |
|---|---|---|---|
| **Maybenot** and **maybenot-simulator** (maybenot-io) | External dependency of `code/mentor_aligned_extension/maybenot_run/` (our own `main.rs`). Pinned by path to a local clone at commit `539f6457830b8d720af2a0c5b68010fe350e4012`. **Not included**; see README Section 4 | MIT or Apache-2.0 (dual) | https://github.com/maybenot-io/maybenot |
| **PriVA-C** (D. Ahmed, A. Sabir, A. Zafar, A. Das) | Its published defense parameters (paper Table 5) were reimplemented independently for offline UDP simulation in `code/mentor_aligned_extension/privac_udp.py`. No PriVA-C code is imported, copied or executed. Its TCP proxy prototype (commit `fc0e1fc`) was read only as a design reference | MIT (repository) | https://github.com/dilawer11/PriVA-C; paper: PoPETs 2026(1), pp. 26–42 |
| scikit-learn 1.8.0 | Logistic regression, random forest, imputation, scaling | BSD-3-Clause | https://scikit-learn.org |
| NumPy 1.26.4, SciPy 1.15.2 | Numerics, exact intervals | BSD-3-Clause | https://numpy.org, https://scipy.org |
| pandas 3.0.1 | Bandwidth (kbps) analysis | BSD-3-Clause | https://pandas.pydata.org |
| Matplotlib 3.10.8 | Figures | Matplotlib license (PSF-style) | https://matplotlib.org |
| faster-whisper 1.2.1 (SYSTRAN), model `base.en` | Word timestamps for answer-boundary estimation (optional step) | MIT | https://github.com/SYSTRAN/faster-whisper |
| Silero VAD 6.2.3 | Voice-activity detection for answer-boundary estimation (optional step) | MIT | https://github.com/snakers4/silero-vad |
| Wireshark `tshark` | Packet parsing of raw captures (optional step; not distributed) | GPL-2.0 (invoked as an external program) | https://www.wireshark.org |

## Data
- **Dataset A** was recorded by the author. Only derived per-packet traces of the selected voice flow are released (see `DATA_AND_PRIVACY.md`).
- **Dataset B** was collected independently by Nithin Akula and Sahithi Thulluri. It is used for cross-dataset evaluation. Its raw data are **not** redistributed here; aggregate results derived from it are published with permission.

## Specifications and literature (cited in the report)
- RFC 6562, *Guidelines for the Use of Variable Bit Rate Audio with Secure RTP* (IETF, 2012).
- ITU-T Recommendation G.114, *One-way transmission time* (05/2003).
- C. V. Wright et al., USENIX Security 2007 and IEEE S&P 2008.
- K. P. Dyer et al., IEEE S&P 2012.
