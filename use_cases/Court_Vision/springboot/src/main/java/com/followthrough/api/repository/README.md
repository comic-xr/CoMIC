# repository

Spring Data JPA repositories, one per entity. Queries are derived from
method names; the `..._User_UserId...` finders are how services restrict
every lookup to the signed-in account. Videos have no owner column of their
own, so their finders go through the session's user.

| File | Entity | Notable queries |
| --- | --- | --- |
| `UserRepository.java` | `User` | `findByEmail` (login), `existsByEmail` (registration) |
| `TrainingSessionRepository.java` | `TrainingSession` | A user's sessions by date ascending or descending; scoped `findBySessionIdAndUser_UserId`, `existsBySessionIdAndUser_UserId` |
| `VideoAssetRepository.java` | `VideoAsset` | Paginated library by date; a session's videos; scoped lookup by video id |
| `CalendarEventRepository.java` | `CalendarEvent` | All of a user's events, or those between two dates (inclusive); scoped lookup; events linked to a session |
| `VideoTelemetryRepository.java` | `VideoTelemetryRecord` | Plain `JpaRepository`, keyed by video id |

Tested against a real H2 database with `@DataJpaTest` in
[src/test/.../repository](../../../../../../test/java/com/followthrough/api/repository/README.md):

```bash
./mvnw test -Dtest='com.followthrough.api.repository.*Test'
```
