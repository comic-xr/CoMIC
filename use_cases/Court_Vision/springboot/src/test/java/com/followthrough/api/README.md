# Tests: com.followthrough.api

JUnit 5 tests for the API, one package per main package. Three styles are
used:

- **Plain unit tests**, with Mockito (`@ExtendWith(MockitoExtension.class)`)
  where a collaborator needs replacing: most of `service`, `security`,
  `domain` and `DataSeederTest`.
- **`@DataJpaTest`** against a real in-memory H2 database:
  `RepositoryIntegrationTest` and `RelationalTelemetryStoreTest`.
- **`@SpringBootTest` with MockMvc**, the whole application against
  in-memory H2 with `DataSeeder`'s demo data: the controller tests and
  `GlobalExceptionHandlerTest`. `config/MockMvcAuthConfig` signs every
  request in as the demo user `user-001`.

| Item | Tests | What it covers |
| --- | --- | --- |
| `FollowthroughApiApplicationTests.java` | 1 | The full application context starts |
| [config/](config/README.md) | 9 | Async pool, seeder, OpenAPI bean; the shared MockMvc auth setup |
| [controller/](controller/README.md) | 76 | Every endpoint over HTTP: status codes, validation errors, not-found cases and authentication |
| [service/](service/README.md) | 100 | Business rules, upload processing, storage and telemetry |
| [domain/](domain/README.md) | 13 | Entity setters and enum conversions not reached elsewhere |
| [security/](security/README.md) | 9 | JWT issue and validate, the bearer filter, the password encoder |
| [repository/](repository/README.md) | 5 | Derived queries against a real database |
| [exception/](exception/README.md) | 4 | Error mapping branches |

Run from `springboot/`:

```bash
./mvnw test                                          # all 217, about 25 s
./mvnw test -Dtest='com.followthrough.api.service.*Test'   # one package
./mvnw test -Dtest='FollowthroughApiApplicationTests'      # one class
./mvnw verify                                        # plus JaCoCo at target/site/jacoco/index.html
```

Tests need no environment variables, GPU, Node or FFmpeg: `pom.xml`
supplies the JWT secret and an in-memory datasource, and the processing
engine stays `stub`. Surefire reports are written to
`target/surefire-reports/`.
