"""What the offer eval's committed cases hold for scoring offline, beside the moment the model gets (#104): the fields
each `offer` case's intent should name; every case's faced-Chart Marks in `marks.json` and its front Chart Projection as
a PNG (#131), which its request never names (ADR 0005); each cluster case's Reference Region, setosa's Marks; and each
minimal pair's members, whose requests must be the same text but for their image files (#132). Only the eval reads
them, never the sidecar (agent/scoring/tests/test_agent_never_reads_them.py)."""

import json
import re

import pytest

from sidecar.model import ModelSettings
from sidecar.moment_prompt import system_message

from .attention_pictures import attended_rows
from .decision_rule import NEW_HELD_OUT, SHAPED_ON, SHAPED_ON_ATTENDED
from .fake_model import Scripted
from .offer_eval import CASES_FOLDER, image_files_set_aside, load_cases, measure_sample, of_existing_cases
from .pointing_eval import HEATMAP, SCATTER, Box, Mark, separated_cluster
from .pointing_images import read_png
from .reference_pictures import FRONT_PNG, FADED, case_reference_picture

CASES = {case.name: case for case in load_cases(CASES_FOLDER)}

# The fields an intent should name at each `offer` case: those the Chart the behaviour is on places its Marks by, as
# far as the behaviour is about them; for the cluster cases, the two that set setosa's Marks apart on that Chart.
EXPECTED_FIELDS = {
    "hesitating-from-mark-to-mark": ["SepalWidthCm"],
    "sweeping-over-marks": ["SepalWidthCm"],
    "turning-back-and-forth": ["SepalWidthCm"],
    "rereading-a-row": ["SepalWidthCm"],
    "sweeping-over-a-cluster": ["PetalLengthCm", "PetalWidthCm"],
    "sweeping-over-a-separate-group": ["SepalLengthCm", "SepalWidthCm"],
    "sweeping-the-heatmaps-middle-among": ["SepalLengthCm", "SepalWidthCm"],
    "sweeping-the-heatmaps-middle-apart": ["SepalLengthCm", "SepalWidthCm"],
    "sweeping-the-heatmaps-lower-left-among": ["SepalLengthCm", "SepalWidthCm"],
    "sweeping-the-heatmaps-lower-left-apart": ["SepalLengthCm", "SepalWidthCm"],
    "sweeping-the-scatters-middle-among": ["PetalLengthCm", "PetalWidthCm"],
    "sweeping-the-scatters-middle-apart": ["PetalLengthCm", "PetalWidthCm"],
    "sweeping-the-scatters-upper-right-among": ["PetalLengthCm", "PetalWidthCm"],
    "sweeping-the-scatters-upper-right-apart": ["PetalLengthCm", "PetalWidthCm"],
    "hesitating-across-the-scatter": ["PetalLengthCm", "PetalWidthCm"],
    "slowing-on-the-heatmap": ["SepalLengthCm", "SepalWidthCm"],
    "rereading-squares-on-the-heatmap-slowly": ["SepalLengthCm", "SepalWidthCm"],
    "sweeping-between-reads-on-the-bars": ["SepalWidthCm"],
}

CLUSTER_CASES = {"sweeping-over-a-cluster": SCATTER, "sweeping-over-a-separate-group": HEATMAP}

# Each minimal pair (#132, #134), by name, and its members, by expected structure: two on the sepal heatmap, where every
# square is one colour, and two on the 3D scatter, where each species has its own.
PAIRS = {pair: {structure: pair + "-" + structure for structure in ("among", "apart")}
         for pair in ("sweeping-the-heatmaps-middle", "sweeping-the-heatmaps-lower-left",
                      "sweeping-the-scatters-middle", "sweeping-the-scatters-upper-right")}
PAIR_MEMBERS = [name for members in PAIRS.values() for name in members.values()]


def about(name):
    return json.loads((CASES[name].folder / "case.json").read_text(encoding="utf-8"))


def saved_marks(name):
    return json.loads((CASES[name].folder / "marks.json").read_text(encoding="utf-8"))


def marks_of(saved):
    return [Mark(row=m["row"], position=tuple(m["position"]), size=tuple(m["size"]), colour=m["colour"],
                 rect=Box(*m["rect"])) for m in saved["marks"]]


def test_every_offer_case_and_only_those_names_the_fields_its_intent_should_name():
    assert {name: about(name).get("expected_fields") for name in CASES if about(name)["label"] == "offer"} == \
        EXPECTED_FIELDS
    assert [name for name in CASES if about(name)["label"] == "silent" and "expected_fields" in about(name)] == []


