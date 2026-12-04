"""Detector wrappers and cost model.

Accuracy and latency constants come from the project's measurements
(report, Sec. on detectors). `run_yolo` shows how detections are produced
with Ultralytics YOLOv8; the policy sweep itself only needs the constants.
"""
LOCAL = dict(name="yolov8n", map50_95=0.447, latency_ms=82.0)   # on-device
EDGE = dict(name="yolov8x", map50_95=0.647, latency_ms=25.0)    # edge GPU (modelled)
UPLOAD_MS = 8.0   # encode + uplink transfer overhead added to the RTT (assumption)


def run_yolo(weights: str, image_path: str):
    """Run a YOLOv8 model on one image (requires `pip install ultralytics`)."""
    from ultralytics import YOLO
    return YOLO(weights)(image_path, verbose=False)[0].boxes


def offload_latency(rtt_ms: float) -> float:
    return rtt_ms + UPLOAD_MS + EDGE["latency_ms"]
