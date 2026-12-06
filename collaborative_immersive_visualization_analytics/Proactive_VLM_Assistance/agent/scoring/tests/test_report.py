"""The results of Findings people have labelled (#89): how often Findings were right, and how far off their numbers
were, for each Dataset on its own."""

from pathlib import Path

import pytest

from scoring.export import FINDINGS_COLUMNS, NUMBERS_COLUMNS, write_sheet
from scoring.report import LabelError, report


def exported(root: Path, session: str, dataset: str, labels, numbers=()):
    """An export of `session` whose Findings are labelled `labels` (true, false or blank), with `numbers`, each a
    (finding, number, true value) labelled."""
    folder = root / session
    folder.mkdir(parents=True)
    write_sheet(folder / "findings.csv", FINDINGS_COLUMNS, [
        {"finding": "H" + str(i) + "-S1", "session": session, "dataset": dataset, "chart": "01.json",
         "title": "A title", "label": "A label", "true_or_false": label} for i, label in enumerate(labels, start=1)])
    write_sheet(folder / "numbers.csv", NUMBERS_COLUMNS, [
        {"finding": finding, "in": "label", "number": number, "true_value": true} for finding, number, true in numbers])
    return folder


def section(text: str, heading: str) -> str:
    """The part of the report under `heading`, up to the next."""
    return text.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0]


def test_each_dataset_is_reported_on_its_own(tmp_path):
    exported(tmp_path, "s1_Iris", "Iris", ["true", "true", "TRUE", "false"])
    exported(tmp_path, "s2_cars", "cars", ["true", "false", "false", ""])
    exported(tmp_path, "s3_cars", "cars", ["False"])

    text = report([tmp_path])

    assert "| 5 | 1 | 3 | 1 | 25% |" in section(text, "cars")
    assert "| 4 | 3 | 1 | 0 | 75% |" in section(text, "Iris")


def test_how_far_off_each_number_was_is_reported_from_the_value_it_should_have_been(tmp_path):
    exported(tmp_path, "s1_Iris", "Iris", ["false", "true"], numbers=[
        ("H1-S1", "3.4", "3"), ("H1-S1", "2.8", "2.8"), ("H2-S1", "5", "4"), ("H2-S1", "2", "n/a"),
        ("H2-S1", "7", "")])

    iris = section(report([tmp_path]), "Iris")

    # Off by 0.4, 0 and 1: 13%, 0% and 25% of the true value.
    assert "| 5 | 3 | 1 | 1 | 0.4 | 1 | 13% | 25% |" in iris


def test_a_dataset_with_no_numbers_says_so(tmp_path):
    exported(tmp_path, "s1_Iris", "Iris", ["true"])

    assert "No Finding states a number." in section(report([tmp_path]), "Iris")


def test_a_label_that_isnt_true_or_false_is_refused_naming_where_it_is(tmp_path):
    exported(tmp_path, "s1_Iris", "Iris", ["true", "maybe"])

    with pytest.raises(LabelError, match=r"findings\.csv row 3: true_or_false is \"maybe\", not true, false or empty"):
        report([tmp_path])


def test_a_true_value_that_isnt_a_number_or_na_is_refused(tmp_path):
    exported(tmp_path, "s1_Iris", "Iris", ["true"], numbers=[("H1-S1", "3", "about 3")])

    with pytest.raises(LabelError, match=r"numbers\.csv row 2: true_value is \"about 3\""):
        report([tmp_path])


def test_nothing_exported_is_refused(tmp_path):
    with pytest.raises(LabelError, match="no findings.csv"):
        report([tmp_path])
