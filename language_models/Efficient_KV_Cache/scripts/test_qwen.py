import json, os, time
import torch
from PIL import Image, ImageDraw
from transformers import Qwen2_5_VLForConditionalGeneration, AutoProcessor
from qwen_vl_utils import process_vision_info

base = str(__import__("pathlib").Path(__file__).resolve().parents[1])
model_id = "Qwen/Qwen2.5-VL-3B-Instruct"

image = Image.new("RGB", (448, 448), "white")
draw = ImageDraw.Draw(image)
draw.rectangle((100, 110, 350, 330), fill="red")
image_path = f"{base}/data/test_red_square.png"
os.makedirs(os.path.dirname(image_path), exist_ok=True)
image.save(image_path)

print("Loading model...", flush=True)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    model_id, torch_dtype=torch.bfloat16,
    device_map="auto", cache_dir=f"{base}/models"
).eval()
processor = AutoProcessor.from_pretrained(model_id, cache_dir=f"{base}/models")

messages = [{"role": "user", "content": [
    {"type": "image", "image": image_path},
    {"type": "text", "text": "What color is the large square in this image? Answer briefly."}
]}]
text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
image_inputs, video_inputs = process_vision_info(messages)
inputs = processor(text=[text], images=image_inputs, videos=video_inputs,
                   padding=True, return_tensors="pt").to(model.device)

torch.cuda.reset_peak_memory_stats()
start = time.time()
with torch.inference_mode():
    generated = model.generate(**inputs, max_new_tokens=40, do_sample=False)
elapsed = time.time() - start
answer = processor.batch_decode(
    generated[:, inputs.input_ids.shape[1]:], skip_special_tokens=True
)[0]
result = {
    "model": model_id,
    "method": "FullKV (no compression)",
    "question": "What color is the large square in this image?",
    "expected_answer": "red",
    "model_answer": answer,
    "inference_seconds": round(elapsed, 2),
    "peak_gpu_memory_gb": round(torch.cuda.max_memory_allocated()/1024**3, 2)
}
print("RESULT:", json.dumps(result, indent=2), flush=True)
with open(f"{base}/results/first_fullkv.json", "w") as f:
    json.dump(result, f, indent=2)
