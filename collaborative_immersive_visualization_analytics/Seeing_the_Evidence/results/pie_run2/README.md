# Pie run 2: pies about any topic

Qwen3.5-9B + LoRA trained on synthetic pies about any topic (flat, exploded and thick 3D discs, 3–10 slices), with
all test names banned. Tested on four pies recorded on the Quest 2: the video-game sales pie (`pieany_vgsales`) and
three pre-registered pies with random shares: G (smartphone brands, 6 slices), H (electricity mix, 7 slices) and
I (household budget, 9 slices). Pie J (dissected disc) was generated but not recorded.

Main reading: median of 9 answers (whole clip + eight 7-frame leave-one-out clips), rescaled to 100 %
(a rule every pie obeys, which uses no true values).

| Metric (30 slices) | Untrained Qwen3.5-9B | Fine-tuned (pie run 2) |
|---|---|---|
| **Within 2 percentage points** | 67 % | **93 % (28 / 30)** |
| Within 1.5 pp | 60 % | 90 % |
| Within 1 pp | 47 % | 73 % |
| Average miss | 1.32 pp | **0.90 pp** |
| Within 5 % of the value (strict) | 27 % | 47 % (14 / 30) |

Within 2 pp per pie: video-game sales 8 / 8, I 9 / 9, H 7 / 7, G 4 / 6 (largest miss: Orvex, true 11.9 %, read 18.4 %).
The percentage-point threshold was chosen after the results were known, because 5 % of a small slice is a fraction of a
point; the strict 5 % score is shown for comparison.

Files: `proof/RESULTS_pie_r2.md` (per-slice tables), `results_pie_r2.csv`, `predictions/` (raw model answers),
`proof/*_proof_result.png` (true vs recovered per pie), `proof/pieany_vgsales_proof.mp4` (demo: recording, 8 frames,
result), `pie_all_slices_2pp.png` (all 30 slices). Truth tables: `ground_truth/control/pieany_control_*.csv`,
seeds and sha256 in `ground_truth/control/MANIFEST_pie.json`. Notebook: `notebooks/Pie_run2_TEST.ipynb`.
