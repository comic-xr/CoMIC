# controller

The REST endpoints. Each controller is thin: it binds and validates the
request, calls one service method and returns a DTO. All paths are under
the `/api/v1` context path, and every endpoint except `/auth/register`,
`/auth/login` and `GET /videos/local-blob/**` needs a bearer token (see
[security](../security/README.md)). The full endpoint table is in the
[module README](../../../../../../../README.md#endpoints).

| File | Base path | Endpoints |
| --- | --- | --- |
| `AuthController.java` | `/auth` | `POST /register` (201), `POST /login` |
| `UserController.java` | `/users` | `GET /me`, `PUT /me` |
| `TrainingSessionController.java` | `/sessions` | list, get, create (201), update, delete (204); `GET` and `POST /{sessionId}/videos` (ingest a live recording, 201); `POST /{sessionId}/videos/process` (queue an upload, 202) |
| `VideoAssetController.java` | `/videos` | paginated list, get, update, delete (204); `GET`/`PUT /{videoId}/telemetry`; `GET /{videoId}/playback-url`; `POST /upload-url` |
| `LocalBlobStorageController.java` | `/videos/local-blob` | `PUT` and `GET /{*storageKey}`: the on-disk stand-in for S3 that the local upload and playback URLs point at |
| `CalendarEventController.java` | `/calendar/events` | list (optional `from`/`to` ISO dates), create (201), update, delete (204) |
| `AnalyticsController.java` | `/analytics` | `GET /summary`, `GET /shooting` |

Tested through MockMvc against the full application context and the seeded
demo account in
[src/test/.../controller](../../../../../../test/java/com/followthrough/api/controller/README.md):

```bash
./mvnw test -Dtest='com.followthrough.api.controller.*Test'
```
