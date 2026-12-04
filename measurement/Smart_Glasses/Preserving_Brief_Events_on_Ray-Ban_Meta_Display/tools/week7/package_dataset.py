#!/usr/bin/env python3
"""Build and verify the Week 7 dataset package (docs/week7-dataset-card.md).

Usage:
  python3 -I package_dataset.py build OUT_DIR [--insertion-clips DIR] [--scene2-clips DIR] [--photo-clips DIR] [--original-clips DIR] [--include-original-clips] [--include-photo-clips] [--include-insertion-clips]
  python3 -I package_dataset.py verify OUT_DIR

build writes OUT_DIR/{README.md, SHA256SUMS, insertion/{clips,meta,annotations_insertion.csv,insertion_manifest.csv,plan.json,validation.json},
recordings/{annotations_frame_exact.csv,dataset_inventory.csv,split.json[,clips]}, results/...}. The 24 original clips are copied only with
--include-original-clips (they show the wearer's surroundings). Nothing outside OUT_DIR is modified.
verify recomputes SHA256SUMS and exits 1 on any missing, extra or changed file.
"""
import argparse, hashlib, os, shutil, subprocess, sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
HOME = os.path.expanduser("~")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def files_under(root):
    out = []
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            if rel != "SHA256SUMS":
                out.append(rel)
    return sorted(out)


def write_sums(root):
    with open(os.path.join(root, "SHA256SUMS"), "w") as fh:
        for rel in files_under(root):
            fh.write(f"{sha(os.path.join(root, rel))}  {rel}\n")


def verify(root):
    sums = {}
    with open(os.path.join(root, "SHA256SUMS")) as fh:
        for l in fh:
            if l.strip():
                h, rel = l.rstrip("\n").split("  ", 1); sums[rel] = h
    actual = set(files_under(root))
    problems = [f"missing {r}" for r in sums if r not in actual] + [f"extra {r}" for r in actual if r not in sums]
    problems += [f"changed {r}" for r in sums if r in actual and sha(os.path.join(root, r)) != sums[r]]
    return problems, len(sums)


def cp(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def build(a):
    out = os.path.abspath(os.path.expanduser(a.out))
    if os.path.exists(out) and os.listdir(out):
        raise SystemExit(f"{out} is not empty")
    os.makedirs(out, exist_ok=True)
    # supplementary image-insertion datasets: stand-in stills, second scene, and the owner's own photographs (private: only with --include-photo-clips)
    # Every insertion clip is derived from the owner's private glasses recordings (or photographs), so by default only metadata is packaged;
    # clips need an explicit opt-in (--include-insertion-clips for stand_in/scene2, --include-photo-clips for own_photo). The full private data go through tools/final/build_private_package.py.
    variants = [("stand_in", "docs/week7-data/insertion", a.insertion_clips, a.include_insertion_clips), ("scene2", "docs/week7-data/scene2", a.scene2_clips, a.include_insertion_clips),
                ("own_photo", "docs/week7-data/photo", a.photo_clips, a.include_photo_clips)]
    for vname, vdocs, vclips, with_clips in variants:
        vd = os.path.join(REPO, vdocs)
        if not os.path.exists(os.path.join(vd, "insertion_manifest.csv")):
            continue
        for f in ("annotations_insertion.csv", "insertion_manifest.csv", "plan.json", "validation.json"):
            if os.path.exists(os.path.join(vd, f)):
                cp(os.path.join(vd, f), os.path.join(out, "insertion", vname, f))
        meta = os.path.join(vd, "meta")
        for f in sorted(os.listdir(meta)):
            cp(os.path.join(meta, f), os.path.join(out, "insertion", vname, "meta", f))
        clips = os.path.expanduser(vclips)
        if with_clips and os.path.isdir(clips):
            for c in sorted(os.listdir(clips)):
                for f in ("frames.rbf", "manifest.json"):
                    cp(os.path.join(clips, c, f), os.path.join(out, "insertion", vname, "clips", c, f))
        pm = os.path.join(vd, "pilot_metrics")
        for f in ("per_event.csv", "per_run.csv"):
            if os.path.exists(os.path.join(pm, f)):
                cp(os.path.join(pm, f), os.path.join(out, "results", f"insertion_{vname}_{f}"))
    for f, src in (("annotations_frame_exact.csv", "docs/week6-data/annotations_frame_exact.csv"), ("dataset_inventory.csv", "docs/week6-data/dataset_inventory.csv"),
                   ("split.json", "docs/week5-data/split.json")):
        cp(os.path.join(REPO, src), os.path.join(out, "recordings", f))
    if a.include_original_clips:
        oc = os.path.expanduser(a.original_clips)
        for c in sorted(os.listdir(oc)):
            for f in ("frames.rbf", "manifest.json"):
                if os.path.exists(os.path.join(oc, c, f)):
                    cp(os.path.join(oc, c, f), os.path.join(out, "recordings", "clips", c, f))
    cp(os.path.join(REPO, "docs/week6-data/test/per_event.csv"), os.path.join(out, "results", "week6_heldout_per_event.csv"))
    for f in ("docs/week6-data/test/per_run.csv", "docs/week6-data/test/summary.csv", "docs/week7-data/paired_clip/per_event_paired.csv", "docs/week7-data/failure_analysis/failure_classification.csv",
              "docs/week7-data/live/live_sessions_summary.csv", "docs/week7-data/live_trial_cue_sheet.csv", "docs/final/comparison_table.csv"):
        if os.path.exists(os.path.join(REPO, f)):
            cp(os.path.join(REPO, f), os.path.join(out, "results", os.path.basename(f)))
    for f in ("figure1_recognition.png", "figure2_response_misses.png"):
        if os.path.exists(os.path.join(REPO, "docs/final/figures", f)):
            cp(os.path.join(REPO, "docs/final/figures", f), os.path.join(out, "figures", f))
    with open(os.path.join(out, "SOURCE_COMMIT.txt"), "w") as fh:
        fh.write(subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
    cp(os.path.join(REPO, "docs/week7-dataset-card.md"), os.path.join(out, "README.md"))
    write_sums(out)
    problems, n = verify(out)
    print(f"built {out}: {n} files, verify {'OK' if not problems else problems[:5]}")
    return 1 if problems else 0


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("out")
    b.add_argument("--insertion-clips", default=os.path.join(HOME, "Downloads/week7_work/insertion_clips"))
    b.add_argument("--original-clips", default=os.path.join(HOME, "Downloads/week5_work/clips"))
    b.add_argument("--scene2-clips", default=os.path.join(HOME, "Downloads/week7_work/scene2_clips")); b.add_argument("--photo-clips", default=os.path.join(HOME, "Downloads/week7_work/photo_clips"))
    b.add_argument("--include-original-clips", action="store_true"); b.add_argument("--include-photo-clips", action="store_true"); b.add_argument("--include-insertion-clips", action="store_true")
    v = sub.add_parser("verify"); v.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        return build(a)
    problems, n = verify(os.path.expanduser(a.out))
    print(f"{n} files listed; " + ("OK" if not problems else f"{len(problems)} problems: {problems[:10]}"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
