"""The pointing test's eval (#78): whether the model can point at a named area of a Chart, with no person drawing or
reviewing boxes. A PlayMode run (`PointingCaseTests`) opens the Iris Space, takes a capture from near each Chart's front
and writes each Chart's crop, with its Marks as they stand in the Space and fall in the crop. Here each Chart's rule
computes the right answer from those Marks, and the model, which gets only the crop and the question and never the Marks
(ADR 0005), is asked for a box, which is scored against it.

Our rules define the right answer, so their settings could favour or penalise the model. They are fixed here before any
model output is seen, and aren't to be tuned to what it answers."""

import base64
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from sidecar.model import ModelSettings, Reply, complete, unreachable

from .pointing_images import write_images
from .eval_report import percent, share_of_samples

# ---- The settings: fixed before any model output is seen ----

# A box is good when it overlaps the reference box by at least this much.
GOOD_IOU = 0.5
# The samples of each crop, with the Analysis Goal and as many again without.
SAMPLES = 10
# The scatter's rule: the fewest Marks a cluster has, so that a lone outlier far from the rest isn't one.
MIN_CLUSTER_MARKS = 10
# The heatmap's rule: a cell is dark when its rows are at least this share of the highest count of rows in a cell. In
# Iris the highest count is 4: a share of 0.25 keeps every cell there is, and 0.75 only six cells, none of them
# touching, so no group; 0.5 keeps 27 of 116 cells.
DARK_SHARE = 0.5
# What the model answers in: from 0 to this across and down the crop, whatever its size in pixels.
BOX_SCALE = 1000

ANSWER_FORM = ("Answer with one JSON object: {\"box\": [x_min, y_min, x_max, y_max]}, with each coordinate from 0 to " +
               str(BOX_SCALE) + " across or down the image, (0, 0) being its top-left corner and (" + str(BOX_SCALE) +
               ", " + str(BOX_SCALE) + ") its bottom-right. If you can't place a box, answer {\"box\": null}.")

