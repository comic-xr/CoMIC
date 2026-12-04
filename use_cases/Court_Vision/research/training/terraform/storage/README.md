# research/training/terraform/storage

| File | What it does |
| --- | --- |
| `main.tf` | One private S3 bucket, `followthrough-training-<account id>`, with public access blocked, `prevent_destroy` set so `terraform destroy` cannot remove it, and a lifecycle rule that expires objects under `runs/` (training checkpoints) after 7 days. Outputs `bucket` and `bucket_arn` |

It holds everything large in the study: datasets, training checkpoints and
weights, the built engines, the sweep's per-run results and the videos.
Nothing large is kept in git.

```bash
cd research/training/terraform/storage
terraform init && terraform apply     # once (variable: region, default us-east-1)
terraform output -raw bucket          # used as $BUCKET by the training and sweep scripts
```
