"""The prompt `proactive` shows the model at a Help-Needed Moment, built from the moment's request alone and the images
it names. What stays the same all session comes first, so the model server's prefix cache can reuse it: the rules, the
few-shot examples and the Space description, as the system message. Then, in the User's message: the latest of the
Attention History as text, the totals of the whole of it, the Pace Facts when the model settings give them
(`pace_facts`), the Cards already shown, the images the image set names
(by default the current view and the faced Chart's Chart Projections), each labelled, and last the moment.

A moment's two calls are sent those same messages, each with one more part at the end of the User's message: the
Observation's call the question it answers, in free text (`observation_messages`), then the judgement's call that
Observation (`judgement_messages`). Under an Observation-only image set, only the Observation's call is sent its
images; the judgement's is sent image set A's messages, text alone, with the Observation (`build_call_messages`)."""

import json
import re
import zlib
from pathlib import Path
from statistics import median
from typing import Any, Callable, Dict, List, Optional, Tuple

from .prompt import (at_moment, chart_naming_rule, chart_shows, colour_field, image, ledger_lines, number,
                     position_fields, space_description, text, view_label, view_text)

RULES = """You watch a User explore a Space of 3D data Charts in VR. The Space has noticed a Help-Needed Moment: the \
User paused for a long time, came back to a Chart, or read a row again, with no new rows read since. Many such \
moments need no help, as people stop to think. Judge whether this one does. Staying silent is often the right answer.

First infer the User's intent, as ProactiveVA does: the analytical task they seem to be after, from the rows they \
read, the fields the Charts they looked at encode, and the Analysis Goal. A task is comparing groups on a field, a \
trend along a field, the extremes of a field, how two fields relate, or how one field is spread. Name its fields as \
the Space description writes them.

If you step in, write an offer: a Card shown above the Chart the User faces, saying what you think is happening and \
proposing to carry out that task for them. They accept or decline it with a button, and never write or say anything \
back, so the offer must say what they would be accepting.

Rules for an offer:
- It is about the Chart the User faces.
- It proposes the task you inferred, naming its fields, and its groups when it compares them, as the Space \
description and the rows read write them. Never offer only to summarize a Chart, look for what stands out, help, or \
compare Charts without saying on what.
- Say only what is in the Attention History, the Space description and the images. Never state facts about the \
Dataset from general knowledge.
- The Analysis Goal, when the Space description gives one, is what a researcher told the User to look for. Use it to \
choose what to propose. It is no evidence about the Dataset or the User: never say the User is pursuing it or has met \
it. Say what seems to be happening from what the User did, never in the goal's words.
- At most two short sentences: what you think is happening, then what you propose. The User reads it in a headset.
- Word it as ProactiveVA does: say what seems to be happening tentatively, as in "It seems as if you are having \
difficulties...", then propose, as in "Would you like me to...?"
- Underline the one to three key phrases with <u> and </u>, such as the task proposed, so the User takes the offer \
in at a glance. Underline nothing else.
- Never say or imply what the User found, noticed, concluded or learned.
- Don't repeat a Card already shown above this Chart, even in other words.
- Every number in card_text must be in a row read, or be a count or time in the Attention History or its totals.
- {naming}
- cited_ids lists the Dwells and Chart Visits the offer rests on, by the IDs in the Attention History, such as D3 or \
V2: at most 5, or none."""

ANSWER = """Answer with one JSON object in the response form: focus (logged, never shown), which Marks on the Chart \
the User faces their tooltip showed, by the values of the fields that place them. If it showed none, say so. Then \
intent, the analytical task you infer they are after, naming its fields (logged, never shown); why, why you step in \
or stay silent (logged, never shown); offer, with its card_text and cited_ids, or null to stay silent."""

# Which images each image set shows the model at a moment, in this order, each labelled; every image set keeps the
# whole of the text, including what the View Capture's label says besides the image, which one leaving the View
# Capture out still says in its place. The View Capture of the moment (view) and the faced Chart's front and side
# Chart Projections (faced) come first; then those named in the request's captures.recent: the Chart Projections
# (recent_projections), then the View Captures of earlier Chart Visits (recent_views). The Attention Picture the
# request's captures.attention_picture names (attention) is shown alone, labelled as the plain front Chart Projection
# when the request says it highlights nothing. D is what the Space has always sent. A to F
# show their images to both of a moment's calls; an Observation-only image set (OBSERVATION_ONLY), to the
# Observation's call alone.
IMAGE_SETS = {
    "A": (),
    "B": ("view",),
    "C": ("faced",),
    "D": ("view", "faced"),
    "E": ("view", "faced", "recent_projections"),
    "F": ("view", "faced", "recent_projections", "recent_views"),
    "D-obs": ("view", "faced"),
    "H": ("attention",),
}

# The Observation-only image sets: only the Observation's call sees their images, and the judgement's is sent image
# set A's messages, text alone, with the Observation, so it differs from A's only by what the images let the
# Observation say.
OBSERVATION_ONLY = ("D-obs", "H")
TEXT_ONLY = "A"

MOMENT_LEDGER = ("Attention History: the latest Dwells and Chart Visits, in the order they ended. Times are seconds "
                 "since the session started.")

# The Structure Fact for each Mark structure the request may carry, the last line of the Attention History's text, so
# both calls see it and the rule to say only what is in the Attention History already lets the model use it. Worded as
# the Observation's structure question (OBSERVE_STRUCTURE) words its two choices, with no numbers, so the numbers check
# is unaffected. A request without one shows none.
STRUCTURE_FACTS = {
    "apart": ("The Marks the User's tooltip showed on the Chart they face in this Chart Visit are set apart from that "
              "Chart's other Marks, with empty space on every side between them."),
    "among": ("The Marks the User's tooltip showed on the Chart they face in this Chart Visit are mixed in among that "
              "Chart's other Marks, with other Marks right beside them."),
}


PACE_FACTS = ("Pace Facts, worked out by the agent from the Attention History. They aren't part of the Attention "
              "History, and no number on a Card may come from them.")


# The rule for an offer, last, that says what each pace word means, given only with the Pace Facts, so the system
# message with them off stays as it was (#160).
PACE_WORDS = ("The Pace Facts end with a pace word, which says how the User has read in the Chart Visit: Steady, short "
              "even gaps between Dwells, as in reading; Slow, gaps longer than the Dwells themselves, as when "
              "hesitating over what to read next; Slowing, the last gaps much longer than those before; Uneven, a "
              "long gap among short ones.")


