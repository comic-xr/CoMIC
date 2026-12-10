"""Benchmark REAL-Stream cache policies on a local real-video QA dataset.

Manifest: JSONL, one item per question. Required keys: video, question, answer.
Optional: choices (list or dict), frames (sampling count), id.
Video files are sampled uniformly with OpenCV and fed frame-by-frame to StreamingVLM.

Each video is decoded once and then run through every (mode, budget) setting.
Outputs (in --out):
  dataset_benchmark.csv  one summary row per (mode, budget)
  predictions.csv        one row per (question, mode, budget) with the raw model output
"""
import argparse
import csv
import json
import os
import re
from pathlib import Path

import torch
from PIL import Image

from streamkv import CacheConfig, StreamingVLM


# --------------------------------------------------------------------------- #
#  Manifest
# --------------------------------------------------------------------------- #
def read_manifest(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON on line {line_no}: {e}") from e
            for key in ("video", "question", "answer"):
                if key not in item:
                    raise ValueError(f"Line {line_no} missing required key: {key}")
            rows.append(item)
    if not rows:
        raise ValueError("Manifest has no data rows")
    return rows


# --------------------------------------------------------------------------- #
#  Choices and scoring
# --------------------------------------------------------------------------- #
_LETTER_PREFIX = re.compile(r"^\s*\(?([A-Za-z])\s*[.):]\s+")


def choice_pairs(choices):
    """Return [(KEY, text)] with upper-case keys.

    Accepts a dict {"A": "text"}, a list of [key, text] pairs, or a plain list.
    Plain list items that already start with their letter ("A. Apples.", as in
    Video-MME) keep that letter and have the prefix removed from the text.
    """
    if not choices:
        return []
    if isinstance(choices, dict):
        return [(str(k).strip().upper(), str(v).strip()) for k, v in choices.items()]
    pairs = []
    for i, c in enumerate(choices):
        if isinstance(c, (list, tuple)) and len(c) == 2:
            pairs.append((str(c[0]).strip().upper(), str(c[1]).strip()))
            continue
        text = str(c).strip()
        m = _LETTER_PREFIX.match(text)
        if m and m.group(1).upper() == chr(65 + i):
            pairs.append((m.group(1).upper(), text[m.end():].strip()))
        else:
            pairs.append((chr(65 + i), text))
    return pairs


def question_with_choices(question, choices):
    pairs = choice_pairs(choices)
    if not pairs:
        return question
    options = "\n".join(f"{k}. {v}" for k, v in pairs)
    return (question + "\nOptions:\n" + options +
            "\nAnswer with the option's letter from the given choices directly.")


def normalize_answer(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _contains_phrase(text, phrase):
    """Whole-word phrase match on normalized strings."""
    return bool(phrase) and f" {phrase} " in f" {text} "


def extract_choice(prediction, pairs):
    """Work out which option the model picked. Returns the option key or None.

    Order of checks:
      1. an explicit "answer is B" / "answer: (B)" / "option B" anywhere
      2. the reply starts with a letter: "B", "B.", "(B)", "B) ...", "B: ..."
      3. exactly one option's text appears in the reply
    Letters are matched case-sensitively as capitals, so the English word "a"
    is never read as option A.
    """
    keys = [k for k, _ in pairs]
    if not keys:
        return None
    key_alt = "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))
    text = str(prediction).strip()

    m = re.search(rf"(?:answer|option|choice)\s*(?:is|:)?\s*[:\-]?\s*\(?({key_alt})\b(?![a-z])",
                  text, flags=re.IGNORECASE)
    if m and m.group(1).upper() in keys:
        cand = m.group(1)
        # Accept a lower-case letter only when it is clearly a label, e.g. "answer: (b)".
        if cand.isupper() or re.search(rf"[(:]\s*{re.escape(cand)}\b", m.group(0)):
            return cand.upper()

    m = re.match(rf"^\(?({key_alt})(?:\s*[.):\]]|\s*$|\s*\n|\s+-)", text)
    if m:
        return m.group(1)
    # A lone capital letter followed by a space, e.g. "B The cup", but not "A cup".
    m = re.match(rf"^({key_alt})\s+(.*)", text, flags=re.DOTALL)
    if m:
        rest = normalize_answer(m.group(2))
        own = normalize_answer(dict(pairs)[m.group(1)])
        if own and rest.startswith(own.split()[0]):
            return m.group(1)

    p = normalize_answer(text)
    hits = [k for k, v in pairs if _contains_phrase(p, normalize_answer(v))]
    if len(hits) == 1:
        return hits[0]
    return None


def expected_key(answer, pairs):
    """Map the manifest answer (a letter or the option text) to an option key."""
    a = str(answer).strip()
    keys = {k for k, _ in pairs}
    m = _LETTER_PREFIX.match(a + " ")
    if a.upper() in keys:
        return a.upper()
    if m and m.group(1).upper() in keys:
        return m.group(1).upper()
    na = normalize_answer(a)
    for k, v in pairs:
        if normalize_answer(v) == na:
            return k
    return None


def score(prediction, answer, choices=None):
    """Return (correct, picked). `picked` is the extracted option key or None."""
    pairs = choice_pairs(choices)
    if pairs:
        exp = expected_key(answer, pairs)
        picked = extract_choice(prediction, pairs)
        if exp is None:
            raise ValueError(f"Answer {answer!r} does not match any option {[k for k, _ in pairs]}")
        return picked == exp, picked
    # Open-ended: exact match or the full answer phrase appears as whole words.
    p, a = normalize_answer(prediction), normalize_answer(answer)
    return bool(a) and (p == a or _contains_phrase(p, a)), None


def is_correct(prediction, answer, choices=None):
    return score(prediction, answer, choices)[0]


# --------------------------------------------------------------------------- #
#  Video
# --------------------------------------------------------------------------- #
def sample_video(path, n_frames, resize=None):
    try:
        import cv2
    except ImportError as e:
        raise RuntimeError("Install opencv-python to read dataset videos") from e
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {path}")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    if total <= 0:
        cap.release()
        raise RuntimeError(f"Video has no readable frames: {path}")
    count = min(max(1, n_frames), total)
    # Deterministic, evenly spaced frame selection including first and last.
    indices = sorted(set(round(i * (total - 1) / max(count - 1, 1)) for i in range(count)))
    frames = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            continue
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        if resize:
            img = img.resize(resize)   # same resize the engine applies; keeps cached frames small
        frames.append((img, idx / fps if fps > 0 else float(idx)))
    cap.release()
    if not frames:
        raise RuntimeError(f"No frames decoded from: {path}")
    return frames


# --------------------------------------------------------------------------- #
#  Main
# --------------------------------------------------------------------------- #
def settings(modes, budgets):
    """(mode, budget) pairs to run; full cache runs once, not once per budget."""
    out = []
    for budget in budgets:
        for mode in modes:
            if mode == "full":
                if ("full", "all") not in out:
                    out.append(("full", "all"))
            else:
                out.append((mode, budget))
    return out


def summarize(acc, mode, budget):
    n = acc["n"]
    return dict(mode=mode, budget=budget, examples=n, correct=acc["correct"],
                accuracy=acc["correct"] / n if n else 0.0,
                no_answer=acc["no_answer"],
                kv_mb=sum(acc["kv"]) / max(len(acc["kv"]), 1),
                full_kv_mb=sum(acc["full"]) / max(len(acc["full"]), 1),
                compression=sum(acc["full"]) / max(sum(acc["kv"]), 1e-9),
                frame_ms=1000 * sum(acc["frame"]) / max(len(acc["frame"]), 1),
                ttft_ms=1000 * sum(acc["ttft"]) / max(len(acc["ttft"]), 1),
                peak_gpu_mb=sum(acc["peak"]) / len(acc["peak"]) if acc["peak"] else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="JSONL video QA manifest")
    ap.add_argument("--video-root", default=".", help="Base directory for relative video paths")
    ap.add_argument("--scores", required=True, help="INFsc JSON generated by calibrate_infsc.py")
    ap.add_argument("--model", default=None)
    ap.add_argument("--modes", nargs="+", default=["full", "uniform", "real", "real_quant", "real_stream"])
    ap.add_argument("--budgets", nargs="+", type=int, default=[64, 128, 256])
    ap.add_argument("--frames", type=int, default=16, help="Uniformly sampled frames per video")
    ap.add_argument("--max-kv-mb", type=float, default=None)
    ap.add_argument("--max-new-tokens", type=int, default=16)
    ap.add_argument("--limit", type=int, default=None, help="Limit QA rows for a quick smoke test")
    ap.add_argument("--out", default="results_real")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    records = read_manifest(args.manifest)
    if args.limit:
        records = records[:args.limit]
    root = Path(args.video_root)
    eng = StreamingVLM(args.model, head_scores=args.scores)
    print(f"model={eng.model_id} device={eng.device} dtype={eng.dtype} rows={len(records)}")

    runs = settings(args.modes, args.budgets)
    accs = {r: dict(n=0, correct=0, no_answer=0, kv=[], full=[], frame=[], ttft=[], peak=[]) for r in runs}
    skipped = []

    pred_path = Path(args.out) / "predictions.csv"
    pred_file = pred_path.open("w", newline="", encoding="utf-8")
    pred_writer = csv.writer(pred_file)
    pred_writer.writerow(["id", "video", "mode", "budget", "expected", "picked", "correct", "prediction"])

    # Group questions by (video, frames) so each video is decoded once.
    groups = {}
    for i, item in enumerate(records):
        video_path = Path(item["video"])
        if not video_path.is_absolute():
            video_path = root / video_path
        key = (str(video_path), int(item.get("frames", args.frames)))
        groups.setdefault(key, []).append((i, item))

    done = 0
    for (video_path, n_frames), items in groups.items():
        try:
            frames = sample_video(video_path, n_frames, resize=eng.frame_size)
        except RuntimeError as e:
            print(f"SKIP {video_path}: {e}")
            skipped.extend(it.get("id", i) for i, it in items)
            continue
        for i, item in items:
            done += 1
            qid = item.get("id", i)
            q = question_with_choices(item["question"], item.get("choices"))
            for mode, budget in runs:
                cfg = CacheConfig(mode=mode, budget_per_head=args.budgets[0] if budget == "all" else budget,
                                  max_kv_mb=args.max_kv_mb)
                eng.reset(cfg)
                if eng.device.type == "cuda":
                    torch.cuda.reset_peak_memory_stats()
                acc = accs[(mode, budget)]
                last = {}
                for image, timestamp in frames:
                    last = eng.ingest_frame(image, timestamp=timestamp)
                    acc["frame"].append(last.get("frame_s", 0.0))
                out = eng.ask(q, max_new_tokens=args.max_new_tokens)
                ok, picked = score(out["answer"], item["answer"], item.get("choices"))
                acc["n"] += 1
                acc["correct"] += int(ok)
                acc["no_answer"] += int(bool(item.get("choices")) and picked is None)
                acc["kv"].append(last.get("kv_mb", 0.0))
                acc["full"].append(last.get("full_kv_mb", 0.0))
                acc["ttft"].append(out.get("ttft_s", 0.0))
                if eng.device.type == "cuda":
                    acc["peak"].append(torch.cuda.max_memory_allocated() / 2**20)
                pred_writer.writerow([qid, item["video"], mode, budget, item["answer"],
                                      picked if picked is not None else "", ok, out["answer"].strip()])
                print(f"[{done}/{len(records)}] {qid} {mode} b={budget} expected={item['answer']} "
                      f"picked={picked} correct={ok} pred={out['answer'].strip()[:80]!r}")
            pred_file.flush()

    pred_file.close()
    result_rows = [summarize(accs[r], *r) for r in runs]
    output = Path(args.out) / "dataset_benchmark.csv"
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(result_rows[0]))
        writer.writeheader()
        writer.writerows(result_rows)

    print("\nmode          budget  n    accuracy  KV MB   compression")
    for r in result_rows:
        print(f"{r['mode']:<13} {str(r['budget']):<7} {r['examples']:<4} {r['accuracy']:.3f}     "
              f"{r['kv_mb']:<7.1f} {r['compression']:.2f}x")
    if skipped:
        print(f"Skipped {len(skipped)} question(s) whose video could not be read: {skipped[:10]}")
    print(f"Wrote {output} and {pred_path}")


if __name__ == "__main__":
    main()
