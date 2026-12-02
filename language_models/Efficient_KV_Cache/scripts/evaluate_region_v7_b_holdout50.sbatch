#!/bin/bash
#SBATCH --job-name=dreal-v7-b-holdout
#SBATCH --account=cs692fl26
#SBATCH --partition=gpuq
#SBATCH --qos=gpu
#SBATCH --gres=gpu:A100.80gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --output=logs/dreal-v7-b-holdout-%j.out
#SBATCH --error=logs/dreal-v7-b-holdout-%j.err

set -e

module load gnu/12.3
module load python/3.10.13-6u
module load cuda/12.4

cd "${SLURM_SUBMIT_DIR:-$PWD}"

export HF_HOME="$PWD/models"
export PYTHONUNBUFFERED=1

"${PYTHON_BIN:-python}" \
  scripts/evaluate_region_v7_b_holdout50.py
