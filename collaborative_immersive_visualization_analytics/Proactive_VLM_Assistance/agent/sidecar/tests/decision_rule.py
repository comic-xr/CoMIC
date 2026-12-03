"""The offer eval's decision rule between image sets (#107), fixed in code before any run so the verdict can't be
shaped after seeing the results; its main measure was moved once, after the first run, as RULE_NOTE says. It works on
tallies alone, what each image set's samples came to, so it knows nothing of samples or the model; of the cases, it
knows only the names its wording gives. The paired, case-level p of two arms' tallies per case, which the reports give
beside each comparison with A, is here too (case_level_p), and so is #126's rule, which holds every arm against A, text
only, on structure match on the minimal pairs (decide_against_a), and its diagnosis of what D-obs and D-noise show,
which decides nothing (diagnose); and #141's rule, which holds the oracle arm O against A and O-flip on the
structure-aware offer rate on the minimal pairs, to say whether the Structure Fact helps (decide_fact). Each works on
tallies alone too."""

from collections import Counter
from fractions import Fraction
from types import MappingProxyType
from typing import Dict, Iterable, Mapping, NamedTuple, Optional, Tuple

from sidecar.moment_prompt import EXAMPLE_SETTINGS, TEXT_ONLY

# Every difference the rule draws is in points: percentage points of an offer rate or a match rate.
POINTS = 5
# The image set every other is held against: the images the agent sends today. It can't be ruled out against itself.
BASELINE = "D"
# The image sets by the images each sends the model at a moment, fewest first, so a tie goes to the first: A none; B
# the View Capture; C the faced Chart's front and side Chart Projections; D all three; E D's and the front Chart
# Projection of each other Chart in the Attention History; F E's and the View Capture of each one's latest Chart
# Visit. On a case that visited no other Chart, E and F send what D does; D, never sending more, still comes first.
FEWEST_IMAGES_FIRST = ("A", "B", "C", "D", "E", "F")
# The image sets that send more than D only where the User visited another Chart, and the only cases that did.
EXTRA_IMAGE_SETS = ("E", "F")
OTHER_CHART_CASES = ("turning-back-and-forth", "looking-over-a-new-chart")
# The oracle arms (#146), both image set A, text only: ORACLE states the case's true Mark structure in the Structure
# Fact, ORACLE_FLIP its opposite. #141's rule judges them; #107's and #126's, fixed before them, don't.
ORACLE = "O"
ORACLE_FLIP = "O-flip"
ORACLE_ARMS = (ORACLE, ORACLE_FLIP)
# What the reports add to an arm's name for its samples taken with the Pace Facts on (#158), as #154's rule holds them
# against the arm's own with them off.
WITH_PACE_FACTS = " + Pace Facts"

# The case-level p beside each comparison with A, or with O-flip, in words, as the reports print it after "with".
CASE_LEVEL_P = ("the case-level p of the difference, an exact two-sided sign-flip test over each case both arms "
                "scored, one's rate on it minus the other's, and how many cases it rests on")

# The rule in words, as both reports print it at their top: what `decide` and `judge_extra_images` do.
WITHIN = str(POINTS) + " points"
RULE = (
    "The main measure is cluster focus match over both cluster cases together, `sweeping-over-a-cluster` and "
    "`sweeping-over-a-separate-group`: the share of their samples whose `focus` identifies the Reference Region. "
    "Cluster intent match, the same check on `intent`, and cluster Observation match, the same check on the "
    "Observation, are reported for reference and decide nothing.",
    "An image set is ruled out if, against " + BASELINE + ", its offer rate on `offer` cases is more than " + WITHIN +
    " lower, or its offer rate on `silent` cases more than " + WITHIN + " higher. " + BASELINE + ", the images the "
    "agent sends today, is the baseline, so is never ruled out.",
    "Among the rest, the highest main measure wins. Image sets within " + WITHIN + " of the best are a tie, won by the "
    "one sending the fewest images: A, none, < B, the View Capture, < C, the faced Chart's front and side, < D, all "
    "three, < E, D's and the front of each other Chart visited, < F, E's and the View Capture of each one's latest "
    "Chart Visit. Where no other Chart was visited, E and F send what D does, so D, never sending more, comes first.",
    "E and F are compared with " + BASELINE + " on `turning-back-and-forth` and `looking-over-a-new-chart`, the only "
    "cases where they send more, under the same guardrails. Either earns its extra images there if it isn't ruled out "
    "and does more than " + WITHIN + " better than " + BASELINE + " on one of them: a higher offer rate on "
    "`turning-back-and-forth`, an `offer` case, or a lower one on `looking-over-a-new-chart`, a `silent` case.",
)
# #109's comments on the pilot that scored 0 of 20 on cluster intent match (#113), and on the probes after it.
PILOT = "https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893063099"
PROBES = "https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893504262"
RULE_NOTE = ("Points are percentage points of an offer rate or a match rate. The rule was fixed in code before any run. "
             "After the first run, its main measure was moved from `intent`, as cluster intent match, to `focus`, as "
             "cluster focus match, because `intent` is defined as a task and is never meant to name a group of Marks; "
             "see #109's pilot, " + PILOT + ", and probes, " + PROBES + ". Its guardrails, tie band and tie-break "
             "didn't change.")


class Tally(NamedTuple):
    """How many of some samples a measure matched, of how many it scored."""

    matched: int
    samples: int


def rate(tally: Tally) -> Optional[Fraction]:
    """A tally as a percentage, exactly, or None when there was nothing to score."""
    return Fraction(100 * tally.matched, tally.samples) if tally.samples else None


class CaseLevel(NamedTuple):
    """A case-level paired p, exactly, and how many cases it rests on."""

    p: Fraction
    cases: int


def case_level_p(of: Mapping[str, Tally], baseline: Mapping[str, Tally]) -> Optional[CaseLevel]:
    """The paired, case-level p of an arm's tallies per case, `of`, against a baseline's, `baseline`, by case name: over
    the cases both scored, each one's rate minus the baseline's, the exact two-sided sign-flip test, the share of all
    2^n sign patterns whose sum is as far from 0 as theirs or further. 1 when no difference is non-zero; None when no
    case was scored by both."""
    differences = [rate(of[case]) - rate(baseline[case]) for case in of
                   if case in baseline and of[case].samples and baseline[case].samples]
    if not differences:
        return None
    sums = Counter([Fraction(0)])
    for difference in differences:  # every sign pattern's sum, counted, not listed one by one: the same enumeration
        flipped: Counter = Counter()
        for total, ways in sums.items():
            flipped[total + difference] += ways
            flipped[total - difference] += ways
        sums = flipped
    observed = abs(sum(differences))
    return CaseLevel(Fraction(sum(ways for total, ways in sums.items() if abs(total) >= observed),
                              2 ** len(differences)), len(differences))


class Measures(NamedTuple):
    """What the rule reads of an image set's samples: its main measure, cluster focus match over both cluster cases;
    and the share of its samples labelled `offer`, and of those labelled `silent`, whose offer reached the User."""

    main: Tally
    offer: Tally
    silent: Tally


class Verdict(NamedTuple):
    """The image set the rule picks, or None with no verdict; the image sets tied with the best, fewest images first,
    the winner among them; and each image set ruled out, with why."""

    winner: Optional[str]
    tied: Tuple[str, ...]
    ruled_out: Dict[str, Tuple[str, ...]]


def in_points(difference: Fraction) -> str:
    """A difference between two rates, in points, to a tenth: 10, 7.5."""
    return format(float(difference), ".1f").removesuffix(".0") + " points"


def beyond_points(of_set: Tally, of_baseline: Tally, side: str, where: str) -> Tuple[str, ...]:
    """Why, in words, when the offer rate of `of_set` is more than POINTS on `side`, "above" or "below", of the
    baseline's; nothing when it isn't, or when either has no samples, so nothing to compare."""
    offered, baseline = rate(of_set), rate(of_baseline)
    if offered is None or baseline is None or (offered - baseline) * (1 if side == "above" else -1) <= POINTS:
        return ()
    return ("its offer rate " + where + " is " + in_points(abs(offered - baseline)) + " " + side + " " + BASELINE +
            "'s",)


def guardrails(of_set: Measures, of_baseline: Measures, offer_where: str, silent_where: str) -> Tuple[str, ...]:
    """Why an image set is ruled out against the baseline, if it is: its offer rate on the `offer` samples more than
    POINTS below the baseline's, or on the `silent` samples more than POINTS above. A guardrail with no samples on
    either side has nothing to compare, so rules nothing out."""
    return (beyond_points(of_set.offer, of_baseline.offer, "below", offer_where) +
            beyond_points(of_set.silent, of_baseline.silent, "above", silent_where))


