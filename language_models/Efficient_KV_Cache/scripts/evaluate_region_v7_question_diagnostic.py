import sys, csv, json, re, gc
from pathlib import Path

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import torch
from PIL import Image
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
from real_v.capture import REALVAttentionCapture
from real_v.selection_region_question_v7 import select_region_ranked_kv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/distractor_50"
OUT = ROOT / "results/dreal_region_v7_question_diagnostic.csv"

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
eos = model.generation_config.eos_token_id
eos_ids = set([eos] if isinstance(eos, int) else (eos or []))

def normalize(s):
    return " ".join(
        re.sub(r"[^\w\s]", "", str(s).lower().strip()).split()
    )

rows = []

for item in metadata:
    idx = int(item["index"])

    for condition in ("distractor",):
        image = Image.open(
            DATA / f"{idx:03d}_{condition}.png"
        ).convert("RGB")

        messages = [{
            "role": "user",
            "content": [
                {"type": "image", "image": image},
                {
                    "type": "text",
                    "text": item["question"] + " Answer briefly."
                }
            ]
        }]

        prompt = processor.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True
        )

        inputs = processor(
            text=[prompt],
            images=[image],
            return_tensors="pt"
        ).to(device)

        grid = inputs["image_grid_thw"][0].tolist()
        merge = processor.image_processor.merge_size
        grid_cols = grid[2] // merge

        image_id = processor.tokenizer.convert_tokens_to_ids(
            "<|image_pad|>"
        )
        positions = (
            (inputs["input_ids"][0] == image_id)
            .nonzero(as_tuple=True)[0]
            .tolist()
        )

        assert positions
        assert positions == list(
            range(positions[0], positions[-1] + 1)
        ), "Image positions must be contiguous"

        assert len(positions) == (
            grid[0] * grid[1] * grid[2] // (merge * merge)
        ), "Visual-token grid mismatch"

        # Locate actual question tokens after the image.
        input_ids = inputs["input_ids"][0].tolist()

        question_ids = processor.tokenizer.encode(
            item["question"],
            add_special_tokens=False
        )

        assert question_ids, "Empty question"

        matches = []

        for start in range(
            positions[-1] + 1,
            len(input_ids) - len(question_ids) + 1
        ):
            if input_ids[start:start + len(question_ids)] == question_ids:
                matches.append(start)

        assert len(matches) == 1, (
            f"Question alignment failed for example {idx}: "
            f"{len(matches)} matches"
        )

        question_positions = list(range(
            matches[0],
            matches[0] + len(question_ids)
        ))

        if idx == int(metadata[0]["index"]):
            print(
                "Verified question:",
                processor.tokenizer.decode(
                    [input_ids[i] for i in question_positions]
                )
            )

        capture = REALVAttentionCapture()
        capture.install()
        try:
            with torch.inference_mode():
                outputs = model(
                    **inputs,
                    use_cache=True,
                    return_dict=True
                )
        finally:
            capture.uninstall()

        cache = outputs.past_key_values
        original_length = cache.get_seq_length()

        assert len(capture.captured) == len(cache.key_cache)

        question_retention = []
        question_outside_recent = [
            p for p in question_positions
            if p < original_length - 16
        ]

        retained_original = []
        retained_panel = []

        boundary = (
            grid_cols
            * item["original_size"][0]
            / item["canvas_size"][0]
        )

        for layer, (q, k) in sorted(capture.captured.items()):
            with torch.inference_mode():
                new_k, new_v, indices = select_region_ranked_kv(
                    q, k, cache.value_cache[layer],
                    image_start=positions[0],
                    image_end=positions[-1],
                    original_width=item["original_size"][0],
                    canvas_width=item["canvas_size"][0],
                    grid_cols=grid_cols,
                    capacity=64,
                    window_size=16,
                    original_quota=32,
                    scoring_window=16,
                    question_positions=question_positions,
                    score_mode="max"
                )

            for selected in indices.tolist():
                selected_set = set(selected)

                retained_question = sum(
                    p in selected_set
                    for p in question_positions
                )

                question_retention.append(
                    retained_question / len(question_positions)
                )

                older = selected[:-16]
                original_count = 0
                panel_count = 0

                for pos in older:
                    if positions[0] <= pos <= positions[-1]:
                        col = (pos - positions[0]) % grid_cols
                        if col + 1 <= boundary:
                            original_count += 1
                        elif col >= boundary:
                            panel_count += 1

                retained_original.append(original_count)
                retained_panel.append(panel_count)

            cache.key_cache[layer] = new_k
            cache.value_cache[layer] = new_v

        print(
            f"QUESTION_DIAGNOSTIC | index={idx}"
            f" | question_tokens={len(question_positions)}"
            f" | outside_recent={len(question_outside_recent)}"
            f" | avg_retention={sum(question_retention)/len(question_retention):.4f}",
            flush=True
        )

        assert cache.get_seq_length() == 64

        next_token = outputs.logits[:, -1, :].argmax(
            dim=-1, keepdim=True
        )
        first_token = processor.tokenizer.decode(
            [next_token.item()]
        )

        generated = []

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
                        [original_length + step],
                        device=device
                    ),
                    use_cache=True,
                    return_dict=True
                )

                next_token = out.logits[:, -1, :].argmax(
                    dim=-1, keepdim=True
                )
                del out

        prediction = processor.tokenizer.decode(
            generated,
            skip_special_tokens=True
        ).strip()

        row = {
            "index": idx,
            "condition": condition,
            "method": "region_v7_b",
            "question": item["question"],
            "prediction": prediction,
            "references": json.dumps(item["answers"]),
            "correct": int(
                normalize(prediction) in
                [normalize(a) for a in item["answers"]]
            ),
            "first_token": first_token,
            "original_tokens": original_length,
            "retained_tokens": 64,
            "avg_original_region_selected": round(
                sum(retained_original) / len(retained_original), 2
            ),
            "avg_panel_region_selected": round(
                sum(retained_panel) / len(retained_panel), 2
            )
        }

        rows.append(row)

        with OUT.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

        print(
            f"Example {idx} | {condition} | "
            f"correct={row['correct']} | "
            f"prediction={prediction!r} | "
            f"original-region={row['avg_original_region_selected']} | "
            f"panel={row['avg_panel_region_selected']}",
            flush=True
        )

        del outputs, cache, capture, inputs, image
        gc.collect()
        torch.cuda.empty_cache()

print("FULL 50-EXAMPLE EVALUATION COMPLETE")
print("Saved:", OUT)
