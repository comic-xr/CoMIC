#!/usr/bin/env python3
"""Add the test-only control pies (pie run 2) to your DxR app, by copying your working pie spec (the video-game pie).

    python3 control_test/make_dxr_pie_specs.py --package ~/Projects/DxRChartsApp/Packages/com.vlm.dxrcharts --dry-run
    python3 control_test/make_dxr_pie_specs.py --package ~/Projects/DxRChartsApp/Packages/com.vlm.dxrcharts

For each control pie (default: pieany_control_G pieany_control_H pieany_control_I):
  1. copies ground_truth/control/dxr/<chart>.csv to <package>/Charts~/DxRData/<chart>.csv
  2. writes the new data in the SAME columns as your pie's data file (category, start/end angles, label, values), so the
     copied spec keeps its field names; then swaps in the data file, title, legend title and colour-scale categories
  3. adds the chart to <package>/Charts~/DxRSpecs/charts.json (backup: charts.json.bak)
Then in Unity: DxR Charts > Copy charts to StreamingAssets, and DxR Charts > 4. Build and Run on Quest.
If it cannot find your pie spec, give it with --template <path to the pie spec .json>.
"""
import argparse
import copy
import csv
import glob
import json
import math
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CTRL = os.path.join(ROOT, "ground_truth", "control")
EXTRA_COLOURS = ["#4fc3f7", "#b388ff", "#ff8a65", "#aed581", "#ffffff", "#90a4ae"]


def replace_fields(obj, mapping):
    if isinstance(obj, dict):
        return {k: replace_fields(v, mapping) for k, v in obj.items()}
    if isinstance(obj, list):
        return [replace_fields(v, mapping) for v in obj]
    return mapping.get(obj, obj) if isinstance(obj, str) else obj


def is_pie(path, spec):
    mark = spec.get("mark")
    mark = mark.get("type") if isinstance(mark, dict) else mark
    url = ((spec.get("data") or {}).get("url") or "").lower()
    return "control" not in os.path.basename(path) and (
        mark in ("arc", "pie", "radial") or "pie" in os.path.basename(path).lower() or "vgsales" in url or "genre" in url)


