from pathlib import Path

from src.common.errors import MissingDependencyError


def import_pyplot():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise MissingDependencyError(
            "matplotlib is required for graphs. Activate the virtual environment and run: "
            "pip install -r requirements.txt ({})".format(error)
        )
    return plt


def full_windows(windows):
    return [w for w in windows if not w["partial"] and w["bits_per_second"] is not None]


def plot_rate_timeline(analysis, output_path, title, epochs=None, banner=None, origin=None):
    plt = import_pyplot()
    windows = full_windows(analysis["windows"])
    origin = analysis["capture"]["start_epoch_s"] if origin is None else origin
    midpoints = [(w["window_start_s"] + w["window_end_s"]) / 2 - origin for w in windows]
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True)
    top.plot(midpoints, [w["bits_per_second"] / 1e6 for w in windows], color="#1f4e9c", linewidth=1.5, label="Observed rate")
    bottom.plot(midpoints, [w["packets_per_second"] for w in windows], color="#b5470a", linewidth=1.5, label="Observed packet rate")
    if epochs:
        capped_labelled = False
        for epoch in epochs:
            start, end = epoch["start_s"] - origin, epoch["end_s"] - origin
            target = epoch["target_bandwidth_mbps"]
            shade = "#e8eef8" if epoch["index"] % 2 == 0 else "#f5f0e6"
            for axis in (top, bottom):
                axis.axvspan(start, end, color=shade, alpha=0.8, zorder=0)
            if target is not None:
                top.hlines(target, start, end, colors="#c0392b", linestyles="--", linewidth=2, label=None if capped_labelled else "Configured cap (plan)")
                capped_labelled = True
            loss = epoch.get("target_loss_percent")
            parts = ([] if target is None else ["{} Mbps".format(target)]) + ([] if loss is None else ["loss {:g}%".format(loss)])
            top.text((start + end) / 2, top.get_ylim()[1] * 0.97, " + ".join(parts) or "unrestricted", ha="center", va="top", fontsize=9)
    top.set_ylabel("Mbit/s")
    bottom.set_ylabel("packets/s")
    bottom.set_xlabel("Seconds since {}".format("schedule start" if epochs else "capture start"))
    top.set_title(title)
    top.legend(loc="lower right")
    top.grid(alpha=0.3)
    bottom.grid(alpha=0.3)
    if banner:
        figure.text(0.5, 0.5, banner, ha="center", va="center", fontsize=26, color="red", alpha=0.18, rotation=20)
    figure.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=130)
    plt.close(figure)
    return output_path


def plot_comparison_bars(rows, output_path, title, banner=None):
    plt = import_pyplot()
    labels = [r["label"] for r in rows]
    figure, axes = plt.subplots(1, 3, figsize=(12, 4))
    series = [
        ("Mean rate (Mbit/s)", [(r["mean_bits_per_second"] or 0) / 1e6 for r in rows]),
        ("Mean packets/s", [r["mean_packets_per_second"] or 0 for r in rows]),
        ("Median packet size (bytes)", [r["packet_size_median"] or 0 for r in rows]),
    ]
    for axis, (name, values) in zip(axes, series):
        axis.bar(labels, values, color="#1f4e9c")
        axis.set_title(name, fontsize=10)
        axis.tick_params(axis="x", rotation=20)
        axis.grid(axis="y", alpha=0.3)
    figure.suptitle(title)
    if banner:
        figure.text(0.5, 0.5, banner, ha="center", va="center", fontsize=26, color="red", alpha=0.18, rotation=15)
    figure.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=130)
    plt.close(figure)
    return output_path


def plot_run_overlay(run_results, output_path, title, banner=None):
    plt = import_pyplot()
    figure, axis = plt.subplots(figsize=(10, 5))
    for result in run_results:
        analysis = result["analysis"]
        origin = result["epochs"][0]["start_s"]
        windows = full_windows(analysis["windows"])
        manifest = result["manifest"]
        axis.plot(
            [(w["window_start_s"] + w["window_end_s"]) / 2 - origin for w in windows],
            [w["bits_per_second"] / 1e6 for w in windows],
            label=manifest.get("session_label") or "{} / {}".format(manifest["profile_id"], manifest["content_category"]),
            linewidth=1.3,
        )
    axis.set_xlabel("Seconds since schedule start")
    axis.set_ylabel("Observed Mbit/s")
    axis.set_title(title)
    axis.legend(fontsize=8)
    axis.grid(alpha=0.3)
    if banner:
        figure.text(0.5, 0.5, banner, ha="center", va="center", fontsize=26, color="red", alpha=0.18, rotation=20)
    figure.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=130)
    plt.close(figure)
    return output_path
