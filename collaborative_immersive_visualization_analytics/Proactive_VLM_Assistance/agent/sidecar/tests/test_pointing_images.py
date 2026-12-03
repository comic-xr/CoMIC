"""The pointing test's annotated images: each crop with the reference box and the model's boxes drawn on it, written after
scoring, from what was scored, so they can't change the scores, the prompt or what the model is sent. Driven here against
the fake model server, as `test_pointing_eval.py` drives the eval."""

import base64
import json
import subprocess

import pytest

from sidecar.model import ModelSettings

from .fake_model import answer
from .pointing_eval import BARS, CASES_FOLDER, REPO, draw_images, run
from .pointing_images import MODEL_COLOUR, REFERENCE_COLOUR, SCALE, Canvas, read_png, summary_caption, write_png

BACKGROUND = (240, 240, 240)
WIDTH, HEIGHT = 200, 100

# The reference box is x 20 to 100 and y 25 to 75, in the crop's pixels.
REFERENCE = [20, 25, 100, 75]
ON_THE_REFERENCE = [100, 250, 500, 750]
# x 120 to 180 and y 10 to 90, in the crop's pixels.
ELSEWHERE = [600, 100, 900, 900]


@pytest.fixture
def folder(tmp_path):
    """A folder as the PlayMode run leaves it: one Chart's crop and its case."""
    write_png(tmp_path / "02-sepal-width-bars.png", Canvas.filled(WIDTH, HEIGHT, BACKGROUND))
    marks = [{"row": 0, "position": [0, 0, 0], "size": [0.1, 0.1, 0.1], "colour": "#112233", "rect": [20, 25, 60, 75]},
             {"row": 1, "position": [1, 0, 0], "size": [0.1, 0.1, 0.1], "colour": "#112233", "rect": [60, 25, 100, 75]}]
    (tmp_path / "02-sepal-width-bars.json").write_text(json.dumps({
        "spec": BARS, "crop": "02-sepal-width-bars.png", "cropWidth": WIDTH, "cropHeight": HEIGHT, "marks": marks}),
        encoding="utf-8")
    return tmp_path


@pytest.fixture
def scripted_run(folder, fake_model):
    """A whole run against the fake model: with the goal, 8 on the reference and 2 elsewhere; without it, 7 on the
    reference, 1 elsewhere, 1 with no box and 1 outside the crop."""
    fake_model.script(*[answer({"box": ON_THE_REFERENCE}) for _ in range(8)],
                      *[answer({"box": ELSEWHERE}) for _ in range(2)],
                      *[answer({"box": ON_THE_REFERENCE}) for _ in range(7)],
                      answer({"box": ELSEWHERE}), answer({"box": None}), answer({"box": [0, 0, 1200, 1000]}))
    samples = run(folder, "A goal.", ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=5))
    return folder / "images" / "02-sepal-width-bars", samples


def test_images_are_written_under_a_folder_git_ignores():
    ignored = subprocess.run(["git", "check-ignore", "-q", str(CASES_FOLDER / "images" / "any.png")], cwd=REPO)

    assert ignored.returncode == 0


def caption_height(image_height):
    return image_height - HEIGHT * SCALE


def in_image(image, x, y):
    """The colour of a point of the crop, in the crop's pixels, as the image shows it below its caption."""
    return image.at(x * SCALE, caption_height(image.height) + y * SCALE)


def names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_a_run_writes_an_image_per_sample_named_by_its_iou_and_a_summary_per_chart_and_arm(scripted_run):
    images, _ = scripted_run

    assert names(images) == ["with-goal", "without-goal"]
    assert names(images / "with-goal") == sorted(
        ["iou-1.00-sample-" + format(n, "02d") + ".png" for n in range(1, 9)] +
        ["iou-0.00-sample-09.png", "iou-0.00-sample-10.png", "summary.png"])
    assert names(images / "without-goal") == sorted(
        ["iou-1.00-sample-" + format(n, "02d") + ".png" for n in range(1, 8)] +
        ["iou-0.00-sample-08.png", "iou-0.00-sample-09-no_box.png", "iou-0.00-sample-10-outside_crop.png",
         "summary.png"])


