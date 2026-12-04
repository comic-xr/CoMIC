import sys, json, csv
from pathlib import Path
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import torch
from PIL import Image
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
from real_v.capture import REALVAttentionCapture
from real_v.selection import select_real_v_kv
from real_v.selection_region_ranked import select_region_ranked_kv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/distractor_50"
OUT = ROOT / "results/real_selection_diagnostic.csv"

processor = AutoProcessor.from_pretrained(
    "Qwen/Qwen2.5-VL-3B-Instruct",
    cache_dir=str(ROOT / "models"),
    use_fast=False
)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    "Qwen/Qwen2.5-VL-3B-Instruct",
    torch_dtype=torch.bfloat16,
    attn_implementation="flash_attention_2",
    device_map="auto",
    cache_dir=str(ROOT / "models")
)
model.eval()
device = next(model.parameters()).device
metadata = json.loads((DATA / "metadata.json").read_text())

rows = []
for item in metadata[:3]:
    idx = int(item["index"])
    image = Image.open(DATA / f"{idx:03d}_distractor.png").convert("RGB")
    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": item["question"] + " Answer briefly."}
        ]
    }]
    prompt = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    inputs = processor(
        text=[prompt], images=[image], return_tensors="pt"
    ).to(device)

    grid = inputs["image_grid_thw"][0].tolist()
    merge = processor.image_processor.merge_size
    grid_cols = grid[2] // merge
    image_id = processor.tokenizer.convert_tokens_to_ids("<|image_pad|>")
    positions = (
        (inputs["input_ids"][0] == image_id)
        .nonzero(as_tuple=True)[0].tolist()
    )
    assert positions

    capture = REALVAttentionCapture()
    capture.install()
    try:
        with torch.inference_mode():
            outputs = model(
                **inputs, use_cache=True, return_dict=True
            )
    finally:
        capture.uninstall()

    cache = outputs.past_key_values
    assert len(capture.captured) == len(cache.key_cache)
    boundary = grid_cols * item["original_size"][0] / item["canvas_size"][0]

    for layer, (q, k) in sorted(capture.captured.items()):
        v = cache.value_cache[layer]
        for capacity in (64, 128):
            with torch.inference_mode():
                _, _, baseline = select_real_v_kv(
                    q, k, v, capacity=capacity, window_size=32
                )
                _, _, ranked = select_region_ranked_kv(
                    q, k, v,
                    image_start=positions[0],
                    image_end=positions[-1],
                    original_width=item["original_size"][0],
                    canvas_width=item["canvas_size"][0],
                    grid_cols=grid_cols,
                    capacity=capacity,
                    window_size=32,
                    original_quota=24
                )

            for head in range(baseline.shape[0]):
                a = set(baseline[head].tolist())
                b = set(ranked[head].tolist())
                original_baseline = sum(
                    positions[0] <= p <= positions[-1]
                    and ((p - positions[0]) % grid_cols) + 1 <= boundary
                    for p in a if p < q.shape[2] - 32
                )
                rows.append({
                    "index": idx,
                    "layer": layer,
                    "head": head,
                    "capacity": capacity,
                    "shared": len(a & b),
                    "changed": len(a - b),
                    "baseline_original": original_baseline,
                    "quota_active": int(original_baseline < 24)
                })

    print(f"Finished example {idx}", flush=True)
    del outputs, cache, capture

OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

print("\nSUMMARY")
for capacity in (64, 128):
    subset = [r for r in rows if r["capacity"] == capacity]
    print(
        f"Capacity {capacity}: "
        f"avg changed={sum(r['changed'] for r in subset)/len(subset):.2f}, "
        f"quota active={sum(r['quota_active'] for r in subset)}/{len(subset)} "
        f"layer-head selections"
    )
print(f"Saved: {OUT}")
