import torch
from datasets import load_dataset
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[1])

processor = AutoProcessor.from_pretrained(
    MODEL, cache_dir=f"{ROOT}/models"
)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL,
    torch_dtype=torch.bfloat16,
    attn_implementation="flash_attention_2",
    device_map="auto",
    cache_dir=f"{ROOT}/models",
).eval()

ds = load_dataset(
    "lmms-lab/textvqa", split="validation", streaming=True
)

eos = model.generation_config.eos_token_id
eos_ids = set([eos] if isinstance(eos, int) else (eos or []))
if model.generation_config.pad_token_id is not None:
    eos_ids.discard(model.generation_config.pad_token_id)

for i, ex in enumerate(ds):
    if i >= 5:
        break

    image = ex["image"].convert("RGB")
    question = ex["question"]
    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": question + " Answer briefly."},
        ],
    }]
    prompt = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    inputs = processor(
        text=[prompt], images=[image], return_tensors="pt"
    ).to(model.device)

    with torch.inference_mode():
        standard_ids = model.generate(
            **inputs, max_new_tokens=32, do_sample=False, use_cache=True
        )
    standard = processor.tokenizer.decode(
        standard_ids[0, inputs["input_ids"].shape[1]:],
        skip_special_tokens=True,
    ).strip()

    # Uncompressed prefill, followed by manual greedy decoding.
    with torch.inference_mode():
        output = model(**inputs, use_cache=True, return_dict=True)
        cache = output.past_key_values
        original_length = cache.get_seq_length()
        next_token = output.logits[:, -1, :].argmax(-1, keepdim=True)
        generated = []

        for step in range(32):
            token = next_token.item()
            generated.append(token)
            if token in eos_ids:
                break

            out = model(
                input_ids=next_token,
                past_key_values=cache,
                cache_position=torch.tensor(
                    [original_length + step], device=next_token.device
                ),
                use_cache=True,
                return_dict=True,
            )
            next_token = out.logits[:, -1, :].argmax(-1, keepdim=True)

    manual = processor.tokenizer.decode(
        generated, skip_special_tokens=True
    ).strip()

    print(f"Example {i+1}: {question}", flush=True)
    print(f"  STANDARD: {standard!r}", flush=True)
    print(f"  MANUAL:   {manual!r}", flush=True)
    print(f"  MATCH:    {standard == manual}", flush=True)

print("VALIDATION COMPLETE", flush=True)

# Explicitly release dataset and model resources before shutdown.
del ds
del model
del processor
import gc
gc.collect()
if torch.cuda.is_available():
    torch.cuda.empty_cache()
print("CLEANUP COMPLETE", flush=True)
