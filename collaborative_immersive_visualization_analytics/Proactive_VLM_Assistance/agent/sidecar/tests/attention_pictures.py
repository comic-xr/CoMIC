"""The offer eval's Attention Pictures (#130), for arms H and H0: the faced Chart's front Chart Projection with the
Marks of exactly the rows the moment's request shows the User's tooltip showed on that Chart in the current Chart Visit,
its Skims and Dwells, drawn in red, and every other Mark as drawn, under H; under H0, the plain front Chart Projection,
which the request says highlights nothing, so it's labelled as that. They're drawn offline, from the case's saved Marks
and its front Chart Projection as a PNG, into the session folder the case is copied into, and the posted request names
the picture; the sidecar never reads the Marks (ADR 0005). Only the request chooses what's red, so the Reference Region
can't reach what the model sees.

Until #137's pilot, H brightened those Marks and faded the rest towards white, as the reference pictures do. Asked of
the minimal pairs' pictures alone, the model called almost every member's Marks among the rest under that highlight,
and told the members apart with the Marks drawn in red on the Chart as drawn, so H draws them in red (#126)."""

import copy
import json
import math
from pathlib import Path
from typing import Any, Dict, Sequence, Set

from .pointing_eval import Box
from .pointing_images import Canvas, read_png, write_png
from .reference_pictures import FRONT_PNG, MARKS

# The Attention Picture's file in the session folder, as the request names it.
ATTENTION_PICTURE = "attention/front.png"
# The colour the Attention Picture draws the attended Marks in, as the probes on #126 did.
HIGHLIGHT = (220, 20, 20)
# How far, in any channel, a pixel may be from the background's colour and still be background: the front Chart
# Projection is a JPEG decoded, so its background varies by a few levels around one colour.
BACKGROUND_TOLERANCE = 12


def in_red(projection: Canvas, rects: Sequence[Box]) -> Canvas:
    """`projection` with every pixel within `rects`, the rectangles the attended Marks cover in it, in pixels from its
    top-left, drawn in HIGHLIGHT, but for the background's: a pixel within BACKGROUND_TOLERANCE of the colour of the
    projection's top-left corner, which no Mark covers, keeps it, so each Mark keeps its shape. Every pixel a rectangle
    touches, even in part, counts as within it; every other pixel is as drawn."""
    picture = Canvas(projection.width, projection.height, bytearray(projection.pixels))
    background = projection.at(0, 0)
    for rect in rects:
        for y in range(max(0, math.floor(rect.top)), min(projection.height, math.ceil(rect.bottom))):
            for x in range(max(0, math.floor(rect.left)), min(projection.width, math.ceil(rect.right))):
                if max(abs(a - b) for a, b in zip(projection.at(x, y), background)) > BACKGROUND_TOLERANCE:
                    start = (y * projection.width + x) * 3
                    picture.pixels[start:start + 3] = bytes(HIGHLIGHT)
    return picture


def attended_rows(request: Dict[str, Any]) -> Set[int]:
    """The rows the request names as Skims or Dwells on the faced Chart in the current Chart Visit, the one not yet
    ended; none when the User faces no Chart or no Chart Visit is under way."""
    space = request["space"]
    faced = next((chart["spec"] for chart in space["charts"] if chart["tag"] == space["view"]["faced_chart"]), None)
    history = space["attention_history"]
    current = next((visit for visit in history["chart_visits"] if visit["end"] is None), None)
    if faced is None or current is None:
        return set()
    skims = {skim["row_index"] for skim in current["skims"] if skim["chart"] == faced}
    dwells = {dwell["row_index"] for dwell in history["dwells"]
              if dwell["chart"] == faced and dwell["chart_visit"] == current["id"]}
    return skims | dwells


def with_attention_picture(request: Dict[str, Any], folder: Path, highlight: bool) -> Dict[str, Any]:
    """A copy of `request` naming the Attention Picture, drawn into the session folder `folder` from the Marks and the
    front Chart Projection PNG the case holds there: with `highlight`, the Marks of `attended_rows` drawn in red
    (in_red) and the rest as drawn; without, the front Chart Projection as it is, nothing drawn in red. The request
    says which (`highlights`), so the sidecar labels the picture as what it is. A case with no Marks saved gives the
    request as it is, so the picture is labelled missing."""
    if not (folder / MARKS).is_file():
        return request
    saved = json.loads((folder / MARKS).read_text(encoding="utf-8"))
    if saved["chart"] != request["space"]["view"]["faced_chart"]:
        raise ValueError(str(folder / MARKS) + " holds the Marks of " + saved["chart"] + ", not of the faced Chart.")
    projection = read_png(folder / FRONT_PNG)
    if (projection.width, projection.height) != (saved["width"], saved["height"]):
        raise ValueError(str(folder / FRONT_PNG) + " isn't the size of the projection its Marks are in.")
    if highlight:
        rows = attended_rows(request)
        projection = in_red(projection, [Box(*mark["rect"]) for mark in saved["marks"] if mark["row"] in rows])
    write_png(folder / ATTENTION_PICTURE, projection)
    request = copy.deepcopy(request)
    request["captures"]["attention_picture"] = {"chart": saved["chart"], "file": ATTENTION_PICTURE,
                                                "highlights": highlight}
    return request
