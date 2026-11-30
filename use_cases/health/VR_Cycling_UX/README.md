# Keeping Up with the Ride: Motion-Aware Compression for Wireless VR Cycling

<p align="center">
  <a href="https://www.ahnafnafee.dev/research/wireless-vr-cycling-compression">
    <img src="./wireless-vr-cycling-rider-teaser.jpg" width="880" alt="A pilot rider wearing a Meta Quest 3 on a stationary bike, an illustration of how the encoder assigns more precision to the road and cockpit, and a headset view of the Pedaltopia course.">
  </a>
</p>

<p align="center">
  <a href="https://www.ahnafnafee.dev/research/wireless-vr-cycling-compression"><strong>Research post and interactive demo</strong></a> ·
  <a href="./CS692_Final_Project_Report.pdf">Report</a> ·
  <a href="./CS692_Final_Presentation_Beamer.pdf">Slides</a> ·
  <a href="https://github.com/ahnafnafee/ALVR-regional-quantization/tree/cs692-paper-v1.1">Encoder source</a>
</p>

<p align="center">
  <strong><a href="https://www.ahnafnafee.dev/">Ahnaf An Nafee</a></strong> ·
  <a href="https://github.com/ahnafnafee">@ahnafnafee on GitHub</a> ·
  George Mason University · CS 692
</p>

Can a wireless VR stream keep the road, cockpit, and hazards clear when a cyclist turns their head? This project uses game geometry and a short head-direction forecast to guide **regional quantization** in ALVR's HEVC encoder. Both conditions use fixed foveation at a 16 Mbps video target.

**Topics** · [VR cycling](https://github.com/topics/vr-cycling) · [Virtual reality](https://github.com/topics/virtual-reality) · [Wireless streaming](https://github.com/topics/wireless-streaming) · [Video compression](https://github.com/topics/video-compression) · [Regional quantization](https://github.com/topics/regional-quantization) · [ALVR](https://github.com/topics/alvr) · [NVENC](https://github.com/topics/nvenc) · [HEVC](https://github.com/topics/hevc)

[How it works](#how-it-works) · [Results](#results) · [Reproduce the replay](#reproduce-the-replay) · [Build the encoder](#build-the-encoder) · [Citation](#citation)

## How it works

Pedaltopia streams from a Windows PC to a Meta Quest 3 over 5 GHz Wi-Fi. Unity projects the road, cockpit, and tagged hazards into each eye and uses a 60 ms head-direction forecast when selecting regions. The ALVR integration maps those regions into fixed-foveated coordinates and passes block-level quantization parameter (QP) offsets to the NVIDIA NVENC HEVC encoder.

<p align="center">
  <a href="./vr-cycling-wireless-encoder-pipeline.png">
    <img src="./vr-cycling-wireless-encoder-pipeline.png" width="880" alt="Both conditions stream fixed-foveated video from the PC encoder over 5 GHz Wi-Fi to the headset. Only regional encoding adds weighted per-eye game regions to the PC encoder.">
  </a>
</p>

*Both study conditions share the 16 Mbps video target and the live rides share a 21 Mbps traffic cap. The regional condition adds per-eye game regions to the encoder path.*

## Results

- **Matched replay (288 scored stereo frames).** Regional encoding reduced RGB mean squared error by **15.20–16.25%** across the six measured task regions and used **1.51% fewer encoded bits**. Whole-eye luma SSIM fell from **0.9525 to 0.9427**. This was the replay used to select the regional settings.
- **Paired rider study (five riders, ten rides).** In the direct clarity comparison, one rider chose fixed foveation, three reported no difference, and one could not compare.

## Reproduce the replay

Run these commands from this folder with Python 3.14. The verification uses NumPy and runs without Unity, an NVIDIA GPU, or a headset.

```text
python -m pip install -r requirements.txt
python verify_replay.py
```

[verify_replay.py](verify_replay.py) rebuilds the 84 × 43 quantization map for source frame 180 from [stereo geometry](replay_geometry.bin) and its [recorded region packet](frame_180.packet). It compares all 3,612 requested offsets, the common shift, and the rate proxy against the [saved native result](frame_180_expected_map.json). The offsets are relative requests to the encoder's base quantizer.

<p align="center">
  <a href="./vr-cycling-regional-quantization-map.webp">
    <img src="./vr-cycling-regional-quantization-map.webp" width="880" alt="A recorded VR cycling frame with road, cockpit, and hazard regions projected into a stereo quantization map. The highlighted cockpit block requests a QP offset of minus three.">
  </a>
</p>

The same command recomputes the RGB mean squared error reductions, regional and whole-eye luma structural similarity (SSIM), and total encoded bit difference from these two CSVs:

- [replay_frame_metrics.csv](replay_frame_metrics.csv) records per-frame quality scores and valid pixel counts. Each row gives the condition (`A` for fixed foveation and `B` for regional encoding), zero-based source frame, and region (`eye0` for left and `eye1` for right). The `hud` region corresponds to the cockpit. A blank `luma_ssim` marks a region with too few valid window centers. Each accepted frame has equal weight, and whole-eye SSIM gives both eyes equal weight.
- [replay_frame_bytes.csv](replay_frame_bytes.csv) records encoded payload byte counts for matched source frames 72–359. The first 72 frames were warm-up. The 288 scored frames took four seconds of playback at 72 FPS.

These data come from a scripted replay with an unworn headset. The CSVs support recomputing the reported summaries from the saved scores and byte counts. The public release excludes original image sequences, bitstreams, proprietary Pedaltopia source and assets, and raw participant records.

## Build the encoder

The [pinned ALVR 20.14.1 source](https://github.com/ahnafnafee/ALVR-regional-quantization/tree/cs692-paper-v1.1) contains the NVENC integration, reusable region publisher, build scripts, synthetic fixtures, and license. The [Windows x64 release](https://github.com/ahnafnafee/ALVR-regional-quantization/releases/tag/cs692-paper-v1.1) includes a prebuilt driver package and SHA-256 checksums.

For a fresh build and tests, follow the [Windows build and integration guide](https://github.com/ahnafnafee/ALVR-regional-quantization/blob/cs692-paper-v1.1/tools/regional-quantization/README.md). It covers Windows x64, Rust, Python, the Visual Studio C++ toolchain and Windows SDK, and an optional NVENC smoke test with a compatible NVIDIA GPU. It also shows how to send synthetic scene geometry through the reusable game hook.

## Citation

```bibtex
@misc{annafee2026wirelessvrcycling,
  author      = {Ahnaf {An Nafee}},
  title       = {Keeping up with the ride: Motion-aware compression
                 for wireless {VR} cycling},
  year        = {2026},
  institution = {George Mason University},
  url         = {https://www.researchgate.net/publication/418141231}
}
```