def pace_facts(request: Dict[str, Any]) -> str:
    """The Pace Facts: how the User has read in the Chart Visit going on, or the latest one when none is, from the
    Dwells and Chart Visits the request holds (ADR 0005), as the heading then one line per fact."""
    moment, history = request["moment"], request["space"]["attention_history"]
    visits = history["chart_visits"]
    visit = next((v for v in visits if v["end"] is None), visits[-1] if visits else None)
    if visit is None:
        return "\n".join([PACE_FACTS, "No Chart Visit yet: the User has read no rows yet, " +
                          number(moment["session_time"] - moment["since"]) + " s since their last action."])
    which = visit["id"] + (", the Chart Visit going on: " if visit["end"] is None else
                           ", the latest Chart Visit, which has ended: ")
    dwells = sorted(history["dwells"], key=lambda d: d["start"])
    own = [d for d in dwells if d["chart_visit"] == visit["id"]]
    # The Chart Visits that read a new row: each row's first Dwell's. A return is a Chart Visit on this Chart after
    # the first the request holds.
    firsts = {(d["chart"], d["row_index"]): d["chart_visit"] for d in reversed(dwells)}.values()
    returns = sorted((v for v in visits if v["chart"] == visit["chart"]), key=lambda v: v["start"])[1:]
    came_back = ("The User came back to this Chart " +
                 counted(sum(1 for v in returns if v["id"] not in firsts), "time") + " without reading a new row.")
    if not own:
        return "\n".join([PACE_FACTS, which + "the User has read no rows in it yet, " +
                          number(moment["session_time"] - visit["start"]) + " s since it started."] +
                         ([came_back] if returns else []))
    # A row, by Chart and row index, was read before when a Dwell earlier than its first in this Chart Visit read it.
    rows = {(d["chart"], d["row_index"]): d["start"] for d in reversed(own)}
    before = sum(1 for (chart, row), first in rows.items()
                 if any(d["chart"] == chart and d["row_index"] == row and d["start"] < first for d in dwells))
    # A gap is a stretch with no Dwell going on, as two hands can hold two Charts at once, so Dwells can overlap.
    lengths = [d["end"] - d["start"] for d in own]
    gaps, end = [], own[0]["end"]
    for d in own[1:]:
        if d["start"] >= end:
            gaps.append(d["start"] - end)
        end = max(end, d["end"])
    return "\n".join([PACE_FACTS, which + counted(len(own), "Dwell") + " on " + counted(len(rows), "row") + ", " +
                      str(len(rows) - before) + " new and " + str(before) + " read before this Chart Visit. Rows are "
                      "counted in the Dwells shown.",
                      ("Gaps between Dwells in this Chart Visit: typically " + number(median(gaps)) +
                       " s, the longest " + number(max(gaps)) + " s; Dwells typically " + number(median(lengths)) +
                       " s. " if gaps else "No gap between Dwells yet. ") +
                      number(moment["session_time"] - end) + " s since the last Dwell ended.",
                      came_back, pace(lengths, gaps)])


# The pace word's rule, in this order (#160): fewer than PACE_FEWEST_DWELLS Dwells' worth of gaps, no word; Slowing;
# Slow, the median gap longer than the median Dwell, with no factor, so nothing to tune; Steady, no gap long; Uneven.
# Starting values, which the offer eval may tune.
PACE_FEWEST_DWELLS = 3  # with fewer Dwells, or Dwells overlapping so they leave fewer gaps than this less one, no word
PACE_LONG_GAP = 2  # a gap is long when it's more than this many times the median gap
PACE_SLOWING_GAPS = 2  # Slowing: this many last gaps are each long against the median of the gaps before them


def pace(lengths: List[float], gaps: List[float]) -> str:
    """The pace word's line, for a Chart Visit's Dwells' lengths and its gaps, each in order. It goes by the gaps, as
    overlapping Dwells leave fewer gaps than Dwells, so a word is never made up from one gap."""
    if len(gaps) < PACE_FEWEST_DWELLS - 1:
        return "Too few gaps between Dwells to tell a pace."
    before, last = gaps[:-PACE_SLOWING_GAPS], gaps[-PACE_SLOWING_GAPS:]
    if before:
        long_before = PACE_LONG_GAP * median(before)
        if all(gap > long_before for gap in last):
            return "Pace: Slowing."
    typical = median(gaps)
    if typical > median(lengths):
        return "Pace: Slow."
    return "Pace: " + ("Uneven." if any(gap > PACE_LONG_GAP * typical for gap in gaps) else "Steady.")


def counted(n: int, thing: str) -> str:
    return str(n) + " " + thing + ("" if n == 1 else "s")


def build_moment_messages(request: Dict[str, Any], session_folder: Path, image_set: str = "D",
                          facts: Optional[str] = None, examples: str = "current") -> List[Dict[str, Any]]:
    """The chat messages for the moment's request: the system message, with the few-shot examples the examples
    setting `examples` names, then the User's message, text, with the Pace Facts `facts` after the totals when given,
    and the images `image_set` names (IMAGE_SETS)."""
    space = request["space"]
    moment = request["moment"]
    lines = ledger_lines(space) or ["Nothing yet."]
    if request.get("mark_structure") is not None:
        lines.append(STRUCTURE_FACTS[request["mark_structure"]])
    content: List[Dict[str, Any]] = [
        text("\n".join([MOMENT_LEDGER] + lines)),
        text(totals(request["attention_totals"])),
        *([text(facts)] if facts is not None else []),
        text(previous_cards(request["previous_cards"])),
    ]
    shown = IMAGE_SETS[image_set]
    if "view" not in shown:
        # What the View Capture's label says besides the image is part of the text, which every image set keeps.
        content.append(text(at_moment(moment["id"]) + view_text(space["view"]) + "."))
    for label, file in moment_images(request, shown):
        content += image(label, file, session_folder)
    content.append(text(moment_part(moment)))
    return [{"role": "system", "content": system_message(space, facts is not None, examples)},
            {"role": "user", "content": content}]


def system_message(space: Dict[str, Any], paced: bool, examples: str = "current") -> str:
    """The system message, the same all session: the rules, with `paced` (the Pace Facts setting) the one on pace
    words, the few-shot examples the examples setting `examples` names, the answer's form and the Space description."""
    rules = RULES.replace("{naming}", chart_naming_rule(space, "the User faces"))
    if paced:
        rules += "\n- " + PACE_WORDS
    return "\n\n".join([rules, few_shot_examples(space, paced, examples), ANSWER, space_description(space)])