def test_a_sample_image_shows_the_reference_box_and_the_models_box_in_their_two_colours(scripted_run):
    images, _ = scripted_run

    image = read_png(images / "with-goal" / "iou-0.00-sample-09.png")

    assert (image.width, image.height - caption_height(image.height)) == (WIDTH * SCALE, HEIGHT * SCALE)
    # The middle of each box's left edge, and the crop's own pixels away from both.
    assert in_image(image, 20, 50) == REFERENCE_COLOUR
    assert in_image(image, 120, 50) == MODEL_COLOUR
    assert in_image(image, 110, 50) == BACKGROUND
    assert in_image(image, 60, 50) == BACKGROUND
    assert REFERENCE_COLOUR != MODEL_COLOUR


def test_an_answer_with_no_usable_box_shows_only_the_reference_box(scripted_run):
    images, _ = scripted_run

    for name in ("iou-0.00-sample-09-no_box.png", "iou-0.00-sample-10-outside_crop.png"):
        image = read_png(images / "without-goal" / name)
        assert in_image(image, 20, 50) == REFERENCE_COLOUR
        assert all(in_image(image, x, 50) != MODEL_COLOUR for x in range(WIDTH))


def test_the_summary_overlays_every_usable_box_on_the_reference_box(scripted_run):
    images, _ = scripted_run

    image = read_png(images / "without-goal" / "summary.png")

    assert in_image(image, 20, 50) == REFERENCE_COLOUR
    assert in_image(image, 120, 50) == MODEL_COLOUR
    # The one box outside the crop isn't drawn, so nothing runs along the crop's top edge from it.
    assert in_image(image, 150, 0) == BACKGROUND


def test_the_summarys_caption_counts_the_unusable_answers_and_is_drawn_above_the_crop(scripted_run):
    images, samples = scripted_run
    lines = [s.line() for s in samples if not s.with_goal]

    caption = summary_caption(BARS, False, lines, 0.5)

    assert "10 ANSWERS: 8 BOXES DRAWN, 2 UNUSABLE (NO_BOX 1, OUTSIDE_CROP 1)" in caption
    assert "7 AT IOU 0.5 OR ABOVE, MEAN IOU 0.70" in caption
    image = read_png(images / "without-goal" / "summary.png")
    assert caption_height(image.height) > 0
    drawn = {image.at(x, y) for y in range(caption_height(image.height)) for x in range(image.width)}
    assert REFERENCE_COLOUR in drawn and MODEL_COLOUR in drawn and len(drawn) > 2


def test_drawing_changes_no_score_and_calls_no_model(folder, scripted_run, fake_model):
    _, samples = scripted_run
    scored = (folder / "samples.jsonl").read_bytes()
    report = (folder / "report.md").read_bytes()
    calls = len(fake_model.requests)

    draw_images(folder)

    assert len(fake_model.requests) == calls == 20
    assert (folder / "samples.jsonl").read_bytes() == scored
    assert (folder / "report.md").read_bytes() == report
    assert [json.loads(line)["iou"] for line in scored.decode("utf-8").splitlines()] == [s.iou for s in samples]


def test_the_model_is_sent_the_crop_as_it_was_written_not_an_annotated_one(folder, scripted_run, fake_model):
    crop = base64.b64encode((folder / "02-sepal-width-bars.png").read_bytes()).decode("ascii")

    for request in fake_model.requests:
        assert request["messages"][0]["content"][0]["image_url"]["url"] == "data:image/png;base64," + crop


def test_drawing_again_replaces_the_images_of_an_earlier_run(folder, scripted_run):
    images, _ = scripted_run
    left_over = images / "with-goal" / "iou-0.99-sample-01.png"
    left_over.write_bytes(b"from an earlier run")

    draw_images(folder)

    assert not left_over.exists()


def test_a_png_reads_back_as_it_was_written(tmp_path):
    canvas = Canvas.filled(3, 2, (1, 2, 3))
    canvas.fill(1, 1, 2, 2, (200, 100, 50))
    write_png(tmp_path / "small.png", canvas)

    back = read_png(tmp_path / "small.png")

    assert (back.width, back.height) == (3, 2)
    assert [back.at(x, y) for y in range(2) for x in range(3)] == [
        (1, 2, 3), (1, 2, 3), (1, 2, 3), (1, 2, 3), (200, 100, 50), (1, 2, 3)]
