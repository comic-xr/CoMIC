"""Image sets: which images the model is shown at a Help-Needed Moment, A to F, so the offer eval can compare them
(#99), D-obs, D's images shown to the Observation's call only (#127), and H, the request's Attention Picture shown to
the Observation's call only (#130). Every image set keeps the whole of the text; only the images differ. D, the
default, is what the Space has always sent. The model is a fake OpenAI-compatible server answering with scripted
answers."""

import base64
import copy
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.model import ModelSettings

from .answers import OBSERVATION, observed
from .conftest import begin_proactive, golden_moment, moment_prompt_sent, triggers_jsonl
from .fake_model import answer

SILENT = {"focus": "f", "intent": "i", "why": "w", "offer": None}

# Back on the bars (C2) at H2, after V1 on them and V2 on the 3D scatter (C1).
RETURNED = golden_moment("returned-to-chart")

# What captures.recent may name: the 3D scatter's front, the View Capture of V2 on it, and the heatmap's (C3) front.
RECENT = [
    {"chart": "C1", "side": "front", "file": "projections/C1-front.jpg"},
    {"chart": "C1", "chart_visit": "V2", "file": "captures/V2-start.jpg"},
    {"chart": "C3", "side": "front", "file": "projections/C3-front.jpg"},
]

EVERY_IMAGE = ("captures/H2.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C1-front.jpg",
               "captures/V2-start.jpg", "projections/C3-front.jpg")


def with_recent(moment, recent=RECENT):
    moment = copy.deepcopy(moment)
    moment["captures"]["recent"] = recent
    return moment


def save_images(session_folder, *files):
    """Saves each of `files`, relative to the session folder, as a JPEG whose bytes name it."""
    for file in files:
        (session_folder / file).parent.mkdir(parents=True, exist_ok=True)
        (session_folder / file).write_bytes(b"jpeg of " + file.encode("ascii"))


def begin(session_folder, fake_model, image_set=None):
    """A sidecar calling the fake model with `image_set`, or with none given BEFORE_206's, D, that has had its health
    check."""
    given = {} if image_set is None else {"image_set": image_set}
    return begin_proactive(session_folder, fake_model, **given)


def sent(session_folder, fake_model, moment, image_set=None):
    """The messages the model is sent for `moment` under `image_set`, in both its calls, the Observation and the
    judgement, but for what each adds last."""
    client = begin(session_folder, fake_model, image_set)
    fake_model.script(*observed(answer(SILENT)))
    response = client.post("/moment", json=moment)
    assert response.status_code == 200, response.text
    return moment_prompt_sent(fake_model)


@pytest.mark.parametrize("image_set", ["B", "D-obs"])
def test_the_model_settings_for_session_json_and_every_line_of_triggers_jsonl_name_the_image_set(
        session_folder, fake_model, image_set):
    """The image set says which calls see its images, so these say it too: both calls under B, the Observation's
    only under D-obs."""
    client = TestClient(create_app(ModelSettings(base_url=fake_model.url, model="fake/vlm", image_set=image_set)))
    health = client.post("/health", json={"session_folder": str(session_folder), "condition": "proactive"})
    fake_model.script(*observed(answer(SILENT)))

    client.post("/moment", json=golden_moment("pause"))
    client.post("/moment", json={"not": "a moment"})

    assert health.json()["model"]["image_set"] == image_set
    assert [line["image_set"] for line in triggers_jsonl(session_folder)] == [image_set, image_set]
    assert [line["reason"] for line in triggers_jsonl(session_folder)] == ["model_silent", "invalid_trigger"]


def test_under_d_a_moment_with_recent_captures_is_sent_exactly_as_one_without(session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE)

    without = sent(session_folder, fake_model, RETURNED, "D")
    with_them = sent(session_folder, fake_model, with_recent(RETURNED), "D")

    assert with_them == without


def images(user):
    """Each image in the User's message, in order, as the file it was made from and the label before it."""
    shown = []
    for i, part in enumerate(user):
        if part["type"] == "image_url":
            jpeg = base64.b64decode(part["image_url"]["url"].removeprefix("data:image/jpeg;base64,"))
            label = user[i - 1]["text"]
            assert label.endswith(":")
            shown.append((jpeg.decode("ascii").removeprefix("jpeg of "), label[:-1]))
    return shown


