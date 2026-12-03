"""`--condition proactive`, once the User accepts an offer: Unity posts each of the agent's steps to /step with the
run's state, and the sidecar answers with one step from one model call, a look at a Chart Projection and maybe the
Finding, or with none and the reason. The model is a fake OpenAI-compatible server answering with scripted answers."""

import base64
import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.request import as_written

from .conftest import begin_proactive, golden_step, golden_steps, triggers_jsonl
from .fake_model import Scripted, answer

# Step 1 of the offer accepted at H1, a pause on C2, with nothing done yet.
FIRST = golden_step("first-step")
# Step 2, after step 1 looked at C1 from the top.
SECOND = golden_step("after-a-look")
# Step 3, the last, after a look and a step that did nothing.
LAST = golden_step("last-step")

WHY = "The top shows how the bars spread."
LOOK = {"kind": "look", "chart": "C1", "side": "top"}
# About the whole Chart, so it cites no Dwell.
FINDING = {"title": "Two heights of bar", "label": "The bars seem to fall into two heights, about 3 and 3.5 cm.",
           "cited_ids": []}
USAGE = {"prompt_tokens": 4321, "completion_tokens": 87, "total_tokens": 4408}


def step(action=None, finding=None, why=WHY):
    return {"why": why, "action": action, "finding": finding}