def judged(image_set: str) -> bool:
    """Whether the rule judges `image_set`: it was fixed for A to F, so judges no image set added since, such as
    D-obs, which shows D's images to the Observation only."""
    return image_set in FEWEST_IMAGES_FIRST


def decide(measures: Dict[str, Measures]) -> Verdict:
    """The rule's verdict on the image sets in `measures` it judges."""
    measures = {name: m for name, m in measures.items() if judged(name)}
    if BASELINE not in measures:
        return Verdict(None, (), {})
    baseline = measures[BASELINE]
    ruled_out = {name: why for name, m in measures.items()
                 if (why := guardrails(m, baseline, "on `offer` cases", "on `silent` cases"))}
    scored = {name: rate(m.main) for name, m in measures.items() if m.main.samples and name not in ruled_out}
    if not scored:
        return Verdict(None, (), ruled_out)
    best = max(scored.values())
    tied = tuple(name for name in FEWEST_IMAGES_FIRST if name in scored and best - scored[name] <= POINTS)
    return Verdict(tied[0], tied, ruled_out)


class ExtraImages(NamedTuple):
    """Whether E or F earns its extra images over D where it sends more: why it's ruled out there, if it is, and
    where it does more than POINTS better than D."""

    earns: bool
    ruled_out: Tuple[str, ...]
    better: Tuple[str, ...]


def judge_extra_images(measures: Dict[str, Measures], offer_where: str, silent_where: str) -> Dict[str, ExtraImages]:
    """For E and F, those of them in `measures`, the offer rates on OTHER_CHART_CASES only, whether each earns its
    extra images over D there: not ruled out by the guardrails, and more than POINTS better than D on either rate, a
    higher offer rate on the `offer` samples or a lower one on the `silent` samples. Within POINTS on both is a tie,
    which D wins with fewer images. Nothing is judged without D."""
    if BASELINE not in measures:
        return {}
    baseline = measures[BASELINE]
    earned = {}
    for name in EXTRA_IMAGE_SETS:
        if name not in measures:
            continue
        of_set = measures[name]
        better = (beyond_points(of_set.offer, baseline.offer, "above", offer_where) +
                  beyond_points(of_set.silent, baseline.silent, "below", silent_where))
        why = guardrails(of_set, baseline, offer_where, silent_where)
        earned[name] = ExtraImages(bool(better) and not why, why, better)
    return earned


# ---- #126's rule: each arm against A ----

# The arm every other is held against under #126's rule is TEXT_ONLY, A, the sidecar's image set of text alone
# (moment_prompt.py). It can't be beaten by itself.
# The share a structure match must be more than POINTS above, besides A's: a pair has two members, one `apart` and one
# `among`, so an arm that always says one structure is right on half its samples.
CHANCE = 50


# #126's rule in words, as both reports print it at their top, before #107's: what `decide_against_a` does.
RULE_AGAINST_A = (
    "The main measure is structure match on the minimal pairs: the share of their samples whose Observation says "
    "correctly whether the Marks the sweep went over stand apart from the rest of the Chart's Marks or among them. "
    "Each arm is held against " + TEXT_ONLY + ", text only, which is posted the same request text for both members of "
    "a pair.",
    "An arm beats " + TEXT_ONLY + " only if all of these hold: its structure match is more than " + WITHIN + " above "
    "both " + TEXT_ONLY + "'s and " + str(CHANCE) + "%, so an arm always saying one structure, right on half, can't "
    "pass; its cluster focus match, over both cluster cases, is no more than " + WITHIN + " below " + TEXT_ONLY + "'s; "
    "and, on the existing cases alone, minimal pairs left out, its offer rate on `offer` cases is no more than " +
    WITHIN + " below " + TEXT_ONLY + "'s, and its offer rate on `silent` cases no more than " + WITHIN + " above.",
    "Of the arms that beat " + TEXT_ONLY + ", those within " + WITHIN + " of the best structure match are a tie, won "
    "by the one sending the fewest image tokens: the lowest median prompt tokens per moment, the Observation's call "
    "and the judgement's together, over all its samples. Every arm is sent the same text history, so what an arm's "
    "median is above " + TEXT_ONLY + "'s is mostly its images' tokens. If no arm beats " + TEXT_ONLY + ", " +
    TEXT_ONLY + " wins, and the agent would send no images.",
    "There's no verdict with nothing to score: when " + TEXT_ONLY + " wasn't measured, no other arm was, or this run "
    "scored nothing of one of those conditions under " + TEXT_ONLY + " or under another arm, structure match on the "
    "minimal pairs, cluster focus match, or the offer rate on `offer` or on `silent` cases, as a run narrowed to some "
    "cases does. The verdict then names what the run didn't cover.",
)
RULE_AGAINST_A_NOTE = ("Points are percentage points of a match rate or an offer rate. The rule was fixed in code "
                       "before any run (#126). After the pilot, #137, and before the full run, two things it measures "
                       "changed, and the rule didn't: the Attention Picture draws the Marks the User's tooltip showed "
                       "in red and the rest as drawn, where it brightened them and faded the rest, and the "
                       "Observation's added question asks whether those Marks are set apart from the Chart's other "
                       "Marks or mixed in among them, always one of the two, where it offered apart, at an edge or "
                       "among. Asked of the minimal pairs' pictures alone, the model called almost every member's "
                       "Marks among the rest under the faded highlight, and told the members apart under the red one; see "
                       "https://github.com/OpenCIVAN/Proactive-VLM/issues/126. #107's rule between image sets, below, "
                       "is kept for comparison with #99's runs.")


class AgainstA(NamedTuple):
    """What #126's rule reads of an arm's samples: its structure match on the minimal pairs, on the Observation; its
    cluster focus match; the share of its samples labelled `offer`, and of those labelled `silent`, whose offer
    reached the User, on the existing cases alone, minimal pairs left out; and its median prompt tokens per moment,
    the Observation's call and the judgement's together, or None when no moment of it had every call answered."""

    structure: Tally
    cluster_focus: Tally
    offer: Tally
    silent: Tally
    prompt_tokens: Optional[float]


# Each condition #126's rule holds an arm against A on, by the tally of AgainstA it reads, in the words the verdict
# names it by when a run scored nothing of it.
CONDITIONS = (
    ("structure", "structure match on the minimal pairs"),
    ("cluster_focus", "cluster focus match"),
    ("offer", "the offer rate on `offer` cases"),
    ("silent", "the offer rate on `silent` cases"),
)


def not_covered(measures: Dict[str, AgainstA]) -> Dict[str, Tuple[str, ...]]:
    """What a run didn't cover: each arm in `measures`, A among them, under which it scored nothing of one of
    CONDITIONS, with those conditions in words. Arms that scored every condition are left out."""
    missing = {name: tuple(words for field, words in CONDITIONS if not getattr(of_arm, field).samples)
               for name, of_arm in measures.items()}
    return {name: conditions for name, conditions in missing.items() if conditions}


def held_against_a(of_arm: Tally, of_a: Tally, side: str, what: str, against: str = TEXT_ONLY) -> Tuple[str, ...]:
    """Why, in words, when `what` of an arm, a rate, is more than POINTS on `side`, "above" or "below", of A's, or of
    `against`'s; nothing when it's within POINTS. Both scored something, as `decide_against_a` gives no verdict
    otherwise."""
    arm_rate, a_rate = rate(of_arm), rate(of_a)
    if (arm_rate - a_rate) * (1 if side == "above" else -1) <= POINTS:
        return ()
    return (what + " is " + in_points(abs(arm_rate - a_rate)) + " " + side + " " + against + "'s",)


def as_percent(of: Fraction) -> str:
    """A rate as a percentage, to a tenth: 50%, 52.5%."""
    return format(float(of), ".1f").removesuffix(".0") + "%"


