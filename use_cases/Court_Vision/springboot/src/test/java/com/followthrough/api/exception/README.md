# Tests: exception

Covers the `GlobalExceptionHandler` branches that real requests do not naturally reach; the 400, 401, 404 and 409 paths are covered by the controller tests.

| File | What it covers |
| --- | --- |
| `GlobalExceptionHandlerTest.java` | `@SpringBootTest`: a mocked service throws an unmapped exception and the response is a 500 Problem Details (the `Unhandled exception` ERROR line in the test log is this test) |
| `GlobalExceptionHandlerUnitTest.java` | No Spring context: a field error with no default message, `ConstraintViolationException` to 400, an unmapped route to 404 |

4 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.exception.*Test'
```

Code under test: [src/main/.../exception](../../../../../../main/java/com/followthrough/api/exception/README.md).