RESPONSE_FORMAT = {"type": "json_schema", "json_schema": {"name": "box", "strict": True, "schema": {
    "type": "object",
    # The form leaves the range open, so that a box outside the crop can be answered, and counted as a miss.
    "properties": {"box": {"anyOf": [{"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
                                     {"type": "null"}]}},
    "required": ["box"],
    "additionalProperties": False}}}

# The Iris Specs the rules are for.
SCATTER = "01-petals-sepals-3d.json"
BARS = "02-sepal-width-bars.json"
HEATMAP = "03-sepal-density-heatmap.json"

REPO = Path(__file__).resolve().parents[3]
# Where the PlayMode run writes the cases, and the live run its report beside them. Recordings aren't in git.
CASES_FOLDER = REPO / "Recordings" / "pointing-test"
IRIS_SETTINGS = REPO / "Assets" / "StreamingAssets" / "DxRSpecs" / "Iris" / "_settings.json"

HOW_TO_RUN = ("The pointing test calls the model server, so runs only when asked: write its cases with the PlayMode "
              "category PointingTest, start the model server (README, \"The model server\"), then, from the repo root, "
              "POINTING_EVAL=1 agent/.venv/Scripts/python -m pytest agent/sidecar/tests/test_pointing_eval.py -k live "
              "-s")

Point = Tuple[float, float, float]


@dataclass(frozen=True)
class Box:
    """A rectangle in a crop, in pixels right and down from its top-left corner."""

    left: float
    top: float
    right: float
    bottom: float

    @property
    def area(self) -> float:
        return (self.right - self.left) * (self.bottom - self.top)

    def iou(self, other: "Box") -> float:
        """The area the two boxes share, over the area they cover together: 1 when equal, 0 when apart."""
        width = min(self.right, other.right) - max(self.left, other.left)
        height = min(self.bottom, other.bottom) - max(self.top, other.top)
        if width <= 0 or height <= 0:
            return 0
        shared = width * height
        return shared / (self.area + other.area - shared)


@dataclass(frozen=True)
class Mark:
    """A Mark as it stands: its row, its middle and size in its Chart's own frame, in metres, the colour it's drawn in,
    and the rectangle it covers in the crop. The Space knows it; the model never gets it."""

    row: int
    position: Point
    size: Point
    colour: str
    rect: Box


# ---- The rules for the reference boxes ----


def separated_cluster(marks: Sequence[Mark]) -> List[Mark]:
    """The scatter: the cluster most clearly separated from the others, found from the Marks' positions alone, by
    single-linkage clustering. Links every Mark to its nearest by a minimum spanning tree, then cuts the tree's longest
    link that leaves at least `MIN_CLUSTER_MARKS` on both sides; the cluster is the smaller side."""
    links = spanning_tree([m.position for m in marks])
    for link in sorted(links, key=lambda l: l[0], reverse=True):
        side = one_side(len(marks), links, link)
        other = len(marks) - len(side)
        if min(len(side), other) >= MIN_CLUSTER_MARKS:
            chosen = side if len(side) <= other else set(range(len(marks))) - side
            return [m for i, m in enumerate(marks) if i in chosen]
    raise ValueError("No gap leaves at least " + str(MIN_CLUSTER_MARKS) + " of the " + str(len(marks)) +
                     " Marks on both sides.")


def spanning_tree(points: Sequence[Point]) -> List[Tuple[float, int, int]]:
    """The minimum spanning tree of the points, by Prim's algorithm, as each link's squared length and two ends."""
    def squared(a: Point, b: Point) -> float:
        return sum((x - y) ** 2 for x, y in zip(a, b))

    # For each point not in the tree yet, its nearest in the tree, as (squared distance, that point).
    nearest = {i: (squared(points[0], points[i]), 0) for i in range(1, len(points))}
    links = []
    while nearest:
        joined = min(nearest, key=lambda i: nearest[i][0])
        distance, to = nearest.pop(joined)
        links.append((distance, to, joined))
        for i, (best, _) in nearest.items():
            d = squared(points[joined], points[i])
            if d < best:
                nearest[i] = (d, joined)
    return links


def one_side(count: int, links: List[Tuple[float, int, int]], cut: Tuple[float, int, int]) -> set:
    """The points still joined to the cut link's first end once it is cut."""
    neighbours: Dict[int, List[int]] = {i: [] for i in range(count)}
    for link in links:
        if link is not cut:
            neighbours[link[1]].append(link[2])
            neighbours[link[2]].append(link[1])
    return connected(cut[1], neighbours)


def connected(start: Any, neighbours: Dict[Any, List[Any]]) -> set:
    """Everything reachable from `start`."""
    seen = {start}
    waiting = [start]
    while waiting:
        for next_one in neighbours[waiting.pop()]:
            if next_one not in seen:
                seen.add(next_one)
                waiting.append(next_one)
    return seen


def tallest_colour(marks: Sequence[Mark]) -> List[Mark]:
    """The bars: those of the colour whose bars are tallest on average, by their height in the Chart's own frame. The
    colour is the one the Mark is drawn in, as the model sees it, not read from the Dataset."""
    heights: Dict[str, List[float]] = {}
    for m in marks:
        heights.setdefault(m.colour, []).append(m.size[1])
    tallest = max(heights, key=lambda colour: sum(heights[colour]) / len(heights[colour]))
    return [m for m in marks if m.colour == tallest]


def darkest_group(marks: Sequence[Mark]) -> List[Mark]:
    """The heatmap: its cells overlap translucent Marks, so a cell is darker the more rows it holds. The Marks of the
    largest connected group of cells at or above `DARK_SHARE` of the highest count of rows in a cell, by cells, then by
    rows. A cell is a place on the Chart's x and y axes, known from the Marks' positions, rounded to the millimetre;
    cells connect through a shared edge, next to each other among the bands that hold a Mark, as an ordinal axis has no
    band for a value no row holds."""
    def rounded(value: float) -> float:
        return round(value, 3)

    columns = {x: i for i, x in enumerate(sorted({rounded(m.position[0]) for m in marks}))}
    rows = {y: i for i, y in enumerate(sorted({rounded(m.position[1]) for m in marks}))}

    def cell_of(m: Mark) -> Tuple[int, int]:
        return columns[rounded(m.position[0])], rows[rounded(m.position[1])]

    counts = Counter(cell_of(m) for m in marks)
    dark = {cell for cell, count in counts.items() if count >= DARK_SHARE * max(counts.values())}
    neighbours = {cell: [(cell[0] + dx, cell[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                         if (cell[0] + dx, cell[1] + dy) in dark] for cell in dark}
    groups = {frozenset(connected(cell, neighbours)) for cell in dark}
    # The sorted cells last, so that a tie always falls the same way.
    largest = max(groups, key=lambda g: (len(g), sum(counts[cell] for cell in g), [(-c, -r) for c, r in sorted(g)]))
    return [m for m in marks if cell_of(m) in largest]


def bounds(marks: Sequence[Mark]) -> Box:
    """The box around the rectangles the Marks cover."""
    return Box(min(m.rect.left for m in marks), min(m.rect.top for m in marks), max(m.rect.right for m in marks),
               max(m.rect.bottom for m in marks))


@dataclass(frozen=True)
class Rule:
    """A Chart's question to the model, whose answer can be computed; the Marks that answer it; and the rule, in words,
    with its settings, as the report gives it."""

    question: str
    answer: Callable[[Sequence[Mark]], List[Mark]]
    in_words: str


RULES = {
    SCATTER: Rule(
        "Box the cluster most clearly separated from the others.", separated_cluster,
        "Bounds of the smaller side of the longest link of the Marks' single-linkage tree, by their middles in the "
        "Chart's own frame, that leaves at least " + str(MIN_CLUSTER_MARKS) + " Marks on both sides. Species isn't "
        "used."),
    BARS: Rule(
        "Box the group of bars in the colour with the tallest bars on average.", tallest_colour,
        "Bounds of the bars of the colour with the greatest mean height, by the colour each bar is drawn in."),
    HEATMAP: Rule(
        "Box the darkest area.", darkest_group,
        "Bounds of the largest group of cells connected through shared edges, at or above " + format(DARK_SHARE, "g") +
        " of the highest row count in a cell."),
}


@dataclass(frozen=True)
class PointingCase:
    """One Chart's crop, and its Marks as they stand and fall in it."""

    spec: str
    crop: Path
    width: int
    height: int
    marks: Sequence[Mark]

    @property
    def rule(self) -> Rule:
        return RULES[self.spec]

    @property
    def answering_marks(self) -> List[Mark]:
        """The Marks the rule says answer the question."""
        return self.rule.answer(self.marks)

    @property
    def reference(self) -> Box:
        """The right answer: the box around the rectangles of the Marks that answer the question."""
        return bounds(self.answering_marks)

    def in_crop(self, box: Sequence[float]) -> Box:
        """A box as the model answers it, from 0 to `BOX_SCALE` across and down the crop, in the crop's pixels."""
        across, down = self.width / BOX_SCALE, self.height / BOX_SCALE
        return Box(box[0] * across, box[1] * down, box[2] * across, box[3] * down)


def load_cases(folder: Path) -> List[PointingCase]:
    """The cases the PlayMode run wrote to `folder`, one `<Spec>.json` per Chart beside its crop, in Spec order."""
    cases = []
    for file in sorted(folder.glob("*.json")):
        case = json.loads(file.read_text(encoding="utf-8"))
        cases.append(PointingCase(
            spec=case["spec"], crop=folder / case["crop"], width=case["cropWidth"], height=case["cropHeight"],
            marks=[Mark(row=m["row"], position=tuple(m["position"]), size=tuple(m["size"]), colour=m["colour"],
                        rect=Box(*m["rect"])) for m in case["marks"]]))
    return cases


# ---- Asking the model ----


@dataclass(frozen=True)
class Sample:
    """One answer: the Chart it was about, whether the model had the Analysis Goal, the sample's number, what the model
    answered, its IoU with the reference box, and why an unusable answer can't be scored, which counts as a miss."""

    spec: str
    with_goal: bool
    number: int
    box: Optional[List[Any]]
    iou: float
    unusable: Optional[str]
    reply: Reply

    @property
    def good(self) -> bool:
        return self.iou >= GOOD_IOU

    def line(self) -> Dict[str, Any]:
        """The sample as `samples.jsonl` holds it, with the model's raw output, so it can be read over or rescored."""
        return {"spec": self.spec, "with_goal": self.with_goal, "sample": self.number, "box": self.box,
                "iou": self.iou, "unusable": self.unusable, "raw_output": self.reply.content,
                "finish_reason": self.reply.finish_reason, "usage": self.reply.usage, "latency": self.reply.latency,
                "failure": self.reply.failure, "error": self.reply.error}


def messages(case: PointingCase, goal: Optional[str]) -> List[Dict[str, Any]]:
    """The one message the model gets: the crop and the question, and the Analysis Goal when it's given. Nothing of the
    Marks or the reference box, and no CSV (ADR 0005)."""
    png = base64.b64encode(case.crop.read_bytes()).decode("ascii")
    lines = [case.rule.question, ANSWER_FORM]
    if goal is not None:
        lines.insert(0, "Analysis Goal, what a researcher told the User to look for: " + goal)
    return [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + png}},
        {"type": "text", "text": "\n".join(lines)}]}]