VIEW = "captures/H2.jpg"
FRONT = "projections/C2-front.jpg"
SIDE = "projections/C2-side.jpg"
SCATTER_FRONT = "projections/C1-front.jpg"
HEATMAP_FRONT = "projections/C3-front.jpg"
SCATTER_VISIT = "captures/V2-start.jpg"

# The images each image set shows, in order, given RECENT.
SHOWN = {
    "A": [],
    "B": [VIEW],
    "C": [FRONT, SIDE],
    "D": [VIEW, FRONT, SIDE],
    "E": [VIEW, FRONT, SIDE, SCATTER_FRONT, HEATMAP_FRONT],
    "F": [VIEW, FRONT, SIDE, SCATTER_FRONT, HEATMAP_FRONT, SCATTER_VISIT],
}

# How each image's label begins: today's in full for the images added, which name Charts by what they show.
LABELLED = {
    VIEW: "Now, at H2: the User's view. In view: none. Facing: C2.",
    FRONT: "Chart Projection of C2 from the front: that Chart alone",
    SIDE: "Chart Projection of C2 from the side: that Chart alone",
    SCATTER_FRONT: "Chart Projection of another Chart, from the front: the spheres of PetalLengthCm, PetalWidthCm and "
                   "SepalLengthCm, coloured by Species. That Chart alone, straight along its own axis, without "
                   "perspective. The User doesn't see this image",
    HEATMAP_FRONT: "Chart Projection of another Chart, from the front: the rectangles of SepalWidthCm against "
                   "SepalLengthCm. That Chart alone, straight along its own axis, without perspective. The User "
                   "doesn't see this image",
    SCATTER_VISIT: "View Capture from V2, an earlier Chart Visit, facing the spheres of PetalLengthCm, PetalWidthCm "
                   "and SepalLengthCm, coloured by Species: the User's view then",
}
ADDED = (SCATTER_FRONT, HEATMAP_FRONT, SCATTER_VISIT)


@pytest.mark.parametrize("image_set", list(SHOWN))
def test_each_image_set_shows_its_images_labelled_the_faced_charts_first_then_those_added(session_folder, fake_model,
                                                                                         image_set):
    save_images(session_folder, *EVERY_IMAGE)

    shown = images(sent(session_folder, fake_model, with_recent(RETURNED), image_set)[1]["content"])

    assert [file for file, _ in shown] == SHOWN[image_set]
    for file, label in shown:
        if file in ADDED:
            assert label == LABELLED[file]
        else:
            assert label.startswith(LABELLED[file]), label


@pytest.mark.parametrize("image_set", list(SHOWN))
def test_with_no_recent_captures_each_image_set_shows_only_the_faced_charts_images_it_names(session_folder,
                                                                                            fake_model, image_set):
    save_images(session_folder, *EVERY_IMAGE)

    shown = images(sent(session_folder, fake_model, RETURNED, image_set)[1]["content"])

    assert [file for file, _ in shown] == [f for f in SHOWN[image_set] if f not in ADDED]


def without_images(user):
    """The User's message's text, leaving out every image and the label before it."""
    labels = {i - 1 for i, part in enumerate(user) if part["type"] == "image_url"}
    return [part["text"] for i, part in enumerate(user) if part["type"] == "text" and i not in labels]


# The image sets leaving out the View Capture, which still say, as text where its label stood, what the User had in
# view, faced and had under the ray.
NO_VIEW_CAPTURE = ("A", "C")

# What RETURNED's view label says besides the image, in an image set leaving out the View Capture.
RETURNED_VIEW_TEXT = "Now, at H2: In view: none. Facing: C2. Under the ray: nothing."

# Holding the ray on row 7 of the bars (C2) at H1.
HOVER = golden_moment("pause-sustained-hover")


@pytest.mark.parametrize("image_set", list(SHOWN))
def test_every_image_set_sends_the_same_text_as_d_but_for_the_labels_of_its_images(session_folder, fake_model,
                                                                                   image_set):
    save_images(session_folder, *EVERY_IMAGE)
    [d_system, d_user] = sent(session_folder, fake_model, with_recent(RETURNED), "D")
    expected = without_images(d_user["content"])
    if image_set in NO_VIEW_CAPTURE:
        # After the history, the totals and the Cards already shown, where the view's label stands.
        expected.insert(3, RETURNED_VIEW_TEXT)

    [system, user] = sent(session_folder, fake_model, with_recent(RETURNED), image_set)

    assert system == d_system
    assert without_images(user["content"]) == expected