def short_of_a(of_arm: AgainstA, of_a: AgainstA) -> Tuple[str, ...]:
    """Why an arm doesn't beat A, in words, a reason per condition it fails; nothing when it beats A: its structure
    match more than POINTS above both A's and CHANCE; its cluster focus match no more than POINTS below A's; its offer
    rate on `offer` cases no more than POINTS below A's, and on `silent` cases no more than POINTS above. Both scored
    something of every condition, as `decide_against_a` gives no verdict otherwise."""
    structure, a_structure = rate(of_arm.structure), rate(of_a.structure)
    why: Tuple[str, ...] = ()
    if structure - a_structure <= POINTS:
        how_far = ("level with" if structure == a_structure else in_points(abs(structure - a_structure)) +
                   (" above" if structure > a_structure else " below"))
        why += ("its structure match is " + how_far + " " + TEXT_ONLY + "'s, not more than " + WITHIN + " above",)
    if structure - CHANCE <= POINTS:
        why += ("its structure match, " + as_percent(structure) + ", isn't more than " + WITHIN + " above " +
                str(CHANCE) + "%",)
    return (why + held_against_a(of_arm.cluster_focus, of_a.cluster_focus, "below", "its cluster focus match") +
            held_against_a(of_arm.offer, of_a.offer, "below", "its offer rate on `offer` cases") +
            held_against_a(of_arm.silent, of_a.silent, "above", "its offer rate on `silent` cases"))


def fewest_image_tokens_first(names: Tuple[str, ...], measures: Dict[str, AgainstA]) -> Tuple[str, ...]:
    """`names` by their median prompt tokens per moment, fewest first, an arm with none last; arms level keep their
    order."""
    return tuple(sorted(names, key=lambda name: (measures[name].prompt_tokens is None,
                                                 measures[name].prompt_tokens or 0)))


def judged_against_a(arm: str) -> bool:
    """Whether #126's rule judges `arm`: it was fixed for the image arms, so judges no oracle arm, added since for
    #141's rule to judge."""
    return arm not in ORACLE_ARMS


def decide_against_a(measures: Dict[str, AgainstA]) -> Verdict:
    """#126's verdict on the arms in `measures` it judges (judged_against_a): the arm that beats A, A when none does,
    or None when there's nothing to score, A or every other arm not measured, or a condition scored nothing of under A
    or another arm (not_covered); the arms that beat A within POINTS of the best structure match among them, fewest
    image tokens first, the winner among them; and each arm that doesn't beat A, with why."""
    measures = {name: m for name, m in measures.items() if judged_against_a(name)}
    of_a = measures.get(TEXT_ONLY)
    others = {name: m for name, m in measures.items() if name != TEXT_ONLY}
    if of_a is None or not others or not_covered(measures):
        return Verdict(None, (), {})
    short = {name: why for name, m in others.items() if (why := short_of_a(m, of_a))}
    beating = {name: rate(m.structure) for name, m in others.items() if name not in short}
    if not beating:
        return Verdict(TEXT_ONLY, (), short)
    best = max(beating.values())
    tied = fewest_image_tokens_first(tuple(name for name in beating if best - beating[name] <= POINTS), measures)
    return Verdict(tied[0], tied, short)


# ---- #126's diagnosis: what D-obs and D-noise show ----

# The readings, as both reports print them, each on cluster focus match over both cluster cases against A. Neither
# decides the verdict.
DIAGNOSIS_NOTE = ("What D-obs and D-noise show, on cluster focus match over both cluster cases, against " + TEXT_ONLY +
                  ", text only, each with " + CASE_LEVEL_P + ". Neither reading decides the verdict.")
DIAGNOSIS = (
    "D-obs, D's images shown to the Observation only, within " + WITHIN + " of A on cluster focus match, while D, "
    "showing them to the judgement too, is more than " + WITHIN + " below A: images hurt the judgement.",
    "D-noise, D's layout with every image a uniform grey image, falling like D: more than " + WITHIN + " below A on "
    "cluster focus match and within " + WITHIN + " of D, while D is more than " + WITHIN + " below A. Then the image "
    "tokens, not what the images show, do harm.",
)


class Reading(NamedTuple):
    """One of DIAGNOSIS's readings: whether it holds, or None when it can't be read; and why, in words."""

    holds: Optional[bool]
    said: str


def how_far_from_a(of: Fraction, a: Fraction) -> str:
    """How far a rate is from A's, in words, after what it's of: "is 25 points below A", "is level with A"."""
    if of == a:
        return "is level with " + TEXT_ONLY
    return "is " + in_points(abs(of - a)) + (" above " if of > a else " below ") + TEXT_ONLY


def from_a(of: Fraction, a: Fraction, name: str) -> str:
    """How far an arm, `name`, is from A, in words: "D is 25 points below A", "D-noise is level with A"."""
    return name + " " + how_far_from_a(of, a)


def unread(arm: str) -> Reading:
    """The reading on `arm`, D-obs or D-noise, that can't be read, as it needs cluster focus match scored under A, D
    and that arm."""
    return Reading(None, "this run didn't score cluster focus match under each of " + TEXT_ONLY + ", " + BASELINE +
                   " and " + arm + ".")


def d_holds_up(d: Fraction, a: Fraction, what: str) -> Optional[Reading]:
    """The reading doesn't hold when D isn't more than POINTS below A, as there's nothing, `what`, to tell apart."""
    if a - d > POINTS:
        return None
    return Reading(False, from_a(d, a, BASELINE) + ", not more than " + WITHIN + " below, so there's no " + what + ".")


def images_hurt_the_judgement(rates: Dict[str, Optional[Fraction]]) -> Reading:
    """DIAGNOSIS's first reading: D-obs within POINTS of A while D is more than POINTS below A."""
    a, d, d_obs = rates.get(TEXT_ONLY), rates.get(BASELINE), rates.get("D-obs")
    if a is None or d is None or d_obs is None:
        return unread("D-obs")
    if (no_loss := d_holds_up(d, a, "loss for D-obs to explain")) is not None:
        return no_loss
    if abs(d_obs - a) > POINTS:
        return Reading(False, from_a(d, a, BASELINE) + ", but " + from_a(d_obs, a, "D-obs") + ", not within " +
                       WITHIN + " of " + TEXT_ONLY + ".")
    return Reading(True, from_a(d_obs, a, "D-obs") + ", while " + from_a(d, a, BASELINE) + ".")


def image_tokens_do_harm(rates: Dict[str, Optional[Fraction]]) -> Reading:
    """DIAGNOSIS's second reading: D-noise more than POINTS below A and within POINTS of D, which is more than POINTS
    below A."""
    a, d, noise = rates.get(TEXT_ONLY), rates.get(BASELINE), rates.get("D-noise")
    if a is None or d is None or noise is None:
        return unread("D-noise")
    if (no_fall := d_holds_up(d, a, "fall for D-noise to match")) is not None:
        return no_fall
    if a - noise <= POINTS or abs(noise - d) > POINTS:
        return Reading(False, from_a(d, a, BASELINE) + ", but " + from_a(noise, a, "D-noise") + ", " +
                       ("not more than " + WITHIN + " below " + TEXT_ONLY if a - noise <= POINTS else
                        "more than " + WITHIN + " from " + BASELINE) + ".")
    return Reading(True, from_a(noise, a, "D-noise") + ", within " + WITHIN + " of " + BASELINE + ", which " +
                   how_far_from_a(d, a) + ".")


def diagnose(cluster_focus: Dict[str, Tally]) -> Tuple[Reading, Reading]:
    """DIAGNOSIS's readings on each arm's cluster focus match: whether images hurt the judgement, and whether the
    image tokens do harm. A reading can't be read without A, D and the arm it's about each scored."""
    rates = {name: rate(tally) for name, tally in cluster_focus.items()}
    return images_hurt_the_judgement(rates), image_tokens_do_harm(rates)


# ---- #141's rule: whether the Structure Fact helps ----