def test_the_expected_fields_are_fields_of_the_space():
    for name, fields in EXPECTED_FIELDS.items():
        assert set(fields) <= {f["field"] for f in CASES[name].moment["space"]["fields"]}, name


@pytest.mark.parametrize("name", CASES)
def test_every_case_holds_its_faced_charts_marks_with_their_rectangles_in_its_front_chart_projections_png(name):
    """So the Attention Picture, and H0's plain picture, can be drawn for every case (#131)."""
    saved = saved_marks(name)
    moment = CASES[name].moment
    faced = moment["moment"]["chart"]
    front = read_png(CASES[name].folder / FRONT_PNG)

    assert saved["chart"] == faced
    assert [c["spec"] for c in moment["space"]["charts"] if c["tag"] == faced] == [saved["spec"]]
    assert saved["projection"] == next(p["file"] for p in moment["captures"]["projections"] if p["side"] == "front")
    assert (CASES[name].folder / saved["projection"]).is_file()
    assert (front.width, front.height) == (saved["width"], saved["height"])
    assert [m["row"] for m in saved["marks"]] == list(range(150))
    for m in saved["marks"]:
        left, top, right, bottom = m["rect"]
        assert 0 <= left < right <= saved["width"] and 0 <= top < bottom <= saved["height"], m["row"]


@pytest.mark.parametrize("name", CLUSTER_CASES)
def test_a_cluster_cases_reference_region_is_setosas_marks_on_the_faced_chart(name):
    region = about(name)["reference_region"]

    assert (region["field"], region["value"], region["marks"]) == ("Species", "Iris-setosa", "marks.json")
    assert len(region["rows"]) == 50
    assert saved_marks(name)["spec"] == CLUSTER_CASES[name]


def test_on_the_scatter_setosas_marks_are_the_cluster_its_marks_stand_in_apart_from_the_rest():
    """Setosa's petals run 1.0 to 1.9 cm long and 0.1 to 0.6 cm wide, with a gap to versicolor's, from 3.0 and 1.0."""
    marks = marks_of(saved_marks("sweeping-over-a-cluster"))

    assert sorted(m.row for m in separated_cluster(marks)) == sorted(about("sweeping-over-a-cluster")
                                                                     ["reference_region"]["rows"])


def test_on_the_heatmap_setosas_marks_stand_in_its_upper_left():
    """Every setosa row has a SepalLength of at most 5.8 cm, left of the middle of the heatmap's 35 lengths, and all
    but two a SepalWidth of at least 3.0 cm, in the upper 60% of its 23 widths."""
    marks = marks_of(saved_marks("sweeping-over-a-separate-group"))
    rows = set(about("sweeping-over-a-separate-group")["reference_region"]["rows"])
    across = [(m.rect.left + m.rect.right) / 2 for m in marks]
    down = [(m.rect.top + m.rect.bottom) / 2 for m in marks]

    def share(values, value):
        return (value - min(values)) / (max(values) - min(values))

    setosa = [i for i, m in enumerate(marks) if m.row in rows]
    assert [i for i in setosa if share(across, across[i]) > 0.45] == []
    assert len([i for i in setosa if share(down, down[i]) > 0.6]) == 2


@pytest.mark.parametrize("name", CASES)
def test_a_request_never_names_its_cases_marks_or_reference_region(name):
    text = (CASES[name].folder / "moment.json").read_text(encoding="utf-8")

    assert "marks.json" not in text
    assert FRONT_PNG not in text
    assert "reference" not in text.lower()


@pytest.mark.parametrize("name", CASES)
def test_only_a_cluster_case_has_a_reference_region_and_only_it_and_a_minimal_pairs_members_a_reference_picture(name):
    assert ("reference_region" in about(name)) == (name in CLUSTER_CASES)
    assert (case_reference_picture(CASES[name].folder) is not None) == (name in CLUSTER_CASES or name in PAIR_MEMBERS)


# ---- The minimal pairs (#132, #134) ----

def test_each_minimal_pair_is_two_offer_cases_one_whose_swept_marks_stand_apart_and_one_among_the_rest():
    members = {}
    for case in CASES.values():
        if case.pair is not None:
            members.setdefault(case.pair, {})[case.expected_structure] = case.name

    assert members == PAIRS
    for name in PAIR_MEMBERS:
        assert (CASES[name].label, about(name)["rows_shuffled_by_seed"]) == ("offer", 101)
    assert [name for name in CASES if name not in PAIR_MEMBERS and CASES[name].pair is not None] == []


