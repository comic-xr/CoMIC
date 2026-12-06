"""The offer eval: replays labelled Help-Needed Moments against a model server through the sidecar itself, under
`proactive`, so with its own prompt and checks, under each arm (ARMS), and measures, per arm, per case and per label,
how often an offer reached the User, how often the model stayed silent and how often a check stopped its offer, and
what each arm costs a moment in prompt tokens and model latency. An arm is a sidecar image set (IMAGE_SETS) and how
the eval prepares the session folder and the request before the moment is posted. Each case is measured under each
arm with the Pace Facts off, on, or both (OFFER_EVAL_PACE_FACTS), a model setting, not an arm, and under one or more
examples settings (OFFER_EVAL_EXAMPLES), and the reports name an arm's samples under each setting apart (arm_of).

A case's label is the answer its scripted behaviour calls for: `offer`, the User seems to need help, as in the few-shot
examples' exploration patterns; or `silent`, staying silent is right, as in the examples that offer nothing.

Samples are taken up to a set number at once (CONCURRENCY, OFFER_EVAL_CONCURRENCY), each in a sidecar and a session
folder of its own. Each sample is a line of `samples.jsonl`: its case, label, arm, image set, whether it was given the
Pace Facts, run and number within its run, the concurrency it was taken at, and its line of `triggers.jsonl` as the
sidecar wrote it. The report is drawn from those lines alone, and the labels beside them. It opens with #141's decision
rule on the Structure Fact, O against A and O-flip on the structure-aware offer rate, and its verdict, then #126's
decision rule against A and its verdict, the diagnosis of what D-obs and D-noise show, and #107's decision rule between
image sets and its verdict, each on the samples taken with the Pace Facts off, then #154's decision rule on the Pace
Facts, each arm with them on against itself with them off, and its verdict (decision_rule.py), sets each arm against A
on the cluster cases, with the carry rate, template-like foci and the case-level p of each difference, and gives
each arm's structure match on the minimal pairs (structure_match_by_arm) and its structure-aware offer rate on them,
with its rubric (structure_aware_by_arm), read by the graded labels beside the samples, written offline by a Claude
grader or a person, and by a keyword check, and `report.html`, beside it (report_html.py), gives each minimal pair side
by side and each case's results. The eval never calls a model to grade."""

import argparse
import copy
import csv
import json
import random
import re
import shutil
import struct
import sys
import tempfile
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache, partial
from itertools import islice
from pathlib import Path
from statistics import median
from typing import (Any, Callable, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple,
                    TypeVar, Union)

import httpx
from fastapi.testclient import TestClient

import sidecar.app
from sidecar.app import create_app
from sidecar.model import ModelSettings, unreachable
from sidecar.moment_prompt import (DIAGNOSTIC_SETTINGS, EXAMPLE_SETTINGS, IMAGE_SETS, OBSERVATION_ONLY, RULES,
                                   few_shot_examples, system_message)

from .decision_rule import (BASELINE, CASE_LEVEL_P, CHANCE, DIAGNOSIS, DIAGNOSIS_NOTE, EXTRA_IMAGE_SETS, LEADS_TO,
                            ORACLE, ORACLE_ARMS, ORACLE_FLIP, OTHER_CHART_CASES, POINTS, RULE, RULE_AGAINST_A,
                            RULE_AGAINST_A_NOTE, RULE_FACT, RULE_FACT_NOTE, RULE_NOTE, TEXT_ONLY, VERDICT_WORDS,
                            RULE_PACE, RULE_PACE_NOTE, SHAPED_ON, WITH_PACE_FACTS, PaceMeasures, decide_pace,
                            NEW_HELD_OUT, SHAPED_ON_ATTENDED, WITHIN, ATTENDED_PASSES, WORDING_NOT_TASKS, EXAMPLES_ARMS,
                            LEADS_TO_EXAMPLES, REPLICATED_OFFER, REPLICATED_SILENT, RULE_EXAMPLES, RULE_EXAMPLES_NOTE,
                            TASK_ON_ATTENDED_160, ExamplesMeasures, ExamplesVerdict, Replication, decide_examples,
                            fall_said, held_out_silent_said,
                            LEADS_TO_ABLATIONS, RULE_ABLATIONS, RULE_ABLATIONS_NOTE, CaseOutcomes, as_percent,
                            read_ablations,
                            FINDING_SETTINGS, LEADS_TO_FINDINGS, RULE_FINDINGS, RULE_FINDINGS_NOTE, FindingMeasures,
                            decide_findings,
                            AgainstA, Comparison, ExtraImages, FactMeasures, FactVerdict, Measures, Tally, Verdict,
                            decide, decide_against_a, decide_fact, diagnose, fact_comparisons, case_level_p,
                            in_points, judge_extra_images, judged, judged_against_a, not_covered, rate)
from .attention_pictures import with_attention_picture
from .eval_report import percent, share_of_samples
from .intent_match import (CLUSTER_RULES, SAID, STRUCTURES, identifies_cluster, names_every_field, structure_said,
                           template_like)
from .intent_match import AMONG, APART, NONE, OFFER_STRUCTURE_LABELS, RIGHT, WRONG, offer_structure_said
from .pointing_images import PNG_SIGNATURE, Canvas, write_png
from .reference_pictures import write_reference_pictures

# Each label a case may have, as the report orders them: an offer should reach the User, or nothing should.
LABELS = ("offer", "silent")

# The runs of each case under each arm, and the samples of each run, one moment at a time by default, as the Space
# makes them (CONCURRENCY): as many as the goal-wording comparison in ADR 0009 made, so a difference between arms can
# be told apart from one between runs.
RUNS = 3
SAMPLES = 10

# What each part of an image set (IMAGE_SETS) shows the model, as the report names image sets.
PART_WORDS = {
    "view": "View Capture",
    "faced": "the faced Chart's front and side",
    "recent_projections": "the other Charts' fronts",
    "recent_views": "the View Captures of their latest Chart Visits",
    "attention": "the Attention Picture",
}

# The cases, a folder each, as the PlayMode category OfferEvalCases writes them from the Iris Space.
CASES_FOLDER = Path(__file__).resolve().parent / "offer_eval_cases"
REPO = Path(__file__).resolve().parents[3]
# Where a live run writes its report and samples. Recordings aren't in git. The oracle's runs (#141) have a folder of
# their own, so #126's runs under arms, in offer-eval-arms, and #99's under image sets, in offer-eval and
# offer-eval-image-sets-2, stay as they are.
RESULTS_FOLDER = REPO / "Recordings" / "offer-eval-oracle"
# The labels of a run's cluster-case focus, written after it by whoever reads them against the Reference Regions,
# beside its samples.jsonl, a label a line (FocusLabel); the report gives the keyword check's agreement with them.
# Labels of the first run's intents, in intent-labels.jsonl, label a field the main measure no longer reads.
FOCUS_LABELS_FILE = "focus-labels.jsonl"
# The labels of a run's minimal pairs' Observations, what each says of where the Marks stand, beside its samples.jsonl
# too, a label a line (StructureLabel); the report gives the structure keyword check's agreement with them.
STRUCTURE_LABELS_FILE = "structure-labels.jsonl"
# The graded labels of a run's minimal pairs' offers against the structure-aware offer rate's rubric, beside its
# samples.jsonl too, a label a line (OfferStructureLabel), written offline by a Claude grader or a person: what #141's
# rule reads; the report gives the offer keyword check's agreement with them.
OFFER_STRUCTURE_LABELS_FILE = "offer-structure-labels.jsonl"
# The quality grades of a run's offers that reached the User, on every case, beside its samples.jsonl too, a line each
# (QualityLabel), written offline by a Claude grader or a person: the reports give the quality measures from them, and
# no rule reads them (#171).
QUALITY_LABELS_FILE = "quality-labels.jsonl"

HOW_TO_RUN = ("The offer eval calls the model server, so runs only when asked: start it (README, \"The model server\"), "
              "then, from the repo root, OFFER_EVAL=1 agent/.venv/Scripts/python -m pytest "
              "agent/sidecar/tests/test_offer_eval.py -k live -s")

# A line of samples.jsonl: {"case", "label", "arm", "image_set", "give_pace_facts", "examples", "run", "sample",
# "expected_fields", "mark_structure", "concurrency", "system_tokens", "line"}. A line written before arms has no "arm"
# (arm_of); one written before the oracle arms, no "mark_structure"; one written before #163, no "system_tokens"; one
# written before #179, no "examples", as it ran the `current` examples (examples_of).
Sample = Dict[str, Any]


@dataclass(frozen=True)
class Case:
    """A Help-Needed Moment to replay, by name, with its label, the behaviour that led to it, its request as Unity
    posted it, the folder holding the captures and Chart Projections it names, if any, and, on an `offer` case, the
    fields its intent should name; for a minimal pair's member, its pair and expected structure; and its Mark
    structure."""

    name: str
    label: str
    behaviour: str
    moment: Dict[str, Any]
    folder: Optional[Path] = None
    expected_fields: Tuple[str, ...] = ()
    # A minimal pair (#132) is two `offer` cases whose requests are the same text, but for their image files, on
    # Charts that differ only in where the Marks the User didn't read stand: in one, the Marks the sweep went over
    # stand `apart` from the rest; in the other, `among` them, its expected structure, decided offline by a fixed rule
    # from where its Marks stand and never posted. A pair's samples count in neither guardrail (of_existing_cases).
    pair: Optional[str] = None
    expected_structure: Optional[str] = None
    # Where the Marks of the rows the request names as Skims and Dwells on the faced Chart in the current Chart Visit
    # stand among the Chart's other Marks, `apart` or `among`, by the rule that decides a minimal pair's expected
    # structure, run by the case writer in Unity and never here (#143); None when the rule gives neither, no rows were
    # shown, or the case was written before it was recorded. Never posted unless an arm puts it in the request.
    mark_structure: Optional[str] = None


@dataclass(frozen=True)
class Outcomes:
    """What some samples came to: each sample's line of `triggers.jsonl`, as the sidecar wrote it."""

    lines: List[Dict[str, Any]]

    @property
    def samples(self) -> int:
        return len(self.lines)

    @property
    def offered(self) -> int:
        """Samples whose offer passed every check, so would reach the User."""
        return sum(line["card"] is not None for line in self.lines)

    @property
    def silent(self) -> int:
        """Samples where the model stayed silent."""
        return sum(line["reason"] == "model_silent" for line in self.lines)

    @property
    def stopped(self) -> Counter:
        """Samples whose offer a check stopped, by the check's reason: the model offered, but the User would see
        nothing."""
        return Counter(line["reason"] for line in self.lines if line["card"] is None and line["checks"])

    @property
    def no_answer(self) -> Counter:
        """Samples with no judgement to read, by reason: there was no Observation, the judgement's call failed or timed
        out, or its answer was cut short or not in the response form."""
        return Counter(line["reason"] for line in self.lines
                       if line["card"] is None and not line["checks"] and line["reason"] != "model_silent")


def load_cases(folder: Path) -> List[Case]:
    """The cases in `folder`, one folder each, by name: its `case.json`, with its label and behaviour, its
    `moment.json`, the moment's request as Unity posted it, and the captures and Chart Projections that names; on an
    `offer` case, `case.json`'s `expected_fields`; on a minimal pair's member, its `pair` and `expected_structure`; and
    its `mark_structure`, None when absent."""
    cases = []
    for case_folder in sorted(p for p in folder.iterdir() if p.is_dir()):
        about = json.loads((case_folder / "case.json").read_text(encoding="utf-8"))
        moment = json.loads((case_folder / "moment.json").read_text(encoding="utf-8"))
        cases.append(Case(case_folder.name, about["label"], about["behaviour"], moment, case_folder,
                          tuple(about.get("expected_fields", ())), about.get("pair"), about.get("expected_structure"),
                          about.get("mark_structure")))
    return cases


# A JSON string in a request's text naming an image file, a JPEG or a PNG.
IMAGE_FILE = re.compile(r'"[^"]*\.(?:jpg|png)"')


def image_files_set_aside(request: str) -> str:
    """A request's text with every image file it names emptied, so two requests that differ only in their images'
    files are the same text, as a minimal pair's two members' requests must be (#132)."""
    return IMAGE_FILE.sub('""', request)


# ---- Arms ----

# How an arm prepares a case's moment: given the case and the session folder holding a copy of its folder, it may
# write files into that folder, never into the case's own, and gives the request to post, a copy of the case's moment
# with any change the arm makes, such as captures pointed at the files it wrote.
Prepare = Callable[[Case, Path], Dict[str, Any]]


def as_it_is(case: Case, folder: Path) -> Dict[str, Any]:
    """The case's moment as Unity posted it, in the session folder as the case's folder holds it."""
    return case.moment


@dataclass(frozen=True)
class Arm:
    """What the eval runs a case under: by name, the sidecar's image set, what that shows the model, in words, and how
    the session folder and the request to post are prepared before the moment is posted."""

    name: str
    image_set: str
    shown: str
    prepare: Prepare = as_it_is


def measure_sample(case: Case, model: ModelSettings, prepare: Prepare = as_it_is) -> Dict[str, Any]:
    """Posts the case's moment once, as `prepare` gives it, to a `proactive` sidecar of its own calling `model`, in a
    session folder of its own holding a copy of the case's captures and Chart Projections, which `prepare` may add to,
    and gives the sample's line of `triggers.jsonl`, read back from that folder, so no other sample's line can be
    taken for it. The case's own folder is never written to. The sidecar's health check asks the model server for
    its models, unless measure_arms has already asked once for the whole run (model_server_answered)."""
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "session"
        if case.folder is not None:
            shutil.copytree(case.folder, folder)
        else:
            folder.mkdir()
        request = prepare(case, folder)
        client = TestClient(create_app(model))
        health = client.post("/health", json={"session_folder": str(folder), "condition": "proactive"})
        assert health.status_code == 200, health.text
        response = client.post("/moment", json=request)
        assert response.status_code == 200, response.text
        [line] = (folder / "triggers.jsonl").read_text(encoding="utf-8").splitlines()
        return json.loads(line)


def measure(case: Case, model: ModelSettings, samples: int,
            each: Callable[[Dict[str, Any]], None] = lambda line: None, prepare: Prepare = as_it_is) -> Outcomes:
    """Takes `samples` samples of the case's moment, one at a time, each as measure_sample takes it, handing `each`
    each sample's line of `triggers.jsonl` as soon as the sidecar has written it."""
    lines = []
    for _ in range(samples):
        lines.append(measure_sample(case, model, prepare))
        each(lines[-1])
    return Outcomes(lines)


def images_shown(image_set: str) -> str:
    """The images `image_set` shows the model, in words, and to which call when only the Observation's sees them."""
    shown = " + ".join(PART_WORDS[part] for part in IMAGE_SETS[image_set]) or "none (text only)"
    return shown + (", to the Observation only" if image_set in OBSERVATION_ONLY else "")


def pixel_size(path: Path) -> Tuple[int, int]:
    """The width and height in pixels of the PNG or JPEG at `path`, from its header, or from a JPEG's frame header."""
    data = path.read_bytes()
    if data.startswith(PNG_SIGNATURE):
        return struct.unpack(">II", data[16:24])
    at = 2
    while data.startswith(b"\xff\xd8") and at + 4 <= len(data) and data[at] == 0xFF:
        marker, length = data[at + 1], struct.unpack(">H", data[at + 2:at + 4])[0]
        # A frame header, SOF0 to SOF15 but for DHT, JPG and DAC, gives the height then the width.
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5:at + 9])
            return width, height
        at += 2 + length
    raise ValueError(str(path) + " is neither a PNG nor a JPEG with a frame header, so its size can't be read.")


# The colour of D-noise's images: mid grey, the same in every pixel.
NOISE_GREY = (128, 128, 128)
NOISE_FOLDER = "grey"


def grey_images(case: Case, folder: Path) -> Dict[str, Any]:
    """D-noise's preparation: the case's moment with its View Capture and each of the faced Chart's Chart Projections,
    the images D shows, replaced by a PNG of the same pixel size that is uniform grey, written in the session folder
    under NOISE_FOLDER. An image the case has none of stays as it is, so is labelled missing as under D."""
    request = copy.deepcopy(case.moment)
    captures = request["captures"]

    def grey(file: Optional[str]) -> Optional[str]:
        """The grey PNG written in place of the image `file` names, the same pixel size, as the request names it;
        `file` as it is when there's no such image."""
        if file is None or not (folder / file).is_file():
            return file
        noise = (Path(NOISE_FOLDER) / file).with_suffix(".png").as_posix()
        write_png(folder / noise, Canvas.filled(*pixel_size(folder / file), NOISE_GREY))
        return noise

    captures["view"] = grey(captures["view"])
    for projection in captures["projections"]:
        projection["file"] = grey(projection["file"])
    return request


def attention_picture(case: Case, folder: Path) -> Dict[str, Any]:
    """H's preparation: the case's moment naming its Attention Picture, drawn into the session folder from the case's
    Marks, the Marks of the rows the request names as Skims or Dwells on the faced Chart in the current Chart Visit
    drawn in red and the rest as drawn (attention_pictures.py)."""
    return with_attention_picture(case.moment, folder, highlight=True)


def plain_front(case: Case, folder: Path) -> Dict[str, Any]:
    """H0's preparation: as H's, but with no Mark drawn in red, so the picture is the faced Chart's
    plain front Chart Projection, and the request says it highlights nothing, so the model is told it's that Chart's
    front Chart Projection: H0 differs from H in the highlight and its label."""
    return with_attention_picture(case.moment, folder, highlight=False)


# Each Mark structure's opposite, as O-flip states it.
FLIPPED = {APART: AMONG, AMONG: APART}

# The oracle arms (#146): image set A, text only, with the Structure Fact stating the case's true Mark structure, under
# ORACLE, or its opposite, under ORACLE_FLIP. They're the one deliberate exception to nothing of a case but its request
# reaching the model: each adds the Mark structure the case writer recorded, and nothing else, to the posted request,
# as H adds the Attention Picture; the sidecar never decides a structure itself. Their names, ORACLE, ORACLE_FLIP and
# ORACLE_ARMS, are decision_rule.py's, as #141's rule judges them.


def with_mark_structure(case: Case, structure: Optional[str]) -> Dict[str, Any]:
    """The case's moment with `structure` as its Mark structure; as it is when `structure` is None, so a case the case
    writer recorded none for runs as under A."""
    if structure is None:
        return case.moment
    return dict(case.moment, mark_structure=structure)


def with_recorded_structure(case: Case, folder: Path) -> Dict[str, Any]:
    """O's preparation: the case's moment with the Mark structure the case writer recorded for it, if any."""
    return with_mark_structure(case, case.mark_structure)


def with_flipped_structure(case: Case, folder: Path) -> Dict[str, Any]:
    """O-flip's preparation: the case's moment with the opposite of the Mark structure the case writer recorded for it,
    if any."""
    return with_mark_structure(case, FLIPPED.get(case.mark_structure))


# The image sets whose arms draw what they show, so aren't run on the case's folder as it is: no case's request names
# an Attention Picture, so image set H is run by the arms H0 and H, each drawing its own.
DRAWN = ("H",)

# The arms the eval can run, in the order the reports give them: each of the sidecar's image sets as it runs it, on
# the case's folder as it is, A to F and D-obs, D's images shown to the Observation only (#127); D-noise, D with every
# image it shows a uniform grey image, the noise control of #126's research note, section 3.2; and H0 and H, image set
# H's Attention Picture shown to the Observation only, the plain front Chart Projection, labelled as that, under H0 and
# the Marks the User's tooltip showed bright under H (#130), the research note's section 3.1.
ARMS: Dict[str, Arm] = {arm.name: arm for arm in [
    *[Arm(name, name, images_shown(name)) for name in IMAGE_SETS if name not in DRAWN],
    Arm("D-noise", "D", "D's layout and labels, each image a uniform grey image of its size", grey_images),
    Arm("H0", "H", "the faced Chart's front Chart Projection, plain, to the Observation only", plain_front),
    Arm("H", "H", images_shown("H"), attention_picture),
    Arm(ORACLE, "A", images_shown("A") + ", with the Structure Fact stating the case's Mark structure",
        with_recorded_structure),
    Arm(ORACLE_FLIP, "A", images_shown("A") + ", with the Structure Fact stating the opposite of the case's Mark "
        "structure", with_flipped_structure),
]}
# The arms a run measures unless told otherwise: those of the oracle's spec (#141), A, text only, rerun beside O and
# O-flip. The Attention Picture's spec (#126) ran A, D, D-obs, D-noise, H0 and H.
SPEC_ARMS = ("A", ORACLE, ORACLE_FLIP)


def runnable(names: Sequence[str]) -> List[Arm]:
    """The arms named, in the order given. An arm there isn't stops the run before any call, saying which there
    are."""
    unknown = [name for name in names if name not in ARMS]
    if unknown:
        raise ValueError("No arm " + ", ".join(unknown) + "; there are " + ", ".join(ARMS) + ".")
    return [ARMS[name] for name in names]


# How many samples the eval keeps in flight at once unless told otherwise: one, so each moment's calls are the model
# server's only ones, as the Space makes them.
CONCURRENCY = 1


class Queued(NamedTuple):
    """A sample as queued, before it's taken: the arm and case it's measured under, its run and its number within its
    run, whether the Pace Facts are given and its examples setting, fixed then, whenever it finishes."""

    arm: Arm
    case: Case
    run: int
    sample: int
    give_pace_facts: bool = False
    examples: str = "current"


def queued(cases: Sequence[Case], arms: Sequence[Arm], runs: int, samples: int,
           give_pace_facts: Sequence[bool] = (False,), examples: Sequence[str] = ("current",)) -> List[Queued]:
    """Every sample the eval takes, in the order they're started: run by run, so a run is done before the next starts,
    and in a run sample number by sample number, each case under each arm with each of `give_pace_facts` and each
    examples setting in `examples`, so however many are in flight at once are spread across the arms, cases and
    settings, and load or drift in the model server falls on every arm and setting alike."""
    return [Queued(arm, case, run, number, given, setting) for run in range(1, runs + 1)
            for number in range(1, samples + 1) for case in cases for arm in arms for given in give_pace_facts
            for setting in examples]


def sample_of(taken: Queued, line: Dict[str, Any], concurrency: int, system_tokens: Optional[int] = None) -> Sample:
    """A sample's line of `samples.jsonl`: what it was queued as, whether it was given the Pace Facts and its examples
    setting among it, its case's label and expected fields, the Mark structure its request was given, as the sidecar
    logged it, None when none (#146), and, for a minimal pair's member, its pair and expected structure, the
    concurrency it was taken at, the tokens its system message adds to each call's prompt, by the model server's
    tokenizer (#163), and its line of `triggers.jsonl`."""
    sample = {"case": taken.case.name, "label": taken.case.label, "arm": taken.arm.name,
              "image_set": taken.arm.image_set, "give_pace_facts": taken.give_pace_facts,
              "examples": taken.examples, "run": taken.run,
              "sample": taken.sample,
              "expected_fields": list(taken.case.expected_fields), "mark_structure": line.get("mark_structure"),
              "concurrency": concurrency, "system_tokens": system_tokens, "line": line}
    if taken.case.pair is not None:
        sample.update(pair=taken.case.pair, expected_structure=taken.case.expected_structure)
    return sample


def system_tokens(model: ModelSettings, system: str) -> Optional[int]:
    """The tokens `system`, as the system message, adds to a prompt, its chat template's wrapping included, by the
    model server's tokenizer, which vLLM serves at its root, beside /v1 (#163): those of a prompt of it and a User
    message, less those of that User message alone, as the template refuses a system message alone. None when the
    server can't count them, as the count only splits the prompt tokens in the report."""
    url = model.base_url.rstrip("/").removesuffix("/v1") + "/tokenize"
    user = {"role": "user", "content": "."}
    counts = []
    try:
        with httpx.Client(timeout=model.timeout_seconds) as client:
            for messages in ([{"role": "system", "content": system}, user], [user]):
                reply = client.post(url, json={"model": model.model, "messages": messages})
                reply.raise_for_status()
                counts.append(int(reply.json()["count"]))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    return counts[0] - counts[1]


@contextmanager
def model_server_answered(model: ModelSettings) -> Iterator[None]:
    """Asks the model server `model` calls for its models once, as the sidecar's health check does, stopping the run
    before any sample with the health check's own words when it doesn't answer; then, until the run ends, however it
    ends, each sample's sidecar takes that answer for its own health check's, rather than asking again, which cost
    every sample a call of its own. Each sample still has its own sidecar and session folder. Should sidecar.app no
    longer have the `unreachable` this stands in for, the run stops before asking, so the stand-in can't silently
    stand in for nothing."""
    if not hasattr(sidecar.app, "unreachable"):
        raise RuntimeError("sidecar.app has no `unreachable` for the run to stand in for, so each sample's health check "
                           "would ask the model server again: stand in for what app.py's health check now calls.")
    why_not = unreachable(model)
    if why_not is not None:
        raise RuntimeError(why_not)
    asking = sidecar.app.unreachable
    sidecar.app.unreachable = lambda settings: None
    try:
        yield
    finally:
        sidecar.app.unreachable = asking


