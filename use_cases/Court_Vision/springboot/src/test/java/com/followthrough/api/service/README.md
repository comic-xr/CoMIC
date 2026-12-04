# Tests: service

Unit tests for the services, mostly with Mockito, plus the subprocess orchestration run against real shell scripts. No GPU, CUDA, Node or FFmpeg is needed.

| File | What it covers |
| --- | --- |
| `AuthServiceTest.java` | Registration with a hashed password, duplicate email, login with right credentials, unknown email and wrong password giving the same message |
| `UserServiceTest.java` | Partial updates of profile, tier, preferences, notifications and the usability-settings document |
| `CalendarEventServiceTest.java` | Create with and without a linked session, explicit status, listing with only `from`, update |
| `AnalyticsServiceTest.java` | Shot-weighted averages and totals, recent-three versus prior-three deltas, no sessions |
| `CppVideoProcessorTest.java` | Runs the [fixture scripts](../../../../../resources/fixtures/README.md) as the detector and preparation script: success, playback copy or not, no thumbnail, non-zero exits, timeout, binary that cannot start, missing telemetry, interrupt; the upload is never modified |
| `LiveRecordingPreparerTest.java` | Telemetry handed to the preparation script as JSONL, outputs relocated, video completed whether or not a thumbnail appears; uses the same fixtures |
| `VideoProcessingRunnerTest.java` | Order of the processing steps, thumbnail and playback-copy relocation, a video deleted before processing, the failure path |
| `VideoProcessingTransactionsTest.java` | Status transitions for video and session, the shot-count roll-up, and each operation when the video is gone |
| `StubVideoProcessorTest.java` | Deterministic results from file size, clamping for tiny and huge files, a missing file, interrupt handling |
| `TelemetryJsonlParserTest.java` | fps from the metadata line, make and miss totals, averages only from completed shots, zero shots, unknown message types, blank lines |
| `RelationalTelemetryStoreTest.java` | `@DataJpaTest`: save and load through real H2, unknown id, replacing a payload |
| `LocalUploadUrlServiceTest.java` | The extension chosen per content type (including casing and recorder parameters), unknown types, the session in the key |
| `LocalPlaybackUrlServiceTest.java` | The real file when one was uploaded, the sample-video fallback otherwise and for keys outside the storage root |
| `LocalVideoFileStoreTest.java` | Deletes the file, treats a missing file or empty key as nothing to do, refuses keys outside the storage root |
| `VideoStorageKeysTest.java` | Thumbnail and playback key derivation |

100 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.service.*Test'
```

Code under test: [src/main/.../service](../../../../../../main/java/com/followthrough/api/service/README.md).
