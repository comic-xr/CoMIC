# Video Conferencing on Smart Glasses: Experiments E1, E2 and E3

**Course project (CoMIC, Fall 2026), Team 2: Fingerprinting Human-GenAI Multimedia Traffic**

**Authors:** Mohammad Fardeen Shaik, Tejnath Tummala

## What is in this folder

| Path | Contents |
|---|---|
| `src/`, `scripts/`, `tests/`, `config/` | The measurement toolkit: clip generation, session capture scripts, network shaping, PCAP analysis, reporting, and its test suite |
| `docs/` | Session checklist and the Linux `tc` gateway guide |
| `data/results/e3/` | Randomised session orders used for the E3 batches |
| `data/results/analysis/`, `reports/analysis/` | Per-call PCAP analysis (JSON, per-window CSV, rate plots, Markdown reports) for two real calls on 2026-10-20 |
| `data/generated/` | Generated E1 calibration clips and E2 content clips with their manifests. The 106 MB `e2/high_motion_1280x720_30fps.mp4` exceeds GitHub's file size limit and is left out; regenerate it with the E2 generate command below |
| `reports/CS692_Smartglasses_Report_Draft.pdf` | Project report (draft) |
| `reports/CS692_Smartglasses_Report_LaTeX/` | Report source, figures, and the derived measurement tables behind them (`evidence/*.csv`) |
| `reports/CS692_Smartglasses_Presentation.pptx`, `reports/CS692_Smartglasses_5min_Draft.pptx` | Slides, with `reports/CS692_Smartglasses_Speaker_Script.md` |
| `reports/e1/` | E1 calibration clip validation reports |

**Raw captures are not in this repository.** The per-session bundles (packet captures, Bluetooth HCI logs, logcat, Android bug reports) total about 8 GB and contain real network addresses and device details, so they are kept offline. Only derived tables, figures and per-call analysis summaries are checked in. To reproduce the software side, follow Setup below and run `python -m pytest -q`; to reproduce the measurements you need the hardware listed under "What needs the real hardware".

Research tooling for a university project on video calls involving Meta smart glasses, a companion phone and a MacBook. It implements only:

- **E1 Calibration**: generate and validate test clips with known frame identifiers, timestamps, flashes and audio chirps.
- **E2 Video content comparison**: generate low-motion, high-motion/detail and screen-content clips, and compare the network traffic observed for each.
- **E3 Network capacity**: the current 14-session packet loss batch (1, 3, 5, 7, 10 and 20 % added loss on the Internet side, plus a baseline; two sessions each) and the two earlier batches (bandwidth dips; caps and loss), a scheduler that adds loss on the Mac gateway or limits the receiving phone's download rate over adb and verifies every change, one script that records the whole per-session bundle (pcap, Bluetooth HCI log, logcat, bug report), and analysis of captures against the schedule including Internet-side recovery time.

E4 to E8 are deliberately not implemented.

## What is real and what is not

Generation, validation and offline analysis work on the MacBook alone. Experimental results do not: they need the glasses, the phone, an actual WhatsApp or Facebook Messenger call, and a real packet capture. The toolkit itself produces no experimental results without them; the measured results we report are in `reports/`. Test data is generated on demand and is always labelled **SYNTHETIC**.

Three kinds of measurement are kept apart everywhere in the code and reports:

| Kind | Meaning | Where it comes from |
|---|---|---|
| Generated source | What the test clip contains (frame count, timestamps, markers) | E1 and E2 manifests |
| Captured network | Packets seen at your capture point | Your PCAP/PCAPNG files |
| Device/application output | What the receiving screen actually showed | Not measured by this project |

Generated-clip timestamps do **not** prove the frame rate that was displayed during a call. Packet traces do **not** reveal displayed FPS, resolution, end-to-end latency or visual quality.

## Requirements

- macOS (developed and tested on macOS with the Apple command-line tools Python 3.9).
- Python 3.9 or newer. Check with `python3 --version`. If you want a newer one: `brew install python@3.12`, then use `python3.12` below.
- Internet access once, to install the Python packages.
- Python packages (installed from `requirements.txt`): numpy, opencv-python-headless, dpkt, matplotlib, pytest.
- Optional tools: `ffmpeg` (`brew install ffmpeg`) to also produce one MP4 containing the audio chirps; `tshark` (`brew install wireshark`) to cross-check results. Built into macOS: `tcpdump`, `dnctl`, `pfctl`.

## Setup on macOS

Run everything from the project root (the folder containing this README).