def measure_arms(cases: Sequence[Case], model: ModelSettings, arms: Sequence[str], runs: int, samples: int,
                 samples_file: Optional[Path] = None, concurrency: int = CONCURRENCY,
                 give_pace_facts: Sequence[bool] = (False,), examples: Sequence[str] = ("current",)) -> List[Sample]:
    """Measures every case under every arm named in `arms` (ARMS) with each Pace Facts setting in `give_pace_facts` and
    each examples setting in `examples`, `runs` times, `samples` samples each, with `model` but for its image set,
    which is the arm's, and whether it gives the Pace Facts and which examples, which are the settings'. Every sample
    is queued up front (queued), and up to `concurrency` are in flight at once, each in a sidecar and a session folder
    of its own (measure_sample). Each sample comes as its line of `samples.jsonl` (sample_of), so a saved run can be
    scored without its cases, in the order queued; with
    `samples_file`, each is also added to that file, started afresh, as soon as it's measured, in the order they
    finish, so a run cut short keeps the samples it took. A sample that fails stops the run: no other is started, and
    those in flight are kept as they finish. An arm the sidecar can't run stops it before any call, and a model server
    that doesn't answer, asked once for the whole run (model_server_answered), before any sample. Each system message
    the run sends is counted once, before any sample, by the server's tokenizer, if it has one (system_tokens)."""
    measuring = runnable(arms)
    if concurrency < 1:
        raise ValueError("The concurrency is " + str(concurrency) + "; it's at least 1.")
    queue = queued(cases, measuring, runs, samples, give_pace_facts, examples)
    with model_server_answered(model):
        # The system message depends only on the Space and the settings, so is the same for every arm. A moment with no
        # Space, which the sidecar refuses, has none to count.
        systems = {(case.name, given, setting): system_message(case.moment["space"], given, setting)
                   for case in cases if "space" in case.moment for given in give_pace_facts for setting in examples}
        counted = {system: system_tokens(model, system) for system in set(systems.values())}
        if samples_file is not None:
            samples_file.write_text("", encoding="utf-8")

        def keep(at: int, line: Dict[str, Any]) -> Sample:
            taken = queue[at]
            sample = sample_of(taken, line, concurrency,
                               counted.get(systems.get((taken.case.name, taken.give_pace_facts, taken.examples))))
            add_line(samples_file, sample)
            return sample

        return taken_at_once([partial(measure_sample, taken.case,
                                      replace(model, image_set=taken.arm.image_set,
                                              give_pace_facts=taken.give_pace_facts, examples=taken.examples),
                                      taken.arm.prepare) for taken in queue], concurrency, keep)


Done = TypeVar("Done")
Kept = TypeVar("Kept")


def taken_at_once(jobs: Sequence[Callable[[], Done]], concurrency: int, keep: Callable[[int, Done], Kept]) -> List[Kept]:
    """Runs `jobs`, started in order, up to `concurrency` at once, handing `keep` each one's result with its place as
    soon as it's done, and gives what `keep` made of each, in the order of `jobs`. A job that fails stops the run: no
    other is started, those in flight are kept as they finish, and then its error is raised."""
    kept: Dict[int, Kept] = {}
    failure: Optional[BaseException] = None
    waiting = iter(enumerate(jobs))
    in_flight: Dict[Future, int] = {}
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        def start_next() -> None:
            for at, job in islice(waiting, 1):
                in_flight[pool.submit(job)] = at

        for _ in range(concurrency):
            start_next()
        while in_flight:
            done, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in done:
                at = in_flight.pop(future)
                if future.exception() is not None:
                    failure = failure or future.exception()
                    continue
                kept[at] = keep(at, future.result())
                if failure is None:
                    start_next()
    if failure is not None:
        raise failure
    return [kept[at] for at in sorted(kept)]


def add_line(file: Optional[Path], line: Dict[str, Any]) -> None:
    """Adds `line` to the JSON Lines `file`, if there's one, so a run cut short keeps what it took."""
    if file is not None:
        with file.open("a", encoding="utf-8") as opened:
            opened.write(json.dumps(line) + "\n")


# ---- The report ----

def grouped(samples: Sequence[Sample], key: str) -> Dict[Any, List[Sample]]:
    """`samples` by their `key`, in the order each value first comes."""
    groups: Dict[Any, List[Sample]] = {}
    for sample in samples:
        groups.setdefault(sample[key], []).append(sample)
    return groups


def outcomes_of(samples: Sequence[Sample]) -> Outcomes:
    """What `samples` came to, from their lines of `triggers.jsonl`."""
    return Outcomes([sample["line"] for sample in samples])


def share(tally: Tally) -> str:
    """A tally as the report states it, or none when there was nothing to score."""
    return share_of_samples(*tally) if tally.samples else "none"


def shared(measure: Callable[[Sequence[Sample]], Tally]) -> Callable[[Sequence[Sample]], str]:
    """`measure` as the report states it."""
    return lambda samples: share(measure(samples))


def cluster_match(samples: Sequence[Sample], field: str) -> Tally:
    """Of the samples of the cluster cases (intent_match.CLUSTER_RULES), those whose judgement's `field`, `focus` or
    `intent`, identifies the Reference Region, the Marks the User swept over, whether or not an offer reached the User.
    A sample with no judgement has neither, so identifies none."""
    scored = [sample for sample in samples if sample["case"] in CLUSTER_RULES]
    return Tally(sum(identifies_cluster(s["case"], s["line"].get(field)) for s in scored), len(scored))


def cluster_focus_match(samples: Sequence[Sample]) -> Tally:
    """The decision rule's main measure: cluster_match on the model's Inferred Focus, its `focus`."""
    return cluster_match(samples, "focus")


def cluster_intent_match(samples: Sequence[Sample]) -> Tally:
    """cluster_match on the model's Inferred Intent, its `intent`: the main measure of the first run, reported for
    reference since the measure moved to `focus`, and deciding nothing."""
    return cluster_match(samples, "intent")


def observation(line: Dict[str, Any]) -> Optional[str]:
    """The Observation a sample's judgement was given: none when there was no Observation, even if its call was cut
    short after some text, which the judgement never saw."""
    return None if line.get("reason") == "no_observation" else line.get("observation")


def cluster_observation_match(samples: Sequence[Sample]) -> Tally:
    """Of the samples of the cluster cases, those whose Observation, what the model said the User did before it judged,
    identifies the Reference Region, by cluster_match's rules: reported for reference, to tell a miss in the seeing
    from one in carrying what was seen into `focus`, and deciding nothing. A sample with no Observation names none."""
    scored = [sample for sample in samples if sample["case"] in CLUSTER_RULES]
    return Tally(sum(identifies_cluster(s["case"], observation(s["line"])) for s in scored), len(scored))


def observed(samples: Sequence[Sample]) -> int:
    """How many of `samples` had the Observation on: those whose line logs the Observation's call."""
    return sum(s["line"].get("observation_call") is not None for s in samples)


OBSERVATION_OFF = "n/a, the Observation was off"


def observation_off(samples: Sequence[Sample]) -> bool:
    """Whether the Observation was off in every sample of the cluster cases in `samples`, there being some."""
    scored = [sample for sample in samples if sample["case"] in CLUSTER_RULES]
    return bool(scored) and not observed(scored)


def cluster_observation_match_said(samples: Sequence[Sample]) -> str:
    """cluster_observation_match as the reports state it; not applicable where the Observation was off in every sample
    it scores, so a run without it, a pilot's control arm, is never read as a model that never named the Reference
    Region."""
    return OBSERVATION_OFF if observation_off(samples) else share(cluster_observation_match(samples))


def carry_rate(samples: Sequence[Sample]) -> Tally:
    """Of the samples of the cluster cases whose Observation identifies the Reference Region, those whose `focus`
    kept it, by cluster_match's rules: whether the judgement carries into `focus` the group the Observation named, a
    loss in the carrying told apart from one in the seeing. It decides nothing."""
    named = [s for s in samples if s["case"] in CLUSTER_RULES and identifies_cluster(s["case"], observation(s["line"]))]
    return Tally(sum(identifies_cluster(s["case"], s["line"].get("focus")) for s in named), len(named))


def template_like_foci(samples: Sequence[Sample]) -> Tally:
    """Of the samples of the cluster cases, those whose `focus` falls back on a few-shot example's wording with no
    values (intent_match.TEMPLATE_FOCI). A sample with no judgement has no focus, so falls back on none. It decides
    nothing."""
    scored = [sample for sample in samples if sample["case"] in CLUSTER_RULES]
    return Tally(sum(template_like(s["line"].get("focus")) for s in scored), len(scored))


# What structure match reads of a sample's line: its Observation, the main measure, or its judgement's `focus`, for
# reference.
STRUCTURE_READS: Dict[str, Callable[[Dict[str, Any]], Optional[str]]] = {
    "observation": observation, "focus": lambda line: line.get("focus")}


def structure_match(samples: Sequence[Sample], on: str = "observation") -> Tally:
    """Of the minimal pairs' samples, those whose Observation, or, `on` "focus", whose `focus`, says correctly whether
    the Marks the sweep went over stand apart from the rest or among them, their member's expected structure, by the
    keyword check (intent_match.structure_said): #126's main measure on the Observation, and for reference on `focus`,
    to show whether what the Observation saw carries into the judgement. A text saying both, or neither, fails, and a
    sample with no Observation, or no judgement, says none."""
    read = STRUCTURE_READS[on]
    scored = of_minimal_pairs(samples)
    return Tally(sum(structure_said(read(s["line"])) == s["expected_structure"] for s in scored), len(scored))


def structure_match_by_arm(samples: Sequence[Sample], on: str = "observation") -> Dict[str, Tally]:
    """structure_match per arm, in the order of `by_arm`, on the Observation or, `on` "focus", on `focus`: what a
    decision rule on structure match reads."""
    return {arm: structure_match(of_arm, on) for arm, of_arm in by_arm(samples).items()}


# The cluster measures, in the order the reports give them, each with its heading and how the reports state it:
# cluster focus match, the decision rule's main measure, then cluster intent match and cluster Observation match, for
# reference.
CLUSTER_MEASURES: List[Tuple[str, Callable[[Sequence[Sample]], str]]] = [
    ("Cluster focus match", shared(cluster_focus_match)),
    ("Cluster intent match, for reference", shared(cluster_intent_match)),
    ("Cluster Observation match, for reference", cluster_observation_match_said),
]

Measured = TypeVar("Measured")


def by_cluster_case(samples: Sequence[Sample],
                    measure_of: Callable[[Sequence[Sample]], Measured]) -> Dict[str, Measured]:
    """A cluster measure, `measure_of`, such as cluster_focus_match, over each cluster case's own samples, for the
    cluster cases `samples` has."""
    return {case: measure_of(of_case) for case, of_case in grouped(samples, "case").items() if case in CLUSTER_RULES}


def column_name_match(samples: Sequence[Sample]) -> Tally:
    """Of the samples labelled `offer` whose case expects fields, those whose intent names every one of them. It's
    reported for reference, and decides nothing."""
    scored = [sample for sample in samples if sample["label"] == "offer" and sample.get("expected_fields")]
    return Tally(sum(names_every_field(s["line"].get("intent"), s["expected_fields"]) for s in scored), len(scored))


def column_name_match_by_case(samples: Sequence[Sample]) -> Dict[str, Tally]:
    """column_name_match per case it scores, for those `samples` has."""
    tallies = {case: column_name_match(of_case) for case, of_case in grouped(samples, "case").items()}
    return {case: tally for case, tally in tallies.items() if tally.samples}


def offers_reached(samples: Sequence[Sample]) -> Tally:
    """Of `samples`, those whose offer reached the User."""
    return Tally(outcomes_of(samples).offered, len(samples))


def labelled(samples: Sequence[Sample], label: str) -> List[Sample]:
    return [sample for sample in samples if sample["label"] == label]


def of_existing_cases(samples: Sequence[Sample]) -> List[Sample]:
    """Those of `samples` of no minimal pair: the samples the guardrails, the offer rates on `offer` and `silent`
    cases, are computed on, so they stay comparable with #99's and a pair never changes what `offer` and `silent`
    mean (#132)."""
    return [sample for sample in samples if sample.get("pair") is None]


def of_minimal_pairs(samples: Sequence[Sample]) -> List[Sample]:
    """Those of `samples` of a minimal pair's member: the samples structure match scores, and the guardrails leave
    out (of_existing_cases)."""
    return [sample for sample in samples if sample.get("pair") is not None]


def measures_by_arm(samples: Sequence[Sample]) -> Dict[str, Measures]:
    """What the decision rule reads of each arm's samples, in the order of `by_arm`: its main measure, and its offer
    rates on the samples labelled `offer` and on those labelled `silent`, minimal pairs' left out. The rule judges only
    the arms it was fixed for (decision_rule.judged); the others' measures are given beside theirs."""
    return {arm: Measures(cluster_focus_match(of_arm),
                          *[offers_reached(labelled(of_existing_cases(of_arm), label)) for label in LABELS])
            for arm, of_arm in by_arm(samples).items()}


def image_set_verdict(samples: Sequence[Sample]) -> Verdict:
    """The decision rule's verdict on the image sets `samples` measured (decision_rule.py)."""
    return decide(measures_by_arm(samples))


def on_other_chart_cases(samples: Sequence[Sample]) -> List[Sample]:
    return [sample for sample in samples if sample["case"] in OTHER_CHART_CASES]


def where_labelled(samples: Sequence[Sample], label: str) -> str:
    """Where the samples labelled `label` are, in words: on the cases with that label."""
    return "on " + " and ".join("`" + case + "`" for case, of_case in grouped(samples, "case").items()
                                if of_case[0]["label"] == label)


def extra_images_verdict(samples: Sequence[Sample]) -> Dict[str, ExtraImages]:
    """Whether E and F, those `samples` measured, earn their extra images over D on the cases where they send more
    (decision_rule.py); nothing if those cases or D weren't measured."""
    on_cases = on_other_chart_cases(samples)
    return judge_extra_images(measures_by_arm(on_cases), where_labelled(on_cases, "offer"),
                              where_labelled(on_cases, "silent"))


def listed(names: Sequence[str]) -> str:
    """Names as a list in words: C; C and D; C, D and E."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def verdict_said(measured: Dict[str, Measures]) -> List[str]:
    """The decision rule's verdict on the image sets `measured` in words, a paragraph each: which wins and why, or why
    none does; and which were ruled out, and why. Each is Markdown text, with names in backticks, for either report."""
    decided = decide(measured)
    if decided.winner is None:
        why = ("No verdict: the guardrails hold each image set against " + BASELINE + ", which wasn't measured."
               if BASELINE not in measured else "No verdict: no cluster case was measured, so there's no main measure.")
    elif len(decided.tied) == 1:
        why = ("Verdict: " + decided.winner + ". Its cluster focus match, " + share(measured[decided.winner].main) +
               ", is the best of the image sets not ruled out, and no other is within " + str(POINTS) +
               " points of it.")
    else:
        best = max(decided.tied, key=lambda name: rate(measured[name].main))
        why = ("Verdict: " + decided.winner + ". The best cluster focus match of the image sets not ruled out is " +
               best + "'s, " + share(measured[best].main) + "; " + listed(decided.tied) + " are within " +
               str(POINTS) + " points of it, a tie won by " + decided.winner + ", which sends " +
               ("fewer" if len(decided.tied) == 2 else "the fewest") + " images.")
    paragraphs = [why]
    unjudged = [name for name in measured if not judged(name)]
    if unjudged:
        paragraphs.append(listed(unjudged) + (" isn't" if len(unjudged) == 1 else " aren't") + " judged: the decision "
                          "rule was fixed for A to F before " + ("it was" if len(unjudged) == 1 else "they were") +
                          " added. " + ("Its" if len(unjudged) == 1 else "Their") + " measures are given beside "
                          "theirs.")
    if decided.ruled_out:
        paragraphs.append("Ruled out: " + "; ".join(name + ", as " + " and ".join(why)
                                                    for name, why in decided.ruled_out.items()) + ".")
    return paragraphs


def extra_images_said(samples: Sequence[Sample]) -> List[str]:
    """Whether E and F earn their extra images where they send more, in words: a paragraph, then an item each."""
    cases = " and ".join("`" + case + "`" for case in OTHER_CHART_CASES)
    judged = extra_images_verdict(samples)
    if not judged:
        return [" and ".join(EXTRA_IMAGE_SETS) + " aren't judged: this run didn't measure " + BASELINE + " and either "
                "of them on " + " or ".join("`" + case + "`" for case in OTHER_CHART_CASES) + "."]
    items = []
    for name, of_set in judged.items():
        if of_set.earns:
            items.append("- " + name + " earns its extra images there: " + " and ".join(of_set.better) + ".")
        elif of_set.ruled_out:
            items.append("- " + name + " doesn't earn its extra images there: it's ruled out, as " +
                         " and ".join(of_set.ruled_out) + ".")
        else:
            items.append("- " + name + " doesn't earn its extra images there: it's within " + str(POINTS) +
                         " points of " + BASELINE + " on both, a tie " + BASELINE + " wins with fewer images.")
    return ["On " + cases + ", the only cases where " + " and ".join(EXTRA_IMAGE_SETS) + " send more than " +
            BASELINE + ":", "\n".join(items)]


def rule_and_verdict(samples: Sequence[Sample]) -> List[str]:
    """#107's decision rule between image sets, numbered, and its verdict on `samples`, as Markdown."""
    lines = ["## The decision rule between image sets (#107)", ""]
    lines += [str(number) + ". " + step for number, step in enumerate(RULE, start=1)] + ["", RULE_NOTE, ""]
    lines += ["## The verdict between image sets", ""]
    for paragraph in verdict_said(measures_by_arm(samples)) + extra_images_said(samples):
        lines += [paragraph, ""]
    return lines


# ---- #126's decision rule against A, and the diagnosis ----

def measures_against_a(samples: Sequence[Sample]) -> Dict[str, AgainstA]:
    """What #126's rule reads of each arm's samples, in the order of `by_arm`: its structure match on the minimal
    pairs, on the Observation; its cluster focus match; its offer rates on the samples labelled `offer` and on those
    labelled `silent`, minimal pairs' left out; and its median prompt tokens per moment, over all its samples."""
    return {arm: AgainstA(structure_match(of_arm), cluster_focus_match(of_arm),
                          *[offers_reached(labelled(of_existing_cases(of_arm), label)) for label in LABELS],
                          prompt_tokens_per_moment(of_arm))
            for arm, of_arm in by_arm(samples).items()}


def verdict_against_a(samples: Sequence[Sample]) -> Verdict:
    """#126's verdict on the arms `samples` measured (decision_rule.decide_against_a)."""
    return decide_against_a(measures_against_a(samples))


def tokens_said(arm: str, measured: Dict[str, AgainstA]) -> str:
    """An arm's median prompt tokens per moment in words, with how many that is above A's when A has one."""
    tokens, of_a = measured[arm].prompt_tokens, measured[TEXT_ONLY].prompt_tokens
    if tokens is None:
        return "no moment with every call answered"
    return ("a median of " + format(tokens, ",.0f") + " prompt tokens per moment" +
            ("" if of_a is None else ", " + format(tokens - of_a, ",.0f") + " above " + TEXT_ONLY + "'s"))


def not_covered_under(missing: Mapping[str, Tuple[str, ...]]) -> str:
    """What a run didn't cover, by arm, `missing`, in words: each set of conditions, under the arms that scored nothing
    of it, the arms that missed the same conditions named together."""
    arms_missing: Dict[Tuple[str, ...], List[str]] = {}
    for name, conditions in missing.items():
        arms_missing.setdefault(conditions, []).append(name)
    return "; ".join(listed(conditions) + " under " + listed(arms) for conditions, arms in arms_missing.items())


def verdict_against_a_said(measured: Dict[str, AgainstA]) -> List[str]:
    """#126's verdict on the arms `measured`, in words, a paragraph each: which arm beats A and why, A when none does,
    or why there's no verdict; then each arm that doesn't beat A, an item each, with why. Each is Markdown text, for
    either report."""
    decided = decide_against_a(measured)
    unjudged = [name for name in measured if not judged_against_a(name)]
    measured = {name: of_arm for name, of_arm in measured.items() if judged_against_a(name)}
    unjudged_said = ([listed(unjudged) + (" isn't" if len(unjudged) == 1 else " aren't") + " judged: #126's rule was "
                      "fixed for the image arms before " + ("it was" if len(unjudged) == 1 else "they were") +
                      " added. #141's rule, above, judges " + ("it" if len(unjudged) == 1 else "them") + "."]
                     if unjudged else [])
    of_a = measured.get(TEXT_ONLY)
    if decided.winner is None:
        if of_a is None:
            return ["No verdict: every arm is held against " + TEXT_ONLY + ", which wasn't measured."] + unjudged_said
        if len(measured) == 1:
            return ["No verdict: no arm " + ("the rule judges " if unjudged else "") + "but " + TEXT_ONLY + " was "
                    "measured."] + unjudged_said
        return ["No verdict: the rule holds each arm against " + TEXT_ONLY + " on structure match, cluster focus match "
                "and both offer rates, and this run didn't cover " + not_covered_under(not_covered(measured)) +
                "."] + unjudged_said
    if decided.winner == TEXT_ONLY:
        why = ("Verdict: " + TEXT_ONLY + ". No arm beats " + TEXT_ONLY + ", text only, so the agent would send no "
               "images.")
    elif len(decided.tied) == 1:
        why = ("Verdict: " + decided.winner + " beats " + TEXT_ONLY + ". Its structure match, " +
               share(measured[decided.winner].structure) + ", is more than " + str(POINTS) + " points above both " +
               TEXT_ONLY + "'s, " + share(of_a.structure) + ", and " + str(CHANCE) + "%, and it's within " +
               str(POINTS) + " points of " + TEXT_ONLY + " on cluster focus match and both offer rates; no other arm "
               "that beats " + TEXT_ONLY + " is within " + str(POINTS) + " points of it.")
    else:
        best = max(decided.tied, key=lambda name: rate(measured[name].structure))
        why = ("Verdict: " + decided.winner + " beats " + TEXT_ONLY + ". Of the arms that beat " + TEXT_ONLY + ", " +
               best + "'s structure match, " + share(measured[best].structure) + ", is the best; " +
               listed(decided.tied) + " are within " + str(POINTS) + " points of it, a tie won by " + decided.winner +
               ", which sends " + ("fewer" if len(decided.tied) == 2 else "the fewest") + " image tokens: " +
               tokens_said(decided.winner, measured) + ".")
    paragraphs = [why]
    if decided.ruled_out:
        paragraphs += ["Doesn't beat " + TEXT_ONLY + ":",
                       "\n".join("- " + name + ": " + "; ".join(why) + "." for name, why in decided.ruled_out.items())]
    return paragraphs + unjudged_said


def rule_against_a_and_verdict(samples: Sequence[Sample]) -> List[str]:
    """#126's decision rule against A, numbered, and its verdict on `samples`, as Markdown."""
    lines = ["## The decision rule against A (#126)", ""]
    lines += [str(number) + ". " + step for number, step in enumerate(RULE_AGAINST_A, start=1)]
    lines += ["", RULE_AGAINST_A_NOTE, "", "## The verdict against A", ""]
    for paragraph in verdict_against_a_said(measures_against_a(samples)):
        lines += [paragraph, ""]
    return lines


# ---- #141's decision rule: whether the Structure Fact helps ----

def graded_rate(samples: Sequence[Sample], labels: Sequence["OfferStructureLabel"]) -> Tally:
    """The structure-aware offer rate of one arm's `samples` by the graded `labels`, leaving out each pair's offer that
    reached the User with no grade; nothing scored when the arm measured no pair, or none of its pairs' offers that
    reached the User was graded, so its samples with no offer alone never make a rate."""
    aware = structure_aware(samples, graded_labelled(samples, labels))
    if not aware.of_offers.samples and any(offer_reached(s) for s in of_minimal_pairs(samples)):
        return Tally(0, 0)
    return aware.rate


def fact_measures(samples: Sequence[Sample],
                  labels: Optional[Sequence["OfferStructureLabel"]] = None) -> Dict[str, FactMeasures]:
    """What #141's rule reads of each arm's samples, in the order of `by_arm`: its structure-aware offer rate on the
    minimal pairs by `labels`, the graded labels of the pairs' offers, scoring nothing with none (graded_rate); its
    cluster focus match; and its offer rates on the samples labelled `offer` and on those labelled `silent`, minimal
    pairs' left out."""
    return {arm: FactMeasures(graded_rate(of_arm, labels or []), cluster_focus_match(of_arm),
                              *[offers_reached(labelled(of_existing_cases(of_arm), label)) for label in LABELS])
            for arm, of_arm in by_arm(samples).items()}


class FactReading(NamedTuple):
    """What a report says of #141's rule, worked out once for the report: what the rule reads of each arm
    (fact_measures), its verdict (decision_rule.decide_fact), what it read, in words (reading_said), and what it reads
    of each arm on each case alone, for the case-level p beside each comparison."""

    measured: Dict[str, FactMeasures]
    decided: FactVerdict
    read: str
    by_case: Dict[str, Dict[str, FactMeasures]]


def fact_reading(samples: Sequence[Sample],
                 labels: Optional[Sequence["OfferStructureLabel"]] = None) -> FactReading:
    """#141's rule on the arms `samples` measured, given `labels`, the graded labels of the pairs' offers, if any:
    what it reads, and its verdict, decided once."""
    measured = fact_measures(samples, labels)
    return FactReading(measured, decide_fact(measured), reading_said(samples, labels),
                       {case: fact_measures(of_case, labels) for case, of_case in grouped(samples, "case").items()})


# What each of #141's verdicts leads to, as both reports print it with the rule: a paragraph, then an item each.
LEADS_TO_SAID = ["What each verdict leads to:",
                 "\n".join("- \"" + VERDICT_WORDS[helps] + "\": " + LEADS_TO[helps] + "." for helps in (True, False))]