def test_a_look_is_answered_from_one_model_call_and_logged_with_the_models_output(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    scripted = answer(step(LOOK))
    fake_model.script(scripted)

    response = client.post("/step", json=FIRST)

    assert response.status_code == 200, response.text
    assert response.json() == {"step": "H1-S1", "condition": "proactive", "why": WHY, "action": LOOK, "finding": None,
                               "reason": None}
    assert len(fake_model.requests) == 1
    [line] = triggers_jsonl(session_folder)
    assert line["step"] == "H1-S1"
    assert line["condition"] == "proactive"
    assert line["trigger"] == FIRST
    assert (line["action"], line["finding"], line["reason"]) == (LOOK, None, None)
    assert line["raw_output"] == scripted.content
    assert line["finish_reason"] == "stop"
    assert line["usage"] == USAGE
    assert 0 <= line["model_latency"] <= line["latency"]
    assert line["error"] is None
    assert line["why"] == WHY
    assert "card" not in line and "card" not in response.json()


@pytest.mark.parametrize("side", ["front", "side"])
def test_a_turn_to_the_front_or_side_is_answered_and_logged(session_folder, fake_model, side):
    client = begin_proactive(session_folder, fake_model)
    turn = {"kind": "turn", "chart": "C2", "side": side}
    fake_model.script(answer(step(turn, FINDING)))

    response = client.post("/step", json=FIRST)

    assert response.json() == {"step": "H1-S1", "condition": "proactive", "why": WHY, "action": turn,
                               "finding": FINDING, "reason": None}
    [line] = triggers_jsonl(session_folder)
    assert (line["action"], line["finding"], line["reason"]) == (turn, FINDING, None)


def test_a_findings_cited_dwells_are_passed_through_to_the_response_and_logged(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    finding = {"title": "Row 5 may be wide", "label": "Row 5's sepal width seems to be 3.6 cm.", "cited_ids": ["D1"]}
    fake_model.script(answer(step(finding=finding)))

    response = client.post("/step", json=FIRST)

    assert response.json()["finding"] == finding
    [line] = triggers_jsonl(session_folder)
    assert line["finding"] == finding


def test_a_turn_of_a_chart_the_space_hasnt_is_no_step(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step({"kind": "turn", "chart": "C9", "side": "side"})))

    line = assert_no_step(client.post("/step", json=FIRST), session_folder, "unknown_chart")

    assert line["error"] == "It turns C9, which isn't a Chart of the Space."


def test_the_response_form_lets_a_step_look_from_the_top_but_never_turn_to_it(session_folder, fake_model):
    sent(session_folder, fake_model)

    [request] = fake_model.requests
    schema = request["response_format"]["json_schema"]["schema"]
    sides = {}
    for ref in schema["properties"]["action"]["anyOf"]:
        if "$ref" in ref:
            action = schema["$defs"][ref["$ref"].split("/")[-1]]
            sides[action["properties"]["kind"]["const"]] = action["properties"]["side"]["enum"]
    assert sides == {"look": ["front", "side", "top"], "turn": ["front", "side"]}


def test_the_finding_is_answered_after_a_turn_with_the_turn_shown_to_the_model(session_folder, fake_model):
    posted = with_value(["steps", 0, "action"], {"kind": "turn", "chart": "C2", "side": "side"})
    posted["steps"][0]["projection"] = None

    _, user = sent(session_folder, fake_model, posted)

    assert ("Step 1: you turned C2 to show the User its side. Why: " + WHY) in text_of(user)


def test_the_rules_say_a_step_may_turn_a_chart_to_its_front_or_side_but_not_its_top(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    rules = system.split("\n\nSpace description\n")[0]
    assert "turn a Chart about the vertical" in rules
    assert "never to its top" in rules


def test_with_row_findings_off_a_finding_is_answered_whatever_numbers_it_states_as_no_check_runs_on_it(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    finding = {"title": "About 40 tall bars", "label": "Roughly 40 bars seem to reach about 3.8 cm, of 150.",
               "cited_ids": []}
    fake_model.script(answer(step(finding=finding)))

    response = client.post("/step", json=SECOND)

    assert response.json() == {"step": "H1-S2", "condition": "proactive", "why": WHY, "action": None,
                               "finding": finding, "reason": None}
    [line] = triggers_jsonl(session_folder)
    assert line["finding"] == finding
    assert "checks" not in line


def test_a_step_may_do_nothing_but_think(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step()))

    response = client.post("/step", json=FIRST)

    assert (response.json()["action"], response.json()["finding"], response.json()["reason"]) == (None, None, None)


def assert_no_step(response, session_folder, reason, step_id="H1-S1"):
    """No step, for `reason`, in the response and in the step's line, which it returns."""
    assert response.status_code == 200, response.text
    assert response.json() == {"step": step_id, "condition": "proactive", "why": response.json()["why"],
                               "action": None, "finding": None, "reason": reason}
    [line] = triggers_jsonl(session_folder)
    assert (line["action"], line["finding"], line["reason"]) == (None, None, reason)
    return line


def test_a_look_at_a_chart_the_space_hasnt_is_no_step(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step(dict(LOOK, chart="C9"))))

    line = assert_no_step(client.post("/step", json=FIRST), session_folder, "unknown_chart")

    assert line["error"] == "It looks at C9, which isn't a Chart of the Space."
    assert line["why"] == WHY


def test_the_last_step_is_asked_for_in_a_form_that_needs_the_finding(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step(finding=FINDING)), answer(step(finding=FINDING)))

    client.post("/step", json=SECOND)
    client.post("/step", json=LAST)

    earlier, last = (request["response_format"]["json_schema"]["schema"] for request in fake_model.requests)
    assert {"type": "null"} in earlier["properties"]["finding"]["anyOf"]
    assert "anyOf" not in last["properties"]["finding"], last["properties"]["finding"]
    assert last["required"] == ["why", "action", "finding"]


