# Captured traffic: real_call_20261020_043938.pcap

Data kind: captured network measurements. Captured network measurements describe packets seen at the capture point only. Packet traces alone cannot reveal displayed frame rate, displayed resolution, end-to-end latency or visual quality.

## Input

- File: `data/captures/real_call_20261020_043938.pcap` (pcap)
- Packets in file: 15185; analysed after filters: 14990
- Filters: {'ip': None, 'udp_only': True}
- Length basis for bytes: original_wire_length

## Capture summary

- Start (epoch s): 1792485577.032588
- End (epoch s): 1792485629.926360
- Duration: 52.894 s
- Packets: 14990  Bytes: 12441922
- Mean packet rate: 283.40 pkt/s
- Mean bit rate: 1.882 Mbit/s

## Packet sizes (bytes)

- min 50 / mean 830.0 / median 1109 / p95 1278 / max 1280

## Packet arrival intervals

- median 0.146 ms / p95 20.251 ms / p99 42.271 ms / max 98.376 ms; gaps >= 200.0 ms: 0
- Caveat: Arrival intervals reflect capture-point timing, including queuing, bursts and capture-host scheduling. They are not sender timing or application frame timing.

## Protocols and flows

- Packet counts by protocol: {'UDP': 14990}

| Flow | Proto | Packets | Bytes | Mean Mbit/s |
|---|---|---|---|---|
| 10.215.173.1:51859 -> 192.168.1.141:58330 | UDP | 6073 | 5743447 | 0.869 |
| 192.168.1.141:58330 -> 10.215.173.1:51859 | UDP | 4213 | 3824294 | 0.581 |
| 10.215.173.1:44511 -> 57.144.23.135:40003 | UDP | 1699 | 1087205 | 0.174 |
| 10.215.173.1:40334 -> 57.144.78.141:443 | UDP | 830 | 747700 | 0.171 |
| 57.144.23.135:40003 -> 10.215.173.1:44511 | UDP | 1170 | 501176 | 0.080 |
| 172.217.116.4:443 -> 10.215.173.1:54451 | UDP | 336 | 392506 | 0.320 |
| 57.144.78.141:443 -> 10.215.173.1:40334 | UDP | 301 | 48641 | 0.011 |
| 10.215.173.1:54451 -> 172.217.116.4:443 | UDP | 103 | 20408 | 0.017 |
| 172.217.112.4:443 -> 10.215.173.1:41823 | UDP | 16 | 11744 | 0.280 |
| 57.144.78.192:443 -> 10.215.173.1:52217 | UDP | 13 | 9184 | 0.439 |

## RTP / RTCP

- RTP-like flows identified (heuristic).

### 10.215.173.1:51859 -> 192.168.1.141:58330
- RTCP packets: 444 ['PSFB', 'RR', 'RTPFB', 'SR']
- SSRC 0x1ea7e25d: 4975 packets, payload types [98], 612 distinct RTP timestamps
  - Sequence: 4973 received of span 5940, apparent gaps 967, reordered arrivals 1, duplicates 2. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 3960.0, p95 6390.0
  - Millisecond cadence: unavailable (no clock rate supplied)
- SSRC 0x4c9328fc: 589 packets, payload types [96], 589 distinct RTP timestamps
  - Sequence: 589 received of span 946, apparent gaps 357, reordered arrivals 0, duplicates 0. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 960.0, p95 15024.0
  - Millisecond cadence: unavailable (no clock rate supplied)
### 192.168.1.141:58330 -> 10.215.173.1:51859
- RTCP packets: 634 ['RR', 'RTPFB', 'SR']
- SSRC 0x30a29eac: 3341 packets, payload types [98], 447 distinct RTP timestamps
  - Sequence: 3323 received of span 3840, apparent gaps 517, reordered arrivals 2, duplicates 18. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 6570.0, p95 8730.0
  - Millisecond cadence: unavailable (no clock rate supplied)
- SSRC 0x7e37b3a2: 174 packets, payload types [96], 174 distinct RTP timestamps
  - Sequence: 174 received of span 288, apparent gaps 114, reordered arrivals 0, duplicates 0. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 2880.0, p95 19200.0
  - Millisecond cadence: unavailable (no clock rate supplied)

## Unavailable metrics

- RTP timestamp cadence in milliseconds (supply --rtp-clock-hz if the clock rate is known)
- Displayed frame rate
- Displayed resolution
- End-to-end latency
- Visual quality

## Limitations

- Captured network measurements describe packets seen at the capture point only. Packet traces alone cannot reveal displayed frame rate, displayed resolution, end-to-end latency or visual quality.
- Actual device or application output (what the receiving screen showed) is not measured by this project. It needs an independent measurement, such as a screen recording of the receiver.
- RTP identification is a heuristic based on header patterns. Encrypted or proprietary protocols may not be identifiable. SRTP keeps the RTP header readable but encrypts the payload.
- RTP sequence-number gaps are not definitive packet loss. They can come from capture drops, reordering, retransmission or redundancy streams, SSRC multiplexing, or the capture point.

![rates](real_call_20261020_043938_pcap_rates.png)
