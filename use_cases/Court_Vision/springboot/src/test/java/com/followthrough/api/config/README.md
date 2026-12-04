# Tests: config

Tests for the configuration classes, and the shared test configuration that authenticates MockMvc requests.

| File | What it covers |
| --- | --- |
| `AsyncConfigTest.java` | The executor's pool sizes, queue capacity and `video-proc-` thread name prefix |
| `DataSeederTest.java` | With mocked repositories: the seeded values and formulas, and that the user, session and calendar steps are each gated on their own table being empty |
| `OpenApiConfigTest.java` | The OpenAPI bean's title and version |
| `MockMvcAuthConfig.java` | Not a test. Imported by `@SpringBootTest` controller tests: attaches a bearer token for `user-001` (the seeded demo account) to every MockMvc request |

9 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.config.*Test'
```

Code under test: [src/main/.../config](../../../../../../main/java/com/followthrough/api/config/README.md).