def find_pie_spec(specs_dir, given):
    paths = [os.path.expanduser(given)] if given else sorted(glob.glob(os.path.join(specs_dir, "*.json")))
    for p in paths:
        if os.path.basename(p) == "charts.json":
            continue
        try:
            spec = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if given or is_pie(p, spec):
            return p, spec
    raise SystemExit(f"No pie spec found in {specs_dir}. Run again with --template <your pie spec .json>")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", required=True, help="the DxR package folder (the one that contains Charts~)")
    ap.add_argument("--charts", nargs="+", default=["pieany_control_G", "pieany_control_H", "pieany_control_I", "pieany_control_J"])
    ap.add_argument("--template", help="your working pie spec, if it is not found automatically")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    pkg = os.path.expanduser(a.package)
    specs_dir, data_dir = os.path.join(pkg, "Charts~", "DxRSpecs"), os.path.join(pkg, "Charts~", "DxRData")
    for d in (specs_dir, data_dir):
        if not os.path.isdir(d):
            raise SystemExit(f"Not found: {d}  (give --package the folder that contains Charts~)")
    man = json.load(open(os.path.join(CTRL, "MANIFEST_pie.json")))["charts"]
    src_path, base = find_pie_spec(specs_dir, a.template)
    base_url = base["data"]["url"]
    old_cols = next(csv.reader(open(os.path.join(data_dir, base_url), encoding="utf-8")))
    enc = base.get("encoding", {})
    used = {ch: e["field"] for ch, e in enc.items() if isinstance(e, dict) and e.get("field")}
    cat_ch = next((c for c in ("color", "detail", "label", "text", "shape") if c in used), None)
    cat = used[cat_ch] if cat_ch else old_cols[0]
    nums = [f for f in dict.fromkeys(used.values()) if f != cat]
    print(f"template: {os.path.relpath(src_path, pkg)}  (data {base_url}, columns {old_cols})")
    print(f"template fields: category={cat} (channel {cat_ch}), values={nums}, channels={used}")

    list_path = os.path.join(specs_dir, "charts.json")
    listing = json.load(open(list_path, encoding="utf-8")) if os.path.exists(list_path) else None
    trows = list(csv.DictReader(open(os.path.join(data_dir, base_url), encoding="utf-8")))
    print("template data (first rows):")
    for r in trows[:3]:
        print("  ", r)
    num = lambda v: float(str(v).strip().rstrip("%"))
    def numeric(col):
        try:
            [num(r[col]) for r in trows]; return True
        except (ValueError, TypeError):
            return False
    start_f = (enc.get("startangle") or {}).get("field")
    end_f = (enc.get("endangle") or {}).get("field")
    full = max(num(r[end_f]) for r in trows) if end_f and numeric(end_f) else 360.0
    full = 360.0 if full > 100.5 else 100.0 if full > 6.3 else 6.283185307 if full > 1.01 else 1.0
    first_start = num(trows[0][start_f]) if start_f and numeric(start_f) else 0.0
    print(f"angles: start field {start_f}, end field {end_f}, full circle = {full:g}, first slice starts at {first_start:g}")

    for name in a.charts:
        info = man[name]
        rows = list(csv.reader(open(os.path.join(CTRL, "dxr", f"{name}.csv"), encoding="utf-8")))[1:]
        names, shares = [r[0] for r in rows], [float(r[1]) for r in rows]
        tot = sum(shares)
        out, acc = [], 0.0
        for nm, sh in zip(names, shares):
            a0 = first_start + acc / tot * full; acc += sh; a1 = first_start + acc / tot * full
            row = {}
            for c in old_cols:
                t0 = trows[0][c]
                if c == cat or (not numeric(c) and c != start_f and c != end_f and all(r[c] == r[cat] for r in trows)):
                    row[c] = nm
                elif c == start_f:
                    row[c] = round(a0, 4)
                elif c == end_f:
                    row[c] = round(a1, 4)
                elif str(t0).strip().endswith("%"):
                    row[c] = f"{sh:g}%"
                elif numeric(c):
                    row[c] = sh
                else:
                    row[c] = nm
            out.append(row)
        spec = copy.deepcopy(base)
        spec["data"]["url"] = f"{name}.csv"
        cols_out = list(old_cols)
        flat = bool(info.get("horizontal"))       # J: the disc lies flat, like a table top (each slice turned 90° about x)
        if flat:
            spec["encoding"]["xrotation"] = {"value": "90"}
        if info.get("exploded"):                  # dissected disc: move each slice out from the centre along its middle
            e = spec["encoding"]
            try:
                cx, cy = float(e["x"]["value"]), float(e["y"]["value"])
                cz = float((e.get("z") or {}).get("value", 0))
                rad = float((e.get("radius") or {}).get("value", 250))
            except (KeyError, TypeError, ValueError):
                raise SystemExit("This pie spec has no fixed x/y/radius values, so the dissected pie J cannot be made: send this to Claude")
            d = info["exploded"] * rad
            up, up_c = ("slice_z", cz) if flat else ("slice_y", cy)   # flat: a slice's 'up' points away from you (z)
            for r in out:
                mid = math.radians((float(r[start_f]) + float(r[end_f])) / 2 * 360.0 / full)
                r["slice_x"] = round(cx + d * math.sin(mid), 2)
                r[up] = round(up_c + d * math.cos(mid), 2)
            cols_out += ["slice_x", up]
            e["x"] = {"field": "slice_x", "type": "quantitative", "scale": {"type": "none"}}
            e["z" if flat else "y"] = {"field": up, "type": "quantitative", "scale": {"type": "none"}}
        if info.get("thickness") and isinstance(spec["encoding"].get("thickness"), dict):
            spec["encoding"]["thickness"] = {"value": str(info["thickness"])}
        spec["title"] = info["title"]
        if cat_ch:
            e = spec["encoding"][cat_ch]
            e.setdefault("legend", {})["title"] = info["legend_title"]
            sc = e.get("scale", {})
            if "domain" in sc:
                sc["domain"] = names
            for key in ("scheme", "range"):
                if isinstance(sc.get(key), list) and len(sc[key]) < len(names):
                    sc[key] = (sc[key] + EXTRA_COLOURS)[:len(names)]
        out_spec = os.path.join(specs_dir, f"{name}.json")
        print(f"\n{name}: {info['title']} ({len(rows)} slices) - data file {name}.csv:")
        print("  " + ",".join(cols_out))
        for r in out:
            print("  " + ",".join(str(r[c]) for c in cols_out))
        if not a.dry_run:
            with open(os.path.join(data_dir, f"{name}.csv"), "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=cols_out); w.writeheader(); w.writerows(out)
            json.dump(spec, open(out_spec, "w", encoding="utf-8"), indent=2)
        if listing is not None:
            items = listing.get("charts", listing) if isinstance(listing, dict) else listing
            base_name = os.path.splitext(os.path.basename(src_path))[0]
            if not any(name in (i if isinstance(i, str) else json.dumps(i)) for i in items):
                tmpl = next((i for i in items if base_name in (i if isinstance(i, str) else json.dumps(i))), items[-1])
                items.append(tmpl.replace(base_name, name) if isinstance(tmpl, str)
                             else json.loads(json.dumps(tmpl).replace(base_name, name).replace(base_url, f"{name}.csv")))
    if listing is not None and not a.dry_run:
        shutil.copy(list_path, list_path + ".bak")
        json.dump(listing, open(list_path, "w", encoding="utf-8"), indent=2)
        print(f"\ncharts.json updated (backup: charts.json.bak)")
    elif listing is None:
        print("\nNo charts.json found: add the new spec names to the chart list your app reads.")
    print("\nNext in Unity: DxR Charts > Copy charts to StreamingAssets, then DxR Charts > 4. Build and Run on Quest."
          if not a.dry_run else "\n(dry run: nothing written)")


if __name__ == "__main__":
    main()