@pytest.mark.parametrize("image_set", NO_VIEW_CAPTURE)
def test_without_the_view_capture_what_was_in_view_faced_and_under_the_ray_is_still_said_where_its_label_stood(
        session_folder, fake_model, image_set):
    save_images(session_folder, "captures/H1.jpg", FRONT, SIDE)
    d_user = sent(session_folder, fake_model, HOVER, "D")[1]["content"]
    d_label = d_user[3]["text"]
    assert d_label == ("Now, at H1: the User's view. In view: none. Facing: C2. Under the ray: row 7 on C2: Id 8, "
                       "SepalWidthCm 3.7, Species Iris-setosa:")

    user = sent(session_folder, fake_model, HOVER, image_set)[1]["content"]

    assert user[3] == {"type": "text", "text": "Now, at H1: In view: none. Facing: C2. Under the ray: row 7 on C2: "
                                               "Id 8, SepalWidthCm 3.7, Species Iris-setosa."}


def test_under_a_no_image_and_no_label_for_one_is_sent_even_with_none_on_disk(session_folder, fake_model):
    user = sent(session_folder, fake_model, with_recent(RETURNED), "A")[1]["content"]

    assert all(part["type"] == "text" for part in user)
    said = "\n".join(part["text"] for part in user)
    for label in ("the User's view", "Chart Projection", "View Capture", "capture", "image"):
        assert label not in said


def test_an_added_image_not_in_the_session_folder_is_labelled_missing_and_the_model_still_asked(session_folder,
                                                                                               fake_model):
    save_images(session_folder, VIEW, FRONT, SIDE, SCATTER_FRONT)

    user = sent(session_folder, fake_model, with_recent(RETURNED), "F")[1]["content"]

    said = [part["text"] for part in user if part["type"] == "text"]
    assert LABELLED[HEATMAP_FRONT] + ": no capture (projections/C3-front.jpg isn't there)." in said
    assert LABELLED[SCATTER_VISIT] + ": no capture (captures/V2-start.jpg isn't there)." in said
    assert [file for file, _ in images(user)] == [VIEW, FRONT, SIDE, SCATTER_FRONT]
    assert len(fake_model.requests) == 2


def test_a_png_is_sent_as_a_png_and_a_jpeg_as_a_jpeg(session_folder, fake_model):
    """The offer eval writes PNGs into the session folder, the standard library writing no JPEG; the Space's captures
    are JPEGs."""
    grey_view = "grey/H2.png"
    save_images(session_folder, grey_view, FRONT, SIDE)
    moment = copy.deepcopy(RETURNED)
    moment["captures"]["view"] = grey_view

    user = sent(session_folder, fake_model, moment, "D")[1]["content"]

    urls = [part["image_url"]["url"] for part in user if part["type"] == "image_url"]
    assert [url.split(";base64,")[0] for url in urls] == ["data:image/png", "data:image/jpeg", "data:image/jpeg"]
    assert base64.b64decode(urls[0].split(",", 1)[1]) == b"jpeg of " + grey_view.encode("ascii")


# ---- Observation-only image sets ----

def calls_sent(session_folder, fake_model, moment, image_set, observe=True):
    """The messages each of a moment's calls is sent for `moment` under `image_set`, whole and in order: the
    Observation's then the judgement's, or the judgement's alone with the Observation off."""
    client = TestClient(create_app(ModelSettings(base_url=fake_model.url, model="fake/vlm", image_set=image_set,
                                                 observe=observe)))
    response = client.post("/health", json={"session_folder": str(session_folder), "condition": "proactive"})
    assert response.status_code == 200, response.text
    fake_model.script(*(observed(answer(SILENT)) if observe else [answer(SILENT)]))
    response = client.post("/moment", json=moment)
    assert response.status_code == 200, response.text
    return [request["messages"] for request in fake_model.requests]


def test_under_d_obs_the_observations_call_gets_ds_images_labelled_and_in_order_and_the_judgements_none(
        session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE)

    observing, judging = calls_sent(session_folder, fake_model, with_recent(RETURNED), "D-obs")

    shown = images(observing[1]["content"])
    assert [file for file, _ in shown] == SHOWN["D"]
    for file, label in shown:
        assert label.startswith(LABELLED[file]), label
    assert images(judging[1]["content"]) == []


