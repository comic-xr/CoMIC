# Tests: controller

End-to-end HTTP tests: each class starts the full application (`@SpringBootTest` with `@AutoConfigureMockMvc`) against in-memory H2 with the seeded demo data, and most import `MockMvcAuthConfig` to act as the demo user. Write tests are `@Transactional` so they roll back, except where noted.

| File | What it covers |
| --- | --- |
| `AuthControllerTest.java` | Register and login, duplicate email (409), unknown email or wrong password (401), short password (400), a new token authenticating later requests, missing or garbage tokens rejected |
| `UserControllerTest.java` | `GET /users/me`; partial `PUT` leaves untouched fields and notifications alone |
| `TrainingSessionControllerTest.java` | Session CRUD, unknown ids (404), validation, delete removing videos but keeping linked calendar events, ingesting a live recording |
| `VideoAssetControllerTest.java` | Library pagination, get, update, delete (with its telemetry and the session recount), telemetry read and write, playback and upload URLs |
| `VideoProcessingControllerTest.java` | `POST /sessions/{id}/videos/process` from `QUEUED` to complete on the async pool with the stub processor, plus validation; not `@Transactional`, deletes what it creates |
| `CalendarEventControllerTest.java` | Listing with and without a `from`/`to` range, create, a full create-update-delete cycle, validation and unknown ids |
| `AnalyticsControllerTest.java` | `/analytics/summary` and `/analytics/shooting` over the seeded sessions |
| `LocalBlobStorageControllerTest.java` | Upload and download round trip, content types by extension and by sniffing the file, form-encoded uploads failing loudly, path traversal; writes to `target/test-local-video-storage` |
| `LocalBlobStorageSecurityTest.java` | Without `MockMvcAuthConfig`: `GET` works with no token, `PUT` is refused |

76 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.controller.*Test'
```

Code under test: [src/main/.../controller](../../../../../../main/java/com/followthrough/api/controller/README.md).
