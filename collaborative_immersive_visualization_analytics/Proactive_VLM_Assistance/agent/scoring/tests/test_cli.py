"""`python -m agent.scoring`, as a researcher runs it from the repo root: exporting sessions' Findings, and reporting
the labelled results."""

import shutil
from pathlib import Path

from scoring.__main__ import main
from scoring.export import NUMBERS_COLUMNS, write_sheet

from .test_export import GOLDEN, IMAGES, relabel, sheet


def exportable_session(tmp_path) -> Path:
    session = tmp_path / "Recordings" / GOLDEN.name
    shutil.copytree(GOLDEN, session)
    for image in IMAGES:
        (session / image).parent.mkdir(parents=True, exist_ok=True)
        (session / image).write_bytes(b"jpg")
    (tmp_path / "DxRData").mkdir()
    (tmp_path / "DxRData" / "Iris.csv").write_text("Id\n1\n", encoding="utf-8")
    return session


def test_export_then_report_each_session_given(tmp_path, capsys):
    session = exportable_session(tmp_path)
    relabel(session, "Cells seem to thin out, or -0.5 lower.")
    out = tmp_path / "findings"

    assert main(["export", str(session), "--out", str(out), "--data", str(tmp_path / "DxRData")]) == 0
    assert "2 Findings" in capsys.readouterr().out
    numbers = sheet(out / GOLDEN.name / "numbers.csv")
    assert [n["number"] for n in numbers] == ["3.4", "2.8", "-0.5"]
    numbers[2]["true_value"] = "-1"
    write_sheet(out / GOLDEN.name / "numbers.csv", NUMBERS_COLUMNS, numbers)

    assert main(["report", str(out), "--out", str(tmp_path / "report.md")]) == 0
    printed = capsys.readouterr().out
    assert "## Iris" in printed
    # Numbers 3, with a true value 1, n/a 0, not labelled 2; median and largest off 0.5, and relative 50%, as -0.5
    # against -1 is off by 0.5, half the true value.
    assert "| 3 | 1 | 0 | 2 | 0.5 | 0.5 | 50% | 50% |" in printed
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == printed


def test_an_export_that_fails_says_why_and_exports_the_rest(tmp_path, capsys):
    session = exportable_session(tmp_path)
    out = tmp_path / "findings"

    assert main(["export", str(tmp_path / "nothing"), str(session), "--out", str(out), "--data",
                 str(tmp_path / "DxRData")]) == 1

    assert "session.json" in capsys.readouterr().err
    assert (out / GOLDEN.name / "findings.csv").is_file()
