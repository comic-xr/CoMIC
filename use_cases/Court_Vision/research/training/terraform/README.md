# research/training/terraform

The AWS infrastructure that trains the 27-model matrix, split in two so the
data outlives the compute.

| Folder | What it creates |
| --- | --- |
| [storage/](storage/README.md) | The S3 bucket for datasets, checkpoints, engines and sweep results. Created once and kept |
| [compute/](compute/README.md) | The ECR repository, worker role and the spot and on-demand GPU groups. Scaled to 0 when idle |

Apply `storage/` first; `compute/` (and the sweep's
[terraform](../../sweep/terraform/README.md)) read its bucket. The whole
sequence is in [training/README.md](../README.md#running-it).