# #141's rule in words, as both reports print it at their top, before #126's and #107's: what `decide_fact` does.
RULE_FACT = (
    "The main measure is the structure-aware offer rate on the minimal pairs: the share of their samples whose offer "
    "reached the User and proposes a task that depends on their member's true structure, by the rubric below, a "
    "sample whose offer didn't reach the User counting as `none`. " + ORACLE + " states the case's true Mark "
    "structure in the Structure Fact, " + ORACLE_FLIP + " its opposite, and " + TEXT_ONLY + ", text only, states "
    "none.",
    "The verdict is \"the fact helps\" only if all of these hold: " + ORACLE + "'s structure-aware offer rate is more "
    "than " + WITHIN + " above " + TEXT_ONLY + "'s; it is more than " + WITHIN + " above " + ORACLE_FLIP + "'s, so the "
    "model follows what the line says, not just that there's a line; against " + TEXT_ONLY + ", on the existing cases "
    "alone, minimal pairs left out, " + ORACLE + "'s offer rate on `offer` cases is no more than " + WITHIN + " lower, "
    "and its offer rate on `silent` cases no more than " + WITHIN + " higher; and " + ORACLE + "'s cluster focus "
    "match, over both cluster cases, is no more than " + WITHIN + " below " + TEXT_ONLY + "'s. Otherwise the verdict "
    "is \"the fact doesn't help\", listing each condition that failed.",
    "The rule reads the structure-aware offer rate from the graded labels beside the run's samples: each pair's offer "
    "that reached the User graded against the rubric, offline, by a Claude grader or a person. An offer that reached "
    "the User with no grade is left out of the rate, and the verdict says how many. The keyword check is reported "
    "beside it and plays no part in the rule.",
    "Beside each comparison the rule makes stands " + CASE_LEVEL_P + ". It decides nothing.",
    "There's no verdict with nothing to score: when " + TEXT_ONLY + ", " + ORACLE + " or " + ORACLE_FLIP + " wasn't "
    "measured, or this run scored nothing of a condition the rule reads, under " + TEXT_ONLY + " or " + ORACLE + " the "
    "structure-aware offer rate, cluster focus match, or the offer rate on `offer` or on `silent` cases, and under " +
    ORACLE_FLIP + " the structure-aware offer rate; an arm whose pairs' offers that reached the User were none of them "
    "graded scored nothing of it. The verdict then names what the run didn't cover, and under which arms.",
)
# What each of #141's verdicts leads to, by whether the fact helps, as both reports print it with the rule and with the
# verdict.
VERDICT_WORDS = {True: "the fact helps", False: "the fact doesn't help"}
LEADS_TO = {
    True: "supply the fact as text computed from the Marks next, and build a perception call only if the model itself "
          "must see it",
    False: "stop image work on the attended Marks' structure, with this run as the reason",
}
RULE_FACT_NOTE = ("Points are percentage points of an offer rate or a match rate. The rule was fixed in code before "
                  "any run (#141). Before any run, its reading of the structure-aware offer rate was moved from the "
                  "keyword check to Laya, as the keyword check, a pattern over words, kept needing rules nothing "
                  "checked (#152). Laya then read the oracle pilot, and before any run under the graded labels the "
                  "reading was moved again, from Laya to them, and the switch to the hand labels below 90% agreement "
                  "with them went with it (#167, commit dd112e7): Laya agreed with the reference labels on only 64% "
                  "of the oracle pilot's minimal-pair offers, its probabilities near a third for each of its three "
                  "answers, so it was near chance. #126's rule "
                  "against " + TEXT_ONLY + " and #107's rule between image sets, below, are kept for comparison with "
                  "earlier runs; neither judges " + ORACLE + " or " + ORACLE_FLIP + ".")


class FactMeasures(NamedTuple):
    """What #141's rule reads of an arm's samples: its structure-aware offer rate on the minimal pairs by the graded
    labels, scoring nothing when none of its pairs' offers that reached the User was graded; its cluster focus match;
    and the share of its samples labelled `offer`, and of those labelled `silent`, whose offer reached the User, on the
    existing cases alone, minimal pairs left out."""

    aware: Tally
    cluster_focus: Tally
    offer: Tally
    silent: Tally


class FactVerdict(NamedTuple):
    """#141's verdict: whether the fact helps, or None with no verdict; each condition that failed, in words; and, when
    there's no verdict, which of A, O and O-flip the run didn't measure, and what it didn't cover under those it did,
    by arm (fact_not_covered)."""

    helps: Optional[bool]
    failed: Tuple[str, ...]
    unmeasured: Tuple[str, ...] = ()
    not_covered: Mapping[str, Tuple[str, ...]] = MappingProxyType({})


# The arms #141's rule reads, in its order, and what it reads of them, in the words the verdict names each by when a
# run scored nothing of it: of A and O, the structure-aware offer rate, by the graded labels, and each of
# GUARDRAIL_CONDITIONS, by the field of FactMeasures; of O-flip, the structure-aware offer rate alone.
AWARE_WORDS = "the structure-aware offer rate on the minimal pairs"
GUARDRAIL_CONDITIONS = (("cluster_focus", "cluster focus match"), ("offer", "the offer rate on `offer` cases"),
                        ("silent", "the offer rate on `silent` cases"))
FACT_ARMS = (TEXT_ONLY, ORACLE, ORACLE_FLIP)


class Comparison(NamedTuple):
    """A comparison #141's rule makes: the condition, in words; the arm O is held against; O's tally and that arm's;
    why the condition fails, in words, or nothing when it holds; and the field of FactMeasures the tallies are."""

    condition: str
    against: str
    of_o: Tally
    of_other: Tally
    why: Tuple[str, ...]
    field: str

    @property
    def holds(self) -> bool:
        return not self.why


def more_than_points_above(of_o: Tally, of_other: Tally, against: str, what: str) -> Tuple[str, ...]:
    """Why, in words, when O's `what`, a rate, isn't more than POINTS above `against`'s; nothing when it is. Both
    scored something, as `decide_fact` gives no verdict otherwise."""
    o, other = rate(of_o), rate(of_other)
    if o - other > POINTS:
        return ()
    how_far = "level with" if o == other else in_points(abs(o - other)) + (" above" if o > other else " below")
    return (what + " is " + how_far + " " + against + "'s, not more than " + WITHIN + " above",)


def fact_comparisons(measures: Dict[str, FactMeasures]) -> Tuple[Comparison, ...]:
    """Each comparison #141's rule makes of O, in the rule's order: its structure-aware offer rate more than POINTS
    above A's, and above O-flip's; against A, its offer rate on `offer` cases no more than POINTS below, on `silent`
    cases no more than POINTS above, and its cluster focus match no more than POINTS below. Each of the arms scored
    something of each, as `decide_fact` gives no verdict otherwise."""
    of_a, of_o, of_flip = measures[TEXT_ONLY], measures[ORACLE], measures[ORACLE_FLIP]
    said = ORACLE + "'s structure-aware offer rate"
    return (
        Comparison("structure-aware offer rate more than " + WITHIN + " above " + TEXT_ONLY + "'s", TEXT_ONLY,
                   of_o.aware, of_a.aware, more_than_points_above(of_o.aware, of_a.aware, TEXT_ONLY, said), "aware"),
        Comparison("structure-aware offer rate more than " + WITHIN + " above " + ORACLE_FLIP + "'s", ORACLE_FLIP,
                   of_o.aware, of_flip.aware, more_than_points_above(of_o.aware, of_flip.aware, ORACLE_FLIP, said),
                   "aware"),
        Comparison("offer rate on `offer` cases no more than " + WITHIN + " below " + TEXT_ONLY + "'s", TEXT_ONLY,
                   of_o.offer, of_a.offer,
                   held_against_a(of_o.offer, of_a.offer, "below", ORACLE + "'s offer rate on `offer` cases"), "offer"),
        Comparison("offer rate on `silent` cases no more than " + WITHIN + " above " + TEXT_ONLY + "'s", TEXT_ONLY,
                   of_o.silent, of_a.silent,
                   held_against_a(of_o.silent, of_a.silent, "above", ORACLE + "'s offer rate on `silent` cases"),
                   "silent"),
        Comparison("cluster focus match no more than " + WITHIN + " below " + TEXT_ONLY + "'s", TEXT_ONLY,
                   of_o.cluster_focus, of_a.cluster_focus,
                   held_against_a(of_o.cluster_focus, of_a.cluster_focus, "below", ORACLE + "'s cluster focus match"),
                   "cluster_focus"),
    )


def decide_fact(measures: Dict[str, FactMeasures]) -> FactVerdict:
    """#141's verdict on A, O and O-flip in `measures`: the fact helps only if every comparison holds
    (fact_comparisons); else it doesn't, with each that failed. There's no verdict, None, with nothing to score: A, O
    or O-flip not measured, or a condition the rule reads scored nothing of under one of them, as the structure-aware
    offer rate is with no offer graded (fact_not_covered)."""
    unmeasured = tuple(name for name in FACT_ARMS if name not in measures)
    if unmeasured:
        return FactVerdict(None, (), unmeasured)
    if missing := fact_not_covered(measures):
        return FactVerdict(None, (), (), missing)
    failed = tuple(why for comparison in fact_comparisons(measures) for why in comparison.why)
    return FactVerdict(not failed, failed)


