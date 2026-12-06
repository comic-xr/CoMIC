"""Exports a session's Findings for people to label (#89): one folder per session, holding

- `findings.csv`, a row per Finding, in the order shown, with the offer it answered, its Chart, its title and label, and
  the images it was read from, and empty `true_or_false` and `notes` columns to fill in;
- `numbers.csv`, a row per number in a Finding's title or label, with the words around it, and empty `true_value` and
  `notes` columns to fill in;
- `images/<step>/`, each image the model was shown when it wrote the Finding, numbered in the order it was shown;
- `data/<Dataset>.csv`, the Dataset's CSV, which ADR 0005 allows offline.

It reads the session's `events.jsonl` and `session.json` as the Space writes them, and nothing the agent wrote. No
model is called: the scoring is done by people, as the paper's LLM rater struggles with visual output (§5.1)."""

import csv
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List

FINDINGS_COLUMNS = ["finding", "session", "dataset", "chart", "offer", "title", "label", "images", "true_or_false",
                    "notes"]
NUMBERS_COLUMNS = ["finding", "in", "number", "context", "true_value", "notes"]

# A number standing alone, as in "3.4", "~2", "40%", "-0.5" or each end of "4-5", but not one in a word or tag such as
# C2 or H1-S2, nor the 3 of "3D". Read as the sidecar's card text reads numbers, but kept apart from it on purpose.
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.]*\d)(?![dD]\b)")
# The words either side of a number that `numbers.csv` gives with it.
CONTEXT_WORDS = 4
UNDERLINE_TAG = re.compile(r"</?u>")


class ExportError(Exception):
    """A session that can't be exported, and why."""


@dataclass(frozen=True)
class Finding:
    step: str
    moment: str
    chart: str
    title: str
    label: str
    images: List[str]


def export_session(session: Path, out_root: Path, data: Path) -> Path:
    """Exports the Findings of the session folder `session` to `out_root/<its name>`, with the Dataset's CSV from the
    folder `data`, and returns that folder.

    Raises ExportError when `session` isn't a session folder, the Dataset's CSV isn't in `data`, or the session has been
    exported to `out_root` already, so that no label is ever overwritten."""
    settings_file = session / "session.json"
    events_file = session / "events.jsonl"
    if not settings_file.is_file() or not events_file.is_file():
        raise ExportError(str(session) + " isn't a session folder: it has no session.json or events.jsonl.")
    settings = json.loads(settings_file.read_text(encoding="utf-8"))
    dataset = settings["dataset"]
    dataset_csv = data / (dataset + ".csv")
    if not dataset_csv.is_file():
        raise ExportError("The Dataset's CSV, " + str(dataset_csv) + ", isn't there (README, \"Datasets and Specs\").")
    out = out_root / session.name
    if out.exists():
        raise ExportError(str(session) + " is already exported, to " + str(out) + ". Its labels are kept: move or "
                          "delete that folder to export it again.")

    events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    offers = {e["moment"]: UNDERLINE_TAG.sub("", e["card"]["card_text"])
              for e in events if e["type"] == "card_shown"}
    findings = [Finding(e["step"], e["moment"], e["chart"], e["title"], e["label"], e["images"])
                for e in events if e["type"] == "finding_shown"]
    specs = [s["file"] for s in settings["specs"]]

    out.mkdir(parents=True)
    (out / "data").mkdir()
    shutil.copyfile(dataset_csv, out / "data" / dataset_csv.name)
    finding_rows = []
    number_rows = []
    for finding in findings:
        finding_rows.append({
            "finding": finding.step,
            "session": session.name,
            "dataset": dataset,
            "chart": finding.chart,
            "offer": offers.get(finding.moment, ""),
            "title": finding.title,
            "label": finding.label,
            "images": "; ".join(copy_images(session, finding, out)),
        })
        for where in ("title", "label"):
            for number, context in numbers_in(getattr(finding, where), specs):
                number_rows.append({"finding": finding.step, "in": where, "number": number, "context": context})
    write_sheet(out / "findings.csv", FINDINGS_COLUMNS, finding_rows)
    write_sheet(out / "numbers.csv", NUMBERS_COLUMNS, number_rows)
    return out


def copy_images(session: Path, finding: Finding, out: Path) -> List[str]:
    """Copies each image of `finding` to `out/images/<step>/`, numbered in the order the model was shown it, and gives
    each copy's path relative to `out`, or, for an image the session doesn't have, `missing: ` and its own path."""
    folder = out / "images" / finding.step
    folder.mkdir(parents=True)
    listed = []
    for number, image in enumerate(finding.images, start=1):
        source = session / image
        if not source.is_file():
            listed.append("missing: " + image)
            continue
        copy = folder / (str(number) + "-" + source.name)
        shutil.copyfile(source, copy)
        listed.append(copy.relative_to(out).as_posix())
    return listed


def numbers_in(text: str, specs: Iterable[str]) -> List[tuple]:
    """Each number `text` states, as it writes it, with the words around it, leaving out anything in backticks and the
    Spec files named in `specs`, whose digits are names."""
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m.group()), text)
    for spec in specs:
        plain = plain.replace(spec, " " * len(spec))
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    found = []
    for match in NUMBER.finditer(plain):
        at = next(i for i, (start, end) in enumerate(words) if start <= match.start() < end)
        around = words[max(0, at - CONTEXT_WORDS):at + CONTEXT_WORDS + 1]
        found.append((match.group(), text[around[0][0]:around[-1][1]]))
    return found


def write_sheet(path: Path, columns: List[str], rows: List[Dict[str, str]]) -> None:
    """Writes `rows` as a CSV under `columns`, those a row lacks left empty, with a byte-order mark, so that a
    spreadsheet opens it as UTF-8."""
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, columns, restval="")
        writer.writeheader()
        writer.writerows(rows)
