"""`--condition proactive`: at a Help-Needed Moment the sidecar shows the model the moment's request and answers with an
Offer Card, or with none and the reason. The model is a fake OpenAI-compatible server answering with scripted answers."""

import base64
import copy
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.model import ModelSettings
from sidecar.moment_prompt import IMAGE_SETS, system_message, uncounted

from .answers import FOCUS, INTENT, OBSERVATION, OFFER, SILENT, TEXT, WHY, observed, offering
from .conftest import BEFORE_206, begin_proactive, golden_moment, golden_moments, moment_prompt_sent, triggers_jsonl
from .fake_model import Scripted, answer
from .intent_match import CLUSTER_RULES, HIGH, LOW, normalised

# A pause on C2 at 7 s, whose Attention History holds D1 and V1, going on.
PAUSE = golden_moment("pause")

USAGE = {"prompt_tokens": 4321, "completion_tokens": 87, "total_tokens": 4408}


# ---- The Observation, then the judgement ----

def save_pause_images(session_folder):
    """The golden pause's view and the faced Chart's front and side, on disk, so the model is shown them."""
    (session_folder / "captures").mkdir()
    (session_folder / "captures" / "H1.jpg").write_bytes(b"\xff\xd8the view\xff\xd9")
    (session_folder / "projections").mkdir()
    (session_folder / "projections" / "C2-front.jpg").write_bytes(b"\xff\xd8the front\xff\xd9")
    (session_folder / "projections" / "C2-side.jpg").write_bytes(b"\xff\xd8the side\xff\xd9")


def test_the_observation_is_asked_first_in_free_text_with_its_own_token_limit_on_the_judgements_prompt(session_folder,
                                                                                                        fake_model):
    save_pause_images(session_folder)
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering())))

    client.post("/moment", json=PAUSE)

    observing, judging = fake_model.requests
    assert "response_format" not in observing
    assert observing["max_tokens"] == 600
    assert (observing["n"], observing["chat_template_kwargs"]) == (1, {"enable_thinking": False})
    assert (observing["temperature"], observing["top_p"], observing["top_k"]) == (0.7, 0.8, 20)
    [system, user] = observing["messages"]
    assert system == judging["messages"][0]
    # The judgement's User message, its images included, then the question.
    assert user["content"][:-1] == judging["messages"][1]["content"][:-1]
    assert sum(part["type"] == "image_url" for part in user["content"]) == 3
    question = user["content"][-1]["text"]
    for asked in ("what the User did at this moment, from the Attention History and the images",
                  "the Marks on the Chart they face that their tooltip showed: describe them together, as a group, by "
                  "the range of values of the fields that place them, from the lowest to the highest, not row by row",
                  "how they moved among them: whether those rows were new or read before",
                  "how long they stayed on each and how long between them",
                  "whether they moved between Charts or came back to one", "If they did little or nothing yet, say so.",
                  "Say only what you saw, not what the User wants.",
                  "Stop there: don't say whether the User needs help, and give no intent, offer or JSON."):
        assert asked in question
    assert "JSON" in question and "plain sentences" in question


def test_the_judgement_is_asked_next_with_the_observation_last_in_its_response_form(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering())))

    response = client.post("/moment", json=PAUSE)

    assert response.json() == {"moment": "H1", "condition": "proactive", "why": WHY, "card": OFFER, "reason": None}
    _, judging = fake_model.requests
    assert judging["response_format"]["type"] == "json_schema"
    assert list(judging["response_format"]["json_schema"]["schema"]["properties"]) == ["focus", "intent", "why",
                                                                                       "offer"]
    assert judging["max_tokens"] == 900
    said = judging["messages"][1]["content"][-1]["text"]
    assert said.endswith(OBSERVATION)
    assert "observation" in said.lower()


def test_the_moments_line_logs_the_observation_and_its_call_beside_the_judgements_call(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    judgement = answer(offering(), usage={"prompt_tokens": 4400, "completion_tokens": 90, "total_tokens": 4490})
    fake_model.script(*observed(judgement))

    client.post("/moment", json=PAUSE)

    [line] = triggers_jsonl(session_folder)
    assert line["observation"] == OBSERVATION
    call = line["observation_call"]
    assert (call["finish_reason"], call["usage"], call["error"]) == ("stop", USAGE, None)
    assert 0 <= call["model_latency"] <= line["latency"]
    assert (line["raw_output"], line["finish_reason"], line["error"]) == (judgement.content, "stop", None)
    assert line["usage"] == {"prompt_tokens": 4400, "completion_tokens": 90, "total_tokens": 4490}
    assert 0 <= line["model_latency"] <= line["latency"]
    assert (line["focus"], line["intent"], line["why"], line["card"], line["reason"]) == (FOCUS, INTENT, WHY, OFFER,
                                                                                         None)


@pytest.mark.parametrize("scripted, finish_reason, error", [
    pytest.param(Scripted(OBSERVATION, delay=0.5), None, "The Observation call timed out: the model server at ",
                 id="timed-out"),
    pytest.param(Scripted(None, status=500), None, "The Observation call failed: the model server at ", id="failed"),
    pytest.param(Scripted(OBSERVATION, finish_reason="length"), "length",
                 'The Observation was cut short: the model stopped for "length", not "stop".', id="cut-short"),
    pytest.param(Scripted(" \n "), "stop", "The Observation was blank.", id="blank"),
    pytest.param(Scripted(None), "stop", "The Observation was blank.", id="no-content"),
])
def test_with_no_observation_there_is_no_judgement_and_the_next_moment_still_gets_its_answer(session_folder, fake_model,
                                                                                            scripted, finish_reason,
                                                                                            error):
    client = begin_proactive(session_folder, fake_model, timeout_seconds=0.25)
    fake_model.script(scripted, *observed(answer(offering())))

    first = client.post("/moment", json=PAUSE)
    asked = len(fake_model.requests)
    second = client.post("/moment", json=with_value(["moment"], "id", "H2"))

    assert asked == 1
    assert first.status_code == 200, first.text
    assert first.json() == {"moment": "H1", "condition": "proactive", "why": None, "card": None,
                            "reason": "no_observation"}
    assert second.json()["card"] == OFFER
    line = triggers_jsonl(session_folder)[0]
    assert (line["card"], line["reason"]) == (None, "no_observation")
    assert line["observation_call"]["finish_reason"] == finish_reason
    assert line["observation_call"]["error"].startswith(error)
    assert line["error"] == line["observation_call"]["error"]
    assert (line["raw_output"], line["finish_reason"], line["usage"], line["model_latency"]) == (None, None, None, None)
    assert (line["focus"], line["intent"], line["why"], line["checks"]) == (None, None, None, [])
    if finish_reason != "length":
        assert line["observation"] is None


def test_with_the_observation_off_a_moment_is_one_call_the_judgement_without_it_and_its_fields_are_null(tmp_path,
                                                                                                      fake_model):
    observing, off = tmp_path / "2026-10-23T20-46-05Z_Iris", tmp_path / "2026-10-23T21-00-00Z_Iris"
    observing.mkdir()
    off.mkdir()
    fake_model.script(*observed(answer(offering())))
    begin_proactive(observing, fake_model).post("/moment", json=PAUSE)
    _, judging = fake_model.requests
    fake_model.script(answer(offering()))

    response = begin_proactive(off, fake_model, observe=False).post("/moment", json=PAUSE)

    [request] = fake_model.requests
    # The judgement's request, but for the Observation it is never given.
    system, user = judging["messages"]
    assert request == dict(judging, messages=[system, dict(user, content=user["content"][:-1])])
    assert response.json() == {"moment": "H1", "condition": "proactive", "why": WHY, "card": OFFER, "reason": None}
    [line] = triggers_jsonl(off)
    assert (line["observation"], line["observation_call"]) == (None, None)
    assert line.keys() == triggers_jsonl(observing)[0].keys()
    assert (line["finish_reason"], line["error"], line["focus"], line["card"]) == ("stop", None, FOCUS, OFFER)


# ---- The Observation's added question about where the Marks stand ----

# The sentence the setting adds to the Observation's question, after how the User moved among the Marks.
STRUCTURE_ASKED = ("Also say whether, on that Chart, the Marks their tooltip showed are set apart from its other "
                   "Marks, with empty space on every side between them, or mixed in among them, with other Marks right "
                   "beside them; always say one of the two, then in which part of the Chart they are. ")
MOVED_AMONG_THEM = "whether they moved between Charts or came back to one. "


def both_calls(tmp_path, fake_model, name, moment=PAUSE, **settings):
    """The requests the fake model is sent for `moment`, by default the golden pause, the Observation's and the
    judgement's, by a sidecar with the model `settings`, in a session folder of its own named `name`, holding the
    pause's images, with BEFORE_206's method but for those `settings`."""
    folder = tmp_path / name
    folder.mkdir()
    save_pause_images(folder)
    client = TestClient(create_app(ModelSettings(**dict(BEFORE_206, base_url=fake_model.url, model="fake/vlm",
                                                        **settings))))
    assert client.post("/health", json={"session_folder": str(folder), "condition": "proactive"}).status_code == 200
    fake_model.script(*observed(answer(offering())))
    client.post("/moment", json=moment)
    return fake_model.requests


def question(observing):
    return observing["messages"][1]["content"][-1]["text"]


@pytest.mark.parametrize("image_set", ["A", "D"])
def test_the_setting_adds_one_sentence_to_the_observations_question_and_nothing_else_under_any_image_set(
        tmp_path, fake_model, image_set):
    plain_observing, plain_judging = both_calls(tmp_path, fake_model, "plain", image_set=image_set)
    observing, judging = both_calls(tmp_path, fake_model, "asked", image_set=image_set, observe_structure=True)

    plain = question(plain_observing)
    assert MOVED_AMONG_THEM in plain and STRUCTURE_ASKED not in plain
    assert question(observing) == plain.replace(MOVED_AMONG_THEM, MOVED_AMONG_THEM + STRUCTURE_ASKED)
    # The rest of the Observation's request, and the whole of the judgement's, given the same Observation, as without.
    assert dict(observing, messages=observing["messages"][:1]) == dict(plain_observing,
                                                                      messages=plain_observing["messages"][:1])
    assert observing["messages"][1]["content"][:-1] == plain_observing["messages"][1]["content"][:-1]
    assert judging == plain_judging


def test_with_the_setting_off_the_observations_question_doesnt_ask_where_the_marks_stand(tmp_path, fake_model):
    observing, _ = both_calls(tmp_path, fake_model, "default", observe_structure=False)

    assert "where on that Chart" not in question(observing)


@pytest.mark.parametrize("asked", [True, False])
def test_every_line_of_triggers_jsonl_says_whether_the_observation_asked_where_the_marks_stand(tmp_path, fake_model,
                                                                                             asked):
    both_calls(tmp_path, fake_model, "session", observe_structure=asked)

    [line] = triggers_jsonl(tmp_path / "session")
    assert line["observe_structure"] is asked


# ---- The Structure Fact, from the request's optional Mark structure (#142) ----

# The golden pause's Attention History, as its text is sent with no Mark structure in the request, as before #142.
PAUSE_HISTORY = ("Attention History: the latest Dwells and Chart Visits, in the order they ended. Times are seconds "
                 "since the session started.\n"
                 "D1 Dwell t=3-4 s (1 s) on C2 `02-sepal-width-bars.json`, row 41: Id 42, SepalWidthCm 3.1, Species "
                 "Iris-setosa. Right hand, in V1. In view: C2.\n"
                 "V1 Chart Visit from t=1 s facing C2 `02-sepal-width-bars.json`, going on.")

# The Structure Fact for each Mark structure, worded as the Observation's structure question words its two choices.
STRUCTURE_FACTS = {
    "apart": ("The Marks the User's tooltip showed on the Chart they face in this Chart Visit are set apart from that "
              "Chart's other Marks, with empty space on every side between them."),
    "among": ("The Marks the User's tooltip showed on the Chart they face in this Chart Visit are mixed in among that "
              "Chart's other Marks, with other Marks right beside them."),
}


def with_mark_structure(structure, moment=PAUSE):
    moment = copy.deepcopy(moment)
    moment["mark_structure"] = structure
    return moment


def history_given(request):
    """The Attention History's text in one call's User message, its first part."""
    return request["messages"][1]["content"][0]["text"]


def with_history(request, history):
    """`request` with its Attention History's text replaced by `history`."""
    system, user = request["messages"]
    return dict(request, messages=[system, dict(user, content=[dict(user["content"][0], text=history)] +
                                                user["content"][1:])])


@pytest.mark.parametrize("structure", ["apart", "among"])
@pytest.mark.parametrize("asked", [False, True])
def test_a_mark_structure_puts_the_structure_fact_last_in_the_attention_history_of_both_calls_and_nothing_else(
        tmp_path, fake_model, structure, asked):
    plain = both_calls(tmp_path, fake_model, "plain", observe_structure=asked)

    given = both_calls(tmp_path, fake_model, "given", with_mark_structure(structure), observe_structure=asked)

    assert len(given) == 2
    for call, plain_call in zip(given, plain):
        assert history_given(call) == PAUSE_HISTORY + "\n" + STRUCTURE_FACTS[structure]
        assert with_history(call, PAUSE_HISTORY) == plain_call


@pytest.mark.parametrize("asked", [False, True])
def test_a_request_without_a_mark_structure_or_with_it_null_sends_todays_messages(tmp_path, fake_model, asked):
    observing, judging = both_calls(tmp_path, fake_model, "plain", observe_structure=asked)

    assert history_given(observing) == history_given(judging) == PAUSE_HISTORY
    assert question(observing).endswith("give no intent, offer or JSON.")
    assert (STRUCTURE_ASKED in question(observing)) is asked
    assert both_calls(tmp_path, fake_model, "null", with_mark_structure(None), observe_structure=asked) == [observing,
                                                                                                           judging]


@pytest.mark.parametrize("structure", [None, "apart", "among"])
def test_every_line_of_triggers_jsonl_logs_the_requests_mark_structure_null_when_absent(tmp_path, fake_model,
                                                                                       structure):
    both_calls(tmp_path, fake_model, "session", PAUSE if structure is None else with_mark_structure(structure))

    [line] = triggers_jsonl(tmp_path / "session")
    assert line["mark_structure"] == structure
    # Beside the model settings, before the request as received.
    keys = list(line)
    assert keys[keys.index("row_findings") + 1:keys.index("trigger")] == ["mark_structure"]


def test_a_moment_not_in_the_form_logs_its_mark_structure_as_received(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)

    client.post("/moment", json=with_mark_structure("beside"))

    [line] = triggers_jsonl(session_folder)
    assert (line["mark_structure"], line["reason"]) == ("beside", "invalid_trigger")


@pytest.mark.parametrize("structure", ["apart", "among"])
def test_the_structure_fact_carries_no_numbers_so_the_numbers_check_traces_a_card_as_without_it(session_folder,
                                                                                               fake_model, structure):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering("It seems as if you have read 9 rows."))),
                      *observed(answer(offering("It seems as if you have read 9 rows."))))

    client.post("/moment", json=PAUSE)
    client.post("/moment", json=with_mark_structure(structure))

    plain, given = triggers_jsonl(session_folder)
    assert not re.search(r"\d", STRUCTURE_FACTS[structure])
    assert given["checks"] == plain["checks"]
    assert (given["checks"][2]["check"], given["checks"][2]["passed"]) == ("numbers_traced", False)