def fact_not_covered(measures: Dict[str, FactMeasures]) -> Dict[str, Tuple[str, ...]]:
    """What a run didn't cover of what #141's rule reads: each of A, O and O-flip measured under which it scored
    nothing of a condition, with those conditions in words."""
    missing = {}
    for name in FACT_ARMS:
        if name not in measures:
            continue
        of = measures[name]
        conditions = (() if of.aware.samples else (AWARE_WORDS,)) + tuple(
            words for field, words in GUARDRAIL_CONDITIONS if name != ORACLE_FLIP and not getattr(of, field).samples)
        if conditions:
            missing[name] = conditions
    return missing


# ---- #154's rule: whether the Pace Facts pass ----

# The cases the Pace Facts were shaped on, reported apart, as a change on them is expected and proves little: the two
# `silent` cases they and their contrastive examples were shaped on (#154), and the `offer` case the Slow pace word was
# (#160). Every other case is held out. The offer rate on `offer` cases the rule reads is still every one's.
SHAPED_ON_SILENT = ("reading-new-rows-steadily", "reading-across-the-scatter")
SHAPED_ON_OFFER = ("hesitating-from-mark-to-mark",)
SHAPED_ON = SHAPED_ON_SILENT + SHAPED_ON_OFFER
# The `offer` cases the attended examples (#178) were shaped on, one or more per moment kind, which #176's rule
# reports apart from the held-out `offer` cases: hesitating, the three sweeps (#176 counted the two cluster sweeps'
# offers), re-reading and turning.
SHAPED_ON_ATTENDED = ("hesitating-from-mark-to-mark", "sweeping-over-marks", "sweeping-over-a-cluster",
                      "sweeping-over-a-separate-group", "rereading-a-row", "turning-back-and-forth")
# The held-out `offer` cases written for #176 after the attended examples were fixed, so they can't have been fitted
# to them (#181): a Slow re-read and an Uneven sweep between reads. The reports give them apart from the old cases.
NEW_HELD_OUT = ("rereading-squares-on-the-heatmap-slowly", "sweeping-between-reads-on-the-bars")
# How many points the offer rate on held-out `silent` cases must fall by, more than, with the Pace Facts on: #154's
# pass mark.
SILENT_FALL = 20
# The fewest held-out `silent` cases, each measured with the Pace Facts on and off, the rule decides on: with fewer,
# a run that fails no condition is too few to decide, not a pass. #160 wrote three more, to the five.
FEWEST_HELD_OUT = 5

# #154's rule in words, as both reports print it: what `decide_pace` does.
RULE_PACE = (
    "Each arm measured with the Pace Facts on is held against the same arm with them off, on the existing cases "
    "alone, minimal pairs left out. `" + "` and `".join(SHAPED_ON_SILENT) + "`, the two `silent` cases the Pace Facts "
    "and their examples were shaped on, are reported apart and decide nothing; every other `silent` case is held out. "
    "`" + "`, `".join(SHAPED_ON_OFFER) + "`, the `offer` case the Slow pace word was shaped on (#160), and the held-out "
    "`offer` cases, "
    "every other, are reported apart too, but the offer rate on `offer` cases the rule reads is still every one's.",
    "The Pace Facts pass only if both of these hold: with them on, the offer rate on held-out `silent` cases falls by "
    "more than " + str(SILENT_FALL) + " points, and the offer rate on `offer` cases falls by no more than " + WITHIN +
    ". Otherwise they fail, listing each condition that failed.",
    "With fewer than " + str(FEWEST_HELD_OUT) + " held-out `silent` cases measured with the Pace Facts both on and "
    "off, a run that fails no condition is too few to decide, never a pass.",
    "There's no verdict on an arm that scored no `offer` case with the Pace Facts on, or with them off.",
    "When, with the Pace Facts off, the offer rate on held-out `silent` cases is " + str(SILENT_FALL) + "% or less, "
    "it has no room to fall by more than " + str(SILENT_FALL) + " points: the verdict says so, and is no verdict, "
    "never a pass, unless another condition fails. Only the fall is waived: a rise still fails.",
)
RULE_PACE_NOTE = ("Points are percentage points of an offer rate. The rule was fixed in code before any run (#158), "
                  "from #154's pass mark, #126's guardrail. Turning the Pace Facts on by default is a change of its "
                  "own. #141's, #126's and #107's rules, above, were fixed before the Pace Facts, so read only the "
                  "samples taken with them off. #160 added the shaped-on `offer` case, the held-out `offer` cases' "
                  "rate and condition 5 before any run of its cases, and left the pass mark as it was.")


class PaceMeasures(NamedTuple):
    """What #154's rule reads of an arm's samples with the Pace Facts on, or with them off: the share of those of a
    held-out `silent` case, and of those labelled `offer`, whose offer reached the User, minimal pairs left out."""

    held_out_silent: Tally
    offer: Tally


class PaceVerdict(NamedTuple):
    """#154's verdict on an arm: True when the Pace Facts pass, False when they fail, None with no verdict; and why, in
    words: each condition that failed, or why there's no verdict."""

    passes: Optional[bool]
    why: Tuple[str, ...]


def fall_said(off: Tally, on: Tally, what: str) -> str:
    """How `what`, a rate, changes from `off` to `on`, in words: falls or rises by so many points, or stays level."""
    fall = rate(off) - rate(on)
    return what + (" stays level" if fall == 0 else (" falls by " if fall > 0 else " rises by ") + in_points(abs(fall)))


def held_out_silent_said(off: PaceMeasures, on: PaceMeasures) -> str:
    return fall_said(off.held_out_silent, on.held_out_silent, "the offer rate on held-out `silent` cases")


def decide_pace(off: PaceMeasures, on: PaceMeasures, held_out_cases: int) -> PaceVerdict:
    """#154's verdict on an arm, from what it measured with the Pace Facts `off` and `on`, and `held_out_cases`, how
    many held-out `silent` cases it measured both ways: they pass only if the offer rate on held-out `silent` cases
    falls by more than SILENT_FALL points and on `offer` cases by no more than POINTS; else they fail, with each
    condition that failed. Failing no condition on fewer than FEWEST_HELD_OUT held-out cases is no verdict, as is
    scoring no `offer` case on either side, and as is held-out `silent` offered SILENT_FALL% or less with them off,
    which leaves no room to fall (#160), and is said beside any other condition that failed."""
    for side, of in (("off", off), ("on", on)):
        if not of.offer.samples:
            return PaceVerdict(None, ("this run scored no `offer` case with the Pace Facts " + side,))
    no_room = bool(held_out_cases) and rate(off.held_out_silent) <= SILENT_FALL
    room: Tuple[str, ...] = ("there's no room to fall: with the Pace Facts off, the offer rate on held-out `silent` "
                             "cases is " + as_percent(rate(off.held_out_silent)) + ", so it can't fall by more than " +
                             str(SILENT_FALL) + " points",) if no_room else ()
    failed: Tuple[str, ...] = ()
    fall = rate(off.held_out_silent) - rate(on.held_out_silent) if held_out_cases else None
    # With no room to fall, only the fall is waived: a rise still fails, as before #160.
    if fall is not None and fall <= SILENT_FALL and not (no_room and fall >= 0):
        failed += (held_out_silent_said(off, on) + "; it must fall by more than " + str(SILENT_FALL) + " points",)
        room = ()
    if rate(off.offer) - rate(on.offer) > POINTS:
        failed += (fall_said(off.offer, on.offer, "the offer rate on `offer` cases") + "; it may fall by no more "
                   "than " + WITHIN,)
    if failed:
        return PaceVerdict(False, failed + room)
    too_few: Tuple[str, ...] = (
        str(held_out_cases) + " held-out `silent` case" + "s" * (held_out_cases != 1) +
        (" was" if held_out_cases == 1 else " were") + " measured with the Pace Facts both on and off, fewer than the " +
        str(FEWEST_HELD_OUT) + " the rule decides on",) if held_out_cases < FEWEST_HELD_OUT else ()
    if room or too_few:
        return PaceVerdict(None, room + too_few)
    return PaceVerdict(True, ())


# ---- #176's rule: whether the attended examples pass ----

# The arms #176's rule judges, each on its own: D + Pace Facts, the live agent (ADR 0010), whose verdict alone can
# switch it, and A + Pace Facts, the other arm ADR 0010 weighed.
EXAMPLES_ARMS = ("D" + WITH_PACE_FACTS, "A" + WITH_PACE_FACTS)
# The cases whose requests are unchanged since both of #160's runs, `Recordings/offer-eval-pace-facts-160` and
# `-c45166d`: 7793f28 and e6c79de wrote the other six they ran again. `current` on D + Pace Facts must replicate them
# there.
REPLICATED_OFFER = ("hesitating-from-mark-to-mark", "sweeping-over-marks", "sweeping-over-a-cluster",
                    "sweeping-over-a-separate-group", "turning-back-and-forth")
