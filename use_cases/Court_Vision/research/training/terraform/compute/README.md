# research/training/terraform/compute

The GPU workers that train the model matrix. Needs the bucket from
[storage/](../storage/README.md).

| File | What it does |
| --- | --- |
| `main.tf` | An ECR repository for the training image, a worker security group, key pair, IAM role (ECR pull, read/write on the bucket) and launch template, and two auto-scaling groups, spot and on-demand, spread over every default subnet and several instance types so capacity can be found |
| `user_data.sh` | First boot of a worker: logs in to ECR, pulls the training image and runs the worker in it on the host network, restarted by Docker. Workers coordinate through leases in the bucket |

| Variable | Default | Purpose |
| --- | --- | --- |
| `spot` / `on_demand` | `0` / `0` | Number of workers in each group |
| `instance_types` | `["g5.xlarge", "g6.xlarge", "g6e.xlarge"]` | Types the groups may launch |
| `image_tag` | `latest` | Training image tag |
| `ssh_cidr` | empty (no SSH) | Allow SSH from this range |
| `public_key_path` | `~/.ssh/followthrough-ec2.pub` | Worker key |
| `region` | `us-east-1` | AWS region |

Outputs: `ecr_repository`, `bucket`.

```bash
cd research/training/terraform/compute
terraform init && terraform apply                     # groups at 0
terraform apply -var spot=2 -var on_demand=2          # train
terraform apply -var spot=0 -var on_demand=0          # stop paying
```

The full sequence (image build, calibration, enqueue, engines) is in
[training/README.md](../../README.md#running-it).