def build_call_messages(request: Dict[str, Any], session_folder: Path, image_set: str = "D",
                        facts: Optional[str] = None,
                        examples: str = "current") -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """The moment's messages for each of its two calls, before what each adds last: the Observation's, then the
    judgement's, both with the Pace Facts `facts` when given and the few-shot examples `examples` names. Under an
    image set both calls see, they are the same messages, built once; under an Observation-only one
    (OBSERVATION_ONLY), the Observation's show its images, and the judgement's are image set A's."""
    observing = build_moment_messages(request, session_folder, image_set, facts, examples)
    if image_set not in OBSERVATION_ONLY:
        return observing, observing
    return observing, build_moment_messages(request, session_folder, TEXT_ONLY, facts, examples)


# The question the Observation answers, the same at every moment, naming no behaviour.
OBSERVE = """Don't judge this moment yet, and don't answer in the response form or in JSON. In a few plain sentences, \
say what the User did at this moment, from the Attention History and the images. First, the Marks on the Chart they \
face that their tooltip showed: describe them together, as a group, by the range of values of the fields that place \
them, from the lowest to the highest, not row by row. Then say how they moved among them: whether those rows were new \
or read before, how long they stayed on each and how long between them, and whether they moved between Charts or came \
back to one. If they did little or nothing yet, say so. Say only what you saw, not what the User wants. Stop there: \
don't say whether the User needs help, and give no intent, offer or JSON."""

# The sentence a model setting (observe_structure) adds to OBSERVE, after how the User moved among the Marks: where
# those Marks stand among the Chart's other Marks. It names no image, so it's asked whatever images are shown.
OBSERVE_STRUCTURE = ("Also say whether, on that Chart, the Marks their tooltip showed are set apart from its other "
                     "Marks, with empty space on every side between them, or mixed in among them, with other Marks "
                     "right beside them; always say one of the two, then in which part of the Chart they are.")
MOVED_AMONG_THEM = "whether they moved between Charts or came back to one."
# OBSERVE with OBSERVE_STRUCTURE after how the User moved among the Marks. A change to OBSERVE's wording that loses
# that place stops the sidecar as it starts, so the sentence is never silently left out.
assert OBSERVE.count(MOVED_AMONG_THEM) == 1, "OBSERVE no longer says where OBSERVE_STRUCTURE goes"
OBSERVE_WITH_STRUCTURE = OBSERVE.replace(MOVED_AMONG_THEM, MOVED_AMONG_THEM + " " + OBSERVE_STRUCTURE)

# What comes before the Observation in the judgement's User message.
OBSERVED = "Your own observation of this moment, before judging it: "


def observation_messages(moment_messages: List[Dict[str, Any]], structure: bool = False) -> List[Dict[str, Any]]:
    """The Observation's chat messages: the moment's, as `build_call_messages` gives them for the Observation, with
    the question added at the end of the User's message; with `structure`, the question also asks where the Marks
    stand (OBSERVE_STRUCTURE)."""
    return with_last_part(moment_messages, OBSERVE_WITH_STRUCTURE if structure else OBSERVE)


def judgement_messages(moment_messages: List[Dict[str, Any]], observation: str) -> List[Dict[str, Any]]:
    """The judgement's chat messages: the moment's, as `build_call_messages` gives them for the judgement, with the
    agent's own `observation` of the moment added at the end of the User's message."""
    return with_last_part(moment_messages, OBSERVED + observation)


def with_last_part(moment_messages: List[Dict[str, Any]], said: str) -> List[Dict[str, Any]]:
    system, user = moment_messages
    return [system, {"role": "user", "content": user["content"] + [text(said)]}]


def moment_images(request: Dict[str, Any], shown: Tuple[str, ...]) -> List[Tuple[str, Any]]:
    """Each image the moment's prompt shows, of those `shown` names, in order, with its label and its file."""
    captures, space = request["captures"], request["space"]
    recent = captures.get("recent", [])
    charts = {chart["tag"]: chart for chart in space["charts"]}
    images: List[Tuple[str, Any]] = []
    if "view" in shown:
        images.append((view_label(request["moment"]["id"], space["view"]), captures["view"]))
    if "faced" in shown:
        images += [(projection_label(p), p["file"]) for p in captures["projections"]]
    if "recent_projections" in shown:
        images += [(other_projection_label(p, charts, space["identifier_fields"]), p["file"])
                   for p in recent if "side" in p]
    if "recent_views" in shown:
        images += [(earlier_view_label(v, charts, space["identifier_fields"]), v["file"])
                   for v in recent if "chart_visit" in v]
    if "attention" in shown:
        # Labelled missing, as any capture, when the request names none; one that highlights nothing is labelled as
        # what it is, the plain front Chart Projection.
        picture = captures.get("attention_picture")
        chart = picture["chart"] if picture else space["view"]["faced_chart"] or "the faced Chart"
        plain = picture is not None and not picture["highlights"]
        label = projection_label({"chart": chart, "side": "front"}) if plain else attention_label(chart)
        images.append((label, picture["file"] if picture else None))
    return images


def projection_label(projection: Dict[str, Any]) -> str:
    """The label of a Chart Projection, which shows what the User's view may not."""
    return ("Chart Projection of " + projection["chart"] + " from the " + projection["side"] + ": that Chart alone, "
            "straight along its own axis, without perspective. The User doesn't see this image")


def attention_label(chart: str) -> str:
    """The label of the Attention Picture of `chart`, which shows where the Marks the User's tooltip showed stand among
    the rest."""
    return ("Attention Picture of " + chart + ": the Chart Projection of that Chart from the front, that Chart alone, "
            "straight along its own axis, without perspective, with the Marks the User's tooltip showed in this Chart "
            "Visit drawn in red and every other Mark as drawn. The User doesn't see this image")


def shown_as(tag: str, charts: Dict[str, Dict[str, Any]], identifiers: List[str]) -> str:
    """The Chart tagged `tag` named by what it shows, as the User can name it, never by its Spec file or tag."""
    return chart_shows(charts[tag], identifiers) if tag in charts else "a Chart the Space description doesn't list"


def other_projection_label(projection: Dict[str, Any], charts: Dict[str, Dict[str, Any]],
                           identifiers: List[str]) -> str:
    """The label of a Chart Projection of a Chart other than the faced one, named by what it shows."""
    return ("Chart Projection of another Chart, from the " + projection["side"] + ": " +
            shown_as(projection["chart"], charts, identifiers) + ". That Chart alone, straight along its own axis, "
            "without perspective. The User doesn't see this image")


