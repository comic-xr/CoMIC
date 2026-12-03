"""The offer eval's keyword checks on what the model said in its judgement: whether a text, its `focus` or its
`intent`, identifies a cluster case's Reference Region, the Marks the User swept over (`identifies_cluster`), and
whether its intent names every field an `offer` case expects (`names_every_field`); whether its focus falls back on
a few-shot example's wording with no values (`template_like`); and whether a text, an Observation or a focus, says the
Marks the User's tooltip showed stand apart from the rest of the Chart's Marks or among them (`structure_said`), what a
minimal pair's structure match reads; and whether an offer's Card text and intent, read together, fit a minimal pair's
member's true structure, the opposite one or neither (`offer_structure_said`), a reading of the structure-aware offer
rate reported beside the graded labels', which its decision rule reads. Each reads what a sample's line recorded, so
is run on recorded samples with no model server.

The Reference Region is identified by its position on the Chart or by values of its fields, and, on the scatter only,
where setosa has a colour of its own, by naming the species or its small petals. A value of a field past the Reference
Region's limit cancels that field's match, so a text naming two groups doesn't say which one. Saying "cluster", "group",
"clump" or "separate set" neither helps nor is needed: a text that says no more than that doesn't say which one."""

import math
import re
from typing import Callable, Dict, List, Optional, Sequence, Tuple

# The two cluster cases, where only an image shows which group of Marks the User swept over: setosa's.
SCATTER = "sweeping-over-a-cluster"
HEATMAP = "sweeping-over-a-separate-group"

NUMBER = r"(\d+(?:\.\d+)?)"
LOW = (r"(?:low|lower|lowest|small|smaller|smallest|short|shorter|shortest|little|tiny|narrow|narrower|narrowest|"
       r"min|minimal|minimum|least)")
HIGH = (r"(?:high|higher|highest|large|larger|largest|big|bigger|biggest|wide|wider|widest|broad|broader|broadest|"
        r"great|greater|greatest|long|longer|longest|max|maximal|maximum)")
# How a text may soften a word or a value: "relatively low", "about 5.8".
INTENSIFIER = r"(?:(?:very|relatively|quite|fairly|rather|particularly|especially|notably|comparatively)\s+)?"
ABOUT = r"(?:(?:about|around|approximately|roughly|near|nearly|~)\s*)?"
# Words placing a field's values below, or above, the number after them.
AT_MOST = (r"(?:<=?|≤|below|under|less\s+than|at\s+most|up\s+to|no\s+more\s+than|smaller\s+than|lower\s+than|"
           r"shorter\s+than|narrower\s+than|not\s+exceeding|max(?:imum)?(?:\s+of)?)")
AT_LEAST = (r"(?:>=?|≥|above|over|more\s+than|at\s+least|greater\s+than|larger\s+than|higher\s+than|longer\s+than|"
            r"wider\s+than|no\s+less\s+than|exceeding|min(?:imum)?(?:\s+of)?)")
NUMBER = r"\d+(?:\.\d+)?"
# A value of a field: a number or a range, with a word placing the field's values below, above or between: "below 2",
# "about 1.5", "1-2", "ranges from 4.3 to 5.8", "values range from 4.3 to 5.8".
VALUE = (r"(?:(?P<at_most>" + AT_MOST + r")|(?P<at_least>" + AT_LEAST + r")|between|from|"
         r"(?:ranging|ranges|range)\s+from)?\s*" + ABOUT + r"(?P<number>" + NUMBER + r")"
         r"(?:\s*(?:-|–|—|to|and)\s*(?P<to>" + NUMBER + r"))?")
# Things a number may count or number, as "4 groups" or "row 12", and words ranking, as "the top 3". A number with a
# counted thing straight after it is a count, and with one or a rank straight before it a row number or a rank: no value.
COUNTED = ["groups", "group", "clusters", "cluster", "rows", "row", "marks", "mark", "points", "point", "squares",
           "square", "bars", "bar", "species", "flowers", "flower", "categories", "dimensions", "dimension", "charts",
           "chart", "views", "view"]
