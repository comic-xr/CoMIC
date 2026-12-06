"""What the moment's prompt and the step's share: the Space description, the Attention History as text, and the
labelled images, the User's view and the Chart Projections, as the model is shown them."""

import base64
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def text(part: str) -> Dict[str, Any]:
    return {"type": "text", "text": part}


def image(label: str, file: Any, session_folder: Path) -> List[Dict[str, Any]]:
    """A capture, labelled, as a data URL, a PNG if its file's name ends in `.png` and a JPEG otherwise, as the Space
    saves its captures; or the label saying there is none, as a capture can fail to save."""
    if file is None:
        return [text(label + ": no capture.")]
    try:
        content = (session_folder / file).read_bytes()
    except OSError:
        return [text(label + ": no capture (" + file + " isn't there).")]
    mime = "image/png" if file.lower().endswith(".png") else "image/jpeg"
    return [text(label + ":"),
            {"type": "image_url",
             "image_url": {"url": "data:" + mime + ";base64," + base64.b64encode(content).decode("ascii")}}]


def number(value: float) -> str:
    return format(value, "g")


def listed_chart(spec: str, space: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The Chart the Space description lists for the Spec file `spec`, or None when it doesn't list one."""
    return next((chart for chart in space["charts"] if chart["spec"] == spec), None)


def tag_or_spec(spec: str, space: Dict[str, Any]) -> str:
    chart = listed_chart(spec, space)
    return spec if chart is None else chart["tag"]


def chart_name(spec: str, space: Dict[str, Any]) -> str:
    chart = listed_chart(spec, space)
    return "`" + spec + "`" if chart is None else chart["tag"] + " `" + spec + "`"


# The channels that place or size a Mark, as against colouring it.
POSITION = ("x", "y", "z", "height", "width", "depth", "size")
MARKS = {"rect": "rectangles"}


def position_fields(chart: Dict[str, Any], identifiers: List[str]) -> List[str]:
    """The fields that place or size the Chart's Marks, each once, in encoding order, leaving out Identifier Fields,
    which tell rows apart rather than describe them."""
    fields: List[str] = []
    for e in chart["encoding"]:
        if e["channel"] in POSITION and e["field"] not in identifiers and e["field"] not in fields:
            fields.append(e["field"])
    return fields


def colour_field(chart: Dict[str, Any], identifiers: List[str]) -> Any:
    return next((e["field"] for e in chart["encoding"] if e["channel"] == "color" and e["field"] not in identifiers),
                None)


def chart_shows(chart: Dict[str, Any], identifiers: List[str]) -> str:
    """The Chart named by what it shows, its Marks and the fields they encode, as the User can name it: never by its
    Spec file or tag, which the User never sees."""
    mark = chart["mark"]
    marks = "the " + (MARKS.get(mark, mark + "s") if mark else "Marks")
    fields = position_fields(chart, identifiers)
    if len(fields) == 1:
        marks += " of " + fields[0]
    elif len(fields) == 2:
        marks += " of " + fields[1] + " against " + fields[0]
    elif fields:
        marks += " of " + ", ".join(fields[:-1]) + " and " + fields[-1]
    colour = colour_field(chart, identifiers)
    return marks + (", coloured by " + colour if colour else "")


def chart_naming_rule(space: Dict[str, Any], faced: str) -> str:
    """The rule for naming Charts in text the User reads, with `faced` the Chart called "this Chart"."""
    example = chart_shows(space["charts"][0], space["identifier_fields"])
    return ('Call the Chart ' + faced + ' "this Chart". Name another Chart by what it shows, from its Marks and '
            'encodings in the Space description, such as "' + example + '". Never name a Chart by its Spec file or '
            'its tag, which the User never sees.')


def space_description(space: Dict[str, Any]) -> str:
    lines = ["Space description",
             "Dataset: " + space["dataset"],
             "Identifier Fields, which tell rows apart rather than describe them: " +
             (", ".join(space["identifier_fields"]) or "none"),
             "Fields the Specs use, with their types: " +
             ", ".join(f["field"] + " (" + ", ".join(f["types"]) + ")" for f in space["fields"])]
    if space.get("analysis_goal"):
        lines.append("Analysis Goal, what a researcher told the User to look for: " + space["analysis_goal"])
    lines.append("Charts, in arc order (a row's index is the same on every Chart):")
    for chart in space["charts"]:
        encoding = ", ".join(e["channel"] + " " + e["field"] + (" (" + e["type"] + ")" if e["type"] else "")
                             for e in chart["encoding"])
        lines.append(chart["tag"] + " `" + chart["spec"] + "`: " + str(chart["marks"]) + " " +
                     (chart["mark"] or "") + " Marks; " + encoding)
    return "\n".join(lines)


def ledger_lines(space: Dict[str, Any]) -> List[str]:
    """One line per Dwell and finished Chart Visit of the Space's Attention History, in the order they ended, so each
    call's ledger begins with the last one's; then the Chart Visit still going on."""
    history = space["attention_history"]
    ended = [(d["end"], 0, dwell_line(d, space)) for d in history["dwells"]]
    ended += [(v["end"], 1, visit_line(v, space)) for v in history["chart_visits"] if v["end"] is not None]
    going_on = [visit_line(v, space) for v in history["chart_visits"] if v["end"] is None]
    return [line for _, _, line in sorted(ended, key=lambda e: (e[0], e[1]))] + going_on


def dwell_line(dwell: Dict[str, Any], space: Dict[str, Any]) -> str:
    row = ", ".join(field + " " + value for field, value in dwell["row"].items())
    line = (dwell["id"] + " Dwell t=" + number(dwell["start"]) + "-" + number(dwell["end"]) + " s (" +
            number(dwell["duration"]) + " s) on " + chart_name(dwell["chart"], space) + ", row " +
            str(dwell["row_index"]) + ": " + row + ". " + dwell["hand"].capitalize() + " hand" +
            (", in " + dwell["chart_visit"] if dwell["chart_visit"] else "") + ". In view: " +
            (", ".join(tag_or_spec(c, space) for c in dwell["charts_in_view"]) or "none") + ".")
    if dwell["charts_moved"]:
        line += " Moved so far: " + ", ".join(tag_or_spec(c, space) for c in dwell["charts_moved"]) + "."
    return line


def skim_position_values(skim: Dict[str, Any], space: Dict[str, Any]) -> List[Tuple[str, str]]:
    """The values a Skim's prompt line shows, as (field, value): those of the fields that place or size its Mark on its
    own Chart (position_fields, the rule that names a Chart by what it shows), in encoding order. Identifier Fields and
    the field only colouring the Marks say nothing about where a Mark stands, and on Iris would give away the species,
    so they are left out (ADR 0005); so is every field when the Space description doesn't list the Skim's Chart."""
    chart = listed_chart(skim["chart"], space)
    if chart is None:
        return []
    return [(field, skim["row"][field]) for field in position_fields(chart, space["identifier_fields"])
            if field in skim["row"]]


def skim_text(skim: Dict[str, Any], space: Dict[str, Any]) -> str:
    """A Skim: its row and Chart, the values that place or size its Mark there, and how often and how long it was
    shown."""
    values = ", ".join(field + " " + value for field, value in skim_position_values(skim, space))
    return ("row " + str(skim["row_index"]) + " on " + tag_or_spec(skim["chart"], space) + " (" +
            (values + "; " if values else "") + str(skim["hovers"]) +
            (" hover, " if skim["hovers"] == 1 else " hovers, ") + number(skim["seconds"]) + " s)")


def visit_line(visit: Dict[str, Any], space: Dict[str, Any]) -> str:
    """A Chart Visit, finished or still going on, with where the User looked at its Chart from and the rows they
    skimmed, so far for one going on."""
    chart = chart_name(visit["chart"], space)
    if visit["end"] is None:
        line = visit["id"] + " Chart Visit from t=" + number(visit["start"]) + " s facing " + chart + ", going on."
    else:
        line = (visit["id"] + " Chart Visit t=" + number(visit["start"]) + "-" + number(visit["end"]) + " s (" +
                number(visit["duration"]) + " s) facing " + chart + ". Dwells: " +
                (", ".join(visit["dwells"]) or "none") + ".")
    view = visit["viewpoint"]
    if view:
        line += (" Seen from azimuth " + number(view["azimuth_min"]) + " to " + number(view["azimuth_max"]) +
                 " degrees (mean " + number(view["azimuth_mean"]) + "), elevation " + number(view["elevation_mean"]) +
                 ", " + number(view["distance_mean"]) + " m away, nearest its " + view["nearest_view"] + " (" +
                 number(view["nearest_view_angle"]) + " degrees off).")
    if visit["skims"]:
        line += " Skimmed: " + "; ".join(skim_text(s, space) for s in visit["skims"]) + "."
    return line


def at_moment(at: str, now: bool = True) -> str:
    """What opens a line about `at`, a Help-Needed Moment: now, or earlier."""
    return ("Now, at " if now else "At ") + at + ": "


def view_label(at: str, view: Dict[str, Any], now: bool = True) -> str:
    """The label of the capture of the User's view at `at`, a Help-Needed Moment: now, or earlier."""
    return at_moment(at, now) + "the User's view. " + view_text(view)


def view_text(view: Dict[str, Any]) -> str:
    """What the User had in view, faced and had under the ray, saying nothing of a capture."""
    rows = "; ".join("row " + str(r["row_index"]) + (" on " + r["chart"] if r["chart"] else "") + ": " +
                     ", ".join(field + " " + value for field, value in r["row"].items())
                     for r in view["rows_under_ray"])
    return ("In view: " + (", ".join(view["charts_in_view"]) or "none") + ". Facing: " +
            (view["faced_chart"] or "no Chart") + ". Under the ray: " + (rows or "nothing"))
