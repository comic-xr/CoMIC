"""Exporting a session's Findings for people to label (#89): each Finding with the images it was read from and the
Dataset's CSV beside it, which ADR 0005 allows offline, and room to label it true or false and each number in it with
the value it should have been. Driven here with the golden session the C# tests write (`WriteFindingSessionTests`), so
a change to how the Space logs a Finding fails here too."""

import csv
import shutil
from pathlib import Path

import pytest

from scoring.export import ExportError, export_session

GOLDEN = Path(__file__).resolve().parents[3] / "tests" / "contract" / "findings" / "2026-10-23T20-46-05Z_Iris"
IMAGES = ["captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C2-top.jpg",
          "captures/H5.jpg", "projections/C3-front.jpg", "projections/C3-side.jpg"]


@pytest.fixture
def session(tmp_path):
    """The golden session's folder, with each image its Findings name, each holding its own path."""
    folder = tmp_path / "Recordings" / GOLDEN.name
    shutil.copytree(GOLDEN, folder)
    for image in IMAGES:
        (folder / image).parent.mkdir(parents=True, exist_ok=True)
        (folder / image).write_bytes(image.encode())
    return folder


@pytest.fixture
def data(tmp_path):
    folder = tmp_path / "DxRData"
    folder.mkdir()
    (folder / "Iris.csv").write_text("Id,SepalLengthCm,SepalWidthCm,PetalLengthCm,PetalWidthCm,Species\n"
                                     "1,5.1,3.5,1.4,0.2,Iris-setosa\n", encoding="utf-8")
    return folder


def relabel(session: Path, label: str) -> None:
    """Gives the session's second Finding, H5-S1, `label` in place of its own."""
    events = session / "events.jsonl"
    text = events.read_text(encoding="utf-8")
    old = "Most rows seem to fall in 2 or 3 cells around the middle."
    assert old in text
    events.write_text(text.replace(old, label), encoding="utf-8")


def sheet(path: Path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def test_each_finding_is_a_row_to_label_with_its_offer_its_chart_and_its_images(session, data, tmp_path):
    out = export_session(session, tmp_path / "findings", data)

    assert out == tmp_path / "findings" / GOLDEN.name
    findings = sheet(out / "findings.csv")
    assert [f["finding"] for f in findings] == ["H1-S2", "H5-S1"]
    first = findings[0]
    assert first == {
        "finding": "H1-S2",
        "session": GOLDEN.name,
        "dataset": "Iris",
        "chart": "02-sepal-width-bars.json",
        "offer": "It seems as if you are comparing bar heights. Would you like me to sum them up?",
        "title": "One colour's bars may stand tallest",
        "label": "The blue bars seem tallest, at about 3.4 on average (approximate), against roughly 2.8 for the "
                 "others; `02-sepal-width-bars.json` shows no other split.",
        "images": "images/H1-S2/1-H1.jpg; images/H1-S2/2-C2-front.jpg; images/H1-S2/3-C2-side.jpg; "
                  "images/H1-S2/4-C2-top.jpg",
        "true_or_false": "",
        "notes": "",
    }
    assert findings[1]["chart"] == "03-sepal-density-heatmap.json"
    assert findings[1]["images"] == "images/H5-S1/1-H5.jpg; images/H5-S1/2-C3-front.jpg; images/H5-S1/3-C3-side.jpg"


def test_each_image_is_copied_in_the_order_the_model_was_shown_it(session, data, tmp_path):
    out = export_session(session, tmp_path / "findings", data)

    shown = sorted((out / "images" / "H1-S2").iterdir())
    assert [p.name for p in shown] == ["1-H1.jpg", "2-C2-front.jpg", "3-C2-side.jpg", "4-C2-top.jpg"]
    assert [p.read_bytes().decode() for p in shown] == IMAGES[:4]


def test_the_datasets_csv_is_copied_beside_the_findings(session, data, tmp_path):
    out = export_session(session, tmp_path / "findings", data)

    assert (out / "data" / "Iris.csv").read_bytes() == (data / "Iris.csv").read_bytes()


def test_each_number_in_a_finding_is_a_row_for_the_value_it_should_have_been(session, data, tmp_path):
    out = export_session(session, tmp_path / "findings", data)

    numbers = sheet(out / "numbers.csv")
    assert [(n["finding"], n["in"], n["number"]) for n in numbers] == [
        ("H1-S2", "label", "3.4"), ("H1-S2", "label", "2.8"), ("H5-S1", "label", "2"), ("H5-S1", "label", "3")]
    # Four words either side.
    assert numbers[0]["context"] == "seem tallest, at about 3.4 on average (approximate), against"
    assert numbers[2]["context"] == "seem to fall in 2 or 3 cells around"
    assert {n["true_value"] for n in numbers} == {""}
    assert list(numbers[0]) == ["finding", "in", "number", "context", "true_value", "notes"]


def test_both_ends_of_a_hyphen_range_and_a_negative_number_are_rows(session, data, tmp_path):
    relabel(session, "Petal length appears to range 4-5 cm, or -0.5 lower.")

    out = export_session(session, tmp_path / "findings", data)

    numbers = [(n["number"], n["context"]) for n in sheet(out / "numbers.csv") if n["finding"] == "H5-S1"]
    assert numbers == [("4", "length appears to range 4-5 cm, or -0.5 lower."),
                       ("5", "length appears to range 4-5 cm, or -0.5 lower."),
                       ("-0.5", "range 4-5 cm, or -0.5 lower.")]


def test_tags_step_ids_and_the_3_of_3d_are_not_rows(session, data, tmp_path):
    relabel(session, "C2 and H1-S2 both show a 3D cluster.")

    out = export_session(session, tmp_path / "findings", data)

    assert [n["number"] for n in sheet(out / "numbers.csv") if n["finding"] == "H5-S1"] == []


def test_an_image_the_session_doesnt_have_is_listed_as_missing(session, data, tmp_path):
    (session / "projections" / "C2-top.jpg").unlink()

    out = export_session(session, tmp_path / "findings", data)

    assert sheet(out / "findings.csv")[0]["images"].endswith("; missing: projections/C2-top.jpg")
    assert not (out / "images" / "H1-S2" / "4-C2-top.jpg").exists()


def test_an_export_already_there_is_never_overwritten_so_no_label_is_lost(session, data, tmp_path):
    out = export_session(session, tmp_path / "findings", data)
    (out / "findings.csv").write_text("labelled", encoding="utf-8")

    with pytest.raises(ExportError, match="already exported"):
        export_session(session, tmp_path / "findings", data)
    assert (out / "findings.csv").read_text(encoding="utf-8") == "labelled"


def test_a_session_whose_datasets_csv_isnt_there_isnt_exported(session, tmp_path):
    with pytest.raises(ExportError, match="Iris.csv"):
        export_session(session, tmp_path / "findings", tmp_path)
    assert not (tmp_path / "findings" / GOLDEN.name).exists()


def test_a_folder_that_isnt_a_session_isnt_exported(tmp_path, data):
    with pytest.raises(ExportError, match="session.json"):
        export_session(tmp_path, tmp_path / "findings", data)
