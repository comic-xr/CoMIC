#!/bin/bash
#SBATCH --job-name=dreal-pairs
#SBATCH --account=cs692fl26
#SBATCH --partition=normal
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:15:00
#SBATCH --output=logs/dreal-pairs-%j.out
#SBATCH --error=logs/dreal-pairs-%j.err

module load gnu/12.3
module load python/3.10.13-6u

cd "${SLURM_SUBMIT_DIR:-$PWD}"
export HF_HOME="$PWD/models"

"${PYTHON_BIN:-python}" scripts/create_distractor_pairs.py
