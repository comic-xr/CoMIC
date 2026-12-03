# Next ten runs: Internet bandwidth and glasses-video recovery

Proposed November 3, 2026. This is a collection plan, not a record of completed experiments.

Implementation update: the [student tc guide](TC_STUDENT_GUIDE.md) and `run_tc_profile.sh` implement the high-bandwidth phases as an explicit **10 Mbps reference**, changed in place on the same TBF shaper. For that implementation, read “unrestricted” below as this verified high-bandwidth reference and label results as 10 Mbps, not unlimited. This avoids deleting the queue at the start of recovery. All restricted rates and phase durations remain as specified below.

## Question

How do Internet-side adaptation and the companion phone's glasses-facing adaptation interact when available bandwidth falls and then recovers? We particularly want to see whether the incoming stream recovers before local resolution/bitrate does, and whether lower incoming load improves local feedback responsiveness.

## Fixed setup

Use the same Messenger version, two phones, Meta Display, incoming prerecorded moving video, audio mode, and network route for every run. Keep both endpoints' Internet paths stable except for the intentional rate limit. The receiver's companion phone and glasses remain close together at a fixed distance and orientation. Keep the glasses-camera upload off throughout; confirm the receiving phone reports no outgoing video. Keep audio enabled consistently in both directions. The remote sender continues sending the same video.

Replay the same video from the same point for each measured run. A sender camera aimed at a fixed monitor playing the video is acceptable. Include a visible running timer or frame counter. Start a fresh call for each run and allow 30 seconds of warm-up before the measured timeline. Keep the call connected when the bandwidth restriction is removed so that recovery is observable.

Apply the rate limit to the receiving companion phone's **Internet downlink**, at a dedicated router or Linux gateway. The cap includes that phone's incoming network traffic, including audio and overhead; it is not a video-encoder target or a Bluetooth limit. Keep background traffic quiet and disable cellular fallback for these trials. Maintain a measured unrestricted connection comfortably above the call's demand, preferably at least 5 Mbps.

## Five profiles, each repeated twice

| Profile | Restriction | Measured timeline | Runs |
|---|---|---|---:|
| A | None | Unrestricted for 300 seconds | 2 |
| B | 1 Mbps | Unrestricted 0–60 s; limited 60–120 s; unrestricted 120–300 s | 2 |
| C | 500 kbps | Same timeline as B | 2 |
| D | 250 kbps | Same timeline as B | 2 |
| E | Two 500 kbps dips | Unrestricted 0–60 s; limited 60–90 s; unrestricted 90–120 s; limited 120–150 s; unrestricted 150–300 s | 2 |

This yields ten five-minute measured runs, plus warm-up. Profile E has the same total restricted duration as C, split into two episodes. Compare the final recovery over the first 150 seconds after the last restriction ends, which is available in both profiles. Use two blocks, each containing all five profiles in a randomized order; save the order. Do not count within-run feedback samples as independent trial repetitions.

The levels are starting choices informed by the current roughly 1.3–1.7 Mbps incoming-video examples. Confirm in a short pilot that the unrestricted source is comfortably above 1 Mbps. If the source starts much lower, revise the levels once before the ten-run batch and keep the revised levels identical across repeats. The pilot is a capture/setup check and is not one of the ten analyzed runs.

## Rate limiter setup

A Linux gateway using `tc`/TBF is suitable. Shape the gateway egress toward the receiving phone, filtering to that phone so other devices are unaffected. Keep the same queue policy and a documented finite queue-time bound across profiles; an initial 100 ms shaper queue bound is reasonable to test in the pilot. Record the actual rate, burst setting, queue policy, and queue/drop counters. Do not deliberately add random loss or extra delay in this batch. Natural queueing and queue-overflow drops should still be measured.

TBF supports both rate and queue limit/latency parameters; a large uncontrolled shaper queue could introduce its own delay. Reference: [Linux TBF documentation](https://man7.org/linux/man-pages/man8/tc-tbf.8.html). Validate achieved shaping rates separately from the call; do not run a saturating speed test during the measurement.

## Capture every run as one synchronized bundle

- Internet PCAP at the gateway for the receiving phone; retain both directions. Check a pilot while the call is active to verify the media-bearing traffic is captured. If possible, also capture the sender side.
- Full Bluetooth HCI snoop on the receiving companion phone; verify full ACL data in the pilot, not just a short `btsnooz` snapshot. Capture both endpoint HCI logs when available, but the receiving phone is the priority.
- Continuous Android logcat on both phones from before warm-up until after recovery. Generate bugreports after the run. Save a distinct file for every endpoint/run.
- Exact limiter-change timestamps and a session note: profile, repeat, devices, app version, video source, camera/audio states, physical separation, and any source/camera/route changes.
- Where feasible, record the glasses display showing the incoming counter. This provides displayed-frame age, freezes and sharpness recovery; local encoder FPS alone is not displayed FPS.

Synchronize the gateway and phone clocks and record their offsets. At each rate change, save the wall-clock time on the gateway and an event marker in the phone log. Keep capture methods identical throughout the batch.

## What the analysis will show

For each run, align the applied bandwidth cap, incoming video bitrate/resolution/FPS, local encoded bitrate/resolution/FPS, local feedback RTT, and visible freezes/frame age where captured. Use the last 30 seconds of the unrestricted baseline and last 30 seconds of each continuous restricted phase for stable-window comparisons; preserve the full time series for transition analysis. Profile E's 30-second restricted phases should be treated as transients rather than assumed steady state.

The main results are:

1. How quickly Internet input and local glasses output reduce their rates after the cap is applied.
2. Which stage reduces resolution or cadence first, and whether the local stream changes even when it already operates far below the Internet cap.
3. Whether local feedback becomes faster when incoming traffic falls, suggesting a load-dependent local bottleneck.
4. How long incoming video and the glasses rendition take to recover after the cap is removed; report separately and mark recovery not reached by the end of capture when applicable.
5. Whether repeated restriction creates extra resolution cycling or prolongs the final recovery relative to one continuous restriction.

This batch focuses on Internet bandwidth with a stable local wireless arrangement. Distance changes, camera-upload toggling, additional loss, and added latency should be varied in later batches so each experiment has a clear interpretation.
