# domain

The JPA model. Entities use string business keys (`user-001`,
`session-001`, ...) because that is what the web app's API contract
expects. Sessions and videos hold aggregate statistics only; per-frame
telemetry is kept separately as one JSON document per video. Hibernate
creates and updates the tables (`spring.jpa.hibernate.ddl-auto=update`).

| File | Kind | What it is |
| --- | --- | --- |
| `User.java` | Entity, `users` | Account: email (login), BCrypt password hash, profile, tier, usage, preferences |
| `TrainingSession.java` | Entity, `training_sessions` | A session owned by a user: date, duration, shots, makes, averages, status, location, type |
| `VideoAsset.java` | Entity, `videos` | A recording in a session: storage key, optional playback key, thumbnail URL, status, shot stats, size |
| `VideoTelemetryRecord.java` | Entity, `video_telemetry_records` | A video's full telemetry stream as one JSON array, with its fps |
| `CalendarEvent.java` | Entity, `calendar_events` | A planned or completed training slot, optionally linked to a session |
| `UserPreferences.java` | Embeddable | Default duration, preferred types, units, default metric and chart, display flags, notifications |
| `NotificationPreferences.java` | Embeddable | Four notification switches |
| `UsageStats.java` | Embeddable | Videos processed, storage used and live minutes, each with a limit |
| `ProcessingStatus.java` | Enum | `QUEUED`, `PROCESSING`, `COMPLETE`, `FAILED` |
| `TrainingType.java` | Enum | `SHOOTING`, `CONDITIONING`, `SKILLS`, `SCRIMMAGE`, `RECOVERY` |
| `CalendarEventStatus.java` | Enum | `COMPLETED`, `UPCOMING`, `MISSED` |
| `SubscriptionTier.java` | Enum | `FREE`, `BASIC`, `PREMIUM` |
| `Units.java` | Enum | `METRIC`, `IMPERIAL` |
| `ChartType.java` | Enum | `LINE`, `BAR`, `SCATTER` |
| `MetricKey.java` | Enum | Analytics metrics; serialised as the web app's camelCase names (`shootingPercentage`, ...) |

Tested in
[src/test/.../domain](../../../../../../test/java/com/followthrough/api/domain/README.md)
for the setters and conversions nothing else reaches, and through the
repository and service tests for the rest:

```bash
./mvnw test -Dtest='com.followthrough.api.domain.*Test'
```
