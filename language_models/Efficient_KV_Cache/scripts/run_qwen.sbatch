#!/bin/bash
#SBATCH --job-name=realv-qwen
#SBATCH --partition=gpuq
#SBATCH --account=cs692fl26
#SBATCH --qos=gpu
#SBATCH --gres=gpu:A100.80gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=logs/qwen-%j.out
#SBATCH --error=logs/qwen-%j.err

set -e
BASE="${SLURM_SUBMIT_DIR:-$PWD}"
export HF_HOME="$BASE/models/hf"
export TOKENIZERS_PARALLELISM=false
"$BASE/qwen_env/bin/python" "$BASE/scripts/test_qwen.py"