```bash
cd Team2_Fall26   # this folder
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m src.cli check-env
```

Or use the helper: `bash scripts/setup_macos.sh` (it does the same steps; it still leaves activation to you).

Each new terminal window needs `source .venv/bin/activate` again. You will see `(.venv)` in your prompt when it is active. All commands below assume it is active; otherwise replace `python` with `.venv/bin/python`.

Check the installation:

```bash
python -m pytest -q
python -m src.cli validate-config
```

## Project layout

```
config/experiments.json    all experiment settings and the E3 profiles
src/common/                config loading and validation, environment check, helpers
src/calibration/           E1 generator and validator
src/content/               E2 scene and clip generation (no network code)
src/network/               PCAP/PCAPNG reader, RTP heuristics, metrics, E3 scheduler and shaping
src/analysis/              E2 comparison, E3 analysis, synthetic test-data generator
src/reporting/             plots and Markdown reports
src/cli.py                 command line entry point
scripts/                   setup, capture and session helpers, "run all software checks"
docs/SESSION_CHECKLIST.md  step-by-step checklist for the current 14-session packet loss batch
docs/tc_gateway/           Ruizhe's Linux tc gateway guide, script and plan (alternative method, verbatim)
tests/                     automated tests
data/generated/            generated clips (e1/, e2/)
data/captures/             put your real PCAP/PCAPNG files here
data/captures/sessions/    one folder per recorded session (written by scripts/run_session.sh)
data/results/              JSON/CSV outputs
reports/                   Markdown reports and PNG graphs
```

## E1: Calibration

Purpose: confirm that the test material is what it claims to be before using it in experiments.

```bash
python -m src.cli e1-generate
python -m src.cli e1-validate
```

`e1-generate` writes, for 10, 15 and 30 FPS, into `data/generated/e1/`:

- `calibration_<fps>fps.mp4`: video with a visible `FRAME nnnnnn` label, a 24-bit black/white barcode of the frame number (so the validator can read it back from decoded pixels), a full-screen white flash with a `FLASH` label once per second, and a moving bar.
- `calibration_<fps>fps.wav`: audio with a 100 ms 1 kHz to 4 kHz chirp starting at each flash.
- `calibration_<fps>fps_timestamps.csv`: machine-readable frame index and timestamp in ms, plus flash and chirp start columns.
- `calibration_<fps>fps_manifest.json`: run ID, expected frame rate, frame count, nominal interval, marker positions, tolerances, file hash.

OpenCV writes video without audio. If `ffmpeg` is installed a `*_with_audio.mp4` is also produced; otherwise play the WAV alongside the video.

Nominal intervals: 10 FPS = 100 ms, 15 FPS = 66.67 ms, 30 FPS = 33.33 ms.

`e1-validate` checks frame count, frame-index sequence, strictly increasing timestamps, cadence against the nominal interval, flash and chirp marker intervals, then decodes the video (resolution, decoded frame count, container FPS, frame IDs read from pixels, flash frames, container presentation intervals) and the WAV (sample rate, duration, chirp detection by matched filter, onset deviation). Reports go to `reports/e1/e1_validation_<fps>fps.md` and `.json` with expected values, measured values, deviations, warnings and a status of `pass`, `pass_with_warnings` or `fail`. A missing audio file gives a warning, not a pass.

Options: `--fps 10 30`, `--duration 20`, `--manifest path`, `--skip-video`, `--skip-audio`.

Interpretation: a pass means the **generated files** are internally consistent. It says nothing about what a call displays. To calibrate a real call you would play these clips through the glasses and compare the flash and chirp times on the receiving side, using an independent recording of the receiver. That comparison is a manual step this tool does not automate.

## E2: Video content comparison

```bash
python -m src.cli e2-generate
```

Writes `low_motion`, `high_motion` and `screen_content` clips (default 1280x720, 30 FPS, 20 s, seed 692) into `data/generated/e2/`, one manifest per clip and `e2_index.json`. Each manifest records the category, resolution, FPS, duration, file path, a unique run ID, a UTC timestamp, seed, file hash, a `reproduce_command`, and a pixel-change proxy of the source (not a quality measure).

Customise: `--resolution 1920x1080 --fps 15 --duration 60 --categories low_motion screen_content --seed 1`. Defaults live in `config/experiments.json`.

Content: low motion is a mostly still talking-head-style drawing with small head movement and blinking; high motion has moving shapes, a scrolling texture, rotating lines and per-frame grain; screen content has slides that change every 5 s plus a scrolling text pane.

