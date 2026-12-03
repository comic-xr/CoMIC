# Software architecture

The code separates input handling, native execution, measurement, evaluation,
and presentation. The source archives contain the structured Python modules;
the plotting interface stays directly executable in the assigned course folder.

## Analysis interface

| Module | Responsibility |
| --- | --- |
| plot_figures.py | Parse the CLI, validate data, select a figure group, and write a short output summary |
| figure_data.py | Load/cache CSVs and enforce row, key, column, and admitted-value contracts |
| figure_style.py | Define shared labels, colors, layout, and PDF/PNG output |
| service_figures.py | Plot baseline costs, network effects, CPU effects, and WM path interaction |
| input_figures.py | Plot input/workload/quality mapping, service response, and Zip BA trade-offs |

Each figure is a named function with explicit dataset and output parameters.
Module imports do not generate figures. Numerical summaries remain unchanged.
Output is written outside the data directory. The schema preserves the
excluded CPU block rather than filling it with an artificial estimate.

## Input and service code

Source_Code.zip contains the network_evidence package. Its CLI delegates six
commands to named handlers: select, prepare, pack, verify, serve, and upload.
Parsing help does not import image or GPU runtimes. Domain functions remain
available to experiment controllers.

tools/service_common.py supplies contract checks, received-input validation,
and atomic event publication to all six model adapters. JSON publication uses
a complete temporary file and atomic no-clobber publication. Serialization
failure cleans its temporary file so that a valid retry remains possible.
Concurrent publication preserves the first complete event.

Each native adapter owns model preprocessing, reconstruction, representation
construction, rendering, and the ready event. The adapters retain their native
settings and execution differences. Shared input validation opens received
context images while excluding target identities.

## Measurement and evaluation

Experiment_Source.zip retains the measured lifecycle controllers and
follow-up studies. Preparation, verified upload, dispatch, native readiness,
and held-out evaluation have separate events. Resident worker initialization
is handled independently from the timed request.

The observer records process-local stage events and adds no CUDA
synchronization. Offline quality evaluation follows readiness. Representation
replay and complete online request latency remain separate measurements.

The maintained source includes architecture documentation and focused tests.
The measured source keeps the implementation settings associated with the
existing result data. Native GPU runtime provisioning is documented separately.