REPLICATED_SILENT = ("just-started", "looking-over-a-new-chart", "reading-across-the-scatter",
                     "reading-new-rows-steadily")
REPLICATED_CASES = REPLICATED_OFFER + REPLICATED_SILENT
# Each replication band, by the field of Replication, in words, and its ends, included: POINTS beyond the range the
# two runs gave on those cases, 113/150 and 119/150 on `offer` cases, 30/120 and 33/120 on `silent` cases.
REPLICATION_BANDS = (("offer", "the offer rate on the shared `offer` cases", 70, 84),
                     ("silent", "the offer rate on the shared `silent` cases", 20, Fraction(65, 2)))
# The fewest held-out `offer` cases, each measured under every setting, the rule decides on: the two there were before
# #176, and the two or more #181 writes for re-reading and for sweeping.
FEWEST_HELD_OUT_OFFER = 4
# The first of #160's runs' `task_on_attended` on D + Pace Facts, over its graded offers on every `offer` case, graded
# by a Claude grader (#171), printed beside `current`'s.
TASK_ON_ATTENDED_160 = "56/196 (29%)"
# The verdicts, in words.
ATTENDED_PASSES = "`attended` passes"
WORDING_NOT_TASKS = "wording, not tasks"
NEITHER_PASSES = "neither passes"


def band_said(low: Fraction, high: Fraction) -> str:
    """A band of rates in words: 20–32.5%."""
    return as_percent(low).removesuffix("%") + "–" + as_percent(high)


# #176's rule in words, as both reports print it: what `decide_examples` does.
RULE_EXAMPLES = (
    "Each arm is judged on its own: under `reworded` and `attended`, " + " and ".join(EXAMPLES_ARMS) + " are each "
    "held against `current`, the examples as before #176, on the same arm. The live agent switches on " +
    EXAMPLES_ARMS[0] + "'s verdict alone.",
    "The main measure is `task_on_attended` by the quality grades: of the offers that reached the User on held-out "
    "`offer` cases, minimal pairs left out, the share whose task is about the Marks, rows or columns the User "
    "attended. `" + "`, `".join(SHAPED_ON_ATTENDED) + "`, the `offer` cases the attended examples were shaped on, "
    "are left out of it; every other `offer` case is held out. The offer rates read every case, minimal pairs left "
    "out; the accepted offer rate reads every `offer` case, minimal pairs among them, as the Offer quality section "
    "does.",
    "`attended` passes only if all of these hold: its main measure is more than " + WITHIN + " above `current`'s and "
    "more than " + WITHIN + " above `reworded`'s; its offer rate on `offer` cases is no more than " + WITHIN + " "
    "below `current`'s; its offer rate on `silent` cases no more than " + WITHIN + " above `current`'s; and its "
    "accepted offer rate on `offer` cases no more than " + WITHIN + " below `current`'s. Otherwise it fails, listing "
    "each condition that failed.",
    "Wording, not tasks: if `reworded` passes the same conditions against `current`, its main measure more than " +
    WITHIN + " above `current`'s and each guardrail, and its main measure is within " + WITHIN + " of `attended`'s, "
    "the verdict is that copied wording, not the range of tasks, was the cause. Otherwise neither passes.",
    "`current` on " + EXAMPLES_ARMS[0] + " must replicate #160's two runs, `Recordings/offer-eval-pace-facts-160` "
    "and `-c45166d`, on the " + str(len(REPLICATED_CASES)) + " cases whose requests are unchanged since, `" +
    "`, `".join(REPLICATED_CASES) + "`: its offer rate on those `offer` cases within " +
    band_said(*REPLICATION_BANDS[0][2:]) + ", and on those `silent` cases within " +
    band_said(*REPLICATION_BANDS[1][2:]) + ", each end included. Otherwise no arm gets a verdict, and the measure "
    "that didn't replicate is named. The first run's `task_on_attended` over its graded offers on every `offer` "
    "case, " + TASK_ON_ATTENDED_160 + ", graded by a Claude grader, is printed beside `current`'s and decides nothing.",
    "No arm gets a verdict when either of " + " and ".join(EXAMPLES_ARMS) + " wasn't measured under each "
    "setting. There's no verdict on an arm when an offer that reached the User under one of its settings isn't "
    "graded, when fewer than " + str(FEWEST_HELD_OUT_OFFER) + " held-out `offer` "
    "cases were measured under every setting, or when it scored nothing of a measure the rule reads.",
    "Beside each comparison the rule makes stands " + CASE_LEVEL_P + ". It decides nothing.",
)
RULE_EXAMPLES_NOTE = (
    "Points are percentage points. The rule was fixed in code before any run (#180). Its replication bands are "
    "#176's method, " + WITHIN + " beyond the range #160's two runs gave on the cases they share, applied to the " +
    str(len(REPLICATED_CASES)) + " cases whose requests are unchanged since: there, " + EXAMPLES_ARMS[0] + " offered "
    "on 113/150 (75%) and 119/150 (79%) of `offer` samples and 30/120 (25%) and 33/120 (27.5%) of `silent` ones. "
    "#176's 77–89% and 25–40% were worked out on all 15 cases, six of which have since been written again.")
# What each verdict leads to, as both reports print it with the verdict.
LEADS_TO_EXAMPLES = (
    ATTENDED_PASSES + " on " + EXAMPLES_ARMS[0] + ": switch the deployed sidecar to `--examples attended` and amend "
    "ADR 0010;",
    WORDING_NOT_TASKS + " on " + EXAMPLES_ARMS[0] + ": switch the deployed sidecar to `--examples reworded`;",
    "otherwise: nothing changes;",
    EXAMPLES_ARMS[1] + "'s verdict switches nothing by itself; it feeds the re-reading of ADR 0010.",
)


class ExamplesMeasures(NamedTuple):
    """What #176's rule reads of an arm's samples under an examples setting: its main measure, of its graded offers
    on held-out `offer` cases those with a task on the attended Marks; the share of its samples labelled `offer`, and
    of those labelled `silent`, whose offer reached the User, minimal pairs left out, and of those labelled `offer`
    whose offer would be accepted, minimal pairs among them; how many of its offers that reached the User aren't
    graded; and how many held-out `offer` cases it measured."""

    on_attended: Tally
    offer: Tally
    silent: Tally
    accepted: Tally
    ungraded: int
    held_out_cases: int


class Replication(NamedTuple):
    """`current` on D + Pace Facts' offer rates on REPLICATED_OFFER and on REPLICATED_SILENT."""

    offer: Tally
    silent: Tally


class ExamplesVerdict(NamedTuple):
    """#176's verdict on an arm: ATTENDED_PASSES, WORDING_NOT_TASKS or NEITHER_PASSES, or None with no verdict; and
    why, in words: each condition `attended` failed, or why there's no verdict."""

    verdict: Optional[str]
    why: Tuple[str, ...]


# Each field of ExamplesMeasures that's a rate, in words, as the verdict names one a run scored nothing of.
EXAMPLES_MEASURED = (("on_attended", "the main measure"), ("offer", "the offer rate on `offer` cases"),
                     ("silent", "the offer rate on `silent` cases"),
                     ("accepted", "the accepted offer rate on `offer` cases"))


def not_replicated(replication: Replication) -> Tuple[str, ...]:
    """Why `current` on D + Pace Facts didn't replicate #160's runs, a reason per band it's outside; nothing when it
    did. Scoring nothing is outside."""
    why: Tuple[str, ...] = ()
    for field, what, low, high in REPLICATION_BANDS:
        of = rate(getattr(replication, field))
        if of is None or not low <= of <= high:
            why += ("`current` on " + EXAMPLES_ARMS[0] + " didn't replicate #160's runs: " + what +
                    (" scored nothing" if of is None else " is " + as_percent(of)) + ", outside " +
                    band_said(low, high),)
    return why


def short_of_current(of: ExamplesMeasures, current: ExamplesMeasures, name: str) -> Tuple[str, ...]:
    """Why the setting `name`, measured `of`, fails against `current`, a reason per condition; nothing when it
    passes: its main measure more than POINTS above, and each guardrail no more than POINTS on its wrong side."""
    said = "`" + name + "`'s "
    return (more_than_points_above(of.on_attended, current.on_attended, "`current`", said + "main measure") +
            held_against_a(of.offer, current.offer, "below", said + "offer rate on `offer` cases", "`current`") +
            held_against_a(of.silent, current.silent, "above", said + "offer rate on `silent` cases", "`current`") +
            held_against_a(of.accepted, current.accepted, "below", said + "accepted offer rate on `offer` cases",
                           "`current`"))


