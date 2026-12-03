"""The pointing test's annotated images, for reading a run over or showing it: each crop, enlarged, with the reference box
and the model's boxes drawn on it. They are drawn from a run's recorded samples after scoring, and never reach the model.
PNGs are read and written with the standard library, so the sidecar's environment gains nothing for an eval's pictures."""

import shutil
import struct
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

Colour = Tuple[int, int, int]

# Bright and unlike each other, and unlike the Charts' blue, orange, red and greys.
REFERENCE_COLOUR: Colour = (255, 0, 255)
MODEL_COLOUR: Colour = (0, 170, 0)
CAPTION_BACKGROUND: Colour = (255, 255, 255)
TEXT_COLOUR: Colour = (0, 0, 0)

# How many times a crop is enlarged, as a Chart spans only a few hundred pixels of a capture.
SCALE = 3
REFERENCE_LINE = 2
MODEL_LINE = 2
TEXT_SCALE = 2
TEXT_GAP = 4

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass
class Canvas:
    """An image as RGB bytes, row by row from the top."""

    width: int
    height: int
    pixels: bytearray

    @staticmethod
    def filled(width: int, height: int, colour: Colour) -> "Canvas":
        return Canvas(width, height, bytearray(bytes(colour) * (width * height)))

    def at(self, x: int, y: int) -> Colour:
        start = (y * self.width + x) * 3
        return tuple(self.pixels[start:start + 3])

    def fill(self, left: int, top: int, right: int, bottom: int, colour: Colour) -> None:
        """Fills from `left`, `top` up to but not including `right`, `bottom`, cut to the canvas."""
        left, right = max(0, left), min(self.width, right)
        top, bottom = max(0, top), min(self.height, bottom)
        if left >= right:
            return
        row = bytes(colour) * (right - left)
        for y in range(top, bottom):
            start = (y * self.width + left) * 3
            self.pixels[start:start + len(row)] = row

    def outline(self, left: int, top: int, right: int, bottom: int, colour: Colour, line: int) -> None:
        """A rectangle's outline, its line inside it, so its left and top edges fall on `left` and `top`."""
        self.fill(left, top, right, top + line, colour)
        self.fill(left, bottom - line, right, bottom, colour)
        self.fill(left, top, left + line, bottom, colour)
        self.fill(right - line, top, right, bottom, colour)

    def enlarged(self, scale: int) -> "Canvas":
        """The image with each pixel repeated, so nothing is blurred that the model saw sharp."""
        pixels = bytearray()
        for y in range(self.height):
            row = self.pixels[y * self.width * 3:(y + 1) * self.width * 3]
            wide = b"".join(bytes(row[x:x + 3]) * scale for x in range(0, len(row), 3))
            pixels += wide * scale
        return Canvas(self.width * scale, self.height * scale, pixels)

    def paste(self, other: "Canvas", top: int) -> None:
        """Puts `other`, as wide as this, on this from row `top` down."""
        start = top * self.width * 3
        self.pixels[start:start + len(other.pixels)] = other.pixels

    def copy(self) -> "Canvas":
        return Canvas(self.width, self.height, bytearray(self.pixels))


def read_png(path: Path) -> Canvas:
    """An 8-bit, non-interlaced PNG, RGB or RGBA, as Unity encodes a crop, without its alpha."""
    data = path.read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError(str(path) + " isn't a PNG.")
    at = len(PNG_SIGNATURE)
    idat = bytearray()
    width = height = channels = 0
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour_type, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or colour_type not in (2, 6) or interlace != 0:
                raise ValueError(str(path) + " isn't an 8-bit, non-interlaced RGB or RGBA PNG.")
            channels = 3 if colour_type == 2 else 4
        elif kind == b"IDAT":
            idat += body
        at += length + 12
    return Canvas(width, height, without_filters(zlib.decompress(bytes(idat)), width, height, channels))


