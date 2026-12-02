import os, csv, json, time, re
import torch
from PIL import Image, ImageDraw
from transformers import Qwen2_5_VLForConditionalGeneration, AutoProcessor
from qwen_vl_utils import process_vision_info

BASE = str(__import__("pathlib").Path(__file__).resolve().parents[1])
MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"

# Ten controlled visual questions with known answers.
cases = [
    ("red", "rectangle", "color", "red"),
    ("blue", "circle", "color", "blue"),
    ("green", "rectangle", "color", "green"),
    ("yellow", "circle", "color", "yellow"),
    ("purple", "rectangle", "color", "purple"),
    ("orange", "circle", "color", "orange"),
    ("red", "circle", "shape", "circle"),
    ("blue", "rectangle", "shape", "rectangle"),
    ("green", "circle", "shape", "circle"),
    ("purple", "rectangle", "shape", "rectangle"),
]

print("Loading Qwen2.5-VL-3B...", flush=True)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL,
    torch_dtype=torch.bfloat16,
    device_map="auto",
    cache_dir=f"{BASE}/models"
).eval()
processor = AutoProcessor.from_pretrained(
    MODEL, cache_dir=f"{BASE}/models",
    use_fast=False
)

rows = []

for i, (color, shape, task, expected) in enumerate(cases, 1):
    image = Image.new("RGB", (448, 448), "white")
    draw = ImageDraw.Draw(image)
    if shape == "circle":
        draw.ellipse((110, 110, 338, 338), fill=color)
    else:
        draw.rectangle((110, 110, 338, 338), fill=color)

    path = f"{BASE}/data/eval_{i:02d}.png"
    image.save(path)

    if task == "color":
        question = "What color is the shape? Answer with one word."
    else:
        question = (
            "Is the shape a circle or a rectangle? "
            "Answer with one word."
        )

    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": path},
            {"type": "text", "text": question}
        ]
    }]

    prompt = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    images, videos = process_vision_info(messages)
    inputs = processor(
        text=[prompt], images=images, videos=videos,
        padding=True, return_tensors="pt"
    ).to(model.device)

    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()

    with torch.inference_mode():
        output = model.generate(
            **inputs, max_new_tokens=20,
            do_sample=False
        )

    torch.cuda.synchronize()
    elapsed = time.perf_counter() - start

    answer = processor.batch_decode(
        output[:, inputs.input_ids.shape[1]:],
        skip_special_tokens=True
    )[0].strip()

    normalized = re.sub(r"[^a-z]", "", answer.lower())
    correct = normalized == expected

    row = {
        "id": i,
        "task": task,
        "expected": expected,
        "prediction": answer,
        "correct": int(correct),
        "latency_seconds": round(elapsed, 3),
        "peak_allocated_gpu_gb": round(
            torch.cuda.max_memory_allocated() / 1024**3, 3
        )
    }
    rows.append(row)
    print(json.dumps(row), flush=True)

summary = {
    "model": MODEL,
    "method": "FullKV",
    "dataset": "10 controlled synthetic image QA examples",
    "samples": len(rows),
    "correct": sum(r["correct"] for r in rows),
    "accuracy_percent": round(
        100 * sum(r["correct"] for r in rows) / len(rows), 2
    ),
    "average_latency_seconds": round(
        sum(r["latency_seconds"] for r in rows) / len(rows), 3
    ),
    "maximum_peak_allocated_gpu_gb": max(
        r["peak_allocated_gpu_gb"] for r in rows
    ),
    "notes": (
        "Synthetic smoke benchmark, not real-world VQA. "
        "GPU memory includes model weights, not KV cache alone. "
        "Latency excludes image preprocessing."
    )
}

with open(f"{BASE}/results/fullkv_eval_10.csv", "w") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

with open(f"{BASE}/results/fullkv_summary_10.json", "w") as f:
    json.dump(summary, f, indent=2)

print("=== FINAL SUMMARY ===", flush=True)
print(json.dumps(summary, indent=2), flush=True)