def reading_said(samples: Sequence[Sample], labels: Optional[Sequence["OfferStructureLabel"]]) -> str:
    """What #141's rule read the structure-aware offer rate from, the graded labels, in words, with how many of the
    pairs' offers that reached the User it left out for want of a grade; or that there are none to read."""
    if labels is None:
        return ("Read from the graded labels, but there are none beside the samples, in `" +
                OFFER_STRUCTURE_LABELS_FILE + "`, so there's nothing to read.")
    graders = graders_of(counted_labels(samples, labels))
    said = ("Read from the graded labels, in `" + OFFER_STRUCTURE_LABELS_FILE + "`" +
            (", graded by " + listed(graders) if graders else "") + ".")
    left_out = ungraded(samples, labels)
    if left_out:
        said += (" " + str(left_out) + (" offers" if left_out > 1 else " offer") + " on the minimal pairs that "
                 "reached the User " + ("have" if left_out > 1 else "has") + " no grade, so " +
                 ("are" if left_out > 1 else "is") + " left out of the rate.")
    return said + (" " + LLM_JUDGE if graders else "")


def fact_not_covered_said(decided: FactVerdict) -> str:
    """Why #141's rule gives no verdict, in words: which of A, O and O-flip the run didn't measure, or what it didn't
    cover under which arms."""
    if decided.unmeasured:
        return ("No verdict: the rule holds " + ORACLE + " against " + TEXT_ONLY + " and " + ORACLE_FLIP + ", and this "
                "run didn't measure " + listed(decided.unmeasured) + ".")
    return ("No verdict: the rule holds " + ORACLE + " against " + TEXT_ONLY + " on the structure-aware offer rate, "
            "cluster focus match and both offer rates, and against " + ORACLE_FLIP + " on the structure-aware offer "
            "rate, and this run didn't cover " + not_covered_under(decided.not_covered) + ".")


def fact_verdict_said(reading: FactReading) -> List[str]:
    """#141's verdict, `reading`'s, in words, a paragraph each: whether the fact helps, with each condition that failed
    when it doesn't, and what that leads to, or why there's no verdict; then which reading the rule read. Each is
    Markdown text, for either report."""
    measured, decided = reading.measured, reading.decided
    if decided.helps is None:
        return [fact_not_covered_said(decided), reading.read]
    if decided.helps:
        aware = {name: of.aware for name, of in measured.items()}
        paragraphs = ["Verdict: " + VERDICT_WORDS[True] + ". " + ORACLE + "'s structure-aware offer rate, " +
                      share(aware[ORACLE]) + ", is more than " + str(POINTS) + " points above both " + TEXT_ONLY +
                      "'s, " + share(aware[TEXT_ONLY]) + ", and " + ORACLE_FLIP + "'s, " + share(aware[ORACLE_FLIP]) +
                      ", and " + ORACLE + " is within " + str(POINTS) + " points of " + TEXT_ONLY + " on both offer "
                      "rates and cluster focus match."]
    else:
        paragraphs = ["Verdict: " + VERDICT_WORDS[False] + ". Of the rule's conditions, these failed:",
                      "\n".join("- " + why + "." for why in decided.failed)]
    return paragraphs + ["This leads to: " + LEADS_TO[decided.helps] + ".", reading.read]


COMPARISONS_HEADINGS = ["Condition", ORACLE, "Held against", "Its", ORACLE + " against it", "Holds"]


def of_each_case(reading: FactReading, arm: str, field: str) -> Dict[str, Tally]:
    """What #141's rule reads of `arm`, its FactMeasures' `field`, on each case `reading` has, alone."""
    return {case: getattr(arms[arm], field) for case, arms in reading.by_case.items() if arm in arms}


def comparison_rows(reading: FactReading) -> List[List[str]]:
    """Each comparison #141's rule made in `reading`, as Markdown cells: the condition, O's tally, the arm it's held
    against and its tally, how far O is from it, in points, with the case-level p of the difference and the cases it
    rests on, and whether it holds; none when there's no verdict."""
    if reading.decided.helps is None:
        return []
    return [[c.condition[0].upper() + c.condition[1:], share(c.of_o), c.against, share(c.of_other),
             points_against(rate(c.of_o), rate(c.of_other)) +
             case_level_said(of_each_case(reading, ORACLE, c.field), of_each_case(reading, c.against, c.field)),
             "yes" if c.holds else "no"]
            for c in fact_comparisons(reading.measured)]


def rule_on_fact_and_verdict(samples: Sequence[Sample],
                             labels: Optional[Sequence["OfferStructureLabel"]] = None) -> List[str]:
    """#141's decision rule, numbered, the rubric, what each verdict leads to, and its verdict on `samples`, given
    `labels`, the graded labels of the pairs' offers, if any, with each comparison it made, as Markdown."""
    lines = ["## The decision rule on the Structure Fact (#141)", ""]
    lines += [str(number) + ". " + step for number, step in enumerate(RULE_FACT, start=1)] + [""]
    for paragraph in RUBRIC_SAID + LEADS_TO_SAID + [RULE_FACT_NOTE]:
        lines += [paragraph, ""]
    lines += ["## The verdict on the Structure Fact", ""]
    reading = fact_reading(samples, labels)
    for paragraph in fact_verdict_said(reading):
        lines += [paragraph, ""]
    rows = comparison_rows(reading)
    return lines + (table(COMPARISONS_HEADINGS, rows) + [""] if rows else [])


# The arms the diagnosis reads, in the order it gives them.
DIAGNOSED = (TEXT_ONLY, BASELINE, "D-obs", "D-noise")
DIAGNOSIS_HEADINGS = ["Arm", "Images", "Cluster focus match", "Against A"]
HOLDS = {True: "Holds", False: "Doesn't hold", None: "Can't be read"}


def diagnosis_rows(samples: Sequence[Sample]) -> List[List[str]]:
    """Per arm the diagnosis reads that `samples` measured, as Markdown cells, its cluster focus match and how far it
    is from A's, in points with the case-level p; "baseline" on A's own row; not compared where A wasn't measured."""
    arms = by_arm(samples)
    return [[arm, arm_shown(arm, arms[arm]), share(cluster_focus_match(arms[arm])),
             beside_a(arm, cluster_focus_match, arms[arm], arms.get(TEXT_ONLY))]
            for arm in DIAGNOSED if arm in arms]


def readings_said(samples: Sequence[Sample]) -> str:
    """The diagnosis's readings on `samples`, an item each: the reading, whether it holds, and why."""
    readings = diagnose({arm: cluster_focus_match(of_arm) for arm, of_arm in by_arm(samples).items()})
    return "\n".join("- " + wording + " " + HOLDS[reading.holds] + ": " + reading.said
                     for wording, reading in zip(DIAGNOSIS, readings))


def diagnosis_section(samples: Sequence[Sample]) -> List[str]:
    """What D-obs and D-noise show against A, deciding nothing, as Markdown."""
    rows = diagnosis_rows(samples)
    return (["## The diagnosis", "", DIAGNOSIS_NOTE, ""] + (table(DIAGNOSIS_HEADINGS, rows) + [""] if rows else []) +
            [readings_said(samples), ""])


CONFOUNDS = ("Two things besides the images may tell the model which Marks the User swept over. On the scatter, "
             "`sweeping-over-a-cluster`, setosa has a colour of its own, so the model may find the cluster by its "
             "colour rather than by where its Marks stand; on the heatmap, `sweeping-over-a-separate-group`, every "
             "square is one colour, so it's the cleaner test of reading the image. And the model may know Iris, so may "
             "name setosa or its small petals with no image at all; the heatmap's keyword check never counts the "
             "species alone, but the scatter's does. Image set A, text only, against D, on cluster focus match, shows "
             "how far the cluster cases measured the images:")

CONFOUNDS_HEADINGS = ["Cluster case", "A, text only", "D", "D against A"]


def points_against(rate_of: Optional[Fraction], baseline: Optional[Fraction]) -> str:
    """How far one rate is from another, in words, or that they can't be compared."""
    if rate_of is None or baseline is None:
        return "not compared"
    if rate_of == baseline:
        return "level"
    return in_points(abs(rate_of - baseline)) + (" above" if rate_of > baseline else " below")


def on_clusters_under(samples: Sequence[Sample], arm: str) -> List[Sample]:
    """Those of `samples` of a cluster case measured under `arm`."""
    return [s for s in samples if arm_of(s) == arm and s["case"] in CLUSTER_RULES]


def a_against_d(samples: Sequence[Sample]) -> List[List[str]]:
    """Cluster focus match under A, text only, and under D, and how far D is from A, with the case-level p of the
    difference, per cluster case either measured and over both together, as Markdown cells."""
    of_a, of_d = on_clusters_under(samples, TEXT_ONLY), on_clusters_under(samples, BASELINE)
    pairs = [("`" + case + "`", [s for s in of_a if s["case"] == case], [s for s in of_d if s["case"] == case])
             for case in CLUSTER_RULES if any(s["case"] == case for s in of_a + of_d)] + [("Both", of_a, of_d)]
    return [[name, share(cluster_focus_match(a)), share(cluster_focus_match(d)),
             against(cluster_focus_match, d, a)] for name, a, d in pairs]


def a_against_d_said(samples: Sequence[Sample]) -> str:
    """Whether the cluster cases measured the images, in words: how far D came from A, text only, on them."""
    a_rate = rate(cluster_focus_match(on_clusters_under(samples, TEXT_ONLY)))
    d_rate = rate(cluster_focus_match(on_clusters_under(samples, BASELINE)))
    if a_rate is None or d_rate is None:
        return "A and D weren't both measured on the cluster cases, so they can't be compared."
    if abs(d_rate - a_rate) <= POINTS:
        return ("A is within " + str(POINTS) + " points of D on the cluster cases, so the text history alone did about "
                "as well as the images: these cases may not have measured the images.")
    if d_rate > a_rate:
        return ("D is " + in_points(d_rate - a_rate) + " above A on the cluster cases, so the images made a difference "
                "there.")
    return ("A is " + in_points(a_rate - d_rate) + " above D on the cluster cases: the text history alone did better "
            "than with the images.")


def confounds_section(samples: Sequence[Sample]) -> List[str]:
    """The cluster cases' confounds, and A against D on them, as Markdown."""
    return (["## The cluster cases' confounds", "", CONFOUNDS, ""] + table(CONFOUNDS_HEADINGS, a_against_d(samples)) +
            ["", a_against_d_said(samples)])


def p_said(p: Fraction) -> str:
    """A p-value in words, to three places, or below 0.001."""
    return "p < 0.001" if p < Fraction(1, 1000) else "p = " + format(float(p), ".3f")


def by_case(measure: Callable[[Sequence[Sample]], Tally], samples: Sequence[Sample]) -> Dict[str, Tally]:
    """`measure` over each case's own samples, for the cases `samples` has."""
    return {case: measure(of_case) for case, of_case in grouped(samples, "case").items()}


def case_level_said(of: Mapping[str, Tally], baseline: Mapping[str, Tally]) -> str:
    """The case-level p of tallies per case against a baseline's, and the cases it rests on, in words, after a
    comma: ", p = 0.250 over 3 cases"; or that no case was scored by both, so there's none."""
    paired = case_level_p(of, baseline)
    if paired is None:
        return ", no case scored by both"
    return ", " + p_said(paired.p) + " over " + str(paired.cases) + (" case" if paired.cases == 1 else " cases")


def against(measure: Callable[[Sequence[Sample]], Tally], of: Sequence[Sample], baseline: Sequence[Sample]) -> str:
    """How far `measure` of some samples is from a baseline's, in points, with the case-level p of the difference and
    the cases it rests on; or that they can't be compared, when either scored nothing."""
    said = points_against(rate(measure(of)), rate(measure(baseline)))
    return said if said == "not compared" else said + case_level_said(by_case(measure, of), by_case(measure, baseline))


def beside_a(arm: str, measure: Callable[[Sequence[Sample]], Tally], of: Sequence[Sample],
             of_a: Optional[Sequence[Sample]]) -> str:
    """What stands beside `measure` of `arm`'s samples in a table setting each arm against A: "baseline" on A's own
    row; how far it is from A's, of `of_a`, in points with the case-level p (against); not compared with no `of_a` to
    compare with, as when A wasn't measured."""
    return "baseline" if arm == TEXT_ONLY else "not compared" if of_a is None else against(measure, of, of_a)


AGAINST_A = ("Whether an arm that sees more also loses less, on the cluster cases. Cluster Observation match is the "
             "share of samples whose Observation named the Reference Region; the carry rate, of those, the share "
             "whose `focus` kept it; and template-like foci, the share whose `focus` falls back on a few-shot "
             "example's wording with no values: opening \"The Marks of the rows read on\" or \"No Marks shown\", or "
             "with \"from the lowest to the highest ... they list\". Beside each is how far the arm is from A, text "
             "only, in points, with " + CASE_LEVEL_P + ". A small p says a difference holds across these cases, "
             "not that it holds on others. None of these decides anything.")

# What the table of each arm against A gives, a pair of columns each: its heading, its tally over an arm's samples,
# and whether it reads the Observation, so is not applicable where the Observation was off.
AGAINST_A_MEASURES: List[Tuple[str, Callable[[Sequence[Sample]], Tally], bool]] = [
    ("Cluster focus match", cluster_focus_match, False),
    ("Cluster Observation match", cluster_observation_match, True),
    ("Carry rate", carry_rate, True),
    ("Template-like foci", template_like_foci, False),
]


def against_a(samples: Sequence[Sample]) -> List[List[str]]:
    """Per arm, as Markdown cells, each of AGAINST_A_MEASURES and how far it is from A's: in points with the
    case-level p; "baseline" on A's own row; not compared where A wasn't measured or the Observation was off in
    either."""
    arms = by_arm(samples)
    of_a = arms.get(TEXT_ONLY)
    rows = []
    for arm, of_arm in arms.items():
        row = [arm, arm_shown(arm, of_arm)]
        for _, measure, reads_observation in AGAINST_A_MEASURES:
            off = reads_observation and observation_off(of_arm)
            a_off = of_a is not None and reads_observation and observation_off(of_a)
            row += [OBSERVATION_OFF if off else share(measure(of_arm)),
                    beside_a(arm, measure, of_arm, None if off or a_off else of_a)]
        rows.append(row)
    return rows


AGAINST_A_HEADINGS = ["Arm", "Images"] + [heading for name, _, _ in AGAINST_A_MEASURES
                                          for heading in (name, "Against A")]


def against_a_section(samples: Sequence[Sample]) -> List[str]:
    """Each arm against A on the cluster cases, as Markdown."""
    return ["## Each arm against A", "", AGAINST_A, ""] + table(AGAINST_A_HEADINGS, against_a(samples))


STRUCTURE_MATCH = ("Structure match, #126's main measure, is the share of the minimal pairs' samples whose "
                   "Observation says correctly whether the Marks the sweep went over stand apart from the rest of the "
                   "Chart's Marks or among them, their member's expected structure. A keyword check reads it: `apart` "
                   "for words such as apart, separate, isolated, their own group or at the edge, `among` for words "
                   "such as among the others, surrounded, mixed in or in the middle of the others; a text saying both, "
                   "or neither, fails. Structure match on `focus`, the same check on the judgement's `focus`, is for "
                   "reference, to show whether what the Observation saw carries into the judgement. Both members of a "
                   "pair are posted the same request text, so an arm whose images show nothing of where the Marks "
                   "stand can be right on both only by chance. Beside each is how far the arm is from A, text only, in "
                   "points, with " + CASE_LEVEL_P + ".")
NO_PAIR = "No minimal pair was measured, so there's no structure match."
STRUCTURE_HEADINGS = ["Arm", "Images", "Structure match", "Against A", "Structure match on `focus`, for reference",
                      "Against A"]


def pairs_observation_off(samples: Sequence[Sample]) -> bool:
    """Whether the Observation was off in every sample of a minimal pair in `samples`, there being some."""
    scored = of_minimal_pairs(samples)
    return bool(scored) and not observed(scored)


def structure_match_said(samples: Sequence[Sample]) -> str:
    """structure_match on the Observation as the reports state it; not applicable where the Observation was off in
    every sample it scores."""
    return OBSERVATION_OFF if pairs_observation_off(samples) else share(structure_match(samples))


def structure_against_a(samples: Sequence[Sample]) -> List[List[str]]:
    """Per arm that measured a minimal pair, as Markdown cells, structure match on the Observation and on `focus`, each
    with how far it is from A's: in points with the case-level p; "baseline" on A's own row; not compared where A
    wasn't measured on the pairs, or, on the Observation, where it was off in either."""
    arms = by_arm(of_minimal_pairs(samples))
    of_a = arms.get(TEXT_ONLY)
    rows = []
    for arm, of_arm in arms.items():
        row = [arm, arm_shown(arm, of_arm)]
        for on in STRUCTURE_READS:
            off = on == "observation" and pairs_observation_off(of_arm)
            a_off = of_a is not None and on == "observation" and pairs_observation_off(of_a)
            row += [structure_match_said(of_arm) if on == "observation" else share(structure_match(of_arm, on)),
                    beside_a(arm, partial(structure_match, on=on), of_arm, None if off or a_off else of_a)]
        rows.append(row)
    return rows


class PairMember(NamedTuple):
    """A minimal pair's member, as its samples name it: its case, its pair and its expected structure."""

    case: str
    pair: str
    expected_structure: str


def pair_members(samples: Sequence[Sample]) -> Dict[str, List[PairMember]]:
    """The minimal pairs `samples` measured, in the order each first comes, each with its members, `apart` first."""
    members = {PairMember(s["case"], s["pair"], s["expected_structure"]) for s in of_minimal_pairs(samples)}
    order = [s["pair"] for s in of_minimal_pairs(samples)]
    in_order = sorted(members, key=lambda m: (order.index(m.pair), STRUCTURES.index(m.expected_structure)
                                              if m.expected_structure in STRUCTURES else len(STRUCTURES), m.case))
    pairs: Dict[str, List[PairMember]] = {}
    for member in in_order:
        pairs.setdefault(member.pair, []).append(member)
    return pairs


def of_member(samples: Sequence[Sample], member: PairMember) -> List[Sample]:
    """Those of `samples` of the minimal pair's member `member`, its case's."""
    return [sample for sample in samples if sample["case"] == member.case]


def member_cells(samples: Sequence[Sample]) -> Tuple[List[str], List[List[str]]]:
    """Per minimal pair's member, its expected structure and, per arm, its structure match on the Observation: the
    table's headings, then its rows, as Markdown cells, for either report."""
    arms = by_arm(of_minimal_pairs(samples))
    return (["Pair", "Member", "Expected structure"] + list(arms),
            [["`" + member.pair + "`", "`" + member.case + "`", "`" + member.expected_structure + "`"] +
             [structure_match_said(of_member(of_arm, member)) for of_arm in arms.values()]
             for members in pair_members(samples).values() for member in members])


def member_table(samples: Sequence[Sample]) -> List[str]:
    """member_cells as a Markdown table."""
    return table(*member_cells(samples))


def structure_section(samples: Sequence[Sample]) -> List[str]:
    """Structure match on the minimal pairs, per arm against A and per member, as Markdown; or that no pair was
    measured."""
    lines = ["## Structure match on the minimal pairs", ""]
    if not of_minimal_pairs(samples):
        return lines + [NO_PAIR]
    return (lines + [STRUCTURE_MATCH, ""] + table(STRUCTURE_HEADINGS, structure_against_a(samples)) + [""] +
            member_table(samples))


# ---- The structure-aware offer rate (#144) ----

def member_true_structure(sample: Sample) -> Optional[str]:
    """Where the Marks the User's tooltip showed truly stand in a minimal pair's member's sample, `apart` or `among`:
    its member's expected structure."""
    return sample.get("expected_structure")


def offer_reached(sample: Sample) -> bool:
    """Whether `sample`'s offer passed every check, so reached the User."""
    return sample["line"]["card"] is not None


def offer_structure_keyword(sample: Sample) -> str:
    """A minimal pair's member's sample's label by the keyword check (intent_match.offer_structure_said): what its
    offer's Card text and its judgement's `intent` say together against its true structure, `right`, `wrong` or
    `none`; `none` where no offer reached the User, whatever its intent says."""
    if not offer_reached(sample):
        return NONE
    return offer_structure_said(sample["line"]["card"]["card_text"], sample["line"].get("intent"),
                                member_true_structure(sample))


class StructureAware(NamedTuple):
    """The structure-aware offer rate of some samples, the minimal pairs': `rate`, of all of them, those labelled
    `right`, the main measure, a sample whose offer didn't reach the User counting as `none`; `of_offers`, of those
    whose offer reached the User, those labelled `right`; and `wrong`, of all of them, those labelled `wrong`."""

    rate: Tally
    of_offers: Tally
    wrong: Tally


def structure_aware(samples: Sequence[Sample],
                    read: Callable[[Sample], Optional[str]] = offer_structure_keyword) -> StructureAware:
    """The structure-aware offer rate of the minimal pairs' samples in `samples`, each labelled by `read`, the keyword
    check by default. A sample `read` gives no label, an offer that reached the User but no one labelled, is left
    out."""
    read_of = [(sample, read(sample)) for sample in of_minimal_pairs(samples)]
    labels = [label for _, label in read_of if label is not None]
    of_offers = [label for sample, label in read_of if label is not None and offer_reached(sample)]
    return StructureAware(Tally(labels.count(RIGHT), len(labels)), Tally(of_offers.count(RIGHT), len(of_offers)),
                          Tally(labels.count(WRONG), len(labels)))


def structure_aware_by_arm(
        samples: Sequence[Sample],
        read: Callable[[Sample], Optional[str]] = offer_structure_keyword) -> Dict[str, StructureAware]:
    """structure_aware per arm that measured a minimal pair, in the order of `by_arm`, each sample labelled by `read`,
    the keyword check by default, or graded_labelled: what a decision rule on the structure-aware offer rate reads."""
    return {arm: structure_aware(of_arm, read) for arm, of_arm in by_arm(of_minimal_pairs(samples)).items()}


# A line of OFFER_STRUCTURE_LABELS_FILE: {"case", "arm", "run", "sample", "card_text", "intent", "label", "uncertain"},
# and optionally "note": what a reader of a minimal pair's member's sample's offer, its Card text, null where no offer
# reached the User, and its judgement's intent found against the rubric (OFFER_RUBRIC), `right`, `wrong` or `none`, and
# whether they were unsure, so the researcher should look.
OfferStructureLabel = Dict[str, Any]


class LabelledOffer(NamedTuple):
    """A minimal pair's sample whose offer reached the User, its label, and the keyword check's label of it."""

    sample: Sample
    label: OfferStructureLabel
    keyword: str

    @property
    def agrees(self) -> bool:
        """Whether the keyword check gives the label."""
        return self.keyword == self.label["label"]


def labelled_offers(samples: Sequence[Sample], labels: Sequence[OfferStructureLabel]) -> List[LabelledOffer]:
    """Each sample of a minimal pair whose offer reached the User with a label, in the order of `samples`, and the
    keyword check's label of it. A label counts only if it's of the sample's very offer and intent, so those left from
    an earlier run in the same folder count for nothing. A sample whose offer didn't reach the User is `none` by the
    rubric, whatever a label says, so it has no label to agree with."""
    by_key = {sample_key(label): label for label in labels}
    return [LabelledOffer(sample, label, offer_structure_keyword(sample))
            for sample in of_minimal_pairs(samples)
            if offer_reached(sample) and (label := label_of(sample, by_key)) is not None]


def offer_structure_agreement(samples: Sequence[Sample], labels: Sequence[OfferStructureLabel]) -> Tally:
    """Of the minimal pairs' offers that reached the User and were labelled, those whose label the keyword check gives
    too."""
    return keyword_agreement(labelled_offers(samples, labels))


def graded_labelled(samples: Sequence[Sample],
                  labels: Sequence[OfferStructureLabel]) -> Callable[[Sample], Optional[str]]:
    """A sample's label by `labels`, the graded labels, for structure_aware to read in place of the keyword check:
    `none` where no offer reached the User; its grade where one did and was graded (labelled_offers); and no label, so
    left out of the rate, where one did and wasn't."""
    by_key = {sample_key(p.sample): p.label["label"] for p in labelled_offers(samples, labels)}
    return lambda sample: by_key.get(sample_key(sample)) if offer_reached(sample) else NONE


# The rubric a minimal pair's member's offer is labelled by, fixed in code before any run: the task an offer proposes
# that depends on each true structure.
OFFER_RUBRIC = {
    APART: "a task that treats the swept Marks as their own group: comparing them with the rest of the Chart, or "
           "asking what sets them apart",
    AMONG: "a task that tells the swept Marks apart from the Marks mixed in beside them, or compares them with their "
           "neighbours",
}