After you record real calls (see below), compare the captures:

```bash
python -m src.cli compare-e2 --capture low_motion=data/captures/e2_low.pcapng high_motion=data/captures/e2_high.pcapng screen_content=data/captures/e2_screen.pcapng --ip 192.168.2.20 --udp-only
```

Output: `reports/e2/e2_comparison.md`, `e2_comparison.png`, `data/results/e2/e2_comparison.json`. Metrics: packet rate, byte/bit rate, packet sizes, packet arrival intervals, traffic volume, and RTP timestamp cadence when RTP is identifiable. Anything not available is printed as `unavailable`.

## E3: Network capacity

Profiles (in `config/experiments.json`):

| Profile ID | Kind | Epochs | Batch |
|---|---|---|---|
| `baseline_4min` | baseline | 240 s unrestricted | current (2026-11-24) |
| `loss_1pct`, `loss_3pct`, `loss_5pct`, `loss_7pct`, `loss_10pct`, `loss_20pct` | dip restriction | 60 s unrestricted, 60 s with that added random packet loss, 120 s unrestricted | current (2026-11-24) |
| `c1_cap_250kbps`, `c2_cap_100kbps`, `c3_loss_1pct`, `c4_loss_3pct`, `c5_loss_5pct` | dip restriction | 60 s unrestricted, 60 s restricted, 120 s unrestricted | 2026-11-14 |
| `baseline` | baseline | 300 s unrestricted | 2026-11-06 (Baseline) |
| `moderate_1mbps` | dip restriction | 60 s unrestricted, 60 s at 1 Mbps, 180 s unrestricted | 2026-11-06 (Moderate) |
| `strong_500kbps` | dip restriction | 60 s unrestricted, 60 s at 0.5 Mbps, 180 s unrestricted | 2026-11-06 (Strong) |
| `severe_250kbps` | dip restriction | 60 s unrestricted, 60 s at 0.25 Mbps, 180 s unrestricted | 2026-11-06 (Severe) |
| `repeated_500kbps` | dip restriction | 60 s unrestricted, 30 s at 0.5 Mbps, 30 s unrestricted, 30 s at 0.5 Mbps, 150 s unrestricted | 2026-11-06 (Repeated disruption) |
| `steady_0p5mbps` | steady restriction | 180 s at 0.5 Mbps | no (earlier design) |
| `step_4_0p7_4` | step restriction | 60 s at 4 Mbps, 60 s at 0.7 Mbps, 60 s at 4 Mbps | no (earlier design) |

"Unrestricted" means no limit is set on the phone (the setting is `-1`). `--content` labels the manifest (default `moving_video`, the prerecorded moving video the sender replays; `low_motion` and `high_motion` remain for the E2 clips).

### E3 packet loss batch (14 sessions, 2026-11-24)

The current batch (`e3.session_batch` in the config, step by step in `docs/SESSION_CHECKLIST.md`): seven conditions, two sessions each, **4 minutes** per session.

| Condition | Profile | Schedule |
|---|---|---|
| Baseline | `baseline_4min` | 240 s, no added loss, no bandwidth restriction |
| 1 % | `loss_1pct` | 60 s no added loss, 60 s with 1 % added random packet loss, 120 s recovery |
| 3 % | `loss_3pct` | same timing |
| 5 % | `loss_5pct` | same timing |
| 7 % | `loss_7pct` | same timing |
| 10 % | `loss_10pct` | same timing |
| 20 % | `loss_20pct` | same timing |

The loss is applied on the Internet side only: this Mac is the companion phone's Internet gateway and a dummynet pipe (`plr`, the macOS counterpart of Linux `tc netem loss`) drops packets leaving the Mac towards the phone. The phone-to-glasses Bluetooth / Wi-Fi Direct link is not touched, and no bandwidth cap is set (the phone's download limit is verified at `-1`). `run-e3 --mode adb-pf --interface bridge100 --target <phone ip>` sets and reads back the pipe at every step, and `check-gateway` proves with ping that a 100 % loss pipe really blocks the path to the phone before any session is recorded. Baseline sessions run through the same gateway and pipe, verified at no loss throughout.

The Mac needs no wired Internet for this. `scripts/mac_wifi_gateway.sh start` keeps the Mac and the phone on the same normal Wi-Fi, switches IP forwarding and a NAT rule on (own pf anchor `com.apple/smartglasses_nat`, undone by `stop`), and prints the static IP settings that make the phone use the Mac as its gateway; `--interface` is then the Mac's Wi-Fi interface (`en0`). It warns when the phone has a global IPv6 address, because IPv6 traffic would come straight from the router and bypass the Mac; `check-gateway` fails in that case. Internet Sharing (Mac on a cable or USB hotspot, interface `bridge100`) remains the alternative; the session scripts accept either.

