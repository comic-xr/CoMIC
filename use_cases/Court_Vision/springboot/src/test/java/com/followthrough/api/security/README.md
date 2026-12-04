# Tests: security

Unit tests for token handling and the password encoder. The security filter chain itself is exercised by every MockMvc controller test, and by `LocalBlobStorageSecurityTest` for the unauthenticated `GET`.

| File | What it covers |
| --- | --- |
| `JwtServiceTest.java` | Round trip to the same user id; expired, wrongly signed and garbage tokens rejected |
| `JwtAuthenticationFilterTest.java` | Valid, invalid, missing and non-bearer `Authorization` headers |
| `SecurityConfigTest.java` | The `PasswordEncoder` bean is a BCrypt encoder |

9 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.security.*Test'
```

Code under test: [src/main/.../security](../../../../../../main/java/com/followthrough/api/security/README.md).
