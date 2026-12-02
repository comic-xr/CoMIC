import os, sys, csv, json, re, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import torch
from datasets import load_dataset
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
from real_v.selection import select_real_v_kv
from real_v.capture import REALVAttentionCapture

MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[1])
N = 5
CAPACITY = 128

def normalize(s):
    s = re.sub(r"[^\w\s]", "", str(s).lower().strip())
    return " ".join(s.split())

ds = load_dataset("lmms-lab/textvqa", split="validation", streaming=True)

processor = AutoProcessor.from_pretrained(
    MODEL, cache_dir=f"{ROOT}/models"
)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL,
    torch_dtype=torch.bfloat16,
    attn_implementation="flash_attention_2",
    device_map="auto",
    cache_dir=f"{ROOT}/models"
)
model.eval()
device = next(model.parameters()).device

eos = model.generation_config.eos_token_id
eos_ids = set([eos] if isinstance(eos, int) else (eos or []))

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
        text=[prompt], images=[image], return_tensors="pt"
    ).to(device)

    capture = REALVAttentionCapture()
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    start = time.perf_counter()

    try:
        capture.install()
        with torch.inference_mode():
            outputs = model(**inputs, use_cache=True, return_dict=True)
    finally:
        capture.uninstall()

    cache = outputs.past_key_values
    original_length = cache.get_seq_length()

    assert len(capture.captured) == len(cache.key_cache), (
        f"Expected {len(cache.key_cache)} attention layers, "
        f"captured {len(capture.captured)}"
    )

    original_bytes = sum(
        k.numel() * k.element_size() + v.numel() * v.element_size()
        for k, v in zip(cache.key_cache, cache.value_cache)
    )

    if original_length > CAPACITY:
        for layer, (actual_q, actual_k) in sorted(capture.captured.items()):
            compressed_k, compressed_v, selected = select_real_v_kv(
                actual_q,
                actual_k,
                cache.value_cache[layer],
                capacity=CAPACITY,
                window_size=32
            )
            assert compressed_k.shape[2] == CAPACITY
            assert compressed_v.shape == compressed_k.shape
            cache.key_cache[layer] = compressed_k
            cache.value_cache[layer] = compressed_v

    compressed_bytes = sum(
        k.numel() * k.element_size() + v.numel() * v.element_size()
        for k, v in zip(cache.key_cache, cache.value_cache)
    )

    generated = []
    next_token = outputs.logits[:, -1, :].argmax(dim=-1, keepdim=True)

    with torch.inference_mode():
        for step in range(32):
            token = next_token.item()
            generated.append(token)
            if token in eos_ids:
                break

            out = model(
                input_ids=next_token,
                past_key_values=cache,
                cache_position=torch.tensor(
                    [original_length + step], device=device
                ),
                use_cache=True,
                return_dict=True
            )
            next_token = out.logits[:, -1, :].argmax(
                dim=-1, keepdim=True
            )

    torch.cuda.synchronize()
    latency = time.perf_counter() - start

    prediction = processor.tokenizer.decode(
        generated, skip_special_tokens=True
    ).strip()

    correct = int(
        normalize(prediction) in [normalize(a) for a in answers]
    )

    rows.append({
        "index": i,
        "question": question,
        "prediction": prediction,
        "references": json.dumps(answers),
        "correct": correct,
        "latency_seconds": round(latency, 3),
        "original_tokens": original_length,
        "retained_tokens": min(original_length, CAPACITY),
        "original_kv_mb": round(original_bytes / 1048576, 3),
        "compressed_kv_mb": round(compressed_bytes / 1048576, 3),
    })

    print(
        f"{i+1}/{N}: correct={correct}, "
        f"KV={original_length}->{min(original_length, CAPACITY)}, "
        f"prediction={prediction!r}",
        flush=True
    )

    del outputs, cache, capture

os.makedirs(f"{ROOT}/results", exist_ok=True)
csv_path = f"{ROOT}/results/validate_perhead_5.csv"

with open(csv_path, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

summary = {
    "model": MODEL,
    "method": "REAL-inspired attention selection",
    "capacity": CAPACITY,
    "samples": len(rows),
    "correct": sum(r["correct"] for r in rows),
    "normalized_exact_match_percent": round(
        100 * sum(r["correct"] for r in rows) / len(rows), 2
    ),
    "average_generation_latency_seconds": round(
        sum(r["latency_seconds"] for r in rows) / len(rows), 3
    ),
    "average_kv_reduction_percent": round(
        100 * sum(
            1 - r["compressed_kv_mb"] / r["original_kv_mb"]
            for r in rows
        ) / len(rows), 2
    ),
    "notes": (
        "Preliminary 5-example normalized exact match, not official "
        "TextVQA accuracy. KV memory measured after prefill and before "
        "decoding. Latency includes attention capture and compression "
        "but excludes preprocessing and model loading. "
        "REAL-inspired, not full REAL reproduction."
    )
}

with open(f"{ROOT}/results/validate_perhead_5.json", "w") as f:
    json.dump(summary, f, indent=2)

print("FINAL SUMMARY:", json.dumps(summary, indent=2), flush=True)

# Explicit cleanup to avoid the previous shutdown issue.
del ds
del model
del processor
import gc
gc.collect()
if torch.cuda.is_available():
    torch.cuda.empty_cache()
print("CLEANUP COMPLETE", flush=True)
