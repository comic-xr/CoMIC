# types

TypeScript types only, no runtime code. They describe the two contracts the
app depends on: the Spring Boot REST API and the C++ pipeline's telemetry.
When either side changes its payloads, these files change with it.

| File | What it is |
| --- | --- |
| `telemetry.ts` | Domain models mirroring the API's DTOs (`springboot/src/main/java/com/followthrough/api/dto`): `TrainingSession`, `VideoAsset`, `AnalyticsSummary`, `SeriesPoint`, `CalendarEvent`, `UserProfile`, `VideoTelemetryResponse`, their input types and enums. Also `Shot`, which the API does not store: it is derived on the client from telemetry (`../lib/telemetry-shots.ts`, `../lib/live-shot.ts`) |
| `api.ts` | Response envelopes and transfer types: `PageResponse<T>` (only `/videos` is paginated), `PlaybackUrlResponse`, `UploadUrlResponse`, `VideoIngestInput`, `AuthResponse` |
| `overlay-telemetry.ts` | The C++ pipeline's per-frame wire schema, the same whether it arrives live on the WebRTC DataChannel or stored as JSONL from `GET /videos/{id}/telemetry`: `FrameTelemetry` (boxes, pose keypoints, apex point), `ShotEventMessage`, plus `WebRTCConnectionState` and the relay's `SignalingMessage` |

## Tests

Types have no runtime tests of their own. They are checked by the type
checker, and the suites that parse real telemetry against them
(`../lib/telemetry-shots.test.ts`, `../lib/live-shot.test.ts`,
`../services/court-geometry.test.ts`) fail if the shapes drift:

```bash
npx tsc --noEmit
npx vitest run src/lib/telemetry-shots src/lib/live-shot
```