def test_a_number_on_a_card_found_only_in_the_observation_is_stopped_as_untraced(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering("It seems as if you have read 9 rows.")),
                                observation="The User has read 9 rows on the bars, each new."))

    response = client.post("/moment", json=PAUSE)

    assert (response.json()["card"], response.json()["reason"]) == (None, "untraced_number")
    [line] = triggers_jsonl(session_folder)
    assert line["checks"][-1] == {
        "check": "numbers_traced", "passed": False,
        "error": "9 isn't in, and doesn't follow from, a row read, a value skimmed or the attention counts."}


# ---- The Pace Facts (#155) ----

PACE_FACTS_HEADING = ("Pace Facts, worked out by the agent from the Attention History. They aren't part of the "
                      "Attention History, and no number on a Card may come from them.")

# The golden pause's Pace Facts: V1 is going on, with D1 on row 41.
PAUSE_PACE_FACTS = (PACE_FACTS_HEADING + "\n"
                    "V1, the Chart Visit going on: 1 Dwell on 1 row, 1 new and 0 read before this Chart Visit. Rows "
                    "are counted in the Dwells shown.\n"
                    "No gap between Dwells yet. 3 s since the last Dwell ended.\n"
                    "The User came back to this Chart 0 times without reading a new row.\n"
                    "Too few gaps between Dwells to tell a pace.")


def without_part(request, index):
    """`request` with the part at `index` of its User message left out."""
    system, user = request["messages"]
    return dict(request, messages=[system, dict(user, content=user["content"][:index] + user["content"][index + 1:])])


def with_system(request, system):
    """`request` with its system message's text replaced by `system`."""
    old, user = request["messages"]
    return dict(request, messages=[dict(old, content=system), user])


def pace_facts_sent(moment, tmp_path, fake_model, name="given"):
    """The Pace Facts each of the moment's two calls was sent, with the setting on: the part right after the totals."""
    calls = both_calls(tmp_path, fake_model, name, moment, give_pace_facts=True)
    assert len(calls) == 2
    sent = [call["messages"][1]["content"][2]["text"] for call in calls]
    assert sent[0] == sent[1]
    return sent[0]


@pytest.mark.parametrize("image_set", sorted(IMAGE_SETS))
def test_the_setting_puts_the_pace_facts_right_after_the_totals_in_both_calls_and_nothing_else_under_every_image_set(
        tmp_path, fake_model, image_set):
    plain = both_calls(tmp_path, fake_model, "plain", image_set=image_set)

    given = both_calls(tmp_path, fake_model, "given", image_set=image_set, give_pace_facts=True)

    assert len(given) == 2
    for call, plain_call in zip(given, plain):
        content = call["messages"][1]["content"]
        assert content[1]["text"].startswith("In the whole session: ")
        assert content[2]["text"] == PAUSE_PACE_FACTS
        # The system message changes only in its few-shot examples (#157) and the rules' sentence on the pace words
        # (#160).
        system, plain_system = call["messages"][0]["content"], plain_call["messages"][0]["content"]
        assert system.replace(examples_of(system), examples_of(plain_system)).replace(
            "\n- " + PACE_WORDS_RULE, "", 1) == plain_system
        assert without_part(with_system(call, plain_system), 2) == plain_call


def test_with_the_setting_off_neither_call_is_sent_pace_facts_which_the_line_logs_as_null(tmp_path, fake_model):
    calls = both_calls(tmp_path, fake_model, "default", give_pace_facts=False)

    for call in calls:
        assert not any("Pace Facts" in part.get("text", "") for part in call["messages"][1]["content"])
    [line] = triggers_jsonl(tmp_path / "default")
    assert line["pace_facts"] is None


@pytest.mark.parametrize("observe", [True, False])
def test_each_line_logs_the_pace_facts_exactly_as_sent(tmp_path, fake_model, observe):
    calls = both_calls(tmp_path, fake_model, "given", give_pace_facts=True, observe=observe)

    [line] = triggers_jsonl(tmp_path / "given")
    assert line["pace_facts"] == calls[-1]["messages"][1]["content"][2]["text"] == PAUSE_PACE_FACTS


def pace_facts_session(session_folder, fake_model, given=True):
    """A sidecar calling the fake model with the Pace Facts setting `given`, that has had the health check."""
    client = TestClient(create_app(ModelSettings(base_url=fake_model.url, model="fake/vlm", give_pace_facts=given)))
    assert client.post("/health", json={"session_folder": str(session_folder),
                                        "condition": "proactive"}).status_code == 200
    return client


def test_with_no_observation_the_line_still_logs_the_pace_facts_as_sent(session_folder, fake_model):
    client = pace_facts_session(session_folder, fake_model)
    fake_model.script(Scripted(" "))

    client.post("/moment", json=PAUSE)

    [line] = triggers_jsonl(session_folder)
    assert (line["reason"], line["pace_facts"]) == ("no_observation", PAUSE_PACE_FACTS)


BARS, SPHERES = "02-sepal-width-bars.json", "01-petals-sepals-3d.json"


def with_attention(dwells, visits, moment=PAUSE):
    """`moment` with its Attention History holding `dwells`, each `(id, start, end, Chart Visit, Spec file, row
    index)`, and `visits`, each `(id, Spec file, start, end or None while going on, its Dwells' IDs)`, and falling due
    at t=30 s, after a pause of 3 s."""
    moment = copy.deepcopy(moment)
    moment["moment"].update(session_time=30, since=27)
    moment["space"]["attention_history"] = {
        "dwells": [{"type": "dwell", "id": d, "start": start, "end": end, "duration": end - start, "hand": "right",
                    "chart": chart, "row_index": row, "row": {"Id": str(row + 1)}, "chart_visit": visit,
                    "charts_in_view": [chart], "charts_moved": [], "filters": {}}
                   for d, start, end, visit, chart, row in dwells],
        "chart_visits": [dict({"type": "chart_visit", "id": v, "chart": chart, "start": start, "end": end,
                               "viewpoint": None, "skims": []},
                              **({} if end is None else {"duration": end - start, "dwells": list(ids),
                                                         "capture": None}))
                         for v, chart, start, end, ids in visits]}
    return moment


# V1 on the bars read rows 5 and 6; V2 on the spheres read its row 5; then V3, back on the bars, read row 5 again,
# row 7, row 5 once more and row 6 again, so 4 Dwells on 3 rows, row 7 new and rows 5 and 6 read before, 1 s apart.
EARLIER_DWELLS = [("D1", 2, 3, "V1", BARS, 5), ("D2", 4, 5, "V1", BARS, 6), ("D3", 11, 12, "V2", SPHERES, 5)]
LATER_DWELLS = [("D4", 16, 17, "V3", BARS, 5), ("D5", 18, 19, "V3", BARS, 7), ("D6", 20, 21, "V3", BARS, 5),
                ("D7", 22, 23, "V3", BARS, 6)]
EARLIER_VISITS = [("V1", BARS, 1, 10, ["D1", "D2"]), ("V2", SPHERES, 10, 15, ["D3"])]
COUNTED = ("4 Dwells on 3 rows, 1 new and 2 read before this Chart Visit. Rows are counted in the Dwells shown.\n"
           "Gaps between Dwells in this Chart Visit: typically 1 s, the longest 1 s; Dwells typically 1 s. 7 s since the "
           "last Dwell ended.\n"
           "The User came back to this Chart 0 times without reading a new row.\n"
           "Pace: Steady.")


def test_the_pace_facts_count_the_current_chart_visits_dwells_rows_new_rows_and_rows_read_before(tmp_path,
                                                                                               fake_model):
    moment = with_attention(EARLIER_DWELLS + LATER_DWELLS, EARLIER_VISITS + [("V3", BARS, 15, None, [])])

    assert pace_facts_sent(moment, tmp_path, fake_model) == "\n".join([
        PACE_FACTS_HEADING, "V3, the Chart Visit going on: " + COUNTED])


# The bars read in V1, then three returns to them: V3 and V5 read no new row (V5 reads row 5 again), and V7, going
# on, reads rows 8 and 9 new, with gaps of 1, 3 and 2 s between its Dwells, the last ending 7 s before the moment.
RETURNS_DWELLS = [("D1", 2, 3, "V1", BARS, 5), ("D2", 4, 5, "V1", BARS, 6), ("D3", 6, 7, "V2", SPHERES, 5),
                  ("D4", 10, 11, "V5", BARS, 5), ("D5", 13, 14, "V7", BARS, 5), ("D6", 15, 16, "V7", BARS, 8),
                  ("D7", 19, 20, "V7", BARS, 9), ("D8", 22, 23, "V7", BARS, 6)]
RETURNS_VISITS = [("V1", BARS, 1, 6, ["D1", "D2"]), ("V2", SPHERES, 6, 8, ["D3"]), ("V3", BARS, 8, 9, []),
                  ("V4", SPHERES, 9, 10, []), ("V5", BARS, 10, 12, ["D4"]), ("V6", SPHERES, 12, 13, []),
                  ("V7", BARS, 13, None, [])]


def test_the_pace_facts_give_the_typical_and_longest_gaps_the_time_since_the_last_dwell_and_returns_with_no_new_row(
        tmp_path, fake_model):
    moment = with_attention(RETURNS_DWELLS, RETURNS_VISITS)

    assert pace_facts_sent(moment, tmp_path, fake_model) == "\n".join([
        PACE_FACTS_HEADING,
        "V7, the Chart Visit going on: 4 Dwells on 4 rows, 2 new and 2 read before this Chart Visit. Rows are counted "
        "in the Dwells shown.",
        "Gaps between Dwells in this Chart Visit: typically 2 s, the longest 3 s; Dwells typically 1 s. 7 s since the "
        "last Dwell ended.",
        "The User came back to this Chart 2 times without reading a new row.",
        "Pace: Slow."])


