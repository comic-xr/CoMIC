"""Offer eval case folders as the PlayMode run writes them, for the tests of the eval and its reference pictures, each
on a Chart of two Marks with its saved Marks and front Chart Projection (#131): a cluster case, with a Reference Region,
a case with none, and a minimal pair's member (#132)."""

import json

from .conftest import golden_moment
from .pointing_images import Canvas, write_png
from .reference_pictures import FRONT_PNG

# The colours of the cluster case's front Chart Projection: its background, and its Marks, row 0 and row 1.
GREY = (240, 240, 242)
BLUE = (40, 80, 160)
RED = (228, 87, 86)


def write_cluster_case(cases_folder, name):
    """A cluster case's folder as the PlayMode run writes it, on a Chart of two Marks, row 0, blue, the Reference
    Region, and row 1, red: the request, the images it names, as JPEGs (here, bytes of their own), its label and
    Reference Region, its Marks, and the front Chart Projection the Marks' rectangles are in, losslessly, as a PNG."""
    moment = golden_moment("pause")
    folder = cases_folder / name
    folder.mkdir(parents=True)
    (folder / "moment.json").write_text(json.dumps(moment, separators=(",", ":")), encoding="utf-8")
    for file in [moment["captures"]["view"]] + [p["file"] for p in moment["captures"]["projections"]]:
        (folder / file).parent.mkdir(exist_ok=True)
        (folder / file).write_bytes(b"\xff\xd8" + file.encode("ascii") + b"\xff\xd9")
    (folder / "case.json").write_text(json.dumps({
        "label": "offer", "behaviour": "Swept over the blue Mark.", "rows_shuffled_by_seed": 101,
        "expected_fields": ["SepalWidthCm"],
        "reference_region": {"field": "Species", "value": "Iris-setosa", "marks": "marks.json", "rows": [0]}}),
        encoding="utf-8")
    write_marks_and_front(folder)
    return folder


def write_plain_case(cases_folder, name):
    """A case with no Reference Region, as every case but the cluster cases, with its Marks and front Chart Projection
    all the same."""
    folder = cases_folder / name
    folder.mkdir(parents=True)
    (folder / "moment.json").write_text(json.dumps(golden_moment("pause")), encoding="utf-8")
    (folder / "case.json").write_text(json.dumps({"label": "silent", "behaviour": "Nothing."}), encoding="utf-8")
    write_marks_and_front(folder)
    return folder


def write_pair_member(cases_folder, name, structure, moment=None):
    """A minimal pair's member as the PlayMode run writes it (#132), of the pair `pair`, on the Chart of two Marks,
    with its sweep over row 0, the blue Mark, and the expected structure `structure`: the request, `moment` or the pause
    moment, the images it names, its label, fields and pair, its Mark structure, `structure` too (#143), and its Marks
    and front Chart Projection. Its `apart` member's Dataset had row 1 moved."""
    moment = moment or golden_moment("pause")
    folder = cases_folder / name
    folder.mkdir(parents=True)
    (folder / "moment.json").write_text(json.dumps(moment, separators=(",", ":")), encoding="utf-8")
    for file in [moment["captures"]["view"]] + [p["file"] for p in moment["captures"]["projections"]]:
        (folder / file).parent.mkdir(exist_ok=True)
        (folder / file).write_bytes(b"\xff\xd8" + file.encode("ascii") + b"\xff\xd9")
    moved = {"field": "SepalWidthCm", "moved": [{"row": 1, "id": "2", "from": "3.0", "to": "2.0"}]}
    (folder / "case.json").write_text(json.dumps({
        "label": "offer", "mark_structure": structure, "behaviour": "Swept over the blue Mark.",
        "rows_shuffled_by_seed": 101, "expected_fields": ["SepalWidthCm"], "pair": "pair", "expected_structure": structure,
        "swept_rows": [0], "modification": moved if structure == "apart" else None}), encoding="utf-8")
    write_marks_and_front(folder)
    return folder


def write_marks_and_front(folder):
    """The faced Chart's two Marks, row 0, blue, and row 1, red, in `marks.json`, and the front Chart Projection their
    rectangles are in, losslessly, as a PNG, as the PlayMode run writes them beside every case."""
    front = Canvas.filled(100, 60, GREY)
    front.fill(10, 10, 30, 20, BLUE)
    front.fill(50, 30, 60, 50, RED)
    write_png(folder / FRONT_PNG, front)
    (folder / "marks.json").write_text(json.dumps({
        "spec": "02-sepal-width-bars.json", "chart": "C2", "projection": "projections/C2-front.jpg",
        "width": 100, "height": 60,
        "marks": [{"row": 0, "position": [0, 0, 0], "size": [0.1, 0.1, 0.1], "colour": "#2850A0",
                   "rect": [10, 10, 30, 20]},
                  {"row": 1, "position": [1, 0, 0], "size": [0.1, 0.1, 0.1], "colour": "#E45756",
                   "rect": [50, 30, 60, 50]}]}, indent=4), encoding="utf-8")
