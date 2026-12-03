#!/usr/bin/env python3
"""Control test for pies (pie run 2): four brand-new pie charts (J is a dissected 3D disc) about other topics, with RANDOM shares that exist
nowhere else (not online, not in training). Build them in DxR like the video-game pie, record them on the Quest, and
test the model on them. If it reads them as well as the video-game pie, it reads pies - it does not recall data.

    python3 control_test/make_control_pies.py       # writes ground_truth/control/pieany_control_*.csv + previews + manifest

Outputs
  ground_truth/control/pieany_control_G.csv ...  truth tables, header Category,Share_percent (used ONLY by the scorer)
  ground_truth/control/dxr/pieany_control_G.csv  the same data with DxR-style columns (e.g. brand,share)
  ground_truth/control/preview_pieany_*.png      how each pie should look (to check the DxR build)
  ground_truth/control/MANIFEST_pie.json         seed, design and sha256 of every truth file

Commit MANIFEST_pie.json to GitHub BEFORE recording: its timestamp and hashes prove the truth tables were fixed before
the model ever saw the videos. The category names below are banned from training by --strict.
"""
import csv
import datetime
import hashlib
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "ground_truth", "control")
SEED = 20261121

DESIGNS = {
    "pieany_control_G": {"what": "smartphone market share by brand, 6 slices, fairly even",
                         "names": ["Orvex", "Kalino", "Tessar", "Brimo", "Quell", "Zanthe"], "style": "even",
                         "legend": "Brand", "title": "Smartphone market share by brand", "dxr": ["brand", "share"]},
    "pieany_control_H": {"what": "electricity mix by source, 7 slices, one big and some small",
                         "names": ["Solar", "Wind", "Hydro", "Nuclear", "Gas", "Coal", "Biomass"], "style": "lopsided",
                         "legend": "Source", "title": "Electricity mix by source", "dxr": ["source", "share"]},
    "pieany_control_I": {"what": "harder: household budget by category, 9 slices, several small ones",
                         "names": ["Housing", "Groceries", "Transport", "Health", "Leisure", "Savings", "Utilities", "Education",
                                   "Clothing"], "style": "mixed", "legend": "Category", "title": "Household budget by category",
                         "dxr": ["category", "share"]},
    "pieany_control_J": {"what": "dissected 3D disc (upright): website traffic by channel, 7 slices pulled apart, thick disc",
                         "names": ["Search", "Social", "Email", "Direct", "Referral", "Ads", "Video"], "style": "mixed",
                         "legend": "Channel", "title": "Website traffic by channel", "dxr": ["channel", "share"],
                         "exploded": 0.12, "thickness": 140},
}


def shares(rng, n, style):
    """Random shares (one decimal) that add up to exactly 100, every slice at least 3 % so it can be seen."""
    while True:
        if style == "even":
            w = [rng.uniform(0.6, 1.5) for _ in range(n)]
        elif style == "lopsided":
            w = [rng.uniform(2.2, 3.2)] + [rng.uniform(0.25, 1.2) for _ in range(n - 1)]
        else:
            w = [rng.uniform(0.25, 1.6) for _ in range(n)]
        s = [round(x / sum(w) * 100, 1) for x in w]
        s[s.index(max(s))] = round(s[s.index(max(s))] + 100 - sum(s), 1)
        if min(s) >= 3.0 and len(set(s)) == n:
            return s


def preview(name, d, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5.5), dpi=110)
    ax.pie([r[1] for r in rows], labels=[f"{r[0]} {r[1]:g}%" for r in rows], startangle=90, counterclock=False,
           explode=[d.get("exploded", 0)] * len(rows))
    ax.set_title(f"{name}: {d['title']}", fontsize=10); ax.set_aspect("equal")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, f"preview_{name}.png")); plt.close(fig)


def main():
    os.makedirs(os.path.join(OUT, "dxr"), exist_ok=True)
    manifest = {"created": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "seed": SEED,
                "purpose": "control pie charts with random shares for the any-pie test (pie run 2)", "charts": {}}
    for k, (name, d) in enumerate(DESIGNS.items()):
        rng = random.Random(SEED + k)
        names = list(d["names"])
        rng.shuffle(names)
        rows = sorted(zip(names, shares(rng, len(names), d["style"])), key=lambda r: -r[1])
        path = os.path.join(OUT, f"{name}.csv")
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["Category", "Share_percent"]); w.writerows(rows)
        with open(os.path.join(OUT, "dxr", f"{name}.csv"), "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(d["dxr"]); w.writerows(rows)
        preview(name, d, rows)
        manifest["charts"][name] = {"design": d["what"], "title": d["title"], "legend_title": d["legend"], "categories": d["names"],
                                    "dxr_columns": d["dxr"], "values": len(rows),
                                    **{k: d[k] for k in ("exploded", "thickness", "horizontal") if k in d},
                                    "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest()}
        print(f"{name}: {len(rows)} slices ({', '.join(f'{a} {b:g}' for a, b in rows)}) -> {os.path.relpath(path, ROOT)}")
    json.dump(manifest, open(os.path.join(OUT, "MANIFEST_pie.json"), "w"), indent=2)
    print("manifest ->", os.path.relpath(os.path.join(OUT, "MANIFEST_pie.json"), ROOT))


if __name__ == "__main__":
    main()
