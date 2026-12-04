# config

Static configuration for live sessions. Read by `../services/webrtc-live.ts`,
`../services/camera.ts` and `../lib/live-diagnostics.ts`.

| File | What it is |
| --- | --- |
| `streaming.ts` | `signalingConfig.relayUrl`: the WebSocket signaling relay's address, from `VITE_SIGNALING_RELAY_URL` or, when unset, `ws://localhost:8080` on localhost and the page's own origin at `/relay` (`wss` on HTTPS) anywhere else. `LIVE_CAPTURE`: what the Live page asks the camera for, as ideals (1280x720 at 60 fps), with the reasoning for that size in the comment |

## Configuration

Set `VITE_SIGNALING_RELAY_URL` in `follow-through-pro-19/.env.local`
(gitignored) to point at a relay other than the default. Vite reads it at
dev-server start and build time.

## Tests

The address defaults away from localhost are tested in
`../services/origin-defaults.test.ts`:

```bash
npx vitest run src/services/origin-defaults
```
