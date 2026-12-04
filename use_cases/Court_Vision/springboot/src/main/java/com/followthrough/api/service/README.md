# service

Business logic and the upload pipeline. Every user-facing service resolves
the caller through `CurrentUser` and scopes its queries to that account, so
another account's data looks the same as data that does not exist. Storage,
playback, telemetry and processing sit behind interfaces with a local
implementation each, so an S3 or NoSQL version can replace them without
changing the callers.

**Domain services**

| File | What it does |
| --- | --- |
| `AuthService.java` | Registration (rejects a duplicate email) and login; issues the JWT |
| `UserService.java` | Reads and partially updates the signed-in user's profile and preferences |
| `TrainingSessionService.java` | Session CRUD; deleting a session removes its videos and unlinks its calendar events |
| `VideoAssetService.java` | Video CRUD, ingest of live recordings, starting offline processing, telemetry storage, upload and playback URLs; deletes stored files and telemetry with a video and recounts its session |
| `CalendarEventService.java` | Calendar CRUD, optionally limited to a date range |
| `AnalyticsService.java` | Summary totals and per-session series, computed from session aggregates |

**Upload processing**

| File | What it does |
| --- | --- |
| `VideoProcessor.java` | Interface: process a file, return results, telemetry, thumbnail and an optional playback copy |
| `StubVideoProcessor.java` | Default (`followthrough.processing.engine=stub`): deterministic numbers from the file size, no telemetry; used by every test |
| `CppVideoProcessor.java` | `engine=cpp`: runs `follow_through_batch_gpu` (or the CPU binary) for JSONL telemetry, then `prepare-playback.ts` via `npx tsx` for the thumbnail and, when needed, an H.264 copy |
| `VideoProcessingRunner.java` | `@Async` orchestration: mark processing, run the processor, store results and telemetry, relocate the thumbnail, or mark failed |
| `VideoProcessingTransactions.java` | The transactional database steps the runner calls, in a separate bean so the transaction proxy applies |
| `LiveRecordingPreparer.java` | `@Async`: runs the preparation script over a live recording's stored telemetry to make its thumbnail, then marks it complete |
| `TelemetryJsonlParser.java` | Parses the detector's JSONL (metadata line, then `frame` and `shot_event` lines) into results and messages |
| `VideoProcessingException.java` | Thrown when a subprocess step fails, times out or cannot start |

**Storage and telemetry seams**

| File | What it does |
| --- | --- |
| `UploadUrlService.java`, `UploadUrl.java` | Interface and result for a short-lived upload URL |
| `LocalUploadUrlService.java` | Points the upload URL at `LocalBlobStorageController`; picks the stored extension from the content type |
| `PlaybackUrlService.java`, `PlaybackUrl.java` | Interface and result for a short-lived playback URL |
| `LocalPlaybackUrlService.java` | Returns a local blob controller URL for a stored file; falls back to a fixed sample video when nothing was uploaded, as for the seeded videos |
| `VideoFileStore.java`, `LocalVideoFileStore.java` | Deleting stored files; refuses keys outside the storage root |
| `VideoStorageKeys.java` | Derives the `-thumbnail.jpg` and `-playback.mp4` keys from an upload's key |
| `TelemetryStore.java`, `RelationalTelemetryStore.java` | Saves, loads and deletes a video's telemetry; locally one JSON row per video in H2 |

Tested in
[src/test/.../service](../../../../../../test/java/com/followthrough/api/service/README.md),
mostly as plain unit tests with Mockito; the subprocess classes run against
the [fixture scripts](../../../../../../test/resources/fixtures/README.md):

```bash
./mvnw test -Dtest='com.followthrough.api.service.*Test'
```
