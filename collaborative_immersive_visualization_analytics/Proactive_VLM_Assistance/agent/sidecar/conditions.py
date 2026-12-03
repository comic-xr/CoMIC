"""How the sidecar answers under `proactive`, its one condition: a Help-Needed Moment's request, with the model's Offer
Card or nothing, and each of the agent's steps on an offer the User accepted."""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Type

from pydantic import BaseModel, ValidationError

from .card_text import finding_words
from .checks import FINDING_CHECKS, OFFER_CHECKS, Context, FindingText, run_checks
from .model import Reply, complete
from .moment_prompt import build_call_messages, judgement_messages, observation_messages, pace_facts
from .request import form_error
from .response import (JudgeResponse, LastStepResponse, OfferCard, StepResponse, judge_response_format,
                       step_response_format)
from .step_prompt import build_step_messages
from .session import Session


@dataclass
class Answer:
    """The answer to one request: the Card to show, or none with the reason why."""

    card: Optional[Dict[str, Any]]
    reason: Optional[str] = None
    # More fields for the request's line in triggers.jsonl, before its Card, such as the model's raw output.
    log: Dict[str, Any] = field(default_factory=dict)
    # More fields for the response to Unity, before its Card, which events.jsonl logs whole.
    response: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Called:
    """One model call, as its line in triggers.jsonl starts: the call, and the answer read in its response form, or
    the reason there is none to act on."""

    log: Dict[str, Any]
    answer: Optional[BaseModel]
    reason: Optional[str]


def call_log(reply: Optional[Reply], error: Optional[str]) -> Dict[str, Any]:
    """A model call's fields in its line of triggers.jsonl: its `finish_reason`, `usage` and `model_latency`, all null
    when there was no call, and `error`."""
    if reply is None:
        return {"finish_reason": None, "usage": None, "model_latency": None, "error": error}
    return {"finish_reason": reply.finish_reason, "usage": reply.usage, "model_latency": reply.latency, "error": error}


def unread(reply: Reply) -> Optional[str]:
    """Why a reply has no answer to read: its failure, when the call failed or timed out, or `finish_reason_not_stop`,
    when the model stopped for any reason but `stop`, as an answer cut short is never read; None when it has one."""
    if reply.failure is not None:
        return reply.failure
    if reply.finish_reason != "stop":
        return "finish_reason_not_stop"
    return None


def call_model(session: Session, messages: List[Dict[str, Any]], response_format: Dict[str, Any],
               form: Type[BaseModel], more: Dict[str, Any]) -> Called:
    """Calls the model once and reads its answer in `form`. The line starts with the call, then `more`. There is no
    answer when the call fails or times out (its failure), when the model stopped for any reason but `stop`
    (`finish_reason_not_stop`), as an answer cut short is never parsed, or when it isn't in the form
    (`invalid_response`), with why as the line's `error`."""
    reply = complete(session.model, messages, response_format)
    log: Dict[str, Any] = {"raw_output": reply.content, **call_log(reply, reply.error), **more}
    reason = unread(reply)
    if reason is not None:
        return Called(log, None, reason)
    try:
        return Called(log, form.model_validate_json(reply.content or ""), None)
    except ValidationError as e:
        log["error"] = form_error(e, "the model's answer", "the response form")
        return Called(log, None, "invalid_response")


@dataclass
class Observed:
    """The Observation, what the agent says the User did before it judges, as its line in triggers.jsonl starts; and
    the text the judgement is given, or None when there is none to give."""

    log: Dict[str, Any]
    observation: Optional[str]


def observe(session: Session, moment_messages: List[Dict[str, Any]]) -> Observed:
    """Asks the model, in free text and with its own token limit, what the User did at the moment. There is no
    Observation to give the judgement when the call times out or fails, when the model stopped for any reason but
    `stop`, or when it answered with blank text, with which of these as the call's `error`."""
    reply = complete(session.model, observation_messages(moment_messages, session.model.observe_structure), None,
                     session.model.observation_max_tokens)
    content = reply.content if reply.content and reply.content.strip() else None
    reason, error = unread(reply), None
    if reason == "model_timeout":
        error = "The Observation call timed out: " + lowercase_first(reply.error)
    elif reason == "finish_reason_not_stop":
        error = "The Observation was cut short: the model stopped for \"" + str(reply.finish_reason) + \
            "\", not \"stop\"."
    elif reason is not None:
        error = "The Observation call failed: " + lowercase_first(reply.error)
    elif content is None:
        error = "The Observation was blank."
    log = {"observation": content, "observation_call": call_log(reply, error)}
    return Observed(log, content.strip() if error is None else None)


def lowercase_first(sentence: Optional[str]) -> str:
    return (sentence or "")[:1].lower() + (sentence or "")[1:]


