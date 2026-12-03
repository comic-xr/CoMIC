"""Shared figure styling and output helpers for the course results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure

MODEL_IDS = ["anysplat", "da3", "infinisplat2", "worldmirror2", "yonosplat", "zipsplat"]
MODEL_NAMES = ["AnySplat", "DA3", "InfiniSplat v2", "WorldMirror 2", "YoNoSplat", "ZipSplat"]
BLUE = "#2166AC"
ORANGE = "#B85D13"
GREEN = "#21694E"
PURPLE = "#705A91"
GRAY = "#7A8389"
INK = "#1B2630"
LIGHT = "#F2F5F6"


def configure_plot_style(group: str) -> None:
    """Apply the original report layout without changing measurement values."""
    base = {
        "font.family": "DejaVu Sans",
        "font.size": 8 if group == "service" else 8.5,
        "axes.titlesize": 9,
        "axes.labelsize": 8 if group == "service" else 8.5,
        "xtick.labelsize": 7.5 if group == "service" else 8,
        "ytick.labelsize": 8 if group == "service" else 8.5,
        "axes.titleweight": "bold",
        "axes.linewidth": 0.6,
        "axes.edgecolor": "#A5ADB3",
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }
    if group == "service":
        base["svg.fonttype"] = "none"
    plt.rcParams.update(base)


def clean_axes(axis: Axes, grid: str = "x") -> None:
    """Use unobtrusive grid lines and retain the original report styling."""
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_axisbelow(True)
    axis.grid(axis=grid, color="#E4E8EB", lw=0.6)
    axis.tick_params(width=0.5, length=3)


def clean_input_axes(axis: Axes) -> None:
    """Apply the original input-study grid color."""
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#E3E8EC", lw=0.6)
    axis.tick_params(width=0.5, length=3)


def label_model_rows(axis: Axes, labels: bool = False) -> None:
    """Place the six systems in a consistent order with alternating shading."""
    axis.set_yticks(range(6), MODEL_NAMES if labels else [""] * 6)
    axis.set_ylim(5.58, -0.58)
    axis.tick_params(axis="y", length=0)
    axis.spines["left"].set_visible(False)
    for index in range(6):
        if index % 2 == 0:
            axis.axhspan(index - 0.48, index + 0.48, color=LIGHT, zorder=0)


def save_figure(
    figure: Figure,
    stem: str,
    output_dir: Path,
    *,
    white_background: bool = False,
) -> dict[str, Any]:
    """Save a PDF/PNG pair and return its public caption and measurement scope."""
    description_path = Path(__file__).with_name("figure_descriptions.json")
    description = json.loads(description_path.read_text())[stem]
    output_files = []
    for extension in ("pdf", "png"):
        path = output_dir / f"{stem}.{extension}"
        options = {"dpi": 300}
        if white_background:
            options["facecolor"] = "white"
        figure.savefig(path, **options)
        output_files.append(path.name)
    result = {
        "name": stem,
        "size_inches": list(figure.get_size_inches()),
        **description,
        "files": output_files,
    }
    plt.close(figure)
    return result
