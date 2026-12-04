# src/main/resources

Runtime configuration for the API.

| File | What it is |
| --- | --- |
| [application.properties](application.properties) | The only configuration file; each setting is commented in place |

What it sets:

- **Server:** port `8082`, context path `/api/v1`.
- **CORS:** `followthrough.cors.allowed-origins=http://localhost:8081`.
- **Database:** H2 on disk at `./local-data/followthrough` (relative to
  where the API is started, normally `springboot/`), user `sa`, empty
  password, `ddl-auto=update`.
- **Local storage:** `followthrough.storage.local.directory=local-video-storage`
  and `followthrough.storage.local.base-url=http://localhost:8082/api/v1`,
  the stand-in for an S3 bucket.
- **JWT:** `followthrough.jwt.secret=${FOLLOWTHROUGH_JWT_SECRET}` (no
  default; the API will not start without it) and a 1440-minute expiry.
- **Processing:** `followthrough.processing.engine=stub`, and for the `cpp`
  engine the detector binary, working directory and timeout
  (`followthrough.cpp.*`) and the Node preparation script, its command
  prefix (`npx,tsx`), working directory and timeout (`followthrough.node.*`).

Any property can be overridden at start-up, for example:

```bash
./mvnw spring-boot:run -Dspring-boot.run.jvmArguments="-Dfollowthrough.processing.engine=cpp"
```

Tests do not read a separate file: `pom.xml`'s surefire configuration
overrides `spring.datasource.url` (in-memory H2) and
`followthrough.jwt.secret` as system properties.
