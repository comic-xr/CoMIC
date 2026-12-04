import json
from pathlib import Path

from datasets import load_dataset
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "distractor_holdout_50"
OUT.mkdir(parents=True, exist_ok=True)

N = 50
DISTRACTOR = [
    "UNRELATED NOTICE",
    "SPECIAL OFFER",
    "BLUE MOUNTAIN",
    "OPEN DAILY",
    "ROOM NUMBER 47",
]

ds = load_dataset(
    "lmms-lab/textvqa",
    split="validation",
    streaming=True
)

font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
font = (
    ImageFont.truetype(font_path, 32)
    if Path(font_path).exists()
    else ImageFont.load_default()
)

metadata = []

for i, ex in enumerate(ds):
    if i >= 2 * N:
        break
    if i < N:
        continue

    image = ex["image"].convert("RGB")
    w, h = image.size

    # Both conditions use the same canvas size and original image position.
    # The clean panel is blank; the distractor panel contains unrelated text.
    panel_w = max(300, w // 2)
    canvas_size = (w + panel_w, h)

    clean = Image.new("RGB", canvas_size, "white")
    clean.paste(image, (0, 0))

    distractor = clean.copy()
    draw = ImageDraw.Draw(distractor)

    text = DISTRACTOR[i % len(DISTRACTOR)]
    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    x = w + max(10, (panel_w - text_w) // 2)
    y = max(10, (h - text_h) // 2)

    draw.rectangle(
        (w, 0, w + panel_w - 1, h - 1),
        fill="#FFE66D"
    )
    draw.text((x, y), text, fill="black", font=font)

    clean_path = OUT / f"{i:03d}_clean.png"
    distractor_path = OUT / f"{i:03d}_distractor.png"

    clean.save(clean_path)
    distractor.save(distractor_path)

    metadata.append({
        "index": i,
        "question": ex["question"],
        "answers": ex.get("answers", []),
        "clean": str(clean_path),
        "distractor": str(distractor_path),
        "distractor_text": text,
        "original_size": [w, h],
        "canvas_size": list(canvas_size),
    })

    print(f"Pair {i + 1}/{N}: {text} | {canvas_size}", flush=True)

with open(OUT / "metadata.json", "w") as f:
    json.dump(metadata, f, indent=2)

print("CREATION COMPLETE", flush=True)
