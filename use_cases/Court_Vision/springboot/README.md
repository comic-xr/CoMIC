# springboot: the FollowThrough REST API

The API that owns FollowThrough's accounts, training sessions, videos,
telemetry, calendar and analytics. The web app
([follow-through-pro-19/](../follow-through-pro-19/README.md)) talks to it
for everything except the live stream itself, and it runs the upload
pipeline: when a file is uploaded it calls the C++ detector and the Node
playback-preparation script, stores the telemetry, and leaves the uploaded
recording exactly as it arrived.

- Java 17, Spring Boot 4.1.1 (`spring-boot-starter-parent`), built with the
  Maven wrapper (Maven 3.9.16).
- Spring Web MVC, Spring Data JPA (Hibernate), Bean Validation, Actuator.
- Spring Security with stateless JWT bearer tokens (jjwt 0.13.0), BCrypt
  password hashes.
- H2, stored on disk locally (`local-data/`) and in memory under test. The
  PostgreSQL driver is on the classpath but not configured yet.
- springdoc-openapi for the Swagger UI.
- JaCoCo for branch coverage and PIT for mutation testing.

## Layout

| Path | What it is |
| --- | --- |
| [pom.xml](pom.xml) | Dependencies, the surefire overrides tests run with, JaCoCo and PIT configuration |
| `mvnw`, `mvnw.cmd`, [.mvn/](.mvn/README.md) | Maven wrapper; no local Maven install is needed |
| [src/](src/README.md) | Application and test sources |
| [src/main/resources/](src/main/resources/README.md) | `application.properties`: port, context path, database, storage, JWT, processing engine |
| [src/main/java/com/followthrough/api/](src/main/java/com/followthrough/api/README.md) | The application, by package (below) |
| [src/test/](src/test/README.md) | JUnit 5 tests and the shell-script fixtures that stand in for the C++ and Node steps |
| `.gitattributes`, `.gitignore` | Line endings for the wrapper scripts; ignores `target/`, `local-data/`, `local-video-storage/` |

Packages under `com.followthrough.api`:

| Package | Role |
| --- | --- |
| [config](src/main/java/com/followthrough/api/config/README.md) | Async thread pool, CORS, OpenAPI metadata, demo-data seeder |
| [controller](src/main/java/com/followthrough/api/controller/README.md) | REST endpoints |
| [service](src/main/java/com/followthrough/api/service/README.md) | Business logic, video processing, storage and telemetry seams |
| [domain](src/main/java/com/followthrough/api/domain/README.md) | JPA entities, embeddables and enums |
| [dto](src/main/java/com/followthrough/api/dto/README.md) | Request and response records, one sub-package per area |
| [repository](src/main/java/com/followthrough/api/repository/README.md) | Spring Data JPA repositories |
| [security](src/main/java/com/followthrough/api/security/README.md) | JWT issuing and validation, the filter chain, the current-user lookup |
| [exception](src/main/java/com/followthrough/api/exception/README.md) | Application exceptions and their mapping to Problem Details responses |

## Configuration

All settings are in
[src/main/resources/application.properties](src/main/resources/application.properties);
any of them can be overridden with a JVM system property
(`-Dname=value`). The ones that matter when running it:

| Setting | Value | Notes |
| --- | --- | --- |
| `FOLLOWTHROUGH_JWT_SECRET` (environment) | none | Required. Feeds `followthrough.jwt.secret`; HMAC-SHA256, so at least 32 bytes. The API does not start without it, and changing it invalidates every issued token |
| `server.port` | `8082` | 8080 is the signalling relay and 8081 the web app |
| `server.servlet.context-path` | `/api/v1` | Every endpoint below is under this path |
| `followthrough.processing.engine` | `stub` | `stub` invents plausible numbers and writes no telemetry; `cpp` runs the real pipeline (CUDA, TensorRT, the built C++ binary and Node) |
| `followthrough.cpp.binary-path` | `../cpp/build/follow_through_batch_gpu` | Use `../cpp/build/follow_through_batch_cpu` for the CPU detector |
| `followthrough.cors.allowed-origins` | `http://localhost:8081` | Comma-separated |
| `spring.datasource.url` | `jdbc:h2:file:./local-data/followthrough` | Delete `local-data/` to start clean |
| `followthrough.storage.local.directory` | `local-video-storage` | Where uploads, thumbnails and playback copies are written |
| `followthrough.jwt.expiration-minutes` | `1440` | Token lifetime |

The `cpp` engine also reads `followthrough.cpp.working-directory`,
`followthrough.cpp.timeout-minutes` and the `followthrough.node.*`
properties; the defaults assume `springboot/`, `cpp/` and
`follow-through-pro-19/` are sibling directories and the API is started
from `springboot/`.

## Running it

Requires a JDK 17 or newer. From this directory:

```bash
export FOLLOWTHROUGH_JWT_SECRET="$(openssl rand -base64 48)"   # keep it for the session

# Without the GPU pieces: uploads go through the stub processor
./mvnw spring-boot:run

# With the real upload pipeline (needs cpp/build and follow-through-pro-19's npm install)
./mvnw spring-boot:run -Dspring-boot.run.jvmArguments="-Dfollowthrough.processing.engine=cpp"
```

