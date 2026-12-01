"""Verify the saved map and recompute summaries of the matched development replay."""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np

from reconstruct_map import reconstruct


HERE = Path(__file__).resolve().parent
SCORED_FRAMES = set(range(72, 360))
REGIONS = {f"{kind}_eye{eye}" for kind in ("full", "road", "hud", "hazard") for eye in (0, 1)}


def verify_map():
    expected = json.loads((HERE / "frame_180_expected_map.json").read_text(encoding="utf-8"))
    offsets, shift, rate_proxy = reconstruct(HERE / "replay_geometry.bin", HERE / "frame_180.packet")
    if offsets.shape != (expected["rows"], expected["columns"]):
        raise ValueError(f"Unexpected map dimensions: {offsets.shape}")
    np.testing.assert_array_equal(offsets.ravel(), expected["deltas"])
    if shift != expected["budget_shift"] or not math.isclose(
        rate_proxy, expected["rate_proxy"], abs_tol=1e-9
    ):
        raise ValueError(f"Unexpected map budget: shift={shift}, rate proxy={rate_proxy}")
    print(f"Map verified: {offsets.size:,} offsets, shift {shift:+d}, rate proxy {rate_proxy:.10f}")


def summarize_quality():
    rows = defaultdict(dict)
    with (HERE / "replay_frame_metrics.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            arm, region, frame = row["arm"], row["region"], int(row["frame"])
            if arm not in ("A", "B") or region not in REGIONS or frame not in SCORED_FRAMES:
                raise ValueError(f"Unexpected quality row: {arm} / {region} / {frame}")
            if frame in rows[region, arm]:
                raise ValueError(f"Duplicate quality row: {arm} / {region} / {frame}")
            mse = float(row["rgb_mse"])
            ssim = float(row["luma_ssim"]) if row["luma_ssim"] else None
            rows[region, arm][frame] = (mse, ssim)

    full_eye_ssim = {"A": [], "B": []}
    print("Region         MSE pairs   SSIM pairs   RGB MSE reduction   Luma SSIM A -> B")
    for region in sorted(REGIONS):
        baseline, regional = rows[region, "A"], rows[region, "B"]
        if not baseline or baseline.keys() != regional.keys():
            raise ValueError(f"Incomplete A/B quality rows for {region}")
        mse_a = mean(mse for mse, _ in baseline.values())
        mse_b = mean(mse for mse, _ in regional.values())
        paired_ssim = [
            (baseline[frame][1], regional[frame][1])
            for frame in sorted(baseline)
            if baseline[frame][1] is not None and regional[frame][1] is not None
        ]
        ssim_a = mean(a for a, _ in paired_ssim)
        ssim_b = mean(b for _, b in paired_ssim)
        print(f"{region:14} {len(baseline):9} {len(paired_ssim):12} {100 * (1 - mse_b / mse_a):18.2f}%   "
              f"{ssim_a:.6f} -> {ssim_b:.6f}")
        if region.startswith("full_"):
            if baseline.keys() != SCORED_FRAMES or len(paired_ssim) != len(SCORED_FRAMES):
                raise ValueError(f"Missing whole-eye data for {region}")
            full_eye_ssim["A"].append(ssim_a)
            full_eye_ssim["B"].append(ssim_b)

    print(f"Whole-eye luma SSIM: {mean(full_eye_ssim['A']):.6f} -> {mean(full_eye_ssim['B']):.6f}")


def summarize_payload():
    seen = set()
    total_a, total_b = 0, 0
    with (HERE / "replay_frame_bytes.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            frame = int(row["frame"])
            if frame in seen or frame not in SCORED_FRAMES:
                raise ValueError(f"Unexpected payload row for frame {frame}")
            seen.add(frame)
            total_a += int(row["A_bytes"])
            total_b += int(row["B_bytes"])
    if seen != SCORED_FRAMES:
        raise ValueError("Missing matched payload rows")
    print(f"Encoded payload: {total_a:,} -> {total_b:,} bytes "
          f"({100 * (1 - total_b / total_a):.2f}% fewer bits)")


if __name__ == "__main__":
    verify_map()
    summarize_quality()
    summarize_payload()
