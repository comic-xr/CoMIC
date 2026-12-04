# dto/video

Bodies for `/videos`, the upload and playback URLs, and the two ways a recording enters a session: ingest of a finished live recording, and queued processing of an uploaded file.

| File | What it is |
| --- | --- |
| `VideoAssetResponse.java` | A video: ids, title, date, duration, status, shot stats, thumbnail URL, raw `storageKey` (not playable on its own), size |
| `VideoAssetUpdateRequest.java` | `title` (required) and `thumbnailUrl`; the only fields a person can edit |
| `VideoIngestRequest.java` | `POST /sessions/{id}/videos`: a finished live recording with the stats the live pipeline reported; status defaults to `COMPLETE` |
| `VideoProcessingRequest.java` | `POST /sessions/{id}/videos/process`: an uploaded file's storage key, title, date, duration and size; no stats, processing computes them |
| `UploadUrlRequest.java` | `sessionId` and optional `contentType`, which decides the stored file's extension |
| `UploadUrlResponse.java` | `uploadUrl`, `storageKey`, `expiresAt` |
| `PlaybackUrlResponse.java` | Short-lived playback `url` and `expiresAt` |
| `VideoTelemetryResponse.java` | `fps` and the ordered `frame` / `shot_event` messages |

Exercised by `VideoAssetControllerTest`, `TrainingSessionControllerTest` and `VideoProcessingControllerTest`; see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
