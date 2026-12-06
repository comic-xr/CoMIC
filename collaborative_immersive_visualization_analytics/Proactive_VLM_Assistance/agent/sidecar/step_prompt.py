"""The prompt `proactive` shows the model at each of the agent's steps, once the User has accepted its offer, built from
the step alone and the images it names. What stays the same all session comes first, so the model server's prefix
cache can reuse it: the rules and the Space description, as the system message. Then, in the User's message: the offer
accepted, the images of the moment it answered (the User's view and the faced Chart's Chart Projections), each earlier
step with the Chart Projection it looked at, each labelled, and last which step this is. With row Findings off, the
Attention History is left out, as a Finding is about what the whole Chart shows; on, its lines follow the offer, so a
Finding may be about the rows it cites, from the values the User saw. Neither way are the Pace Facts, the Observation
or the Structure Fact given: a Finding is about the data, not the User's pace."""

from pathlib import Path
from typing import Any, Dict, List

from .card_text import without_underlining
from .moment_prompt import MOMENT_LEDGER, projection_label
from .prompt import chart_naming_rule, image, ledger_lines, space_description, text, view_label

STEP_RULES = """You help a User explore a Space of 3D data Charts in VR. You offered them help on a Chart, and they \
accepted. Carry out your offer in at most {most} steps, one per answer, and end with a Finding. The User sees one \
line for each step while they wait, and never writes or says anything back.

Rules for a step:
- A step may take one action. Look at a Chart Projection, a flat view of one Chart along its own axis, of any Chart \
by its tag, from the front, side or top. You are shown it at the next step. The User's view and the front and side \
of the Chart the offer showed above are given already.
- Or turn a Chart about the vertical, by its tag, so its front or side faces the User, never to its top: turn it to \
show the User a side you read something on, so they needn't walk around it. It stays turned until they move it. A \
turn shows you nothing new.
- Give the Finding as soon as you can {ready}. It ends your work. The last step must give it. A step \
with the Finding may also turn a Chart.

Rules for a Finding:
{finding}
- Never say or imply what the User found, noticed, concluded or learned.
- {naming}"""

# The Finding's rules with row Findings off: about the whole Chart, from the images.
WHOLE_CHART_FINDING = """- It says what the Chart the offer showed above appears to show, as a whole, read from the \
images you were given: a title of a few words, and a label of one or two short sentences.
- Word it as tentative, something for the User to check, as in "appears to", "seems to" or "may". It may be wrong.
- Any number in a Finding is your estimate from the images, not a measurement: mark it as approximate, as in \
"about 3 cm" or "roughly 40".
- Say only what the images and the Space description show. Never state facts about the Dataset from general \
knowledge."""

# The Finding's rules with row Findings on: about the rows it cites, from the Attention History, or the whole Chart.
ROW_FINDING = """- It answers the offer the User accepted: a title of a few words, and a label of one or two short \
sentences.
- It is about the rows of the Dwells it cites, or about the whole Chart. About rows: cite their Dwells' ids from the \
Attention History in cited_ids, and state their values exactly as the Attention History gives them. Any number \
not marked as approximate must be one of those values, a row's number, or how many rows it cites. About the whole \
Chart the offer showed above, citing none: say what it appears to show, as a whole, read from the images you were \
given; any number in it is your estimate from the images, not a measurement: mark it as approximate, as in "about 3 \
cm" or "roughly 40".
- In its title and label, name rows as the User sees them, by their row number or values, never by an id from the \
Attention History, such as D1 or V1: the User never sees those ids, which go in cited_ids only.
- Word it as tentative, something for the User to check, as in "appears to", "seems to" or "may". It may be wrong.
- Say only what the images, the Attention History and the Space description show. Never state facts about the \
Dataset from general knowledge."""

# When a step may give the Finding with row Findings on: rows it cites need no image.
ROW_READY = "give it: from the Attention History for the rows it cites, or from the images for the whole Chart"

STEP_ANSWER = """Answer with one JSON object in the response form: why, why you take this step (logged, never \
shown); action, a look or a turn with its kind, chart tag and side, or null; finding, with its title and label, or \
null to go on."""

# The answer's form with row Findings on, saying what cited_ids holds.
ROW_STEP_ANSWER = STEP_ANSWER.replace("with its title and label,", "with its title, label and cited_ids, the ids of \
the Dwells it is about, or none for the whole Chart,")


def build_step_messages(step: Dict[str, Any], session_folder: Path, row_findings: bool = False) -> List[Dict[str, Any]]:
    """The chat messages for the step: the system message, then the User's message, text and images. With
    `row_findings`, the Attention History's lines follow the offer, as the moment's prompt has them but without the
    Structure Fact, and the Finding's rules let it be about the rows it cites."""
    request = step["trigger"]
    space = request["space"]
    offer = step["offer"]
    content: List[Dict[str, Any]] = [
        text("The User accepted your offer, shown above " + str(offer["chart"]) + ": \"" +
             without_underlining(offer["card_text"]) + "\""),
    ]
    if row_findings:
        content.append(text("\n".join([MOMENT_LEDGER] + (ledger_lines(space) or ["Nothing yet."]))))
    captures = request["captures"]
    content += image(view_label(request["moment"]["id"], space["view"], now=False), captures["view"], session_folder)
    for projection in captures["projections"]:
        content += image(projection_label(projection), projection["file"], session_folder)
    for taken in step["steps"]:
        content.append(text("Step " + str(taken["number"]) + ": " + what_it_did(taken["action"]) + ". Why: " +
                            str(taken["why"])))
        if taken["projection"] is not None:
            content += image(projection_label(taken["projection"]), taken["projection"]["file"], session_folder)
    content.append(text(step_part(step["step"])))
    rules = STEP_RULES.format(most=step["step"]["most"], naming=chart_naming_rule(space, "the offer showed above"),
                              finding=ROW_FINDING if row_findings else WHOLE_CHART_FINDING,
                              ready=ROW_READY if row_findings else "read it from the images")
    answer = ROW_STEP_ANSWER if row_findings else STEP_ANSWER
    return [{"role": "system", "content": rules + "\n\n" + answer + "\n\n" + space_description(space)},
            {"role": "user", "content": content}]


def what_it_did(action: Any) -> str:
    if action is None:
        return "you did nothing but think"
    if action["kind"] == "turn":
        return "you turned " + action["chart"] + " to show the User its " + action["side"]
    return "you looked at " + action["chart"] + " from the " + action["side"]


def step_part(step: Dict[str, Any]) -> str:
    """Which step this is, and what it must do, as the last part of the prompt."""
    if step["number"] >= step["most"]:
        return ("This is step " + str(step["number"]) + " of " + str(step["most"]) +
                ", the last: give the Finding now, from what you have.")
    return ("This is step " + str(step["number"]) + " of at most " + str(step["most"]) +
            ". Look at one more Chart Projection, or give the Finding if you can read it from what you have.")
