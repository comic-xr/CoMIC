"""Load the published measurement summaries and validate their aggregation units.

The CSV files already contain accepted experiment summaries. Loading them does
not execute reconstruction models or recalculate image-quality metrics.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


class DataValidationError(ValueError):
    """A bundled table does not satisfy its documented data contract."""


# Rows describe aggregation units; they are not independent-scene counts.


class FigureDataset:
    """Provide validated, cached access to the nine published summary tables."""

    def __init__(self, input_dir: Path) -> None:
        self.input_dir = Path(input_dir).resolve()
        self._tables: dict[str, pd.DataFrame] = {}
        schema_path = Path(__file__).with_name("measurement_tables.json")
        self._schemas = json.loads(schema_path.read_text())

    def table(self, filename: str) -> pd.DataFrame:
        """Read one table, preserving excluded rows and original numeric values."""
        if filename not in self._schemas:
            raise DataValidationError(f"Unknown summary table: {filename}")
        if filename in self._tables:
            return self._tables[filename]

        path = self.input_dir / filename
        if not path.is_file():
            raise DataValidationError(f"Required summary table is missing: {path}")
        table = pd.read_csv(path)
        schema = self._schemas[filename]
        missing = set(schema["columns"]) - set(table.columns)
        if missing:
            raise DataValidationError(
                f"{filename} is missing columns: {', '.join(sorted(missing))}"
            )
        expect_rows(table, schema["rows"], filename)
        if table.duplicated(schema["key"]).any():
            raise DataValidationError(
                f"{filename} repeats an aggregation key: {schema['key']}"
            )

        # The excluded CPU block intentionally has no admitted numeric estimate.
        admitted_rows = table
        if filename == "cpu_values.csv":
            admitted_rows = table[
                table["status"] == "paired_synthesis_complete"
            ]
        for column in schema["numeric_columns"]:
            values = pd.to_numeric(admitted_rows[column], errors="coerce")
            if not np.isfinite(values.to_numpy(dtype=float)).all():
                raise DataValidationError(
                    f"{filename}: admitted values in {column!r} must be finite"
                )
        self._tables[filename] = table
        return table

    @property
    def network_pair_counts(self) -> dict[str, Any]:
        """Return recorded technical-pair counts for each network contrast."""
        path = self.input_dir / "network_pair_counts.json"
        try:
            counts = json.loads(path.read_text())
        except (OSError, ValueError, KeyError) as error:
            raise DataValidationError(
                f"Network pair metadata cannot be read from {path}"
            ) from error
        return counts

    def validate_all(self) -> None:
        """Validate all tables before writing any figure output."""
        for filename in self._schemas:
            self.table(filename)
        cpu_table = self.table("cpu_values.csv")
        accepted = cpu_table["status"] == "paired_synthesis_complete"
        excluded = cpu_table[~accepted]
        if accepted.sum() != 11 or len(excluded) != 1:
            raise DataValidationError(
                "CPU summaries must retain 11 admitted blocks and one exclusion"
            )
        excluded_row = excluded.iloc[0]
        if (excluded_row["model_id"], excluded_row["stratum"]) != (
            "infinisplat2", "outdoor"
        ):
            raise DataValidationError(
                "The original CPU exclusion is InfiniSplat v2 outdoor"
            )
        for profile in ("rtt100_clean", "rtt50_iid1", "rtt50_burst1"):
            recorded = self.network_pair_counts.get(profile, {})
            if recorded.get("pairs") != 48:
                raise DataValidationError(
                    f"{profile} must retain its 48 recorded technical pairs"
                )


def expect_rows(table: pd.DataFrame, expected: int, context: str) -> None:
    """Check an aggregation unit explicitly, including under optimized Python."""
    if len(table) != expected:
        raise DataValidationError(
            f"{context}: expected {expected} rows, received {len(table)}"
        )
