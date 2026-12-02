"""Step 1: measure every attention head's INFerence score (INFsc) on visual needles.

For each trial we stream a haystack video with needle frames hidden inside it,
ask the needle's question with the FULL cache, and record how much attention
each head puts on answer / bias / distraction frames while it answers.
Then, exactly as in REAL (Eq. 1-3):
    RAsc  = WR / (WR + WD)
    LCsc  = WR / (WR + WB)
    INFsc = 2 * RAsc * LCsc / (RAsc + LCsc)

Output: head_scores/<model>_video_infsc.json in the REAL repo format {"layer-head": [score per trial]}.

Example:
    python calibrate_infsc.py --trials 40
    python calibrate_infsc.py --model Qwen/Qwen2.5-VL-3B-Instruct --haystack_video my_room.mp4
"""
import argparse
import json
import os
import random
import time

import torch

from streamkv import CacheConfig, StreamingVLM
from streamkv.engine import Recorder
from streamkv.needles import make_trial


def load_video_frames(path, max_frames=200):
    import cv2
    from PIL import Image
    cap = cv2.VideoCapture(path)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    step = max(1, n // max_frames)
    frames, i = [], 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % step == 0:
            frames.append(Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)))
        i += 1
    return frames


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="HF model id (default: picked from your GPU memory)")
    ap.add_argument("--trials", type=int, default=40)
    ap.add_argument("--min_hay", type=int, default=10)
    ap.add_argument("--max_hay", type=int, default=40)
    ap.add_argument("--haystack_video", default=None, help="optional real video to use as haystack")
    ap.add_argument("--max_new_tokens", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    eng = StreamingVLM(args.model, cache_cfg=CacheConfig(mode="full"))
    print(f"model={eng.model_id} layers={eng.L} q_heads={eng.Hq} kv_heads={eng.Hkv} device={eng.device} dtype={eng.dtype}")
    hay = load_video_frames(args.haystack_video) if args.haystack_video else None

    per_head = torch.zeros(0, eng.L, eng.Hq)
    correct = 0
    t0 = time.time()
    for t in range(args.trials):
        needle, frames, roles = make_trial(rng, rng.randint(args.min_hay, args.max_hay), hay)
        eng.reset()
        for i, f in enumerate(frames):
            eng.ingest_frame(f, timestamp=i * 0.5)
        spans = {"answer": [], "bias": [], "distraction": []}
        for (a, b, _), role in zip(eng.frame_spans, roles):
            if role in spans:
                spans[role].append((a, b))
        rec = Recorder(spans, eng.L, eng.Hq)
        out = eng.ask(needle.question, max_new_tokens=args.max_new_tokens, recorder=rec)
        ok = needle.answer.lower() in out["answer"].lower()
        correct += ok
        WR, WB, WD = rec.mass["answer"], rec.mass["bias"], rec.mass["distraction"]
        ra = WR / (WR + WD + 1e-9)
        lc = WR / (WR + WB + 1e-9)
        inf = 2 * ra * lc / (ra + lc + 1e-9)
        per_head = torch.cat([per_head, inf[None]])
        print(f"[{t+1:3d}/{args.trials}] frames={len(frames):3d} tokens={eng.cache.logical_len:6d} "
              f"{'OK ' if ok else 'BAD'} q={needle.question[:50]!r} gold={needle.answer!r} "
              f"pred={out['answer'][:30]!r}  ({time.time()-t0:.0f}s)")

    name = (eng.model_id or "model").split("/")[-1]
    out_path = args.out or f"head_scores/{name}_video_infsc.json"
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    data = {f"{l}-{h}": per_head[:, l, h].tolist() for l in range(eng.L) for h in range(eng.Hq)}
    with open(out_path, "w") as f:
        json.dump(data, f)
    mean = per_head.mean(0)
    top = mean.flatten().topk(10)
    print(f"\nneedle accuracy with full cache: {correct}/{args.trials}")
    print("top-10 heads by INFsc:", [(int(i) // eng.Hq, int(i) % eng.Hq, round(float(v), 3))
                                     for v, i in zip(top.values, top.indices)])
    print(f"saved -> {out_path}")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.figure(figsize=(8, 6))
        plt.imshow(mean.numpy(), aspect="auto", cmap="viridis")
        plt.colorbar(label="INFsc")
        plt.xlabel("query head"); plt.ylabel("layer"); plt.title(f"Visual INFsc - {name}")
        plt.savefig(out_path.replace(".json", ".png"), dpi=150, bbox_inches="tight")
        print(f"heatmap -> {out_path.replace('.json', '.png')}")
    except Exception as e:
        print("(no heatmap:", e, ")")


if __name__ == "__main__":
    main()