def earlier_view_label(capture: Dict[str, Any], charts: Dict[str, Dict[str, Any]], identifiers: List[str]) -> str:
    """The label of the View Capture of an earlier Chart Visit, its Chart named by what it shows."""
    return ("View Capture from " + capture["chart_visit"] + ", an earlier Chart Visit, facing " +
            shown_as(capture["chart"], charts, identifiers) + ": the User's view then")


def totals(attention: Dict[str, Any]) -> str:
    """The whole Attention History in numbers, as what comes before them holds only the latest of it."""
    lines = ["In the whole session: " + str(attention["dwells"]) + " Dwells on " + str(attention["seen_rows"]) +
             " rows, " + str(attention["chart_visits"]) + " Chart Visits."]
    lines += [chart["chart"] + ": " + str(chart["chart_visits"]) + " Chart Visits, " + str(chart["dwells"]) +
              " Dwells on " + str(chart["rows"]) + " rows, " + number(chart["dwell_seconds"]) + " s of Dwells."
              for chart in attention["charts"]]
    return "\n".join(lines)


def previous_cards(cards: List[Dict[str, Any]]) -> str:
    if not cards:
        return "Cards already shown: none."
    return "\n".join(["Cards already shown:"] + [card["moment"] + " at t=" + number(card["session_time"]) + " s: " +
                                                 card["card_text"] for card in cards])


def moment_part(moment: Dict[str, Any]) -> str:
    """What the moment was, as a sentence."""
    return "Help-Needed Moment " + moment["id"] + " at t=" + number(moment["session_time"]) + " s: " + \
        what_happened(moment) + "."


def what_happened(moment: Dict[str, Any]) -> str:
    since = "t=" + number(moment["since"]) + " s"
    if moment["kind"] == "returned_to_chart":
        return ("The User came back to " + str(moment["chart"]) + " (" + str(moment["record"]) +
                "), with no new rows read since " + str(moment["earlier_record"]))
    if moment["kind"] == "reread_row":
        return ("The User read row " + str(moment["row_index"]) + " again (" + str(moment["record"]) +
                "), with no new rows read since " + str(moment["earlier_record"]))
    if moment["sustained"] == "hover":
        return ("The User has held the ray on row " + str(moment["row_index"]) + " since " + since + ", on " +
                str(moment["chart"]))
    if moment["sustained"] == "grab":
        return "The User has held " + str(moment["chart"]) + " since " + since
    return "The User has done nothing since " + since + ", beyond looking around"


EXAMPLES = """Examples, on the Charts and fields of this Space. What the User does in each is made up to show the \
form of an answer: judge each moment on what the User did."""

Example = Tuple[str, Dict[str, Any]]

# The examples settings (ModelSettings.examples): current, the examples as before #176; reworded, the same tasks, each
# builder's reading of the User one of two others, picked per Space; attended, offers about the attended Marks (#178).
EXAMPLE_SETTINGS = ("current", "reworded", "attended")
# The diagnostic examples settings (#185), each `attended` with one change, for the offer eval alone, never deployed:
# attended-no-counts, no count on any example Card; attended-no-steady-reread, no Steady re-read silent partner;
# attended-turning-contrast, one more silent example, a first look at a Chart after reading another.
DIAGNOSTIC_SETTINGS = ("attended-no-counts", "attended-no-steady-reread", "attended-turning-contrast")

# A builder's reading of the User: given `current`'s wording, then its others, the wording the examples setting picks.
Reading = Callable[..., str]


def reading_of(space: Dict[str, Any], builder: str, examples: str) -> Reading:
    """The builder `builder`'s reading of the User under the examples setting `examples`: `current`'s wording under
    current; under reworded, the same one of its others at every place in the builder, picked by a stable hash of the
    Space's Dataset name, never at random, so the system message is the same all session and across runs, and the
    model server's prefix cache reuses it."""
    if examples == "current":
        return lambda current, *others: current
    return lambda current, *others: picked(space, builder)(*others)


def picked(space: Dict[str, Any], builder: str) -> Reading:
    """The builder `builder`'s reading in the Space `space`, one of those it's given, the same one at every place,
    picked by a stable hash of the Space's Dataset name."""
    return lambda *readings: readings[zlib.crc32((space["dataset"] + "/" + builder).encode("utf-8")) % len(readings)]


def few_shot_examples(space: Dict[str, Any], paced: bool = False, examples: str = "current") -> str:
    """The few-shot examples, built on the Space's own Charts and fields, so they name nothing the Space lacks: headset
    versions of ProactiveVA's exploration patterns, each offer proposing an inferred task on named fields, and two
    answers that stay silent. An example the Space can't show, such as comparing groups in a Space with none, is left
    out. With `paced` (the Pace Facts setting), each example quotes its Pace Facts, and the hesitating and sweeping
    examples each come with a silent partner on the same Chart that differs only in pace, left out with it; the
    hesitating example's partner takes the reading example's place. The examples setting `examples` picks each
    builder's reading of the User (`reading_of`). Under attended, each offer is instead about the Marks its own
    example's User attended, one per moment kind, the re-reading example with a silent partner too when `paced`, and
    each reading is one of its builder's, picked by the same stable hash; the silent examples are reworded's. Each
    diagnostic setting (DIAGNOSTIC_SETTINGS) is attended's examples with one change: under attended-no-counts, no
    example Card carries a count ("on the rows you read", not "on the 6 rows you read"); under
    attended-no-steady-reread, the re-reading example has no Steady silent partner, its Slow offer staying; under
    attended-turning-contrast, a silent first look at a Chart after reading another follows the turning example."""
    ids = space["identifier_fields"]
    charts = [c for c in space["charts"] if position_fields(c, ids)]
    groups = [f["field"] for f in space["fields"] if "nominal" in f["types"] and f["field"] not in ids]

    def say(builder: str) -> Reading:
        return reading_of(space, builder, examples)

    if examples.startswith("attended"):
        built = (hesitating_on_rows(charts, groups, ids, paced, picked(space, "hesitating")) +
                 sweeping_a_group(charts, ids, paced, picked(space, "sweeping")) +
                 # attended-no-steady-reread keeps the re-reading pair's Slow offer, leaving out its Steady silent partner.
                 rereading(charts, ids, paced, picked(space, "rereading"))[:1 if examples == "attended-no-steady-reread"
                                                                           else None] +
                 turning_with_rows(charts, ids, paced, picked(space, "turning")))
        if examples == "attended-no-counts":
            built = [(situation, uncounted(answer)) for situation, answer in built]
        if examples == "attended-turning-contrast":
            built += turning_contrast(charts, ids, paced, picked(space, "turning-contrast"))
    else:
        built = (hesitating(charts, groups, ids, paced, say("hesitating")) +
                 sweeping(charts, ids, paced, say("sweeping")) + turning(charts, groups, ids, paced, say("turning")))
    if charts:
        built += (([] if paced else [reading(charts[0], ids, say("reading"))]) +
                  [looking_over(charts[-1], ids, paced, say("looking_over"))])
    return "\n\n".join([EXAMPLES] + [situation + "\n" + json.dumps(answer) for situation, answer in built])


