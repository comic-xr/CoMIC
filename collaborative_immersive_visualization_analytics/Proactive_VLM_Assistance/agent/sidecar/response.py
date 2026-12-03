"""The model's response forms: `JudgeResponse` at a Help-Needed Moment, with an offer or none, and `StepResponse` or
`LastStepResponse` at each of the agent's steps. The same models give the model server its JSON-schema response format
and are the first check of what it answers. They check structure only; every check that needs the request is in
checks.py. Every object forbids properties it doesn't list, and properties are generated in the order listed, so the
model reasons before it commits."""

from typing import Annotated, List, Literal, Optional, Union

from pydantic import Field

from .strict import Strict

# A Dwell or a Chart Visit in the Attention History.
HistoryId = Annotated[str, Field(pattern=r"^[DV][0-9]+$")]
# A Chart's tag, C1...Cn in arc order. Card text names a Chart by what it shows instead, as the User sees neither.
ChartTag = Annotated[str, Field(pattern=r"^C[0-9]+$")]
# A Dwell in the Attention History.
DwellId = Annotated[str, Field(pattern=r"^D[0-9]+$")]
CardText = Annotated[str, Field(min_length=1, max_length=280)]


class Offer(Strict):
    """What the model writes of an Offer Card, about the Chart the User faces."""

    card_text: CardText
    # The Dwells and Chart Visits it rests on, from the Attention History it was given.
    cited_ids: List[HistoryId] = Field(max_length=5)


class JudgeResponse(Strict):
    """The model's judgement at a Help-Needed Moment under `proactive`. `why` comes before `offer`, as properties are
    generated in the order listed, so it reasons before it commits."""

    # The Inferred Focus: which Marks on the Chart the User faces their tooltip showed, by the values of the fields
    # that place them, or that it showed none. First, so it names them before its intent and offer. Logged, never shown.
    focus: str = Field(min_length=1, max_length=200)
    # The Inferred Intent: the analytical task it guesses they are after, on named fields, as ProactiveVA infers intent
    # before it suggests anything; an offer proposes it. Logged, never shown.
    intent: str = Field(min_length=1, max_length=200)
    # Why it steps in or stays silent. Logged, never shown.
    why: str = Field(min_length=1, max_length=200)
    # Null is staying silent.
    offer: Optional[Offer]


class OfferCard(Strict):
    """An Offer Card as the Space gets it: the model's offer, about the Chart the User faces."""

    card_text: str
    # The faced Chart's tag, which the sidecar fills in: an offer is about the Chart it shows above.
    chart: Optional[str]
    cited_ids: List[str]


def judge_response_format() -> dict:
    """The response format the model server is asked to generate to at a moment: JudgeResponse's JSON schema."""
    return {"type": "json_schema",
            "json_schema": {"name": "judge", "strict": True, "schema": JudgeResponse.model_json_schema()}}


class Look(Strict):
    """A step's action: looking at a Chart Projection of one Chart, by tag, from one of its sides."""

    kind: Literal["look"]
    chart: ChartTag
    side: Literal["front", "side", "top"]


class Turn(Strict):
    """A step's action: turning one Chart, by tag, about the vertical, so its front or side faces the User. A Chart is
    never turned to its top, which only a look shows."""

    kind: Literal["turn"]
    chart: ChartTag
    side: Literal["front", "side"]


# A step's one action, told apart by its kind. A plain union, so the response format's schema is a flat anyOf of the
# two and null.
Action = Union[Look, Turn]


class Finding(Strict):
    """What the agent says the Chart its offer showed above appears to show, worded as tentative. Nothing checks it."""

    title: str = Field(min_length=1, max_length=60)
    label: str = Field(min_length=1, max_length=240)
    # The Dwells whose rows it is about, from the moment's Attention History; none for a Finding about the whole Chart.
    cited_ids: List[DwellId]


class StepResponse(Strict):
    """One of the agent's steps after the User accepted its offer: at most one action, a look or a turn, and maybe the
    Finding, which ends the run. `why` comes first, so it reasons before it acts."""

    # Why it takes this step. Logged, never shown.
    why: str = Field(min_length=1, max_length=200)
    action: Optional[Action]
    finding: Optional[Finding]


class LastStepResponse(Strict):
    """The last step, which must give the Finding."""

    why: str = Field(min_length=1, max_length=200)
    action: Optional[Action]
    finding: Finding


def step_response_format(last: bool) -> dict:
    """The response format the model server is asked to generate to at a step: the last step's, which needs the
    Finding, or any other's."""
    form = LastStepResponse if last else StepResponse
    return {"type": "json_schema",
            "json_schema": {"name": "step", "strict": True, "schema": form.model_json_schema()}}
