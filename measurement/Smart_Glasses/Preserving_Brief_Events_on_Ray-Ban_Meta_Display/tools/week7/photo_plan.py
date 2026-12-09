#!/usr/bin/env python3
"""Turn a bottle photo + a same-scene no-bottle photo into an insertion plan (Week 7, T1b).

Usage:
  python3 -I photo_plan.py make PLAN_IN.json BOTTLE.jpg CONTROL.jpg PLAN_OUT.json [--dataset NAME] [--box L,T,R,B [--align]]
  python3 -I photo_plan.py selftest

What it does: both photographs are cover-cropped to the footage size with the SAME function the insertion pipeline uses
(`insert_event.fit_cover`), so the box is in the coordinates the composite mode needs. The box is the bounding box of the region
that differs between the two photographs (absolute colour difference, 5x5 blur, threshold 30/255, one morphological opening,
margin 8 % of the box), i.e. the bottle and its shadow. It needs the camera not to move between the two photographs; if it did,
or the light changed, the changed area is large and spread out and the command REFUSES (exit 2) instead of guessing.
It never runs the detector: the box is chosen from the pixels, not from model output.
Checks (all must pass): changed area 0.4 %..45 % of the frame; the box covers >= 80 % of the changed pixels and they fill >= 25 % of it; box not touching the
frame edge (>= 4 px); box >= 40 px in both directions. Always run `insert_event.py preview` on the output and look at the box.
"""
import json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import insert_event as ie  # noqa: E402

THRESH = 30
MARGIN = 0.08
MIN_AREA, MAX_AREA = 0.004, 0.45
MIN_COVER = 0.80
MIN_FILL = 0.25


def changed_mask(a, b):
    from PIL import Image, ImageFilter
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2).astype(np.uint8)
    d = np.asarray(Image.fromarray(d).filter(ImageFilter.BoxBlur(2)))
    m = Image.fromarray(((d > THRESH) * 255).astype(np.uint8))
    m = m.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    return np.asarray(m) > 0


def find_box(bottle, control):
    """Returns (box [l,t,r,b], stats dict) or raises ValueError with the reason."""
    h, w = bottle.shape[:2]
    m = changed_mask(bottle, control)
    frac = float(m.mean())
    if frac < MIN_AREA:
        raise ValueError("the two photographs are nearly identical (changed area %.2f %%): is the bottle in the first photo?" % (100 * frac))
    if frac > MAX_AREA:
        raise ValueError("%.1f %% of the frame differs: the camera moved or the light changed; retake both photographs from a fixed position" % (100 * frac))
    ys, xs = np.where(m)
    l, r, t, b = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    mw, mh = int(round((r - l) * MARGIN)), int(round((b - t) * MARGIN))
    l, t, r, b = max(0, l - mw), max(0, t - mh), min(w, r + mw), min(h, b + mh)
    inside = float(m[t:b, l:r].sum()) / float(m.sum())
    if inside < MIN_COVER:
        raise ValueError("only %.0f %% of the changed pixels lie in one box: the change is spread over the frame (camera moved?); retake" % (100 * inside))
    fill = float(m[t:b, l:r].sum()) / float((r - l) * (b - t))
    if fill < MIN_FILL:
        raise ValueError("the changed pixels fill only %.0f %% of their bounding box: there are several separate changes (people, shadows, a second object?); retake" % (100 * fill))
    if r - l < 40 or b - t < 40:
        raise ValueError("box %dx%d px is too small" % (r - l, b - t))
    if l < 4 or t < 4 or r > w - 4 or b > h - 4:
        raise ValueError("the bottle touches the frame edge after the centre-crop to %dx%d: keep it fully inside and away from the edges" % (w, h))
    return [l, t, r, b], {"changed_area_frac": round(frac, 4), "changed_in_box_frac": round(inside, 4), "box_fill_frac": round(fill, 4), "box_wh": [r - l, b - t], "frame_wh": [w, h]}


