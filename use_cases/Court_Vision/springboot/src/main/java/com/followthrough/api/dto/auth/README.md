# dto/auth

Bodies for the two unauthenticated endpoints, `POST /auth/register` and `POST /auth/login`.

| File | What it is |
| --- | --- |
| `RegisterRequest.java` | `name`, `email` (valid address), `password` (at least 8 characters) |
| `LoginRequest.java` | `email`, `password` |
| `AuthResponse.java` | The issued JWT `token` and the `user` (`UserResponse`) |

Exercised by `AuthControllerTest` (including the validation failures) and `AuthServiceTest`; see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
