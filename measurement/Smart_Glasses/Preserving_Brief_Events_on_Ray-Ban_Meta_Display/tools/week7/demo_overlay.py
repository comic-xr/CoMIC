#!/usr/bin/env python3
"""Demonstration video from a display recording (Week 7, T4b): the phone-screen video with the card-send times from the phone log drawn on it.

Usage: python3 -I demo_overlay.py SESSION_DIR POLICY OUT.mp4 [SECONDS]
SESSION_DIR = a live_session.sh folder with phone_screen.mp4, ledger/*.jsonl and logcat.txt (a recording made with display_screenrec.sh, ONE stream).
Card times = arrival time (since the first frame of the stream) of every frame behind a `display_update` log line; the video clock is assumed
equal to the stream clock, which was checked for the P0 recording by the bottle's appearance (blue pixels) against the detections: agreement within about 0.5 s.
The overlay says so. The glasses display is NOT in the video. Needs OpenCV and ffmpeg (libx264).
"""
import glob, json, os, re, subprocess, sys, tempfile
import cv2


def card_times(d):
    rows = [json.loads(l) for p in glob.glob(os.path.join(d, "ledger", "*.jsonl")) for l in open(p) if l.strip()]
    t0 = min(r["arrival_ns"] for r in rows)
    by = {r["frame_seq"]: r for r in rows}
    out = []
    for l in open(os.path.join(d, "logcat.txt"), errors="replace"):
        m = re.search(r"display_update session=\d+ frame_seq=(\d+)", l)
        if m and int(m.group(1)) in by:
            out.append((by[int(m.group(1))]["arrival_ns"] - t0) / 1e9)
    return sorted(out)


def main(argv):
    d, policy, out = argv[:3]
    secs = float(argv[3]) if len(argv) > 3 else 60
    cards = card_times(d)
    cap = cv2.VideoCapture(os.path.join(d, "phone_screen.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w0, h0 = int(cap.get(3)), int(cap.get(4))
    W = 540; H = int(h0 * W / w0) // 2 * 2
    tmp = os.path.join(tempfile.mkdtemp(), "raw.mp4")
    wr = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    n = 0
    while True:
        ok, f = cap.read()
        if not ok or n / fps > secs:
            break
        f = cv2.resize(f, (W, H)); t = n / fps
        def label(txt, org, scale, col, bg):
            (tw, th), b = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
            x, y = org
            cv2.rectangle(f, (x - 6, y - th - 8), (x + tw + 6, y + b + 4), bg, -1)
            cv2.putText(f, txt, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, col, 2, cv2.LINE_AA)
        label("Policy %s - phone screen" % policy, (10, H - 130), 0.6, (255, 255, 255), (0, 0, 0))
        label("stream time %4.1f s" % t, (10, H - 96), 0.8, (0, 255, 255), (0, 0, 0))
        if any(c <= t < c + 0.95 for c in cards):
            label("CARD SENT TO GLASSES (phone log)", (40, 120), 0.8, (255, 255, 255), (0, 0, 200))
        label("Overlay from the phone log (about 0.5 s). The glasses display is not shown.", (10, H - 30), 0.42, (255, 255, 255), (0, 0, 0))
        wr.write(f); n += 1
    wr.release()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-c:v", "libx264", "-crf", "28", "-preset", "veryfast", "-an", out], check=True)
    print("wrote", out, "frames", n, "cards", len(cards))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
