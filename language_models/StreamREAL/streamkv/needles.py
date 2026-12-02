"""Visual needles for measuring head behaviour (REAL's Attention Behaviour Matrix, adapted to video).

Each needle is a small set of frames with REAL's roles (paper Table 2):
  answer      - question-related AND answer-related (retrieval + reasoning chain)
  bias        - question-related, NOT answer-related, similar to the answer source
  distraction - NOT question-related, structurally similar to the answer source
Everything else is haystack ("widespread").

The answer usually needs reasoning across frames (e.g. compare two prices,
then look up the colour of the cheaper item), mirroring the paper's examples.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

W, H = 448, 252
COLORS = {"red": (210, 40, 40), "blue": (40, 80, 210), "green": (40, 160, 70), "yellow": (235, 200, 40),
          "purple": (130, 60, 170), "orange": (240, 130, 30), "white": (240, 240, 240), "black": (25, 25, 25)}


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def scene(rng: random.Random) -> Image.Image:
    """A synthetic 'video frame': coloured background with random objects."""
    bg = tuple(rng.randint(60, 200) for _ in range(3))
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    for _ in range(rng.randint(3, 8)):
        c = tuple(rng.randint(0, 255) for _ in range(3))
        x, y = rng.randint(0, W - 40), rng.randint(0, H - 40)
        s = rng.randint(20, 90)
        kind = rng.random()
        if kind < 0.4:
            d.ellipse([x, y, x + s, y + s], fill=c)
        elif kind < 0.8:
            d.rectangle([x, y, x + s, y + s * 0.6], fill=c)
        else:
            d.polygon([(x, y + s), (x + s // 2, y), (x + s, y + s)], fill=c)
    return img


def sign(text: str, rng: random.Random, panel=(245, 245, 235), ink=(20, 20, 20),
         base: Optional[Image.Image] = None) -> Image.Image:
    """Put a large readable sign with `text` onto a scene."""
    img = (base or scene(rng)).copy()
    d = ImageDraw.Draw(img)
    f = _font(30)
    lines = text.split("\n")
    widths = [d.textlength(t, font=f) for t in lines]
    pw, ph = max(widths) + 40, 42 * len(lines) + 24
    x0, y0 = (W - pw) / 2, (H - ph) / 2
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=12, fill=panel, outline=(0, 0, 0), width=3)
    for i, t in enumerate(lines):
        d.text(((W - widths[i]) / 2, y0 + 14 + 42 * i), t, font=f, fill=ink)
    return img


def card(color: str, text: str, rng: random.Random) -> Image.Image:
    ink = (255, 255, 255) if color not in ("yellow", "white") else (20, 20, 20)
    return sign(text, rng, panel=COLORS[color], ink=ink)


@dataclass
class Needle:
    question: str
    answer: str
    frames: List[Tuple[str, Image.Image]] = field(default_factory=list)   # (role, frame)


def _price(rng):
    items = [("apple", "mango", "banana"), ("tea", "coffee", "juice"), ("pen", "pencil", "eraser"),
             ("bus ticket", "train ticket", "taxi ride"), ("shirt", "jacket", "scarf")]
    a, b, c = rng.choice(items)
    pa, pb = rng.sample(range(2, 20), 2)
    cheap, dear = (a, b) if pa < pb else (b, a)
    cx, cy, cz = rng.sample(["red", "blue", "green", "yellow", "purple", "orange"], 3)
    return Needle(
        f"Between the {a} and the {b}, which is cheaper? What colour is its box? Answer with one colour word.",
        cx,
        [("answer", sign(f"{a.upper()}: ${pa}", rng)), ("answer", sign(f"{b.upper()}: ${pb}", rng)),
         ("answer", sign(f"The {cheap} box\nis {cx.upper()}", rng)),
         ("bias", sign(f"The {dear} box\nis {cy.upper()}", rng)),
         ("distraction", sign(f"The {c} box\nis {cz.upper()}", rng))])


def _meeting(rng):
    names = ["Budget Review", "Team Lunch", "Design Sync", "Yoga Class", "Board Call", "Code Review"]
    m1, m2, m3 = rng.sample(names, 3)
    t1, t2 = sorted(rng.sample(range(8, 18), 2))
    if rng.random() < 0.5:
        m1, m2 = m2, m1
        t1, t2 = t2, t1
    early, late = (m1, m2) if t1 < t2 else (m2, m1)
    rx, ry, rz = rng.sample(list("ABCDEFG"), 3)
    return Needle(
        f"Which is earlier, {m1} or {m2}? In which room is it held? Answer with the room letter.",
        rx,
        [("answer", sign(f"{m1}\nstarts {t1}:00", rng)), ("answer", sign(f"{m2}\nstarts {t2}:00", rng)),
         ("answer", sign(f"{early}\nRoom {rx}", rng)), ("bias", sign(f"{late}\nRoom {ry}", rng)),
         ("distraction", sign(f"{m3}\nRoom {rz}", rng))])


def _card(rng):
    target, other = rng.sample(["red", "blue", "green", "purple"], 2)
    n1, n2 = rng.sample(range(10, 99), 2)
    word = rng.choice(["EXIT", "OPEN", "SALE", "STOP"])
    return Needle(
        f"What number is written on the {target} card? Answer with the number only.",
        str(n1),
        [("answer", card(target, str(n1), rng)), ("bias", card(other, str(n2), rng)),
         ("distraction", card("yellow", word, rng))])


def _city(rng):
    regions = [("Europe", "Asia", "Africa"), ("the north", "the south", "the east")]
    r1, r2, r3 = rng.choice(regions)
    goods = rng.sample(["wine", "cars", "coffee", "rice", "steel", "tea", "cotton"], 3)
    x, y, z = rng.sample(["Alpha", "Beta", "Gamma", "Delta", "Omega"], 3)
    return Needle(
        f"Which city is in {r1}, and what does it export? Answer with one word for the export.",
        goods[0],
        [("answer", sign(f"City {x}\nis in {r1}", rng)), ("answer", sign(f"City {y}\nis in {r2}", rng)),
         ("answer", sign(f"City {x}\nexports {goods[0]}", rng)),
         ("bias", sign(f"City {y}\nexports {goods[1]}", rng)),
         ("distraction", sign(f"City {z}\nexports {goods[2]}", rng))])


TEMPLATES = [_price, _meeting, _card, _city]


def make_trial(rng: random.Random, n_haystack: int, haystack: Optional[List[Image.Image]] = None):
    """Returns (needle, frames, roles) with needle frames scattered at random depths."""
    nd = rng.choice(TEMPLATES)(rng)
    if haystack:
        hay = [rng.choice(haystack) for _ in range(n_haystack)]
    else:
        hay = [scene(rng) for _ in range(n_haystack)]
    frames: List[Image.Image] = list(hay)
    roles = ["haystack"] * n_haystack
    total = n_haystack + len(nd.frames)
    # keep the needle frames' relative order, place them between 2% and 98% depth
    lo, hi = int(0.02 * total), max(int(0.98 * total), len(nd.frames))
    slots = sorted(rng.sample(range(lo, hi), len(nd.frames)))
    for s, (role, f) in zip(slots, nd.frames):
        frames.insert(s, f)
        roles.insert(s, role)
    return nd, frames, roles
