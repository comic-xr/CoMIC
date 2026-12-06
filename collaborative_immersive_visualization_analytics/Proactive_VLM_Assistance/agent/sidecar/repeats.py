"""Whether an offer repeats a Card the User has been shown this session. The sidecar knows only the Cards it answered
with, not which of them the Space showed: one may be suppressed (as stale, or behind another Card), and then the User
never read it. So a Card shown is one in a `card_shown` event in the session's events.jsonl, which the Space writes,
flushed at once, the moment it shows the Card; a Card the sidecar gave but the Space didn't show may be given again."""

import json
import re
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterator, Optional, Tuple

from .card_text import without_underlining


def shown_cards(session_folder: Path) -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Each Card shown so far this session, with its moment, in the order shown. A line the Space is still writing is
    skipped."""
    try:
        text = (session_folder / "events.jsonl").read_text(encoding="utf-8")
    except OSError:
        return
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "card_shown" and isinstance(event.get("card"), dict):
            yield event.get("moment"), event["card"]


# How much two offers about one Chart may share of what they say before the later repeats the earlier: the share of
# their words, leaving out the paper's wording that every offer has, that both use (Jaccard index).
OFFER_REPEAT_OVERLAP = 0.5

# Words that say nothing of what an offer is about: the paper's wording ("It seems as if you are...", "Would you like
# me to..."), and words too common to tell two offers apart.
OFFER_FILLER = frozenset("""
a about an and any are as at be been by can could do does for from has have here how i if in is it its like me my
of on or shall should so some that the them there these they this those to want what which with would you your
""".split())


def offer_words(text: str) -> FrozenSet[str]:
    """What an offer's text says, as a set of words: underlining, case, punctuation, the paper's wording and plural
    endings left out."""
    words = re.findall(r"[a-z0-9][a-z0-9.\-]*[a-z0-9]|[a-z0-9]", without_underlining(text).lower())
    return frozenset(w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words if w not in OFFER_FILLER)


def repeated_offer(card: Dict[str, Any], session_folder: Path) -> Optional[str]:
    """The moment of the Card shown this session above the offer's Chart that the offer repeats, saying much the same
    whatever its wording, if one does."""
    mine = offer_words(card["card_text"])
    for moment_id, shown in shown_cards(session_folder):
        if shown.get("chart") != card["chart"] or not isinstance(shown.get("card_text"), str):
            continue
        theirs = offer_words(shown["card_text"])
        both = mine | theirs
        if both and len(mine & theirs) / len(both) >= OFFER_REPEAT_OVERLAP:
            return moment_id or "an earlier moment"
    return None
