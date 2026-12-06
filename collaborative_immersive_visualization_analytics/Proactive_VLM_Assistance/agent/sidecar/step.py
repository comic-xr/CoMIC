"""The form of one of the agent's steps, as Unity posts it to /step under `proactive` once the User accepts an offer
(README, "The agent's steps"): the step, the offer, the steps taken so far and the moment's request as posted. Every
object forbids properties it doesn't list, so a change to the form on the C# side fails the golden tests here too."""

from typing import List, Optional

from pydantic import Field, model_validator

from .moment import ChartProjection, MomentRequest
from .response import Action
from .strict import Strict


class StepRef(Strict):
    id: str
    number: int = Field(ge=1)
    most: int = Field(ge=1)


class AcceptedOffer(Strict):
    """The Offer Card the User accepted, as the sidecar answered with it."""

    card_text: str
    chart: Optional[str]
    cited_ids: List[str]


class StepTaken(Strict):
    """A step the agent took earlier in the run: why, what it did, a look or a turn, and the Chart Projection a look
    asked for."""

    id: str
    number: int
    why: Optional[str]
    action: Optional[Action]
    projection: Optional[ChartProjection]


class StepRequest(Strict):
    step: StepRef
    offer: AcceptedOffer
    steps: List[StepTaken]
    # Under its wire name, kept from the old design (README, "Under `proactive`").
    trigger: MomentRequest

    @model_validator(mode="after")
    def steps_taken_come_before_it(self) -> "StepRequest":
        if self.step.number > self.step.most:
            raise ValueError("step " + str(self.step.number) + " is past the most, " + str(self.step.most))
        if [taken.number for taken in self.steps] != list(range(1, self.step.number)):
            raise ValueError("the steps taken must be those before step " + str(self.step.number) + ", in order")
        return self
