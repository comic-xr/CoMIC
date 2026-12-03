# BeliefMap

## Bandwidth-Aware Conflict Resolution for Participatory Visual SLAM

CS 692 - Mobile Immersive Computing
George Mason University

## Project Overview

Participatory Visual SLAM allows multiple users to
contribute observations to a shared environmental map.
However, environmental changes and noisy observations
can introduce conflicting landmark information.

BeliefMap addresses this problem using probabilistic
landmark beliefs, Bayesian conflict estimation, and
bandwidth-constrained update scheduling.

The objective is to maximize useful landmark updates
within a limited communication budget.

## Key Contributions

- Quality-weighted Beta belief updates.
- Detection of contested landmarks.
- Bayesian estimation of genuine landmark conflicts.
- Bandwidth-constrained integer optimization.
- Comparison against seven scheduling alternatives.
- Independent random-seed validation.
- Interactive Streamlit research dashboard.

## System Pipeline

Synthetic Multi-User Observations
    |
    v
Quality-Weighted Beta Belief Updates
    |
    v
Conflict Detection (Threshold = 0.45)
    |
    v
Bayesian Conflict Probability Estimation
    |
    v
Bandwidth-Constrained Update Scheduling
    |
    v
Performance Evaluation

## Repository Contents

- beliefmap_sim_final.py: Final simulation and scheduling code.
- dashboard.py: Interactive research dashboard.
- requirements.txt: Python dependencies.
- results_v3_low_noise/: Low-noise experimental results.
- results_v3_high_noise/: High-noise experimental results.
- results_v3_validation_high/: Independent validation results.

## Installation

Install the required Python dependencies:

    python3 -m pip install -r requirements.txt

## Running the Simulation

Quick test:

    python3 beliefmap_sim_final.py --quick

Low-noise experiment:

    python3 beliefmap_sim_final.py --noise 0.08 --users 4 --output results_v3_low_noise

High-noise experiment:

    python3 beliefmap_sim_final.py --noise 0.40 --users 4 --output results_v3_high_noise

Independent validation:

    python3 beliefmap_sim_final.py --seed 200 --noise 0.40 --users 4 --output results_v3_validation_high

## Interactive Dashboard

Launch the dashboard:

    python3 -m streamlit run dashboard.py

Open http://localhost:8501 in a browser.

The dashboard provides:

- Adjustable observation noise.
- Adjustable number of simulated users.
- Adjustable bandwidth budgets.
- Synthetic landmark visualization.
- Belief convergence visualization.
- Scheduler performance comparison.
- Bandwidth efficiency analysis.
- Downloadable experimental results.

## Experimental Configuration

- Total landmarks: 300
- Changed landmarks: 60
- Default simulated users: 4
- Replay epochs: 12
- Initial Beta parameters: alpha = 2, beta = 2
- Conflict detection threshold: 0.45
- Bayesian prior conflict probability: 0.20
- Low observation noise: 0.08
- High observation noise: 0.40
- Random seeds per experiment: 10
- Bandwidth budgets: 2000, 4000, 6000,
  8000, 12000, and 18000 bytes

## Scheduling Methods

1. BeliefMap Bayesian
2. BeliefMap optimized
3. BeliefMap greedy
4. FIFO
5. Random
6. Smallest-first
7. Uncertainty-only
8. ILP optimal (synthetic utility objective)

## Final Experimental Results

Independent high-noise validation using seeds 200-209:

| Budget (bytes) | Bayesian | Smallest-first |
|---:|---:|---:|
| 2000 | 7.0 | 6.8 |
| 4000 | 12.7 | 12.4 |
| 6000 | 17.3 | 16.5 |
| 8000 | 21.4 | 20.6 |
| 12000 | 28.3 | 27.0 |
| 18000 | 35.5 | 34.7 |

Values represent mean useful updates delivered
across ten random seeds.

## Key Findings

- Bayesian BeliefMap matches Smallest-first across
  all six tested budgets under low-noise conditions.

- Bayesian BeliefMap delivers more mean useful updates
  across all six tested budgets in both high-noise
  experiments.

- At a 12000-byte budget, independent validation
  demonstrates a 4.81% improvement over Smallest-first.

- The improvement at 12000 bytes remains statistically
  significant after Bonferroni correction
  (adjusted p-value = 0.0045).

- All 1440 experimental records satisfy the
  bandwidth constraints.

## Limitations

- Landmark observations and transmission costs
  are synthetically generated.
- The Bayesian model assumes a known noise model
  and a predefined conflict prior.
- The prototype is not integrated with ORB-SLAM3.
- Real-world localization accuracy and network
  latency have not been evaluated.
- Smallest-first remains slightly more efficient
  per consumed kilobyte at the 6000-byte budget.
- Not all observed improvements are statistically
  significant.

## Future Work

- Integration with real-world visual SLAM systems.
- Evaluation using real multi-user datasets.
- Adaptive estimation of observation noise.
- Dynamic bandwidth allocation.
- Measurement of localization and relocalization accuracy.

## Author

Aadhya Enllawar
M.S. Computer Science
George Mason University

CS 692 - Mobile Immersive Computing
Fall 2026

## Accessing the Experimental Results

All experimental CSV files and graphs are included in
BeliefMap_Experimental_Results.zip.

Extract the archive in the project directory before
launching the dashboard:

    unzip BeliefMap_Experimental_Results.zip

Then launch the dashboard:

    python3 -m streamlit run dashboard.py

The archive preserves the original experimental
directory structure required by the dashboard.
