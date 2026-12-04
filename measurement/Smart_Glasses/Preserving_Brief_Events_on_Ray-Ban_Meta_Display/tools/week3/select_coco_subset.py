#!/usr/bin/env python3
"""Detector-blind, reproducible selection of a small COCO val2017 subset (annotations only).

Usage: python3 -I select_coco_subset.py instances_val2017.json [--head] > selection.json

Rule (v1), using ONLY COCO annotations. No model output is ever read:
  Positive: exactly ONE annotation of category 44 'bottle' in the image (the proposal uses a single
    target per scene), that annotation has iscrowd=0, bbox width and height >= 80 px, bbox area is
    8%..50% of the image area, and the bbox keeps >= 4 px from every image edge (not cut off).
  Control: NO annotation of bottle (44), wine glass (46), cup (47) or vase (86) in the image, and at
    least one annotation of any category (a non-empty scene). The extra exclusions guard against
    unannotated look-alike objects; they make controls somewhat easier, which the report must state.
  Order: candidates sorted by sha256("rbsched-week3-v1:<image_id>") ascending; the first N_POS positives and
    first N_CTRL controls are taken. Nothing is tried and kept/discarded after seeing detector scores.
--head additionally issues HTTP HEAD requests (no image download) to report each file's exact size.
"""
import hashlib, json, sys, urllib.request

BOTTLE, LOOKALIKES = 44, {44, 46, 47, 86}
N_POS, N_CTRL = 12, 6
SALT = "rbsched-week3-v1:"

def key(image_id):
    return hashlib.sha256((SALT + str(image_id)).encode()).hexdigest()

def main(path, head):
    d = json.load(open(path))
    imgs = {i["id"]: i for i in d["images"]}
    by_img = {}
    for a in d["annotations"]:
        by_img.setdefault(a["image_id"], []).append(a)
    pos, ctrl = [], []
    for iid, im in imgs.items():
        anns = by_img.get(iid, [])
        bottles = [a for a in anns if a["category_id"] == BOTTLE]
        if len(bottles) == 1:
            b = bottles[0]
            x, y, w, h = b["bbox"]
            frac = w * h / (im["width"] * im["height"])
            if (b["iscrowd"] == 0 and w >= 80 and h >= 80 and 0.08 <= frac <= 0.50
                    and x >= 4 and y >= 4 and x + w <= im["width"] - 4 and y + h <= im["height"] - 4):
                pos.append((key(iid), iid, b, frac))
        elif anns and not any(a["category_id"] in LOOKALIKES for a in anns):
            ctrl.append((key(iid), iid, None, 0.0))
    pos.sort(); ctrl.sort()
    out = {"rule": "v1 (see script docstring)", "salt": SALT, "source_json": path,
           "candidates": {"positive": len(pos), "control": len(ctrl)}, "images": []}
    for label, lst, n in (("positive", pos, N_POS), ("control", ctrl, N_CTRL)):
        for rank, (k, iid, b, frac) in enumerate(lst[:n]):
            im = imgs[iid]
            row = {"label": label, "rank": rank, "image_id": iid, "file_name": im["file_name"],
                   "width": im["width"], "height": im["height"], "license": im["license"],
                   "url": "http://images.cocodataset.org/val2017/" + im["file_name"],
                   "annotation_count": len(by_img.get(iid, [])), "sort_key": k}
            if b:
                row.update({"bottle_annotation_id": b["id"], "bottle_bbox_xywh": b["bbox"], "iscrowd": b["iscrowd"],
                            "bottle_area_px": b["area"], "bbox_fraction_of_image": round(frac, 4)})
            else:
                row.update({"bottle_annotation_id": None, "iscrowd": None,
                            "categories_present": sorted({imgs and next(c["name"] for c in d["categories"] if c["id"] == a["category_id"]) for a in by_img[iid]})})
            if head:
                with urllib.request.urlopen(urllib.request.Request(row["url"], method="HEAD"), timeout=30) as r:
                    row["content_length"] = int(r.headers["Content-Length"])
            out["images"].append(row)
    json.dump(out, sys.stdout, indent=1)
    print()

if __name__ == "__main__":
    main(sys.argv[1], "--head" in sys.argv)
