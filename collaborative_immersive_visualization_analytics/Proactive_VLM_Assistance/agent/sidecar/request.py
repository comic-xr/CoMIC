"""What every request's form shares: the Space as the agent knows it, in a moment's request and in each step's (README,
"Under `proactive`"). Every object forbids properties it doesn't list, so a change to the form on the C# side fails the
golden tests here too."""

import math
import struct
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import ValidationError

from .strict import Strict


def as_float32(value: float) -> float:
    return struct.unpack("f", struct.pack("f", value))[0]


def as_written(value: str) -> str:
    """A row value as its CSV writes it. DxR reads a CSV's numbers as float32 and writes them back with the float's
    noise, 3.8 as 3.79999995231628, so a value of more than 7 significant digits with a decimal point becomes the
    shortest decimal that reads back as the same float32. Anything else stands as it came."""
    try:
        number = float(value)
    except ValueError:
        return value
    if "." not in value or not math.isfinite(number) or len(value.lstrip("-0.").replace(".", "")) <= 7:
        return value
    for digits in range(1, 10):
        shortest = f"{number:.{digits}g}"
        if as_float32(float(shortest)) == as_float32(number):
            return shortest
    return value


def rows_as_written(body: Any) -> Any:
    """The request with every row's values as their CSV writes them (`as_written`), so the model reads and the checks
    trace the values the CSV holds."""
    if isinstance(body, dict):
        return {key: ({field: as_written(v) if isinstance(v, str) else v for field, v in value.items()}
                      if key == "row" and isinstance(value, dict) else rows_as_written(value))
                for key, value in body.items()}
    if isinstance(body, list):
        return [rows_as_written(item) for item in body]
    return body


def form_error(error: ValidationError, what: str = "the request", form: str = "the request's form") -> str:
    """Why `what`, a request or the model's answer, isn't in its form, as one sentence: its first problem, by where it
    is."""
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or what
    more = error.error_count() - 1
    return what[0].upper() + what[1:] + " isn't in " + form + ": " + where + ": " + first["msg"] + (
        " (and " + str(more) + " more)." if more else ".")


class FieldTypes(Strict):
    field: str
    types: List[str]


class Encoded(Strict):
    channel: str
    field: str
    type: Optional[str]


class ChartDescription(Strict):
    tag: str
    spec: str
    mark: Optional[str]
    marks: int
    encoding: List[Encoded]


class RowUnderRay(Strict):
    chart: Optional[str]
    row_index: int
    row: Dict[str, str]


class View(Strict):
    charts_in_view: List[str]
    faced_chart: Optional[str]
    rows_under_ray: List[RowUnderRay]


class Dwell(Strict):
    type: Literal["dwell"]
    id: str
    start: float
    end: float
    duration: float
    hand: str
    chart: str
    row_index: int
    row: Dict[str, str]
    chart_visit: Optional[str]
    charts_in_view: List[str]
    charts_moved: List[str]
    filters: Dict[str, object]


class Viewpoint(Strict):
    azimuth_min: float
    azimuth_max: float
    azimuth_mean: float
    elevation_mean: float
    distance_mean: float
    nearest_view: Literal["front", "side", "top"]
    nearest_view_angle: float


class Skim(Strict):
    chart: str
    row_index: int
    row: Dict[str, str]
    hovers: int
    seconds: float


class ChartVisit(Strict):
    """A Chart Visit that has ended, as attention.jsonl has it."""

    type: Literal["chart_visit"]
    id: str
    chart: str
    start: float
    end: float
    duration: float
    dwells: List[str]
    capture: Optional[str]
    viewpoint: Optional[Viewpoint]
    skims: List[Skim]


class ChartVisitStarted(Strict):
    """A Chart Visit that has started but isn't written yet: no end, nor anything known only at its end, but its
    viewpoint and skims so far."""

    type: Literal["chart_visit"]
    id: str
    chart: str
    start: float
    end: None
    viewpoint: Optional[Viewpoint]
    skims: List[Skim]


class AttentionHistory(Strict):
    dwells: List[Dwell]
    chart_visits: List[Union[ChartVisit, ChartVisitStarted]]


class Space(Strict):
    dataset: str
    fields: List[FieldTypes]
    identifier_fields: List[str]
    # Null when the Dataset states none.
    analysis_goal: Optional[str]
    charts: List[ChartDescription]
    view: View
    attention_history: AttentionHistory
