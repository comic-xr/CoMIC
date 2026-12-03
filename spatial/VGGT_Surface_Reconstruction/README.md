# Systems and Network Measurement of Six Gaussian Reconstruction Services

**Contributor:** Yukai Zhang, George Mason University

**Course:** Mobile Immersive Computing, Fall 2026

**Assigned folder:** spatial/VGGT_Surface_Reconstruction

The project studies how shared reconstruction architectures and execution paths
respond to input settings, upload-network conditions, and CPU competition.
The six services are AnySplat, DA3, InfiniSplat v2, WorldMirror 2, YoNoSplat, and
ZipSplat. Measurements connect native workload and stage costs to server
readiness and held-out novel-view quality.

The course folder keeps the original residential-reconstruction proposal name.
The completed study focuses on controlled service measurements, native-module
diagnosis, paired interventions, and cross-scene counterexamples.

## Submission contents

| Component | Files | Purpose |
| --- | --- | --- |
| Plotting code | plot_figures.py, figure_data.py, figure_style.py, service_figures.py, input_figures.py | Generate seven numerical figures through one command |
| Derived measurement data | Nine CSV files | Supply the accepted numerical inputs used by the plots |
| Data contracts | measurement_tables.json, network_pair_counts.json, figure_descriptions.json | Define table shapes, pair counts, captions, and interpretation limits |
| Maintained source | Source_Code.zip | Input CLI, shared utilities, six adapters, their dependencies, and focused tests |
| Measured experiment source | Experiment_Source.zip | Lifecycle controller, resident workers, transport, verification, scoring, CPU and mechanism-study source versions |
| Individual report | Project_Report.pdf, Report_Source.zip | 16-page individual report and its editable LaTeX source |
| Presentation | Project_Slides.pptx, Slides_Source.zip | Eight-slide project presentation |
| Documentation | ARCHITECTURE.md, DATASETS.md, RUN_EXPERIMENTS.md, VALIDATION.md | Code responsibilities, data units, native runtime requirements, and verification |

All files are placed directly in the assigned existing course folder. Source
archives preserve their internal module layout and are extracted outside the
course checkout when used. No additional GitHub folders are required.

## Install the analysis dependencies

The analysis environment was checked with Python 3.9.6, NumPy 2.0.2,
pandas 2.3.3, and matplotlib 3.9.4.

Run these commands from the assigned project folder:

~~~sh
ENV_DIR=$(mktemp -d /tmp/comic-env.XXXXXX)
python3 -m venv "$ENV_DIR"
. "$ENV_DIR/bin/activate"
python -m pip install -r requirements.txt
~~~

## Generate the report figures

~~~sh
OUTPUT_DIR=$(mktemp -d /tmp/comic-figures.XXXXXX)
export MPLCONFIGDIR="$OUTPUT_DIR/matplotlib-cache"
python plot_figures.py --input-dir . --output-dir "$OUTPUT_DIR"
~~~

The command validates the tables, then writes seven PDF/PNG pairs and a short
figures.json containing their captions and scopes. It performs no model
inference, image-quality rescoring, or data download. The output directory
must be outside the input directory.

The optional group selects a subset:

~~~sh
python plot_figures.py --input-dir . --output-dir "$OUTPUT_DIR" --group service
python plot_figures.py --input-dir . --output-dir "$OUTPUT_DIR" --group input
python -m unittest -v test_figure_workflow.py
~~~

## Read and run the service source

Source_Code.zip contains the maintained Python package, shared service
utilities, model adapters, and focused tests. Its README provides the input
CLI commands and package installation instructions.

Experiment_Source.zip contains the original implementation versions used for
the reported measurements. Its README maps the request controller, network
transport, resident services, CPU study, WM intervention, and Zip intervention.
The included configurations are the recorded admission/pilot configurations;
the complete raw 3,840-request configuration and result archive is separate.

GPU execution requires the corresponding native environments, upstream model
sources, checkpoints, source-image bindings, and held-out targets. Those
requirements are described in RUN_EXPERIMENTS.md and the archive runtime map.
The compact CSV datasets suffice for reproducing all seven numerical figures.

## Study and result interpretation

The main measured corpus contains 3,840 unique requests across 24 independent
scenes. Input, network, CPU, and mechanism experiments retain separate sample
counts and paired controls, documented in DATASETS.md.

The analysis examines input-to-workload mapping, cross-view and branch work,
host/device representation boundaries, and optional post-forward work.
WorldMirror representation materialization and ZipSplat BA budgets provide
specific interventions and counterexamples within that systems analysis.

Prepare-to-ready includes sender preparation. Dispatch-to-ready, native
request duration, BA time, and WM builder-to-replay first-frame save are
different endpoints. Held-out PSNR, SSIM, and LPIPS assess quality separately
from service speed. A tolerance-based admission check does not establish
exact output equality.

The WM intervention validates a local fixed-state path, with four independent
scenes and 64 measured conditions. It does not measure the complete online
service. The Zip input-size result changes mean direction across bandwidths
in four measured scenes; the 50 Mbps effect is not consistent across all
four scenes. Figure descriptions retain these conditions and counterexamples.

Client delivery remains outside the measured scope. Proposed additional
online interventions and independent validation are future work.

## Report and presentation

Project_Report.pdf is the existing November 19 individual course report,
preserved without changing its experimental results. Report_Source.zip
contains its TeX, bibliography, and referenced graphics. The current data and
timing explanations in this README and DATASETS.md accompany that report.

Project_Slides.pptx presents the question, service pipeline, baseline, input
mapping, network response, CPU paths, quality/counterexamples, and synthesis.
The slides use the same measured scope and endpoint definitions as this
documentation. Slides_Source.zip contains the local builder and its assets.

## Data and attribution

The CSVs contain project-created numerical measurement summaries. Original
image collections and checkpoints remain separate resources under their
upstream terms. Dataset sources, aggregation units, and exclusions are
documented in DATASETS.md. References to the evaluated systems are provided
in the report and native source documentation.

Contributor: Yukai Zhang (@YukaiZhang86).
