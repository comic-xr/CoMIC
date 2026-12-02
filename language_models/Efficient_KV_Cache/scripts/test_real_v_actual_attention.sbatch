#!/bin/bash
#SBATCH --partition=gpuq
#SBATCH --account=cs692fl26
#SBATCH --qos=gpu
#SBATCH --gres=gpu:A100.80gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --job-name=realv-actual-attn
#SBATCH --time=00:20:00
#SBATCH --output=logs/realv_actual_attention_%j.out
#SBATCH --error=logs/realv_actual_attention_%j.err

cd "${SLURM_SUBMIT_DIR:-$PWD}"/REAL-V
source qwen_env/bin/activate
python scripts/test_real_v_actual_attention.py