def read_box(reply: Reply) -> Tuple[Optional[List[Any]], Optional[str]]:
    """The box the model answered, as it wrote it when it wrote one; and why it's unusable, or None when it isn't."""
    if reply.failure is not None:
        return None, reply.failure
    try:
        answered = json.loads(reply.content)
    except (TypeError, ValueError):
        return None, "not_json"
    if not isinstance(answered, dict) or "box" not in answered:
        return None, "malformed"
    box = answered["box"]
    if box is None:
        return None, "no_box"
    if (not isinstance(box, list) or len(box) != 4 or
            not all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in box)):
        return box, "malformed"
    if any(c < 0 or c > BOX_SCALE for c in box):
        return box, "outside_crop"
    if box[0] >= box[2] or box[1] >= box[3]:
        return box, "empty_box"
    return box, None


def ask(case: PointingCase, goal: Optional[str], model: ModelSettings, number: int = 1) -> Sample:
    """One sample of a case: one call to the model server, scored against the reference box."""
    reply = complete(model, messages(case, goal), RESPONSE_FORMAT)
    box, unusable = read_box(reply)
    iou = 0.0 if unusable is not None else case.in_crop(box).iou(case.reference)
    return Sample(case.spec, goal is not None, number, box, iou, unusable, reply)


def measure(cases: Sequence[PointingCase], goal: str, model: ModelSettings, samples: int = SAMPLES) -> List[Sample]:
    """Each case's `samples` with the Analysis Goal, then as many without, one call at a time."""
    return [ask(case, g, model, number + 1) for case in cases for g in (goal, None) for number in range(samples)]