def without_filters(raw: bytes, width: int, height: int, channels: int) -> bytearray:
    """PNG's five row filters undone, as RGB, leaving out any alpha."""
    stride = width * channels
    previous = bytearray(stride)
    pixels = bytearray()
    for y in range(height):
        start = y * (stride + 1)
        kind = raw[start]
        row = bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            left = row[i - channels] if i >= channels else 0
            up = previous[i]
            up_left = previous[i - channels] if i >= channels else 0
            if kind == 1:
                row[i] = (row[i] + left) & 255
            elif kind == 2:
                row[i] = (row[i] + up) & 255
            elif kind == 3:
                row[i] = (row[i] + (left + up) // 2) & 255
            elif kind == 4:
                row[i] = (row[i] + paeth(left, up, up_left)) & 255
        previous = row
        if channels == 3:
            pixels += row
        else:
            for x in range(width):
                pixels += row[x * 4:x * 4 + 3]
    return pixels


def paeth(a: int, b: int, c: int) -> int:
    estimate = a + b - c
    near_a, near_b, near_c = abs(estimate - a), abs(estimate - b), abs(estimate - c)
    if near_a <= near_b and near_a <= near_c:
        return a
    return b if near_b <= near_c else c


def write_png(path: Path, canvas: Canvas) -> None:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    stride = canvas.width * 3
    raw = b"".join(b"\x00" + bytes(canvas.pixels[y * stride:(y + 1) * stride]) for y in range(canvas.height))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.width, canvas.height, 8, 2, 0, 0, 0)) +
                     chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


# The classic 5 by 7 font, a column of bits per entry, the lowest bit at the top.
FONT = {
    " ": "0000000000", ".": "0060600000", ",": "0050300000", ":": "0036360000", "-": "0808080808", "_": "4040404040",
    "(": "001C224100", ")": "0041221C00", "/": "2010080402", "+": "08083E0808",
    "0": "3E5149453E", "1": "00427F4000", "2": "4261514946", "3": "2141454B31", "4": "1814127F10", "5": "2745454539",
    "6": "3C4A494930", "7": "0171090503", "8": "3649494936", "9": "064949291E",
    "A": "7E1111117E", "B": "7F49494936", "C": "3E41414122", "D": "7F4141221C", "E": "7F49494941", "F": "7F09090901",
    "G": "3E4149497A", "H": "7F0808087F", "I": "00417F4100", "J": "2040413F01", "K": "7F08142241", "L": "7F40404040",
    "M": "7F020C027F", "N": "7F0408107F", "O": "3E4141413E", "P": "7F09090906", "Q": "3E4151215E", "R": "7F09192946",
    "S": "4649494931", "T": "01017F0101", "U": "3F4040403F", "V": "1F2040201F", "W": "3F4038403F", "X": "6314081463",
    "Y": "0708700807", "Z": "6151494543",
}
LINE_HEIGHT = (7 + 2) * TEXT_SCALE + TEXT_GAP


def write_text(canvas: Canvas, left: int, top: int, text: str, colour: Colour) -> int:
    """Draws a line of capitals, cut at the canvas's edge, and gives where it ends across."""
    x = left
    for letter in text.upper():
        columns = bytes.fromhex(FONT.get(letter, FONT[" "]))
        for column, bits in enumerate(columns):
            for row in range(7):
                if bits >> row & 1:
                    canvas.fill(x + column * TEXT_SCALE, top + row * TEXT_SCALE, x + (column + 1) * TEXT_SCALE,
                                top + (row + 1) * TEXT_SCALE, colour)
        x += 6 * TEXT_SCALE
    return x


def captioned(crop: Canvas, caption: Sequence[str]) -> Canvas:
    """The crop below its caption, the last line of which says which colour is which."""
    height = (len(caption) + 1) * LINE_HEIGHT + TEXT_GAP
    canvas = Canvas.filled(crop.width, height + crop.height, CAPTION_BACKGROUND)
    canvas.paste(crop, height)
    for number, line in enumerate(caption):
        write_text(canvas, TEXT_GAP, TEXT_GAP + number * LINE_HEIGHT, line, TEXT_COLOUR)
    at = write_text(canvas, TEXT_GAP, TEXT_GAP + len(caption) * LINE_HEIGHT, "REFERENCE BOX", REFERENCE_COLOUR)
    write_text(canvas, at + 2 * TEXT_SCALE * 6, TEXT_GAP + len(caption) * LINE_HEIGHT, "MODEL BOX", MODEL_COLOUR)
    return canvas


