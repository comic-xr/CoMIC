# The agent guides the User at Help-Needed Moments, instead of linking back to their attention

**Amended ([#209](https://github.com/OpenCIVAN/Proactive-VLM/issues/209)):** with the row Findings setting on, a Finding may be about the rows the User read, citing their Dwells and stating their exact values, and it is checked live. It is off by default for now. See "Amended: row Findings" below.

The agent no longer links the User back to their own earlier attention. It is a VLM adaptation of ProactiveVA (Zhao et al., IEEE TVCG 32(1), 2026). At a Help-Needed Moment, a long pause or a repeated action, the agent first says in free text what the User did, the Observation; then a second model call judges from the Attention History, the User's view, Chart Projections, the Analysis Goal and the Observation whether to step in (below, "A moment takes two model calls"). If it does, it shows an Offer Card in the paper's wording. If the User presses A, the agent works on the offer in up to 3 visible steps. It may look at a Chart from a side or turn it, and it ends with a Finding about the whole Chart, which stays on the Chart as a note. We decided this because the linking agent didn't help. In three recorded sessions, its 30 model answers led to 4 Cards shown, and all 4 faded unanswered. It never acted on a Chart, and it only saw a Chart through the User's view, where a faced Chart spans about 150 to 290 px of a 1024 px capture. The design is [#76](https://github.com/OpenCIVAN/Proactive-VLM/issues/76). The linking agent is tagged `pre-proactive` in git.

## What it replaces

- **Guiding replaces linking.** This supersedes the half of [ADR 0006](0006-agent-links-from-attention-user-records-nothing.md) that says the agent links from attention. Its other half stays: the User records nothing. Accepting takes A, and declining takes B or nothing. The User never writes or says anything, and the agent starts every Card. ADR 0006's rule that a Card never says or implies what the User found also stays. Its rule that a Card says only what the User looked at, not what they think, goes: offers use the paper's wording, such as "It seems as if you are having difficulties...".
- **Help-Needed Moments replace Breakpoints.** The glossary used to say that a Breakpoint, where the User's activity changes course, was the only kind of moment at which the agent could show a Card. A pause, with the User idle, was never such a moment. That rule is reversed. A long pause or a repetition is now the moment, because ProactiveVA takes those as the signs that a user may need help. A pause is thinkTime of at least 3 s, the paper's default. The chime-in policy goes with Breakpoints, including the 20 s spacing between Cards. Three limits stay: one Card at a time, no offer while the agent works, and an offer dropped if the faced Chart changed before it arrived.

## Findings may carry unchecked numbers

A Finding's number is the model's estimate from the images, marked as approximate by the prompt, and nothing checks it live. As [ADR 0005](0005-agent-sees-only-what-the-user-could-see.md) says, without the CSV a check can only test whether a number matches something the agent was given. That would drop aggregate Findings almost at random. So a User can see a wrong number, with only the marking as a warning. Findings are scored by people afterwards against the CSV, as ADR 0005 allows.

## The pointing test failed, so the agent doesn't mark areas

The design had the agent outline the area of a Chart a Finding is about, with a box in a Chart Projection's image mapped onto the Chart. Before any old code was deleted, a test checked whether Qwen3.5-9B can box a named area on each of Iris's three Charts, cropped from a capture of the User's view. Each Chart got 10 samples with the Analysis Goal and 10 without, each scored by its overlap with a reference box computed offline from where the Marks stand. The test passed if more than half of the boxes reached IoU 0.5. It failed, with **8 of 60 (13%)** where 31 were needed ([#78](https://github.com/OpenCIVAN/Proactive-VLM/issues/78), result comment):

- On the bars, 8 of 20 passed, with a mean IoU of 0.49. The boxes were in the right place but too big.
- On the scatter, none of 20 passed. 19 of the 20 boxes overlapped the reference box, but the median box was 5.4 times its area.
- On the heatmap, none of 20 passed. Every box landed in the corner where DXR's black anchor block stands, the darkest thing in the crop, so this says more about the setup than about pointing.
- Even with every heatmap box counted as good, the total would be 28 of 60, still a fail.

So marking was dropped, and [#87](https://github.com/OpenCIVAN/Proactive-VLM/issues/87), the ticket for it, closed as `wontfix`. A step has no `mark`, boxes aren't mapped onto Charts, and no outline is drawn. Every Finding is about the whole Chart. Two things weren't tested: boxes on Chart Projections rather than on the User's view, and the heatmap with the anchor cropped out or the question reworded. A rerun on those would be the place to start if marking is reconsidered.

## A moment takes two model calls

At first a Help-Needed Moment took one model call, which answered `focus`, `intent`, `why` and `offer` in one constrained JSON judgement. Two pilots in a row scored 0 of 10 on each cluster case, on `intent` ([#113](https://github.com/OpenCIVAN/Proactive-VLM/issues/113)) and then on `focus` ([#118](https://github.com/OpenCIVAN/Proactive-VLM/issues/118)). Inside the JSON, the model copied the few-shot examples' `focus` templates and never named a value. Asked directly in free text, the same model named the group the User swept over in 7 of 10 samples on each cluster case ([#109's direct probe](https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893504262)). Tam et al. (2024, arXiv 2408.02442) find that format restrictions cost reasoning, and recover it by answering in free text first; ProactiveVA (Sec. 4.1) also describes the user's sequence before it infers their intent.

So a moment now takes two calls ([#119](https://github.com/OpenCIVAN/Proactive-VLM/issues/119)). The first, the Observation, is sent the judgement's own messages with one question added (under an Observation-only image set, which the offer eval tries, with images the judgement doesn't get), the same at every moment and naming no behaviour, and answers in free text with no response form and a token limit of its own. The second is the judgement as before, with the Observation added to its User message as the agent's own observation of the moment. Its form, rules, examples and checks are unchanged, and the numbers check still traces a Card's numbers to the request only, never to the Observation, which is logged and never shown. A moment whose Observation fails, times out, is cut short or is blank gets no Card (`no_observation`) and no judgement. The cost is a second call's latency: each call may take 25 s, down from 30 s, so both answer inside the Space's 60 s wait. At the first run's median model latency under image set D, 2.5 s, a moment takes about 5 s. The Observation is on by default; a setting turns it off for a pilot's control arm, making a moment one call again, the judgement sent exactly as before: `--no-observation` in the sidecar, `OFFER_EVAL_OBSERVATION=off` in the offer eval.

## Considered Options

- **Keep the linking agent and tune it:** rejected because of the recorded sessions above. Linking never acts on a Chart, and it can only show what the User has already seen.
- **ProactiveVA's parallel agents:** the paper runs several agents in parallel. One model call is enough here because only exploration guidance is kept. Onboarding tips and checking the User's results aren't built.
- **The paper's DeepSeek-V3:** rejected because it doesn't read images locally. Qwen3.5-9B stays on the localhost sidecar ([ADR 0007](0007-agent-is-a-localhost-sidecar-on-an-open-model.md)).
- **Check Findings live:** rejected, because without the CSV there is nothing to check a Finding against (above).

## Consequences

- There are two conditions, `none` and `proactive`. `template` and `linker` are gone. With no condition that leaves the images out, the study shows whether the agent helps, not whether vision is the reason.
- The agent can report on a side of a Chart the User hasn't seen, because Chart Projections do its looking.
- The Analysis Goal reaches the model at every Help-Needed Moment ([ADR 0008](0008-researcher-sets-the-analysis-goal.md)). A Card still never says the User is pursuing the goal or has met it, or uses its words, though it may say tentatively what task the User seems to be after, as ADR 0008 now allows.
- The few-shot examples haven't been tuned, and the first reading of the offer eval shows the agent offers too often where silence is right. Against Qwen3.5-9B, in one run, an offer reached the User in 34 of 40 samples (85%) of moments labelled `offer`, and in 19 of 30 (63%) of moments labelled `silent` ([#88](https://github.com/OpenCIVAN/Proactive-VLM/issues/88)). Two likely causes are noted there. A Chart Visit still going on is sent without its Skims. And no check stops an offer that says the User is pursuing the Analysis Goal.
- In the first sessions with the real model, offers copied the examples' wording, such as "summarize what this Chart shows", named no field, and named Charts by Spec file, which the User never sees. Turning between Charts also made one moment per return, seconds apart. The paper does two things that had been left out. It infers the user's analytical intent from the data they touched before it suggests anything (Sec. 4.1, Subtask 2), and it treats a sequence of interactions as one help-needed event. So the model now names the task it infers, on named fields, before its offer, and the offer proposes that task. Charts are named by what they show. A run of returns with no new Seen Row is one moment. The few-shot examples are built from the Space's own Charts and fields, so they name no field the Space lacks. In one run of the offer eval on Iris, no offer copied an example word for word, and offers proposed one task, comparing SepalWidthCm across the species, about as often as they did with examples on made-up fields (41 of 46 offers, against 46 of 53).
- When ADR 0008's goal rule was narrowed, telling the model in the prompt that it may say tentatively what task the User seems to be after cost offers where they were wanted and changed nothing where silence was. Over three offer eval runs of each wording, with the same checks, the old wording showed an offer in 113 of 120 samples labelled `offer` (94%), and in 39 of 90 labelled `silent` (43%). The added permission showed 104 of 120 (87%) and 40 of 90 (44%), and the model chose silence on 10 `offer` samples against 1. Without its example ("It seems as if you are comparing..."), it showed 105 of 120 (88%) and 40 of 90 (44%). So the prompt keeps the old wording. Under it, 14 of 152 Cards shown said "you are comparing" or "weighing", which ADR 0008 now allows. No Card in those nine runs was stopped for the goal's words.
- 3 s may need piloting. In the recorded sessions, which look like development runs, a 3 s pause came about 1.5 to 2 times a minute.

## Amended: row Findings

Since [#200](https://github.com/OpenCIVAN/Proactive-VLM/issues/200), the agent offers tasks about the rows the User just read, such as "compare the three rows you read on PetalLengthCm, PetalWidthCm and SepalLengthCm". A Finding about the whole Chart, read from images, couldn't answer them. In the passing demo take (`Recordings/demo/2026-11-19T12-10-06Z/`), the Card offered to show 3 rows, and the Finding made a claim about sepal widths over the whole Chart that the same frame showed was wrong ([#206](https://github.com/OpenCIVAN/Proactive-VLM/issues/206)). The step request already carried the values the User saw, in the moment's Attention History, but the step prompt left it out.

So the sidecar has a model setting, row Findings (`--row-findings`, [#209](https://github.com/OpenCIVAN/Proactive-VLM/issues/209)). With it on, each step is given the Attention History's lines, as the moment's prompt has them, but not the Pace Facts, the Observation or the Structure Fact. A Finding is then one of two kinds:

- **About rows:** it cites the Dwells whose rows it is about and states their values exactly.
- **About the whole Chart:** it cites none, and its numbers are still estimates from the images, marked approximate.

This narrows "Findings may carry unchecked numbers" above. The cited rows are something the agent was given, so a number about them can be checked live without the CSV, as ADR 0005 requires. A number marked approximate stays unchecked, as before. With row Findings on, a Finding is checked on its title and label after the model answers, by the offer checks' own logic, in this order:

1. its cited ids are Dwells in the history;
2. each number not marked approximate is a cited row's value, or follows from the cited rows under the offer numbers check's tracing restricted to them;
3. it doesn't say what the User found;
4. it names no Chart by Spec file or tag.

The first check it fails ends the run unfinished, with no retry, and the step's log line names the check and its error. A run's length and its logs stay simple, and the User sees the Space's existing "Sorry, I couldn't finish." rather than an untraced number. Whether a row Finding's wording is true, such as which row is widest, isn't checked live. The Finding eval grades that.

With row Findings off, the step prompt is exactly as before and nothing checks a Finding. A later ticket of #206 turns the setting on by default, unless the Finding eval's rule fails.

### The Finding eval's verdict ([#214](https://github.com/OpenCIVAN/Proactive-VLM/issues/214)): row Findings fail, so they are off by default

The Finding eval replayed the 190 offers of C + Pace Facts + `attended` on `offer` cases graded `would_accept` yes in `Recordings/offer-eval-arms-attended/`, each 3 times under the old step prompt and 3 times with row Findings, interleaved, on `Qwen/Qwen3.5-9B` (1,140 runs, 0 of 3,037 step calls timed out). A `claude-opus-5-5` grader, blind to the prompt, graded the 585 distinct Findings against the study's Iris (`Recordings/finding-eval/`):

| Prompt | Answers the offer | Correct | Unfinished |
|---|---|---|---|
| the old prompt | 3/570 (1%) | 148/343 (43%) | 227/570 (40%) |
| row Findings | 179/570 (31%) | 167/242 (69%) | 328/570 (58%) |

Row Findings answered the offer 30.9 points more often (case-level p = 0.031 over 10 cases) and were correct 25.9 points more often (p = 0.078 over 7 cases), but left 17.7 points more runs unfinished (p = 0.018 over 10 cases), past the rule's 5 points. So the rule fixed before the run fails them, and the default flips off in the same commit; the flag stays, to turn them on. Of row Findings' 328 unfinished runs, the numbers check stopped 231 (`untraced_number`), the cited ids check 51 and the Chart naming check 17, and 29 answers were cut off (`finish_reason_not_stop`); all 227 of the old prompt's were cut off. The grader is an LLM judge, not yet validated against human raters.

### The researcher overrides the verdict: row Findings are on by default

The researcher turned row Findings back on by default after reading the verdict, overriding the rule fixed before the run. The rule weighed unfinished runs against the old prompt's, but a Finding the User sees matters more than a run that ends "Sorry, I couldn't finish": per run, row Findings gave a correct Finding as often as the old prompt or more (167/570 against 148/570), and one that answers the offer 31% of the time against 1%. Most of their extra unfinished runs are their own live checks stopping a Finding (231 of 328 by the numbers check), not answers cut off. The cost is more unfinished runs, so fewer accepted offers end in a Finding. The demo video (#201) needs both of its accepted offers to end in a Finding, so it takes more takes to pass.