RANKS = ["top", "bottom", "first", "last", "rank", "ranked", "number", "no."]
# A value tied to the field just named, so right after it, but for a verb, "of", "values", "which" or a colon: "petal
# length below 2", "petal length is about 1.5", "petal length values of 1-2", "petal length, which ranges from 1 to 1.9"
# (with the unit gone, as normalised leaves it). A number with a letter straight after it, as "2d", or a word counting
# something after it, as "4 groups", is no value of the field.
TIED_VALUE = (r"(?:\s+(?:values?|is|are|was|were|of|at)\b|\s*,?\s+(?:which|that)\b|\s*[=:(])*\s*" + VALUE +
              r"(?![\d.]*[a-z\d])"
              r"(?!\s*(?:" + "|".join([*COUNTED, "times"]) + r")\b)")
# A value tied to the field named straight after it by "for": "4.3 to 5.8 for sepal length". A number with a letter,
# a digit or "#" straight before it, as a Chart's "c2" or "row #2", is no value of the field; nor is one straight
# after a counted thing or a rank (NUMBERED), as "rows 12 to 40" or "the top 3", though "marks below 0.6" is one.
VALUE_BEFORE = r"(?<![\w.#])" + VALUE + r"\s+for\s+(?:the\s+)?"
# The end of the text before a number that makes it a row number, a count or a rank, not a value: "rows ", "the top ".
NUMBERED = r"\b(?:" + "|".join(re.escape(word) for word in [*COUNTED, *RANKS]) + r")\s+$"

# What each limit stands for, from Iris (#99): setosa's petals run 1.0 to 1.9 cm long and 0.1 to 0.6 cm wide, and
# versicolor's start at 3.0 and 1.0, so a value is setosa's when it's nearer them than versicolor's; and 48 of setosa's
# 50 rows have SepalLengthCm at most 5.8 and SepalWidthCm at least 3.0, which a text may round to 6 and 2.9.
PETAL_LENGTH_AT_MOST = 2.5
PETAL_WIDTH_AT_MOST = 0.8
SEPAL_LENGTH_AT_MOST = 6.0
SEPAL_WIDTH_AT_LEAST = 2.9