It is ready when it prints `Started FollowthroughApiApplication`. Then:

```bash
curl http://localhost:8082/api/v1/actuator/health     # {"status":"UP"}
```

- Swagger UI: `http://localhost:8082/api/v1/swagger-ui/index.html`; the
  spec is at `/api/v1/v3/api-docs`.
- [LOCAL_DEV.md](../LOCAL_DEV.md) covers the whole stack, and
  [WALKTHROUGH.md](../WALKTHROUGH.md) takes a fresh clone to a processed
  video without a GPU.

### Demo account

On an empty database `DataSeeder` creates the account
**`patrick.doyne@followthrough.app` / `followthrough-dev`** (user id
`user-001`) with nine sample training sessions, one video per session and
a set of calendar events. It runs only when the users table is empty, so an
existing `local-data/` keeps whatever it already holds.

## Testing

```bash
./mvnw test       # all tests, against an in-memory H2 database
./mvnw verify     # tests plus a JaCoCo report at target/site/jacoco/index.html
./mvnw org.pitest:pitest-maven:mutationCoverage   # mutation testing, slow, run on demand
```

The surefire configuration in `pom.xml` points the datasource at
`jdbc:h2:mem:followthrough-test` and supplies a fixed JWT secret, so tests
need no environment variable and never touch `local-data/`. Nothing in the
suite needs a GPU, CUDA, Node or FFmpeg: the processing engine stays `stub`,
and `CppVideoProcessor` is tested against the shell scripts in
[src/test/resources/fixtures/](src/test/resources/fixtures/README.md).

One package at a time:

```bash
./mvnw test -Dtest='com.followthrough.api.service.*Test'
./mvnw test -Dtest='VideoAssetControllerTest'      # a single class
```

`./mvnw test` runs 217 tests in about 25 seconds on the development
machine. Per-package coverage is described in
[src/test/java/com/followthrough/api/](src/test/java/com/followthrough/api/README.md).

## Endpoints

All paths are relative to `http://localhost:8082/api/v1`. Every endpoint
requires `Authorization: Bearer <token>` except the two under `/auth`,
`/actuator/health`, the Swagger UI and spec, and `GET` on
`/videos/local-blob/**`. Every query is scoped to the signed-in account: a
resource that belongs to someone else returns the same 404 as one that does
not exist. Errors are returned as RFC 9457 Problem Details.

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/auth/register` | Create an account; returns a token and the user (201) |
| POST | `/auth/login` | Sign in; returns a token and the user |
| GET | `/users/me` | The signed-in user, with usage and preferences |
| PUT | `/users/me` | Partial update of profile and preferences |
| GET | `/sessions` | All of the user's training sessions (not paginated) |
| GET | `/sessions/{sessionId}` | One session |
| POST | `/sessions` | Create a session (201) |
| PUT | `/sessions/{sessionId}` | Update a session's editable fields |
| DELETE | `/sessions/{sessionId}` | Delete a session and its video records; linked calendar events are unlinked, not deleted (204) |
| GET | `/sessions/{sessionId}/videos` | A session's videos |
| POST | `/sessions/{sessionId}/videos` | Register a finished live-session recording, with the stats the live pipeline reported (201) |
| POST | `/sessions/{sessionId}/videos/process` | Queue an uploaded file for offline processing; returns the `QUEUED` video at once (202) |
| GET | `/videos` | The video library, paginated (`page`, `size`, default size 20) |
| GET | `/videos/{videoId}` | One video |
| PUT | `/videos/{videoId}` | Rename a video or set its thumbnail URL |
| DELETE | `/videos/{videoId}` | Delete a video, its telemetry and its stored files (204) |
| GET | `/videos/{videoId}/telemetry` | The stored frame and shot-event telemetry, with fps |
| PUT | `/videos/{videoId}/telemetry` | Store the telemetry a live session collected; the thumbnail is then made in the background |
| GET | `/videos/{videoId}/playback-url` | A short-lived URL to play the video from |
| POST | `/videos/upload-url` | A short-lived URL to PUT a recording to, and its storage key |
| PUT | `/videos/local-blob/{storageKey}` | Local stand-in for an S3 upload; requires a real `Content-Type` (204) |
| GET | `/videos/local-blob/{storageKey}` | Local stand-in for an S3 download; no token needed |
| GET | `/calendar/events` | Calendar events, optionally limited with `from` and `to` (ISO dates) |
| POST | `/calendar/events` | Create an event (201) |
| PUT | `/calendar/events/{eventId}` | Update an event |
| DELETE | `/calendar/events/{eventId}` | Delete an event (204) |
| GET | `/analytics/summary` | Totals and averages across the user's sessions, with deltas between the three most recent sessions and the three before them |
| GET | `/analytics/shooting` | One point per session for the trend charts |
| GET | `/actuator/health` | Health check |

An upload goes `POST /videos/upload-url`, then `PUT` the file to the URL
returned, then `POST /sessions/{sessionId}/videos/process`; the video
moves from `QUEUED` through `PROCESSING` to `COMPLETE` (or `FAILED`) as
`VideoProcessingRunner` works through it on the async pool.