def test_a_last_step_with_no_finding_is_no_step(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    # A model server that doesn't keep to the response form.
    fake_model.script(answer(step(LOOK)))

    line = assert_no_step(client.post("/step", json=LAST), session_folder, "no_finding", "H1-S3")

    assert line["error"].startswith("The model's answer isn't in the response form: ")
    # One sentence, as every logged error is.
    assert "\n" not in line["error"] and line["error"].endswith(".")


@pytest.mark.parametrize("content", [
    pytest.param("not json", id="not-json"),
    pytest.param('{"why": "w", "action": null}', id="no-finding-key"),
    pytest.param('{"why": "w", "action": null, "finding": null, "offer": null}', id="extra-key"),
    pytest.param('{"why": "w", "action": {"kind": "wave", "chart": "C1", "side": "top"}, "finding": null}',
                 id="unknown-action"),
    pytest.param('{"why": "w", "action": {"kind": "turn", "chart": "C1", "side": "top"}, "finding": null}',
                 id="turn-to-the-top"),
    pytest.param('{"why": "w", "action": {"kind": "look", "chart": "C1", "side": "back"}, "finding": null}',
                 id="unknown-side"),
    pytest.param('{"why": "w", "action": null, "finding": {"title": "", "label": "x", "cited_ids": []}}',
                 id="empty-title"),
    pytest.param('{"why": "w", "action": null, "finding": {"title": "' + "x" * 61 + '", "label": "x", '
                 '"cited_ids": []}}', id="title-too-long"),
    pytest.param('{"why": "w", "action": null, "finding": {"title": "t", "label": "' + "x" * 241 + '", '
                 '"cited_ids": []}}', id="label-too-long"),
    pytest.param('{"why": "w", "action": null, "finding": {"title": "t", "label": "x"}}', id="no-cited-ids"),
    pytest.param('{"why": "w", "action": null, "finding": {"title": "t", "label": "x", "cited_ids": "D1"}}',
                 id="cited-ids-not-a-list"),
    pytest.param('{"why": "w", "action": null, "finding": {"title": "t", "label": "x", "cited_ids": ["V1"]}}',
                 id="cites-a-chart-visit"),
])
def test_an_answer_not_in_the_response_form_is_no_step(session_folder, fake_model, content):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(Scripted(content))

    line = assert_no_step(client.post("/step", json=FIRST), session_folder, "invalid_response")

    assert line["raw_output"] == content
    assert line["error"].startswith("The model's answer isn't in the response form: ")
    # One sentence, as every logged error is.
    assert "\n" not in line["error"] and line["error"].endswith(".")


def test_an_answer_cut_short_is_never_parsed(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step(LOOK), finish_reason="length"))

    line = assert_no_step(client.post("/step", json=FIRST), session_folder, "finish_reason_not_stop")

    assert line["why"] is None


def test_a_model_server_error_is_no_step(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(Scripted(None, status=500))

    assert_no_step(client.post("/step", json=FIRST), session_folder, "model_error")


def test_a_model_call_that_times_out_is_no_step(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model, timeout_seconds=0.1)
    fake_model.script(answer(step(LOOK), delay=0.5))

    assert_no_step(client.post("/step", json=FIRST), session_folder, "model_timeout")


# ---- The contract ----

@pytest.mark.parametrize("posted", golden_steps())
def test_every_golden_step_is_in_the_form_and_gets_its_answer(session_folder, fake_model, posted):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step(finding=FINDING)))

    response = client.post("/step", json=posted)

    assert response.status_code == 200, response.text
    assert response.json()["step"] == posted["step"]["id"]
    assert response.json()["finding"] == FINDING
    assert triggers_jsonl(session_folder)[0]["trigger"] == posted


def changed(body, path, change):
    posted = copy.deepcopy(body)
    part = posted
    for p in path[:-1]:
        part = part[p]
    change(part, path[-1])
    return posted


def without(path):
    return changed(SECOND, path, lambda part, key: part.pop(key))


def with_value(path, value):
    return changed(SECOND, path, lambda part, key: part.__setitem__(key, value))


@pytest.mark.parametrize("posted", [
    pytest.param(without(["trigger"]), id="no-trigger"),
    pytest.param(without(["offer"]), id="no-offer"),
    pytest.param(with_value(["surprise"], 1), id="extra-key"),
    pytest.param(with_value(["step", "surprise"], 1), id="extra-step-key"),
    pytest.param(with_value(["steps", 0, "surprise"], 1), id="extra-key-in-a-step-taken"),
    pytest.param(with_value(["steps", 0, "action", "kind"], "wave"), id="unknown-action"),
    pytest.param(with_value(["steps", 0, "action"], {"kind": "turn", "chart": "C1", "side": "top"}),
                 id="a-turn-to-the-top"),
    pytest.param(with_value(["steps", 0, "projection", "side"], "back"), id="unknown-side"),
    pytest.param(with_value(["offer", "rung"], "offer"), id="an-offer-of-the-old-design"),
    pytest.param(with_value(["trigger", "moment", "kind"], "idle"), id="trigger-not-in-its-form"),
    pytest.param(with_value(["step", "number"], 3), id="steps-taken-not-before-it"),
])
def test_a_step_not_in_the_form_gets_no_step_is_never_shown_to_the_model_and_is_still_written(session_folder,
                                                                                              fake_model, posted):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script()

    response = client.post("/step", json=posted)

    assert response.status_code == 422
    body = response.json()
    assert (body["step"], body["action"], body["finding"], body["reason"]) == ("H1-S2", None, None, "invalid_trigger")
    assert body["error"].startswith("The request isn't in the request's form: ")
    [line] = triggers_jsonl(session_folder)
    assert line["trigger"] == posted
    assert fake_model.requests == []


