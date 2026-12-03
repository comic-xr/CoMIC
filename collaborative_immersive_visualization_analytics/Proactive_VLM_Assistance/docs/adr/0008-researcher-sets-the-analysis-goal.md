# A researcher sets the Analysis Goal, and the User and the agent get the same words

A researcher writes one Analysis Goal per Dataset in its settings file. The researcher reads it to the User before they put on the headset, and the agent gets it in the Space description at every Help-Needed Moment ([ADR 0009](0009-agent-guides-at-help-needed-moments.md)). We decided this because an agent with no goal can only point at what stands out, not at what matters for the analysis. ProactiveVA's agent keeps an "overall task" among its knowledge while its users are told the study's task. The paper doesn't say how the agent gets it, so giving both the same words is our reading of that design, not something it specifies.

We rejected having the User declare a goal, because ADR 0006 still holds: how much help the agent gave would depend on the User doing an extra task. We also rejected leaving the agent to infer a goal from attention alone, since no source shows an inferred goal can replace a stated one.

## Consequences

- The goal is context, not evidence. A Card never says or implies that the User is pursuing it or has met it, and never uses its words. A Card may say tentatively what task the User seems to be after, their Inferred Intent, when what they did shows it, even where that overlaps the goal, as ProactiveVA's wording does ("It seems as if you are..."). This was narrowed from "never says the User is pursuing it" once the agent began inferring intent ([ADR 0009](0009-agent-guides-at-help-needed-moments.md)): on Iris, comparing the species on a field is both the likeliest task and close to the goal, so the old rule would have barred stating the task at all. The prompt doesn't spell this permission out, as spelling it out made the model stay silent more often where an offer was wanted (ADR 0009). A check stops a Card sharing 4 or more words in a row with the goal. ADR 0006's rule on what a Card can say is unchanged.
- A goal says what to look for, never what is there. A goal that stated a finding would hand the agent data it couldn't otherwise see, against ADR 0005.
- The User reports nothing, so the study still can't score findings against the goal as ProactiveVA does. It measures behaviour and researchers' offline ratings, as ADR 0006 says.
- The goal isn't shown in the Space. Nothing checks that the researcher read the exact words, so the briefing has to follow the settings file. `session.json` records the words the agent got.
- A Dataset with no goal in its settings file runs as before, which is how to compare sessions with and without one.
