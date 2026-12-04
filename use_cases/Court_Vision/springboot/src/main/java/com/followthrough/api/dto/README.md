# dto

Request and response bodies: Java records, one sub-package per area of the
API. Requests carry Bean Validation annotations (`@NotBlank`, `@NotNull`,
`@PositiveOrZero`, ...) that controllers enforce with `@Valid`; a failure
becomes a 400 Problem Details response with per-field errors (see
[exception](../exception/README.md)). Entities are never serialised
directly; services map them to these records.

| Package | What it carries |
| --- | --- |
| [analytics/](analytics/README.md) | Analytics summary, deltas and per-session series points |
| [auth/](auth/README.md) | Register and login requests, the token response |
| [calendar/](calendar/README.md) | Calendar event request and response |
| [common/](common/README.md) | The generic page wrapper |
| [session/](session/README.md) | Training session request and response |
| [user/](user/README.md) | User profile, preferences, notifications and usage |
| [video/](video/README.md) | Videos, telemetry, upload and playback URLs, ingest and processing requests |

The records have no logic of their own (except `PageResponse.of`); they are
exercised by the controller tests, which assert on the JSON they produce
([src/test/.../controller](../../../../../../test/java/com/followthrough/api/controller/README.md)).