def test_with_two_hands_holding_two_charts_at_once_a_gap_is_a_stretch_with_no_dwell_going_on(tmp_path, fake_model):
    # In V1 on the bars, one hand holds a bar for 5 s and then for 9 s, and the other hand reads a sphere during each,
    # so the stretches with no Dwell going on are 1 s and 2 s, and the last Dwell to end, D4, ends 10 s before the
    # moment, though D5 started after it.
    moment = with_attention([("D1", 2, 3, "V1", BARS, 0), ("D2", 4, 9, "V1", BARS, 1), ("D3", 5, 6, "V1", SPHERES, 0),
                             ("D4", 11, 20, "V1", BARS, 2), ("D5", 13, 14, "V1", SPHERES, 1)],
                            [("V1", BARS, 1, None, [])])

    assert pace_facts_sent(moment, tmp_path, fake_model) == "\n".join([
        PACE_FACTS_HEADING,
        "V1, the Chart Visit going on: 5 Dwells on 5 rows, 5 new and 0 read before this Chart Visit. Rows are counted "
        "in the Dwells shown.",
        "Gaps between Dwells in this Chart Visit: typically 1.5 s, the longest 2 s; Dwells typically 1 s. 10 s since "
        "the last Dwell ended.",
        "The User came back to this Chart 0 times without reading a new row.",
        "Pace: Slow."])


def test_three_dwells_two_of_them_overlapping_leave_one_gap_too_few_to_tell_a_pace(tmp_path, fake_model):
    # D3, on a sphere, is read while the other hand holds D2's bar, so the three Dwells leave one gap, of 1 s (#160).
    moment = with_attention([("D1", 2, 3, "V1", BARS, 0), ("D2", 4, 9, "V1", BARS, 1), ("D3", 5, 6, "V1", SPHERES, 0)],
                            [("V1", BARS, 1, None, [])])

    assert pace_facts_sent(moment, tmp_path, fake_model).splitlines()[-2:] == [
        "The User came back to this Chart 0 times without reading a new row.",
        "Too few gaps between Dwells to tell a pace."]


def gapped(gaps, dwell=1):
    """A moment whose Chart Visit V1, going on, has Dwells of `dwell` seconds on new rows of the bars, `gaps` seconds
    apart."""
    dwells, start = [], 2
    for i, gap in enumerate([0] + gaps):
        start += gap
        dwells.append(("D" + str(i + 1), start, start + dwell, "V1", BARS, i))
        start += dwell
    return with_attention(dwells, [("V1", BARS, 1, None, [])])


@pytest.mark.parametrize("gaps, said", [
    pytest.param([], "Too few gaps between Dwells to tell a pace.", id="one-dwell"),
    pytest.param([5], "Too few gaps between Dwells to tell a pace.", id="two-dwells"),
    pytest.param([1, 1], "Pace: Steady.", id="three-dwells"),
    pytest.param([1, 9], "Pace: Slow.", id="three-dwells-slow"),
    pytest.param([0.9, 0.9], "Pace: Steady.", id="typical-gap-just-below-the-typical-dwell"),
    pytest.param([1, 1, 1], "Pace: Steady.", id="typical-gap-equal-to-the-typical-dwell"),
    pytest.param([1.1, 1.1], "Pace: Slow.", id="typical-gap-just-above-the-typical-dwell"),
    pytest.param([3.5, 3.5], "Pace: Slow.", id="evenly-slow-as-hesitating-from-mark-to-mark"),
    pytest.param([2, 2, 2, 4.5, 4.5], "Pace: Slowing.", id="slowing-and-slow-is-slowing"),
    pytest.param([1, 1, 1, 2], "Pace: Steady.", id="steady-at-twice-the-median"),
    pytest.param([1, 1, 1, 2.25, 1], "Pace: Uneven.", id="uneven-just-over-twice-the-median"),
    pytest.param([1, 1, 1, 2.25, 2.25], "Pace: Slowing.", id="slowing-last-two-just-over-twice"),
    pytest.param([1, 1, 1, 2.25, 2], "Pace: Uneven.", id="not-slowing-last-at-twice"),
    pytest.param([1, 1, 1, 2, 2], "Pace: Steady.", id="steady-last-two-at-twice"),
    pytest.param([1, 2.25, 1, 1, 1], "Pace: Uneven.", id="uneven-early-long-gap"),
])
def test_the_pace_facts_last_line_gives_the_pace_word_by_its_rule(tmp_path, fake_model, gaps, said):
    assert pace_facts_sent(gapped(gaps), tmp_path, fake_model).splitlines()[-1] == said


def test_lingering_on_each_row_and_moving_on_quickly_isnt_slow_and_the_gaps_line_gives_the_typical_dwell(
        tmp_path, fake_model):
    # Dwells of 3 s, 2 s apart: the gaps are long, but shorter than the Dwells.
    facts = pace_facts_sent(gapped([2, 2, 2], dwell=3), tmp_path, fake_model).splitlines()

    assert facts[-3:] == ["Gaps between Dwells in this Chart Visit: typically 2 s, the longest 2 s; Dwells typically "
                          "3 s. 10 s since the last Dwell ended.",
                          "The User came back to this Chart 0 times without reading a new row.",
                          "Pace: Steady."]


def test_with_no_chart_visit_going_on_the_pace_facts_describe_the_latest_and_ignore_other_chart_visits_dwells(
        tmp_path, fake_model):
    # No Chart Visit is going on, so V3, the latest, is described; its Dwells, listed out of order, in time order.
    moment = with_attention(list(reversed(LATER_DWELLS)) + EARLIER_DWELLS,
                            EARLIER_VISITS + [("V3", BARS, 15, 24, ["D4", "D5", "D6", "D7"])])

    assert pace_facts_sent(moment, tmp_path, fake_model) == "\n".join([
        PACE_FACTS_HEADING, "V3, the latest Chart Visit, which has ended: " + COUNTED])


def test_the_pace_facts_describe_the_chart_visit_going_on_even_when_an_ended_one_is_listed_after_it(tmp_path,
                                                                                                    fake_model):
    moment = with_attention(EARLIER_DWELLS + LATER_DWELLS, [("V3", BARS, 15, None, [])] + EARLIER_VISITS)

    assert pace_facts_sent(moment, tmp_path, fake_model).endswith("V3, the Chart Visit going on: " + COUNTED)


@pytest.mark.parametrize("dwells, visits, said", [
    pytest.param([], [("V1", BARS, 1, None, [])],
                 "V1, the Chart Visit going on: the User has read no rows in it yet, 29 s since it started.",
                 id="no-dwells"),
    pytest.param(EARLIER_DWELLS, EARLIER_VISITS + [("V3", BARS, 15.5, None, [])],
                 "V3, the Chart Visit going on: the User has read no rows in it yet, 14.5 s since it started.\n"
                 "The User came back to this Chart 1 time without reading a new row.",
                 id="none-in-this-chart-visit"),
    pytest.param([], [], "No Chart Visit yet: the User has read no rows yet, 3 s since their last action.",
                 id="no-chart-visit"),
])
def test_with_no_dwells_in_the_chart_visit_or_no_chart_visit_the_pace_facts_say_nothing_is_read_and_it_still_answers(
        session_folder, fake_model, dwells, visits, said):
    client = pace_facts_session(session_folder, fake_model)
    fake_model.script(*observed(answer(SILENT)))

    response = client.post("/moment", json=with_attention(dwells, visits))

    assert response.status_code == 200, response.text
    assert response.json()["reason"] == "model_silent"
    [line] = triggers_jsonl(session_folder)
    assert line["pace_facts"] == PACE_FACTS_HEADING + "\n" + said
    assert fake_model.requests[0]["messages"][1]["content"][2]["text"] == line["pace_facts"]


def test_a_return_with_no_dwells_yet_still_gives_the_returns_with_no_new_row(tmp_path, fake_model):
    # As RETURNS_VISITS, but V7, the third return to the bars, has read nothing yet.
    moment = with_attention(RETURNS_DWELLS[:4], RETURNS_VISITS)

    assert pace_facts_sent(moment, tmp_path, fake_model) == "\n".join([
        PACE_FACTS_HEADING,
        "V7, the Chart Visit going on: the User has read no rows in it yet, 17 s since it started.",
        "The User came back to this Chart 3 times without reading a new row."])


def test_a_number_on_a_card_found_only_in_the_pace_facts_is_stopped_as_untraced(session_folder, fake_model):
    client = pace_facts_session(session_folder, fake_model)
    fake_model.script(*observed(answer(offering("It seems as if you have made 4 Dwells here.", cited=()))))
    moment = with_attention(EARLIER_DWELLS + LATER_DWELLS, EARLIER_VISITS + [("V3", BARS, 15, None, [])])

    response = client.post("/moment", json=moment)

    assert (response.json()["card"], response.json()["reason"]) == (None, "untraced_number")
    [line] = triggers_jsonl(session_folder)
    assert "4 Dwells" in line["pace_facts"]
    assert line["checks"][-1] == {
        "check": "numbers_traced", "passed": False,
        "error": "4 isn't in, and doesn't follow from, a row read, a value skimmed or the attention counts."}


@pytest.mark.parametrize("given", [True, False])
def test_every_line_of_triggers_jsonl_records_the_pace_facts_setting_beside_the_other_model_settings(session_folder,
                                                                                                  fake_model, given):
    client = pace_facts_session(session_folder, fake_model, given)
    fake_model.script(*observed(answer(offering()), answer(SILENT)))

    client.post("/moment", json=PAUSE)
    client.post("/moment", json=with_value(["moment"], "id", "H2"))
    client.post("/moment", json=without("moment"))

    lines = triggers_jsonl(session_folder)
    assert [line["reason"] for line in lines] == [None, "model_silent", "invalid_trigger"]
    for line in lines:
        assert line["give_pace_facts"] is given
        keys = list(line)
        assert keys.index("give_pace_facts") == keys.index("observe_structure") + 1


@pytest.mark.parametrize("examples", ["current", "reworded", "attended"])
def test_every_line_of_triggers_jsonl_records_the_examples_setting_after_the_pace_facts_setting(session_folder,
                                                                                               fake_model, examples):
    client = begin_proactive(session_folder, fake_model, examples=examples)
    assert client.post("/health", json={"session_folder": str(session_folder),
                                        "condition": "proactive"}).status_code == 200
    fake_model.script(*observed(answer(offering())))

    client.post("/moment", json=PAUSE)
    client.post("/moment", json=without("moment"))

    assert {request["messages"][0]["content"] for request in fake_model.requests} == {
        system_message(PAUSE["space"], False, examples)}
    lines = triggers_jsonl(session_folder)
    assert [line["reason"] for line in lines] == [None, "invalid_trigger"]
    for line in lines:
        assert line["examples"] == examples
        keys = list(line)
        assert keys.index("examples") == keys.index("give_pace_facts") + 1


def test_an_offer_is_answered_about_the_faced_chart_and_logged_with_the_models_output(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    scripted = answer(offering())
    fake_model.script(*observed(scripted))

    response = client.post("/moment", json=PAUSE)

    assert response.status_code == 200, response.text
    assert response.json() == {"moment": "H1", "condition": "proactive", "why": WHY, "card": OFFER, "reason": None}
    [line] = triggers_jsonl(session_folder)
    assert line["moment"] == "H1"
    assert line["condition"] == "proactive"
    assert line["trigger"] == PAUSE
    assert line["card"] == OFFER
    assert line["reason"] is None
    assert line["raw_output"] == scripted.content
    assert line["finish_reason"] == "stop"
    assert line["usage"] == USAGE
    assert 0 <= line["model_latency"] <= line["latency"]
    assert line["error"] is None
    assert line["focus"] == FOCUS
    assert line["intent"] == INTENT
    assert line["why"] == WHY
    assert line["checks"] == [{"check": "underlining_well_formed", "passed": True},
                              {"check": "cited_ids_exist", "passed": True}, {"check": "numbers_traced", "passed": True},
                              {"check": "not_what_user_found", "passed": True},
                              {"check": "charts_named_as_seen", "passed": True},
                              {"check": "records_named_as_seen", "passed": True},
                              {"check": "not_the_goals_words", "passed": True},
                              {"check": "not_a_repeat", "passed": True}]
    assert line["finding_words"] == []


def test_the_model_staying_silent_is_no_offer_with_the_reason_and_its_why(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(SILENT)))

    response = client.post("/moment", json=PAUSE)

    assert response.status_code == 200
    assert response.json() == {"moment": "H1", "condition": "proactive", "why": SILENT["why"], "card": None,
                               "reason": "model_silent"}
    [line] = triggers_jsonl(session_folder)
    assert (line["card"], line["reason"], line["why"], line["focus"]) == (None, "model_silent", SILENT["why"], FOCUS)
    assert line["checks"] == []


def assert_no_offer(response, session_folder, reason):
    """No offer, for `reason`, in the response and in the moment's line, which it returns."""
    assert response.status_code == 200, response.text
    assert response.json() == {"moment": "H1", "condition": "proactive", "why": None, "card": None, "reason": reason}
    [line] = triggers_jsonl(session_folder)
    assert (line["card"], line["reason"]) == (None, reason)
    return line


def test_an_answer_cut_short_is_never_parsed(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering(), finish_reason="length")))

    line = assert_no_offer(client.post("/moment", json=PAUSE), session_folder, "finish_reason_not_stop")

    assert line["finish_reason"] == "length"
    assert (line["focus"], line["intent"]) == (None, None)


