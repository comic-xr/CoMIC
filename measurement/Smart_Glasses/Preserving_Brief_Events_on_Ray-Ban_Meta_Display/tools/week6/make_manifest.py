#!/usr/bin/env python3
"""Writes the frozen Week 6 experiment manifest (run before the held-out replays; never edited afterwards).

Usage:  python3 -I make_manifest.py REPO_ROOT OUT.json [--adb ADB]

Everything is read from tracked files, the built APK inputs and the connected phone: threshold and split
(docs/week5-data), annotation version (sha256 of docs/week6-data/annotations_frame_exact.csv), dataset version
(sha256 over the per-clip frames.rbf hashes in docs/week6-data/dataset_inventory.csv), detector model hash, detector
constants (BottleDetector.kt), git commit, device model / Android version / app install time.
"""
import csv, datetime, hashlib, json, os, re, subprocess, sys

APP = "com.meta.wearable.dat.externalsampleapps.cameraaccess"


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"unavailable ({e})"


def main(argv):
    args = list(argv)
    adb = os.path.expanduser("~/Library/Android/sdk/platform-tools/adb")
    if "--adb" in args:
        i = args.index("--adb"); adb = args[i + 1]; del args[i:i + 2]
    if len(args) != 2:
        print(__doc__)
        return 2
    repo, out = args
    frozen = json.load(open(os.path.join(repo, "docs/week5-data/frozen_settings.json")))
    split = json.load(open(os.path.join(repo, "docs/week5-data/split.json")))
    inv = list(csv.DictReader(open(os.path.join(repo, "docs/week6-data/dataset_inventory.csv"))))
    det_src = open(os.path.join(repo, "app/src/main/java/com/meta/wearable/dat/externalsampleapps/cameraaccess/detection/BottleDetector.kt")).read()
    const = dict(re.findall(r'const val (\w+) = "?([^"\n]+?)"?f?\n', det_src))
    model = os.path.join(repo, "app/src/main/assets/efficientdet_lite0.tflite")
    pkg = sh([adb, "shell", "dumpsys", "package", APP])
    m = {
        "experiment": "Week 6 held-out comparison P0 / P1 / P2",
        "frozen_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": sh(["git", "-C", repo, "rev-parse", "--short", "HEAD"]),
        "git_tree_clean": sh(["git", "-C", repo, "status", "--porcelain", "--untracked-files=no"]) == "",
        "p2_threshold": frozen["p2_threshold"],
        "p2_threshold_candidate": frozen.get("p2_threshold_candidate"),
        "p2_threshold_source": "docs/week5-data/frozen_settings.json (Week 5, development clips only). Case B of the Week 6 "
                               "rule: no documented supervisor approval of the proposed P95 (0.017834) before the "
                               "held-out evaluation, so the pre-existing frozen P70 value is the primary setting.",
        "policies": {"P0": "keep latest, 1 pending slot (latest_replaced)",
                     "P1": "FIFO, 3 pending slots, drop the new arrival when full (queue_full)",
                     "P2": "protected slot (change > threshold, strict) + latest fallback slot, alternate when both"},
        "change_score": "mean |gray_t - gray_t-1| / 255 over 96x72 luma thumbnails of consecutive delivered frames",
        "detector": {"model_file": "efficientdet_lite0.tflite", "model_sha256": sha(model), "framework": "MediaPipe Tasks ObjectDetector",
                     "running_mode": "IMAGE", "class": const.get("TARGET_CLASS"), "score_threshold": float(const.get("SCORE_THRESHOLD", "nan")),
                     "delegate": "CPU (XNNPACK)", "workers": 1},
        "memory_caps": "8 app-owned images / 32 MiB pixels (PixelBudget)",
        "dataset": {"clips": len(inv), "sha256_of_clip_hashes": hashlib.sha256("".join(r["sha256"] for r in inv).encode()).hexdigest(),
                    "inventory": "docs/week6-data/dataset_inventory.csv"},
        "split": {"seed": split.get("seed"), "development": split["development"], "test": split["test"],
                  "test_sessions": split["test_summary"]["sessions"], "dev_sessions": split["dev_summary"]["sessions"]},
        "annotations": {"file": "docs/week6-data/annotations_frame_exact.csv",
                        "sha256": sha(os.path.join(repo, "docs/week6-data/annotations_frame_exact.csv")),
                        "version": "frame-exact (Week 5 recheck, first/last frame with any part of the bottle visible, +-1 frame); "
                                   "the earlier every-2nd-frame labels stay in docs/week5-data/annotations.csv"},
        "replay": {"driver": "Week5ReplayTest mode=replay (ClipReplayRunner, recorded callback timing, speed 1.0)",
                   "fresh_pipeline_per_run": True, "repeats_test": 3, "repeats_dev": 1, "run_order": "shuffled, seed 692",
                   "resume": "runs with stats.json are kept; partial runs are deleted and rerun"},
        "metrics": {"definitions": "tools/week5/event_metrics.py (unchanged) + tools/week6/week6_metrics.py",
                    "deadline_s": 1.0, "deadline_rule": "first correct result_ns <= replay arrival of the first event frame + 1 s",
                    "false_report_grouping_s": 0.5, "percentiles": "nearest rank"},
        "device": {"model": sh([adb, "shell", "getprop", "ro.product.model"]),
                   "android": sh([adb, "shell", "getprop", "ro.build.version.release"]),
                   "build": sh([adb, "shell", "getprop", "ro.build.display.id"]),
                   "app_last_update": (re.search(r"lastUpdateTime=(\S+ \S+)", pkg) or [None, None])[1],
                   "phone_p2_threshold_file": sh([adb, "shell", f"run-as {APP} cat files/p2_threshold"])},
    }
    with open(out, "w") as fh:
        json.dump(m, fh, indent=1)
    print(json.dumps({k: m[k] for k in ("git_commit", "git_tree_clean", "p2_threshold", "frozen_at")}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
