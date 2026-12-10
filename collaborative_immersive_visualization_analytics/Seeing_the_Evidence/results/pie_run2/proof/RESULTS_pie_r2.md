## Pie run 2: summary

| Test pie | Slices | Untrained within 5 % | Fine-tuned (main) within 5 % | Average miss (pp) |
|---|---|---|---|---|
| pieany_control_G | 6 | 0.0 % | 16.7 % | 2.20 |
| pieany_control_H | 7 | 42.9 % | 28.6 % | 0.74 |
| pieany_control_I | 9 | 44.4 % | 55.6 % | 0.42 |
| pieany_vgsales | 8 | 12.5 % | 75.0 % | 0.61 |

### pieany_control_G

| Model | Within 5 % | Within 2 % | Mean error (% of value) | Average miss (pp) | Missing |
|---|---|---|---|---|---|
| Untrained Qwen3.5-9B | **0.0 %** (0/6) | 0/6 | 16.36 % | 2.62 | 1 |
| Fine-tuned, whole video | **0.0 %** (0/6) | 0/6 | 17.35 % | 2.47 | 0 |
| Fine-tuned, median of 7-frame votes | **16.7 %** (1/6) | 0/6 | 15.39 % | 2.20 | 0 |
| Fine-tuned, whole video, rescaled to 100 % | **0.0 %** (0/6) | 0/6 | 17.35 % | 2.47 | 0 |
| **Fine-tuned, median, rescaled to 100 % (main)** | **16.7 %** (1/6) | 0/6 | 15.39 % | 2.20 | 0 |

**Per slice (main):**

| Slice | True | Model | Error | pp |
|---|---|---|---|---|
| Quell | 22.3 | 21.1 | -5.4 % | -1.20 |
| Tessar | 18.2 | 16.4 | -9.9 % | -1.80 |
| Brimo | 17.8 | 15.6 | -12.4 % | -2.20 |
| Zanthe | 15 | 14.2 | -5.3 % | -0.80 |
| Kalino | 14.8 | 14.1 | -4.7 % | -0.70 |
| Orvex | 11.9 | 18.4 | +54.6 % | +6.50 |

### pieany_control_H

| Model | Within 5 % | Within 2 % | Mean error (% of value) | Average miss (pp) | Missing |
|---|---|---|---|---|---|
| Untrained Qwen3.5-9B | **42.9 %** (3/7) | 2/7 | 16.71 % | 1.10 | 1 |
| Fine-tuned, whole video | **28.6 %** (2/7) | 0/7 | 9.19 % | 1.06 | 0 |
| Fine-tuned, median of 7-frame votes | **28.6 %** (2/7) | 0/7 | 9.07 % | 1.04 | 0 |
| Fine-tuned, whole video, rescaled to 100 % | **28.6 %** (2/7) | 1/7 | 6.31 % | 0.76 | 0 |
| **Fine-tuned, median, rescaled to 100 % (main)** | **28.6 %** (2/7) | 1/7 | 6.19 % | 0.74 | 0 |

**Per slice (main):**

| Slice | True | Model | Error | pp |
|---|---|---|---|---|
| Coal | 39 | 40.1 | +2.8 % | +1.10 |
| Wind | 16.1 | 15.1 | -6.2 % | -1.00 |
| Nuclear | 11.5 | 10.8 | -6.1 % | -0.70 |
| Solar | 10.6 | 12 | +13.2 % | +1.40 |
| Gas | 10.2 | 10.3 | +1.0 % | +0.10 |
| Biomass | 8 | 7.4 | -7.5 % | -0.60 |
| Hydro | 4.6 | 4.3 | -6.5 % | -0.30 |

### pieany_control_I

| Model | Within 5 % | Within 2 % | Mean error (% of value) | Average miss (pp) | Missing |
|---|---|---|---|---|---|
| Untrained Qwen3.5-9B | **44.4 %** (4/9) | 0/9 | 11.60 % | 0.73 | 1 |
| Fine-tuned, whole video | **55.6 %** (5/9) | 2/9 | 6.68 % | 0.51 | 0 |
| Fine-tuned, median of 7-frame votes | **55.6 %** (5/9) | 2/9 | 7.02 % | 0.52 | 0 |
| Fine-tuned, whole video, rescaled to 100 % | **55.6 %** (5/9) | 3/9 | 5.82 % | 0.40 | 0 |
| **Fine-tuned, median, rescaled to 100 % (main)** | **55.6 %** (5/9) | 3/9 | 6.21 % | 0.42 | 0 |

**Per slice (main):**

| Slice | True | Model | Error | pp |
|---|---|---|---|---|
| Savings | 19.8 | 20.9 | +5.6 % | +1.10 |
| Housing | 15.5 | 15.6 | +0.6 % | +0.10 |
| Leisure | 14.6 | 14.3 | -2.1 % | -0.30 |
| Education | 14.4 | 14.2 | -1.4 % | -0.20 |
| Health | 14.2 | 14.1 | -0.7 % | -0.10 |
| Transport | 9 | 9.4 | +4.4 % | +0.40 |
| Utilities | 4.9 | 5.2 | +6.1 % | +0.30 |
| Groceries | 4 | 3.6 | -10.0 % | -0.40 |
| Clothing | 3.6 | 2.7 | -25.0 % | -0.90 |

### pieany_vgsales

| Model | Within 5 % | Within 2 % | Mean error (% of value) | Average miss (pp) | Missing |
|---|---|---|---|---|---|
| Untrained Qwen3.5-9B | **12.5 %** (1/8) | 0/8 | 10.30 % | 1.21 | 1 |
| Fine-tuned, whole video | **25.0 %** (2/8) | 1/8 | 9.54 % | 1.04 | 0 |
| Fine-tuned, median of 7-frame votes | **25.0 %** (2/8) | 1/8 | 8.16 % | 0.91 | 0 |
| Fine-tuned, whole video, rescaled to 100 % | **25.0 %** (2/8) | 0/8 | 6.06 % | 0.77 | 0 |
| **Fine-tuned, median, rescaled to 100 % (main)** | **75.0 %** (6/8) | 1/8 | 4.68 % | 0.61 | 0 |

**Per slice (main):**

| Slice | True | Model | Error | pp |
|---|---|---|---|---|
| Action | 19.6 | 20.4 | +4.1 % | +0.80 |
| Other | 16.8 | 18.3 | +8.9 % | +1.50 |
| Sports | 14.9 | 14.2 | -4.7 % | -0.70 |
| Shooter | 11.6 | 11.8 | +1.7 % | +0.20 |
| Role-Playing | 10.4 | 9.7 | -6.7 % | -0.70 |
| Platform | 9.3 | 9 | -3.2 % | -0.30 |
| Misc | 9.1 | 8.7 | -4.4 % | -0.40 |
| Racing | 8.2 | 7.9 | -3.7 % | -0.30 |
