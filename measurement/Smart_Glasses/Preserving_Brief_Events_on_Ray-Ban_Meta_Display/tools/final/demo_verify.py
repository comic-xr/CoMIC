#!/usr/bin/env python3
"""Checks a glasses-display demonstration against the acceptance criteria (Phase 2). The card being VISIBLE can only be confirmed by looking at the video.
python3 -I demo_verify.py SESSION_DIR POLICY VIDEO.mp4 OUT_DIR [--video-offset-s S] [--visual-confirmed]
SESSION_DIR = live_session.sh folder (ledger/, logcat.txt written with the full-session logcat stream). Criteria and how they are checked:
  1 policy      every ledger row names POLICY
  2 detection   the ledger has processed frames with detected=true
  3 display log the log has display_update lines, each tied to a detected ledger frame, and no display error
  4 log whole   the log reaches back to the start of the stream (log_complete)
  5 video       ffprobe reads the video (playable, duration > 0)
  6 association a contact sheet of frames at each logged card time (video time = card time since the stream start + --video-offset-s) is written to OUT_DIR/contact_sheet.png
  7 visible     NOT automatic: passes only with --visual-confirmed after someone has looked at the contact sheet / video and seen the card on the glasses
Overall PASS needs 1-6 and 7. Without 7 the result is reported as 'display sent, visibility not verified'."""
import glob, json, os, re, subprocess, sys
import cv2


def main(a):
    d, policy, video, out = a[:4]
    off = float(a[a.index("--video-offset-s") + 1]) if "--video-offset-s" in a else 0.0
    vis = "--visual-confirmed" in a
    os.makedirs(out, exist_ok=True)
    rows = [json.loads(l) for p in glob.glob(os.path.join(d, "ledger", "*.jsonl")) for l in open(p) if l.strip()]
    t0 = min(r["arrival_ns"] for r in rows); by = {r["frame_seq"]: r for r in rows}
    lines = open(os.path.join(d, "logcat.txt"), errors="replace").read().splitlines()
    cards = []
    for l in lines:
        m = re.search(r"display_update session=\d+ frame_seq=(\d+)", l)
        if m and int(m.group(1)) in by:
            cards.append(((by[int(m.group(1))]["arrival_ns"] - t0) / 1e9, bool(by[int(m.group(1))].get("detected"))))
    chk = json.load(open(os.path.join(d, "check.json"))) if os.path.exists(os.path.join(d, "check.json")) else {}
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video], capture_output=True, text=True)
    try:
        dur = float(pr.stdout.strip())
    except ValueError:
        dur = 0.0
    crit = {"1_policy": {r["policy"] for r in rows} == {policy},
            "2_detection": any(r.get("detected") and r.get("outcome") == "processed" for r in rows),
            "3_display_log": bool(cards) and all(c[1] for c in cards) and chk.get("log", {}).get("display_update_errors", 0) == 0,
            "4_log_whole": bool(chk.get("log_complete")), "5_video_playable": dur > 0}
    sheet = None
    if crit["5_video_playable"] and cards:
        cap = cv2.VideoCapture(video); tiles = []
        for t, _ in cards[:8]:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0, (t + off) * 1000)); ok, f = cap.read()
            if ok:
                f = cv2.resize(f, (270, int(f.shape[0] * 270 / f.shape[1]))); cv2.putText(f, f"card @ {t:.1f}s", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2); tiles.append(f)
        if tiles:
            h = max(t.shape[0] for t in tiles); sheet = os.path.join(out, "contact_sheet.png")
            import numpy as np
            cv2.imwrite(sheet, np.hstack([cv2.copyMakeBorder(t, 0, h - t.shape[0], 0, 0, cv2.BORDER_CONSTANT) for t in tiles]))
    crit["6_association_sheet_written"] = sheet is not None
    crit["7_card_visible_confirmed_by_a_person"] = vis
    auto = all(v for k, v in crit.items() if not k.startswith("7"))
    verdict = "PASS" if auto and vis else ("display sent, visibility not verified" if auto else "FAIL")
    res = {"policy": policy, "cards_logged": len(cards), "video_seconds": dur, "criteria": crit, "verdict": verdict, "contact_sheet": sheet}
    json.dump(res, open(os.path.join(out, "demo_verdict.json"), "w"), indent=1); print(json.dumps(res, indent=1))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
