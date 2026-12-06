"""Scores Findings offline, by hand: `python -m agent.scoring <command>` from the repo root (README, "Scoring
Findings").

- `export <session folder>...` exports each session's Findings, with their images and the Dataset's CSV, for people to
  label.
- `report <export folder>...` reports the labelled Findings, each Dataset on its own."""

import argparse
import csv
import sys
from pathlib import Path
from typing import List, Optional

from .export import ExportError, export_session
from .report import LabelError, report

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "Assets" / "StreamingAssets" / "DxRData"
FINDINGS = REPO / "Recordings" / "findings"


def parser() -> argparse.ArgumentParser:
    parse = argparse.ArgumentParser(prog="python -m agent.scoring", description=__doc__.splitlines()[0])
    commands = parse.add_subparsers(dest="command", required=True)

    export = commands.add_parser("export", help="export sessions' Findings for people to label")
    export.add_argument("sessions", type=Path, nargs="+", help="session folders, such as Recordings/<session>")
    export.add_argument("--out", type=Path, default=FINDINGS,
                        help="where each session's export goes, in a folder named as the session (default %(default)s)")
    export.add_argument("--data", type=Path, default=DATA,
                        help="the folder holding the Datasets' CSVs (default %(default)s)")

    results = commands.add_parser("report", help="report labelled Findings, each Dataset on its own")
    results.add_argument("exports", type=Path, nargs="*", default=[FINDINGS],
                         help="exports, or folders holding them (default %(default)s)")
    results.add_argument("--out", type=Path, help="also write the report to this file")
    return parse


def main(argv: Optional[List[str]] = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "export":
        failed = False
        for session in args.sessions:
            try:
                out = export_session(session, args.out, args.data)
            except ExportError as e:
                print(e, file=sys.stderr)
                failed = True
                continue
            with (out / "findings.csv").open(newline="", encoding="utf-8-sig") as f:
                count = sum(1 for _ in csv.DictReader(f))
            print("Exported " + str(count) + " Finding" + ("" if count == 1 else "s") + " of " + session.name +
                  " to " + str(out) + ".")
        return 1 if failed else 0

    try:
        text = report(args.exports)
    except LabelError as e:
        print(e, file=sys.stderr)
        return 1
    print(text, end="")
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