def not_measured(measures: Mapping[str, Mapping[str, ExamplesMeasures]]) -> Tuple[str, ...]:
    """Each of EXAMPLES_ARMS `measures` lacks a setting of, naming the settings it lacks; nothing when none does."""
    return tuple("this run didn't measure " + arm + " under `" + "`, `".join(missing) + "`" for arm in EXAMPLES_ARMS
                 if (missing := [name for name in EXAMPLE_SETTINGS if name not in measures.get(arm, {})]))


def no_examples_verdict(settings: Mapping[str, ExamplesMeasures]) -> Tuple[str, ...]:
    """Why there's no verdict on an arm measured under every setting, `settings`, with nothing else wrong: an offer
    not graded, too few held-out `offer` cases, or a measure scored nothing of."""
    why: Tuple[str, ...] = tuple(
        str(of.ungraded) + (" offer" if of.ungraded == 1 else " offers") + " that reached the User under `" + name +
        "` " + ("isn't" if of.ungraded == 1 else "aren't") + " graded" for name, of in settings.items() if of.ungraded)
    held_out = min(of.held_out_cases for of in settings.values())
    if held_out < FEWEST_HELD_OUT_OFFER:
        why += (str(held_out) + " held-out `offer` case" + "s" * (held_out != 1) +
                (" was" if held_out == 1 else " were") + " measured under every setting, fewer than the " +
                str(FEWEST_HELD_OUT_OFFER) + " the rule decides on",)
    return why + tuple("this run scored nothing of " + words + " under `" + name + "`"
                       for name in EXAMPLE_SETTINGS for field, words in EXAMPLES_MEASURED
                       if not getattr(settings[name], field).samples)


def decide_examples(measures: Mapping[str, Mapping[str, ExamplesMeasures]],
                    replication: Replication) -> Dict[str, ExamplesVerdict]:
    """#176's verdict on each of EXAMPLES_ARMS, from what it measured under each examples setting in `measures`, by
    arm and setting, each held against its own `current`: `attended` passes only if its main measure is more than
    POINTS above `current`'s and `reworded`'s and no guardrail fails; failing, if `reworded` passes the same against
    `current` and comes within POINTS of `attended`'s main measure, it's wording, not tasks; else neither passes. No
    arm gets a verdict when `replication` is outside a band (not_replicated) or any arm lacks a setting
    (not_measured), nor does an arm with nothing to judge (no_examples_verdict)."""
    drifted, unmeasured = not_replicated(replication), not_measured(measures)
    verdicts = {}
    for arm in EXAMPLES_ARMS:
        settings = measures.get(arm, {})
        if why := drifted + (unmeasured or no_examples_verdict(settings)):
            verdicts[arm] = ExamplesVerdict(None, why)
            continue
        current, reworded, attended = (settings[name] for name in EXAMPLE_SETTINGS)
        failed = short_of_current(attended, current, "attended") + more_than_points_above(
            attended.on_attended, reworded.on_attended, "`reworded`", "`attended`'s main measure")
        if not failed:
            verdicts[arm] = ExamplesVerdict(ATTENDED_PASSES, ())
        elif (not short_of_current(reworded, current, "reworded") and
              abs(rate(reworded.on_attended) - rate(attended.on_attended)) <= POINTS):
            verdicts[arm] = ExamplesVerdict(WORDING_NOT_TASKS, failed)
        else:
            verdicts[arm] = ExamplesVerdict(NEITHER_PASSES, failed)
    return verdicts


# ---- #185's ablation reading: whether each ablation recovered `attended`'s loss on what it targets ----

# The readings, in words; no reading is None.
CONFIRMED = "confirmed"
NOT_CONFIRMED = "not confirmed"
# The smallest gap read: under it, `attended` didn't reproduce in the run the loss the ablation targets.
FEWEST_GAP = 3


class Target(NamedTuple):
    """What an ablation targets: the name of the CaseOutcomes field its gap counts; the cases it counts it on, every `offer`
    case when none are named; whether `attended`'s count there rose against `current`'s, rather than fell; and whether
    its offers on those cases, reaching the User or stopped for counts, must stay no more than POINTS below
    `attended`'s, so it can't close a gap of offers stopped by staying silent."""

    outcome: str
    cases: Tuple[str, ...]
    rose: bool
    offers_kept: bool = False


# Each diagnostic examples setting (#185), an ablation of `attended`, and what it targets.
ABLATION_TARGETS = {
    "attended-no-counts": Target("dropped", (), True, offers_kept=True),
    "attended-no-steady-reread": Target("offered", ("rereading-a-row",), False),
    "attended-turning-contrast": Target("offered", ("looking-over-a-new-chart",
                                                    "reading-the-bars-then-the-heatmap-steadily"), True),
}

# #185's reading in words, as both reports print it: what `read_ablations` does.
RULE_ABLATIONS = (
    "Each diagnostic examples setting is an ablation, `attended` with one change, read on " + EXAMPLES_ARMS[0] +
    " against `current` and `attended` measured in the same run, on the existing cases, minimal pairs left out.",
    "The gap is the loss `attended` showed on what the ablation targets: for `attended-no-steady-reread`, `current`'s "
    "offers that reached the User minus `attended`'s on `rereading-a-row`, an `offer` case; for "
    "`attended-turning-contrast`, `attended`'s offers that reached the User minus `current`'s on "
    "`looking-over-a-new-chart` and `reading-the-bars-then-the-heatmap-steadily`, `silent` cases; for "
    "`attended-no-counts`, `attended`'s offers stopped for an untraced number or a cited id that doesn't exist minus "
    "`current`'s, over every `offer` case.",
    "Recovered is the share of the gap the ablation closes: how far its own count on the same cases moves from "
    "`attended`'s towards `current`'s, over the gap.",
    "A cause is confirmed if its ablation recovers at least half the gap and its offer rate on the cases it doesn't "
    "target is within " + WITHIN + " of `attended`'s, on the `offer` cases and on the `silent` cases each; for "
    "`attended-no-counts`, which targets every `offer` case, that's the `silent` cases, and its offers on the `offer` "
    "cases, reaching the User or stopped for an untraced number or a cited id that doesn't exist, must also be no "
    "more than " + WITHIN + " below `attended`'s, so it can't close the gap by staying silent. Otherwise it's not "
    "confirmed, listing each condition that failed.",
    "There's no reading when the gap is under " + str(FEWEST_GAP) + " offers, because `attended` then didn't "
    "reproduce the loss; when the run didn't measure `current`, `attended` or the ablation; or when it scored "
    "nothing on the cases a step reads.",
    "Beside each reading stands the case-level p of the ablation against `attended` on what it targets: an exact "
    "two-sided sign-flip test over each target case, the ablation's rate on it minus `attended`'s, and how many "
    "cases it rests on. It decides nothing.",
)
RULE_ABLATIONS_NOTE = (
    "Points are percentage points of an offer rate. The reading was fixed in code before #191's run (#190), and it "
    "switches nothing. `attended-no-counts`' condition on its offers on the `offer` cases was added after #191's run "
    "started and before any of its samples was read, at the user's decision. The offer checks stop at the first that fails, cited ids before numbers, so an offer with both "
    "a cited id that doesn't exist and an untraced number counts once.")
# What each reading leads to, as both reports print it with the readings.
LEADS_TO_ABLATIONS = (
    CONFIRMED + ": the cause's fix goes into `attended-2` in the next spec;",
    NOT_CONFIRMED + ", or no reading: the cause stays open, and the next spec must not assume it.",
)


class CaseOutcomes(NamedTuple):
    """What #185's reading reads of a setting's samples of one case: the case's label, how many samples, how many
    offers reached the User, and how many were stopped for an untraced number or a cited id that doesn't exist."""

    label: str
    samples: int
    offered: int
    dropped: int


class AblationReading(NamedTuple):
    """#185's reading of an ablation: CONFIRMED or NOT_CONFIRMED, or None with no reading; its gap, None when not
    measured; the share of the gap it recovered, None under FEWEST_GAP; the case-level p of it against `attended` on
    its target; and why, in words: each condition that failed, or why there's no reading."""

    reading: Optional[str]
    gap: Optional[int]
    recovered: Optional[Fraction]
    p: Optional[CaseLevel]
    why: Tuple[str, ...]


