"""What the numbers in an Offer Card's text may be: a row read, a value skimmed (one a Skim's line in the prompt shows,
picked by skim_position_values), or a count or time in the Attention History or its totals. A record's own numbers
stand exactly as written; times (durations, time since a record, summed Dwell time) may also be stated in whole seconds
or whole minutes. A row Finding's numbers not marked as approximate trace the same way, restricted to the rows it
cites."""

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List

from .card_text import Number, numbers, same, states_time
from .prompt import skim_position_values


def round6(value: float) -> float:
    """To six decimal places as C#'s Math.Round(value, 6) does it: scaled, rounded half to even, scaled back."""
    return round(value * 1e6) / 1e6


@dataclass
class Traceable:
    # Numbers an offer may state exactly.
    exact: List[float] = field(default_factory=list)
    # Times, in seconds, an offer may state exactly, in whole seconds or in whole minutes.
    times: List[float] = field(default_factory=list)


def numbers_in(value: Any) -> Iterable[float]:
    """Every number in a record, however deep, and every row value that is one."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        yield float(value)
    elif isinstance(value, str):
        try:
            yield float(value)
        except ValueError:
            pass
    elif isinstance(value, dict):
        for item in value.values():
            yield from numbers_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from numbers_in(item)


def traceable_in_offer(card: Dict[str, Any], request: Dict[str, Any]) -> Traceable:
    """The numbers an offer at this moment's request may state, whatever it cites, and the counts of the whole session,
    as its history holds only the latest. Times on the session's clock aren't among them: they say nothing to the
    User."""
    space = request["space"]
    moment = request["moment"]
    now = moment["session_time"]
    history = space["attention_history"]
    dwells = history["dwells"]
    visits = history["chart_visits"]
    totals = request["attention_totals"]
    trace = Traceable()

    # Rows read, and how long each record took or how long ago it was.
    for dwell in dwells:
        trace.exact += [dwell["row_index"], *numbers_in(dwell["row"])]
    for under_ray in space["view"]["rows_under_ray"]:
        trace.exact += [under_ray["row_index"], *numbers_in(under_ray["row"])]
    if moment["row_index"] is not None:
        trace.exact.append(moment["row_index"])
    for record in dwells + visits:
        trace.times.append(round6(now - record["start"]))
        if record["end"] is not None:
            trace.times += [record["duration"], round6(now - record["end"])]
    for visit in visits:
        trace.exact += [len(visit.get("dwells", [])), len(visit.get("skims") or [])]
        for skim in visit.get("skims") or []:
            trace.exact += [skim["hovers"], *numbers_in(dict(skim_position_values(skim, space)))]
            trace.times.append(skim["seconds"])

    # What the moment itself was: how long the pause, or how long since the last time.
    trace.times.append(round6(now - moment["since"]))

    # Counts over the whole session, and over each Chart: its Marks, and how often the User came back to it.
    trace.exact += [totals["dwells"], totals["chart_visits"], totals["seen_rows"]]
    trace.exact.append(sum(1 for chart in totals["charts"] if chart["chart_visits"] > 0))
    trace.times.append(round6(sum(chart["dwell_seconds"] for chart in totals["charts"])))
    for chart in totals["charts"]:
        trace.exact += [chart["chart_visits"], chart["dwells"], chart["rows"], max(chart["chart_visits"] - 1, 0)]
        trace.times.append(chart["dwell_seconds"])
    trace.exact += [chart["marks"] for chart in space["charts"]]

    # Counted over what it cites: how many Dwells and Visits, how many distinct rows, how long in all.
    cited = traceable_in_cited(card["cited_ids"], request)
    trace.exact += cited.exact + [sum(1 for v in visits if v["id"] in card["cited_ids"])]
    trace.times += cited.times
    return trace


def traceable_in_cited(cited_ids: List[str], request: Dict[str, Any]) -> Traceable:
    """The numbers the rows of the cited Dwells give: each one's index and every number in it; how many Dwells and
    distinct rows it cites; and how long they took in all."""
    cited_dwells = [d for d in request["space"]["attention_history"]["dwells"] if d["id"] in cited_ids]
    trace = Traceable()
    for dwell in cited_dwells:
        trace.exact += [dwell["row_index"], *numbers_in(dwell["row"])]
    trace.exact += [len(cited_dwells), len({d["row_index"] for d in cited_dwells})]
    trace.times.append(round6(sum(d["duration"] for d in cited_dwells)))
    return trace


def untraced(text: str, request: Dict[str, Any], trace: Traceable) -> List[Number]:
    """Each number in `text` that traces to nothing in `trace`. A number with a unit of time must be a time, and any
    other must be one of its exact numbers, so a count of 150 Marks doesn't let an offer say "150 s"."""
    specs = [c["spec"] for c in request["space"]["charts"]]
    return [n for n in numbers(text, specs) if not (
        any(states_time(n, seconds) for seconds in trace.times) if n.seconds or n.minutes
        else any(same(n.value, value) for value in trace.exact))]


def untraced_numbers_in_offer(card: Dict[str, Any], request: Dict[str, Any]) -> List[Number]:
    """Each number in the offer's text that traces to no row read, value skimmed or attention count."""
    return untraced(card["card_text"], request, traceable_in_offer(card, request))


def untraced_numbers_in_finding(finding: Dict[str, Any], request: Dict[str, Any]) -> List[Number]:
    """Each number in the Finding's title and label, not marked as approximate, that isn't a value of the rows it
    cites and doesn't follow from them, as the offer numbers check traces them, restricted to the cited rows."""
    trace = traceable_in_cited(finding["cited_ids"], request)
    return [n for part in (finding["title"], finding["label"]) for n in untraced(part, request, trace)
            if not n.approximate]