@pytest.mark.parametrize("content", [
    pytest.param("not json", id="not-json"),
    pytest.param('{"focus": "f", "intent": "i", "why": "w"}', id="no-offer-key"),
    pytest.param('{"focus": "f", "intent": "i", "why": "w", "offer": null, "speak": true}', id="extra-key"),
    pytest.param('{"focus": "f", "intent": "i", "why": "w", "offer": {"card_text": "", "cited_ids": []}}',
                 id="empty-text"),
    pytest.param('{"focus": "f", "intent": "i", "why": "w", "offer": {"card_text": "' + "x" * 281 +
                 '", "cited_ids": []}}', id="text-too-long"),
])
def test_an_answer_not_in_the_response_form_is_no_offer(session_folder, fake_model, content):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(Scripted(content)))

    line = assert_no_offer(client.post("/moment", json=PAUSE), session_folder, "invalid_response")

    assert line["raw_output"] == content
    assert line["error"].startswith("The model's answer isn't in the response form: ")
    # One sentence, as every logged error is.
    assert "\n" not in line["error"] and line["error"].endswith(".")


def test_a_model_server_error_is_no_offer_and_the_next_moment_still_gets_its_answer(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(Scripted(None, status=500), answer(offering())))

    first = client.post("/moment", json=PAUSE)
    second = client.post("/moment", json=PAUSE)

    assert first.json()["reason"] == "model_error"
    assert second.json()["card"] == OFFER
    assert triggers_jsonl(session_folder)[0]["error"].endswith("answered HTTP 500: " +
                                                               '{"error":{"message":"scripted failure",'
                                                               '"type":"server_error"}}')


def test_a_model_call_that_times_out_is_no_offer(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model, timeout_seconds=0.1)
    fake_model.script(*observed(answer(offering(), delay=0.5)))

    line = assert_no_offer(client.post("/moment", json=PAUSE), session_folder, "model_timeout")

    assert line["raw_output"] is None


def test_an_offer_citing_a_record_not_in_the_history_it_was_given_is_stopped_with_the_reason(session_folder,
                                                                                               fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering(cited=("D1", "D99")))))

    response = client.post("/moment", json=PAUSE)

    assert response.json() == {"moment": "H1", "condition": "proactive", "why": WHY, "card": None,
                               "reason": "unknown_cited_id"}
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line) == {"check": "cited_ids_exist", "passed": False,
                                    "error": "It cites D99, which isn't in the Attention History."}


# ---- The numbers in an offer ----

def stopping_check(line):
    """The check that stopped the offer in the moment's line: the last one run, which failed."""
    assert line["checks"], "no check ran"
    last = line["checks"][-1]
    assert not last["passed"], line["checks"]
    assert [c["check"] for c in line["checks"] if not c["passed"]] == [last["check"]]
    return last


def answered_about(session_folder, fake_model, moment, text, cited=()):
    """The answer about `moment` when the model offers `text`, citing `cited`."""
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering(text, cited))))
    return client.post("/moment", json=moment).json()


@pytest.mark.parametrize("moment, text", [
    pytest.param("pause", "It seems as if the 3.1 in this row is unclear.", id="a-number-in-a-row-read-uncited"),
    pytest.param("pause", "It seems as if the 3.1cm in this row is unclear.", id="a-row-value-with-its-unit-attached"),
    pytest.param("pause", "It seems as if the 41st row is unclear.", id="a-row-index-as-an-ordinal"),
    pytest.param("pause", "It seems as if row 41 is unclear.", id="a-row-index-read"),
    pytest.param("pause-sustained-hover", "It seems as if the 3.7 under the ray is unclear.", id="a-row-under-the-ray"),
    pytest.param("pause", "It seems as if you have stopped, 3 s now.", id="how-long-the-pause-is"),
    pytest.param("pause", "It seems as if you have stopped, <u>3 s</u> now.", id="an-underlined-time"),
    pytest.param("pause", "It seems as if you have stopped, <u>3</u> s now.", id="a-time-with-only-its-number-underlined"),
    pytest.param("pause", "It seems as if the 1 s on that row was short.", id="a-dwells-duration"),
    pytest.param("pause", "It seems as if 150 Marks are a lot.", id="the-marks-of-a-chart"),
    pytest.param("pause-history-capped", "It seems as if your 22 Dwells didn't settle it.", id="total-dwells-past-the-cap"),
    pytest.param("pause-history-capped", "It seems as if you read 22 rows.", id="total-rows-past-the-cap"),
    pytest.param("pause-history-capped", "It seems as if 22 s on the bars didn't settle it.", id="dwell-seconds-past-the-cap"),
    pytest.param("returned-to-chart", "It seems as if your 2 Chart Visits here didn't settle it.", id="chart-visits-on-a-chart"),
    pytest.param("returned-to-chart", "It seems as if your 3 Chart Visits didn't settle it.", id="chart-visits-in-all"),
    pytest.param("returned-to-chart", "It seems as if 7 s here last time wasn't enough.", id="a-chart-visits-duration"),
    pytest.param("pause-after-skims", "It seems as if the bars near 3.5 caught your eye.", id="a-position-value-skimmed"),
])
def test_a_number_tracing_to_rows_read_values_skimmed_or_attention_counts_passes(session_folder, fake_model, moment,
                                                                                 text):
    answered = answered_about(session_folder, fake_model, golden_moment(moment), text)

    assert answered["reason"] is None
    assert answered["card"]["card_text"] == text


@pytest.mark.parametrize("moment, text, untraced", [
    pytest.param("pause", "It seems as if you have read 9 rows.", "9", id="a-count-nothing-gives"),
    pytest.param("pause", "It seems as if you have stopped for 150 s.", "150", id="a-count-is-no-time"),
    pytest.param("pause", "It seems as if you have stopped for 9s.", "9", id="a-time-with-its-unit-attached"),
    pytest.param("pause", "It seems as if you have stopped for <u>9 s</u>.", "9", id="an-underlined-number"),
    pytest.param("pause", "It seems as if you read 3 rows.", "3", id="a-time-is-no-count"),
    pytest.param("pause", "It seems as if t=7 matters.", "7", id="the-session-clock-is-no-attention"),
    pytest.param("pause", "It seems as if a 9cm bar stands out.", "9", id="a-unit-attached"),
    pytest.param("pause", "It seems as if a 1.5cm bar stands out.", "1.5", id="a-decimal-with-its-unit-attached"),
    pytest.param("pause", "It seems as if a bar 3x as tall stands out.", "3", id="a-multiple"),
    pytest.param("pause", "It seems as if the 5th bar stands out.", "5", id="an-ordinal"),
    pytest.param("pause", "It seems as if the 2nd bar stands out.", "2", id="another-ordinal"),
])
def test_a_number_tracing_to_nothing_stops_the_offer_with_the_reason(session_folder, fake_model, moment, text, untraced):
    answered = answered_about(session_folder, fake_model, golden_moment(moment), text)

    assert (answered["card"], answered["reason"]) == (None, "untraced_number")
    [line] = triggers_jsonl(session_folder)
    assert (line["card"], line["reason"]) == (None, "untraced_number")
    assert stopping_check(line) == {
        "check": "numbers_traced", "passed": False,
        "error": untraced + " isn't in, and doesn't follow from, a row read, a value skimmed or the attention counts."}


def test_a_number_may_come_from_records_counted_over_what_the_offer_cites(session_folder, fake_model):
    moment = golden_moment("pause-history-capped")

    answered = answered_about(session_folder, fake_model, moment, "It seems as if these 4 Dwells weren't enough.",
                              cited=("D19", "D20", "D21", "D22"))

    assert answered["reason"] is None


def test_a_number_may_be_how_many_times_the_user_came_back_to_a_chart(session_folder, fake_model):
    moment = copy.deepcopy(PAUSE)
    moment["attention_totals"]["charts"][1]["chart_visits"] = 5

    answered = answered_about(session_folder, fake_model, moment, "It seems as if coming back here 4 times hasn't helped.")

    assert answered["reason"] is None


def iris_row_skimmed_on(spec, coloured_by=None):
    """The golden moment after skims, with IRIS_ROW skimmed on `spec` too, that Chart coloured by `coloured_by` if
    given."""
    moment = skimmed({"chart": spec, "row_index": 17, "row": IRIS_ROW, "hovers": 1, "seconds": 0.1})
    if coloured_by:
        chart = next(c for c in moment["space"]["charts"] if c["spec"] == spec)
        chart["encoding"].append({"channel": "color", "field": coloured_by, "type": "quantitative"})
    return moment


def test_a_number_may_be_a_value_a_skim_shows_by_its_own_charts_position_fields(session_folder, fake_model):
    # Facing Bars, a row skimmed on Petals shows Petals's x, y and z: PetalLengthCm, PetalWidthCm and SepalLengthCm.
    moment = iris_row_skimmed_on("01-petals-sepals-3d.json")

    answered = answered_about(session_folder, fake_model, moment,
                              "It seems as if the petals near 1.4 by 0.3, with sepals of 5.1, caught your eye.")

    assert answered["reason"] is None


@pytest.mark.parametrize("spec, coloured_by, text, untraced", [
    pytest.param("02-sepal-width-bars.json", None, "It seems as if bar 18 caught your eye.", "18",
                 id="its-identifier-field"),
    pytest.param("02-sepal-width-bars.json", None, "It seems as if petals of 1.4 caught your eye.", "1.4",
                 id="a-field-its-chart-doesnt-encode"),
    pytest.param("03-sepal-density-heatmap.json", "PetalLengthCm", "It seems as if petals of 1.4 caught your eye.",
                 "1.4", id="its-charts-colour-field"),
])
def test_a_skims_value_its_line_doesnt_show_stops_the_offer(session_folder, fake_model, spec, coloured_by, text,
                                                            untraced):
    answered = answered_about(session_folder, fake_model, iris_row_skimmed_on(spec, coloured_by), text)

    assert (answered["card"], answered["reason"]) == (None, "untraced_number")
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line)["error"].startswith(untraced + " isn't in")


def test_digits_in_a_chart_named_by_its_spec_or_a_tag_are_no_numbers(session_folder, fake_model):
    # Naming a Chart so is stopped by a later check (charts_named_as_seen), but its digits never untrace a number.
    answered_about(session_folder, fake_model, PAUSE,
                   "It seems as if `01-petals-sepals-3d.json` and this 3D Chart are hard to relate. "
                   "Would you like me to compare them, starting from V1?")

    [line] = triggers_jsonl(session_folder)
    assert {"check": "numbers_traced", "passed": True} in line["checks"]


# ---- Repeats ----

def unity_shows(session_folder, moment_id, card):
    """Logs `card` as shown at `moment_id` to the session's events.jsonl, as the Space does."""
    with open(session_folder / "events.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"type": "card_shown", "session_time": 8, "utc": "2026-10-23T20:46:13.000000Z",
                            "moment": moment_id, "chart": "02-sepal-width-bars.json", "hand": "right",
                            "card": card}, separators=(",", ":")) + "\n")


def offered_after(session_folder, fake_model, shown_text, text, shown_chart="C2"):
    """The answer about H2, when the model offers `text`, after `shown_text` was shown at H1 above `shown_chart`."""
    client = begin_proactive(session_folder, fake_model)
    unity_shows(session_folder, "H1", dict(OFFER, card_text=shown_text, chart=shown_chart))
    fake_model.script(*observed(answer(offering(text))))
    return client.post("/moment", json=with_value(["moment"], "id", "H2")).json()


@pytest.mark.parametrize("text", [
    pytest.param(TEXT, id="word-for-word"),
    pytest.param("It seems as if there is a lot to take in on these bars. Shall I look for what <u>stands out</u>?",
                 id="reworded-and-underlined"),
    pytest.param("It seems as if the bars are a lot to take in. Shall I pick out what stands out?", id="mostly-reworded"),
])
def test_an_offer_repeating_a_card_shown_above_the_same_chart_is_stopped_with_the_reason(session_folder, fake_model,
                                                                                         text):
    answered = offered_after(session_folder, fake_model, TEXT, text)

    assert (answered["card"], answered["reason"]) == (None, "repeat_of_shown_card")
    [line] = triggers_jsonl(session_folder)
    assert (line["card"], line["reason"]) == (None, "repeat_of_shown_card")
    assert stopping_check(line) == {"check": "not_a_repeat", "passed": False,
                                    "error": "It repeats the Card shown at H1."}


def test_an_offer_proposing_something_else_on_the_same_chart_is_no_repeat(session_folder, fake_model):
    answered = offered_after(session_folder, fake_model, TEXT, "It seems as if you are unsure what these bars mean. "
                                                               "Would you like me to summarize what this Chart shows?")

    assert answered["reason"] is None


def test_the_same_offer_about_another_chart_is_no_repeat(session_folder, fake_model):
    answered = offered_after(session_folder, fake_model, TEXT, TEXT, shown_chart="C1")

    assert answered["reason"] is None


