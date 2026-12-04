# report

The final project report for CS 692: **Real-Time Basketball Performance
Analysis Using Monocular Computer Vision: Evaluating Accuracy, Latency, and
Telemetry Trade-Offs in Augmented Reality Training** (Patrick Doyne,
IEEE conference format, 10 pages).

| File | What it is |
| --- | --- |
| [`Final-Project-Report-Doyne.pdf`](Final-Project-Report-Doyne.pdf) | The submitted report |
| `main.tex` | Its LaTeX source (`IEEEtran` class) |
| `figures/` | The eight figures the source includes ([figures/README.md](figures/README.md)) |

The report's sections: introduction, related work, the system built before
the status report, experimental design, results, discussion and lessons
learned, limitations and future work, conclusion, code availability, and an
appendix of additional figures.

## How it maps to the repository

- **The system under test** is the app in this repository: the C++
  detection pipeline ([cpp/](../cpp/README.md)), the models
  ([python/](../python/README.md)), the API ([springboot/](../springboot/README.md))
  and the web app ([follow-through-pro-19/](../follow-through-pro-19/README.md)).
- **The study** (training the 27-model matrix and the 432-configuration
  sweep) is in [research/](../research/README.md). The numbers in the report
  come from [`research/sweep/results/`](../research/sweep/results/README.md).

## Rebuild the PDF

Needs a TeX distribution with `pdflatex` and the `IEEEtran` class (TeX Live:
`texlive-latex-extra texlive-publishers`).

```bash
cd report
pdflatex main.tex && pdflatex main.tex     # twice, for references
```

This writes `main.pdf`; the submitted copy is `Final-Project-Report-Doyne.pdf`.

## Reproduce the results

Scores and figures can be recomputed from the committed sweep data without
AWS (see [research/sweep/results/](../research/sweep/results/README.md)).
Rerunning the training and the sweep themselves needs an AWS account with
GPU quota; the steps are in [research/training/](../research/training/README.md)
and [research/sweep/](../research/sweep/README.md).