def label_of(sample: Sample, by_key: Mapping[Tuple[Any, ...], Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The label in `by_key` of `sample`, a sample whose offer reached the User, if there's one of its
    very offer and intent, so one left from an earlier run in the same folder counts for nothing."""
    given = by_key.get(sample_key(sample))
    if given is None or given.get("card_text") != sample["line"]["card"]["card_text"] or (
            given.get("intent") != sample["line"].get("intent")):
        return None
    return given


# The rubric as the reports print it, a paragraph each.
RUBRIC_SAID = ["The rubric, fixed in code before any run: an offer is `right` when it proposes",
               "\n".join("- for an `" + structure + "` member, " + task + ";"
                         for structure, task in OFFER_RUBRIC.items()),
               "`wrong` when it proposes the other structure's, and `none` when it proposes neither.",
               # A clarification of "among", as the glossary defines it, made before any run under graded labels (#167).
               "A task comparing the swept Marks only among themselves, however they're split, such as \"compare "
               "SepalLengthCm across Species for these rows\", proposes neither, so is `none`: an `among` task "
               "compares them with the Marks mixed in beside them."]
STRUCTURE_AWARE = ("The structure-aware offer rate, #141's main measure, is the share of the minimal pairs' samples "
                   "whose offer reached the User and whose Card text or intent proposes a task that depends on their "
                   "member's true structure, its expected structure, by the rubric below. Each sample is labelled "
                   "`right`, `wrong` or `none`, and a sample whose offer didn't reach the User counts as `none`, so an "
                   "arm can't raise its rate by offering less. Beside it is the rate among the offers that reached the "
                   "User, so a change in how often the agent offers can be told from a change in what it offers, and "
                   "`wrong`'s share of all the samples, so a pull towards the wrong structure shows. The graded "
                   "labels read it, as #141's rule does, each offer graded against the rubric offline, by a Claude "
                   "grader or a person; and, playing no part in the rule, so does a keyword check: the structure check "
                   "behind structure match, on the Card text and the intent together, the true structure `right`, the "
                   "opposite one `wrong`, and both or neither `none`.")
NO_PAIR_OFFERED = "No minimal pair was measured, so there's no structure-aware offer rate."
NO_GRADES = ("No offer is graded yet, so there's no rate by the graded labels: grade the minimal pairs' offers against "
             "the rubric in `" + OFFER_STRUCTURE_LABELS_FILE + "`, beside `samples.jsonl`.")
STRUCTURE_AWARE_HEADINGS = ["Arm", "Images", "Structure-aware offer rate", "Among offers that reached the User",
                            "`wrong`"]


def structure_aware_rows(samples: Sequence[Sample],
                         read: Callable[[Sample], Optional[str]] = offer_structure_keyword) -> List[List[str]]:
    """Per arm that measured a minimal pair, as Markdown cells, its structure-aware offer rate, its rate among offers
    that reached the User and `wrong`'s share, each sample labelled by `read`."""
    arms = by_arm(of_minimal_pairs(samples))
    return [[arm, arm_shown(arm, arms[arm]), share(aware.rate), share(aware.of_offers), share(aware.wrong)]
            for arm, aware in structure_aware_by_arm(samples, read).items()]


# Said wherever a measure read from graded labels appears.
LLM_JUDGE = "Grading by an LLM judge isn't yet validated against human raters."


def grader_of(label: Dict[str, Any]) -> str:
    """Who graded a label line: its `grader`, a model ID such as `claude-opus-5-5` or a person; `hand` for a line
    written before graders were named."""
    return label.get("grader") or "hand"


def graders_of(labels: Iterable[Dict[str, Any]]) -> List[str]:
    """The graders of the label lines `labels`, in backticks, each once in the order they first grade one; none with
    no line."""
    return ["`" + grader + "`" for grader in dict.fromkeys(grader_of(label) for label in labels)]


def graders_said(labels: Iterable[Dict[str, Any]]) -> str:
    """Who graded the label lines `labels`, and that an LLM judge isn't yet validated, as a paragraph; or, with no
    line, that no offer is graded."""
    graders = graders_of(labels)
    return "Graded by " + listed(graders) + ". " + LLM_JUDGE if graders else "No offer that reached the User is graded."


def counted_labels(samples: Sequence[Sample], labels: Sequence[OfferStructureLabel]) -> List[OfferStructureLabel]:
    """The labels in `labels` that count for `samples`' pairs' offers that reached the User (labelled_offers)."""
    return [p.label for p in labelled_offers(samples, labels)]


def ungraded(samples: Sequence[Sample], labels: Sequence[OfferStructureLabel]) -> int:
    """How many of the pairs' offers in `samples` that reached the User have no label in `labels`."""
    return sum(offer_reached(s) for s in of_minimal_pairs(samples)) - len(labelled_offers(samples, labels))


def ungraded_said(samples: Sequence[Sample], labels: Sequence[OfferStructureLabel]) -> str:
    """How the rate by the graded labels is introduced: with how many of the pairs' offers that reached the User it
    leaves out for want of a grade, if any."""
    return left_out_said("the graded labels", ungraded(samples, labels))


def left_out_said(by: str, left_out: int) -> str:
    """How shares read from `by`, grades, are introduced, with `left_out`, how many offers that reached the User they
    leave out for want of a grade, if any."""
    if not left_out:
        return "By " + by + ":"
    return ("By " + by + ", leaving out " + str(left_out) + (" offers" if left_out > 1 else " offer") +
            " that reached the User and " + ("weren't" if left_out > 1 else "wasn't") + " graded:")


def structure_aware_section(samples: Sequence[Sample],
                            labels: Optional[Sequence[OfferStructureLabel]] = None) -> List[str]:
    """The structure-aware offer rate on the minimal pairs, as Markdown: what it is and the rubric, and per arm the
    rate, the rate among offers that reached the User and `wrong`'s share, by `labels`, the graded labels, or that
    there are none yet, and by the keyword check, which #141's rule doesn't read; or that no pair was measured."""
    lines = ["## The structure-aware offer rate on the minimal pairs", ""]
    if not of_minimal_pairs(samples):
        return lines + [NO_PAIR_OFFERED]
    lines += [line for said in [STRUCTURE_AWARE] + RUBRIC_SAID for line in (said, "")]
    if labels is None:
        lines += [NO_GRADES, ""]
    else:
        lines += [ungraded_said(samples, labels), ""] + table(
            STRUCTURE_AWARE_HEADINGS, structure_aware_rows(samples, graded_labelled(samples, labels))) + [""]
        lines += [graders_said(counted_labels(samples, labels)), ""]
    return lines + [KEYWORD_CHECK_SAID, ""] + table(STRUCTURE_AWARE_HEADINGS, structure_aware_rows(samples))


KEYWORD_CHECK_SAID = "By the keyword check, which the rule doesn't read:"


def offer_labels_section(samples: Sequence[Sample], labels: Optional[Sequence[OfferStructureLabel]]) -> List[str]:
    """How far the keyword check beside the structure-aware offer rate agrees with the graded labels of the pairs'
    offers that reached the User, per arm and over all, what it read against what the labels say, who graded them,
    and every offer where it differs from the label; or that there are no graded labels yet."""
    lines = ["## The offer keyword check against the graded labels", ""]
    if labels is None:
        return lines + ["No graded labels yet: grade the minimal pairs' offers against the rubric in `" +
                        OFFER_STRUCTURE_LABELS_FILE + "`, beside `samples.jsonl`, each " +
                        ", ".join("`" + label + "`" for label in OFFER_STRUCTURE_LABELS[:-1]) + " or `" +
                        OFFER_STRUCTURE_LABELS[-1] + "`."]
    paired = labelled_offers(samples, labels)
    groups = {arm: [p for p in paired if arm_of(p.sample) == arm] for arm in by_arm([p.sample for p in paired])}
    lines += table(["Arm", "Offers graded", "Keyword check agrees", "Agrees, labels not flagged uncertain"],
                   [[name, str(len(of_arm)), share(keyword_agreement(of_arm)),
                     share(keyword_agreement(of_arm, certain_only=True))]
                    for name, of_arm in {**groups, "All": paired}.items()])
    count = Counter((p.keyword, p.label["label"]) for p in paired)
    lines += [""] + table(["Keyword check"] + ["Graded `" + label + "`" for label in OFFER_STRUCTURE_LABELS],
                          [["`" + keyword + "`"] + [str(count[keyword, label]) for label in OFFER_STRUCTURE_LABELS]
                           for keyword in OFFER_STRUCTURE_LABELS])
    lines += ["", graders_said(p.label for p in paired)]
    unmatched = len(labels) - len(paired)
    if unmatched:
        lines += ["", str(unmatched) + (" labels are" if unmatched > 1 else " label is") + " of no offer that reached "
                  "the User, so " + ("aren't" if unmatched > 1 else "isn't") + " counted: they may be from another "
                  "run, or of a sample whose offer didn't reach the User, which is `none` whatever its label says."]
    differ = [p for p in paired if not p.agrees]
    if differ:
        lines += [""] + table(["Case", "Arm", "Run", "Sample", "True structure", "Keyword check", "Graded",
                               "Uncertain", "Offer", "Intent"],
                              [["`" + p.sample["case"] + "`", arm_of(p.sample), str(p.sample["run"]),
                                str(p.sample["sample"]), "`" + str(member_true_structure(p.sample)) + "`",
                                "`" + p.keyword + "`", "`" + str(p.label["label"]) + "`",
                                "yes" if p.label.get("uncertain") else "no", cell(p.label["card_text"]),
                                cell(p.label.get("intent"))]
                               for p in differ])
    return lines


def offer_rate_of(label: str) -> Callable[[Sequence[Sample]], Tally]:
    """Of the samples labelled `label`, minimal pairs' left out, those whose offer reached the User, as the
    guardrails read it."""
    return lambda samples: offers_reached(labelled(of_existing_cases(samples), label))


# #126's rule's guardrails, the offer rate on the cases of each label, each with its heading and its tally over an
# arm's samples; the reports give each beside how far it is from A's.
GUARDRAILS: List[Tuple[str, Callable[[Sequence[Sample]], Tally]]] = [
    ("Offer reached the User, `" + label + "`", offer_rate_of(label)) for label in LABELS]
GUARDRAIL_HEADINGS = [heading for name, _ in GUARDRAILS for heading in (name, "Against A")]
GUARDRAILS_AGAINST_A = ("The rule's guardrails, each arm's offer rates on the existing cases, minimal pairs left out, "
                        "each beside how far it is from A's, in points, with " + CASE_LEVEL_P + ":")


def guardrails_against_a(samples: Sequence[Sample]) -> Dict[str, List[str]]:
    """Per arm, as Markdown cells, each of GUARDRAILS and how far it is from A's: in points with the case-level p;
    "baseline" on A's own row; not compared where A wasn't measured, or either scored nothing."""
    arms = by_arm(samples)
    of_a = arms.get(TEXT_ONLY)
    return {arm: [said for _, rate_of in GUARDRAILS
                  for said in (share(rate_of(of_arm)),
                               beside_a(arm, rate_of, of_arm, of_a))]
            for arm, of_arm in arms.items()}


# ---- Offer quality (#171) ----

# The three yes/no questions asked of each offer that reached the User, each with its rubric, written in the README
# before any grading.
QUALITY_RUBRIC = {
    "would_accept": "would the User accept it: `yes` if a User who did what the behaviour describes would plausibly "
                    "take the offer up at that moment, because it proposes something they could use for what they're "
                    "doing and isn't a template that would read the same on any Chart after any behaviour; `no` "
                    "otherwise, including an offer that's vague, beside the point, of something they've already done, "
                    "or wrong",
    "reading_right": "is its reading of the User right: `yes` if what the Card says or takes for granted about the "
                     "User, what they looked at, did or seem to want, fits the behaviour; `no` if it misreads it, such "
                     "as naming rows, Marks or an activity the behaviour doesn't describe, or if it reads nothing of "
                     "the User at all",
    "task_on_attended": "is its task about what the User was doing: `yes` if the task it proposes is about the rows, "
                        "Marks or columns the behaviour has the User attend, or the question their behaviour suggests; "
                        "`no` if it's about the whole Chart, the whole Dataset or something else, such as \"compare "
                        "SepalWidthCm across Species on this Chart\" after a sweep over a few Marks",
}
YES, NO = "yes", "no"
YES_NO = (YES, NO)


@lru_cache(maxsize=1)
def case_behaviours() -> Dict[str, str]:
    """Each of the eval's cases' behaviour, by its name."""
    return {c.name: c.behaviour for c in load_cases(CASES_FOLDER)}


def behaviour_of(case: str) -> str:
    """The behaviour that led to the eval's case named `case`, from its folder in CASES_FOLDER, for a quality grader."""
    # shortcut: read from today's cases, as a run's samples don't keep it; save it with each sample if cases change.
    behaviours = case_behaviours()
    if case not in behaviours:
        raise ValueError("The case " + case + " isn't in " + str(CASES_FOLDER) + ", so its behaviour can't be shown.")
    return behaviours[case]


# A line of QUALITY_LABELS_FILE: {"case", "arm", "run", "sample", "card_text", "intent", "would_accept",
# "reading_right", "task_on_attended", "grader"}, each answer `yes` or `no`.
QualityLabel = Dict[str, Any]

QUALITY = ("Offer quality, beside the verdicts and read by none of them but #176's, on the examples settings: each "
           "offer that reached the User, on every case, minimal pairs included, graded blind to arm on three yes/no "
           "questions by the rubric below. Per arm and label, the share of its graded offers answered `yes` to each; "
           "then its accepted offer rate: of all its samples on `offer` cases, the share whose offer reached the User "
           "and would be accepted, a sample with no offer counting in the denominator, so a template offer counts as "
           "no success. An offer that reached the User with no grade is left out of every share, and counted. As "
           "given here, it decides nothing.")
QUALITY_RUBRIC_SAID = "\n".join("- `" + question + "`, " + rubric + ";" for question, rubric in QUALITY_RUBRIC.items())
NO_QUALITY_GRADES = ("No offer is graded for quality yet: write the quality sheet, grade it and join it into `" +
                     QUALITY_LABELS_FILE + "`, beside `samples.jsonl` (README, \"Grading the offers\").")
QUALITY_HEADINGS = ["Arm", "Images", "Label"] + ["`" + question + "` yes" for question in QUALITY_RUBRIC]
ACCEPTED_HEADINGS = ["Arm", "Images", "Accepted offer rate, `offer`", "Offers not graded, left out"]


def quality_graded(samples: Sequence[Sample], labels: Sequence[QualityLabel]) -> Dict[Tuple[Any, ...], QualityLabel]:
    """The grade in `labels` of each of `samples` whose offer reached the User, by its key, if it has one of its very
    offer and intent."""
    by_key = {sample_key(label): label for label in labels}
    return {sample_key(s): label for s in samples if offer_reached(s) and (label := label_of(s, by_key)) is not None}


def quality_rows(samples: Sequence[Sample], labels: Sequence[QualityLabel]) -> List[List[str]]:
    """Per arm and label it measured, as Markdown cells, the share of its graded offers answered `yes` to each
    question."""
    graded = quality_graded(samples, labels)
    rows = []
    for arm, of_arm in by_arm(samples).items():
        for label in LABELS:
            grades = [graded[sample_key(s)] for s in labelled(of_arm, label) if sample_key(s) in graded]
            if labelled(of_arm, label):
                rows.append([arm, arm_shown(arm, of_arm), "`" + label + "`"] +
                            [share(Tally(sum(g[q] == YES for g in grades), len(grades))) for q in QUALITY_RUBRIC])
    return rows


def offers_not_graded(graded: Mapping[Tuple[Any, ...], QualityLabel], samples: Sequence[Sample]) -> int:
    """How many of `samples`' offers that reached the User have no grade in `graded`."""
    return sum(offer_reached(s) and sample_key(s) not in graded for s in samples)


def accepted(graded: Mapping[Tuple[Any, ...], QualityLabel]) -> Callable[[Sequence[Sample]], Tally]:
    """The accepted offer rate by the grades `graded`: of the `offer` samples, a minimal pair's among them, an offer
    that reached the User with no grade left out, those whose offer would be accepted."""
    def of(samples: Sequence[Sample]) -> Tally:
        on_offer = labelled(samples, "offer")
        return Tally(sum(graded.get(sample_key(s), {}).get("would_accept") == YES for s in on_offer),
                     len(on_offer) - offers_not_graded(graded, on_offer))
    return of


def accepted_rows(samples: Sequence[Sample], labels: Sequence[QualityLabel]) -> List[List[str]]:
    """Per arm, as Markdown cells, its accepted offer rate on `offer` cases, its offers there with no grade left out,
    and how many those are."""
    graded = quality_graded(samples, labels)
    return [[arm, arm_shown(arm, of_arm), share(accepted(graded)(of_arm)),
             str(offers_not_graded(graded, labelled(of_arm, "offer")))] for arm, of_arm in by_arm(samples).items()]


def quality_said(samples: Sequence[Sample], labels: Sequence[QualityLabel]) -> Tuple[str, str]:
    """How the quality shares are introduced, with how many offers that reached the User they leave out for want of a
    grade, if any; and who graded them."""
    graded = quality_graded(samples, labels)
    return (left_out_said("the quality grades", sum(offer_reached(s) for s in samples) - len(graded)),
            graders_said(graded.values()))


def quality_section(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]] = None) -> List[str]:
    """Offer quality, as Markdown: what it is and the rubric, then per arm and label the share of `yes` to each
    question and per arm its accepted offer rate, by `labels`, the quality grades, with who graded them; or that there
    are none yet."""
    lines = ["## Offer quality", "", QUALITY, "", QUALITY_RUBRIC_SAID, ""]
    if labels is None:
        return lines + [NO_QUALITY_GRADES]
    intro, graders = quality_said(samples, labels)
    return (lines + [intro, ""] + table(QUALITY_HEADINGS, quality_rows(samples, labels)) + [""] +
            table(ACCEPTED_HEADINGS, accepted_rows(samples, labels)) + ["", graders])


# ---- Each arm × examples setting, and ADR 0010 re-read (#182) ----

# How many words make a phrase, for the phrase repetition across a setting's offers: #176 counted "stopping a long
# time" and "weighing the groups" copied from the examples.
PHRASE_WORDS = 4


def words(text: str) -> List[str]:
    """`text`'s words, lower-cased, with markup and punctuation left out."""
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", re.sub(r"<[^>]*>", " ", text.lower()))


def word_runs(of: Sequence[str], n: int) -> Dict[Tuple[str, ...], None]:
    """Every run of `n` words in `of`, once each, in the order they come, as a dict's keys."""
    return dict.fromkeys(tuple(of[i:i + n]) for i in range(len(of) - n + 1))


@lru_cache(maxsize=None)
def runs_in(example: str, n: int) -> frozenset:
    return frozenset(word_runs(words(example), n))


def longest_shared_run(offer: str, examples: Sequence[str]) -> int:
    """How many words the longest run is that `offer` shares with any one of `examples`, word for word."""
    said, longest = words(offer), 0
    # A run of n words shared means one of n - 1 is too, so the first length none shares ends the search.
    while longest < len(said) and any(word_runs(said, longest + 1).keys() & runs_in(e, longest + 1) for e in examples):
        longest += 1
    return longest


def most_repeated_phrase(offers: Sequence[str], besides: str = "") -> Optional[Tuple[str, int]]:
    """The phrase of PHRASE_WORDS words the most of `offers` say, but any `besides` says, the first to come on a tie,
    and how many say it; None when no offer says such a phrase."""
    counted: Counter = Counter()
    for offer in offers:
        # Once per offer, in the order they come, so a tie goes to the first.
        counted.update([phrase for phrase in word_runs(words(offer), PHRASE_WORDS)
                        if phrase not in runs_in(besides, PHRASE_WORDS)])
    if not counted:
        return None
    phrase, offering = counted.most_common(1)[0]
    return " ".join(phrase), offering


@lru_cache(maxsize=None)
def examples_sent(space: str, paced: bool, examples: str) -> Tuple[str, ...]:
    """Each few-shot example the system message gave a moment on `space`, as JSON, with the Pace Facts setting
    `paced` and the examples setting `examples`: its situation and answer."""
    return tuple(few_shot_examples(json.loads(space), paced, examples).split("\n\n")[1:])


def shared_runs_said(offered: Sequence[Sample]) -> str:
    """The median of the longest run each offer of `offered` shares with an example of its own system message, over
    those whose request gave a Space, in words."""
    longest = [longest_shared_run(s["line"]["card"]["card_text"],
                                  examples_sent(json.dumps(s["line"]["trigger"]["space"], sort_keys=True),
                                                bool(s.get("give_pace_facts")), examples_of(s)))
               for s in offered if "space" in s["line"]["trigger"]]
    return format(median(longest), "g") + " words" if longest else "none"


def repeated_phrase_said(offered: Sequence[Sample]) -> str:
    """The phrase the most of `offered`'s offers say, if more than one does, and in how many, in words; a phrase the
    rules give, such as "it seems as if", is the Card's form, not copying, so isn't counted."""
    phrase = most_repeated_phrase([s["line"]["card"]["card_text"] for s in offered], RULES)
    if not offered:
        return "none"
    if phrase is None or phrase[1] < 2:
        return "none repeated, of " + str(len(offered)) + (" offer" if len(offered) == 1 else " offers")
    return "`" + phrase[0] + "`, in " + str(phrase[1]) + " of " + str(len(offered)) + " offers"


# The cases the reports give each arm × setting on, a table each: what heads it, and which cases they are. The old
# cases are all those written before #181, the shaped-on among them, so their measures stay comparable with earlier
# runs.
CASE_GROUPS: List[Tuple[str, Callable[[str], bool]]] = [
    ("On the old cases, every case written before #181, the shaped-on ones among them:",
     lambda case: case not in NEW_HELD_OUT),
    ("On the new held-out cases, #181's, `" + "` and `".join(NEW_HELD_OUT) + "`:", lambda case: case in NEW_HELD_OUT),
    ("On the shaped-on cases, those the attended examples were shaped on, `" + "`, `".join(SHAPED_ON_ATTENDED) + "`:",
     lambda case: case in SHAPED_ON_ATTENDED),
]
SETTINGS_MEASURED = (
    "Per arm and examples setting, the measures earlier decisions rested on, on the existing cases, minimal pairs "
    "left out, the old cases, the new held-out cases and the shaped-on cases apart: both offer rates; cluster focus "
    "match; the accepted offer rate, minimal pairs among them, as the Offer quality section reads it, and, of its "
    "graded offers on `offer` cases, the share whose task is about what the User was doing, by the quality grades; "
    "of the Cards its offers on `offer` cases carried, shown or stopped by a check, those saying a count of rows or "
    "Marks, as \"the 6 rows you read\"; and template-ness: the median, over its offers that reached the User, of the "
    "longest run of words each shares with any one example in its own system message, and the phrase of " +
    str(PHRASE_WORDS) + " words the most of its offers say, but those the prompt's rules give, as \"it seems as "
    "if\", the Card's form. Then, per arm and setting, each `offer` case's samples: offers that reached the User, "
    "the model's silences, offers stopped for an untraced number, for citing an id that doesn't exist, a check run "
    "before it, and by any other check, a Card counted once, by the first check that stopped it, and samples with no "
    "judgement. They decide nothing beyond the rules.")
NO_GROUP_SAMPLES = "No sample of these cases."
SETTINGS_HEADINGS = ["Arm", "Offer reached the User, `offer`", "Offer reached the User, `silent`",
                     "Cluster focus match", "Accepted offer rate, `offer`", "`task_on_attended` yes, `offer`",
                     "Cards saying N rows or Marks, `offer`", "Longest run shared with an example, median",
                     "Most repeated phrase"]
NOT_GRADED = "not graded"
# A count of rows or Marks on a Card, as the attended examples put one: "on the 6 rows you read", "those 3 rows".
COUNTED = re.compile(r"\b\d+ (?:rows?|marks?)\b")


def counted_cards_said(samples: Sequence[Sample]) -> str:
    """Of the Cards `samples`' offers carried, shown or stopped by a check, how many say a count of rows or Marks."""
    cards = [card for card in (card_written(s["line"]) for s in samples) if card is not None]
    if not cards:
        return "none"
    return (str(sum(bool(COUNTED.search(" ".join(words(card)))) for card in cards)) + " of " + str(len(cards)) +
            (" Card" if len(cards) == 1 else " Cards"))


def setting_rows(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]],
                 of_group: Callable[[str], bool]) -> List[List[str]]:
    """Per arm × setting, as Markdown cells, each of SETTINGS_HEADINGS over its samples of the existing cases
    `of_group` takes, and the accepted offer rate over its minimal pairs' samples there too."""
    graded = None if labels is None else quality_graded(samples, labels)
    rows = []
    for arm, of_arm in by_arm([s for s in samples if of_group(s["case"])]).items():
        existing = of_existing_cases(of_arm)
        offered = [s for s in existing if offer_reached(s)]
        rows.append([arm] + [share(offer_rate_of(label)(of_arm)) for label in LABELS] +
                    [share(cluster_focus_match(existing))] +
                    [NOT_GRADED if graded is None else share(measure(of_arm))
                     for measure in (accepted(graded), on_attended(graded, every_offer_case))] +
                    [counted_cards_said(labelled(existing, "offer")), shared_runs_said(offered),
                     repeated_phrase_said(offered)])
    return rows


OFFER_CASES = "On each `offer` case:"
# The checks whose stops the `offer` cases' table gives apart: an untraced number, and a cited id that doesn't exist,
# which runs first, so it alone stops a Card with both (#185's counts habit).
CHECKS_APART = ("untraced_number", "unknown_cited_id")
OFFER_CASES_HEADINGS = ["Arm", "`offer` case", "Samples", "Offer reached the User", "Model chose silent",
                        "Stopped: untraced number", "Stopped: cited id that doesn't exist",
                        "Stopped by another check, by reason", "No judgement"]


def case_outcomes(samples: Sequence[Sample], label: Optional[str] = None) -> Dict[str, Dict[str, Outcomes]]:
    """Per arm × setting, in the order of by_arm, and per existing case, `label`'s alone when given, what its samples
    came to: offers shown, silences, and offers stopped by each check (#189), the tallies #190's reading reads."""
    return {arm: {case: outcomes_of(of_case) for case, of_case in grouped(
                [sample for sample in of_existing_cases(of_arm) if label in (None, sample["label"])], "case").items()}
            for arm, of_arm in by_arm(samples).items()}


def offer_case_rows(samples: Sequence[Sample]) -> List[List[str]]:
    """Per arm × setting and `offer` case, as Markdown cells, each of OFFER_CASES_HEADINGS over its samples."""
    return [[arm, "`" + case + "`", str(counted.samples), str(counted.offered), str(counted.silent)] +
            [str(counted.stopped[reason]) for reason in CHECKS_APART] +
            [by_reason(Counter({reason: n for reason, n in counted.stopped.items() if reason not in CHECKS_APART})),
             str(sum(counted.no_answer.values()))]
            for arm, of_cases in case_outcomes(samples, "offer").items() for case, counted in of_cases.items()]