def test_an_offer_the_sidecar_gave_but_the_space_didnt_show_may_be_given_again(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(offering()), answer(offering())))

    first = client.post("/moment", json=PAUSE)
    second = client.post("/moment", json=with_value(["moment"], "id", "H2"))

    assert (first.json()["card"], second.json()["card"]) == (OFFER, OFFER)


# ---- Underlining ----

def test_an_offer_with_its_key_phrases_underlined_passes_with_the_underlining_as_written(session_folder, fake_model):
    text = "It seems as if there is <u>a lot to take in</u>. Would you like me to <u>look for what stands out</u>?"

    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert answered["reason"] is None
    assert answered["card"]["card_text"] == text


@pytest.mark.parametrize("text, error", [
    pytest.param("It seems as if <u>this is hard. Shall I look?", "a <u> is never closed", id="unclosed"),
    pytest.param("It seems as if this is hard</u>. Shall I look?", "a </u> closes nothing", id="stray-close"),
    pytest.param("It seems as if <u>this <u>is</u> hard</u>. Shall I look?", "a <u> is inside another",
                 id="nested"),
    pytest.param("It seems as if <u></u>this is hard. Shall I look?", "a <u> underlines nothing", id="empty"),
    pytest.param("It seems as if <u> </u>this is hard. Shall I look?", "a <u> underlines nothing", id="blank"),
    pytest.param("It seems as if <b>this</b> is hard. Shall I look?", "<b> isn't underlining", id="other-tag"),
])
def test_an_offer_whose_underlining_isnt_well_formed_is_stopped_with_the_reason(session_folder, fake_model, text,
                                                                                 error):
    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert (answered["card"], answered["reason"]) == (None, "bad_underlining")
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line) == {"check": "underlining_well_formed", "passed": False,
                                    "error": "Its underlining isn't well formed: " + error + "."}


# ---- Charts named as the User sees them ----

@pytest.mark.parametrize("text, named", [
    pytest.param("It seems as if it is hard to relate this Chart to `01-petals-sepals-3d.json`. Shall I compare them?",
                 "01-petals-sepals-3d.json", id="spec-file-in-backticks"),
    pytest.param("It seems as if it is hard to relate this Chart to 03-sepal-density-heatmap.json. Shall I compare "
                 "them?", "03-sepal-density-heatmap.json", id="bare-spec-file"),
    pytest.param("It seems as if you are <u>returning to C2</u> after looking at C3. Shall I compare them?", "C2, C3",
                 id="tags"),
])
def test_an_offer_naming_a_chart_by_spec_file_or_tag_is_stopped_with_the_reason(session_folder, fake_model, text,
                                                                                named):
    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert (answered["card"], answered["reason"]) == (None, "names_spec_or_tag")
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line) == {"check": "charts_named_as_seen", "passed": False,
                                    "error": "It names a Chart by what the User never sees: " + named + "."}


def test_an_offer_naming_charts_by_what_they_show_passes(session_folder, fake_model):
    text = "It seems as if it is hard to relate this Chart to the 3D scatter. Shall I compare SepalWidthCm in both?"

    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert answered["reason"] is None


# ---- Records named as the User sees them (#217) ----

@pytest.mark.parametrize("text, named", [
    pytest.param("It seems as if row 41 (D1) is unclear. Shall I compare it with the others?", "D1", id="a-dwell"),
    pytest.param("It seems as if you are rereading row 41 (Dwell D1) in V1. Shall I compare it?", "D1, V1",
                 id="a-dwell-and-a-chart-visit"),
])
def test_an_offer_naming_an_attention_history_record_by_id_is_stopped_with_the_reason(session_folder, fake_model,
                                                                                      text, named):
    answered = answered_about(session_folder, fake_model, PAUSE, text, cited=["D1"])

    assert (answered["card"], answered["reason"]) == (None, "names_record_id")
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line) == {"check": "records_named_as_seen", "passed": False,
                                    "error": "It names a record by its id, which the User never sees: " + named + "."}


# ---- The Analysis Goal's words (ADR 0008) ----

# The golden moments' goal: "Look for what sets the iris species apart from one another."

@pytest.mark.parametrize("text, words", [
    pytest.param("It seems as if you are <u>looking for what sets the Species apart</u>. Would you like me to "
                 "<u>compare SepalWidthCm across Species</u> on this Chart?", "for what sets the", id="from-a-session"),
    pytest.param("It seems as if you are stopping. Shall I find what sets the iris species apart?",
                 "what sets the iris species apart", id="the-longest-run-is-named"),
    pytest.param("It seems as if the groups are close. Shall I tell them APART FROM ONE ANOTHER?",
                 "apart from one another", id="any-case"),
])
def test_an_offer_in_the_analysis_goals_words_is_stopped_with_the_reason(session_folder, fake_model, text, words):
    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert (answered["card"], answered["reason"]) == (None, "uses_goal_words")
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line) == {"check": "not_the_goals_words", "passed": False,
                                    "error": "It uses the Analysis Goal's words: \"" + words + "\"."}


def test_an_offer_saying_tentatively_what_task_the_user_seems_to_be_after_passes(session_folder, fake_model):
    text = ("It seems as if you are <u>comparing SepalWidthCm across Species</u>. Would you like me to <u>compare "
            "how SepalWidthCm is spread across Species</u> on this Chart?")

    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert answered["reason"] is None


def test_with_no_analysis_goal_no_words_are_the_goals(session_folder, fake_model):
    text = "It seems as if you are stopping. Shall I find what sets the iris species apart?"

    answered = answered_about(session_folder, fake_model, with_value(["space"], "analysis_goal", None), text)

    assert answered["reason"] is None


# ---- What the User found (ADR 0006) ----

@pytest.mark.parametrize("text, said", [
    pytest.param("It seems as if you have found two groups. Shall I check them?", "you have found", id="you-have-found"),
    pytest.param("It seems as if you noticed a gap. Shall I look at it?", "you noticed", id="you-noticed"),
    pytest.param("It seems as if you've <u>spotted</u> something. Shall I look?", "you've spotted", id="underlined"),
    pytest.param("It seems as if you may have learned what matters. Shall I go on?", "you may have learned",
                 id="you-may-have-learned"),
    pytest.param("It seems as if your conclusion needs checking. Shall I check it?", "your conclusion",
                 id="your-conclusion"),
    pytest.param("It seems as if You Realized the bars differ. Shall I compare them?", "You Realized", id="any-case"),
])
def test_an_offer_saying_what_the_user_found_is_stopped_with_the_reason(session_folder, fake_model, text, said):
    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert (answered["card"], answered["reason"]) == (None, "says_what_user_found")
    [line] = triggers_jsonl(session_folder)
    assert stopping_check(line) == {"check": "not_what_user_found", "passed": False,
                                    "error": "It says what the User found: \"" + said + "\"."}


def test_the_papers_wording_may_use_finding_words_which_are_logged_for_raters(session_folder, fake_model):
    text = "It seems as if you are having difficulties finding what stands out. Shall I find it for you?"

    answered = answered_about(session_folder, fake_model, PAUSE, text)

    assert answered["reason"] is None
    [line] = triggers_jsonl(session_folder)
    assert line["finding_words"] == ["finding", "find"]


def test_with_no_offer_no_finding_words_are_logged(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(SILENT)))

    client.post("/moment", json=PAUSE)

    assert triggers_jsonl(session_folder)[0]["finding_words"] == []


def test_the_relation_check_and_the_rule_to_say_only_what_they_looked_at_dont_apply_to_offers(session_folder,
                                                                                             fake_model):
    system, _ = sent(session_folder, fake_model)

    assert "not what they think" not in system
    assert "Never say or imply what the User found" in system
    answered = answered_about(session_folder, fake_model, PAUSE,
                              "It seems as if you are having difficulties relating these bars to the spheres.")
    assert answered["reason"] is None
    assert "relation_holds" not in [c["check"] for c in triggers_jsonl(session_folder)[-1]["checks"]]


# ---- The contract ----

@pytest.mark.parametrize("moment", golden_moments())
def test_every_golden_moment_is_in_the_form_and_gets_its_answer(session_folder, fake_model, moment):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(SILENT)))

    response = client.post("/moment", json=moment)

    assert response.status_code == 200, response.text
    assert len(fake_model.requests) == 2
    assert response.json()["moment"] == moment["moment"]["id"]
    assert response.json()["reason"] == "model_silent"
    assert triggers_jsonl(session_folder)[0]["trigger"] == moment


def without(key):
    moment = copy.deepcopy(PAUSE)
    del moment[key]
    return moment


def with_extra(path, key):
    moment = copy.deepcopy(PAUSE)
    part = moment
    for p in path:
        part = part[p]
    part[key] = 1
    return moment


def without_in(path, key):
    moment = copy.deepcopy(PAUSE)
    part = moment
    for p in path:
        part = part[p]
    del part[key]
    return moment


def with_value(path, key, value):
    moment = copy.deepcopy(PAUSE)
    part = moment
    for p in path:
        part = part[p]
    part[key] = value
    return moment


def skim_without_row():
    moment = golden_moment("pause-after-skims")
    del moment["space"]["attention_history"]["chart_visits"][-1]["skims"][0]["row"]
    return moment


@pytest.mark.parametrize("moment", [
    pytest.param(without("previous_cards"), id="no-previous-cards"),
    pytest.param(skim_without_row(), id="skim-without-row"),
    pytest.param(without("attention_totals"), id="no-attention-totals"),
    pytest.param(without_in(["space"], "analysis_goal"), id="no-analysis-goal"),
    pytest.param(with_extra([], "surprise"), id="extra-key"),
    pytest.param(with_extra(["moment"], "surprise"), id="extra-moment-key"),
    pytest.param(with_extra(["captures"], "surprise"), id="extra-captures-key"),
    pytest.param(with_extra(["captures", "projections", 0], "surprise"), id="extra-projection-key"),
    pytest.param(with_value(["captures", "projections", 0], "side", "back"), id="unknown-side"),
    pytest.param(with_value(["captures"], "recent", [{"chart": "C1", "file": "captures/V1-start.jpg"}]),
                 id="recent-capture-neither-projection-nor-chart-visit"),
    pytest.param(with_value(["captures"], "recent", [{"chart": "C1", "chart_visit": "V1", "side": "front",
                                                      "file": "captures/V1-start.jpg"}]), id="recent-capture-both"),
    pytest.param(with_extra(["attention_totals"], "surprise"), id="extra-totals-key"),
    pytest.param(with_value(["moment"], "kind", "idle"), id="unknown-kind"),
    pytest.param(with_value(["moment"], "sustained", "stare"), id="unknown-sustained"),
    pytest.param(with_value([], "mark_structure", "beside"), id="unknown-mark-structure"),
    pytest.param(with_value([], "mark_structure", "Apart"), id="mark-structure-not-as-written"),
    pytest.param(with_value([], "mark_structure", ""), id="blank-mark-structure"),
])
def test_a_moment_not_in_the_form_gets_no_offer_is_never_shown_to_the_model_and_is_still_written(session_folder,
                                                                                                 fake_model, moment):
    client = begin_proactive(session_folder, fake_model)
    fake_model.script()

    response = client.post("/moment", json=moment)

    assert response.status_code == 422
    body = response.json()
    assert body["moment"] == "H1"
    assert body["card"] is None
    assert body["reason"] == "invalid_trigger"
    assert body["error"].startswith("The request isn't in the request's form: ")
    [line] = triggers_jsonl(session_folder)
    assert line["trigger"] == moment
    assert line["reason"] == "invalid_trigger"
    assert fake_model.requests == []


def test_a_body_that_isnt_json_gets_no_offer_and_is_still_written(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)

    response = client.post("/moment", content=b"{not json", headers={"Content-Type": "application/json"})

    assert response.status_code == 422
    assert response.json()["moment"] is None
    assert triggers_jsonl(session_folder)[0]["trigger"] == "{not json"


# ---- Beside the other conditions ----

def test_a_moment_before_any_health_check_is_refused():
    response = TestClient(create_app()).post("/moment", json=PAUSE)

    assert response.status_code == 409
    assert response.json() == {"error": "The sidecar has no session: Unity's health check starts one."}


def test_a_breakpoints_trigger_is_not_answered_and_written_nowhere(session_folder, fake_model):
    client = begin_proactive(session_folder, fake_model)

    response = client.post("/trigger", json={"breakpoint": {"id": "B1"}})

    assert response.status_code == 404
    assert not (session_folder / "triggers.jsonl").exists()
    assert fake_model.requests == []


def test_health_under_proactive_answers_with_the_model_it_calls(session_folder, fake_model):
    client = TestClient(create_app(ModelSettings(base_url=fake_model.url, model="fake/vlm")))

    response = client.post("/health", json={"session_folder": str(session_folder), "condition": "proactive"})

    assert response.status_code == 200
    assert response.json()["condition"] == "proactive"
    assert response.json()["model"]["model"] == "fake/vlm"