```bash
python -m src.cli plan-sessions --seed 42          # writes data/results/e3/session_order_loss_recovery_14_sessions.json
bash scripts/mac_wifi_gateway.sh start             # Mac becomes the phone's gateway over the normal Wi-Fi (no cable)
bash scripts/go.sh check                           # finds both phones, runs the gateway check, records nothing
bash scripts/go.sh                                 # all fourteen in the saved order, or:
SENDER_SERIAL=<sender serial> bash scripts/run_session.sh loss_7pct_r1 loss_7pct
bash scripts/check_webrtc_stats.sh loss_7pct_r1    # are the WebRTC statistics in the logcat?
```

Each session folder holds the PCAP, the Bluetooth HCI snoop log, the continuous logcat of both phones, both bug reports, and the experiment log. `session.txt` records the loss rate, the commands that enabled and removed it, and the verified enable/disable times (`restriction_1_start_utc`, `restriction_1_end_utc`); the manifest in `runs/` has every command with the time before and after it.

`scripts/check_webrtc_stats.sh` reads a recorded logcat and reports whether the WebRTC receive statistics (resolution, bitrate, FPS, decode time, jitter buffer), send statistics, and the codec and adaptation lines are present. `run_session.sh` runs it as soon as the capture stops and writes `webrtc_stats_check=ok|missing` into `session.txt`; `run_batch.sh` stops and asks when it failed. Check the first recording before recording the rest.

