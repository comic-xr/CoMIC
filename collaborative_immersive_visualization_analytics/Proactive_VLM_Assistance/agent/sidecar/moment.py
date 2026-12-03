"""The form of a Help-Needed Moment's request, as Unity posts it under `proactive` (README, "Under `proactive`"). Every
object forbids properties it doesn't list, so a change to the form on the C# side fails the golden tests here too."""

from typing import List, Literal, Optional, Union

from .request import Space
from .strict import Strict


class MomentRef(Strict):
    id: str
    kind: Literal["pause", "returned_to_chart", "reread_row"]
    session_time: float
    utc: str
    chart: Optional[str]
    row_index: Optional[int]
    since: float
    sustained: Optional[Literal["hover", "grab"]]
    record: Optional[str]
    earlier_record: Optional[str]


class ChartTotals(Strict):
    """What the User has done on one Chart in the whole session."""

    chart: str
    chart_visits: int
    dwells: int
    rows: int
    dwell_seconds: float


class AttentionTotals(Strict):
    """The whole Attention History in numbers, as `space.attention_history` holds only the latest of it."""

    dwells: int
    chart_visits: int
    seen_rows: int
    charts: List[ChartTotals]


class PreviousCard(Strict):
    """A Card already shown, at the moment it answered."""

    moment: str
    session_time: float
    card_text: str


class ChartProjection(Strict):
    """A flat view of one Chart, along one of its own axes, in the session folder."""

    chart: str
    side: Literal["front", "side", "top"]
    file: str


class RecentViewCapture(Strict):
    """The View Capture of an earlier Chart Visit, by its Chart's tag and the Visit's ID, in the session folder."""

    chart: str
    chart_visit: str
    file: str


class AttentionPicture(Strict):
    """The faced Chart's Attention Picture, by the Chart's tag, in the session folder: its front Chart Projection with
    the Marks the User's tooltip showed in the current Chart Visit drawn in red and every other Mark as drawn, or,
    when it doesn't `highlights`, the plain front Chart Projection, nothing drawn in red, labelled as that."""

    chart: str
    file: str
    highlights: bool


class MomentCaptures(Strict):
    view: Optional[str]
    # The faced Chart's front then its side.
    projections: List[ChartProjection]
    # Images of other Charts, and of earlier Chart Visits, which only some image sets show the model. The Space
    # sends none; the offer eval's cases may.
    recent: List[Union[ChartProjection, RecentViewCapture]] = []
    # Shown only under image set H. The Space never sends one; the offer eval draws it and adds it.
    attention_picture: Optional[AttentionPicture] = None


class MomentRequest(Strict):
    moment: MomentRef
    space: Space
    attention_totals: AttentionTotals
    previous_cards: List[PreviousCard]
    captures: MomentCaptures
    # The Mark structure: whether the Marks the User's tooltip showed on the faced Chart in the current Chart Visit
    # stand apart from its other Marks or among them, shown to the model as the Structure Fact. The Space never sends
    # it; the offer eval's oracle arms add it (#141). Null or left out, the moment is answered as before.
    mark_structure: Optional[Literal["apart", "among"]] = None
