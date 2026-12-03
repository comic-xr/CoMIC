# Measurement datasets

The release contains nine project-created CSV tables derived from accepted
experiments on six Gaussian reconstruction services. These tables supply the
numerical inputs for the seven report figures. They contain measurement
summaries rather than source images or the complete raw request archive.

The broader main matrix contains **3,840 unique requests across 24 independent
scenes**. Each network, CPU, or mechanism study retains its own scene count and
control. CSV rows, technical repeats, and independent scenes represent different
aggregation units.

## Original image sources

[DL3DV-10K](https://dl3dv-10k.github.io/DL3DV-10K/) is the primary image source
for the project. A six-scene subset of
[Mip-NeRF 360](https://jonbarron.info/mipnerf360/) supplies supplementary
cross-dataset and engineering checks. The original collections remain separate
downloads under their upstream terms. ScanNet++ integration is outside the
completed measurement scope.

Each execution uses a source binding that identifies the scene, context
candidates, fixed held-out targets, and verified frame ordering. Available
metadata or scene-pool size does not establish that the corresponding
experiments have run. Checkpoint training overlap is not established for every
measured scene.

## Included summary tables

| File | Rows | Meaning of one row | Scene scope |
| --- | ---: | --- | --- |
| baseline_values.csv | 6 | One system's mean reference service costs | Four P3 scenes, three technical repeats per scene |
| network_scene_values.csv | 96 | One system/profile/scene timing contrast | Four scenes; six systems and four network contrasts |
| cpu_values.csv | 12 | One system/scene-stratum CPU block | Two scenes; 11 admitted blocks and one excluded block |
| wm_values.csv | 4 | One scene's fixed-state WM path-by-CPU contrast | Four independent scenes |
| input_mapping_quality.csv | 6 | One system's input-size workload and quality summary | Twelve P2 scenes |
| input_size_service_scenes.csv | 48 | One system/scene/network-profile input-size contrast | Four P3 scenes, three repeats averaged within scene |
| zip_policy_scene_means.csv | 40 | One scene/input-configuration/BA-policy mean | Four scenes, two configurations, five policies |
| zip_policy_pairs.csv | 120 | One scene/configuration/repeat/policy difference relative to native | Four scenes, two configurations, three repeats, five policies |
| zip_policy_means.csv | 10 | One input-configuration/BA-policy aggregate | The same four-scene Zip intervention |

The network table compares RTT 20 ms, RTT 100 ms, IID loss, and burst loss with
the clean RTT 50 ms reference at 10 Mbps. The network figure displays the latter
three contrasts. Each contrast has 48 technical pairs across six systems and
four scenes. The study contains 240 accepted requests; reference requests are
reused in the contrasts. IID and burst conditions do not have matched realized
loss intensity.

The CPU study executed 96 requests and admitted 88. It contains 22
uninstrumented CPU pairs and 22 separate profiled CPU pairs across two scenes.
The eight InfiniSplat v2 outdoor requests remain excluded by the original
numerical admission rule. Their table row remains present, with its exclusion
status and absent admitted estimates.

The WM intervention contains four independent scenes, 16 technical blocks, and
64 measured conditions. The 32 warmups and four calibrations are excluded from
that measured denominator. The Zip intervention contains 24 forward
initializations and 120 policy outputs. Policies share an initialization within
each input configuration; the two configurations have different initializations.

## Columns and units

Times are measured in **seconds**, except attention_mean_ms, which reports
physical GPU activity in **milliseconds**. That GPU activity comes from the
separate profiled CPU pairs. It is not a component that can be subtracted from
uninstrumented service latency.

The input-size contrast is **S256 minus S512 at N32/Q95**. N denotes the number
of context views, S the transmitted image-size setting, and Q JPEG quality.
Negative timing differences indicate shorter measured duration. Ratios are
dimensionless; Gaussian-count changes are counts. In
input_mapping_quality.csv, the Gaussian ratio is the mean of per-scene ratios,
rather than the ratio of two system-wide means. The recorded patch grid does
not describe all-layer attention work.

PSNR is reported in **dB**. SSIM and LPIPS are dimensionless. Larger PSNR and
SSIM values and smaller LPIPS values indicate better held-out image quality.
The paired Zip file records differences relative to the native policy, while
the policy-mean files contain the corresponding metric values and BA durations.

## Input and evaluation contract

Reconstruction consumes the context RGB images that were actually received.
Complete reliable receipt precedes model dispatch. Source-image paths remain
provenance fields rather than substitutes for received inputs. Held-out target
RGB is reserved for quality scoring.

Input variants are generated independently from the source master images.
Context selection excludes held-out targets and retains a deterministic,
verified ordering. Selection order and verified capture time are separate
properties. Reduced transmission size does not establish a reduction in the
model's internal grid or token count.

Quality evaluation retains each accepted batch's frozen target pixels, camera
mapping, and metric settings. Target scores are averaged within each scene,
then scenes are weighted equally. The summary tables preserve these existing
bindings. Full field of view and fixed target resolution remain part of the
documented evaluation contract; a newer configuration does not retroactively
change an older accepted batch.

## Timing and interpretation

Prepare-to-ready includes sender selection, image processing, encoding, and
packaging. Dispatch-to-ready and native-request duration have different start
events. Sender preparation is a measurement-wrapper cost. The baseline
components are separately measured and are not forced to sum to a common
endpoint.

The WM table measures builder entry to replay first-frame save after fixing the
actual upstream state. Its exact representation, renderer-input, and first-frame
checks support that local intervention. It does not measure complete online
service latency. Zip BA durations come from a separate policy intervention and
do not provide an exact decomposition of the network-service contrasts.

Scene ranges in these seven plots are descriptive ranges rather than confidence
intervals. Failed admissions and excluded blocks remain part of the recorded
study accounting. A numerical-tolerance pass does not establish exact output
equality, and a finite set of admitted requests does not establish population
availability.

The plotting commands in README.md read these summaries without downloading
images, loading checkpoints, running reconstruction, or recalculating quality
metrics. RUN_EXPERIMENTS.md describes the separate source-data and native-runtime
requirements for service execution.