def proactive(request: Dict[str, Any], session: Session) -> Answer:
    """The model's judgement at a Help-Needed Moment, after its Observation of what the User did: an Offer Card about
    the faced Chart, if it steps in and its offer passes the checks; none, with the reason, when there is no
    Observation (`no_observation`, with no judgement asked), the judgement's call fails or times out, its answer is cut
    short or isn't in the response form, the model stays silent (`model_silent`), or a check stops the offer (that
    check's reason). The checks look at the request alone, never the Observation. With the Observation off, the
    judgement is the moment's one call, and the line's `observation` and `observation_call` are null; under an
    Observation-only image set, that call then sees no image. With the Pace Facts setting on, both calls are given
    the Pace Facts, logged as sent; off, they are logged as null."""
    facts = pace_facts(request) if session.model.give_pace_facts else None
    observing, judged = build_call_messages(request, session.folder, session.model.image_set, facts,
                                           session.model.examples)
    unjudged = {"focus": None, "intent": None, "why": None, "finding_words": [], "checks": []}
    if session.model.observe:
        observed = observe(session, observing)
        if observed.observation is None:
            log = {"pace_facts": facts, **observed.log, "raw_output": None,
                   **call_log(None, observed.log["observation_call"]["error"]), **unjudged}
            return Answer(None, "no_observation", log, {"why": None})
        judging = judgement_messages(judged, observed.observation)
    else:
        observed, judging = Observed({"observation": None, "observation_call": None}, None), judged
    called = call_model(session, judging, judge_response_format(), JudgeResponse, unjudged)
    log = {"pace_facts": facts, **observed.log, **called.log}
    if called.reason is not None:
        return Answer(None, called.reason, log, {"why": None})
    judged = called.answer
    log.update(focus=judged.focus, intent=judged.intent, why=judged.why)
    said = {"why": judged.why}
    if judged.offer is None:
        return Answer(None, "model_silent", log, said)
    card = OfferCard(card_text=judged.offer.card_text, chart=request["space"]["view"]["faced_chart"],
                     cited_ids=judged.offer.cited_ids)
    # Flagged for raters, whether or not a check stops the offer.
    log["finding_words"] = finding_words(card.card_text)
    stopped_by, log["checks"] = run_checks(card, Context(request, session), OFFER_CHECKS)
    if stopped_by is not None:
        return Answer(None, stopped_by.reason, log, said)
    return Answer(card.model_dump(), None, log, said)


def proactive_step(step: Dict[str, Any], session: Session) -> Answer:
    """One of the agent's steps on the offer the User accepted, from one model call: at most one action, a look at a
    Chart Projection or a turn of a Chart, and maybe the Finding; none, with the reason, when the call fails or times
    out, the answer is cut short or isn't in the response form (`invalid_response`, and `no_finding` at the last step
    without one), or it looks at or turns a Chart the Space hasn't (`unknown_chart`). With row Findings off, nothing
    checks the Finding's text; on, a Finding failing a check in FINDING_CHECKS ends the run with that check's reason,
    and each check run is logged in `checks`."""
    last = step["step"]["number"] >= step["step"]["most"]
    called = call_model(session, build_step_messages(step, session.folder, session.model.row_findings),
                        step_response_format(last),
                        LastStepResponse if last else StepResponse, {"why": None})
    log = called.log

    def no_step(reason: str) -> Answer:
        log.update(action=None, finding=None)
        return Answer(None, reason, log, {"why": log["why"], "action": None, "finding": None})

    if called.reason == "invalid_response" and last:
        # Only the last step's form needs the Finding, so a model server not keeping to it may leave it out.
        try:
            StepResponse.model_validate_json(log["raw_output"] or "")
            return no_step("no_finding")
        except ValidationError:
            pass
    if called.reason is not None:
        return no_step(called.reason)
    taken = called.answer
    log["why"] = taken.why
    tags = {chart["tag"] for chart in step["trigger"]["space"]["charts"]}
    if taken.action is not None and taken.action.chart not in tags:
        does = "looks at " if taken.action.kind == "look" else "turns "
        log["error"] = "It " + does + taken.action.chart + ", which isn't a Chart of the Space."
        return no_step("unknown_chart")
    action = taken.action.model_dump() if taken.action is not None else None
    finding = taken.finding.model_dump() if taken.finding is not None else None
    if taken.finding is not None and session.model.row_findings:
        # The first check it fails ends the run unfinished, with no retry.
        stopped_by, log["checks"] = run_checks(FindingText(**finding), Context(step["trigger"], session),
                                               FINDING_CHECKS)
        if stopped_by is not None:
            answer = no_step(stopped_by.reason)
            log.update(action=action, finding=finding)  # the line keeps what failed; Unity still gets neither
            return answer
    log.update(action=action, finding=finding)
    return Answer(None, None, log, {"why": taken.why, "action": action, "finding": finding})


Answering = Callable[[Dict[str, Any], Session], Answer]

# Each condition the sidecar can answer under. Under `none` Unity posts nothing.
CONDITIONS = ["proactive"]
