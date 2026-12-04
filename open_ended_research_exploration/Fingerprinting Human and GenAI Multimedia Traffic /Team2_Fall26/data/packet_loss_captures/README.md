# Packet Loss Captures

On-phone traffic captures (Pixel 8a, Android 16, via PCAPdroid) of GenAI voice calls under emulated packet loss.

## Layout

```
2nd captures/
  baseline/       baseline_4min_r1, baseline_4min_r2   (no added loss)
  1 percent/      loss_1pct_r1,  loss_1pct_r2
  3 percent/      loss_3pct_r1,  loss_3pct_r2
  5 percent/      loss_5pct_r1,  loss_5pct_r2
  7 percent/      loss_7pct_r1,  loss_7pct_r2
  10 percent/     loss_10pct_r1, loss_10pct_r2
  20 percent/     loss_20pct_r1, loss_20pct_r2
```

Each run folder contains:

| File | Description |
|------|-------------|
| `<run>.pcap` | Network capture (see note below for split files) |
| `<run>.pcap.txt` | Capture source and start/end UTC timestamps |
| `session.txt` | Session metadata |
| `capture_call.log`, `run_e3.log` | Capture script logs |
| `webrtc_stats_check.txt` | WebRTC stats check |
| `logcat.txt`, `logcat.err` | Android logcat during the run |
| `bt/` | Bluetooth HCI snoop logs |
| `runs/*.json` | Per-run summary |

Android bugreport archives were left out of the repository because they contain device-specific personal data.

## Split pcap files

GitHub rejects files larger than 100 MB, so pcaps over that size are split into `*.pcap.part_aa`, `*.pcap.part_ab`, and so on. To rebuild them, run this from this folder:

```bash
find . -name '*.pcap.part_aa' | while read p; do b="${p%.part_aa}"; cat "$b".part_* > "$b"; done
```
