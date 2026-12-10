import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import torch
from PIL import Image
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
from transformers.cache_utils import DynamicCache

from real_v.selection import select_real_v_kv

MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
CACHE_DIR = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "models")
CAPACITY = 128

print("Loading processor and model...", flush=True)

processor = AutoProcessor.from_pretrained(MODEL, cache_dir=CACHE_DIR)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL,
    torch_dtype=torch.bfloat16,
    attn_implementation="flash_attention_2",
    device_map="auto",
    cache_dir=CACHE_DIR,
)
model.eval()

device = next(model.parameters()).device

image = Image.new("RGB", (448, 448), color="red")

messages = [{
    "role": "user",
    "content": [
        {"type": "image", "image": image},
        {"type": "text", "text": "What is the main color of this image? Answer briefly."},
    ],
}]

text = processor.apply_chat_template(
    messages, tokenize=False, add_generation_prompt=True
)

inputs = processor(
    text=[text],
    images=[image],
    return_tensors="pt",
).to(device)

prompt_length = inputs["input_ids"].shape[1]
print("Prompt tokens:", prompt_length, flush=True)

with torch.inference_mode():
    outputs = model(
        **inputs,
        use_cache=True,
        return_dict=True,
    )

cache = outputs.past_key_values
assert isinstance(cache, DynamicCache)

original_length = cache.get_seq_length()
print("Original cache length:", original_length, flush=True)

# This first integration uses a shared retained index set.
# Scores are derived from cached keys as a temporary proxy.
# The full REAL-V method will use actual attention queries.
if original_length > CAPACITY:
    first_k = cache.key_cache[0]
    first_v = cache.value_cache[0]

    # Shape-compatible proxy query for the selector.
    proxy_q = first_k.repeat_interleave(8, dim=1)

    _, _, selected = select_real_v_kv(
        proxy_q,
        first_k,
        first_v,
        capacity=CAPACITY,
        window_size=32,
    )

    # Shared positions for both KV heads.
    shared_idx = selected[0]

    for layer in range(len(cache.key_cache)):
        cache.key_cache[layer] = cache.key_cache[layer].index_select(
            2, shared_idx
        )
        cache.value_cache[layer] = cache.value_cache[layer].index_select(
            2, shared_idx
        )

print("Compressed cache length:", cache.get_seq_length(), flush=True)

# Continue decoding with the original absolute position.
next_token = outputs.logits[:, -1, :].argmax(dim=-1, keepdim=True)

with torch.inference_mode():
    next_outputs = model(
        input_ids=next_token,
        past_key_values=cache,
        cache_position=torch.tensor(
            [original_length], device=device
        ),
        use_cache=True,
        return_dict=True,
    )

second_token = next_outputs.logits[:, -1, :].argmax(dim=-1, keepdim=True)

print(
    "Generated text:",
    processor.tokenizer.decode(
        torch.cat([next_token, second_token], dim=1)[0],
        skip_special_tokens=True,
    ),
    flush=True,
)
print("COMPRESSED DECODING SMOKE TEST PASSED", flush=True)