def test_under_d_obs_the_observations_messages_are_ds(session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE)
    [d_observing, _] = calls_sent(session_folder, fake_model, with_recent(RETURNED), "D")

    [observing, _] = calls_sent(session_folder, fake_model, with_recent(RETURNED), "D-obs")

    assert observing == d_observing


def test_under_d_obs_the_judgements_messages_are_as_with_the_observation(session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE)
    [_, a_judging] = calls_sent(session_folder, fake_model, with_recent(RETURNED), "A")

    [_, judging] = calls_sent(session_folder, fake_model, with_recent(RETURNED), "D-obs")

    assert judging == a_judging
    assert judging[1]["content"][-1]["text"].endswith(OBSERVATION)


def test_under_d_obs_with_the_observation_off_the_moments_one_call_is_sent_as_under_a(session_folder, fake_model):
    """No call but the Observation's sees D-obs's images, so with it off, none does."""
    save_images(session_folder, *EVERY_IMAGE)
    a_calls = calls_sent(session_folder, fake_model, with_recent(RETURNED), "A", observe=False)

    calls = calls_sent(session_folder, fake_model, with_recent(RETURNED), "D-obs", observe=False)

    assert len(calls) == 1
    assert calls == a_calls


@pytest.mark.parametrize("image_set", list(SHOWN))
def test_image_sets_a_to_f_send_both_calls_the_same_images(session_folder, fake_model, image_set):
    save_images(session_folder, *EVERY_IMAGE)

    observing, judging = calls_sent(session_folder, fake_model, with_recent(RETURNED), image_set)

    assert images(observing[1]["content"]) == images(judging[1]["content"])
    assert observing[1]["content"][:-1] == judging[1]["content"][:-1]


# ---- The Attention Picture (#130) ----

ATTENTION = "attention/C2-front.png"

# The Attention Picture's label: a Chart Projection of the faced Chart, with the Marks the User's tooltip showed in red
# and the rest as drawn, that the User doesn't see.
ATTENTION_LABEL = ("Attention Picture of C2: the Chart Projection of that Chart from the front, that Chart alone, "
                   "straight along its own axis, without perspective, with the Marks the User's tooltip showed in this "
                   "Chart Visit drawn in red and every other Mark as drawn. The User doesn't see this image")
# The label of an Attention Picture that highlights nothing: what it is, the faced Chart's plain front Chart
# Projection, worded as image set D labels it.
PLAIN_LABEL = ("Chart Projection of C2 from the front: that Chart alone, straight along its own axis, without "
               "perspective. The User doesn't see this image")


def with_attention_picture(moment, file=ATTENTION, chart="C2", highlights=True):
    moment = copy.deepcopy(moment)
    moment["captures"]["attention_picture"] = {"chart": chart, "file": file, "highlights": highlights}
    return moment


def pictures(user):
    """Each image in the User's message, in order, as its data URL's media type, the bytes it was made from and the
    label before it."""
    return [(part["image_url"]["url"].split(";base64,")[0],
             base64.b64decode(part["image_url"]["url"].split(",", 1)[1]), user[i - 1]["text"])
            for i, part in enumerate(user) if part["type"] == "image_url"]


def test_under_h_the_observations_call_gets_the_attention_picture_labelled_and_the_judgements_none(session_folder,
                                                                                                 fake_model):
    save_images(session_folder, *EVERY_IMAGE, ATTENTION)

    observing, judging = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), "H")

    assert pictures(observing[1]["content"]) == [("data:image/png", b"jpeg of " + ATTENTION.encode("ascii"),
                                                  ATTENTION_LABEL + ":")]
    assert pictures(judging[1]["content"]) == []


def test_under_h_an_attention_picture_that_highlights_nothing_is_labelled_as_the_plain_front_chart_projection(
        session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE, ATTENTION)

    observing, _ = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED, highlights=False), "H")

    assert pictures(observing[1]["content"]) == [("data:image/png", b"jpeg of " + ATTENTION.encode("ascii"),
                                                  PLAIN_LABEL + ":")]


