# CS-692 RayBanScheduler — Week 2 report

**Date:** 2026-10-07  
**Device:** Pixel 10a (`63261JEA315196`) with Ray-Ban Meta Display glasses  
**Build:** debug build from the Week 2 `main` branch

## Goal

Week 2 added live bottle detection to the Ray-Ban camera stream without changing the existing preview path. The design keeps inference bounded, retains the fixed detector configuration, and notifies the glasses when a live frame crosses the bottle threshold.

## Delivered implementation

The application now runs this pipeline in parallel with the unchanged preview:

```
Ray-Ban HEVC frame
  -> existing preview decoder
  -> separate detector decoder
  -> ImageReader YUV frame
  -> owned buffer pool
  -> P0 keep-latest scheduler
  -> one detector worker
  -> rate-limited glasses display notifier
```

The detector configuration was kept fixed throughout validation:

| Setting | Value |
|---|---|
| Model | EfficientDet-Lite0 |
| Target label | `bottle` |
| Threshold | 0.5 |
| Running mode | `IMAGE` |
| Delegate | CPU/XNNPACK |
| Scheduler | P0 keep-latest; at most one in-flight and one pending job |

The detector-side decoder now defaults to the Pixel hardware codec `c2.exynos.hevc.decoder`. A temporary software comparison remains available only by creating the app-private `detector_decoder_sw` marker.

## Automated validation

Targeted instrumented validation passed for the scheduler, decode-integrity tracker, YUV conversion, display notifier, pipeline, ViewModel wiring, and detector decoder. The P0 scheduler tests verify that work stays bounded at one in-flight and one pending frame; older pending work is replaced by the newest frame.

One known limitation remains: the mock decode-integrity test is intermittent. The live stream was not pixel-compared with an independent reference, so this work does not claim a general proof of pixel-perfect live-frame integrity.

## Real-hardware results

All figures below were recorded on the Pixel and real glasses.

| Validation | Result |
|---|---|
| Software decoder comparison | 114 s; 2,430 codec inputs, 1,758 outputs, 627 recorded lost inputs |
| Hardware decoder validation | 201 s; 4,675 inputs, 4,674 outputs, 0 recorded losses |
| Hardware repeat | 1,977 inputs/outputs; 0 recorded losses |
| No-marker default-path check | 2,104 inputs/outputs; 0 recorded losses; confirmed hardware is the default |
| Hardware soak | About 12 min; 22,327 inputs/outputs; 0 recorded losses; 22,104 Images acquired and closed |
| Detector-to-notifier repeat | 10.5 min; 15,016 inputs/outputs; 0 recorded losses; 127 live threshold crossings and 55 rate-limited notifier updates |
| Final stability runs | About 11.5 min; 16,939 inputs/outputs; 0 recorded losses; no crash or ANR |

In every hardware run, the scheduler remained bounded (`max_inflight=1`, `max_pending=1`). Hardware delivery stayed close to 24 FPS and no acquisition errors, pool drops, or decoder queue-full events were recorded.

## Display validation

The DEBUG-only **Send display test** sends the clearly labelled card `Display connection test` directly to the glasses. While the glasses were connected, `sendContent` returned `accepted=true` and the card was visually confirmed on the glasses.

Live detector threshold crossings were observed in two longer hardware sessions: 54 crossings in the 12-minute soak and 127 crossings in the 10.5-minute repeat. Those crossings reached the notifier. However, the glasses disconnected during those sessions, so the display sends failed.

The later final runs were stable but recorded zero qualifying bottle detections. Therefore, a single continuous **real detector event -> notifier -> connected glasses card** was not observed. This is reported as a limitation rather than being inferred from the startup text or the manual display test.

## Conclusion

Week 2 is complete as an implementation and stability-validation milestone:

- The live, bounded camera-to-detector pipeline is implemented and validated on hardware.
- The hardware decoder is the validated production default on the tested Pixel.
- Live detections reached the notifier, and the glasses display transport was independently validated while connected.
- No crash, ANR, scheduler-bound violation, or recorded hardware decoder input loss occurred in the long hardware runs.

The remaining limitation is narrow but important: this test campaign did not capture a qualifying live bottle detection at the same time that the glasses display connection remained available. The report therefore does not claim that final combined event was proven.

For detailed run measurements, architecture decisions, and known limitations, see `week2-live-pipeline.md` and `week2-continuation.md`.
