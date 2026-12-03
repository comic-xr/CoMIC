# Session checklist: packet loss batch (14 sessions)

Request from Ruizhe, 2026-11-24. Fourteen sessions, two per condition, 4 minutes each.
(The earlier batches, 2026-11-06 bandwidth and 2026-11-14 cap/loss, are described in the README.)

| Condition | Profile | Schedule |
|---|---|---|
| Baseline | `baseline_4min` | 240 s, no added loss, no bandwidth restriction |
| 1 % loss | `loss_1pct` | 60 s no added loss, 60 s with 1 % loss, 120 s recovery |
| 3 % loss | `loss_3pct` | same timing, 3 % |
| 5 % loss | `loss_5pct` | same timing, 5 % |
| 7 % loss | `loss_7pct` | same timing, 7 % |
| 10 % loss | `loss_10pct` | same timing, 10 % |
| 20 % loss | `loss_20pct` | same timing, 20 % |

The loss is added **on the Internet side only**: on the phone's Internet gateway, on its outgoing
interface towards the receiving companion phone. The phone-to-glasses Bluetooth / Wi-Fi Direct
link is never touched. No bandwidth cap is used in this batch.

The gateway is this Mac, and the loss is a macOS dummynet pipe (`plr`), the macOS counterpart of
Linux `tc netem loss`. The Mac is used because the whole session bundle is already recorded from
it over USB. No cable is needed: the Mac and the companion phone stay on the same normal Wi-Fi,
the phone is told to use the Mac as its gateway, and the Mac forwards with NAT
(`scripts/mac_wifi_gateway.sh`):

```text
Sender phone -> Internet -> Wi-Fi router -> this Mac (Wi-Fi, NAT) -> companion phone (USB to this Mac) -> glasses
                                                   ^ loss applied here, towards the phone only
```

Baseline sessions use the same gateway and the same pipe, verified at **no loss** for the whole
4 minutes, so the only difference between a baseline and a loss session is the loss itself.

This loss path has not yet been used for a recorded session in this project (the 2026-11-14 loss
sessions were not recorded). The gateway check below is what proves it works; do not skip it.

## Once, before the first session

- [ ] Mac and companion phone on the **same Wi-Fi network** (a home router or a phone hotspot;
      not a guest/campus network that isolates clients). Companion phone plugged into the Mac,
      mobile data off, auto-join for other Wi-Fi networks off.
- [ ] `bash scripts/mac_wifi_gateway.sh start` (Mac password). It switches forwarding and NAT on
      and prints the values to type into the phone: Wi-Fi network > edit > Advanced > IP settings
      **Static**, with the Mac as **Gateway**. Press Enter; it must print two `ok:` lines.
      Run it again on every new day (addresses can change), and `... stop` when you are done,
      then set the phone back to DHCP.
- [ ] If it warns that the phone has a **global IPv6 address**: calls could go over IPv6 straight
      from the router and miss the loss. Switch IPv6 off on the router (or use a network without
      it); the gateway check below fails until then.