def arm_name(with_goal: bool) -> str:
    return "with-goal" if with_goal else "without-goal"


def title(spec: str, with_goal: bool) -> str:
    return (Path(spec).stem + " " + arm_name(with_goal).replace("-", " ")).upper()


def sample_caption(line: Dict[str, Any], good_iou: float) -> List[str]:
    """The caption of one sample's image."""
    verdict = "UNUSABLE: " + line["unusable"].upper() if line["unusable"] else (
        "GOOD" if line["iou"] >= good_iou else "MISS")
    return [title(line["spec"], line["with_goal"]) + " SAMPLE " + str(line["sample"]),
            "IOU " + format(line["iou"], ".2f") + ", " + verdict]


def summary_caption(spec: str, with_goal: bool, lines: Sequence[Dict[str, Any]], good_iou: float) -> List[str]:
    """The caption of a Chart and arm's summary: how many answers there were, unusable ones included, as they aren't
    drawn, and how many were good."""
    reasons = Counter(line["unusable"] for line in lines if line["unusable"])
    unusable = sum(reasons.values())
    which = " (" + ", ".join(r.upper() + " " + str(n) for r, n in sorted(reasons.items())) + ")" if reasons else ""
    good = sum(line["iou"] >= good_iou for line in lines)
    mean = sum(line["iou"] for line in lines) / len(lines)
    return [title(spec, with_goal),
            str(len(lines)) + " ANSWERS: " + str(len(lines) - unusable) + " BOXES DRAWN, " + str(unusable) + " UNUSABLE" +
            which,
            str(good) + " AT IOU " + format(good_iou, "g") + " OR ABOVE, MEAN IOU " + format(mean, ".2f")]


def sample_file(line: Dict[str, Any]) -> str:
    """A sample's image's name, so that a folder sorted by name runs from the worst IoU to the best."""
    reason = "-" + line["unusable"] if line["unusable"] else ""
    return "iou-" + format(line["iou"], ".2f") + "-sample-" + format(line["sample"], "02d") + reason + ".png"


def write_images(cases: Sequence[Any], lines: Sequence[Dict[str, Any]], folder: Path, good_iou: float) -> None:
    """Writes `<folder>/<Chart>/<with-goal or without-goal>/`, replacing what was in `folder`: an image per sample, and
    a `summary.png` overlaying the arm's boxes. An unusable answer has no box drawn, and says why in its caption."""
    if folder.exists():
        shutil.rmtree(folder)
    for case in cases:
        crop = read_png(case.crop).enlarged(SCALE)

        def draw(canvas: Canvas, box: Any, colour: Colour, line: int) -> None:
            canvas.outline(round(box.left * SCALE), round(box.top * SCALE), round(box.right * SCALE),
                           round(box.bottom * SCALE), colour, line)

        for with_goal in (True, False):
            arm = [line for line in lines if line["spec"] == case.spec and line["with_goal"] == with_goal]
            if not arm:
                continue
            place = folder / Path(case.spec).stem / arm_name(with_goal)
            summary = crop.copy()
            for line in arm:
                image = crop.copy()
                if not line["unusable"]:
                    box = case.in_crop(line["box"])
                    draw(image, box, MODEL_COLOUR, MODEL_LINE)
                    draw(summary, box, MODEL_COLOUR, MODEL_LINE)
                draw(image, case.reference, REFERENCE_COLOUR, REFERENCE_LINE)
                write_png(place / sample_file(line), captioned(image, sample_caption(line, good_iou)))
            draw(summary, case.reference, REFERENCE_COLOUR, REFERENCE_LINE)
            write_png(place / "summary.png", captioned(summary, summary_caption(case.spec, with_goal, arm, good_iou)))