def uncounted(answer: Dict[str, Any]) -> Dict[str, Any]:
    """The example answer `answer` with no count on its Card: "on the rows you read", not "on the 6 rows you read". A
    count is a number standing alone before a word, so digits in a name, "co2 level" or "pm2.5", stay."""
    offer = answer["offer"] and dict(answer["offer"],
                                     card_text=re.sub(r"(?<!\S)\d+ (?=\w)", "", answer["offer"]["card_text"]))
    return dict(answer, offer=offer)


def example_pace(visits: List[Tuple[str, str, float, Optional[float]]], starts: Tuple[float, ...],
                 now: float, rows: Optional[Tuple[int, ...]] = None) -> str:
    """The Pace Facts of a made-up Attention History, written by `pace_facts`, so an example quotes them exactly as
    the model is sent them: Chart Visits `visits`, each `(id, Chart tag, start, end or None while going on)`, and
    Dwells of 1 s starting at `starts`, in the last of them, on the rows `rows`, each a new row when not given, at a
    moment at `now`."""
    visit, chart = visits[-1][:2]
    return pace_facts({"moment": {"session_time": now, "since": now}, "space": {"attention_history": {
        "chart_visits": [{"id": v, "chart": c, "start": start, "end": end} for v, c, start, end in visits],
        "dwells": [{"start": start, "end": start + 1, "chart_visit": visit, "chart": chart, "row_index": row}
                   for row, start in zip(rows or range(len(starts)), starts)]}}})


def measures(chart: Dict[str, Any], ids: List[str]) -> List[str]:
    """The fields placing the Chart's Marks that aren't nominal, so may be compared, ranked or related."""
    nominal = {e["field"] for e in chart["encoding"] if e["type"] == "nominal"}
    return [f for f in position_fields(chart, ids) if f not in nominal]


def example_answer(focus: str, intent: str, why: str, card_text: Optional[str] = None,
                   cited: Tuple[str, ...] = ()) -> Dict[str, Any]:
    offer = None if card_text is None else {"card_text": card_text, "cited_ids": list(cited)}
    return {"focus": focus, "intent": intent, "why": why, "offer": offer}


def hesitated_on(charts, groups, ids) -> Optional[Dict[str, Any]]:
    """The Chart the hesitating examples are on: coloured by a group, the one placing Marks by fewest fields."""
    grouped = [c for c in charts if colour_field(c, ids) in groups and measures(c, ids)]
    return min(grouped, key=lambda c: len(measures(c, ids))) if grouped else None


def turned_between(charts, ids) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], str]]:
    """The two Charts the turning examples are on, the other then the faced, and the field they share."""
    return next(((a, b, f) for i, a in enumerate(charts) for b in charts[i + 1:] for f in measures(a, ids)
                 if f in measures(b, ids)), None)


def hesitating(charts, groups, ids, paced: bool, say: Reading) -> List[Example]:
    """ProactiveVA's hesitant move to the next Mark, on a Chart coloured by a group, the one placing Marks by fewest
    fields, as a Chart with more shows the other patterns: compare the groups on a field. `paced`, it is told by its
    Slowing pace alone from a silent partner reading the same Chart's groups at a Steady pace, then stopping once."""
    chart = hesitated_on(charts, groups, ids)
    if chart is None:
        return []
    group, field, shows = colour_field(chart, ids), measures(chart, ids)[0], chart_shows(chart, ids)
    if paced:
        read = ("The User has read Marks of different " + group + " on " + shows + ", a new row each time, and has "
                "now stopped (D1 to D6).\n")
        focus = "Marks of different " + group + " read on " + shows + "."
        visit = [("V1", chart["tag"], 1, None)]
        # Dwells of 1 s, half a second apart, the Slowing one then stopping 2 s and 3 s before its last two rows.
        return [(read + example_pace(visit, (2, 3.5, 5, 6.5, 9.5, 13.5), 20.5),
                 example_answer(focus, "Compare " + group + " on " + field + ".",
                                say("The pace is Slowing: each stop before a new row is longer than the ones "
                                    "before, as if they can't tell what to read next.",
                                    "The pace is Slowing: the waits before new rows keep growing, which looks like "
                                    "doubt over which Mark comes next.",
                                    "The pace is Slowing: every pause before a new row outlasts the last, as though "
                                    "the next Mark is hard to choose."),
                                "It seems as if you are <u>" +
                                say("stopping longer and longer", "pausing more each time", "slowing down") +
                                "</u> between Marks of different " + group + ". Would you like me to <u>compare " +
                                field + " across " + group + "</u> on "
                                "this Chart?", ("D5", "D6"))),
                (read + example_pace(visit, (2, 3.5, 5, 6.5, 8, 9.5), 16.5),
                 example_answer(focus, "Read " + field + " Mark by Mark.",
                                say("The pace is Steady: new rows come about half a second apart, less than each "
                                    "Dwell, so this one stop looks like reading.",
                                    "The pace is Steady: rows follow one another quickly and evenly, so this single "
                                    "stop is part of reading.",
                                    "The pace is Steady: short, even gaps between rows mean the stop now is just a "
                                    "reader's pause.")))]
    return [("The ray moves to the next Mark only after a long stop, again and again, between Marks of different " +
            group + say(", as if hesitating over what to read next (D4, D5, D6). The User may be weighing the groups "
                        "of " + group + " against each other.",
                        ", as if unsure which Mark to read next (D4, D5, D6). The User may be setting one " + group +
                        " against another.",
                        ", as if undecided where to look next (D4, D5, D6). The User may be holding the " + group +
                        " up against each other."),
            example_answer(
                "Marks of different " + group + " read on " + shows + ".",
                "Compare " + group + " on " + field + ".",
                say("Long stops between Marks of different " + group + " suggest they are weighing one group against "
                    "another.",
                    "Each new Mark comes only after a pause, and from another " + group + ", which points to a "
                    "comparison between them.",
                    "Pausing before each Mark of another " + group + " looks like sizing the " + group + " up side "
                    "by side."),
                "It seems as if you are <u>" + say("stopping a long time", "lingering", "taking your time") + "</u> "
                "between Marks of different " + group + ". Would you like me to <u>compare " + field + " across " +
                group + "</u> on this Chart?",
                ("D4", "D5", "D6")))]


