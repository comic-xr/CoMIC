# Speaker script: Video Conferencing on Smartglasses

About 5 minutes in total, 10 slides. The same text is in the speaker notes of each slide.
Lines marked *If asked* are backup facts for questions, not part of the talk.

## Slide 1: Intro (0:00–0:15)

Hello everyone. We are Fardeen and Tejnath. Our project is video conferencing on smartglasses: we look at the protocols that carry the call, what the companion phone does to the video, and how the video adapts.

## Slide 2: The smartglasses call pipeline (0:15–0:45)

We study calls on smartglasses that have a display. On a normal call, your phone talks straight to the network. With glasses there is one more hop: the glasses talk to a companion phone over Bluetooth or Wi-Fi Direct, and the phone talks to the remote caller. Video flows both ways through that phone. So we ask three questions: which protocols carry the call, what the phone does to the video, and how the video adapts when conditions change.

## Slide 3: Measurement methodology (0:45–1:25)

No single tool sees the whole pipeline, so we combine four sources. Packet captures on the phone show the network protocols and timing. Bluetooth HCI snoop logs show the local Bluetooth link. Continuous logcat gives what encrypted packets cannot: codec, resolution, frame rate and bitrate. A bugreport after each call keeps device and codec summaries. Our numbers come from seven Messenger calls on November 14, using Meta Ray-Ban Display glasses and a Pixel 8a. Each call has one minute of baseline, one minute with the phone's incoming bandwidth capped at 250 or 100 kilobits per second, and two minutes of recovery.

*If asked:* PCAPdroid captures without root through Android's VPN service. The cap is an ingress policer on wlan0 that drops excess traffic. Six of the seven calls have phase-aligned packet coverage; Run 1 has runtime logs only.

## Slide 4: Protocol framework (1:25–2:05)

Our first question is about protocols. On the network side, media travels as RTP over UDP, with RTCP carrying feedback. STUN checks connectivity, and the call goes either directly or through a TURN relay. The local side is different. Video and control travel either over Bluetooth, using RFCOMM on top of L2CAP, or over TCP on Wi-Fi Direct. Of the six calls with packet coverage, four used Bluetooth and two used Wi-Fi Direct. Voice is separate again: it uses a Bluetooth hands-free connection, even when video uses Wi-Fi Direct. So one call is really three transport paths, joined at the phone.

*If asked:* Bluetooth video in Runs 2, 4, 5 and 6; Wi-Fi Direct in Runs 3 and 7. We do not name a specific congestion-control algorithm.

## Slide 5: Phone processing: camera uplink (2:05–2:40)

Our second question is what the phone does. Start with the camera direction, in Run 7. The glasses send HEVC video at 360 by 640, about fifteen frames per second. The phone sends AV1 at 720 by 1280 to the network, about fourteen frames per second. A different codec and a different size mean the phone is not just forwarding packets. It decodes, resizes and re-encodes. Note that the larger size is an enlargement of the same image; it does not add detail.

*If asked:* 4,242 frames decoded over 283 seconds gives 15.0 FPS in; 699 frames over 50 seconds of baseline gives 13.97 FPS out.

## Slide 6: Phone processing: display downlink (2:40–3:15)

The display direction in the same call is the mirror image. The phone receives AV1 at 720 by 1280 from the caller. It sends the glasses a separate HEVC stream at only 184 by 240. The frame rate is preserved: 14.84 frames per second decoded and 14.85 encoded. So the two links carry independently encoded video. What arrives at the phone is not what the glasses receive, and you have to measure both sides.

*If asked:* the 0.01 FPS difference comes from slightly different counter windows. Encoded FPS is the phone's output, not a measured display refresh. We did not identify the exact crop or scaling filter.

## Slide 7: Adaptation of the local video stream (3:15–3:50)

Our third question is adaptation. This is twenty seconds of Run 4, before any restriction. The line is the bitrate the phone commands its encoder to use for the glasses stream. It moves from 147 up to 200 kilobits per second, then drops to 100 and 85. The resolution briefly steps up to 240 by 320 and comes back, and the frame-rate setting falls from 15 to 7. So even in an ordinary call, the phone keeps adjusting bitrate, image size and frame rate.

*If asked:* these are encoder commands, not measured throughput. The bandwidth cap in this run starts about 14 seconds after the excerpt ends.

## Slide 8: Adaptation under a bandwidth cap (3:50–4:35)

Now we cap the phone's incoming bandwidth. The chart shows the frame rate the phone decodes from the network, for each call. In all seven calls it drops sharply during the cap, the orange bars, and returns close to baseline afterward. Run 2, for example, goes from about 24 to 8 and back to 23. On the right is Run 7. The incoming video shrinks from 720 by 1280 down to 134 by 240. The stream to the glasses keeps its setting of 184 by 240 at 15 frames per second, yet its output falls from about 15 to 8. The setting did not change; the phone simply had fewer frames to work with.

*If asked:* Runs 3 and 7 start near 15 FPS and the others near 24, so runs are shown separately. This is not a controlled 100 versus 250 kbps comparison, because the calls differ in starting mode and path. Across calls the restricted glasses-stream output ranged from 1.6 to 8.0 FPS.

## Slide 9: Conclusion (4:35–5:05)

To conclude. One: a smartglasses call uses RTP over UDP to the network, Bluetooth or Wi-Fi Direct to the glasses, and separate Bluetooth voice. Two: the phone transcodes video in both directions. Three: the phone adjusts its encoder during the call, and a network cap reduces frame rate on both sides, which then recovers. This is a small study: seven calls, one phone model and one app. Next we would repeat it with a controlled source video and measure delay and quality at the display.

## Slide 10: Thank you (5:05–5:15)

Thank you for listening. We are happy to take your questions.
