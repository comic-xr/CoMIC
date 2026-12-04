# research/sweep/decode

Measures the live backend's per-frame H.264 decode cost on a given GPU. The
sweep holds that cost constant across configurations
([sweep/README.md](../README.md#what-is-measured)); this benchmark is where
the constant comes from (6.37 ms on the A10G, 4.28 ms on the RTX 3090).

| File | What it does |
| --- | --- |
| `bench.cpp` | Driver: feeds a raw Annex B H.264 file to the decoder one access unit at a time, as the WebRTC frame callback does, and times each `decode()` call. Prints one JSON object last |
| `build.sh` | Builds `decode_bench` from `bench.cpp` plus the `H264Decoder` class copied unchanged out of `cpp/follow-through-webrtc.cpp`, so the measured path is the live one (NVDEC, frame to system memory, NV12 to BGR on the CPU) |
| `make_stream.sh` | Makes the input: `burkelake8.MOV` re-encoded with FFmpeg as the phone sends it, H.264 4K60, no B-frames, capped at the app's 40 Mbit/s |

## Run it

Needs FFmpeg with libx264, the FFmpeg development libraries, OpenCV 4 and
`pkg-config`; NVDEC needs an NVIDIA GPU (without one the decoder falls back
to software and says so in its log line).

```bash
bash research/sweep/decode/make_stream.sh python/videos/train3/burkelake8.MOV /tmp/burkelake8.h264
bash research/sweep/decode/build.sh cpp/follow-through-webrtc.cpp /tmp/decode_bench
/tmp/decode_bench /tmp/burkelake8.h264 60      # 60 warm-up frames
```

In the sweep, each worker runs it once per GPU type and writes
`sweep/decode/<GPU>.json` to the bucket.
