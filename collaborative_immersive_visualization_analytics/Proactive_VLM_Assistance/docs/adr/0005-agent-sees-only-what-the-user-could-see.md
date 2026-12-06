# The agent sees only what the User could see

No part of the agent (the VLM, the sidecar, or any checker) reads a Dataset's CSV, in any form, including its header. The agent gets the Specs; the rows that tooltips showed, during Dwells or too briefly for a Dwell (Skims), though the model is told only some of a Skim's values (below); rendered views and Chart Projections; and the session's interaction events. Unity still reads the CSV to draw the Charts. We decided this because in some settings the User has no access to the raw data, and the agent has to work under the same limit to be any use there. It also has to work on any Dataset, including ones the model has never seen.

## Consequences

- Field names in the Space description come from the Specs, not the CSV header.
- A Skim's record keeps every value its tooltip showed, and the sidecar receives the row as the tooltip showed it, but the model is told only the values of the fields that place or size its Mark on its own Chart, so it knows where on the Chart the User's ray swept. Identifier Fields and a field that only colours the Marks are left out: they say nothing about where a Mark stands, and on Iris they would hand over the species, `Species` outright and `Id` too, since the shuffled copy the offer eval opens keeps setosa at `Id` 1–50.
- Claims about a whole Chart, the agent's Findings ([ADR 0009](0009-agent-guides-at-help-needed-moments.md)), can only come from reading its views. They are worded as tentative and measured offline, never checked against the data live.
- A number in such a claim is the model's estimate from the views, marked as approximate. Nothing filters it, because without the CSV a check can only test whether a number matches something the agent was given, which drops aggregate claims almost at random. A User can see a wrong number with only that marking as a warning.
- Researchers may use the CSV offline to label the agent's claims true or false.
