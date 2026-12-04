# dto/calendar

Bodies for `/calendar/events`. The same request record is used for create and update.

| File | What it is |
| --- | --- |
| `CalendarEventRequest.java` | Title, date, start and end time, location, training type (required); notes, goals, status, linked `sessionId` (optional) |
| `CalendarEventResponse.java` | The stored event with its `eventId` |

Exercised by `CalendarEventControllerTest` and `CalendarEventServiceTest`; see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
