"""Fallback live demo without a browser: an OpenCV window with live stats,
questions typed in the terminal.

    python stream_cli.py --scores head_scores/<model>_video_infsc.json            # webcam 0
    python stream_cli.py --scores ... --video demo.mp4 --mode uniform              # compare policies
Press q in the video window to quit.
"""
import argparse
import queue
import threading
import time

import cv2
from PIL import Image

from streamkv import CacheConfig, StreamingVLM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--scores", default=None)
    ap.add_argument("--video", default=None, help="file path; default is webcam 0")
    ap.add_argument("--mode", default="real_stream")
    ap.add_argument("--budget", type=int, default=256)
    ap.add_argument("--max_kv_mb", type=float, default=None)
    ap.add_argument("--fps", type=float, default=1.0)
    args = ap.parse_args()

    eng = StreamingVLM(args.model, head_scores=args.scores,
                       cache_cfg=CacheConfig(mode=args.mode, budget_per_head=args.budget, max_kv_mb=args.max_kv_mb))
    print(f"loaded {eng.model_id} on {eng.device}. Type a question and press Enter at any time.")
    questions = queue.Queue()
    threading.Thread(target=lambda: [questions.put(input()) for _ in iter(int, 1)], daemon=True).start()

    cap = cv2.VideoCapture(args.video if args.video else 0)
    t0, last = time.time(), 0.0
    stats = {}
    while True:
        ok, fr = cap.read()
        if not ok:
            if args.video:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue
            break
        now = time.time() - t0
        if now - last >= 1.0 / args.fps:
            last = now
            stats = eng.ingest_frame(Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)), timestamp=now)
            for e in eng.cache.events:
                print("  [controller]", e)
            eng.cache.events.clear()
        while not questions.empty():
            q = questions.get()
            out = eng.ask(q, max_new_tokens=96)
            print(f"Q: {q}\nA: {out['answer']}   ({out['ttft_s']*1000:.0f} ms to first token)\n")
        if stats:
            lines = [f"{args.mode}  frames {stats['frames']}  tokens {stats['tokens_seen']:,}",
                     f"KV {stats['kv_mb']:.1f} MB   full would be {stats['full_kv_mb']:.1f} MB",
                     f"budget/head {stats['budget']:.0f}   frame {stats.get('frame_s', 0)*1000:.0f} ms"]
            for i, t in enumerate(lines):
                cv2.putText(fr, t, (12, 28 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 4)
                cv2.putText(fr, t, (12, 28 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 1)
        cv2.imshow("REAL-Stream", fr)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
