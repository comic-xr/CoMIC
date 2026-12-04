# dto/user

Bodies for `GET` and `PUT /users/me`, and the `user` part of an `AuthResponse`. The update requests use boxed types so that a missing field means "leave unchanged".

| File | What it is |
| --- | --- |
| `UserResponse.java` | Id, name, email, position, team, avatar initials, tier, usage, preferences; never the password hash |
| `UserUpdateRequest.java` | Partial profile update, including nested preferences |
| `UserPreferencesResponse.java` | Default session duration, preferred training types, units, default metric and chart type, display flags, notifications, `usabilitySettings` |
| `UserPreferencesUpdateRequest.java` | Partial preferences update |
| `NotificationPreferencesResponse.java` | Training reminders, session completion, weekly digest, missed session |
| `NotificationPreferencesUpdateRequest.java` | Partial notifications update |
| `UsageResponse.java` | Videos processed, storage used and live minutes, each with its limit |

Exercised by `UserControllerTest` and `UserServiceTest` (partial-update rules); see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
