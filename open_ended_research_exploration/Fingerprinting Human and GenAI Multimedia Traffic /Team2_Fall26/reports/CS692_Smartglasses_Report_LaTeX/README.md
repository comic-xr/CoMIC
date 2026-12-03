# Smartglasses video conferencing: CS692 report draft

English report prepared for Mohammad Fardeen Shaik and Tejnath Tummala.
The report uses ACM's `acmart` two-column `sigconf` layout with `nonacm`
to avoid presenting the course report as an ACM publication.

## Edit and compile

Upload this ZIP to a new Overleaf project and select `main.tex` as the main
document, with pdfLaTeX as the compiler. Alternatively, from this directory:

```sh
latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
```

A TeX installation with the dependencies used by `acmart` is required.
The verified ACM class and bibliography style are included for reproducibility.
All figures are supplied as vector PDFs, so Python is not required to compile.

## Contents

- `main.tex`: abstract, introduction, background, methodology, evaluation,
  discussion, and conclusion.
- `sections/related_work.tex`: related-work section.
- `references.bib`: verified paper, standard, and documentation references.
- `figures/`: three pipeline/protocol/processing diagrams and three data figures.
- `evidence/`: selected measurements used in the data figures.
- `FIGURE_DATA.md`: figure definitions and reproduction instructions.

The evaluation follows three research questions: protocol structure,
phone processing in both directions, and basic video adaptation.
It uses the seven November 14, 2026 calls, with runtime coverage in all seven
and phase-aligned packet/HCI coverage in six. The two bandwidth labels are
100 and 250 kbps; the phone's ingress policer drops excess traffic.

This is an editable draft for the students to review before submission.
The source package includes only the report's figures and supporting
measurements, not the original packet captures or full diagnostic archives.