# ---- The report ----


def passes(samples: Sequence[Sample]) -> bool:
    """Whether most boxes, more than half of them, reach the threshold."""
    return 2 * sum(s.good for s in samples) > len(samples)


def figures(label: str, goal: str, samples: Sequence[Sample]) -> str:
    """A row of the figures table. An unusable answer counts as a miss, with an IoU of 0."""
    good = sum(s.good for s in samples)
    mean = sum(s.iou for s in samples) / len(samples)
    reasons = Counter(s.unusable for s in samples if s.unusable is not None)
    return ("| " + label + " | " + goal + " | " + share_of_samples(good, len(samples)) + " | " + format(mean, ".2f") +
            " | " + (", ".join(r + " " + str(n) for r, n in sorted(reasons.items())) or "none") + " |")


def report(cases: Sequence[PointingCase], samples: Sequence[Sample], goal: Optional[str]) -> str:
    """The result as Markdown: the verdict, the figures per Chart and with and without the goal, the rules with their
    settings, each reference box, and every sample's IoU."""
    good = sum(s.good for s in samples)
    verdict = "**PASS**" if passes(samples) else "**FAIL**"
    lines = ["# The pointing test", "",
             verdict + ": " + str(good) + " of " + str(len(samples)) + " boxes (" + percent(good / len(samples)) +
             ") reached IoU " + format(GOOD_IOU, "g") + "; it passes when more than half do.", "",
             "Iris's Analysis Goal is still a placeholder (" + json.dumps(goal) + "), so the with-goal figures aren't "
             "evidence about a real goal.", "",
             "An unusable answer, with no box or a box outside the crop, counts as a miss, with an IoU of 0.", "",
             "| Chart | Goal | Boxes at IoU " + format(GOOD_IOU, "g") + " or above | Mean IoU | Unusable |",
             "|---|---|---|---|---|"]
    views = (("with", lambda s: s.with_goal), ("without", lambda s: not s.with_goal), ("both", lambda s: True))
    for case in cases:
        for name, chosen in views:
            lines.append(figures("`" + case.spec + "`", name, [s for s in samples if s.spec == case.spec and chosen(s)]))
    for name, chosen in views:
        lines.append(figures("every Chart", name, [s for s in samples if chosen(s)]))

    lines += ["", "## The rules for the reference boxes", ""]
    lines += ["- `" + spec + "`: " + rule.in_words for spec, rule in RULES.items()]
    lines += ["", "| Chart | Question | Marks in the box | Reference box, in pixels | Crop | Box's share of the crop |",
              "|---|---|---|---|---|---|"]
    for case in cases:
        box = case.reference
        corners = ", ".join(format(c, ".0f") for c in (box.left, box.top, box.right, box.bottom))
        lines.append("| `" + case.spec + "` | " + case.rule.question + " | " + str(len(case.answering_marks)) + " | [" +
                     corners + "] | " + str(case.width) + "x" + str(case.height) + " | " +
                     format(100 * box.area / (case.width * case.height), ".1f") + "% |")

    lines += ["", "## Every sample", "", "| Chart | Goal | Sample | Box, 0 to " + str(BOX_SCALE) + " | IoU | Unusable |",
              "|---|---|---|---|---|---|"]
    for s in samples:
        lines.append("| `" + s.spec + "` | " + ("with" if s.with_goal else "without") + " | " + str(s.number) + " | " +
                     (json.dumps(s.box) if s.box is not None else "none") + " | " + format(s.iou, ".2f") + " | " +
                     (s.unusable + " |" if s.unusable else "|"))
    return "\n".join(lines)