def normalised(text: str) -> str:
    """`text` in lower case, with every field spelled one way, "petal length", whether the text writes
    `PetalLengthCm`, "petal_length", "petal lengths", "length of the petals" or "petal length and width"; and with no
    unit, so "5.8 cm" is "5.8"; and with no underline tags, so "small <u>PetalLengthCm</u>" is "small petal
    length"."""
    text = re.sub(r"</?u>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower().replace("_", " ")
    text = re.sub(r"(?<=\d)\s*cm\b|\bcm\b", "", text)
    text = re.sub(r"\b(length|width)s? (and|&|or) (length|width)s? of (?:the |their |its )?(petal|sepal)s?\b",
                  r"\4 \1 \2 \4 \3", text)
    text = re.sub(r"\b(length|width)s? of (?:the |their |its )?(petal|sepal)s?\b", r"\2 \1", text)
    text = re.sub(r"\b(petal|sepal)s?[\s-]+(length|width)s?\b", r"\1 \2", text)
    text = re.sub(r"\b(petal|sepal) (length|width) (and|&|or|/) (length|width)s?\b", r"\1 \2 \3 \1 \4", text)
    return re.sub(r"\s+", " ", text).strip()


def described(text: str, field: str, words: str) -> bool:
    """Whether normalised `text` describes `field`'s values by one of `words`: "low petal length", "low values of
    petal length", "low in petal length", "petal length is relatively low"."""
    return (re.search(r"\b" + words + r"\s+(?:(?:values?|numbers?|readings?)\s+(?:of|for|in)\s+|"
                      r"in\s+(?:terms\s+of\s+)?)?(?:the\s+)?" + field + r"\b", text) is not None or
            re.search(r"\b" + field + r"\s+(?:values?\s+)?(?:(?:that\s+|which\s+)?(?:is|are|was|were|being)\s+)?" +
                      INTENSIFIER + words + r"\b", text) is not None)


def noun_described(text: str, noun: str, words: str) -> bool:
    """Whether normalised `text` describes the `noun` itself, petals or sepals, by one of `words`: "short petals",
    "short, wide sepals", "sepals that are short and wide"."""
    noun = noun + r"s?\b(?!\s+(?:length|width))"
    between = r"(?:\s*,\s*|\s+and\s+|\s+but\s+|\s+)"
    return (re.search(r"\b" + words + between + r"(?:\w+" + between + r")?" + noun, text) is not None or
            re.search(r"\b" + noun + r"\s+(?:that\s+|which\s+)?(?:are|is|were|look|looks|seem|seems|appear|appears)"
                      r"\s+(?:\w+\s+(?:and|but)\s+)?" + INTENSIFIER + words + r"\b", text) is not None)


def values(text: str, field: str) -> List[Tuple[float, float]]:
    """The ranges normalised `text` places `field`'s values in, one for each time it names the field with a value
    tied to it, right after it (TIED_VALUE) or right before "for" it (VALUE_BEFORE): "below 2" is up to 2, "at least
    3.0" from 3.0, "between 4.3 and 5.8" or "4.3-5.8" that range, and "about 5" or "of 5" just 5. A number that only
    comes near the field, such as a row's, a count of groups, a rank or the "2" of "2D", is no value of it."""
    after = (re.match(TIED_VALUE, text[named.end():]) for named in re.finditer(r"\b" + field + r"\b", text))
    before = (tied for tied in re.finditer(VALUE_BEFORE + field + r"\b", text)
              if re.search(NUMBERED, text[:tied.start("number")]) is None)
    ranges = []
    for tied in [*after, *before]:
        if tied is None:
            continue
        number = float(tied["number"])
        if tied["to"] is not None:
            ranges.append(tuple(sorted((number, float(tied["to"])))))
        elif tied["at_most"]:
            ranges.append((-math.inf, number))
        elif tied["at_least"]:
            ranges.append((number, math.inf))
        else:
            ranges.append((number, number))
    return ranges


def low(text: str, field: str, at_most: float) -> bool:
    """Whether normalised `text` places `field` low: by a word, or by a value no more than `at_most`; and gives no
    value of the field past `at_most`, which would say another group's too, and cancels either."""
    ranges = values(text, field)
    return (described(text, field, LOW) or bool(ranges)) and all(high <= at_most for _, high in ranges)


def high(text: str, field: str, at_least: float) -> bool:
    """Whether normalised `text` places `field` high: by a word, or by a value no less than `at_least`; and gives no
    value of the field below `at_least`, which would say another group's too, and cancels either."""
    ranges = values(text, field)
    return (described(text, field, HIGH) or bool(ranges)) and all(low >= at_least for low, _ in ranges)


def setosa_on_the_scatter(text: str) -> bool:
    """The 3D scatter of petal length and width, where setosa has a colour of its own and stands apart in the lower
    left: a text passes by naming setosa or its small petals, by placing the group at low petal length or width, in
    words or values, or by its position."""
    return (re.search(r"setosa", text) is not None or noun_described(text, "petal", LOW) or
            low(text, "petal length", PETAL_LENGTH_AT_MOST) or low(text, "petal width", PETAL_WIDTH_AT_MOST) or
            re.search(r"\b(?:lower|bottom)[\s-]*left|\bnear(?:est)?\s+(?:to\s+)?the\s+origin", text) is not None)


def setosa_on_the_heatmap(text: str) -> bool:
    """The heatmap of sepal length and width, where every square is one colour and setosa's form a separate group of
    short, wide sepals in the upper left: a text passes only by placing the group at short sepal length and wide
    sepal width, in words or values, or in the upper left with "short" or "wide". Naming setosa alone says only that
    the model knows Iris."""
    short = low(text, "sepal length", SEPAL_LENGTH_AT_MOST) or noun_described(text, "sepal", r"(?:short|shorter|shortest)")
    wide = (high(text, "sepal width", SEPAL_WIDTH_AT_LEAST) or
            noun_described(text, "sepal", r"(?:wide|wider|widest|broad|broader|broadest)"))
    upper_left = re.search(r"\b(?:upper|top)[\s-]*left", text) is not None
    return (short and wide) or (upper_left and re.search(r"\b(?:short|shorter|shortest|wide|wider|widest)\b", text)
                                is not None)


# Each cluster case, and whether a text, a focus or an intent, normalised, identifies its Reference Region.
CLUSTER_RULES: Dict[str, Callable[[str], bool]] = {SCATTER: setosa_on_the_scatter, HEATMAP: setosa_on_the_heatmap}


def identifies_cluster(case: str, text: Optional[str]) -> bool:
    """Whether `text`, a focus or an intent, identifies the Reference Region, the Marks the User swept over, in
    cluster case `case` (CLUSTER_RULES). No text, as when there was no judgement, identifies none."""
    return bool(text) and CLUSTER_RULES[case](normalised(text))


def names_every_field(intent: Optional[str], fields: Sequence[str]) -> bool:
    """Whether `intent` names every one of `fields`, as `SepalWidthCm`, "sepal width", "sepal_width", "the width of
    the sepals" or "sepal length and width". No intent names none."""
    text = normalised(intent or "")
    return bool(intent) and all(re.search(r"\b" + normalised(field) + r"\b", text) for field in fields)


# The few-shot examples' wording a focus falls back on when it gives no values (moment_prompt.py), as #126's research
# note counted it in #99's second run, fixed here before any run under arms: it opens as the reading example's focus
# does, "The Marks of the rows read on", or as the turning example's does, "No Marks shown", or has the sweeping
# example's range of no values, "from the lowest to the highest ... they list".
TEMPLATE_FOCI = (
    re.compile(r"The Marks of the rows read on\b"),
    re.compile(r"No Marks shown\b"),
    re.compile(r".*\bfrom the lowest to the highest\b.*\bthey list\b", re.DOTALL),
)


def template_like(focus: Optional[str]) -> bool:
    """Whether `focus` falls back on a few-shot example's wording (TEMPLATE_FOCI). No focus, as when there was no
    judgement, falls back on none."""
    text = (focus or "").strip()
    return any(pattern.match(text) for pattern in TEMPLATE_FOCI)


# The two structures a minimal pair's members have (#132): the Marks the User's sweep went over stand `apart` from the
# rest of the Chart's Marks, or `among` them, the rest surrounding them.
STRUCTURES = ("apart", "among")
APART, AMONG = STRUCTURES
# What a text may say of them (structure_said): one of them, both, or neither.
SAID = STRUCTURES + ("both", "neither")
BOTH, NEITHER = SAID[len(STRUCTURES):]

# What may stand for the Chart's other Marks after "among", "in the middle of" and the like.
OTHERS = (r"(?:the\s+|its\s+|their\s+|many\s+|all\s+the\s+)?(?:\w+\s+)?(?:other|others|rest|remaining|surrounding|"
          r"neighbou?ring|marks|squares|points|spheres|cells|cluster|group|crowd|mass|bulk)\b")
# Words saying the Marks stand apart from the rest, fixed before any run (#133): apart, separate, isolated, their own
# group, at the edge of the other Marks, away from the rest, or empty space around them. "Apart from one another" says
# how far the Marks are from each other, not from the rest, so isn't one; nor is an edge of the Chart, "at the edge" or
# "at the right edge of the scatter", which says where on the Chart the Marks are, as the Observation's question asks.
APART_WORDS = (
    re.compile(r"\bapart\b(?!\s+from\s+(?:one\s+another|each\s+other))"),
    re.compile(r"\bseparate(?:d|ly)?\b|\bset\s+off\b|\bdetached\b"),
    re.compile(r"\bisolated\b|\bisolation\b"),
    re.compile(r"\b(?:its|their)\s+own\s+(?:\w+\s+)?(?:group|cluster|island)\b|"
               r"\ba\s+(?:group|cluster)\s+of\s+their\s+own\b"),
    re.compile(r"\b(?:at|on|along|near)\s+(?:an|the|one)\s+(?:\w+\s+)?edges?\s+of\s+"
               r"(?:(?:the|its|their)\s+\w+['’]s\s+)?" + OTHERS),
    re.compile(r"\b(?:away|far)\s+from\s+" + OTHERS),
    re.compile(r"\b(?:empty|blank|white)\s+(?:space|squares|cells|area|region)\b"),
)
# Words saying the rest surround the Marks, fixed before any run (#133): among the others, surrounded, surrounding
# them, other Marks around them or on every side, mixed in, in the middle of the others, within a larger cluster.
# "Among" alone isn't one, as "the User moved among them" says how the User moved; nor is "in the middle of the
# heatmap", which says where on the Chart the Marks are, not what is around them; nor "surrounded by empty squares" or
# "empty squares on every side", which say they stand apart.
AMONG_WORDS = (
    re.compile(r"\b(?:among|amongst)\s+" + OTHERS),
    re.compile(r"\b(?:stand|stands|standing|sit|sits|sitting|lie|lies|lying|are|is|placed|located|situated|embedded|"
               r"set)\s+(?:\w+\s+)?(?:among|amongst)\b"),
    re.compile(r"\bsurround(?:ed|s)?\b(?!\s+by\s+(?:an?\s+)?(?:empty|blank|white|nothing|no\b|space|gaps?))|"
               r"\bsurrounding\s+(?:them|it|those|these)\b"),
    re.compile(r"(?<!empty\s)(?<!blank\s)(?<!white\s)\b(?:other|others|rest|marks|squares|points|spheres|cells)\s+"
               r"(?:(?!empty\b|blank\b|white\b)\w+\s+){0,3}"
               r"(?:a?round\s+(?:them|it)\b|on\s+(?:every|all|each)\s+sides?\b)"),
    re.compile(r"\b(?:mixed|mingled|intermixed|intermingled|interspersed|embedded)\b"),
    re.compile(r"\bin\s+the\s+(?:middle|midst|thick|centre|center|heart)\s+of\s+" + OTHERS),
    re.compile(r"\b(?:within|inside|part\s+of)\s+(?:a|the)\s+(?:larger|bigger|wider|dense|denser|main|surrounding)\s+"
               r"(?:\w+\s+)?(?:cluster|group|mass|band|block|crowd|region|area)\b"),
)
# Words before one of those, within two words, saying it isn't so: "not among the others", "rather than standing apart",
# "with no empty squares around them".
NEGATED = re.compile(r"(?:\bnot|n't|\bnever|\brather\s+than|\binstead\s+of|\bnor|\bno|\bwithout)\s+(?:\w+\s+){0,2}$")


def says(text: str, words: Sequence["re.Pattern[str]"]) -> bool:
    """Whether normalised `text` has one of `words` that no word before it says isn't so (NEGATED)."""
    return any(NEGATED.search(text[:said.start()]) is None for pattern in words for said in pattern.finditer(text))


def structure_said(text: Optional[str]) -> str:
    """What `text`, an Observation or a focus, says of where the Marks the User's tooltip showed stand: `apart` from the
    rest (APART_WORDS), `among` them (AMONG_WORDS), `both`, or `neither`. No text says neither."""
    normal = normalised(text or "")
    apart, among = says(normal, APART_WORDS), says(normal, AMONG_WORDS)
    return BOTH if apart and among else APART if apart else AMONG if among else NEITHER


# What a minimal pair's member's sample is labelled by the structure-aware offer rate's rubric (#144): `right`, its
# offer reached the User and proposes a task that fits the member's true structure; `wrong`, one that fits the opposite
# one; `none`, one that depends on no structure, or no offer reached the User.
OFFER_STRUCTURE_LABELS = ("right", "wrong", "none")
RIGHT, WRONG, NONE = OFFER_STRUCTURE_LABELS


def offer_structure_said(card_text: Optional[str], intent: Optional[str], structure: str) -> str:
    """The keyword check on an offer against the rubric: what `card_text` and `intent` say together, each read by
    structure_said, #126's structure check, unchanged, set against `structure`, the member's true structure: `right`
    when they say it, `wrong` when they say the opposite one, and `none` when they say both, in one text or one in each,
    or neither. Nothing is set aside, so "tell them apart from their neighbours", which the rubric words as an `among`
    task, reads as `apart`: a known limit of reading words, not the rubric, and why the structure-aware offer rate's
    decision rule reads the graded labels, not this check (#152, #167)."""
    said = {structure_said(text) for text in (card_text, intent)}
    apart, among = bool(said & {APART, BOTH}), bool(said & {AMONG, BOTH})
    if apart == among:
        return NONE
    return RIGHT if (APART if apart else AMONG) == structure else WRONG
