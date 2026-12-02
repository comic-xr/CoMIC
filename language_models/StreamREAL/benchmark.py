"""Step 2: compare cache policies on streaming needle QA (question-agnostic: the
question arrives only after the whole stream has been compressed).

Modes compared at the same token budget:
  full         no eviction (upper bound, memory grows forever)
  uniform      SnapKV-style eviction, equal budget per head
  real         REAL budgets from visual INFsc
  real_quant   + per-head precision (fp16 / int8 / int4)
  real_stream  + memory-adaptive budget (uses --max_kv_mb)

Writes results/benchmark.csv, results/memory_curve.csv and two plots.

Example:
    python benchmark.py --scores head_scores/Qwen2.5-VL-3B-Instruct_video_infsc.json \
        --budgets 64 128 256 --trials 30 --min_hay 60 --max_hay 120
"""
import argparse
import csv
import os
import random
import time

import torch

from streamkv import CacheConfig, StreamingVLM
from streamkv.needles import make_trial


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--scores", required=True, help="INFsc json from calibrate_infsc.py")
    ap.add_argument("--modes", nargs="+", default=["full", "uniform", "real", "real_quant", "real_stream"])
    ap.add_argument("--budgets", nargs="+", type=int, default=[64, 128, 256])
    ap.add_argument("--trials", type=int, default=30)
    ap.add_argument("--min_hay", type=int, default=60)
    ap.add_argument("--max_hay", type=int, default=120)
    ap.add_argument("--max_kv_mb", type=float, default=None, help="memory limit for real_stream")
    ap.add_argument("--seed", type=int, default=1234, help="use a different seed than calibration")
    ap.add_argument("--out", default="results")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    eng = StreamingVLM(args.model, head_scores=args.scores)
    print(f"model={eng.model_id} device={eng.device} dtype={eng.dtype}")
    trials = []
    rng = random.Random(args.seed)
    for _ in range(args.trials):
        trials.append(make_trial(rng, rng.randint(args.min_hay, args.max_hay)))

    rows, curve = [], []
    for budget in args.budgets:
        for mode in args.modes:
            if mode == "full" and budget != args.budgets[0]:
                continue  # budget does not matter for full
            cfg = CacheConfig(mode=mode, budget_per_head=budget, max_kv_mb=args.max_kv_mb)
            correct, kv, full, frame_t, ttft, peak = 0, [], [], [], [], []
            for ti, (needle, frames, roles) in enumerate(trials):
                eng.reset(cfg)
                if eng.device.type == "cuda":
                    torch.cuda.reset_peak_memory_stats()
                for i, f in enumerate(frames):
                    st = eng.ingest_frame(f, timestamp=i * 0.5)
                    frame_t.append(st["frame_s"])
                    if ti == 0:
                        curve.append(dict(mode=mode, budget=budget, frame=i, kv_mb=st["kv_mb"],
                                          full_kv_mb=st["full_kv_mb"]))
                out = eng.ask(needle.question, max_new_tokens=8)
                correct += needle.answer.lower() in out["answer"].lower()
                kv.append(st["kv_mb"]); full.append(st["full_kv_mb"]); ttft.append(out["ttft_s"])
                if eng.device.type == "cuda":
                    peak.append(torch.cuda.max_memory_allocated() / 2**20)
            row = dict(mode=mode, budget=budget if mode != "full" else "all", accuracy=correct / len(trials),
                       kv_mb=sum(kv) / len(kv), full_kv_mb=sum(full) / len(full),
                       compression=sum(full) / max(sum(kv), 1e-9),
                       frame_ms=1000 * sum(frame_t) / len(frame_t), ttft_ms=1000 * sum(ttft) / len(ttft),
                       peak_gpu_mb=(sum(peak) / len(peak)) if peak else "")
            rows.append(row)
            print(f"{mode:12s} b={str(row['budget']):5s} acc={row['accuracy']:.2f} kv={row['kv_mb']:8.1f}MB "
                  f"({row['compression']:.1f}x smaller) frame={row['frame_ms']:.0f}ms ttft={row['ttft_ms']:.0f}ms")

    with open(f"{args.out}/benchmark.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(f"{args.out}/memory_curve.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(curve[0].keys())); w.writeheader(); w.writerows(curve)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.figure(figsize=(7, 4.5))
        for mode in args.modes:
            pts = [r for r in rows if r["mode"] == mode]
            plt.plot([r["kv_mb"] for r in pts], [r["accuracy"] for r in pts], "o-", label=mode)
        plt.xscale("log"); plt.xlabel("KV cache memory (MB, log)"); plt.ylabel("needle accuracy")
        plt.legend(); plt.grid(alpha=.3); plt.title("Accuracy vs memory")
        plt.savefig(f"{args.out}/accuracy_vs_memory.png", dpi=150, bbox_inches="tight")
        plt.figure(figsize=(7, 4.5))
        b0 = args.budgets[0]
        for mode in args.modes:
            pts = [c for c in curve if c["mode"] == mode and c["budget"] == b0]
            if pts:
                plt.plot([c["frame"] for c in pts], [c["kv_mb"] for c in pts], label=mode)
        plt.xlabel("frames streamed"); plt.ylabel("KV cache (MB)"); plt.legend(); plt.grid(alpha=.3)
        plt.title(f"KV memory while streaming (budget {b0})")
        plt.savefig(f"{args.out}/memory_curve.png", dpi=150, bbox_inches="tight")
        print(f"plots -> {args.out}/")
    except Exception as e:
        print("(no plots:", e, ")")


if __name__ == "__main__":
    main()
