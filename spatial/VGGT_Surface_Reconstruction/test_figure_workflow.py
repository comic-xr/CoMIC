"""Regression checks for data units, safe imports, and output separation."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from figure_data import DataValidationError, FigureDataset

DATA_DIR = Path(__file__).resolve().parent
TABLE_FILES = (
    "baseline_values.csv",
    "network_scene_values.csv",
    "cpu_values.csv",
    "wm_values.csv",
    "input_mapping_quality.csv",
    "input_size_service_scenes.csv",
    "zip_policy_scene_means.csv",
    "zip_policy_pairs.csv",
    "zip_policy_means.csv",
)


class FigureWorkflowTests(unittest.TestCase):
    """Verify contracts that can silently change the scientific interpretation."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="comic-figure-test-")
        self.input_dir = Path(self.temporary.name)
        for filename in (*TABLE_FILES, "network_pair_counts.json"):
            shutil.copyfile(DATA_DIR / filename, self.input_dir / filename)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_all_bundled_tables_validate_and_keep_original_exclusion(self) -> None:
        dataset = FigureDataset(self.input_dir)
        dataset.validate_all()
        table = dataset.table("cpu_values.csv")
        accepted = table["status"] == "paired_synthesis_complete"
        self.assertEqual(int(accepted.sum()), 11)
        self.assertEqual(len(table[~accepted]), 1)

    def test_duplicate_aggregation_key_is_rejected(self) -> None:
        path = self.input_dir / "baseline_values.csv"
        table = pd.read_csv(path)
        table.loc[1, "model_id"] = table.loc[0, "model_id"]
        table.to_csv(path, index=False)
        with self.assertRaisesRegex(DataValidationError, "aggregation key"):
            FigureDataset(self.input_dir).table(path.name)

    def test_missing_measurement_column_is_rejected(self) -> None:
        path = self.input_dir / "wm_values.csv"
        table = pd.read_csv(path).drop(columns=["difference_in_differences"])
        table.to_csv(path, index=False)
        with self.assertRaisesRegex(DataValidationError, "missing columns"):
            FigureDataset(self.input_dir).table(path.name)

    def test_nonfinite_admitted_measurement_is_rejected(self) -> None:
        path = self.input_dir / "cpu_values.csv"
        table = pd.read_csv(path)
        accepted_index = table.index[
            table["status"] == "paired_synthesis_complete"
        ][0]
        table.loc[accepted_index, "ready_mean_s"] = float("nan")
        table.to_csv(path, index=False)
        with self.assertRaisesRegex(DataValidationError, "must be finite"):
            FigureDataset(self.input_dir).table(path.name)

    def test_output_inside_input_is_rejected_without_creating_it(self) -> None:
        output_dir = self.input_dir / "generated"
        completed = subprocess.run(
            [
                sys.executable,
                str(DATA_DIR / "plot_figures.py"),
                "--input-dir",
                str(self.input_dir),
                "--output-dir",
                str(output_dir),
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("must be outside", completed.stderr)
        self.assertFalse(output_dir.exists())

    def test_imports_do_not_parse_cli_arguments_or_render_figures(self) -> None:
        check = (
            "import sys; "
            f"sys.path.insert(0, {str(DATA_DIR)!r}); "
            "sys.argv = ['external-application', '--unrelated-argument']; "
            "import plot_figures, service_figures, input_figures; "
            "import matplotlib.pyplot as plt; "
            "assert plt.get_fignums() == []"
        )
        completed = subprocess.run(
            [sys.executable, "-c", check],
            cwd=self.input_dir,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(
            sorted(path.name for path in self.input_dir.iterdir()),
            sorted((*TABLE_FILES, "network_pair_counts.json")),
        )


if __name__ == "__main__":
    unittest.main()