def test_health_under_proactive_refuses_the_session_when_the_model_server_cant_be_reached(tmp_path):
    client = TestClient(create_app(ModelSettings(base_url="http://127.0.0.1:9/v1", model="fake/vlm")))

    response = client.post("/health", json={"session_folder": str(tmp_path), "condition": "proactive"})

    assert response.status_code == 503
    assert response.json()["error"].startswith("The model server at http://127.0.0.1:9/v1 can't be reached (")


# ---- What the model is sent ----

def sent(session_folder, fake_model, moment=PAUSE):
    """What the model is sent for `moment`, in both its calls, the Observation and the judgement, but for what each
    adds last: the system message, and the User's message's parts."""
    client = begin_proactive(session_folder, fake_model)
    fake_model.script(*observed(answer(SILENT)))
    client.post("/moment", json=moment)
    [system, user] = moment_prompt_sent(fake_model)
    assert (system["role"], user["role"]) == ("system", "user")
    return system["content"], user["content"]


def text_of(parts):
    return "\n".join(part["text"] for part in parts if part["type"] == "text")


def test_the_model_is_asked_for_one_sample_with_thinking_off_in_the_judges_response_form(session_folder, fake_model):
    sent(session_folder, fake_model)

    [_, request] = fake_model.requests
    assert request["n"] == 1
    assert request["chat_template_kwargs"] == {"enable_thinking": False}
    response_format = request["response_format"]
    assert response_format["type"] == "json_schema"
    schema = response_format["json_schema"]["schema"]
    assert list(schema["properties"]) == ["focus", "intent", "why", "offer"]
    assert schema["required"] == ["focus", "intent", "why", "offer"]
    assert schema["additionalProperties"] is False


def test_what_stays_the_same_all_session_comes_first_with_the_analysis_goal_in_the_space_description(session_folder,
                                                                                                     fake_model):
    system, user = sent(session_folder, fake_model)

    rules, space = system.split("\n\nSpace description\n")
    goal = "Analysis Goal, what a researcher told the User to look for: " + PAUSE["space"]["analysis_goal"]
    assert goal in space.splitlines()
    assert "C2 `02-sepal-width-bars.json`: 150 bar Marks" in space
    assert goal not in text_of(user)
    # Saying what task the User seems to be after is allowed (ADR 0008) without the prompt spelling it out: spelling it
    # out left the model silent more often where an offer was wanted (ADR 0009).
    assert ("never say the User is pursuing it or has met it. Say what seems to be happening from what the User did, "
            "never in the goal's words.") in rules


def test_a_space_with_no_analysis_goal_tells_the_model_of_none(session_folder, fake_model):
    system, user = sent(session_folder, fake_model, with_value(["space"], "analysis_goal", None))

    space = system.split("\n\nSpace description\n")[1]
    assert "Analysis Goal" not in space
    assert "Analysis Goal" not in text_of(user)


