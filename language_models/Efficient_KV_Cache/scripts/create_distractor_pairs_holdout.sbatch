#!/bin/bash
#SBATCH --job-name=dreal-holdout
#SBATCH --account=cs692fl26
#SBATCH --partition=normal
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --output=logs/dreal-holdout-%j.out
#SBATCH --error=logs/dreal-holdout-%j.err

module load gnu/12.3
module load python/3.10.13-6u

cd "${SLURM_SUBMIT_DIR:-$PWD}"
export HF_HOME="$PWD/models"

"${PYTHON_BIN:-python}" scripts/create_distractor_pairs_holdout.py