def align_control(bottle, control, bottle_zone=None, ignore=None):
    """Translation that maps the control photograph onto the bottle photograph (ECC on blurred grey, translation only), computed on the
    background only: the bottle zone and the ignore zones (phone, hand; boxes l,t,r,b in the cropped frame) are masked out and the blank upper wall is skipped.
    Returns (aligned control, (dx, dy), ecc score). Only a shift is corrected; the photograph is not otherwise changed."""
    import cv2
    h, w = bottle.shape[:2]
    g = lambda im: cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY), (0, 0), 2).astype(np.float32)
    mask = np.full((h, w), 255, np.uint8)
    mask[: int(h * 0.25)] = 0
    for z in ([bottle_zone] if bottle_zone else []) + list(ignore or []):
        l, t, r, b = z
        mask[t:b, l:r] = 0
    warp = np.eye(2, 3, dtype=np.float32)
    cc, warp = cv2.findTransformECC(g(bottle), g(control), warp, cv2.MOTION_TRANSLATION,
                                    (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), mask, 5)
    out = cv2.warpAffine(control, warp, (w, h), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    return out, (float(warp[0, 2]), float(warp[1, 2])), float(cc)


def make(plan_in, bottle_jpg, control_jpg, plan_out, dataset=None, keep_root=False, manual_box=None, align=False):
    from PIL import Image
    plan = json.load(open(plan_in))
    root = os.path.expanduser(plan["clips_root"])
    base = plan["bases"][0]["clip"]
    with open(os.path.join(root, base, "manifest.json")) as f:
        man = json.load(f)
    w, h = man["width"], man["height"]
    paths = [os.path.abspath(os.path.expanduser(p)) for p in (bottle_jpg, control_jpg)]
    imgs = [ie.fit_cover(ie.load_photo(p), w, h) for p in paths]  # load_photo applies the EXIF orientation
    align_note = ""
    if align and manual_box:
        from PIL import Image
        l, t, r, b = manual_box
        zone = (max(0, l - 20), max(0, t - 20), min(imgs[0].shape[1], r + 20), min(imgs[0].shape[0], b + 20))
        aligned, (dx, dy), cc = align_control(imgs[0], imgs[1], zone, [(0, imgs[0].shape[0] * 3 // 4 - 60, 200, imgs[0].shape[0])])
        ap = os.path.splitext(paths[1])[0] + "_aligned.png"
        Image.fromarray(aligned).save(ap)   # same size as the footage: cover-cropping it again is the identity
        paths[1] = ap; imgs[1] = aligned
        align_note = " Control shifted by (%.1f, %.1f) px (ECC translation, score %.3f) to line up with the bottle photograph; nothing else changed." % (dx, dy, cc)
        print("aligned control:", ap, "shift", (round(dx, 1), round(dy, 1)), "ecc", round(cc, 3))
    if manual_box:
        # The camera moved between the photographs, so the pixel difference cannot find the bottle: the box is set by eye (in the
        # 504x896 cover-cropped frame) and the plan says so. The control is then only an approximately aligned view of the scene.
        box, stats = [int(v) for v in manual_box], {"box_source": "set by hand after looking at the cropped photograph (camera moved between the photographs)"}
    else:
        box, stats = find_box(imgs[0], imgs[1])
    plan["sources"] = {
        "bottle": {"image": paths[0], "box": box, "why": ("user photograph with the bottle; box set by hand (camera moved between the photographs)" if manual_box else "user photograph with the bottle; box = region that differs from the control photograph (pixel difference, no detector)")},
        "control": {"image": paths[1], "box": box, "why": "same scene without the bottle, same box" + align_note},
    }
    plan["dataset"] = dataset or "w7_insertion_photo_v1"
    plan["note"] = ("SUPPLEMENTARY dataset. The inserted stills are USER PHOTOGRAPHS (bottle / same scene without the bottle), centre-cropped to the footage size. "
                    "Base footage = segments of bottle-absent DEVELOPMENT recordings. Held-out clips are not used. Box derived by photo_plan.py: %s" % json.dumps(stats))
    with open(plan_out, "w") as f:
        json.dump(plan, f, indent=1)
    print("box", box, stats)
    print("wrote", plan_out, "- now run: insert_event.py preview", plan_out, "OUT.png   and LOOK at the box")
    return box, stats


def selftest():
    rng = np.random.RandomState(1)
    scene = (rng.rand(896, 504, 3) * 60 + 80).astype(np.uint8)
    with_bottle = scene.copy()
    with_bottle[300:640, 180:260] = (30, 160, 60)
    box, st = find_box(with_bottle, scene)
    assert box[0] <= 180 and box[2] >= 260 and box[1] <= 300 and box[3] >= 640, box
    print("selftest ok", box, st)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["selftest"]:
        selftest()
    elif a[:1] == ["make"] and len(a) >= 5:
        ds = a[a.index("--dataset") + 1] if "--dataset" in a else None
        mb = [int(v) for v in a[a.index("--box") + 1].split(",")] if "--box" in a else None
        try:
            make(a[1], a[2], a[3], a[4], ds, manual_box=mb, align="--align" in a)
        except ValueError as e:
            print("REFUSED:", e); sys.exit(2)
    else:
        print(__doc__); sys.exit(1)
