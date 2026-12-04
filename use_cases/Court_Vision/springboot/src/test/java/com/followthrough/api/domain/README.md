# Tests: domain

Small unit tests for entity and enum behaviour that the service and controller tests do not reach, such as setters nothing in the application calls.

| File | What it covers |
| --- | --- |
| `UserTest.java` | `setEmail` and `setUsage`, which UserService and AuthService never call |
| `TrainingSessionTest.java` | Setters overwrite the constructor's values |
| `VideoAssetTest.java` | Setters, and that the playable key prefers the browser-playable copy |
| `CalendarEventTest.java` | `setUser` |
| `UserPreferencesTest.java` | Setters, usability settings kept verbatim or unset by each constructor, defensive copy of the training-type list |
| `NotificationPreferencesTest.java` | Notification setters |
| `UsageStatsTest.java` | Usage setters |
| `MetricKeyTest.java` | Conversion to and from the camelCase wire names, and rejection of unknown names |

13 tests. Run just this package from `springboot/`:

```bash
./mvnw test -Dtest='com.followthrough.api.domain.*Test'
```

Code under test: [src/main/.../domain](../../../../../../main/java/com/followthrough/api/domain/README.md).
