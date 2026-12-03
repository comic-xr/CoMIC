# Using tc for the next smartglasses experiments

Hi Fardeen and Tejnath,

For this batch, use a Linux gateway to restrict the receiving companion phone's Internet download bandwidth. The simplest setup is an Ubuntu laptop with wired Internet and a Wi-Fi hotspot used only by that phone:

```text
Internet → Ethernet → Ubuntu laptop → Wi-Fi hotspot → receiving phone → glasses
                         tc runs here
```

The sending phone uses a separate Internet connection. Keep the glasses and receiving phone stationary and keep glasses-camera uploading off. Use the same incoming moving video and audio settings for every run.

## 1. Prepare the gateway

On Ubuntu, install the tools:

```bash
sudo apt update
sudo apt install iproute2 tcpdump
```

Connect the laptop to the Internet through Ethernet. Enable its Wi-Fi hotspot in Ubuntu's Wi-Fi settings, then connect only the receiving companion phone. Turn off cellular data on the phone for these runs. Verify that it has Internet access through the hotspot.

These commands run on the Linux laptop, not inside Android. Merely putting the laptop on the same Wi-Fi network as the phone does not put it in the traffic path.

## 2. Identify the interface toward the phone

```bash
ip -br address
nmcli device status
```

Find the phone's Wi-Fi IP address in its network settings. For example, if it is `10.42.0.23`, run:

```bash
ip route get 10.42.0.23
```

The output should name the direct hotspot interface after `dev`, such as `wlp2s0`. Substitute your real interface below:

```bash
GLASS_IF=wlp2s0
tc -s -d qdisc show dev "$GLASS_IF"
```

Traffic leaving this interface travels toward the phone. Applying a root shaper here limits the phone's Internet downlink, including audio/video/control traffic and IPv4/IPv6. It does not directly rate-limit the phone-to-glasses Bluetooth connection. This whole-interface example requires a dedicated lab hotspot with only the receiving phone attached. A shared or bridged router needs interface-specific configuration rather than blindly reusing the example.

## 3. Apply and change the bandwidth limit

Before starting the call, install the experiment's initial high-bandwidth setting:

```bash
sudo tc qdisc replace dev "$GLASS_IF" root handle 1: tbf \
  rate 10mbit burst 16kb latency 100ms
```

Use **10 Mbps as the high-bandwidth reference**, after verifying the path can support it. It is an explicit high-rate cap, not literally unlimited. It is comfortably above the roughly 1.3–1.7 Mbps incoming video seen previously. Keep this same reference for all runs.

To reduce bandwidth to **500 kbps** during the call:

```bash
sudo tc qdisc change dev "$GLASS_IF" root handle 1: tbf \
  rate 500kbit burst 4kb latency 100ms
```

For the other restricted conditions, replace `500kbit` with `1mbit` or `250kbit`. Keep `burst 4kb latency 100ms` for all three restricted rates.

To begin recovery, raise the rate on the same shaper:

```bash
sudo tc qdisc change dev "$GLASS_IF" root handle 1: tbf \
  rate 10mbit burst 16kb latency 100ms
```

`rate` is in bits per second; `500kbit` means 500 kilobits/s. `burst` controls how much data may leave in a short burst. `latency 100ms` sets the TBF queue-size budget using rate and burst; it does not deliberately add a fixed 100 ms to every packet or bound the entire network RTT. The high-rate phase uses a larger burst to support its higher rate. Save all three parameters with the data.

During recovery, use `change` instead of deleting/recreating the shaper. Removing a queue can discard queued packets and alter the recovery being measured. An in-place TBF change refills its token bucket and changes queue parameters, so retain the exact command times and counters; the immediate transition can include a short permitted burst.

## 4. Automate each five-minute run

The accompanying `run_tc_profile.sh` supports `baseline`, `1mbit`, `500kbit`, `250kbit`, and `repeat500`. It logs before/after transition timestamps, full tc statistics at transitions, and one-second statistics. It does not start packet capture or Android logging.

First start the captures, establish the call, and allow at least 30 seconds of warm-up with stable incoming video. Then, for example:

```bash
sudo bash run_tc_profile.sh "$GLASS_IF" 500kbit run_500k_repeat1
```

This requires the initial TBF from Step 3 to be installed. It runs 60 seconds at 10 Mbps, 60 seconds at 500 kbps, and 180 seconds at 10 Mbps. For `repeat500`, it applies 500 kbps at 60–90 s and 120–150 s; other periods use 10 Mbps. `baseline` stays at 10 Mbps for all 300 seconds. Each run needs a new output-directory name.

Repeat each of the five profiles twice, interleaving conditions. Keep the call connected during all transitions. The script leaves the interface at 10 Mbps when it finishes and tries to restore that setting if interrupted. Actual times are logged; sleep/scheduling overhead is not treated as exactly zero.

## 5. Check shaping and collect the evidence

During a short pilot, inspect:

```bash
sudo tc -s -d qdisc show dev "$GLASS_IF"
```

Confirm the expected `rate` and increasing `Sent` counters. `backlog` describes queued data, `dropped` counts drops, and `overlimits` indicates throttling events; it is not itself a packet-loss count. Verify the achieved download rate on the phone with a sustained download before the measurement. Stop that download before starting the call experiment. A lightly loaded video call may use less than the cap, which is normal.

In a separate terminal on the gateway, capture both traffic directions on the dedicated hotspot:

```bash
sudo tcpdump -i "$GLASS_IF" -s 0 -U -w run_500k_repeat1_gateway.pcap
```

Start before warm-up and stop with Ctrl-C after recovery. The dedicated interface avoids needing an IPv4-only address filter that could miss IPv6. Gateway capture timestamps are not phone arrival times: Wi-Fi driver queues and wireless delivery remain after capture. Validate shaping with tc byte-counter differences and receiver-side measurements.

Simultaneously save full Bluetooth HCI logs and continuous logcat from the receiving phone, plus the sender logs when available. Record a phone/gateway clock comparison, device/app metadata, and visible video problems. Generate bugreports after the run. Do not run a speed test alongside the measured call.

## 6. Remove the experiment shaper after the call

```bash
sudo tc qdisc del dev "$GLASS_IF" root
```

This removes the experiment root qdisc and lets the kernel use its default. It does not reconstruct a previous custom QoS configuration; these instructions assume the dedicated lab hotspot described above.

Sources: [Linux tc](https://man7.org/linux/man-pages/man8/tc.8.html), [TBF rate/queue parameters](https://man7.org/linux/man-pages/man8/tc-tbf.8.html), [NetworkManager hotspot setup](https://networkmanager.dev/docs/api/latest/nmcli.html). The companion script was syntax-checked and its profile schedules checked locally; actual shaping must be verified on the students' Linux gateway.
