import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]

for folder in ("distractor_50", "distractor_pilot"):
    data_dir = ROOT / "data" / folder
    metadata_path = data_dir / "metadata.json"

    if not metadata_path.exists():
        continue

    metadata = json.loads(metadata_path.read_text())

    for item in metadata:
        idx = int(item["index"])
        image = Image.open(
            data_dir / f"{idx:03d}_clean.png"
        ).convert("RGB")

        w = item["original_size"][0]
        canvas_w, canvas_h = image.size

        draw = ImageDraw.Draw(image)
        draw.rectangle(
            (w, 0, canvas_w - 1, canvas_h - 1),
            fill="#FFE66D"
        )

        output = data_dir / f"{idx:03d}_yellow_blank.png"
        image.save(output)

        item["yellow_blank"] = str(output)

    metadata_path.write_text(
        json.dumps(metadata, indent=2)
    )

    print(f"Generated {len(metadata)} yellow-blank images for {folder}")
