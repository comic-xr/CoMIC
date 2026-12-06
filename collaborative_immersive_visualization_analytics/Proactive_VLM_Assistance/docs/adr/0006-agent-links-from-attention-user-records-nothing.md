# The agent links from attention; the User records nothing

> **Partly superseded by [ADR 0009](0009-agent-guides-at-help-needed-moments.md).** "The agent links from attention" is superseded: the agent now guides the User at Help-Needed Moments, from their Attention History, their view, Chart Projections and the Analysis Goal. So is the first sentence of the first consequence below, about what a Card can say. "The User records nothing" still holds, and so does the rule that a Card never says or implies what the User found. The rest is kept as it was decided.

The agent works from the User's Attention History (which rows they read on which Chart, for how long, and when). The User declares no Insights, goals or queries, writes no report, answers no rating or questionnaire, and gives no audio. An earlier design had the User declare Insights with a button. We dropped it because how many Cards the agent could offer would then depend on how often the User remembered to press it, and because a system meant to take load off the User shouldn't add a task.

## Consequences

- A Card can say what the User looked at, what the Seen Rows have in common, or what the agent observes. It never says or implies what the User found.
- The study can measure changes in behaviour (revisits, cross-Chart follow-up, interruption cost) and researchers' offline ratings of Cards. It cannot measure the number or quality of the User's insights.
- A long Dwell is not always interest. The Dwell threshold is set from pilot logs.
- A researcher, not the User, sets the Analysis Goal the agent gets alongside the Attention History ([ADR 0008](0008-researcher-sets-the-analysis-goal.md)).