def test_a_step_before_any_health_check_is_refused():
    response = TestClient(create_app()).post("/step", json=FIRST)

    assert response.status_code == 409


# ---- What the model is sent ----

def sent(session_folder, fake_model, posted=FIRST):
    """What the model is sent for the step `posted` with row Findings off: the system message, and the User's message's
    parts."""
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step(finding=FINDING)))
    client.post("/step", json=posted)
    [system, user] = fake_model.requests[0]["messages"]
    assert (system["role"], user["role"]) == ("system", "user")
    return system["content"], user["content"]


def text_of(parts):
    return "\n".join(part["text"] for part in parts if part["type"] == "text")


def test_the_model_is_asked_for_one_sample_with_thinking_off_in_the_steps_response_form(session_folder, fake_model):
    sent(session_folder, fake_model)

    [request] = fake_model.requests
    assert request["n"] == 1
    assert request["chat_template_kwargs"] == {"enable_thinking": False}
    schema = request["response_format"]["json_schema"]["schema"]
    assert list(schema["properties"]) == ["why", "action", "finding"]
    assert schema["additionalProperties"] is False
    finding = schema["$defs"]["Finding"]
    assert list(finding["properties"]) == ["title", "label", "cited_ids"]
    assert finding["required"] == ["title", "label", "cited_ids"]


