"""The model's answers the tests script for the golden `pause` moment, on C2, with D1 in its Attention History, and the
Card the sidecar makes of the offer when every check passes it. Shared by the tests of `proactive` and of the evals.

A moment takes two answers: the Observation, in free text, then the judgement (`observed`)."""

from typing import List

from .fake_model import Scripted

FOCUS = "Reading sepal widths on the bars."
INTENT = "Compare the species on SepalWidthCm."
WHY = "They stopped after one row, and the bars are many."
TEXT = "It seems as if there are a lot of bars to take in. Would you like me to look for what stands out?"

# What the agent says the User did, before it judges.
OBSERVATION = ("The User's tooltip showed one bar on the bars of SepalWidthCm, a row they hadn't read before, and "
               "they have stayed on that Chart since, doing nothing else.")


def offering(text=TEXT, cited=("D1",)):
    return {"focus": FOCUS, "intent": INTENT, "why": WHY, "offer": {"card_text": text, "cited_ids": list(cited)}}


SILENT = {"focus": FOCUS, "intent": INTENT, "why": "They are reading new rows steadily.", "offer": None}

OFFER = {"card_text": TEXT, "chart": "C2", "cited_ids": ["D1"]}


def observed(*judgements: Scripted, observation: str = OBSERVATION) -> List[Scripted]:
    """The model's answers for a moment per judgement in `judgements`, in order: `observation`, then that judgement."""
    return [scripted for judgement in judgements for scripted in (Scripted(observation), judgement)]
