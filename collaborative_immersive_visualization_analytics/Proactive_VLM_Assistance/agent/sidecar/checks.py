"""The checks an Offer Card must pass, in order, after the model's answer as a whole has stopped and parsed. The first
it fails stops it, with that check's reason; each check run, with the one that stopped it last, is logged in
triggers.jsonl. With row Findings on, a Finding must pass FINDING_CHECKS the same way, after the step's answer."""

import re
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from .card_text import says_found, underlining_error, without_underlining
from .repeats import repeated_offer
from .response import OfferCard
from .session import Session
from .traces import untraced_numbers_in_finding, untraced_numbers_in_offer


@dataclass
class Context:
    """What a check may look at besides the Card: the request, and the session it came in."""

    request: Dict[str, Any]
    session: Session


# What a check reads: an offer's Card, or a Finding read the same way.
Checked = Union[OfferCard, "FindingText"]


@dataclass(frozen=True)
class Check:
    # Logged with each offer it runs on.
    name: str
    # Why an offer it stops gets no further, as logged.
    reason: str
    # None when the Card passes; otherwise why not, as one sentence.
    run: Callable[[Checked, Context], Optional[str]]


def underlining_well_formed(card: OfferCard, context: Context) -> Optional[str]:
    error = underlining_error(card.card_text)
    return None if error is None else "Its underlining isn't well formed: " + error + "."


def cited_ids_exist(card: Checked, context: Context) -> Optional[str]:
    history = context.request["space"]["attention_history"]
    ids = {record["id"] for record in history["dwells"] + history["chart_visits"]}
    unknown = [cited for cited in card.cited_ids if cited not in ids]
    if not unknown:
        return None
    return "It cites " + ", ".join(unknown) + ", which " + ("isn't" if len(unknown) == 1 else "aren't") + \
        " in the Attention History."


def numbers_traced(card: OfferCard, context: Context) -> Optional[str]:
    untraced = untraced_numbers_in_offer(card.model_dump(), context.request)
    if not untraced:
        return None
    return (", ".join(n.text for n in untraced) + (" isn't in, and doesn't" if len(untraced) == 1 else
                                                   " aren't in, and don't") +
            " follow from, a row read, a value skimmed or the attention counts.")


def not_what_user_found(card: Checked, context: Context) -> Optional[str]:
    said = says_found(card.card_text)
    if not said:
        return None
    return "It says what the User found: " + ", ".join('"' + phrase + '"' for phrase in said) + "."


def charts_named_as_seen(card: Checked, context: Context) -> Optional[str]:
    """A Chart named by its Spec file or tag, which the User never sees, rather than by what it shows."""
    charts = context.request["space"]["charts"]
    named = [chart["spec"] for chart in charts if chart["spec"] in card.card_text]
    named += [chart["tag"] for chart in charts if re.search(r"\b" + chart["tag"] + r"\b", card.card_text)]
    if not named:
        return None
    return "It names a Chart by what the User never sees: " + ", ".join(named) + "."


def records_named_as_seen(card: Checked, context: Context) -> Optional[str]:
    """A Dwell or Chart Visit named by its Attention History id, which the User never sees, rather than by its row or
    values (#217). Ids belong in cited_ids."""
    history = context.request["space"]["attention_history"]
    named = [record["id"] for record in history["dwells"] + history["chart_visits"]
             if re.search(r"\b" + re.escape(record["id"]) + r"\b", card.card_text)]
    if not named:
        return None
    return "It names a record by its id, which the User never sees: " + ", ".join(named) + "."


# The fewest words in a row a Card shares with the Analysis Goal for it to be using the goal's words.
GOAL_RUN = 4


def words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9']+", without_underlining(text).lower())


def not_the_goals_words(card: OfferCard, context: Context) -> Optional[str]:
    """The Card repeating the Analysis Goal's wording, GOAL_RUN or more words in a row, as if the User were pursuing
    the goal (ADR 0008). Saying tentatively what task the User seems to be after, in other words, passes."""
    goal = context.request["space"].get("analysis_goal")
    if not goal:
        return None
    said, goal_words = words(card.card_text), words(goal)
    longest: List[str] = []
    for i in range(len(said)):
        for j in range(len(goal_words)):
            n = 0
            while i + n < len(said) and j + n < len(goal_words) and said[i + n] == goal_words[j + n]:
                n += 1
            if n > len(longest):
                longest = said[i:i + n]
    if len(longest) < GOAL_RUN:
        return None
    return "It uses the Analysis Goal's words: \"" + " ".join(longest) + "\"."


def not_a_repeat(card: OfferCard, context: Context) -> Optional[str]:
    moment_id = repeated_offer(card.model_dump(), context.session.folder)
    if moment_id is None:
        return None
    return "It repeats the Card shown at " + moment_id + "."


@dataclass(frozen=True)
class FindingText:
    """A Finding as the offer checks read a Card: its title and label, one line each, as its text, and the Dwells it
    cites."""

    title: str
    label: str
    cited_ids: List[str]

    @property
    def card_text(self) -> str:
        return self.title + "\n" + self.label


def finding_numbers_traced(finding: FindingText, context: Context) -> Optional[str]:
    untraced = untraced_numbers_in_finding(asdict(finding), context.request)
    if not untraced:
        return None
    return (", ".join(n.text for n in untraced) + (" isn't a value of, and doesn't" if len(untraced) == 1 else
                                                   " aren't values of, and don't") +
            " follow from, the rows it cites.")


OFFER_CHECKS: List[Check] = [
    Check("underlining_well_formed", "bad_underlining", underlining_well_formed),
    Check("cited_ids_exist", "unknown_cited_id", cited_ids_exist),
    Check("numbers_traced", "untraced_number", numbers_traced),
    Check("not_what_user_found", "says_what_user_found", not_what_user_found),
    Check("charts_named_as_seen", "names_spec_or_tag", charts_named_as_seen),
    Check("records_named_as_seen", "names_record_id", records_named_as_seen),
    Check("not_the_goals_words", "uses_goal_words", not_the_goals_words),
    Check("not_a_repeat", "repeat_of_shown_card", not_a_repeat),
]

# The checks a Finding must pass with row Findings on, in order, reusing the offer's: its cited ids are in the
# history (the response form lets it cite Dwells only), and its numbers not marked as approximate trace to the rows
# it cites.
FINDING_CHECKS: List[Check] = [
    Check("cited_ids_exist", "unknown_cited_id", cited_ids_exist),
    Check("numbers_traced", "untraced_number", finding_numbers_traced),
    Check("not_what_user_found", "says_what_user_found", not_what_user_found),
    Check("charts_named_as_seen", "names_spec_or_tag", charts_named_as_seen),
    Check("records_named_as_seen", "names_record_id", records_named_as_seen),
]


def run_checks(card: Checked, context: Context, checks: List[Check]) -> Tuple[Optional[Check], List[Dict[str, Any]]]:
    """Runs `checks` on the Card in order, up to the first it fails: that check, or None when it passes them all; and
    each check run, as logged, with whether it passed and the error of the one that failed."""
    log = []
    for check in checks:
        error = check.run(card, context)
        if error is None:
            log.append({"check": check.name, "passed": True})
            continue
        log.append({"check": check.name, "passed": False, "error": error})
        return check, log
    return None, log