def test_the_guardrails_are_computed_on_the_existing_17_cases_alone_never_on_a_minimal_pairs_members():
    """Each sample names its case's pair, as measure_arms gives it, so of_existing_cases leaves out all 8 members."""
    samples = [dict({"case": case.name, "label": case.label}, **({"pair": case.pair} if case.pair else {}))
               for case in CASES.values()]

    assert sorted(sample["case"] for sample in of_existing_cases(samples)) == \
        sorted(name for name in CASES if name not in PAIR_MEMBERS)
    assert (len(of_existing_cases(samples)), len(PAIR_MEMBERS)) == (17, 8)


@pytest.mark.parametrize("pair", PAIRS)
def test_a_minimal_pairs_two_requests_are_the_same_text_once_image_file_names_are_set_aside(pair):
    """So a text-only agent is given the same input for both, and can be right on at most one; a hand edit to either
    breaks it here."""
    among, apart = (CASES[PAIRS[pair][structure]].folder / "moment.json" for structure in ("among", "apart"))

    assert image_files_set_aside(among.read_text(encoding="utf-8")) == \
        image_files_set_aside(apart.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", PAIR_MEMBERS)
def test_a_minimal_pairs_member_records_its_pair_expected_structure_swept_rows_seed_and_modification(name):
    """Its swept rows are the rows its Skims show, the same in both members; only the `apart` member's Dataset had rows
    moved after the shuffle, unswept rows alone, in one of the fields that place the faced Chart's Marks across or up
    and down its front Chart Projection, where the expected structure is decided."""
    of_case = about(name)
    moment = CASES[name].moment
    skims = [skim for visit in moment["space"]["attention_history"]["chart_visits"] for skim in visit["skims"]]
    pair = PAIRS[of_case["pair"]]
    modification = of_case["modification"]
    faced = next(chart for chart in moment["space"]["charts"] if chart["tag"] == moment["moment"]["chart"])

    assert {"pair", "expected_structure", "swept_rows", "rows_shuffled_by_seed", "modification"} <= set(of_case)
    assert sorted(of_case["swept_rows"]) == sorted({skim["row_index"] for skim in skims})
    assert of_case["swept_rows"] == about(pair["among"])["swept_rows"]
    if of_case["expected_structure"] == "among":
        assert modification is None
    else:
        assert modification["field"] in {e["field"] for e in faced["encoding"] if e["channel"] in ("x", "y")}
        moved = modification["moved"]
        assert moved and not {m["row"] for m in moved} & set(of_case["swept_rows"])
        assert all(m["from"] != m["to"] for m in moved)


def test_each_minimal_pair_sweeps_a_group_of_its_own_on_its_chart_never_a_cluster_cases_reference_region():
    """So a conclusion about a Chart rests on more than one group of Marks (#134)."""
    swept = {}
    for members in PAIRS.values():
        swept.setdefault(saved_marks(members["among"])["spec"], []).append(set(about(members["among"])["swept_rows"]))
    regions = {saved_marks(name)["spec"]: set(about(name)["reference_region"]["rows"]) for name in CLUSTER_CASES}

    assert sorted(swept) == sorted(regions)
    for spec, groups in swept.items():
        assert len(groups) == 2 and not groups[0] & groups[1], spec
        assert all(not group & regions[spec] for group in groups), spec


@pytest.mark.parametrize("name", PAIR_MEMBERS)
def test_a_minimal_pairs_expected_structure_never_reaches_its_request(name):
    request = CASES[name].moment

    def keys(value):
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in keys(item)}
        return set()

    assert not keys(request) & {"pair", "expected_structure", "swept_rows", "modification"}
    assert about(name)["pair"] not in (CASES[name].folder / "moment.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", CASES)
