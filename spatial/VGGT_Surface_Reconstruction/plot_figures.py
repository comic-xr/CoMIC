#!/usr/bin/env python3
"""Generate the seven course-report figures from published measurement summaries."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from figure_data import DataValidationError, FigureDataset


def parse_arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Read the data location, independent output location, and figure group."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Directory containing the nine CSV files and figure metadata",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Output directory outside the input directory",
    )
    parser.add_argument(
        "--group",
        choices=("all", "service", "input"),
        default="all",
        help="Generate all figures, service figures 1–4, or input figures 5–7",
    )
    arguments = parser.parse_args(argv)
    arguments.input_dir = arguments.input_dir.resolve()
    arguments.output_dir = arguments.output_dir.resolve()
    if (
        arguments.output_dir == arguments.input_dir
        or arguments.input_dir in arguments.output_dir.parents
    ):
        parser.error("--output-dir must be outside --input-dir")
    return arguments


def main(argv: Sequence[str] | None = None) -> int:
    """Validate summaries, render the selected figures, and write their captions."""
    arguments = parse_arguments(argv)
    dataset = FigureDataset(arguments.input_dir)
    try:
        dataset.validate_all()
    except DataValidationError as error:
        raise SystemExit(str(error)) from error

    # Plotting modules are loaded only after the data contract has passed.
    from input_figures import (
        plot_input_mapping,
        plot_input_service_response,
        plot_zip_budget_quality,
    )
    from service_figures import (
        plot_cpu_effects,
        plot_network_effects,
        plot_service_baseline,
        plot_worldmirror_interaction,
    )

    groups = {
        "service": [
            plot_service_baseline,
            plot_network_effects,
            plot_cpu_effects,
            plot_worldmirror_interaction,
        ],
        "input": [
            plot_input_mapping,
            plot_input_service_response,
            plot_zip_budget_quality,
        ],
    }
    selected_groups = ("service", "input") if arguments.group == "all" else (arguments.group,)
    arguments.output_dir.mkdir(parents=True, exist_ok=True)
    rendered_figures = []
    for group in selected_groups:
        for render in groups[group]:
            rendered_figures.append(render(dataset, arguments.output_dir))

    summary = {
        "figure_count": len(rendered_figures),
        "input_directory": str(arguments.input_dir),
        "model_runs": 0,
        "quality_metric_evaluations": 0,
        "figures": rendered_figures,
    }
    (arguments.output_dir / "figures.json").write_text(
        json.dumps(summary, indent=2) + "\n"
    )
    print(f"Saved {len(rendered_figures)} PDF/PNG figure pairs to {arguments.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