The Mac gateway loss path is unit-tested with a fake command runner; on real hardware its proof is the `check-gateway` result, so run that first. The two sections below describe the earlier batches. Their profiles are still in the config, but `e3.session_batch` (used by `plan-sessions`, `run_batch.sh`, `run_session.sh` and the report's coverage table) now names the batch above.

### E3 bandwidth cap / packet loss batch (10 sessions, 2026-11-14)

The previous batch: five conditions, two sessions each, **4 minutes** per session (60 s open, 60 s restricted, 120 s recovery), restricting only the traffic entering the receiver's companion phone.

| Condition | Profile | Restriction during 60-120 s |
|---|---|---|
| 1 | `c1_cap_250kbps` | 250 kbps bandwidth cap |
| 2 | `c2_cap_100kbps` | 100 kbps bandwidth cap |
| 3 | `c3_loss_1pct` | 1 % added random packet loss |
| 4 | `c4_loss_3pct` | 3 % added random packet loss |
| 5 | `c5_loss_5pct` | 5 % added random packet loss |

Caps are still the phone's own download limit over adb (31250 and 12500 bytes/s). Android has no packet-loss setting, so loss is a dummynet pipe (`plr`) on this Mac, which must be the phone's Wi-Fi gateway (Internet Sharing, Mac on a cable uplink). The pf rule only matches packets leaving the Mac towards the phone. `run-e3 --mode adb-pf --interface bridge100 --target <phone ip>` sets and reads back both at every step (evidence class `tool_verified_android_ingress_rate_limit_and_pf_dummynet_loss`), and `check-gateway` proves with ping that a 100 % loss pipe really blocks the path to the phone before any session is recorded. A profile epoch may carry `"loss_percent"` next to `"bandwidth_mbps"`.

`scripts/run_session.sh` also records the sender phone's logcat and final bug report (`SENDER_SERIAL`, into `sender/`; `scripts/sender_logcat.sh` does the same on another computer), runs the gateway check in its preflight, writes `restriction_1_start_utc` / `restriction_1_end_utc` into `session.txt`, and, only on a rooted companion phone, records `tcpdump -i any` as `wifi_direct.pcap`. Of this batch only the cap sessions (`c1`, `c2`) were recorded, with the phone-side limit and without the Mac gateway.

### E3 bandwidth recovery batch (10 sessions)

This is the batch requested on 2026-11-06 (see `docs/superpowers/specs/2026-11-06-bandwidth-recovery-sessions.md` and the step-by-step `docs/SESSION_CHECKLIST.md`). Question: after the download bandwidth of the receiving companion phone drops and comes back, does the glasses' video recover as quickly as the incoming Internet stream?

Setup for every session: a phone as the sender, the glasses as the receiver, and only the receiving companion phone plugged into this Mac:

```text
Sender phone -> Internet -> companion phone (USB to the Mac) -> glasses
```

Five conditions, two sessions each, five minutes per session:

| Condition | Profile | Download limit on the companion phone |
|---|---|---|
| Baseline | `baseline` | none for 300 s |
| Moderate | `moderate_1mbps` | 1 Mbps during 60-120 s |
| Strong | `strong_500kbps` | 500 kbps during 60-120 s |
| Severe | `severe_250kbps` | 250 kbps during 60-120 s |
| Repeated disruption | `repeated_500kbps` | 500 kbps during 60-90 s and 120-150 s |

The limit is applied on the phone itself with the Android global setting `ingress_rate_limit_bytes_per_second` (Android 13 or newer), exactly as in the request: 125000 bytes/s for 1 Mbps, 62500 for 500 kbps, 31250 for 250 kbps, and -1 to remove it. The Mac only sends `adb shell settings put ...`; the phone keeps its normal Wi-Fi. The tool reads the setting back after every change and records the time of each change; a session whose read-back does not match is aborted and marked as not evidence. Ruizhe's alternative, a Linux laptop as Wi-Fi gateway running `tc`, is kept verbatim in `docs/tc_gateway/`; pick one method and use it for all ten sessions.

Write the session order once and keep it with the data:

```bash
python -m src.cli plan-sessions --seed 42
```

It writes `data/results/e3/session_order.json`: two blocks, each containing all five conditions in a random order, with labels `<profile>_r1` and `<profile>_r2`. It refuses to overwrite an existing order unless `--force` is given.

Then, per session:

```bash
bash scripts/run_session.sh strong_500kbps_r1 strong_500kbps
```

The script checks the phone (one adb device, Bluetooth on, HCI snoop mode, no stale limit), starts continuous `logcat` and the PCAPdroid network capture, waits for you to start the call and press Enter, counts down 30 s of warm-up (`WARMUP_SECONDS`), runs the five-minute schedule with `run-e3 --mode adb`, records 10 s more (`POST_SECONDS`), stops the capture and logcat, asks you to end the call, and then takes a bug report and extracts the Bluetooth HCI snoop log. If anything goes wrong it removes the limit from the phone. Everything for the session lands in `data/captures/sessions/<label>/`:

| File | What it is |
|---|---|
| `<label>.pcap`, `<label>.pcap.txt` | Internet packet capture of the call (PCAPdroid on the phone, streamed over USB), with start and end times |
| `logcat.txt` | continuous logcat (main, system, events, radio, crash) from before the call to after the schedule |
| `runs/<label>_<run_id>.json` | schedule manifest: every limit change with the time before and after the command, read-back result, phone model, serial, Android version and the phone-minus-Mac clock offset |
| `bt/<label>_bugreport.zip` | the full bug report taken after the call (kept; contains logcat and personal data, do not share as is) |
| `bt/<label>_btsnoop_hci.log`, `.log.last` | the full Bluetooth HCI snoop log (phone to glasses link) extracted from the bug report |
| `session.txt`, `run_e3.log`, `capture_call.log` | session metadata, the schedule output, and the capture script's output |

Each session needs a new label. The schedule can also be run on its own, with captures you start by hand:

```bash
python -m src.cli run-e3 --profile severe_250kbps --mode adb --label severe_250kbps_r2
```

For a computer without this repository's Python environment, `scripts/adb_bandwidth_schedule.sh baseline|moderate|strong|severe|repeated` applies the same schedule with plain `adb` (every change read back, limit removed at exit) and writes a timestamp log, but produces no manifest for `report-e3`.

Report one or several sessions together (PCAPdroid records the phone as its VPN address, usually `10.215.173.1`):

```bash
python -m src.cli report-e3 --ip 10.215.173.1 --udp-only \
  --run data/captures/sessions/strong_500kbps_r1/runs/strong_500kbps_r1_<run_id>.json=data/captures/sessions/strong_500kbps_r1/strong_500kbps_r1.pcap \
  --run data/captures/sessions/strong_500kbps_r2/runs/strong_500kbps_r2_<run_id>.json=data/captures/sessions/strong_500kbps_r2/strong_500kbps_r2.pcap
```

The report adds, for the batch, a coverage table (sessions with real evidence per condition, two required) and a status line that reads COMPLETE only when every condition has two real sessions. For every restricted period it adds an Internet-side recovery table: the reference rate is the mean over the last 30 s of the preceding unrestricted phase, the threshold is 80 % of it, and the report gives the seconds after the restriction ended until the first 1-s window reached the threshold and until five consecutive windows did ("sustained"); "not reached" means it did not happen before the observation window or the capture ended. These settings are `e3.recovery` in the config.

What the tool does not do: it does not measure the glasses' picture. The comparison the batch is about, glasses-side recovery versus Internet-side recovery, needs the Bluetooth HCI log and logcat from the bundle, which this project collects but does not analyse. Note also that the Android ingress limit polices (drops) packets above the rate rather than queueing them like the tc token-bucket shaper, so results from the two methods are not interchangeable.

### Dry run (default, always safe)

```bash
python -m src.cli run-e3 --profile step_4_0p7_4 --content low_motion
python -m src.cli run-e3 --profile steady_0p5mbps --content high_motion --interface en0 --target 192.168.2.20
```

A dry run executes nothing: no `adb`, no `sudo`, no `pfctl`, no `dnctl`, no sleeping. It prints the commands it *would* use (the adb commands by default; the macOS pf commands when `--interface`/`--target` are given) and writes a manifest to `data/results/e3/runs/` marked `dry_run`, `bandwidth_cap_confirmed: false`, `evidence_class: not_evidence_dry_run`. Tests enforce this by making every process-spawning call fail during a dry run.

### Real runs (explicit opt-in)

Select a real mode with `--mode`:

| Mode | What it does | Verified by tool? |
|---|---|---|
| `adb` | Sets the receiving phone's download limit over adb for each epoch (`-1` for unrestricted epochs, before the run and at the end). Used by `scripts/run_session.sh`. | The setting is read back after every change and compared; the phone's Android version is recorded (Android 13+ needed). Recorded as `tool_verified_android_ingress_rate_limit`. |
| `baseline` | Times an unrestricted run. No settings change. | n/a |
| `external` | Keeps time and asks you to confirm each epoch's shaper setting on a Linux bridge, router or similar (for example Ruizhe's tc gateway). | No. Recorded as `operator_reported_not_tool_verified`. |
| `macos-pf` | Uses macOS `pfctl` + `dnctl` with `sudo`, after you type an exact confirmation phrase. | Pipe configuration is read back and compared (unrestricted epochs must read back as unlimited). Traffic path is only attested by you. |