def sweeping(charts, ids, paced: bool, say: Reading) -> List[Example]:
    """ProactiveVA's browsing without acting, on a Chart placing Marks by two fields: how one changes with the other.
    `paced`, it is told by its Uneven pace alone from a silent partner moving across the same Chart, reading new rows
    at a Steady pace."""
    chart = next((c for c in charts if len(measures(c, ids)) >= 2), None)
    if chart is None:
        return []
    (along, field), shows = measures(chart, ids)[:2], chart_shows(chart, ids)
    offer = ("It seems as if there are <u>" + say("a lot of Marks", "many Marks crowded together",
                                                  "too many Marks at once") + "</u> to take in. Would you like me to "
             "<u>check how " + field +
             " changes with " + along + "</u> here?")
    skimmed = ("The Marks its Skims show on " + shows + ", from the lowest to the highest " + along + " and " + field +
               " they list.")
    if paced:
        moving = "The ray moves across many Marks of " + shows + ", with Skims between the rows it reads (V3).\n"
        visit = [("V3", chart["tag"], 10, None)]
        # Dwells of 1 s, half a second apart, the Uneven one with a gap of 7 s among them.
        return [(moving + example_pace(visit, (11, 12.5, 20.5, 22, 23.5), 29.5),
                 example_answer(skimmed, "See how " + field + " changes with " + along + ".",
                                say("The pace is Uneven: one long gap among the rows read suggests there is too "
                                    "much on the Chart to pick out by hand.",
                                    "The pace is Uneven: a single long wait among quick rows hints that the Chart "
                                    "holds more than they can sort by eye.",
                                    "The pace is Uneven: one stall in an otherwise quick reading suggests the Marks "
                                    "are too many to sift by hand."), offer, ("V3",))),
                (moving + example_pace(visit, (11, 12.5, 14, 15.5, 17), 23),
                 example_answer("The Marks of the rows read on " + shows + ".",
                                "Read " + along + " and " + field + " Mark by Mark.",
                                say("The pace is Steady: new rows come about half a second apart, less than each "
                                    "Dwell, as they move across the Chart, so they are reading it as they mean to.",
                                    "The pace is Steady: they move across the Chart at an even clip, taking each row "
                                    "in turn as planned.",
                                    "The pace is Steady: rows keep coming at regular, brief intervals across the "
                                    "Chart, which is reading going to plan.")))]
    return [("The ray sweeps over many Marks of " + shows + ", with Skims but few Dwells, and nothing further is done "
             "with them (V3). " + say("There may be too much on the Chart to pick out by hand.",
                                      "The Chart may hold more than can be taken in Mark by Mark.",
                                      "Picking out what matters on the Chart may be hard by eye."),
             example_answer(skimmed, "See how " + field + " changes with " + along + ".",
                            say("Many Skims and no Dwells suggest there is too much to pick out by hand.",
                                "Skimming without stopping on any row points to a Chart too busy to read one by one.",
                                "Passing over so many Marks without a Dwell suggests the Chart is crowded for the "
                                "eye."), offer, ("V3",)))]


def turning(charts, groups, ids, paced: bool, say: Reading) -> List[Example]:
    """ProactiveVA's slow comparison, as turning between two Charts that share a field: compare it in both, by group
    when both colour by one."""
    pair = turned_between(charts, ids)
    if pair is None:
        return []
    other, faced, field = pair
    group = colour_field(faced, ids)
    by_group = group in groups and colour_field(other, ids) == group
    task = ("compare " + group + " on " + field) if by_group else ("compare how " + field + " is spread")
    other_shows, faced_shows = chart_shows(other, ids), chart_shows(faced, ids)
    situation = ("The User turns slowly back and forth between two Charts that share " + field + ", " + other_shows +
                 ", and " + faced_shows + ", returning with no new rows read (V4, V5, V6). " +
                 say("Relating them across the Space may be hard.",
                     "Linking the two Charts across the Space may take effort.",
                     "Matching one Chart to the other from afar may be hard."))
    why = say("Returning with no new rows suggests they are trying to relate the Charts through " + field + ".",
              "Going back and forth without reading anything new looks like an attempt to connect the Charts by " +
              field + ".",
              "Coming back empty-handed each time hints they want to line the two Charts up on " + field + ".")
    if paced:
        situation += "\n" + example_pace([("V4", faced["tag"], 20, 24), ("V5", other["tag"], 24, 27),
                                          ("V6", faced["tag"], 27, None)], (), 30)
        why = say("They came back to this Chart without reading a new row, after turning between the two, which "
                  "suggests they are trying to relate the Charts through " + field + ".",
                  "They came back to this Chart without reading a new row, so they seem to be tying it to the other "
                  "through " + field + ".",
                  "Having turned between the two, they came back to this Chart without reading a new row, as if "
                  "lining the Charts up on " + field + ".")
    return [(situation,
             example_answer(
                 "No Marks shown on " + faced_shows + " since they came back to it.",
                 task[0].upper() + task[1:] + " in both Charts.", why,
                 "It seems as if it is <u>" + say("hard to relate", "tricky to connect", "awkward to link") +
                 "</u> this Chart to " + other_shows + ". Would you like me to "
                 "<u>" + task + "</u> in both?", ("V4", "V5", "V6")))]


# ---- The attended examples (#178): each offer about the Marks its own example's User attended ----
# Each builder's readings are its own, one picked per Space (`few_shot_examples`); every count on a Card is in its
# situation, so the numbers rule is never shown broken. With `paced`, the hesitating and sweeping pairs quote
# `current`'s Pace Facts, so they add no new pace to keep held-out cases clear of (#174).

