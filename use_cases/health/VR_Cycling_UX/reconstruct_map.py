"""Rebuild the requested QP offsets from the replay geometry and region packet."""
import numpy as np

from replay_geometry import TAGS, geometry, read_packet, source_axis


def edge_distance(u, center, shift):
    lo = (1 - center) * (shift + 1) / 2
    hi = lo + center
    distance = np.zeros_like(u)
    if lo > 0:
        distance = np.maximum(distance, (lo - u) / lo)
    if hi < 1:
        distance = np.maximum(distance, (u - hi) / (1 - hi))
    return np.clip(distance, 0, 1)


def eye_blocks(g, packet, eye):
    foreground, background, pad, rectangles = packet
    # The replay geometry reader validates 32-pixel alignment in both eyes.
    cols, rows = g["width"] // 64, g["height"] // 32
    x = np.arange(cols + 1, dtype=np.float32) / cols
    y = np.arange(rows + 1, dtype=np.float32) / rows
    center_x, shift_x = center_y, shift_y = .5, 0
    if g["foveated"]:
        x_axis, y_axis = [np.asarray(g[k], dtype=np.float32) for k in ("x", "y")]
        x = source_axis(x, x_axis) if eye == 0 else 1 - source_axis(1 - x, x_axis)
        y = source_axis(y, y_axis)
        center_x, shift_x = x_axis[:2]
        center_y, shift_y = y_axis[:2]
    left, right = x[:-1], x[1:]
    top, bottom = y[:-1, None], y[1:, None]
    cx = (left + right) / 2
    dx = edge_distance(cx if eye == 0 else 1 - cx, center_x, shift_x)
    dy = edge_distance((top + bottom) / 2, center_y, shift_y)
    distance = np.maximum(dx, dy)
    base = background * (1 - .5 * distance**2 * (3 - 2 * distance))
    protection = np.zeros((rows, cols), dtype=np.float32)
    area = (right - left) * (bottom - top)

    for x0, y0, x1, y1, region_eye, kind in rectangles:
        if region_eye != eye:
            continue
        tag = kind & 255
        importance = (kind >> 16) / 65535 if kind & 0x100 else 1
        if tag in (TAGS["road"], TAGS["hazard"]):
            importance = 1
        if tag == TAGS["road"]:
            def overlap(margin):
                width = np.maximum(0, np.minimum(right, x1 + margin) - np.maximum(left, x0 - margin))
                height = np.maximum(0, np.minimum(bottom, y1 + margin) - np.maximum(top, y0 - margin))
                return np.divide(width * height, area, out=np.zeros_like(area), where=area > 0)
            coverage = np.maximum(overlap(0), .25 * overlap(pad))
        else:
            gap_x = np.maximum(x0 - right, left - x1)
            gap_y = np.maximum(y0 - bottom, top - y1)
            gap = np.maximum(0, np.maximum(gap_x, gap_y))
            coverage = np.maximum(0, 1 - gap / pad) if pad > 0 else (gap == 0)
        protection = np.maximum(protection, np.clip(coverage, 0, 1) * importance)
    return protection, base + (foreground - base) * protection


def reconstruct(geometry_path, packet_path):
    """Return the stereo map in encoder scan order, common QP shift and rate proxy."""
    g, packet = geometry(geometry_path), read_packet(packet_path)
    eyes = [eye_blocks(g, packet, eye) for eye in (0, 1)]
    protection, weight = [np.hstack(fields) for fields in zip(*eyes)]
    if packet[0] == packet[1] or np.float32(protection.mean(dtype=np.float64)) >= .99999:
        return np.zeros_like(weight, dtype=np.int8), 0, 1.0
    relative = weight / np.float32(weight.mean(dtype=np.float64))
    request = -6 * np.log2(relative)
    rounded = np.copysign(np.floor(np.abs(request) + .5), request)
    initial = np.clip(rounded, -12, 12).astype(np.int16)
    for shift in range(1, 25):
        offsets = np.minimum(initial + shift, 12)
        proxy = np.mean(np.exp2(-offsets.astype(np.float64) / 6))
        if proxy <= 1:
            return offsets.astype(np.int8), shift, float(proxy)
    raise ValueError("No admissible common shift for the bounded map")
