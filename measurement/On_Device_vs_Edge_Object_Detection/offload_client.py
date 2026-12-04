"""Client that offloads frames to the edge server and measures end-to-end latency.

Latency is broken down into:
    encode_ms   - resize + JPEG encode on the client
    network_ms  - upload + download time (round trip minus server processing)
    server_ms   - decode + inference + serialisation on the edge server
    total_ms    - wall-clock time from raw frame to parsed detections

Example (sweep JPEG quality and resolution under a named network condition):
    python offload_client.py --server http://192.168.1.20:8000 \
        --quality 30 50 70 90 --resize 480 640 --network wifi_5ghz
"""
from __future__ import annotations

import argparse
import statistics

import cv2
import requests

from common import CsvLogger, default_images, jpeg_encode, list_images, now_ms, resize_keep_aspect


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", default="http://127.0.0.1:8000")
    ap.add_argument("--quality", nargs="+", type=int, default=[50, 90], help="JPEG qualities")
    ap.add_argument("--resize", nargs="+", type=int, default=[640], help="long side sent (px)")
    ap.add_argument("--imgsz", type=int, default=640, help="model input size on the server")
    ap.add_argument("--network", default="local", help="label for the network condition being tested")
    ap.add_argument("--images", default=None)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--out", default="edge_latency.csv")
    args = ap.parse_args()

    session = requests.Session()  # keep-alive, like a real streaming client
    info = session.get(f"{args.server}/health", timeout=args.timeout).json()
    print(f"Server: {info}")

    imgs = list_images(args.images, args.limit) if args.images else default_images(args.limit)
    frames = [cv2.imread(str(p)) for p in imgs]
    log = CsvLogger(args.out)

    for size in args.resize:
        for q in args.quality:
            for f in frames[: args.warmup]:
                session.post(f"{args.server}/detect", params={"imgsz": args.imgsz},
                             data=jpeg_encode(resize_keep_aspect(f, size), q),
                             headers={"Content-Type": "image/jpeg"}, timeout=args.timeout)
            totals = []
            for path, frame in zip(imgs, frames):
                t0 = now_ms()
                payload = jpeg_encode(resize_keep_aspect(frame, size), q)
                t1 = now_ms()
                try:
                    r = session.post(f"{args.server}/detect", params={"imgsz": args.imgsz}, data=payload,
                                     headers={"Content-Type": "image/jpeg"}, timeout=args.timeout)
                    r.raise_for_status()
                    body = r.json()
                    ok = True
                except requests.RequestException as e:
                    print(f"  request failed for {path.name}: {e}")
                    body, ok = {}, False
                t2 = now_ms()
                server_ms = body.get("server_total_ms", float("nan"))
                total = t2 - t0
                if ok:
                    totals.append(total)
                log.write({
                    "mode": "edge",
                    "network": args.network,
                    "model": info.get("model"),
                    "server_device": info.get("device"),
                    "imgsz": args.imgsz,
                    "resize": size,
                    "jpeg_quality": q,
                    "image": path.name,
                    "payload_kb": round(len(payload) / 1024, 2),
                    "encode_ms": round(t1 - t0, 3),
                    "server_ms": server_ms,
                    "server_inference_ms": body.get("server_inference_ms", float("nan")),
                    "network_ms": round((t2 - t1) - server_ms, 3) if ok else float("nan"),
                    "total_ms": round(total, 3),
                    "num_detections": len(body.get("detections", [])),
                    "ok": ok,
                })
            if totals:
                print(f"resize={size:4d} q={q:3d}  median={statistics.median(totals):7.1f} ms  "
                      f"p95={sorted(totals)[int(0.95 * (len(totals) - 1))]:7.1f} ms")
    log.close()
    print(f"Saved -> {args.out}")


if __name__ == "__main__":
    main()
