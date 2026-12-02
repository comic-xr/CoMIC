import os
import csv
import json
import re
import time
from collections import Counter

import torch
from datasets import load_dataset
from transformers import (
    AutoProcessor,
    Qwen2_5_VLForConditionalGeneration,
)

MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
OUT = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "results")
N = 20

def normalize(s):
    s = str(s).lower().strip()
    s = re.sub(r"[^\w\s]", "", s)
    return " ".join(s.split())

print("Loading TextVQA validation dataset...", flush=True)
ds = load_dataset(
    "lmms-lab/textvqa",
    split="validation",
    streaming=True
)

print("Loading model...", flush=True)
processor = AutoProcessor.from_pretrained(
    MODEL,
    cache_dir=str(__import__("pathlib").Path(__file__).resolve().parents[1] / "models")
)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL,
    torch_dtype=torch.bfloat16,
    device_map="auto",
    cache_dir=str(__import__("pathlib").Path(__file__).resolve().parents[1] / "models")
)
model.eval()

rows = []

for i, ex in enumerate(ds):
    if i >= N:
        break

    image = ex["image"].convert("RGB")
    question = ex["question"]
    answers = ex.get("answers", [])
    if isinstance(answers, str):
        answers = [answers]

    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": question + " Answer briefly."}
        ]
    }]

    prompt = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )

    inputs = processor(
        text=[prompt],
        images=[image],
        return_tensors="pt"
    ).to(model.device)

    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    start = time.perf_counter()

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            max_new_tokens=32,
            do_sample=False,
            use_cache=True
        )

    torch.cuda.synchronize()
    latency = time.perf_counter() - start

    prediction = processor.batch_decode(
        output[:, inputs["input_ids"].shape[1]:],
        skip_special_tokens=True
    )[0].strip()

    references = [normalize(a) for a in answers]
    correct = int(normalize(prediction) in references)
    peak_gb = torch.cuda.max_memory_allocated() / (1024 ** 3)

    rows.append({
        "index": i,
        "question": question,
        "prediction": prediction,
        "references": json.dumps(answers),
        "correct": correct,
        "latency_seconds": round(latency, 3),
        "peak_allocated_gpu_gb": round(peak_gb, 3)
    })

    print(
        f"{i+1}/{N}: correct={correct}, "
        f"latency={latency:.2f}s, "
        f"peak={peak_gb:.2f}GB",
        flush=True
    )

os.makedirs(OUT, exist_ok=True)

with open(f"{OUT}/textvqa_fullkv_20.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

summary = {
    "model": MODEL,
    "method": "FullKV",
    "dataset": "TextVQA validation",
    "samples": len(rows),
    "correct": sum(r["correct"] for r in rows),
    "normalized_exact_match_percent": round(
        100 * sum(r["correct"] for r in rows) / len(rows), 2
    ),
    "average_generation_latency_seconds": round(
        sum(r["latency_seconds"] for r in rows) / len(rows), 3
    ),
    "maximum_peak_allocated_gpu_gb": round(
        max(r["peak_allocated_gpu_gb"] for r in rows), 3
    ),
    "notes": (
        "20-example preliminary benchmark. "
        "Normalized exact match, not official TextVQA accuracy. "
        "Latency excludes preprocessing. "
        "GPU memory includes model weights."
    )
}

with open(f"{OUT}/textvqa_fullkv_summary_20.json", "w") as f:
    json.dump(summary, f, indent=2)

print("FINAL SUMMARY:", json.dumps(summary, indent=2), flush=True)
