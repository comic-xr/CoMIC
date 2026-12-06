"""The results of Findings people have labelled (#89), as Markdown: for each Dataset on its own, how many Findings were
true and how far off their numbers were. Nothing here calls a model."""

import csv
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional

NOT_A_MEASURE = "n/a"


class LabelError(Exception):
    """A label that can't be read, and where it is."""


def report(folders: Iterable[Path]) -> str:
    """The results of every export in `folders`, or under them, as Markdown.

    Raises LabelError when a label isn't one the README allows, naming its file and row, or when there is no export."""
    exports = sorted({p.parent for folder in folders for p in Path(folder).rglob("findings.csv")})
    if not exports:
        raise LabelError("There is no findings.csv in " + ", ".join(str(f) for f in folders) + ": export a session "
                         "first (README, \"Scoring Findings\").")
    findings: Dict[str, List[Optional[bool]]] = defaultdict(list)
    numbers: Dict[str, List[tuple]] = defaultdict(list)
    for export in exports:
        datasets = {}
        for row, line in rows(export / "findings.csv"):
            datasets[row["finding"]] = row["dataset"]
            findings[row["dataset"]].append(truth(row["true_or_false"], export / "findings.csv", line))
        for row, line in rows(export / "numbers.csv"):
            numbers[datasets[row["finding"]]].append(
                (float(row["number"]), true_value(row["true_value"], export / "numbers.csv", line)))

    lines = ["# Findings, scored by hand", "",
             "From " + str(len(exports)) + " exported session" + ("" if len(exports) == 1 else "s") + ". Each "
             "Dataset is reported on its own.", ""]
    for dataset in sorted(findings):
        lines += ["## " + dataset, ""]
        lines += findings_table(findings[dataset]) + [""] + numbers_table(numbers[dataset]) + [""]
    return "\n".join(lines)


def rows(path: Path):
    """Each row of the sheet at `path`, with its row number counting the header as 1."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            yield row, line


def truth(label: str, path: Path, line: int) -> Optional[bool]:
    label = label.strip().lower()
    if label in ("true", "false"):
        return label == "true"
    if label:
        raise LabelError(str(path) + " row " + str(line) + ": true_or_false is \"" + label + "\", not true, false or "
                         "empty.")
    return None


def true_value(value: str, path: Path, line: int):
    """A number's true value: a number, NOT_A_MEASURE for a number that states no measure, or None, not yet labelled."""
    value = value.strip()
    if not value:
        return None
    if value.lower() == NOT_A_MEASURE:
        return NOT_A_MEASURE
    try:
        return float(value)
    except ValueError:
        raise LabelError(str(path) + " row " + str(line) + ": true_value is \"" + value + "\", not a number, " +
                         NOT_A_MEASURE + " or empty.") from None


def findings_table(labels: List[Optional[bool]]) -> List[str]:
    true, false = labels.count(True), labels.count(False)
    share = percent(true / (true + false)) if true + false else "-"
    return ["| Findings | True | False | Not labelled | Share true |", "|---|---|---|---|---|",
            "| " + " | ".join(str(n) for n in (len(labels), true, false, labels.count(None))) + " | " + share + " |"]


def numbers_table(numbers: List[tuple]) -> List[str]:
    if not numbers:
        return ["No Finding states a number."]
    measured = [(n, t) for n, t in numbers if isinstance(t, float)]
    off = [abs(n - t) for n, t in measured]
    relative = [abs(n - t) / abs(t) for n, t in measured if t != 0]
    cells = [str(len(numbers)), str(len(measured)), str(sum(1 for _, t in numbers if t == NOT_A_MEASURE)),
             str(sum(1 for _, t in numbers if t is None)),
             amount(statistics.median(off)) if off else "-", amount(max(off)) if off else "-",
             percent(statistics.median(relative)) if relative else "-", percent(max(relative)) if relative else "-"]
    return ["How far off each number was from the value it should have been, as a difference and as a share of that "
            "value.", "",
            "| Numbers | With a true value | n/a | Not labelled | Median off | Largest off | Median off, relative | "
            "Largest off, relative |", "|---|---|---|---|---|---|---|---|", "| " + " | ".join(cells) + " |"]


def amount(x: float) -> str:
    return "{:g}".format(round(x, 3))


def percent(share: float) -> str:
    return str(round(share * 100)) + "%"