Optional for every mode: `--label <session label>` (prefixes the manifest file name and names the graphs), `--serial <adb serial>` when more than one device is attached, `--notes "..."`.

For `macos-pf` you must give `--interface` and `--target` (one IP address, the device whose traffic should be limited):

```bash
python -m src.cli run-e3 --profile step_4_0p7_4 --content low_motion --mode macos-pf --interface bridge100 --target 192.168.2.20
```

The tool checks that `route get <target>` uses that interface, then asks you to type `APPLY <interface> <target>`. Only then does it call `sudo` (you type your password in the terminal). It uses its own pf anchor (`com.apple/smartglasses_e3`) and dummynet pipe 4721, never edits `/etc/pf.conf`, reads the pipe back with `dnctl pipe 4721 show`, and removes its rules, pipe and pf enable token when finished or interrupted. A cap is only recorded as confirmed if the read-back matches. If setup or read-back fails, the run is aborted and is not evidence.

This path has been unit-tested with a fake command runner but **not against a live Mac network in this project's development**. Try it on a throwaway device first and check the observed rates in the graphs.

### What the Mac can and cannot shape

macOS dummynet only affects packets that pass through the Mac's network stack. That means:

- It can shape the Mac's own traffic.
- It can shape a phone's traffic only if the phone's call traffic really crosses the Mac, for example the phone joins the Mac's Wi-Fi through Internet Sharing (interface usually `bridge100`). Whether `pf` rules apply cleanly to Internet Sharing traffic can depend on macOS version, and calls may also use another path (cellular, or the phone's own Wi-Fi) that the Mac never sees.
- If the phone reaches the internet some other way, the Mac **cannot** shape it. In that case E3 is **not** completed by this tool: say so in your write-up and use an external shaper.

An external Linux bridge or router is required when the Mac is not on the traffic path, when you need a transparent in-line shaper, or when you want shaping and capture at independent points. Typical choice: a small Linux box with two Ethernet ports bridged between the phone's access point and the uplink, shaping with `tc` (token bucket or `netem`), capturing with `tcpdump`. Use `--mode external` to log timing while you change the shaper by hand. This repository does not run Linux commands for you.

### Capture, then report

Capture on the machine the traffic crosses (needs sudo; run it yourself):

```bash
sudo tcpdump -i bridge100 -w data/captures/e3_step_low.pcap host 192.168.2.20
```

