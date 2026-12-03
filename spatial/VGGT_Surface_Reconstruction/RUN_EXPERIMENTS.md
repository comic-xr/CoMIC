# Native experiment execution

The plotting workflow uses the bundled CSVs and runs on a standard CPU
environment. Native reconstruction uses model-specific CUDA environments and
an appropriate GPU allocation. The two workflows have different dependencies.

## Input utilities

Extract Source_Code.zip outside the course checkout. From its extracted root:

~~~sh
python -m pip install ".[images,numeric]"
python -m network_evidence --help
python -m network_evidence select --help
python -m network_evidence prepare --help
python -m network_evidence pack --help
python -m network_evidence verify --help
~~~

The source binding declares dataset/scene identity, verified selection order,
fixed target identities, acquired image paths, and camera metadata where
required by evaluation. Context selection excludes held-out targets.
Each encoded variant is created from its original source masters.

The full select, prepare, pack, serve, and upload sequence is documented in the
source package. The receiver validates a complete context-only package before
acknowledgement. Network shaping and model execution belong to the experiment
controller rather than the input CLI.

## Request lifecycle

Extract Experiment_Source.zip outside the course checkout. The main source
directory is request-lifecycle-network-init-20261113-v1.

~~~sh
RELEASE=/absolute/path/to/request-lifecycle-network-init-20261113-v1
export PYTHONPATH="$RELEASE/src:$RELEASE/tools"
python "$RELEASE/tools/run_request_lifecycle.py" --help
python "$RELEASE/tools/verify_request_lifecycle.py" --help
python "$RELEASE/tools/evaluate_request_lifecycle.py" --help
~~~

The controller accepts root, release, configuration, output-directory, and
model selection arguments. A complete run configuration binds the source
scene, prepared input variant, network/deployment conditions, repeats, and
offline evaluation targets. The archive includes original admission/pilot
configs; it does not substitute those examples for the full measured corpus.

Native execution is performed in a Slurm GPU allocation after the matching
model environment and source/data dependencies have been provisioned. Some
original helpers retain the original Hopper project layout and strict
runtime checks. A relocated installation must adapt paths explicitly and
validate its effective configuration before running experiments.

## Model-specific resources

The archive model_runtime_layout.json records source revision identifiers,
environment names, checkpoints, and expected project-relative locations for
all six services.

| Service | Native execution characteristics |
| --- | --- |
| AnySplat | Model-specific image processing, geometry-conditioned Gaussian construction, native renderer |
| DA3 | Shared backbone, geometry heads, Gaussian adapter, native renderer |
| InfiniSplat v2 | Separate producer and renderer processes |
| WorldMirror 2 | Native masking, merge/cap, representation processing, renderer |
| YoNoSplat | Branch-specific processing and calibrated rendering |
| ZipSplat | Native test-time BA/refinement before readiness |

The upstream source trees, checkpoint records, CUDA/rendering extensions,
original context RGBs, held-out cameras/targets, and metric weights are
external dependencies. The runtime map and original source checks describe
the required versions.

## Follow-up studies

The experiment archive README maps CPU contention and profiling, paired
CPU/observer synthesis, WM equivalent-output and path-by-CPU interventions,
and Zip shared-initialization BA budgets to their source directories.

CPU studies retain their original admission rules and excluded requests.
The WM path intervention uses captured post-mask/voxel/cap state and preserved
camera layout. Its endpoint is replay first-frame save. Zip policies share a
forward initialization within each input setting, and fixed joint budgets
retain preceding native updates.

Independent full-request WM path-by-CPU and Zip input-by-BA experiments remain
future work. Reusing these source files does not add those unmeasured results
to the course study.