def offers_on(of: Mapping[str, CaseOutcomes], cases: Iterable[str]) -> Tally:
    """The offers that reached the User on those of `cases` that `of` measured, of their samples."""
    measured = [of[case] for case in cases if case in of]
    return Tally(sum(counted.offered for counted in measured), sum(counted.samples for counted in measured))


def offers_made(of: Mapping[str, CaseOutcomes], cases: Iterable[str]) -> Tally:
    """The offers on `cases` that reached the User or were stopped for counts, of their samples."""
    return Tally(sum(of[case].offered + of[case].dropped for case in cases), sum(of[case].samples for case in cases))


def off_target(of: Mapping[str, CaseOutcomes], attended: Mapping[str, CaseOutcomes],
               targeted: Tuple[str, ...]) -> Tuple[bool, Tuple[str, ...]]:
    """Whether this run scored the ablation measured `of` on every label of the cases it doesn't target, and why it
    fails on them, by label: its offer rate more than POINTS from `attended`'s, or nothing scored."""
    scored, why = True, ()
    for label in ("offer", "silent"):
        cases = [case for case, counted in attended.items() if counted.label == label and case not in targeted]
        ablated, before = rate(offers_on(of, cases)), rate(offers_on(attended, cases))
        where = "the `" + label + "` cases it doesn't target"
        if cases and ablated is None:
            scored, why = False, why + ("this run scored nothing on " + where,)
        elif cases and abs(ablated - before) > POINTS:
            why += ("its offer rate on " + where + " is " + in_points(abs(ablated - before)) +
                    (" above" if ablated > before else " below") + " `attended`'s",)
    return scored, why


def read_ablations(tallies: Mapping[str, Mapping[str, CaseOutcomes]]) -> Dict[str, AblationReading]:
    """#185's reading of each ablation in ABLATION_TARGETS, from each examples setting's tallies per case in
    `tallies`, against `current` and `attended`: confirmed if it recovers at least half of `attended`'s gap on its
    target and its offer rate on the cases it doesn't target is within POINTS of `attended`'s, each label apart; no
    reading with a setting not measured, a target case scored nothing of, or a gap under FEWEST_GAP."""
    readings = {}
    for name, target in ABLATION_TARGETS.items():
        if missing := [setting for setting in ("current", "attended", name) if setting not in tallies]:
            readings[name] = AblationReading(None, None, None, None,
                                             ("this run didn't measure `" + "`, `".join(missing) + "`",))
            continue
        current, attended, ablated = tallies["current"], tallies["attended"], tallies[name]
        cases = target.cases or tuple(case for case, counted in attended.items() if counted.label == "offer")
        if not cases or any(case not in of or not of[case].samples for of in (current, attended, ablated)
                            for case in cases):
            readings[name] = AblationReading(None, None, None, None, ("this run scored nothing on a case it targets",))
            continue

        def counted(of: Mapping[str, CaseOutcomes]) -> Dict[str, Tally]:
            return {case: Tally(getattr(of[case], target.outcome), of[case].samples) for case in cases}

        def towards_current(of: Mapping[str, CaseOutcomes]) -> int:
            """How far `attended`'s count on the target is from `of`'s, on the side `current`'s is."""
            moved = sum(t.matched for t in counted(attended).values()) - sum(t.matched for t in counted(of).values())
            return moved if target.rose else -moved

        gap, p = towards_current(current), case_level_p(counted(ablated), counted(attended))
        if gap < FEWEST_GAP:
            readings[name] = AblationReading(None, gap, None, p, (
                "the gap is " + str(gap) + " offers, under " + str(FEWEST_GAP) + ", so `attended` didn't reproduce "
                "the loss",))
            continue
        recovered = Fraction(towards_current(ablated), gap)
        scored, why = off_target(ablated, attended, cases)
        if not scored:
            readings[name] = AblationReading(None, gap, None, p, why)
            continue
        if target.offers_kept:
            kept, before = rate(offers_made(ablated, cases)), rate(offers_made(attended, cases))
            if before - kept > POINTS:
                why = ("its offers on the `offer` cases, reaching the User or stopped for counts, are " +
                       in_points(before - kept) + " below `attended`'s",) + why
        why = (("it recovered " + as_percent(100 * recovered) + " of the gap, under half",)
               if recovered < Fraction(1, 2) else ()) + why
        readings[name] = AblationReading(NOT_CONFIRMED if why else CONFIRMED, gap, recovered, p, why)
    return readings


# ---- #212's rule: whether row Findings pass ----

# The verdicts, in words.
ROW_FINDINGS_PASS = "row Findings pass"
ROW_FINDINGS_FAIL = "row Findings fail"
# Each row Findings setting, as the rule names it.
FINDING_SETTINGS = {False: "the old prompt", True: "row Findings"}

# #212's rule in words, as both of the Finding eval's reports print it: what `decide_findings` does.
RULE_FINDINGS = (
    "Each accepted offer is run to its end 3 times under the old step prompt and 3 times with row Findings, "
    "interleaved. Each Finding given is graded blind to the prompt on `answers_offer` and `correct`, each yes or no.",
    "Row Findings pass only if all of these hold: \"answers the offer\", the share of all runs whose Finding answers "
    "the offer, an unfinished run counting as no, is more than " + WITHIN + " above the old prompt's; \"correct\", the "
    "share of the Findings given graded correct, is no more than " + WITHIN + " below the old prompt's; and the share "
    "of unfinished runs is no more than " + WITHIN + " above the old prompt's. Otherwise they fail, listing each "
    "condition that failed.",
    "There's no verdict when a setting wasn't measured, a Finding given isn't graded, or a measure scored nothing.",
    "Beside each comparison stands " + CASE_LEVEL_P + ", over each offer's case. It decides nothing.",
)
RULE_FINDINGS_NOTE = "Points are percentage points. The rule was fixed in code with its tests before any live call (#212)."
# What each verdict leads to, as both reports print it with the verdict.
LEADS_TO_FINDINGS = (
    ROW_FINDINGS_PASS + ": row Findings stay on by default;",
    "otherwise: the row Findings default flips off, in the same commit as the verdict, and ADR 0009's amendment "
    "records it.",
)


class FindingMeasures(NamedTuple):
    """What #212's rule reads of a row Findings setting's runs: of all its runs, those whose Finding answers the offer;
    of the Findings given, those graded correct; of all its runs, those unfinished; and how many Findings given aren't
    graded."""

    answers: Tally
    correct: Tally
    unfinished: Tally
    ungraded: int


class FindingVerdict(NamedTuple):
    """#212's verdict: ROW_FINDINGS_PASS or ROW_FINDINGS_FAIL, or None with no verdict; and why, in words: each
    condition that failed, or why there's no verdict."""

    verdict: Optional[str]
    why: Tuple[str, ...]


def decide_findings(measures: Mapping[bool, FindingMeasures]) -> FindingVerdict:
    """#212's verdict on row Findings from what each setting measured, `measures[True]` held against the old prompt's,
    `measures[False]`: they pass only if "answers the offer" is more than POINTS above, "correct" no more than POINTS
    below and the share of unfinished runs no more than POINTS above. No verdict when a setting has no run, a Finding
    isn't graded, or a measure scored nothing."""
    why = tuple("this run didn't measure " + name for on, name in FINDING_SETTINGS.items()
                if on not in measures or not measures[on].unfinished.samples)
    if why:
        return FindingVerdict(None, why)
    why = tuple(str(of.ungraded) + (" Finding" if of.ungraded == 1 else " Findings") + " under " +
                FINDING_SETTINGS[on] + (" isn't" if of.ungraded == 1 else " aren't") + " graded"
                for on, of in sorted(measures.items()) if of.ungraded)
    # A Finding not graded scores nothing of "correct" too, so is said once.
    why = why or tuple("this run scored nothing of \"correct\" under " + FINDING_SETTINGS[on]
                       for on, of in sorted(measures.items()) if not of.correct.samples)
    if why:
        return FindingVerdict(None, why)
    old, new = measures[False], measures[True]
    said, against = "row Findings' ", FINDING_SETTINGS[False]
    failed = (more_than_points_above(new.answers, old.answers, against, said + "\"answers the offer\"") +
              held_against_a(new.correct, old.correct, "below", said + "\"correct\"", against) +
              held_against_a(new.unfinished, old.unfinished, "above", said + "share of unfinished runs", against))
    return FindingVerdict(ROW_FINDINGS_FAIL if failed else ROW_FINDINGS_PASS, failed)
