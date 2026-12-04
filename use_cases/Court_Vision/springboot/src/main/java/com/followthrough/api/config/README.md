# config

Spring configuration that is not specific to one feature: the thread pool
for background processing, CORS for the web app, the OpenAPI document
metadata, and the seeder that gives a fresh database a demo account.

| File | What it does |
| --- | --- |
| `AsyncConfig.java` | `@EnableAsync`; a `ThreadPoolTaskExecutor` (core 2, max 4, queue 50, threads named `video-proc-`) for `@Async` work such as `VideoProcessingRunner` and `LiveRecordingPreparer` |
| `CorsConfig.java` | Allows `GET`, `POST`, `PUT`, `DELETE` and `OPTIONS` from the origins in `followthrough.cors.allowed-origins` |
| `OpenApiConfig.java` | Title `FollowThrough API`, version `v1`, for the springdoc Swagger UI |
| `DataSeeder.java` | `CommandLineRunner`: on an empty users table creates the demo account `patrick.doyne@followthrough.app` / `followthrough-dev`, then seeds nine sessions with one video each and calendar events, each step only if its own table is empty |

Tested in [src/test/.../config](../../../../../../test/java/com/followthrough/api/config/README.md)
(`AsyncConfigTest`, `DataSeederTest`, `OpenApiConfigTest`); `CorsConfig`
and the seeded data are also exercised by every `@SpringBootTest` in the
suite.