def hesitating_on_rows(charts, groups, ids, paced: bool, say: Reading) -> List[Example]:
    """Hesitating between groups: compare the groups on the rows read. `paced`, told by its Slowing pace alone from a
    silent partner at a Steady pace, as under `current`."""
    chart = hesitated_on(charts, groups, ids)
    if chart is None:
        return []
    group, field, shows = colour_field(chart, ids), measures(chart, ids)[0], chart_shows(chart, ids)
    focus = "Marks of different " + group + " read on " + shows + "."
    intent = "Compare " + group + " on " + field + " over the rows read."

    def offer(rows: str, reading: str) -> str:
        return ("It seems as if you are <u>" + reading + "</u> between Marks of different " + group + ". Would you "
                "like me to <u>compare " + field + " across " + group + " on the " + rows + " rows you read</u>?")
    if paced:
        read = ("The User has read 6 rows, Marks of different " + group + ", on " + shows + ", a new row each time, "
                "and has now stopped (D1 to D6).\n")
        visit = [("V1", chart["tag"], 1, None)]
        return [(read + example_pace(visit, (2, 3.5, 5, 6.5, 9.5, 13.5), 20.5),
                 example_answer(focus, intent,
                                say("The pace is Slowing: the stops before new rows grow, as if the rows read so far "
                                    "are hard to tell apart.",
                                    "The pace is Slowing: every wait before a new row is longer than the last, which "
                                    "looks like doubt about how the rows read compare.",
                                    "The pace is Slowing: longer and longer stops between rows suggest the rows read "
                                    "are being weighed against each other."),
                                offer("6", say("waiting longer each time", "hesitating more and more",
                                               "taking longer to move on")), ("D5", "D6"))),
                (read + example_pace(visit, (2, 3.5, 5, 6.5, 8, 9.5), 16.5),
                 example_answer(focus, "Read " + field + " Mark by Mark.",
                                say("The pace is Steady: rows arrive quickly and evenly, with gaps shorter than the "
                                    "Dwells, so this stop is only a pause in reading.",
                                    "The pace is Steady: the gaps stay short and alike, so the stop now belongs to "
                                    "plain reading.",
                                    "The pace is Steady: each row follows the last after a brief, even gap, and "
                                    "this stop is ordinary.")))]
    return [("The User has read 4 rows, Marks of different " + group + ", on " + shows + ", the ray moving to each "
             "only after a long stop (D3 to D6). " +
             say("They may be setting the " + group + " of those rows against each other.",
                 "The User may be putting the " + group + " of those rows side by side.",
                 "The User may be holding those rows' " + group + " up against one another."),
             example_answer(focus, intent,
                            say("Long stops before each Mark of another " + group + " suggest they are comparing the "
                                "rows read.",
                                "Each new row comes after a pause and from another " + group + ", as if they are "
                                "matching those rows up.",
                                "Pausing before rows of different " + group + " looks like weighing the rows read "
                                "against one another."),
                            offer("4", say("pausing before each Mark", "weighing each next Mark",
                                           "slow to pick the next Mark")), ("D3", "D4", "D5", "D6")))]


def sweeping_a_group(charts, ids, paced: bool, say: Reading) -> List[Example]:
    """Sweeping a group of Marks: compare the swept Marks, by the fields placing them, with the rest of the Chart.
    `paced`, told by its Uneven pace alone from a silent partner at a Steady pace, as under `current`."""
    chart = next((c for c in charts if len(measures(c, ids)) >= 2), None)
    if chart is None:
        return []
    (along, field), shows = measures(chart, ids)[:2], chart_shows(chart, ids)
    offer = ("It seems as if you are <u>" + say("going over a group of Marks", "circling one group of Marks",
                                                "passing over the same Marks") + "</u>. Would you like me to "
             "<u>compare the Marks you swept with the rest of the Chart</u> on " + along + " and " + field + "?")
    skimmed = ("The Marks its Skims show on " + shows + ", from the lowest to the highest " + along + " and " + field +
               " they list.")
    intent = "Compare the swept Marks with the rest of the Chart on " + along + " and " + field + "."
    if paced:
        moving = "The ray moves across a group of Marks of " + shows + ", with Skims between the rows it reads (V3).\n"
        visit = [("V3", chart["tag"], 10, None)]
        return [(moving + example_pace(visit, (11, 12.5, 20.5, 22, 23.5), 29.5),
                 example_answer(skimmed, intent,
                                say("The pace is Uneven: one long gap among quick rows, all in one group of Marks, "
                                    "suggests they want that group set against the rest.",
                                    "The pace is Uneven: a single stall while moving over one group of Marks hints "
                                    "that the group itself is the question.",
                                    "The pace is Uneven: quick rows broken by one long wait, within a single group "
                                    "of Marks, point to that group as what matters."), offer, ("V3",))),
                (moving + example_pace(visit, (11, 12.5, 14, 15.5, 17), 23),
                 example_answer("The Marks of the rows read on " + shows + ".",
                                "Read " + along + " and " + field + " Mark by Mark.",
                                say("The pace is Steady: they move over the Marks at an even rate, so they are "
                                    "reading as planned.",
                                    "The pace is Steady: even, short gaps as they cross the Marks mean the reading "
                                    "is going to plan.",
                                    "The pace is Steady: they cross the Marks at a regular, brisk rate, which is "
                                    "plain reading.")))]
    return [("The ray sweeps over a group of Marks of " + shows + ", with Skims but few Dwells, and nothing further "
             "is done with them (V3). " + say("The User may want to know what sets those Marks apart.",
                                              "Those Marks may stand out to the User in some way.",
                                              "The User may be wondering how those Marks differ from the rest."),
             example_answer(skimmed, intent,
                            say("Skimming one group of Marks and reading none suggests they want to see how it "
                                "differs from the rest.",
                                "Passing over the same Marks without a Dwell points to interest in that group as a "
                                "whole.",
                                "Many Skims over one part of the Chart, and no rows read, hint that part is what they "
                                "are after."), offer, ("V3",)))]


