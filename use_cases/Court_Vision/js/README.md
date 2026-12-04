# js

The local WebRTC signaling relay: the AWS-free stand-in for Kinesis Video
Streams' signaling channel during development and on the single EC2
instance.

| File | What it is |
| --- | --- |
| `mock-websocket.js` | A WebSocket server on `ws://localhost:8080` that forwards every JSON message one client sends to every other connected client. It does not interpret offers, answers or ICE candidates. Messages of type `diagnostic` (sent by the live page from a phone) are printed and not forwarded |
| `package.json`, `package-lock.json` | One dependency, [`ws`](https://www.npmjs.com/package/ws) |

Its two clients are the web app's live page (the WebRTC master,
`follow-through-pro-19/src/services/webrtc-live.ts`) and the C++ backend
`follow_through_webrtc` (the viewer, [cpp/](../cpp/README.md)). Start order
does not matter: the backend sends a `ready` message when it connects and
the page re-sends its offer whenever it sees one.

## Run it

Needs Node.js (22 is what the project uses).

```bash
cd js
npm install
node mock-websocket.js      # prints [relay] client connected / forwarding lines
```

It is process 1 of the four in the root [README](../README.md#running-it-locally);
on the EC2 instance it runs as `ft-relay.service` or under supervisord
([deploy/](../deploy/README.md)), behind Caddy at `/relay`.
