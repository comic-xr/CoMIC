#!/usr/bin/env python3
"""Check ONE live glasses session: frame-ledger invariants and the detection -> glasses-display chain from logcat (Week 7, T4a/T4b).

Usage: python3 -I live_session_check.py POLICY LEDGER.jsonl [LEDGER2.jsonl ...] --log LOGCAT.txt [--out RESULT.json]

POLICY is the policy the session was meant to run (P0, P1 or P2); every ledger row must say so.
Ledger checks (all must hold for a session to count as complete):
  policy        every row's policy equals POLICY
  unique        (session, frame_seq) is unique
  finalized     no row with outcome 'unfinalized'
  dispatch_ns   every processed row has dispatch_ns
  ordered       arrival <= dispatch <= inference_start <= inference_end <= result where present
  capacity      depth_after <= pending capacity of the policy (P0 1, P1 3, P2 2)
Display chain (from the app's logcat lines 'live event=display_update ...', 'display_update_error', 'display_cleared ...'):
  every display_update (session, frame_seq) matches a ledger row that is processed and detected;
  display errors (display_update_error, 'Failed to update display', display_cleared ok=false) are counted;
  the app does not log a success line for a send, so a send is reported as 'attempted'; 'no error logged' and a following
  display_cleared ok=true are the available evidence that the glasses accepted it. Display latency is NOT measured.
Context from the log: 'Session ended by device', decoded image size changes (BottleDetector 'image=WxH').
Exit code 0 if every check passes, 1 otherwise (descriptive numbers are printed either way).
"""
import argparse, json, re, sys

CAPACITY = {"P0": 1, "P1": 3, "P2": 2}
UPDATE = re.compile(r"live event=display_update session=(\d+) frame_seq=(\d+) confidence=([0-9.]+|n/a)")
CLEARED = re.compile(r"live event=display_cleared ok=(true|false)")
IMAGE = re.compile(r"image=(\d+)x(\d+)")


def read_rows(paths):
    rows = []
    for p in paths:
        with open(p) as fh:
            rows += [json.loads(l) for l in fh if l.strip()]
    return rows


def ledger_checks(policy, rows):
    out = []
    def add(name, ok, detail=""):
        out.append({"check": name, "ok": bool(ok), "detail": detail})
    add("rows present", len(rows) > 0, f"{len(rows)} rows")
    bad = [r for r in rows if r.get("policy") != policy]
    add("policy", not bad, f"{len(bad)} rows with another policy" if bad else "")
    keys = [(r.get("session"), r.get("frame_seq")) for r in rows]
    add("unique (session, frame_seq)", len(keys) == len(set(keys)), f"{len(keys) - len(set(keys))} duplicates" if len(keys) != len(set(keys)) else "")
    unf = sum(1 for r in rows if r.get("outcome") == "unfinalized")
    add("finalized", unf == 0, f"{unf} unfinalized" if unf else "")
    proc = [r for r in rows if r.get("outcome") == "processed"]
    nodisp = sum(1 for r in proc if r.get("dispatch_ns") is None)
    add("dispatch_ns on every processed row", nodisp == 0, f"{nodisp} missing" if nodisp else "")
    disorder = 0
    for r in rows:
        ts = [r.get(k) for k in ("arrival_ns", "dispatch_ns", "inference_start_ns", "inference_end_ns", "result_ns")]
        ts = [t for t in ts if t is not None]
        if any(b < a for a, b in zip(ts, ts[1:])):
            disorder += 1
    add("timestamps ordered", disorder == 0, f"{disorder} rows out of order" if disorder else "")
    cap = CAPACITY.get(policy)
    over = sum(1 for r in rows if cap is not None and (r.get("depth_after") or 0) > cap)
    add(f"depth_after <= capacity ({cap})", over == 0, f"{over} rows over" if over else "")
    return out


