import importlib
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path

REQUIRED_PACKAGES = [("numpy", "numpy"), ("cv2", "opencv-python-headless"), ("dpkt", "dpkt"), ("matplotlib", "matplotlib")]
OPTIONAL_PACKAGES = [("pytest", "pytest")]
OPTIONAL_TOOLS = [
    ("ffmpeg", "Optional: lets E1 produce a single MP4 that contains the audio chirps."),
    ("tcpdump", "Used by you to record captures on the Mac (needs sudo)."),
    ("tshark", "Optional: Wireshark command line, handy for cross-checking this tool's analysis."),
]
MACOS_SHAPING_TOOLS = [
    ("dnctl", "macOS dummynet control (part of the macOS network shaping method)."),
    ("pfctl", "macOS packet filter control (part of the macOS network shaping method)."),
]


def check_package(module_name):
    try:
        module = importlib.import_module(module_name)
        return True, getattr(module, "__version__", "installed")
    except ImportError:
        return False, "missing"


def check_mp4_writer():
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False, "OpenCV not installed"
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "probe.mp4"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 64))
        opened = writer.isOpened()
        if opened:
            writer.write(np.zeros((64, 64, 3), dtype=np.uint8))
        writer.release()
        return opened and path.exists() and path.stat().st_size > 0, "mp4v writer {}".format("works" if opened else "failed")


def run_environment_check():
    results = []
    version = sys.version_info
    results.append(("python", version >= (3, 9), "{}.{}.{} (need 3.9+)".format(version.major, version.minor, version.micro), True))
    results.append(("platform", True, "{} {}".format(platform.system(), platform.release()), False))
    for module_name, package in REQUIRED_PACKAGES:
        ok, detail = check_package(module_name)
        results.append((package, ok, detail, True))
    for module_name, package in OPTIONAL_PACKAGES:
        ok, detail = check_package(module_name)
        results.append((package, ok, detail, False))
    ok, detail = check_mp4_writer()
    results.append(("mp4 video writing", ok, detail, True))
    for tool, note in OPTIONAL_TOOLS + MACOS_SHAPING_TOOLS:
        location = shutil.which(tool) or (str(Path("/usr/sbin") / tool) if (Path("/usr/sbin") / tool).exists() else None) or (str(Path("/sbin") / tool) if (Path("/sbin") / tool).exists() else None)
        results.append((tool, location is not None, location or "not found - " + note, False))
    results.append(("running as root", os.geteuid() != 0, "no (good)" if os.geteuid() != 0 else "YES - not recommended; this tool never needs you to run it as root", False))
    return results


def format_environment_report(results):
    lines = []
    for name, ok, detail, required in results:
        marker = "OK     " if ok else ("MISSING" if required else "absent ")
        lines.append("[{}] {:<22} {}".format(marker, name, detail))
    return "\n".join(lines)


def required_failures(results):
    return [name for name, ok, detail, required in results if required and not ok]
