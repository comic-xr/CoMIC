# services

Everything that crosses the browser's edge: the REST API client, the live
WebRTC session with the C++ backend, and the camera. Components never call
`fetch`; they use the query options here (or the service functions for
mutations). Also here: court geometry (pipeline coordinates to court
coordinates and zones) and the local shot-correction store.

## API client

Three layers, each built on the one before it:

| File | What it is |
| --- | --- |
| `http.ts` | Transport: `request()` attaches the bearer token from `localStorage` (`followthrough.token`), encodes query parameters, and turns RFC 7807 problem details into `ApiError` (with field errors). `API_BASE_URL` is `VITE_API_BASE_URL`, else `http://localhost:8082/api/v1` on localhost and `<origin>/api/v1` anywhere else |
| `followthrough.ts` | One function per REST endpoint, grouped as `sessionsService`, `analyticsService`, `videosService` (including the upload), `calendarService`, `authService`, `userService`; maps 1:1 onto the Spring Boot controllers |
| `queries.ts` | TanStack Query options for each read (`sessionsQuery`, `videosQuery`, `videoTelemetryQuery`, `calendarQuery`, `userQuery`, ...). There is deliberately no shots query: shots are derived from telemetry (`../hooks/use-session-shots.ts`, `../hooks/use-all-shots.ts`) |

## Live session

| File | What it is |
| --- | --- |
| `webrtc-live.ts` | `WebRTCLiveSession`: the WebRTC connection to `follow_through_webrtc`. Signals through the WebSocket relay (address from `../config/streaming.ts`), sends the camera, receives per-frame telemetry on a DataChannel, reconnects with backoff, and manages the send bitrate (`bitrateEnvelope`, `nextSendCapKbps`, `tuneVideoSdp`); also stats and diagnostics helpers (`summariseStats`, `parseEncoderStats`, `describeCandidateInit`) |
| `webrtc-backoff.ts` | The reconnection schedule: delay before each retry (with jitter), attempt timeout, `MAX_ATTEMPTS` |
| `camera.ts` | `CameraSource`: `getUserMedia` for the live page, and classification of camera errors (denied, unavailable, other) |

## Other

| File | What it is |
| --- | --- |
| `court-geometry.ts` | Converts between pipeline space (feet, origin at the rim) and court space, distance from the rim, and shot zones |
| `shot-corrections.ts` | Human corrections to the detector's make/miss calls, held locally because the API has no shot endpoint; the intended endpoint shape is documented in the file |
| `analytics.utils.ts` | `mean()`, the one presentation-side helper left here |

## Tests

| File | What it covers |
| --- | --- |
| `webrtc-live.test.ts` | The telemetry replay buffer in `WebRTCLiveSession` |
| `webrtc-live.reconnect.test.ts` | The reconnection state machine, through injected fake sockets and peer connections |
| `webrtc-backoff.test.ts` | Retry delays and attempt timeouts |
| `webrtc-encoder-stats.test.ts` | Encoder stats parsing, SDP tuning, the bitrate envelope and send-cap steps |
| `webrtc-diagnostics.test.ts` | Stats summaries and candidate descriptions |
| `court-geometry.test.ts` | Coordinate conversion both ways, distance, zones and sides of the floor |
| `origin-defaults.test.ts` | Away from localhost, the API and relay addresses default to the page's own origin (jsdom with a non-localhost URL) |

`http.ts`, `followthrough.ts` and `queries.ts` have no unit suite here;
they are exercised by running the app against the Spring Boot API
([`../../../LOCAL_DEV.md`](../../../LOCAL_DEV.md)), whose own tests cover
the contract.

```bash
npx vitest run src/services
```
