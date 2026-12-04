# dto/session

Bodies for `/sessions`. The request holds only the fields a person edits; shot counts and averages are computed by the pipeline, and a new session starts at zero with status `QUEUED`.

| File | What it is |
| --- | --- |
| `TrainingSessionRequest.java` | Name, date, duration in minutes, location, training type |
| `TrainingSessionResponse.java` | The session with its id, shot statistics and processing status |

Exercised by `TrainingSessionControllerTest`; see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
