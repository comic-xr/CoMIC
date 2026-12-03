# Captured traffic: real_call_20261020_044233_phone141.pcap

Data kind: captured network measurements. Captured network measurements describe packets seen at the capture point only. Packet traces alone cannot reveal displayed frame rate, displayed resolution, end-to-end latency or visual quality.

## Input

- File: `data/captures/real_call_20261020_044233_phone141.pcap` (pcap)
- Packets in file: 17971; analysed after filters: 17914
- Filters: {'ip': None, 'udp_only': True}
- Length basis for bytes: original_wire_length

## Capture summary

- Start (epoch s): 1792485753.015551
- End (epoch s): 1792485887.953897
- Duration: 134.938 s
- Packets: 17914  Bytes: 13685419
- Mean packet rate: 132.76 pkt/s
- Mean bit rate: 0.811 Mbit/s

## Packet sizes (bytes)

- min 48 / mean 764.0 / median 1088 / p95 1223 / max 1280

## Packet arrival intervals

- median 0.602 ms / p95 37.744 ms / p99 77.725 ms / max 280.602 ms; gaps >= 200.0 ms: 6
- Caveat: Arrival intervals reflect capture-point timing, including queuing, bursts and capture-host scheduling. They are not sender timing or application frame timing.

## Protocols and flows

- Packet counts by protocol: {'UDP': 17914}

| Flow | Proto | Packets | Bytes | Mean Mbit/s |
|---|---|---|---|---|
| 10.215.173.1:58330 -> 107.122.108.97:54437 | UDP | 12536 | 11808584 | 0.700 |
| 10.215.173.1:51659 -> 157.240.14.48:40003 | UDP | 1250 | 828337 | 0.055 |
| 107.122.108.97:54437 -> 10.215.173.1:58330 | UDP | 2942 | 747393 | 0.044 |
| 10.215.173.1:36539 -> 57.144.78.141:443 | UDP | 137 | 117009 | 0.008 |
| 157.240.14.48:40003 -> 10.215.173.1:51659 | UDP | 480 | 57247 | 0.004 |
| 10.215.173.1:56916 -> 172.217.118.4:443 | UDP | 27 | 23127 | 0.769 |
| 10.215.173.1:58559 -> 172.217.118.4:443 | UDP | 22 | 18680 | 0.579 |
| 172.217.118.4:443 -> 10.215.173.1:56916 | UDP | 26 | 11848 | 0.575 |
| 10.215.173.1:60019 -> 57.144.196.3:443 | UDP | 60 | 11466 | 0.001 |
| 172.217.118.4:443 -> 10.215.173.1:58559 | UDP | 22 | 9430 | 0.408 |

## RTP / RTCP

- RTP-like flows identified (heuristic).

### 10.215.173.1:58330 -> 107.122.108.97:54437
- RTCP packets: 1485 ['RR', 'RTPFB', 'SR']
- SSRC 0x30a29eac: 8604 packets, payload types [98], 1190 distinct RTP timestamps
  - Sequence: 8496 received of span 9302, apparent gaps 806, reordered arrivals 26, duplicates 108. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 6750.0, p95 20304.0
  - Millisecond cadence: unavailable (no clock rate supplied)
- SSRC 0x7e37b3a2: 603 packets, payload types [96], 543 distinct RTP timestamps
  - Sequence: 602 received of span 737, apparent gaps 135, reordered arrivals 1, duplicates 1. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 2880.0, p95 19200.0
  - Millisecond cadence: unavailable (no clock rate supplied)
- SSRC 0x0646547a: 1634 packets, payload types [114, 115], 494 distinct RTP timestamps
  - Sequence: 1634 received of span 1634, apparent gaps 0, reordered arrivals 0, duplicates 0. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 13500.0, p95 42066.0
  - Millisecond cadence: unavailable (no clock rate supplied)
### 107.122.108.97:54437 -> 10.215.173.1:58330
- RTCP packets: 1125 ['RR', 'RTPFB', 'SR']
- SSRC 0x4c9328fc: 719 packets, payload types [96], 718 distinct RTP timestamps
  - Sequence: 719 received of span 949, apparent gaps 230, reordered arrivals 2, duplicates 0. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 2880.0, p95 17280.0
  - Millisecond cadence: unavailable (no clock rate supplied)
- SSRC 0x1ea7e25d: 744 packets, payload types [98], 520 distinct RTP timestamps
  - Sequence: 744 received of span 763, apparent gaps 19, reordered arrivals 0, duplicates 0. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 6300.0, p95 12600.0
  - Millisecond cadence: unavailable (no clock rate supplied)
- SSRC 0x5015e0da: 150 packets, payload types [114, 115], 149 distinct RTP timestamps
  - Sequence: 150 received of span 150, apparent gaps 0, reordered arrivals 0, duplicates 0. Apparent gaps in sequence numbers only. This is not a packet-loss measurement.
  - RTP timestamp step (ticks): median 13230.0, p95 27207.0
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

![rates](real_call_20261020_044233_phone141_pcap_rates.png)
