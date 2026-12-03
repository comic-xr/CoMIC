"""The offer eval's reference pictures (#106): a cluster case's front Chart Projection with its Reference Region's Marks
as bright as drawn and the rest faded, drawn offline from the case's saved Marks for the researcher, never sent to the
model and never scored (ADR 0005)."""

import base64
import json
import subprocess

from sidecar.model import ModelSettings
from sidecar.moment_prompt import IMAGE_SETS, OBSERVATION_ONLY

from .answers import SILENT, observed
from .case_folders import BLUE, write_cluster_case, write_pair_member, write_plain_case
from .fake_model import answer
from .offer_eval import DRAWN, REPO, RESULTS_FOLDER, load_cases, measure_arms, write_results
from .pointing_eval import Box
from .pointing_images import Canvas, read_png
from .reference_pictures import FRONT_PNG, PICTURES, reference_picture, write_reference_pictures

# BLUE faded three quarters of the way to white.
FADED_BLUE = (201, 211, 231)


def test_pixels_inside_the_reference_regions_rectangles_keep_their_brightness_and_those_outside_are_faded():
    projection = Canvas.filled(100, 60, BLUE)

    picture = reference_picture(projection, [Box(10, 10, 30, 20), Box(50, 30, 60, 50)])

    assert (picture.width, picture.height) == (100, 60)
    for x, y in [(10, 10), (29, 19), (20, 15), (50, 30), (59, 49)]:
        assert picture.at(x, y) == BLUE, (x, y)
    for x, y in [(0, 0), (9, 15), (30, 15), (20, 9), (20, 20), (40, 40), (60, 40), (99, 59)]:
        assert picture.at(x, y) == FADED_BLUE, (x, y)
    assert projection.at(0, 0) == BLUE, "the projection itself is left as it was"


def test_a_rectangle_a_mark_covers_part_of_a_pixel_of_keeps_that_pixel_bright():
    """Marks' rectangles are in fractions of a pixel, as Unity projects them; every pixel a Mark touches stays bright."""
    picture = reference_picture(Canvas.filled(40, 40, BLUE), [Box(10.6, 5.2, 20.1, 15.9)])

    for x, y in [(10, 5), (20, 15)]:
        assert picture.at(x, y) == BLUE, (x, y)
    for x, y in [(9, 10), (21, 10), (15, 4), (15, 16)]:
        assert picture.at(x, y) == FADED_BLUE, (x, y)


# ---- Written with the eval's results ----

# GREY and RED faded three quarters of the way to white.
FADED_GREY = (251, 251, 252)
FADED_RED = (248, 213, 213)


def test_the_eval_writes_each_cluster_cases_reference_picture_with_its_results(tmp_path):
    write_cluster_case(tmp_path / "cases", "swept-over-the-blue-mark")
    write_plain_case(tmp_path / "cases", "did-nothing")
    results = tmp_path / "results"

    write_results(results, load_cases(tmp_path / "cases"), [])

    assert sorted(p.name for p in (results / PICTURES).iterdir()) == ["swept-over-the-blue-mark.png"]
    picture = read_png(results / PICTURES / "swept-over-the-blue-mark.png")
    assert (picture.width, picture.height) == (100, 60)
    assert [picture.at(x, y) for x, y in [(10, 10), (20, 15), (29, 19)]] == [BLUE] * 3
    assert [picture.at(x, y) for x, y in [(50, 30), (55, 40), (59, 49)]] == [FADED_RED] * 3
    assert [picture.at(x, y) for x, y in [(0, 0), (9, 15), (40, 40), (99, 59)]] == [FADED_GREY] * 4


def test_the_eval_writes_both_minimal_pair_members_reference_pictures_with_their_swept_marks_bright(tmp_path):
    """So the researcher sees each member's layout at a glance (#132)."""
    write_pair_member(tmp_path / "cases", "swept-among", "among")
    write_pair_member(tmp_path / "cases", "swept-apart", "apart")
    results = tmp_path / "results"

    write_results(results, load_cases(tmp_path / "cases"), [])

    assert sorted(p.name for p in (results / PICTURES).iterdir()) == ["swept-among.png", "swept-apart.png"]
    for name in ["swept-among", "swept-apart"]:
        picture = read_png(results / PICTURES / (name + ".png"))
        assert [picture.at(x, y) for x, y in [(10, 10), (29, 19)]] == [BLUE] * 2
        assert [picture.at(x, y) for x, y in [(50, 30), (59, 49)]] == [FADED_RED] * 2
        assert picture.at(0, 0) == FADED_GREY


def images_sent(request):
    """The images in a request to the model, as the bytes of each."""
    return [base64.b64decode(part["image_url"]["url"].split(",", 1)[1])
            for part in request["messages"][1]["content"] if part["type"] == "image_url"]


# The image sets run on the case's folder as it is: all but H, whose arms draw the Attention Picture they show from
# the case's Marks, as test_attention_pictures.py tests.
AS_IT_IS = tuple(image_set for image_set in IMAGE_SETS if image_set not in DRAWN)


def test_the_model_is_sent_the_chart_projection_as_written_never_a_reference_picture(tmp_path, fake_model):
    """Under every image set run on the case's folder as it is, with the reference picture drawn and the PNG of the
    projection in the session folder."""
    case_folder = write_cluster_case(tmp_path / "cases", "swept-over-the-blue-mark")
    cases = load_cases(tmp_path / "cases")
    results = tmp_path / "results"
    [picture] = write_reference_pictures(results, cases).values()
    fake_model.script(*observed(*[answer(SILENT) for _ in AS_IT_IS]))

    samples = measure_arms(cases, ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=5),
                           arms=AS_IT_IS, runs=1, samples=1)
    write_results(results, cases, samples)

    named = {file: (case_folder / file).read_bytes() for file in ["captures/H1.jpg", "projections/C2-front.jpg",
                                                                  "projections/C2-side.jpg"]}
    # Each sample's two calls, its Observation and its judgement, are sent the same images, but under an
    # Observation-only image set, where the judgement is sent none.
    observing, judging = fake_model.requests[0::2], fake_model.requests[1::2]
    assert [[] if image_set in OBSERVATION_ONLY else images_sent(request)
            for image_set, request in zip(AS_IT_IS, observing)] == [images_sent(request) for request in judging]
    sent = {image_set: images_sent(request) for image_set, request in zip(AS_IT_IS, observing)}
    assert sent["D"] == [named["captures/H1.jpg"], named["projections/C2-front.jpg"], named["projections/C2-side.jpg"]]
    assert sent["C"] == [named["projections/C2-front.jpg"], named["projections/C2-side.jpg"]]
    kept_from_the_model = [picture.read_bytes(), (case_folder / FRONT_PNG).read_bytes(),
                           (case_folder / "marks.json").read_bytes()]
    for image_set, images in sent.items():
        assert [image for image in images if image not in named.values()] == [], image_set
        assert [image for image in images if image in kept_from_the_model] == [], image_set
        assert not any(b"PNG" in image[:8] for image in images), image_set
    for request in fake_model.requests:
        text = json.dumps(request["messages"])
        assert "marks.json" not in text and FRONT_PNG not in text and PICTURES not in text


def test_reference_pictures_are_written_where_git_ignores_them():
    assert PICTURES == "reference-regions"
    ignored = subprocess.run(["git", "check-ignore", "-q", str(RESULTS_FOLDER / PICTURES / "any.png")], cwd=REPO)

    assert ignored.returncode == 0