def test_under_h_the_judgements_messages_are_as_with_the_observation(session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE, ATTENTION)
    [_, a_judging] = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), "A")

    [_, judging] = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), "H")

    assert judging == a_judging
    assert judging[1]["content"][-1]["text"].endswith(OBSERVATION)


def test_under_h_the_observation_is_sent_as_under_a_with_the_attention_picture_added(session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE, ATTENTION)
    [a_observing, _] = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), "A")

    [observing, _] = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), "H")

    assert observing[0] == a_observing[0]
    assert without_images(observing[1]["content"]) == without_images(a_observing[1]["content"])


@pytest.mark.parametrize("image_set", [*SHOWN, "D-obs"])
def test_under_every_image_set_but_h_a_request_naming_an_attention_picture_is_sent_as_one_without(
        session_folder, fake_model, image_set):
    save_images(session_folder, *EVERY_IMAGE, ATTENTION)
    without = calls_sent(session_folder, fake_model, RETURNED, image_set)

    named = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), image_set)

    assert named == without


def test_under_h_a_named_attention_picture_not_in_the_session_folder_is_labelled_missing_and_the_model_still_asked(
        session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE)

    calls = calls_sent(session_folder, fake_model, with_attention_picture(RETURNED), "H")

    assert pictures(calls[0][1]["content"]) == []
    assert ATTENTION_LABEL + ": no capture (" + ATTENTION + " isn't there)." in without_images(calls[0][1]["content"])
    assert len(calls) == 2


def test_under_h_a_request_naming_no_attention_picture_has_it_labelled_missing_and_the_model_still_asked(
        session_folder, fake_model):
    save_images(session_folder, *EVERY_IMAGE)

    calls = calls_sent(session_folder, fake_model, RETURNED, "H")

    assert pictures(calls[0][1]["content"]) == []
    assert ATTENTION_LABEL + ": no capture." in without_images(calls[0][1]["content"])
    assert len(calls) == 2


# ---- The offer eval's cases ----

CASES = Path(__file__).resolve().parent / "offer_eval_cases"

# The images E and F show for each offer eval case that visited Charts besides the faced one, in order: after the
# faced Chart's, the other Chart's front, then, under F, the View Capture of its latest Chart Visit (#102).
CASE_IMAGES = {
    # Back on the bars (C2) at V5, after V4 on the heatmap (C3).
    "turning-back-and-forth": {
        "E": ["captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C3-front.jpg"],
        "F": ["captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C3-front.jpg",
              "captures/V4-start.jpg"],
    },
    # On the heatmap (C3), after V1 on the bars (C2), whose capture is at its first Dwell, D1.
    "looking-over-a-new-chart": {
        "E": ["captures/H1.jpg", "projections/C3-front.jpg", "projections/C3-side.jpg", "projections/C2-front.jpg"],
        "F": ["captures/H1.jpg", "projections/C3-front.jpg", "projections/C3-side.jpg", "projections/C2-front.jpg",
              "captures/V1-D1.jpg"],
    },
}


@pytest.mark.parametrize("case, image_set", [(case, s) for case in CASE_IMAGES for s in ("E", "F")])
def test_the_offer_eval_cases_that_visited_other_charts_show_their_recent_images_under_e_and_f(
        session_folder, fake_model, case, image_set):
    shutil.copytree(CASES / case, session_folder, dirs_exist_ok=True)
    moment = json.loads((CASES / case / "moment.json").read_text(encoding="utf-8"))
    files = {path.read_bytes(): path.relative_to(CASES / case).as_posix() for path in (CASES / case).rglob("*.jpg")}

    user = sent(session_folder, fake_model, moment, image_set)[1]["content"]

    shown = [(i, files.get(base64.b64decode(part["image_url"]["url"].removeprefix("data:image/jpeg;base64,"))))
             for i, part in enumerate(user) if part["type"] == "image_url"]
    assert [file for _, file in shown] == CASE_IMAGES[case][image_set]
    added = [user[i - 1]["text"] for i, _ in shown[3:]]
    assert added[0].startswith("Chart Projection of another Chart, from the front: the ")
    if image_set == "F":
        visit = CASE_IMAGES[case]["F"][-1].removeprefix("captures/").split("-")[0]
        assert added[1].startswith("View Capture from " + visit + ", an earlier Chart Visit, facing the ")
