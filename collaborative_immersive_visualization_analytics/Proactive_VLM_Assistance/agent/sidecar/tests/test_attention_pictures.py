"""The offer eval's arms H and H0 (#130): under image set H, the eval draws the faced Chart's Attention Picture from the
case's saved Marks and front Chart Projection, its Marks of the rows the request names as Skims or Dwells on that Chart
in the current Chart Visit drawn in red and the rest as drawn, under H, or the plain front Chart Projection, labelled as
that, under H0, and adds it to the posted request. The sidecar never reads the Marks; the Reference Region never reaches
what the model sees."""

import base64
import copy
import json
import shutil

import pytest

from sidecar.model import ModelSettings

from .answers import SILENT, observed
from .attention_pictures import BACKGROUND_TOLERANCE, HIGHLIGHT, in_red
from .case_folders import BLUE, GREY, write_cluster_case
from .fake_model import answer
from .offer_eval import ARMS, CASES_FOLDER, load_cases, measure_arms
from .pointing_eval import Box
from .pointing_images import Canvas, read_png, write_png
from .reference_pictures import FRONT_PNG

GREEN = (80, 160, 90)

HEATMAP = "03-sepal-density-heatmap.json"


def settings(fake_model):
    return ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=5)


def attended_case(cases_folder):
    """The cluster case on the bars (C2), on three Marks: row 0, blue, its Reference Region, row 1, red, and row 2,
    green. Its request names row 1 as a Dwell in the current Chart Visit, V1, row 2 as a Skim in it, and row 0 only as
    a Dwell in an earlier Chart Visit and as a Skim on another Chart, so no Skim or Dwell on the faced Chart now."""
    folder = write_cluster_case(cases_folder, "swept-over-the-red-and-green-marks")
    moment = json.loads((folder / "moment.json").read_text(encoding="utf-8"))
    history = moment["space"]["attention_history"]
    [now] = history["dwells"]
    now["row_index"] = 1
    earlier = dict(copy.deepcopy(now), id="D0", row_index=0, chart_visit="V0")
    history["dwells"] = [earlier, now]
    skim = {"chart": now["chart"], "row_index": 2, "row": now["row"], "hovers": 1, "seconds": 0.2}
    elsewhere = dict(skim, chart=HEATMAP, row_index=0)
    history["chart_visits"][-1]["skims"] = [skim, elsewhere]
    (folder / "moment.json").write_text(json.dumps(moment), encoding="utf-8")
    marks = json.loads((folder / "marks.json").read_text(encoding="utf-8"))
    marks["marks"].append(dict(marks["marks"][1], row=2, rect=[70, 5, 90, 15], colour="#50A05A"))
    (folder / "marks.json").write_text(json.dumps(marks), encoding="utf-8")
    front = read_png(folder / FRONT_PNG)
    front.fill(70, 5, 90, 15, GREEN)
    write_png(folder / FRONT_PNG, front)
    [case] = load_cases(cases_folder)
    return case


def files(folder):
    """Each file in `folder`, by its path in it, with its bytes."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def observation_picture(fake_model, tmp_path):
    """The one image the first sample's Observation was sent, read as a PNG, with its media type and label."""
    parts = fake_model.requests[0]["messages"][1]["content"]
    [(label, url)] = [(parts[i - 1]["text"], part["image_url"]["url"]) for i, part in enumerate(parts)
                      if part["type"] == "image_url"]
    sent = tmp_path / "sent.png"
    sent.write_bytes(base64.b64decode(url.split(",", 1)[1]))
    return url.split(";base64,")[0], label, read_png(sent)


def test_hs_picture_keeps_exactly_the_marks_of_the_requests_skims_and_dwells_on_the_faced_chart_now(tmp_path,
                                                                                                    fake_model):
    """Rows 1 and 2's Marks, red and green, are drawn in red; row 0's, the Reference Region, read only in an earlier
    Chart Visit and on another Chart, stays as drawn, blue, as does the background."""
    case = attended_case(tmp_path / "cases")
    fake_model.script(*observed(answer(SILENT)))

    measure_arms([case], settings(fake_model), arms=("H",), runs=1, samples=1)

    mime, label, picture = observation_picture(fake_model, tmp_path)
    assert (mime, picture.width, picture.height) == ("data:image/png", 100, 60)
    assert label.startswith("Attention Picture of C2: ")
    assert [picture.at(x, y) for x, y in [(50, 30), (55, 40), (59, 49)]] == [HIGHLIGHT] * 3
    assert [picture.at(x, y) for x, y in [(70, 5), (80, 10), (89, 14)]] == [HIGHLIGHT] * 3
    assert [picture.at(x, y) for x, y in [(10, 10), (20, 15), (29, 19)]] == [BLUE] * 3
    assert [picture.at(x, y) for x, y in [(0, 0), (49, 30), (60, 40), (99, 59)]] == [GREY] * 4


def test_h0s_picture_is_the_plain_front_chart_projection_labelled_as_one(tmp_path, fake_model):
    """H0 differs from H in the highlight and its label: nothing is drawn in red, so the label doesn't say anything
    is."""
    case = attended_case(tmp_path / "cases")
    fake_model.script(*observed(answer(SILENT)))

    measure_arms([case], settings(fake_model), arms=("H0",), runs=1, samples=1)

    mime, label, picture = observation_picture(fake_model, tmp_path)
    front = read_png(case.folder / FRONT_PNG)
    assert (mime, picture.width, picture.height, picture.pixels) == ("data:image/png", front.width, front.height,
                                                                     front.pixels)
    assert label == ("Chart Projection of C2 from the front: that Chart alone, straight along its own axis, without "
                     "perspective. The User doesn't see this image:")


