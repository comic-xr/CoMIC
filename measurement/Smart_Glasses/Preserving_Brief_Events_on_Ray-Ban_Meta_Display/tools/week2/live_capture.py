#!/usr/bin/env python3
"""Unattended capture for a RayBanScheduler live run.

Writes, into the output directory:
  live.log        logcat lines from this app's pipeline/decoder/detector/SDK tags plus crashes/ANRs
  resources.csv   every few seconds while the app process exists: pss_kb, cpu_pct, threads

Usage:  live_capture.py OUT_DIR [--serial SERIAL] [--minutes N] [--interval S]
Stop with Ctrl-C (or SIGTERM). Needs only adb; it never touches the app or its data.
"""
import argparse
import os
import re
import signal
import subprocess
import sys
import threading
import time

PKG = "com.meta.wearable.dat.externalsampleapps.cameraaccess"
KEEP = re.compile(
    r"CameraAccess:|HevcDecoder|DetectorHevc|DAT:|MediaCodec|FATAL EXCEPTION|AndroidRuntime|"
    r"ANR in|am_anr|am_proc_died|lowmemorykiller|Measured camera FPS"
)


def adb(serial, *args, timeout=10):
    cmd = ["adb"] + (["-s", serial] if serial else []) + list(args)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout


def log_thread(serial, path, stop):
    subprocess.run(["adb"] + (["-s", serial] if serial else []) + ["logcat", "-c"])
    proc = subprocess.Popen(
        ["adb"] + (["-s", serial] if serial else []) + ["logcat", "-v", "threadtime"],
        stdout=subprocess.PIPE, text=True, errors="replace",
    )
    with open(path, "a", buffering=1) as out:
        while not stop.is_set():
            line = proc.stdout.readline()
            if not line:
                break
            if KEEP.search(line):
                out.write(line)
    proc.terminate()


def sample_thread(serial, path, interval, stop):
    t0 = time.time()
    with open(path, "a", buffering=1) as out:
        if out.tell() == 0:
            out.write("t_s,pid,pss_kb,cpu_pct,threads\n")
        while not stop.is_set():
            try:
                pid = adb(serial, "shell", "pidof", PKG).strip().split(" ")[0]
                if pid:
                    mem = adb(serial, "shell", "dumpsys", "meminfo", pid, timeout=20)
                    m = re.search(r"TOTAL PSS:\s+(\d+)", mem) or re.search(r"^\s*TOTAL\s+(\d+)", mem, re.M)
                    pss = m.group(1) if m else ""
                    top = adb(serial, "shell", "top", "-b", "-n", "1", "-p", pid)
                    cpu = ""
                    for ln in top.splitlines():
                        parts = ln.split()
                        if parts and parts[0] == pid and len(parts) >= 9:
                            cpu = parts[8]
                    threads = adb(serial, "shell", f"ls /proc/{pid}/task | wc -l").strip()
                    out.write(f"{time.time() - t0:.1f},{pid},{pss},{cpu},{threads}\n")
            except Exception as e:  # keep sampling through transient adb errors
                out.write(f"# sample error: {e}\n")
            stop.wait(interval)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--serial")
    ap.add_argument("--minutes", type=float, default=180)
    ap.add_argument("--interval", type=float, default=5)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    threads = [
        threading.Thread(target=log_thread, args=(a.serial, os.path.join(a.out_dir, "live.log"), stop), daemon=True),
        threading.Thread(target=sample_thread, args=(a.serial, os.path.join(a.out_dir, "resources.csv"), a.interval, stop), daemon=True),
    ]
    for t in threads:
        t.start()
    print(f"capturing to {a.out_dir} for up to {a.minutes} min; Ctrl-C to stop", flush=True)
    try:
        stop.wait(a.minutes * 60)
    except KeyboardInterrupt:
        pass
    stop.set()
    time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
