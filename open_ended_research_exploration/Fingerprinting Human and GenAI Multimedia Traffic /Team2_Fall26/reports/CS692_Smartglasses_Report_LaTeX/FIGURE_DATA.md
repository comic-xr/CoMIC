# Figure definitions and reproduction

All empirical measurements in this report come from the students' November 14,
2026 Android calls. No empirical figure uses another group's dataset or
decompiled application code.

## Conceptual diagrams

1. `conceptual_pipeline.pdf`: devices, links, and observation points.
2. `conceptual_protocol.pdf`: observed network, local-video, and voice transports.
3. `conceptual_processing.pdf`: both video directions in Run 7. Codec/dimension
   observations and the associated FPS calculations are retained in
   `evidence/runtime_processing_summary.csv`.

The camera-input FPS summarizes its decoder lifetime. The other FPS values
use baseline frame-counter windows. The two downlink windows differ slightly;
their 0.01 FPS difference does not establish creation or duplication of frames.

The diagrams are editable TikZ sources. To regenerate one:

```sh
cd figures
pdflatex conceptual_pipeline.tex
```

## Quantitative plots

4. `runtime_local_adaptation.pdf`: a 20-second Run 4 excerpt beginning at
   18:16:13.174. These are actual encoder targets/configuration settings.
   The imposed network restriction starts later, at 18:16:46.046.
   Data: `runtime_local_adaptation_events.csv`.

5. `runtime_phase_fps.pdf`: each run's baseline, restriction, and recovery FPS,
   measured separately at the incoming video decoder and local video encoder.
   Rates are sums of frame-counter increments divided by the total duration
   of valid intervals within each phase. All 42 plotted values were checked
   against the retained counter intervals. Runs differ in starting mode and
   transport, so this is not a controlled comparison of 100 versus 250 kbps.
   Run 1 contributes runtime records only.
   Data: `runtime_phase_fps.csv`, `runtime_phase_counter_intervals.csv`, and
   `runtime_phase_windows.csv`.

6. `runtime_run7_network_adaptation.pdf`: approximately 10-second receiver
   snapshots around the 100 kbps Run 7 restriction. Bitrate is the runtime
   receiver's video-stream `total_bps` field, converted to Mbps. It is neither
   all-interface traffic nor an encoder target. The resolution step plot
   holds the latest observation; actual transitions occur between samples.
   Recent reported decoded FPS differs from the counter-derived phase averages.
   Data: `runtime_run7_incoming_video.csv` and `runtime_phase_windows.csv`.

CSV source fields retain log timestamps or line references for traceability.
Original raw logs are not included in this source package.

To regenerate the quantitative figures, install Python 3 and Matplotlib, then:

```sh
python3 figures/runtime_plot_local_adaptation.py
python3 figures/runtime_plot_phase_fps.py
python3 figures/runtime_plot_run7_adaptation.py
```

The scripts read the included CSV files. Each produces a vector PDF and a PNG.
They prefer Times New Roman and fall back to DejaVu Serif where needed.
