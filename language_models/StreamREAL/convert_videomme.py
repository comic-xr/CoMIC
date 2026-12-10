"""Convert Video-MME (lmms-lab/Video-MME) into the JSONL manifest used by benchmark_dataset.py.

Input: the dataset's parquet file (columns: video_id, duration, videoID, question_id,
question, options, answer, task_type, ...). Videos must already be downloaded and
unzipped locally; each is looked up as <video-dir>/<videoID>.mp4 (falls back to
<video_id>.mp4). Questions whose video is not found are left out and counted.

Example:
  python convert_videomme.py --parquet test-00000-of-00001.parquet \
      --video-dir /content/videomme/data --duration short --max-videos 30 \
      --out videomme_short.jsonl
"""
import argparse
import json
from pathlib import Path


def find_video(video_dir, row):
    for name in (row.get("videoID"), row.get("video_id")):
        if not name:
            continue
        for ext in (".mp4", ".mkv", ".webm"):
            p = video_dir / f"{name}{ext}"
            if p.exists():
                return p.name
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--parquet", required=True)
    ap.add_argument("--video-dir", required=True, help="Folder holding the downloaded .mp4 files")
    ap.add_argument("--duration", choices=["short", "medium", "long"], default=None,
                    help="Keep only one duration group (short is cheapest to run)")
    ap.add_argument("--max-videos", type=int, default=None, help="Stop after this many videos")
    ap.add_argument("--frames", type=int, default=None, help="Optional per-row frame count")
    ap.add_argument("--out", default="videomme_manifest.jsonl")
    args = ap.parse_args()

    import pandas as pd   # needs pyarrow for parquet
    df = pd.read_parquet(args.parquet)
    if args.duration:
        df = df[df["duration"] == args.duration]
    video_dir = Path(args.video_dir)

    written, missing, videos = 0, set(), []
    with open(args.out, "w", encoding="utf-8") as f:
        for row in df.to_dict("records"):
            vid = row["video_id"]
            if vid not in videos:
                if args.max_videos and len(videos) >= args.max_videos:
                    continue
            path = find_video(video_dir, row)
            if path is None:
                missing.add(vid)
                continue
            if vid not in videos:
                videos.append(vid)
            item = dict(id=row["question_id"], video=path, question=row["question"],
                        choices=list(row["options"]), answer=str(row["answer"]).strip(),
                        task_type=row.get("task_type"), duration=row.get("duration"))
            if args.frames:
                item["frames"] = args.frames
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
            written += 1
    print(f"Wrote {written} questions from {len(videos)} videos to {args.out}")
    if missing:
        print(f"{len(missing)} video(s) not found in {video_dir} and skipped, e.g. {sorted(missing)[:5]}")


if __name__ == "__main__":
    main()
