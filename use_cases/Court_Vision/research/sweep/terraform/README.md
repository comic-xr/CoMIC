# research/sweep/terraform

The AWS compute for the configuration sweep. It reuses the S3 bucket from
[training/terraform/storage](../../training/terraform/storage/README.md).

| File | What it does |
| --- | --- |
| `main.tf` | An ECR repository for the sweep image, a worker security group, key pair, IAM role (ECR pull, read/write on the bucket) and launch template, and two auto-scaling groups, spot and on-demand, both at 0 until asked |
| `user_data.sh` | First boot of a worker: logs in to ECR, pulls the sweep image and runs `worker.py` in it on the host network, restarted by Docker |

| Variable | Default | Purpose |
| --- | --- | --- |
| `spot` / `on_demand` | `0` / `0` | Number of workers in each group |
| `instance_types` | `["g5.xlarge"]` | The A10G defines real time for the study |
| `image_tag` | `latest` | Sweep image tag |
| `ssh_cidr` | empty (no SSH) | Allow SSH from this range |
| `public_key_path` | `~/.ssh/followthrough-ec2.pub` | Worker key |
| `region` | `us-east-1` | AWS region |

Outputs: `ecr_repository`, `bucket`.

```bash
terraform -chdir=research/sweep/terraform init
terraform -chdir=research/sweep/terraform apply                              # groups at 0
terraform -chdir=research/sweep/terraform apply -var spot=2 -var on_demand=2  # run
terraform -chdir=research/sweep/terraform apply -var spot=0 -var on_demand=0  # stop paying
```

The full sequence (image build, enqueue, collect, score, report) is in
[sweep/README.md](../README.md#running-it).
