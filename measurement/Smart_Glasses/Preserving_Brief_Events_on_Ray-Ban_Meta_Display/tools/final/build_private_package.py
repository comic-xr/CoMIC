#!/usr/bin/env python3
"""Private research-data package (Phase 3): everything needed to reproduce the experiments from raw inputs, assembled LOCALLY. Nothing is uploaded or published.
python3 -I tools/final/build_private_package.py build OUT_DIR   |   verify OUT_DIR
Categories (all copied with SHA-256 into PRIVATE_MANIFEST.csv + SHA256SUMS):
  recordings_original   the 24 recorded clips (frames.rbf, manifest.json)                      ~/Downloads/week5_work/clips
  reference_offline     all-frame offline detector reference per clip                         ~/Downloads/week5_work/phone/reference_all
  week6_replay_logs     raw frame ledgers + run files of the 144 held-out runs                ~/Downloads/week6_work/phone/week6_test
  insertion_clips       the 3 x 51 generated clips (stand_in, own_photo, scene2)              ~/Downloads/week7_work/{insertion,photo,scene2}_clips
  insertion_logs        raw logs of the two completed 459-run pilots                          ~/Downloads/week7_work/phone/week7_{insertion,photo}_pilot (+ reference runs)
  photographs           the owner's bottle / no-bottle photographs and the aligned control    ~/Downloads/week7_work/photos/{bottle4,control4,control4_aligned}.png
  live_ledgers          frame ledgers + check files of the 9 live sessions and 3 display recordings  ~/Downloads/week7_work/live, week7_work_display/live
Excluded on purpose: logcat (system logs of the phone), phone-screen and demo videos (335 MB, show the wearer's hand and surroundings), audio, prompts and scratch files.
Sharing is the owner's decision (docs/final/data_access.md); this builder only copies files on the owner's own machine."""
import csv, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../week7")
import package_dataset as pd  # noqa: E402

H = os.path.expanduser("~/Downloads")
CATS = [
    ("recordings_original", f"{H}/week5_work/clips", ("frames.rbf", "manifest.json"), "all Week 5/6 analyses that read clips; replay"),
    ("reference_offline", f"{H}/week5_work/phone/reference_all", ("reference.jsonl",), "T2 failure analysis, T3 paired report"),
    ("week6_replay_logs", f"{H}/week6_work/phone/week6_test", None, "T2/T3 recomputation from raw logs, week6_metrics"),
    ("insertion_clips/stand_in", f"{H}/week7_work/insertion_clips", ("frames.rbf", "manifest.json"), "stand-in pilot replay and verify_pilots"),
    ("insertion_clips/own_photo", f"{H}/week7_work/photo_clips", ("frames.rbf", "manifest.json"), "own-photo pilot replay and verify_pilots"),
    ("insertion_clips/scene2", f"{H}/week7_work/scene2_clips", ("frames.rbf", "manifest.json"), "second-scene replay (not yet run)"),
    ("insertion_logs/stand_in", f"{H}/week7_work/phone/week7_insertion_pilot", None, "stand-in pilot metrics, verify_pilots"),
    ("insertion_logs/own_photo", f"{H}/week7_work/phone/week7_photo_pilot", None, "own-photo pilot metrics, verify_pilots"),
    ("insertion_logs/stand_in_reference", f"{H}/week7_work/phone/week7_insertion_reference", ("reference.jsonl",), "detector ceiling of the stand-in clips"),
    ("insertion_logs/own_photo_reference", f"{H}/week7_work/phone/week7_photo_reference", ("reference.jsonl",), "detector ceiling of the own-photo clips"),
    ("live_ledgers/sessions", f"{H}/week7_work/live", ("ledger", "check.json", "check.txt"), "live audit, live summary"),
    ("live_ledgers/display_recordings", f"{H}/week7_work_display/live", ("ledger", "check.json", "check.txt"), "display evidence"),
]


def copy_tree(src, dst, only, allow=None):
    n = 0
    for d, _, fs in os.walk(src):
        rel = os.path.relpath(d, src)
        top = rel.split(os.sep)[0]
        if allow is not None and top not in allow:
            continue
        for f in fs:
            if f.startswith(".") or f.endswith((".mp4", ".txt")) and f in ("logcat.txt", "logcat_stream.txt"):
                continue
            if only is not None and f not in only and top not in only and os.path.basename(d) not in only:
                continue
            if "ledger_aborted" in d or "attempt0" in d:
                pass
            pd.cp(os.path.join(d, f), os.path.join(dst, rel, f)); n += 1
    return n


def build(out):
    out = os.path.abspath(os.path.expanduser(out))
    if os.path.exists(out) and os.listdir(out):
        raise SystemExit(f"{out} is not empty")
    os.makedirs(out)
    counts = {}
    official = {r["clip_id"] for r in csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../docs/week6-data/dataset_inventory.csv")))}
    for cat, src, only, _ in CATS:
        if os.path.isdir(src):
            counts[cat] = copy_tree(src, os.path.join(out, cat), only, official if cat in ("recordings_original", "reference_offline") else None)
    ph = os.path.join(H, "week7_work/photos")
    for f in ("bottle4.png", "control4.png", "control4_aligned.png"):
        if os.path.exists(os.path.join(ph, f)):
            pd.cp(os.path.join(ph, f), os.path.join(out, "photographs", f)); counts["photographs"] = counts.get("photographs", 0) + 1
    with open(os.path.join(out, "README_PRIVATE.md"), "w") as fh:
        fh.write("# Private research data (CS 692 RayBanScheduler)\nContains recordings of the owner's surroundings and own photographs. Do not publish or share without the owner's approval. See docs/final/data_access.md in the repository.\n\n"
                 + "\n".join(f"- `{c}`: {n} files; needed for: {w}" for (c, _, _, w), n in ((x, counts.get(x[0], 0)) for x in CATS)) + "\n")
    pd.write_sums(out)
    with open(os.path.join(out, "PRIVATE_MANIFEST.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["path", "bytes", "sha256"])
        for rel in pd.files_under(out):
            if rel != "PRIVATE_MANIFEST.csv":
                p = os.path.join(out, rel); w.writerow([rel, os.path.getsize(p), pd.sha(p)])
    pd.write_sums(out)
    problems, n = pd.verify(out)
    print(f"built {out}: {n} files, verify {'OK' if not problems else problems[:5]}; per category: {counts}")
    return 1 if problems else 0


if __name__ == "__main__":
    if sys.argv[1] == "build":
        sys.exit(build(sys.argv[2]))
    problems, n = pd.verify(os.path.expanduser(sys.argv[2])); print(n, "files;", "OK" if not problems else problems[:10]); sys.exit(1 if problems else 0)
