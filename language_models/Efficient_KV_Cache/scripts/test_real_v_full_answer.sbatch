#!/bin/bash
#SBATCH --partition=gpuq
#SBATCH --account=cs692fl26
#SBATCH --qos=gpu
#SBATCH --gres=gpu:A100.80gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --job-name=realv-full-answer
#SBATCH --time=00:20:00
#SBATCH --output=logs/realv_full_answer_%j.out
#SBATCH --error=logs/realv_full_answer_%j.err

cd "${SLURM_SUBMIT_DIR:-$PWD}"/REAL-V
source qwen_env/bin/activate
python scripts/test_real_v_full_answer.py
