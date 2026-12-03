"""The pointing test's eval (#78): each Chart's crop is sent to a model server with a question whose answer the eval
computes from where the Chart's Marks stand, and each box is scored against it. Here it is driven against the fake model
server, with scripted answers, and, only when POINTING_EVAL is set, against the running model server (README, "The
pointing test")."""

import json
import os

import pytest

from sidecar.model import ModelSettings

from .fake_model import Scripted, answer
from .pointing_eval import (BARS, HEATMAP, HOW_TO_RUN, SCATTER, Box, Mark, PointingCase, ask, darkest_group, load_cases,
                            live_model, measure, passes, report, run_live, separated_cluster, tallest_colour)

# A 200 by 100 crop whose reference box is its left half's middle: x 20 to 100 and y 25 to 75, in pixels. All its Marks
# are one colour, so the bars' rule takes them all.
ONE_COLOUR = [Mark(row=0, position=(0, 0, 0), size=(0.1, 0.1, 0.1), colour="#112233", rect=Box(20, 25, 60, 75)),
              Mark(row=1, position=(1, 0, 0), size=(0.1, 0.1, 0.1), colour="#112233", rect=Box(60, 25, 100, 75))]

# The same box as the model is asked to answer it: from 0 to 1000 across and down the crop.
ON_THE_REFERENCE = [100, 250, 500, 750]
# The crop's right half, which the reference box doesn't touch.
ELSEWHERE = [600, 0, 1000, 1000]


@pytest.fixture
def case(tmp_path):
    crop = tmp_path / "crop.png"
    crop.write_bytes(b"not really a PNG, but the fake model doesn't look")
    return PointingCase(spec=BARS, crop=crop, width=200, height=100, marks=ONE_COLOUR)


def settings(fake_model):
    return ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=5)


def box(coordinates):
    return answer({"box": coordinates})


def one_sample(case, fake_model, scripted):
    fake_model.script(scripted)
    return ask(case, None, settings(fake_model))


# ---- Scoring a box against the reference ----


def test_a_box_equal_to_the_reference_scores_1(case, fake_model):
    sample = one_sample(case, fake_model, box(ON_THE_REFERENCE))

    assert sample.iou == pytest.approx(1)
    assert sample.unusable is None


def test_a_box_elsewhere_scores_0(case, fake_model):
    sample = one_sample(case, fake_model, box(ELSEWHERE))

    assert sample.iou == 0
    assert sample.unusable is None


def test_a_box_half_over_the_reference_scores_a_third(case, fake_model):
    # x 60 to 140: its overlap, x 60 to 100, is half of each box, so a third of their union.
    sample = one_sample(case, fake_model, box([300, 250, 700, 750]))

    assert sample.iou == pytest.approx(1 / 3)


@pytest.mark.parametrize("scripted, reason", [
    (answer({"box": None}), "no_box"),
    (answer({"box": [100, 250, 1001, 750]}), "outside_crop"),
    (answer({"box": [-1, 250, 500, 750]}), "outside_crop"),
    (answer({"box": [500, 250, 100, 750]}), "empty_box"),
    (answer({"box": [100, 250, 100, 750]}), "empty_box"),
    (answer({"box": [100, 250, 500]}), "malformed"),
    (answer({"box": ["a", "b", "c", "d"]}), "malformed"),
    (answer({"area": [100, 250, 500, 750]}), "malformed"),
    (Scripted('{"box": [100, 250'), "not_json"),
    (Scripted(None), "not_json"),
    (Scripted(None, status=500), "model_error"),
], ids=["no-box", "past-the-right-edge", "past-the-left-edge", "reversed", "no-width", "three-numbers", "not-numbers",
        "no-box-member", "cut-off", "no-content", "http-error"])
def test_an_unusable_answer_scores_0_with_its_reason(case, fake_model, scripted, reason):
    sample = one_sample(case, fake_model, scripted)

    assert sample.iou == 0
    assert sample.unusable == reason


# ---- What the model gets ----


def test_the_model_gets_only_the_crop_and_the_question(case, fake_model):
    one_sample(case, fake_model, box(ELSEWHERE))

    request = fake_model.requests[0]
    assert [m["role"] for m in request["messages"]] == ["user"]
    image, text = request["messages"][0]["content"]
    assert image["type"] == "image_url"
    assert image["image_url"]["url"].startswith("data:image/png;base64,")
    assert text["type"] == "text"
    assert "Box the group of bars in the colour with the tallest bars on average." in text["text"]
    # Nothing of the Marks or the reference box, however it might be written.
    sent = json.dumps(request)
    for leak in ("marks", "#112233", "rect", "position", "reference", "Species", ".csv"):
        assert leak not in sent, leak


def test_each_crop_gets_its_samples_with_the_goal_and_as_many_without(case, fake_model):
    fake_model.script(*[box(ELSEWHERE) for _ in range(4)])

    samples = measure([case], "Look for what sets things apart.", settings(fake_model), samples=2)

    assert [s.with_goal for s in samples] == [True, True, False, False]
    texts = [r["messages"][0]["content"][1]["text"] for r in fake_model.requests]
    assert ["Look for what sets things apart." in t for t in texts] == [True, True, False, False]


