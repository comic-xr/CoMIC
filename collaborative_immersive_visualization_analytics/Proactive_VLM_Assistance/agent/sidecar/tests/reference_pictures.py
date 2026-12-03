"""The offer eval's reference pictures (#106): for each cluster case, its front Chart Projection with the Reference
Region's Marks as bright as drawn and the rest faded, so the researcher can see which Marks the case is about; and for
each minimal pair's member, the same with the Marks its sweep went over bright, so the researcher sees at a glance
whether they stand apart from the rest or among them (#132). They're
drawn offline, from the case's saved Marks, with the standard library, as the pointing test's annotated images are, and
written with the eval's results. They're for the researcher only: never sent to the model, never scored (ADR 0005).

The model gets the front Chart Projection as a JPEG, which the standard library can't read, so the case writer also
saves it, decoded, as a PNG beside the case (FRONT_PNG), which the request never names; the Marks' rectangles are in
its pixels, as in the JPEG's."""

import json
import math
import shutil
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from .pointing_eval import Box
from .pointing_images import Canvas, read_png, write_png

# How far a pixel outside the Reference Region is faded towards white, from 0, as drawn, to 1, white.
FADE = 0.75
FADED = bytes(round(value + (255 - value) * FADE) for value in range(256))

# A case's front Chart Projection as a PNG, beside its `marks.json`, the faced Chart's Marks, as the case writer saves
# them.
FRONT_PNG = "front-projection.png"
MARKS = "marks.json"
# The folder of the eval's results the pictures go in, one per cluster case and minimal pair's member, named by the
# case.
PICTURES = "reference-regions"


def reference_picture(projection: Canvas, rects: Sequence[Box]) -> Canvas:
    """`projection` faded but within `rects`, the rectangles the Reference Region's Marks cover in it, in pixels from
    its top-left; every pixel a rectangle touches, even in part, keeps its colour."""
    picture = Canvas(projection.width, projection.height, bytearray(bytes(projection.pixels).translate(FADED)))
    for rect in rects:
        left, right = max(0, math.floor(rect.left)), min(projection.width, math.ceil(rect.right))
        top, bottom = max(0, math.floor(rect.top)), min(projection.height, math.ceil(rect.bottom))
        for y in range(top, bottom):
            start, end = (y * projection.width + left) * 3, (y * projection.width + right) * 3
            if start < end:
                picture.pixels[start:end] = projection.pixels[start:end]
    return picture


def case_reference_picture(case_folder: Path) -> Optional[Canvas]:
    """The reference picture of the case in `case_folder`, from its `case.json`'s Reference Region, the rows it holds,
    or, for a minimal pair's member, the rows its sweep went over (#132), the rectangles those rows' Marks cover in its
    `marks.json`, and its front Chart Projection as a PNG; None for a case with neither."""
    about: Dict[str, Any] = json.loads((case_folder / "case.json").read_text(encoding="utf-8"))
    region = about.get("reference_region")
    if region is None and about.get("swept_rows") is None:
        return None
    saved = json.loads((case_folder / (region["marks"] if region else MARKS)).read_text(encoding="utf-8"))
    projection = read_png(case_folder / FRONT_PNG)
    if (projection.width, projection.height) != (saved["width"], saved["height"]):
        raise ValueError(str(case_folder / FRONT_PNG) + " isn't the size of the projection its Marks are in.")
    rows = set(region["rows"] if region else about["swept_rows"])
    return reference_picture(projection, [Box(*mark["rect"]) for mark in saved["marks"] if mark["row"] in rows])


def write_reference_pictures(folder: Path, cases: Sequence[Any]) -> Dict[str, Path]:
    """Writes `<folder>/reference-regions/<case>.png` for each of `cases` with a Reference Region, and each minimal
    pair's member, replacing what was there, and gives each picture's path by its case's name."""
    pictures = folder / PICTURES
    if pictures.exists():
        shutil.rmtree(pictures)
    written = {}
    for case in cases:
        picture = case_reference_picture(case.folder) if case.folder is not None else None
        if picture is not None:
            written[case.name] = pictures / (case.name + ".png")
            write_png(written[case.name], picture)
    return written
