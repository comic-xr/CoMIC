"""Reading what an Offer Card's text states: its numbers, each with the word after it, as in "9 s" or "5 Dwells back".
A Chart named by its Spec file, such as `02-sepal-width-bars.json`, and anything else in backticks, is a name, so its
digits are no number. Its key phrases are underlined with <u> and </u>, which aren't part of what it says."""

import math
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional

# A number, standing alone or with a unit or suffix right after it, as in "9s", "1.5cm", "3x" or "5th": always whole,
# never the start of a longer one, and not part of a word or a tag such as C2 or D3, nor the 3 of "3D", which is a name.
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?!\.?\d)(?![dD]\b)")
WORD_AFTER = re.compile(r"\s*([A-Za-z]+)")
UNDERLINE_TAG = re.compile(r"</?u>")
MINUTE_WORDS = {"min", "mins", "minute", "minutes"}
SECOND_WORDS = {"s", "sec", "secs", "second", "seconds"}


@dataclass(frozen=True)
class Number:
    # As the text writes it.
    text: str
    value: float
    # The word right after it, or its unit or suffix, lower case, or "" with none: "s" in "9 s" and "9s", "cm" in
    # "1.5cm", "dwells" in "5 Dwells back".
    word_after: str
    # Marked as approximate: right after "about", "roughly", "around", "approximately" or "~", or joined by "and",
    # "to", "or" or a dash to a number that is, as the 3.5 of "about 3 to 3.5 cm".
    approximate: bool = False

    @property
    def minutes(self) -> bool:
        return self.word_after in MINUTE_WORDS

    @property
    def seconds(self) -> bool:
        return self.word_after in SECOND_WORDS


def without_underlining(text: str) -> str:
    """The text as the User reads it, with its underline tags gone."""
    return UNDERLINE_TAG.sub("", text)


TAG = re.compile(r"</?[A-Za-z][^<>]*>")


def underlining_error(text: str) -> Optional[str]:
    """Why the text's underlining isn't well formed, as the Space draws it, or None when it is: each <u> closed by a
    </u> before the next, around something besides spaces, and no other tag."""
    open_at: Optional[int] = None
    for tag in TAG.finditer(text):
        if tag.group() == "<u>":
            if open_at is not None:
                return "a <u> is inside another"
            open_at = tag.end()
        elif tag.group() == "</u>":
            if open_at is None:
                return "a </u> closes nothing"
            if not text[open_at:tag.start()].strip():
                return "a <u> underlines nothing"
            open_at = None
        else:
            return tag.group() + " isn't underlining"
    return "a <u> is never closed" if open_at is not None else None


def without_names(text: str, specs: Iterable[str]) -> str:
    """The text with its underline tags gone and every backticked span and Spec file blanked out, so their digits
    aren't read as numbers."""
    text = re.sub(r"`[^`]*`", lambda m: " " * len(m.group()), without_underlining(text))
    for spec in specs:
        text = text.replace(spec, " " * len(spec))
    return text


APPROXIMATE_BEFORE = re.compile(r"(?:(?<!\w)(?:about|roughly|around|approximately)\s+|~\s*)$", re.IGNORECASE)
# What may stand between a number marked as approximate and the next, for that one to be marked too: its unit, then
# "and", "to", "or" or a dash.
JOINED = re.compile(r"\s*(?:[A-Za-z]+\s*)?(?:(?:and|to|or)\s+|[-–]\s*)$", re.IGNORECASE)


def numbers(text: str, specs: Iterable[str]) -> List[Number]:
    """Each number the text states, in order."""
    plain = without_names(text, specs)
    found: List[Number] = []
    last_end = 0
    for match in NUMBER.finditer(plain):
        after = WORD_AFTER.match(plain, match.end())
        approximate = bool(APPROXIMATE_BEFORE.search(plain, 0, match.start())) or bool(
            found and found[-1].approximate and JOINED.fullmatch(plain, last_end, match.start()))
        found.append(Number(match.group(), float(match.group()), after.group(1).lower() if after else "",
                            approximate))
        last_end = match.end()
    return found


# Words that say or imply what the User found, which a Card never may (ADR 0006): flagged for raters, not blocked.
FINDING_WORDS = re.compile(
    r"(?<!\w)(?:find|finds|finding|findings|found|notice|notices|noticed|noticing|conclude|concludes|concluded|"
    r"concluding|conclusion|conclusions|learn|learns|learned|learnt|learning|discover|discovers|discovered|"
    r"discovering|discovery|realise|realises|realised|realize|realizes|realized|spotted|figured out|"
    r"recognised|recognized|insight|insights)(?!\w)",
    re.IGNORECASE)


def finding_words(text: str) -> List[str]:
    """Each finding word in the text, as it writes it, in order."""
    return [m.group() for m in FINDING_WORDS.finditer(text)]


# Saying outright what the User found, which stops an offer: "you found", "you've noticed", "you may have learned",
# "your conclusion". Finding words alone don't, as the paper's wording uses them: "having difficulties finding...".
SAYS_FOUND = re.compile(
    r"(?<!\w)(?:you(?:'ve|\s+have|\s+(?:may|might|must|seem\s+to|probably)\s+have)?\s+(?:already\s+|just\s+)?"
    r"(?:found|noticed|concluded|learned|learnt|discovered|realised|realized|spotted|figured\s+out|worked\s+out|"
    r"recognised|recognized|seen\s+that)|your\s+(?:findings?|conclusions?|discover(?:y|ies)|insights?|"
    r"realisation|realization))(?!\w)",
    re.IGNORECASE)


def says_found(text: str) -> List[str]:
    """Each phrase of the text, without its underlining, that says what the User found, as it writes it, in order."""
    return [m.group() for m in SAYS_FOUND.finditer(without_underlining(text))]


def whole_seconds(seconds: float) -> int:
    """Seconds to the nearest whole second, halves up."""
    return math.floor(seconds + 0.5)


def whole_minutes(seconds: float) -> int:
    """Seconds as minutes, rounded the same way, to the nearest whole minute, halves up."""
    return math.floor(seconds / 60 + 0.5)


def same(a: float, b: float) -> bool:
    return abs(a - b) < 1e-9


def states_time(number: Number, seconds: float) -> bool:
    """Whether the number states `seconds`: in minutes, to the whole minute; otherwise exactly, or to the whole
    second."""
    if number.minutes:
        return same(number.value, whole_minutes(seconds))
    return same(number.value, seconds) or same(number.value, whole_seconds(seconds))
