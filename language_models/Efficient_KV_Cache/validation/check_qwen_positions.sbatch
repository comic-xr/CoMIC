#!/bin/bash
#SBATCH --job-name=dreal_position_check
#SBATCH --account=cs692fl26
#SBATCH --partition=gpuq
#SBATCH --qos=gpu
#SBATCH --gres=gpu:A100.80gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=00:20:00
#SBATCH --output=logs/position_check_%j.out

set -e
cd "${SLURM_SUBMIT_DIR:-$PWD}"/REAL-V

module load gnu/12.3
module load python/3.10.13-6u
module load cuda/12.4

qwen_env/bin/python validation/check_qwen_positions.py
