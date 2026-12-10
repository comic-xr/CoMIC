# REAL-Stream: KV cache optimization for VLMs on live video

This project extends **REAL** (Li et al., ACL 2026, [paper](https://aclanthology.org/2026.acl-long.1811.pdf), [code](https://github.com/yonseicasl/REAL)) from text LLMs to a vision-language model that watches a video stream that never ends.

REAL gives each attention head its own KV budget based on an INFerence score (INFsc), measured on synthetic "needles" with answer, bias and distraction content. This project keeps that idea and adds three things a live stream needs:

| | Original REAL | REAL-Stream (this repo) |
|---|---|---|
| Input | long text prompt | endless video frames (Qwen2-VL / Qwen2.5-VL) |
| INFsc calibration | text needles | **visual needles**: answer frames, a bias frame and a distraction frame hidden in a video |
| When compression runs | once, after the prompt | **after every frame**, so memory stays flat |
| Storage precision | fp16 everywhere | **per head**: high-INFsc heads fp16, middle int8, low int4 |
| Budget | fixed | **adapts to GPU memory** at runtime |
| Positions after eviction | n/a (1D RoPE) | M-RoPE positions keep counting from the true stream position |
| transformers version | pinned to 4.37 | own decoder loop, works on transformers 4.49 to 5.x |

## How it works

`streamkv/engine.py` loads the model normally but runs the language model's decoder loop itself, with its own attention and cache. A unit test checks that this reproduces Hugging Face's logits (max difference about 2e-7). Doing it this way avoids transformers' Cache internals, which keep changing between versions and are the reason the original code is pinned to 4.37.

`streamkv/cache.py` stores every KV head separately:

- **Budgets** follow REAL's Algorithm 1. Each head gets `b(1 − 1/β)` tokens, plus a share of a pool of `(b/β)·N` tokens proportional to its INFsc.
- **Eviction** keeps the system prompt (attention sinks), the newest `window` entries, and the top-scoring older entries. Scores come from the newest frame's queries (SnapKV-style), with a decaying memory across frames so important old moments survive.
- **Precision**: entries that leave the recent window are quantized per row (group size 32), so later evictions never re-quantize anything.
- **Memory controller**: after each frame it compares KV memory with the limit (your slider value and the real free GPU memory minus a reserve). Over 95% of the limit, it shrinks the budget. At minimum budget, it lowers the precision tiers. Under 60%, it grows the budget back.

Questions are answered from the compressed cache. The question and answer tokens are then rolled back, so the stream continues unchanged.

## Setup

```bash
# 1. PyTorch for your CUDA version: https://pytorch.org/get-started/locally/
pip install -r requirements.txt
python tests/test_engine.py          # runs on CPU with a tiny random model, no download
```

The model is picked from your GPU memory (override with `--model`):

| GPU memory | Model |
|---|---|
| under 11 GB (e.g. RTX 3060 8GB) | Qwen/Qwen2-VL-2B-Instruct |
| 11–22 GB (e.g. Colab T4, RTX 4080) | Qwen/Qwen2.5-VL-3B-Instruct |
| 22 GB and up (RTX 4090, A100) | Qwen/Qwen2.5-VL-7B-Instruct |

No GPU? Use `colab_quickstart.ipynb` on a free T4.

## Workflow

**Step 1: calibrate INFsc on visual needles** (once per model, about 10–20 minutes)

```bash
python calibrate_infsc.py --trials 40
# optional, more realistic haystack: --haystack_video some_video.mp4
```

This writes `head_scores/<model>_video_infsc.json` in the REAL repo's format, plus a heatmap.

**Step 2: benchmark** (gives your results table)

```bash
python benchmark.py --scores head_scores/Qwen2.5-VL-3B-Instruct_video_infsc.json \
    --budgets 64 128 256 --trials 30 --min_hay 60 --max_hay 120
```

The benchmark uses a different random seed from calibration, so test needles differ from calibration needles. It writes `results/benchmark.csv`, `accuracy_vs_memory.png` and `memory_curve.png`.

**Step 3: live demo**

```bash
python app.py --scores head_scores/Qwen2.5-VL-3B-Instruct_video_infsc.json           # webcam
python app.py --scores ... --video my_clip.mp4                                         # file as live stream
python app.py --scores ... --share                                                     # public link (Colab)
python stream_cli.py --scores ...                                                      # no browser
```

## Recording the demo video

Record the browser window with OBS Studio (free) or Windows Game Bar (Win+G). A storyline that shows all three ideas in about 3 minutes:

1. **Intro (20 s).** Show the page. Say the model is watching the webcam and the cache policy is "REAL budgets + precision + memory-adaptive".
2. **Plant facts (40 s).** Press Start. Hold up a few objects one at a time, e.g. a red cup, a book with a readable title, then write a number on paper and show it. Leave a few seconds between them.
3. **Let time pass (30 s).** Keep the stream running. Point at the memory chart: the dashed full-cache line keeps rising while yours stays flat.
4. **Ask about the past (30 s).** "What number did I write on the paper?" "What colour was the cup?" Point out the answer came from a cache a fraction of the full size.
5. **Squeeze memory live (30 s).** Drag "GPU memory limit" down. The controller messages appear, the budget heatmap shrinks, more heads turn int4. Ask another question to show it still answers.
6. **Compare (30 s).** Stop, switch the policy to "Uniform eviction", restart, repeat step 4 with the same budget. Show where the uniform cache forgets and yours does not. (Do a dry run first to pick facts and a budget where the difference shows.)

If webcam streaming is laggy, record a 3-minute phone clip with the same storyline and use `--video`. The file plays at real speed as a live stream.

## Troubleshooting

- **Gibberish answers on a T4 with Qwen2.5-VL in fp16**: fp16 can overflow on GPUs without bf16. Try `--model Qwen/Qwen2-VL-2B-Instruct`.
- **Out of memory**: lower "Tokens per head", set a memory limit, or use a smaller model. `frame_size` in `StreamingVLM` (default 448×252, about 144 tokens per frame) also sets the per-frame cost.
- **Slow frames**: lower the frames-per-second slider. One to two frames per second is plenty for a demo.
- **Gated model download error**: run `huggingface-cli login`.

## Honest limitations (put these in your report)

- Quantized entries are stored compressed, which is where the memory saving comes from, but they are dequantized on the fly inside attention without fused kernels. So quantization saves memory, not time.
- Attention pads heads to the longest head in each layer, which costs a little extra transient memory during each step.
- The needles are synthetic, as in REAL. A good next step is checking that INFsc from synthetic visual needles correlates with real video QA, like the paper's Appendix A.6.2, e.g. on a streaming video QA benchmark.
- Calibration and benchmark needles come from the same generator with different seeds. For stricter results, hold out one needle template from calibration.

## Files

```
streamkv/engine.py     decoder loop, M-RoPE, attention, frame ingestion, Q&A, attention recording
streamkv/cache.py      per-head store, REAL budgets, eviction, precision tiers, memory controller
streamkv/quant.py      int8 / int4 row quantization
streamkv/needles.py    visual needle generator (answer / bias / distraction frames)
calibrate_infsc.py     step 1
benchmark.py           step 2
app.py                 step 3 (Gradio live demo)
stream_cli.py          step 3 without a browser
tests/                 CPU tests with a tiny random model
```

## Real-dataset benchmark (new)

The original `benchmark.py` remains the synthetic visual-needle benchmark. For real video QA, use `benchmark_dataset.py` with a local JSONL manifest and the dataset's video files. It reuses the same Qwen weights and cache policies; it does **not** fine-tune the model.

Each JSONL line must contain `video`, `question`, and `answer`. Optional fields are `choices` (list or dictionary), `frames` (number of uniformly sampled frames for that row), and `id`. Paths can be relative to `--video-root`. See `dataset_manifest.example.jsonl`.

```bash
python benchmark_dataset.py \
  --manifest dataset_manifest.jsonl \
  --video-root /path/to/video_dataset \
  --scores head_scores/Qwen2.5-VL-3B-Instruct_video_infsc.json \
  --frames 16 --budgets 64 128 256 \
  --modes full uniform real real_quant real_stream \
  --out results_real
```

For a quick pipeline check, add `--limit 2`. Each video is decoded once and then streamed through every cache mode and budget. The runner writes two files to `results_real/`:

- `dataset_benchmark.csv`: one row per mode and budget, with question count, number correct, accuracy, `no_answer` (replies where no option could be identified), KV-cache memory, compression ratio, frame latency, answer latency and peak GPU memory (when CUDA is available).
- `predictions.csv`: one row per question, mode and budget, with the expected answer, the option the scorer read from the reply, and the raw model output. Check this file before trusting an accuracy number.

**Scoring.** For multiple-choice rows the scorer reads which option the model picked: an explicit "answer is B", a reply that starts with the letter ("B", "B.", "(B)"), or else the one option whose text appears in the reply. Option letters are matched as capitals, so the English word "a" is never read as option A. Options may be plain text or already prefixed with their letter, as in Video-MME. Tests are in `tests/test_scoring.py`.

### Video-MME

`convert_videomme.py` turns the Video-MME parquet file (lmms-lab/Video-MME) into a manifest. Download and unzip the videos first; each is looked up as `<videoID>.mp4` in `--video-dir`.

```bash
python convert_videomme.py --parquet test-00000-of-00001.parquet \
  --video-dir /content/videomme/data --duration short --max-videos 30 \
  --out videomme_short.jsonl

python benchmark_dataset.py --manifest videomme_short.jsonl \
  --video-root /content/videomme/data \
  --scores head_scores/Qwen2.5-VL-3B-Instruct_video_infsc.json \
  --frames 16 --budgets 64 128 --modes full uniform real real_stream \
  --out results_videomme
```

Each Video-MME video has three questions, so 30 short videos give 90 questions.

**Dataset format note:** Other datasets may use different field names and hosted video identifiers. Convert them into this manifest format and make sure the video files are available locally. This runner evaluates a frozen model; use a separate train/validation/test split if fine-tuning is added later. Check each dataset's license before use.

## Included real-video smoke test

The included run evaluated three questions about one bottle video with Qwen2-VL-2B-Instruct. Each of the three modes answered all three questions correctly. REAL-Stream used 5.04 MB of KV cache, compared with 6.48 MB for uniform eviction at the same 128-token budget and 34.92 MB for the full cache. This is a smoke test of the real-video pipeline.

From the project folder, run:

```bash
python benchmark_dataset.py \
  --model Qwen/Qwen2-VL-2B-Instruct \
  --manifest data/local_video_3_questions.jsonl --video-root data \
  --scores head_scores/Qwen2-VL-2B-Instruct_smoke.json \
  --modes full uniform real_stream --budgets 128 --frames 8 \
  --out results_real_rerun
```

The original run's CSVs are in `results_real_3_questions/`. The video column in its predictions CSV records the original Colab path.