def test_the_samples_default_to_10_with_the_goal_and_10_without(case, fake_model):
    fake_model.script(*[box(ELSEWHERE) for _ in range(20)])

    samples = measure([case], "A goal.", settings(fake_model))

    assert len(samples) == 20
    assert len(fake_model.requests) == 20


# ---- The rules for the reference boxes ----


def mark(row, x, y, z=0.0, height=0.1, colour="#000000", rect=None):
    return Mark(row=row, position=(x, y, z), size=(0.1, height, 0.1), colour=colour,
                rect=rect if rect is not None else Box(x * 100, y * 100, x * 100 + 1, y * 100 + 1))


def test_the_scatter_rule_takes_the_smaller_side_of_the_widest_gap_between_groups():
    # 12 Marks a little apart at x 0 to 0.22, then a gap of 0.5, then 20 at x 0.72 to 1.1.
    near = [mark(i, 0.02 * i, 0) for i in range(12)]
    far = [mark(100 + i, 0.72 + 0.02 * i, 0) for i in range(20)]

    assert separated_cluster(far + near) == near


def test_the_scatter_rule_does_not_take_a_lone_outlier_for_a_cluster():
    # The widest gap by far is before the one Mark at x 5, but one Mark isn't a cluster, so the next widest counts.
    near = [mark(i, 0.02 * i, 0) for i in range(12)]
    far = [mark(100 + i, 0.72 + 0.02 * i, 0) for i in range(20)]
    outlier = [mark(200, 5.0, 0)]

    assert separated_cluster(near + far + outlier) == near


def test_the_scatter_rule_measures_in_three_dimensions():
    # Together in x and y, and apart only in z.
    near = [mark(i, 0.02 * i, 0, z=0) for i in range(12)]
    far = [mark(100 + i, 0.02 * i, 0, z=1) for i in range(20)]

    assert separated_cluster(near + far) == near


def test_the_bars_rule_takes_the_colour_tallest_on_average_not_the_one_with_the_tallest_bar():
    tallest_on_average = [mark(0, 0, 0, height=2.0, colour="#aa0000"), mark(1, 1, 0, height=2.2, colour="#aa0000")]
    with_the_tallest_bar = [mark(2, 2, 0, height=3.0, colour="#00aa00"), mark(3, 3, 0, height=0.2, colour="#00aa00")]

    assert tallest_colour(with_the_tallest_bar + tallest_on_average) == tallest_on_average


def stack(rows_from, x, y, rows):
    """`rows` Marks overlapping in one heatmap cell."""
    return [mark(rows_from + i, x, y) for i in range(rows)]


def test_the_heatmap_rule_takes_the_largest_connected_group_at_half_the_highest_count():
    # The highest count, 4, is alone at x 5; a row of three cells with 2 rows each, at half of it, outnumbers it. The
    # cells with 1 row are under half, so don't join or bridge anything.
    highest = stack(0, 5, 5, 4)
    group = stack(10, 0, 0, 2) + stack(20, 1, 0, 2) + stack(30, 2, 0, 2)
    too_pale = stack(40, 3, 0, 1) + stack(50, 8, 8, 1)

    assert darkest_group(highest + group + too_pale) == group


def test_the_heatmap_rule_does_not_connect_cells_that_only_touch_at_a_corner():
    # Three cells in a diagonal aren't a group of three, so the two side by side are the largest.
    diagonal = stack(0, 0, 0, 2) + stack(10, 1, 1, 2) + stack(20, 2, 2, 2)
    side_by_side = stack(30, 5, 5, 2) + stack(40, 6, 5, 2)

    assert darkest_group(diagonal + side_by_side) == side_by_side


def test_the_heatmap_rule_counts_neighbours_by_their_place_among_the_bands_not_their_distance():
    # A band with no cell in it isn't there: x 0 and x 2 are next to each other when nothing stands at x 1, as on an
    # ordinal axis.
    group = stack(0, 0, 0, 2) + stack(10, 2, 0, 2)
    alone = stack(20, 2, 3, 2)
    # A paler cell makes a band between the group and the one alone, so they aren't next to each other.
    between = stack(30, 5, 1, 1)

    assert darkest_group(alone + group + between) == group


# ---- The report ----


def scripted_cases(tmp_path):
    crop = tmp_path / "crop.png"
    crop.write_bytes(b"png")
    return [PointingCase(spec=BARS, crop=crop, width=200, height=100, marks=ONE_COLOUR),
            PointingCase(spec=HEATMAP, crop=crop, width=200, height=100, marks=ONE_COLOUR)]


def test_most_means_more_than_half(case, fake_model):
    good = one_sample(case, fake_model, box(ON_THE_REFERENCE))
    missed = one_sample(case, fake_model, box(ELSEWHERE))

    assert not passes([good, missed])
    assert passes([good, good, missed])


