# Tests: repository

Checks that the derived query methods do what their names say, against a real database.

| File | What it covers |
| --- | --- |
| `RepositoryIntegrationTest.java` | `@DataJpaTest` (real H2 and Hibernate, no web layer, no `DataSeeder`): sessions newest first for one user only, paginated video library, a session's videos, inclusive calendar date ranges; each test builds its own data |

5 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.repository.*Test'
```

Code under test: [src/main/.../repository](../../../../../../main/java/com/followthrough/api/repository/README.md).
