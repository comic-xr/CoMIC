# exception

Application exceptions and the single `@RestControllerAdvice` that turns
them into RFC 9457 Problem Details (`application/problem+json`) responses.

| File | What it is |
| --- | --- |
| `ResourceNotFoundException.java` | A missing resource, or one owned by another account; mapped to 404 |
| `EmailAlreadyExistsException.java` | Registration with an email already in use; 409 |
| `InvalidCredentialsException.java` | Wrong email or wrong password, deliberately indistinguishable; 401 |
| `GlobalExceptionHandler.java` | Maps the above, plus Bean Validation failures (400 with a field-to-message map), `ConstraintViolationException` (400), `ResponseStatusException` (its own status), `NoResourceFoundException` (404) and any other exception (500, logged as `Unhandled exception`) |

Tested in
[src/test/.../exception](../../../../../../test/java/com/followthrough/api/exception/README.md);
the 404, 409, 401 and 400 paths are also hit by the controller tests.

```bash
./mvnw test -Dtest='com.followthrough.api.exception.*Test'
```
