# deploy/terraform

One `terraform apply` creates a single EC2 GPU instance that runs the whole
FollowThrough stack in the container from [docker/](../docker/README.md).
[deploy/README.md](../README.md) has the full walkthrough, quota
requirements and known limits.

| File | What it does |
| --- | --- |
| `main.tf` | The AWS resources: the Deep Learning Base GPU AMI (Ubuntu 24.04), the instance, a security group (SSH plus the UDP range WebRTC uses), an Elastic IP, an ECR repository and an instance role that can pull and push to it |
| `user_data.sh` | First-boot script: clones the repository at `repo_ref`, writes `/etc/followthrough/api.env` with a random JWT secret, pulls `followthrough:<image_tag>` from ECR or builds and pushes it, then runs `docker compose up` |

## Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `region` | `us-east-1` | AWS region |
| `instance_type` | `g6e.xlarge` | `g5.xlarge` is the cheaper A10G option |
| `public_key_path` | `~/.ssh/followthrough-ec2.pub` | SSH key the instance trusts |
| `ssh_cidr` | `0.0.0.0/0` | Who may SSH in; narrow it to your IP |
| `repo_url` / `repo_ref` | this repository / `main` | What the instance clones; changes must be pushed first |
| `image_tag` | `v1` | Change after a code change to force a rebuild |
| `subnet_id` | first default subnet | Pick another zone when one has no GPU capacity |
| `root_volume_gb` | `150` | Root disk size |

## Run it

Needs Terraform, AWS credentials and a "Running On-Demand G and VT
instances" quota of at least 4 vCPUs in the region.

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/followthrough-ec2   # once
cd deploy/terraform
terraform init
terraform apply          # then follow the setup_log output
terraform output         # ssh, setup_log, public_origin, ecr_repository, ami
terraform destroy        # when done; the ECR image is kept
```
