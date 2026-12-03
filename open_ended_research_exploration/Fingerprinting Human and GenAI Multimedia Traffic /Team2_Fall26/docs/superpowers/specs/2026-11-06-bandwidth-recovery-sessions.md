# Bandwidth recovery sessions (10 sessions) - specification

Source: email from Ruizhe (PhD student) received 2026-11-06, plus the accompanying
`TC_STUDENT_GUIDE.md`, `run_tc_profile.sh` and `NEXT_10_RUNS_BANDWIDTH.md` (dated
2026-11-03), copied verbatim into `docs/tc_gateway/`.

## Request (verbatim summary of the email)

Collect 10 sessions to study how video quality adapts to reduced Internet bandwidth
and recovers afterward. For every session use a phone as the sender and the glasses as
the receiver: Sender phone -> Internet -> companion phone -> receiving glasses.

Five conditions, two sessions each (download bandwidth restriction on the receiving
companion phone):

| Condition | Restriction |
|---|---|
| Baseline | No restriction |
| Moderate | 1 Mbps |
| Strong | 500 kbps |
| Severe | 250 kbps |
| Repeated disruption | Two separate 500 kbps restriction periods |

Ordinary restricted session, 5 minutes: first 60 s normal bandwidth; next 60 s
restricted; final 180 s normal bandwidth. Repeated condition: 500 kbps during 60-90 s
and 120-150 s, normal otherwise. Baseline sessions stay unrestricted for 5 minutes.

Method A (phone-side): enable USB debugging, connect only the receiving companion
phone to a computer and run
`adb shell settings put global ingress_rate_limit_bytes_per_second 62500` for 500 kbps;
125000 for 1 Mbps, 31250 for 250 kbps, -1 removes the restriction. The computer only
sends the command; the phone keeps its normal Wi-Fi connection.

Method B (gateway): a Linux laptop as the phone's Wi-Fi gateway with `tc` on the hotspot
interface (guide and script supplied). Choose one method and use it consistently.

Per session collect: Internet packet capture containing the call traffic; the full
Bluetooth HCI snoop log from the receiving companion phone; continuous Android logcat,
followed by a bugreport after the call.

Main goal: understand whether the glasses' video quality recovers as quickly as the
incoming Internet stream after bandwidth returns.

## Decisions for this project

- Method A (adb ingress rate limit) is the primary method in the tool, because the
  captures already run from this Mac over adb. Method B stays documented and its files
  are kept in `docs/tc_gateway/`; `--mode external` remains available for it.
- Timing of the restriction is driven by the tool (`run-e3 --mode adb`), which verifies
  every change by reading the setting back.
- The session bundle (pcap via PCAPdroid, HCI snoop, continuous logcat, bugreport) is
  collected by one script per session.
- The pcap analysis reports an Internet-side recovery time per restricted period so the
  glasses-side recovery (from HCI/logcat, analysed elsewhere) can be compared to it.
- No synthetic captures or fixtures are added; the user collects all real traces.
