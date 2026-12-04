"""Summarise the CSV logs and draw the accuracy-latency trade-off figures.

    python analyze_results.py

Writes next to the CSV logs (no sub-folders):
    latency_summary.csv          median / p95 latency per configuration
    tradeoff.csv                 latency joined with accuracy
    fig_latency_cdf.png              per-frame latency CDF for every configuration
    fig_edge_breakdown.png           encode / network / server stacked bars
    fig_accuracy_vs_latency.png      the main trade-off plot with AR frame budgets
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import AR_BUDGET_30FPS_MS, AR_BUDGET_60FPS_MS


def p95(s: pd.Series) -> float:
    return float(np.percentile(s, 95))


def load(results: Path):
    dev = pd.read_csv(results / "on_device_latency.csv") if (results / "on_device_latency.csv").exists() else None
    edge = pd.read_csv(results / "edge_latency.csv") if (results / "edge_latency.csv").exists() else None
    acc = pd.read_csv(results / "accuracy.csv") if (results / "accuracy.csv").exists() else None
    if edge is not None:
        edge = edge[edge["ok"] == True]  # noqa: E712
    return dev, edge, acc


def summarise(dev, edge) -> pd.DataFrame:
    rows = []
    if dev is not None:
        for (model, imgsz), g in dev.groupby(["model", "imgsz"]):
            rows.append({"mode": "on_device", "model": model, "imgsz": imgsz, "jpeg_quality": "original",
                         "resize": "original", "network": "-", "median_ms": g.total_ms.median(),
                         "p95_ms": p95(g.total_ms), "n": len(g)})
    if edge is not None:
        for (net, model, imgsz, q, r), g in edge.groupby(["network", "model", "imgsz", "jpeg_quality", "resize"]):
            rows.append({"mode": "edge", "model": model, "imgsz": imgsz, "jpeg_quality": str(q), "resize": str(r),
                         "network": net, "median_ms": g.total_ms.median(), "p95_ms": p95(g.total_ms),
                         "median_payload_kb": g.payload_kb.median(), "n": len(g)})
    return pd.DataFrame(rows)


def label(row) -> str:
    if row["mode"] == "on_device":
        return f"device {row['model'].replace('.pt', '')}@{row['imgsz']}"
    return f"edge {row['model'].replace('.pt', '')}@{row['imgsz']} q{row['jpeg_quality']} {row['network']}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=".", help="folder holding the CSV logs; outputs are written next to them")
    args = ap.parse_args()
    results = Path(args.results)
    figs = results
    figs.mkdir(parents=True, exist_ok=True)

    dev, edge, acc = load(results)
    summary = summarise(dev, edge)
    if summary.empty:
        raise SystemExit("No latency CSVs found - run the benchmarks first.")
    summary.to_csv(figs / "latency_summary.csv", index=False)
    print(summary.to_string(index=False))

    # 1. Latency CDF
    fig, ax = plt.subplots(figsize=(8, 5))
    for df, keys, mode in [(dev, ["model", "imgsz"], "on_device"),
                           (edge, ["network", "model", "imgsz", "jpeg_quality"], "edge")]:
        if df is None:
            continue
        for k, g in df.groupby(keys):
            x = np.sort(g.total_ms.values)
            name = f"device {k[0]}@{k[1]}" if mode == "on_device" else f"edge {k[1]}@{k[2]} q{k[3]} {k[0]}"
            ax.plot(x, np.arange(1, len(x) + 1) / len(x), label=name.replace(".pt", ""))
    ax.axvline(AR_BUDGET_30FPS_MS, ls="--", c="grey")
    ax.text(AR_BUDGET_30FPS_MS, 0.02, " 30 FPS budget", color="grey")
    ax.set(xlabel="End-to-end latency per frame (ms)", ylabel="CDF", title="Per-frame detection latency")
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(figs / "fig_latency_cdf.png", dpi=150)

    # 2. Edge latency breakdown
    if edge is not None and not edge.empty:
        b = edge.groupby(["network", "jpeg_quality", "resize"])[["encode_ms", "network_ms", "server_ms"]].median()
        ax = b.plot(kind="bar", stacked=True, figsize=(9, 5))
        ax.set(ylabel="Median latency (ms)", title="Edge offloading latency breakdown",
               xlabel="(network, JPEG quality, resize)")
        ax.axhline(AR_BUDGET_30FPS_MS, ls="--", c="grey")
        plt.tight_layout()
        plt.savefig(figs / "fig_edge_breakdown.png", dpi=150)

    # 3. Accuracy vs latency
    if acc is not None:
        acc = acc.copy()
        acc["jpeg_quality"] = acc["jpeg_quality"].astype(str)
        acc["resize"] = acc["resize"].astype(str)
        s = summary.copy()
        s["jpeg_quality"] = s["jpeg_quality"].astype(str)
        s["resize"] = s["resize"].astype(str)
        merged = s.merge(acc, on=["model", "imgsz", "jpeg_quality", "resize"], how="inner")
        merged.to_csv(figs / "tradeoff.csv", index=False)
        if not merged.empty:
            fig, ax = plt.subplots(figsize=(8, 5))
            for mode, marker in [("on_device", "o"), ("edge", "s")]:
                g = merged[merged["mode"] == mode]
                ax.scatter(g.median_ms, g.mAP50_95, marker=marker, s=60, label=mode.replace("_", "-"))
                for _, r in g.iterrows():
                    ax.annotate(label(r), (r.median_ms, r.mAP50_95), fontsize=6, xytext=(3, 3),
                                textcoords="offset points")
            for budget, txt in [(AR_BUDGET_60FPS_MS, "60 FPS"), (AR_BUDGET_30FPS_MS, "30 FPS")]:
                ax.axvline(budget, ls="--", c="grey")
                ax.text(budget, ax.get_ylim()[0], f" {txt}", color="grey", fontsize=8)
            ax.set(xlabel="Median end-to-end latency (ms)", ylabel="mAP@0.5:0.95",
                   title="Accuracy-latency trade-off: on-device vs. edge")
            ax.legend()
            fig.tight_layout()
            fig.savefig(figs / "fig_accuracy_vs_latency.png", dpi=150)
        else:
            print("Note: no latency configuration matched an accuracy row (check model/imgsz/quality values).")
    print(f"Figures saved in {figs}")


if __name__ == "__main__":
    main()