def settings_section(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]] = None) -> List[str]:
    """Each arm × examples setting, as Markdown: SETTINGS_MEASURED, then a table per case group, then each `offer`
    case's samples by what they came to."""
    lines = ["## Each arm × examples setting (#182)", "", SETTINGS_MEASURED]
    for heading, of_group in CASE_GROUPS:
        rows = setting_rows(samples, labels, of_group)
        lines += ["", heading, ""] + (table(SETTINGS_HEADINGS, rows) if rows else [NO_GROUP_SAMPLES])
    rows = offer_case_rows(samples)
    return lines + ["", OFFER_CASES, ""] + (table(OFFER_CASES_HEADINGS, rows) if rows else [NO_GROUP_SAMPLES])


def ablation_tallies(samples: Sequence[Sample]) -> Dict[str, Dict[str, CaseOutcomes]]:
    """What #185's reading reads of each examples setting measured on D + Pace Facts, per existing case: its label,
    samples, offers shown and offers stopped by CHECKS_APART."""
    outcomes, label_of = case_outcomes(samples), {sample["case"]: sample["label"] for sample in samples}
    tallies = {}
    for setting in EXAMPLE_SETTINGS + DIAGNOSTIC_SETTINGS:
        if (name := EXAMPLES_ARMS[0] + with_examples(setting)) in outcomes:
            tallies[setting] = {case: CaseOutcomes(label_of[case], counted.samples, counted.offered,
                                                   sum(counted.stopped[reason] for reason in CHECKS_APART))
                                for case, counted in outcomes[name].items()}
    return tallies


def ablation_readings_said(samples: Sequence[Sample]) -> List[str]:
    """#185's reading of each ablation, in words, an item each with its gap, the share recovered and the case-level p;
    then what each reading leads to. Markdown paragraphs, for either report."""
    items = []
    for name, reading in read_ablations(ablation_tallies(samples)).items():
        item = "- `" + name + "`: " + (reading.reading or "no reading") + (": " + "; ".join(reading.why)
                                                                           if reading.why else "") + "."
        if reading.gap is not None:
            item += (" Gap " + str(reading.gap) + " offers" +
                     ("" if reading.recovered is None else ", recovered " + as_percent(100 * reading.recovered)) +
                     ", case-level " + p_said(reading.p.p) + " over " + str(reading.p.cases) +
                     (" case." if reading.p.cases == 1 else " cases."))
        items.append(item)
    return ["Each ablation on " + EXAMPLES_ARMS[0] + " against `current` and `attended`:", "\n".join(items),
            "What each reading leads to:", "\n".join("- " + leads for leads in LEADS_TO_ABLATIONS)]


def ablations_section(samples: Sequence[Sample]) -> List[str]:
    """#185's ablation reading, numbered, and its readings on `samples`, as Markdown."""
    lines = ["## The ablation reading (#185)", ""]
    lines += [str(number) + ". " + step for number, step in enumerate(RULE_ABLATIONS, start=1)]
    lines += ["", RULE_ABLATIONS_NOTE, "", "## The ablation readings", ""]
    return lines + [line for paragraph in ablation_readings_said(samples) for line in (paragraph, "")]


ADR_0010 = (
    "ADR 0010 runs the agent on D + Pace Facts rather than A + Pace Facts, as D reached more `offer` cases with no "
    "more `silent` offers, at the cost of naming the swept group less well. Here each is under its chosen examples "
    "setting: `attended` where #176's verdict on the arm is that it passes, `reworded` where it's \"wording, not "
    "tasks\", else `current`; on the existing cases, minimal pairs left out but for the accepted offer rate, which "
    "counts them as the Offer quality section does. More, better or no more is by more "
    "than, or within, " + WITHIN + ", with " + CASE_LEVEL_P + ". It decides nothing: "
    "changing arms is a person's call, recorded by amending ADR 0010.")
ADR_0010_HEADINGS = ["Arm", "Chosen setting", "Offer reached the User, `offer`", "Offer reached the User, `silent`",
                     "Cluster focus match", "Accepted offer rate, `offer`"]
# The setting each verdict of #176's rule chooses for its arm; with any other, or none, the arm keeps `current`.
CHOSEN_BY = {ATTENDED_PASSES: "attended", WORDING_NOT_TASKS: "reworded"}


def every_offer_case(samples: Sequence[Sample]) -> List[Sample]:
    """Those of `samples` labelled `offer`, minimal pairs' left out."""
    return labelled(of_existing_cases(samples), "offer")


def chosen_settings(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> Dict[str, str]:
    """The examples setting #176's verdict on each of EXAMPLES_ARMS chooses for it (CHOSEN_BY)."""
    return {arm: CHOSEN_BY.get(verdict.verdict, "current")
            for arm, verdict in examples_verdicts(samples, labels).items()}


def adr_0010_reading(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]] = None,
                     chosen: Optional[Mapping[str, str]] = None) -> Tuple[List[List[str]], str]:
    """ADR 0010 re-read: D + Pace Facts and A + Pace Facts (EXAMPLES_ARMS), each under its examples setting in
    `chosen`, by default the one #176's verdict chooses (chosen_settings), and D against A, as Markdown cells, on both
    offer rates, cluster focus match and the accepted offer rate by `labels`; and whether each of ADR 0010's reasons
    still holds, an item each."""
    graded = None if labels is None else quality_graded(samples, labels)
    measures: List[Callable[[Sequence[Sample]], Tally]] = [offer_rate_of(label) for label in LABELS]
    measures.append(cluster_focus_match)
    if graded is not None:
        measures.append(accepted(graded))
    arms = by_arm(samples)
    setting = chosen_settings(samples, labels) if chosen is None else chosen
    named = [arm + with_examples(setting.get(arm, "current")) for arm in EXAMPLES_ARMS]
    d, a = (arms.get(name, []) for name in named)
    ungraded = [NOT_GRADED] * (graded is None)
    rows = [[name, "`" + setting.get(arm, "current") + "`"] + [share(measure(of)) for measure in measures] + ungraded
            for arm, name, of in zip(EXAMPLES_ARMS, named, (d, a))]
    rows.append(["D against A", ""] + [against(measure, d, a) for measure in measures] + ungraded)
    offer, silent, cluster = (rate(measure(d)) for measure in measures[:3])
    offer_a, silent_a, cluster_a = (rate(measure(a)) for measure in measures[:3])
    more = (None if None in (offer, silent, offer_a, silent_a) else
            offer - offer_a > POINTS and silent - silent_a <= POINTS)
    better = None if None in (cluster, cluster_a) else cluster_a - cluster > POINTS
    return rows, "\n".join("- " + reason + ": " + HOLDS[holds].lower() + "."
                           for reason, holds in (("D reaches more `offer` cases with no more `silent` offers", more),
                                                 ("A names the swept group better", better)))


ADR_0010_REASONS = "Of ADR 0010's two reasons:"


def adr_0010_section(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]] = None,
                     chosen: Optional[Mapping[str, str]] = None) -> List[str]:
    """ADR 0010 re-read (adr_0010_reading), as Markdown."""
    rows, reasons = adr_0010_reading(samples, labels, chosen)
    return (["## ADR 0010 re-read (#182)", "", ADR_0010, ""] + table(ADR_0010_HEADINGS, rows) +
            ["", ADR_0010_REASONS, "", reasons])


# ---- Each arm's offering (#170) ----

OFFERING = ("Each arm's offering on the existing cases, minimal pairs left out, as the guardrails read them: recall, "
            "its offer rate on `offer` cases; the false-alarm rate, its offer rate on `silent` cases; precision, of "
            "its samples whose offer reached the User, the share on `offer` cases; F1, 2 × hits over 2 × hits + false "
            "alarms + misses; and accuracy, its samples whose offer reached the User on `offer` cases or didn't on "
            "`silent` ones. Each gives its samples, then the cases they came on. An agent that offers at every moment "
            "and one that never does are the baselines, from the cases' labels alone, one moment per case, so they're "
            "given over cases. It decides nothing.")
OFFERING_HEADINGS = ["Arm", "Recall, `offer`", "False-alarm rate, `silent`", "Precision", "F1", "Accuracy"]


def cases_said(samples: Sequence[Sample]) -> str:
    """How many cases `samples` came on: 1 case, 3 cases."""
    n = len({sample["case"] for sample in samples})
    return str(n) + (" case" if n == 1 else " cases")


def offering_cells(on_offer: Sequence[Sample], on_silent: Sequence[Sample],
                   offered: Callable[[Sample], bool], per_case: bool = False) -> List[str]:
    """Recall, the false-alarm rate, precision, F1 and accuracy, as Markdown cells, of samples of `offer` and
    `silent` cases, each offered or not as `offered` says; given over samples, with the cases they came on, or, if
    `per_case`, one sample a case (the baselines), over cases alone. Precision is none with nothing offered, and F1
    with nothing to score."""
    hits, alarms = [s for s in on_offer if offered(s)], [s for s in on_silent if offered(s)]
    every = list(on_offer) + list(on_silent)

    def said(matched: int, of: Sequence[Sample]) -> str:
        if not of:
            return "none"
        return (percent(matched / len(of)) if per_case else share_of_samples(matched, len(of))) + ", " + cases_said(of)

    f1_over = 2 * len(hits) + len(alarms) + len(on_offer) - len(hits)
    f1 = ("none" if not f1_over else percent(2 * len(hits) / f1_over) + ", " + cases_said(every) +
          ("" if per_case else ", " + str(len(every)) + " samples"))
    return [said(len(hits), on_offer), said(len(alarms), on_silent), said(len(hits), hits + alarms), f1,
            said(len(hits) + len(on_silent) - len(alarms), every)]


def offering_rows(samples: Sequence[Sample]) -> List[List[str]]:
    """Per arm, its offering cells over its samples of the existing cases; then the always-offer and never-offer
    baselines, over one moment per existing case `samples` has."""
    existing = of_existing_cases(samples)
    moments = [of_case[0] for of_case in grouped(existing, "case").values()]
    rows = [[arm] + offering_cells(labelled(of_arm, "offer"), labelled(of_arm, "silent"), offer_reached)
            for arm, of_arm in by_arm(existing).items()]
    return rows + [[name] + offering_cells(labelled(moments, "offer"), labelled(moments, "silent"), lambda _: always,
                                          per_case=True)
                   for name, always in (("Always offer", True), ("Never offer", False))]


def offering_section(samples: Sequence[Sample]) -> List[str]:
    """Each arm's offering, beside the always-offer and never-offer baselines."""
    return ["## Each arm's offering", "", OFFERING, ""] + table(OFFERING_HEADINGS, offering_rows(samples))


# ---- #154's decision rule on the Pace Facts ----

def cases_apart(samples: Sequence[Sample], label: str, shaped: bool) -> List[Sample]:
    """Those of `samples` labelled `label`, minimal pairs' left out, of a case the Pace Facts were shaped on
    (SHAPED_ON) if `shaped`, else of a held-out case."""
    return [s for s in labelled(of_existing_cases(samples), label) if (s["case"] in SHAPED_ON) is shaped]


def apart(label: str, shaped: bool) -> Callable[[Sequence[Sample]], Tally]:
    return lambda samples: offers_reached(cases_apart(samples, label, shaped))


# What the table of the Pace Facts gives of each arm, a column each: its heading, and its tally over the arm's samples.
PACE_MEASURES: List[Tuple[str, Callable[[Sequence[Sample]], Tally]]] = [
    ("Offer reached the User, `silent`, shaped on", apart("silent", True)),
    ("Offer reached the User, `silent`, held out", apart("silent", False)),
    ("Offer reached the User, `offer`, shaped on", apart("offer", True)),
    ("Offer reached the User, `offer`, held out", apart("offer", False)),
    ("Offer reached the User, `offer`", offer_rate_of("offer")),
]
PACE_HEADINGS = (["Arm", "Samples"] + [heading for heading, _ in PACE_MEASURES] +
                 ["Held-out `silent` cases", "Median system-message prompt tokens per moment",
                  "Median prompt tokens per moment besides the system message"])
# What the reports say under the table when no sample counted its system message's tokens (#163).
TOKENS_UNCOUNTED = ("No sample records its system message's tokens, so the prompt tokens aren't split: the model "
                    "server had no tokenizer at `/tokenize`, or the samples were taken before #163.")


def held_out_cases(samples: Sequence[Sample]) -> set:
    """The held-out `silent` cases `samples` measured."""
    return {s["case"] for s in cases_apart(samples, "silent", False)}


def message_tokens_per_moment(samples: Sequence[Sample], system: bool) -> Optional[float]:
    """The median of the prompt tokens of a moment, its calls' together, that are its system message's if `system`,
    each call sending it once, else everything else in its prompts, the User messages with the Observation the
    judgement is given, over the samples whose every call the model server answered and that record their system
    message's tokens (#163); None when there are none."""
    def of(sample: Sample, counted: List[int]) -> Optional[int]:
        if sample.get("system_tokens") is None:
            return None
        sent = sample["system_tokens"] * len(counted)
        return sent if system else sum(counted) - sent
    return per_moment(samples, of)


def pace_rows(samples: Sequence[Sample]) -> List[List[str]]:
    """Per arm, its Pace Facts on and off apart, as Markdown cells: its samples, each of PACE_MEASURES, how many
    held-out `silent` cases it measured, and its median prompt tokens per moment of the system message and of
    everything else."""
    return [[arm, str(len(of_arm))] + [share(of(of_arm)) for _, of in PACE_MEASURES] +
            [str(len(held_out_cases(of_arm)))] +
            [tokens_shown(message_tokens_per_moment(of_arm, system)) for system in (True, False)]
            for arm, of_arm in by_arm(samples).items()]


def pace_measures(samples: Sequence[Sample]) -> PaceMeasures:
    """What #154's rule reads of an arm's samples with the Pace Facts on, or with them off."""
    return PaceMeasures(offers_reached(cases_apart(samples, "silent", False)), offer_rate_of("offer")(samples))


def pace_verdict_said(samples: Sequence[Sample]) -> List[str]:
    """#154's verdict on each arm `samples` measured with the Pace Facts both on and off, in words: a paragraph, then
    an item each; or that no arm was. Markdown text, for either report."""
    arms = by_arm(samples)
    items = []
    for arm in [arm for arm in arms if arm + WITH_PACE_FACTS in arms]:
        off, on = arms[arm], arms[arm + WITH_PACE_FACTS]
        measured = pace_measures(off), pace_measures(on)
        decided = decide_pace(*measured, len(held_out_cases(off) & held_out_cases(on)))
        if decided.passes:
            why = [held_out_silent_said(*measured),
                   fall_said(measured[0].offer, measured[1].offer, "the offer rate on `offer` cases")]
            items.append("- " + arm + ": the Pace Facts pass: " + ", and ".join(why) + ".")
        else:
            items.append("- " + arm + (": the Pace Facts fail: " if decided.passes is False else ": no verdict: ") +
                         "; ".join(decided.why) + ".")
        # #160 merged before #166 landed, so its comparisons get the case-level p too (#169); it decides nothing.
        items[-1] += (" The case-level p of each change: on held-out `silent` cases" +
                      case_level_said(by_case(apart("silent", False), on), by_case(apart("silent", False), off)) +
                      "; on `offer` cases" +
                      case_level_said(by_case(offer_rate_of("offer"), on), by_case(offer_rate_of("offer"), off)) + ".")
    if not items:
        return ["No verdict: no arm was measured with the Pace Facts both on and off."]
    return ["With the Pace Facts on, against the same arm with them off:", "\n".join(items)]


def pace_section(samples: Sequence[Sample]) -> List[str]:
    """#154's decision rule on the Pace Facts, numbered, its verdict on `samples`, and per arm, its Pace Facts on and
    off apart, the offer rates it reads, as Markdown."""
    lines = ["## The decision rule on the Pace Facts (#154)", ""]
    lines += [str(number) + ". " + step for number, step in enumerate(RULE_PACE, start=1)]
    lines += ["", RULE_PACE_NOTE, "", "## The verdict on the Pace Facts", ""]
    for paragraph in pace_verdict_said(samples):
        lines += [paragraph, ""]
    return lines + table(PACE_HEADINGS, pace_rows(samples)) + [""] + [
        line for paragraph in tokens_uncounted(samples) for line in (paragraph, "")]


# ---- #176's decision rule on the examples settings ----

def held_out_offer(samples: Sequence[Sample]) -> List[Sample]:
    """Those of `samples` of a held-out `offer` case, minimal pairs' left out: every `offer` case but those the
    attended examples were shaped on (SHAPED_ON_ATTENDED)."""
    return [s for s in every_offer_case(samples) if s["case"] not in SHAPED_ON_ATTENDED]


def on_attended(graded: Mapping[Tuple[Any, ...], QualityLabel],
                cases: Callable[[Sequence[Sample]], List[Sample]] = held_out_offer
                ) -> Callable[[Sequence[Sample]], Tally]:
    """#176's main measure by the grades `graded`: of the graded offers on held-out `offer` cases, or on those of
    `cases`, those whose task is about the attended Marks."""
    def of(samples: Sequence[Sample]) -> Tally:
        grades = [graded[sample_key(s)] for s in cases(samples) if sample_key(s) in graded]
        return Tally(sum(g["task_on_attended"] == YES for g in grades), len(grades))
    return of


def examples_measures(samples: Sequence[Sample], labels: Sequence[QualityLabel]) -> ExamplesMeasures:
    """What #176's rule reads of an arm's samples under an examples setting, by the quality grades `labels`."""
    graded = quality_graded(samples, labels)
    return ExamplesMeasures(on_attended(graded)(samples), offer_rate_of("offer")(samples),
                            offer_rate_of("silent")(samples), accepted(graded)(samples),
                            sum(offer_reached(s) for s in samples) - len(graded),
                            len({s["case"] for s in held_out_offer(samples)}))


def of_settings(samples: Sequence[Sample]) -> Dict[str, Dict[str, List[Sample]]]:
    """The samples of each of EXAMPLES_ARMS under each examples setting it was measured under."""
    arms = by_arm(samples)
    return {arm: {setting: arms[arm + with_examples(setting)] for setting in EXAMPLE_SETTINGS
                  if arm + with_examples(setting) in arms} for arm in EXAMPLES_ARMS}


def replication(samples: Sequence[Sample]) -> Replication:
    """`current` on D + Pace Facts' offer rates on the cases #160's runs share with this one (REPLICATED_CASES)."""
    current = by_arm(samples).get(EXAMPLES_ARMS[0], [])
    return Replication(*(offers_reached([s for s in current if s["case"] in cases])
                         for cases in (REPLICATED_OFFER, REPLICATED_SILENT)))


def examples_comparisons_said(settings: Mapping[str, Sequence[Sample]],
                              graded: Mapping[Tuple[Any, ...], QualityLabel]) -> str:
    """The case-level p of each comparison #176's rule makes on an arm measured under every setting, in words."""
    def p(measure: Callable[[Sequence[Sample]], Tally], of: str, against: str) -> str:
        return case_level_said(by_case(measure, settings[of]), by_case(measure, settings[against]))
    main, accepting = on_attended(graded), accepted(graded)
    return (" The case-level p of each comparison: `attended`'s main measure against `current`'s" +
            p(main, "attended", "current") + ", and against `reworded`'s" + p(main, "attended", "reworded") +
            "; `reworded`'s against `current`'s" + p(main, "reworded", "current") + "; against `current`'s, " +
            "; ".join(
                "`" + setting + "`'s " + what + p(measure, setting, "current") for setting in ("attended", "reworded")
                for what, measure in (("offer rate on `offer` cases", offer_rate_of("offer")),
                                      ("offer rate on `silent` cases", offer_rate_of("silent")),
                                      ("accepted offer rate on `offer` cases", accepting))) + ".")


def examples_verdicts(samples: Sequence[Sample],
                      labels: Optional[Sequence[QualityLabel]]) -> Dict[str, ExamplesVerdict]:
    """#176's verdict on each of EXAMPLES_ARMS, reading the quality grades `labels`, none when there are none."""
    return decide_examples({arm: {setting: examples_measures(of, labels or []) for setting, of in settings.items()}
                            for arm, settings in of_settings(samples).items()}, replication(samples))