Start the capture before the run and stop it after. Then pass the run manifest and capture:

```bash
python -m src.cli report-e3 --run data/results/e3/runs/<run_id>.json=data/captures/e3_step_low.pcap --ip 192.168.2.20 --udp-only
```

Give several `manifest=capture` pairs to compare baseline, steady and step runs. Output: `reports/e3/e3_report.md`, one rate graph per run (observed rates with the configured epochs and caps), `e3_overlay.png`, and `data/results/e3/e3_comparison.json`.

Epoch times come from the wall-clock times in the manifest. A dry-run manifest has no meaningful times, so `--align-to-capture-start` is required for it, and the report states that alignment is assumed.

The report starts with the **session batch status**. It says COMPLETE only if real, non-synthetic runs with evidence exist for every batch profile, two per profile. Dry runs and synthetic captures can never satisfy it.

### Reading an E3 report

- "Configured cap" is the plan in the manifest. It counts as applied only per the run's evidence class.
- Observed rates depend on where you captured. A capture before the shaper can show more than the cap.
- Observed rate near the cap suggests the cap is binding but does not prove it.
- A rate change after a step may be application adaptation, network behaviour or both. Reports cannot separate them or say anything about quality shown on screen.

## Analyzing any PCAP/PCAPNG

```bash
python -m src.cli analyze-pcap data/captures/my_call.pcapng --ip 192.168.2.20 --udp-only --rtp-clock-hz 90000
```

Options: `--window 1.0` (seconds per rate window), `--ip` (keep packets to or from one address), `--udp-only`, `--rtp-clock-hz` (only if you know the RTP clock, for example 90000 for typical video).

Output: `reports/analysis/<file>_report.md`, a rates PNG, plus JSON and a windows CSV in `data/results/analysis/`.

Putting captures in place: copy `.pcap` or `.pcapng` files into `data/captures/`, or pass any path. Invalid, empty or truncated files give a clear error or a limitation note. PCAP byte counts use the original packet length; PCAPNG uses captured length (the report says which). Keep capture files out of version control if they contain personal traffic.

What is genuinely available when the traffic is readable: capture start/end, packet counts and sizes, bytes and packets per second per window, UDP/TCP flows, packet arrival intervals and large gaps, and for identifiable RTP: SSRC, payload types, sequence numbers, timestamps, distinct timestamps (roughly frame or packet groups) and timestamp step.

What is not available: displayed frame rate, displayed resolution, end-to-end latency, visual quality. RTP detection is a header-pattern heuristic; WhatsApp and Messenger traffic may be encrypted, tunnelled or proprietary and may not be identifiable, in which case RTP metrics are reported `unavailable` while packet and byte metrics still work. Sequence-number gaps are reported as "apparent", never as packet loss.

## Capturing a real call from the Mac

`scripts/capture_call.sh` runs for the whole call and collects both sides at once: the phone's IP traffic through PCAPdroid, streamed live to the Mac, and the Bluetooth HCI snoop log pulled right after the call.

One-time setup on the Pixel: install PCAPdroid; unlock Developer options (Settings > About phone > tap "Build number" seven times); turn on "USB debugging"; set "Enable Bluetooth HCI snoop log" to Enabled and toggle Bluetooth off and on. On the Mac, `adb` comes from `brew install --cask android-platform-tools`.

Per call, plug the phone into the Mac (unlocked, "Allow" the USB debugging prompt), make sure phone and Mac are on the same Wi-Fi, then:

```bash
bash scripts/capture_call.sh call_low_motion_1
```

The script reads the phone's Wi-Fi address, checks that Bluetooth and the snoop log are on, starts PCAPdroid in HTTP server mode over adb (PCAPdroid asks once on the phone to allow this; tap Allow), and streams the capture into `data/captures/<label>.pcap`. Start the call when it says so. When the call has ended press Enter: it stops PCAPdroid, writes `<label>.pcap.txt` (source, start and end time in UTC, same format as the earlier captures), saves `dumpsys bluetooth_manager` snapshots from before and after the call under `data/captures/bt/`, and then runs `collect_bt_snoop.sh` with the same label to pull the Bluetooth log.

Options: `CAPTURE_SECONDS=180` stops automatically, `APP_FILTER=com.whatsapp` limits PCAPdroid to one app, `PCAPDROID_PORT` if you changed PCAPdroid's HTTP port, `SKIP_BT=1` for network only. Without a USB connection pass the phone's address as the second argument, start PCAPdroid (Traffic dump = HTTP server) by hand, and collect the Bluetooth log later from a bug report as described below. The script never overwrites an existing label.

