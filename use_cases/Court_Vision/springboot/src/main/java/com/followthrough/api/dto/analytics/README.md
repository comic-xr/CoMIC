# dto/analytics

Response bodies for `GET /analytics/summary` and `GET /analytics/shooting`, built by `AnalyticsService` from the session aggregates.

| File | What it is |
| --- | --- |
| `AnalyticsSummaryResponse.java` | Totals (sessions, shots, makes, training minutes), shooting percentage and averages, plus `deltas` |
| `DeltasResponse.java` | Change between the three most recent sessions and the three before them, for shooting percentage, shots, distance and duration |
| `SeriesPointResponse.java` | One point per session for the trend charts: id, label, date, percentage, shots, makes, averages |

Exercised by `AnalyticsControllerTest` and `AnalyticsServiceTest`, which assert on these values; see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