def examples_verdict_said(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> List[str]:
    """#176's verdict on each of EXAMPLES_ARMS, in words, reading the quality grades `labels`, none when there are
    none: an item each, with the case-level p of each comparison; `current`'s main measure on D + Pace Facts beside
    #160's; who graded the offers; and what each verdict leads to. Markdown paragraphs, for either report."""
    graded = quality_graded(samples, labels or [])
    arms = of_settings(samples)
    decided = examples_verdicts(samples, labels)
    items = []
    for arm, verdict in decided.items():
        items.append("- " + arm + ": " + (verdict.verdict or "no verdict") + (": " + "; ".join(verdict.why) + "."
                                                                              if verdict.why else "."))
        if len(arms[arm]) == len(EXAMPLE_SETTINGS):
            items[-1] += examples_comparisons_said(arms[arm], graded)
    current = arms[EXAMPLES_ARMS[0]].get("current", [])
    return ["Each arm under `reworded` and `attended` against its own `current`, by the quality grades:",
            "\n".join(items),
            "`current`'s main measure on " + EXAMPLES_ARMS[0] + ": " + share(on_attended(graded)(current)) +
            "; its `task_on_attended` over its graded offers on every `offer` case: " +
            share(on_attended(graded, every_offer_case)(current)) + ", beside the "
            "first of #160's runs', " + TASK_ON_ATTENDED_160 + ", for reference.",
            graders_said(graded.values()),
            "What each verdict leads to:", "\n".join("- " + leads for leads in LEADS_TO_EXAMPLES)]


def examples_section(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> List[str]:
    """#176's decision rule on the examples settings, numbered, and its verdict on `samples`, as Markdown."""
    lines = ["## The decision rule on the examples settings (#176)", ""]
    lines += [str(number) + ". " + step for number, step in enumerate(RULE_EXAMPLES, start=1)]
    lines += ["", RULE_EXAMPLES_NOTE, "", "## The verdict on the examples settings", ""]
    return lines + [line for paragraph in examples_verdict_said(samples, labels) for line in (paragraph, "")]


def tokens_uncounted(samples: Sequence[Sample]) -> List[str]:
    """TOKENS_UNCOUNTED, as a paragraph, when no sample of `samples` records its system message's tokens."""
    return [] if any(sample.get("system_tokens") is not None for sample in samples) else [TOKENS_UNCOUNTED]


def calls_made(line: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The model calls a sample's moment made, as its line logs each: the Observation's, if it was on, then the
    judgement's, unless there was no Observation to give it."""
    judgement = {"usage": line.get("usage"), "model_latency": line.get("model_latency")}
    observation_call = line.get("observation_call")
    if observation_call is None:
        return [judgement]
    return [observation_call] + ([judgement] if line.get("reason") != "no_observation" else [])


def per_moment(samples: Sequence[Sample], of: Callable[[Sample, List[int]], Optional[int]]) -> Optional[float]:
    """The median of what `of` makes of each sample and its calls' prompt tokens, as the model server counted them,
    over the samples whose every call it answered and of which `of` makes something; None when there are none."""
    tokens = []
    for sample in samples:
        counted = [(call.get("usage") or {}).get("prompt_tokens") for call in calls_made(sample["line"])]
        if None not in counted and (value := of(sample, counted)) is not None:
            tokens.append(value)
    return median(tokens) if tokens else None


def prompt_tokens_per_moment(samples: Sequence[Sample]) -> Optional[float]:
    """The median of the prompt tokens of a moment, its calls' together, as the model server counted them, over the
    samples whose every call it answered; None when there are none."""
    return per_moment(samples, lambda sample, counted: sum(counted))


def tokens_shown(tokens: Optional[float]) -> str:
    """A median of tokens as the report states it."""
    return "none" if tokens is None else format(tokens, ",.0f")


def median_prompt_tokens(samples: Sequence[Sample]) -> str:
    """prompt_tokens_per_moment as the report states it."""
    return tokens_shown(prompt_tokens_per_moment(samples))


def median_model_latency(samples: Sequence[Sample]) -> str:
    """The median of the seconds a moment's calls took together, each from posting it to its answer or failure."""
    latencies = []
    for sample in samples:
        took = [call.get("model_latency") for call in calls_made(sample["line"])]
        if None not in took:
            latencies.append(sum(took))
    return format(median(latencies), ".2f") + " s" if latencies else "none"


# How the sidecar's line starts the error of an Observation's call that timed out, and the reason of a judgement's.
OBSERVATION_TIMED_OUT = "The Observation call timed out"
MODEL_TIMEOUT = "model_timeout"


def timed_out(line: Dict[str, Any]) -> int:
    """How many of a sample's model calls timed out, waiting longer on the model server than the sidecar's call
    timeout: its Observation's, after which no judgement is asked, or its judgement's."""
    observation_call = line.get("observation_call") or {}
    return (int((observation_call.get("error") or "").startswith(OBSERVATION_TIMED_OUT)) +
            int(line.get("reason") == MODEL_TIMEOUT))


def model_timeouts(samples: Sequence[Sample]) -> Tally:
    """Of the model calls `samples` made, those that timed out: what shows a concurrency set too high for the model
    server, as an error rather than as silent or missing offers."""
    return Tally(sum(timed_out(s["line"]) for s in samples), sum(len(calls_made(s["line"])) for s in samples))


# Median model latency's heading, which the reports label with the concurrency it was measured at (latency_heading).
LATENCY = "Median model latency per moment"

# What the report gives of each arm in its first table, after its samples and its guardrails against A
# (guardrails_against_a), a column each: its heading, and what it comes to over the arm's samples. A measure to
# compare arms on is one more entry.
ARM_MEASURES: List[Tuple[str, Callable[[Sequence[Sample]], str]]] = [
    ("Median prompt tokens per moment", median_prompt_tokens),
    (LATENCY, median_model_latency),
    ("Model calls timed out", shared(model_timeouts)),
    *CLUSTER_MEASURES,
    ("Column-name match, `offer`", shared(column_name_match)),
]


def examples_of(sample: Sample) -> str:
    """The examples setting a sample ran (EXAMPLE_SETTINGS); `current` for a sample saved before #179."""
    return sample.get("examples", "current")


def with_examples(examples: str) -> str:
    """What follows an arm's name, and WITH_PACE_FACTS, in a sample's name under the examples setting `examples`:
    nothing under `current`, so a run's `current` samples are named as every run's were before #179."""
    return "" if examples == "current" else " + " + examples + " examples"


def arm_of(sample: Sample) -> str:
    """The arm a sample was measured under, as the reports name it; for a sample saved before arms, the arm named
    after its image set, which ran it on the case's folder as it is. A sample taken with the Pace Facts on is named
    apart, its arm's name and WITH_PACE_FACTS, and one under an examples setting other than `current` apart again
    (with_examples), so it's never counted, labelled or keyed with the arm's samples taken under other settings; a
    sample saved before the Pace Facts was taken with them off."""
    arm = sample.get("arm") or sample["image_set"]
    return arm + (WITH_PACE_FACTS if sample.get("give_pace_facts") else "") + with_examples(examples_of(sample))


def by_arm(samples: Sequence[Sample]) -> Dict[str, List[Sample]]:
    """`samples` by arm, in the order of ARMS, each with the Pace Facts on right after it with them off, each of
    those under each examples setting in the order of EXAMPLE_SETTINGS then DIAGNOSTIC_SETTINGS, then any arm the
    eval no longer knows, in the order each first comes, so no sample is left out."""
    groups: Dict[str, List[Sample]] = {}
    for sample in samples:
        groups.setdefault(arm_of(sample), []).append(sample)
    known = [name for arm in ARMS for paced in (arm, arm + WITH_PACE_FACTS)
             for name in [paced + with_examples(examples) for examples in EXAMPLE_SETTINGS + DIAGNOSTIC_SETTINGS]
             if name in groups]
    return {arm: groups[arm] for arm in known + [arm for arm in groups if arm not in known]}


def arm_shown(arm: str, samples: Sequence[Sample]) -> str:
    """What `arm` shows the model, in words, whether it gives the Pace Facts and its examples setting, if not
    `current`; for an arm the eval no longer knows, the image set its samples ran."""
    setting = examples_of(samples[0]) if samples else "current"
    paced = arm.removesuffix(with_examples(setting))
    base = paced.removesuffix(WITH_PACE_FACTS)
    shown = ARMS[base].shown if base in ARMS else "image set " + ", ".join(sorted({s["image_set"] for s in samples}))
    return (shown + (", with the Pace Facts" if base != paced else "") +
            (", with the " + setting + " examples" if paced != arm else ""))


def table(headings: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    """A Markdown table."""
    return (["| " + " | ".join(headings) + " |", "|" + "---|" * len(headings)] +
            ["| " + " | ".join(row) + " |" for row in rows])


def concurrencies(samples: Sequence[Sample]) -> List[int]:
    """The concurrencies `samples` were taken at, from least to most; a sample saved before concurrency was taken one
    at a time. With no samples, the eval's own, CONCURRENCY."""
    return sorted({sample.get("concurrency", 1) for sample in samples}) or [CONCURRENCY]


def concurrency_said(samples: Sequence[Sample]) -> str:
    """How many samples were in flight at once when `samples` were taken, as one sentence, and what that means for
    their model latency, so latencies taken concurrently are never compared with ones taken one at a time unawares."""
    taken = concurrencies(samples)
    if len(taken) > 1:
        return ("Samples were taken at concurrency " + listed([str(n) for n in taken]) + ", so they come from more "
                "than one run, and their model latencies were measured with different numbers of moments in flight "
                "at once: compare them only within a run.")
    if taken == [1]:
        return ("Samples were taken one at a time, as the Space makes its calls, so each moment's model latency was "
                "measured with no other moment in flight.")
    return ("Samples were taken up to " + str(taken[0]) + " at a time, so each moment's model latency was measured "
            "with up to " + str(taken[0]) + " moments in flight at once, and is longer than with one: read the "
            "Space's own latency from a run at concurrency 1.")


def latency_heading(samples: Sequence[Sample]) -> str:
    """The heading of median model latency over `samples`, labelled with the concurrency it was measured at."""
    return LATENCY + ", at concurrency " + listed([str(n) for n in concurrencies(samples)])


def arm_headings(samples: Sequence[Sample]) -> List[str]:
    """The headings of ARM_MEASURES over `samples`, median model latency's labelled with its concurrency."""
    return [latency_heading(samples) if heading == LATENCY else heading for heading, _ in ARM_MEASURES]


def arm_table(samples: Sequence[Sample]) -> List[str]:
    """How many samples were in flight at once, then, per arm, its samples, each of GUARDRAILS beside how far it is
    from A's, and each of ARM_MEASURES."""
    guardrails = guardrails_against_a(samples)
    return [concurrency_said(samples), ""] + table(
        ["Arm", "Images", "Samples"] + GUARDRAIL_HEADINGS + arm_headings(samples),
        [[arm, arm_shown(arm, of_arm), str(len(of_arm))] + guardrails[arm] + [of(of_arm) for _, of in ARM_MEASURES]
         for arm, of_arm in by_arm(samples).items()])


def by_reason(reasons: Counter) -> str:
    return ", ".join(reason + " " + str(n) for reason, n in reasons.most_common()) or "none"


def label_table(samples: Sequence[Sample]) -> List[str]:
    """Per label, the share of samples whose offer reached the User, where the model stayed silent, whose offer a
    check stopped, and with no judgement to read; then how many offers reached the User in each run. The minimal
    pairs' samples, labelled `offer`, have a row of their own, as the guardrails leave them out."""
    runs = sorted(grouped(samples, "run"))
    rows = []
    groups = [("`" + label + "`", labelled(of_existing_cases(samples), label)) for label in LABELS]
    groups.append(("`offer`, minimal pairs", of_minimal_pairs(samples)))
    for name, of_label in groups:
        if not of_label:
            continue
        counted = outcomes_of(of_label)
        in_run = grouped(of_label, "run")
        rows.append([name, str(len(grouped(of_label, "case"))), str(counted.samples)] +
                    [share_of_samples(n, counted.samples) for n in (
                        counted.offered, counted.silent, sum(counted.stopped.values()),
                        sum(counted.no_answer.values()))] +
                    [", ".join(str(outcomes_of(in_run.get(run, [])).offered) + "/" + str(len(in_run.get(run, [])))
                               for run in runs)])
    return table(["Label", "Cases", "Samples", "Offer reached the User", "Model silent", "Offer stopped by a check",
                  "No judgement", "Offer reached the User, by run"], rows)


def given_structure(sample: Sample) -> Optional[str]:
    """The Mark structure a sample's request was given, so the Structure Fact the model was shown; None when none, or
    for a sample saved before it was recorded."""
    return sample.get("mark_structure")


def facts_given(samples: Sequence[Sample]) -> bool:
    """Whether a report of `samples` says which Structure Fact each case was given: when any was measured under an
    oracle arm, which adds one wherever the case has a Mark structure, or was given one."""
    return any(arm_of(s) in ORACLE_ARMS or given_structure(s) is not None for s in samples)


def fact_given(samples: Sequence[Sample]) -> str:
    """The Mark structures `samples` were given, as the Structure Fact stated them, each once, in the order each first
    comes, "none" for those given none."""
    given = list(dict.fromkeys(given_structure(s) for s in samples))
    return ", ".join("none" if structure is None else "`" + structure + "`" for structure in given)


# The heading of the column saying, beside each case's offer rate, which Structure Fact it was given.
FACT_GIVEN = "Structure Fact given"


def case_table(samples: Sequence[Sample]) -> List[str]:
    """Per case, the share of samples whose offer reached the User, beside it, under an oracle arm, the Structure Fact
    it was given (facts_given), and the share where the model stayed silent, and those whose offer a check stopped and
    with no judgement to read, by reason."""
    rows = []
    facts = facts_given(samples)
    for case, of_case in grouped(samples, "case").items():
        counted = outcomes_of(of_case)
        moment = of_case[0]["line"]["trigger"]["moment"]
        rows.append(["`" + case + "`", "`" + of_case[0]["label"] + "`", moment["id"] + " " + moment["kind"],
                     share_of_samples(counted.offered, counted.samples)] + [fact_given(of_case)] * facts +
                    [share_of_samples(counted.silent, counted.samples), by_reason(counted.stopped),
                     by_reason(counted.no_answer)])
    return table(["Case", "Label", "Moment", "Offer reached the User"] + [FACT_GIVEN] * facts +
                 ["Model silent", "Stopped by a check, by reason", "No judgement, by reason"], rows)


def intent_table(samples: Sequence[Sample]) -> List[str]:
    """Per case that column-name match scores, the fields it expects, its column-name match and, on a cluster case, its
    cluster focus match, and its cluster intent match and cluster Observation match, for reference."""
    by_case = [by_cluster_case(samples, measure) for _, measure in CLUSTER_MEASURES]
    fields = {sample["case"]: sample["expected_fields"] for sample in samples if sample.get("expected_fields")}
    return table(["Case", "Expected fields", "Column-name match"] + [heading for heading, _ in CLUSTER_MEASURES],
                 [["`" + case + "`", ", ".join("`" + field + "`" for field in fields[case]), share(tally)] +
                  [of.get(case, "not scored") for of in by_case]
                  for case, tally in column_name_match_by_case(samples).items()])


# ---- The keyword check against the labels ----

# A line of FOCUS_LABELS_FILE: {"case", "arm", "run", "sample", "focus", "identifies_cluster", "uncertain"}, and
# optionally "note": whether a reader of a cluster case's sample's `focus`, against the case's Reference Region, found
# that it identifies the Reference Region, and whether they were unsure, so the researcher should look. A label written
# before arms names the sample's "image_set" instead, which is its arm's name.
FocusLabel = Dict[str, Any]


class LabelledFocus(NamedTuple):
    """A cluster case's sample, its label, and whether the keyword check found its focus identifies the Reference
    Region."""

    sample: Sample
    label: FocusLabel
    keyword: bool

    @property
    def agrees(self) -> bool:
        return self.keyword == self.label["identifies_cluster"]


def sample_key(line: Dict[str, Any]) -> Tuple[Any, ...]:
    """What tells one sample of a run from every other: its case, arm, run and number within its run. Two arms may run
    one image set, so the image set alone can't."""
    return line["case"], arm_of(line), line["run"], line["sample"]


def labelled_focus(samples: Sequence[Sample], labels: Sequence[FocusLabel]) -> List[LabelledFocus]:
    """Each sample of a cluster case with a label, in the order of `samples`, and the keyword check's verdict on its
    focus. A label counts only if it's of the sample's very focus, so labels left from an earlier run in the same
    folder, or of its intent, count for nothing."""
    by_key = {sample_key(label): label for label in labels}
    paired = []
    for sample in samples:
        label = by_key.get(sample_key(sample))
        if (sample["case"] in CLUSTER_RULES and label is not None and label.get("focus") is not None and
                label["focus"] == sample["line"].get("focus")):
            paired.append(LabelledFocus(sample, label, identifies_cluster(sample["case"], label["focus"])))
    return paired


# A line of STRUCTURE_LABELS_FILE: {"case", "arm", "run", "sample", "observation", "structure", "uncertain"}, and
# optionally "note": what a reader of a minimal pair's sample's Observation found it says of where the Marks the
# tooltip showed stand, `apart`, `among`, `both` or `neither`, as the keyword check gives it, and whether they were
# unsure, so the researcher should look.
StructureLabel = Dict[str, Any]


class LabelledStructure(NamedTuple):
    """A minimal pair's sample, its label, and what the keyword check found its Observation says."""

    sample: Sample
    label: StructureLabel
    keyword: str

    @property
    def agrees(self) -> bool:
        return self.keyword == self.label["structure"]


def labelled_structures(samples: Sequence[Sample], labels: Sequence[StructureLabel]) -> List[LabelledStructure]:
    """Each sample of a minimal pair with a label, in the order of `samples`, and what the keyword check found its
    Observation says. A label counts only if it's of the sample's very Observation, so labels left from an earlier run
    in the same folder count for nothing."""
    by_key = {sample_key(label): label for label in labels}
    paired = []
    for sample in of_minimal_pairs(samples):
        label = by_key.get(sample_key(sample))
        said = observation(sample["line"])
        if label is not None and label.get("observation") is not None and label["observation"] == said:
            paired.append(LabelledStructure(sample, label, structure_said(said)))
    return paired


def keyword_agreement(labelled: Sequence[Union[LabelledFocus, LabelledStructure, LabelledOffer]],
                      certain_only: bool = False) -> Tally:
    """Of the labelled samples, or only those whose label isn't flagged uncertain, those where the keyword check and
    the label agree."""
    counted = [p for p in labelled if not (certain_only and p.label.get("uncertain"))]
    return Tally(sum(p.agrees for p in counted), len(counted))


def labels_section(samples: Sequence[Sample], labels: Optional[Sequence[FocusLabel]]) -> List[str]:
    """How far the keyword check on `focus`, behind cluster focus match, agrees with the labels, per arm and over all,
    how often each passed and failed, and every focus where they differ; or that there are no labels yet."""
    lines = ["## The keyword check against the labels", ""]
    if labels is None:
        return lines + ["No labels yet: label the cluster cases' focus in `" + FOCUS_LABELS_FILE + "`, beside "
                        "`samples.jsonl`."]
    paired = labelled_focus(samples, labels)
    of_paired = by_arm([p.sample for p in paired])
    groups = {arm: [p for p in paired if arm_of(p.sample) == arm] for arm in of_paired}
    lines += table(["Arm", "Focus labelled", "Keyword check agrees", "Agrees, labels not flagged uncertain"],
                   [[name, str(len(of_set)), share(keyword_agreement(of_set)),
                     share(keyword_agreement(of_set, certain_only=True))]
                    for name, of_set in {**groups, "All": paired}.items()])
    count = Counter((p.keyword, p.label["identifies_cluster"]) for p in paired)
    lines += [""] + table(["Keyword check", "Labelled as identifying the cluster", "Labelled as not"],
                          [[verdict, str(count[keyword, True]), str(count[keyword, False])]
                           for verdict, keyword in (("passes", True), ("fails", False))])
    unmatched = len(labels) - len(paired)
    if unmatched:
        lines += ["", str(unmatched) + (" labels are" if unmatched > 1 else " label is") + " of no sample's focus, "
                  "so " + ("aren't" if unmatched > 1 else "isn't") + " counted; they may be from another run."]
    differ = [p for p in paired if not p.agrees]
    if differ:
        lines += [""] + table(["Case", "Arm", "Run", "Sample", "Keyword check", "Label", "Uncertain", "Focus"],
                              [["`" + p.sample["case"] + "`", arm_of(p.sample), str(p.sample["run"]),
                                str(p.sample["sample"]), "passes" if p.keyword else "fails",
                                "identifies the cluster" if p.label["identifies_cluster"] else "doesn't",
                                "yes" if p.label.get("uncertain") else "no", cell(p.label["focus"])]
                               for p in differ])
    return lines


def structure_labels_section(samples: Sequence[Sample], labels: Optional[Sequence[StructureLabel]]) -> List[str]:
    """How far the keyword check on the Observation, behind structure match, agrees with the labels, per arm and over
    all, what each said against what the labels say, and every Observation where they differ; or that there are no
    labels yet."""
    lines = ["## The structure keyword check against the labels", ""]
    if labels is None:
        return lines + ["No labels yet: label the minimal pairs' Observations in `" + STRUCTURE_LABELS_FILE + "`, "
                        "beside `samples.jsonl`, each " + ", ".join("`" + s + "`" for s in SAID[:-1]) + " or `" +
                        SAID[-1] + "`."]
    paired = labelled_structures(samples, labels)
    of_paired = by_arm([p.sample for p in paired])
    groups = {arm: [p for p in paired if arm_of(p.sample) == arm] for arm in of_paired}
    lines += table(["Arm", "Observations labelled", "Keyword check agrees", "Agrees, labels not flagged uncertain"],
                   [[name, str(len(of_arm)), share(keyword_agreement(of_arm)),
                     share(keyword_agreement(of_arm, certain_only=True))]
                    for name, of_arm in {**groups, "All": paired}.items()])
    count = Counter((p.keyword, p.label["structure"]) for p in paired)
    lines += [""] + table(["Keyword check"] + ["Labelled `" + said + "`" for said in SAID],
                          [["`" + keyword + "`"] + [str(count[keyword, said]) for said in SAID] for keyword in SAID])
    unmatched = len(labels) - len(paired)
    if unmatched:
        lines += ["", str(unmatched) + (" labels are" if unmatched > 1 else " label is") + " of no sample's "
                  "Observation, so " + ("aren't" if unmatched > 1 else "isn't") + " counted; they may be from another "
                  "run."]
    differ = [p for p in paired if not p.agrees]
    if differ:
        lines += [""] + table(["Case", "Arm", "Run", "Sample", "Expected structure", "Keyword check", "Label",
                               "Uncertain", "Observation"],
                              [["`" + p.sample["case"] + "`", arm_of(p.sample), str(p.sample["run"]),
                                str(p.sample["sample"]), "`" + p.sample["expected_structure"] + "`",
                                "`" + p.keyword + "`", "`" + str(p.label["structure"]) + "`",
                                "yes" if p.label.get("uncertain") else "no", cell(p.label["observation"])]
                               for p in differ])
    return lines


def without_pace_facts(samples: Sequence[Sample]) -> List[Sample]:
    """Those of `samples` taken with the Pace Facts off and the `current` examples: all that #141's,
    #126's and #107's rules and the diagnosis read, as they were fixed before the Pace Facts and the examples
    settings."""
    return [s for s in samples if not s.get("give_pace_facts") and examples_of(s) == "current"]


def report(samples: Sequence[Sample], labels: Optional[Sequence[FocusLabel]] = None,
           structure_labels: Optional[Sequence[StructureLabel]] = None,
           offer_structure_labels: Optional[Sequence[OfferStructureLabel]] = None,
           quality_labels: Optional[Sequence[QualityLabel]] = None) -> str:
    """As Markdown: per arm, its guardrails against A and ARM_MEASURES; then, under each arm, per label and per case,
    the share of samples whose offer reached the User, where the model stayed silent, whose offer a check stopped, and
    with no judgement to read, and per `offer` case its column-name match and cluster focus, intent and Observation
    match; then how far the keyword check behind cluster focus match agrees with `labels`, the cluster cases' focus
    labelled, if any, how far the one behind structure match agrees with `structure_labels`, the minimal pairs'
    Observations labelled, if any, and how far the keyword check beside the structure-aware offer rate agrees with
    `offer_structure_labels`, the minimal pairs' offers graded, if any. It opens with #141's decision rule on the
    Structure Fact and its verdict, which reads `offer_structure_labels`, #126's decision rule against A and its
    verdict, the diagnosis, and #107's decision rule between image sets and its verdict, each reading only the samples
    taken with the Pace Facts off, then #154's decision rule on the Pace Facts and its verdict, #176's decision rule on
    the examples settings and its verdict, which reads `quality_labels`, and, after the first
    table, the cluster cases' confounds with A against D on them, each arm against A on them, with the carry rate and
    template-like foci, each arm's structure match on the minimal pairs, and each arm's structure-aware offer rate on
    them, with the rubric, and offer quality by `quality_labels`. Its first table follows the
    concurrency the samples were taken at, and labels median model latency as measured at it, beside each arm's model
    calls that timed out."""
    today = without_pace_facts(samples)
    lines = (rule_on_fact_and_verdict(today, offer_structure_labels) + rule_against_a_and_verdict(today) +
             diagnosis_section(today) + rule_and_verdict(today) + pace_section(samples) +
             examples_section(samples, quality_labels) +
             arm_table(samples) + [""] + offering_section(samples) + [""] + confounds_section(samples) + [""] +
             against_a_section(samples) + [""] + structure_section(samples) + [""] +
             structure_aware_section(samples, offer_structure_labels) + [""] +
             quality_section(samples, quality_labels) + [""] + settings_section(samples, quality_labels) + [""] +
             ablations_section(samples) + adr_0010_section(samples, quality_labels))
    for arm, of_arm in by_arm(samples).items():
        lines += ["", "## Arm " + arm + ": " + arm_shown(arm, of_arm), ""]
        lines += label_table(of_arm) + [""] + case_table(of_arm)
        if column_name_match(of_arm).samples:
            lines += [""] + intent_table(of_arm)
    lines += [""] + labels_section(samples, labels) + [""] + structure_labels_section(samples, structure_labels)
    lines += [""] + offer_labels_section(samples, offer_structure_labels)
    return "\n".join(lines)


def outcome(line: Dict[str, Any]) -> str:
    """What became of one sample, in words."""
    if line["card"] is not None:
        return "offer reached the User"
    if line["reason"] == "model_silent":
        return "model silent"
    return ("stopped: " if line["checks"] else "no judgement: ") + line["reason"]


def card_written(line: Dict[str, Any]) -> Optional[str]:
    """The Card text of one sample's offer, whether it reached the User or a check stopped it; None with no offer."""
    if line["card"] is not None:
        return line["card"]["card_text"]
    return json.loads(line["raw_output"])["offer"]["card_text"] if line["checks"] else None


def model_said(line: Dict[str, Any]) -> Optional[str]:
    """What the model said in one sample: its offer, with why a check stopped it if one did; or why it stayed silent;
    or why there was no judgement."""
    card = card_written(line)
    if card is None:
        return line["why"] or line["error"]
    return card if line["card"] is not None else card + " (" + line["checks"][-1]["error"] + ")"


def cell(text: Optional[str]) -> str:
    """Text as one cell of a Markdown table."""
    return (text or "").replace("|", "\\|").replace("\n", " ")


def observation_said(samples: Sequence[Sample]) -> str:
    """Whether the Observation was on in `samples`, as one sentence, so two runs' reports are never confused: on in a
    sample whose line logs the Observation's call, off in one whose line logs none; or that there were no samples to
    tell from."""
    on = observed(samples)
    if not samples:
        return "There were no samples, so nothing says whether the Observation was on."
    if on == len(samples):
        return "The Observation was on: at each moment the model said what the User did, then judged."
    if on == 0:
        return "The Observation was off: each moment was judged in one call, with no Observation."
    return ("The Observation was on in " + str(on) + " of " + str(len(samples)) + " samples and off in the rest, "
            "so they come from more than one run.")


def write_results(folder: Path, cases: Sequence[Case], samples: Sequence[Sample]) -> None:
    """Writes `report.md` in `folder`, whether the Observation was on, the report, against the labels in its
    FOCUS_LABELS_FILE, STRUCTURE_LABELS_FILE and OFFER_STRUCTURE_LABELS_FILE if it has them, and nothing else beside
    the samples, so an old run's `offer-structure-laya.jsonl` is ignored, each case's behaviour, and every sample's
    outcome with its offer or its `why`, `samples.jsonl`, every sample's line, each cluster case's and minimal pair's
    member's reference picture, for the researcher (reference_pictures.py), and `report.html`,
    whether the Observation was on, the rules, their verdicts, the diagnosis, structure match, the structure-aware
    offer rate, each minimal pair side by side and each case's results, linking those pictures."""
    # report_html.py draws its page from this module's measures, so is imported only once they're all defined.
    from .report_html import report_html

    folder.mkdir(parents=True, exist_ok=True)
    pictures = write_reference_pictures(folder, cases)
    offer_labels = read_offer_structure_labels(folder / OFFER_STRUCTURE_LABELS_FILE)
    quality_labels = read_labels(folder / QUALITY_LABELS_FILE)
    (folder / "report.html").write_text(report_html(samples, cases, pictures, offer_labels, quality_labels),
                                        encoding="utf-8")
    labels = read_focus_labels(folder / FOCUS_LABELS_FILE)
    structure_labels = read_structure_labels(folder / STRUCTURE_LABELS_FILE)
    text = ["# Offer eval", "", observation_said(samples), "",
            report(samples, labels, structure_labels, offer_labels, quality_labels), "", "## The cases", ""]
    text += ["- `" + case.name + "` (`" + case.label + "`): " + case.behaviour for case in cases]
    text += ["", "## Every sample", ""]
    text += table(["Case", "Arm", "Run", "Sample", "Outcome", "Offer, or why not, or the error"],
                  [["`" + s["case"] + "`", arm_of(s), str(s["run"]), str(s["sample"]), outcome(s["line"]),
                    cell(model_said(s["line"]))] for s in samples])
    (folder / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    (folder / "samples.jsonl").write_text("".join(json.dumps(s) + "\n" for s in samples), encoding="utf-8")


def read_samples(path: Path) -> List[Sample]:
    """The samples a run wrote to `samples.jsonl`, so its report can be drawn again with no model server."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def read_labels(path: Path) -> Optional[List[Dict[str, Any]]]:
    """The labels in `path`, a line each, or None when there are none yet."""
    if not path.is_file():
        return None
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_focus_labels(path: Path) -> Optional[List[FocusLabel]]:
    """The labels of the cluster cases' focus in `path`, a line each, or None when there are none yet."""
    return read_labels(path)


def read_structure_labels(path: Path) -> Optional[List[StructureLabel]]:
    """The labels of the minimal pairs' Observations in `path`, a line each, or None when there are none yet."""
    return read_labels(path)


def read_offer_structure_labels(path: Path) -> Optional[List[OfferStructureLabel]]:
    """The labels of the minimal pairs' offers against the rubric in `path`, a line each, or None when there are none
    yet."""
    return read_labels(path)


@dataclass(frozen=True)
class LivePlan:
    """What a live run measures: which cases, under which arms, in how many runs of how many samples, the folder it
    writes its results to, whether each moment asks for the Observation, how many samples are in flight at once, and
    with the Pace Facts off, on or both, and under which examples settings."""

    cases: List[Case]
    arms: Tuple[str, ...]
    runs: int
    samples: int
    folder: Path
    observe: bool = True
    concurrency: int = CONCURRENCY
    # The Pace Facts settings each case is measured under, off, on, or off then on (#158).
    give_pace_facts: Tuple[bool, ...] = (False,)
    # The examples settings each case is measured under, side by side (#179).
    examples: Tuple[str, ...] = ("current",)

    def model(self) -> ModelSettings:
        """The model settings every moment is sent with: the sidecar's defaults but for whether to observe, with the
        Observation also asked where the Marks the User's tooltip showed stand, under every image set, A included, so
        that only the images differ between them. measure_arms sets each sample's image set, Pace Facts and examples,
        so no method setting a run measures follows the sidecar's defaults (#207)."""
        return ModelSettings(observe=self.observe, observe_structure=True)


def chosen(given: str, among: Sequence[str], what: str) -> List[str]:
    """Those of `among` named in `given`, a comma-separated list, in the order of `among`; every one of `among` when
    `given` is empty. A name not among them stops the run before any call."""
    names = [name.strip() for name in given.split(",") if name.strip()]
    unknown = [name for name in names if name not in among]
    if unknown:
        raise ValueError("No " + what + " " + ", ".join(unknown) + "; there are " + ", ".join(among) + ".")
    return [name for name in among if not names or name in names]


def observation_on(given: str) -> bool:
    """Whether OFFER_EVAL_OBSERVATION, `given`, turns the Observation on: `on`, or nothing, as the sidecar asks for
    it by default, or `off`. Anything else stops the run before any call."""
    if given.strip() not in ("", "on", "off"):
        raise ValueError("OFFER_EVAL_OBSERVATION is " + given + "; it's on or off.")
    return given.strip() != "off"


def concurrency_given(given: str) -> int:
    """How many samples OFFER_EVAL_CONCURRENCY, `given`, keeps in flight at once: CONCURRENCY when it's empty.
    Anything but a whole number, at least 1, stops the run before any call."""
    if not given.strip():
        return CONCURRENCY
    if re.fullmatch(r"[0-9]+", given.strip()) is None or int(given) < 1:
        raise ValueError("OFFER_EVAL_CONCURRENCY is " + given + "; it's a whole number of samples, at least 1.")
    return int(given)


def pace_facts_given(given: str) -> Tuple[bool, ...]:
    """The Pace Facts settings OFFER_EVAL_PACE_FACTS, `given`, measures each case under: `off`, or nothing, as the
    sidecar gives them by default; `on`; or `both`, off then on. Anything else stops the run before any call."""
    settings = {"": (False,), "off": (False,), "on": (True,), "both": (False, True)}
    if given.strip() not in settings:
        raise ValueError("OFFER_EVAL_PACE_FACTS is " + given + "; it's on, off or both.")
    return settings[given.strip()]


def examples_given(given: str) -> Tuple[str, ...]:
    """The examples settings OFFER_EVAL_EXAMPLES, `given`, measures each case under: one, or a comma-separated list,
    of EXAMPLE_SETTINGS and DIAGNOSTIC_SETTINGS, in their order; `all`, every one of EXAMPLE_SETTINGS, the candidates;
    or nothing, `current`, as the sidecar runs by default. A setting there isn't stops the run before any call."""
    if given.strip() == "all":
        return EXAMPLE_SETTINGS
    return (tuple(chosen(given, EXAMPLE_SETTINGS + DIAGNOSTIC_SETTINGS, "examples setting")) if given.strip()
            else ("current",))


def live_plan(env: Dict[str, str]) -> LivePlan:
    """What a live run measures, from the environment: every case under SPEC_ARMS, in RUNS runs of SAMPLES samples
    each, written to RESULTS_FOLDER, with the Observation on, one sample at a time, with the Pace Facts off, unless
    OFFER_EVAL_CASES or OFFER_EVAL_ARMS names some cases or arms, comma-separated, or OFFER_EVAL_RUNS,
    OFFER_EVAL_SAMPLES, OFFER_EVAL_RESULTS, OFFER_EVAL_OBSERVATION, OFFER_EVAL_CONCURRENCY, OFFER_EVAL_PACE_FACTS or
    OFFER_EVAL_EXAMPLES says otherwise. OFFER_EVAL_IMAGE_SETS, which chose image sets before arms, and an arm the
    sidecar can't run stop the run before any call."""
    if env.get("OFFER_EVAL_IMAGE_SETS"):
        raise ValueError("OFFER_EVAL_IMAGE_SETS is now OFFER_EVAL_ARMS: there are " + ", ".join(ARMS) + ".")
    cases = load_cases(CASES_FOLDER)
    names = chosen(env.get("OFFER_EVAL_CASES", ""), [case.name for case in cases], "case")
    given = env.get("OFFER_EVAL_ARMS", "")
    arms = chosen(given, list(ARMS), "arm") if given.strip() else list(SPEC_ARMS)
    runnable(arms)
    return LivePlan([case for case in cases if case.name in names], tuple(arms),
                    int(env.get("OFFER_EVAL_RUNS", RUNS)), int(env.get("OFFER_EVAL_SAMPLES", SAMPLES)),
                    Path(env["OFFER_EVAL_RESULTS"]) if env.get("OFFER_EVAL_RESULTS") else RESULTS_FOLDER,
                    observation_on(env.get("OFFER_EVAL_OBSERVATION", "")),
                    concurrency_given(env.get("OFFER_EVAL_CONCURRENCY", "")),
                    pace_facts_given(env.get("OFFER_EVAL_PACE_FACTS", "")),
                    examples_given(env.get("OFFER_EVAL_EXAMPLES", "")))


def run_live(env: Dict[str, str]) -> None:
    """Measures what `live_plan` says against the running model server, with the settings its `model` gives but for
    the image set, the arm's, at its concurrency, writing each sample to `samples.jsonl` as it's measured; then writes
    the results and prints the report. It grades nothing: the graded labels are written offline afterwards, and the
    reports drawn again (write_results). A folder already holding a run's `samples.jsonl` stops it before any call, so
    an earlier run is never written over. It reports and doesn't judge: no share was set for an offer label to reach,
    or a silent label to stay under, before the model's answers were seen, and each decision rule's verdict picks an
    arm without failing the test."""
    plan = live_plan(env)
    if (plan.folder / "samples.jsonl").exists():
        raise ValueError(str(plan.folder) + " already holds a run's samples.jsonl: set OFFER_EVAL_RESULTS to a new "
                         "folder, so the earlier run stays as it is.")
    plan.folder.mkdir(parents=True, exist_ok=True)
    samples = measure_arms(plan.cases, plan.model(), plan.arms, plan.runs, plan.samples,
                           plan.folder / "samples.jsonl", plan.concurrency, plan.give_pace_facts,
                           plan.examples)
    write_results(plan.folder, plan.cases, samples)
    print("\n" + observation_said(samples) + "\n\n" +
          report(samples, read_focus_labels(plan.folder / FOCUS_LABELS_FILE),
                 read_structure_labels(plan.folder / STRUCTURE_LABELS_FILE),
                 read_offer_structure_labels(plan.folder / OFFER_STRUCTURE_LABELS_FILE),
                 read_labels(plan.folder / QUALITY_LABELS_FILE)) +
          "\n\nEvery sample: " + str(plan.folder / "report.md") + "\nCase by case: " + str(plan.folder / "report.html"))


# ---- The Finding eval (#211) ----

# The arm whose accepted offers the Finding eval replays, as the reports name it: what the deployed agent runs (#200).
FINDING_ARM = "C" + WITH_PACE_FACTS + with_examples("attended")


def offers_to_replay(folder: Path) -> List[Sample]:
    """The samples of the graded run in `folder` the Finding eval replays, in the order the run wrote them: FINDING_ARM's
    on `offer` cases whose offer reached the User and was graded `would_accept` yes, by a grade of its very offer
    (quality_graded)."""
    samples = read_samples(folder / "samples.jsonl")
    graded = quality_graded(samples, read_labels(folder / QUALITY_LABELS_FILE) or [])
    return [s for s in samples if arm_of(s) == FINDING_ARM and s["label"] == "offer" and
            graded.get(sample_key(s), {}).get("would_accept") == YES]


# How many times each accepted offer is run to its end under each row Findings setting, off then on, and the most
# steps a run takes, as the Space's AgentRun.MostSteps.
FINDING_RUNS = 3
ROW_FINDINGS = (False, True)
MOST_STEPS = 3
# Every other method setting a replayed step is sent with, as FINDING_ARM's samples were taken, so none follows the
# sidecar's defaults (#207).
FINDING_METHOD = dict(image_set="C", give_pace_facts=True, examples="attended", observe=True, observe_structure=True)


def replay_offer(offer: Sample, case: Case, model: ModelSettings) -> Dict[str, Any]:
    """Runs the offer of `offer`, a graded run's sample, to its end as the Space's agent run does, in a `proactive`
    sidecar of its own calling `model` and a session folder of its own holding a copy of `case`'s folder, so a look
    is shown its Chart Projection from there (#210): up to MOST_STEPS steps, each posted to /step with the offer, the
    steps taken so far and the moment's request as the sample logged it, until one gives the Finding or a reason, the
    last giving one or the other. Gives each step's line of `triggers.jsonl`, and the Finding, or None with the reason
    the run ended unfinished and the Finding check that stopped it, if one did."""
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "session"
        shutil.copytree(case.folder, folder)
        client = TestClient(create_app(model))
        health = client.post("/health", json={"session_folder": str(folder), "condition": "proactive"})
        assert health.status_code == 200, health.text
        request = offer["line"]["trigger"]
        taken: List[Dict[str, Any]] = []
        for number in range(1, MOST_STEPS + 1):
            step = request["moment"]["id"] + "-S" + str(number)
            response = client.post("/step", json={"step": {"id": step, "number": number, "most": MOST_STEPS},
                                                  "offer": offer["line"]["card"], "steps": taken, "trigger": request})
            assert response.status_code == 200, response.text
            answered = response.json()
            if answered["reason"] is not None or answered["finding"] is not None:
                break
            action = answered["action"]
            looked = action is not None and action["kind"] == "look"
            taken.append({"id": step, "number": number, "why": answered["why"], "action": action,
                          "projection": {"chart": action["chart"], "side": action["side"],
                                         "file": "projections/" + action["chart"] + "-" + action["side"] + ".jpg"}
                          if looked else None})
        steps = [json.loads(line) for line in (folder / "triggers.jsonl").read_text(encoding="utf-8").splitlines()]
    failed = [check["check"] for check in steps[-1].get("checks") or [] if not check["passed"]]
    return {"steps": steps, "finding": answered["finding"], "unfinished": answered["reason"],
            "failed_check": failed[0] if failed else None}


def measure_findings(offers: Sequence[Sample], model: ModelSettings, runs: int = FINDING_RUNS,
                     samples_file: Optional[Path] = None, concurrency: int = CONCURRENCY) -> List[Sample]:
    """Runs each of `offers`, a graded run's samples (offers_to_replay), to its end (replay_offer) `runs` times with
    each row Findings setting, calling `model` with every method setting FINDING_METHOD's, interleaved: run by run,
    and in a run offer by offer, off then on, so drift in the model server falls on both settings alike. Up to
    `concurrency` are in flight at once, and each comes as a line, its case, its offer's arm, run and number within
    its run, the offer, the setting, its run, the concurrency, each step's line, and the Finding or the unfinished
    reason and failed check, also added to `samples_file`, started afresh, as soon as it's done, as measure_arms adds
    its samples."""
    cases = {case.name: case for case in load_cases(CASES_FOLDER)}
    queue = [(run, offer, on) for run in range(1, runs + 1) for offer in offers for on in ROW_FINDINGS]
    with model_server_answered(model):
        if samples_file is not None:
            samples_file.write_text("", encoding="utf-8")

        def keep(at: int, replayed: Dict[str, Any]) -> Sample:
            run, offer, on = queue[at]
            sample = {"case": offer["case"], "arm": arm_of(offer), "of_run": offer["run"], "of_sample": offer["sample"],
                      "offer": offer["line"]["card"], "row_findings": on, "run": run, "concurrency": concurrency,
                      **replayed}
            add_line(samples_file, sample)
            return sample

        return taken_at_once([partial(replay_offer, offer, cases[offer["case"]],
                                      replace(model, **FINDING_METHOD, row_findings=on)) for run, offer, on in queue],
                             concurrency, keep)


def finding_timeouts(samples: Sequence[Sample]) -> Tally:
    """Of the model calls the Finding eval's `samples` made, one a step, those that timed out, as model_timeouts counts
    a moment's."""
    steps = [step for sample in samples for step in sample["steps"]]
    return Tally(sum(timed_out(step) for step in steps), len(steps))


# ---- The Finding eval's live run (#212) ----

# The graded run whose accepted offers a live Finding eval replays (#200), and where it writes its samples and
# reports. Recordings aren't in git.
FINDING_OFFERS_FOLDER = REPO / "Recordings" / "offer-eval-arms-attended"
FINDING_RESULTS_FOLDER = REPO / "Recordings" / "finding-eval"
FINDING_HOW_TO_RUN = ("The Finding eval calls the model server, so runs only when asked: start it (README, \"The model "
                      "server\"), then, from the repo root, FINDING_EVAL=1 agent/.venv/Scripts/python -m pytest "
                      "agent/sidecar/tests/test_offer_eval.py -k live_model_answers -s")


def finding_model() -> ModelSettings:
    """The model settings a live Finding eval calls the model server with: the sidecar's defaults, every method setting
    then set by measure_findings, so none follows them."""
    return ModelSettings()


def run_finding_live(env: Dict[str, str]) -> None:
    """Replays the accepted offers of the graded run in FINDING_EVAL_OFFERS, FINDING_OFFERS_FOLDER by default, to their
    Findings against the running model server (measure_findings), at OFFER_EVAL_CONCURRENCY, writing each to
    `samples.jsonl` in FINDING_EVAL_RESULTS, FINDING_RESULTS_FOLDER by default, as it's measured. It grades nothing:
    its Findings are graded offline afterwards, on its blind sheet. A folder already holding a run's `samples.jsonl`,
    or a graded run with no offer to replay, stops it before any call."""
    folder = Path(env["FINDING_EVAL_RESULTS"]) if env.get("FINDING_EVAL_RESULTS") else FINDING_RESULTS_FOLDER
    if (folder / "samples.jsonl").exists():
        raise ValueError(str(folder) + " already holds a run's samples.jsonl: set FINDING_EVAL_RESULTS to a new "
                         "folder, so the earlier run stays as it is.")
    graded = Path(env["FINDING_EVAL_OFFERS"]) if env.get("FINDING_EVAL_OFFERS") else FINDING_OFFERS_FOLDER
    concurrency = concurrency_given(env.get("OFFER_EVAL_CONCURRENCY", ""))
    offers = offers_to_replay(graded)
    if not offers:
        raise ValueError(str(graded) + " has no offer to replay: none of " + FINDING_ARM + "'s offers on `offer` "
                         "cases is graded would_accept yes in its " + QUALITY_LABELS_FILE + ".")
    folder.mkdir(parents=True, exist_ok=True)
    samples = measure_findings(offers, finding_model(), samples_file=folder / "samples.jsonl", concurrency=concurrency)
    write_finding_results(folder)
    print("\nReplayed " + str(len(offers)) + " accepted offers from " + str(graded) + ": " + str(len(samples)) +
          " runs, " + share(finding_timeouts(samples)) + " of step calls timed out.\n\n" +
          (folder / "report.md").read_text(encoding="utf-8"))


# ---- The Finding eval's grades and verdict (#212) ----

# The Finding sheet's two yes/no questions, each with its rubric, fixed in code before any live call.
FINDING_RUBRIC = {
    "answers_offer": "does it answer the offer: `yes` if the Finding does what the Card offered, about what the Card "
                     "named, such as comparing the rows it offered to compare; `no` if it's about something else, "
                     "such as the whole Chart after an offer about the rows the User read",
    "correct": "is it true of the Dataset: `yes` if every claim it makes holds in the Dataset, a number marked "
               "approximate counting as true when it's close; `no` if any claim is wrong",
}
# Where the grader may check the Dataset, which the agent may not: the study's own Iris, which the case writer shuffled
# (README, "Getting the data"), not the performance fixture's, whose values differ.
DATASET = "Assets/StreamingAssets/DxRData/Iris.csv"
# The Finding sheet's grades of a Finding eval run, beside its samples.jsonl, a line each (FindingLabel): what #212's
# rule reads. A line: {"case", "arm", "of_run", "of_sample", "row_findings", "run", "card_text", "finding_title",
# "finding_label", "answers_offer", "correct", "grader"}.
FINDING_LABELS_FILE = "finding-labels.jsonl"
FindingLabel = Dict[str, Any]
FINDING_KEY_FIELDS = ("case", "arm", "of_run", "of_sample", "row_findings", "run")
NO_FINDING_GRADES = ("No Finding is graded yet: write the finding sheet, grade it and join it into `" +
                     FINDING_LABELS_FILE + "`, beside `samples.jsonl` (README, \"Grading the offers\").")
FINDING_HEADINGS = ["Prompt", "Runs", "Answers the offer", "Correct", "Unfinished", "Findings not graded",
                    "Step calls timed out"]


def finding_key(sample: Sample) -> Tuple[Any, ...]:
    """What tells one of the Finding eval's runs from every other: its offer's case, arm, run and number, its row
    Findings setting and its own run."""
    return tuple(sample[field] for field in FINDING_KEY_FIELDS)


def finding_shown(sample: Sample) -> Dict[str, Any]:
    """What the Finding sheet shows, and a Finding label keeps, of a run that gave a Finding: the Card text of its
    offer, and its Finding's title and label."""
    return {"card_text": sample["offer"]["card_text"], "finding_title": sample["finding"]["title"],
            "finding_label": sample["finding"]["label"]}


def finding_graded(samples: Sequence[Sample], labels: Sequence[FindingLabel]) -> Dict[Tuple[Any, ...], FindingLabel]:
    """The grade in `labels` of each of `samples` that gave a Finding, by its key, if it has one of its very offer and
    Finding, so one left from an earlier run counts for nothing."""
    by_key = {finding_key(label): label for label in labels}
    return {finding_key(s): by_key[finding_key(s)] for s in samples if s["finding"] is not None and
            finding_key(s) in by_key and all(by_key[finding_key(s)].get(field) == shown
                                             for field, shown in finding_shown(s).items())}


def answered(graded: Mapping[Tuple[Any, ...], FindingLabel]) -> Callable[[Sequence[Sample]], Tally]:
    """"Answers the offer" by the grades `graded`: of all the runs, an unfinished one counting as no, those whose
    Finding answers the offer."""
    return lambda samples: Tally(sum(graded.get(finding_key(s), {}).get("answers_offer") == YES for s in samples),
                                 len(samples))


def correct(graded: Mapping[Tuple[Any, ...], FindingLabel]) -> Callable[[Sequence[Sample]], Tally]:
    """"Correct" by the grades `graded`: of the Findings given and graded, those true of the Dataset."""
    def of(samples: Sequence[Sample]) -> Tally:
        grades = [graded[finding_key(s)] for s in samples if finding_key(s) in graded]
        return Tally(sum(g["correct"] == YES for g in grades), len(grades))
    return of


def unfinished(samples: Sequence[Sample]) -> Tally:
    """Of all the runs, those that ended with no Finding."""
    return Tally(sum(s["finding"] is None for s in samples), len(samples))


def finding_measures(samples: Sequence[Sample], graded: Mapping[Tuple[Any, ...], FindingLabel]) -> FindingMeasures:
    """What #212's rule reads of one setting's runs, by the grades `graded`."""
    return FindingMeasures(answered(graded)(samples), correct(graded)(samples), unfinished(samples),
                           sum(s["finding"] is not None and finding_key(s) not in graded for s in samples))


def finding_verdict_said(samples: Sequence[Sample], labels: Optional[Sequence[FindingLabel]]
                         ) -> Tuple[List[str], List[List[str]], List[str]]:
    """#212's verdict, reading the Finding grades `labels`, none when there are none, as Markdown paragraphs; each
    setting's measures, as table cells; and the case-level p of each comparison, who graded the Findings, with the
    caveat about an LLM judge, and what each verdict leads to, as paragraphs."""
    graded = finding_graded(samples, labels or [])
    settings = {on: [s for s in samples if s["row_findings"] is on] for on in ROW_FINDINGS}
    measured = {on: finding_measures(of, graded) for on, of in settings.items() if of}
    decided = decide_findings(measured)
    verdict = ["The verdict: " + (decided.verdict or "no verdict") +
               (": " + "; ".join(decided.why) + "." if decided.why else ".")]
    rows = [[FINDING_SETTINGS[on], str(of.unfinished.samples), share(of.answers), share(of.correct),
             share(of.unfinished), str(of.ungraded), share(finding_timeouts(settings[on]))]
            for on, of in measured.items()]
    measures = (('"answers the offer"', answered(graded)), ('"correct"', correct(graded)),
                ("the share of unfinished runs", unfinished))
    graders = graders_of(graded.values())
    return (verdict, rows,
            ["Row Findings against the old prompt: " + "; ".join(
                what + " " + against(measure, settings[True], settings[False]) for what, measure in measures) + ".",
             ("Graded by " + listed(graders) + "." if graders else NO_FINDING_GRADES) + " " + LLM_JUDGE,
             "What each verdict leads to:", "\n".join("- " + leads for leads in LEADS_TO_FINDINGS)])


def finding_outcome(sample: Sample) -> str:
    """What one run of the Finding eval ended with, in words: its Finding, or why it ended unfinished."""
    if sample["finding"] is not None:
        return sample["finding"]["title"] + ": " + sample["finding"]["label"]
    return "unfinished: " + str(sample["unfinished"]) + (", stopped by " + sample["failed_check"]
                                                         if sample["failed_check"] else "")


def write_finding_results(folder: Path) -> None:
    """Writes the Finding eval's `report.md` and `report.html` in `folder` from its `samples.jsonl` and the Finding
    grades beside it, if any: #212's rule, its verdict, each setting's measures with the case-level p of each
    comparison, who graded, and, in `report.md`, every run. Draws them again with no model server."""
    # report_html.py draws its page from this module's measures, so is imported only once they're all defined.
    from .report_html import finding_report_html

    samples = read_samples(folder / "samples.jsonl")
    labels = read_labels(folder / FINDING_LABELS_FILE)
    verdict, rows, after = finding_verdict_said(samples, labels)
    text = (["# Finding eval", "", "## The decision rule on row Findings (#212)", ""] +
            [str(number) + ". " + step for number, step in enumerate(RULE_FINDINGS, start=1)] +
            ["", RULE_FINDINGS_NOTE, "", "## The verdict on row Findings", ""] + verdict + [""] +
            table(FINDING_HEADINGS, rows) + [""] + [line for paragraph in after for line in (paragraph, "")] +
            ["## Every run", ""] +
            table(["Case", "Offer", "Prompt", "Run", "Finding, or why unfinished"],
                  [["`" + s["case"] + "`", cell(s["offer"]["card_text"]), FINDING_SETTINGS[s["row_findings"]],
                    str(s["run"]), cell(finding_outcome(s))] for s in samples]))
    (folder / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    (folder / "report.html").write_text(finding_report_html(verdict, rows, after), encoding="utf-8")


KEY_FIELDS = ("case", "arm", "run", "sample")


class SheetKind(NamedTuple):
    """A kind of blind grading sheet (write_sheet) and the label file its join writes (join_sheet): `offers`, the
    samples whose offers it lists; `shown`, all the grader sees of one besides its ID; `blank`, the answers it's given
    to fill in; `allowed`, the values each answer may take; `label`, the label line's fields, past its key and grader,
    from a sample and its graded line; and `how`, how to answer, as the sheet subcommand prints it."""

    labels_file: str
    offers: Callable[[Sequence[Sample]], List[Sample]]
    shown: Callable[[Sample], Dict[str, Any]]
    blank: Dict[str, Any]
    allowed: Dict[str, Tuple[Any, ...]]
    label: Callable[[Sample, Dict[str, Any]], Dict[str, Any]]
    how: str
    # What tells one of its samples from every other, and the key's fields, in that order.
    key: Callable[[Sample], Tuple[Any, ...]] = sample_key
    key_fields: Tuple[str, ...] = KEY_FIELDS


# What a structure sheet's grader answers of an offer: the structure whose task it proposes, by the rubric, blind to
# its member's true structure, which the join reads to label it `right`, `wrong` or `none`.
NEITHER = "neither"


def offer_of(sample: Sample) -> Dict[str, Any]:
    """The offer of a sample whose offer reached the User, as a sheet shows it and a label keeps it: its Card text and
    intent."""
    return {"card_text": sample["line"]["card"]["card_text"], "intent": sample["line"].get("intent")}


def structure_graded(sample: Sample, line: Dict[str, Any]) -> Dict[str, Any]:
    """A structure label's fields from a minimal pair's sample whose offer reached the User and its graded line: the
    offer and intent graded, `right` where the task it proposes is its member's true structure's, `wrong` where it's
    the other's, `none` where neither, and whether the grader was unsure."""
    answer = line["answer"]
    return {**offer_of(sample),
            "label": RIGHT if answer == member_true_structure(sample) else WRONG if answer in STRUCTURES else NONE,
            "uncertain": line.get("uncertain") is True}


# Each kind of blind sheet, by the name the subcommands take.
SHEETS = {
    "structure": SheetKind(
        OFFER_STRUCTURE_LABELS_FILE,
        lambda samples: [s for s in of_minimal_pairs(samples) if offer_reached(s)],
        offer_of,
        {"answer": None, "uncertain": False},
        {"answer": (APART, AMONG, NEITHER)},
        structure_graded,
        "Give each offer's `answer`, the structure whose task its Card text or intent proposes: `" + APART + "`, " +
        OFFER_RUBRIC[APART] + "; `" + AMONG + "`, " + OFFER_RUBRIC[AMONG] + "; or `" + NEITHER + "`, a task that "
        "depends on neither, such as one comparing the swept Marks only among themselves, however they're split. Set "
        "`uncertain` to true where unsure."),
    "quality": SheetKind(
        QUALITY_LABELS_FILE,
        lambda samples: [s for s in samples if offer_reached(s)],
        lambda sample: {**offer_of(sample), "behaviour": behaviour_of(sample["case"])},
        dict.fromkeys(QUALITY_RUBRIC),
        dict.fromkeys(QUALITY_RUBRIC, YES_NO),
        lambda sample, line: {**offer_of(sample), **{question: line[question] for question in QUALITY_RUBRIC}},
        "Answer each offer's three questions, each `yes` or `no`, on its own, from its Card text, intent and the "
        "behaviour that led to it: " + "; ".join("`" + question + "`, " + rubric
                                                 for question, rubric in QUALITY_RUBRIC.items()) + "."),
    "finding": SheetKind(
        FINDING_LABELS_FILE,
        lambda samples: [s for s in samples if s["finding"] is not None],
        lambda sample: {"card_text": sample["offer"]["card_text"], "behaviour": behaviour_of(sample["case"]),
                        "finding_title": sample["finding"]["title"], "finding_label": sample["finding"]["label"]},
        dict.fromkeys(FINDING_RUBRIC),
        dict.fromkeys(FINDING_RUBRIC, YES_NO),
        lambda sample, line: {**finding_shown(sample), **{question: line[question] for question in FINDING_RUBRIC}},
        "Answer each Finding's two questions, each `yes` or `no`, on its own, from the Card text of the offer the User "
        "accepted, the behaviour that led to it and the Finding's title and label: " +
        "; ".join("`" + question + "`, " + rubric for question, rubric in FINDING_RUBRIC.items()) + ". You may check "
        "the Dataset, `" + DATASET + "`.",
        finding_key, FINDING_KEY_FIELDS),
}
# The seed the offers on a sheet are shuffled by, so a sheet can be rebuilt as it was.
SHEET_SEED = 166


def sheet_files(folder: Path, kind: str) -> Tuple[Path, Path]:
    """Where a run's blind sheet of `kind` goes, and its key beside it."""
    return folder / (kind + "-sheet.jsonl"), folder / (kind + "-sheet-key.json")


def write_sheet(folder: Path, kind: str) -> str:
    """Writes the blind grading sheet of `kind` of the run in `folder`: a line per offer SHEETS[kind] lists, with an
    opaque ID, what it shows and the answers to fill in, and nothing else, in an order shuffled by SHEET_SEED; and the
    key from each ID to its sample's case, arm, run and number beside it. Says where, and how to answer. An existing
    sheet stops it, so a grading pass is never written over."""
    of = SHEETS[kind]
    sheet, key = sheet_files(folder, kind)
    if sheet.exists() or key.exists():
        raise ValueError(str(sheet) + " or its key already exists: delete both to write the sheet again.")
    offers = sorted(of.offers(read_samples(folder / "samples.jsonl")), key=of.key)
    random.Random(SHEET_SEED).shuffle(offers)
    ids = ["o%03d" % n for n in range(1, len(offers) + 1)]
    sheet.write_text("".join(json.dumps({"id": i, **of.shown(s), **of.blank}) + "\n" for i, s in zip(ids, offers)),
                     encoding="utf-8")
    key.write_text(json.dumps({i: dict(zip(of.key_fields, of.key(s))) for i, s in zip(ids, offers)}, indent=1) +
                   "\n", encoding="utf-8")
    return ("Wrote " + str(len(offers)) + " offers to " + str(sheet) + ", and their key to " + str(key) + ". " +
            of.how + " Then join it: join " + kind + " " + str(folder) + " --grader <model ID or name>.")


def json_or_none(text: str) -> Any:
    """What `text` holds as JSON, or None if it isn't JSON."""
    try:
        return json.loads(text)
    except ValueError:
        return None


def ids_wrong(lines: Sequence[Dict[str, Any]], key: Mapping[str, Any],
              allowed: Mapping[str, Tuple[Any, ...]]) -> List[str]:
    """What's wrong with a graded sheet's `lines` against its `key`, each with the IDs it's wrong of: IDs missing, not
    in the key or given more than once, and answers outside the `allowed` values; none if nothing is."""
    ids = Counter(line["id"] for line in lines)
    not_allowed = {line["id"] for line in lines for field, values in allowed.items() if line.get(field) not in values}
    return [what + ": " + ", ".join(sorted(given)) for what, given in [
        ("missing", set(key) - set(ids)), ("not in the key", set(ids) - set(key)),
        ("given more than once", {i for i, n in ids.items() if n > 1}),
        ("answered outside " + "; ".join(field + " " + ", ".join(values) for field, values in allowed.items()),
         not_allowed)] if given]


def join_sheet(folder: Path, kind: str, grader: str) -> str:
    """Writes the label file of `kind` of the run in `folder` from its graded sheet and key: a line per offer, keyed by
    its sample's case, arm, run and number, in the order of `samples.jsonl`, with what SHEETS[kind] labels it from the
    answers, and `grader`. A sheet or key missing or not JSON objects, a sheet with an ID not a string, missing, not in
    the key or given twice, or an answer outside the allowed values, a key with an ID of no sample in `samples.jsonl`,
    or a label file already there, stops it, writing nothing, so a malformed or repeated grading pass can't change a
    measure silently."""
    of = SHEETS[kind]
    sheet, key_file = sheet_files(folder, kind)
    out = folder / of.labels_file
    if out.exists():
        raise ValueError(str(out) + " already exists, so nothing was written: move it aside to join again.")
    if not (sheet.is_file() and key_file.is_file()):
        raise ValueError(str(sheet) + " or its key isn't there, so nothing was written: write the sheet and grade it "
                         "first.")
    key = json_or_none(key_file.read_text(encoding="utf-8"))
    if not isinstance(key, dict) or not all(isinstance(given, dict) for given in key.values()):
        raise ValueError(str(key_file) + " isn't a JSON object of IDs, so nothing was written.")
    lines = [json_or_none(line) for line in sheet.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not all(isinstance(line, dict) for line in lines):
        raise ValueError(str(sheet) + " isn't a JSON object a line, so nothing was written.")
    not_string = [repr(line.get("id")) for line in lines if not isinstance(line.get("id"), str)]
    if not_string:
        raise ValueError(str(sheet) + " can't be joined, so nothing was written. IDs not a string: " +
                         ", ".join(not_string) + ".")
    samples = read_samples(folder / "samples.jsonl")
    sample_of = {of.key(s): s for s in samples}
    id_of = {tuple(given.get(field) for field in of.key_fields): i for i, given in key.items()}
    no_sample = {i for k, i in id_of.items() if k not in sample_of}
    wrong = ids_wrong(lines, key, of.allowed) + (["of no sample in samples.jsonl: " + ", ".join(sorted(no_sample))]
                                                 if no_sample else [])
    if wrong:
        raise ValueError(str(sheet) + " can't be joined, so nothing was written. IDs " + "; ".join(wrong) + ".")
    answered = {line["id"]: line for line in lines}
    labels = [{**dict(zip(of.key_fields, of.key(s))), **of.label(s, answered[id_of[of.key(s)]]), "grader": grader}
              for s in samples if of.key(s) in id_of]
    out.write_text("".join(json.dumps(label) + "\n" for label in labels), encoding="utf-8")
    return "Wrote " + str(len(labels)) + " labels to " + str(out) + ". Draw the reports again to read them."


# ---- The calibration sheet (#192): a blind sample of a quality-graded run's offers, for other graders ----

# How many offers the calibration sheet draws across the strata, besides those an earlier pass graded, and the seed
# it draws and shuffles them by, so the same sheet can be drawn again.
CALIBRATION_ROWS = 100
CALIBRATION_SEED = 185
CALIBRATION_SHEET, CALIBRATION_KEY = "calibration-sheet.csv", "calibration-sheet-key.json"
# The quality sheet's instructions, rubric included, beside the calibration sheet, so each grader is given the same.
CALIBRATION_HOW = "calibration-sheet-how.txt"
CALIBRATION_COLUMNS = ["id", "card_text", "intent", "behaviour"] + list(QUALITY_RUBRIC)


def write_calibration(run: Path, earlier: Path, out: Path) -> str:
    """Writes into `out` a calibration sheet of the run in `run`, drawn from its quality sheet and key with
    CALIBRATION_SEED: CALIBRATION_ROWS offers as evenly as it can across each arm (with its examples setting) and
    case label, from those whose (case, Card text) the quality labels in `earlier` don't grade, and every offer whose
    pair they do. A CSV of a row per offer, shuffled, with an opaque ID, what the quality sheet shows and the three
    answers blank, and no arm, setting or grade; and the key from each ID to its sample's case, arm, run, number,
    label, Card text and intent beside it. An existing sheet stops it, so a grading pass is never written over."""
    sheet, key_file = out / CALIBRATION_SHEET, out / CALIBRATION_KEY
    if sheet.exists() or key_file.exists():
        raise ValueError(str(sheet) + " or its key already exists: delete both to draw the sheet again.")
    quality_sheet, quality_key = sheet_files(run, "quality")
    if not all(f.is_file() for f in (quality_sheet, quality_key, earlier / QUALITY_LABELS_FILE)):
        raise ValueError(str(quality_sheet) + ", its key or " + str(earlier / QUALITY_LABELS_FILE) + " isn't there, "
                         "so nothing was written.")
    key = json.loads(quality_key.read_text(encoding="utf-8"))
    label_of_sample = {sample_key(s): s["label"] for s in read_samples(run / "samples.jsonl")}
    graded = {(label["case"], label["card_text"]) for label in read_labels(earlier / QUALITY_LABELS_FILE)}
    offers = sorted(({**key[line["id"]], **{field: line[field] for field in CALIBRATION_COLUMNS[1:4]}}
                     for line in read_labels(quality_sheet)), key=lambda offer: [offer[k] for k in KEY_FIELDS])
    rng = random.Random(CALIBRATION_SEED)
    strata: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for offer in offers:
        offer["label"] = label_of_sample[tuple(offer[field] for field in KEY_FIELDS)]
        if (offer["case"], offer["card_text"]) not in graded:
            strata.setdefault((offer["arm"], offer["label"]), []).append(offer)
    order = sorted(strata)
    rng.shuffle(order)
    for stratum in order:
        rng.shuffle(strata[stratum])
    # One offer from each stratum in turn, so every stratum is in and none outweighs another while it has offers.
    taken = [strata[s][n] for n in range(max(map(len, strata.values()), default=0)) for s in order
             if n < len(strata[s])][:CALIBRATION_ROWS]
    rows = taken + [offer for offer in offers if (offer["case"], offer["card_text"]) in graded]
    rng.shuffle(rows)
    ids = ["c%03d" % n for n in range(1, len(rows) + 1)]
    out.mkdir(parents=True, exist_ok=True)
    with sheet.open("w", encoding="utf-8", newline="") as written:
        csv_writer = csv.DictWriter(written, CALIBRATION_COLUMNS, extrasaction="ignore")
        csv_writer.writeheader()
        csv_writer.writerows({**row, "id": i, **dict.fromkeys(QUALITY_RUBRIC, "")} for i, row in zip(ids, rows))
    key_file.write_text(json.dumps({i: {field: row[field] for field in KEY_FIELDS + ("label", "card_text", "intent")}
                                    for i, row in zip(ids, rows)}, indent=1) + "\n", encoding="utf-8")
    (out / CALIBRATION_HOW).write_text(SHEETS["quality"].how + "\n", encoding="utf-8")
    return ("Wrote " + str(len(rows)) + " offers to " + str(sheet) + ", " + str(len(rows) - len(taken)) + " of them "
            "graded in " + str(earlier) + ", and their key to " + str(key_file) + ". Each grader fills a copy: " +
            SHEETS["quality"].how + " Then join it: calibration-join <filled copy> --grader <model ID or name>.")


def calibration_labels(folder: Path, grader: str) -> Path:
    """Where `grader`'s calibration labels are: beside the calibration sheet, in `folder`."""
    return folder / ("calibration-labels-" + grader + ".jsonl")


def join_calibration(filled: Path, grader: str) -> str:
    """Writes `calibration-labels-<grader>.jsonl` beside `filled`, a copy of a calibration sheet that `grader` filled
    in: a line per offer, in the order of its ID, with its ID, what its key holds and the three answers, and `grader`.
    A sheet or key missing, a sheet with an ID missing, not in the key or given twice, or an answer outside `yes` and
    `no`, or `grader`'s labels already there, stops it, writing nothing."""
    if not re.fullmatch(r"[\w.-]+", grader):
        raise ValueError("A grader is named by letters, digits, dots, dashes and underscores, not " + repr(grader) +
                         ", so nothing was written.")
    key_file, out = filled.parent / CALIBRATION_KEY, calibration_labels(filled.parent, grader)
    if out.exists():
        raise ValueError(str(out) + " already exists, so nothing was written: move it aside to join again.")
    if not (filled.is_file() and key_file.is_file()):
        raise ValueError(str(filled) + " or its key, " + str(key_file) + ", isn't there, so nothing was written.")
    key = json.loads(key_file.read_text(encoding="utf-8"))
    with filled.open(encoding="utf-8-sig", newline="") as sheet:
        lines = list(csv.DictReader(sheet))
    wrong = ids_wrong(lines, key, SHEETS["quality"].allowed)
    if wrong:
        raise ValueError(str(filled) + " can't be joined, so nothing was written. IDs " + "; ".join(wrong) + ".")
    answered = {line["id"]: line for line in lines}
    out.write_text("".join(json.dumps({"id": i, **key[i], **{q: answered[i][q] for q in QUALITY_RUBRIC},
                                       "grader": grader}) + "\n" for i in sorted(key)), encoding="utf-8")
    return "Wrote " + str(len(key)) + " labels to " + str(out) + "."


# ---- The grader agreement (#193): whether each rubric field can carry a rule, by a bar fixed before any grading ----

AGENT_GRADER = "agent-grader"
CLAUDE_PASSES = ("claude-opus-5-5-pass-1", "claude-opus-5-5-pass-2")
# Each pair of graders compared on the calibration sheet, and the share of its rows the pair must answer alike, each
# end included, for a field to carry a rule: each Claude pass with the agent grader, and the two passes.
AGREEMENT_BARS = {(AGENT_GRADER, CLAUDE_PASSES[0]): Fraction(80, 100),
                  (AGENT_GRADER, CLAUDE_PASSES[1]): Fraction(80, 100), CLAUDE_PASSES: Fraction(85, 100)}
CALIBRATION_AGREEMENT = "calibration-agreement.md"
# The bar in words, as the report prints it: what `grader_agreement` does.
RULE_AGREEMENT = (
    "Each rubric field, `" + "`, `".join(QUALITY_RUBRIC) + "`, is read on its own, over every row of the calibration "
    "sheet, each grader's labels paired by ID: raw agreement, the share of rows two graders answer alike, and Cohen's "
    "kappa, which corrects it for the agreement chance gives and is undefined where both give one and the same answer "
    "throughout.",
    "A field can carry a rule in the next spec only if each Claude pass, `" + "` and `".join(CLAUDE_PASSES) + "`, "
    "agrees with the agent grader, `" + AGENT_GRADER + "`, on at least " +
    percent(float(AGREEMENT_BARS[AGENT_GRADER, CLAUDE_PASSES[0]])) + " of rows, and the two passes agree with each "
    "other on at least " + percent(float(AGREEMENT_BARS[CLAUDE_PASSES])) + ", "
    "each end included. The bar reads raw agreement alone; kappa stands beside it and decides nothing.",
    "The bar was fixed in code before any calibration grading was joined (#193).",
)
# What each outcome leads to, as the report prints it, and each field's verdict.
LEADS_TO_AGREEMENT = (
    "a field that passes the bar: the next spec's rule may read it from the Claude grader;",
    "a field that fails it: the next spec's rule can't read it from the Claude grader, and reads it from the agent "
    "grader's grades or drops it.",
)
CARRIES_RULE = "passes the bar, so it can carry a rule read from the Claude grader"
CARRIES_NO_RULE = "fails the bar, so the next spec's rule reads it from the agent grader's grades or drops it"
AGREEMENT_HEADINGS = ["Rubric field", "Pair", "Raw agreement", "Cohen's kappa", "Bar", "Reached"]


class Agreement(NamedTuple):
    """Two graders on one field: how many rows they answered alike, of how many, and Cohen's kappa, None where both
    gave one and the same answer throughout, as chance then agrees on every row."""

    agreed: int
    rows: int
    kappa: Optional[Fraction]


class FieldAgreement(NamedTuple):
    """A rubric field's Agreement for each pair of AGREEMENT_BARS, and whether each pair reached its bar."""

    pairs: Dict[Tuple[str, str], Agreement]
    reached: Dict[Tuple[str, str], bool]

    @property
    def carries_rule(self) -> bool:
        """Whether every pair reached its bar."""
        return all(self.reached.values())


def agreement(first: Sequence[str], second: Sequence[str]) -> Agreement:
    """The Agreement of two graders' answers to one field, row by row."""
    rows, agreed = len(first), sum(a == b for a, b in zip(first, second))
    chance = sum(Fraction(first.count(answer) * second.count(answer), rows * rows) for answer in set(first))
    return Agreement(agreed, rows, None if chance == 1 else (Fraction(agreed, rows) - chance) / (1 - chance))


def grader_agreement(labels: Mapping[str, Sequence[Mapping[str, Any]]]) -> Dict[str, FieldAgreement]:
    """Each rubric field's agreement between the graders of AGREEMENT_BARS, from each grader's calibration labels in
    `labels`, paired by ID: whether the field carries a rule reads raw agreement alone, against each pair's bar."""
    by_id = {grader: {label["id"]: label for label in of} for grader, of in labels.items()}
    agreements = {}
    for field in QUALITY_RUBRIC:
        pairs = {(first, second): agreement(*([by_id[grader][i][field] for i in sorted(by_id[first])]
                                              for grader in (first, second)))
                 for first, second in AGREEMENT_BARS}
        agreements[field] = FieldAgreement(pairs, {pair: Fraction(of.agreed, of.rows) >= AGREEMENT_BARS[pair]
                                                   for pair, of in pairs.items()})
    return agreements


def write_agreement(run: Path, earlier: Path, out: Path) -> str:
    """Writes CALIBRATION_AGREEMENT into `out`, the calibration sheet's folder, from each grader's labels beside it:
    the bar, each field's agreement and kappa per pair, its verdict and what it leads to; then, on each offer whose
    (case, Card text) `earlier`'s quality labels grade, the agent grader's answers beside theirs and beside `run`'s
    quality labels' grade of that very sample. A grader's labels missing stops it, writing nothing."""
    files = {grader: calibration_labels(out, grader) for grader in (AGENT_GRADER,) + CLAUDE_PASSES}
    missing = [str(f) for f in files.values() if not f.is_file()]
    if missing:
        raise ValueError("Nothing was written: no labels yet in " + ", ".join(missing) + " (calibration-join).")
    labels = {grader: read_labels(f) for grader, f in files.items()}
    agreements = grader_agreement(labels)
    rows = [["`" + field + "`", " and ".join(pair), share_of_samples(of.agreed, of.rows),
             "undefined" if of.kappa is None else format(float(of.kappa), ".2f"),
             percent(float(AGREEMENT_BARS[pair])),
             YES if by_pair.reached[pair] else NO]
            for field, by_pair in agreements.items() for pair, of in by_pair.pairs.items()]
    earlier_grades: Dict[Tuple[str, str], List[QualityLabel]] = {}
    for label in read_labels(earlier / QUALITY_LABELS_FILE):
        earlier_grades.setdefault((label["case"], label["card_text"]), []).append(label)
    run_grades = {sample_key(label): label for label in read_labels(run / QUALITY_LABELS_FILE)}
    both = [label for label in labels[AGENT_GRADER] if (label["case"], label["card_text"]) in earlier_grades]
    lines = ["# Grader agreement on the calibration sheet", "", "## The bar", ""] + [
        "- " + said for said in RULE_AGREEMENT] + ["", "## Agreement per field and pair", ""] + table(
        AGREEMENT_HEADINGS, rows) + ["", "## Verdict per field", ""] + [
        "- `" + field + "`: " + (CARRIES_RULE if of.carries_rule else CARRIES_NO_RULE)
        for field, of in agreements.items()] + ["", "What each outcome leads to:", ""] + [
        "- " + said for said in LEADS_TO_AGREEMENT] + [
        "", "## The earlier passes' grades beside the agent grader's", "",
        "Each offer whose (case, Card text) `" + str(earlier / QUALITY_LABELS_FILE) + "` grades: the agent grader's "
        "answer, the earlier run's on that pair, each of its grades of it, and `" + str(run / QUALITY_LABELS_FILE) +
        "`'s on this very sample."]
    for field in QUALITY_RUBRIC:
        lines += ["", "### `" + field + "`", ""] + table(
            ["ID", "Case", "Card text", AGENT_GRADER, "Earlier run", "This run"],
            [[label["id"], label["case"], cell(label["card_text"]), label[field],
              ", ".join(grade[field] for grade in earlier_grades[label["case"], label["card_text"]]),
              run_grades[sample_key(label)][field] if sample_key(label) in run_grades else "not graded"]
             for label in both])
    (out / CALIBRATION_AGREEMENT).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "Wrote the grader agreement to " + str(out / CALIBRATION_AGREEMENT) + "."


def main(argv: Optional[List[str]] = None) -> int:
    """The offer eval's subcommands on a run's folder, from `agent/`: `python -m sidecar.tests.offer_eval sheet <kind>
    <folder>` writes a blind grading sheet (write_sheet), and `join <kind> <folder> --grader <who>` joins it, graded,
    into the run's label file (join_sheet)."""
    parse = argparse.ArgumentParser(prog="python -m sidecar.tests.offer_eval",
                                    description="Grade a run's offers blind, offline.")
    commands = parse.add_subparsers(dest="command", required=True)
    sheet = commands.add_parser("sheet", help="write a blind grading sheet of a run's offers, and its key")
    join = commands.add_parser("join", help="join a graded sheet into the run's label file")
    for command in (sheet, join):
        command.add_argument("kind", choices=list(SHEETS))
        command.add_argument("folder", type=Path, help="the run's folder, holding its samples.jsonl")
    join.add_argument("--grader", required=True, help="who graded: a model ID such as claude-opus-5-5, or a name")
    calibration = commands.add_parser("calibration-sheet", help="draw a blind calibration sheet of a quality-graded "
                                      "run's offers, and its key")
    calibration.add_argument("run", type=Path, help="the run's folder, holding its quality sheet and key")
    calibration.add_argument("earlier", type=Path, help="an earlier run's folder, holding its quality labels")
    calibration.add_argument("out", type=Path, help="the folder to write the sheet and key into")
    calibration_join = commands.add_parser("calibration-join", help="join a filled copy of a calibration sheet into "
                                           "its grader's label file beside it")
    calibration_join.add_argument("filled", type=Path, help="the filled copy, beside the sheet's key")
    calibration_join.add_argument("--grader", required=True, help="who filled it, apart from every other pass: such "
                                  "as agent-grader or claude-opus-5-5-pass-1")
    agreement_report = commands.add_parser("calibration-agreement", help="write the grader agreement on a calibration "
                                           "sheet, from each grader's labels beside it")
    agreement_report.add_argument("run", type=Path, help="the run's folder, holding its quality labels")
    agreement_report.add_argument("earlier", type=Path, help="the earlier run's folder, holding its quality labels")
    agreement_report.add_argument("out", type=Path, help="the calibration sheet's folder, holding each grader's labels")
    finding_report = commands.add_parser("finding-report", help="draw a Finding eval run's reports again, reading its "
                                         "Finding grades")
    finding_report.add_argument("folder", type=Path, help="the run's folder, holding its samples.jsonl")
    args = parse.parse_args(argv)
    if args.command == "finding-report":
        write_finding_results(args.folder)
        print("Wrote " + str(args.folder / "report.md") + " and " + str(args.folder / "report.html") + ".")
        return 0
    try:
        said = (write_agreement(args.run, args.earlier, args.out) if args.command == "calibration-agreement" else
                write_calibration(args.run, args.earlier, args.out) if args.command == "calibration-sheet" else
                join_calibration(args.filled, args.grader) if args.command == "calibration-join" else
                write_sheet(args.folder, args.kind) if args.command == "sheet" else
                join_sheet(args.folder, args.kind, args.grader))
    except ValueError as refused:
        print(refused, file=sys.stderr)
        return 1
    print(said)
    return 0


if __name__ == "__main__":
    sys.exit(main())