## Bluetooth HCI snoop log (phone to glasses link)

The network captures above only see Wi-Fi/IP traffic. The glasses talk to the phone over Bluetooth as well (pairing, control, and call audio as a Bluetooth headset), and that link is only visible in the phone's HCI snoop log. On a Pixel (Android) it is collected like this:

1. On the phone, once: Settings > About phone > tap "Build number" seven times. Then Settings > System > Developer options > turn on "USB debugging" and set "Enable Bluetooth HCI snoop log" to **Enabled** ("Enabled Filtered" strips audio payloads). Turn Bluetooth off and on again, otherwise the setting does not take effect.
2. Make sure the glasses are connected, then run the call. Keep other Bluetooth devices (watch, earbuds) disconnected so the log only contains the glasses.
3. Right after the call, plug the phone into the Mac (unlocked, "Allow" USB debugging) and run:

```bash
bash scripts/collect_bt_snoop.sh bt_call_low
```

It takes an Android bug report over `adb` (1 to 5 minutes), extracts `btsnoop_hci.log` (current ring buffer) and `btsnoop_hci.log.last` (the previous one) into `data/captures/bt/<label>_*`, writes `<label>.txt` with the source and collection time, prints packet count, duration and the busiest peer addresses, and deletes the bug report zip (it holds logcat and other personal data; set `KEEP_BUGREPORT=1` to keep it). If you generated the bug report on the phone instead (Developer options > Bug report, then share it to the Mac), pass the zip as the second argument and no `adb` is needed. `adb` itself comes from `brew install --cask android-platform-tools`.

The snoop log is a ring buffer of roughly 65 000 packets per file, so collect right after each call and keep calls to the length you need. Open the files with Wireshark (`open -a Wireshark data/captures/bt/<label>_btsnoop_hci.log`); useful display filters are `bthfp` (headset control), `btsco` (headset audio), `btavrcp`, `btatt` and `bluetooth.addr == <glasses address>`. Turn the snoop log off again afterwards. The log records real device addresses, link-key events during pairing and, in full mode, audio payloads: treat it like any other capture and do not publish it.

## Offline demo with synthetic data

```bash
python -m src.cli demo-synthetic
```

Creates clearly marked synthetic captures (`data/captures/synthetic/synthetic_*.pcap` with a `.synthetic.json` label), analyses them and writes reports under `reports/synthetic/` with `SYNTHETIC` watermarks on every graph. It exists to prove that the software works. Its output has no experimental meaning, and the E3 completion line in it must read NOT COMPLETE. Because this project keeps only real captures under `data/`, the software checks below do not run it; if you do run it, delete `data/captures/synthetic/`, `data/results/synthetic/` and `reports/synthetic/` afterwards so synthetic files never sit next to real sessions.

## Run all software checks

```bash
bash scripts/run_software_checks.sh
```

## What needs the real hardware

| Step | Needs |
|---|---|
| Install, tests, E1 generate/validate, E2 generate, E3 dry run, synthetic demo | MacBook only |
| Playing clips through the glasses and measuring the displayed result (E1 calibration of a real call) | Glasses, phone, receiver, independent screen/audio recording |
| E2 captures | Glasses and phone in a real WhatsApp or Messenger call per content category, with a PCAP from a point the traffic crosses |
| E3 bandwidth recovery sessions | Sender phone, companion phone on USB (Android 13+, USB debugging, HCI snoop log enabled, PCAPdroid), glasses, a real call; `scripts/run_session.sh` does the rest |
| E3 real runs with another shaper | The above plus a verified traffic path through the shaper (Mac only if the phone's traffic crosses it, otherwise a Linux gateway such as `docs/tc_gateway/`) |

This project does not automate WhatsApp or Messenger, and it does not read their internal camera or adaptation metrics. Starting the call, pointing the glasses at the played clip, and keeping conditions the same between runs are manual steps.

Keep each category comparison fair: same app, devices, network, capture point, clip duration, lighting and distance to the screen.

## Privacy and safety

- No credentials or personal data are stored. Captures contain real addresses; do not publish them.
- Nothing runs as root by itself. Only `--mode macos-pf` calls `sudo`, and only after an exact typed confirmation. `--mode adb` changes exactly one global setting on the phone and always resets it to `-1` at the end, including after an interruption.
- Never claim a cap was applied unless the run manifest says `bandwidth_cap_confirmed: true`, and even then the traffic path is your responsibility.