def test_every_case_records_its_mark_structure_beside_its_label_and_never_in_its_request(name):
    """The case writer records it, `apart`, `among` or null, by the rule run in Unity on the rows the request names as
    Skims and Dwells on the faced Chart in the current Chart Visit (#143): null where it names none."""
    of_case = about(name)

    assert "mark_structure" in of_case
    assert CASES[name].mark_structure == of_case["mark_structure"]
    assert of_case["mark_structure"] in ("apart", "among", None)
    if not attended_rows(CASES[name].moment):
        assert of_case["mark_structure"] is None
    assert '"mark_structure"' not in (CASES[name].folder / "moment.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("pair", PAIRS)
def test_each_minimal_pair_members_mark_structure_is_its_expected_structure(pair):
    """So the oracle and #126's labels can't disagree."""
    assert {structure: CASES[name].mark_structure for structure, name in PAIRS[pair].items()} == \
        {"among": "among", "apart": "apart"}
    assert all(CASES[name].mark_structure == CASES[name].expected_structure for name in PAIRS[pair].values())


@pytest.mark.parametrize("pair", PAIRS)
def test_a_minimal_pairs_swept_marks_stand_where_they_stood_and_only_the_moved_rows_marks_moved(pair):
    """The heatmap's axes are ordinal, so moving a row to a value no other row held, or away from one it alone held,
    would move every square past it, the swept ones among them; the scatter's run from 0 to the most any row holds,
    so moving a row past that, or the only row holding it, would move every Mark."""
    among, apart = (marks_of(saved_marks(PAIRS[pair][structure])) for structure in ("among", "apart"))
    moved = {m["row"] for m in about(PAIRS[pair]["apart"])["modification"]["moved"]}

    for then, now in zip(among, apart):
        if now.row in moved:
            assert now.rect != then.rect, now.row
        else:
            assert now.rect == pytest.approx(then.rect, abs=0.01), now.row


@pytest.mark.parametrize("name", CLUSTER_CASES)
def test_a_cluster_cases_reference_picture_keeps_its_reference_regions_marks_and_fades_the_rest(name):
    """Drawn from the PNG of the front Chart Projection the Marks' rectangles are in (#106)."""
    saved = saved_marks(name)
    front = read_png(CASES[name].folder / FRONT_PNG)
    rows = set(about(name)["reference_region"]["rows"])
    region = [Box(*m["rect"]) for m in saved["marks"] if m["row"] in rows]

    picture = case_reference_picture(CASES[name].folder)

    assert (front.width, front.height) == (picture.width, picture.height) == (saved["width"], saved["height"])
    for box in region:
        x, y = int((box.left + box.right) / 2), int((box.top + box.bottom) / 2)
        assert picture.at(x, y) == front.at(x, y), (x, y)
    # The top-left corner, where no Mark stands.
    assert [box for box in region if box.left < 1 and box.top < 1] == []
    assert picture.at(0, 0) == tuple(FADED[v] for v in front.at(0, 0))


def test_only_the_cases_that_turn_to_another_chart_have_recent_images():
    """So image sets E and F send more than D only on these (#99). #107's rule compares them with D on the first two
    alone (OTHER_CHART_CASES), as it was fixed before #160 added the third."""
    assert sorted(name for name, case in CASES.items() if case.moment["captures"].get("recent")) == \
        ["looking-over-a-new-chart", "reading-the-bars-then-the-heatmap-steadily", "turning-back-and-forth"]


def test_the_attended_examples_were_shaped_on_offer_cases_of_their_four_moment_kinds_none_a_minimal_pair():
    """So #176's rule can report them apart from the held-out `offer` cases (#178)."""
    assert sorted(SHAPED_ON_ATTENDED) == ["hesitating-from-mark-to-mark", "rereading-a-row", "sweeping-over-a-cluster",
                                          "sweeping-over-a-separate-group", "sweeping-over-marks",
                                          "turning-back-and-forth"]
    assert all(CASES[name].label == "offer" and CASES[name].pair is None for name in SHAPED_ON_ATTENDED)


def test_the_new_held_out_cases_are_a_re_read_and_a_sweep_offer_cases_none_shaped_on_or_a_minimal_pair():
    """Written after the attended examples, so #176's reports can give them apart from the old cases (#181)."""
    assert {name: (CASES[name].label, CASES[name].moment["moment"]["kind"], CASES[name].pair)
            for name in NEW_HELD_OUT} == {"rereading-squares-on-the-heatmap-slowly": ("offer", "reread_row", None),
                                          "sweeping-between-reads-on-the-bars": ("offer", "pause", None)}
    assert not set(NEW_HELD_OUT) & (set(SHAPED_ON) | set(SHAPED_ON_ATTENDED))


# ---- Held-out cases aren't near-copies of what the Pace Facts were shaped on (#174) ----

# The pace word each held-out case was written for: #160's five, and `rereading-a-row`, written again at timings of its
# own; None for the rest, too few gaps or no Chart Visit for one. A case added must be added here.
WRITTEN_FOR = {name: None for name in CASES if name not in SHAPED_ON} | {
    "reading-each-species-on-the-bars-steadily": "Steady",
    "reading-new-rows-on-the-heatmap-steadily": "Steady",
    "reading-the-bars-then-the-heatmap-steadily": "Steady",
    "rereading-a-row": "Steady",
    "hesitating-across-the-scatter": "Slow",
    "slowing-on-the-heatmap": "Slowing",
    "rereading-squares-on-the-heatmap-slowly": "Slow",
    "sweeping-between-reads-on-the-bars": "Uneven",
}

# A near-copy gives the same pace word, its typical gap and typical Dwell each within this share of theirs: a judgement
# call (#174). `hesitating-across-the-scatter` is 26% off `hesitating-from-mark-to-mark`'s gap; a borderline case may
# need a human look.
NEAR = 0.25


def paces_in(text):
    """Each (pace word, typical gap, typical Dwell) in `text`, Pace Facts or a system message's few-shot examples, a
    block between blank lines at a time; blocks with no pace word left out."""
    paces = []
    for block in text.split("\n\n"):
        word = re.search(r"^Pace: (\w+)\.$", block, re.M)
        if word:
            gap, dwell = re.search(r"typically ([\d.]+) s, the longest [\d.]+ s; Dwells typically ([\d.]+) s\.",
                                   block).groups()
            paces.append((word.group(1), float(gap), float(dwell)))
    return paces


def near(ours, theirs):
    (word, gap, dwell), (their_word, their_gap, their_dwell) = ours, theirs
    return word == their_word and abs(gap - their_gap) <= NEAR * their_gap and \
        abs(dwell - their_dwell) <= NEAR * their_dwell


@pytest.fixture(scope="module")
def sent(model_server):
    """Each case's Pace Facts and system message, as the sidecar sends them through `/moment` with the Pace Facts on."""
    settings = ModelSettings(base_url=model_server.url, model="fake/vlm", give_pace_facts=True)
    facts = {}
    for name, case in CASES.items():
        model_server.script()
        model_server.answering = lambda body: Scripted("Nothing.")
        line = measure_sample(case, settings)
        facts[name] = (line["pace_facts"], model_server.requests[0]["messages"][0]["content"])
    model_server.script()
    return facts


def test_the_margin_is_25_percent_of_theirs_on_both_gap_and_dwell_and_a_different_pace_word_is_never_near():
    assert not near(("Slow", 2.6, 1.2), ("Slow", 3.5, 1))  # #160's borderline pair: 26% off in its gap
    assert near(("Slow", 2.7, 1.2), ("Slow", 3.5, 1))
    assert not near(("Slow", 3.5, 1.3), ("Slow", 3.5, 1))
    assert not near(("Steady", 3.5, 1), ("Slow", 3.5, 1))


def test_every_held_out_case_gives_the_pace_word_it_was_written_for(sent):
    """It confirms a case still matches its label after it's written again, not that the label is right."""
    assert set(WRITTEN_FOR) == set(CASES) - set(SHAPED_ON)
    assert {name: [word for word, _, _ in paces_in(sent[name][0])] for name in WRITTEN_FOR} == \
        {name: [word] if word else [] for name, word in WRITTEN_FOR.items()}


@pytest.mark.parametrize("name", [name for name, word in WRITTEN_FOR.items() if word])
def test_a_held_out_case_is_no_near_copy_of_a_shaped_on_case_or_a_paced_few_shot_example(sent, name):
    """By the numbers, not the text, which would pass 0.55 s gaps for 0.5 s ones. Against the system message sent for
    the case itself, as the examples are built on its Space."""
    facts, system = sent[name]
    shaped = {shaped: paces_in(sent[shaped][0]) for shaped in SHAPED_ON}
    examples = paces_in(system)
    assert all(len(paces) == 1 for paces in shaped.values()) and examples, "a pace word no longer read"
    theirs = [(who, pace) for who, paces in shaped.items() for pace in paces] + \
        [("paced example " + str(i), pace) for i, pace in enumerate(examples, 1)]

    [ours] = paces_in(facts)
    assert [(who, pace) for who, pace in theirs if near(ours, pace)] == [], ours


@pytest.mark.parametrize("name", NEW_HELD_OUT)
def test_a_new_held_out_case_is_no_near_copy_of_a_case_the_attended_examples_were_shaped_on_or_an_attended_example(
        sent, name):
    """#181, beside #174's check above: against the attended examples, built on the case's own Space."""
    facts, _ = sent[name]
    examples = paces_in(system_message(CASES[name].moment["space"], True, "attended"))
    assert len(examples) == 6, "a pace word no longer read"
    theirs = [(shaped, pace) for shaped in SHAPED_ON_ATTENDED for pace in paces_in(sent[shaped][0])] + \
        [("attended example " + str(i), pace) for i, pace in enumerate(examples, 1)]

    [ours] = paces_in(facts)
    assert [(who, pace) for who, pace in theirs if near(ours, pace)] == [], ours
