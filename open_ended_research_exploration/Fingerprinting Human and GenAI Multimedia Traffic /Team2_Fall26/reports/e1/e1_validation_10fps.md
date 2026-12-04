# E1 Calibration Validation: 10 FPS

- Run ID: `e1-20261202T163232Z-66a48b5b`
- Validated (UTC): 2026-12-02T16:32:32.734+00:00
- Manifest: `/Users/shaikmohammadfardeen/Desktop/smart_glasses/data/generated/e1/calibration_10fps_manifest.json`
- Overall status: **PASS**

> Generated source timing describes how the test clip was constructed. It does not prove the frame rate that was actually displayed during a call, and it says nothing about what the network, the companion phone, WhatsApp or Messenger did to the stream.

## Expected values

- Frame count: 100
- Nominal frame interval: 100.0000 ms
- Flash marker interval: 1.0 s
- Chirp marker interval: 1.0 s

## Checks

| Check | Status | Expected | Measured | Deviation | Detail |
|---|---|---|---|---|---|
| timestamp_row_count | pass | 100 | 100 | 0 |  |
| frame_index_sequence | pass | 0..99 | 0 mismatches | 0 |  |
| timestamp_strictly_increasing | pass | 0 violations | 0 violations | 0 |  |
| source_frame_cadence | pass | 100.0000 ms (tolerance 0.01 ms) | mean 100.0000 ms, max abs deviation 0.000000 ms | 0.0 | Generated source timestamps only; not a displayed frame rate. |
| flash_marker_interval_source | pass | 1000.000 ms (tolerance 1.0 ms) | 10 markers, mean interval 1000.000 ms | 0.0 |  |
| chirp_marker_interval_source | pass | 1000.000 ms (tolerance 1.0 ms) | 10 markers, mean interval 1000.000 ms | 0.0 |  |
| flash_and_chirp_alignment_in_source | pass | flash and chirp start on the same frames | 10 flash starts, 10 chirp starts | 0 |  |
| video_decoded_frame_count | pass | 100 | 100 | 0 |  |
| video_resolution | pass | [640, 360] | [640, 360] | n/a |  |
| container_declared_fps | pass | 10 | 10.0 | 0.0 | Container metadata only; not a displayed frame rate. |
| frame_identifier_decoded_from_pixels | pass | decoded id equals decode order | 0 mismatches of 100 | 0 |  |
| flash_frames_detected_in_video | pass | 10 flash frames | 10 flash frames | 0 |  |
| container_frame_interval | pass | 100.0000 ms (tolerance 2.0 ms) | mean 100.0000 ms, max abs deviation 0.0000 ms | 0.0 | Decoder-reported presentation positions; not a displayed frame rate. |
| audio_sample_rate | pass | 48000 | 48000 | 0 |  |
| audio_duration | pass | 10.0 | 10.0 | 0.0 |  |
| audio_chirp_detection | pass | 10 chirps | 10 detected | 0 |  |
| audio_chirp_onset_vs_source_time | pass | within 20.0 ms of source time | max abs deviation 0.000 ms | 0.0 | Compares the WAV file to its own manifest; not a measured lip-sync of a call. |
| audio_chirp_intervals | pass | 1000.000 ms | mean 1000.000 ms | 0.0 |  |

## Warnings

None.