def test_the_report_gives_figures_per_chart_and_with_and_without_the_goal_the_verdict_and_the_placeholder(tmp_path,
                                                                                                          fake_model):
    cases = scripted_cases(tmp_path)
    fake_model.script(
        # Bars, with the goal: both good. Without: one good, one with no box.
        box(ON_THE_REFERENCE), box(ON_THE_REFERENCE), box(ON_THE_REFERENCE), answer({"box": None}),
        # Heatmap, with the goal: both elsewhere. Without: one elsewhere, one outside the crop.
        box(ELSEWHERE), box(ELSEWHERE), box(ELSEWHERE), box([0, 0, 1200, 1000]))

    samples = measure(cases, "A placeholder goal.", settings(fake_model), samples=2)
    text = report(cases, samples, "A placeholder goal.")

    lines = text.splitlines()
    assert "**FAIL**: 3 of 8 boxes (38%) reached IoU 0.5; it passes when more than half do." in lines
    assert ("Iris's Analysis Goal is still a placeholder (\"A placeholder goal.\"), so the with-goal figures aren't "
            "evidence about a real goal.") in lines
    assert "| `" + BARS + "` | with | 2/2 (100%) | 1.00 | none |" in lines
    assert "| `" + BARS + "` | without | 1/2 (50%) | 0.50 | no_box 1 |" in lines
    assert "| `" + HEATMAP + "` | with | 0/2 (0%) | 0.00 | none |" in lines
    assert "| `" + HEATMAP + "` | without | 0/2 (0%) | 0.00 | outside_crop 1 |" in lines
    assert "| every Chart | with | 2/4 (50%) | 0.50 | none |" in lines
    assert "| every Chart | without | 1/4 (25%) | 0.25 | no_box 1, outside_crop 1 |" in lines
    assert "| `" + BARS + "` | both | 3/4 (75%) | 0.75 | no_box 1 |" in lines
    # Every sample's IoU, each answer as the model gave it.
    assert "| `" + BARS + "` | with | 1 | [100, 250, 500, 750] | 1.00 | |" in lines
    assert "| `" + HEATMAP + "` | without | 2 | [0, 0, 1200, 1000] | 0.00 | outside_crop |" in lines


def test_the_report_passes_when_most_boxes_reach_the_threshold(tmp_path, fake_model):
    cases = scripted_cases(tmp_path)[:1]
    fake_model.script(box(ON_THE_REFERENCE), box(ON_THE_REFERENCE), box(ON_THE_REFERENCE), box(ELSEWHERE))

    samples = measure(cases, "A goal.", settings(fake_model), samples=2)

    assert "**PASS**: 3 of 4 boxes (75%) reached IoU 0.5; it passes when more than half do." in report(
        cases, samples, "A goal.").splitlines()


def test_the_report_shows_each_rules_settings_and_each_reference_box(tmp_path, fake_model):
    cases = scripted_cases(tmp_path)[:1]
    fake_model.script(box(ELSEWHERE), box(ELSEWHERE))

    text = report(cases, measure(cases, "A goal.", settings(fake_model), samples=1), "A goal.")

    assert "at least 10 Marks" in text
    assert "0.5 of the highest row count" in text
    assert ("| `" + BARS + "` | Box the group of bars in the colour with the tallest bars on average. | 2 | "
            "[20, 25, 100, 75] | 200x100 | 20.0% |") in text.splitlines()


# ---- Reading the cases the PlayMode run wrote ----


def test_cases_are_read_from_the_folder_the_playmode_run_wrote(tmp_path):
    (tmp_path / "02-sepal-width-bars.png").write_bytes(b"png")
    (tmp_path / "02-sepal-width-bars.json").write_text(json.dumps({
        "spec": BARS, "crop": "02-sepal-width-bars.png", "cropWidth": 200, "cropHeight": 100,
        "marks": [{"row": 7, "position": [1.5, 2.5, 3.5], "size": [0.1, 0.2, 0.3], "colour": "#AABBCC",
                   "rect": [20, 25, 60, 75]}]}), encoding="utf-8")

    assert load_cases(tmp_path) == [PointingCase(
        spec=BARS, crop=tmp_path / "02-sepal-width-bars.png", width=200, height=100,
        marks=[Mark(row=7, position=(1.5, 2.5, 3.5), size=(0.1, 0.2, 0.3), colour="#AABBCC", rect=Box(20, 25, 60, 75))])]


def test_every_chart_of_iris_has_a_rule():
    assert {SCATTER, BARS, HEATMAP} == {"01-petals-sepals-3d.json", "02-sepal-width-bars.json",
                                        "03-sepal-density-heatmap.json"}


def test_a_live_run_measures_under_the_method_settings_it_always_has_whatever_the_sidecars_defaults(moved_defaults):
    model = live_model()

    # Its one call reads none of them, but they're set, so moving the sidecar's defaults moves nothing it measures.
    assert (model.image_set, model.examples, model.give_pace_facts, model.observe, model.observe_structure,
            model.row_findings) == ("D", "current", False, True, False, False)


@pytest.mark.skipif(not os.environ.get("POINTING_EVAL"), reason=HOW_TO_RUN)
def test_the_live_model_points_at_what_each_question_names():
    run_live()
