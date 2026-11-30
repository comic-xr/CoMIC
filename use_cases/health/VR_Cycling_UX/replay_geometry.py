"""Read the recorded stereo geometry and frame region packet."""

import struct
from pathlib import Path

import numpy as np


TAGS = {"road": 1, "hud": 2, "hazard": 4}


def geometry(path):
    data = Path(path).read_bytes()
    if len(data) != 56:
        raise ValueError("Geometry is not the 56-byte replay format")
    magic, version, width, height, block, foveated, *axes = struct.unpack("<6I8f", data)
    if (magic != 0x31525047 or version != 1 or block != 32 or foveated not in (0, 1)
            or width % 64 or height % 32 or not 0 < width <= 8192 or not 0 < height <= 8192):
        raise ValueError("Unsupported replay geometry")
    for center, shift, ratio, size in (axes[:4], axes[4:]):
        if not np.isfinite([center, shift, ratio, size]).all() or not (0 <= center <= 1 and -1 <= shift <= 1 and 1 <= ratio <= 16 and 0 < size <= 1):
            raise ValueError("Invalid foveation axis")
    return dict(width=width, height=height, foveated=bool(foveated), x=axes[:4], y=axes[4:])


def read_packet(path):
    data = Path(path).read_bytes()
    if len(data) != 1600:
        raise ValueError("Region packet is not 1600 bytes")
    magic, version, size, pid, sequence, qpc, frequency, frame, count, important, background, age, padding = struct.unpack_from("<4I3Q2I4f", data)
    if (magic != 0x31414246 or version != 1 or size != 1600 or not pid or not sequence or not qpc or not frequency
            or not 0 < count <= 64 or not np.isfinite([important, background, age, padding]).all()
            or not 1 <= background <= important <= 100 or not 1 <= age <= 100 or not 0 <= padding <= .2):
        raise ValueError("Invalid region packet")
    values = []
    for i in range(count):
        left, top, right, bottom, eye, kind = struct.unpack_from("<4f2I", data, 64 + i * 24)
        if eye > 1 or not np.isfinite([left, top, right, bottom]).all() or not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Invalid region bounds")
        values.append((left, top, right, bottom, eye, kind))
    return important, background, padding, values


def source_axis(encoded, axis):
    """ALVR inverse sampling lookup, including quadratic edge transitions."""
    center, shift, ratio, size_ratio = axis
    u = np.clip(encoded / size_ratio, 0, 1)
    c0 = (1 - center) * .5
    c1 = (ratio - 1) * c0 * (shift + 1) / ratio
    c2 = (ratio - 1) * center + 1
    lo, hi = c0 * (shift + 1) / c2, c0 * (shift - 1) / c2 + 1
    result = u * c2 / ratio + c1
    if lo > 0:
        g = u / lo
        result = np.where(u < lo, g * result + (1 - g) * u * c2, result)
    if hi < 1:
        g = (1 - u) / (1 - hi)
        result = np.where(u > hi, g * result + (1 - g) * ((u - 1) * c2 + 1), result)
    return result