def test_h_and_h0_add_the_attention_picture_to_the_posted_request_and_nothing_else(tmp_path, fake_model):
    """Neither the Reference Region nor the expected fields, nor the case's Marks or front Chart Projection PNG, reach
    the request; the judgement is sent no image."""
    case = attended_case(tmp_path / "cases")
    before = files(case.folder)
    fake_model.script(*observed(answer(SILENT), answer(SILENT)))

    samples = measure_arms([case], settings(fake_model), arms=("H0", "H"), runs=1, samples=1)

    assert [(s["arm"], s["image_set"], s["line"]["image_set"]) for s in samples] == [("H0", "H", "H"), ("H", "H", "H")]
    for sample, highlights in zip(samples, [False, True]):
        posted = sample["line"]["trigger"]
        picture = posted["captures"].pop("attention_picture")
        assert posted == case.moment
        assert picture["chart"] == "C2" and picture["file"].endswith(".png")
        assert picture["highlights"] is highlights
        named = json.dumps(sample["line"]["trigger"]) + picture["file"]
        for kept in ("reference", "marks.json", FRONT_PNG, "expected"):
            assert kept not in named.lower(), kept
    images = [sum(part["type"] == "image_url" for part in request["messages"][1]["content"])
              for request in fake_model.requests]
    assert images == [1, 0, 1, 0]
    assert files(case.folder) == before, "the case's own folder is left as it was"


@pytest.mark.parametrize("arm", ["H0", "H"])
def test_h0_and_h_draw_an_attention_picture_for_every_committed_case(tmp_path, arm):
    """Every case holds its Marks and front Chart Projection PNG (#131), so each arm runs on all of them."""
    for case in load_cases(CASES_FOLDER):
        folder = tmp_path / arm / case.name
        shutil.copytree(case.folder, folder)

        posted = ARMS[arm].prepare(case, folder)

        picture = posted["captures"]["attention_picture"]
        assert picture["chart"] == case.moment["space"]["view"]["faced_chart"], case.name
        drawn, front = read_png(folder / picture["file"]), read_png(folder / FRONT_PNG)
        assert (drawn.width, drawn.height) == (front.width, front.height), case.name
        assert "attention_picture" not in case.moment["captures"], case.name


def test_on_a_cluster_case_its_reference_regions_rows_the_request_doesnt_name_stay_as_drawn(tmp_path, fake_model):
    """On the committed case, whose Reference Region holds 50 rows and whose request names 22 of them as Skims."""
    [case] = [c for c in load_cases(CASES_FOLDER) if c.name == "sweeping-over-a-cluster"]
    about = json.loads((case.folder / "case.json").read_text(encoding="utf-8"))
    marks = json.loads((case.folder / "marks.json").read_text(encoding="utf-8"))["marks"]
    skimmed = {skim["row_index"] for visit in case.moment["space"]["attention_history"]["chart_visits"]
               for skim in visit["skims"]}
    front = read_png(case.folder / FRONT_PNG)
    fake_model.script(*observed(answer(SILENT)))

    measure_arms([case], settings(fake_model), arms=("H",), runs=1, samples=1)

    _, _, picture = observation_picture(fake_model, tmp_path)

    def pixels(rows):
        """Each whole pixel inside the rectangle of a Mark of `rows`, and inside no other Mark's."""
        inside = [mark for mark in marks if mark["row"] in rows]
        others = [mark["rect"] for mark in marks if mark["row"] not in rows]
        return [(x, y) for mark in inside for x in range(int(mark["rect"][0]) + 1, int(mark["rect"][2]))
                for y in range(int(mark["rect"][1]) + 1, int(mark["rect"][3]))
                if not any(left - 1 <= x <= right and top - 1 <= y <= bottom for left, top, right, bottom in others)]

    unnamed = set(about["reference_region"]["rows"]) - skimmed
    assert len(unnamed) == 28
    unchanged = pixels(unnamed)
    red = [(x, y) for x, y in pixels(skimmed)
           if max(abs(a - b) for a, b in zip(front.at(x, y), front.at(0, 0))) > BACKGROUND_TOLERANCE]
    assert unchanged and red
    assert all(picture.at(x, y) == front.at(x, y) for x, y in unchanged)
    assert all(picture.at(x, y) == HIGHLIGHT for x, y in red)


def test_within_a_marks_rectangle_the_background_and_what_differs_from_it_by_a_few_levels_stay_as_drawn():
    """The front Chart Projection is a JPEG decoded, so its background varies by a few levels; within a Mark's
    rectangle only the Mark's own pixels are drawn in red, so a sphere stays round."""
    projection = Canvas(10, 10, bytearray(bytes(GREY) * 100))
    noisy = tuple(value + BACKGROUND_TOLERANCE for value in GREY[:2]) + (GREY[2] - BACKGROUND_TOLERANCE,)
    projection.fill(2, 2, 3, 3, noisy)
    projection.fill(4, 4, 6, 6, BLUE)

    picture = in_red(projection, [Box(1, 1, 7, 7)])

    assert [picture.at(x, y) for x, y in [(1, 1), (2, 2), (6, 6), (0, 0), (8, 8)]] == [GREY, noisy, GREY, GREY, GREY]
    assert [picture.at(x, y) for x, y in [(4, 4), (5, 5)]] == [HIGHLIGHT] * 2
