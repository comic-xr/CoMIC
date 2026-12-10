import json
import torch
from PIL import Image
from pathlib import Path
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/distractor_50"

assert torch.cuda.is_available(), "GPU required"

processor = AutoProcessor.from_pretrained(
    "Qwen/Qwen2.5-VL-3B-Instruct",
    cache_dir=str(ROOT / "models"),
    use_fast=False,
)

model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    "Qwen/Qwen2.5-VL-3B-Instruct",
    torch_dtype=torch.bfloat16,
    attn_implementation="flash_attention_2",
    device_map="auto",
    cache_dir=str(ROOT / "models"),
)
model.eval()
device = next(model.parameters()).device

item = json.loads((DATA / "metadata.json").read_text())[0]
idx = int(item["index"])
image = Image.open(DATA / f"{idx:03d}_distractor.png").convert("RGB")

messages = [{
    "role": "user",
    "content": [
        {"type": "image", "image": image},
        {"type": "text", "text": item["question"] + " Answer briefly."},
    ],
}]

prompt = processor.apply_chat_template(
    messages, tokenize=False, add_generation_prompt=True
)
inputs = processor(
    text=[prompt], images=[image], return_tensors="pt"
).to(device)

with torch.inference_mode():
    prefill = model(**inputs, use_cache=True, return_dict=True)

original_length = prefill.past_key_values.get_seq_length()
next_token = prefill.logits[:, -1, :].argmax(dim=-1, keepdim=True)

# Decode once using explicit original cache position.
with torch.inference_mode():
    explicit = model(
        input_ids=next_token,
        past_key_values=prefill.past_key_values,
        cache_position=torch.tensor([original_length], device=device),
        use_cache=True,
        return_dict=True,
    )
explicit_logits = explicit.logits[:, -1, :].float().clone()

# Compare against explicitly constructed equivalent multimodal positions.
with torch.inference_mode():
    prefill2 = model(**inputs, use_cache=True, return_dict=True)

    rope_deltas = model.rope_deltas
    assert rope_deltas is not None, "Missing multimodal RoPE deltas"

    position_value = (
        torch.tensor([[original_length]], device=device)
        + rope_deltas.to(device)
    )
    position_ids = position_value.unsqueeze(0).expand(3, -1, -1)

    automatic = model(
        input_ids=next_token,
        past_key_values=prefill2.past_key_values,
        position_ids=position_ids,
        cache_position=torch.tensor([original_length], device=device),
        use_cache=True,
        return_dict=True,
    )
    automatic_logits = automatic.logits[:, -1, :].float()

error = (explicit_logits - automatic_logits).abs().max().item()
same_token = (
    explicit_logits.argmax(dim=-1).item()
    == automatic_logits.argmax(dim=-1).item()
)

print("Original cache length:", original_length)
print("Maximum logit difference:", error)
print("Same predicted next token:", same_token)

assert error < 0.05, f"Unexpected logit difference: {error}"
assert same_token, "Next-token predictions differ"

print("END-TO-END POSITION VALIDATION PASSED")
