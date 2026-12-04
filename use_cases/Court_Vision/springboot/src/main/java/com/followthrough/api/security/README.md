# security

Stateless bearer-token authentication. `POST /auth/login` (or `register`)
returns an HMAC-SHA256 JWT whose subject is the user id; each later request
sends it as `Authorization: Bearer <token>`. There is no server-side
session, no CSRF token and no roles: every signed-in account has the same
permissions, and services scope data by the user id in the token.

| File | What it does |
| --- | --- |
| `JwtService.java` | Issues and validates tokens, signed with `followthrough.jwt.secret` and valid for `followthrough.jwt.expiration-minutes` |
| `JwtAuthenticationFilter.java` | Reads the bearer header and, if the token is valid, puts the user id in the security context; an invalid or missing token leaves the request unauthenticated |
| `SecurityConfig.java` | The filter chain: CSRF off, stateless sessions, CORS from `CorsConfig`; permits `/auth/register`, `/auth/login`, Swagger UI, `/v3/api-docs/**`, `/actuator/health`, `/h2-console/**` and `GET /videos/local-blob/**`, and requires authentication for everything else. Also defines the BCrypt `PasswordEncoder` |
| `CurrentUser.java` | Returns the authenticated user id, so services can be unit-tested with a mocked `CurrentUser` |

The secret has no default: export `FOLLOWTHROUGH_JWT_SECRET` (at least 32
bytes) before `./mvnw spring-boot:run`. Tests get a fixed secret from
`pom.xml`.

Tested in
[src/test/.../security](../../../../../../test/java/com/followthrough/api/security/README.md);
the filter chain itself is exercised by every MockMvc controller test.

```bash
./mvnw test -Dtest='com.followthrough.api.security.*Test'
```