def log_summary(lines):
    ups = [(int(m.group(1)), int(m.group(2))) for l in lines for m in [UPDATE.search(l)] if m]
    clears = [m.group(1) for l in lines for m in [CLEARED.search(l)] if m]
    sizes = []
    for l in lines:
        m = IMAGE.search(l)
        if m and "BottleDetector" in l:
            s = (int(m.group(1)), int(m.group(2)))
            if not sizes or sizes[-1] != s:
                sizes.append(s)
    return {
        "display_updates_attempted": len(ups), "updates": ups,
        "display_update_errors": sum(1 for l in lines if "live event=display_update_error" in l or "Failed to update display" in l),
        "display_cleared_ok": clears.count("true"), "display_cleared_failed": clears.count("false"),
        "session_ended_by_device": sum(1 for l in lines if "Session ended by device" in l),
        "image_size_sequence": [f"{w}x{h}" for w, h in sizes],
    }


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("policy"); ap.add_argument("ledgers", nargs="+"); ap.add_argument("--log", required=True); ap.add_argument("--out")
    a = ap.parse_args(argv)
    rows = read_rows(a.ledgers)
    checks = ledger_checks(a.policy, rows)
    lines = open(a.log, errors="replace").read().splitlines()
    ls = log_summary(lines)
    by_key = {(r.get("session"), r.get("frame_seq")): r for r in rows}
    unmatched = [u for u in ls["updates"] if not (u in by_key and by_key[u].get("outcome") == "processed" and by_key[u].get("detected"))]
    checks.append({"check": "every display_update maps to a processed, detected ledger row", "ok": not unmatched,
                   "detail": f"{len(unmatched)} unmatched: {unmatched[:5]}" if unmatched else ""})
    checks.append({"check": "no display errors logged", "ok": ls["display_update_errors"] == 0 and ls["display_cleared_failed"] == 0,
                   "detail": f"errors {ls['display_update_errors']}, clear failed {ls['display_cleared_failed']}"})
    # log completeness (informational, not part of all_ok): the logcat must reach back to the start of the stream, else card counts are lower bounds
    import datetime
    m0 = re.search(r"-(\d{13})\.jsonl$", a.ledgers[0])
    first_app = next((l for l in lines if "CameraAccess" in l and re.match(r"\d\d-\d\d \d\d:\d\d:\d\d", l)), None)
    log_start_s = None
    if m0 and first_app:
        st = datetime.datetime.fromtimestamp(int(m0.group(1)) / 1000)
        log_start_s = round((datetime.datetime.strptime(str(st.year) + "-" + first_app[:18], "%Y-%m-%d %H:%M:%S.%f") - st).total_seconds(), 1)
    proc = [r for r in rows if r.get("outcome") == "processed"]
    det = [r for r in proc if r.get("detected")]
    res = {"policy": a.policy, "rows": len(rows), "processed": len(proc), "detected_processed": len(det), "checks": checks, "log": {k: v for k, v in ls.items() if k != "updates"},
           "log_first_app_line_s_after_stream_start": log_start_s, "log_complete": log_start_s is not None and log_start_s <= 15, "all_ok": all(c["ok"] for c in checks)}
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    for c in checks:
        print(("PASS " if c["ok"] else "FAIL ") + c["check"] + (f"  [{c['detail']}]" if c["detail"] else ""))
    print(f"rows {len(rows)}, processed {len(proc)}, detected {len(det)}; display attempted {ls['display_updates_attempted']}, "
          f"errors {ls['display_update_errors']}, cleared ok {ls['display_cleared_ok']}, ended by device {ls['session_ended_by_device']}, "
          f"image sizes {ls['image_size_sequence']}")
    print("log reaches back to the stream start:", "yes" if res["log_complete"] else f"NO (first app line at {log_start_s} s: card counts are lower bounds)")
    print("SESSION " + ("COMPLETE" if res["all_ok"] else "NOT COMPLETE"))
    return 0 if res["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