def test_the_rules_word_findings_as_tentative_with_any_number_marked_as_approximate(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    rules = system.split("\n\nSpace description\n")[0]
    assert "tentative" in rules
    assert '"appears to"' in rules
    assert "Any number in a Finding is your estimate from the images" in rules
    assert '"about 3 cm"' in rules
    assert "Never say or imply what the User found" in rules
    assert "at most 3 steps" in rules


def test_the_rules_name_charts_in_a_finding_as_the_user_sees_them_never_by_spec_file(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    rules = system.split("\n\nSpace description\n")[0]
    assert 'Call the Chart the offer showed above "this Chart"' in rules
    assert ('Name another Chart by what it shows, from its Marks and encodings in the Space description, such as "the '
            'spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species"') in rules
    assert "Never name a Chart by its Spec file or its tag" in rules
    assert not any(other in rules for other in ["Weight", "Price", "Region"])


def test_what_stays_the_same_all_session_comes_first_with_the_space_description(session_folder, fake_model):
    system, user = sent(session_folder, fake_model)

    _, space = system.split("\n\nSpace description\n")
    assert "C2 `02-sepal-width-bars.json`: 150 bar Marks" in space
    assert "Analysis Goal" not in text_of(user)


def test_the_offer_accepted_comes_first_as_the_user_reads_it(session_folder, fake_model):
    posted = copy.deepcopy(FIRST)
    posted["offer"]["card_text"] = "It seems as if this Chart is <u>hard to read</u>. Shall I look at it?"

    _, user = sent(session_folder, fake_model, posted)

    assert user[0]["text"] == ("The User accepted your offer, shown above C2: \"It seems as if this Chart is hard to "
                               "read. Shall I look at it?\"")


def jpeg(name):
    return b"\xff\xd8" + name.encode("ascii") + b"\xff\xd9"


def write_images(session_folder, *files):
    for file in files:
        path = session_folder / file
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(jpeg(file))


def data_url(file):
    return "data:image/jpeg;base64," + base64.b64encode(jpeg(file)).decode("ascii")


def test_the_model_is_shown_the_moments_images_then_each_earlier_looks_labelled_then_the_step_last(session_folder,
                                                                                                fake_model):
    write_images(session_folder, "captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg",
                 "projections/C1-top.jpg")

    _, user = sent(session_folder, fake_model, SECOND)

    images = [i for i, part in enumerate(user) if part["type"] == "image_url"]
    assert [user[i]["image_url"]["url"] for i in images] == [
        data_url("captures/H1.jpg"), data_url("projections/C2-front.jpg"), data_url("projections/C2-side.jpg"),
        data_url("projections/C1-top.jpg")]
    assert user[images[0] - 1]["text"].startswith("At H1: the User's view.")
    assert user[images[1] - 1]["text"].startswith("Chart Projection of C2 from the front")
    assert user[images[3] - 1]["text"].startswith("Chart Projection of C1 from the top")
    assert user[images[3] - 2]["text"] == "Step 1: you looked at C1 from the top. Why: " + WHY
    assert user[-1]["text"] == ("This is step 2 of at most 3. Look at one more Chart Projection, or give the Finding "
                                "if you can read it from what you have.")


def test_the_last_step_asks_for_the_finding(session_folder, fake_model):
    _, user = sent(session_folder, fake_model, LAST)

    assert "Step 2: you did nothing but think. Why: " in text_of(user)
    assert user[-1]["text"] == "This is step 3 of 3, the last: give the Finding now, from what you have."


def test_an_image_that_isnt_on_disk_is_labelled_as_missing_and_the_model_is_still_asked(session_folder, fake_model):
    _, user = sent(session_folder, fake_model, SECOND)

    assert not any(part["type"] == "image_url" for part in user)
    assert "no capture (captures/H1.jpg isn't there)" in text_of(user)
    assert "no capture (projections/C1-top.jpg isn't there)" in text_of(user)


def test_with_row_findings_off_the_attention_history_is_left_out_as_a_finding_is_about_the_chart(session_folder,
                                                                                              fake_model):
    _, user = sent(session_folder, fake_model)

    assert "Attention History" not in text_of(user)
    assert "D1 Dwell" not in text_of(user)


def test_a_step_body_that_isnt_json_gets_no_step_and_is_still_written(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)

    response = client.post("/step", content=b"{not json", headers={"Content-Type": "application/json"})

    assert response.status_code == 422
    assert response.json()["step"] is None
    assert triggers_jsonl(session_folder)[0]["trigger"] == "{not json"


# ---- Row Findings ----

# What the model was sent at each golden step before row Findings (#209), which it is still sent with them off.
BEFORE_209 = json.loads((Path(__file__).parent / "step_messages_before_209.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(BEFORE_209))
def test_with_row_findings_off_each_golden_step_is_sent_exactly_as_before(session_folder, fake_model, name):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(answer(step(finding=FINDING)))

    client.post("/step", json=golden_step(name))

    assert fake_model.requests[0]["messages"] == BEFORE_209[name]


def sent_with_row_findings(session_folder, fake_model, posted=FIRST, **settings):
    """What the model is sent for the step `posted` with row Findings on: the system message, and the User's message's
    parts."""
    client = begin_proactive(session_folder, fake_model, row_findings=True, **settings)
    fake_model.script(answer(step(finding=FINDING)))
    client.post("/step", json=posted)
    [system, user] = fake_model.requests[0]["messages"]
    return system["content"], user["content"]


def test_with_row_findings_on_the_step_prompt_carries_the_attention_history_lines_after_the_offer(session_folder,
                                                                                                 fake_model):
    _, user = sent_with_row_findings(session_folder, fake_model)

    assert user[0]["text"].startswith("The User accepted your offer")
    assert user[1]["text"] == (
        "Attention History: the latest Dwells and Chart Visits, in the order they ended. Times are seconds since the "
        "session started.\n"
        "D1 Dwell t=3-4 s (1 s) on C2 `02-sepal-width-bars.json`, row 41: Id 42, SepalWidthCm 3.1, Species "
        "Iris-setosa. Right hand, in V1. In view: C2.\n"
        "V1 Chart Visit from t=1 s facing C2 `02-sepal-width-bars.json`, going on.")


def test_with_row_findings_on_the_rules_let_a_finding_be_about_the_rows_it_cites_or_the_whole_chart(session_folder,
                                                                                                   fake_model):
    system, _ = sent_with_row_findings(session_folder, fake_model)

    rules = system.split("\n\nSpace description\n")[0]
    assert "It answers the offer the User accepted" in rules
    assert "about the rows of the Dwells it cites" in rules
    assert "state their values exactly as the Attention History gives them" in rules
    assert "About the whole Chart the offer showed above, citing none" in rules
    assert "cited_ids, the ids of the Dwells it is about, or none for the whole Chart" in rules
    assert "never by an id from the Attention History" in rules
    assert '"about 3 cm"' in rules
    assert "tentative" in rules
    assert "Never say or imply what the User found" in rules
    assert "Never name a Chart by its Spec file or its tag" in rules
    assert "It says what the Chart the offer showed above appears to show, as a whole" not in rules


def test_with_row_findings_on_neither_a_cases_truth_nor_the_pace_facts_nor_the_observation_reach_the_step(
        session_folder, fake_model):
    # The offer eval's oracle arms give a moment its true Mark structure, which a step's request carries as posted.
    posted = changed(FIRST, ["trigger", "mark_structure"], lambda part, key: part.__setitem__(key, "apart"))

    system, user = sent_with_row_findings(session_folder, fake_model, posted, give_pace_facts=True)

    said = system + "\n" + text_of(user)
    assert "set apart" not in said
    assert "Pace" not in said
    assert "Observation" not in said


def two_rows_read():
    """Step 1 of the offer at H1, with a second Dwell, D2, on row 60 of C2, after D1 on row 41."""
    posted = copy.deepcopy(FIRST)
    dwells = posted["trigger"]["space"]["attention_history"]["dwells"]
    dwells.append(dict(copy.deepcopy(dwells[0]), id="D2", start=5, end=6, row_index=60,
                       row={"Id": "61", "SepalWidthCm": "2.7", "Species": "Iris-versicolor"}))
    return posted


FINDING_CHECKS = ["cited_ids_exist", "numbers_traced", "not_what_user_found", "charts_named_as_seen",
                  "records_named_as_seen"]


def finding_answered(session_folder, fake_model, finding):
    """The answer to step 1, with D1 and D2 read, when the model gives `finding`, with row Findings on, and the step's
    line."""
    client = begin_proactive(session_folder, fake_model, row_findings=True)
    fake_model.script(answer(step(finding=finding)))
    response = client.post("/step", json=two_rows_read())
    [line] = triggers_jsonl(session_folder)
    return response, line


@pytest.mark.parametrize("finding", [
    pytest.param({"title": "Row 41 may be the wider", "label": "Row 41's SepalWidthCm, 3.1, seems wider than row "
                  "60's, 2.7.", "cited_ids": ["D1", "D2"]}, id="its-rows-values-exactly"),
    pytest.param({"title": "Two rows may differ", "label": "These 2 rows seem to differ in SepalWidthCm.",
                  "cited_ids": ["D1", "D2"]}, id="how-many-rows-it-cites"),
    pytest.param({"title": "Bars of about 3 cm", "label": "The bars seem to reach about 3 to 3.5 cm, roughly 40 of "
                  "them around 2, ~3.4 or approximately 7.", "cited_ids": []}, id="whole-chart-marked-approximate"),
])
def test_with_row_findings_on_a_finding_passing_every_check_is_answered_with_each_check_logged(session_folder,
                                                                                               fake_model, finding):
    response, line = finding_answered(session_folder, fake_model, finding)

    assert (response.json()["finding"], response.json()["reason"]) == (finding, None)
    assert line["finding"] == finding
    assert line["checks"] == [{"check": name, "passed": True} for name in FINDING_CHECKS]


@pytest.mark.parametrize("finding, reason, error", [
    pytest.param({"title": "Row 41 may be wide", "label": "Row 41 seems wide.", "cited_ids": ["D1", "D7"]},
                 "unknown_cited_id", "It cites D7, which isn't in the Attention History.", id="cites-no-dwell"),
    pytest.param({"title": "Row 41 may be wide", "label": "Row 41's SepalWidthCm seems to be 3.4 cm.",
                  "cited_ids": ["D1"]},
                 "untraced_number", "3.4 isn't a value of, and doesn't follow from, the rows it cites.",
                 id="a-number-not-its-rows"),
    pytest.param({"title": "Row 41 may be wide", "label": "Row 60's SepalWidthCm seems to be 2.7 cm.",
                  "cited_ids": ["D1"]},
                 "untraced_number", "60, 2.7 aren't values of, and don't follow from, the rows it cites.",
                 id="a-row-it-doesnt-cite"),
    pytest.param({"title": "Tall bars", "label": "The bars seem to reach 3.8 cm.", "cited_ids": []},
                 "untraced_number", "3.8 isn't a value of, and doesn't follow from, the rows it cites.",
                 id="whole-chart-unmarked"),
    pytest.param({"title": "What you found", "label": "Row 41 seems wide.", "cited_ids": ["D1"]},
                 "says_what_user_found", "It says what the User found: \"you found\".", id="says-what-user-found"),
    pytest.param({"title": "Row 41 may be wide", "label": "Row 41 seems wide on C3 too.", "cited_ids": ["D1"]},
                 "names_spec_or_tag", "It names a Chart by what the User never sees: C3.", id="names-a-tag"),
    # As in demo take 2026-11-19T16-36-23Z's H2 (#217).
    pytest.param({"title": "Row 41 may be wide", "label": "Row 41 (Dwell D1, D2) seems wide.", "cited_ids": ["D1"]},
                 "names_record_id", "It names a record by its id, which the User never sees: D1, D2.",
                 id="names-a-record-id"),
])
def test_with_row_findings_on_the_first_check_a_finding_fails_ends_the_run_unfinished_with_no_retry_logging_the_finding(
        session_folder, fake_model, finding, reason, error):
    response, line = finding_answered(session_folder, fake_model, finding)

    assert response.json() == {"step": "H1-S1", "condition": "proactive", "why": WHY, "action": None,
                               "finding": None, "reason": reason}
    assert (line["action"], line["finding"], line["reason"]) == (None, finding, reason)
    stopped = FINDING_CHECKS.index(line["checks"][-1]["check"])
    assert line["checks"] == [{"check": name, "passed": True} for name in FINDING_CHECKS[:stopped]] + [
        {"check": FINDING_CHECKS[stopped], "passed": False, "error": error}]
    assert len(fake_model.requests) == 1


def test_with_row_findings_on_a_rows_value_with_dxrs_float_noise_is_read_and_traced_as_its_csv_writes_it(
        session_folder, fake_model):
    # DxR reads Iris.csv's 3.8 as a float32 and writes it back as 3.79999995231628.
    posted = two_rows_read()
    posted["trigger"]["space"]["attention_history"]["dwells"][1]["row"]["SepalWidthCm"] = "3.79999995231628"
    finding = {"title": "Row 60 may be wide", "label": "Row 60's SepalWidthCm seems to be 3.8.", "cited_ids": ["D2"]}
    client = begin_proactive(session_folder, fake_model, row_findings=True)
    fake_model.script(answer(step(finding=finding)))

    response = client.post("/step", json=posted)

    assert (response.json()["finding"], response.json()["reason"]) == (finding, None)
    sent = json.dumps(fake_model.requests[0])
    assert "SepalWidthCm 3.8" in sent and "3.79999995231628" not in sent


@pytest.mark.parametrize("value, written", [
    ("3.79999995231628", "3.8"),
    ("0.200000002980232", "0.2"),
    ("-1.39999997615814", "-1.4"),
    ("3.5", "3.5"),
    ("16777217", "16777217"),
    ("Iris-setosa", "Iris-setosa"),
])
def test_a_row_value_is_as_its_csv_writes_it(value, written):
    assert as_written(value) == written


def test_with_row_findings_on_a_step_with_no_finding_runs_no_check(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model, row_findings=True)
    fake_model.script(answer(step(LOOK)))

    response = client.post("/step", json=FIRST)

    assert response.json()["action"] == LOOK
    [line] = triggers_jsonl(session_folder)
    assert "checks" not in line


@pytest.mark.parametrize("given", [True, False])
def test_every_steps_line_records_the_row_findings_setting_after_the_examples_setting(session_folder, fake_model,
                                                                                     given):
    client = begin_proactive(session_folder, fake_model, row_findings=given)
    fake_model.script(answer(step(LOOK)))

    client.post("/step", json=FIRST)

    [line] = triggers_jsonl(session_folder)
    assert line["row_findings"] is given
    keys = list(line)
    assert keys.index("row_findings") == keys.index("examples") + 1