- [ ] (Only if the Mac does have wired Internet or a USB hotspot: Internet Sharing "to devices
      using Wi-Fi" with the phone on that network works as before and replaces the two steps above.)
- [ ] Companion phone as before: USB debugging on, "Enable Bluetooth HCI snoop log" = **Enabled**
      (not Filtered), Bluetooth off and on, PCAPdroid installed (HTTP server port 8080).
- [ ] Sender phone (Android): USB debugging on and plugged into this Mac as well, so that its
      logcat and bug report are recorded. `adb devices` must list both phones as `device`.
      If the sender is on another computer, run `bash scripts/sender_logcat.sh <label>` there
      for every session instead and copy the folder afterwards.
- [ ] Everything set up? `bash scripts/go.sh check` finds the two phones and runs the gateway
      check (asks for your Mac password, about 10 s, changes nothing permanently). It pings the
      phone from the Mac and lets the phone ping the Internet, with and without a 100 % loss
      pipe. It must print `OK: Loss path verified`. If it prints `FAILED`, do not record: the
      loss would not reach the call.
- [ ] Session order, once: `python -m src.cli plan-sessions --seed <number>` (writes
      `data/results/e3/session_order_loss_recovery_14_sessions.json`; keep it with the data).
- [ ] Same sender phone, receiver glasses, companion phone, application, audio settings,
      phone-glasses distance and looping video for every session.

## First recording: check the WebRTC statistics

Record the first session of the saved order (or a pilot: `bash scripts/go.sh pilot`, 5 % loss,
not one of the fourteen) and look at the check that is printed right after the capture stops:

```text
  ok       receive statistics (VideoReceiveStream... stats): ...
  ok       send statistics (VideoSendStream stats): ...
OK: the WebRTC send and receive statistics are in the companion phone's logcat.
```

The same check can be run again at any time, it only reads the file:

```bash
bash scripts/check_webrtc_stats.sh <label>
```

It looks in `logcat.txt` for the periodic receive statistics (resolution, bitrate, FPS, decode
time, jitter buffer) and send statistics (encode FPS, target/media bitrate, resolution,
adaptation flags), and reports the quality-monitor, codec and adaptation lines. The result is
stored as `webrtc_stats_check=ok|missing` in `session.txt` and in `webrtc_stats_check.txt`.
**If it says FAILED, stop and find out why before recording the remaining sessions.**
`run_batch.sh` stops by itself in that case and asks.

## Every session

All fourteen back to back, in the saved order (pauses between sessions; `s` skips, `q` stops,
resume with `--from N`):

```bash
bash scripts/go.sh                                           # finds both phones, then runs the batch
SENDER_SERIAL=<sender serial> bash scripts/run_batch.sh      # the same, phones named by hand
```

or one at a time: `SENDER_SERIAL=<sender serial> bash scripts/run_session.sh <label> <profile>`,
for example `... run_session.sh loss_7pct_r1 loss_7pct`.

1. Glasses connected to the companion phone; both phones unlocked and on USB.
2. Preflight: read the lines. It checks Bluetooth, the HCI snoop mode, a stale download limit,
   that the phone uses this Mac as its gateway, and repeats the gateway ping check
   (Mac password once). Press Enter to start recording.
3. "Everything is recording": collection has started (logcat on both phones, PCAPdroid PCAP; the
   Wi-Fi Direct tcpdump only if the phone is rooted). **Now** start the call from the sender,
   answer on the companion phone, check the video on the glasses, press Enter.
4. 30 s warm-up, then the 4-minute schedule runs by itself. Keep the call running, do not touch
   the phones. Each change prints `applied_verified`; `apply_unverified` or an abort means the
   session is not valid: repeat it under a new label (`..._r1b`).
5. "Capture stopped", then the WebRTC statistics check. End the call, press Enter. Bug reports of
   both phones and the Bluetooth HCI log are collected (1 to 5 minutes; keep the phones unlocked
   and plugged in).
6. The folder `data/captures/sessions/<label>/` (label = condition + repeat) holds everything.

## What each session folder contains

| Requested | File |
|---|---|
| Network PCAP | `<label>.pcap` (PCAPdroid on the phone) and, only on a rooted phone, `wifi_direct.pcap` (`tcpdump -i any`, includes Wi-Fi Direct traffic) |
| Bluetooth HCI snoop log | `bt/<label>_btsnoop_hci.log` (+ `.last`) |
| Continuous logcat with the WebRTC statistics, codec and adaptation logs | `logcat.txt` (companion), `sender/sender_logcat.txt` (sender); check result in `webrtc_stats_check.txt` |
| Android bug reports | `bt/<label>_bugreport.zip` (companion), `sender/<label>_sender_bugreport.zip` (sender) |
| Experiment log: commands, loss rate, exact enable/disable times | `session.txt` (`restriction_1=added random packet loss N%`, `restriction_1_start_utc`, `restriction_1_end_utc`, `restriction_1_enable_commands`, `restriction_1_disable_commands`), `run_e3.log`, and the full manifest `runs/<label>_<run_id>.json` (every command, the time before and after it, and the read-back) |

## After all fourteen sessions

Run the combined `report-e3` command that `run_batch.sh` prints. It must say "Session batch
status: COMPLETE" with 2 of 2 for every condition.

Known limits to mention when handing over the data:

- The Mac and the phone share one Wi-Fi network (the Mac is a gateway "on a stick"): every packet
  to the phone crosses that Wi-Fi twice, router to Mac and Mac to phone. `session.txt` records
  the gateway setup in its `method=` line.
- The gateway is a Mac with dummynet (`plr`), not a Linux machine with `tc netem`. Both drop
  packets at random with the given probability on the gateway's outgoing interface towards the
  phone. If the sessions must be recorded behind a Linux gateway instead, the equivalent there
  is `sudo tc qdisc add dev <iface towards the phone> root netem loss <N>%` and
  `sudo tc qdisc del dev <iface> root`; these scripts do not drive a Linux gateway, so the
  enable/disable times would have to be logged on that machine.
- Wi-Fi Direct tcpdump (`adb shell su -c tcpdump ...`) needs a rooted companion phone. On the
  unrooted Pixel 8a it is skipped and `session.txt` says `wifi_direct_capture=skipped_phone_not_rooted`.
- The PCAP is taken on the phone (PCAPdroid), i.e. after the loss was applied: dropped packets are
  simply missing from it.
- Only the downlink towards the companion phone gets the loss; the phone's uplink is untouched.