def rereading(charts, ids, paced: bool, say: Reading) -> List[Example]:
    """Re-reading a row: where it stands among the rows read and skimmed, on the Chart placing Marks by fewest
    fields. `paced`, told by its Slow pace alone from a silent partner at a Steady pace."""
    measured = [c for c in charts if measures(c, ids)]
    if not measured:
        return []
    chart = min(measured, key=lambda c: len(measures(c, ids)))
    field, shows = measures(chart, ids)[0], chart_shows(chart, ids)
    situation = ("The User has read 4 rows on " + shows + ", with Skims over other Marks between them, and is now "
                 "reading one row for the third time, coming back to it between new ones (D1, D4, D6).")
    focus = "The row read three times, among the 4 rows read on " + shows + "."
    intent = "See where that row stands on " + field + " among the rows read."
    offer = ("It seems as if you are <u>" +
             say("checking one row again", "going over one row", "returning to one row") +
             "</u>. Would you like me to <u>show where that row stands on " + field + " among the 4 rows read and "
             "the Marks skimmed</u>?")
    if not paced:
        return [(situation, example_answer(focus, intent, say(
            "Coming back to the same row between new ones suggests they want to know where it stands.",
            "Reading one row a third time, between new rows, points to wanting it placed among the others.",
            "Returning to one row again and again hints that it matters, and its place among the rows is unclear."),
            offer, ("D1", "D4", "D6")))]
    visit, rows = [("V2", chart["tag"], 1, None)], (0, 1, 2, 0, 3, 0)
    # Dwells of 1 s, the Slow one 4 to 4.5 s apart, its partner half a second apart, both 3 s before the moment.
    return [(situation + "\n" + example_pace(visit, (2, 7, 12.5, 17.5, 23, 28), 32, rows),
             example_answer(focus, intent, say(
                 "The pace is Slow: the gaps run longer than the Dwells while they keep coming back to one row, as if "
                 "they can't place it.",
                 "The pace is Slow: long gaps between short Dwells, and one row returned to, suggest that row is hard "
                 "to place.",
                 "The pace is Slow: they wait longer than they read, and keep going back to a single row, unsure "
                 "where it stands."), offer, ("D1", "D4", "D6"))),
            (situation + "\n" + example_pace(visit, (2, 3.5, 5, 6.5, 8, 9.5), 13.5, rows),
             example_answer(focus, "Read " + field + " Mark by Mark.", say(
                 "The pace is Steady: they take each row briskly, so going back to one is part of reading.",
                 "The pace is Steady: quick, regular gaps show they are reading on; looking at a row again is just a "
                 "check.",
                 "The pace is Steady: brief gaps mean they read on, and a return to one row is ordinary checking.")))]


def turning_with_rows(charts, ids, paced: bool, say: Reading) -> List[Example]:
    """Turning between Charts: the rows read on the other Chart, shown on the one faced."""
    pair = turned_between(charts, ids)
    if pair is None:
        return []
    other, faced, field = pair
    other_shows, faced_shows = chart_shows(other, ids), chart_shows(faced, ids)
    situation = ("The User has read 3 rows on " + other_shows + ", then turned slowly back and forth between it and " +
                 faced_shows + ", which share " + field + ", coming back with no new rows read (V4, V5, V6). " +
                 say("Finding those rows on the other Chart may be hard.",
                     "Those rows may be hard to trace from one Chart to the other.",
                     "Carrying those rows across to the other Chart may take effort."))
    why = say("Turning back to this Chart with nothing new read, after reading rows on the other, suggests they want "
              "those rows found here.",
              "Coming back empty-handed from the other Chart, where they read rows, looks like a search for those "
              "rows on this one.",
              "Back and forth with no new rows, after reading on the other Chart, hints they want to see those rows "
              "here.")
    if paced:
        situation += "\n" + example_pace([("V4", faced["tag"], 20, 24), ("V5", other["tag"], 24, 27),
                                          ("V6", faced["tag"], 27, None)], (), 30)
        why = say("They came back to this Chart without reading a new row, after reading rows on the other, as if "
                  "looking for those rows here.",
                  "They came back to this Chart without reading a new row; the rows read on the other seem to be what "
                  "they want to find.",
                  "Having read rows on the other Chart, they came back to this one without reading a new row, as if "
                  "to place them.")
    return [(situation,
             example_answer("No Marks shown on " + faced_shows + " since they came back to it.",
                            "Show on this Chart the 3 rows read on the other, to compare their " + field + ".", why,
                            "It seems as if it is <u>" + say("hard to follow", "tricky to trace",
                                                             "a stretch to carry over") +
                            "</u> the rows you read on " + other_shows + ". Would you like me to <u>show those 3 "
                            "rows on this Chart</u> to compare their " + field + "?", ("V4", "V5", "V6")))]


def turning_contrast(charts, ids, paced: bool, say: Reading) -> List[Example]:
    """The turning example's contrast (#185): rows read on the other Chart, then one turn to the one faced, which is
    being taken in, with no turn back and no row read on it yet; silent."""
    pair = turned_between(charts, ids)
    if pair is None:
        return []
    other, faced, field = pair
    faced_shows = chart_shows(faced, ids)
    situation = ("The User has read 3 rows on " + chart_shows(other, ids) + ", then turned once to " + faced_shows +
                 ", which share " + field + ", and has never turned back, reading no rows on it yet (V7, V8).")
    if paced:
        situation += "\n" + example_pace([("V7", other["tag"], 20, 26), ("V8", faced["tag"], 26, None)], (), 30)
    return [(situation, example_answer(
        "No Marks shown on " + faced_shows + " yet.", "Take in this Chart before reading its rows.",
        say("They turned to this Chart once, with no turn back and no row read here yet, so they are taking in a new "
            "Chart.",
            "One turn over from the other Chart and nothing read here so far: this new Chart is still being taken in.",
            "Having left the other Chart behind without returning, they are taking in this new one before reading "
            "it.")))]


def reading(chart, ids, say: Reading) -> Example:
    field = position_fields(chart, ids)[0]
    return ("The User has read several new rows in a row with steady Dwells, and stopped for a moment.",
            example_answer("The Marks of the rows read on " + chart_shows(chart, ids) + ".",
                           "Read " + field + " Mark by Mark.",
                           say("New rows keep coming, so the pause looks like reading.",
                               "Fresh rows arrive one after another; this stop is just part of taking them in.",
                               "They are still taking in new rows, and a brief stop is normal while reading.")))


def looking_over(chart, ids, paced: bool, say: Reading) -> Example:
    fields = position_fields(chart, ids)
    laid_out = " and ".join(fields[:2]) + (" are" if len(fields) > 1 else " is")
    situation = "The User has just turned to a Chart they haven't read yet, and is looking it over."
    why = say("They have only just reached this Chart.",
              "This Chart is new to them; they are still finding their way around it.",
              "They arrived at this Chart a moment ago.")
    if paced:
        situation += "\n" + example_pace([("V5", chart["tag"], 28, None)], (), 30)
        why = say("They have read no rows in this Chart yet, having only just reached it.",
                  "They have read no rows here yet; the Chart is new to them.",
                  "Just arrived, they have read no rows in this Chart so far.")
    return (situation, example_answer("No Marks shown on " + chart_shows(chart, ids) + " yet.",
                                      "Get to know how " + laid_out + " laid out.", why))
