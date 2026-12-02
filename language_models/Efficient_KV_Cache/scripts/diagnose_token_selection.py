import sys, json, gc
from pathlib import Path
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import torch
from PIL import Image
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
from real_v.capture import REALVAttentionCapture
from real_v.selection import select_real_v_kv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/distractor_50"
OUT = ROOT / "results/token_diagnostics"
OUT.mkdir(parents=True, exist_ok=True)

items = json.loads((DATA / "metadata.json").read_text())
processor = AutoProcessor.from_pretrained(
    "Qwen/Qwen2.5-VL-3B-Instruct", cache_dir=str(ROOT / "models")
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

for item in items:
    idx = int(item["index"])
    if idx not in (44, 48):
        continue

    for condition in ("clean", "yellow_blank", "distractor"):
        path = DATA / f"{idx:03d}_{condition}.png"
        if not path.exists():
            raise FileNotFoundError(path)

        image = Image.open(path).convert("RGB")
        messages = [{"role": "user", "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": item["question"] + " Answer briefly."}
        ]}]
        prompt = processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = processor(
            text=[prompt], images=[image], return_tensors="pt"
        ).to(device)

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
        record = {
            "index": idx,
            "condition": condition,
            "sequence_length": cache.get_seq_length(),
            "first_token": processor.tokenizer.decode(
                [outputs.logits[0, -1].argmax().item()]
            ),
            "layers": {}
        }

        for layer, (q, k) in sorted(capture.captured.items()):
            with torch.inference_mode():
                _, _, selected = select_real_v_kv(
                    q, k, cache.value_cache[layer],
                    capacity=64, window_size=32
                )
            record["layers"][str(layer)] = selected.cpu().tolist()

        destination = OUT / f"example_{idx}_{condition}.json"
        destination.write_text(json.dumps(record))
        print(
            f"Saved {destination.name} | "
            f"sequence={record['sequence_length']} | "
            f"first_token={record['first_token']!r}",
            flush=True
        )

        del outputs, cache, capture, inputs, image
        gc.collect()
        torch.cuda.empty_cache()
