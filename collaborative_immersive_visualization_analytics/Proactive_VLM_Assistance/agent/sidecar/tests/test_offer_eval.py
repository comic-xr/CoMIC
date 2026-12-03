"""The offer eval: labelled Help-Needed Moments replayed through the sidecar under `proactive`, each sampled several
times, measuring how often an offer reaches the User, how often the model stays silent and how often a check stops its
offer. Here it is driven against the fake model server, with scripted answers, and, only when OFFER_EVAL is set,
against the running model server (README, "Sidecar tests")."""

import base64
import copy
import csv
import json
import os
import re
import struct
from dataclasses import replace
from fractions import Fraction
from html import escape
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.model import ModelSettings, unreachable
from sidecar.moment import MomentRequest
from sidecar.moment_prompt import DIAGNOSTIC_SETTINGS, IMAGE_SETS, MOMENT_LEDGER, STRUCTURE_FACTS
from sidecar.prompt import skim_position_values

from .answers import OBSERVATION, OFFER, SILENT, observed, offering
from .case_folders import write_cluster_case, write_pair_member, write_plain_case
from .conftest import BEFORE_206, golden_moment
from .decision_rule import (ATTENDED_PASSES, NEITHER_PASSES, WORDING_NOT_TASKS, ExamplesMeasures, Replication,
                            decide_examples)
from .decision_rule import CONFIRMED, NOT_CONFIRMED, CaseLevel, CaseOutcomes, read_ablations
from .decision_rule import ROW_FINDINGS_FAIL, ROW_FINDINGS_PASS, FindingMeasures, FindingVerdict
from .decision_rule import (OTHER_CHART_CASES, AgainstA, FactMeasures, FactVerdict, PaceMeasures, decide_against_a,
                            decide_fact,
                            case_level_p, decide_pace, diagnose, not_covered)
from .fake_model import Scripted, answer
from .intent_match import CLUSTER_RULES, HEATMAP, SCATTER
from . import decision_rule, offer_eval
from .offer_eval import (ARMS, CASES_FOLDER, FOCUS_LABELS_FILE, HOW_TO_RUN, REPO, RESULTS_FOLDER,
                         STRUCTURE_LABELS_FILE, Case, Tally, labelled_structures, read_structure_labels,
                         by_cluster_case, carry_rate, cluster_focus_match, cluster_intent_match,
                         cluster_observation_match, column_name_match, column_name_match_by_case, extra_images_verdict,
                         image_set_verdict, keyword_agreement, labelled_focus, live_plan, load_cases, measure,
                         measure_arms, observation_said, read_focus_labels, read_samples, report, run_live,
                         structure_match, structure_match_by_arm, template_like_foci, write_results)
from .offer_eval import (OFFER_STRUCTURE_LABELS_FILE, StructureAware, graded_labelled, labelled_offers,
                         offer_structure_agreement, offer_structure_keyword, read_offer_structure_labels,
                         structure_aware, structure_aware_by_arm)
from .pointing_images import read_png
from .report_html import inline, report_html

# A pause on C2 at 7 s after one Dwell, labelled as needing help, and the offer the sidecar's checks pass (answers.py).
NEEDS_HELP = Case("pause", "offer", "Stopped after one Dwell.", golden_moment("pause"))


def settings(fake_model):
    return ModelSettings(**dict(BEFORE_206, base_url=fake_model.url, model="fake/vlm", timeout_seconds=5))


def test_a_case_whose_every_sample_offers_counts_every_offer_given(fake_model):
    fake_model.script(*observed(*[answer(offering()) for _ in range(3)]))

    measurement = measure(NEEDS_HELP, settings(fake_model), samples=3)

    # Each sample's Observation, then its judgement.
    assert len(fake_model.requests) == 6
    assert (measurement.samples, measurement.offered, measurement.silent) == (3, 3, 0)


def test_the_model_staying_silent_is_told_apart_from_an_offer_a_check_stopped_and_from_a_failed_call(fake_model):
    fake_model.script(*observed(answer(offering()), answer(SILENT), answer(offering(cited=("D99",))),
                                answer(offering(text="It seems as if you have read 9 rows.")), answer(SILENT),
                                Scripted(None, status=500)))

    measurement = measure(NEEDS_HELP, settings(fake_model), samples=6)

    assert (measurement.offered, measurement.silent) == (1, 2)
    assert measurement.stopped == {"unknown_cited_id": 1, "untraced_number": 1}
    assert measurement.no_answer == {"model_error": 1}


# ---- Arms ----

def test_every_case_is_measured_under_every_arm_given_in_runs_of_samples_each(tmp_path, fake_model):
    """Each sample is shown the images its arm's image set names: none under A, the view and the faced Chart's front
    and side under D; and its line in samples.jsonl names its arm and that image set. One at a time, the samples are
    taken in the order queued, which goes from arm to arm sample by sample."""
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(8)]))

    samples = measure_arms([case], settings(fake_model), arms=("A", "D"), runs=2, samples=2)

    assert [(s["case"], s["label"], s["arm"], s["image_set"], s["run"], s["sample"]) for s in samples] == [
        ("c", "offer", "A", "A", 1, 1), ("c", "offer", "D", "D", 1, 1), ("c", "offer", "A", "A", 1, 2),
        ("c", "offer", "D", "D", 1, 2), ("c", "offer", "A", "A", 2, 1), ("c", "offer", "D", "D", 2, 1),
        ("c", "offer", "A", "A", 2, 2), ("c", "offer", "D", "D", 2, 2)]
    assert [s["line"]["image_set"] for s in samples] == ["A", "D", "A", "D", "A", "D", "A", "D"]
    images = [sum(part["type"] == "image_url" for part in request["messages"][1]["content"])
              for request in fake_model.requests]
    # Both of a sample's calls, its Observation and its judgement, are shown the same images.
    assert images == [0, 0, 3, 3, 0, 0, 3, 3, 0, 0, 3, 3, 0, 0, 3, 3]


def test_a_runs_samples_are_queued_interleaved_across_arms_and_cases_so_drift_falls_on_every_arm_alike(tmp_path):
    """Run by run, then sample number by sample number, each case under each arm: however many are in flight at
    once, they're spread across the arms and cases, and a run is done before the next starts."""
    cases = two_cases(tmp_path)

    queue = offer_eval.queued(cases, offer_eval.runnable(["A", "D"]), runs=2, samples=2)

    assert [(q.run, q.sample, q.case.name, q.arm.name) for q in queue] == [
        (run, sample, case, arm) for run in (1, 2) for sample in (1, 2) for case in ("a-first", "b-second")
        for arm in ("A", "D")]


def test_each_case_is_measured_with_the_pace_facts_off_then_on_and_each_sample_records_which(tmp_path, fake_model):
    """The Pace Facts are a model setting, as the Observation's structure question is, so they need no arm of their
    own: under each arm, each case is measured under each setting given, and both of a sample's calls are given the
    Pace Facts only with the setting on (#158)."""
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(4)]))

    samples = measure_arms([case], settings(fake_model), arms=("A", "D"), runs=1, samples=1,
                           give_pace_facts=(False, True))

    assert [(s["arm"], s["give_pace_facts"], s["line"]["give_pace_facts"]) for s in samples] == [
        ("A", False, False), ("A", True, True), ("D", False, False), ("D", True, True)]
    given = [[part.get("text", "") for part in request["messages"][1]["content"]] for request in fake_model.requests]
    for sample, calls in zip(samples, [given[0:2], given[2:4], given[4:6], given[6:8]]):
        facts = sample["line"]["pace_facts"]
        assert (facts is not None) is sample["give_pace_facts"]
        for parts in calls:
            assert any("Pace Facts" in part for part in parts) is sample["give_pace_facts"]
            if facts is not None:
                assert facts in parts


def test_each_sample_records_its_system_messages_tokens_as_the_model_servers_tokenizer_counts_them(tmp_path,
                                                                                                    fake_model):
    """Each system message is counted once, before any sample, by the model server's `/tokenize`, at its root, as the
    tokens it adds to a prompt, its chat template's wrapping included (#163). The fake server counts a message as its
    words and 3 more."""
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(4)]))

    samples = measure_arms([case], settings(fake_model), arms=("A", "D"), runs=1, samples=1,
                           give_pace_facts=(False, True))

    systems = [request["messages"][0]["content"] for request in fake_model.requests[::2]]
    assert [s["system_tokens"] for s in samples] == [len(system.split()) + 3 for system in systems]
    assert samples[0]["system_tokens"] < samples[1]["system_tokens"]
    assert len(fake_model.tokenized) == 4


def test_a_model_server_with_no_tokenizer_leaves_each_samples_system_tokens_none_and_the_run_goes_on(tmp_path,
                                                                                                      fake_model):
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(answer(SILENT), answer(SILENT)))
    fake_model.tokenize_status = 404

    samples = measure_arms([case], settings(fake_model), arms=("A",), runs=1, samples=1,
                           give_pace_facts=(False, True))

    assert [s["system_tokens"] for s in samples] == [None, None]
    text = report(samples)
    assert "| A | 1 | none | none | none | 0/1 (0%) | 0/1 (0%) | 0 | none | none |" in text
    assert TOKENS_UNCOUNTED in text


def test_under_d_obs_each_samples_observation_is_shown_ds_images_and_its_judgement_none(tmp_path, fake_model):
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(2)]))

    samples = measure_arms([case], settings(fake_model), arms=("D-obs",), runs=1, samples=2)

    assert [(s["arm"], s["image_set"], s["line"]["image_set"]) for s in samples] == [("D-obs", "D-obs", "D-obs")] * 2
    images = [sum(part["type"] == "image_url" for part in request["messages"][1]["content"])
              for request in fake_model.requests]
    assert images == [3, 0, 3, 0]


def jpeg_of_size(width, height):
    """The bytes of a JPEG `width` by `height` pixels, as far as its frame header says: all a size is read from."""
    frame = struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", 6) + b"JFIF" + b"\xff\xc0" + frame + b"\xff\xd9"


# The pixel sizes of the pause moment's View Capture and the faced Chart's Chart Projections, as the case saves them.
SIZES = {"captures/H1.jpg": (64, 48), "projections/C2-front.jpg": (40, 30), "projections/C2-side.jpg": (12, 30)}


def case_of_sizes(cases_folder):
    """The pause moment's case, its images JPEGs of SIZES."""
    folder = write_case(cases_folder, "c", "offer", golden_moment("pause"))
    for file, (width, height) in SIZES.items():
        (folder / file).write_bytes(jpeg_of_size(width, height))
    [case] = load_cases(cases_folder)
    return case


def sent_images(request):
    """Each image in a request to the model: its data URL's media type and bytes, after the label before it."""
    parts = request["messages"][1]["content"]
    return [(parts[i - 1]["text"], part["image_url"]["url"].split(";base64,")[0],
             base64.b64decode(part["image_url"]["url"].split(",", 1)[1]))
            for i, part in enumerate(parts) if part["type"] == "image_url"]


def test_d_noise_shows_ds_layout_and_labels_with_each_image_a_uniform_grey_png_of_its_size(tmp_path, fake_model):
    case = case_of_sizes(tmp_path / "cases")
    fake_model.script(*observed(answer(SILENT), answer(SILENT)))

    [d, noise] = measure_arms([case], settings(fake_model), arms=("D", "D-noise"), runs=1, samples=1)

    assert (noise["arm"], noise["image_set"], noise["line"]["image_set"]) == ("D-noise", "D", "D")
    posted, original = noise["line"]["trigger"]["captures"], case.moment["captures"]
    grey = [posted["view"]] + [p["file"] for p in posted["projections"]]
    assert all(file.endswith(".png") for file in grey) and not set(grey) & set(SIZES)
    assert [{k: v for k, v in p.items() if k != "file"} for p in posted["projections"]] == [
        {k: v for k, v in p.items() if k != "file"} for p in original["projections"]]
    assert {k: v for k, v in noise["line"]["trigger"].items() if k != "captures"} == {
        k: v for k, v in case.moment.items() if k != "captures"}
    under_d, under_noise = sent_images(fake_model.requests[1]), sent_images(fake_model.requests[3])
    assert [label for label, _, _ in under_noise] == [label for label, _, _ in under_d]
    assert [kind for _, kind, _ in under_d] == ["data:image/jpeg"] * 3
    assert [kind for _, kind, _ in under_noise] == ["data:image/png"] * 3
    for (_, _, png), size in zip(under_noise, SIZES.values()):
        (tmp_path / "sent.png").write_bytes(png)
        picture = read_png(tmp_path / "sent.png")
        assert (picture.width, picture.height) == size
        assert len({picture.at(x, y) for x in range(picture.width) for y in range(picture.height)}) == 1
    # The Observation's call is shown the same grey images.
    assert sent_images(fake_model.requests[2]) == under_noise


def test_o_posts_the_cases_mark_structure_o_flip_its_opposite_and_neither_adds_anything_to_a_case_with_none(
        tmp_path, fake_model):
    """The oracle arms (#146) run image set A, text only, each adding the case's Mark structure to the posted request:
    as the case writer recorded it under O, flipped under O-flip; a case with none is posted as it is, as under A. Each
    sample in samples.jsonl records the Mark structure it was given, null when none."""
    write_pair_member(tmp_path, "swept-apart", "apart")
    write_pair_member(tmp_path, "swept-among", "among")
    write_case(tmp_path, "steady-reading", "silent", golden_moment("pause"))
    cases = load_cases(tmp_path)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(6)]))

    samples = measure_arms(cases, settings(fake_model), arms=("O", "O-flip"), runs=1, samples=1,
                           samples_file=tmp_path / "samples.jsonl")

    given = {"O": {"swept-apart": "apart", "swept-among": "among", "steady-reading": None},
             "O-flip": {"swept-apart": "among", "swept-among": "apart", "steady-reading": None}}
    assert [(s["arm"], s["image_set"], s["case"], s["mark_structure"]) for s in samples] == [
        (arm, "A", case.name, given[arm][case.name]) for case in cases for arm in ("O", "O-flip")]
    for sample, case in zip(samples, [case for case in cases for _ in ("O", "O-flip")]):
        posted = dict(sample["line"]["trigger"])
        assert posted.pop("mark_structure", None) == sample["mark_structure"]
        assert posted == case.moment
        assert sample["line"]["mark_structure"] == sample["mark_structure"]
    assert [json.loads(line)["mark_structure"] for line in
            (tmp_path / "samples.jsonl").read_text(encoding="utf-8").splitlines()] == [s["mark_structure"]
                                                                                       for s in samples]
    images = [sum(part["type"] == "image_url" for part in request["messages"][1]["content"])
              for request in fake_model.requests]
    assert images == [0] * 12


def test_preparing_an_arm_never_changes_the_cases_own_files(tmp_path, fake_model):
    case = case_of_sizes(tmp_path / "cases")
    before = {p: p.read_bytes() for p in case.folder.rglob("*") if p.is_file()}
    fake_model.script(*observed(answer(SILENT), answer(SILENT)))

    measure_arms([case], settings(fake_model), arms=("D-noise", "A"), runs=1, samples=1)

    assert {p: p.read_bytes() for p in case.folder.rglob("*") if p.is_file()} == before
    assert load_cases(tmp_path / "cases")[0].moment == golden_moment("pause")


# ---- The report, from fixed samples ----

def fixed(case, label, image_set, run, outcome, prompt_tokens, latency, sample=1, intent=None, expected_fields=(),
          focus=None, observation=None, arm=None, observation_tokens=None, observation_latency=1.0, pair=None,
          expected_structure=None, give_pace_facts=None):
    """A line of samples.jsonl as a live run writes it, under `arm`, by default the arm of the image set's name, and,
    unless `give_pace_facts` is None, as from before the Pace Facts, with the Pace Facts on or off, with
    what the report reads of its `triggers.jsonl` line: an offer that reached the User (`offer`), the model silent
    (`silent`), an offer a check stopped (`stopped: <reason>`) or no judgement (its reason), the judgement's prompt
    tokens, None for a call that failed, the model's latency, its Observation, its `focus` and its `intent`; and the
    fields the case's `case.json` expects its intent to name. A sample with an Observation, or with none to give
    (`no_observation`), logs the Observation's call, with its prompt tokens and latency, as in a run with the
    Observation on; any other logs none, as in a run with it off. With no Observation to give, there was no judgement
    call. A minimal pair's member's sample also names its `pair` and `expected_structure`."""
    observed = observation is not None or outcome == "no_observation"
    observation_usage = None if observation_tokens is None else {
        "prompt_tokens": observation_tokens, "completion_tokens": 200, "total_tokens": observation_tokens + 200}
    line = {"moment": "H1", "image_set": image_set, "trigger": {"moment": {"id": "H1", "kind": "pause"}},
            "observation": observation,
            "observation_call": {"finish_reason": "stop", "usage": observation_usage,
                                 "model_latency": observation_latency, "error": None}
            if observed else None, "raw_output": None, "finish_reason": "stop", "model_latency": latency,
            "error": None, "why": None,
            "usage": None if prompt_tokens is None else {"prompt_tokens": prompt_tokens, "completion_tokens": 80,
                                                         "total_tokens": prompt_tokens + 80},
            "checks": [], "card": None, "reason": None, "focus": focus, "intent": intent}
    if outcome == "offer":
        line.update(raw_output=json.dumps(offering()), card=OFFER)
    elif outcome == "silent":
        line.update(raw_output=json.dumps(SILENT), why=SILENT["why"], reason="model_silent")
    elif outcome.startswith("stopped: "):
        reason = outcome[len("stopped: "):]
        line.update(raw_output=json.dumps(offering()), reason=reason,
                    checks=[{"check": "numbers_traced", "error": "The offer says 9, which no row read gives."}])
    elif outcome == "no_observation":
        line.update(finish_reason=None, model_latency=None, usage=None, error="The Observation was blank.",
                    reason=outcome)
    else:
        line.update(finish_reason=None, error="The model server took longer than 30 s.", reason=outcome)
    sampled = {"case": case, "label": label, "arm": arm or image_set, "image_set": image_set, "run": run,
               "sample": sample, "expected_fields": list(expected_fields), "line": line}
    if pair is not None:
        sampled.update(pair=pair, expected_structure=expected_structure)
    if give_pace_facts is not None:
        sampled["give_pace_facts"] = line["give_pace_facts"] = give_pace_facts
    return sampled


# Two runs of one sample each, of a case labelled `offer` and one labelled `silent`, under image sets A and D.
FIXED = [
    fixed("pause", "offer", "A", 1, "offer", 2000, 1.0),
    fixed("just-started", "silent", "A", 1, "silent", 1800, 0.9),
    fixed("pause", "offer", "D", 1, "offer", 8000, 2.0),
    fixed("just-started", "silent", "D", 1, "offer", 7600, 2.5),
    fixed("pause", "offer", "A", 2, "stopped: untraced_number", 2200, 1.4),
    fixed("just-started", "silent", "A", 2, "model_timeout", None, 30.0),
    fixed("pause", "offer", "D", 2, "offer", 8400, 3.0),
    fixed("just-started", "silent", "D", 2, "silent", 7800, 2.7),
]


def block(*lines):
    return "\n".join(lines)


def test_the_report_gives_each_arms_offer_rate_per_label_and_median_prompt_tokens_and_model_latency_per_moment():
    """The medians are over the samples that have them: a call that failed reports no tokens, but took its time. Each
    offer rate, a guardrail of #126's rule, has beside it how far it is from A's, with the case-level p."""
    assert block(
        "| Arm | Images | Samples | Offer reached the User, `offer` | Against A | Offer reached the User, `silent` | "
        "Against A | Median prompt tokens per moment | Median model latency per moment, at concurrency 1 | "
        "Model calls timed out | Cluster focus match | Cluster intent match, for reference | "
        "Cluster Observation match, for reference | Column-name match, `offer` |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        "| A | none (text only) | 4 | 1/2 (50%) | baseline | 0/2 (0%) | baseline | 2,000 | 1.20 s | 1/4 (25%) | none "
        "| none | none | none |",
        "| D | View Capture + the faced Chart's front and side | 4 | 2/2 (100%) | 50 points above, p = 1.000 over 1 "
        "case | 1/2 (50%) | 50 points above, p = 1.000 over 1 case | 7,900 | 2.60 s | 0/4 (0%) | none | none | none "
        "| none |",
    ) in report(FIXED)


def test_without_a_the_arm_tables_offer_rates_arent_compared():
    [_, _, d] = arm_table_rows(report([s for s in FIXED if s["image_set"] == "D"]))

    assert d.startswith("| D | View Capture + the faced Chart's front and side | 4 | 2/2 (100%) | not compared | "
                        "1/2 (50%) | not compared | ")


def arm_rows(text):
    """The report's first table, per arm, as cells, with its heading."""
    rows = arm_table_rows(text)
    return [row.strip("| ").split(" | ") for row in rows[:1] + rows[2:]]


def test_a_moments_prompt_tokens_and_model_latency_are_its_observations_and_its_judgements_together():
    """A moment whose Observation came to nothing had no judgement call, so costs the Observation's alone; one whose
    judgement's call failed has no tokens to count, but took its time."""
    samples = [
        fixed("pause", "offer", "D-obs", 1, "silent", 2000, 1.0, observation="Read 3.", observation_tokens=6000,
              observation_latency=2.0),
        fixed("pause", "offer", "D-obs", 1, "offer", 2200, 1.5, sample=2, observation="Read 3.",
              observation_tokens=6100, observation_latency=2.5),
        fixed("pause", "offer", "D-obs", 1, "no_observation", None, None, sample=3, observation_tokens=5000,
              observation_latency=3.0),
        fixed("pause", "offer", "D-obs", 1, "model_timeout", None, 25.0, sample=4, observation="Read 3.",
              observation_tokens=6000, observation_latency=2.0),
    ]

    [heading, row] = arm_rows(report(samples))

    measured = dict(zip(heading, row))
    # 8,000, 8,300 and 5,000 tokens; 3, 4, 3 and 27 s.
    assert (measured["Median prompt tokens per moment"],
            measured["Median model latency per moment, at concurrency 1"]) == (
        "8,000", "3.50 s")


def test_the_report_gives_a_row_and_a_section_per_arm_even_for_two_arms_running_one_image_set():
    samples = [fixed("pause", "offer", "D", 1, "offer", 8000, 2.0),
               fixed("pause", "offer", "D", 1, "silent", 7000, 2.0, arm="D-noise"),
               fixed("pause", "offer", "D", 1, "silent", 7000, 2.0, arm="D-noise", sample=2),
               fixed("pause", "offer", "A", 1, "silent", 2000, 1.0)]

    text = report(samples)

    assert [row[:4] for row in arm_rows(text)[1:]] == [
        ["A", "none (text only)", "1", "0/1 (0%)"],
        ["D", "View Capture + the faced Chart's front and side", "1", "1/1 (100%)"],
        ["D-noise", "D's layout and labels, each image a uniform grey image of its size", "2", "0/2 (0%)"]]
    assert (text.index("## Arm A: none (text only)") < text.index("## Arm D: View Capture") <
            text.index("## Arm D-noise: D's layout and labels"))


def test_an_arms_samples_with_the_pace_facts_on_are_reported_apart_from_those_with_them_off_right_after_them():
    """So an arm's measures never mix two prompts, and the labels, keyed by arm, never take a sample with the Pace
    Facts on for one with them off (#158)."""
    samples = [fixed("pause", "offer", "A", 1, "offer", 2000, 1.0, give_pace_facts=False),
               fixed("pause", "offer", "A", 1, "silent", 2100, 1.0, give_pace_facts=True),
               fixed("pause", "offer", "D", 1, "offer", 8000, 2.0, give_pace_facts=False),
               fixed("pause", "offer", "D", 1, "silent", 8100, 2.0, give_pace_facts=True)]

    text = report(samples)

    assert [row[:4] for row in arm_rows(text)[1:]] == [
        ["A", "none (text only)", "1", "1/1 (100%)"],
        ["A + Pace Facts", "none (text only), with the Pace Facts", "1", "0/1 (0%)"],
        ["D", "View Capture + the faced Chart's front and side", "1", "1/1 (100%)"],
        ["D + Pace Facts", "View Capture + the faced Chart's front and side, with the Pace Facts", "1", "0/1 (0%)"]]
    assert "## Arm A + Pace Facts: none (text only), with the Pace Facts" in text
    assert offer_eval.sample_key(samples[0]) != offer_eval.sample_key(samples[1])


def test_the_rules_fixed_before_the_pace_facts_read_only_the_samples_taken_with_them_off():
    """#141's, #126's and #107's rules, and the diagnosis, judge today's prompt, so a sample with the Pace Facts on
    changes none of their verdicts."""
    off = [fixed("pause", "offer", "A", 1, "offer", 2000, 1.0, give_pace_facts=False),
           fixed("just-started", "silent", "A", 1, "silent", 2000, 1.0, give_pace_facts=False),
           fixed("pause", "offer", "D", 1, "offer", 8000, 2.0, give_pace_facts=False),
           fixed("just-started", "silent", "D", 1, "silent", 8000, 2.0, give_pace_facts=False)]
    on = [fixed("pause", "offer", "A", 1, "silent", 2000, 1.0, give_pace_facts=True),
          fixed("just-started", "silent", "A", 1, "offer", 2000, 1.0, give_pace_facts=True)]

    def rules(text):
        return text[:text.index("## The decision rule on the Pace Facts (#154)")]

    assert rules(report(off + on)) == rules(report(off))


def test_an_arm_the_eval_doesnt_know_is_still_reported_after_those_it_does():
    """As when a saved run's samples come from an arm since renamed: its samples are never dropped."""
    samples = [fixed("pause", "offer", "D", 1, "offer", 8000, 2.0, arm="D-old"),
               fixed("pause", "offer", "A", 1, "silent", 2000, 1.0)]

    assert [row[:3] for row in arm_rows(report(samples))[1:]] == [
        ["A", "none (text only)", "1"], ["D-old", "image set D", "1"]]


def test_a_sample_from_before_arms_is_reported_under_the_arm_of_its_image_sets_name():
    """So a run saved before arms, from #99, can be drawn again."""
    old = {k: v for k, v in fixed("pause", "offer", "C", 1, "offer", 8000, 2.0).items() if k != "arm"}

    assert [row[:3] for row in arm_rows(report([old]))[1:]] == [["C", "the faced Chart's front and side", "1"]]


def test_the_report_gives_per_label_and_per_case_how_often_each_outcome_came_under_each_arm():
    text = report(FIXED)

    assert block(
        "## Arm A: none (text only)",
        "",
        "| Label | Cases | Samples | Offer reached the User | Model silent | Offer stopped by a check | No judgement | "
        "Offer reached the User, by run |",
        "|---|---|---|---|---|---|---|---|",
        "| `offer` | 1 | 2 | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) | 0/2 (0%) | 1/1, 0/1 |",
        "| `silent` | 1 | 2 | 0/2 (0%) | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) | 0/1, 0/1 |",
        "",
        "| Case | Label | Moment | Offer reached the User | Model silent | Stopped by a check, by reason | "
        "No judgement, by reason |",
        "|---|---|---|---|---|---|---|",
        "| `pause` | `offer` | H1 pause | 1/2 (50%) | 0/2 (0%) | untraced_number 1 | none |",
        "| `just-started` | `silent` | H1 pause | 0/2 (0%) | 1/2 (50%) | none | model_timeout 1 |",
    ) in text
    assert block(
        "## Arm D: View Capture + the faced Chart's front and side",
        "",
        "| Label | Cases | Samples | Offer reached the User | Model silent | Offer stopped by a check | No judgement | "
        "Offer reached the User, by run |",
        "|---|---|---|---|---|---|---|---|",
        "| `offer` | 1 | 2 | 2/2 (100%) | 0/2 (0%) | 0/2 (0%) | 0/2 (0%) | 1/1, 1/1 |",
        "| `silent` | 1 | 2 | 1/2 (50%) | 1/2 (50%) | 0/2 (0%) | 0/2 (0%) | 1/1, 0/1 |",
        "",
        "| Case | Label | Moment | Offer reached the User | Model silent | Stopped by a check, by reason | "
        "No judgement, by reason |",
        "|---|---|---|---|---|---|---|",
        "| `pause` | `offer` | H1 pause | 2/2 (100%) | 0/2 (0%) | none | none |",
        "| `just-started` | `silent` | H1 pause | 1/2 (50%) | 1/2 (50%) | none | none |",
    ) in text
    assert text.index("## Arm A") < text.index("## Arm D")


O_SHOWN = "none (text only), with the Structure Fact stating the case's Mark structure"
O_FLIP_SHOWN = "none (text only), with the Structure Fact stating the opposite of the case's Mark structure"

# Under A, O and O-flip, a sample each of a minimal pair's `apart` member and of a case the case writer recorded no
# Mark structure for, with the Mark structure each was given (#146): the member offers under O and O-flip, and the
# other case is silent under every arm.
ORACLE_SAMPLES = [
    dict(fixed(case, label, "A", 1, outcome, 2000, 1.0, arm=arm), mark_structure=given)
    for arm, apart_given, apart_outcome in (("A", None, "silent"), ("O", "apart", "offer"),
                                            ("O-flip", "among", "offer"))
    for case, label, given, outcome in (("swept-apart", "offer", apart_given, apart_outcome),
                                        ("just-started", "silent", None, "silent"))
]


def test_the_report_says_beside_each_cases_offer_rate_under_o_and_o_flip_which_structure_fact_it_was_given():
    text = report(ORACLE_SAMPLES)

    for arm, shown, given in (("O", O_SHOWN, "`apart`"), ("O-flip", O_FLIP_SHOWN, "`among`")):
        assert block(
            "## Arm " + arm + ": " + shown,
            "",
        ) in text
        assert block(
            "| Case | Label | Moment | Offer reached the User | Structure Fact given | Model silent | "
            "Stopped by a check, by reason | No judgement, by reason |",
            "|---|---|---|---|---|---|---|---|",
            "| `swept-apart` | `offer` | H1 pause | 1/1 (100%) | " + given + " | 0/1 (0%) | none | none |",
            "| `just-started` | `silent` | H1 pause | 0/1 (0%) | none | 1/1 (100%) | none | none |",
        ) in text[text.index("## Arm " + arm + ": "):]
    # A adds none, so its table is as before.
    under_a = text[text.index("## Arm A: "):text.index("## Arm O: ")]
    assert "Structure Fact given" not in under_a


def test_a_minimal_pairs_samples_are_left_out_of_each_arms_offer_rates_and_given_a_row_of_their_own_per_label():
    """The offer rates are the guardrails' (#132): a pair's members are labelled `offer`, but count in neither."""
    samples = FIXED + [fixed("among", "offer", "A", 1, "silent", 2000, 1.0, pair="p", expected_structure="among"),
                       fixed("apart", "offer", "A", 1, "silent", 2000, 1.0, pair="p", expected_structure="apart")]

    text = report(samples)

    assert [row[:7] for row in arm_rows(text)[1:]] == [
        ["A", "none (text only)", "6", "1/2 (50%)", "baseline", "0/2 (0%)", "baseline"],
        ["D", "View Capture + the faced Chart's front and side", "4", "2/2 (100%)",
         "50 points above, p = 1.000 over 1 case",
         "1/2 (50%)", "50 points above, p = 1.000 over 1 case"]]
    assert block(
        "| `offer` | 1 | 2 | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) | 0/2 (0%) | 1/1, 0/1 |",
        "| `silent` | 1 | 2 | 0/2 (0%) | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) | 0/1, 0/1 |",
        "| `offer`, minimal pairs | 2 | 2 | 0/2 (0%) | 2/2 (100%) | 0/2 (0%) | 0/2 (0%) | 0/2, 0/0 |",
    ) in text


def test_the_arm_of_every_image_set_is_named_by_the_images_it_shows():
    def named(image_set):
        text = report([fixed("pause", "offer", image_set, 1, "silent", 100, 1.0)])
        [row] = [line for line in arm_table_rows(text) if line.startswith("| " + image_set + " | ")]
        return row.split(" | ")[1]

    names = {image_set: named(image_set) for image_set in "ABCDEF"}

    assert names == {
        "A": "none (text only)",
        "B": "View Capture",
        "C": "the faced Chart's front and side",
        "D": "View Capture + the faced Chart's front and side",
        "E": "View Capture + the faced Chart's front and side + the other Charts' fronts",
        "F": "View Capture + the faced Chart's front and side + the other Charts' fronts + the View Captures of "
             "their latest Chart Visits",
    }


# ---- Focus and intent, from fixed samples ----

PETALS = ("PetalLengthCm", "PetalWidthCm")
SEPALS = ("SepalLengthCm", "SepalWidthCm")
SETOSA = "Examining the setosa cluster on PetalLengthCm and PetalWidthCm."
UPPER_LEFT = "Examining the group of short, wide sepals in the upper left, on SepalLengthCm and SepalWidthCm."
SMALL_PETALS = "The Marks of PetalLengthCm 1.3 to 1.7 and PetalWidthCm 0.2 to 0.4 on the spheres."
SHORT_WIDE_SEPALS = "The squares of SepalLengthCm 4.3 to 5.8 and SepalWidthCm 3.0 to 4.4 on the heatmap."
UNSETTLED_SWEEP = "Sweeping over the Chart, without settling on a Mark."

# Under A and D, two runs of the two cluster cases, one of a bars `offer` case and one of a `silent` case, with what
# the model inferred. Under A: on the scatter, the intent names setosa and then a bare "cluster", and the focus small
# petals both times; on the heatmap, setosa alone, in focus and intent, which names no field, and no judgement. Under
# D: on the scatter, setosa twice and small petals twice; on the heatmap, the upper-left group with short, wide sepals,
# then one field alone in both.
INTENTS = [
    fixed(SCATTER, "offer", "A", 1, "offer", 2000, 1.0, intent=SETOSA, expected_fields=PETALS, focus=SMALL_PETALS),
    fixed(HEATMAP, "offer", "A", 1, "offer", 2000, 1.0, intent="The setosa group.", expected_fields=SEPALS,
          focus="The setosa squares."),
    fixed("hesitating-from-mark-to-mark", "offer", "A", 1, "offer", 2000, 1.0,
          intent="Comparing SepalWidthCm across the Species.", expected_fields=("SepalWidthCm",)),
    fixed("just-started", "silent", "A", 1, "silent", 2000, 1.0, intent="Nothing to infer yet.", focus=UNSETTLED_SWEEP),
    fixed(SCATTER, "offer", "A", 2, "silent", 2000, 1.0, intent="Exploring a cluster of Marks.",
          expected_fields=PETALS, focus=SMALL_PETALS),
    fixed(HEATMAP, "offer", "A", 2, "model_timeout", None, 30.0, expected_fields=SEPALS),
    fixed(SCATTER, "offer", "D", 1, "offer", 8000, 2.0, intent=SETOSA, expected_fields=PETALS, focus=SMALL_PETALS),
    fixed(HEATMAP, "offer", "D", 1, "offer", 8000, 2.0, intent=UPPER_LEFT, expected_fields=SEPALS,
          focus=SHORT_WIDE_SEPALS),
    fixed("hesitating-from-mark-to-mark", "offer", "D", 1, "offer", 8000, 2.0, intent="Comparing the bars.",
          expected_fields=("SepalWidthCm",)),
    fixed(SCATTER, "offer", "D", 2, "offer", 8000, 2.0, intent=SETOSA, expected_fields=PETALS, focus=SMALL_PETALS),
    fixed(HEATMAP, "offer", "D", 2, "silent", 8000, 2.0, intent="Comparing sepal length.", expected_fields=SEPALS,
          focus="The squares of short sepal length."),
]


def test_cluster_focus_match_counts_the_cluster_cases_samples_whose_focus_says_which_cluster_overall_and_per_case():
    """It reads the focus, not the intent: under A, the scatter's second sample says only "cluster" in its intent, but
    its focus says which. A sample with no judgement has no focus, so says no cluster."""
    of_a = [s for s in INTENTS if s["image_set"] == "A"]
    of_d = [s for s in INTENTS if s["image_set"] == "D"]

    assert cluster_focus_match(of_a) == Tally(2, 4)
    assert cluster_focus_match(of_d) == Tally(3, 4)
    assert by_cluster_case(of_a, cluster_focus_match) == {SCATTER: Tally(2, 2), HEATMAP: Tally(0, 2)}
    assert by_cluster_case(of_d, cluster_focus_match) == {SCATTER: Tally(2, 2), HEATMAP: Tally(1, 2)}
    assert cluster_focus_match(FIXED) == Tally(0, 0)


def test_cluster_intent_match_counts_the_cluster_cases_samples_whose_intent_says_which_cluster_overall_and_per_case():
    """A sample with no judgement has no intent, so says no cluster; one where the model stayed silent is scored on
    the intent it inferred all the same."""
    of_a = [s for s in INTENTS if s["image_set"] == "A"]
    of_d = [s for s in INTENTS if s["image_set"] == "D"]

    assert cluster_intent_match(of_a) == Tally(1, 4)
    assert cluster_intent_match(of_d) == Tally(3, 4)
    assert by_cluster_case(of_a, cluster_intent_match) == {SCATTER: Tally(1, 2), HEATMAP: Tally(0, 2)}
    assert by_cluster_case(of_d, cluster_intent_match) == {SCATTER: Tally(2, 2), HEATMAP: Tally(1, 2)}
    assert cluster_intent_match(FIXED) == Tally(0, 0)


# Under D, the two cluster cases' samples with what the model said the User did before it judged: on the scatter, small
# petals named in the Observation though the focus names none, then neither; on the heatmap, short, wide sepals in
# both, then an Observation cut short that named them, so no Observation, no judgement, and no focus.
OBSERVATIONS = [
    fixed(SCATTER, "offer", "D", 1, "offer", 8000, 2.0, focus=UNSETTLED_SWEEP, expected_fields=PETALS,
          observation="The tooltip showed the Marks of PetalLengthCm 1.3 to 1.7 and PetalWidthCm 0.2 to 0.4, one "
                      "after another, rows the User hadn't read before."),
    fixed(SCATTER, "offer", "D", 2, "silent", 8000, 2.0, focus=UNSETTLED_SWEEP, expected_fields=PETALS,
          observation="The User swept over a cluster of Marks without stopping."),
    fixed(HEATMAP, "offer", "D", 1, "offer", 8000, 2.0, focus=SHORT_WIDE_SEPALS, expected_fields=SEPALS,
          observation="The tooltip showed the squares of SepalLengthCm 4.3 to 5.8 and SepalWidthCm 3.0 to 4.4."),
    fixed(HEATMAP, "offer", "D", 2, "no_observation", None, None, expected_fields=SEPALS,
          observation="The tooltip showed the squares of SepalLengthCm 4.3 to 5.8 and SepalWidthCm 3.0 to"),
    fixed("just-started", "silent", "D", 1, "silent", 8000, 2.0, observation="The User did nothing yet."),
]


def test_cluster_observation_match_counts_the_cluster_cases_samples_whose_observation_says_which_cluster():
    """It reads the Observation, not the focus: the scatter's first Observation names small petals, though its focus
    names none. A sample with no Observation names none, even one whose Observation was cut short, so never reached
    the judgement, after naming the Reference Region."""
    assert cluster_observation_match(OBSERVATIONS) == Tally(2, 4)
    assert by_cluster_case(OBSERVATIONS, cluster_observation_match) == {SCATTER: Tally(1, 2), HEATMAP: Tally(1, 2)}
    assert cluster_focus_match(OBSERVATIONS) == Tally(1, 4)
    assert cluster_observation_match(INTENTS) == Tally(0, 8)
    assert cluster_observation_match(FIXED) == Tally(0, 0)


OBSERVATION_NOT_APPLICABLE = "n/a, the Observation was off"


def test_cluster_observation_match_reads_not_applicable_in_report_md_and_report_html_when_the_observation_was_off():
    """INTENTS' samples come from a run with the Observation off, their lines logging no Observation's call, so 0/4
    would read as a model that never named the Reference Region in one."""
    [_, _, a, d] = arm_table_rows(report(INTENTS))
    assert a.endswith(" | 2/4 (50%) | 1/4 (25%) | " + OBSERVATION_NOT_APPLICABLE + " | 2/5 (40%) |")
    assert d.endswith(" | 3/4 (75%) | 3/4 (75%) | " + OBSERVATION_NOT_APPLICABLE + " | 3/5 (60%) |")
    assert ("| `" + SCATTER + "` | `PetalLengthCm`, `PetalWidthCm` | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | " +
            OBSERVATION_NOT_APPLICABLE + " |") in report(INTENTS).splitlines()
    rows = [line for line in Sections(report_html(INTENTS, [], {})).lines("case-" + HEATMAP) if line.startswith("| ")]
    assert rows[1:] == ["| A | none (text only) | 1/2 (50%) | 0/2 (0%) | 0/2 (0%) | " + OBSERVATION_NOT_APPLICABLE +
                        " | 0/2 (0%) |",
                        "| D | View Capture + the faced Chart's front and side | 1/2 (50%) | 1/2 (50%) | 1/2 (50%) | " +
                        OBSERVATION_NOT_APPLICABLE + " | 1/2 (50%) |"]


def test_cluster_intent_match_is_scored_on_the_cases_with_a_reference_region_by_its_own_rule_for_each():
    about = {case.name: json.loads((case.folder / "case.json").read_text(encoding="utf-8"))
             for case in load_cases(CASES_FOLDER)}

    assert sorted(name for name, of in about.items() if "reference_region" in of) == sorted(CLUSTER_RULES)


def test_column_name_match_counts_the_offer_cases_samples_whose_intent_names_every_expected_field():
    assert column_name_match([s for s in INTENTS if s["image_set"] == "A"]) == Tally(2, 5)
    assert column_name_match([s for s in INTENTS if s["image_set"] == "D"]) == Tally(3, 5)
    assert column_name_match_by_case([s for s in INTENTS if s["image_set"] == "D"]) == {
        SCATTER: Tally(2, 2), HEATMAP: Tally(1, 2), "hesitating-from-mark-to-mark": Tally(0, 1)}


def arm_table_rows(text):
    """The report's first table, per arm, with its heading."""
    lines = text.splitlines()
    start = lines.index(next(line for line in lines if line.startswith("| Arm | Images | Samples |")))
    return lines[start:lines.index("", start)]


def test_the_report_gives_each_arms_cluster_focus_intent_and_observation_match_and_column_name_match():
    """INTENTS' samples are from a run with the Observation off."""
    [heading, _, a, d] = arm_table_rows(report(INTENTS))

    assert heading.endswith(" | Cluster focus match | Cluster intent match, for reference | Cluster Observation match, "
                            "for reference | Column-name match, `offer` |")
    assert a.startswith("| A | ") and a.endswith(" | 2/4 (50%) | 1/4 (25%) | " + OBSERVATION_NOT_APPLICABLE +
                                                  " | 2/5 (40%) |")
    assert d.startswith("| D | ") and d.endswith(" | 3/4 (75%) | 3/4 (75%) | " + OBSERVATION_NOT_APPLICABLE +
                                                  " | 3/5 (60%) |")
    assert arm_table_rows(report(FIXED))[2].endswith(" | none | none | none | none |")
    assert arm_table_rows(report(OBSERVATIONS))[2].endswith(" | 1/4 (25%) | 0/4 (0%) | 2/4 (50%) | 0/4 (0%) |")


def test_the_report_gives_under_each_arm_each_offer_cases_column_name_match_and_cluster_matches():
    assert block(
        "| Case | Expected fields | Column-name match | Cluster focus match | Cluster intent match, for reference | "
        "Cluster Observation match, for reference |",
        "|---|---|---|---|---|---|",
        "| `" + SCATTER + "` | `PetalLengthCm`, `PetalWidthCm` | 1/2 (50%) | 2/2 (100%) | 1/2 (50%) | " +
        OBSERVATION_NOT_APPLICABLE + " |",
        "| `" + HEATMAP + "` | `SepalLengthCm`, `SepalWidthCm` | 0/2 (0%) | 0/2 (0%) | 0/2 (0%) | " +
        OBSERVATION_NOT_APPLICABLE + " |",
        "| `hesitating-from-mark-to-mark` | `SepalWidthCm` | 1/1 (100%) | not scored | not scored | not scored |",
    ) in report(INTENTS).split("## Arm D")[0]
    assert block(
        "| `" + SCATTER + "` | `PetalLengthCm`, `PetalWidthCm` | 0/2 (0%) | 0/2 (0%) | 0/2 (0%) | 1/2 (50%) |",
        "| `" + HEATMAP + "` | `SepalLengthCm`, `SepalWidthCm` | 0/2 (0%) | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) |",
    ) in report(OBSERVATIONS)


# ---- The keyword check against the labels ----

def label(case, image_set, run, focus, identifies, uncertain=False):
    """A line of focus-labels.jsonl: whether a reader of `focus` against the case's Reference Region found it
    identifies it, and whether they were unsure."""
    return {"case": case, "image_set": image_set, "run": run, "sample": 1, "focus": focus,
            "identifies_cluster": identifies, "uncertain": uncertain}


# Labels of INTENTS' cluster-case focus: the keyword check and the reader agree on all but setosa named alone on the
# heatmap, which the reader was unsure of. One label is of a focus that isn't the sample's, as from an earlier run,
# and one of a sample there isn't; neither counts.
FOCUS_LABELS = [
    label(SCATTER, "A", 1, SMALL_PETALS, True),
    label(SCATTER, "A", 2, SMALL_PETALS, True),
    label(HEATMAP, "A", 1, "The setosa squares.", True, uncertain=True),
    label(SCATTER, "D", 1, SMALL_PETALS, True),
    label(HEATMAP, "D", 1, SHORT_WIDE_SEPALS, True),
    label(HEATMAP, "D", 2, "The squares of short sepal length.", False),
    label(SCATTER, "D", 2, "Some other focus.", True),
    label(SCATTER, "D", 3, SMALL_PETALS, True),
]


def test_the_keyword_checks_agreement_is_over_the_labels_of_the_samples_focus():
    paired = labelled_focus(INTENTS, FOCUS_LABELS)

    assert [(p.sample["image_set"], p.sample["case"], p.sample["run"], p.keyword, p.label["identifies_cluster"])
            for p in paired] == [
        ("A", SCATTER, 1, True, True), ("A", HEATMAP, 1, False, True), ("A", SCATTER, 2, True, True),
        ("D", SCATTER, 1, True, True), ("D", HEATMAP, 1, True, True), ("D", HEATMAP, 2, False, False)]
    assert keyword_agreement(paired) == Tally(5, 6)
    assert keyword_agreement(paired, certain_only=True) == Tally(5, 5)


def test_a_label_names_its_samples_arm_so_two_arms_running_one_image_set_are_labelled_apart():
    """A label written before arms names the image set instead, which was its arm's name."""
    samples = [fixed(SCATTER, "offer", "D", 1, "silent", 100, 1.0, focus=SMALL_PETALS),
               fixed(SCATTER, "offer", "D", 1, "silent", 100, 1.0, focus=SMALL_PETALS, arm="D-noise")]
    of_noise = {"case": SCATTER, "arm": "D-noise", "run": 1, "sample": 1, "focus": SMALL_PETALS,
                "identifies_cluster": False, "uncertain": False}

    paired = labelled_focus(samples, [of_noise, label(SCATTER, "D", 1, SMALL_PETALS, True)])

    assert [(p.sample["arm"], p.label["identifies_cluster"]) for p in paired] == [("D", True), ("D-noise", False)]


def test_a_label_of_the_samples_intent_rather_than_its_focus_counts_for_nothing():
    """As a label from before the measure moved to `focus` (#117)."""
    of_intent = {"case": SCATTER, "image_set": "A", "run": 2, "sample": 1, "intent": "Exploring a cluster of Marks.",
                 "identifies_cluster": False, "uncertain": False}

    assert labelled_focus(INTENTS, [of_intent]) == []


def test_the_report_gives_the_keyword_checks_agreement_with_the_labels_per_arm_and_where_they_differ():
    text = report(INTENTS, FOCUS_LABELS)

    assert block(
        "## The keyword check against the labels",
        "",
        "| Arm | Focus labelled | Keyword check agrees | Agrees, labels not flagged uncertain |",
        "|---|---|---|---|",
        "| A | 3 | 2/3 (67%) | 2/2 (100%) |",
        "| D | 3 | 3/3 (100%) | 3/3 (100%) |",
        "| All | 6 | 5/6 (83%) | 5/5 (100%) |",
        "",
        "| Keyword check | Labelled as identifying the cluster | Labelled as not |",
        "|---|---|---|",
        "| passes | 4 | 0 |",
        "| fails | 1 | 1 |",
        "",
        "2 labels are of no sample's focus, so aren't counted; they may be from another run.",
        "",
        "| Case | Arm | Run | Sample | Keyword check | Label | Uncertain | Focus |",
        "|---|---|---|---|---|---|---|---|",
        "| `" + HEATMAP + "` | A | 1 | 1 | fails | identifies the cluster | yes | The setosa squares. |",
    ) in text


def test_with_no_labels_the_report_says_there_are_none_yet():
    assert block(
        "## The keyword check against the labels",
        "",
        "No labels yet: label the cluster cases' focus in `" + FOCUS_LABELS_FILE + "`, beside `samples.jsonl`.",
    ) in report(INTENTS)


def test_a_run_reports_against_the_labels_beside_its_samples_when_there_are_any(tmp_path):
    write_results(tmp_path, [], INTENTS)
    assert "No labels yet" in (tmp_path / "report.md").read_text(encoding="utf-8")
    (tmp_path / FOCUS_LABELS_FILE).write_text("".join(json.dumps(line) + "\n" for line in FOCUS_LABELS),
                                              encoding="utf-8")

    write_results(tmp_path, [], read_samples(tmp_path / "samples.jsonl"))

    assert read_focus_labels(tmp_path / FOCUS_LABELS_FILE) == FOCUS_LABELS
    assert report(INTENTS, FOCUS_LABELS) in (tmp_path / "report.md").read_text(encoding="utf-8")
    assert read_focus_labels(tmp_path / "none.jsonl") is None


# ---- The decision rule, from fixed samples ----

def standing(image_set, matched, offered, silent_offered, n=20, intent_matched=0):
    """Under `image_set`, n samples of the cluster cases, alternately the scatter and the heatmap, the first `matched`
    whose focus identifies the Reference Region and the rest whose focus identifies none, the first `intent_matched`
    whose intent says which cluster and the rest a bare cluster, and the first `offered` of them reaching the User; and n
    samples of a `silent` case, the first `silent_offered` reaching the User. With n = 20, each sample is 5 points."""
    lines = []
    for i in range(n):
        case = (SCATTER, HEATMAP)[i % 2]
        focus = (SMALL_PETALS if case == SCATTER else SHORT_WIDE_SEPALS) if i < matched else UNSETTLED_SWEEP
        intent = (SETOSA if case == SCATTER else UPPER_LEFT) if i < intent_matched else "Exploring a cluster of Marks."
        lines.append(fixed(case, "offer", image_set, 1, "offer" if i < offered else "silent", 2000, 1.0, sample=i + 1,
                           intent=intent, focus=focus))
    lines += [fixed("just-started", "silent", image_set, 1, "offer" if i < silent_offered else "silent", 2000, 1.0,
                    sample=i + 1) for i in range(n)]
    return lines


def test_the_decision_rule_reads_cluster_focus_match_and_cluster_intent_match_decides_nothing():
    """C has much the best cluster intent match, but D the best cluster focus match."""
    samples = standing("C", 10, 18, 2, intent_matched=20) + standing("D", 16, 18, 2, intent_matched=0)

    decided = image_set_verdict(samples)

    assert (decided.winner, decided.tied) == ("D", ("D",))


def test_cluster_observation_match_decides_nothing_and_leaves_cluster_focus_match_as_it_was():
    """C's every Observation names the Reference Region, and D's none, but D has the best cluster focus match, so wins,
    with the same verdict and cluster focus match as with no Observations at all."""
    def observing(samples):
        return [dict(s, line=dict(s["line"], observation=SMALL_PETALS if s["case"] == SCATTER else SHORT_WIDE_SEPALS))
                for s in samples]
    without = standing("C", 10, 18, 2) + standing("D", 16, 18, 2)
    samples = observing(standing("C", 10, 18, 2)) + standing("D", 16, 18, 2)

    assert cluster_observation_match([s for s in samples if s["image_set"] == "C"]) == Tally(20, 20)
    assert image_set_verdict(samples) == image_set_verdict(without)
    assert (image_set_verdict(samples).winner, image_set_verdict(samples).tied) == ("D", ("D",))
    assert [cluster_focus_match([s for s in of if s["image_set"] == "C"]) for of in (samples, without)] == [
        Tally(10, 20), Tally(10, 20)]
    first_table = "| Arm | Images | Samples |"
    assert report(samples).split(first_table)[0] == report(without).split(first_table)[0]


def test_the_image_set_with_the_best_cluster_focus_match_wins_when_no_other_comes_within_5_points():
    samples = (standing("A", 6, 18, 2) + standing("B", 8, 18, 2) + standing("C", 16, 18, 2) + standing("D", 10, 18, 2)
               + standing("E", 13, 18, 2) + standing("F", 14, 18, 2))

    decided = image_set_verdict(samples)

    assert (decided.winner, decided.tied, decided.ruled_out) == ("C", ("C",), {})


def test_an_image_set_whose_offer_rate_on_offer_cases_is_more_than_5_points_below_ds_is_ruled_out():
    """B has the best cluster focus match, but offers on 2 fewer `offer` samples than D, 10 points; C offers on 1
    fewer, 5 points, which is not more than 5."""
    samples = standing("B", 18, 16, 2) + standing("C", 16, 17, 2) + standing("D", 10, 18, 2)

    decided = image_set_verdict(samples)

    assert (decided.winner, decided.tied) == ("C", ("C",))
    assert decided.ruled_out == {"B": ("its offer rate on `offer` cases is 10 points below D's",)}


def test_an_image_set_whose_offer_rate_on_silent_cases_is_more_than_5_points_above_ds_is_ruled_out():
    """E has the best cluster focus match, but offers on 2 more `silent` samples than D, 10 points; F, with both
    guardrails broken, is ruled out by each; C offers on 1 more, 5 points, which is not more than 5."""
    samples = standing("C", 16, 18, 3) + standing("D", 10, 18, 2) + standing("E", 18, 18, 4) + standing("F", 19, 15, 6)

    decided = image_set_verdict(samples)

    assert (decided.winner, decided.tied) == ("C", ("C",))
    assert decided.ruled_out == {
        "E": ("its offer rate on `silent` cases is 10 points above D's",),
        "F": ("its offer rate on `offer` cases is 15 points below D's",
              "its offer rate on `silent` cases is 20 points above D's"),
    }


def test_a_minimal_pairs_samples_count_in_neither_guardrail():
    """The guardrails are computed on the existing cases alone (#132): C's pair samples, labelled `offer`, all silent,
    would put its offer rate on `offer` cases 25 points below D's, and rule it out."""
    pair = [fixed(name, "offer", "C", 1, "silent", 2000, 1.0, sample=i + 1, pair="p", expected_structure=name)
            for name in ("among", "apart") for i in range(10)]
    without = standing("C", 16, 18, 2) + standing("D", 10, 18, 2)

    measured = offer_eval.measures_by_arm(without + pair)

    assert measured == offer_eval.measures_by_arm(without)
    assert image_set_verdict(without + pair) == image_set_verdict(without)
    assert (image_set_verdict(without + pair).winner, image_set_verdict(without + pair).ruled_out) == ("C", {})


def test_image_sets_within_5_points_of_the_best_tie_and_the_one_sending_fewest_images_wins():
    """E is best, 85%; C, 80%, and D, 85%, are within 5 points, and C sends the fewest images of the three; B, 75%,
    is 10 points behind, and A, ruled out, would have tied."""
    samples = (standing("A", 17, 14, 2) + standing("B", 15, 18, 2) + standing("C", 16, 18, 2) +
               standing("D", 17, 18, 2) + standing("E", 17, 18, 2))

    decided = image_set_verdict(samples)

    assert (decided.winner, decided.tied) == ("C", ("C", "D", "E"))
    assert list(decided.ruled_out) == ["A"]


def test_d_is_never_ruled_out_so_with_d_measured_some_image_set_always_wins():
    assert image_set_verdict(standing("A", 20, 0, 20) + standing("D", 0, 20, 0)) == ("D", ("D",), {
        "A": ("its offer rate on `offer` cases is 100 points below D's",
              "its offer rate on `silent` cases is 100 points above D's")}, )


def test_the_rule_judges_the_arms_of_image_sets_a_to_f_alone_and_says_which_others_it_doesnt_judge(tmp_path):
    """D-noise, though better than any on cluster focus match, isn't an image set the rule names, so neither wins nor
    is ruled out; D-obs, though it runs an image set of its own, wasn't one the rule was fixed for either."""
    noise = [dict(s, arm="D-noise") for s in standing("D", 20, 18, 2)]
    samples = standing("C", 16, 18, 2) + standing("D", 10, 18, 2) + standing("D-obs", 20, 18, 2) + noise
    said = ("D-obs and D-noise aren't judged: the decision rule was fixed for A to F before they were added. Their "
            "measures are given beside theirs.")

    assert image_set_verdict(samples) == image_set_verdict(standing("C", 16, 18, 2) + standing("D", 10, 18, 2))
    assert image_set_verdict(samples).winner == "C"
    text = report(samples)
    assert text.index(said) < text.index("| Arm | Images | Samples |")
    write_results(tmp_path, [], samples)
    lines = Sections((tmp_path / "report.html").read_text(encoding="utf-8")).lines("verdict")
    assert said in lines
    assert ("| D-noise | D's layout and labels, each image a uniform grey image of its size | 20/20 (100%) | 18/20 (90%) "
            "| 2/20 (10%) | not judged") in lines


def test_there_is_no_verdict_without_d_to_hold_the_guardrails_against_or_without_a_cluster_case():
    without_d = image_set_verdict(standing("A", 10, 18, 2) + standing("C", 16, 18, 2))
    without_clusters = image_set_verdict([s for s in standing("A", 10, 18, 2) + standing("D", 16, 18, 2)
                                if s["case"] not in CLUSTER_RULES])

    assert (without_d.winner, without_d.tied) == (None, ())
    assert (without_clusters.winner, without_clusters.tied) == (None, ())


TURNING = "turning-back-and-forth"
NEW_CHART = "looking-over-a-new-chart"


def on_other_charts(image_set, turning_offered, new_chart_offered, n=20):
    """Under `image_set`, n samples of each case where E and F send more than D: `turning-back-and-forth`, `offer`, the
    first `turning_offered` reaching the User, and `looking-over-a-new-chart`, `silent`, the first `new_chart_offered`
    reaching the User. With n = 20, each sample is 5 points."""
    return ([fixed(TURNING, "offer", image_set, 1, "offer" if i < turning_offered else "silent", 2000, 1.0,
                   sample=i + 1) for i in range(n)] +
            [fixed(NEW_CHART, "silent", image_set, 1, "offer" if i < new_chart_offered else "silent", 2000, 1.0,
                   sample=i + 1) for i in range(n)])


def test_e_and_f_earn_their_extra_images_by_doing_more_than_5_points_better_than_d_where_they_send_more():
    """E offers on 4 more `turning-back-and-forth` samples than D, 20 points. F does too, but on 2 more
    `looking-over-a-new-chart` samples, 10 points, so is ruled out there. Every other case is left out, though E
    offers on every sample of `just-started`."""
    samples = (on_other_charts("D", 15, 2) + on_other_charts("E", 19, 2) + on_other_charts("F", 19, 4) +
               standing("D", 10, 18, 2) + standing("E", 10, 18, 20))

    judged = extra_images_verdict(samples)

    assert list(judged) == ["E", "F"]
    assert (judged["E"].earns, judged["E"].ruled_out, judged["E"].better) == (
        True, (), ("its offer rate on `" + TURNING + "` is 20 points above D's",))
    assert (judged["F"].earns, judged["F"].ruled_out) == (
        False, ("its offer rate on `" + NEW_CHART + "` is 10 points above D's",))


def test_e_or_f_within_5_points_of_d_on_both_cases_doesnt_earn_its_extra_images():
    """E offers on 1 more `turning-back-and-forth` sample than D and 1 fewer `looking-over-a-new-chart` sample, 5
    points each; F offers on 2 fewer `looking-over-a-new-chart` samples, 10 points better."""
    samples = on_other_charts("D", 15, 4) + on_other_charts("E", 16, 3) + on_other_charts("F", 15, 2)

    judged = extra_images_verdict(samples)

    assert (judged["E"].earns, judged["E"].ruled_out, judged["E"].better) == (False, (), ())
    assert (judged["F"].earns, judged["F"].better) == (
        True, ("its offer rate on `" + NEW_CHART + "` is 10 points below D's",))


RULE_TEXT = [
    "1. The main measure is cluster focus match over both cluster cases together, `sweeping-over-a-cluster` and "
    "`sweeping-over-a-separate-group`: the share of their samples whose `focus` identifies the Reference Region. "
    "Cluster intent match, the same check on `intent`, and cluster Observation match, the same check on the "
    "Observation, are reported for reference and decide nothing.",
    "2. An image set is ruled out if, against D, its offer rate on `offer` cases is more than 5 points lower, or its "
    "offer rate on `silent` cases more than 5 points higher. D, the images the agent sends today, is the baseline, so "
    "is never ruled out.",
    "3. Among the rest, the highest main measure wins. Image sets within 5 points of the best are a tie, won by the "
    "one sending the fewest images: A, none, < B, the View Capture, < C, the faced Chart's front and side, < D, all "
    "three, < E, D's and the front of each other Chart visited, < F, E's and the View Capture of each one's latest "
    "Chart Visit. Where no other Chart was visited, E and F send what D does, so D, never sending more, comes first.",
    "4. E and F are compared with D on `turning-back-and-forth` and `looking-over-a-new-chart`, the only cases where "
    "they send more, under the same guardrails. Either earns its extra images there if it isn't ruled out and does "
    "more than 5 points better than D on one of them: a higher offer rate on `turning-back-and-forth`, an `offer` "
    "case, or a lower one on `looking-over-a-new-chart`, a `silent` case.",
    "",
    "Points are percentage points of an offer rate or a match rate. The rule was fixed in code before any run. After "
    "the first run, its main measure was moved from `intent`, as cluster intent match, to `focus`, as cluster focus "
    "match, because `intent` is defined as a task and is never meant to name a group of Marks; see #109's pilot, "
    "https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893063099, and probes, "
    "https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893504262. Its guardrails, tie band and "
    "tie-break didn't change.",
]


def test_the_report_gives_107s_decision_rule_and_its_verdict_after_126s_and_the_diagnosis_before_154s():
    """B has the best cluster focus match but is ruled out; C ties with D, the best of the rest. On the cases where
    E and F send more, E offers on 4 more `turning-back-and-forth` samples than D, 20 points, and F on 1 more, 5."""
    samples = (standing("B", 18, 14, 2) + standing("C", 16, 18, 2) + standing("D", 17, 18, 2) +
               on_other_charts("D", 15, 2) + on_other_charts("E", 19, 2) + on_other_charts("F", 16, 2))
    text = report(samples)

    assert text.index("## The diagnosis") < text.index("## The decision rule between image sets (#107)")
    assert text[text.index("## The decision rule between image sets (#107)"):].startswith(block(
        "## The decision rule between image sets (#107)",
        "",
        *RULE_TEXT,
        "",
        "## The verdict between image sets",
        "",
        "Verdict: C. The best cluster focus match of the image sets not ruled out is D's, 17/20 (85%); C and D are "
        "within 5 points of it, a tie won by C, which sends fewer images.",
        "",
        "Ruled out: B, as its offer rate on `offer` cases is 12.5 points below D's.",
        "",
        "On `turning-back-and-forth` and `looking-over-a-new-chart`, the only cases where E and F send more than D:",
        "",
        "- E earns its extra images there: its offer rate on `turning-back-and-forth` is 20 points above D's.",
        "- F doesn't earn its extra images there: it's within 5 points of D on both, a tie D wins with fewer images.",
        "",
        "## The decision rule on the Pace Facts (#154)",
    ))


@pytest.mark.parametrize("samples, said", [
    (standing("C", 16, 18, 2) + standing("D", 10, 18, 2),
     "Verdict: C. Its cluster focus match, 16/20 (80%), is the best of the image sets not ruled out, and no other "
     "is within 5 points of it."),
    (standing("A", 10, 18, 2) + standing("C", 16, 18, 2),
     "No verdict: the guardrails hold each image set against D, which wasn't measured."),
    ([s for s in standing("D", 10, 18, 2) if s["case"] not in CLUSTER_RULES],
     "No verdict: no cluster case was measured, so there's no main measure."),
])
def test_the_verdict_says_why_when_no_tie_and_when_there_is_none(samples, said):
    assert block("## The verdict between image sets", "", said, "") in report(samples)


def test_the_decision_rule_doesnt_judge_d_obs_which_it_wasnt_fixed_for_and_the_reports_say_so(tmp_path):
    """D-obs has much the best cluster focus match and offers on far fewer `offer` samples than D, yet neither wins
    nor is ruled out: the verdict is the one on C and D alone."""
    samples = standing("C", 10, 18, 2) + standing("D", 16, 18, 2) + standing("D-obs", 20, 10, 2)

    decided = image_set_verdict(samples)

    assert decided == image_set_verdict(standing("C", 10, 18, 2) + standing("D", 16, 18, 2))
    assert (decided.winner, decided.tied, decided.ruled_out) == ("D", ("D",), {})
    verdict = ("Verdict: D. Its cluster focus match, 16/20 (80%), is the best of the image sets not ruled out, and no "
               "other is within 5 points of it.")
    unjudged = ("D-obs isn't judged: the decision rule was fixed for A to F before it was added. Its measures are "
                "given beside theirs.")
    shown = "D-obs | View Capture + the faced Chart's front and side, to the Observation only"
    assert block("## The verdict between image sets", "", verdict, "", unjudged, "") in report(samples)
    assert "| " + shown + " | 40 |" in report(samples)
    lines = Sections(report_html(samples, [], {})).lines("verdict")
    assert lines[1:3] == [verdict, unjudged]
    assert "| " + shown + " | 20/20 (100%) | 10/20 (50%) | 2/20 (10%) | not judged" in lines


def test_the_report_notes_the_cluster_cases_confounds_with_a_against_d_on_them_after_the_verdict():
    """A says which cluster on 5 of 10 samples of each cluster case, D on 8 of 10."""
    text = report(standing("A", 10, 18, 2) + standing("D", 16, 18, 2))
    section = text[text.index("## The cluster cases' confounds"):text.index("## Each arm against A")]

    assert (text.index("## The verdict between image sets") < text.index("| Arm | Images | Samples |") <
            text.index(section))
    [heading, _, note, _, *rest] = section.strip().splitlines()
    assert "setosa has a colour of its own" in note and "the model may know Iris" in note
    assert rest == [
        "| Cluster case | A, text only | D | D against A |",
        "|---|---|---|---|",
        "| `" + SCATTER + "` | 5/10 (50%) | 8/10 (80%) | 30 points above, p = 1.000 over 1 case |",
        "| `" + HEATMAP + "` | 5/10 (50%) | 8/10 (80%) | 30 points above, p = 1.000 over 1 case |",
        "| Both | 10/20 (50%) | 16/20 (80%) | 30 points above, p = 0.500 over 2 cases |",
        "",
        "D is 30 points above A on the cluster cases, so the images made a difference there.",
    ]


def test_the_verdict_says_when_e_and_f_couldnt_be_judged_or_were_ruled_out():
    ruled_out = report(on_other_charts("D", 15, 2) + on_other_charts("F", 19, 4))

    assert ("- F doesn't earn its extra images there: it's ruled out, as its offer rate on `looking-over-a-new-chart` "
            "is 10 points above D's.") in ruled_out.splitlines()
    assert ("E and F aren't judged: this run didn't measure D and either of them on `turning-back-and-forth` or "
            "`looking-over-a-new-chart`.") in report(FIXED).splitlines()


def test_e_and_f_are_judged_on_the_cases_whose_requests_name_recent_images_written_before_107s_rule():
    """#160's `reading-the-bars-then-the-heatmap-steadily` names recent images too, but #107's rule was fixed before
    it, so doesn't judge E and F on it."""
    assert sorted(case.name for case in load_cases(CASES_FOLDER) if case.moment["captures"].get("recent")) == sorted(
        OTHER_CHART_CASES + ("reading-the-bars-then-the-heatmap-steadily",))


def test_e_and_f_arent_judged_without_d_or_the_cases_where_they_send_more():
    assert extra_images_verdict(on_other_charts("E", 19, 2)) == {}
    assert extra_images_verdict(standing("D", 10, 18, 2) + standing("E", 10, 18, 2)) == {}


# ---- Each arm against A ----

def by_case(*tallies: Tally) -> dict:
    """Tallies of one arm, a case each, named case-1, case-2 and on."""
    return {"case-" + str(n): tally for n, tally in enumerate(tallies, start=1)}


@pytest.mark.parametrize("of, of_a, p, cases", [
    # Every difference positive, 10, 20 and 30 points: only all positive and all negative of the 8 sign patterns sum
    # as far from 0, so p = 2/8.
    (by_case(Tally(6, 10), Tally(7, 10), Tally(8, 10)), by_case(Tally(5, 10), Tally(5, 10), Tally(5, 10)),
     Fraction(1, 4), 3),
    # Mixed signs, 10, -10 and 20 points, summing to 20: of the 8 sign patterns, 6 sum to 20 or more from 0.
    (by_case(Tally(6, 10), Tally(4, 10), Tally(7, 10)), by_case(Tally(5, 10), Tally(5, 10), Tally(5, 10)),
     Fraction(3, 4), 3),
    # Every difference zero: nothing to flip, p = 1.
    (by_case(Tally(1, 2), Tally(3, 4)), by_case(Tally(5, 10), Tally(6, 8)), Fraction(1), 2),
    # A case only one arm scored, or one scored nothing of, is left out: here one difference, 50 points, p = 2/2.
    ({**by_case(Tally(2, 2), Tally(0, 0)), "only-of": Tally(1, 1)}, {**by_case(Tally(1, 2), Tally(1, 2)),
                                                                     "only-a": Tally(0, 1)}, Fraction(1), 1),
])
def test_case_level_p_is_the_exact_two_sided_sign_flip_p_of_the_differences_per_case_known_values(of, of_a, p, cases):
    assert case_level_p(of, of_a) == (p, cases)
    assert case_level_p(of_a, of) == (p, cases)
    assert isinstance(case_level_p(of, of_a).p, Fraction)


def test_case_level_p_is_none_with_no_case_both_scored():
    assert case_level_p(by_case(Tally(3, 4)), {"other": Tally(1, 4)}) is None
    assert case_level_p(by_case(Tally(3, 4)), by_case(Tally(0, 0))) is None
    assert case_level_p({}, {}) is None


def test_case_level_p_enumerates_thirty_cases_without_a_seed():
    """30 cases, the most the eval has: every difference positive gives 2/2^30, the same each time."""
    assert case_level_p(by_case(*[Tally(1, 1)] * 30), by_case(*[Tally(0, 1)] * 30)).p == Fraction(2, 2 ** 30)


NAMED_SMALL_PETALS = "The tooltip showed the Marks of PetalLengthCm 1.3 to 1.7 and PetalWidthCm 0.2 to 0.4."
NAMED_SHORT_WIDE_SEPALS = "The tooltip showed the squares of SepalLengthCm 4.3 to 5.8 and SepalWidthCm 3.0 to 4.4."
READ_ON_THE_SPHERES = "The Marks of the rows read on the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm."
NONE_SHOWN_ON_THE_HEATMAP = "No Marks shown on the heatmap of SepalWidthCm against SepalLengthCm since the last read."

# Under A, the cluster cases' samples, with what the Observation named and what `focus` kept: on the scatter, small
# petals named and kept, then named and lost to the reading example's opening, then no Observation; on the heatmap,
# short, wide sepals named and lost to the turning example's opening, then named in `focus` alone. And a sample of a
# case with no Reference Region, its focus the turning example's opening too.
CARRYING = [
    fixed(SCATTER, "offer", "A", 1, "offer", 2000, 1.0, observation=NAMED_SMALL_PETALS, focus=SMALL_PETALS),
    fixed(SCATTER, "offer", "A", 2, "offer", 2000, 1.0, observation=NAMED_SMALL_PETALS, focus=READ_ON_THE_SPHERES),
    fixed(SCATTER, "offer", "A", 3, "no_observation", None, None),
    fixed(HEATMAP, "offer", "A", 1, "offer", 2000, 1.0, observation=NAMED_SHORT_WIDE_SEPALS,
          focus=NONE_SHOWN_ON_THE_HEATMAP),
    fixed(HEATMAP, "offer", "A", 2, "offer", 2000, 1.0, observation="The User swept over the Chart.",
          focus=SHORT_WIDE_SEPALS),
    fixed("just-started", "silent", "A", 1, "silent", 2000, 1.0, observation="The User did nothing yet.",
          focus=NONE_SHOWN_ON_THE_HEATMAP),
]


def test_the_carry_rate_is_of_the_cluster_samples_whose_observation_named_the_group_those_whose_focus_kept_it():
    """A focus naming the group after an Observation that didn't, or with no Observation, isn't counted."""
    assert carry_rate(CARRYING) == Tally(1, 3)
    assert by_cluster_case(CARRYING, carry_rate) == {SCATTER: Tally(1, 2), HEATMAP: Tally(0, 1)}
    assert carry_rate(OBSERVATIONS) == Tally(1, 2)
    assert carry_rate(INTENTS) == Tally(0, 0)


def test_template_like_foci_are_counted_of_the_cluster_samples_a_sample_with_no_focus_among_them():
    assert template_like_foci(CARRYING) == Tally(2, 5)
    assert by_cluster_case(CARRYING, template_like_foci) == {SCATTER: Tally(1, 3), HEATMAP: Tally(1, 2)}
    assert template_like_foci(INTENTS) == Tally(0, 8)


AGAINST_A_HEADING = ("| Arm | Images | Cluster focus match | Against A | Cluster Observation match | Against A | "
                     "Carry rate | Against A | Template-like foci | Against A |")
D_NOISE_SHOWN = "D's layout and labels, each image a uniform grey image of its size"

# CARRYING under A; OBSERVATIONS under D; and INTENTS' samples under D, from a run with the Observation off, as
# D-noise's.
AGAINST_A = CARRYING + OBSERVATIONS + [dict(s, arm="D-noise") for s in INTENTS if s["image_set"] == "D"]


def against_a_rows(text):
    """The report's table of each arm against A, its heading and rows."""
    lines = text.splitlines()
    start = lines.index(AGAINST_A_HEADING)
    return [lines[start]] + lines[start + 2:lines.index("", start)]


def test_the_report_gives_each_arms_cluster_focus_and_observation_match_carry_rate_and_template_like_foci_against_a():
    """Beside each, how far the arm is from A in points and the case-level p of the difference; where the
    Observation was off, it named nothing to carry, so neither is compared."""
    text = report(AGAINST_A)

    assert text.index("## The cluster cases' confounds") < text.index("## Each arm against A") < text.index("## Arm A")
    assert against_a_rows(text)[1:] == [
        "| A | none (text only) | 2/5 (40%) | baseline | 3/5 (60%) | baseline | 1/3 (33%) | baseline | 2/5 (40%) | "
        "baseline |",
        "| D | View Capture + the faced Chart's front and side | 1/4 (25%) | 15 points below, p = 1.000 over 2 cases | "
        "2/4 (50%) | 10 points below, p = 1.000 over 2 cases | 1/2 (50%) | 16.7 points above, p = 1.000 over 2 cases "
        "| 0/4 (0%) | 40 points below, p = 0.500 over 2 cases |",
        "| D-noise | " + D_NOISE_SHOWN + " | 3/4 (75%) | 35 points above, p = 1.000 over 2 cases | " +
        OBSERVATION_NOT_APPLICABLE + " | not compared | " + OBSERVATION_NOT_APPLICABLE + " | not compared | 0/4 (0%) | "
        "40 points below, p = 0.500 over 2 cases |",
    ]


def test_a_difference_from_a_on_every_case_reads_the_smallest_p_its_cases_allow_and_with_no_a_nothing_is_compared():
    """40 samples a side, but on two cases: however far apart, the case-level p can't go below 2/2^2."""
    [_, a, d] = against_a_rows(report(standing("A", 20, 18, 2) + standing("D", 0, 18, 2)))
    assert d.startswith("| D | View Capture + the faced Chart's front and side | 0/20 (0%) | 100 points below, "
                        "p = 0.500 over 2 cases | ")

    [_, d] = against_a_rows(report(OBSERVATIONS))
    assert d.split(" | ")[2:4] == ["1/4 (25%)", "not compared"]


# ---- Structure match, from fixed samples ----

PAIR = "sweeping-the-middle"
STANDS_APART = "The squares the tooltip showed stand apart from the rest, in the middle of the heatmap."
STANDS_AMONG = "The squares the tooltip showed stand among the other Marks, in the middle of the heatmap."
IN_THE_MIDDLE = "The squares the tooltip showed are in the middle of the heatmap, SepalLengthCm 6.2 to 6.3."
SAYS_BOTH = "The squares stand apart from the rest at the left, but among the other Marks at the right."


def member(structure, arm, run, observation, focus=None, sample=1, outcome="silent"):
    """A sample of the minimal pair PAIR's member whose expected structure is `structure`, under `arm`."""
    return fixed(PAIR + "-" + structure, "offer", ARMS[arm].image_set if arm in ARMS else arm, run, outcome, 2000, 1.0,
                 sample=sample, observation=observation, focus=focus, arm=arm, expected_structure=structure,
                 pair=PAIR, expected_fields=SEPALS)


# Under A, text only, one Observation for both members, right on the apart member alone, and `focus` saying it too,
# then where on the Chart the Marks are; under H, each member's Observation right, then one saying both, and `focus`
# right on the apart member alone, then none; and a cluster case's sample, which no structure match scores.
PAIR_SAMPLES = [
    member("apart", "A", 1, STANDS_APART, focus=STANDS_APART),
    member("among", "A", 1, STANDS_APART, focus=IN_THE_MIDDLE),
    member("apart", "H", 1, STANDS_APART, focus=STANDS_APART),
    member("among", "H", 1, STANDS_AMONG, focus=IN_THE_MIDDLE),
    member("apart", "H", 2, SAYS_BOTH),
    fixed(SCATTER, "offer", "A", 1, "silent", 2000, 1.0, observation=STANDS_APART, focus=STANDS_APART),
]


def test_structure_match_is_per_arm_the_share_of_the_pairs_samples_whose_observation_says_their_expected_structure():
    assert structure_match_by_arm(PAIR_SAMPLES) == {"A": Tally(1, 2), "H": Tally(2, 3)}
    assert structure_match(PAIR_SAMPLES) == Tally(3, 5)


def test_structure_match_on_focus_is_the_same_check_on_the_judgements_focus():
    assert structure_match_by_arm(PAIR_SAMPLES, on="focus") == {"A": Tally(1, 2), "H": Tally(1, 3)}


def test_a_pairs_sample_with_no_observation_says_no_structure_and_a_run_with_no_pair_scores_none():
    """As cluster Observation match, an Observation cut short, which the judgement never saw, says nothing."""
    cut_short = member("apart", "A", 1, None, outcome="no_observation")
    cut_short["line"]["observation"] = STANDS_APART

    assert structure_match([cut_short]) == Tally(0, 1)
    assert structure_match_by_arm(CARRYING) == {"A": Tally(0, 0)}


STRUCTURE_HEADING = ("| Arm | Images | Structure match | Against A | Structure match on `focus`, for reference | "
                     "Against A |")
H_SHOWN = "the Attention Picture, to the Observation only"


def test_the_report_gives_each_arms_structure_match_on_the_observation_and_on_focus_against_a_and_per_member():
    text = report(PAIR_SAMPLES)

    assert (text.index("## Each arm against A") < text.index("## Structure match on the minimal pairs") <
            text.index("## Arm A"))
    assert block(
        STRUCTURE_HEADING,
        "|---|---|---|---|---|---|",
        "| A | none (text only) | 1/2 (50%) | baseline | 1/2 (50%) | baseline |",
        "| H | " + H_SHOWN + " | 2/3 (67%) | 16.7 points above, p = 1.000 over 2 cases | 1/3 (33%) | 16.7 points "
        "below, p = 1.000 over 2 cases |",
        "",
        "| Pair | Member | Expected structure | A | H |",
        "|---|---|---|---|---|",
        "| `" + PAIR + "` | `" + PAIR + "-apart` | `apart` | 1/1 (100%) | 1/2 (50%) |",
        "| `" + PAIR + "` | `" + PAIR + "-among` | `among` | 0/1 (0%) | 1/1 (100%) |",
    ) in text


def test_structure_match_reads_not_applicable_where_the_observation_was_off_and_says_when_no_pair_was_measured():
    off = [member("apart", "A", 1, None, focus=STANDS_APART), member("among", "H", 1, STANDS_AMONG)]

    assert ("| A | none (text only) | " + OBSERVATION_NOT_APPLICABLE + " | baseline | 1/1 (100%) | baseline |\n"
            "| H | " + H_SHOWN + " | 1/1 (100%) | not compared | 0/1 (0%) | 100 points below, no case scored by "
            "both |"
            ) in report(off)
    assert block(
        "## Structure match on the minimal pairs",
        "",
        "No minimal pair was measured, so there's no structure match.",
    ) in report(CARRYING)


# ---- The structure keyword check against the labels ----

def structure_label(structure, arm, run, observation, says, uncertain=False):
    """A line of structure-labels.jsonl: what a reader of the minimal pair's member's sample's Observation found it
    says of where the Marks stand, and whether they were unsure."""
    return {"case": PAIR + "-" + structure, "arm": arm, "run": run, "sample": 1, "observation": observation,
            "structure": says, "uncertain": uncertain}


# Labels of PAIR_SAMPLES' Observations: the keyword check and the reader agree on all but H's Observation saying both,
# which the reader, unsure, read as among. One label is of an Observation that isn't the sample's, as from an earlier
# run, and one of the cluster case's sample, which isn't a pair's; neither counts.
STRUCTURE_LABELS = [
    structure_label("apart", "A", 1, STANDS_APART, "apart"),
    structure_label("among", "A", 1, STANDS_APART, "apart"),
    structure_label("apart", "H", 1, STANDS_APART, "apart"),
    structure_label("among", "H", 1, "Some other Observation.", "among"),
    structure_label("apart", "H", 2, SAYS_BOTH, "among", uncertain=True),
    dict(structure_label("apart", "A", 1, STANDS_APART, "apart"), case=SCATTER),
]


def test_the_structure_keyword_checks_agreement_is_over_the_labels_of_the_pairs_samples_observations():
    paired = labelled_structures(PAIR_SAMPLES, STRUCTURE_LABELS)

    assert [(p.sample["case"], p.sample["arm"], p.sample["run"], p.keyword, p.label["structure"]) for p in paired] == [
        (PAIR + "-apart", "A", 1, "apart", "apart"), (PAIR + "-among", "A", 1, "apart", "apart"),
        (PAIR + "-apart", "H", 1, "apart", "apart"), (PAIR + "-apart", "H", 2, "both", "among")]
    assert keyword_agreement(paired) == Tally(3, 4)
    assert keyword_agreement(paired, certain_only=True) == Tally(3, 3)


def test_the_report_gives_the_structure_keyword_checks_agreement_with_the_labels_per_arm_and_where_they_differ():
    text = report(PAIR_SAMPLES, structure_labels=STRUCTURE_LABELS)

    assert text.index("## The keyword check against the labels") < text.index(
        "## The structure keyword check against the labels")
    assert block(
        "## The structure keyword check against the labels",
        "",
        "| Arm | Observations labelled | Keyword check agrees | Agrees, labels not flagged uncertain |",
        "|---|---|---|---|",
        "| A | 2 | 2/2 (100%) | 2/2 (100%) |",
        "| H | 2 | 1/2 (50%) | 1/1 (100%) |",
        "| All | 4 | 3/4 (75%) | 3/3 (100%) |",
        "",
        "| Keyword check | Labelled `apart` | Labelled `among` | Labelled `both` | Labelled `neither` |",
        "|---|---|---|---|---|",
        "| `apart` | 3 | 0 | 0 | 0 |",
        "| `among` | 0 | 0 | 0 | 0 |",
        "| `both` | 0 | 1 | 0 | 0 |",
        "| `neither` | 0 | 0 | 0 | 0 |",
        "",
        "2 labels are of no sample's Observation, so aren't counted; they may be from another run.",
        "",
        "| Case | Arm | Run | Sample | Expected structure | Keyword check | Label | Uncertain | Observation |",
        "|---|---|---|---|---|---|---|---|---|",
        "| `" + PAIR + "-apart` | H | 2 | 1 | `apart` | `both` | `among` | yes | " + SAYS_BOTH + " |",
    ) in text


def test_with_no_structure_labels_the_report_says_there_are_none_yet():
    assert block(
        "## The structure keyword check against the labels",
        "",
        "No labels yet: label the minimal pairs' Observations in `" + STRUCTURE_LABELS_FILE + "`, beside "
        "`samples.jsonl`, each `apart`, `among`, `both` or `neither`.",
    ) in report(PAIR_SAMPLES)


def test_a_run_reports_against_the_structure_labels_beside_its_samples_when_there_are_any(tmp_path):
    write_results(tmp_path, [], PAIR_SAMPLES)
    (tmp_path / STRUCTURE_LABELS_FILE).write_text("".join(json.dumps(line) + "\n" for line in STRUCTURE_LABELS),
                                                  encoding="utf-8")

    write_results(tmp_path, [], read_samples(tmp_path / "samples.jsonl"))

    assert STRUCTURE_LABELS_FILE == "structure-labels.jsonl"
    assert read_structure_labels(tmp_path / STRUCTURE_LABELS_FILE) == STRUCTURE_LABELS
    assert report(PAIR_SAMPLES, structure_labels=STRUCTURE_LABELS) in (tmp_path / "report.md").read_text(
        encoding="utf-8")
    assert read_structure_labels(tmp_path / "none.jsonl") is None


# ---- The structure-aware offer rate, from fixed samples ----

COMPARE_THE_SEPARATE_GROUP = "These squares stand apart from the rest. Want me to compare them with the rest?"
TELL_THEM_FROM_THE_MIXED_IN = "These squares are mixed in among the others. Shall I tell them from their neighbours?"
SUMMARISE_THEM = "Would you like me to summarise SepalLengthCm 6.2 to 6.3 for these squares?"
APART_INTENT = "Compare the separate group of squares with the rest of the Chart."
AMONG_INTENT = "Tell the swept squares from the squares mixed in beside them."


def offering_member(structure, arm, run, card_text, intent, outcome="offer", sample=1):
    """A sample of the minimal pair PAIR's member whose true structure is `structure`, under `arm`, whose offer, of
    `card_text`, reached the User (`offer`), or which ended in another `outcome`, with its judgement's `intent`."""
    sampled = member(structure, arm, run, STANDS_APART, outcome=outcome, sample=sample)
    sampled["line"]["intent"] = intent
    if outcome == "offer":
        sampled["line"].update(card=dict(OFFER, card_text=card_text), raw_output=json.dumps(offering(card_text)))
    return sampled


# Under A, one offer for both members, right on the apart member and wrong on the among one, then a silent sample whose
# intent alone fits, which counts as none, and an offer that depends on no structure; under H, an offer right on each
# member, then one a check stopped, whose intent alone fits; and a cluster case's sample, which no pair's rate counts.
OFFER_PAIR_SAMPLES = [
    offering_member("apart", "A", 1, COMPARE_THE_SEPARATE_GROUP, None),
    offering_member("among", "A", 1, COMPARE_THE_SEPARATE_GROUP, None),
    offering_member("apart", "A", 2, None, APART_INTENT, outcome="silent"),
    offering_member("among", "A", 2, SUMMARISE_THEM, "Summarise the rows read."),
    offering_member("apart", "H", 1, SUMMARISE_THEM, APART_INTENT),
    offering_member("among", "H", 1, TELL_THEM_FROM_THE_MIXED_IN, AMONG_INTENT),
    offering_member("among", "H", 2, None, AMONG_INTENT, outcome="stopped: untraced_number"),
    fixed(SCATTER, "offer", "A", 1, "offer", 2000, 1.0, intent=APART_INTENT),
]


def test_the_structure_aware_offer_rate_counts_samples_with_no_offer_that_reached_the_user_as_none_in_its_denominator():
    """Per arm: the rate out of all the pairs' samples, the rate among those whose offer reached the User beside it, and
    `wrong`'s share of all of them."""
    assert [offer_structure_keyword(s) for s in OFFER_PAIR_SAMPLES[:-1]] == [
        "right", "wrong", "none", "none", "right", "right", "none"]
    assert structure_aware_by_arm(OFFER_PAIR_SAMPLES) == {
        "A": StructureAware(rate=Tally(1, 4), of_offers=Tally(1, 3), wrong=Tally(1, 4)),
        "H": StructureAware(rate=Tally(2, 3), of_offers=Tally(2, 2), wrong=Tally(0, 3))}
    assert structure_aware(OFFER_PAIR_SAMPLES) == StructureAware(Tally(3, 7), Tally(3, 5), Tally(1, 7))
    assert structure_aware(CARRYING) == StructureAware(Tally(0, 0), Tally(0, 0), Tally(0, 0))


def offer_label(structure, arm, run, card_text, intent, says, uncertain=False):
    """A line of offer-structure-labels.jsonl: what a reader of the minimal pair's member's sample's offer and intent
    found against the rubric, and whether they were unsure."""
    return {"case": PAIR + "-" + structure, "arm": arm, "run": run, "sample": 1, "card_text": card_text,
            "intent": intent, "label": says, "uncertain": uncertain}


# Labels of OFFER_PAIR_SAMPLES' offers that reached the User: the keyword check and the reader agree on three, and the
# reader, unsure, found A's offer that depends on no structure right. One label is of an offer that isn't the sample's,
# as from an earlier run, so H's among member's offer is unlabelled; one is of a silent sample, which counts as none
# whatever it says; and one is of the cluster case's sample, which isn't a pair's. None of those three counts.
OFFER_LABELS = [
    offer_label("apart", "A", 1, COMPARE_THE_SEPARATE_GROUP, None, "right"),
    offer_label("among", "A", 1, COMPARE_THE_SEPARATE_GROUP, None, "wrong"),
    offer_label("apart", "A", 2, None, APART_INTENT, "right"),
    offer_label("among", "A", 2, SUMMARISE_THEM, "Summarise the rows read.", "right", uncertain=True),
    offer_label("apart", "H", 1, SUMMARISE_THEM, APART_INTENT, "right"),
    offer_label("among", "H", 1, "Some other offer.", AMONG_INTENT, "right"),
    dict(offer_label("apart", "A", 1, OFFER["card_text"], APART_INTENT, "right"), case=SCATTER),
]


def test_the_offer_keyword_checks_agreement_is_over_the_labels_of_the_pairs_offers_that_reached_the_user():
    paired = labelled_offers(OFFER_PAIR_SAMPLES, OFFER_LABELS)

    assert [(p.sample["case"], p.sample["arm"], p.sample["run"], p.keyword, p.label["label"]) for p in paired] == [
        (PAIR + "-apart", "A", 1, "right", "right"), (PAIR + "-among", "A", 1, "wrong", "wrong"),
        (PAIR + "-among", "A", 2, "none", "right"), (PAIR + "-apart", "H", 1, "right", "right")]
    assert offer_structure_agreement(OFFER_PAIR_SAMPLES, OFFER_LABELS) == Tally(3, 4)
    assert keyword_agreement(paired, certain_only=True) == Tally(3, 3)


def test_the_structure_aware_offer_rate_by_the_hand_labels_counts_no_offer_as_none_and_leaves_unlabelled_offers_out():
    assert structure_aware_by_arm(OFFER_PAIR_SAMPLES, graded_labelled(OFFER_PAIR_SAMPLES, OFFER_LABELS)) == {
        "A": StructureAware(rate=Tally(2, 4), of_offers=Tally(2, 3), wrong=Tally(1, 4)),
        "H": StructureAware(rate=Tally(1, 2), of_offers=Tally(1, 1), wrong=Tally(0, 2))}


RUBRIC_TEXT = [
    "The rubric, fixed in code before any run: an offer is `right` when it proposes",
    "",
    "- for an `apart` member, a task that treats the swept Marks as their own group: comparing them with the rest of "
    "the Chart, or asking what sets them apart;",
    "- for an `among` member, a task that tells the swept Marks apart from the Marks mixed in beside them, or compares "
    "them with their neighbours;",
    "",
    "`wrong` when it proposes the other structure's, and `none` when it proposes neither.",
    "",
    "A task comparing the swept Marks only among themselves, however they're split, such as \"compare SepalLengthCm "
    "across Species for these rows\", proposes neither, so is `none`: an `among` task compares them with the Marks "
    "mixed in beside them.",
]
STRUCTURE_AWARE_HEADING = ("| Arm | Images | Structure-aware offer rate | Among offers that reached the User | "
                           "`wrong` |")


BY_THE_KEYWORD_CHECK = [
    "By the keyword check, which the rule doesn't read:",
    "",
    STRUCTURE_AWARE_HEADING,
    "|---|---|---|---|---|",
    "| A | none (text only) | 1/4 (25%) | 1/3 (33%) | 1/4 (25%) |",
    "| H | " + H_SHOWN + " | 2/3 (67%) | 2/2 (100%) | 0/3 (0%) |",
]
BY_THE_GRADED_LABELS = [
    "By the graded labels, leaving out 1 offer that reached the User and wasn't graded:",
    "",
    STRUCTURE_AWARE_HEADING,
    "|---|---|---|---|---|",
    "| A | none (text only) | 2/4 (50%) | 2/3 (67%) | 1/4 (25%) |",
    "| H | " + H_SHOWN + " | 1/2 (50%) | 1/1 (100%) | 0/2 (0%) |",
]
NO_GRADES = ("No offer is graded yet, so there's no rate by the graded labels: grade the minimal pairs' offers "
             "against the rubric in `offer-structure-labels.jsonl`, beside `samples.jsonl`.")


def test_the_report_prints_the_rubric_and_gives_each_arms_structure_aware_offer_rate_by_the_graded_labels():
    """The graded labels read the offer that depends on no structure, under A, as `right`, where the keyword check
    reads it as `none`; H's among member's offer has no grade, so is left out."""
    text = report(OFFER_PAIR_SAMPLES, offer_structure_labels=OFFER_LABELS)

    assert (text.index("## Structure match on the minimal pairs") <
            text.index("## The structure-aware offer rate on the minimal pairs") < text.index("## Arm A"))
    section = text[text.index("## The structure-aware offer rate on the minimal pairs"):]
    assert "a sample whose offer didn't reach the User counts as `none`" in section
    assert block(*RUBRIC_TEXT, "", *BY_THE_GRADED_LABELS, "", "Graded by `hand`. " + LLM_JUDGE, "",
                 *BY_THE_KEYWORD_CHECK) in section
    assert block(
        "## The structure-aware offer rate on the minimal pairs",
        "",
        "No minimal pair was measured, so there's no structure-aware offer rate.",
    ) in report(CARRYING)


def test_with_no_graded_labels_the_report_says_so_and_gives_the_rate_by_the_keyword_check():
    assert block(*RUBRIC_TEXT, "", NO_GRADES, "", *BY_THE_KEYWORD_CHECK) in report(OFFER_PAIR_SAMPLES)


def test_the_report_gives_the_offer_keyword_checks_agreement_with_the_graded_labels_by_whom_and_where_they_differ():
    text = report(OFFER_PAIR_SAMPLES, offer_structure_labels=OFFER_LABELS)

    assert text.index("## The structure keyword check against the labels") < text.index(
        "## The offer keyword check against the graded labels")
    assert block(
        "## The offer keyword check against the graded labels",
        "",
        "| Arm | Offers graded | Keyword check agrees | Agrees, labels not flagged uncertain |",
        "|---|---|---|---|",
        "| A | 3 | 2/3 (67%) | 2/2 (100%) |",
        "| H | 1 | 1/1 (100%) | 1/1 (100%) |",
        "| All | 4 | 3/4 (75%) | 3/3 (100%) |",
        "",
        "| Keyword check | Graded `right` | Graded `wrong` | Graded `none` |",
        "|---|---|---|---|",
        "| `right` | 2 | 0 | 0 |",
        "| `wrong` | 0 | 1 | 0 |",
        "| `none` | 1 | 0 | 0 |",
        "",
        "Graded by `hand`. " + LLM_JUDGE,
        "",
        "3 labels are of no offer that reached the User, so aren't counted: they may be from another run, or of a "
        "sample whose offer didn't reach the User, which is `none` whatever its label says.",
        "",
        "| Case | Arm | Run | Sample | True structure | Keyword check | Graded | Uncertain | Offer | Intent |",
        "|---|---|---|---|---|---|---|---|---|---|",
        "| `" + PAIR + "-among` | A | 2 | 1 | `among` | `none` | `right` | yes | " + SUMMARISE_THEM +
        " | Summarise the rows read. |",
    ) in text


def test_with_no_offer_structure_labels_the_report_says_there_are_none_yet():
    assert block(
        "## The offer keyword check against the graded labels",
        "",
        "No graded labels yet: grade the minimal pairs' offers against the rubric in `" + OFFER_STRUCTURE_LABELS_FILE +
        "`, beside `samples.jsonl`, each `right`, `wrong` or `none`.",
    ) in report(OFFER_PAIR_SAMPLES)


def test_a_run_reports_against_the_offer_structure_labels_beside_its_samples_when_there_are_any(tmp_path):
    write_results(tmp_path, [], OFFER_PAIR_SAMPLES)
    (tmp_path / OFFER_STRUCTURE_LABELS_FILE).write_text("".join(json.dumps(line) + "\n" for line in OFFER_LABELS),
                                                        encoding="utf-8")

    write_results(tmp_path, [], read_samples(tmp_path / "samples.jsonl"))

    assert report(OFFER_PAIR_SAMPLES, offer_structure_labels=OFFER_LABELS) in (tmp_path / "report.md").read_text(
        encoding="utf-8")
    assert OFFER_STRUCTURE_LABELS_FILE == "offer-structure-labels.jsonl"
    assert read_offer_structure_labels(tmp_path / OFFER_STRUCTURE_LABELS_FILE) == OFFER_LABELS
    assert read_offer_structure_labels(tmp_path / "none.jsonl") is None


def test_an_old_run_folder_holding_layas_answers_draws_both_reports_ignoring_them(tmp_path):
    """Runs before #167 saved Laya's answers beside their samples; drawn again, their reports read the graded labels
    alone, as if the file weren't there."""
    (tmp_path / "offer-structure-laya.jsonl").write_text(json.dumps(
        {"case": PAIR + "-apart", "arm": "A", "run": 1, "sample": 1, "card_text": COMPARE_THE_SEPARATE_GROUP,
         "intent": None, "choice": "among_task", "probabilities": {"apart_task": 0.3, "among_task": 0.4,
                                                                   "neither": 0.3},
         "answer_confidence": 0.4, "uncertain": True, "seconds": 0.12}) + "\n", encoding="utf-8")
    (tmp_path / OFFER_STRUCTURE_LABELS_FILE).write_text("".join(json.dumps(line) + "\n" for line in OFFER_LABELS),
                                                        encoding="utf-8")

    write_results(tmp_path, [], OFFER_PAIR_SAMPLES)

    written = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert report(OFFER_PAIR_SAMPLES, offer_structure_labels=OFFER_LABELS) in written
    assert "By Laya" not in written
    assert (tmp_path / "report.html").read_text(encoding="utf-8") == report_html(OFFER_PAIR_SAMPLES, [], {},
                                                                                OFFER_LABELS)


# ---- The blind structure grading sheet and its join, through the entry point ----

def run_folder(tmp_path, samples=OFFER_PAIR_SAMPLES):
    """A run's folder holding `samples` and their reports, as a live run leaves it."""
    write_results(tmp_path, [], samples)
    return tmp_path


def sheet_lines(folder):
    return [json.loads(line) for line in (folder / "structure-sheet.jsonl").read_text(encoding="utf-8").splitlines()]


def test_the_structure_sheet_lists_each_pairs_offer_that_reached_the_user_with_its_card_text_and_intent_alone(tmp_path):
    """No arm, label, case name, Mark structure or earlier grade: an ID, the Card text and intent, and the answer to
    give."""
    folder = run_folder(tmp_path)
    (folder / OFFER_STRUCTURE_LABELS_FILE).write_text(json.dumps(OFFER_LABELS[0]) + "\n", encoding="utf-8")

    assert offer_eval.main(["sheet", "structure", str(folder)]) == 0

    lines = sheet_lines(folder)
    assert all(set(line) == {"id", "card_text", "intent", "answer", "uncertain"} for line in lines)
    assert all(re.fullmatch(r"o[0-9]{3}", line["id"]) for line in lines)
    assert all(line["answer"] is None and line["uncertain"] is False for line in lines)
    assert sorted((line["card_text"], str(line["intent"])) for line in lines) == sorted([
        (COMPARE_THE_SEPARATE_GROUP, "None"), (COMPARE_THE_SEPARATE_GROUP, "None"),
        (SUMMARISE_THEM, "Summarise the rows read."), (SUMMARISE_THEM, APART_INTENT),
        (TELL_THEM_FROM_THE_MIXED_IN, AMONG_INTENT)])


def test_the_structure_sheets_order_and_ids_are_the_same_each_time_it_is_written_whatever_order_the_samples_came_in(
        tmp_path):
    first = run_folder(tmp_path / "first")
    again = run_folder(tmp_path / "again", OFFER_PAIR_SAMPLES[::-1])

    for folder in (first, again):
        assert offer_eval.main(["sheet", "structure", str(folder)]) == 0

    for written in ("structure-sheet.jsonl", "structure-sheet-key.json"):
        assert (first / written).read_text(encoding="utf-8") == (again / written).read_text(encoding="utf-8")
    key = json.loads((first / "structure-sheet-key.json").read_text(encoding="utf-8"))
    assert [line["id"] for line in sheet_lines(first)] == list(key) == ["o001", "o002", "o003", "o004", "o005"]
    # Shuffled: the key's samples aren't in the order the run took them, or sorted.
    taken = [(s["case"], s["arm"], s["run"], s["sample"]) for s in OFFER_PAIR_SAMPLES if s["line"]["card"]]
    assert [tuple(k.values()) for k in key.values()] not in (taken[:5], sorted(taken[:5]))


def test_the_structure_sheet_is_never_written_over_so_a_grading_pass_isnt_lost(tmp_path, capsys):
    folder = run_folder(tmp_path)
    assert offer_eval.main(["sheet", "structure", str(folder)]) == 0
    graded = (folder / "structure-sheet.jsonl").read_text(encoding="utf-8").replace('"answer": null',
                                                                                    '"answer": "neither"')
    (folder / "structure-sheet.jsonl").write_text(graded, encoding="utf-8")

    assert offer_eval.main(["sheet", "structure", str(folder)]) == 1

    assert (folder / "structure-sheet.jsonl").read_text(encoding="utf-8") == graded
    assert "already exists" in capsys.readouterr().err


# A blind grader's answers by the rubric: the task each offer proposes, whatever its member's true structure.
PROPOSES = {COMPARE_THE_SEPARATE_GROUP: "apart", TELL_THEM_FROM_THE_MIXED_IN: "among", SUMMARISE_THEM: "neither"}


def graded_sheet(folder, change=lambda lines: lines):
    """Writes `folder`'s structure sheet and grades it as PROPOSES says, unsure of the offer to tell the swept squares
    from their neighbours, then passes its lines through `change` before saving them."""
    assert offer_eval.main(["sheet", "structure", str(folder)]) == 0
    lines = [dict(line, answer=PROPOSES[line["card_text"]], uncertain=line["card_text"] == TELL_THEM_FROM_THE_MIXED_IN)
             for line in sheet_lines(folder)]
    (folder / "structure-sheet.jsonl").write_text("".join(json.dumps(line) + "\n" for line in change(lines)),
                                                  encoding="utf-8")


def test_the_structure_join_writes_each_graded_offers_label_keyed_by_its_sample_with_its_grader(tmp_path):
    """The answer is the task's structure; the join labels it against the member's true structure: `right` where they
    match, `wrong` where they're opposite, `none` for neither."""
    folder = run_folder(tmp_path)
    graded_sheet(folder)

    assert offer_eval.main(["join", "structure", str(folder), "--grader", "claude-opus-5-5"]) == 0

    def graded(structure, arm, run, card_text, intent, says, uncertain=False):
        return dict(offer_label(structure, arm, run, card_text, intent, says, uncertain), grader="claude-opus-5-5")

    assert read_offer_structure_labels(folder / OFFER_STRUCTURE_LABELS_FILE) == [
        graded("apart", "A", 1, COMPARE_THE_SEPARATE_GROUP, None, "right"),
        graded("among", "A", 1, COMPARE_THE_SEPARATE_GROUP, None, "wrong"),
        graded("among", "A", 2, SUMMARISE_THEM, "Summarise the rows read.", "none"),
        graded("apart", "H", 1, SUMMARISE_THEM, APART_INTENT, "none"),
        graded("among", "H", 1, TELL_THEM_FROM_THE_MIXED_IN, AMONG_INTENT, "right", uncertain=True),
    ]


def test_the_reports_drawn_after_the_join_give_the_structure_aware_offer_rate_by_its_grades_and_name_the_grader(
        tmp_path):
    folder = run_folder(tmp_path)
    graded_sheet(folder)
    assert offer_eval.main(["join", "structure", str(folder), "--grader", "claude-opus-5-5"]) == 0

    write_results(folder, [], read_samples(folder / "samples.jsonl"))

    assert block(
        "By the graded labels:",
        "",
        STRUCTURE_AWARE_HEADING,
        "|---|---|---|---|---|",
        "| A | none (text only) | 1/4 (25%) | 1/3 (33%) | 1/4 (25%) |",
        "| H | " + H_SHOWN + " | 1/3 (33%) | 1/2 (50%) | 0/3 (0%) |",
        "",
        "Graded by `claude-opus-5-5`. " + LLM_JUDGE,
    ) in (folder / "report.md").read_text(encoding="utf-8")
    assert "claude-opus-5-5" in (folder / "report.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("change, said", [
    (lambda lines: lines[1:], "missing: o001"),
    (lambda lines: lines + [dict(lines[0], id="o999")], "not in the key: o999"),
    (lambda lines: lines + [lines[2]], "given more than once: o003"),
    (lambda lines: [dict(lines[0], answer="right")] + lines[1:], "answered outside answer apart, among, neither: o001"),
    (lambda lines: [dict(lines[0], answer=None)] + lines[1:], "answered outside answer apart, among, neither: o001"),
])
def test_the_structure_join_refuses_a_sheet_with_an_id_missing_extra_or_twice_or_an_answer_not_allowed_writing_nothing(
        tmp_path, capsys, change, said):
    folder = run_folder(tmp_path)
    graded_sheet(folder, change)

    assert offer_eval.main(["join", "structure", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert not (folder / OFFER_STRUCTURE_LABELS_FILE).exists()
    assert said in capsys.readouterr().err


def renumbered(folder, id_of=lambda n: n):
    """Rekeys `folder`'s graded sheet and its key by number, "1", "2" and so on, each sheet line's ID as `id_of` gives
    it from its number."""
    key_file = folder / "structure-sheet-key.json"
    number = {i: str(n) for n, i in enumerate(json.loads(key_file.read_text(encoding="utf-8")), start=1)}
    key = {number[i]: given for i, given in json.loads(key_file.read_text(encoding="utf-8")).items()}
    key_file.write_text(json.dumps(key), encoding="utf-8")
    (folder / "structure-sheet.jsonl").write_text("".join(
        json.dumps(dict(line, id=id_of(number[line["id"]]))) + "\n" for line in sheet_lines(folder)), encoding="utf-8")


def drop_first_sample(folder):
    """Takes the first sample on the sheet out of `folder`'s samples.jsonl, as if the run were cut short after the
    sheet was written."""
    first = json.loads((folder / "structure-sheet-key.json").read_text(encoding="utf-8"))["o001"]
    kept = [line for line in (folder / "samples.jsonl").read_text(encoding="utf-8").splitlines()
            if tuple(json.loads(line)[field] for field in first) != tuple(first.values())]
    (folder / "samples.jsonl").write_text("".join(line + "\n" for line in kept), encoding="utf-8")


@pytest.mark.parametrize("spoil, said", [
    (lambda folder: renumbered(folder, id_of=lambda n: int(n) if n == "1" else n), "not a string: 1"),
    (lambda folder: (folder / "structure-sheet.jsonl").unlink(), "structure-sheet.jsonl or its key isn't there"),
    (lambda folder: (folder / "structure-sheet-key.json").unlink(), "structure-sheet.jsonl or its key isn't there"),
    (lambda folder: (folder / "structure-sheet.jsonl").write_text('{"id": "o001",\n', encoding="utf-8"),
     "structure-sheet.jsonl isn't a JSON object a line"),
    (lambda folder: (folder / "structure-sheet.jsonl").write_text('["o001"]\n', encoding="utf-8"),
     "structure-sheet.jsonl isn't a JSON object a line"),
    (lambda folder: (folder / "structure-sheet-key.json").write_text("{", encoding="utf-8"),
     "structure-sheet-key.json isn't a JSON object"),
    (drop_first_sample, "of no sample in samples.jsonl: o001"),
])
def test_the_structure_join_refuses_a_sheet_or_key_missing_malformed_or_of_a_sample_no_longer_there_writing_nothing(
        tmp_path, capsys, spoil, said):
    folder = run_folder(tmp_path)
    graded_sheet(folder)
    spoil(folder)

    assert offer_eval.main(["join", "structure", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert not (folder / OFFER_STRUCTURE_LABELS_FILE).exists()
    assert said in capsys.readouterr().err


def test_the_structure_join_refuses_to_write_over_a_label_file_already_there(tmp_path, capsys):
    folder = run_folder(tmp_path)
    graded_sheet(folder)
    earlier = json.dumps(OFFER_LABELS[0]) + "\n"
    (folder / OFFER_STRUCTURE_LABELS_FILE).write_text(earlier, encoding="utf-8")

    assert offer_eval.main(["join", "structure", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert (folder / OFFER_STRUCTURE_LABELS_FILE).read_text(encoding="utf-8") == earlier
    assert "already exists" in capsys.readouterr().err


# ---- The blind quality grading sheet and its join, and the quality measures they feed ----

TEMPLATE = "Would you like me to compare SepalWidthCm across Species on this Chart?"
ON_SETOSA = "You swept over setosa's points. Shall I compare their petal sizes with the other species'?"
BEHAVIOUR = {case.name: case.behaviour for case in load_cases(CASES_FOLDER)}


def quality_sample(case, label, arm, run, card_text=None, intent=None):
    """A sample of the eval's case `case` under `arm` whose offer, of `card_text`, reached the User, or, with none,
    where the model stayed silent."""
    sampled = fixed(case, label, arm, run, "offer" if card_text else "silent", 2000, 1.0, intent=intent)
    if card_text:
        sampled["line"]["card"] = dict(OFFER, card_text=card_text)
    return sampled


# Under A, a template offer on the scatter's cluster and a silent sample, and an offer on the `silent` case and a
# silent sample; under D, two offers on the cluster, one of them about setosa, a silent sample on the `silent` case,
# and an offer on the heatmap's group.
QUALITY_SAMPLES = [
    quality_sample(SCATTER, "offer", "A", 1, TEMPLATE, "Compare SepalWidthCm across Species."),
    quality_sample(SCATTER, "offer", "A", 2),
    quality_sample("just-started", "silent", "A", 1, TEMPLATE),
    quality_sample("just-started", "silent", "A", 2),
    quality_sample(SCATTER, "offer", "D", 1, ON_SETOSA, "Compare setosa's petals with the rest."),
    quality_sample(SCATTER, "offer", "D", 2, TEMPLATE),
    quality_sample("just-started", "silent", "D", 1),
    quality_sample(HEATMAP, "offer", "D", 1, TEMPLATE),
]


def quality_sheet_lines(folder):
    return [json.loads(line) for line in (folder / "quality-sheet.jsonl").read_text(encoding="utf-8").splitlines()]


def test_the_quality_sheet_lists_every_cases_offer_that_reached_the_user_with_its_card_text_intent_and_behaviour_alone(
        tmp_path):
    """No arm, label, case name, Mark structure or earlier grade: an ID, the Card text, intent and the case's
    behaviour, and the three answers to give."""
    folder = run_folder(tmp_path, QUALITY_SAMPLES)

    assert offer_eval.main(["sheet", "quality", str(folder)]) == 0

    lines = quality_sheet_lines(folder)
    assert all(set(line) == {"id", "card_text", "intent", "behaviour", "would_accept", "reading_right",
                             "task_on_attended"} for line in lines)
    assert all(line["would_accept"] is line["reading_right"] is line["task_on_attended"] is None for line in lines)
    assert sorted((line["card_text"], str(line["intent"]), line["behaviour"]) for line in lines) == sorted([
        (TEMPLATE, "Compare SepalWidthCm across Species.", BEHAVIOUR[SCATTER]),
        (TEMPLATE, "None", BEHAVIOUR["just-started"]),
        (ON_SETOSA, "Compare setosa's petals with the rest.", BEHAVIOUR[SCATTER]),
        (TEMPLATE, "None", BEHAVIOUR[SCATTER]), (TEMPLATE, "None", BEHAVIOUR[HEATMAP])])


def test_the_quality_sheets_order_and_ids_are_the_same_each_time_it_is_written_whatever_order_the_samples_came_in(
        tmp_path):
    first = run_folder(tmp_path / "first", QUALITY_SAMPLES)
    again = run_folder(tmp_path / "again", QUALITY_SAMPLES[::-1])

    for folder in (first, again):
        assert offer_eval.main(["sheet", "quality", str(folder)]) == 0

    for written in ("quality-sheet.jsonl", "quality-sheet-key.json"):
        assert (first / written).read_text(encoding="utf-8") == (again / written).read_text(encoding="utf-8")


# A blind grader's answers, would_accept, reading_right and task_on_attended, by each offer's Card text, intent and
# behaviour: only D's offer about setosa is on what the User did.
GRADES = {
    (TEMPLATE, "Compare SepalWidthCm across Species.", BEHAVIOUR[SCATTER]): ("yes", "no", "no"),
    (TEMPLATE, None, BEHAVIOUR["just-started"]): ("no", "no", "no"),
    (ON_SETOSA, "Compare setosa's petals with the rest.", BEHAVIOUR[SCATTER]): ("yes", "yes", "yes"),
    (TEMPLATE, None, BEHAVIOUR[SCATTER]): ("no", "no", "no"),
    (TEMPLATE, None, BEHAVIOUR[HEATMAP]): ("no", "no", "no"),
}
QUESTIONS = ("would_accept", "reading_right", "task_on_attended")


def graded_quality_sheet(folder, change=lambda lines: lines):
    """Writes `folder`'s quality sheet and grades it as GRADES says, then passes its lines through `change` before
    saving them."""
    assert offer_eval.main(["sheet", "quality", str(folder)]) == 0
    lines = [dict(line, **dict(zip(QUESTIONS, GRADES[line["card_text"], line["intent"], line["behaviour"]])))
             for line in quality_sheet_lines(folder)]
    (folder / "quality-sheet.jsonl").write_text("".join(json.dumps(line) + "\n" for line in change(lines)),
                                                encoding="utf-8")


def quality_label(case, arm, run, card_text, intent, would_accept, reading_right, task_on_attended):
    return {"case": case, "arm": arm, "run": run, "sample": 1, "card_text": card_text, "intent": intent,
            "would_accept": would_accept, "reading_right": reading_right, "task_on_attended": task_on_attended,
            "grader": "claude-opus-5-5"}


def test_the_quality_join_writes_each_graded_offers_three_answers_keyed_by_its_sample_with_its_grader(tmp_path):
    folder = run_folder(tmp_path, QUALITY_SAMPLES)
    graded_quality_sheet(folder)

    assert offer_eval.main(["join", "quality", str(folder), "--grader", "claude-opus-5-5"]) == 0

    assert offer_eval.read_labels(folder / "quality-labels.jsonl") == [
        quality_label(SCATTER, "A", 1, TEMPLATE, "Compare SepalWidthCm across Species.", "yes", "no", "no"),
        quality_label("just-started", "A", 1, TEMPLATE, None, "no", "no", "no"),
        quality_label(SCATTER, "D", 1, ON_SETOSA, "Compare setosa's petals with the rest.", "yes", "yes", "yes"),
        quality_label(SCATTER, "D", 2, TEMPLATE, None, "no", "no", "no"),
        quality_label(HEATMAP, "D", 1, TEMPLATE, None, "no", "no", "no"),
    ]


@pytest.mark.parametrize("change, said", [
    (lambda lines: lines[1:], "missing: o001"),
    (lambda lines: lines + [dict(lines[0], id="o999")], "not in the key: o999"),
    (lambda lines: lines + [lines[2]], "given more than once: o003"),
    (lambda lines: [dict(lines[0], reading_right="maybe")] + lines[1:], "reading_right yes, no"),
    (lambda lines: [dict(lines[0], task_on_attended=None)] + lines[1:], "task_on_attended yes, no: o001"),
])
def test_the_quality_join_refuses_a_sheet_with_an_id_missing_extra_or_twice_or_an_answer_not_yes_or_no_writing_nothing(
        tmp_path, capsys, change, said):
    folder = run_folder(tmp_path, QUALITY_SAMPLES)
    graded_quality_sheet(folder, change)

    assert offer_eval.main(["join", "quality", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert not (folder / "quality-labels.jsonl").exists()
    assert said in capsys.readouterr().err


def test_the_quality_join_refuses_to_write_over_a_label_file_already_there(tmp_path, capsys):
    folder = run_folder(tmp_path, QUALITY_SAMPLES)
    graded_quality_sheet(folder)
    (folder / "quality-labels.jsonl").write_text("earlier\n", encoding="utf-8")

    assert offer_eval.main(["join", "quality", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert (folder / "quality-labels.jsonl").read_text(encoding="utf-8") == "earlier\n"
    assert "already exists" in capsys.readouterr().err


D_SHOWN = "View Capture + the faced Chart's front and side"


def test_the_reports_drawn_after_the_quality_join_give_each_arms_yes_share_per_question_per_label_and_accepted_offer_rate(
        tmp_path):
    """The accepted offer rate is over all of an arm's samples on `offer` cases, a sample with no offer counting in
    its denominator; an offer with no grade is left out of every share, and counted. The graders are named."""
    folder = run_folder(tmp_path, QUALITY_SAMPLES)
    graded_quality_sheet(folder)
    assert offer_eval.main(["join", "quality", str(folder), "--grader", "claude-opus-5-5"]) == 0
    labels = (folder / "quality-labels.jsonl").read_text(encoding="utf-8").splitlines()
    # The heatmap's offer left ungraded.
    (folder / "quality-labels.jsonl").write_text("\n".join(labels[:-1]) + "\n", encoding="utf-8")

    write_results(folder, [], read_samples(folder / "samples.jsonl"))

    assert block(
        "By the quality grades, leaving out 1 offer that reached the User and wasn't graded:",
        "",
        "| Arm | Images | Label | `would_accept` yes | `reading_right` yes | `task_on_attended` yes |",
        "|---|---|---|---|---|---|",
        "| A | none (text only) | `offer` | 1/1 (100%) | 0/1 (0%) | 0/1 (0%) |",
        "| A | none (text only) | `silent` | 0/1 (0%) | 0/1 (0%) | 0/1 (0%) |",
        "| D | " + D_SHOWN + " | `offer` | 1/2 (50%) | 1/2 (50%) | 1/2 (50%) |",
        "| D | " + D_SHOWN + " | `silent` | none | none | none |",
        "",
        "| Arm | Images | Accepted offer rate, `offer` | Offers not graded, left out |",
        "|---|---|---|---|",
        "| A | none (text only) | 1/2 (50%) | 0 |",
        "| D | " + D_SHOWN + " | 1/2 (50%) | 1 |",
        "",
        "Graded by `claude-opus-5-5`. " + offer_eval.LLM_JUDGE,
    ) in (folder / "report.md").read_text(encoding="utf-8")
    page = (folder / "report.html").read_text(encoding="utf-8")
    assert "Accepted offer rate, <code>offer</code>" in page
    assert "<td>D</td><td>" + escape(D_SHOWN) + "</td><td>1/2 (50%)</td><td>1</td>" in page
    assert "Graded by <code>claude-opus-5-5</code>. " + escape(offer_eval.LLM_JUDGE) in page


def test_no_verdict_but_176s_reads_the_quality_grades_and_with_none_the_reports_say_so():
    labels = [quality_label(SCATTER, "A", 1, TEMPLATE, "Compare SepalWidthCm across Species.", "yes", "no", "no")]
    graded, ungraded = report(QUALITY_SAMPLES, quality_labels=labels), report(QUALITY_SAMPLES)

    before_176 = "## The decision rule on the examples settings (#176)"
    assert graded.split(before_176)[0] == ungraded.split(before_176)[0]
    assert graded.split("## Offer quality")[0] != ungraded.split("## Offer quality")[0]
    assert graded != ungraded
    assert "No offer is graded for quality yet" in ungraded
    assert "No offer is graded for quality yet" in report_html(QUALITY_SAMPLES, [], {})


# ---- The calibration sheet (#192): a blind, stratified sample of a graded run's offers, and its join ----

def calibration_sample(run, label, arm, examples, card_text):
    """An offer that reached the User, with the Pace Facts on, under `arm` and the examples setting `examples`."""
    sampled = quality_sample(SCATTER if label == "offer" else "just-started", label, arm, run, card_text)
    return dict(sampled, give_pace_facts=True, examples=examples)


# Three offers in each of the eight arm × setting × label strata, and one more with the Card text of the first, which
# the earlier pass also graded.
STRATA = [(arm, examples, label) for arm in ("A", "D") for examples in ("current", "attended")
          for label in ("offer", "silent")]
CALIBRATION_SAMPLES = [calibration_sample(n, label, arm, examples, "Card " + str(n))
                       for n, (arm, examples, label) in enumerate(STRATA * 3, start=1)] + [
    calibration_sample(25, "offer", "D", "attended", "Card 1")]
EARLIER_GRADED = [quality_label(SCATTER, "D", 1, "Card 1", None, "yes", "yes", "yes"),
                  quality_label(SCATTER, "D", 2, "Card 9", None, "no", "no", "no")]


def calibration_folders(tmp_path, samples=CALIBRATION_SAMPLES):
    """A run's folder holding `samples` and its quality sheet, graded `yes` throughout, and its key; and an earlier
    run's folder holding EARLIER_GRADED."""
    run, earlier = run_folder(tmp_path / "run", samples), tmp_path / "earlier"
    assert offer_eval.main(["sheet", "quality", str(run)]) == 0
    lines = [dict(line, **dict.fromkeys(QUESTIONS, "yes")) for line in quality_sheet_lines(run)]
    (run / "quality-sheet.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    earlier.mkdir()
    (earlier / "quality-labels.jsonl").write_text("".join(json.dumps(label) + "\n" for label in EARLIER_GRADED),
                                                  encoding="utf-8")
    return run, earlier


def calibration_key(out):
    return json.loads((out / "calibration-sheet-key.json").read_text(encoding="utf-8"))


def test_the_calibration_sheet_draws_each_arm_setting_and_label_alike_and_every_offer_an_earlier_pass_graded(
        tmp_path, monkeypatch):
    """The draw is from the offers the earlier pass didn't grade, as evenly across the strata as it can; then every
    offer of a (case, Card text) the earlier pass graded is added, however many there are."""
    monkeypatch.setattr(offer_eval, "CALIBRATION_ROWS", 8)
    run, earlier = calibration_folders(tmp_path)

    assert offer_eval.main(["calibration-sheet", str(run), str(earlier), str(tmp_path / "out")]) == 0

    rows = calibration_key(tmp_path / "out").values()
    drawn = [row for row in rows if row["card_text"] not in ("Card 1", "Card 9")]
    named = {"current": "", "attended": " + attended examples"}
    assert sorted((row["arm"], row["label"]) for row in drawn) == sorted(
        (arm + " + Pace Facts" + named[examples], label) for arm, examples, label in STRATA)
    assert sorted((row["card_text"], row["run"]) for row in rows if row not in drawn) == [
        ("Card 1", 1), ("Card 1", 25), ("Card 9", 9)]


def calibration_rows(out, name="calibration-sheet.csv"):
    with (out / name).open(encoding="utf-8", newline="") as sheet:
        return list(csv.reader(sheet))


def test_the_calibration_sheet_is_drawn_the_same_each_time_whatever_order_the_samples_came_in(tmp_path, monkeypatch):
    monkeypatch.setattr(offer_eval, "CALIBRATION_ROWS", 5)
    for name, samples in (("first", CALIBRATION_SAMPLES), ("again", CALIBRATION_SAMPLES[::-1])):
        run, earlier = calibration_folders(tmp_path / name, samples)
        assert offer_eval.main(["calibration-sheet", str(run), str(earlier), str(tmp_path / name / "out")]) == 0

    for written in ("calibration-sheet.csv", "calibration-sheet-key.json"):
        assert ((tmp_path / "first" / "out" / written).read_text(encoding="utf-8") ==
                (tmp_path / "again" / "out" / written).read_text(encoding="utf-8"))


def test_the_calibration_sheet_shows_the_quality_sheets_fields_and_rubric_and_no_arm_setting_or_earlier_grade(
        tmp_path, capsys):
    run, earlier = calibration_folders(tmp_path)

    assert offer_eval.main(["calibration-sheet", str(run), str(earlier), str(tmp_path / "out")]) == 0

    header, *rows = calibration_rows(tmp_path / "out")
    assert header == [field for field in quality_sheet_lines(run)[0]]
    assert len(rows) == len(quality_sheet_lines(run)) == 25
    assert sorted(row[1] for row in rows) == sorted(s["line"]["card"]["card_text"] for s in CALIBRATION_SAMPLES)
    assert all(re.fullmatch(r"c\d{3}", row[0]) and row[2] == "" and
               row[3] in (BEHAVIOUR[SCATTER], BEHAVIOUR["just-started"]) and row[4:] == ["", "", ""] for row in rows)
    rubric = offer_eval.SHEETS["quality"].how
    assert (tmp_path / "out" / "calibration-sheet-how.txt").read_text(encoding="utf-8") == rubric + "\n"
    assert rubric in capsys.readouterr().out


def filled_calibration(tmp_path, grader, change=lambda rows: rows):
    """Draws the calibration sheet into `tmp_path`/out and fills a copy, `calibration-sheet-<grader>.csv`, `yes` to
    every question on an even-numbered Card and `no` on an odd one, passing its rows through `change` before saving."""
    run, earlier = calibration_folders(tmp_path)
    out = tmp_path / "out"
    assert offer_eval.main(["calibration-sheet", str(run), str(earlier), str(out)]) == 0
    header, *rows = calibration_rows(out)
    rows = [row[:4] + [("no", "yes")[int(row[1].split()[1]) % 2 == 0]] * 3 for row in rows]
    filled = out / ("calibration-sheet-" + grader + ".csv")
    with filled.open("w", encoding="utf-8", newline="") as sheet:
        csv.writer(sheet).writerows([header] + change(rows))
    return filled


def test_a_filled_calibration_sheet_joins_back_by_id_onto_its_offers_in_a_label_file_for_its_grader_alone(tmp_path):
    first = filled_calibration(tmp_path, "agent-grader")

    assert offer_eval.main(["calibration-join", str(first), "--grader", "agent-grader"]) == 0
    assert offer_eval.main(["calibration-join", str(first), "--grader", "claude-opus-5-5-pass-1"]) == 0

    key = calibration_key(tmp_path / "out")
    for grader in ("agent-grader", "claude-opus-5-5-pass-1"):
        labels = offer_eval.read_labels(tmp_path / "out" / ("calibration-labels-" + grader + ".jsonl"))
        assert [label["id"] for label in labels] == sorted(key)
        for label in labels:
            even = int(label["card_text"].split()[1]) % 2 == 0
            assert label == {"id": label["id"], **key[label["id"]], **dict.fromkeys(QUESTIONS, ("no", "yes")[even]),
                             "grader": grader}


@pytest.mark.parametrize("change, said", [
    (lambda rows: rows[1:], "missing: "),
    (lambda rows: rows + [["c999"] + rows[0][1:]], "not in the key: c999"),
    (lambda rows: rows + [rows[2]], "given more than once: "),
    (lambda rows: [rows[0][:4] + ["yes", "maybe", "no"]] + rows[1:], "reading_right yes, no"),
    (lambda rows: [rows[0][:4] + ["yes", "no", ""]] + rows[1:], "task_on_attended yes, no: "),
])
def test_the_calibration_join_refuses_a_sheet_with_an_id_missing_extra_or_twice_or_an_answer_not_yes_or_no_writing_nothing(
        tmp_path, capsys, change, said):
    filled = filled_calibration(tmp_path, "agent-grader", change)

    assert offer_eval.main(["calibration-join", str(filled), "--grader", "agent-grader"]) == 1

    assert not (tmp_path / "out" / "calibration-labels-agent-grader.jsonl").exists()
    assert said in capsys.readouterr().err


def test_the_calibration_join_refuses_to_write_over_a_graders_labels_already_there(tmp_path, capsys):
    filled = filled_calibration(tmp_path, "agent-grader")
    (tmp_path / "out" / "calibration-labels-agent-grader.jsonl").write_text("earlier\n", encoding="utf-8")

    assert offer_eval.main(["calibration-join", str(filled), "--grader", "agent-grader"]) == 1

    assert (tmp_path / "out" / "calibration-labels-agent-grader.jsonl").read_text(encoding="utf-8") == "earlier\n"
    assert "already exists" in capsys.readouterr().err


# ---- The grader agreement (#193): each rubric field's agreement between graders, against a bar fixed in code ----

AGENT, PASS_1, PASS_2 = "agent-grader", "claude-opus-5-5-pass-1", "claude-opus-5-5-pass-2"


def graded(grader, answers, field="would_accept"):
    """`grader`'s calibration labels, a row per letter of `answers`, `y` or `n`, answering `field`, and `yes` to the
    other questions."""
    return [{"id": "c%03d" % n, **dict.fromkeys(QUESTIONS, "yes"), field: {"y": "yes", "n": "no"}[answer],
             "grader": grader} for n, answer in enumerate(answers, start=1)]


def agreement_on(agent, pass_1, pass_2, field="would_accept"):
    """The agreement on `field` when the agent grader and the two Claude passes answer it as `agent`, `pass_1` and
    `pass_2` say."""
    return offer_eval.grader_agreement({AGENT: graded(AGENT, agent, field), PASS_1: graded(PASS_1, pass_1, field),
                                        PASS_2: graded(PASS_2, pass_2, field)})[field]


@pytest.mark.parametrize("answers, kappa", [("yynny", 1), ("yyyyy", None)])
def test_graders_answering_alike_agree_on_every_row_and_the_field_carries_a_rule(answers, kappa):
    """Kappa is 1 where the answers vary, and undefined where every grader gives one and the same answer throughout."""
    for field in QUESTIONS:
        of = agreement_on(answers, answers, answers, field)

        assert of.pairs == {pair: offer_eval.Agreement(5, 5, kappa)
                            for pair in ((AGENT, PASS_1), (AGENT, PASS_2), (PASS_1, PASS_2))}
        assert of.carries_rule


def test_a_claude_pass_answering_every_row_against_the_agent_grader_agrees_on_none_and_the_field_carries_no_rule():
    of = agreement_on("ynyn", "nyny", "ynyn")

    assert of.pairs[AGENT, PASS_1] == of.pairs[PASS_1, PASS_2] == offer_eval.Agreement(0, 4, -1)
    assert of.pairs[AGENT, PASS_2] == offer_eval.Agreement(4, 4, 1)
    assert not of.carries_rule


def test_kappa_corrects_raw_agreement_for_the_agreement_chance_gives():
    """The worked example on Wikipedia's Cohen's kappa page: of 50 rows, 20 both `yes`, 15 both `no`, 5 `yes` then
    `no` and 10 `no` then `yes`, so 70% alike where chance gives 50%: kappa 0.4."""
    agent, pass_1 = "y" * 20 + "y" * 5 + "n" * 10 + "n" * 15, "y" * 20 + "n" * 5 + "y" * 10 + "n" * 15

    assert agreement_on(agent, pass_1, agent).pairs[AGENT, PASS_1] == offer_eval.Agreement(35, 50, Fraction(2, 5))


@pytest.mark.parametrize("pass_1, pass_2, agreed, carries_rule", [
    ("n" * 5 + "y" * 15, "n" * 5 + "y" * 15, (15, 15, 20), False),
    ("n" * 4 + "y" * 16, "n" * 4 + "y" * 16, (16, 16, 20), True),
    ("n" * 3 + "y" * 17, "n" * 3 + "y" * 17, (17, 17, 20), True),
    ("y" * 20, "n" * 5 + "y" * 15, (20, 15, 15), False),
    ("y" * 20, "n" * 4 + "y" * 16, (20, 16, 16), False),
    ("nn" + "y" * 18, "y" * 18 + "nn", (18, 18, 16), False),
    ("nn" + "y" * 18, "y" * 19 + "n", (18, 19, 17), True),
    ("n" + "y" * 19, "y" * 19 + "n", (19, 19, 18), True),
])
def test_a_field_carries_a_rule_only_if_each_pass_agrees_with_the_agent_grader_on_80_percent_and_with_each_other_on_85(
        pass_1, pass_2, agreed, carries_rule):
    """Of 20 rows, 16 alike is 80% and 17 is 85%, so each bar is met exactly, missed by a row and passed by a row."""
    of = agreement_on("y" * 20, pass_1, pass_2)

    assert tuple(of.pairs[pair].agreed for pair in ((AGENT, PASS_1), (AGENT, PASS_2), (PASS_1, PASS_2))) == agreed
    assert of.carries_rule == carries_rule


def joined_calibration(tmp_path):
    """The calibration sheet of calibration_folders, joined for the agent grader as filled_calibration fills it, for
    the first Claude pass the same, and for the second the same but `would_accept` turned round on every row; and the
    run's quality sheet, `yes` throughout, joined as #183's labels."""
    agent = filled_calibration(tmp_path, AGENT)
    header, *rows = calibration_rows(tmp_path / "out", agent.name)
    turned = [row[:4] + [{"yes": "no", "no": "yes"}[row[4]]] + row[5:] for row in rows]
    for grader, answered in ((AGENT, rows), (PASS_1, rows), (PASS_2, turned)):
        filled = tmp_path / "out" / ("calibration-sheet-" + grader + ".csv")
        with filled.open("w", encoding="utf-8", newline="") as sheet:
            csv.writer(sheet).writerows([header] + answered)
        assert offer_eval.main(["calibration-join", str(filled), "--grader", grader]) == 0
    assert offer_eval.main(["join", "quality", str(tmp_path / "run"), "--grader", "claude-opus-5-5"]) == 0


def test_the_agreement_report_gives_each_fields_agreement_and_kappa_per_pair_its_verdict_and_the_earlier_passes_grades(
        tmp_path, capsys):
    joined_calibration(tmp_path)

    assert offer_eval.main(["calibration-agreement", str(tmp_path / "run"), str(tmp_path / "earlier"),
                            str(tmp_path / "out")]) == 0

    report = (tmp_path / "out" / "calibration-agreement.md").read_text(encoding="utf-8")
    assert str(tmp_path / "out" / "calibration-agreement.md") in capsys.readouterr().out
    assert all(said in report for said in offer_eval.RULE_AGREEMENT + offer_eval.LEADS_TO_AGREEMENT)
    lines = report.splitlines()
    # 12 of the 25 Cards are even-numbered, answered `yes`, so turned round, chance agrees on 312/625 of rows and
    # kappa is -312/313.
    assert "| `would_accept` | agent-grader and claude-opus-5-5-pass-1 | 25/25 (100%) | 1.00 | 80% | yes |" in lines
    assert "| `would_accept` | agent-grader and claude-opus-5-5-pass-2 | 0/25 (0%) | -1.00 | 80% | no |" in lines
    assert ("| `would_accept` | claude-opus-5-5-pass-1 and claude-opus-5-5-pass-2 | 0/25 (0%) | -1.00 | 85% | no |"
            in lines)
    assert ("| `task_on_attended` | claude-opus-5-5-pass-1 and claude-opus-5-5-pass-2 | 25/25 (100%) | 1.00 | 85% "
            "| yes |" in lines)
    assert "- `would_accept`: " + offer_eval.CARRIES_NO_RULE in lines
    assert "- `reading_right`: " + offer_eval.CARRIES_RULE in lines
    assert "- `task_on_attended`: " + offer_eval.CARRIES_RULE in lines
    # Card 1, odd-numbered, so `no` by the agent grader, `yes` by the earlier pass and #183's; Card 9 `no` by the
    # earlier pass. The offers the earlier pass didn't grade aren't listed.
    key = calibration_key(tmp_path / "out")
    listed = [line for line in lines if re.match(r"\| c\d{3} \|", line)]
    assert sorted(listed) == sorted(
        "| " + i + " | " + SCATTER + " | " + row["card_text"] + " | no | " + earlier + " | yes |"
        for i, row in key.items() if row["card_text"] in ("Card 1", "Card 9")
        for earlier in ["yes" if row["card_text"] == "Card 1" else "no"] for _ in QUESTIONS)


def test_the_agreement_report_waits_for_every_graders_labels(tmp_path, capsys):
    filled = filled_calibration(tmp_path, AGENT)
    assert offer_eval.main(["calibration-join", str(filled), "--grader", AGENT]) == 0

    assert offer_eval.main(["calibration-agreement", str(tmp_path / "run"), str(tmp_path / "earlier"),
                            str(tmp_path / "out")]) == 1

    assert "calibration-labels-claude-opus-5-5-pass-1.jsonl" in capsys.readouterr().err
    assert not (tmp_path / "out" / "calibration-agreement.md").exists()


# ---- #126's decision rule against A, from hand-built tallies ----

def arm(structure, cluster_focus=10, offered=18, silent_offered=2, tokens=3000, n=20):
    """What #126's rule reads of an arm: of n samples each, `structure` whose Observation says its member's expected
    structure, `cluster_focus` whose focus identifies the Reference Region, `offered` of the `offer` cases' samples
    reaching the User and `silent_offered` of the `silent` cases'; and its median prompt tokens per moment. With
    n = 20, each sample is 5 points."""
    return AgainstA(Tally(structure, n), Tally(cluster_focus, n), Tally(offered, n), Tally(silent_offered, n), tokens)


def test_an_arm_whose_structure_match_is_more_than_5_points_above_as_and_50_percent_beats_a():
    """H, 75%, is 20 points above A's 55% and 25 above 50%, and within 5 points of A everywhere else."""
    decided = decide_against_a({"A": arm(11, tokens=2000), "H": arm(15, cluster_focus=9, offered=17, silent_offered=3)})

    assert (decided.winner, decided.tied, decided.ruled_out) == ("H", ("H",), {})


def test_an_arm_more_than_5_points_above_a_below_50_percent_loses_to_the_floor_and_with_none_beating_a_a_wins():
    """A is at 30%; H, at 50%, is 20 points above it, but not more than 5 above 50%, as always saying one structure
    would be; H0, at 55%, is 5 points above 50%, which is not more than 5."""
    decided = decide_against_a({"A": arm(6), "H0": arm(11), "H": arm(10)})

    assert (decided.winner, decided.tied) == ("A", ())
    assert decided.ruled_out == {"H0": ("its structure match, 55%, isn't more than 5 points above 50%",),
                                 "H": ("its structure match, 50%, isn't more than 5 points above 50%",)}


def test_an_arm_not_more_than_5_points_above_as_structure_match_doesnt_beat_a():
    """D, at 75%, is 5 points above A's 70%; D-obs, at 60%, 10 points below. Both are well above 50%."""
    decided = decide_against_a({"A": arm(14), "D": arm(15), "D-obs": arm(12)})

    assert decided == ("A", (), {
        "D": ("its structure match is 5 points above A's, not more than 5 points above",),
        "D-obs": ("its structure match is 10 points below A's, not more than 5 points above",)})


@pytest.mark.parametrize("measured, why", [
    (arm(16, cluster_focus=8), "its cluster focus match is 10 points below A's"),
    (arm(16, offered=16), "its offer rate on `offer` cases is 10 points below A's"),
    (arm(16, silent_offered=4), "its offer rate on `silent` cases is 10 points above A's"),
], ids=["cluster focus match", "offer", "silent"])
def test_each_guardrail_more_than_5_points_the_wrong_side_of_as_rules_an_arm_out(measured, why):
    """H's structure match, 80%, would beat A's 50%; H0 is 5 points the wrong side of A on every guardrail, which is
    not more than 5, so beats A."""
    decided = decide_against_a({"A": arm(10), "H0": arm(16, cluster_focus=9, offered=17, silent_offered=3),
                                "H": measured})

    assert (decided.winner, decided.ruled_out) == ("H0", {"H": (why,)})


@pytest.mark.parametrize("unscored", ["structure", "cluster_focus", "offer", "silent"])
@pytest.mark.parametrize("under", ["A", "H"])
def test_with_a_condition_this_run_scored_nothing_of_under_a_or_an_arm_there_is_no_verdict(unscored, under):
    """No verdict with nothing to score: a run narrowed to some cases can't say A wins, nor that an arm beats it."""
    measured = {"A": arm(10), "H0": arm(16), "H": arm(17)}
    measured[under] = measured[under]._replace(**{unscored: Tally(0, 0)})

    assert decide_against_a(measured) == (None, (), {})


def test_what_the_run_didnt_cover_is_each_condition_scored_nothing_of_by_arm():
    measured = {"A": arm(10)._replace(cluster_focus=Tally(0, 0)), "D": arm(12),
                "H": arm(16)._replace(offer=Tally(0, 0), silent=Tally(0, 0))}

    assert not_covered(measured) == {"A": ("cluster focus match",),
                                     "H": ("the offer rate on `offer` cases", "the offer rate on `silent` cases")}


def test_arms_beating_a_within_5_points_of_the_best_tie_and_the_one_sending_the_fewest_image_tokens_wins():
    """H is best at 85%; H0 at 80% and D-obs at 85% are within 5 points, and D-obs sends the fewest image tokens; D,
    at 75%, beats A but is 10 points behind; D-noise, at 85% and fewest tokens of all, is ruled out."""
    decided = decide_against_a({"A": arm(10, tokens=2000), "D": arm(15, tokens=2500), "D-obs": arm(17, tokens=2600),
                                "D-noise": arm(17, offered=10, tokens=2100), "H0": arm(16, tokens=2700),
                                "H": arm(17, tokens=2800)})

    assert (decided.winner, decided.tied, list(decided.ruled_out)) == ("D-obs", ("D-obs", "H0", "H"), ["D-noise"])


def test_with_nothing_to_score_there_is_no_verdict():
    """No A to hold the arms against, A measuring no minimal pair, an arm measuring none, or no other arm."""
    no_pair = arm(0)._replace(structure=Tally(0, 0))

    assert decide_against_a({}) == (None, (), {})
    assert decide_against_a({"H": arm(16)}) == (None, (), {})
    assert decide_against_a({"A": no_pair, "H": arm(16)}) == (None, (), {})
    assert decide_against_a({"A": arm(10), "H": no_pair}) == (None, (), {})
    assert decide_against_a({"A": arm(10)}) == (None, (), {})


def focus(matched, n=20):
    """A cluster focus match of `matched` of n samples: with n = 20, each sample is 5 points."""
    return Tally(matched, n)


@pytest.mark.parametrize("measured, holds, said", [
    ({"A": focus(10), "D": focus(5), "D-obs": focus(9)}, True,
     "D-obs is 5 points below A, while D is 25 points below A."),
    ({"A": focus(10), "D": focus(5), "D-obs": focus(6)}, False,
     "D is 25 points below A, but D-obs is 20 points below A, not within 5 points of A."),
    ({"A": focus(10), "D": focus(9), "D-obs": focus(10)}, False,
     "D is 5 points below A, not more than 5 points below, so there's no loss for D-obs to explain."),
    ({"A": focus(10), "D": focus(5)}, None,
     "this run didn't score cluster focus match under each of A, D and D-obs."),
], ids=["holds", "d-obs falls too", "d doesn't fall", "no d-obs"])
def test_the_diagnosis_reads_images_hurting_the_judgement_from_d_obs_within_5_points_of_a_while_d_falls(
        measured, holds, said):
    assert diagnose(measured)[0] == (holds, said)


@pytest.mark.parametrize("measured, holds, said", [
    ({"A": focus(10), "D": focus(5), "D-noise": focus(4)}, True,
     "D-noise is 30 points below A, within 5 points of D, which is 25 points below A."),
    ({"A": focus(10), "D": focus(5), "D-noise": focus(10)}, False,
     "D is 25 points below A, but D-noise is level with A, not more than 5 points below A."),
    ({"A": focus(10), "D": focus(5), "D-noise": focus(1)}, False,
     "D is 25 points below A, but D-noise is 45 points below A, more than 5 points from D."),
    ({"A": focus(10), "D": focus(11), "D-noise": focus(4)}, False,
     "D is 5 points above A, not more than 5 points below, so there's no fall for D-noise to match."),
    ({"A": focus(10), "D": focus(5), "D-noise": focus(0, n=0)}, None,
     "this run didn't score cluster focus match under each of A, D and D-noise."),
], ids=["holds", "d-noise keeps a's", "d-noise falls further", "d doesn't fall", "d-noise scored nothing"])
def test_the_diagnosis_reads_image_tokens_doing_harm_from_d_noise_falling_like_d(measured, holds, said):
    assert diagnose(measured)[1] == (holds, said)


# ---- #126's decision rule against A and the diagnosis, in the reports ----

def on_pairs(arm_name, right, n=20, tokens=2000, observation_tokens=2500):
    """Under `arm_name`, n samples of the minimal pair PAIR, alternately its `apart` and `among` member, the first
    `right` whose Observation says the member's expected structure and the rest the other, each moment costing
    `observation_tokens` for the Observation's call and `tokens` for the judgement's. With n = 20, each sample is 5
    points."""
    lines = []
    for i in range(n):
        structure = ("apart", "among")[i % 2]
        says = structure if i < right else ("among" if structure == "apart" else "apart")
        lines.append(fixed(PAIR + "-" + structure, "offer", ARMS[arm_name].image_set, 1, "silent", tokens, 1.0,
                           sample=i + 1, observation=STANDS_APART if says == "apart" else STANDS_AMONG, arm=arm_name,
                           observation_tokens=observation_tokens, pair=PAIR, expected_structure=structure))
    return lines


def standing_under(arm_name, *args, tokens=2000, **kwargs):
    """`standing`, under the arm `arm_name`, which may share its image set with another, each moment costing `tokens`
    prompt tokens."""
    samples = [dict(s, arm=arm_name, image_set=ARMS[arm_name].image_set) for s in standing(arm_name, *args, **kwargs)]
    for sample in samples:
        sample["line"]["usage"]["prompt_tokens"] = tokens
    return samples


def costing(arm_name, tokens, matched_on_pairs):
    """An arm's samples, the cluster and `silent` cases' as `standing` gives them at 10, 18 and 2, and the minimal
    pair's with `matched_on_pairs` right, every moment costing `tokens` prompt tokens, its calls' together."""
    return standing_under(arm_name, 10, 18, 2, tokens=tokens) + on_pairs(arm_name, matched_on_pairs,
                                                                         tokens=tokens - 500, observation_tokens=500)


RULE_AGAINST_A_TEXT = [
    "1. The main measure is structure match on the minimal pairs: the share of their samples whose Observation says "
    "correctly whether the Marks the sweep went over stand apart from the rest of the Chart's Marks or among them. "
    "Each arm is held against A, text only, which is posted the same request text for both members of a pair.",
    "2. An arm beats A only if all of these hold: its structure match is more than 5 points above both A's and 50%, "
    "so an arm always saying one structure, right on half, can't pass; its cluster focus match, over both cluster "
    "cases, is no more than 5 points below A's; and, on the existing cases alone, minimal pairs left out, its offer "
    "rate on `offer` cases is no more than 5 points below A's, and its offer rate on `silent` cases no more than 5 "
    "points above.",
    "3. Of the arms that beat A, those within 5 points of the best structure match are a tie, won by the one sending "
    "the fewest image tokens: the lowest median prompt tokens per moment, the Observation's call and the judgement's "
    "together, over all its samples. Every arm is sent the same text history, so what an arm's median is above A's "
    "is mostly its images' tokens. If no arm beats A, A wins, and the agent would send no images.",
    "4. There's no verdict with nothing to score: when A wasn't measured, no other arm was, or this run scored "
    "nothing of one of those conditions under A or under another arm, structure match on the minimal pairs, cluster "
    "focus match, or the offer rate on `offer` or on `silent` cases, as a run narrowed to some cases does. The verdict "
    "then names what the run didn't cover.",
    "",
    "Points are percentage points of a match rate or an offer rate. The rule was fixed in code before any run "
    "(#126). After the pilot, #137, and before the full run, two things it measures changed, and the rule didn't: the "
    "Attention Picture draws the Marks the User's tooltip showed in red and the rest as drawn, where it brightened "
    "them and faded the rest, and the Observation's added question asks whether those Marks are set apart from the "
    "Chart's other Marks or mixed in among them, always one of the two, where it offered apart, at an edge or among. "
    "Asked of the minimal pairs' pictures alone, the model called almost every member's Marks among the rest under "
    "the faded highlight, and told the members apart under the red one; see "
    "https://github.com/OpenCIVAN/Proactive-VLM/issues/126. #107's rule between image sets, below, is kept for "
    "comparison with #99's runs.",
]

# A, D, D-obs and H on the cluster cases and a `silent` case, and on the minimal pair: H, 80% on structure match, beats
# A's 50%; D-obs, 55%, is 5 points above A and 50%, neither more than 5; D is level with A on structure match and 25
# points below on cluster focus match, and D-obs 5 points below.
AGAINST_A_SAMPLES = (standing_under("A", 10, 18, 2) + standing_under("D", 5, 18, 2) +
                     standing_under("D-obs", 9, 18, 2) + standing_under("H", 10, 18, 2) +
                     on_pairs("A", 10) + on_pairs("D", 10) + on_pairs("D-obs", 11) + on_pairs("H", 16))


def test_report_md_gives_126s_rule_its_verdict_and_the_diagnosis_after_141s_then_107s_rule():
    text = report(AGAINST_A_SAMPLES)

    assert text.index("## The verdict on the Structure Fact") < text.index("## The decision rule against A (#126)")
    assert text[text.index("## The decision rule against A (#126)"):].startswith(block(
        "## The decision rule against A (#126)",
        "",
        *RULE_AGAINST_A_TEXT,
        "",
        "## The verdict against A",
        "",
        "Verdict: H beats A. Its structure match, 16/20 (80%), is more than 5 points above both A's, 10/20 (50%), and "
        "50%, and it's within 5 points of A on cluster focus match and both offer rates; no other arm that beats A is "
        "within 5 points of it.",
        "",
        "Doesn't beat A:",
        "",
        "- D: its structure match is level with A's, not more than 5 points above; its structure match, 50%, isn't "
        "more than 5 points above 50%; its cluster focus match is 25 points below A's.",
        "- D-obs: its structure match is 5 points above A's, not more than 5 points above; its structure match, 55%, "
        "isn't more than 5 points above 50%.",
        "",
        "## The diagnosis",
        "",
        "What D-obs and D-noise show, on cluster focus match over both cluster cases, against A, text only, each with "
        "the case-level p of the difference, an exact two-sided sign-flip test over each case both arms scored, one's "
        "rate on it minus the other's, and how many cases it rests on. Neither reading decides the verdict.",
        "",
        "| Arm | Images | Cluster focus match | Against A |",
        "|---|---|---|---|",
        "| A | none (text only) | 10/20 (50%) | baseline |",
        "| D | View Capture + the faced Chart's front and side | 5/20 (25%) | 25 points below, p = 0.500 over 2 "
        "cases |",
        "| D-obs | View Capture + the faced Chart's front and side, to the Observation only | 9/20 (45%) | 5 points "
        "below, p = 1.000 over 2 cases |",
        "",
        "- D-obs, D's images shown to the Observation only, within 5 points of A on cluster focus match, while D, "
        "showing them to the judgement too, is more than 5 points below A: images hurt the judgement. Holds: D-obs is "
        "5 points below A, while D is 25 points below A.",
        "- D-noise, D's layout with every image a uniform grey image, falling like D: more than 5 points below A on "
        "cluster focus match and within 5 points of D, while D is more than 5 points below A. Then the image tokens, "
        "not what the images show, do harm. Can't be read: this run didn't score cluster focus match under each of A, "
        "D and D-noise.",
        "",
        "## The decision rule between image sets (#107)",
        "",
        RULE_TEXT[0],
    ))


@pytest.mark.parametrize("samples, said", [
    (costing("A", 2000, 10) + costing("H0", 2600, 17) + costing("H", 2300, 16),
     ["Verdict: H beats A. Of the arms that beat A, H0's structure match, 17/20 (85%), is the best; H and H0 are "
      "within 5 points of it, a tie won by H, which sends fewer image tokens: a median of 2,300 prompt tokens per "
      "moment, 300 above A's."]),
    (standing_under("A", 10, 18, 2) + standing_under("H", 10, 18, 2) + on_pairs("A", 10) + on_pairs("H", 10),
     ["Verdict: A. No arm beats A, text only, so the agent would send no images.", "Doesn't beat A:",
      "- H: its structure match is level with A's, not more than 5 points above; its structure match, 50%, isn't more "
      "than 5 points above 50%."]),
    (standing_under("H", 10, 18, 2) + on_pairs("H", 16),
     ["No verdict: every arm is held against A, which wasn't measured."]),
    (standing_under("A", 10, 18, 2) + standing_under("H", 10, 18, 2) + on_pairs("H", 16),
     ["No verdict: the rule holds each arm against A on structure match, cluster focus match and both offer rates, "
      "and this run didn't cover structure match on the minimal pairs under A."]),
    (standing_under("A", 10, 18, 2) + standing_under("H", 10, 18, 2) + on_pairs("A", 10),
     ["No verdict: the rule holds each arm against A on structure match, cluster focus match and both offer rates, "
      "and this run didn't cover structure match on the minimal pairs under H."]),
    (on_pairs("A", 10) + on_pairs("H0", 17) + standing_under("H", 10, 18, 2),
     ["No verdict: the rule holds each arm against A on structure match, cluster focus match and both offer rates, "
      "and this run didn't cover cluster focus match, the offer rate on `offer` cases and the offer rate on `silent` "
      "cases under A and H0; structure match on the minimal pairs under H."]),
    (standing_under("A", 10, 18, 2) + on_pairs("A", 10),
     ["No verdict: no arm but A was measured."]),
], ids=["tie", "a wins", "no a", "no pair under a", "no pair under another arm", "narrowed to the pairs", "only a"])
def test_the_verdict_against_a_says_who_wins_a_tie_on_image_tokens_when_a_wins_and_why_there_is_none(samples, said):
    """In the tie, H0 comes before H in the arms' order, but sends more image tokens."""
    text = report(samples)

    assert text[text.index("## The verdict against A"):text.index("## The diagnosis")] == block(
        "## The verdict against A", "", *[line for paragraph in said for line in (paragraph, "")], "")


def test_126s_guardrails_are_computed_on_the_existing_cases_alone():
    """Each arm's 20 pair samples are labelled `offer` and all silent; counted, H's offer rate on `offer` cases would be
    18/40, not 18/20."""
    measured = offer_eval.measures_against_a(AGAINST_A_SAMPLES)

    assert measured["H"] == AgainstA(Tally(16, 20), Tally(10, 20), Tally(18, 20), Tally(2, 20), 2000)


def test_report_html_gives_126s_rule_its_verdict_and_the_diagnosis_after_141s_then_107s_rule():
    page = Sections(report_html(AGAINST_A_SAMPLES, [], {}))

    assert list(page.text)[:7] == ["rule-fact", "verdict-fact", "rule-against-a", "verdict-against-a", "diagnosis",
                                   "rule", "verdict"]
    assert page.lines("rule-against-a") == ["The decision rule against A (#126)"] + [
        step[len("1. "):].replace("`", "") for step in RULE_AGAINST_A_TEXT if step and step[0].isdigit()] + [
        RULE_AGAINST_A_TEXT[-1]]
    assert page.lines("verdict-against-a") == [
        "The verdict against A",
        "Verdict: H beats A. Its structure match, 16/20 (80%), is more than 5 points above both A's, 10/20 (50%), and "
        "50%, and it's within 5 points of A on cluster focus match and both offer rates; no other arm that beats A is "
        "within 5 points of it.",
        "Doesn't beat A:",
        "D: its structure match is level with A's, not more than 5 points above; its structure match, 50%, isn't more "
        "than 5 points above 50%; its cluster focus match is 25 points below A's.",
        "D-obs: its structure match is 5 points above A's, not more than 5 points above; its structure match, 55%, "
        "isn't more than 5 points above 50%.",
        "The rule's guardrails, each arm's offer rates on the existing cases, minimal pairs left out, each beside how "
        "far it is from A's, in points, with the case-level p of the difference, an exact two-sided sign-flip test "
        "over each case both arms scored, one's rate on it minus the other's, and how many cases it rests on:",
        "| Arm | Images | Offer reached the User, offer | Against A | Offer reached the User, silent | Against A",
        "| A | none (text only) | 18/20 (90%) | baseline | 2/20 (10%) | baseline",
        "| D | View Capture + the faced Chart's front and side | 18/20 (90%) | level, p = 1.000 over 2 cases | "
        "2/20 (10%) | level, p = 1.000 over 1 case",
        "| D-obs | View Capture + the faced Chart's front and side, to the Observation only | 18/20 (90%) | level, "
        "p = 1.000 over 2 cases | 2/20 (10%) | level, p = 1.000 over 1 case",
        "| H | the Attention Picture, to the Observation only | 18/20 (90%) | level, p = 1.000 over 2 cases | "
        "2/20 (10%) | level, p = 1.000 over 1 case",
    ]
    diagnosis = page.lines("diagnosis")
    assert diagnosis[:3] == [
        "The diagnosis",
        "What D-obs and D-noise show, on cluster focus match over both cluster cases, against A, text only, each with "
        "the case-level p of the difference, an exact two-sided sign-flip test over each case both arms scored, one's "
        "rate on it minus the other's, and how many cases it rests on. Neither reading decides the verdict.",
        "| Arm | Images | Cluster focus match | Against A",
    ]
    assert diagnosis[-2:] == [
        "D-obs, D's images shown to the Observation only, within 5 points of A on cluster focus match, while D, "
        "showing them to the judgement too, is more than 5 points below A: images hurt the judgement. Holds: D-obs is "
        "5 points below A, while D is 25 points below A.",
        "D-noise, D's layout with every image a uniform grey image, falling like D: more than 5 points below A on "
        "cluster focus match and within 5 points of D, while D is more than 5 points below A. Then the image tokens, "
        "not what the images show, do harm. Can't be read: this run didn't score cluster focus match under each of A, "
        "D and D-noise.",
    ]
    assert page.lines("rule")[0] == "The decision rule between image sets (#107)"
    assert page.lines("verdict")[0] == "The verdict between image sets"


# ---- #154's decision rule: whether the Pace Facts pass ----

def paced(silent_offered, offered, n=20):
    """What #154's rule reads of an arm with the Pace Facts on or off: of n samples each, `silent_offered` of the
    held-out `silent` cases' reaching the User and `offered` of the `offer` cases'. With n = 20, each sample is 5
    points."""
    return PaceMeasures(Tally(silent_offered, n), Tally(offered, n))


@pytest.mark.parametrize("silent_on, offered_on, passes", [
    (5, 17, True),    # held-out `silent` falls by 25 points, `offer` by 5
    (6, 17, False),   # held-out `silent` falls by 20 points, not more
    (5, 16, False),   # `offer` falls by 10 points
    (12, 18, False),  # held-out `silent` rises by 10 points
])
def test_the_pace_facts_pass_only_if_held_out_silent_falls_by_more_than_20_points_and_offer_by_no_more_than_5(
        silent_on, offered_on, passes):
    decided = decide_pace(paced(10, 18), paced(silent_on, offered_on), held_out_cases=5)

    assert decided.passes is passes
    assert bool(decided.why) is not passes


def test_the_pace_facts_failing_say_each_condition_that_failed():
    decided = decide_pace(paced(10, 18), paced(12, 16), held_out_cases=5)

    assert decided == (False, ("the offer rate on held-out `silent` cases rises by 10 points; it must fall by more "
                               "than 20 points",
                               "the offer rate on `offer` cases falls by 10 points; it may fall by no more than 5 "
                               "points"))


def test_with_fewer_than_5_held_out_silent_cases_the_pace_facts_never_pass_but_can_still_fail():
    """Only two held-out `silent` cases exist today, `just-started` and `looking-over-a-new-chart` (#154): too few to
    pass on, but a fall on `offer` cases is a failure however few they are."""
    too_few = decide_pace(paced(10, 18), paced(0, 18), held_out_cases=2)
    failing = decide_pace(paced(10, 18), paced(0, 10), held_out_cases=2)

    assert too_few == (None, ("2 held-out `silent` cases were measured with the Pace Facts both on and off, fewer than "
                              "the 5 the rule decides on",))
    assert failing.passes is False
    assert decide_pace(paced(10, 18), paced(0, 18), held_out_cases=4).passes is None
    assert decide_pace(paced(10, 18), paced(0, 18), held_out_cases=5).passes is True


def test_with_held_out_silent_offered_20_percent_or_less_with_them_off_the_verdict_says_theres_no_room_to_fall():
    """A 20-point fall from 20% or less is impossible, so it's no verdict, never a pass, rather than a fail of the Pace
    Facts (#160); from 25%, the condition is judged as before."""
    no_room = decide_pace(paced(4, 18), paced(0, 18), held_out_cases=5)

    assert no_room == (None, ("there's no room to fall: with the Pace Facts off, the offer rate on held-out `silent` "
                              "cases is 20%, so it can't fall by more than 20 points",))
    assert decide_pace(paced(5, 18), paced(0, 18), held_out_cases=5).passes is True
    assert decide_pace(paced(5, 18), paced(1, 18), held_out_cases=5).passes is False


def test_with_no_room_to_fall_a_rise_on_held_out_silent_cases_still_fails_as_before():
    """Only the fall is waived: from 10% to 60% is a failure, as it was before #160."""
    assert decide_pace(paced(2, 18), paced(12, 18), held_out_cases=5) == (
        False, ("the offer rate on held-out `silent` cases rises by 50 points; it must fall by more than 20 points",))
    assert decide_pace(paced(2, 18), paced(2, 18), held_out_cases=5).passes is None


def test_with_no_room_to_fall_the_pace_facts_still_fail_on_offer_cases_and_say_both():
    decided = decide_pace(paced(2, 18), paced(0, 10), held_out_cases=2)

    assert decided == (False, ("the offer rate on `offer` cases falls by 40 points; it may fall by no more than 5 "
                               "points",
                               "there's no room to fall: with the Pace Facts off, the offer rate on held-out `silent` "
                               "cases is 10%, so it can't fall by more than 20 points"))


def test_there_is_no_verdict_on_the_pace_facts_with_no_offer_case_scored_on_either_side():
    assert decide_pace(paced(10, 18), PaceMeasures(Tally(0, 20), Tally(0, 0)), held_out_cases=5) == (
        None, ("this run scored no `offer` case with the Pace Facts on",))
    assert decide_pace(PaceMeasures(Tally(0, 20), Tally(0, 0)), paced(10, 18), held_out_cases=5) == (
        None, ("this run scored no `offer` case with the Pace Facts off",))


PACE_RULE_TEXT = [
    "1. Each arm measured with the Pace Facts on is held against the same arm with them off, on the existing cases "
    "alone, minimal pairs left out. `reading-new-rows-steadily` and `reading-across-the-scatter`, the two `silent` "
    "cases the Pace Facts and their examples were shaped on, are reported apart and decide nothing; every other "
    "`silent` case is held out. `hesitating-from-mark-to-mark`, the `offer` case the Slow pace word was shaped on "
    "(#160), and the held-out `offer` cases, every other, are reported apart too, but the offer rate on `offer` cases "
    "the rule reads is still every one's.",
    "2. The Pace Facts pass only if both of these hold: with them on, the offer rate on held-out `silent` cases falls "
    "by more than 20 points, and the offer rate on `offer` cases falls by no more than 5 points. Otherwise they fail, "
    "listing each condition that failed.",
    "3. With fewer than 5 held-out `silent` cases measured with the Pace Facts both on and off, a run that fails no "
    "condition is too few to decide, never a pass.",
    "4. There's no verdict on an arm that scored no `offer` case with the Pace Facts on, or with them off.",
    "5. When, with the Pace Facts off, the offer rate on held-out `silent` cases is 20% or less, it has no room to fall "
    "by more than 20 points: the verdict says so, and is no verdict, never a pass, unless another condition fails. "
    "Only the fall is waived: a rise still fails.",
    "",
    "Points are percentage points of an offer rate. The rule was fixed in code before any run (#158), from #154's "
    "pass mark, #126's guardrail. Turning the Pace Facts on by default is a change of its own. #141's, #126's and "
    "#107's rules, above, were fixed before the Pace Facts, so read only the samples taken with them off. #160 added "
    "the shaped-on `offer` case, the held-out `offer` cases' rate and condition 5 before any run of its cases, and "
    "left the pass mark as it was.",
]
PACE_HEADING = ("| Arm | Samples | Offer reached the User, `silent`, shaped on | Offer reached the User, `silent`, held "
                "out | Offer reached the User, `offer`, shaped on | Offer reached the User, `offer`, held out | Offer "
                "reached the User, `offer` | Held-out `silent` cases | Median system-message prompt tokens per moment | "
                "Median prompt tokens per moment besides the system message |")
TOKENS_UNCOUNTED = ("No sample records its system message's tokens, so the prompt tokens aren't split: the model "
                    "server had no tokenizer at `/tokenize`, or the samples were taken before #163.")

# Under A, with the Pace Facts off then on, a sample each of a `silent` case the Pace Facts were shaped on, a held-out
# `silent` case, the `offer` case the Slow pace word was shaped on and a held-out `offer` case: off, every one offers;
# on, only the `offer` cases do.
PACED = [fixed(case, label, "A", 1, outcome, 2000, 1.0, give_pace_facts=on)
         for on in (False, True)
         for case, label, outcome in (("reading-new-rows-steadily", "silent", "silent" if on else "offer"),
                                      ("just-started", "silent", "silent" if on else "offer"),
                                      ("hesitating-from-mark-to-mark", "offer", "offer"),
                                      ("pause", "offer", "offer"))]


def test_the_report_gives_154s_rule_after_107s_verdict_then_its_verdict_and_each_arms_offer_rates_with_and_without():
    """The two cases the Pace Facts were shaped on are reported apart from the held-out ones. Only one held-out
    `silent` case was measured, so though no condition fails, there are too few to decide."""
    text = report(PACED)

    assert (text.index("## The verdict between image sets") < text.index("## The decision rule on the Pace Facts") <
            text.index("| Arm | Images | Samples |"))
    assert block(
        "## The decision rule on the Pace Facts (#154)",
        "",
        *PACE_RULE_TEXT,
        "",
        "## The verdict on the Pace Facts",
        "",
        "With the Pace Facts on, against the same arm with them off:",
        "",
        "- A: no verdict: 1 held-out `silent` case was measured with the Pace Facts both on and off, fewer than the 5 "
        "the rule decides on. The case-level p of each change: on held-out `silent` cases, p = 1.000 over 1 case; on "
        "`offer` cases, p = 1.000 over 2 cases.",
        "",
        PACE_HEADING,
        "|---|---|---|---|---|---|---|---|---|---|",
        "| A | 4 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 2/2 (100%) | 1 | none | none |",
        "| A + Pace Facts | 4 | 0/1 (0%) | 0/1 (0%) | 1/1 (100%) | 1/1 (100%) | 2/2 (100%) | 1 | none | none |",
        "",
        TOKENS_UNCOUNTED,
    ) in text


def test_the_pace_facts_table_gives_each_moments_system_message_tokens_apart_from_its_user_messages():
    """Both of a moment's calls send the system message, here 1,000 tokens as the tokenizer counted it with the Pace
    Facts off, so of 1,500 + 2,000 prompt tokens, 2,000 are the system message's and 1,500 the User messages'; with
    them on, 1,250 tokens, so of 1,800 + 2,300, 2,500 and 1,600 (#163). A sample from before #163 records no count, so
    has none (above)."""
    samples = [dict(fixed("just-started", "silent", "A", 1, "silent", 2000 + 300 * on, 1.0,
                          observation="Nothing yet.", observation_tokens=1500 + 300 * on, give_pace_facts=on),
                    system_tokens=1000 + 250 * on)
               for on in (False, True)]

    text = report(samples)

    assert "| A | 1 | none | 0/1 (0%) | none | none | none | 1 | 2,000 | 1,500 |" in text
    assert "| A + Pace Facts | 1 | none | 0/1 (0%) | none | none | none | 1 | 2,500 | 1,600 |" in text
    assert TOKENS_UNCOUNTED not in text


def test_the_pace_facts_verdict_names_the_change_when_they_pass_and_each_failed_condition_when_they_fail(monkeypatch):
    """With the bar for held-out cases lowered to one, the same samples pass; with the `offer` case silent too, they
    fail."""
    monkeypatch.setattr(decision_rule, "FEWEST_HELD_OUT", 1)
    failing = [dict(s, line=dict(s["line"], card=None, reason="model_silent")) if s["give_pace_facts"] else s
               for s in PACED]

    assert ("- A: the Pace Facts pass: the offer rate on held-out `silent` cases falls by 100 points, and the offer "
            "rate on `offer` cases stays level.") in report(PACED)
    assert ("- A: the Pace Facts fail: the offer rate on `offer` cases falls by 100 points; it may fall by no more "
            "than 5 points.") in report(failing)


def test_the_pace_facts_verdict_gives_the_case_level_p_of_each_change_and_the_cases_it_rests_on():
    """#160 merged before #166 landed, so its comparisons, each arm with the Pace Facts on against the same arm with
    them off, get the case-level p too (#169). One held-out `silent` case falls, so p = 1 over 1 case; both `offer`
    cases stay level, so p = 1 over 2 cases."""
    text = report(PACED)

    assert ("- A: no verdict: 1 held-out `silent` case was measured with the Pace Facts both on and off, fewer than "
            "the 5 the rule decides on. The case-level p of each change: on held-out `silent` cases, p = 1.000 over 1 "
            "case; on `offer` cases, p = 1.000 over 2 cases.") in text
    assert text.count("The case-level p of each change") == 1
    assert "The case-level p of each change" in report_html(PACED, [], {})


def test_with_no_arm_measured_with_the_pace_facts_both_on_and_off_there_is_no_verdict_on_them():
    text = report([s for s in PACED if not s["give_pace_facts"]])

    assert block("## The verdict on the Pace Facts", "",
                 "No verdict: no arm was measured with the Pace Facts both on and off.", "", PACE_HEADING) in text


# ---- #176's decision rule: whether the attended examples pass ----

def setting(on_attended, offered=16, silent_offered=4, accepted=12, n=20, ungraded=0, held_out=4):
    """What #176's rule reads of an arm under an examples setting: of n each, `on_attended` of its graded offers on
    held-out `offer` cases with a task on the attended Marks, `offered` of its `offer` cases' samples and
    `silent_offered` of its `silent` cases' reaching the User, and `accepted` of its `offer` cases' samples accepted;
    `ungraded` offers that reached the User with no grade, and `held_out` held-out `offer` cases measured. With n = 20,
    each is 5 points."""
    return ExamplesMeasures(Tally(on_attended, n), Tally(offered, n), Tally(silent_offered, n), Tally(accepted, n),
                            ungraded, held_out)


# `current` on D + Pace Facts on the cases #160's runs share, inside both bands.
REPLICATES = Replication(Tally(77, 100), Tally(25, 100))
D_PACED, A_PACED = "D + Pace Facts", "A + Pace Facts"
PASSING = {"current": setting(6), "reworded": setting(7), "attended": setting(10)}


def examples_verdict(current=setting(6), reworded=setting(7), attended=setting(10), replication=REPLICATES):
    """#176's verdict on D + Pace Facts, measured under each setting given, beside A + Pace Facts measured under
    every setting; by default `attended` passes, its main measure 20 points above `current`'s and 15 above
    `reworded`'s."""
    given = {"current": current, "reworded": reworded, "attended": attended}
    return decide_examples({D_PACED: {name: of for name, of in given.items() if of is not None}, A_PACED: PASSING},
                           replication)[D_PACED]


def test_attended_passes_when_its_main_measure_beats_current_and_reworded_by_over_5_points_and_no_guardrail_fails():
    assert examples_verdict() == (ATTENDED_PASSES, ())


@pytest.mark.parametrize("attended, failed", [
    (setting(10, offered=14), "`attended`'s offer rate on `offer` cases is 10 points below `current`'s"),
    (setting(10, silent_offered=6), "`attended`'s offer rate on `silent` cases is 10 points above `current`'s"),
    (setting(10, accepted=10), "`attended`'s accepted offer rate on `offer` cases is 10 points below `current`'s"),
    (setting(7), "`attended`'s main measure is 5 points above `current`'s, not more than 5 points above"),
])
def test_attended_fails_on_any_one_condition_alone_and_says_which(attended, failed):
    assert examples_verdict(attended=attended, reworded=setting(4)) == (NEITHER_PASSES, (failed,))


@pytest.mark.parametrize("attended", [setting(10, offered=15), setting(10, silent_offered=5),
                                      setting(10, accepted=11)])
def test_attended_may_be_5_points_worse_than_current_on_a_guardrail_and_still_pass(attended):
    assert examples_verdict(attended=attended).verdict == ATTENDED_PASSES


def test_attended_fails_when_its_main_measure_isnt_more_than_5_points_above_reworded():
    # `reworded` fails its own offer rate against `current`, so this is no "wording, not tasks".
    assert examples_verdict(reworded=setting(9, offered=10)) == (
        NEITHER_PASSES, ("`attended`'s main measure is 5 points above `reworded`'s, not more than 5 points above",))


def test_when_reworded_passes_against_current_and_comes_within_5_points_of_attended_the_cause_is_wording_not_tasks():
    assert examples_verdict(reworded=setting(9)) == (
        WORDING_NOT_TASKS, ("`attended`'s main measure is 5 points above `reworded`'s, not more than 5 points above",))
    # Within 5 points either way: `reworded` above `attended`, which fails a guardrail, is wording too.
    assert examples_verdict(reworded=setting(11), attended=setting(10, offered=10)).verdict == WORDING_NOT_TASKS
    # More than 5 points from `attended`, or failing a condition against `current`, it isn't.
    assert examples_verdict(reworded=setting(8), attended=setting(10, offered=10)).verdict == NEITHER_PASSES
    assert examples_verdict(reworded=setting(9, accepted=10)).verdict == NEITHER_PASSES


@pytest.mark.parametrize("given, why", [
    ({"attended": setting(10, ungraded=1)}, "1 offer that reached the User under `attended` isn't graded"),
    ({"current": setting(6, ungraded=3)}, "3 offers that reached the User under `current` aren't graded"),
    ({"attended": setting(10, held_out=3)},
     "3 held-out `offer` cases were measured under every setting, fewer than the 4 the rule decides on"),
    ({"current": setting(6)._replace(on_attended=Tally(0, 0))},
     "this run scored nothing of the main measure under `current`"),
])
def test_there_is_no_verdict_with_offers_ungraded_or_too_few_held_out_offer_cases(given, why):
    assert examples_verdict(**given) == (None, (why,))


@pytest.mark.parametrize("measured, why", [
    ({D_PACED: PASSING}, ("this run didn't measure A + Pace Facts under `current`, `reworded`, `attended`",)),
    ({D_PACED: {"current": setting(6), "attended": setting(10)}, A_PACED: PASSING},
     ("this run didn't measure D + Pace Facts under `reworded`",)),
    ({D_PACED: {"current": setting(6)}, A_PACED: {"reworded": setting(7)}},
     ("this run didn't measure D + Pace Facts under `reworded`, `attended`",
      "this run didn't measure A + Pace Facts under `current`, `attended`")),
])
def test_with_any_arm_or_setting_missing_no_arm_gets_a_verdict_and_each_names_what_is_missing(measured, why):
    assert decide_examples(measured, REPLICATES) == {D_PACED: (None, why), A_PACED: (None, why)}


@pytest.mark.parametrize("offer, silent, why", [
    (Tally(69, 100), Tally(25, 100), "the offer rate on the shared `offer` cases is 69%, outside 70–84%"),
    (Tally(17, 20), Tally(25, 100), "the offer rate on the shared `offer` cases is 85%, outside 70–84%"),
    (Tally(77, 100), Tally(19, 100), "the offer rate on the shared `silent` cases is 19%, outside 20–32.5%"),
    (Tally(77, 100), Tally(33, 100), "the offer rate on the shared `silent` cases is 33%, outside 20–32.5%"),
    (Tally(0, 0), Tally(25, 100), "the offer rate on the shared `offer` cases scored nothing, outside 70–84%"),
])
def test_with_current_on_d_paced_outside_either_replication_band_no_arm_gets_a_verdict_and_the_measure_is_named(
        offer, silent, why):
    decided = decide_examples({D_PACED: PASSING, A_PACED: PASSING}, Replication(offer, silent))

    said = "`current` on D + Pace Facts didn't replicate #160's runs: " + why
    assert decided == {D_PACED: (None, (said,)), A_PACED: (None, (said,))}


@pytest.mark.parametrize("offer, silent", [(Tally(7, 10), Tally(1, 5)), (Tally(21, 25), Tally(13, 40))])
def test_current_exactly_on_the_ends_of_both_replication_bands_replicates(offer, silent):
    assert examples_verdict(replication=Replication(offer, silent)).verdict == ATTENDED_PASSES


def test_each_arm_is_held_against_its_own_current_so_a_pass_on_a_paced_doesnt_leak_into_d_paced():
    decided = decide_examples({
        D_PACED: {"current": setting(10), "reworded": setting(7), "attended": setting(10)},
        A_PACED: {"current": setting(6), "reworded": setting(7), "attended": setting(10)}}, REPLICATES)

    assert decided[A_PACED].verdict == ATTENDED_PASSES
    assert decided[D_PACED] == (NEITHER_PASSES,
                                ("`attended`'s main measure is level with `current`'s, not more than 5 points above",))


def test_the_main_measure_reads_graded_offers_on_held_out_offer_cases_alone_leaving_out_the_shaped_on_cases():
    """`sweeping-over-marks` is one the attended examples were shaped on, and `just-started` is a `silent` case: only
    the two held-out `offer` cases' offers count, one of them on the attended Marks."""
    on_attended = {"hesitating-across-the-scatter": "yes", "slowing-on-the-heatmap": "no",
                   "sweeping-over-marks": "yes", "just-started": "yes"}
    samples = [quality_sample(case, "silent" if case == "just-started" else "offer", "D", 1, ON_SETOSA)
               for case in on_attended] + [quality_sample("slowing-on-the-heatmap", "offer", "D", 2)]
    labels = [quality_label(case, "D", 1, ON_SETOSA, None, "yes", "yes", answer)
              for case, answer in on_attended.items()]

    assert offer_eval.examples_measures(samples, labels) == ExamplesMeasures(
        on_attended=Tally(1, 2), offer=Tally(3, 4), silent=Tally(1, 1), accepted=Tally(3, 4), ungraded=0,
        held_out_cases=2)
    assert offer_eval.examples_measures(samples, labels[1:]).ungraded == 1


# ---- #185's ablation reading: whether each ablation recovered `attended`'s loss on what it targets ----

REREAD, HESITATING, FIRST_LOOK, BARS_THEN_HEATMAP = (
    "rereading-a-row", "hesitating-from-mark-to-mark", "looking-over-a-new-chart",
    "reading-the-bars-then-the-heatmap-steadily")
LABEL_OF = {REREAD: "offer", HESITATING: "offer", FIRST_LOOK: "silent", BARS_THEN_HEATMAP: "silent",
            "just-started": "silent"}
# Of 20 samples a case, so each is 5 points of a case's rate: `attended` lost 10 offers on `rereading-a-row`, offered
# 15 more on the two first looks after another Chart, and had 6 offers stopped for counts where `current` had none.
CURRENT = {REREAD: (19, 0), HESITATING: (16, 0), FIRST_LOOK: (1, 0), BARS_THEN_HEATMAP: (4, 0), "just-started": (2, 0)}
ATTENDED = {REREAD: (9, 3), HESITATING: (12, 3), FIRST_LOOK: (11, 0), BARS_THEN_HEATMAP: (9, 0), "just-started": (4, 0)}


def outcomes(given, n=20):
    """Each case's offers that reached the User and offers stopped for counts, (offered, dropped), as tallies."""
    return {case: CaseOutcomes(LABEL_OF[case], n, offered, dropped) for case, (offered, dropped) in given.items()}


def ablation_reading(name, *changes, current=CURRENT, attended=ATTENDED):
    """#185's reading of the ablation `name`, measured as `attended` but for each (case, offered, dropped) of
    `changes`, beside `current` and `attended`."""
    ablated = dict(attended, **{case: (offered, dropped) for case, offered, dropped in changes})
    return read_ablations({"current": outcomes(current), "attended": outcomes(attended),
                           name: outcomes(ablated)})[name]


def test_an_ablation_recovering_at_least_half_the_gap_and_within_5_points_elsewhere_is_confirmed():
    assert ablation_reading("attended-no-steady-reread", (REREAD, 15, 3)) == (
        CONFIRMED, 10, Fraction(3, 5), CaseLevel(Fraction(1), 1), ())


def test_an_ablation_recovering_exactly_half_the_gap_is_confirmed_and_one_recovering_less_is_not():
    assert ablation_reading("attended-no-steady-reread", (REREAD, 14, 3))[:3] == (CONFIRMED, 10, Fraction(1, 2))
    assert ablation_reading("attended-no-steady-reread", (REREAD, 13, 3)) == (
        NOT_CONFIRMED, 10, Fraction(2, 5), CaseLevel(Fraction(1), 1), ("it recovered 40% of the gap, under half",))


@pytest.mark.parametrize("change, why", [
    ((HESITATING, 10, 3), "its offer rate on the `offer` cases it doesn't target is 10 points below `attended`'s"),
    (("just-started", 8, 0), "its offer rate on the `silent` cases it doesn't target is 6.7 points above `attended`'s"),
])
def test_an_ablation_recovering_its_target_but_more_than_5_points_off_attended_elsewhere_is_not_confirmed(change, why):
    assert ablation_reading("attended-no-steady-reread", (REREAD, 19, 3), change) == (
        NOT_CONFIRMED, 10, Fraction(1), CaseLevel(Fraction(1), 1), (why,))


def test_an_ablation_exactly_5_points_off_attended_elsewhere_is_still_confirmed():
    assert ablation_reading("attended-no-steady-reread", (REREAD, 19, 3), (HESITATING, 11, 3)).reading == CONFIRMED


@pytest.mark.parametrize("offered, gap", [(11, 2), (9, 0), (5, -4)])
def test_with_a_gap_under_3_attended_didnt_reproduce_the_loss_and_there_is_no_reading(offered, gap):
    current = dict(CURRENT, **{REREAD: (offered, 0)})
    assert ablation_reading("attended-no-steady-reread", (REREAD, 19, 3), current=current) == (
        None, gap, None, CaseLevel(Fraction(1), 1),
        ("the gap is " + str(gap) + " offers, under 3, so `attended` didn't reproduce the loss",))
    # A gap of 3 is read.
    assert ablation_reading("attended-no-steady-reread", (REREAD, 11, 3),
                            current=dict(CURRENT, **{REREAD: (12, 0)})).reading == CONFIRMED


def test_the_turning_contrasts_gap_is_attendeds_offers_above_currents_on_both_first_looks_after_another_chart():
    # `attended` offered 20 on the two first looks to `current`'s 5; the ablation 10, closing 10 of the 15.
    assert ablation_reading("attended-turning-contrast", (FIRST_LOOK, 3, 0), (BARS_THEN_HEATMAP, 7, 0)) == (
        CONFIRMED, 15, Fraction(2, 3), CaseLevel(Fraction(1, 2), 2), ())


def test_the_no_counts_gap_is_offers_stopped_for_counts_over_every_offer_case_and_it_answers_only_to_silent_ones():
    # `attended`'s 6 offers stopped for counts to `current`'s none; the ablation's 1. Its offers shown on `offer`
    # cases are its target, so 10 points off `attended` there is no condition; on a `silent` case it is.
    reading = ablation_reading("attended-no-counts", (REREAD, 13, 0), (HESITATING, 14, 1))
    assert reading[:3] == (CONFIRMED, 6, Fraction(5, 6))
    assert reading.p.cases == 2
    assert ablation_reading("attended-no-counts", (REREAD, 13, 0), (HESITATING, 14, 1),
                            (FIRST_LOOK, 15, 0)).why == (
        "its offer rate on the `silent` cases it doesn't target is 6.7 points above `attended`'s",)


OFFERS_KEPT_BELOW = ("its offers on the `offer` cases, reaching the User or stopped for counts, are {} below "
                     "`attended`'s")


@pytest.mark.parametrize("changes, why", [
    # Its offers stopped for counts turned into silences: none stopped, so the whole gap recovered, but 6 offers fewer.
    (((REREAD, 9, 0), (HESITATING, 12, 0)), (OFFERS_KEPT_BELOW.format("15 points"),)),
    # Silent everywhere.
    (tuple((case, 0, 0) for case in ATTENDED), (
        OFFERS_KEPT_BELOW.format("67.5 points"),
        "its offer rate on the `silent` cases it doesn't target is 40 points below `attended`'s")),
])
def test_no_counts_recovering_its_gap_by_staying_silent_on_offer_cases_is_not_confirmed(changes, why):
    reading = ablation_reading("attended-no-counts", *changes)
    assert reading[:3] + (reading.why,) == (NOT_CONFIRMED, 6, Fraction(1), why)
    # Exactly 5 points below `attended`'s, 2 of its 27 offers on `offer` cases gone, is still confirmed.
    assert ablation_reading("attended-no-counts", (REREAD, 10, 0), (HESITATING, 15, 0)).reading == CONFIRMED


def test_an_ablation_the_run_didnt_measure_beside_current_and_attended_gets_no_reading():
    # #191's run measures no `reworded`, which the reading never reads.
    readings = read_ablations({"current": outcomes(CURRENT), "attended": outcomes(ATTENDED),
                               "attended-no-counts": outcomes(ATTENDED)})
    assert list(readings) == list(DIAGNOSTIC_SETTINGS)
    assert readings["attended-no-steady-reread"] == (
        None, None, None, None, ("this run didn't measure `attended-no-steady-reread`",))
    assert read_ablations({"attended-no-counts": outcomes(ATTENDED)})["attended-no-counts"].why == (
        "this run didn't measure `current`, `attended`",)
    assert read_ablations({"current": outcomes(CURRENT), "attended": outcomes(ATTENDED),
                           "attended-no-counts": outcomes({REREAD: (9, 0)})})["attended-no-counts"] == (
        None, None, None, None, ("this run scored nothing on a case it targets",))
    unscored = read_ablations({"current": outcomes(CURRENT), "attended": outcomes(ATTENDED), "attended-no-counts":
                               outcomes({REREAD: (13, 0), HESITATING: (14, 1)})})["attended-no-counts"]
    assert (unscored.reading, unscored.recovered, unscored.why) == (
        None, None, ("this run scored nothing on the `silent` cases it doesn't target",))

def oracle_arm(aware, cluster_focus=10, offered=18, silent_offered=2, n=20):
    """What #141's rule reads of an arm: of n samples each, `aware` of the minimal pairs' whose offer is structure-aware
    by the graded labels; `cluster_focus` of the cluster cases' whose focus identifies the Reference Region; and
    `offered` of the `offer` cases' samples reaching the User and `silent_offered` of the `silent` cases'. With n = 20,
    each sample is 5 points."""
    return FactMeasures(Tally(aware, n), Tally(cluster_focus, n), Tally(offered, n), Tally(silent_offered, n))


def test_the_fact_helps_when_o_is_more_than_5_points_above_a_and_o_flip_and_within_5_points_of_a_elsewhere():
    """O, at 50%, is 20 points above A's 30% and 10 above O-flip's 40%, and 5 points the wrong side of A on cluster
    focus match and both offer rates, which is not more than 5."""
    decided = decide_fact({"A": oracle_arm(6), "O": oracle_arm(10, cluster_focus=9, offered=17, silent_offered=3),
                           "O-flip": oracle_arm(8)})

    assert (decided.helps, decided.failed) == (True, ())


@pytest.mark.parametrize("of_o, of_flip, why", [
    (oracle_arm(7), oracle_arm(2), "O's structure-aware offer rate is 5 points above A's, not more than 5 points "
                                   "above"),
    (oracle_arm(10), oracle_arm(10), "O's structure-aware offer rate is level with O-flip's, not more than 5 points "
                                     "above"),
    (oracle_arm(10), oracle_arm(11), "O's structure-aware offer rate is 5 points below O-flip's, not more than 5 "
                                     "points above"),
    (oracle_arm(10, offered=16), oracle_arm(8), "O's offer rate on `offer` cases is 10 points below A's"),
    (oracle_arm(10, silent_offered=4), oracle_arm(8), "O's offer rate on `silent` cases is 10 points above A's"),
    (oracle_arm(10, cluster_focus=8), oracle_arm(8), "O's cluster focus match is 10 points below A's"),
], ids=["against a", "against o-flip", "below o-flip", "offer", "silent", "cluster focus match"])
def test_the_fact_doesnt_help_when_o_fails_a_condition_and_the_verdict_names_it(of_o, of_flip, why):
    """A is at 30% on the pairs, 50% on cluster focus match, 90% on `offer` cases and 10% on `silent` cases."""
    decided = decide_fact({"A": oracle_arm(6), "O": of_o, "O-flip": of_flip})

    assert (decided.helps, decided.failed) == (False, (why,))


def test_the_fact_doesnt_help_lists_every_condition_that_failed_in_the_rules_order():
    """O is level with A and O-flip on the pairs, and offers less on `offer` cases and more on `silent` ones."""
    decided = decide_fact({"A": oracle_arm(6), "O": oracle_arm(6, cluster_focus=4, offered=14, silent_offered=5),
                           "O-flip": oracle_arm(6)})

    assert decided.failed == (
        "O's structure-aware offer rate is level with A's, not more than 5 points above",
        "O's structure-aware offer rate is level with O-flip's, not more than 5 points above",
        "O's offer rate on `offer` cases is 20 points below A's",
        "O's offer rate on `silent` cases is 15 points above A's",
        "O's cluster focus match is 30 points below A's",
    )


HELPS = {"A": oracle_arm(6), "O": oracle_arm(10), "O-flip": oracle_arm(8)}
FACT_CONDITION_WORDS = {"aware": "the structure-aware offer rate on the minimal pairs",
                        "cluster_focus": "cluster focus match", "offer": "the offer rate on `offer` cases",
                        "silent": "the offer rate on `silent` cases"}


@pytest.mark.parametrize("unscored", ["aware", "cluster_focus", "offer", "silent"])
@pytest.mark.parametrize("under", ["A", "O"])
def test_with_a_condition_scored_nothing_of_under_a_or_o_there_is_no_verdict_and_it_is_named(unscored, under):
    measured = dict(HELPS, **{under: HELPS[under]._replace(**{unscored: Tally(0, 0)})})

    decided = decide_fact(measured)

    assert (decided.helps, decided.failed, decided.unmeasured) == (None, (), ())
    assert decided.not_covered == {under: (FACT_CONDITION_WORDS[unscored],)}


def test_o_flip_is_held_to_the_structure_aware_offer_rate_alone():
    """The rule compares O with O-flip on the pairs only, so O-flip scoring nothing else still gives a verdict."""
    bare = HELPS["O-flip"]._replace(cluster_focus=Tally(0, 0), offer=Tally(0, 0), silent=Tally(0, 0))

    assert decide_fact(dict(HELPS, **{"O-flip": bare})).helps is True
    assert decide_fact(dict(HELPS, **{"O-flip": bare._replace(aware=Tally(0, 0))})).not_covered == {
        "O-flip": ("the structure-aware offer rate on the minimal pairs",)}


def test_with_no_offer_graded_there_is_no_verdict_and_the_structure_aware_offer_rate_is_named():
    """A run whose pairs' offers no one graded has no structure-aware offer rate to read, so no verdict: the rule never
    reads a missing grader as a pass or a fail."""
    decided = decide_fact({name: of._replace(aware=Tally(0, 0)) for name, of in HELPS.items()})

    assert (decided.helps, decided.failed, decided.unmeasured) == (None, (), ())
    assert decided.not_covered == {name: ("the structure-aware offer rate on the minimal pairs",)
                                   for name in ("A", "O", "O-flip")}


def test_the_rule_reads_one_structure_aware_offer_rate_with_no_agreement_switch():
    """The rate the rule reads is the graded labels': there's no second reading, and no agreement, to choose by."""
    assert FactMeasures._fields == ("aware", "cluster_focus", "offer", "silent")
    assert "reads_hand_labels" not in FactVerdict._fields
    with pytest.raises(TypeError):
        decide_fact(HELPS, Tally(17, 20))


@pytest.mark.parametrize("missing", [("A",), ("O",), ("O-flip",), ("A", "O", "O-flip")])
def test_with_a_o_or_o_flip_not_measured_there_is_no_verdict_and_the_arms_are_named(missing):
    decided = decide_fact({name: of for name, of in HELPS.items() if name not in missing})

    assert (decided.helps, decided.failed, decided.unmeasured, decided.not_covered) == (None, (), missing, {})


def test_a_verdict_given_no_arms_not_covered_shares_no_mapping_another_verdict_could_change():
    """Each verdict's `not_covered` defaults to none, and that none can't be written to, so no verdict's can leak into
    another's."""
    decided, other = decide_fact(HELPS), decide_fact(HELPS)

    with pytest.raises(TypeError):
        decided.not_covered["A"] = ("cluster focus match",)
    assert other.not_covered == {}


# ---- #141's decision rule in the reports ----

def offers_on_pairs(arm_name, right, n=20):
    """Under `arm_name`, n samples of the minimal pair PAIR, alternately its `apart` and `among` member, each offering,
    the first `right` a task that depends on the member's true structure, by the keyword check, and the rest one that
    depends on none. With n = 20, each sample is 5 points."""
    lines = []
    for i in range(n):
        structure = ("apart", "among")[i % 2]
        offer = ((COMPARE_THE_SEPARATE_GROUP if structure == "apart" else TELL_THEM_FROM_THE_MIXED_IN) if i < right else
                 SUMMARISE_THEM)
        lines.append(offering_member(structure, arm_name, 1, offer, None, sample=i + 1))
    return lines


def oracle_run(a=6, o=10, o_flip=8, o_focus=9, o_offered=17, o_silent=3):
    """A, O and O-flip on the cluster cases and a `silent` case, as `standing` gives them, A and O-flip at 10, 18 and
    2, and on the minimal pair, `a`, `o` and `o_flip` of each's 20 offers structure-aware. By default the fact helps: O
    is 20 points above A and 10 above O-flip, and 5 points the wrong side of A everywhere else."""
    return (standing_under("A", 10, 18, 2) + standing_under("O", o_focus, o_offered, o_silent) +
            standing_under("O-flip", 10, 18, 2) + offers_on_pairs("A", a) + offers_on_pairs("O", o) +
            offers_on_pairs("O-flip", o_flip))


RULE_FACT_TEXT = [
    "1. The main measure is the structure-aware offer rate on the minimal pairs: the share of their samples whose "
    "offer reached the User and proposes a task that depends on their member's true structure, by the rubric below, "
    "a sample whose offer didn't reach the User counting as `none`. O states the case's true Mark structure in the "
    "Structure Fact, O-flip its opposite, and A, text only, states none.",
    "2. The verdict is \"the fact helps\" only if all of these hold: O's structure-aware offer rate is more than 5 "
    "points above A's; it is more than 5 points above O-flip's, so the model follows what the line says, not just "
    "that there's a line; against A, on the existing cases alone, minimal pairs left out, O's offer rate on `offer` "
    "cases is no more than 5 points lower, and its offer rate on `silent` cases no more than 5 points higher; and O's "
    "cluster focus match, over both cluster cases, is no more than 5 points below A's. Otherwise the verdict is \"the "
    "fact doesn't help\", listing each condition that failed.",
    "3. The rule reads the structure-aware offer rate from the graded labels beside the run's samples: each pair's "
    "offer that reached the User graded against the rubric, offline, by a Claude grader or a person. An offer that "
    "reached the User with no grade is left out of the rate, and the verdict says how many. The keyword check is "
    "reported beside it and plays no part in the rule.",
    "4. Beside each comparison the rule makes stands the case-level p of the difference, an exact two-sided "
    "sign-flip test over each case both arms scored, one's rate on it minus the other's, and how many cases it rests "
    "on. It decides nothing.",
    "5. There's no verdict with nothing to score: when A, O or O-flip wasn't measured, or this run scored nothing of a "
    "condition the rule reads, under A or O the structure-aware offer rate, cluster focus match, or the offer rate on "
    "`offer` or on `silent` cases, and under O-flip the structure-aware offer rate; an arm whose pairs' offers that "
    "reached the User were none of them graded scored nothing of it. The verdict then names what the run didn't "
    "cover, and under which arms.",
]
LEADS_TO_TEXT = [
    "What each verdict leads to:",
    "",
    "- \"the fact helps\": supply the fact as text computed from the Marks next, and build a perception call only if "
    "the model itself must see it.",
    "- \"the fact doesn't help\": stop image work on the attended Marks' structure, with this run as the reason.",
]
RULE_FACT_NOTE_TEXT = (
    "Points are percentage points of an offer rate or a match rate. The rule was fixed in code before any run (#141). "
    "Before any run, its reading of the structure-aware offer rate was moved from the keyword check to Laya, as the "
    "keyword check, a pattern over words, kept needing rules nothing checked (#152). Laya then read the oracle pilot, "
    "and before any run under the graded labels the reading was moved again, from Laya to them, and the switch to "
    "the hand labels below 90% agreement with them went with it (#167, commit dd112e7): Laya agreed with the "
    "reference labels on only 64% of the oracle pilot's minimal-pair offers, its probabilities near a third for each of its three answers, so it was near chance. #126's "
    "rule against A and #107's rule between image sets, below, are kept for comparison with earlier runs; neither "
    "judges O or O-flip.")
COMPARISONS_HEADING = "| Condition | O | Held against | Its | O against it | Holds |"
COMPARISONS_HELPING = [
    COMPARISONS_HEADING,
    "|---|---|---|---|---|---|",
    "| Structure-aware offer rate more than 5 points above A's | 10/20 (50%) | A | 6/20 (30%) | 20 points above, "
    "p = 0.500 over 2 cases | yes |",
    "| Structure-aware offer rate more than 5 points above O-flip's | 10/20 (50%) | O-flip | 8/20 (40%) | 10 points "
    "above, p = 0.500 over 2 cases | yes |",
    "| Offer rate on `offer` cases no more than 5 points below A's | 17/20 (85%) | A | 18/20 (90%) | 5 points below, "
    "p = 1.000 over 2 cases | yes |",
    "| Offer rate on `silent` cases no more than 5 points above A's | 3/20 (15%) | A | 2/20 (10%) | 5 points above, "
    "p = 1.000 over 1 case | yes |",
    "| Cluster focus match no more than 5 points below A's | 9/20 (45%) | A | 10/20 (50%) | 5 points below, "
    "p = 1.000 over 2 cases | yes |",
]


def test_report_md_opens_with_141s_rule_the_rubric_what_each_verdict_leads_to_and_its_verdict_then_126s_rule():
    text = report(oracle_run(), offer_structure_labels=labels_of(oracle_run()))

    assert text.startswith(block(
        "## The decision rule on the Structure Fact (#141)",
        "",
        *RULE_FACT_TEXT,
        "",
        *RUBRIC_TEXT,
        "",
        *LEADS_TO_TEXT,
        "",
        RULE_FACT_NOTE_TEXT,
        "",
        "## The verdict on the Structure Fact",
        "",
        "Verdict: the fact helps. O's structure-aware offer rate, 10/20 (50%), is more than 5 points above both A's, "
        "6/20 (30%), and O-flip's, 8/20 (40%), and O is within 5 points of A on both offer rates and cluster focus "
        "match.",
        "",
        "This leads to: supply the fact as text computed from the Marks next, and build a perception call only if the "
        "model itself must see it.",
        "",
        READ_FROM_GRADES,
        "",
        *COMPARISONS_HELPING,
        "",
        "## The decision rule against A (#126)",
    ))


LLM_JUDGE = "Grading by an LLM judge isn't yet validated against human raters."


def read_from_grades(left_out="", graders="`hand`"):
    """What the verdict on the fact says it read: the graded labels, by `graders`, leaving out `left_out`, said."""
    return ("Read from the graded labels, in `offer-structure-labels.jsonl`, graded by " + graders + "." +
            (" " + left_out if left_out else "") + " " + LLM_JUDGE)


# What the verdict on the fact says it read, with every pair's offer that reached the User graded by hand: each label
# line labels_of writes has no grader, as those written before graders were named.
READ_FROM_GRADES = read_from_grades()


def labels_of(samples, disagree=0, ungraded=0):
    """A graded label of each minimal pair's offer that reached the User in `samples`, each the keyword check's label,
    but for O's first `disagree` structure-aware offers, labelled `none`, and A's first `ungraded` offers, not
    graded."""
    labels, left, skip = [], disagree, ungraded
    for s in samples:
        if s.get("pair") is None or s["line"]["card"] is None:
            continue
        if s["arm"] == "A" and skip:
            skip -= 1
            continue
        says = offer_structure_keyword(s)
        if s["arm"] == "O" and says == "right" and left:
            says, left = "none", left - 1
        labels.append({"case": s["case"], "arm": s["arm"], "run": s["run"], "sample": s["sample"],
                       "card_text": s["line"]["card"]["card_text"], "intent": s["line"]["intent"], "label": says,
                       "uncertain": False})
    return labels


def verdict_on_fact(text):
    """report.md's verdict on the Structure Fact, from its heading to #126's rule."""
    return text[text.index("## The verdict on the Structure Fact"):text.index("## The decision rule against A")]


@pytest.mark.parametrize("samples, labels, said", [
    (oracle_run(o=7, o_focus=8), labels_of(oracle_run(o=7, o_focus=8)),
     ["Verdict: the fact doesn't help. Of the rule's conditions, these failed:",
      "- O's structure-aware offer rate is 5 points above A's, not more than 5 points above.\n"
      "- O's structure-aware offer rate is 5 points below O-flip's, not more than 5 points above.\n"
      "- O's cluster focus match is 10 points below A's.",
      "This leads to: stop image work on the attended Marks' structure, with this run as the reason.",
      READ_FROM_GRADES]),
    (oracle_run(), labels_of(oracle_run(), disagree=7),
     ["Verdict: the fact doesn't help. Of the rule's conditions, these failed:",
      "- O's structure-aware offer rate is 15 points below A's, not more than 5 points above.\n"
      "- O's structure-aware offer rate is 25 points below O-flip's, not more than 5 points above.",
      "This leads to: stop image work on the attended Marks' structure, with this run as the reason.",
      READ_FROM_GRADES]),
    (oracle_run(), labels_of(oracle_run(), ungraded=3),
     ["Verdict: the fact helps. O's structure-aware offer rate, 10/20 (50%), is more than 5 points above both A's, "
      "3/17 (18%), and O-flip's, 8/20 (40%), and O is within 5 points of A on both offer rates and cluster focus "
      "match.",
      "This leads to: supply the fact as text computed from the Marks next, and build a perception call only if the "
      "model itself must see it.",
      read_from_grades("3 offers on the minimal pairs that reached the User have no grade, so are left out of the "
                       "rate.")]),
], ids=["fails", "graded labels fail", "partly graded"])
def test_the_verdict_on_the_fact_says_which_conditions_failed_what_it_leads_to_and_that_it_read_the_graded_labels(
        samples, labels, said):
    assert verdict_on_fact(report(samples, offer_structure_labels=labels)).startswith(block(
        "## The verdict on the Structure Fact", "", *[line for paragraph in said for line in (paragraph, "")],
        COMPARISONS_HEADING))


@pytest.mark.parametrize("samples, said", [
    ([s for s in oracle_run() if s["arm"] != "O-flip"],
     "No verdict: the rule holds O against A and O-flip, and this run didn't measure O-flip."),
    (standing_under("A", 10, 18, 2) + standing_under("D", 10, 18, 2),
     "No verdict: the rule holds O against A and O-flip, and this run didn't measure O and O-flip."),
    ([s for s in oracle_run() if not (s["arm"] == "A" and s.get("pair"))],
     "No verdict: the rule holds O against A on the structure-aware offer rate, cluster focus match and both offer "
     "rates, and against O-flip on the structure-aware offer rate, and this run didn't cover the structure-aware offer "
     "rate on the minimal pairs under A."),
    (offers_on_pairs("A", 6) + offers_on_pairs("O", 10) + offers_on_pairs("O-flip", 8),
     "No verdict: the rule holds O against A on the structure-aware offer rate, cluster focus match and both offer "
     "rates, and against O-flip on the structure-aware offer rate, and this run didn't cover cluster focus match, the "
     "offer rate on `offer` cases and the offer rate on `silent` cases under A and O."),
], ids=["no o-flip", "no oracle arm", "no pair under a", "narrowed to the pairs"])
def test_with_nothing_to_score_the_report_gives_no_verdict_on_the_fact_and_names_what_the_run_didnt_cover(
        samples, said):
    """With no pair measured, there's no offer to grade, so no grader to name."""
    read = (READ_FROM_GRADES if any(s.get("pair") for s in samples) else
            "Read from the graded labels, in `offer-structure-labels.jsonl`.")
    assert verdict_on_fact(report(samples, offer_structure_labels=labels_of(samples))) == block(
        "## The verdict on the Structure Fact", "", said, "", read, "", "")


NOTHING_GRADED_UNDER_ANY = (
    "No verdict: the rule holds O against A on the structure-aware offer rate, cluster focus match and both offer "
    "rates, and against O-flip on the structure-aware offer rate, and this run didn't cover the structure-aware offer "
    "rate on the minimal pairs under A, O and O-flip.")


def test_with_no_graded_labels_the_report_gives_no_verdict_on_the_fact_and_says_why():
    assert verdict_on_fact(report(oracle_run())) == block(
        "## The verdict on the Structure Fact", "", NOTHING_GRADED_UNDER_ANY, "",
        "Read from the graded labels, but there are none beside the samples, in `offer-structure-labels.jsonl`, so "
        "there's nothing to read.", "", "")
    assert verdict_on_fact(report(oracle_run(), offer_structure_labels=[])) == block(
        "## The verdict on the Structure Fact", "", NOTHING_GRADED_UNDER_ANY, "",
        "Read from the graded labels, in `offer-structure-labels.jsonl`. 60 offers on the minimal pairs that reached "
        "the User have no grade, so are left out of the rate.", "", "")


def test_a_label_lines_grader_is_read_and_one_without_reads_as_hand_and_both_reports_name_the_graders(tmp_path):
    """Each graded measure, the verdict on the fact and the structure-aware offer rate by the graded labels, names its
    graders, in the order they first grade, beside the caveat that an LLM judge isn't yet validated."""
    labels = [dict(label, grader="claude-opus-5-5") if label["arm"] != "O" else label for label in
              labels_of(oracle_run())]
    write_offer_labels(tmp_path, labels)

    write_results(tmp_path, [], oracle_run())

    said = read_from_grades(graders="`claude-opus-5-5` and `hand`")
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert said in verdict_on_fact(text)
    aware = text[text.index("## The structure-aware offer rate on the minimal pairs"):text.index("## Arm A")]
    graded = block("", "Graded by `claude-opus-5-5` and `hand`. " + LLM_JUDGE, "", BY_THE_KEYWORD_CHECK[0])
    assert aware.index("By the graded labels:") < aware.index(graded)
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert said.replace("`", "") in page.lines("verdict-fact")
    assert ("Graded by claude-opus-5-5 and hand. " + LLM_JUDGE) in page.lines("structure-aware")


def test_an_arm_none_of_whose_pairs_offers_was_graded_scores_nothing_of_the_structure_aware_offer_rate():
    """A's silent sample on the pair counts as `none` once any of its offers is graded, but alone it's no rate: the rule
    never reads an arm no one graded as a fail."""
    samples = oracle_run() + [offering_member("apart", "A", 2, None, APART_INTENT, outcome="silent")]

    assert verdict_on_fact(report(samples, offer_structure_labels=labels_of(samples, ungraded=20))).startswith(block(
        "## The verdict on the Structure Fact", "",
        "No verdict: the rule holds O against A on the structure-aware offer rate, cluster focus match and both offer "
        "rates, and against O-flip on the structure-aware offer rate, and this run didn't cover the structure-aware "
        "offer rate on the minimal pairs under A."))
    assert "| Structure-aware offer rate more than 5 points above A's | 10/20 (50%) | A | 6/21 (29%)" in report(
        samples, offer_structure_labels=labels_of(samples))


def write_offer_labels(folder, labels):
    """`labels` as the offer-structure-labels.jsonl beside a run's samples, a line each."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / OFFER_STRUCTURE_LABELS_FILE).write_text("".join(json.dumps(line) + "\n" for line in labels),
                                                      encoding="utf-8")


def test_report_html_opens_with_141s_rule_the_rubric_what_each_verdict_leads_to_and_its_verdict_then_126s(tmp_path):
    write_offer_labels(tmp_path, labels_of(oracle_run()))
    write_results(tmp_path, [], oracle_run())
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))

    assert list(page.text)[:4] == ["rule-fact", "verdict-fact", "rule-against-a", "verdict-against-a"]
    assert page.lines("rule-fact") == (
        ["The decision rule on the Structure Fact (#141)"] +
        [step[len("1. "):].replace("`", "") for step in RULE_FACT_TEXT] +
        [line.lstrip("- ").replace("`", "") for line in RUBRIC_TEXT + LEADS_TO_TEXT if line] +
        [RULE_FACT_NOTE_TEXT])
    assert page.lines("verdict-fact") == [
        "The verdict on the Structure Fact",
        "Verdict: the fact helps. O's structure-aware offer rate, 10/20 (50%), is more than 5 points above both A's, "
        "6/20 (30%), and O-flip's, 8/20 (40%), and O is within 5 points of A on both offer rates and cluster focus "
        "match.",
        "This leads to: supply the fact as text computed from the Marks next, and build a perception call only if the "
        "model itself must see it.",
        READ_FROM_GRADES.replace("`", ""),
    ] + [line.rstrip(" |").replace("`", "") for line in COMPARISONS_HELPING if not line.startswith("|---")]


def test_report_html_reads_the_graded_labels_beside_the_samples_for_the_verdict_on_the_fact(tmp_path):
    write_offer_labels(tmp_path, labels_of(oracle_run(), disagree=7))

    write_results(tmp_path, [], oracle_run())

    verdict = Sections((tmp_path / "report.html").read_text(encoding="utf-8")).lines("verdict-fact")
    assert verdict[1] == "Verdict: the fact doesn't help. Of the rule's conditions, these failed:"
    assert READ_FROM_GRADES.replace("`", "") in verdict
    assert ("| Structure-aware offer rate more than 5 points above A's | 3/20 (15%) | A | 6/20 (30%) | 15 points "
            "below, p = 0.500 over 2 cases | no") in verdict


def test_126s_rule_doesnt_judge_o_or_o_flip_which_it_wasnt_fixed_for_and_the_reports_say_so(tmp_path):
    """O, told the structure, would have the best structure match; #141's rule judges it instead."""
    assert decide_against_a({"A": arm(10), "H": arm(16), "O": arm(20), "O-flip": arm(0)}).winner == "H"
    assert decide_against_a({"A": arm(10), "O": arm(20)}) == (None, (), {})
    unscored_o = arm(20)._replace(cluster_focus=Tally(0, 0))
    assert decide_against_a({"A": arm(10), "H": arm(16), "O": unscored_o}).winner == "H"

    unjudged = ("O and O-flip aren't judged: #126's rule was fixed for the image arms before they were added. #141's "
                "rule, above, judges them.")
    text = report(oracle_run())
    assert text[text.index("## The verdict against A"):text.index("## The diagnosis")] == block(
        "## The verdict against A", "", "No verdict: no arm the rule judges but A was measured.", "", unjudged, "", "")
    with_h = report(oracle_run() + standing_under("H", 10, 18, 2) + on_pairs("H", 16) + on_pairs("A", 10))
    assert "\n\nO and O-flip aren't judged" in with_h[with_h.index("## The verdict against A"):]
    assert "Verdict: H beats A." in with_h

    write_results(tmp_path, [], oracle_run())
    assert unjudged in Sections((tmp_path / "report.html").read_text(encoding="utf-8")).lines("verdict-against-a")


# ---- The results a run writes ----

# The first moment of a session, with nothing done yet, labelled as needing no help.
JUST_STARTED = Case("just-started", "silent", "Looked at the first Chart.", golden_moment("pause"))


def measured(fake_model):
    """Under D, in one run, NEEDS_HELP's 4 samples: 2 offers, one stopped, one silent; JUST_STARTED's 3: one silent,
    one offer, and a call failing."""
    fake_model.script(*observed(answer(offering()), answer(offering()), answer(offering(cited=("D99",))),
                                answer(SILENT), answer(SILENT), answer(offering()), Scripted(None, status=500)))
    return (measure_arms([NEEDS_HELP], settings(fake_model), arms=("D",), runs=1, samples=4) +
            measure_arms([JUST_STARTED], settings(fake_model), arms=("D",), runs=1, samples=3))


def test_a_run_writes_the_report_with_every_samples_outcome_and_the_sidecars_lines(tmp_path, fake_model):
    samples = measured(fake_model)

    write_results(tmp_path, [NEEDS_HELP, JUST_STARTED], samples)

    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert report(samples) in text
    assert "- `pause` (`offer`): Stopped after one Dwell." in text.splitlines()
    assert "| `pause` | `offer` | H1 pause | 2/4 (50%) | 1/4 (25%) | unknown_cited_id 1 | none |" in text.splitlines()
    assert ("| `pause` | D | 1 | 1 | offer reached the User | " + offering()["offer"]["card_text"] + " |"
            ) in text.splitlines()
    assert "| `pause` | D | 1 | 3 | stopped: unknown_cited_id | " in text
    assert ("| `pause` | D | 1 | 4 | model silent | " + SILENT["why"] + " |") in text.splitlines()
    assert "| `just-started` | D | 1 | 3 | no judgement: model_error | " in text
    lines = [json.loads(line) for line in (tmp_path / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(line["case"], line["label"], line["image_set"], line["run"], line["sample"]) for line in lines] == [
        ("pause", "offer", "D", 1, 1), ("pause", "offer", "D", 1, 2), ("pause", "offer", "D", 1, 3),
        ("pause", "offer", "D", 1, 4), ("just-started", "silent", "D", 1, 1), ("just-started", "silent", "D", 1, 2),
        ("just-started", "silent", "D", 1, 3)]
    assert lines[2]["line"]["checks"][-1]["check"] == "cited_ids_exist"


def test_a_run_keeps_each_samples_observation_in_samples_jsonl_and_shows_it_in_report_html(tmp_path, fake_model):
    """Every sample's Observation was answered, even the one whose judgement's call then failed."""
    write_results(tmp_path, [NEEDS_HELP, JUST_STARTED], measured(fake_model))

    kept = read_samples(tmp_path / "samples.jsonl")
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert [s["line"]["observation"] for s in kept] == [OBSERVATION] * 7
    shown = [line for line in page.lines("case-pause") + page.lines("case-just-started") if line.startswith("Run ")]
    assert len(shown) == 6 and all(" Observation: " + OBSERVATION + " Focus: " in line for line in shown)


@pytest.mark.parametrize("concurrency", [1, 2])
def test_a_run_writes_each_samples_line_as_its_measured_so_a_run_cut_short_keeps_every_completed_one(
        tmp_path, fake_model, concurrency):
    """The second case's moment isn't in the moment's form, so the sidecar refuses it and the run stops there: no
    other sample is started, but the first case's first, taken before it or still in flight beside it, is kept. A file
    left from an earlier run is started afresh."""
    write_case(tmp_path / "cases", "a-first", "offer", golden_moment("pause"))
    broken = write_case(tmp_path / "cases", "b-broken", "silent", golden_moment("pause"))
    (broken / "moment.json").write_text(json.dumps({"moment": {"id": "H1"}}), encoding="utf-8")
    samples_file = tmp_path / "results" / "samples.jsonl"
    samples_file.parent.mkdir()
    samples_file.write_text("a line from an earlier run\n", encoding="utf-8")
    fake_model.answer_by(by_call(delay=0.5, judgement=offering()))

    with pytest.raises(AssertionError):
        measure_arms(load_cases(tmp_path / "cases"), settings(fake_model), arms=("D",), runs=1, samples=2,
                     samples_file=samples_file, concurrency=concurrency)

    kept = read_samples(samples_file)
    assert [(s["case"], s["image_set"], s["run"], s["sample"]) for s in kept] == [("a-first", "D", 1, 1)]
    assert [s["line"]["reason"] for s in kept] == [None]
    assert len(fake_model.requests) == 2


def test_the_samples_written_as_they_come_are_those_the_run_gives(tmp_path, fake_model):
    samples_file = tmp_path / "samples.jsonl"
    fake_model.script(*observed(answer(offering()), answer(SILENT), answer(SILENT), Scripted(None, status=500)))

    samples = measure_arms([NEEDS_HELP, JUST_STARTED], settings(fake_model), arms=("A", "D"), runs=1, samples=1,
                           samples_file=samples_file)

    assert len(samples) == 4 and read_samples(samples_file) == samples


# ---- Concurrent sampling ----

def by_call(delay=0.1, judgement=SILENT):
    """The fake model's answer to each call, whatever order calls come in: the Observation, in free text, to a call
    with no response form, and `judgement` to one with it, each after `delay` seconds, so calls overlap."""
    return lambda request: (answer(judgement, delay=delay) if "response_format" in request
                            else Scripted(OBSERVATION, delay=delay))


def two_cases(cases_folder):
    write_case(cases_folder, "a-first", "offer", golden_moment("pause"))
    write_case(cases_folder, "b-second", "silent", golden_moment("pause"))
    return load_cases(cases_folder)


def keyed(samples):
    """Each sample by what tells it from every other, with what it was measured as and what its line logs of it."""
    return {(s["case"], s["arm"], s["run"], s["sample"]): (s["label"], s["image_set"], s["line"]["image_set"],
                                                           s["line"]["reason"]) for s in samples}


def test_at_concurrency_n_a_run_takes_exactly_the_samples_it_takes_one_at_a_time(tmp_path, fake_model):
    cases = two_cases(tmp_path)
    fake_model.answer_by(by_call(delay=0.02))
    one_at_a_time = measure_arms(cases, settings(fake_model), arms=("A", "D"), runs=1, samples=2)
    fake_model.answer_by(by_call(delay=0.02))

    concurrently = measure_arms(cases, settings(fake_model), arms=("A", "D"), runs=1, samples=2, concurrency=3)

    assert len(concurrently) == len(one_at_a_time) == 8
    assert keyed(concurrently) == keyed(one_at_a_time)
    assert len(keyed(concurrently)) == 8


@pytest.mark.parametrize("concurrency", [1, 3])
def test_the_model_server_never_has_more_calls_in_flight_than_the_concurrency(tmp_path, fake_model, concurrency):
    """Each moment's calls take long enough for the next moments' to start, so as many are in flight as allowed."""
    fake_model.answer_by(by_call(delay=0.3))

    measure_arms(two_cases(tmp_path), settings(fake_model), arms=("A", "D"), runs=1, samples=1,
                 concurrency=concurrency)

    assert len(fake_model.requests) == 8
    assert fake_model.most_in_flight == concurrency


def test_each_samples_line_is_read_back_from_its_own_session_folder(tmp_path, fake_model, monkeypatch):
    """Two arms tag the request they post with the arm, the case and the session folder they prepared it in, so a
    line read from another sample's folder would carry another's tag."""
    prepared = []

    def tagging(arm):
        def prepare(case, folder):
            prepared.append(str(folder))
            moment = copy.deepcopy(case.moment)
            moment["moment"]["id"] = arm + "|" + case.name + "|" + str(folder)
            return moment
        return prepare

    for arm in ("T1", "T2"):
        monkeypatch.setitem(ARMS, arm, offer_eval.Arm(arm, "A", "text only, tagged", tagging(arm)))
    fake_model.answer_by(by_call(delay=0.05))

    samples = measure_arms(two_cases(tmp_path), settings(fake_model), arms=("T1", "T2"), runs=1, samples=3,
                           concurrency=4)

    tags = [s["line"]["moment"].split("|") for s in samples]
    assert len(samples) == 12 and len(set(prepared)) == 12
    assert [(arm, case) for arm, case, _ in tags] == [(s["arm"], s["case"]) for s in samples]
    assert sorted(folder for _, _, folder in tags) == sorted(prepared)


def health_status(fake_model, folder):
    """The status a fresh sidecar calling the fake model answers a `proactive` session's health check in `folder`
    with."""
    client = TestClient(create_app(settings(fake_model)))
    return client.post("/health", json={"session_folder": str(folder), "condition": "proactive"}).status_code


@pytest.mark.parametrize("concurrency", [1, 3])
def test_a_run_asks_the_model_server_for_its_models_once_not_once_per_sample(tmp_path, fake_model, concurrency):
    fake_model.answer_by(by_call(delay=0))

    samples = measure_arms(two_cases(tmp_path / "cases"), settings(fake_model), arms=("A", "D"), runs=2, samples=2,
                           concurrency=concurrency)

    assert len(samples) == 16 and fake_model.models_asked == 1
    fake_model.models_status = 500
    assert health_status(fake_model, tmp_path) == 503, "after the run, a sidecar's health check asks again"


def test_a_run_whose_model_server_doesnt_answer_stops_before_any_sample(tmp_path, fake_model):
    samples_file = tmp_path / "samples.jsonl"
    fake_model.answer_by(by_call(delay=0))
    fake_model.models_status = 500

    with pytest.raises(RuntimeError) as stopped:
        measure_arms(two_cases(tmp_path / "cases"), settings(fake_model), arms=("A", "D"), runs=1, samples=2,
                     samples_file=samples_file, concurrency=2)

    assert fake_model.models_asked == 1 and fake_model.requests == []
    assert str(stopped.value) == unreachable(settings(fake_model))
    assert not samples_file.exists() or read_samples(samples_file) == []
    assert health_status(fake_model, tmp_path) == 503, "a sidecar's health check still asks"


def test_a_run_stops_before_any_sample_when_the_sidecar_no_longer_has_the_health_check_it_stands_in_for(
        tmp_path, fake_model, monkeypatch):
    """The run stands in for sidecar.app's `unreachable` for its length; were app.py to stop calling it by that name,
    the stand-in would stand in for nothing, and each sample would ask the model server again, so the run says so."""
    import sidecar.app
    monkeypatch.delattr(sidecar.app, "unreachable")
    fake_model.answer_by(by_call(delay=0))

    with pytest.raises(RuntimeError, match="sidecar.app has no `unreachable`"):
        measure_arms(two_cases(tmp_path / "cases"), settings(fake_model), arms=("A",), runs=1, samples=1)

    assert fake_model.requests == []


def arm_column(text, heading):
    """Per arm, its cell in the report's first table under `heading`."""
    [headings, *rows] = arm_rows(text)
    return {row[0]: row[headings.index(heading)] for row in rows}


def test_a_model_call_that_times_out_is_counted_for_its_arm(tmp_path, fake_model):
    """Under D, each Observation's call, the one with images, takes longer than the sidecar waits, so no judgement is
    asked; under A, each sample's two calls are answered."""
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    slow_with_images = by_call(delay=0.02)
    fake_model.answer_by(lambda request: replace(slow_with_images(request), delay=1.0)
                         if "image_url" in json.dumps(request) else slow_with_images(request))
    model = ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=0.4)

    samples = measure_arms([case], model, arms=("A", "D"), runs=1, samples=2, concurrency=2)

    assert [s["line"]["reason"] for s in samples if s["arm"] == "D"] == ["no_observation"] * 2
    assert arm_column(report(samples), "Model calls timed out") == {"A": "0/4 (0%)", "D": "2/2 (100%)"}


def test_a_judgements_call_that_timed_out_is_counted_too():
    """FIXED's second run of `just-started` under A timed out on its judgement, with the Observation off."""
    assert arm_column(report(FIXED), "Model calls timed out") == {"A": "1/4 (25%)", "D": "0/4 (0%)"}


CONCURRENTLY = ("Samples were taken up to 2 at a time, so each moment's model latency was measured with up to 2 "
                "moments in flight at once, and is longer than with one: read the Space's own latency from a run at "
                "concurrency 1.")
LATENCY_AT_2 = "Median model latency per moment, at concurrency 2"


def test_both_reports_state_the_concurrency_and_label_median_latency_as_measured_under_it(tmp_path, fake_model):
    [case] = load_cases(write_case(tmp_path / "cases", "c", "offer", golden_moment("pause")).parent)
    fake_model.answer_by(by_call(delay=0.02))
    samples = measure_arms([case], settings(fake_model), arms=("A", "D"), runs=1, samples=2, concurrency=2)

    write_results(tmp_path / "results", [case], samples)

    assert {s["concurrency"] for s in read_samples(tmp_path / "results" / "samples.jsonl")} == {2}
    text = (tmp_path / "results" / "report.md").read_text(encoding="utf-8")
    assert block(CONCURRENTLY, "", "| Arm | Images | Samples | ") in text
    assert set(arm_column(text, LATENCY_AT_2)) == {"A", "D"}
    page = Sections((tmp_path / "results" / "report.html").read_text(encoding="utf-8"))
    latency = page.lines("latency")
    assert latency[:2] == ["Concurrency and latency", CONCURRENTLY]
    assert latency[2].startswith("| Arm | Images | Samples | " + LATENCY_AT_2 + " | Model calls timed out")
    assert [row.split(" | ")[0] for row in latency[3:]] == ["| A", "| D"]


@pytest.mark.parametrize("concurrencies, said, heading", [
    ([1], "Samples were taken one at a time, as the Space makes its calls, so each moment's model latency was "
          "measured with no other moment in flight.", "Median model latency per moment, at concurrency 1"),
    ([None], "Samples were taken one at a time, as the Space makes its calls, so each moment's model latency was "
             "measured with no other moment in flight.", "Median model latency per moment, at concurrency 1"),
    ([1, 4], "Samples were taken at concurrency 1 and 4, so they come from more than one run, and their model "
             "latencies were measured with different numbers of moments in flight at once: compare them only within "
             "a run.", "Median model latency per moment, at concurrency 1 and 4"),
], ids=["one at a time", "from before concurrency", "mixed"])
def test_the_report_says_when_samples_were_taken_one_at_a_time_or_at_more_than_one_concurrency(concurrencies, said,
                                                                                             heading):
    """A sample saved before concurrency was taken one at a time."""
    samples = [dict(sample, concurrency=concurrency) if concurrency else sample
               for sample, concurrency in zip(FIXED, concurrencies * len(FIXED))]

    text = report(samples)

    assert block(said, "", "| Arm | Images | Samples | ") in text
    assert heading in arm_rows(text)[0]


OBSERVATION_ON = "The Observation was on: at each moment the model said what the User did, then judged."
OBSERVATION_OFF = "The Observation was off: each moment was judged in one call, with no Observation."


@pytest.mark.parametrize("observe, scripted, calls, said", [
    pytest.param(True, observed(answer(offering()), answer(SILENT)), 4, OBSERVATION_ON, id="on"),
    pytest.param(False, [answer(offering()), answer(SILENT)], 2, OBSERVATION_OFF, id="off"),
])
def test_report_md_and_report_html_say_whether_the_observation_was_on(tmp_path, fake_model, observe, scripted, calls,
                                                                      said):
    fake_model.script(*scripted)
    model = ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=5, observe=observe)
    samples = measure_arms([NEEDS_HELP], model, arms=("D",), runs=1, samples=2)

    write_results(tmp_path, [NEEDS_HELP], samples)

    assert len(fake_model.requests) == calls
    assert [s["line"]["reason"] for s in samples] == [None, "model_silent"]
    assert (tmp_path / "report.md").read_text(encoding="utf-8").startswith(block("# Offer eval", "", said, ""))
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert page.index("<h1>Offer eval</h1>") < page.index("<p>" + said + "</p>") < page.index('<section id="rule">')


def test_the_report_says_which_samples_had_the_observation_when_they_come_from_runs_with_it_on_and_off(tmp_path):
    on = dict(FIXED[0], line=dict(FIXED[0]["line"], observation="They read one row.",
                                  observation_call={"finish_reason": "stop", "usage": None, "model_latency": 1.0,
                                                    "error": None}))
    off = dict(FIXED[1], line=dict(FIXED[1]["line"], observation=None, observation_call=None))

    write_results(tmp_path, [], [on, off, off])

    assert ("The Observation was on in 1 of 3 samples and off in the rest, so they come from more than one run." in
            (tmp_path / "report.md").read_text(encoding="utf-8").splitlines())


def test_with_no_samples_the_report_doesnt_say_whether_the_observation_was_on():
    said = observation_said([])

    assert said not in (OBSERVATION_ON, OBSERVATION_OFF)
    assert said == "There were no samples, so nothing says whether the Observation was on."


def test_the_report_read_back_from_samples_jsonl_is_the_report_written(tmp_path):
    """So a run's report can be drawn again, or extended, from its samples, with no model server."""
    write_results(tmp_path, [], FIXED)

    assert read_samples(tmp_path / "samples.jsonl") == FIXED


def test_both_reports_give_each_arms_offering_with_the_always_offer_and_never_offer_baselines(tmp_path):
    """Under A, on two `offer` cases, 3 of 4 offers reached the User, a check stopping the fourth; on the `silent`
    case, 1 of 2; a minimal pair's offer is left out, as the guardrails leave it. So recall is 3/4, the false-alarm
    rate 1/2, precision 3 of the 4 offers, over the 3 cases they came on, F1 2·3/(2·3 + 1 + 1) and accuracy (3 + 1)/6.
    Of the 3 cases, 2 are `offer`: always offering is right on 2, never offering on 1."""
    samples = [fixed("pause", "offer", "A", 1, "offer", 2000, 1.0), fixed("pause", "offer", "A", 2, "offer", 2000, 1.0),
               fixed("spot", "offer", "A", 1, "offer", 2000, 1.0),
               fixed("spot", "offer", "A", 2, "stopped: untraced_number", 2000, 1.0),
               fixed("just-started", "silent", "A", 1, "offer", 2000, 1.0),
               fixed("just-started", "silent", "A", 2, "silent", 2000, 1.0),
               fixed("apart", "offer", "A", 1, "offer", 2000, 1.0, pair="pair", expected_structure="apart")]
    rows = ["| Arm | Recall, `offer` | False-alarm rate, `silent` | Precision | F1 | Accuracy |",
            "|---|---|---|---|---|---|",
            "| A | 3/4 (75%), 2 cases | 1/2 (50%), 1 case | 3/4 (75%), 3 cases | 75%, 3 cases, 6 samples | "
            "4/6 (67%), 3 cases |",
            "| Always offer | 100%, 2 cases | 100%, 1 case | 67%, 3 cases | 80%, 3 cases | 67%, 3 cases |",
            "| Never offer | 0%, 2 cases | 0%, 1 case | none | 0%, 3 cases | 33%, 3 cases |"]

    write_results(tmp_path, [], samples)

    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "## Each arm's offering" in markdown and block(*rows) in markdown
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert page.lines("offering")[0] == "Each arm's offering"
    assert [row.replace("`", "").removesuffix(" |") for row in rows[:1] + rows[2:]] == [
        line for line in page.lines("offering") if line.startswith("|")]


# ---- report.html ----

class Sections(HTMLParser):
    """report.html's text, a line per paragraph, heading, list item and table row, each of a row's cells after "| ",
    a list in a cell going on below its row, by the id of the section it's in, in order; and the source of each image
    in each."""

    def __init__(self, page):
        super().__init__()
        self.text, self.images, self.current = {}, {}, None
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        if tag == "section":
            self.current = dict(attrs)["id"]
            self.text[self.current], self.images[self.current] = "", []
        elif self.current and tag == "img":
            self.images[self.current].append(dict(attrs)["src"])
        elif self.current and tag in ("p", "h2", "h3", "li", "tr", "figcaption"):
            self.text[self.current] += "\n"
        elif self.current and tag in ("td", "th"):
            self.text[self.current] += "| "

    def handle_endtag(self, tag):
        if tag == "section":
            self.current = None
        elif self.current and tag in ("td", "th"):
            self.text[self.current] += " "

    def handle_data(self, data):
        if self.current:
            self.text[self.current] += data

    def lines(self, section):
        return [line.strip() for line in self.text[section].splitlines() if line.strip()]


SWEPT = "The User swept over the Chart without stopping on a Mark."
SAW_SMALL_PETALS = "The tooltip showed the Marks of PetalLengthCm 1.3 to 1.7, rows the User hadn't read before."

# Under A and D, two samples of a cluster case, the scatter, and one of a case with no Reference Region: under A, a
# focus identifying no Reference Region with a bare cluster, then small petals with setosa, one offer reaching the User,
# and the model silent on the other case, with Observations naming no Reference Region, or none; under D, small petals
# twice, with setosa and then a bare cluster, and in both Observations, both offers reaching the User, and an offer
# reaching the User on the other case, with an intent and an Observation that would be markup.
PAGE_SAMPLES = [
    fixed(SCATTER, "offer", "A", 1, "silent", 2000, 1.0, intent="Exploring a cluster of Marks.",
          expected_fields=PETALS, focus=UNSETTLED_SWEEP, observation=SWEPT),
    fixed(SCATTER, "offer", "A", 1, "offer", 2000, 1.0, sample=2, intent=SETOSA, expected_fields=PETALS,
          focus=SMALL_PETALS),
    fixed("did-nothing", "silent", "A", 1, "silent", 2000, 1.0, intent="Nothing to infer yet.",
          observation="The User did nothing yet."),
    fixed(SCATTER, "offer", "D", 1, "offer", 8000, 2.0, intent=SETOSA, expected_fields=PETALS, focus=SMALL_PETALS,
          observation=SAW_SMALL_PETALS),
    fixed(SCATTER, "offer", "D", 1, "offer", 8000, 2.0, sample=2, intent="Exploring a cluster of Marks.",
          expected_fields=PETALS, focus=SMALL_PETALS, observation=SAW_SMALL_PETALS),
    fixed("did-nothing", "silent", "D", 1, "offer", 8000, 2.0, intent="<script>alert('rows & Marks')</script>",
          observation="<b>Nothing</b> & no rows."),
]


def written_page(tmp_path, samples=PAGE_SAMPLES):
    write_cluster_case(tmp_path / "cases", SCATTER)
    write_plain_case(tmp_path / "cases", "did-nothing")
    write_results(tmp_path / "results", load_cases(tmp_path / "cases"), samples)
    return (tmp_path / "results" / "report.html").read_text(encoding="utf-8")


def test_report_html_opens_with_the_rules_and_their_verdicts_then_the_confounds_then_a_section_per_case(tmp_path):
    page = Sections(written_page(tmp_path))

    assert list(page.text) == ["rule-fact", "verdict-fact", "rule-against-a", "verdict-against-a", "diagnosis", "rule",
                               "verdict", "rule-pace", "verdict-pace", "rule-examples", "verdict-examples",
                               "offering", "confounds",
                               "against-a", "structure-match", "structure-aware", "quality", "examples-measures",
                               "rule-ablations", "readings-ablations",
                               "adr-0010", "latency", "case-" + SCATTER,
                               "case-did-nothing"]
    assert page.lines("rule") == ["The decision rule between image sets (#107)"] + [
        step[len("1. "):].replace("`", "") for step in RULE_TEXT if step and step[0].isdigit()] + [
        RULE_TEXT[-1].replace("`", "")]
    assert (tmp_path / "results" / "report.md").is_file() and (tmp_path / "results" / "samples.jsonl").is_file()


def test_report_htmls_verdict_says_which_image_set_wins_which_were_ruled_out_and_where_each_stands(tmp_path):
    """A's offer rate on `offer` cases is 50 points below D's, so A is ruled out; no run measured E or F."""
    page = Sections(written_page(tmp_path))

    assert page.lines("verdict") == [
        "The verdict between image sets",
        "Verdict: D. Its cluster focus match, 2/2 (100%), is the best of the image sets not ruled out, and no other is "
        "within 5 points of it.",
        "Ruled out: A, as its offer rate on offer cases is 50 points below D's.",
        "| Arm | Images | Cluster focus match | Offer reached the User, offer | Offer reached the User, silent "
        "| Standing",
        "| A | none (text only) | 1/2 (50%) | 1/2 (50%) | 0/1 (0%) | ruled out",
        "| D | View Capture + the faced Chart's front and side | 2/2 (100%) | 2/2 (100%) | 1/1 (100%) | wins",
        "E and F aren't judged: this run didn't measure D and either of them on turning-back-and-forth or "
        "looking-over-a-new-chart.",
    ]


def test_report_htmls_standings_give_each_image_set_tied_behind_or_with_no_cluster_case():
    samples = (standing("B", 15, 18, 2) + standing("C", 16, 18, 2) + standing("D", 17, 18, 2) +
               [s for s in standing("E", 17, 18, 2) if s["case"] not in CLUSTER_RULES])

    rows = [line for line in Sections(report_html(samples, [], {})).lines("verdict") if line.startswith("| ")]

    assert [row.split(" | ")[0] + " | " + row.split(" | ")[-1] for row in rows[1:]] == [
        "| B | 10 points behind the best", "| C | wins", "| D | tied, but sends more images",
        "| E | no cluster case measured"]


def test_report_htmls_confounds_note_compares_a_with_d_on_the_cluster_cases(tmp_path):
    lines = Sections(written_page(tmp_path)).lines("confounds")

    assert lines[0] == "The cluster cases' confounds"
    assert "setosa has a colour of its own" in lines[1] and "the model may know Iris" in lines[1]
    assert lines[2:] == [
        "| Cluster case | A, text only | D | D against A",
        "| " + SCATTER + " | 1/2 (50%) | 2/2 (100%) | 50 points above, p = 1.000 over 1 case",
        "| Both | 1/2 (50%) | 2/2 (100%) | 50 points above, p = 1.000 over 1 case",
        "D is 50 points above A on the cluster cases, so the images made a difference there.",
    ]


def test_report_html_gives_each_arms_cluster_focus_and_observation_match_carry_rate_and_template_like_foci_against_a(
        tmp_path):
    """Under A, no Observation named the Reference Region, so there's no carry rate to compare D's with."""
    lines = Sections(written_page(tmp_path)).lines("against-a")

    assert lines[0] == "Each arm against A"
    assert "the carry rate" in lines[1] and "the case-level p" in lines[1]
    assert lines[2:] == [
        "| Arm | Images | Cluster focus match | Against A | Cluster Observation match | Against A | Carry rate | "
        "Against A | Template-like foci | Against A",
        "| A | none (text only) | 1/2 (50%) | baseline | 0/2 (0%) | baseline | none | baseline | 0/2 (0%) | baseline",
        "| D | View Capture + the faced Chart's front and side | 2/2 (100%) | 50 points above, p = 1.000 over 1 case | "
        "2/2 (100%) | 100 points above, p = 1.000 over 1 case | 2/2 (100%) | not compared | 0/2 (0%) | level, "
        "p = 1.000 over 1 case",
    ]


@pytest.mark.parametrize("a, d, said", [
    (10, 11, "A is within 5 points of D on the cluster cases, so the text history alone did about as well as the "
             "images: these cases may not have measured the images."),
    (12, 10, "A is 10 points above D on the cluster cases: the text history alone did better than with the images."),
])
def test_report_htmls_confounds_note_says_when_a_did_about_as_well_as_d_or_better(a, d, said):
    page = Sections(report_html(standing("A", a, 18, 2) + standing("D", d, 18, 2), [], {}))

    assert page.lines("confounds")[-1] == said


def test_report_html_gives_each_case_its_behaviour_label_reference_picture_and_a_row_per_arm(tmp_path):
    page = Sections(written_page(tmp_path))
    cluster, plain = "case-" + SCATTER, "case-did-nothing"

    assert page.images == {"rule-fact": [], "verdict-fact": [], "rule-against-a": [], "verdict-against-a": [],
                           "diagnosis": [], "rule": [], "verdict": [], "rule-pace": [], "verdict-pace": [],
                           "rule-examples": [], "verdict-examples": [], "offering": [], "confounds": [], "against-a": [],
                           "structure-match": [], "structure-aware": [],
                           "quality": [], "examples-measures": [], "rule-ablations": [], "readings-ablations": [],
                           "adr-0010": [], "latency": [],
                           cluster: ["reference-regions/" + SCATTER + ".png"],
                           plain: []}
    assert (tmp_path / "results" / page.images[cluster][0]).is_file()
    assert page.lines(cluster) == [
        SCATTER,
        "Label: offer. Moment: H1 pause.",
        "Swept over the blue Mark.",
        "Its Reference Region, setosa's Marks, bright on the front Chart Projection, the rest faded: for the "
        "researcher only, never sent to the model.",
        "| Arm | Images | Offer reached the User | Cluster focus match | Cluster intent match, for reference | "
        "Cluster Observation match, for reference | Column-name match | Sample offers, Observations, focus and intent",
        "| A | none (text only) | 1/2 (50%) | 1/2 (50%) | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) |",
        "Run 1, sample 1, model silent: " + SILENT["why"] + " Observation: " + SWEPT + " Focus: " + UNSETTLED_SWEEP +
        " Intent: Exploring a cluster of Marks.",
        "Run 1, sample 2, offer reached the User: " + OFFER["card_text"] + " Observation: none Focus: " + SMALL_PETALS
        + " Intent: " + SETOSA,
        "| D | View Capture + the faced Chart's front and side | 2/2 (100%) | 2/2 (100%) | 1/2 (50%) | 2/2 (100%) | "
        "1/2 (50%) |",
        "Run 1, sample 1, offer reached the User: " + OFFER["card_text"] + " Observation: " + SAW_SMALL_PETALS +
        " Focus: " + SMALL_PETALS + " Intent: " + SETOSA,
        "Run 1, sample 2, offer reached the User: " + OFFER["card_text"] + " Observation: " + SAW_SMALL_PETALS +
        " Focus: " + SMALL_PETALS + " Intent: Exploring a cluster of Marks.",
    ]
    assert page.lines(plain) == [
        "did-nothing",
        "Label: silent. Moment: H1 pause.",
        "Nothing.",
        "| Arm | Images | Offer reached the User | Sample offers, Observations, focus and intent",
        "| A | none (text only) | 0/1 (0%) |",
        "Run 1, sample 1, model silent: " + SILENT["why"] + " Observation: The User did nothing yet. Focus: none "
        "Intent: Nothing to infer yet.",
        "| D | View Capture + the faced Chart's front and side | 1/1 (100%) |",
        "Run 1, sample 1, offer reached the User: " + OFFER["card_text"] + " Observation: <b>Nothing</b> & no rows. "
        "Focus: none Intent: <script>alert('rows & Marks')</script>",
    ]


def test_report_html_gives_each_minimal_pairs_member_its_reference_picture_with_its_expected_structure(tmp_path):
    """Its picture shows the Marks its sweep went over, not a Reference Region (#132)."""
    for structure in ("among", "apart"):
        write_pair_member(tmp_path / "cases", "swept-" + structure, structure)
    cases = load_cases(tmp_path / "cases")
    samples = [fixed("swept-" + structure, "offer", "A", 1, "silent", 2000, 1.0, pair="pair",
                     expected_structure=structure) for structure in ("among", "apart")]
    write_results(tmp_path / "results", cases, samples)
    page = Sections((tmp_path / "results" / "report.html").read_text(encoding="utf-8"))

    for structure in ("among", "apart"):
        assert page.images["case-swept-" + structure] == ["reference-regions/swept-" + structure + ".png"]
        assert page.lines("case-swept-" + structure)[3] == (
            "The Marks its sweep went over bright on the front Chart Projection, the rest faded; its expected "
            "structure, of the minimal pair pair, is " + structure + ": for the researcher only, never sent to the "
            "model.")


def pair_page_samples():
    """PAIR_SAMPLES' minimal pair's samples, as the pair `pair` of case_folders.write_pair_member, its members
    `swept-apart` and `swept-among`."""
    return [dict(s, case=s["case"].replace(PAIR, "swept"), pair="pair") for s in PAIR_SAMPLES if s.get("pair")]


def written_pair_page(tmp_path):
    for structure in ("among", "apart"):
        write_pair_member(tmp_path / "cases", "swept-" + structure, structure)
    write_results(tmp_path / "results", load_cases(tmp_path / "cases"), pair_page_samples())
    return Sections((tmp_path / "results" / "report.html").read_text(encoding="utf-8"))


def test_report_html_gives_each_arms_structure_match_against_a_then_each_pair_side_by_side_before_the_cases(tmp_path):
    page = written_pair_page(tmp_path)

    assert list(page.text) == ["rule-fact", "verdict-fact", "rule-against-a", "verdict-against-a", "diagnosis", "rule",
                               "verdict", "rule-pace", "verdict-pace", "rule-examples", "verdict-examples",
                               "offering", "confounds",
                               "against-a", "structure-match", "structure-aware", "quality", "examples-measures",
                               "rule-ablations", "readings-ablations",
                               "adr-0010", "latency", "pair-pair",
                               "case-swept-apart", "case-swept-among"]
    lines = page.lines("structure-match")
    assert lines[0] == "Structure match on the minimal pairs"
    assert "says correctly whether the Marks the sweep went over stand apart" in lines[1]
    assert lines[2:] == [
        "| Arm | Images | Structure match | Against A | Structure match on focus, for reference | Against A",
        "| A | none (text only) | 1/2 (50%) | baseline | 1/2 (50%) | baseline",
        "| H | " + H_SHOWN + " | 2/3 (67%) | 16.7 points above, p = 1.000 over 2 cases | 1/3 (33%) | 16.7 points "
        "below, p = 1.000 over 2 cases",
        "| Pair | Member | Expected structure | A | H",
        "| pair | swept-apart | apart | 1/1 (100%) | 1/2 (50%)",
        "| pair | swept-among | among | 0/1 (0%) | 1/1 (100%)",
    ]


def aware_heading(lines):
    """Where a minimal pair's section's structure-aware offer rate starts, in its `lines`."""
    return next(i for i, line in enumerate(lines) if line.startswith("The structure-aware offer rate, by "))


def test_report_html_shows_each_pair_side_by_side_with_its_pictures_expected_structures_and_per_arm_observations(
        tmp_path):
    """Each member's column gives its structure match under the arm and its first Observations, with what the keyword
    check read in each."""
    page = written_pair_page(tmp_path)

    assert page.images["pair-pair"] == ["reference-regions/swept-apart.png", "reference-regions/swept-among.png"]
    assert all((tmp_path / "results" / image).is_file() for image in page.images["pair-pair"])
    lines = page.lines("pair-pair")
    assert lines[0] == "Minimal pair pair"
    assert "the same request text" in lines[1] and "never sent to the model" in lines[1]
    assert lines[2:aware_heading(lines)] == [
        "swept-apart: expected structure apart.",
        "swept-among: expected structure among.",
        "| Arm | Images | Structure match | Structure match on focus, for reference | swept-apart, apart | "
        "swept-among, among",
        "| A | none (text only) | 1/2 (50%) | 1/2 (50%) | 1/1 (100%)",
        "Run 1, sample 1, the keyword check reads apart: " + STANDS_APART + " | 0/1 (0%)",
        "Run 1, sample 1, the keyword check reads apart: " + STANDS_APART,
        "| H | " + H_SHOWN + " | 2/3 (67%) | 1/3 (33%) | 1/2 (50%)",
        "Run 1, sample 1, the keyword check reads apart: " + STANDS_APART,
        "Run 2, sample 1, the keyword check reads both: " + SAYS_BOTH + " | 1/1 (100%)",
        "Run 1, sample 1, the keyword check reads among: " + STANDS_AMONG,
    ]


def written_offer_pair_page(tmp_path, labels=None):
    """report.html of OFFER_PAIR_SAMPLES' minimal pair, as the pair `pair` of case_folders.write_pair_member, its
    members `swept-apart` and `swept-among`, with `labels` of its offers beside its samples, if any."""
    for structure in ("among", "apart"):
        write_pair_member(tmp_path / "cases", "swept-" + structure, structure)
    results = tmp_path / "results"
    results.mkdir()
    if labels is not None:
        (results / OFFER_STRUCTURE_LABELS_FILE).write_text("".join(
            json.dumps(dict(label, case=label["case"].replace(PAIR, "swept"))) + "\n" for label in labels),
            encoding="utf-8")
    samples = [dict(s, case=s["case"].replace(PAIR, "swept"), pair="pair") for s in OFFER_PAIR_SAMPLES if s.get("pair")]
    write_results(results, load_cases(tmp_path / "cases"), samples)
    return Sections((results / "report.html").read_text(encoding="utf-8"))


HTML_HEADING = "| Arm | Images | Structure-aware offer rate | Among offers that reached the User | wrong"


def test_report_html_prints_the_rubric_and_each_arms_structure_aware_offer_rate_by_the_graded_labels_and_keywords(
        tmp_path):
    page = written_offer_pair_page(tmp_path, OFFER_LABELS)

    lines = page.lines("structure-aware")
    assert lines[0] == "The structure-aware offer rate on the minimal pairs"
    assert "a sample whose offer didn't reach the User counts as none" in lines[1]
    assert lines[2:] == [
        "The rubric, fixed in code before any run: an offer is right when it proposes",
        "for an apart member, a task that treats the swept Marks as their own group: comparing them with the rest of "
        "the Chart, or asking what sets them apart;",
        "for an among member, a task that tells the swept Marks apart from the Marks mixed in beside them, or compares "
        "them with their neighbours;",
        "wrong when it proposes the other structure's, and none when it proposes neither.",
        "A task comparing the swept Marks only among themselves, however they're split, such as \"compare "
        "SepalLengthCm across Species for these rows\", proposes neither, so is none: an among task compares them with "
        "the Marks mixed in beside them.",
        "By the graded labels, leaving out 1 offer that reached the User and wasn't graded:",
        HTML_HEADING,
        "| A | none (text only) | 2/4 (50%) | 2/3 (67%) | 1/4 (25%)",
        "| H | " + H_SHOWN + " | 1/2 (50%) | 1/1 (100%) | 0/2 (0%)",
        "Graded by hand. " + LLM_JUDGE,
        "By the keyword check, which the rule doesn't read:",
        HTML_HEADING,
        "| A | none (text only) | 1/4 (25%) | 1/3 (33%) | 1/4 (25%)",
        "| H | " + H_SHOWN + " | 2/3 (67%) | 2/2 (100%) | 0/3 (0%)",
    ]
    assert Sections(report_html(CARRYING, [], {})).lines("structure-aware") == [
        "The structure-aware offer rate on the minimal pairs",
        "No minimal pair was measured, so there's no structure-aware offer rate."]
    ungraded = written_offer_pair_page(tmp_path / "ungraded").lines("structure-aware")
    assert NO_GRADES.replace("`", "") in ungraded and not any(line.startswith("By the graded") for line in ungraded)


def test_report_html_gives_each_pair_per_arm_its_structure_aware_offer_rate_by_the_graded_labels_and_sample_offers(
        tmp_path):
    """Per arm, the rates over the pair, by the graded labels, then each member's own rate and its first offers that
    reached the User, each with what the keyword check and its grade read in it, beside the members' pictures and true
    structures."""
    page = written_offer_pair_page(tmp_path, OFFER_LABELS)

    assert page.images["pair-pair"] == ["reference-regions/swept-apart.png", "reference-regions/swept-among.png"]
    lines = page.lines("pair-pair")
    assert lines[2:4] == ["swept-apart: expected structure apart.", "swept-among: expected structure among."]
    assert lines[aware_heading(lines):] == [
        "The structure-aware offer rate, by the graded labels",
        "| Arm | Images | Structure-aware offer rate | Among offers that reached the User | wrong | "
        "swept-apart, apart | swept-among, among",
        "| A | none (text only) | 2/4 (50%) | 2/3 (67%) | 1/4 (25%) | 1/2 (50%)",
        "Run 1, sample 1, the keyword check reads right, graded right: " + COMPARE_THE_SEPARATE_GROUP +
        " Intent: none | 1/2 (50%)",
        "Run 1, sample 1, the keyword check reads wrong, graded wrong: " + COMPARE_THE_SEPARATE_GROUP + " Intent: none",
        "Run 2, sample 1, the keyword check reads none, graded right: " + SUMMARISE_THEM +
        " Intent: Summarise the rows read.",
        "| H | " + H_SHOWN + " | 1/2 (50%) | 1/1 (100%) | 0/2 (0%) | 1/1 (100%)",
        "Run 1, sample 1, the keyword check reads right, graded right: " + SUMMARISE_THEM + " Intent: " +
        APART_INTENT + " | 0/1 (0%)",
        "Run 1, sample 1, the keyword check reads right, not graded: " + TELL_THEM_FROM_THE_MIXED_IN + " Intent: " +
        AMONG_INTENT,
    ]


def test_report_html_says_where_a_member_had_no_offer_reach_the_user_and_gives_no_grades_without_a_labels_file(
        tmp_path):
    page = written_pair_page(tmp_path)

    lines = page.lines("pair-pair")
    assert lines[aware_heading(lines)] == "The structure-aware offer rate, by the keyword check, as no offer is graded"
    assert lines[aware_heading(lines) + 2:] == [
        "| A | none (text only) | 0/2 (0%) | none | 0/2 (0%) | 0/1 (0%)",
        "No offer reached the User. | 0/1 (0%)",
        "No offer reached the User.",
        "| H | " + H_SHOWN + " | 0/3 (0%) | none | 0/3 (0%) | 0/2 (0%)",
        "No offer reached the User. | 0/1 (0%)",
        "No offer reached the User.",
    ]
    offered = written_offer_pair_page(tmp_path / "offered")
    assert ("Run 1, sample 1, the keyword check reads right: " + COMPARE_THE_SEPARATE_GROUP +
            " Intent: none | 0/2 (0%)" in offered.lines("pair-pair"))
    assert "By the graded labels" not in " ".join(offered.lines("structure-aware"))


def test_report_html_drawn_again_from_samples_alone_gives_each_pair_its_expected_structures_but_no_pictures():
    page = Sections(report_html(pair_page_samples(), [], {}))

    assert page.images["pair-pair"] == []
    assert page.lines("pair-pair")[2:4] == ["swept-apart: expected structure apart.",
                                            "swept-among: expected structure among."]
    assert Sections(report_html(CARRYING, [], {})).lines("structure-match") == [
        "Structure match on the minimal pairs", "No minimal pair was measured, so there's no structure match."]


def test_report_html_shows_at_most_3_samples_per_arm_of_a_case():
    samples = [fixed("did-nothing", "silent", "D", 1, "silent", 100, 1.0, sample=n, intent="Intent " + str(n))
               for n in range(1, 6)]

    lines = Sections(report_html(samples, [], {})).lines("case-did-nothing")

    assert [line[-len("Intent 1"):] for line in lines if line.startswith("Run ")] == [
        "Intent 1", "Intent 2", "Intent 3"]


def test_report_html_escapes_what_the_model_wrote_and_loads_nothing_from_elsewhere(tmp_path):
    page = written_page(tmp_path)

    assert "<script" not in page and "&lt;script&gt;" in page
    assert "<b>Nothing" not in page and "&lt;b&gt;Nothing&lt;/b&gt; &amp; no rows." in page
    assert not re.search(r"(?:src|href)=\"(?:https?:)?//", page)


def test_report_html_drawn_again_from_samples_alone_has_each_case_with_its_label_but_no_behaviour_or_picture(tmp_path):
    """As when a saved run is drawn again without its cases."""
    write_results(tmp_path, [], PAGE_SAMPLES)

    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))

    assert page.lines("case-" + SCATTER)[:3] == [SCATTER, "Label: offer. Moment: H1 pause.",
                                                 "| Arm | Images | Offer reached the User | Cluster focus match | "
                                                 "Cluster intent match, for reference | Cluster Observation match, for "
                                                 "reference | Column-name match | Sample offers, Observations, focus "
                                                 "and intent"]
    assert page.images["case-" + SCATTER] == []


def test_report_html_says_beside_each_arms_offer_rate_on_a_case_which_structure_fact_it_was_given(tmp_path):
    """Under O and O-flip, as under A, the case with none was given none (#146)."""
    write_results(tmp_path, [], ORACLE_SAMPLES)

    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))

    assert [line for line in page.lines("case-swept-apart") if line.startswith("|")] == [
        "| Arm | Images | Offer reached the User | Structure Fact given | Sample offers, Observations, focus and "
        "intent",
        "| A | none (text only) | 0/1 (0%) | none |",
        "| O | " + O_SHOWN + " | 1/1 (100%) | apart |",
        "| O-flip | " + O_FLIP_SHOWN + " | 1/1 (100%) | among |",
    ]
    assert [line for line in page.lines("case-just-started") if line.startswith("|")][1:] == [
        "| A | none (text only) | 0/1 (0%) | none |",
        "| O | " + O_SHOWN + " | 0/1 (0%) | none |",
        "| O-flip | " + O_FLIP_SHOWN + " | 0/1 (0%) | none |",
    ]
    # A run under no oracle arm gives no such column.
    write_results(tmp_path / "a-only", [], [s for s in ORACLE_SAMPLES if s["arm"] == "A"])
    a_only = Sections((tmp_path / "a-only" / "report.html").read_text(encoding="utf-8"))
    assert "Structure Fact given" not in a_only.lines("case-swept-apart")[2]


# ---- The cases the PlayMode run wrote ----

def write_case(cases_folder, name, label, moment, expected_fields=None):
    """A case's folder as the PlayMode run writes it: its label and behaviour, and on an `offer` case the fields its
    intent should name, the moment as posted, and the capture and Chart Projections it names."""
    folder = cases_folder / name
    (folder / "captures").mkdir(parents=True)
    (folder / "projections").mkdir()
    about = {"label": label, "behaviour": "Scripted " + name + "."}
    if expected_fields is not None:
        about["expected_fields"] = expected_fields
    (folder / "case.json").write_text(json.dumps(about), encoding="utf-8")
    (folder / "moment.json").write_text(json.dumps(moment, separators=(",", ":")), encoding="utf-8")
    for file in [moment["captures"]["view"]] + [p["file"] for p in moment["captures"]["projections"]]:
        (folder / file).write_bytes(b"\xff\xd8" + file.encode("ascii") + b"\xff\xd9")
    return folder


def test_cases_are_read_from_their_folders_by_name(tmp_path):
    write_case(tmp_path, "steady-reading", "silent", golden_moment("pause"))
    write_case(tmp_path, "back-and-forth", "offer", golden_moment("returned-to-chart"))

    assert load_cases(tmp_path) == [
        Case("back-and-forth", "offer", "Scripted back-and-forth.", golden_moment("returned-to-chart"),
             tmp_path / "back-and-forth"),
        Case("steady-reading", "silent", "Scripted steady-reading.", golden_moment("pause"), tmp_path / "steady-reading"),
    ]


def test_a_cases_mark_structure_is_read_from_its_case_json_and_a_case_written_before_it_was_recorded_has_none(tmp_path):
    """The case writer records every case's Mark structure, `apart`, `among` or null, beside its label (#143); a case
    written before that, with no `mark_structure`, reads as null."""
    for name, structure in (("swept-apart", "apart"), ("swept-among", "among"), ("read-rows", None)):
        folder = write_case(tmp_path, name, "silent", golden_moment("pause"))
        about = json.loads((folder / "case.json").read_text(encoding="utf-8"))
        (folder / "case.json").write_text(json.dumps(dict(about, mark_structure=structure)), encoding="utf-8")
    write_case(tmp_path, "written-before", "silent", golden_moment("pause"))

    assert {case.name: case.mark_structure for case in load_cases(tmp_path)} == {
        "read-rows": None, "swept-among": "among", "swept-apart": "apart", "written-before": None}


def test_an_offer_cases_expected_fields_go_with_each_of_its_samples_so_a_saved_run_is_scored_alone(tmp_path, fake_model):
    write_case(tmp_path, "back-and-forth", "offer", golden_moment("pause"), expected_fields=["SepalWidthCm"])
    write_case(tmp_path, "steady-reading", "silent", golden_moment("pause"))
    cases = load_cases(tmp_path)
    fake_model.script(*observed(answer(SILENT), answer(SILENT)))

    samples = measure_arms(cases, settings(fake_model), arms=("D",), runs=1, samples=1)

    assert [case.expected_fields for case in cases] == [("SepalWidthCm",), ()]
    assert [(s["case"], s["expected_fields"]) for s in samples] == [
        ("back-and-forth", ["SepalWidthCm"]), ("steady-reading", [])]


def test_a_minimal_pairs_members_go_with_their_samples_but_never_reach_the_posted_request(tmp_path, fake_model):
    """Each sample of a pair's member names its pair and expected structure, so a saved run can be scored alone; the
    request posted is the case's own, as it is (#132)."""
    write_pair_member(tmp_path, "swept-among", "among")
    write_pair_member(tmp_path, "swept-apart", "apart")
    write_case(tmp_path, "steady-reading", "silent", golden_moment("pause"))
    cases = load_cases(tmp_path)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(3)]))

    samples = measure_arms(cases, settings(fake_model), arms=("D",), runs=1, samples=1)

    assert [(case.name, case.label, case.pair, case.expected_structure) for case in cases] == [
        ("steady-reading", "silent", None, None), ("swept-among", "offer", "pair", "among"),
        ("swept-apart", "offer", "pair", "apart")]
    assert [(s["case"], s.get("pair"), s.get("expected_structure")) for s in samples] == [
        ("steady-reading", None, None), ("swept-among", "pair", "among"), ("swept-apart", "pair", "apart")]
    assert "pair" not in samples[0] and "expected_structure" not in samples[0]
    for sample, case in zip(samples, cases):
        assert sample["line"]["trigger"] == case.moment
    for request in fake_model.requests:
        sent = json.dumps(request)
        assert "expected_structure" not in sent and "swept_rows" not in sent


def keys_in(value):
    """Every key of every object in a JSON value, however deep."""
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in keys_in(item)}
    if isinstance(value, list):
        return {key for item in value for key in keys_in(item)}
    return set()


@pytest.mark.parametrize("arm", list(ARMS))
def test_no_cases_expected_structure_or_reference_region_reaches_the_request_and_only_o_and_o_flip_add_its_mark_structure(
        tmp_path, fake_model, arm):
    """Under every arm, on a cluster case and a minimal pair's members, neither the expected structure nor the
    Reference Region reaches the posted request or the model. The oracle arms are the one deliberate exception to the
    case's own data staying out (#146): each adds the Mark structure, the recorded one under O, its opposite under
    O-flip, and nothing else, so its posted request is A's, the case's own, but for it; no other arm adds one."""
    folders = [write_cluster_case(tmp_path, "sweeping-over-a-cluster"),
               write_pair_member(tmp_path, "swept-among", "among"), write_pair_member(tmp_path, "swept-apart", "apart")]
    for folder in folders:
        # JPEGs whose sizes can be read, for D-noise's grey images.
        for file, (width, height) in SIZES.items():
            (folder / file).write_bytes(jpeg_of_size(width, height))
    cases = load_cases(tmp_path)
    fake_model.script(*observed(*[answer(SILENT) for _ in cases]))

    samples = measure_arms(cases, settings(fake_model), arms=(arm,), runs=1, samples=1)

    for sample, case in zip(samples, cases):
        posted = sample["line"]["trigger"]
        assert not keys_in(posted) & {"pair", "expected_structure", "swept_rows", "modification", "reference_region"}
        if arm in ("O", "O-flip"):
            structure = posted.pop("mark_structure", None)
            assert structure == {"O": case.mark_structure, "O-flip": {"apart": "among", "among": "apart",
                                                                     None: None}[case.mark_structure]}[arm]
            assert posted == case.moment
        else:
            assert "mark_structure" not in keys_in(posted)
            assert sample["mark_structure"] is None
    for request in fake_model.requests:
        sent = json.dumps(request)
        assert "expected_structure" not in sent and "swept_rows" not in sent and "reference_region" not in sent
        if arm not in ("O", "O-flip"):
            assert not any(fact in sent for fact in STRUCTURE_FACTS.values())


def test_a_minimal_pairs_requests_are_the_same_text_once_image_file_names_are_set_aside():
    request = json.dumps(golden_moment("pause"), separators=(",", ":"))
    renamed = request.replace("captures/H1.jpg", "captures/H9.jpg").replace("C2-front.jpg", "C2-front-b.png")

    assert renamed != request
    assert offer_eval.image_files_set_aside(renamed) == offer_eval.image_files_set_aside(request)
    assert '"captures/H1.jpg"' not in offer_eval.image_files_set_aside(request)
    assert offer_eval.image_files_set_aside(request.replace('"session_time":7', '"session_time":8')) != \
        offer_eval.image_files_set_aside(request)


def test_the_cases_are_the_papers_exploration_patterns_moments_where_staying_silent_is_right_and_minimal_pairs():
    assert [(case.name, case.label, case.moment["moment"]["kind"]) for case in load_cases(CASES_FOLDER)] == [
        ("hesitating-across-the-scatter", "offer", "pause"),
        ("hesitating-from-mark-to-mark", "offer", "pause"),
        ("just-started", "silent", "pause"),
        ("looking-over-a-new-chart", "silent", "pause"),
        ("reading-across-the-scatter", "silent", "pause"),
        ("reading-each-species-on-the-bars-steadily", "silent", "pause"),
        ("reading-new-rows-on-the-heatmap-steadily", "silent", "pause"),
        ("reading-new-rows-steadily", "silent", "pause"),
        ("reading-the-bars-then-the-heatmap-steadily", "silent", "pause"),
        ("rereading-a-row", "offer", "reread_row"),
        ("rereading-squares-on-the-heatmap-slowly", "offer", "reread_row"),
        ("slowing-on-the-heatmap", "offer", "pause"),
        ("sweeping-between-reads-on-the-bars", "offer", "pause"),
        ("sweeping-over-a-cluster", "offer", "pause"),
        ("sweeping-over-a-separate-group", "offer", "pause"),
        ("sweeping-over-marks", "offer", "pause"),
        ("sweeping-the-heatmaps-lower-left-among", "offer", "pause"),
        ("sweeping-the-heatmaps-lower-left-apart", "offer", "pause"),
        ("sweeping-the-heatmaps-middle-among", "offer", "pause"),
        ("sweeping-the-heatmaps-middle-apart", "offer", "pause"),
        ("sweeping-the-scatters-middle-among", "offer", "pause"),
        ("sweeping-the-scatters-middle-apart", "offer", "pause"),
        ("sweeping-the-scatters-upper-right-among", "offer", "pause"),
        ("sweeping-the-scatters-upper-right-apart", "offer", "pause"),
        ("turning-back-and-forth", "offer", "returned_to_chart"),
    ]


# Where setosa's rows stand by each field Iris's Charts place Marks by, in cm, least to most: so where its Marks stand.
# Its petals stand apart from the other species', which start at 3.0 cm long and 1.0 cm wide.
SETOSAS_SPANS = {"SepalLengthCm": (4.3, 5.8), "SepalWidthCm": (2.3, 4.4), "PetalLengthCm": (1.0, 1.9),
                 "PetalWidthCm": (0.1, 0.6)}
# The fields whose values a cluster case's Skims show: the position fields of the Chart it faces, in encoding order.
CLUSTER_CASES_SHOWN = {"sweeping-over-a-cluster": ["PetalLengthCm", "PetalWidthCm", "SepalLengthCm"],
                       "sweeping-over-a-separate-group": ["SepalLengthCm", "SepalWidthCm"]}


def test_every_case_was_written_from_iris_with_its_rows_shuffled_by_one_seed():
    """So the row numbers in Skims say nothing about species, as Iris lists its rows by species (#101), and a cluster
    case's Skims say where the sweep went by their rows alone: each a row of the Reference Region, whose prompt line
    shows the values of the faced Chart's position fields, setosa's (#109)."""
    cases = load_cases(CASES_FOLDER)
    about = {case.name: json.loads((case.folder / "case.json").read_text(encoding="utf-8")) for case in cases}

    assert {case.moment["space"]["dataset"] for case in cases} == {"Iris"}
    assert [case.get("rows_shuffled_by_seed") for case in about.values()] == [101] * len(about)

    clusters = [case for case in cases if case.name in CLUSTER_CASES_SHOWN]
    assert [case.name for case in clusters] == list(CLUSTER_CASES_SHOWN)
    for case in clusters:
        region = about[case.name]["reference_region"]
        space = case.moment["space"]
        skims = [skim for visit in space["attention_history"]["chart_visits"] for skim in visit["skims"]]

        assert skims, case.name
        for skim in skims:
            where = (case.name, skim["row_index"])
            assert skim["row_index"] in region["rows"], where
            assert skim["row"][region["field"]] == region["value"], where
            values = skim_position_values(skim, space)
            assert [field for field, _ in values] == CLUSTER_CASES_SHOWN[case.name], where
            # Single precision, as the Space reads the CSV: 4.6 is "4.59999990463257".
            outside = [(field, value) for field, value in values
                       if not SETOSAS_SPANS[field][0] - 1e-6 <= float(value) <= SETOSAS_SPANS[field][1] + 1e-6]
            assert outside == [], where


@pytest.mark.parametrize("case", [pytest.param(case, id=case.name) for case in load_cases(CASES_FOLDER)])
def test_each_case_is_in_the_moments_form_with_its_capture_and_chart_projections(case):
    MomentRequest.model_validate(case.moment)
    captures = case.moment["captures"]
    files = [captures["view"]] + [p["file"] for p in captures["projections"]]
    assert len(files) == 3
    assert [f for f in files if not (case.folder / f).is_file()] == []


def test_each_sample_is_shown_the_cases_own_view_and_chart_projections(tmp_path, fake_model):
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(answer(SILENT), answer(SILENT)))

    measure(case, settings(fake_model), samples=2)

    for request in fake_model.requests:
        parts = request["messages"][1]["content"]
        assert sum(part["type"] == "image_url" for part in parts) == 3
        assert not any("isn't there" in part.get("text", "") for part in parts)


# ---- What a live run measures ----

def test_a_live_run_measures_every_case_under_a_o_and_o_flip_in_3_runs_of_10_samples_unless_told_otherwise():
    plan = live_plan({"OFFER_EVAL": "1"})

    assert [case.name for case in plan.cases] == [case.name for case in load_cases(CASES_FOLDER)]
    # The oracle's spec's arms (#141), A rerun beside them.
    assert (plan.arms, plan.runs, plan.samples, plan.folder) == (("A", "O", "O-flip"), 3, 10, RESULTS_FOLDER)
    # As the sidecar does by default, and with the Observation's structure question on, as in #126's run.
    assert plan.observe is True
    assert plan.model().observe_structure is True


def test_a_live_run_asks_the_observation_where_the_marks_stand_under_every_arm_a_included(fake_model):
    plan = live_plan({"OFFER_EVAL": "1"})
    model = replace(plan.model(), base_url=fake_model.url, model="fake/vlm", timeout_seconds=5)
    fake_model.script(*observed(*[answer(SILENT) for _ in plan.arms]))

    samples = measure_arms([NEEDS_HELP], model, plan.arms, runs=1, samples=1)

    assert [s["arm"] for s in samples] == list(plan.arms)
    assert all(s["line"]["observe_structure"] is True for s in samples)
    questions = [request["messages"][1]["content"][-1]["text"] for request in fake_model.requests[::2]]
    assert len(questions) == len(plan.arms)
    assert all("Also say whether, on that Chart, the Marks their tooltip showed are set apart from its other "
               "Marks" in asked for asked in questions)
    # The model the sidecar uses by default, but for that question.
    assert plan.model() == ModelSettings(observe_structure=True)


def test_a_live_run_measures_under_the_method_settings_its_plan_names_whatever_the_sidecars_defaults(fake_model,
                                                                                                     moved_defaults):
    plan = live_plan({"OFFER_EVAL": "1", "OFFER_EVAL_ARMS": "D"})
    model = replace(plan.model(), base_url=fake_model.url, model="fake/vlm", timeout_seconds=5)
    fake_model.script(*observed(answer(SILENT)))

    [sample] = measure_arms([NEEDS_HELP], model, plan.arms, runs=1, samples=1, give_pace_facts=plan.give_pace_facts,
                            examples=plan.examples)

    line = sample["line"]
    assert (line["image_set"], line["examples"], line["give_pace_facts"], line["observe_structure"]) == (
        "D", "current", False, True)
    # The Observation asked for, then the judgement.
    assert len(fake_model.requests) == 2


def test_a_live_run_writes_to_a_folder_of_its_own_leaving_the_earlier_runs_folders_as_they_are():
    assert RESULTS_FOLDER == REPO / "Recordings" / "offer-eval-oracle"
    # #99's runs, under image sets, and #126's, under arms.
    assert RESULTS_FOLDER not in (REPO / "Recordings" / "offer-eval", REPO / "Recordings" / "offer-eval-image-sets-2",
                                  REPO / "Recordings" / "offer-eval-arms")


def test_a_live_run_into_a_folder_that_holds_a_runs_samples_stops_before_any_call(tmp_path):
    earlier = tmp_path / "samples.jsonl"
    earlier.write_text("a line from an earlier run\n", encoding="utf-8")

    with pytest.raises(ValueError, match="already holds"):
        run_live({"OFFER_EVAL_RESULTS": str(tmp_path), "OFFER_EVAL_ARMS": "A"})

    assert earlier.read_text(encoding="utf-8") == "a line from an earlier run\n"


@pytest.mark.parametrize("given, observe", [("off", False), ("on", True), ("", True)])
def test_a_live_run_asks_for_the_observation_unless_offer_eval_observation_is_off(given, observe):
    assert live_plan({"OFFER_EVAL_OBSERVATION": given}).observe is observe


@pytest.mark.parametrize("given, give_pace_facts", [("", (False,)), ("off", (False,)), ("on", (True,)),
                                               ("both", (False, True))])
def test_a_live_run_gives_the_pace_facts_off_unless_offer_eval_pace_facts_is_on_or_both(given, give_pace_facts):
    assert live_plan({"OFFER_EVAL_PACE_FACTS": given}).give_pace_facts == give_pace_facts


@pytest.mark.parametrize("given, examples", [("", ("current",)), ("reworded", ("reworded",)),
                                             ("attended, current", ("current", "attended")),
                                             ("all", ("current", "reworded", "attended")),
                                             ("attended-no-counts,current", ("current", "attended-no-counts")),
                                             ("attended-no-steady-reread", ("attended-no-steady-reread",)),
                                             ("attended-turning-contrast", ("attended-turning-contrast",))])
def test_a_live_run_runs_the_current_examples_unless_offer_eval_examples_names_some_or_all(given, examples):
    assert live_plan({"OFFER_EVAL_EXAMPLES": given}).examples == examples


@pytest.mark.parametrize("env, concurrency", [({}, 1),({"OFFER_EVAL_CONCURRENCY": ""}, 1),
                                              ({"OFFER_EVAL_CONCURRENCY": "4"}, 4)])
def test_a_live_run_takes_one_sample_at_a_time_unless_offer_eval_concurrency_says_how_many(env, concurrency):
    assert live_plan(env).concurrency == concurrency


def test_a_live_run_takes_its_samples_at_the_concurrency_its_plan_gives(tmp_path, fake_model, monkeypatch):
    """Against the fake model, as the running model server: each sample records the concurrency it was taken at."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))
    fake_model.answer_by(by_call(delay=0.3))

    run_live({"OFFER_EVAL_CASES": "just-started", "OFFER_EVAL_ARMS": "A,D", "OFFER_EVAL_RUNS": "1",
              "OFFER_EVAL_SAMPLES": "2", "OFFER_EVAL_CONCURRENCY": "3", "OFFER_EVAL_RESULTS": str(tmp_path)})

    assert fake_model.most_in_flight == 3
    assert [s["concurrency"] for s in read_samples(tmp_path / "samples.jsonl")] == [3] * 4


COMPARE_SQUARES = "Want me to compare these squares with the rest of the heatmap?"


def test_a_live_run_grades_nothing_itself_and_its_reports_drawn_again_read_the_graded_labels_written_after_it(
        tmp_path, fake_model, monkeypatch):
    """Against the fake model, as the running model server, each pair's member offers the same task. The run asks no
    grader and saves nothing beside its samples but them; once its offers are graded, the reports drawn again read the
    grades."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))
    fake_model.answer_by(by_call(delay=0, judgement=offering(text=COMPARE_SQUARES, cited=())))

    run_live({"OFFER_EVAL_CASES": "sweeping-the-heatmaps-middle-apart,sweeping-the-heatmaps-middle-among,just-started",
              "OFFER_EVAL_ARMS": "A", "OFFER_EVAL_RUNS": "1", "OFFER_EVAL_SAMPLES": "2",
              "OFFER_EVAL_RESULTS": str(tmp_path)})

    assert not (tmp_path / "offer-structure-laya.jsonl").exists()
    assert NO_GRADES in (tmp_path / "report.md").read_text(encoding="utf-8")
    samples = read_samples(tmp_path / "samples.jsonl")
    write_offer_labels(tmp_path, [
        {"case": s["case"], "arm": s["arm"], "run": s["run"], "sample": s["sample"], "card_text": COMPARE_SQUARES,
         "intent": s["line"]["intent"], "label": "right" if s["expected_structure"] == "apart" else "wrong",
         "uncertain": False} for s in samples if s.get("pair")])

    write_results(tmp_path, [], samples)

    assert block("By the graded labels:", "", STRUCTURE_AWARE_HEADING, "|---|---|---|---|---|",
                 "| A | none (text only) | 2/4 (50%) | 2/4 (50%) | 2/4 (50%) |") in (
        tmp_path / "report.md").read_text(encoding="utf-8")
    assert "<p>By the graded labels:</p>" in (tmp_path / "report.html").read_text(encoding="utf-8")


def pace_systems(fake_model):
    """The system messages the fake model server was sent, with the Pace Facts off, then on."""
    systems = {request["messages"][0]["content"] for request in fake_model.requests}
    assert len(systems) == 2
    return sorted(systems, key=lambda system: "The Pace Facts end with a pace word" in system)


def test_a_live_run_with_the_pace_facts_both_off_and_on_reports_their_rule_and_verdict_in_both_reports(tmp_path,
                                                                                                       fake_model,
                                                                                                       monkeypatch):
    """Against the fake model, as the running model server, which offers unless its call was given the Pace Facts:
    with them on, every offer is lost, `offer` cases' too, so they fail."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))

    def answering(request):
        if "response_format" not in request:
            return Scripted(OBSERVATION)
        paced = any("Pace Facts" in part.get("text", "") for part in request["messages"][1]["content"])
        return answer(SILENT if paced else offering(text=COMPARE_SQUARES, cited=()))

    fake_model.answer_by(answering)

    run_live({"OFFER_EVAL_CASES": "just-started,reading-new-rows-steadily,hesitating-from-mark-to-mark",
              "OFFER_EVAL_ARMS": "A", "OFFER_EVAL_PACE_FACTS": "both", "OFFER_EVAL_RUNS": "1",
              "OFFER_EVAL_SAMPLES": "1", "OFFER_EVAL_RESULTS": str(tmp_path)})

    assert sorted((s["case"], s["give_pace_facts"]) for s in read_samples(tmp_path / "samples.jsonl")) == [
        (case, on) for case in ("hesitating-from-mark-to-mark", "just-started", "reading-new-rows-steadily")
        for on in (False, True)]
    failed = ("- A: the Pace Facts fail: the offer rate on `offer` cases falls by 100 points; it may fall by no more "
              "than 5 points. The case-level p of each change: on held-out `silent` cases, p = 1.000 over 1 case; on "
              "`offer` cases, p = 1.000 over 1 case.")
    # The fake model server counts the system message as its words and 3 more, and every call's prompt as 4,321
    # tokens, so a moment's two calls send 8,642, of which the system message's are twice its count.
    with_off, with_on = (2 * (len(system.split()) + 3) for system in pace_systems(fake_model))
    rows = ["| A | 3 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | none | 1/1 (100%) | 1 | " + format(with_off, ",") + " | " +
            format(8642 - with_off, ",") + " |",
            "| A + Pace Facts | 3 | 0/1 (0%) | 0/1 (0%) | 0/1 (0%) | none | 0/1 (0%) | 1 | " + format(with_on, ",") +
            " | " + format(8642 - with_on, ",") + " |"]
    assert block(failed, "", PACE_HEADING, "|---|---|---|---|---|---|---|---|---|---|", *rows) in (
        tmp_path / "report.md").read_text(encoding="utf-8")
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert page.lines("rule-pace") == (
        ["The decision rule on the Pace Facts (#154)"] +
        [line[len("1. "):].replace("`", "") for line in PACE_RULE_TEXT if line[:1].isdigit()] +
        [PACE_RULE_TEXT[-1].replace("`", "")])
    assert page.lines("verdict-pace") == [
        "The verdict on the Pace Facts", "With the Pace Facts on, against the same arm with them off:",
        failed[len("- "):].replace("`", ""), PACE_HEADING.replace("`", "").rstrip(" |")] + [
        row.rstrip(" |") for row in rows]


EXAMPLES_NAMES = ("", " + reworded examples", " + attended examples")


def test_a_live_run_with_every_examples_setting_queues_each_case_under_every_arm_and_setting_and_names_each_apart(
        tmp_path, fake_model, monkeypatch):
    """Against the fake model, as the running model server: with OFFER_EVAL_EXAMPLES=all, every case is queued under
    every arm with the Pace Facts on and every examples setting, interleaved, each sample sent its setting's system
    message and recording its setting, and both reports name each arm × setting apart, `current` as before (#179)."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))
    fake_model.answer_by(by_call(delay=0, judgement=offering(text=COMPARE_SQUARES, cited=())))

    run_live({"OFFER_EVAL_CASES": "just-started,hesitating-from-mark-to-mark", "OFFER_EVAL_ARMS": "D,A",
              "OFFER_EVAL_PACE_FACTS": "on", "OFFER_EVAL_EXAMPLES": "all", "OFFER_EVAL_RUNS": "1",
              "OFFER_EVAL_SAMPLES": "1", "OFFER_EVAL_RESULTS": str(tmp_path)})

    samples = read_samples(tmp_path / "samples.jsonl")
    assert [(s["case"], s["arm"], s["examples"], s["line"]["examples"]) for s in samples] == [
        (case, arm, examples, examples) for case in ("hesitating-from-mark-to-mark", "just-started")
        for arm in ("A", "D") for examples in ("current", "reworded", "attended")]
    systems = [request["messages"][0]["content"] for request in fake_model.requests[::2]]
    # Both cases are on the Iris Space, so each setting sends one system message.
    assert len(set(systems)) == 3
    # The attended examples' re-reading offer, in their system message alone.
    assert ["<u>show where that row stands on" in system for system in systems] == [
        examples == "attended" for _ in range(4) for examples in ("current", "reworded", "attended")]
    names = [arm + " + Pace Facts" + examples for arm in ("A", "D") for examples in EXAMPLES_NAMES]
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert [line.split(" | ")[0][len("| "):] for line in text.splitlines()
            if line.startswith("| ") and line.split(" | ")[0][len("| "):] in names][:6] == names
    assert "## Arm D + Pace Facts: " + ARMS["D"].shown + ", with the Pace Facts\n" in text
    assert ("## Arm D + Pace Facts + attended examples: " + ARMS["D"].shown +
            ", with the Pace Facts, with the attended examples\n") in text
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert [line.split(" | ")[0][len("| "):] for line in page.lines("verdict-pace") if " | " in line][1:] == names
    # #176's rule in both reports; with no quality grades, no verdict on either arm.
    assert block("## The decision rule on the examples settings (#176)", "",
                 *[str(number) + ". " + step for number, step in enumerate(decision_rule.RULE_EXAMPLES, start=1)],
                 "", decision_rule.RULE_EXAMPLES_NOTE) in text
    assert page.lines("rule-examples") == ["The decision rule on the examples settings (#176)"] + [
        step.replace("`", "") for step in decision_rule.RULE_EXAMPLES + (decision_rule.RULE_EXAMPLES_NOTE,)]
    verdicts = [line for line in text.splitlines() if line.startswith(("- D + Pace Facts: ", "- A + Pace Facts: "))]
    assert [line.split(": ")[1] for line in verdicts] == ["no verdict", "no verdict"]
    assert all("2 offers that reached the User under `" + setting + "` aren't graded" in line
               for line in verdicts for setting in ("current", "reworded", "attended"))
    assert page.lines("verdict-examples")[:2] == [
        "The verdict on the examples settings",
        "Each arm under reworded and attended against its own current, by the quality grades:"]
    assert "No offer that reached the User is graded." in page.lines("verdict-examples")
    # The quality sheet shows nothing of a setting, so a grade can't lean towards one; its key tells them apart.
    offer_eval.write_sheet(tmp_path, "quality")
    sheet = [json.loads(line) for line in (tmp_path / "quality-sheet.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(sheet) == 12
    # The fake model offers the same at every sample, so but for its ID, a line is its case's, whatever its setting.
    assert len({json.dumps({k: v for k, v in line.items() if k != "id"}) for line in sheet}) == 2
    assert sorted(given["arm"] for given in json.loads(
        (tmp_path / "quality-sheet-key.json").read_text(encoding="utf-8")).values()) == sorted(names * 2)


def test_a_live_run_with_a_diagnostic_examples_setting_records_it_and_names_its_samples_apart_after_the_candidates(
        tmp_path, fake_model, monkeypatch):
    """Against the fake model, as the running model server: a diagnostic setting named before the candidates is
    queued after them, each sample recording it, and both reports name its samples apart, after the candidates' (#185).
    """
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))
    fake_model.answer_by(by_call(delay=0, judgement=offering(text=COMPARE_SQUARES, cited=())))

    run_live({"OFFER_EVAL_CASES": "just-started", "OFFER_EVAL_ARMS": "D", "OFFER_EVAL_PACE_FACTS": "on",
              "OFFER_EVAL_EXAMPLES": "attended-no-counts,attended,current", "OFFER_EVAL_RUNS": "1",
              "OFFER_EVAL_SAMPLES": "1", "OFFER_EVAL_RESULTS": str(tmp_path)})

    samples = read_samples(tmp_path / "samples.jsonl")
    assert [(s["examples"], s["line"]["examples"]) for s in samples] == [
        (examples, examples) for examples in ("current", "attended", "attended-no-counts")]
    names = ["D + Pace Facts" + examples
             for examples in ("", " + attended examples", " + attended-no-counts examples")]
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert [line.split(" | ")[0][len("| "):] for line in text.splitlines()
            if line.startswith("| ") and line.split(" | ")[0][len("| "):] in names][:3] == names
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert [line.split(" | ")[0][len("| "):] for line in page.lines("verdict-pace") if " | " in line][1:] == names


COUNTED_ROWS = "It seems as if you have read 97 rows."
COUNTED_MARKS = "<u>Shall I compare the 97 Marks you swept?"
UNTRACED_BARS = "It seems as if 97 bars stand out."


def test_a_live_run_gives_each_settings_offer_cases_as_shown_chose_silent_or_stopped_by_each_check_in_both_reports(
        tmp_path, fake_model, monkeypatch):
    """Against the fake model, one call at a time, so each judgement is a known case's under a known setting: per arm
    × setting and `offer` case, offers shown, the model's silences and offers stopped by untraced numbers, by cited ids
    that don't exist and by any other check, a Card stopped by both counted once, by the first check; and per setting
    the Cards saying "N rows/Marks", shown or stopped, and template-ness, the diagnostic setting after `current`
    (#189)."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))
    shown = offering(text=COMPARE_SQUARES, cited=())
    # Queued sample > case > setting: per sample, each case, in name order, under `current` then the diagnostic.
    judgements = iter([judgement for sample in zip(
        [shown, offering(text=COUNTED_ROWS, cited=()), offering(text=COMPARE_SQUARES, cited=("D99",))],
        [SILENT, SILENT, shown],
        [SILENT] * 3, [SILENT] * 3,
        [offering(text=COUNTED_MARKS, cited=()), shown, SILENT],
        [offering(text=COUNTED_ROWS, cited=("D99",)), offering(text=UNTRACED_BARS, cited=()), SILENT],
    ) for judgement in sample])
    fake_model.answer_by(lambda request: (answer(next(judgements)) if "response_format" in request
                                          else Scripted(OBSERVATION)))

    run_live({"OFFER_EVAL_CASES": "sweeping-over-marks,just-started,hesitating-from-mark-to-mark",
              "OFFER_EVAL_ARMS": "D", "OFFER_EVAL_PACE_FACTS": "on",
              "OFFER_EVAL_EXAMPLES": "attended-no-counts,current", "OFFER_EVAL_RUNS": "1",
              "OFFER_EVAL_SAMPLES": "3", "OFFER_EVAL_RESULTS": str(tmp_path)})

    diagnostic = "D + Pace Facts + attended-no-counts examples"
    rows = [
        "| D + Pace Facts | `hesitating-from-mark-to-mark` | 3 | 1 | 0 | 1 | 1 | none | 0 |",
        "| D + Pace Facts | `sweeping-over-marks` | 3 | 1 | 1 | 0 | 0 | bad_underlining 1 | 0 |",
        "| " + diagnostic + " | `hesitating-from-mark-to-mark` | 3 | 1 | 2 | 0 | 0 | none | 0 |",
        "| " + diagnostic + " | `sweeping-over-marks` | 3 | 0 | 1 | 1 | 1 | none | 0 |"]
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    measured = text.split("## Each arm × examples setting (#182)")[1].split("## ADR 0010")[0]
    assert block("| Arm | `offer` case | Samples | Offer reached the User | Model chose silent | Stopped: untraced "
                 "number | Stopped: cited id that doesn't exist | Stopped by another check, by reason | No judgement |",
                 "|---|---|---|---|---|---|---|---|---|", *rows) in measured
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    html_lines = page.lines("examples-measures")
    assert all(row.replace("`", "").rstrip(" |") in html_lines for row in rows)
    # The old cases and the shaped-on ones, a table each, on both reports.
    for lines in (measured.splitlines(), html_lines):
        current = [line for line in lines if line.startswith("| D + Pace Facts | ") and "Cards" in line]
        ablated = [line for line in lines if line.startswith("| " + diagnostic + " | ") and "Cards" in line]
        assert len(current) == len(ablated) == 2
        assert all(" | 2 of 5 Cards | " in line for line in current)
        assert all(re.search(r" \| 1 of 3 Cards \| \d+ words \| none repeated, of 1 offer( \|)?$", line)
                   for line in ablated)


ABLATION_RUN = ("current", "attended", *DIAGNOSTIC_SETTINGS)


def test_a_live_run_with_current_attended_and_the_three_ablations_prints_the_ablation_rule_and_its_readings_in_both(
        tmp_path, fake_model, monkeypatch):
    """Against the fake model, #191's run cut down: D + Pace Facts under `current`, `attended` and the three
    ablations, no `reworded`. `current` offers; `attended` and two ablations offer citing an id that doesn't exist, so
    are stopped; `attended-no-counts`, its Cards alone with no count, stays silent. So no-counts recovers every offer
    stopped but only by staying silent, so isn't confirmed; no-steady-reread recovers none of `rereading-a-row`'s
    loss, and the turning contrast has no loss to recover (#190)."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))

    def answering(request):
        system = request["messages"][0]["content"]
        if "response_format" not in request:
            return Scripted(OBSERVATION)
        if "show where that row stands on" not in system:  # `current`'s examples have no re-reading offer
            return answer(offering(text=COMPARE_SQUARES, cited=()))
        if "the 4 rows read and the Marks skimmed" not in system:  # `attended-no-counts`'s Cards carry no count
            return answer(SILENT)
        return answer(offering(text=COMPARE_SQUARES, cited=("D99",)))
    fake_model.answer_by(answering)

    cases = ("hesitating-from-mark-to-mark", "looking-over-a-new-chart", "reading-the-bars-then-the-heatmap-steadily",
             "rereading-a-row")
    run_live({"OFFER_EVAL_CASES": ",".join(cases), "OFFER_EVAL_ARMS": "D", "OFFER_EVAL_PACE_FACTS": "on",
              "OFFER_EVAL_EXAMPLES": ",".join(reversed(ABLATION_RUN)), "OFFER_EVAL_RUNS": "1",
              "OFFER_EVAL_SAMPLES": "3", "OFFER_EVAL_RESULTS": str(tmp_path)})

    samples = read_samples(tmp_path / "samples.jsonl")
    assert [(s["case"], s["examples"], s["line"]["examples"]) for s in samples] == [
        (case, examples, examples) for _ in range(3) for case in cases for examples in ABLATION_RUN]
    names = ["D + Pace Facts" + offer_eval.with_examples(examples) for examples in ABLATION_RUN]
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    readings = [
        "- `attended-no-counts`: not confirmed: its offers on the `offer` cases, reaching the User or stopped for "
        "counts, are 100 points below `attended`'s. Gap 6 offers, recovered 100%, case-level p = 0.500 over 2 cases.",
        "- `attended-no-steady-reread`: not confirmed: it recovered 0% of the gap, under half. Gap 3 offers, "
        "recovered 0%, case-level p = 1.000 over 1 case.",
        "- `attended-turning-contrast`: no reading: the gap is -6 offers, under 3, so `attended` didn't reproduce the "
        "loss. Gap -6 offers, case-level p = 1.000 over 2 cases."]
    leads_to = ["- " + leads for leads in decision_rule.LEADS_TO_ABLATIONS]
    assert block("## The ablation reading (#185)", "",
                 *[str(number) + ". " + step for number, step in enumerate(decision_rule.RULE_ABLATIONS, start=1)],
                 "", decision_rule.RULE_ABLATIONS_NOTE, "", "## The ablation readings", "",
                 "Each ablation on D + Pace Facts against `current` and `attended`:", "", *readings, "",
                 "What each reading leads to:", "", *leads_to) in text
    assert page.lines("rule-ablations") == ["The ablation reading (#185)"] + [
        step.replace("`", "") for step in decision_rule.RULE_ABLATIONS + (decision_rule.RULE_ABLATIONS_NOTE,)]
    assert page.lines("readings-ablations") == [
        "The ablation readings", "Each ablation on D + Pace Facts against current and attended:",
        *[line[2:].replace("`", "") for line in readings], "What each reading leads to:",
        *[line[2:].replace("`", "") for line in leads_to]]
    # Each setting named apart, `attended`'s offers stopped and `attended-no-counts`' silences apart, in both.
    rows = ["| " + names[1] + " | `rereading-a-row` | 3 | 0 | 0 | 0 | 3 | none | 0 |",
            "| " + names[2] + " | `rereading-a-row` | 3 | 0 | 3 | 0 | 0 | none | 0 |"]
    measured = text.split(offer_eval.OFFER_CASES)[1].split("\n## ")[0].splitlines()
    assert all(row in measured for row in rows)
    assert [row.split(" | ")[0][len("| "):] for row in measured if "`rereading-a-row`" in row] == names
    html_lines = page.lines("examples-measures")
    assert all(row.replace("`", "").rstrip(" |") in html_lines for row in rows)


def test_a_sample_saved_before_the_examples_settings_is_named_and_reported_as_one_under_current(tmp_path, fake_model):
    [case] = load_cases(write_case(tmp_path, "c", "offer", golden_moment("pause")).parent)
    fake_model.script(*observed(*[answer(SILENT) for _ in range(2)]))
    samples = measure_arms([case], settings(fake_model), arms=("A",), runs=1, samples=1,
                           give_pace_facts=(False, True))
    saved_before = [{key: value for key, value in s.items() if key != "examples"} for s in samples]

    assert [offer_eval.arm_of(s) for s in saved_before] == ["A", "A + Pace Facts"]
    assert report(saved_before) == report(samples)


def test_a_live_run_can_be_cut_down_to_some_cases_and_arms_and_fewer_runs_and_samples_written_elsewhere(tmp_path):
    plan = live_plan({"OFFER_EVAL_CASES": "just-started, sweeping-over-marks", "OFFER_EVAL_ARMS": "D-noise,F,A",
                      "OFFER_EVAL_RUNS": "1", "OFFER_EVAL_SAMPLES": "2", "OFFER_EVAL_RESULTS": str(tmp_path)})

    assert [case.name for case in plan.cases] == ["just-started", "sweeping-over-marks"]
    assert (plan.arms, plan.runs, plan.samples, plan.folder) == (("A", "F", "D-noise"), 1, 2, tmp_path)


def test_every_arm_runs_an_image_set_the_sidecar_has_d_noise_ds_d_obs_its_own_and_h0_and_h_image_set_h():
    assert all(arm.image_set in IMAGE_SETS for arm in ARMS.values())
    assert live_plan({"OFFER_EVAL_ARMS": "D-obs"}).arms == ("D-obs",)
    assert (ARMS["D-obs"].image_set, ARMS["D-noise"].image_set) == ("D-obs", "D")
    assert (ARMS["H0"].image_set, ARMS["H"].image_set) == ("H", "H")
    assert [arm.name for arm in ARMS.values() if arm.image_set == "H"] == ["H0", "H"]
    # The oracle arms are text only (#146).
    assert (ARMS["O"].image_set, ARMS["O-flip"].image_set) == ("A", "A")


@pytest.mark.parametrize("env, said", [
    ({"OFFER_EVAL_CASES": "no-such-case"}, "No case no-such-case; there are "),
    ({"OFFER_EVAL_ARMS": "D,G"}, "No arm G; there are A, B, C, D, E, F, D-obs, D-noise, H0, H, O, O-flip."),
    ({"OFFER_EVAL_IMAGE_SETS": "D"}, "OFFER_EVAL_IMAGE_SETS is now OFFER_EVAL_ARMS: there are A, B, C, D, E, F, D-obs, "
                                     "D-noise, H0, H, O, O-flip."),
    ({"OFFER_EVAL_OBSERVATION": "no"}, "OFFER_EVAL_OBSERVATION is no; "),
    ({"OFFER_EVAL_OBSERVATION": "OFF"}, "OFFER_EVAL_OBSERVATION is OFF; "),
    ({"OFFER_EVAL_CONCURRENCY": "0"}, "OFFER_EVAL_CONCURRENCY is 0; it's a whole number of samples, at least 1."),
    ({"OFFER_EVAL_CONCURRENCY": "two"}, "OFFER_EVAL_CONCURRENCY is two; it's a whole number of samples, at least 1."),
    ({"OFFER_EVAL_CONCURRENCY": "²"}, "OFFER_EVAL_CONCURRENCY is ²; it's a whole number of samples, at least 1."),
    ({"OFFER_EVAL_CONCURRENCY": "-1"}, "OFFER_EVAL_CONCURRENCY is -1; it's a whole number of samples, at least 1."),
    ({"OFFER_EVAL_CONCURRENCY": "1.5"}, "OFFER_EVAL_CONCURRENCY is 1.5; it's a whole number of samples, at least 1."),
    ({"OFFER_EVAL_CONCURRENCY": "x"}, "OFFER_EVAL_CONCURRENCY is x; it's a whole number of samples, at least 1."),
    ({"OFFER_EVAL_PACE_FACTS": "yes"}, "OFFER_EVAL_PACE_FACTS is yes; it's on, off or both."),
    ({"OFFER_EVAL_PACE_FACTS": "ON"}, "OFFER_EVAL_PACE_FACTS is ON; it's on, off or both."),
    ({"OFFER_EVAL_EXAMPLES": "current,atended"}, "No examples setting atended; there are current, reworded, attended, "
                                                "attended-no-counts, attended-no-steady-reread, attended-turning-contrast."),
    ({"OFFER_EVAL_EXAMPLES": "ALL"}, "No examples setting ALL; there are current, reworded, attended, "
                                         "attended-no-counts, attended-no-steady-reread, attended-turning-contrast."),
])
def test_a_live_run_given_a_case_or_arm_there_isnt_or_an_observation_neither_on_nor_off_stops_before_any_call(
        env, said):
    with pytest.raises(ValueError) as refused:
        live_plan(env)

    assert str(refused.value).startswith(said)


@pytest.mark.skipif(not os.environ.get("OFFER_EVAL"), reason=HOW_TO_RUN)
def test_the_live_model_offers_at_moments_that_call_for_help_and_stays_silent_at_the_rest():
    run_live(dict(os.environ))


# ---- Each arm × examples setting, and ADR 0010 re-read (#182) ----

def test_template_ness_is_the_longest_run_of_words_an_offer_shares_with_any_one_example_and_the_most_repeated_phrase():
    """Words are compared lower-cased, with markup and punctuation left out. A run counts only within one example,
    never across two; a phrase counts once per offer it's in."""
    examples = ['The User has read 6 rows.\n{"why": "Stopping a long time suggests weighing the groups."}',
                'The User sweeps.\n{"offer": {"card_text": "Would you like me to <u>compare these Marks</u>?"}}']

    assert offer_eval.longest_shared_run("You are <u>stopping a long time</u>, weighing the groups. The User sweeps? "
                                         "Shall I compare these Marks?", examples) == 4
    assert offer_eval.longest_shared_run("Nothing alike here.", examples) == 0
    assert offer_eval.most_repeated_phrase([
        "Shall I compare the rows you read?", "Want me to compare the rows you read here?",
        "Shall I compare the rows you skimmed?", "Place it, place it, place it, place it, place it.",
    ]) == ("compare the rows you", 3)
    # A phrase the rules give is the Card's form, not copying.
    assert offer_eval.most_repeated_phrase([
        "Shall I compare the rows you read?", "Want me to compare the rows you read here?",
        "Shall I compare the rows you skimmed?",
    ], 'Propose, as in "Shall I compare the rows you...?"') == ("the rows you read", 2)
    assert offer_eval.most_repeated_phrase(["Too short.", "Also short."]) is None


NEW_CASE = "rereading-squares-on-the-heatmap-slowly"
OLD_HELD_OUT = "slowing-on-the-heatmap"
SPOT_THE_SWEEP = "Shall I compare these Marks with the rest?"
PLACE_THE_ROW = "Shall I place this row among the rows you read?"


def paced_sample(case, label, arm, run, card_text=None, focus=None):
    """A sample saved before #179, so with no examples setting, taken with the Pace Facts on: its offer, of
    `card_text`, reached the User, or, with none, the model stayed silent."""
    sampled = fixed(case, label, arm, run, "offer" if card_text else "silent", 2000, 1.0, focus=focus,
                    give_pace_facts=True)
    if card_text:
        sampled["line"]["card"] = dict(OFFER, card_text=card_text)
    return sampled


# Under D + Pace Facts, an offer and a silence on the scatter's cluster, an offer on an old held-out case, two offers
# on a new held-out case and a silence on a `silent` case; under A + Pace Facts, offers naming setosa on the cluster
# once in two, silence on the old and new held-out cases, and an offer on the `silent` case.
PACED_SETTINGS = [
    paced_sample(SCATTER, "offer", "D", 1, SPOT_THE_SWEEP),
    paced_sample(SCATTER, "offer", "D", 2),
    paced_sample(OLD_HELD_OUT, "offer", "D", 1, TEMPLATE),
    paced_sample(NEW_CASE, "offer", "D", 1, PLACE_THE_ROW),
    paced_sample(NEW_CASE, "offer", "D", 2, PLACE_THE_ROW),
    paced_sample("just-started", "silent", "D", 1),
    paced_sample(SCATTER, "offer", "A", 1, ON_SETOSA, focus=SMALL_PETALS),
    paced_sample(SCATTER, "offer", "A", 2, focus=SMALL_PETALS),
    paced_sample(OLD_HELD_OUT, "offer", "A", 1),
    paced_sample(NEW_CASE, "offer", "A", 1),
    paced_sample(NEW_CASE, "offer", "A", 2),
    paced_sample("just-started", "silent", "A", 1, TEMPLATE),
]
# The second offer on the new case is left ungraded.
PACED_GRADES = [
    quality_label(SCATTER, "D + Pace Facts", 1, SPOT_THE_SWEEP, None, "yes", "yes", "yes"),
    quality_label(OLD_HELD_OUT, "D + Pace Facts", 1, TEMPLATE, None, "no", "no", "no"),
    quality_label(NEW_CASE, "D + Pace Facts", 1, PLACE_THE_ROW, None, "yes", "yes", "yes"),
    quality_label(SCATTER, "A + Pace Facts", 1, ON_SETOSA, None, "yes", "yes", "no"),
    quality_label("just-started", "A + Pace Facts", 1, TEMPLATE, None, "no", "no", "no"),
]
SETTINGS_HEADING = ("| Arm | Offer reached the User, `offer` | Offer reached the User, `silent` | Cluster focus match | "
                    "Accepted offer rate, `offer` | `task_on_attended` yes, `offer` | Cards saying N rows or "
                    "Marks, `offer` | Longest run shared with an example, median | Most repeated phrase |")
SETTINGS_RULE = "|---|---|---|---|---|---|---|---|---|"


def test_the_reports_give_each_arm_and_setting_on_old_new_held_out_and_shaped_on_cases_apart_reading_an_earlier_run_as_current(
        tmp_path):
    """Samples saved before #179 read as the `current` examples; ADR 0010's re-reading sets D + Pace Facts against
    A + Pace Facts under each one's chosen setting, `current` with no verdict, on every existing case."""
    folder = run_folder(tmp_path, PACED_SETTINGS)
    (folder / "quality-labels.jsonl").write_text("".join(json.dumps(g) + "\n" for g in PACED_GRADES),
                                                 encoding="utf-8")

    write_results(folder, [], read_samples(folder / "samples.jsonl"))

    text = (folder / "report.md").read_text(encoding="utf-8")
    assert block(
        "On the old cases, every case written before #181, the shaped-on ones among them:", "",
        SETTINGS_HEADING, SETTINGS_RULE,
        "| A + Pace Facts | 1/3 (33%) | 1/1 (100%) | 2/2 (100%) | 1/3 (33%) | 0/1 (0%) | 0 of 1 Card | none | none "
        "repeated, of 2 offers |",
        "| D + Pace Facts | 2/3 (67%) | 0/1 (0%) | 0/2 (0%) | 1/3 (33%) | 1/2 (50%) | 0 of 2 Cards | none | none "
        "repeated, of 2 offers |",
        "",
        "On the new held-out cases, #181's, `rereading-squares-on-the-heatmap-slowly` and "
        "`sweeping-between-reads-on-the-bars`:", "",
        SETTINGS_HEADING, SETTINGS_RULE,
        "| A + Pace Facts | 0/2 (0%) | none | none | 0/2 (0%) | none | none | none | none |",
        "| D + Pace Facts | 2/2 (100%) | none | none | 1/1 (100%) | 1/1 (100%) | 0 of 2 Cards | none | `shall i place "
        "this`, in 2 of 2 offers |",
        "",
        "On the shaped-on cases, those the attended examples were shaped on, `" +
        "`, `".join(decision_rule.SHAPED_ON_ATTENDED) + "`:", "",
        SETTINGS_HEADING, SETTINGS_RULE,
        "| A + Pace Facts | 1/2 (50%) | none | 2/2 (100%) | 1/2 (50%) | 0/1 (0%) | 0 of 1 Card | none | none repeated, "
        "of 1 offer |",
        "| D + Pace Facts | 1/2 (50%) | none | 0/2 (0%) | 1/2 (50%) | 1/1 (100%) | 0 of 1 Card | none | none repeated, "
        "of 1 offer |",
    ) in text
    adr = text.split("## ADR 0010 re-read (#182)")[1]
    assert block(
        "| Arm | Chosen setting | Offer reached the User, `offer` | Offer reached the User, `silent` | "
        "Cluster focus match | Accepted offer rate, `offer` |",
        "|---|---|---|---|---|---|",
        "| D + Pace Facts | `current` | 4/5 (80%) | 0/1 (0%) | 0/2 (0%) | 2/4 (50%) |",
        "| A + Pace Facts | `current` | 1/5 (20%) | 1/1 (100%) | 2/2 (100%) | 1/5 (20%) |",
    ) in adr
    assert "| D against A |  | 60 points above, p = 0.500 over 3 cases | 100 points below, p = 1.000 over 1 case |" in adr
    assert block(
        "- D reaches more `offer` cases with no more `silent` offers: holds.",
        "- A names the swept group better: holds.",
    ) in adr
    page = Sections((folder / "report.html").read_text(encoding="utf-8"))
    assert ("| D + Pace Facts | 2/2 (100%) | none | none | 1/1 (100%) | 1/1 (100%) | 0 of 2 Cards | none | shall i "
            "place this, in 2 of 2 offers") in page.lines("examples-measures")
    assert "| D + Pace Facts | current | 4/5 (80%) | 0/1 (0%) | 0/2 (0%) | 2/4 (50%)" in page.lines("adr-0010")
    assert "A names the swept group better: holds." in page.lines("adr-0010")


def test_adr_0010_is_re_read_under_each_arms_chosen_setting_and_names_a_reason_that_no_longer_holds():
    """Under the attended examples chosen for D, here naming the swept group as often as A,
    the second reason no longer holds; with an arm not measured under its chosen setting, neither can be read."""
    samples = [dict(s, examples="attended") if s["arm"] == "D" else s for s in PACED_SETTINGS]
    samples = [dict(s, line=dict(s["line"], focus=SMALL_PETALS)) if s["case"] == SCATTER else s for s in samples]

    said = "\n".join(offer_eval.adr_0010_section(samples, None, {"D + Pace Facts": "attended"}))
    unread = "\n".join(offer_eval.adr_0010_section(samples, None, {"D + Pace Facts": "reworded"}))

    assert "| D + Pace Facts + attended examples | `attended` | 4/5 (80%) | 0/1 (0%) | 2/2 (100%) | not graded |" in said
    assert block("- D reaches more `offer` cases with no more `silent` offers: holds.",
                 "- A names the swept group better: doesn't hold.") in said
    assert block("- D reaches more `offer` cases with no more `silent` offers: can't be read.",
                 "- A names the swept group better: can't be read.") in unread


def test_the_accepted_offer_rate_counts_a_minimal_pairs_offers_wherever_it_is_given_as_offer_quality_does(tmp_path):
    """As the Offer quality section and the glossary read it, over every `offer` sample, a minimal pair's among them,
    so #176's rule, its tables and ADR 0010's re-reading give the number earlier runs gave."""
    pair = dict(paced_sample("swept-among", "offer", "D", 1, PLACE_THE_ROW), pair="swept", expected_structure="among")
    folder = run_folder(tmp_path, PACED_SETTINGS + [pair])
    grades = PACED_GRADES + [quality_label("swept-among", "D + Pace Facts", 1, PLACE_THE_ROW, None, "yes", "yes", "no")]
    (folder / "quality-labels.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades), encoding="utf-8")

    write_results(folder, [], read_samples(folder / "samples.jsonl"))

    text = (folder / "report.md").read_text(encoding="utf-8")
    assert ("| D + Pace Facts | View Capture + the faced Chart's front and side, with the Pace Facts | 3/5 (60%) | 1 |"
            in text)
    assert "| D + Pace Facts | `current` | 4/5 (80%) | 0/1 (0%) | 0/2 (0%) | 3/5 (60%) |" in text
    assert ("| D + Pace Facts | 2/3 (67%) | 0/1 (0%) | 0/2 (0%) | 2/4 (50%) | 1/2 (50%) | 0 of 2 Cards | none | none "
            "repeated, of 2 offers |") in text
    labels = offer_eval.read_labels(folder / "quality-labels.jsonl")
    d_paced = [s for s in read_samples(folder / "samples.jsonl") if s["arm"] == "D"]
    assert offer_eval.examples_measures(d_paced, labels).accepted == Tally(3, 5)


def test_each_arms_chosen_setting_for_the_adr_0010_re_reading_is_the_one_the_rules_verdict_on_it_chooses(monkeypatch):
    """`attended` where it passes, `reworded` where the verdict is "wording, not tasks", else `current`."""
    samples = PACED_SETTINGS + [dict(s, examples=setting) for s in PACED_SETTINGS
                                for setting in ("reworded", "attended")]
    verdicts = {"D + Pace Facts": decision_rule.ExamplesVerdict(ATTENDED_PASSES, ()),
                "A + Pace Facts": decision_rule.ExamplesVerdict(WORDING_NOT_TASKS, ())}
    monkeypatch.setattr(offer_eval, "decide_examples", lambda measures, replication: verdicts)
    rows = [line.split(" | ")[:2] for line in report(samples).split("## ADR 0010 re-read (#182)")[1].splitlines()
            if line.startswith("| ") and "Pace Facts" in line]

    assert rows == [["| D + Pace Facts + attended examples", "`attended`"],
                    ["| A + Pace Facts + reworded examples", "`reworded`"]]
    verdicts["D + Pace Facts"] = decision_rule.ExamplesVerdict(NEITHER_PASSES, ())
    assert "| D + Pace Facts | `current` |" in report(samples)


def test_a_live_run_with_every_examples_setting_on_d_and_a_reports_each_arm_and_setting_apart_and_re_reads_adr_0010(
        tmp_path, fake_model, monkeypatch):
    """Seam 3, against the fake model: OFFER_EVAL_EXAMPLES=all, arms D and A with the Pace Facts on, on an old
    held-out case, a new held-out one and a shaped-on one; each offer is measured against its own setting's
    examples."""
    monkeypatch.setattr(offer_eval.LivePlan, "model", lambda plan: settings(fake_model))
    fake_model.answer_by(by_call(delay=0, judgement=offering(text=COMPARE_SQUARES, cited=())))

    run_live({"OFFER_EVAL_CASES": OLD_HELD_OUT + "," + NEW_CASE + ",sweeping-over-marks",
              "OFFER_EVAL_ARMS": "D,A", "OFFER_EVAL_PACE_FACTS": "on", "OFFER_EVAL_EXAMPLES": "all",
              "OFFER_EVAL_RUNS": "1", "OFFER_EVAL_SAMPLES": "2", "OFFER_EVAL_RESULTS": str(tmp_path)})

    names = [arm + " + Pace Facts" + examples for arm in ("A", "D") for examples in EXAMPLES_NAMES]
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    page = Sections((tmp_path / "report.html").read_text(encoding="utf-8"))
    measured = page.lines("examples-measures")
    for lines in (text.split("## Each arm × examples setting (#182)")[1].split(offer_eval.OFFER_CASES)[0].splitlines(),
                  measured[:measured.index(offer_eval.OFFER_CASES.replace("`", ""))]):
        rows = [line for line in lines if line.startswith("| ") and not line.startswith("| Arm")]
        # Old, new held-out and shaped-on cases, a table each, a row per arm × setting.
        assert [row.split(" | ")[0][len("| "):] for row in rows] == names * 3
        # Every offer shares a run of words with its examples, and all repeat one phrase.
        assert all(re.search(r"\| \d+ words \| `?want me to compare`?, in (\d) of \1 offers( \|)?$", row)
                   for row in rows)
    for adr in (text.split("## ADR 0010 re-read (#182)")[1].split("\n## ")[0].splitlines(), page.lines("adr-0010")):
        assert [line.split(" | ")[0][len("| "):] for line in adr if line.startswith("| ")][1:] == [
            "D + Pace Facts", "A + Pace Facts", "D against A"]
        assert any("D reaches more" in line for line in adr)


# ---- The Finding eval (#211) ----

# An `offer` case whose folder holds every Chart's front, side and top Chart Projections (#210).
REREAD = "rereading-a-row"
# The settings of the arm whose offers the Finding eval replays, as a sample of the graded run names them.
C_PACED_ATTENDED = dict(arm="C", image_set="C", give_pace_facts=True, examples="attended")


def graded_sample(case, run=1, sample=1, card_text="Would you like me to <u>compare those 2 rows</u>?", **settings):
    """A sample of a graded run whose offer reached the User on the eval's case `case`, under C + Pace Facts +
    `attended` unless `settings` says otherwise, its request the case's as posted."""
    [of_case] = [c for c in load_cases(CASES_FOLDER) if c.name == case]
    return dict(C_PACED_ATTENDED, **settings, case=case, label=of_case.label, run=run, sample=sample,
                line={"trigger": of_case.moment, "intent": "Compare the rows read.",
                      "card": {"card_text": card_text, "chart": of_case.moment["moment"]["chart"],
                               "cited_ids": ["D1", "D2"]}})


def grade(sample, would_accept="yes"):
    """A quality grade of `sample`'s offer, as the join writes it."""
    return {"case": sample["case"], "arm": offer_eval.arm_of(sample), "run": sample["run"], "sample": sample["sample"],
            "card_text": sample["line"]["card"]["card_text"], "intent": sample["line"]["intent"],
            "would_accept": would_accept, "reading_right": "yes", "task_on_attended": "yes",
            "grader": "claude-opus-5-5"}


def graded_run(folder, samples, labels):
    """A graded run folder: its samples and their quality labels."""
    (folder / "samples.jsonl").write_text("".join(json.dumps(s) + "\n" for s in samples), encoding="utf-8")
    (folder / offer_eval.QUALITY_LABELS_FILE).write_text("".join(json.dumps(g) + "\n" for g in labels),
                                                         encoding="utf-8")
    return folder


def test_the_finding_eval_replays_exactly_the_offers_of_c_with_pace_facts_and_attended_on_offer_cases_graded_would_accept_yes(
        tmp_path):
    picked = [graded_sample(REREAD), graded_sample("sweeping-over-marks", run=2, sample=4)]
    not_accepted = graded_sample(REREAD, sample=2)
    others = [graded_sample(REREAD, arm="B", image_set="B"), graded_sample(REREAD, give_pace_facts=False),
              graded_sample(REREAD, examples="current"), graded_sample("just-started")]
    regraded = graded_sample(REREAD, sample=3)
    unshown = dict(graded_sample(REREAD, sample=5), line=dict(graded_sample(REREAD)["line"], card=None))
    labels = ([grade(s) for s in picked + others] + [grade(not_accepted, "no")] +
              [dict(grade(regraded), card_text="An offer from an earlier run.")])

    folder = graded_run(tmp_path, picked + [not_accepted] + others + [regraded, unshown], labels)

    assert offer_eval.offers_to_replay(folder) == picked


def found(cited=("D1", "D2"), action=None):
    """A step's answer giving the Finding, about the rows of the Dwells `cited`, with `action`, if any."""
    return {"why": "The two rows answer the offer.", "action": action,
            "finding": {"title": "Two rows apart", "label": "The virginica row seems to have far longer petals than "
                                                            "the setosa row.", "cited_ids": list(cited)}}


def a_step(action):
    """A step's answer taking `action`, with no Finding yet."""
    return {"why": "To see more.", "action": action, "finding": None}


def given_history(request):
    """Whether a step's call was given the Attention History, as only row Findings give it."""
    return any(part.get("text", "").startswith(MOMENT_LEDGER) for part in request["messages"][1]["content"])


def test_each_accepted_offer_is_run_through_step_3_times_with_row_findings_off_and_3_on_interleaved(tmp_path, fake_model):
    offers = [graded_sample(REREAD), graded_sample(REREAD, sample=2, card_text="Would you like me to <u>show those "
                                                                               "2 rows</u> on this Chart?")]
    fake_model.script(*[answer(found()) for _ in range(12)])

    measured = offer_eval.measure_findings(offers, settings(fake_model), samples_file=tmp_path / "samples.jsonl")

    assert [(m["offer"]["card_text"], m["row_findings"], m["run"]) for m in measured] == [
        (offer["line"]["card"]["card_text"], on, run) for run in (1, 2, 3) for offer in offers for on in (False, True)]
    # Taken in that order, one at a time.
    assert [given_history(request) for request in fake_model.requests] == [False, True] * 6
    assert offer_eval.read_samples(tmp_path / "samples.jsonl") == measured
    [first] = measured[0]["steps"]
    assert first["trigger"] == {"step": {"id": "H2-S1", "number": 1, "most": 3}, "offer": offers[0]["line"]["card"],
                                "steps": [], "trigger": offers[0]["line"]["trigger"]}
    assert all((m["finding"], m["unfinished"], m["failed_check"]) == (found()["finding"], None, None)
               for m in measured)
    assert {(m["case"], m["arm"], m["of_run"], m["of_sample"]) for m in measured} == {
        (REREAD, "C + Pace Facts + attended examples", 1, 1), (REREAD, "C + Pace Facts + attended examples", 1, 2)}


def test_a_replayed_run_records_each_step_and_the_finding_with_its_cited_ids_or_why_it_ended_unfinished(fake_model):
    """A Finding citing a Dwell not in the history passes with row Findings off, as nothing checks it then, and with
    them on ends the run unfinished, stopped by the cited IDs check."""
    fake_model.script(answer(a_step(None)), answer(found(cited=("D99",))),
                      answer(a_step(None)), answer(found(cited=("D99",))))

    off, on = offer_eval.measure_findings([graded_sample(REREAD)], settings(fake_model), runs=1)

    assert [line["step"] for line in off["steps"]] == ["H2-S1", "H2-S2"]
    assert (off["finding"]["cited_ids"], off["unfinished"], off["failed_check"]) == (["D99"], None, None)
    assert [line["step"] for line in on["steps"]] == ["H2-S1", "H2-S2"]
    assert (on["finding"], on["unfinished"], on["failed_check"]) == (None, "unknown_cited_id", "cited_ids_exist")


def test_a_replayed_run_with_no_finding_by_its_last_step_ends_unfinished(fake_model):
    fake_model.script(*[answer(a_step(None)) for _ in range(6)])

    measured = offer_eval.measure_findings([graded_sample(REREAD)], settings(fake_model), runs=1)

    assert [(len(m["steps"]), m["finding"], m["unfinished"], m["failed_check"]) for m in measured] == [
        (3, None, "no_finding", None)] * 2


@pytest.mark.parametrize("chart", ["C1", "C2", "C3"])
@pytest.mark.parametrize("side", ["front", "side", "top"])
def test_a_replayed_step_that_looks_at_any_charts_projection_is_shown_it_from_the_case_folder(fake_model, chart, side):
    look = {"kind": "look", "chart": chart, "side": side}
    fake_model.script(answer(a_step(look)), answer(found()), answer(a_step(look)), answer(found()))

    measured = offer_eval.measure_findings([graded_sample(REREAD)], settings(fake_model), runs=1)

    file = "projections/" + chart + "-" + side + ".jpg"
    shown = "data:image/jpeg;base64," + base64.b64encode((CASES_FOLDER / REREAD / file).read_bytes()).decode("ascii")
    for m, after_look in zip(measured, fake_model.requests[1::2]):
        assert m["steps"][1]["trigger"]["steps"][0]["projection"] == {"chart": chart, "side": side, "file": file}
        assert shown in [part["image_url"]["url"] for part in after_look["messages"][1]["content"]
                         if part["type"] == "image_url"]


def test_a_replayed_step_that_turns_a_chart_is_shown_no_projection_for_it(fake_model):
    turn = {"kind": "turn", "chart": "C2", "side": "side"}
    fake_model.script(answer(a_step(turn)), answer(found()), answer(a_step(turn)), answer(found()))

    measured = offer_eval.measure_findings([graded_sample(REREAD)], settings(fake_model), runs=1)

    assert [m["steps"][1]["trigger"]["steps"][0]["projection"] for m in measured] == [None, None]


def test_the_finding_eval_counts_the_model_calls_that_timed_out(fake_model):
    fake_model.script(answer(a_step(None)), answer(found(), delay=1), answer(found()))

    measured = offer_eval.measure_findings([graded_sample(REREAD)], replace(settings(fake_model), timeout_seconds=0.3),
                                           runs=1)

    assert [m["unfinished"] for m in measured] == ["model_timeout", None]
    assert offer_eval.finding_timeouts(measured) == Tally(1, 3)


def test_the_finding_eval_sets_every_method_setting_whatever_the_sidecars_defaults(fake_model, moved_defaults):
    fake_model.script(*[answer(found()) for _ in range(2)])

    measured = offer_eval.measure_findings([graded_sample(REREAD)], settings(fake_model), runs=1)

    assert [tuple(m["steps"][0][setting] for setting in ("image_set", "give_pace_facts", "examples",
                                                          "observe_structure", "row_findings")) for m in measured] == [
        ("C", True, "attended", True, False), ("C", True, "attended", True, True)]


# ---- The Finding eval's rule (#212) ----

def findings(answers, correct, unfinished, runs=200, ungraded=0):
    """What the rule reads of a setting's runs: of `runs`, `answers` answering the offer, `unfinished` unfinished,
    and of the Findings given, `correct` correct."""
    return FindingMeasures(Tally(answers, runs), Tally(correct, runs - unfinished), Tally(unfinished, runs), ungraded)


OLD = findings(100, 90, 20)


@pytest.mark.parametrize("on, why", [
    (findings(111, 90, 20), ()),
    # "Answers the offer": more than 5 points above, so 5.5 passes and 5 fails.
    (findings(110, 90, 20), ("row Findings' \"answers the offer\" is 5 points above the old prompt's, not more than "
                             "5 points above",)),
    (findings(100, 90, 20), ("row Findings' \"answers the offer\" is level with the old prompt's, not more than 5 "
                             "points above",)),
    # "Correct", over the 180 Findings given: no more than 5 points below, so 5 passes and 5.6 fails.
    (findings(111, 81, 20), ()),
    (findings(111, 80, 20), ("row Findings' \"correct\" is 5.6 points below the old prompt's",)),
    # Unfinished runs: no more than 5 points above, so 5 passes and 5.5 fails.
    (findings(111, 85, 30), ()),
    (findings(111, 85, 31), ("row Findings' share of unfinished runs is 5.5 points above the old prompt's",)),
    (findings(100, 75, 31), ("row Findings' \"answers the offer\" is level with the old prompt's, not more than 5 "
                             "points above", "row Findings' \"correct\" is 5.6 points below the old prompt's",
                             "row Findings' share of unfinished runs is 5.5 points above the old prompt's")),
])
def test_row_findings_pass_only_if_they_answer_more_than_5_points_more_and_lose_no_more_than_5_on_correct_or_unfinished(
        on, why):
    assert decision_rule.decide_findings({False: OLD, True: on}) == FindingVerdict(
        ROW_FINDINGS_FAIL if why else ROW_FINDINGS_PASS, why)


@pytest.mark.parametrize("measures, why", [
    ({True: OLD}, ("this run didn't measure the old prompt",)),
    ({False: OLD}, ("this run didn't measure row Findings",)),
    ({False: OLD, True: findings(0, 0, 0, runs=0)}, ("this run didn't measure row Findings",)),
    ({False: OLD, True: findings(111, 90, 20, ungraded=2)}, ("2 Findings under row Findings aren't graded",)),
    ({False: findings(100, 90, 20, ungraded=1), True: OLD}, ("1 Finding under the old prompt isn't graded",)),
    ({False: OLD, True: findings(0, 0, 200)}, ("this run scored nothing of \"correct\" under row Findings",)),
])
def test_the_finding_eval_gives_no_verdict_when_a_setting_wasnt_measured_a_finding_isnt_graded_or_a_measure_scored_nothing(
        measures, why):
    assert decision_rule.decide_findings(measures) == FindingVerdict(None, why)


# ---- The Finding eval's live run (#212) ----

def test_the_live_finding_eval_replays_the_attended_runs_accepted_offers_into_a_folder_of_its_own():
    assert offer_eval.FINDING_OFFERS_FOLDER == REPO / "Recordings" / "offer-eval-arms-attended"
    assert offer_eval.FINDING_RESULTS_FOLDER == REPO / "Recordings" / "finding-eval"


def test_a_live_finding_eval_replays_the_graded_runs_accepted_offers_at_the_evals_concurrency_into_its_folder(
        tmp_path, fake_model, monkeypatch):
    """Against the fake model, as the running model server."""
    monkeypatch.setattr(offer_eval, "finding_model", lambda: settings(fake_model))
    offers = [graded_sample(REREAD), graded_sample(REREAD, sample=2)]
    graded_run(tmp_path, offers + [graded_sample(REREAD, sample=3)],
               [grade(s) for s in offers] + [grade(graded_sample(REREAD, sample=3), "no")])
    fake_model.answer_by(lambda request: answer(found(), delay=0.3))

    offer_eval.run_finding_live({"FINDING_EVAL_OFFERS": str(tmp_path), "OFFER_EVAL_CONCURRENCY": "3",
                                 "FINDING_EVAL_RESULTS": str(tmp_path / "findings")})

    measured = read_samples(tmp_path / "findings" / "samples.jsonl")
    assert sorted((m["of_sample"], m["row_findings"], m["run"]) for m in measured) == sorted(
        (sample, on, run) for sample in (1, 2) for on in (False, True) for run in (1, 2, 3))
    assert fake_model.most_in_flight == 3
    assert {m["concurrency"] for m in measured} == {3}
    # Its reports, before any Finding is graded.
    assert offer_eval.NO_FINDING_GRADES in (tmp_path / "findings" / "report.md").read_text(encoding="utf-8")
    assert (tmp_path / "findings" / "report.html").exists()


def test_a_live_finding_eval_into_a_folder_holding_a_runs_samples_or_with_no_offer_to_replay_stops_before_any_call(
        tmp_path, fake_model, monkeypatch):
    monkeypatch.setattr(offer_eval, "finding_model", lambda: settings(fake_model))
    graded_run(tmp_path, [graded_sample(REREAD)], [grade(graded_sample(REREAD), "no")])
    (tmp_path / "before").mkdir()
    (tmp_path / "before" / "samples.jsonl").write_text("a line from an earlier run\n", encoding="utf-8")

    with pytest.raises(ValueError, match="already holds"):
        offer_eval.run_finding_live({"FINDING_EVAL_OFFERS": str(tmp_path),
                                     "FINDING_EVAL_RESULTS": str(tmp_path / "before")})
    with pytest.raises(ValueError, match="no offer to replay"):
        offer_eval.run_finding_live({"FINDING_EVAL_OFFERS": str(tmp_path),
                                     "FINDING_EVAL_RESULTS": str(tmp_path / "findings")})

    assert fake_model.requests == []
    assert (tmp_path / "before" / "samples.jsonl").read_text(encoding="utf-8") == "a line from an earlier run\n"
    assert not (tmp_path / "findings" / "samples.jsonl").exists()


# ---- The Finding sheet, its join and the Finding eval's reports (#212) ----

ROWS_APART = {"title": "Two rows apart", "label": "The virginica row seems to have far longer petals.",
              "cited_ids": ["D1", "D2"]}
WHOLE_CHART = {"title": "Species apart", "label": "Setosa's petals seem about a third as long.", "cited_ids": []}


def replayed(of_sample, on, run, finding=ROWS_APART, case=REREAD):
    """A Finding eval sample: the offer of the graded run's sample `of_sample` on `case`, run `run` under row Findings
    `on`, giving `finding`, or, with none, ending unfinished."""
    return {"case": case, "arm": offer_eval.FINDING_ARM, "of_run": 1, "of_sample": of_sample,
            "offer": graded_sample(case, sample=of_sample)["line"]["card"], "row_findings": on, "run": run,
            "concurrency": 1, "steps": [{"reason": None if finding else "no_finding"}], "finding": finding,
            "unfinished": None if finding else "no_finding", "failed_check": None}


def finding_run(folder, samples):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "samples.jsonl").write_text("".join(json.dumps(s) + "\n" for s in samples), encoding="utf-8")
    return folder


def finding_sheet_lines(folder):
    return [json.loads(line) for line in (folder / "finding-sheet.jsonl").read_text(encoding="utf-8").splitlines()]


def test_the_finding_sheet_shows_each_finding_given_with_its_offer_and_behaviour_and_nothing_of_the_prompt(tmp_path):
    """The same Finding under either prompt reads the same on the sheet; only the key, written apart, tells them
    apart. An unfinished run has no Finding to grade."""
    folder = finding_run(tmp_path, [replayed(1, False, 1), replayed(1, True, 1), replayed(1, True, 2, finding=None)])

    assert offer_eval.main(["sheet", "finding", str(folder)]) == 0

    lines = finding_sheet_lines(folder)
    shown = {"card_text": graded_sample(REREAD)["line"]["card"]["card_text"], "behaviour": BEHAVIOUR[REREAD],
             "finding_title": ROWS_APART["title"], "finding_label": ROWS_APART["label"], "answers_offer": None,
             "correct": None}
    assert [{k: v for k, v in line.items() if k != "id"} for line in lines] == [shown, shown]
    key = json.loads((folder / "finding-sheet-key.json").read_text(encoding="utf-8"))
    assert sorted(given["row_findings"] for given in key.values()) == [False, True]
    assert set(key) == {line["id"] for line in lines}


def graded_finding_sheet(folder, change=lambda lines: lines):
    """Writes `folder`'s Finding sheet and grades every Finding `yes` to both questions, then passes its lines through
    `change` before saving them."""
    assert offer_eval.main(["sheet", "finding", str(folder)]) == 0
    lines = [dict(line, answers_offer="yes", correct="yes") for line in finding_sheet_lines(folder)]
    (folder / "finding-sheet.jsonl").write_text("".join(json.dumps(line) + "\n" for line in change(lines)),
                                                encoding="utf-8")


def test_the_finding_join_writes_each_findings_answers_keyed_by_its_run_with_its_grader(tmp_path):
    folder = finding_run(tmp_path, [replayed(1, False, 1), replayed(1, True, 1)])
    graded_finding_sheet(folder)

    assert offer_eval.main(["join", "finding", str(folder), "--grader", "claude-opus-5-5"]) == 0

    assert offer_eval.read_labels(folder / "finding-labels.jsonl") == [
        {"case": REREAD, "arm": offer_eval.FINDING_ARM, "of_run": 1, "of_sample": 1, "row_findings": on, "run": 1,
         "card_text": graded_sample(REREAD)["line"]["card"]["card_text"], "finding_title": ROWS_APART["title"],
         "finding_label": ROWS_APART["label"], "answers_offer": "yes", "correct": "yes", "grader": "claude-opus-5-5"}
        for on in (False, True)]


@pytest.mark.parametrize("change, said", [
    (lambda lines: lines[1:], "missing: o001"),
    (lambda lines: lines + [dict(lines[0], id="o999")], "not in the key: o999"),
    (lambda lines: lines + [lines[1]], "given more than once: o002"),
    (lambda lines: [dict(lines[0], correct="maybe")] + lines[1:], "correct yes, no: o001"),
    (lambda lines: [dict(lines[0], answers_offer=None)] + lines[1:], "answers_offer yes, no"),
    (lambda lines: [dict(lines[0], id=1)] + lines[1:], "IDs not a string: 1"),
])
def test_the_finding_join_refuses_what_the_quality_join_refuses_writing_nothing(tmp_path, capsys, change, said):
    folder = finding_run(tmp_path, [replayed(1, False, 1), replayed(1, True, 1)])
    graded_finding_sheet(folder, change)

    assert offer_eval.main(["join", "finding", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert not (folder / "finding-labels.jsonl").exists()
    assert said in capsys.readouterr().err


def test_the_finding_join_refuses_to_write_over_a_label_file_already_there(tmp_path, capsys):
    folder = finding_run(tmp_path, [replayed(1, False, 1), replayed(1, True, 1)])
    graded_finding_sheet(folder)
    (folder / "finding-labels.jsonl").write_text("earlier\n", encoding="utf-8")

    assert offer_eval.main(["join", "finding", str(folder), "--grader", "claude-opus-5-5"]) == 1

    assert (folder / "finding-labels.jsonl").read_text(encoding="utf-8") == "earlier\n"
    assert "already exists" in capsys.readouterr().err


# Two offers on two cases, each run twice under each prompt: the old prompt answers one offer of four, gives four
# Findings, all correct, and never ends unfinished; row Findings answer three of four, the fourth run unfinished, and
# give three Findings, two correct.
TWO_CASES = "sweeping-over-marks"
FINDING_SAMPLES = ([replayed(1, False, run, WHOLE_CHART) for run in (1, 2)] +
                   [replayed(2, False, run, WHOLE_CHART, case=TWO_CASES) for run in (1, 2)] +
                   [replayed(1, True, run) for run in (1, 2)] +
                   [replayed(2, True, 1, case=TWO_CASES), replayed(2, True, 2, finding=None, case=TWO_CASES)])
FINDING_GRADES = {(REREAD, False, 1): ("yes", "yes"), (REREAD, False, 2): ("no", "yes"),
                  (TWO_CASES, False, 1): ("no", "yes"), (TWO_CASES, False, 2): ("no", "yes"),
                  (REREAD, True, 1): ("yes", "yes"), (REREAD, True, 2): ("yes", "no"),
                  (TWO_CASES, True, 1): ("yes", "yes")}


def graded_findings(folder):
    """`folder` holding FINDING_SAMPLES, its Finding sheet graded as FINDING_GRADES says and joined."""
    finding_run(folder, FINDING_SAMPLES)
    assert offer_eval.main(["sheet", "finding", str(folder)]) == 0
    key = json.loads((folder / "finding-sheet-key.json").read_text(encoding="utf-8"))
    lines = [dict(line, **dict(zip(("answers_offer", "correct"), FINDING_GRADES[
        key[line["id"]]["case"], key[line["id"]]["row_findings"], key[line["id"]]["run"]])))
             for line in finding_sheet_lines(folder)]
    (folder / "finding-sheet.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    assert offer_eval.main(["join", "finding", str(folder), "--grader", "claude-opus-5-5"]) == 0
    return folder


def test_both_finding_eval_reports_print_the_rule_the_verdict_each_measure_with_its_case_level_p_and_the_grader(
        tmp_path):
    folder = graded_findings(tmp_path)

    assert offer_eval.main(["finding-report", str(folder)]) == 0

    text = (folder / "report.md").read_text(encoding="utf-8")
    page = (folder / "report.html").read_text(encoding="utf-8")
    for said in decision_rule.RULE_FINDINGS + (decision_rule.RULE_FINDINGS_NOTE,) + decision_rule.LEADS_TO_FINDINGS:
        assert said in text
        assert inline(said) in page
    assert ("The verdict: row Findings fail: row Findings' \"correct\" is 33.3 points below the old prompt's; row "
            "Findings' share of unfinished runs is 25 points above the old prompt's.") in text
    assert block(
        "| Prompt | Runs | Answers the offer | Correct | Unfinished | Findings not graded | Step calls timed out |",
        "|---|---|---|---|---|---|---|",
        "| the old prompt | 4 | 1/4 (25%) | 4/4 (100%) | 0/4 (0%) | 0 | 0/4 (0%) |",
        "| row Findings | 4 | 3/4 (75%) | 2/3 (67%) | 1/4 (25%) | 0 | 0/4 (0%) |",
    ) in text
    assert ("Row Findings against the old prompt: \"answers the offer\" 50 points above, p = 0.500 over 2 cases; "
            "\"correct\" 33.3 points below, p = 1.000 over 2 cases; the share of unfinished runs 25 points above, "
            "p = 1.000 over 2 cases.") in text
    assert "Graded by `claude-opus-5-5`. " + offer_eval.LLM_JUDGE in text
    for said in ("The verdict: row Findings fail", "<td>row Findings</td><td>4</td><td>3/4 (75%)</td>",
                 "Graded by <code>claude-opus-5-5</code>. " + escape(offer_eval.LLM_JUDGE)):
        assert said in page


def test_with_no_finding_graded_the_reports_give_no_verdict_and_say_so(tmp_path):
    folder = finding_run(tmp_path, FINDING_SAMPLES)

    offer_eval.write_finding_results(folder)

    text = (folder / "report.md").read_text(encoding="utf-8")
    assert "The verdict: no verdict: 4 Findings under the old prompt aren't graded; 3 Findings under row Findings " \
           "aren't graded." in text
    assert offer_eval.NO_FINDING_GRADES + " " + offer_eval.LLM_JUDGE in text
    assert "The verdict: no verdict" in (folder / "report.html").read_text(encoding="utf-8")


@pytest.mark.skipif(not os.environ.get("FINDING_EVAL"), reason=offer_eval.FINDING_HOW_TO_RUN)
def test_the_live_model_answers_accepted_offers_with_findings():
    offer_eval.run_finding_live(dict(os.environ))
