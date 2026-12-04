| Measure (unit) | P0 keep-latest | P1 FIFO(3) | P2 change-triggered |
|---|---|---|---|
| Pending capacity (frames) | 1 | 3 | 2 (1 protected + 1 fallback) |
| Drop rule | replace pending with newest | drop newest when full | replace fallback; protected kept |
| Event preservation (event-runs with >= 1 event frame run through the detector, of 33) | 33/33 | 33/33 | 33/33 |
| On-time detection within 1 s (event-runs, of 33) | 6/33 | 1/33 | 7/33 |
| Detected at any time (event-runs, of 33) | 26/33 | 26/33 | 24/33 |
| Detected but late (event-runs) | 20 | 25 | 17 |
| Never detected although frames were processed (event-runs) | 7 | 7 | 9 |
| Response time, detected event-runs, median / p90 (ms) | 1495 / 2606 | 2069 / 3608 | 1362 / 2377 |
| Arrival-to-result latency of processed frames, median (ms) | 393 | 1267 | 410 |
| Queue wait of dispatched frames, median / p90 (ms) | 24.3 / 71.5 | 874.2 / 929.0 | 36.4 / 521.1 |
| False reports (count; per bottle-absent minute, 20.9 min) | 0; 0.00 | 0; 0.00 | 0; 0.00 |
| Frames offered to the scheduler (of 32,595 delivered, 48 runs) | 32,014 | 32,048 | 31,689 |
| Frames lost before the scheduler (ingress) | 581 | 547 | 906 |
| Inference starts = frames processed (48 runs) | 4,750 | 5,142 | 5,140 |
| Frames dropped / replaced by the policy, by reason | 27,264 (latest_replaced) | 26,906 (queue_full) | 26,549 (fallback_replaced) |
| P2 protected-slot admissions (all / during an event) | n/a | n/a | 1328 / 159 |
| P2 change-score CPU time per frame on the ImageReader thread (feature_cpu_ns), median (ms) | n/a | n/a | 5.8 |
| Max app-owned images / max pixel memory (MiB) | 4 / 6.95 | 6 / 8.70 | 5 / 7.83 |
| Max in-flight inferences / failed inferences | 1 / 0 | 1 / 0 | 1 / 0 |
| Max replay lateness (ms) | 15.0 | 29.3 | 28.7 |