def draw_images(folder: Path) -> None:
    """Draws `images/` in `folder` from the cases there and the samples its run recorded, calling no model and changing
    no score. Drawing from the record means the images show exactly what was scored."""
    lines = [json.loads(line) for line in (folder / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    write_images(load_cases(folder), lines, folder / "images", GOOD_IOU)


def run(folder: Path, goal: str, model: ModelSettings) -> List[Sample]:
    """Measures the cases in `folder`, writes `report.md` and `samples.jsonl` beside them, and then draws the images."""
    cases = load_cases(folder)
    samples = measure(cases, goal, model)
    (folder / "report.md").write_text(report(cases, samples, goal) + "\n", encoding="utf-8")
    (folder / "samples.jsonl").write_text("".join(json.dumps(s.line()) + "\n" for s in samples), encoding="utf-8")
    draw_images(folder)
    return samples


def live_model() -> ModelSettings:
    """The model settings a live run calls with: the sidecar's defaults but for the method settings, each set as it
    always measured, though its one call reads none of them, so moving the sidecar's defaults changes no measure."""
    return ModelSettings(image_set="D", examples="current", give_pace_facts=False, observe=True, row_findings=False,
                         observe_structure=False)


def run_live() -> None:
    """Runs the cases in `Recordings/pointing-test` against the running model server, prints the report, and fails when
    the result is a fail."""
    model = live_model()
    why_not = unreachable(model)
    assert why_not is None, why_not
    assert {case.spec for case in load_cases(CASES_FOLDER)} == set(RULES), (
        "the cases in " + str(CASES_FOLDER) + " aren't Iris's Charts")
    goal = json.loads(IRIS_SETTINGS.read_text(encoding="utf-8"))["analysisGoal"]
    samples = run(CASES_FOLDER, goal, model)
    text = (CASES_FOLDER / "report.md").read_text(encoding="utf-8")
    print("\n" + text)
    assert passes(samples), "\n" + text


if __name__ == "__main__":
    # From `agent/`: python -m sidecar.tests.pointing_eval redraws a recorded run's images, with no model server.
    draw_images(CASES_FOLDER)
    print("Drew " + str(CASES_FOLDER / "images"))
