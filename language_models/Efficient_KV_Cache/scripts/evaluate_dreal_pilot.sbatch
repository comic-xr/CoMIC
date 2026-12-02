#!/bin/bash
#SBATCH --job-name=dreal-pilot
#SBATCH --partition=gpuq
#SBATCH --account=cs692fl26
#SBATCH --qos=gpu
#SBATCH --gres=gpu:A100.80gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=01:00:00
#SBATCH --output=logs/dreal-pilot-%j.out
#SBATCH --error=logs/dreal-pilot-%j.err

set -e

module load gnu/12.3
module load python/3.10.13-6u
module load cuda/12.4

cd "${SLURM_SUBMIT_DIR:-$PWD}"

export HF_HOME="$PWD/models"
export TOKENIZERS_PARALLELISM=false

"${PYTHON_BIN:-python}" scripts/evaluate_dreal_pilot.py