def test_the_answer_asks_first_which_marks_on_the_faced_chart_the_users_tooltip_showed(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    answer = system.split("\n\nAnswer with")[1].split("\n\nSpace description\n")[0]
    focus = ("focus (logged, never shown), which Marks on the Chart the User faces their tooltip showed, by the values "
             "of the fields that place them. If it showed none, say so.")
    intent = "intent, the analytical task you infer they are after, naming its fields (logged, never shown)"
    assert focus in answer and intent in answer
    assert answer.index(focus) < answer.index(intent)
    assert "guess at what the User is doing" not in system


def examples_of(system):
    return system.split("Examples, on the Charts and fields of this Space")[1].split("\n\nAnswer with")[0]


def example_answers(system):
    return [json.loads(line) for line in examples_of(system).splitlines() if line.startswith("{")]


@pytest.mark.parametrize("behaviour, help_offered", [
    pytest.param("hesitat", "compare SepalWidthCm across Species", id="row-4-hesitant-next-mark"),
    pytest.param("sweeps", "check how PetalWidthCm changes with PetalLengthCm", id="row-5-browsing-without-acting"),
    pytest.param("back and forth", "compare how SepalLengthCm is spread", id="row-6-comparing-slowly"),
])
def test_the_few_shot_examples_are_headset_versions_of_the_papers_exploration_patterns(session_folder, fake_model,
                                                                                       behaviour, help_offered):
    system, _ = sent(session_folder, fake_model)

    paragraph = next(p for p in examples_of(system).split("\n\n") if behaviour in p)
    assert help_offered in paragraph
    assert '"offer": {"card_text": "It seems as if' in paragraph


# A Space other than the golden moments' Iris, so the examples are seen to follow the Space they are sent with.
CARS = {
    "dataset": "cars", "identifier_fields": ["Name"],
    "fields": [{"field": "Horsepower", "types": ["quantitative"]},
               {"field": "Miles_per_Gallon", "types": ["quantitative"]},
               {"field": "Origin", "types": ["nominal"]}, {"field": "Name", "types": ["nominal"]}],
    "charts": [
        {"tag": "C1", "spec": "01-mpg-bars.json", "mark": "bar", "marks": 9, "encoding": [
            {"channel": "x", "field": "Name", "type": "nominal"},
            {"channel": "height", "field": "Miles_per_Gallon", "type": "quantitative"},
            {"channel": "color", "field": "Origin", "type": "nominal"}]},
        {"tag": "C2", "spec": "02-power-scatter.json", "mark": "sphere", "marks": 9, "encoding": [
            {"channel": "x", "field": "Horsepower", "type": "quantitative"},
            {"channel": "y", "field": "Miles_per_Gallon", "type": "quantitative"},
            {"channel": "color", "field": "Origin", "type": "nominal"}]},
    ],
}


def on_space(**space):
    moment = copy.deepcopy(PAUSE)
    moment["space"].update(copy.deepcopy(space))
    return moment


def test_the_few_shot_examples_use_the_charts_and_fields_of_the_space_they_are_sent_with(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model, on_space(**CARS))

    examples = examples_of(system)
    assert "<u>compare Miles_per_Gallon across Origin</u> on this Chart?" in examples
    assert "<u>check how Miles_per_Gallon changes with Horsepower</u> here?" in examples
    assert ("this Chart to the bars of Miles_per_Gallon, coloured by Origin. Would you like me to <u>compare Origin on "
            "Miles_per_Gallon</u> in both?") in examples
    assert "the spheres of Miles_per_Gallon against Horsepower, coloured by Origin" in examples
    assert not any(other in examples for other in ["Sepal", "Petal", "Species", "Weight", "Price", "Region"])


def test_each_few_shot_examples_focus_names_the_marks_the_tooltip_showed_on_the_charts_of_the_space(session_folder,
                                                                                                    fake_model):
    system, _ = sent(session_folder, fake_model, on_space(**CARS))

    bars = "the bars of Miles_per_Gallon, coloured by Origin"
    spheres = "the spheres of Miles_per_Gallon against Horsepower, coloured by Origin"
    assert [answer["focus"] for answer in example_answers(system)] == [
        "Marks of different Origin read on " + bars + ".",
        "The Marks its Skims show on " + spheres + ", from the lowest to the highest Horsepower and Miles_per_Gallon "
        "they list.",
        "No Marks shown on " + spheres + " since they came back to it.",
        "The Marks of the rows read on " + bars + ".",
        "No Marks shown on " + spheres + " yet.",
    ]


def test_the_sweeping_examples_focus_gives_away_neither_cluster_cases_reference_region(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    paragraph = next(p for p in examples_of(system).split("\n\n") if "sweeps" in p)
    focus = json.loads(paragraph.splitlines()[-1])["focus"]
    words = normalised(focus)
    assert not re.search(r"\d", focus), focus
    # "From the lowest to the highest" bounds the Marks by the values their Skims list, which places no group of them.
    assert re.findall(r"\b(?:" + LOW + "|" + HIGH + r")\b", words) == ["lowest", "highest"], focus
    assert not re.search(r"\b(?:lower|bottom|upper|top)[\s-]*(?:left|right)|\borigin\b", words), focus
    assert not any(identifies(words) for identifies in CLUSTER_RULES.values()), focus


def test_no_few_shot_example_names_a_field_the_space_lacks_or_a_chart_by_spec_file_or_tag(session_folder,
                                                                                          fake_model):
    for moment in (PAUSE, on_space(**CARS)):
        fake_model.requests.clear()
        system, _ = sent(session_folder, fake_model, moment)

        space = moment["space"]
        fields = [f["field"] for f in space["fields"] if f["field"] not in space["identifier_fields"]]
        for answer in example_answers(system):
            assert any(f in answer["intent"] for f in fields), answer
            if answer["offer"] is not None:
                text = answer["offer"]["card_text"]
                assert any(f in text for f in fields), answer
                assert not any(c["spec"] in text or c["tag"] in text for c in space["charts"]), answer
                assert not any(i in text for i in space["identifier_fields"]), answer


def test_a_space_with_no_groups_or_shared_fields_still_gets_the_examples_it_can_show(session_folder, fake_model):
    bars = {"tag": "C1", "spec": "01-bars.json", "mark": "bar", "marks": 9,
            "encoding": [{"channel": "height", "field": "Price", "type": "quantitative"}]}
    system, _ = sent(session_folder, fake_model, on_space(
        dataset="shop", identifier_fields=[], fields=[{"field": "Price", "types": ["quantitative"]}], charts=[bars]))

    answers = example_answers(system)
    assert [a["offer"] for a in answers] == [None, None]
    assert "the bars of Price" in examples_of(system)


# ---- The contrastive few-shot examples, with the Pace Facts setting (#157) ----

def paced_examples(tmp_path, fake_model, moment=PAUSE):
    """Each few-shot example in the system message both calls were sent with the Pace Facts setting on, as
    `(situation, Pace Facts, answer)`."""
    observing, judging = both_calls(tmp_path, fake_model, "paced", moment, give_pace_facts=True)
    system = observing["messages"][0]["content"]
    assert judging["messages"][0]["content"] == system
    examples = []
    for paragraph in examples_of(system).split("\n\n")[1:]:
        situation, *facts, said = paragraph.splitlines()
        examples.append((situation, "\n".join(facts), json.loads(said)))
    return examples


def read_new(dwells, gaps, since):
    """The Pace Facts' lines of a Chart Visit going on, after its own ID, whose `dwells` Dwells each read a new row."""
    return [str(dwells) + " Dwells on " + str(dwells) + " rows, " + str(dwells) + " new and 0 read before this Chart "
            "Visit. Rows are counted in the Dwells shown.",
            "Gaps between Dwells in this Chart Visit: " + gaps + "; Dwells typically 1 s. " + since + " s since the "
            "last Dwell ended.",
            "The User came back to this Chart 0 times without reading a new row."]


# Each example's Pace Facts, worked out by hand from the Attention History it describes, its Dwells of 1 s: the
# hesitating example and its silent partner read six new rows, the first half a second apart, then stopping longer and
# longer, the second half a second apart throughout, then each stops 6 s; the sweeping example and its partner read
# five, half a second apart, the first with one long gap; so each Steady partner's typical gap is half its typical
# Dwell, well clear of Slow (#160); the turning example has just come back to the Chart it faces, read in no earlier
# Chart Visit, and the looking-over example has just reached its Chart for the first time.
PACED_EXAMPLES_FACTS = [
    ("V1, the Chart Visit going on: ", read_new(6, "typically 0.5 s, the longest 3 s", "6") + ["Pace: Slowing."]),
    ("V1, the Chart Visit going on: ", read_new(6, "typically 0.5 s, the longest 0.5 s", "6") + ["Pace: Steady."]),
    ("V3, the Chart Visit going on: ", read_new(5, "typically 0.5 s, the longest 7 s", "5") + ["Pace: Uneven."]),
    ("V3, the Chart Visit going on: ", read_new(5, "typically 0.5 s, the longest 0.5 s", "5") + ["Pace: Steady."]),
    ("V6, the Chart Visit going on: ", ["the User has read no rows in it yet, 3 s since it started.",
                                        "The User came back to this Chart 1 time without reading a new row."]),
    ("V5, the Chart Visit going on: ", ["the User has read no rows in it yet, 2 s since it started."]),
]


def test_with_the_setting_on_the_hesitating_and_sweeping_examples_have_silent_partners_differing_in_pace_alone(
        tmp_path, fake_model):
    examples = paced_examples(tmp_path, fake_model)

    assert [facts for _, facts, _ in examples] == [
        PACE_FACTS_HEADING + "\n" + visit + "\n".join(lines) for visit, lines in PACED_EXAMPLES_FACTS]
    assert ["offer" if answer["offer"] else "silent" for _, _, answer in examples] == [
        "offer", "silent", "offer", "silent", "offer", "silent"]
    (hesitating, steady, sweeping, reading_across) = examples[:4]
    # Each pair shares its situation, so its Chart and groups, and the Marks its focus names.
    assert hesitating[0] == steady[0] and "Marks of different Species" in hesitating[0]
    assert hesitating[2]["focus"] == steady[2]["focus"] == ("Marks of different Species read on the bars of "
                                                           "SepalWidthCm, coloured by Species.")
    assert sweeping[0] == reading_across[0]
    assert "compare SepalWidthCm across Species" in hesitating[2]["offer"]["card_text"]
    assert "check how PetalWidthCm changes with PetalLengthCm" in sweeping[2]["offer"]["card_text"]
    assert "back and forth" in examples[4][0] and "haven't read yet" in examples[5][0]
    assert not any("steady Dwells" in situation for situation, _, _ in examples)


def test_with_the_setting_on_each_examples_why_names_its_pace_never_the_groups(tmp_path, fake_model):
    for _, facts, answer in paced_examples(tmp_path, fake_model):
        last = facts.splitlines()[-1]
        named = (last[len("Pace: "):-1] if last.startswith("Pace: ") else
                 "came back to this Chart without reading a new row" if last.startswith("The User came back") else
                 "read no rows")
        assert named in answer["why"], answer
        assert "Species" not in answer["why"] and "group" not in answer["why"], answer


def test_with_the_setting_on_a_space_with_no_groups_leaves_out_the_hesitating_pair_whole(tmp_path, fake_model):
    scatter = {"tag": "C1", "spec": "01-scatter.json", "mark": "sphere", "marks": 9, "encoding": [
        {"channel": "x", "field": "Horsepower", "type": "quantitative"},
        {"channel": "y", "field": "Miles_per_Gallon", "type": "quantitative"}]}
    moment = on_space(dataset="cars", identifier_fields=[], charts=[scatter],
                      fields=[{"field": "Horsepower", "types": ["quantitative"]},
                              {"field": "Miles_per_Gallon", "types": ["quantitative"]}])

    examples = paced_examples(tmp_path, fake_model, moment)

    assert [facts.splitlines()[-1] for _, facts, _ in examples] == ["Pace: Uneven.", "Pace: Steady.", "".join(
        [PACED_EXAMPLES_FACTS[5][0]] + PACED_EXAMPLES_FACTS[5][1])]
    assert examples[0][0] == examples[1][0]
    assert not any("Marks of different" in situation for situation, _, _ in examples)


def test_with_the_setting_on_the_system_message_is_the_same_for_two_moments_of_one_session(session_folder,
                                                                                           fake_model):
    client = pace_facts_session(session_folder, fake_model)
    fake_model.script(*observed(answer(SILENT)), *observed(answer(SILENT)))

    client.post("/moment", json=PAUSE)
    later = with_attention(RETURNS_DWELLS, RETURNS_VISITS)
    later["moment"]["id"] = "H2"
    client.post("/moment", json=later)

    assert len(fake_model.requests) == 4
    assert len({request["messages"][0]["content"] for request in fake_model.requests}) == 1
    assert "Pace: Slowing." in fake_model.requests[0]["messages"][0]["content"]


# The rules' sentence on what each pace word means, with the setting on (#160).
PACE_WORDS_RULE = ("The Pace Facts end with a pace word, which says how the User has read in the Chart Visit: Steady, "
                   "short even gaps between Dwells, as in reading; Slow, gaps longer than the Dwells themselves, as "
                   "when hesitating over what to read next; Slowing, the last gaps much longer than those before; "
                   "Uneven, a long gap among short ones.")


def test_with_the_setting_on_the_rules_end_with_one_sentence_on_what_each_pace_word_means(tmp_path, fake_model):
    observing, judging = both_calls(tmp_path, fake_model, "paced", give_pace_facts=True)

    for call in (observing, judging):
        rules = call["messages"][0]["content"].split("\n\nExamples, on the Charts")[0]
        assert rules.endswith("\n- " + PACE_WORDS_RULE)


def test_with_the_setting_off_the_system_message_is_exactly_as_before_the_pace_facts(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    # The golden pause's system message as origin/proactive-agent's moment_prompt built it, before #154. When the
    # rules or the examples change on purpose, rebuild it from the setting-off code with build_moment_messages.
    assert system == (Path(__file__).parent / "pause_system_message.txt").read_text(encoding="utf-8")


# ---- The examples setting (#177) ----

# The system messages moment_prompt built before #177, for the Iris Space description and a Space with no grouping
# field (one scatter of two measures), with the Pace Facts off and on, each with its Space.
BEFORE_177 = json.loads((Path(__file__).parent / "system_messages_before_177.json").read_text(encoding="utf-8"))
SPACES_177 = [pytest.param(name, id=name) for name in BEFORE_177]


@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_current_the_system_message_is_byte_for_byte_as_before_the_examples_setting(name, paced):
    before = BEFORE_177[name]

    assert system_message(before["space"], paced, "current") == before["paced" if paced else "unpaced"]


def examples_in(system):
    """Each few-shot example in `system`, as `(situation, Pace Facts or "", answer)`."""
    examples = []
    for paragraph in examples_of(system).split("\n\n")[1:]:
        situation, *facts, said = paragraph.splitlines()
        examples.append((situation, "\n".join(facts), json.loads(said)))
    return examples


def card_reading(answer):
    """The offer Card's reading of the User, its first underlined phrase, or None for a silent answer."""
    return answer["offer"] and re.search(r"<u>(.*?)</u>", answer["offer"]["card_text"]).group(1)


def word_runs(text, n=5):
    """Each run of `n` words in `text`, but for a why's opening "The pace is <word>:", which names a fact."""
    words = re.findall(r"[\w']+", re.sub(r"^The pace is \w+: ", "", text).lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


# Dataset names for the Spaces, enough that each builder is seen under each of its readings.
DATASETS = ["Iris", "cars", "shop", "penguins", "titanic", "wine", "housing", "flights", "weather", "diamonds",
            "mpg", "tips", "planets", "gapminder", "seattle", "stocks"]


def with_dataset(space, dataset):
    return dict(space, dataset=dataset)


@pytest.mark.parametrize("examples", ["reworded", "attended", "attended-turning-contrast"])
@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_reworded_or_attended_no_reading_of_the_user_appears_in_two_examples_or_under_current(name, paced,
                                                                                                   examples):
    space = BEFORE_177[name]["space"]
    today = examples_in(system_message(space, paced, "current"))
    todays_readings = {card_reading(answer) for _, _, answer in today} - {None}

    for dataset in DATASETS:
        built = examples_in(system_message(with_dataset(space, dataset), paced, examples))
        readings = [card_reading(answer) for _, _, answer in built if answer["offer"]]
        assert len(set(readings)) == len(readings) and not todays_readings & set(readings), (dataset, readings)
        whys = [answer["why"] for _, _, answer in built]
        for i, why in enumerate(whys):
            for other in whys[i + 1:]:
                assert not word_runs(why) & word_runs(other), (dataset, why, other)
            assert why not in [answer["why"] for _, _, answer in today], (dataset, why)


@pytest.mark.parametrize("examples", ["reworded", "attended"])
@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_reworded_or_attended_the_message_is_fixed_by_the_spaces_dataset_name_and_differs_between_names(
        name, paced, examples):
    space = BEFORE_177[name]["space"]

    assert system_message(space, paced, examples) == system_message(copy.deepcopy(space), paced, examples)
    assert len({examples_of(system_message(with_dataset(space, d), paced, examples)) for d in DATASETS}) > 1


@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_reworded_the_examples_keep_currents_tasks_pace_facts_and_silent_partners(name, paced):
    space = BEFORE_177[name]["space"]
    today = examples_in(system_message(space, paced, "current"))

    def tasks(examples):
        return [(facts, answer["focus"], answer["intent"], bool(answer["offer"])) for _, facts, answer in examples]

    def partners(examples):
        return [a[0] == b[0] for a, b in zip(examples, examples[1:])]

    for dataset in DATASETS:
        examples = examples_in(system_message(with_dataset(space, dataset), paced, "reworded"))
        assert tasks(examples) == tasks(today)
        # Each paced example and its silent partner still share their situation, differing only in pace.
        assert partners(examples) == partners(today)
        for (_, _, answer), (_, _, was) in zip(examples, today):
            if answer["offer"]:
                # The offer after the reading is `current`'s, citing the same.
                card, before = answer["offer"]["card_text"], was["offer"]["card_text"]
                assert card.split("</u>", 1)[1] == before.split("</u>", 1)[1], card
                assert answer["offer"]["cited_ids"] == was["offer"]["cited_ids"]


@pytest.mark.parametrize("examples", ["current", "reworded", "attended"])
@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_every_number_in_an_example_card_appears_in_that_examples_history(name, paced, examples):
    for dataset in DATASETS:
        for situation, _, answer in examples_in(system_message(
                with_dataset(BEFORE_177[name]["space"], dataset), paced, examples)):
            if answer["offer"]:
                # The situation alone: no number on a Card may come from the Pace Facts.
                history = re.findall(r"\d+(?:\.\d+)?", situation)
                for n in re.findall(r"\d+(?:\.\d+)?", answer["offer"]["card_text"]):
                    assert n in history, (n, answer)


def offered_task(answer):
    """The task an offer Card proposes: its last underlined phrase."""
    return re.findall(r"<u>(.*?)</u>", answer["offer"]["card_text"])[-1]


@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_attended_each_offer_proposes_its_task_on_the_rows_or_marks_of_its_own_history(name, paced):
    space = BEFORE_177[name]["space"]
    fields = [f["field"] for f in space["fields"] if f["field"] not in space["identifier_fields"]]

    for dataset in DATASETS:
        offers = [(situation, answer) for situation, _, answer in
                  examples_in(system_message(with_dataset(space, dataset), paced, "attended")) if answer["offer"]]
        for situation, answer in offers:
            named = re.findall(r"\b(?:\d+ )?(?:rows?|Marks)\b", offered_task(answer))
            assert named and all(n in situation for n in named), (dataset, answer, situation)
            text = answer["offer"]["card_text"]
            assert 1 <= text.count("<u>") == text.count("</u>") <= 3, text
            assert text.count(". ") + text.count("? ") <= 1 and text.endswith(("?", ".")), text
            assert any(f in text for f in fields), text
            assert not any(c["spec"] in text or c["tag"] in text for c in space["charts"]), text
        # The re-reading example, which offers to place the one row read again.
        assert [a for _, a in offers if re.search(r"\bthat row\b", offered_task(a))], (dataset, offers)


@pytest.mark.parametrize("name", SPACES_177)
def test_under_attended_with_the_pace_facts_each_paced_offer_has_a_silent_partner_differing_in_pace_alone(name):
    examples = examples_in(system_message(BEFORE_177[name]["space"], True, "attended"))

    def pace_of(facts):
        return re.search(r"^Pace: (\w+)\.$", facts, re.M)

    paced_offers = [i for i, (_, facts, answer) in enumerate(examples) if answer["offer"] and pace_of(facts)]
    assert paced_offers
    for i in paced_offers:
        (situation, facts, offer), (partner_situation, partner_facts, partner) = examples[i], examples[i + 1]
        assert partner["offer"] is None and partner_situation == situation, (offer, partner)
        assert pace_of(partner_facts).group(1) == "Steady" != pace_of(facts).group(1)
        # Only the pace differs: the same rows read, the same time since the last Dwell.
        assert facts.splitlines()[1] == partner_facts.splitlines()[1]
        assert re.search(r"[\d.]+ s since", facts).group() == re.search(r"[\d.]+ s since", partner_facts).group()
    # The re-reading example's pair, its Dwells on fewer rows than there are Dwells.
    assert [i for i in paced_offers if "6 Dwells on 4 rows" in examples[i][1]], examples


# ---- The diagnostic examples settings (#185) ----

def test_uncounted_takes_counts_off_a_card_and_leaves_digits_in_a_field_name():
    answer = {"offer": {"card_text": "<b>Compare co2 level</b> with pm2.5 on the 6 rows you read, then show those 3 "
                                     "rows", "why": "6 Dwells on 4 rows"}}
    assert uncounted(answer) == {"offer": {"card_text": "<b>Compare co2 level</b> with pm2.5 on the rows you read, "
                                                        "then show those rows", "why": "6 Dwells on 4 rows"}}
    assert uncounted(SILENT) == SILENT


@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_attended_no_counts_the_message_is_attendeds_but_for_digits_on_its_example_cards(name, paced):
    space = BEFORE_177[name]["space"]
    system = system_message(space, paced, "attended-no-counts")

    def without_cards(message):
        return re.sub(r'"card_text": "(?:[^"\\]|\\.)*"', '"card_text": ""', message)
    assert without_cards(system) == without_cards(system_message(space, paced, "attended"))
    examples = examples_in(system)
    cards = [answer["offer"]["card_text"] for _, _, answer in examples if answer["offer"]]
    assert cards and not [card for card in cards if re.search(r"\d", card)], cards
    # Situations and whys keep their numbers, so the numbers rule still holds.
    assert [situation for situation, _, _ in examples if re.search(r"\d", situation)]
    assert system == system_message(copy.deepcopy(space), paced, "attended-no-counts")


@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_attended_no_steady_reread_the_message_is_attendeds_but_for_the_steady_reread_partner(name, paced):
    space = BEFORE_177[name]["space"]
    system, attended = (system_message(space, paced, examples) for examples in ("attended-no-steady-reread",
                                                                                 "attended"))

    def rereading(example):
        return "6 Dwells on 4 rows" in example[1]

    def steady(example):
        return re.search(r"^Pace: Steady\.$", example[1], re.M)
    partners = [e for e in examples_in(attended) if rereading(e) and steady(e) and e[2]["offer"] is None]
    assert len(partners) == (1 if paced else 0)
    blocks = attended.split("\n\n")
    assert system == "\n\n".join(b for b in blocks if not any(b == "\n".join(p[:2] + (json.dumps(p[2]),))
                                                              for p in partners))
    if paced:
        assert [e for e in examples_in(system) if rereading(e) and e[2]["offer"]]
        assert not [e for e in examples_in(system) if rereading(e) and steady(e)]
    assert system == system_message(copy.deepcopy(space), paced, "attended-no-steady-reread")


@pytest.mark.parametrize("paced", [False, True])
@pytest.mark.parametrize("name", SPACES_177)
def test_under_attended_turning_contrast_the_message_is_attendeds_and_one_silent_first_look_after_another_chart(
        name, paced):
    space = BEFORE_177[name]["space"]
    system = system_message(space, paced, "attended-turning-contrast")
    attended = system_message(space, paced, "attended").split("\n\n")
    assert system == system_message(copy.deepcopy(space), paced, "attended-turning-contrast")
    if len(space["charts"]) == 1:
        # Left out with the turning example, as a single Chart has no other to read first.
        assert system.split("\n\n") == attended
        return
    added = [paragraph for paragraph in system.split("\n\n") if paragraph not in attended]
    assert len(added) == 1 and [p for p in system.split("\n\n") if p != added[0]] == attended
    situation, *facts, said = added[0].splitlines()
    answer = json.loads(said)
    assert answer["offer"] is None and re.search(r"\btak(?:ing|en) in\b", answer["why"]), answer
    first, faced = re.search(r"\((V\d+), (V\d+)\)\.", situation).groups()
    assert re.search(r"read 3 rows on .+, then turned once to ", situation) and "never" in situation, situation
    if paced:
        # Its Pace Facts are its own history's: the one Chart Visit to this Chart, no row read, never come back to.
        assert facts[1].startswith(faced + ", the Chart Visit going on: the User has read no rows in it yet, ")
        assert len(facts) == 2, facts
    else:
        assert not facts


def test_offers_name_charts_as_the_user_sees_them_never_by_spec_file(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    rules = system.split("Examples")[0]
    assert 'Call the Chart the User faces "this Chart"' in rules
    assert ('Name another Chart by what it shows, from its Marks and encodings in the Space description, such as "the '
            'spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species"') in rules
    assert "Never name a Chart by its Spec file or its tag" in rules
    assert not any(other in system for other in ["Weight", "Price", "Region"])


def test_the_rules_ask_for_the_papers_wording_in_two_short_sentences_with_key_phrases_underlined(session_folder,
                                                                                               fake_model):
    system, _ = sent(session_folder, fake_model)

    rules = system.split("Examples")[0]
    assert '"It seems as if you are having difficulties..."' in rules
    assert "At most two short sentences: what you think is happening, then what you propose." in rules
    assert "<u>" in rules and "</u>" in rules


def test_every_offer_in_the_few_shot_examples_underlines_its_key_phrases_in_two_sentences(session_folder,
                                                                                          fake_model):
    system, _ = sent(session_folder, fake_model)

    texts = [answer["offer"]["card_text"] for answer in example_answers(system) if answer["offer"] is not None]
    assert len(texts) == 3
    for text in texts:
        assert 1 <= text.count("<u>") == text.count("</u>") <= 3, text
        assert text.count(". ") + text.count("? ") <= 1 and text.endswith(("?", ".")), text


def test_the_few_shot_examples_show_that_staying_silent_is_an_answer(session_folder, fake_model):
    system, _ = sent(session_folder, fake_model)

    assert examples_of(system).count('"offer": null') >= 2


def test_the_prompt_says_the_history_is_the_latest_and_gives_the_totals_of_the_whole(session_folder, fake_model):
    moment = golden_moment("pause-history-capped")
    _, user = sent(session_folder, fake_model, moment)

    text = text_of(user)
    assert "Attention History: the latest Dwells and Chart Visits" in text
    assert moment["space"]["attention_history"]["dwells"][-1]["id"] + " Dwell" in text
    assert "D1 Dwell" not in text, "a Dwell left out by the cap"
    totals = moment["attention_totals"]
    assert ("In the whole session: " + str(totals["dwells"]) + " Dwells on " + str(totals["seen_rows"]) + " rows, " +
            str(totals["chart_visits"]) + " Chart Visits.") in text
    bars = next(c for c in totals["charts"] if c["chart"] == "C2")
    assert ("C2: " + str(bars["chart_visits"]) + " Chart Visits, " + str(bars["dwells"]) + " Dwells on " +
            str(bars["rows"]) + " rows, " + format(bars["dwell_seconds"], "g") + " s of Dwells.") in text


def test_a_chart_visit_still_going_on_is_shown_with_its_viewpoint_and_skims_so_far(session_folder, fake_model):
    _, user = sent(session_folder, fake_model, golden_moment("pause-after-skims"))

    # Each Skim shows its Chart's position fields only: Bars's x is the Identifier Field Id, and its colour Species.
    assert ("V1 Chart Visit from t=1 s facing C2 `02-sepal-width-bars.json`, going on. Seen from azimuth 11.889 to "
            "11.889 degrees (mean 11.889), elevation 5.881, 1.952 m away, nearest its front (13.245 degrees off). "
            "Skimmed: row 5 on C2 (SepalWidthCm 3.5; 2 hovers, 0.5 s); row 6 on C2 (SepalWidthCm 3.6; 1 hover, 0.2 s).") \
        in text_of(user).splitlines()


def skimmed(skim):
    """The golden moment after skims, with `skim` skimmed too, in the Chart Visit still going on, facing Bars."""
    moment = golden_moment("pause-after-skims")
    moment["space"]["attention_history"]["chart_visits"][-1]["skims"].append(skim)
    return moment


def skimmed_line(session_folder, fake_model, moment):
    _, user = sent(session_folder, fake_model, moment)
    return next(line for line in text_of(user).splitlines() if "Skimmed: " in line)


IRIS_ROW = {"Id": "18", "SepalLengthCm": "5.1", "SepalWidthCm": "3.5", "PetalLengthCm": "1.4", "PetalWidthCm": "0.3",
            "Species": "Iris-setosa"}


def test_a_skim_on_a_chart_whose_x_is_an_identifier_field_shows_only_its_other_position_field(session_folder,
                                                                                              fake_model):
    line = skimmed_line(session_folder, fake_model, skimmed(
        {"chart": "02-sepal-width-bars.json", "row_index": 17, "row": IRIS_ROW, "hovers": 1, "seconds": 0.1}))

    assert "row 17 on C2 (SepalWidthCm 3.5; 1 hover, 0.1 s)" in line
    assert "Id 18" not in line


def test_a_skim_on_a_chart_coloured_by_a_field_doesnt_show_that_field_and_uses_its_own_charts_fields(session_folder,
                                                                                                    fake_model):
    # On Petals, though the User faces Bars: its x, y and z, in encoding order, and not Species, its colour.
    line = skimmed_line(session_folder, fake_model, skimmed(
        {"chart": "01-petals-sepals-3d.json", "row_index": 17, "row": IRIS_ROW, "hovers": 3, "seconds": 0.4}))

    assert "row 17 on C1 (PetalLengthCm 1.4, PetalWidthCm 0.3, SepalLengthCm 5.1; 3 hovers, 0.4 s)" in line
    assert "Species" not in line and "setosa" not in line


def test_a_skim_on_a_chart_with_no_position_field_but_identifiers_shows_no_values(session_folder, fake_model):
    moment = golden_moment("pause-after-skims")
    bars = next(c for c in moment["space"]["charts"] if c["tag"] == "C2")
    bars["encoding"] = [e for e in bars["encoding"] if e["field"] != "SepalWidthCm"]

    line = skimmed_line(session_folder, fake_model, moment)

    assert "Skimmed: row 5 on C2 (2 hovers, 0.5 s); row 6 on C2 (1 hover, 0.2 s)." in line


def test_skims_are_never_called_read_and_count_toward_no_seen_rows(session_folder, fake_model):
    moment = golden_moment("pause-after-skims")
    _, user = sent(session_folder, fake_model, moment)

    assert moment["attention_totals"]["seen_rows"] == 0
    assert "In the whole session: 0 Dwells on 0 rows" in text_of(user)
    assert "read" not in skimmed_line(session_folder, fake_model, moment)


def test_a_chart_visit_going_on_with_no_viewpoint_or_skims_yet_says_only_that_it_goes_on(session_folder, fake_model):
    _, user = sent(session_folder, fake_model)

    assert "V1 Chart Visit from t=1 s facing C2 `02-sepal-width-bars.json`, going on." in text_of(user).splitlines()


def test_the_prompt_lists_the_cards_already_shown(session_folder, fake_model):
    moment = golden_moment("returned-to-chart")
    assert moment["previous_cards"], "the golden moment has a Card already shown"
    _, user = sent(session_folder, fake_model, moment)

    card = moment["previous_cards"][0]
    assert card["moment"] + " at t=" + format(card["session_time"], "g") + " s: " + card["card_text"] in text_of(user)


def test_with_no_cards_shown_the_prompt_says_so(session_folder, fake_model):
    _, user = sent(session_folder, fake_model)

    assert "Cards already shown: none." in text_of(user)


def test_the_view_is_shown_as_its_capture_with_its_label_then_the_moment_last(session_folder, fake_model):
    (session_folder / "captures").mkdir()
    jpeg = b"\xff\xd8the view\xff\xd9"
    (session_folder / "captures" / "H1.jpg").write_bytes(jpeg)

    _, user = sent(session_folder, fake_model)

    images = [i for i, part in enumerate(user) if part["type"] == "image_url"]
    assert len(images) == 1
    assert user[images[0]]["image_url"]["url"] == "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    label = user[images[0] - 1]["text"]
    assert label.startswith("Now, at H1: the User's view. In view: C2. Facing: C2.")
    assert user[-1]["text"].startswith("Help-Needed Moment H1 at t=7 s:")


def test_the_faced_charts_projections_are_shown_each_with_its_label_after_the_view_then_the_moment_last(session_folder,
                                                                                                        fake_model):
    (session_folder / "captures").mkdir()
    (session_folder / "captures" / "H1.jpg").write_bytes(b"\xff\xd8the view\xff\xd9")
    (session_folder / "projections").mkdir()
    front = b"\xff\xd8the front\xff\xd9"
    side = b"\xff\xd8the side\xff\xd9"
    (session_folder / "projections" / "C2-front.jpg").write_bytes(front)
    (session_folder / "projections" / "C2-side.jpg").write_bytes(side)

    _, user = sent(session_folder, fake_model)

    images = [i for i, part in enumerate(user) if part["type"] == "image_url"]
    assert len(images) == 3
    assert user[images[1]]["image_url"]["url"] == "data:image/jpeg;base64," + base64.b64encode(front).decode("ascii")
    assert user[images[2]]["image_url"]["url"] == "data:image/jpeg;base64," + base64.b64encode(side).decode("ascii")
    assert user[images[1] - 1]["text"].startswith("Chart Projection of C2 from the front")
    assert user[images[2] - 1]["text"].startswith("Chart Projection of C2 from the side")
    assert "The User doesn't see this image" in user[images[2] - 1]["text"]
    assert images[0] < images[1] < images[2]
    assert user[-1]["text"].startswith("Help-Needed Moment H1 at t=7 s:")


def test_a_capture_that_isnt_on_disk_is_labelled_as_missing_and_the_model_is_still_asked(session_folder, fake_model):
    _, user = sent(session_folder, fake_model)

    assert not any(part["type"] == "image_url" for part in user)
    assert "no capture (captures/H1.jpg isn't there)" in text_of(user)
    assert "no capture (projections/C2-front.jpg isn't there)" in text_of(user)
    assert "no capture (projections/C2-side.jpg isn't there)" in text_of(user)


@pytest.mark.parametrize("name, described", [
    pytest.param("pause", "The User has done nothing since t=4 s", id="pause"),
    pytest.param("pause-sustained-hover", "held the ray on row 7 since t=3 s", id="sustained-hover"),
    pytest.param("returned-to-chart", "came back to C2 (V3), with no new rows read since V1", id="returned"),
    pytest.param("reread-row", "read row 7 again (D2), with no new rows read since D1", id="reread"),
])
def test_the_prompt_ends_by_saying_what_the_moment_was(session_folder, fake_model, name, described):
    moment = golden_moment(name)
    _, user = sent(session_folder, fake_model, moment)

    assert described in user[-1]["text"]
