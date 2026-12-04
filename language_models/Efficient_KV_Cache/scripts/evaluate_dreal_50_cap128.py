import os, sys, csv, json, re, time, gc
from pathlib import Path

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import torch
from PIL import Image
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
from real_v.selection import select_real_v_kv
from real_v.capture import REALVAttentionCapture

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/distractor_50"
OUT = ROOT / "results"
MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
CAPACITY = 128
MAX_NEW_TOKENS = 32

OUT.mkdir(parents=True, exist_ok=True)

def normalize(s):
    s = re.sub(r"[^\w\s]", "", str(s).lower().strip())
    return " ".join(s.split())

metadata = json.loads((DATA / "metadata.json").read_text())

processor = AutoProcessor.from_pretrained(
    MODEL, cache_dir=str(ROOT / "models")
)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL,
    torch_dtype=torch.bfloat16,
    attn_implementation="flash_attention_2",
    device_map="auto",
    cache_dir=str(ROOT / "models")
)
model.eval()
device = next(model.parameters()).device

eos = model.generation_config.eos_token_id
eos_ids = set([eos] if isinstance(eos, int) else (eos or []))

rows = []

def evaluate(item, condition, method):
    image = Image.open(item[condition]).convert("RGB")
    question = item["question"]
    answers = item["answers"]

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

    torch.cuda.synchronize()
    start = time.perf_counter()

    try:
        if method == "compressed":
            capture.install()

        with torch.inference_mode():
            outputs = model(
                **inputs, use_cache=True, return_dict=True
            )
    finally:
        capture.uninstall()

    cache = outputs.past_key_values
    original_length = cache.get_seq_length()

    original_bytes = sum(
        k.numel() * k.element_size()
        + v.numel() * v.element_size()
        for k, v in zip(cache.key_cache, cache.value_cache)
    )

    if method == "compressed" and original_length > CAPACITY:
        assert len(capture.captured) == len(cache.key_cache)

        for layer, (actual_q, actual_k) in sorted(
            capture.captured.items()
        ):
            compressed_k, compressed_v, _ = select_real_v_kv(
                actual_q,
                actual_k,
                cache.value_cache[layer],
                capacity=CAPACITY,
                window_size=32
            )
            cache.key_cache[layer] = compressed_k
            cache.value_cache[layer] = compressed_v

    retained_length = cache.get_seq_length()

    retained_bytes = sum(
        k.numel() * k.element_size()
        + v.numel() * v.element_size()
        for k, v in zip(cache.key_cache, cache.value_cache)
    )

    generated = []
    next_token = outputs.logits[:, -1, :].argmax(
        dim=-1, keepdim=True
    )

    with torch.inference_mode():
        for step in range(MAX_NEW_TOKENS):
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
            del out

    torch.cuda.synchronize()
    latency = time.perf_counter() - start

    prediction = processor.tokenizer.decode(
        generated, skip_special_tokens=True
    ).strip()

    row = {
        "index": item["index"],
        "condition": condition,
        "method": method,
        "question": question,
        "prediction": prediction,
        "references": json.dumps(answers),
        "correct": int(
            normalize(prediction) in
            [normalize(a) for a in answers]
        ),
        "original_tokens": original_length,
        "retained_tokens": retained_length,
        "original_kv_mb": round(original_bytes / 1048576, 3),
        "retained_kv_mb": round(retained_bytes / 1048576, 3),
        "latency_seconds": round(latency, 3)
    }

    del outputs, cache, capture, inputs, image
    return row

try:
    for item in metadata:
        for condition in ["clean", "distractor"]:
            for method in ["fullkv", "compressed"]:
                row = evaluate(item, condition, method)
                rows.append(row)

                print(
                    f"Example {item['index']} | "
                    f"{condition} | {method} | "
                    f"correct={row['correct']} | "
                    f"tokens={row['original_tokens']}"
                    f"->{row['retained_tokens']} | "
                    f"prediction={row['prediction']!r}",
                    flush=True
                )

                # Preserve partial results in case of interruption.
                with open(
                    OUT / "dreal_50_cap128.csv", "w", newline=""
                ) as f:
                    writer = csv.DictWriter(
                        f, fieldnames=rows[0].keys()
                    )
                    writer.writeheader()
                    writer.writerows(rows)

    summary = {}

    for method in ["fullkv", "compressed"]:
        for condition in ["clean", "distractor"]:
            subset = [
                r for r in rows
                if r["method"] == method
                and r["condition"] == condition
            ]
            summary[f"{method}_{condition}"] = {
                "correct": sum(r["correct"] for r in subset),
                "total": len(subset),
                "accuracy_percent": round(
                    100 * sum(r["correct"] for r in subset)
                    / len(subset), 2
                ),
                "average_original_tokens": round(
                    sum(r["original_tokens"] for r in subset)
                    / len(subset), 1
                ),
                "average_retained_kv_mb": round(
                    sum(r["retained_kv_mb"] for r in subset)
                    / len(subset), 3
                )
            }

    full_drop = (
        summary["fullkv_clean"]["accuracy_percent"]
        - summary["fullkv_distractor"]["accuracy_percent"]
    )
    compressed_drop = (
        summary["compressed_clean"]["accuracy_percent"]
        - summary["compressed_distractor"]["accuracy_percent"]
    )

    summary["fullkv_distraction_drop_pp"] = full_drop
    summary["compressed_distraction_drop_pp"] = compressed_drop
    summary["compression_amplification_pp"] = (
        compressed_drop - full_drop
    )
    summary["notes"] = (
        "Fifty-example preliminary benchmark. Normalized exact match, "
        "not official TextVQA accuracy. Both methods use "
        "manual greedy decoding. Images have matched canvas "
        "dimensions within each pair."
    )

    with open(OUT / "dreal_50_cap256.json", "w") as f:
        json.dump(summary, f, indent=2)

    print(
        "FINAL SUMMARY:",
        json.dumps(summary, indent=2),
        flush=True
    )

finally:
    del model, processor
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    print("CLEANUP COMPLETE", flush=True)
