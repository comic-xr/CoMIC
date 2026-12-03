"""Edge inference server: receives JPEG frames over HTTP and returns detections.

Run on the edge machine (a laptop/desktop, ideally with a GPU):
    python edge_server.py --model yolov8m.pt --port 8000

Endpoint:
    POST /detect?imgsz=640   body = raw JPEG bytes (Content-Type: image/jpeg)
    -> {"detections": [...], "server_decode_ms": .., "server_inference_ms": .., "server_total_ms": ..}
"""
from __future__ import annotations

import argparse

import cv2
import numpy as np
import torch
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from ultralytics import YOLO

from common import device_info, now_ms, results_to_dicts

app = FastAPI(title="Edge object detection server")
STATE: dict = {}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": STATE.get("weights"), "device": STATE.get("device"), **device_info()}


@app.post("/detect")
async def detect(request: Request, imgsz: int = 640) -> dict:
    t_start = now_ms()
    body = await request.body()
    t0 = now_ms()
    frame = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="body is not a valid image")
    t1 = now_ms()
    res = STATE["model"].predict(frame, imgsz=imgsz, device=STATE["device"], verbose=False)[0]
    t2 = now_ms()
    dets = results_to_dicts(res)
    t3 = now_ms()
    return {
        "detections": dets,
        "model": STATE["weights"],
        "imgsz": imgsz,
        "request_bytes": len(body),
        "server_decode_ms": round(t1 - t0, 3),
        "server_inference_ms": round(t2 - t1, 3),
        "server_serialize_ms": round(t3 - t2, 3),
        "server_total_ms": round(t3 - t_start, 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolov8m.pt")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--device", default="cuda:0" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()

    STATE["weights"] = args.model
    STATE["device"] = args.device
    STATE["model"] = YOLO(args.model)
    # Warm up so the first request does not include model initialisation.
    dummy = np.zeros((480, 640, 3), np.uint8)
    for _ in range(3):
        STATE["model"].predict(dummy, device=args.device, verbose=False)
    print(f"Serving {args.model} on {args.device} at http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
