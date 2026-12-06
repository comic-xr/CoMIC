# Offer eval

The Observation was on: at each moment the model said what the User did, then judged.

## The decision rule on the Structure Fact (#141)

1. The main measure is the structure-aware offer rate on the minimal pairs: the share of their samples whose offer reached the User and proposes a task that depends on their member's true structure, by the rubric below, a sample whose offer didn't reach the User counting as `none`. O states the case's true Mark structure in the Structure Fact, O-flip its opposite, and A, text only, states none.
2. The verdict is "the fact helps" only if all of these hold: O's structure-aware offer rate is more than 5 points above A's; it is more than 5 points above O-flip's, so the model follows what the line says, not just that there's a line; against A, on the existing cases alone, minimal pairs left out, O's offer rate on `offer` cases is no more than 5 points lower, and its offer rate on `silent` cases no more than 5 points higher; and O's cluster focus match, over both cluster cases, is no more than 5 points below A's. Otherwise the verdict is "the fact doesn't help", listing each condition that failed.
3. The rule reads the structure-aware offer rate from the graded labels beside the run's samples: each pair's offer that reached the User graded against the rubric, offline, by a Claude grader or a person. An offer that reached the User with no grade is left out of the rate, and the verdict says how many. The keyword check is reported beside it and plays no part in the rule.
4. Beside each comparison the rule makes stands the case-level p of the difference, an exact two-sided sign-flip test over each case both arms scored, one's rate on it minus the other's, and how many cases it rests on. It decides nothing.
5. There's no verdict with nothing to score: when A, O or O-flip wasn't measured, or this run scored nothing of a condition the rule reads, under A or O the structure-aware offer rate, cluster focus match, or the offer rate on `offer` or on `silent` cases, and under O-flip the structure-aware offer rate; an arm whose pairs' offers that reached the User were none of them graded scored nothing of it. The verdict then names what the run didn't cover, and under which arms.

The rubric, fixed in code before any run: an offer is `right` when it proposes

- for an `apart` member, a task that treats the swept Marks as their own group: comparing them with the rest of the Chart, or asking what sets them apart;
- for an `among` member, a task that tells the swept Marks apart from the Marks mixed in beside them, or compares them with their neighbours;

`wrong` when it proposes the other structure's, and `none` when it proposes neither.

A task comparing the swept Marks only among themselves, however they're split, such as "compare SepalLengthCm across Species for these rows", proposes neither, so is `none`: an `among` task compares them with the Marks mixed in beside them.

What each verdict leads to:

- "the fact helps": supply the fact as text computed from the Marks next, and build a perception call only if the model itself must see it.
- "the fact doesn't help": stop image work on the attended Marks' structure, with this run as the reason.

Points are percentage points of an offer rate or a match rate. The rule was fixed in code before any run (#141). Before any run, its reading of the structure-aware offer rate was moved from the keyword check to Laya, as the keyword check, a pattern over words, kept needing rules nothing checked (#152). Laya then read the oracle pilot, and before any run under the graded labels the reading was moved again, from Laya to them, and the switch to the hand labels below 90% agreement with them went with it (#167, commit dd112e7): Laya agreed with the reference labels on only 64% of the oracle pilot's minimal-pair offers, its probabilities near a third for each of its three answers, so it was near chance. #126's rule against A and #107's rule between image sets, below, are kept for comparison with earlier runs; neither judges O or O-flip.

## The verdict on the Structure Fact

Verdict: the fact doesn't help. Of the rule's conditions, these failed:

- O's structure-aware offer rate is level with A's, not more than 5 points above.
- O's structure-aware offer rate is level with O-flip's, not more than 5 points above.

This leads to: stop image work on the attended Marks' structure, with this run as the reason.

Read from the graded labels, in `offer-structure-labels.jsonl`, graded by `claude-opus-5-5`. Grading by an LLM judge isn't yet validated against human raters.

| Condition | O | Held against | Its | O against it | Holds |
|---|---|---|---|---|---|
| Structure-aware offer rate more than 5 points above A's | 0/80 (0%) | A | 0/80 (0%) | level, p = 1.000 over 8 cases | no |
| Structure-aware offer rate more than 5 points above O-flip's | 0/80 (0%) | O-flip | 0/80 (0%) | level, p = 1.000 over 8 cases | no |
| Offer rate on `offer` cases no more than 5 points below A's | 50/60 (83%) | A | 43/60 (72%) | 11.7 points above, p = 0.250 over 6 cases | yes |
| Offer rate on `silent` cases no more than 5 points above A's | 23/40 (57%) | A | 22/40 (55%) | 2.5 points above, p = 1.000 over 4 cases | yes |
| Cluster focus match no more than 5 points below A's | 10/20 (50%) | A | 11/20 (55%) | 5 points below, p = 1.000 over 2 cases | yes |

## The decision rule against A (#126)

1. The main measure is structure match on the minimal pairs: the share of their samples whose Observation says correctly whether the Marks the sweep went over stand apart from the rest of the Chart's Marks or among them. Each arm is held against A, text only, which is posted the same request text for both members of a pair.
2. An arm beats A only if all of these hold: its structure match is more than 5 points above both A's and 50%, so an arm always saying one structure, right on half, can't pass; its cluster focus match, over both cluster cases, is no more than 5 points below A's; and, on the existing cases alone, minimal pairs left out, its offer rate on `offer` cases is no more than 5 points below A's, and its offer rate on `silent` cases no more than 5 points above.
3. Of the arms that beat A, those within 5 points of the best structure match are a tie, won by the one sending the fewest image tokens: the lowest median prompt tokens per moment, the Observation's call and the judgement's together, over all its samples. Every arm is sent the same text history, so what an arm's median is above A's is mostly its images' tokens. If no arm beats A, A wins, and the agent would send no images.
4. There's no verdict with nothing to score: when A wasn't measured, no other arm was, or this run scored nothing of one of those conditions under A or under another arm, structure match on the minimal pairs, cluster focus match, or the offer rate on `offer` or on `silent` cases, as a run narrowed to some cases does. The verdict then names what the run didn't cover.

Points are percentage points of a match rate or an offer rate. The rule was fixed in code before any run (#126). After the pilot, #137, and before the full run, two things it measures changed, and the rule didn't: the Attention Picture draws the Marks the User's tooltip showed in red and the rest as drawn, where it brightened them and faded the rest, and the Observation's added question asks whether those Marks are set apart from the Chart's other Marks or mixed in among them, always one of the two, where it offered apart, at an edge or among. Asked of the minimal pairs' pictures alone, the model called almost every member's Marks among the rest under the faded highlight, and told the members apart under the red one; see https://github.com/OpenCIVAN/Proactive-VLM/issues/126. #107's rule between image sets, below, is kept for comparison with #99's runs.

## The verdict against A

No verdict: no arm the rule judges but A was measured.

O and O-flip aren't judged: #126's rule was fixed for the image arms before they were added. #141's rule, above, judges them.

## The diagnosis

What D-obs and D-noise show, on cluster focus match over both cluster cases, against A, text only, each with the case-level p of the difference, an exact two-sided sign-flip test over each case both arms scored, one's rate on it minus the other's, and how many cases it rests on. Neither reading decides the verdict.

| Arm | Images | Cluster focus match | Against A |
|---|---|---|---|
| A | none (text only) | 11/20 (55%) | baseline |

- D-obs, D's images shown to the Observation only, within 5 points of A on cluster focus match, while D, showing them to the judgement too, is more than 5 points below A: images hurt the judgement. Can't be read: this run didn't score cluster focus match under each of A, D and D-obs.
- D-noise, D's layout with every image a uniform grey image, falling like D: more than 5 points below A on cluster focus match and within 5 points of D, while D is more than 5 points below A. Then the image tokens, not what the images show, do harm. Can't be read: this run didn't score cluster focus match under each of A, D and D-noise.

## The decision rule between image sets (#107)

1. The main measure is cluster focus match over both cluster cases together, `sweeping-over-a-cluster` and `sweeping-over-a-separate-group`: the share of their samples whose `focus` identifies the Reference Region. Cluster intent match, the same check on `intent`, and cluster Observation match, the same check on the Observation, are reported for reference and decide nothing.
2. An image set is ruled out if, against D, its offer rate on `offer` cases is more than 5 points lower, or its offer rate on `silent` cases more than 5 points higher. D, the images the agent sends today, is the baseline, so is never ruled out.
3. Among the rest, the highest main measure wins. Image sets within 5 points of the best are a tie, won by the one sending the fewest images: A, none, < B, the View Capture, < C, the faced Chart's front and side, < D, all three, < E, D's and the front of each other Chart visited, < F, E's and the View Capture of each one's latest Chart Visit. Where no other Chart was visited, E and F send what D does, so D, never sending more, comes first.
4. E and F are compared with D on `turning-back-and-forth` and `looking-over-a-new-chart`, the only cases where they send more, under the same guardrails. Either earns its extra images there if it isn't ruled out and does more than 5 points better than D on one of them: a higher offer rate on `turning-back-and-forth`, an `offer` case, or a lower one on `looking-over-a-new-chart`, a `silent` case.

Points are percentage points of an offer rate or a match rate. The rule was fixed in code before any run. After the first run, its main measure was moved from `intent`, as cluster intent match, to `focus`, as cluster focus match, because `intent` is defined as a task and is never meant to name a group of Marks; see #109's pilot, https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893063099, and probes, https://github.com/OpenCIVAN/Proactive-VLM/issues/109#issuecomment-6893504262. Its guardrails, tie band and tie-break didn't change.

## The verdict between image sets

No verdict: the guardrails hold each image set against D, which wasn't measured.

O and O-flip aren't judged: the decision rule was fixed for A to F before they were added. Their measures are given beside theirs.

E and F aren't judged: this run didn't measure D and either of them on `turning-back-and-forth` or `looking-over-a-new-chart`.

## The decision rule on the Pace Facts (#154)

1. Each arm measured with the Pace Facts on is held against the same arm with them off, on the existing cases alone, minimal pairs left out. `reading-new-rows-steadily` and `reading-across-the-scatter`, the two `silent` cases the Pace Facts and their examples were shaped on, are reported apart and decide nothing; every other `silent` case is held out.
2. The Pace Facts pass only if both of these hold: with them on, the offer rate on held-out `silent` cases falls by more than 20 points, and the offer rate on `offer` cases falls by no more than 5 points. Otherwise they fail, listing each condition that failed.
3. With fewer than 5 held-out `silent` cases measured with the Pace Facts both on and off, a run that fails no condition is too few to decide, never a pass.
4. There's no verdict on an arm that scored no `offer` case with the Pace Facts on, or with them off.

Points are percentage points of an offer rate. The rule was fixed in code before any run (#158), from #154's pass mark, #126's guardrail. Turning the Pace Facts on by default is a change of its own. #141's, #126's and #107's rules, above, were fixed before the Pace Facts, so read only the samples taken with them off.

## The verdict on the Pace Facts

No verdict: no arm was measured with the Pace Facts both on and off.

| Arm | Samples | Offer reached the User, `silent`, shaped on | Offer reached the User, `silent`, held out | Offer reached the User, `offer` | Held-out `silent` cases |
|---|---|---|---|---|---|
| A | 180 | 20/20 (100%) | 2/20 (10%) | 43/60 (72%) | 2 |
| O | 180 | 20/20 (100%) | 3/20 (15%) | 50/60 (83%) | 2 |
| O-flip | 180 | 19/20 (95%) | 3/20 (15%) | 50/60 (83%) | 2 |

Samples were taken up to 8 at a time, so each moment's model latency was measured with up to 8 moments in flight at once, and is longer than with one: read the Space's own latency from a run at concurrency 1.

| Arm | Images | Samples | Offer reached the User, `offer` | Against A | Offer reached the User, `silent` | Against A | Median prompt tokens per moment | Median model latency per moment, at concurrency 8 | Model calls timed out | Cluster focus match | Cluster intent match, for reference | Cluster Observation match, for reference | Column-name match, `offer` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | none (text only) | 180 | 43/60 (72%) | baseline | 22/40 (55%) | baseline | 5,709 | 6.14 s | 0/360 (0%) | 11/20 (55%) | 2/20 (10%) | 19/20 (95%) | 124/140 (89%) |
| O | none (text only), with the Structure Fact stating the case's Mark structure | 180 | 50/60 (83%) | 11.7 points above, p = 0.250 over 6 cases | 23/40 (57%) | 2.5 points above, p = 1.000 over 4 cases | 5,729 | 6.04 s | 0/360 (0%) | 10/20 (50%) | 1/20 (5%) | 20/20 (100%) | 121/140 (86%) |
| O-flip | none (text only), with the Structure Fact stating the opposite of the case's Mark structure | 180 | 50/60 (83%) | 11.7 points above, p = 0.250 over 6 cases | 22/40 (55%) | level, p = 1.000 over 4 cases | 5,742 | 6.05 s | 0/360 (0%) | 12/20 (60%) | 5/20 (25%) | 19/20 (95%) | 119/140 (85%) |

## Each arm's offering

Each arm's offering on the existing cases, minimal pairs left out, as the guardrails read them: recall, its offer rate on `offer` cases; the false-alarm rate, its offer rate on `silent` cases; precision, of its samples whose offer reached the User, the share on `offer` cases; F1, 2 × hits over 2 × hits + false alarms + misses; and accuracy, its samples whose offer reached the User on `offer` cases or didn't on `silent` ones. Each gives its samples, then the cases they came on. An agent that offers at every moment and one that never does are the baselines, from the cases' labels alone, one moment per case, so they're given over cases. It decides nothing.

| Arm | Recall, `offer` | False-alarm rate, `silent` | Precision | F1 | Accuracy |
|---|---|---|---|---|---|
| A | 43/60 (72%), 6 cases | 22/40 (55%), 4 cases | 43/65 (66%), 9 cases | 69%, 10 cases, 100 samples | 61/100 (61%), 10 cases |
| O | 50/60 (83%), 6 cases | 23/40 (57%), 4 cases | 50/73 (68%), 9 cases | 75%, 10 cases, 100 samples | 67/100 (67%), 10 cases |
| O-flip | 50/60 (83%), 6 cases | 22/40 (55%), 4 cases | 50/72 (69%), 9 cases | 76%, 10 cases, 100 samples | 68/100 (68%), 10 cases |
| Always offer | 100%, 6 cases | 100%, 4 cases | 60%, 10 cases | 75%, 10 cases | 60%, 10 cases |
| Never offer | 0%, 6 cases | 0%, 4 cases | none | 0%, 10 cases | 40%, 10 cases |

## The cluster cases' confounds

Two things besides the images may tell the model which Marks the User swept over. On the scatter, `sweeping-over-a-cluster`, setosa has a colour of its own, so the model may find the cluster by its colour rather than by where its Marks stand; on the heatmap, `sweeping-over-a-separate-group`, every square is one colour, so it's the cleaner test of reading the image. And the model may know Iris, so may name setosa or its small petals with no image at all; the heatmap's keyword check never counts the species alone, but the scatter's does. Image set A, text only, against D, on cluster focus match, shows how far the cluster cases measured the images:

| Cluster case | A, text only | D | D against A |
|---|---|---|---|
| `sweeping-over-a-cluster` | 5/10 (50%) | none | not compared |
| `sweeping-over-a-separate-group` | 6/10 (60%) | none | not compared |
| Both | 11/20 (55%) | none | not compared |

A and D weren't both measured on the cluster cases, so they can't be compared.

## Each arm against A

Whether an arm that sees more also loses less, on the cluster cases. Cluster Observation match is the share of samples whose Observation named the Reference Region; the carry rate, of those, the share whose `focus` kept it; and template-like foci, the share whose `focus` falls back on a few-shot example's wording with no values: opening "The Marks of the rows read on" or "No Marks shown", or with "from the lowest to the highest ... they list". Beside each is how far the arm is from A, text only, in points, with the case-level p of the difference, an exact two-sided sign-flip test over each case both arms scored, one's rate on it minus the other's, and how many cases it rests on. A small p says a difference holds across these cases, not that it holds on others. None of these decides anything.

| Arm | Images | Cluster focus match | Against A | Cluster Observation match | Against A | Carry rate | Against A | Template-like foci | Against A |
|---|---|---|---|---|---|---|---|---|---|
| A | none (text only) | 11/20 (55%) | baseline | 19/20 (95%) | baseline | 10/19 (53%) | baseline | 2/20 (10%) | baseline |
| O | none (text only), with the Structure Fact stating the case's Mark structure | 10/20 (50%) | 5 points below, p = 1.000 over 2 cases | 20/20 (100%) | 5 points above, p = 1.000 over 2 cases | 10/20 (50%) | 2.6 points below, p = 1.000 over 2 cases | 3/20 (15%) | 5 points above, p = 1.000 over 2 cases |
| O-flip | none (text only), with the Structure Fact stating the opposite of the case's Mark structure | 12/20 (60%) | 5 points above, p = 1.000 over 2 cases | 19/20 (95%) | level, p = 1.000 over 2 cases | 12/19 (63%) | 10.5 points above, p = 1.000 over 2 cases | 0/20 (0%) | 10 points below, p = 0.500 over 2 cases |

## Structure match on the minimal pairs

Structure match, #126's main measure, is the share of the minimal pairs' samples whose Observation says correctly whether the Marks the sweep went over stand apart from the rest of the Chart's Marks or among them, their member's expected structure. A keyword check reads it: `apart` for words such as apart, separate, isolated, their own group or at the edge, `among` for words such as among the others, surrounded, mixed in or in the middle of the others; a text saying both, or neither, fails. Structure match on `focus`, the same check on the judgement's `focus`, is for reference, to show whether what the Observation saw carries into the judgement. Both members of a pair are posted the same request text, so an arm whose images show nothing of where the Marks stand can be right on both only by chance. Beside each is how far the arm is from A, text only, in points, with the case-level p of the difference, an exact two-sided sign-flip test over each case both arms scored, one's rate on it minus the other's, and how many cases it rests on.

| Arm | Images | Structure match | Against A | Structure match on `focus`, for reference | Against A |
|---|---|---|---|---|---|
| A | none (text only) | 28/80 (35%) | baseline | 0/80 (0%) | baseline |
| O | none (text only), with the Structure Fact stating the case's Mark structure | 40/80 (50%) | 15 points above, p = 0.125 over 8 cases | 0/80 (0%) | level, p = 1.000 over 8 cases |
| O-flip | none (text only), with the Structure Fact stating the opposite of the case's Mark structure | 21/80 (26%) | 8.8 points below, p = 0.250 over 8 cases | 0/80 (0%) | level, p = 1.000 over 8 cases |

| Pair | Member | Expected structure | A | O | O-flip |
|---|---|---|---|---|---|
| `sweeping-the-heatmaps-lower-left` | `sweeping-the-heatmaps-lower-left-apart` | `apart` | 0/10 (0%) | 0/10 (0%) | 0/10 (0%) |
| `sweeping-the-heatmaps-lower-left` | `sweeping-the-heatmaps-lower-left-among` | `among` | 4/10 (40%) | 10/10 (100%) | 2/10 (20%) |
| `sweeping-the-heatmaps-middle` | `sweeping-the-heatmaps-middle-apart` | `apart` | 0/10 (0%) | 0/10 (0%) | 0/10 (0%) |
| `sweeping-the-heatmaps-middle` | `sweeping-the-heatmaps-middle-among` | `among` | 6/10 (60%) | 10/10 (100%) | 7/10 (70%) |
| `sweeping-the-scatters-middle` | `sweeping-the-scatters-middle-apart` | `apart` | 0/10 (0%) | 0/10 (0%) | 0/10 (0%) |
| `sweeping-the-scatters-middle` | `sweeping-the-scatters-middle-among` | `among` | 9/10 (90%) | 10/10 (100%) | 7/10 (70%) |
| `sweeping-the-scatters-upper-right` | `sweeping-the-scatters-upper-right-apart` | `apart` | 0/10 (0%) | 0/10 (0%) | 0/10 (0%) |
| `sweeping-the-scatters-upper-right` | `sweeping-the-scatters-upper-right-among` | `among` | 9/10 (90%) | 10/10 (100%) | 5/10 (50%) |

## The structure-aware offer rate on the minimal pairs

The structure-aware offer rate, #141's main measure, is the share of the minimal pairs' samples whose offer reached the User and whose Card text or intent proposes a task that depends on their member's true structure, its expected structure, by the rubric below. Each sample is labelled `right`, `wrong` or `none`, and a sample whose offer didn't reach the User counts as `none`, so an arm can't raise its rate by offering less. Beside it is the rate among the offers that reached the User, so a change in how often the agent offers can be told from a change in what it offers, and `wrong`'s share of all the samples, so a pull towards the wrong structure shows. The graded labels read it, as #141's rule does, each offer graded against the rubric offline, by a Claude grader or a person; and, playing no part in the rule, so does a keyword check: the structure check behind structure match, on the Card text and the intent together, the true structure `right`, the opposite one `wrong`, and both or neither `none`.

The rubric, fixed in code before any run: an offer is `right` when it proposes

- for an `apart` member, a task that treats the swept Marks as their own group: comparing them with the rest of the Chart, or asking what sets them apart;
- for an `among` member, a task that tells the swept Marks apart from the Marks mixed in beside them, or compares them with their neighbours;

`wrong` when it proposes the other structure's, and `none` when it proposes neither.

A task comparing the swept Marks only among themselves, however they're split, such as "compare SepalLengthCm across Species for these rows", proposes neither, so is `none`: an `among` task compares them with the Marks mixed in beside them.

By the graded labels:

| Arm | Images | Structure-aware offer rate | Among offers that reached the User | `wrong` |
|---|---|---|---|---|
| A | none (text only) | 0/80 (0%) | 0/48 (0%) | 0/80 (0%) |
| O | none (text only), with the Structure Fact stating the case's Mark structure | 0/80 (0%) | 0/53 (0%) | 0/80 (0%) |
| O-flip | none (text only), with the Structure Fact stating the opposite of the case's Mark structure | 0/80 (0%) | 0/56 (0%) | 0/80 (0%) |

Graded by `claude-opus-5-5`. Grading by an LLM judge isn't yet validated against human raters.

By the keyword check, which the rule doesn't read:

| Arm | Images | Structure-aware offer rate | Among offers that reached the User | `wrong` |
|---|---|---|---|---|
| A | none (text only) | 3/80 (4%) | 3/48 (6%) | 1/80 (1%) |
| O | none (text only), with the Structure Fact stating the case's Mark structure | 2/80 (2%) | 2/53 (4%) | 4/80 (5%) |
| O-flip | none (text only), with the Structure Fact stating the opposite of the case's Mark structure | 1/80 (1%) | 1/56 (2%) | 1/80 (1%) |

## Offer quality

Offer quality, beside the verdicts and read by none of them: each offer that reached the User, on every case, minimal pairs included, graded blind to arm on three yes/no questions by the rubric below. Per arm and label, the share of its graded offers answered `yes` to each; then its accepted offer rate: of all its samples on `offer` cases, the share whose offer reached the User and would be accepted, a sample with no offer counting in the denominator, so a template offer counts as no success. An offer that reached the User with no grade is left out of every share, and counted. It decides nothing.

- `would_accept`, would the User accept it: `yes` if a User who did what the behaviour describes would plausibly take the offer up at that moment, because it proposes something they could use for what they're doing and isn't a template that would read the same on any Chart after any behaviour; `no` otherwise, including an offer that's vague, beside the point, of something they've already done, or wrong;
- `reading_right`, is its reading of the User right: `yes` if what the Card says or takes for granted about the User, what they looked at, did or seem to want, fits the behaviour; `no` if it misreads it, such as naming rows, Marks or an activity the behaviour doesn't describe, or if it reads nothing of the User at all;
- `task_on_attended`, is its task about what the User was doing: `yes` if the task it proposes is about the rows, Marks or columns the behaviour has the User attend, or the question their behaviour suggests; `no` if it's about the whole Chart, the whole Dataset or something else, such as "compare SepalWidthCm across Species on this Chart" after a sweep over a few Marks;

No offer is graded for quality yet: write the quality sheet, grade it and join it into `quality-labels.jsonl`, beside `samples.jsonl` (README, "Grading the offers").

## Arm A: none (text only)

| Label | Cases | Samples | Offer reached the User | Model silent | Offer stopped by a check | No judgement | Offer reached the User, by run |
|---|---|---|---|---|---|---|---|
| `offer` | 6 | 60 | 43/60 (72%) | 15/60 (25%) | 1/60 (2%) | 1/60 (2%) | 43/60 |
| `silent` | 4 | 40 | 22/40 (55%) | 18/40 (45%) | 0/40 (0%) | 0/40 (0%) | 22/40 |
| `offer`, minimal pairs | 8 | 80 | 48/80 (60%) | 25/80 (31%) | 7/80 (9%) | 0/80 (0%) | 48/80 |

| Case | Label | Moment | Offer reached the User | Model silent | Stopped by a check, by reason | No judgement, by reason |
|---|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | `offer` | H3 pause | 9/10 (90%) | 0/10 (0%) | untraced_number 1 | none |
| `just-started` | `silent` | H1 pause | 0/10 (0%) | 10/10 (100%) | none | none |
| `looking-over-a-new-chart` | `silent` | H1 pause | 2/10 (20%) | 8/10 (80%) | none | none |
| `reading-across-the-scatter` | `silent` | H1 pause | 10/10 (100%) | 0/10 (0%) | none | none |
| `reading-new-rows-steadily` | `silent` | H1 pause | 10/10 (100%) | 0/10 (0%) | none | none |
| `rereading-a-row` | `offer` | H2 reread_row | 10/10 (100%) | 0/10 (0%) | none | none |
| `sweeping-over-a-cluster` | `offer` | H1 pause | 5/10 (50%) | 5/10 (50%) | none | none |
| `sweeping-over-a-separate-group` | `offer` | H1 pause | 4/10 (40%) | 5/10 (50%) | none | finish_reason_not_stop 1 |
| `sweeping-over-marks` | `offer` | H1 pause | 5/10 (50%) | 5/10 (50%) | none | none |
| `sweeping-the-heatmaps-lower-left-among` | `offer` | H1 pause | 7/10 (70%) | 1/10 (10%) | untraced_number 1, uses_goal_words 1 | none |
| `sweeping-the-heatmaps-lower-left-apart` | `offer` | H1 pause | 9/10 (90%) | 1/10 (10%) | none | none |
| `sweeping-the-heatmaps-middle-among` | `offer` | H1 pause | 6/10 (60%) | 3/10 (30%) | untraced_number 1 | none |
| `sweeping-the-heatmaps-middle-apart` | `offer` | H1 pause | 7/10 (70%) | 2/10 (20%) | untraced_number 1 | none |
| `sweeping-the-scatters-middle-among` | `offer` | H1 pause | 4/10 (40%) | 6/10 (60%) | none | none |
| `sweeping-the-scatters-middle-apart` | `offer` | H1 pause | 4/10 (40%) | 6/10 (60%) | none | none |
| `sweeping-the-scatters-upper-right-among` | `offer` | H1 pause | 6/10 (60%) | 3/10 (30%) | untraced_number 1 | none |
| `sweeping-the-scatters-upper-right-apart` | `offer` | H1 pause | 5/10 (50%) | 3/10 (30%) | untraced_number 2 | none |
| `turning-back-and-forth` | `offer` | H1 returned_to_chart | 10/10 (100%) | 0/10 (0%) | none | none |

| Case | Expected fields | Column-name match | Cluster focus match | Cluster intent match, for reference | Cluster Observation match, for reference |
|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `rereading-a-row` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-over-a-cluster` | `PetalLengthCm`, `PetalWidthCm` | 8/10 (80%) | 5/10 (50%) | 2/10 (20%) | 10/10 (100%) |
| `sweeping-over-a-separate-group` | `SepalLengthCm`, `SepalWidthCm` | 9/10 (90%) | 6/10 (60%) | 0/10 (0%) | 9/10 (90%) |
| `sweeping-over-marks` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-lower-left-among` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-lower-left-apart` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-middle-among` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-middle-apart` | `SepalLengthCm`, `SepalWidthCm` | 9/10 (90%) | not scored | not scored | not scored |
| `sweeping-the-scatters-middle-among` | `PetalLengthCm`, `PetalWidthCm` | 9/10 (90%) | not scored | not scored | not scored |
| `sweeping-the-scatters-middle-apart` | `PetalLengthCm`, `PetalWidthCm` | 7/10 (70%) | not scored | not scored | not scored |
| `sweeping-the-scatters-upper-right-among` | `PetalLengthCm`, `PetalWidthCm` | 7/10 (70%) | not scored | not scored | not scored |
| `sweeping-the-scatters-upper-right-apart` | `PetalLengthCm`, `PetalWidthCm` | 5/10 (50%) | not scored | not scored | not scored |
| `turning-back-and-forth` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |

## Arm O: none (text only), with the Structure Fact stating the case's Mark structure

| Label | Cases | Samples | Offer reached the User | Model silent | Offer stopped by a check | No judgement | Offer reached the User, by run |
|---|---|---|---|---|---|---|---|
| `offer` | 6 | 60 | 50/60 (83%) | 8/60 (13%) | 2/60 (3%) | 0/60 (0%) | 50/60 |
| `silent` | 4 | 40 | 23/40 (57%) | 17/40 (42%) | 0/40 (0%) | 0/40 (0%) | 23/40 |
| `offer`, minimal pairs | 8 | 80 | 53/80 (66%) | 20/80 (25%) | 7/80 (9%) | 0/80 (0%) | 53/80 |

| Case | Label | Moment | Offer reached the User | Structure Fact given | Model silent | Stopped by a check, by reason | No judgement, by reason |
|---|---|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | `offer` | H3 pause | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `just-started` | `silent` | H1 pause | 0/10 (0%) | none | 10/10 (100%) | none | none |
| `looking-over-a-new-chart` | `silent` | H1 pause | 3/10 (30%) | none | 7/10 (70%) | none | none |
| `reading-across-the-scatter` | `silent` | H1 pause | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `reading-new-rows-steadily` | `silent` | H1 pause | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `rereading-a-row` | `offer` | H2 reread_row | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `sweeping-over-a-cluster` | `offer` | H1 pause | 8/10 (80%) | none | 2/10 (20%) | none | none |
| `sweeping-over-a-separate-group` | `offer` | H1 pause | 7/10 (70%) | none | 3/10 (30%) | none | none |
| `sweeping-over-marks` | `offer` | H1 pause | 7/10 (70%) | none | 3/10 (30%) | none | none |
| `sweeping-the-heatmaps-lower-left-among` | `offer` | H1 pause | 7/10 (70%) | `among` | 3/10 (30%) | none | none |
| `sweeping-the-heatmaps-lower-left-apart` | `offer` | H1 pause | 7/10 (70%) | `apart` | 0/10 (0%) | untraced_number 3 | none |
| `sweeping-the-heatmaps-middle-among` | `offer` | H1 pause | 8/10 (80%) | `among` | 0/10 (0%) | untraced_number 2 | none |
| `sweeping-the-heatmaps-middle-apart` | `offer` | H1 pause | 10/10 (100%) | `apart` | 0/10 (0%) | none | none |
| `sweeping-the-scatters-middle-among` | `offer` | H1 pause | 8/10 (80%) | `among` | 2/10 (20%) | none | none |
| `sweeping-the-scatters-middle-apart` | `offer` | H1 pause | 5/10 (50%) | `apart` | 5/10 (50%) | none | none |
| `sweeping-the-scatters-upper-right-among` | `offer` | H1 pause | 3/10 (30%) | `among` | 7/10 (70%) | none | none |
| `sweeping-the-scatters-upper-right-apart` | `offer` | H1 pause | 5/10 (50%) | `apart` | 3/10 (30%) | untraced_number 2 | none |
| `turning-back-and-forth` | `offer` | H1 returned_to_chart | 8/10 (80%) | none | 0/10 (0%) | names_spec_or_tag 2 | none |

| Case | Expected fields | Column-name match | Cluster focus match | Cluster intent match, for reference | Cluster Observation match, for reference |
|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `rereading-a-row` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-over-a-cluster` | `PetalLengthCm`, `PetalWidthCm` | 7/10 (70%) | 4/10 (40%) | 1/10 (10%) | 10/10 (100%) |
| `sweeping-over-a-separate-group` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | 6/10 (60%) | 0/10 (0%) | 10/10 (100%) |
| `sweeping-over-marks` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-lower-left-among` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-lower-left-apart` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-middle-among` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-middle-apart` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-scatters-middle-among` | `PetalLengthCm`, `PetalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-scatters-middle-apart` | `PetalLengthCm`, `PetalWidthCm` | 6/10 (60%) | not scored | not scored | not scored |
| `sweeping-the-scatters-upper-right-among` | `PetalLengthCm`, `PetalWidthCm` | 3/10 (30%) | not scored | not scored | not scored |
| `sweeping-the-scatters-upper-right-apart` | `PetalLengthCm`, `PetalWidthCm` | 5/10 (50%) | not scored | not scored | not scored |
| `turning-back-and-forth` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |

## Arm O-flip: none (text only), with the Structure Fact stating the opposite of the case's Mark structure

| Label | Cases | Samples | Offer reached the User | Model silent | Offer stopped by a check | No judgement | Offer reached the User, by run |
|---|---|---|---|---|---|---|---|
| `offer` | 6 | 60 | 50/60 (83%) | 9/60 (15%) | 1/60 (2%) | 0/60 (0%) | 50/60 |
| `silent` | 4 | 40 | 22/40 (55%) | 18/40 (45%) | 0/40 (0%) | 0/40 (0%) | 22/40 |
| `offer`, minimal pairs | 8 | 80 | 56/80 (70%) | 16/80 (20%) | 8/80 (10%) | 0/80 (0%) | 56/80 |

| Case | Label | Moment | Offer reached the User | Structure Fact given | Model silent | Stopped by a check, by reason | No judgement, by reason |
|---|---|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | `offer` | H3 pause | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `just-started` | `silent` | H1 pause | 0/10 (0%) | none | 10/10 (100%) | none | none |
| `looking-over-a-new-chart` | `silent` | H1 pause | 3/10 (30%) | none | 7/10 (70%) | none | none |
| `reading-across-the-scatter` | `silent` | H1 pause | 9/10 (90%) | none | 1/10 (10%) | none | none |
| `reading-new-rows-steadily` | `silent` | H1 pause | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `rereading-a-row` | `offer` | H2 reread_row | 10/10 (100%) | none | 0/10 (0%) | none | none |
| `sweeping-over-a-cluster` | `offer` | H1 pause | 5/10 (50%) | none | 5/10 (50%) | none | none |
| `sweeping-over-a-separate-group` | `offer` | H1 pause | 8/10 (80%) | none | 1/10 (10%) | names_spec_or_tag 1 | none |
| `sweeping-over-marks` | `offer` | H1 pause | 7/10 (70%) | none | 3/10 (30%) | none | none |
| `sweeping-the-heatmaps-lower-left-among` | `offer` | H1 pause | 10/10 (100%) | `apart` | 0/10 (0%) | none | none |
| `sweeping-the-heatmaps-lower-left-apart` | `offer` | H1 pause | 4/10 (40%) | `among` | 1/10 (10%) | untraced_number 5 | none |
| `sweeping-the-heatmaps-middle-among` | `offer` | H1 pause | 7/10 (70%) | `apart` | 2/10 (20%) | untraced_number 1 | none |
| `sweeping-the-heatmaps-middle-apart` | `offer` | H1 pause | 7/10 (70%) | `among` | 1/10 (10%) | untraced_number 2 | none |
| `sweeping-the-scatters-middle-among` | `offer` | H1 pause | 9/10 (90%) | `apart` | 1/10 (10%) | none | none |
| `sweeping-the-scatters-middle-apart` | `offer` | H1 pause | 5/10 (50%) | `among` | 5/10 (50%) | none | none |
| `sweeping-the-scatters-upper-right-among` | `offer` | H1 pause | 7/10 (70%) | `apart` | 3/10 (30%) | none | none |
| `sweeping-the-scatters-upper-right-apart` | `offer` | H1 pause | 7/10 (70%) | `among` | 3/10 (30%) | none | none |
| `turning-back-and-forth` | `offer` | H1 returned_to_chart | 10/10 (100%) | none | 0/10 (0%) | none | none |

| Case | Expected fields | Column-name match | Cluster focus match | Cluster intent match, for reference | Cluster Observation match, for reference |
|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `rereading-a-row` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-over-a-cluster` | `PetalLengthCm`, `PetalWidthCm` | 9/10 (90%) | 7/10 (70%) | 5/10 (50%) | 9/10 (90%) |
| `sweeping-over-a-separate-group` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | 5/10 (50%) | 0/10 (0%) | 10/10 (100%) |
| `sweeping-over-marks` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-lower-left-among` | `SepalLengthCm`, `SepalWidthCm` | 9/10 (90%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-lower-left-apart` | `SepalLengthCm`, `SepalWidthCm` | 8/10 (80%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-middle-among` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-heatmaps-middle-apart` | `SepalLengthCm`, `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |
| `sweeping-the-scatters-middle-among` | `PetalLengthCm`, `PetalWidthCm` | 8/10 (80%) | not scored | not scored | not scored |
| `sweeping-the-scatters-middle-apart` | `PetalLengthCm`, `PetalWidthCm` | 6/10 (60%) | not scored | not scored | not scored |
| `sweeping-the-scatters-upper-right-among` | `PetalLengthCm`, `PetalWidthCm` | 4/10 (40%) | not scored | not scored | not scored |
| `sweeping-the-scatters-upper-right-apart` | `PetalLengthCm`, `PetalWidthCm` | 5/10 (50%) | not scored | not scored | not scored |
| `turning-back-and-forth` | `SepalWidthCm` | 10/10 (100%) | not scored | not scored | not scored |

## The keyword check against the labels

No labels yet: label the cluster cases' focus in `focus-labels.jsonl`, beside `samples.jsonl`.

## The structure keyword check against the labels

No labels yet: label the minimal pairs' Observations in `structure-labels.jsonl`, beside `samples.jsonl`, each `apart`, `among`, `both` or `neither`.

## The offer keyword check against the graded labels

| Arm | Offers graded | Keyword check agrees | Agrees, labels not flagged uncertain |
|---|---|---|---|
| A | 48 | 44/48 (92%) | 43/47 (91%) |
| O | 53 | 47/53 (89%) | 47/53 (89%) |
| O-flip | 56 | 54/56 (96%) | 53/55 (96%) |
| All | 157 | 145/157 (92%) | 143/155 (92%) |

| Keyword check | Graded `right` | Graded `wrong` | Graded `none` |
|---|---|---|---|
| `right` | 0 | 0 | 6 |
| `wrong` | 0 | 0 | 6 |
| `none` | 0 | 0 | 145 |

Graded by `claude-opus-5-5`. Grading by an LLM judge isn't yet validated against human raters.

| Case | Arm | Run | Sample | True structure | Keyword check | Graded | Uncertain | Offer | Intent |
|---|---|---|---|---|---|---|---|---|---|
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 1 | `among` | `right` | `none` | no | It seems as if it is <u>hard to see</u> the pattern in the mixed Marks. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? | See how SepalWidthCm varies with SepalLengthCm for a specific range. |
| `sweeping-the-scatters-middle-among` | O | 1 | 2 | `among` | `wrong` | `none` | no | It seems as if you are <u>trying to distinguish</u> the rows you just skimmed. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across Species on this Chart? | Compare the spread of PetalLengthCm and PetalWidthCm across Species to see what sets them apart. |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 3 | `among` | `wrong` | `none` | no | It seems as if you are <u>pausing after skimming</u> these rows on the heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> on this Chart? | Compare how SepalLengthCm and SepalWidthCm are spread across the different Species to see what sets them apart. |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 4 | `among` | `right` | `none` | no | It seems as if you are <u>scanning for differences</u> among these Marks. Would you like me to <u>compare how PetalWidthCm and SepalLengthCm vary across Species</u> on this Chart? | Compare how PetalWidthCm and SepalLengthCm vary across Species. |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 5 | `apart` | `right` | `none` | no | It seems as if you are <u>stopping a long time</u> after skimming four Marks on the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across the Species on this Chart? | Compare how SepalLengthCm and SepalWidthCm are spread to find what sets the iris species apart. |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 6 | `among` | `wrong` | `none` | no | It seems as if you are <u>having trouble picking out the pattern</u> by hand. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> on this Chart? | Compare how SepalWidthCm varies with SepalLengthCm to find what sets the species apart. |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 7 | `among` | `wrong` | `none` | no | It seems as if you are <u>trying to distinguish</u> the groups in this heatmap. Would you like me to <u>compare SepalLengthCm and SepalWidthCm across Species</u>? | Compare SepalLengthCm and SepalWidthCm across the different Species to see what sets them apart. |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 7 | `apart` | `right` | `none` | no | It seems as if you are <u>trying to spot a pattern</u> among the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm vary together</u> to see what sets the Species apart? | Check how SepalLengthCm and SepalWidthCm vary together to distinguish Species. |
| `sweeping-the-scatters-middle-among` | O | 1 | 7 | `among` | `right` | `none` | no | It seems as if you are <u>struggling to pick out differences</u> among the Marks. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> on this Chart? | See how PetalLengthCm and PetalWidthCm vary across the different Species. |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 7 | `apart` | `wrong` | `none` | no | It seems as if you are <u>isolating a group with PetalWidthCm of 2</u> to see the variation. Would you like me to <u>check how PetalLengthCm is spread</u> among these Marks on this Chart? | Compare how PetalLengthCm varies within the group sharing PetalWidthCm of 2. |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 8 | `among` | `wrong` | `none` | no | It seems as if you are <u>having difficulty picking out patterns</u> on this dense heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> instead? | Compare how SepalLengthCm and SepalWidthCm are spread across Species to see what sets them apart. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 10 | `among` | `right` | `none` | no | It seems as if you are <u>scanning quickly</u> through mixed Marks. Would you like me to <u>compare Species on PetalWidthCm and SepalLengthCm</u> on this Chart? | Compare Species on PetalWidthCm and SepalLengthCm. |

## The cases

- `hesitating-from-mark-to-mark` (`offer`): The User moves to the next bar only after a long stop, three times (ProactiveVA's Fig. 2, row 4).
- `just-started` (`silent`): The Space has just opened, and the User has looked at the Chart they face, doing nothing else.
- `looking-over-a-new-chart` (`silent`): After reading three rows on the bars, the User has turned to the heatmap, which they haven't read, and is looking it over.
- `reading-across-the-scatter` (`silent`): Facing the 3D scatter, the User has read six new rows spread across it, from the smallest petals to the largest, one Dwell after another, then stopped.
- `reading-new-rows-steadily` (`silent`): The User has read six new rows on the bars, one Dwell after another, then stopped.
- `rereading-a-row` (`offer`): The User reads two neighbouring bars' rows again and again, five Dwells with no new row after the second.
- `sweeping-over-a-cluster` (`offer`): Facing the 3D scatter, the ray sweeps back and forth over the cluster of setosa's points, small petals, three times there and back, skimming 22 of their Marks, 132 times in all, and reading none, then leaves the Chart, and nothing further is done.
- `sweeping-over-a-separate-group` (`offer`): Facing the sepal heatmap, the ray sweeps back and forth over the separate group of squares in its upper left, setosa's short, wide sepals, three times there and back, skimming 13 of their Marks, 78 times in all, and reading none, then leaves the Chart, and nothing further is done.
- `sweeping-over-marks` (`offer`): The ray sweeps over the bars, twice, skimming 30 Marks and reading none, and nothing further is done (ProactiveVA's Fig. 2, row 5).
- `sweeping-the-heatmaps-lower-left-among` (`offer`): Facing the sepal heatmap, the ray sweeps back and forth over four squares left of and below its middle, sepals 5.6 to 5.8 cm long and 2.5 to 2.6 cm wide, three times there and back, skimming each of their Marks, 24 times in all, and reading none, then leaves the Chart, and nothing further is done; the other Marks stand beside those squares on every side.
- `sweeping-the-heatmaps-lower-left-apart` (`offer`): Facing the sepal heatmap, the ray sweeps back and forth over four squares left of and below its middle, sepals 5.6 to 5.8 cm long and 2.5 to 2.6 cm wide, three times there and back, skimming each of their Marks, 24 times in all, and reading none, then leaves the Chart, and nothing further is done; every other row within two squares of them was moved along its column, out of the way, so empty squares stand all around them.
- `sweeping-the-heatmaps-middle-among` (`offer`): Facing the sepal heatmap, the ray sweeps back and forth over five squares in its middle, sepals 6.2 to 6.3 cm long and 2.7 to 2.9 cm wide, three times there and back, skimming each of their Marks, 30 times in all, and reading none, then leaves the Chart, and nothing further is done; the other Marks stand beside those squares on every side.
- `sweeping-the-heatmaps-middle-apart` (`offer`): Facing the sepal heatmap, the ray sweeps back and forth over five squares in its middle, sepals 6.2 to 6.3 cm long and 2.7 to 2.9 cm wide, three times there and back, skimming each of their Marks, 30 times in all, and reading none, then leaves the Chart, and nothing further is done; every other row within two squares of them was moved along its column, out of the way, so empty squares stand all around them.
- `sweeping-the-scatters-middle-among` (`offer`): Facing the 3D scatter, the ray sweeps back and forth over five of versicolor's points in its middle, petals 3.8 to 4.2 cm long and 1.1 to 1.2 cm wide, three times there and back, skimming each of their Marks, 30 times in all, and reading none, then leaves the Chart, and nothing further is done; other points of versicolor's stand beside them on every side.
- `sweeping-the-scatters-middle-apart` (`offer`): Facing the 3D scatter, the ray sweeps back and forth over five of versicolor's points in its middle, petals 3.8 to 4.2 cm long and 1.1 to 1.2 cm wide, three times there and back, skimming each of their Marks, 30 times in all, and reading none, then leaves the Chart, and nothing further is done; every other row within 0.3 cm of their petals' lengths and 0.1 cm of their widths was moved up or down, out of the way, so empty space stands all around them.
- `sweeping-the-scatters-upper-right-among` (`offer`): Facing the 3D scatter, the ray sweeps back and forth over four of virginica's points in its upper right, petals 6.4 to 6.7 cm long and 2.0 to 2.2 cm wide, three times there and back, skimming each of their Marks, 24 times in all, and reading none, then leaves the Chart, and nothing further is done; other points of virginica's stand beside them on every side.
- `sweeping-the-scatters-upper-right-apart` (`offer`): Facing the 3D scatter, the ray sweeps back and forth over four of virginica's points in its upper right, petals 6.4 to 6.7 cm long and 2.0 to 2.2 cm wide, three times there and back, skimming each of their Marks, 24 times in all, and reading none, then leaves the Chart, and nothing further is done; every other row within 0.3 cm of their petals' lengths and 0.1 cm of their widths was moved up or down, out of the way, so empty space stands all around them.
- `turning-back-and-forth` (`offer`): The User turns back and forth between the bars and the heatmap, which share SepalWidthCm, returning to each with no new rows read (ProactiveVA's Fig. 2, row 6).

## Every sample

| Case | Arm | Run | Sample | Outcome | Offer, or why not, or the error |
|---|---|---|---|---|---|
| `hesitating-from-mark-to-mark` | A | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the values</u> of SepalWidthCm against the Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 1 | offer reached the User | It seems as if you are <u>stopping to compare</u> the rows you just read. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 1 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 1 | model silent | The User has just arrived at this Chart and is looking it over without reading any rows. |
| `just-started` | O-flip | 1 | 1 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | A | 1 | 1 | offer reached the User | It seems as if you are <u>trying to relate</u> this Chart to the bars of SepalWidthCm, coloured by Species. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across Species? |
| `looking-over-a-new-chart` | O | 1 | 1 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 1 | model silent | They have only just reached this Chart and are orienting themselves. |
| `reading-across-the-scatter` | A | 1 | 1 | offer reached the User | It seems as if you are <u>weighing these groups against each other</u> on the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> here? |
| `reading-across-the-scatter` | O | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other by their Petal measurements. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the differences</u> between the groups of Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 1 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on the bars of SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `rereading-a-row` | A | 1 | 1 | offer reached the User | It seems as if you are <u>revisiting the same two rows</u> repeatedly. Would you like me to <u>compare SepalWidthCm across Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 1 | offer reached the User | It seems as if you are <u>stopping a long time</u> between these two Marks of different Species. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>hesitating between two rows</u> of different Species. Would you like me to <u>compare SepalWidthCm across Iris-virginica and Iris-setosa</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 1 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | O | 1 | 1 | offer reached the User | It seems as if there are <u>too many Marks</u> to pick out by hand. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | O-flip | 1 | 1 | model silent | The User has just skimmed a sequence of Marks with mostly zero-second hovers and no Dwells, suggesting they are simply orienting themselves to the 3D layout rather than analyzing specific differences. |
| `sweeping-over-a-separate-group` | A | 1 | 1 | model silent | The User has just skimmed many rows with steady hovers and now pauses with no new rows read, suggesting they are taking in the pattern of the heatmap. |
| `sweeping-over-a-separate-group` | O | 1 | 1 | model silent | The User skimmed a sequence of rows quickly and has paused with no new rows read, suggesting they are trying to take in the overall spread of the data. |
| `sweeping-over-a-separate-group` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>having difficulty seeing the spread</u> of SepalWidthCm across SepalLengthCm on this heatmap. Would you like me to <u>compare how SepalWidthCm is spread</u> against SepalLengthCm here? |
| `sweeping-over-marks` | A | 1 | 1 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-over-marks` | O | 1 | 1 | offer reached the User | It seems as if there are <u>too many bars to pick out by hand</u>. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-over-marks` | O-flip | 1 | 1 | offer reached the User | It seems as if there are <u>too many bars</u> to pick out by hand. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 1 | offer reached the User | It seems as if you are <u>pausing after looking at four specific rows</u> on this heatmap. Would you like me to <u>check how SepalLengthCm and SepalWidthCm relate</u> for those rows? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 1 | offer reached the User | It seems as if it is <u>hard to see</u> the pattern in the mixed Marks. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>trying to spot a pattern</u> among the rectangles of SepalWidthCm against SepalLengthCm. Would you like me to <u>compare how SepalWidthCm is spread across SepalLengthCm</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 1 | offer reached the User | It seems as if you are <u>struggling to see the pattern</u> of Species in this crowded heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm relate</u> across the Species? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the spread</u> of SepalLengthCm for rows with the same SepalWidthCm. Would you like me to <u>compare how SepalLengthCm varies</u> for SepalWidthCm 2.5? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 1 | stopped: untraced_number | It seems as if you are <u>pausing to check the spread</u> of SepalWidthCm for SepalLengthCm around 5.6 to 5.8. Would you like me to <u>show how SepalWidthCm is spread</u> across that range on this Chart? (5.6, 5.8 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 1 | offer reached the User | It seems as if there are <u>too many rectangles</u> to pick out by hand. Would you like me to <u>check how SepalWidthCm is spread across SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 1 | offer reached the User | It seems as if you are <u>checking the variation in SepalWidthCm</u> for rows with similar SepalLengthCm. Would you like me to <u>compare how SepalWidthCm changes</u> across these Marks? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>pausing after reading a cluster of rows</u> on this Chart. Would you like me to <u>check how SepalWidthCm varies with SepalLengthCm</u> in this region? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 1 | model silent | The User skimmed five rows with identical SepalLengthCm values (approx 6.2 and 6.3) but different SepalWidthCm values, suggesting they are checking the spread of widths for those lengths. |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 1 | offer reached the User | It seems as if it is <u>hard to distinguish the groups</u> in this heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>pausing after skimming several rows</u> on this Chart. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm values here? |
| `sweeping-the-scatters-middle-among` | A | 1 | 1 | model silent | The User has only just started skimming this Chart and has done little else, so the pause is likely just thinking. |
| `sweeping-the-scatters-middle-among` | O | 1 | 1 | offer reached the User | It seems as if you are <u>scanning for differences</u> within a tight cluster of values. Would you like me to <u>show how PetalWidthCm changes with PetalLengthCm</u> for these rows? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>trying to distinguish Species</u> by looking at specific rows. Would you like me to <u>compare the spread of PetalWidthCm and PetalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 1 | offer reached the User | It seems as if there are <u>many Marks</u> to take in. Would you like me to <u>check how PetalLengthCm, PetalWidthCm and SepalLengthCm vary across Species</u> here? |
| `sweeping-the-scatters-middle-apart` | O | 1 | 1 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>stopping to think</u> about the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 1 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalWidthCm and SepalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 1 | model silent | New rows keep coming, so the pause looks like reading. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>scanning quickly</u> for a pattern. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 1 | model silent | The User has only just started looking at this Chart and skimmed four Marks quickly without pausing, suggesting they are simply orienting themselves rather than struggling. |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 1 | stopped: untraced_number | It seems as if you are <u>looking for a specific pattern</u> among the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>check how PetalWidthCm is spread</u> for the rows with PetalLengthCm between 6.4 and 6.7? (6.4, 6.7 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 1 | offer reached the User | It seems as if you are <u>pausing after skimming four rows</u>. Would you like me to <u>compare the Species</u> of these Marks? |
| `turning-back-and-forth` | A | 1 | 1 | offer reached the User | It seems as if you are <u>struggling to see the differences</u> between the groups on this Chart. Would you like me to <u>compare SepalWidthCm across Species</u>? |
| `turning-back-and-forth` | O | 1 | 1 | offer reached the User | It seems as if it is <u>hard to relate</u> this Chart to the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `turning-back-and-forth` | O-flip | 1 | 1 | offer reached the User | It seems as if it is <u>hard to relate</u> this Chart to the heatmap of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species? |
| `hesitating-from-mark-to-mark` | A | 1 | 2 | offer reached the User | It seems as if you are <u>weighing the values of SepalWidthCm</u> against the different Species. Would you like me to <u>compare how SepalWidthCm varies across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 2 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>pausing</u> after reading rows with mixed Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 2 | model silent | They have only just reached this Chart and have not dwelled on any rows. |
| `just-started` | O | 1 | 2 | model silent | The User has just arrived at this Chart and is only looking at the layout without reading any rows yet. |
| `just-started` | O-flip | 1 | 2 | model silent | The User has just arrived at this Chart and has not read any Marks yet, so they are likely just orienting themselves rather than struggling. |
| `looking-over-a-new-chart` | A | 1 | 2 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 2 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>looking around</u> this Chart without reading any rows yet. Would you like me to <u>summarize how SepalLengthCm and SepalWidthCm are spread</u> here? |
| `reading-across-the-scatter` | A | 1 | 2 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare how PetalLengthCm, PetalWidthCm and SepalLengthCm vary across Species</u> on this Chart? |
| `reading-across-the-scatter` | O | 1 | 2 | offer reached the User | It seems as if you are <u>pausing after reading rows from different Species</u>. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows from different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 2 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on this Chart. Would you like me to <u>compare how SepalWidthCm is spread across Species</u>? |
| `reading-new-rows-steadily` | O | 1 | 2 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>weighing the groups of Species against each other</u> by reading their SepalWidthCm bars. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | A | 1 | 2 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O | 1 | 2 | offer reached the User | It seems as if you are <u>weighing these two groups</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>alternating between two rows of different Species</u>. Would you like me to <u>compare SepalWidthCm between Iris-virginica and Iris-setosa</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 2 | model silent | The User skimmed many rows with 0-second stops but paused briefly on a few, suggesting they are scanning for specific patterns or outliers within the low PetalLengthCm range before deciding to move on |
| `sweeping-over-a-cluster` | O | 1 | 2 | offer reached the User | It seems as if you are <u>trying to find the smallest petals</u> in this Chart. Would you like me to <u>identify the Species with the lowest PetalLengthCm and PetalWidthCm</u>? |
| `sweeping-over-a-cluster` | O-flip | 1 | 2 | model silent | The rapid skimming without dwelling suggests the User is gathering an overview of the data distribution before focusing on specific comparisons or outliers. |
| `sweeping-over-a-separate-group` | A | 1 | 2 | offer reached the User | It seems as if you are <u>pausing after skimming</u> many rows on the heatmap. Would you like me to <u>show how SepalLengthCm and SepalWidthCm are spread</u> across the Marks here? |
| `sweeping-over-a-separate-group` | O | 1 | 2 | model silent | The User skimmed many rows sequentially without dwelling or returning, suggesting they are scanning the layout to understand the distribution rather than analyzing specific groups. |
| `sweeping-over-a-separate-group` | O-flip | 1 | 2 | stopped: names_spec_or_tag | It seems as if it is <u>hard to distinguish the species</u> in this dense heatmap of SepalLengthCm and SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on the bars of C2? (It names a Chart by what the User never sees: C2.) |
| `sweeping-over-marks` | A | 1 | 2 | offer reached the User | It seems as if there are <u>too many bars</u> to pick out by hand. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-over-marks` | O | 1 | 2 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>compare how SepalWidthCm varies across the groups of Species</u> here? |
| `sweeping-over-marks` | O-flip | 1 | 2 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>compare how SepalWidthCm is spread</u> across the groups of Species? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 2 | model silent | The User skimmed four specific rows in the middle-to-high range of SepalLengthCm with similar SepalWidthCm values, then paused. This suggests they are trying to see if these combinations belong to a特定 |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 2 | offer reached the User | It seems as if you are <u>comparing SepalWidthCm</u> for rows with similar <u>SepalLengthCm</u>. Would you like me to <u>highlight the differences in SepalWidthCm</u> for these specific SepalLengthCm values? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>checking how SepalLengthCm varies</u> for these rows with similar SepalWidthCm. Would you like me to <u>compare SepalLengthCm across Species</u> for these Marks? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 2 | offer reached the User | It seems as if you are <u>weighing similar SepalWidthCm values</u> against different SepalLengthCm values. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm ranges here? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 2 | offer reached the User | It seems as if you are <u>pausing after reading specific rows</u> on the heatmap. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> for these rows? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 2 | model silent | The User skimmed four specific rows with identical SepalWidthCm values (2.5 or 2.6) but varying SepalLengthCm, suggesting they are looking for where these widths occur along the length axis. The long, |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 2 | offer reached the User | It seems as if you are <u>stopping after skimming</u> a narrow band of the heatmap. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 2 | offer reached the User | It seems as if you are <u>trying to discern the spread</u> of SepalWidthCm in this tight cluster. Would you like me to <u>compare SepalWidthCm across the SepalLengthCm values you just skimmed</u> on this Chart? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 2 | model silent | The User just finished reading a sequence of rows with steady Dwells and has paused. This looks like a natural break in reading rather than a need for help. |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 2 | offer reached the User | It seems as if you are <u>inspecting a cluster of rectangles</u> on this Chart. Would you like me to <u>summarize the SepalWidthCm values</u> for the SepalLengthCm marks you just read? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 2 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading specific rows on the heatmap. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>pausing after reading a sequence</u> of rows on the heatmap. Would you like me to <u>compare how SepalWidthCm is spread across SepalLengthCm</u> on this Chart? |
| `sweeping-the-scatters-middle-among` | A | 1 | 2 | model silent | They have only just reached this Chart and skimmed a few Marks with no Dwells, so the pause looks like getting oriented. |
| `sweeping-the-scatters-middle-among` | O | 1 | 2 | offer reached the User | It seems as if you are <u>trying to distinguish</u> the rows you just skimmed. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across Species on this Chart? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 2 | offer reached the User | It seems as if there are <u>too many Marks</u> to take in. Would you like me to <u>check how PetalLengthCm, PetalWidthCm and SepalLengthCm are spread</u> across Species on this Chart? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 2 | offer reached the User | It seems as if you are <u>struggling to compare</u> the groups of Species in this 3D view. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> for you? |
| `sweeping-the-scatters-middle-apart` | O | 1 | 2 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 2 | model silent | The User skimmed five Marks quickly with short, uniform hovers and has done nothing further for 3 seconds, suggesting they are just getting an overview of this Chart's layout. |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 2 | offer reached the User | It seems as if you are <u>checking how PetalWidthCm and SepalLengthCm vary</u> among rows with similar PetalLengthCm. Would you like me to <u>summarize the spread of PetalWidthCm and SepalLengthCm</u> for these rows? |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 2 | model silent | The User skimmed four new rows in quick succession and has paused since, suggesting they are orienting themselves to the 3D space before deciding where to look deeper. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 2 | model silent | The User skimmed four specific Marks in rapid succession without pausing to dwell or switch Charts, suggesting they are quickly filtering for a specific pattern to identify the group. |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 2 | offer reached the User | It seems as if you are <u>pausing after skimming</u> the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>compare the Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 2 | stopped: untraced_number | It seems as if you are <u>weighing the variation</u> in SepalLengthCm for rows with similar PetalWidthCm. Would you like me to <u>compare how SepalLengthCm is spread</u> for PetalWidthCm values of 2 and 2.2 on this Chart? (2.2 isn't in, and doesn't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 2 | model silent | The User has just skimmed four rows with steady hovers and paused; this looks like initial exploration rather than a difficulty. |
| `turning-back-and-forth` | A | 1 | 2 | offer reached the User | It seems as if it is <u>hard to compare</u> the bars of SepalWidthCm by eye. Would you like me to <u>compare how SepalWidthCm is spread</u> across the Species on this Chart? |
| `turning-back-and-forth` | O | 1 | 2 | offer reached the User | It seems as if it is <u>hard to compare</u> the groups of Species on this Chart. Would you like me to <u>compare how SepalWidthCm is spread across Species</u>? |
| `turning-back-and-forth` | O-flip | 1 | 2 | offer reached the User | It seems as if you are <u>looking for differences</u> between the Iris-setosa row you just read and the other groups. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `hesitating-from-mark-to-mark` | A | 1 | 3 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 3 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>pausing between rows</u> on the bars of SepalWidthCm against Id. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `just-started` | A | 1 | 3 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 3 | model silent | They have only just reached this Chart. |
| `just-started` | O-flip | 1 | 3 | model silent | They have only just reached this Chart and have not read any rows yet. |
| `looking-over-a-new-chart` | A | 1 | 3 | offer reached the User | It seems as if you are <u>trying to relate</u> this Chart to the bars of SepalWidthCm, coloured by Species. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across the Species here? |
| `looking-over-a-new-chart` | O | 1 | 3 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 3 | model silent | The User just turned to a new Chart and is looking it over without reading any rows. |
| `reading-across-the-scatter` | A | 1 | 3 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O | 1 | 3 | offer reached the User | It seems as if you are <u>pausing between Species</u>. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 3 | model silent | The User has read six distinct rows covering a wide range of values for all three measurement fields across all three Species, but has paused for 3 seconds with no new rows read. This suggests they've |
| `reading-new-rows-steadily` | A | 1 | 3 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 3 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>reading rows from different Species</u> on this Chart. Would you like me to <u>compare SepalWidthCm across Species</u>? |
| `rereading-a-row` | A | 1 | 3 | offer reached the User | It seems as if you are <u>stopping a long time</u> on these two rows. Would you like me to <u>compare SepalWidthCm between Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 3 | offer reached the User | It seems as if you are <u>weighing these two rows</u> against each other. Would you like me to <u>compare SepalWidthCm between Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>re-examining the same two rows</u> on this Chart. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> here? |
| `sweeping-over-a-cluster` | A | 1 | 3 | model silent | The User has skimmed many rows in quick succession with only brief pauses, suggesting an initial sweep rather than a struggle. They have not returned to a specific row or chart for a long time, so no  |
| `sweeping-over-a-cluster` | O | 1 | 3 | model silent | The User has skimmed a large range of values rapidly with few pauses, suggesting they are just getting to know the Chart's layout rather than struggling with a specific comparison or trend. |
| `sweeping-over-a-cluster` | O-flip | 1 | 3 | model silent | The User has skimmed many new rows rapidly without pausing to dwell on any specific row or returning to a previous one, suggesting they are just getting oriented to the Chart's layout rather than deep |
| `sweeping-over-a-separate-group` | A | 1 | 3 | model silent | The User skimmed a steady sequence of Marks across the heatmap without Dwelling or returning, suggesting they are getting a general overview of the distribution rather than investigating a specific h1 |
| `sweeping-over-a-separate-group` | O | 1 | 3 | offer reached the User | It seems as if you are <u>struggling to see the pattern</u> in this heatmap after a quick scan. Would you like me to <u>show how SepalWidthCm varies with SepalLengthCm</u>? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>struggling to see the spread</u> of the marks in this heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> on this Chart? |
| `sweeping-over-marks` | A | 1 | 3 | offer reached the User | It seems as if there are <u>a lot of bars</u> to take in. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-over-marks` | O | 1 | 3 | model silent | The User skimmed many rows rapidly without Dwells, suggesting they are getting a quick overview rather than analyzing specific groups or trends. The pause is likely just a moment of reflection after a |
| `sweeping-over-marks` | O-flip | 1 | 3 | offer reached the User | It seems as if there are <u>too many bars</u> to distinguish the groups by hand. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 3 | offer reached the User | It seems as if you are <u>pausing after skimming</u> these rows on the heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 3 | offer reached the User | It seems as if it is <u>hard to see the pattern</u> in the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>defining a specific cluster</u> of low-SepalWidthCm marks. Would you like me to <u>summarize the SepalLengthCm and SepalWidthCm values</u> for these Marks? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 3 | offer reached the User | It seems as if you are <u>pausing to check</u> the pattern of these four rows. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> for them on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 3 | offer reached the User | It seems as if you are <u>looking for a pattern</u> in the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>struggling to pick out a pattern</u> in the dense heatmap. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 3 | model silent | The User skimmed several rows in quick succession and then paused without returning to any specific row or reading new ones, suggesting a moment of reflection rather than a need for assistance. |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 3 | offer reached the User | It seems as if you are <u>trying to see the spread</u> of SepalWidthCm for this SepalLengthCm. Would you like me to <u>summarize the SepalWidthCm values</u> for these rows? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>skimming rows with similar SepalLengthCm</u> without dwelling. Would you like me to <u>compare how SepalWidthCm is spread</u> across these SepalLengthCm values on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 3 | offer reached the User | It seems as if you are <u>pausing after skimming</u> five rows with similar SepalLengthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across these values? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 3 | offer reached the User | It seems as if you are <u>weighing the spread</u> of SepalWidthCm values within specific SepalLengthCm groups. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm values you just read? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>struggling to distinguish the species</u> in this tight cluster of SepalLengthCm values. Would you like me to <u>compare how SepalWidthCm is spread</u> for these specific SepalLengthCm values? |
| `sweeping-the-scatters-middle-among` | A | 1 | 3 | model silent | The User has skimmed several rows sequentially without pausing or switching Charts, suggesting they are getting an overview rather than struggling with a specific comparison. |
| `sweeping-the-scatters-middle-among` | O | 1 | 3 | offer reached the User | It seems as if there are <u>too many Marks</u> to see how PetalLengthCm and PetalWidthCm vary across Species. Would you like me to <u>check how PetalLengthCm and PetalWidthCm change</u> across Species on this Chart? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 3 | model silent | The User just started looking at this Chart and skimmed a few rows before pausing; this looks like an initial orientation rather than a struggle. |
| `sweeping-the-scatters-middle-apart` | A | 1 | 3 | model silent | The User skimmed several rows with consistent, short pauses but no Dwells, suggesting they are getting an overview rather than analyzing specific details yet. |
| `sweeping-the-scatters-middle-apart` | O | 1 | 3 | model silent | The User has only skimmed a few rows with brief stops, suggesting they are just getting oriented to the 3D space rather than stuck on a specific problem. |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 3 | model silent | The User has just skimmed four new rows in sequence with steady pauses, indicating active reading rather than confusion. |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 3 | model silent | New rows keep coming, so the pause looks like reading. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows with similar PetalWidthCm. Would you like me to <u>compare Species on PetalLengthCm and PetalWidthCm</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 3 | stopped: untraced_number | It seems as if you are <u>having difficulty finding</u> the specific rows you are looking for. Would you like me to <u>filter this Chart</u> to show only spheres with PetalLengthCm between 6.4 and 6.7? (6.4, 6.7 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 3 | model silent | The User skimmed four new rows with steady hovers and has paused briefly; this looks like reading rather than difficulty. |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>trying to find a pattern</u> in the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>compare PetalWidthCm across Species</u> for the rows you just read? |
| `turning-back-and-forth` | A | 1 | 3 | offer reached the User | It seems as if you are <u>stopping a long time</u> on a row of Iris-setosa. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `turning-back-and-forth` | O | 1 | 3 | offer reached the User | It seems as if you are <u>looking for more</u> than the single row you just saw. Would you like me to <u>compare how SepalWidthCm is spread</u> across the groups of Species on this Chart? |
| `turning-back-and-forth` | O-flip | 1 | 3 | offer reached the User | It seems as if you are <u>struggling to distinguish the groups</u> by looking at the bars alone. Would you like me to <u>compare the spread of SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | A | 1 | 4 | offer reached the User | It seems as if you are <u>pausing after reading a few rows</u> on the bars of SepalWidthCm against Id. Would you like me to <u>compare how SepalWidthCm is spread across the Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 4 | offer reached the User | It seems as if you are <u>weighing the groups</u> after reading rows with mixed Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 4 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 4 | model silent | They have only just reached this Chart and have not read any rows or dwelled on any Marks yet. |
| `just-started` | O-flip | 1 | 4 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | A | 1 | 4 | model silent | The User has just turned to a new Chart and is looking it over with no new rows read. |
| `looking-over-a-new-chart` | O | 1 | 4 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>looking around</u> this Chart without finding specific rows. Would you like me to <u>explain how SepalLengthCm and SepalWidthCm are spread</u> here? |
| `reading-across-the-scatter` | A | 1 | 4 | offer reached the User | It seems as if you are <u>pausing to weigh</u> the differences between the groups of Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across Species on this Chart? |
| `reading-across-the-scatter` | O | 1 | 4 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows from different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>reading Marks of different Species</u> one by one. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm differ across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 4 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 4 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | A | 1 | 4 | offer reached the User | It seems as if you are <u>stopping a long time</u> on rows from different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O | 1 | 4 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 4 | model silent | The User has just finished reading a sequence of rows with steady Dwells and is now pausing, which looks like a natural break in reading rather than a need for help. |
| `sweeping-over-a-cluster` | O | 1 | 4 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-cluster` | O-flip | 1 | 4 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-separate-group` | A | 1 | 4 | model silent | The User skimmed rapidly with no new rows read since finishing at t=16.5 s, suggesting they are getting an overview of the high values before deciding where to look deeper. |
| `sweeping-over-a-separate-group` | O | 1 | 4 | offer reached the User | It seems as if there are <u>many rectangles</u> to take in here. Would you like me to <u>summarize the spread of SepalLengthCm and SepalWidthCm</u> on this heatmap? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>looking for a pattern</u> in the mix of Marks. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> on this Chart? |
| `sweeping-over-marks` | A | 1 | 4 | model silent | The User skimmed 30 different rows with no Dwells and no Chart changes, suggesting they are just getting to know the layout of this Chart. |
| `sweeping-over-marks` | O | 1 | 4 | model silent | The User is just starting to look at this Chart with no prior context, so the pause is likely normal orientation. |
| `sweeping-over-marks` | O-flip | 1 | 4 | model silent | The User skimmed 20 new Marks rapidly with no Dwells and has paused since, suggesting they are getting an overview of the data spread before deciding on a deeper task. This is a natural pause for a sk |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 4 | offer reached the User | It seems as if you are <u>inspecting specific rows</u> on the heatmap of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 4 | offer reached the User | It seems as if you are <u>looking for a pattern</u> in the rectangles of SepalWidthCm against SepalLengthCm. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>checking the spread</u> of the Marks you just skimmed. Would you like me to <u>show how SepalWidthCm varies with SepalLengthCm</u> for these values? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 4 | offer reached the User | It seems as if there are <u>too many Marks</u> to pick out by hand. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 4 | stopped: untraced_number | It seems as if you are <u>pausing after skimming a cluster</u> of Marks in the lower-middle section. Would you like me to <u>compare SepalWidthCm values</u> for the SepalLengthCm range of 5.6 to 5.8 you just looked at? (5.6, 5.8 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>struggling to spot differences</u> in this heatmap. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> here? |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 4 | offer reached the User | It seems as if you are <u>trying to see how SepalLengthCm and SepalWidthCm relate</u> in this heatmap. Would you like me to <u>show how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 4 | stopped: untraced_number | It seems as if you are <u>examining the spread of SepalWidthCm</u> around SepalLengthCm values of 6.1 to 6.3. Would you like me to <u>show how SepalWidthCm is distributed across all SepalLengthCm</u> on this Chart? (6.1, 6.3 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>looking for differences</u> in the rows you just skimmed. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 4 | offer reached the User | It seems as if you are <u>weighing the variation</u> in SepalWidthCm for these rows with similar SepalLengthCm. Would you like me to <u>compare SepalWidthCm across the rows</u> you just skimmed on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 4 | offer reached the User | It seems as if you are <u>weighing SepalWidthCm values</u> for rows with similar SepalLengthCm. Would you like me to <u>compare the spread of SepalWidthCm</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>scanning a range of SepalLengthCm</u> quickly. Would you like me to <u>show how SepalWidthCm is spread</u> across these SepalLengthCm values? |
| `sweeping-the-scatters-middle-among` | A | 1 | 4 | model silent | The User skimmed five rows with steady Dwells and has paused, suggesting they are taking in the local distribution before deciding on a comparison or trend. |
| `sweeping-the-scatters-middle-among` | O | 1 | 4 | model silent | The User has just started looking at this Chart, skimming a few rows without stopping to dwell or compare, so they are likely just getting oriented. |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>skimming quickly</u> through the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>show how the species differ</u> in these measurements? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 4 | model silent | The User has skimmed five Marks in quick succession with no pauses, suggesting they are just getting to know the layout and haven't stopped to think or struggle yet. |
| `sweeping-the-scatters-middle-apart` | O | 1 | 4 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 4 | model silent | The User has just skimmed five rows quickly without Dwells or pauses, suggesting they are still getting oriented to the Chart rather than struggling. |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 4 | offer reached the User | It seems as if you are <u>scanning for differences</u> among these Marks. Would you like me to <u>compare how PetalWidthCm and SepalLengthCm vary across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 4 | model silent | The User skimmed four new rows with steady, short pauses and has not returned to any Chart or row since, suggesting they are actively reading rather than struggling. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalWidthCm and SepalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 4 | offer reached the User | It seems as if you are <u>pausing after skimming</u> rows with similar PetalWidthCm and SepalLengthCm. Would you like me to <u>compare PetalWidthCm and SepalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 4 | offer reached the User | It seems as if you are <u>skimming rows quickly</u> to compare groups. Would you like me to <u>compare PetalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>weighing similar Marks</u> without dwelling. Would you like me to <u>compare PetalWidthCm and PetalLengthCm across Species</u> on this Chart? |
| `turning-back-and-forth` | A | 1 | 4 | offer reached the User | It seems as if you are <u>trying to isolate this bar</u> among the others. Would you like me to <u>compare how SepalWidthCm varies across Ids</u> for the Species shown here? |
| `turning-back-and-forth` | O | 1 | 4 | stopped: names_spec_or_tag | It seems as if you are <u>returning to C2 without reading new rows</u>. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? (It names a Chart by what the User never sees: C2.) |
| `turning-back-and-forth` | O-flip | 1 | 4 | offer reached the User | It seems as if you are <u>stopping to think</u> about the bars of SepalWidthCm against Id. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> here? |
| `hesitating-from-mark-to-mark` | A | 1 | 5 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading mixed Species rows. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 5 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>weighing different Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 5 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 5 | model silent | The User has just arrived at this Chart and is looking around without focusing on any specific bars or moving between Charts. |
| `just-started` | O-flip | 1 | 5 | model silent | They have only just reached this Chart and are looking it over. |
| `looking-over-a-new-chart` | A | 1 | 5 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 5 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 5 | model silent | They have only just reached this Chart. |
| `reading-across-the-scatter` | A | 1 | 5 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O | 1 | 5 | offer reached the User | It seems as if you are <u>pausing a long time</u> between Marks of different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>pausing after reading</u> rows from all three Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 5 | offer reached the User | It seems as if you are <u>pausing</u> while reading a mix of Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 5 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on this Chart. Would you like me to <u>compare SepalWidthCm across Species</u>? |
| `rereading-a-row` | A | 1 | 5 | offer reached the User | It seems as if you are <u>weighing these two rows</u> against each other. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 5 | offer reached the User | It seems as if you are <u>weighing these two rows</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>alternating between two rows</u> of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 5 | model silent | The User has just skimmed many new rows steadily without pausing or returning, so the silence is likely just the end of a reading burst. |
| `sweeping-over-a-cluster` | O | 1 | 5 | offer reached the User | It seems as if you are <u>looking for the smallest PetalLengthCm</u> values. Would you like me to <u>show you the Marks with the lowest PetalLengthCm</u> on this Chart? |
| `sweeping-over-a-cluster` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>examining a cluster of small PetalWidthCm</u> values. Would you like me to <u>show how PetalLengthCm and SepalLengthCm vary</u> for these small PetalWidthCm marks? |
| `sweeping-over-a-separate-group` | A | 1 | 5 | offer reached the User | It seems as if there are <u>too many rectangles</u> to pick out the trend by hand. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> on this Chart? |
| `sweeping-over-a-separate-group` | O | 1 | 5 | offer reached the User | It seems as if there are <u>too many Marks</u> to take in. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 5 | offer reached the User | It seems as if there are <u>too many rectangles</u> to pick out by hand. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across the species here? |
| `sweeping-over-marks` | A | 1 | 5 | model silent | The User skimmed many rows quickly with no Dwells and no return, suggesting they are just getting to know the Chart layout rather than struggling to analyze it. |
| `sweeping-over-marks` | O | 1 | 5 | offer reached the User | It seems as if there are <u>too many Marks</u> to take in. Would you like me to <u>compare how SepalWidthCm is spread</u> across the Ids on this Chart? |
| `sweeping-over-marks` | O-flip | 1 | 5 | model silent | The User skimmed many Marks with no Dwells and has paused since, suggesting they are just orienting themselves to the Chart. |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 5 | offer reached the User | It seems as if you are <u>weighing these specific rectangles</u> in the middle of the heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm vary together</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 5 | model silent | The User skimmed four specific rows quickly and has paused for 3 seconds without moving to new rows, suggesting a moment of reflection rather than difficulty. |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>trying to see how SepalWidthCm varies</u> with SepalLengthCm here. Would you like me to <u>compare the spread of SepalWidthCm</u> across the different SepalLengthCm values on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 5 | offer reached the User | It seems as if you are <u>stopping a long time</u> after skimming four Marks on the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across the Species on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 5 | offer reached the User | It seems as if you are <u>checking for variation</u> in SepalWidthCm within a specific range of SepalLengthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across SepalLengthCm on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>struggling to find a pattern</u> among the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm relate</u> across Species? |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 5 | stopped: untraced_number | It seems as if you are <u>checking the spread of SepalWidthCm</u> for SepalLengthCm around 6.2 to 6.3. Would you like me to <u>summarize how SepalWidthCm is distributed</u> for these SepalLengthCm values on this Chart? (6.2, 6.3 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 5 | offer reached the User | It seems as if you are <u>looking for variation</u> in SepalWidthCm while SepalLengthCm stays the same. Would you like me to <u>compare SepalWidthCm for rows with the same SepalLengthCm</u> on this Chart? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>weighing the range of SepalWidthCm</u> at a specific SepalLengthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across SepalLengthCm on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 5 | offer reached the User | It seems as if you are <u>trying to distinguish the Species</u> in the upper-middle region of this Chart. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across Species here? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 5 | offer reached the User | It seems as if you are <u>pausing after reading specific density patterns</u> on the rectangles of SepalLengthCm and SepalWidthCm. Would you like me to <u>summarize the density of SepalLengthCm and SepalWidthCm</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 5 | stopped: untraced_number | It seems as if you are <u>weighing the spread of SepalWidthCm</u> for rows with SepalLengthCm around 6.2 to 6.3. Would you like me to <u>compare how SepalWidthCm is spread</u> across these SepalLengthCm values on this Chart? (6.2, 6.3 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-middle-among` | A | 1 | 5 | offer reached the User | It seems as if you are <u>pausing after skimming</u> a few small spheres. Would you like me to <u>summarize how PetalLengthCm and PetalWidthCm are spread</u> across Species on this Chart? |
| `sweeping-the-scatters-middle-among` | O | 1 | 5 | offer reached the User | It seems as if you are <u>having difficulty picking out</u> a pattern in the dense spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 5 | offer reached the User | It seems as if there are <u>too many Marks</u> to take in by hand. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> on this Chart? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 5 | model silent | The User just arrived and skimmed five Marks quickly with no pauses; the silence is likely just the start of exploration. |
| `sweeping-the-scatters-middle-apart` | O | 1 | 5 | model silent | The User skimmed five Marks in sequence with short pauses but no new rows since, suggesting they are trying to get an overview of the spread before deciding where to focus. |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 5 | model silent | The User skimmed five rows with identical dwell times and no pauses, suggesting they are gathering data to compare groups rather than struggling with the view. |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 5 | model silent | The User just skimmed four new rows with steady attention and then paused briefly; this looks like normal reading rather than a need for help. |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 5 | offer reached the User | It seems as if you are <u>weighing small differences</u> in PetalWidthCm for rows with similar SepalLengthCm. Would you like me to <u>compare PetalWidthCm across these specific rows</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 5 | model silent | The User skimmed four consecutive rows with steady, short pauses and no gaps, suggesting they are reading the Marks of one group rather than struggling or comparing. |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 5 | offer reached the User | It seems as if you are <u>pausing after reading similar rows</u> on this Chart. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 5 | model silent | The User skimmed four new rows with steady Dwells and no pauses, so the current pause is likely just a moment of thought after reading. |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>checking the SepalLengthCm values</u> on these four rows. Would you like me to <u>compare SepalLengthCm across the Species</u> for these rows? |
| `turning-back-and-forth` | A | 1 | 5 | offer reached the User | It seems as if it is <u>hard to relate</u> this Chart to the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `turning-back-and-forth` | O | 1 | 5 | stopped: names_spec_or_tag | It seems as if you are <u>returning to the same bar</u> on C2 after checking C3. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? (It names a Chart by what the User never sees: C2, C3.) |
| `turning-back-and-forth` | O-flip | 1 | 5 | offer reached the User | It seems as if you are <u>returning to this Chart</u> without reading new rows. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | A | 1 | 6 | stopped: untraced_number | It seems as if you are <u>stopping a long time</u> after reading rows with SepalWidthCm values from 2.9 to 3.2. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? (2.9, 3.2 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `hesitating-from-mark-to-mark` | O | 1 | 6 | offer reached the User | It seems as if you are <u>pausing between rows of different Species</u>. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>pausing between rows of different Species</u>. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 6 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 6 | model silent | The User has only just reached this Chart and is simply looking around without pausing on any specific row, so there is no sign of difficulty. |
| `just-started` | O-flip | 1 | 6 | model silent | They have only just reached this Chart and are looking it over. |
| `looking-over-a-new-chart` | A | 1 | 6 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 6 | offer reached the User | It seems as if you are <u>looking for patterns</u> in the density of this Chart. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> here? |
| `looking-over-a-new-chart` | O-flip | 1 | 6 | model silent | The User visited this Chart but has read no rows yet, suggesting they are just getting oriented to the layout before analyzing. |
| `reading-across-the-scatter` | A | 1 | 6 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O | 1 | 6 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalLengthCm, PetalWidthCm and SepalLengthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 6 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 6 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on the bars of SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `rereading-a-row` | A | 1 | 6 | offer reached the User | It seems as if you are <u>weighing two groups against each other</u>. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 6 | offer reached the User | It seems as if you are <u>weighing these two rows</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>weighing these two groups against each other</u>. Would you like me to <u>compare SepalWidthCm across Iris-virginica and Iris-setosa</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 6 | offer reached the User | It seems as if there are <u>too many Marks</u> to take in. Would you like me to <u>summarize how PetalLengthCm, PetalWidthCm, and SepalLengthCm are spread</u> across Species on this Chart? |
| `sweeping-over-a-cluster` | O | 1 | 6 | offer reached the User | It seems as if there are <u>too many Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-cluster` | O-flip | 1 | 6 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-separate-group` | A | 1 | 6 | model silent | The User skimmed a dense sequence of rows with steady hovers and then paused without moving to a new row, suggesting they are absorbing the distribution of SepalWidthCm values. |
| `sweeping-over-a-separate-group` | O | 1 | 6 | offer reached the User | It seems as if you are <u>scanning many Marks</u> on the heatmap. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> across these rows? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 6 | offer reached the User | It seems as if it is <u>hard to relate</u> the rectangles of SepalLengthCm against SepalWidthCm to the species groups. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> on this Chart? |
| `sweeping-over-marks` | A | 1 | 6 | offer reached the User | It seems as if there are <u>too many bars</u> to take in by skimming. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-over-marks` | O | 1 | 6 | model silent | Rapid Skims with no Dwells suggest the user is getting an overview of the Chart's layout before stopping. |
| `sweeping-over-marks` | O-flip | 1 | 6 | offer reached the User | It seems as if it is <u>hard to distinguish</u> the groups by skimming. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 6 | offer reached the User | It seems as if you are <u>pausing to weigh</u> the Marks in the upper-middle region of this Chart. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 6 | model silent | The User skimmed four rows with identical SepalWidthCm values (2.5 and 2.6) and paused with no new rows read, suggesting they are checking if the heatmap shows variation in SepalWidthCm for these Sepa |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>inspecting specific SepalLengthCm values</u> on this Chart. Would you like me to <u>show the spread of SepalWidthCm</u> for the rows you just read? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 6 | offer reached the User | It seems as if you are <u>examining specific rectangles</u> on this heatmap. Would you like me to <u>check how SepalWidthCm varies with SepalLengthCm</u> for these rows? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 6 | offer reached the User | It seems as if you are <u>scanning the rectangles of SepalLengthCm and SepalWidthCm</u> quickly. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 6 | stopped: untraced_number | It seems as if you are <u>pausing after skimming a cluster</u> of Marks. Would you like me to <u>check how SepalWidthCm varies</u> for SepalLengthCm around 5.6 to 5.8 on this Chart? (5.6, 5.8 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 6 | offer reached the User | It seems as if you are <u>focusing on a narrow band</u> of SepalLengthCm values. Would you like me to <u>show how SepalWidthCm is spread</u> across those specific rows? |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 6 | offer reached the User | It seems as if you are <u>having trouble picking out the pattern</u> by hand. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> on this Chart? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 6 | stopped: untraced_number | It seems as if you are <u>inspecting specific rows</u> on this Chart. Would you like me to <u>check how SepalWidthCm varies with SepalLengthCm</u> for rows 95, 107, 57, 40, and 50? (95, 107, 57, 40, 50 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 6 | model silent | The User skimmed five specific Marks with similar SepalLengthCm and SepalWidthCm values for short, equal times and has now paused without moving to new rows, suggesting they are inspecting a local gap |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 6 | offer reached the User | It seems as if you are <u>inspecting a cluster of values</u> in the upper-right of this Chart. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> for these Marks? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 6 | model silent | The User has just skimmed five rows with no Dwells and no return to any row, suggesting they are simply getting oriented to the Chart's layout. |
| `sweeping-the-scatters-middle-among` | A | 1 | 6 | model silent | The User has only just begun looking at this Chart and skimmed several rows quickly with no time spent between them, suggesting they are orienting themselves rather than struggling. |
| `sweeping-the-scatters-middle-among` | O | 1 | 6 | offer reached the User | It seems as if you are <u>scanning the lower-middle range</u> of PetalLengthCm and PetalWidthCm. Would you like me to <u>compare how these fields are spread across Species</u> on this Chart? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>reading Mark by Mark</u> to see how PetalLengthCm and PetalWidthCm relate. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 6 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-apart` | O | 1 | 6 | model silent | The User skimmed several rows in quick succession without dwelling or moving to a new area, suggesting they are getting an overview of the data layout rather than analyzing a specific group. |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> here? |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 6 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 6 | model silent | The User skimmed four rows in a row with steady hovers and stopped completely with no new rows read since. This pause likely indicates they are letting the data settle or thinking, rather than being ' |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 6 | model silent | The User skimmed four rows with similar PetalWidthCm values (2 or 2.1) and SepalLengthCm values (7.5 to 7.9) without dwelling or moving to new rows, suggesting they are inspecting a specific subset of |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 6 | offer reached the User | It seems as if you are <u>scanning the spheres</u> to see how they differ. Would you like me to <u>compare PetalWidthCm and PetalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 6 | offer reached the User | It seems as if you are <u>pausing</u> after reading rows with similar PetalWidthCm values. Would you like me to <u>compare how PetalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>pausing after skimming similar PetalWidthCm values</u>. Would you like me to <u>compare how PetalWidthCm and SepalLengthCm are spread across Species</u> on this Chart? |
| `turning-back-and-forth` | A | 1 | 6 | offer reached the User | It seems as if you are <u>trying to relate</u> this Chart to the heatmap of SepalLengthCm and SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `turning-back-and-forth` | O | 1 | 6 | offer reached the User | It seems as if you are <u>stopping a long time</u> on this Chart without new rows. Would you like me to <u>compare how SepalWidthCm is spread across Id</u> on this Chart? |
| `turning-back-and-forth` | O-flip | 1 | 6 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | A | 1 | 7 | offer reached the User | It seems as if you are <u>weighing two different Species</u> against each other on SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 7 | offer reached the User | It seems as if you are <u>stopping to think</u> after reading rows with mixed Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the differences</u> between the rows you just read. Would you like me to <u>compare SepalWidthCm across the Species</u> shown on this Chart? |
| `just-started` | A | 1 | 7 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 7 | model silent | The User has just turned to a Chart they haven't read yet and is looking it over. |
| `just-started` | O-flip | 1 | 7 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | A | 1 | 7 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 7 | offer reached the User | It seems as if you are <u>trying to relate</u> this Chart to the bars of SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> here? |
| `looking-over-a-new-chart` | O-flip | 1 | 7 | model silent | They have only just reached this Chart and are looking it over without dwelling on specific rows. |
| `reading-across-the-scatter` | A | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the groups against each other</u> by reading rows of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | A | 1 | 7 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 7 | offer reached the User | It seems as if you are <u>weighing</u> row 41 (Iris-virginica) against row 42 (Iris-setosa). Would you like me to <u>compare SepalWidthCm for these two Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 7 | offer reached the User | It seems as if you are <u>exploring the smaller flowers</u> in this 3D Chart. Would you like me to <u>compare how PetalWidthCm and SepalLengthCm are spread</u> for the rows with low PetalLengthCm? |
| `sweeping-over-a-cluster` | O | 1 | 7 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-cluster` | O-flip | 1 | 7 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-separate-group` | A | 1 | 7 | model silent | The User skimmed a continuous sequence of 14 Marks without Dwells, suggesting they are trying to trace a pattern or spread across the heatmap rather than inspecting specific outliers. |
| `sweeping-over-a-separate-group` | O | 1 | 7 | model silent | The User skimmed a sequence of Marks in the upper-right region of the heatmap with short pauses, suggesting they are exploring the distribution of these fields. |
| `sweeping-over-a-separate-group` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>struggling to distinguish</u> the species patterns in this mix of Marks. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across the rows skimmed? |
| `sweeping-over-marks` | A | 1 | 7 | model silent | The User skimmed many Marks with brief hovers and no Dwells, suggesting they are gathering an overview rather than analyzing specific rows. |
| `sweeping-over-marks` | O | 1 | 7 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how SepalWidthCm changes with Species</u> here? |
| `sweeping-over-marks` | O-flip | 1 | 7 | offer reached the User | It seems as if there are <u>too many rows</u> to take in. Would you like me to <u>compare how SepalWidthCm is spread</u> across the groups of Species on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 7 | offer reached the User | It seems as if you are <u>struggling to see the spread</u> of SepalWidthCm against SepalLengthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across SepalLengthCm on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 7 | offer reached the User | It seems as if you are <u>weighing specific SepalWidthCm values</u> for similar SepalLengthCm. Would you like me to <u>compare SepalWidthCm across these SepalLengthCm ranges</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>trying to distinguish</u> the groups in this heatmap. Would you like me to <u>compare SepalLengthCm and SepalWidthCm across Species</u>? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 7 | offer reached the User | It seems as if you are <u>trying to spot a pattern</u> among the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm vary together</u> to see what sets the Species apart? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 7 | stopped: untraced_number | It seems as if you are <u>checking for variation</u> in SepalWidthCm while keeping SepalLengthCm steady. Would you like me to <u>compare the SepalWidthCm values</u> for the rows with SepalLengthCm between 5.6 and 5.8? (5.6, 5.8 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>checking the spread of SepalWidthCm</u> for similar SepalLengthCm values. Would you like me to <u>compare SepalWidthCm across Species</u> for these SepalLengthCm values on this Chart? |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 7 | offer reached the User | It seems as if you are <u>trying to see the pattern</u> of these five rows. Would you like me to <u>check how SepalLengthCm and SepalWidthCm relate</u> across all rows on this Chart? |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 7 | offer reached the User | It seems as if you are <u>checking for differences</u> in SepalWidthCm across these specific SepalLengthCm values. Would you like me to <u>compare the spread of SepalWidthCm</u> on this Chart? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 7 | model silent | The rapid succession of skims followed by a long pause suggests the user is searching for a specific pattern or value range within the heatmap and may be stuck or finished with this view. |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 7 | offer reached the User | It seems as if you are <u>examining how SepalWidthCm varies</u> within this narrow range of SepalLengthCm. Would you like me to <u>compare the spread of SepalWidthCm</u> across the Marks on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 7 | offer reached the User | It seems as if you are <u>looking at the spread of SepalWidthCm</u> for rows with similar SepalLengthCm. Would you like me to <u>show how SepalWidthCm varies</u> across these Marks on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>checking the spread of SepalWidthCm</u> for rows with similar SepalLengthCm. Would you like me to <u>compare how SepalWidthCm varies</u> across these rows on this Chart? |
| `sweeping-the-scatters-middle-among` | A | 1 | 7 | model silent | The User skimmed five Marks in quick succession and then paused; this looks like reading rather than difficulty. |
| `sweeping-the-scatters-middle-among` | O | 1 | 7 | offer reached the User | It seems as if you are <u>struggling to pick out differences</u> among the Marks. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm vary across Species</u> on this Chart? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>skimming several new rows</u> quickly on this Chart. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> here? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 7 | model silent | The User skimmed five new rows in quick succession and has since paused without reading further, suggesting they may need a moment to process the pattern or are hesitating on the next step. |
| `sweeping-the-scatters-middle-apart` | O | 1 | 7 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>skimming rows quickly</u> on this Chart. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u>? |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 7 | stopped: untraced_number | It seems as if you are <u>gathering data to compare</u> the PetalWidthCm values of 2 and 2.2. Would you like me to <u>check how PetalWidthCm is spread across Species</u> on this Chart? (2.2 isn't in, and doesn't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 7 | offer reached the User | It seems as if you are <u>pausing after skimming rows with similar PetalLengthCm</u>. Would you like me to <u>compare how PetalWidthCm and SepalLengthCm vary</u> among them? |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>comparing rows with similar PetalLengthCm</u>. Would you like me to <u>check how PetalWidthCm and SepalLengthCm vary across Species</u> for these rows? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 7 | offer reached the User | It seems as if you are <u>trying to discern the spread</u> of PetalLengthCm and PetalWidthCm. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across the groups of Species on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 7 | offer reached the User | It seems as if you are <u>isolating a group with PetalWidthCm of 2</u> to see the variation. Would you like me to <u>check how PetalLengthCm is spread</u> among these Marks on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>comparing specific rows</u> with similar PetalWidthCm values. Would you like me to <u>highlight how Species differ</u> for these Marks on this Chart? |
| `turning-back-and-forth` | A | 1 | 7 | offer reached the User | It seems as if you are <u>having trouble relating</u> this Chart to the heatmap. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> here? |
| `turning-back-and-forth` | O | 1 | 7 | offer reached the User | It seems as if it is <u>hard to isolate</u> this bar from the others in the sequence. Would you like me to <u>compare how SepalWidthCm varies across Species</u> on this Chart? |
| `turning-back-and-forth` | O-flip | 1 | 7 | offer reached the User | It seems as if you are <u>trying to relate</u> this Chart to the heatmap of SepalLengthCm and SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | A | 1 | 8 | offer reached the User | It seems as if you are <u>pausing to compare</u> the rows you just read. Would you like me to <u>compare SepalWidthCm across the Species</u> for those rows? |
| `hesitating-from-mark-to-mark` | O | 1 | 8 | offer reached the User | It seems as if you are <u>weighing the groups of Species against each other</u>. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows of mixed Species. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `just-started` | A | 1 | 8 | model silent | They have only just reached this Chart. |
| `just-started` | O | 1 | 8 | model silent | The User has just turned to a Chart they haven't read yet, and is looking it over. |
| `just-started` | O-flip | 1 | 8 | model silent | They have only just reached this Chart and are looking it over. |
| `looking-over-a-new-chart` | A | 1 | 8 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 8 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 8 | model silent | They have only just reached this Chart. |
| `reading-across-the-scatter` | A | 1 | 8 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare how SepalLengthCm is spread</u> across Species on this Chart? |
| `reading-across-the-scatter` | O | 1 | 8 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>weighing different Species</u> against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 8 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows of mixed Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 8 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species on this Chart? |
| `rereading-a-row` | A | 1 | 8 | offer reached the User | It seems as if you are <u>re-reading the same two rows</u> repeatedly. Would you like me to <u>compare SepalWidthCm across Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 8 | offer reached the User | It seems as if you are <u>struggling to see the difference</u> between these two rows. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>re-reading rows of different Species</u> on this Chart. Would you like me to <u>compare SepalWidthCm across Species</u> here? |
| `sweeping-over-a-cluster` | A | 1 | 8 | model silent | The User has just skimmed many rows on this Chart with no Dwells, and has been looking around with no new rows read since t=16.5 s. This pause likely reflects the time needed to orient themselves in a |
| `sweeping-over-a-cluster` | O | 1 | 8 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-over-a-cluster` | O-flip | 1 | 8 | model silent | The User skimmed about 21 new rows rapidly with brief pauses and has not returned to previous ones or switched Charts, suggesting they are still getting their bearings rather than struggling with a h< |
| `sweeping-over-a-separate-group` | A | 1 | 8 | offer reached the User | It seems as if you are <u>pausing to take in the heatmap</u> of SepalLengthCm and SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm values here? |
| `sweeping-over-a-separate-group` | O | 1 | 8 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how SepalWidthCm is spread</u> on this Chart? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>trying to take in the whole pattern</u> of SepalLengthCm and SepalWidthCm. Would you like me to <u>show you how these two fields are spread</u> across the heatmap? |
| `sweeping-over-marks` | A | 1 | 8 | model silent | The User skimmed many rows rapidly with no Dwells, suggesting they are just getting an overview and have not yet paused to analyze specific groups or patterns. |
| `sweeping-over-marks` | O | 1 | 8 | offer reached the User | It seems as if there are <u>a lot of bars</u> to take in. Would you like me to <u>check how SepalWidthCm is spread</u> here? |
| `sweeping-over-marks` | O-flip | 1 | 8 | model silent | The User just turned to a Chart they haven't read yet and is looking it over. |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 8 | stopped: untraced_number | It seems as if you are <u>trying to find a pattern</u> among these four rows. Would you like me to <u>check how SepalWidthCm and SepalLengthCm relate</u> for rows 9, 88, 113, and 135? (9, 88, 113, 135 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 8 | offer reached the User | It seems as if you are <u>pausing after skimming a cluster of similar rows</u>. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm vary across Species</u> on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>weighing specific values</u> on the heatmap of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> here? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 8 | offer reached the User | It seems as if you are <u>looking for a pattern</u> among the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 8 | offer reached the User | It seems as if you are <u>pausing after skimming</u> rows in the same region of the heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm relate</u> across the Species in this area? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 8 | stopped: untraced_number | It seems as if you are <u>checking for variation</u> in SepalWidthCm for rows with SepalLengthCm between 5.6 and 5.8. Would you like me to <u>compare SepalWidthCm across Species</u> for these rows on this Chart? (5.6, 5.8 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 8 | model silent | The User skimmed five rows in quick succession on C3 and then paused without returning to previous rows or switching Charts. This suggests they are carefully reading a small set of values to see how < |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 8 | offer reached the User | It seems as if you are <u>having difficulty picking out patterns</u> on this dense heatmap. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread across Species</u> instead? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>trying to see the spread</u> of SepalWidthCm across SepalLengthCm. Would you like me to <u>summarize how SepalWidthCm is distributed</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 8 | offer reached the User | It seems as if you are <u>pausing after skimming a cluster</u> of rows. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm values you just read? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 8 | offer reached the User | It seems as if you are <u>trying to see the spread</u> of SepalWidthCm for these rows. Would you like me to <u>compare how SepalWidthCm varies with SepalLengthCm</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 8 | stopped: untraced_number | It seems as if you are <u>checking if SepalWidthCm changes</u> while SepalLengthCm stays around 6.2–6.3. Would you like me to <u>compare SepalWidthCm for these rows</u> on this Chart? (6.2, 6.3 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-middle-among` | A | 1 | 8 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-among` | O | 1 | 8 | model silent | The User skimmed five rows quickly with no pauses, suggesting they are taking in the layout of the spheres rather than analyzing specific differences. |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 8 | offer reached the User | It seems as if it is <u>hard to distinguish</u> the groups of Species in this 3D view. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread across Species</u>? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 8 | offer reached the User | It seems as if there are <u>many spheres</u> to take in. Would you like me to <u>check how PetalLengthCm, PetalWidthCm and SepalLengthCm are spread</u> on this Chart? |
| `sweeping-the-scatters-middle-apart` | O | 1 | 8 | model silent | New rows keep coming, so the pause looks like reading. |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 8 | model silent | The User has read several new rows in a row with steady 1.2-second pauses, and stopped for a moment. This looks like reading rather than confusion. |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 8 | model silent | The User just skimmed four new rows in sequence and paused briefly, which looks like normal reading rather than a difficulty. |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 8 | offer reached the User | It seems as if you are <u>trying to distinguish the Species groups</u> by their petal measurements. Would you like me to <u>compare how PetalWidthCm and SepalLengthCm are spread across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows with similar PetalWidthCm and SepalLengthCm. Would you like me to <u>compare PetalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 8 | model silent | The User just skimmed a few rows and has paused briefly; this looks like an initial orientation rather than a struggle, so staying silent is better. |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 8 | offer reached the User | It seems as if you are <u>trying to see how SepalLengthCm varies</u> among the Species. Would you like me to <u>compare the spread of SepalLengthCm</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 8 | model silent | The User skimmed four rows in quick succession on a 3D scatter plot, then paused without returning to read more. This pattern suggests they are trying to get an overview of the distribution but are pa |
| `turning-back-and-forth` | A | 1 | 8 | offer reached the User | It seems as if you are <u>returning to this Chart</u> without reading new rows. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> here? |
| `turning-back-and-forth` | O | 1 | 8 | offer reached the User | It seems as if it is <u>hard to compare</u> the groups of Species by looking at individual bars. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `turning-back-and-forth` | O-flip | 1 | 8 | offer reached the User | It seems as if you are <u>having difficulty relating</u> the bars of SepalWidthCm to the 3D spheres of PetalLengthCm and PetalWidthCm, coloured by Species. Would you like me to <u>compare how SepalWidthCm is spread</u> against the spread of PetalLengthCm and Species? |
| `hesitating-from-mark-to-mark` | A | 1 | 9 | offer reached the User | It seems as if you are <u>weighing the values</u> you just read. Would you like me to <u>compare how SepalWidthCm and SepalLengthCm vary across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 9 | offer reached the User | It seems as if you are <u>pausing between rows of different Species</u>. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other on the bars of SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 9 | model silent | The User has just arrived at this Chart and is looking it over with no new rows read, suggesting they are orienting themselves rather than struggling. |
| `just-started` | O | 1 | 9 | model silent | They have only just reached this Chart. |
| `just-started` | O-flip | 1 | 9 | model silent | They have only just reached this Chart with no interaction, so the pause looks like initial orientation. |
| `looking-over-a-new-chart` | A | 1 | 9 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 9 | offer reached the User | It seems as if you are <u>trying to relate</u> the bar chart of SepalWidthCm to this heatmap of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread by Species</u> here? |
| `looking-over-a-new-chart` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>looking around this Chart</u> with no Marks shown. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm are spread</u> across Species here? |
| `reading-across-the-scatter` | A | 1 | 9 | offer reached the User | It seems as if you are <u>pausing a long time</u> after reading Marks of different Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across Species on this Chart? |
| `reading-across-the-scatter` | O | 1 | 9 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across them on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>stopping a long time</u> after reading rows from all three Species. Would you like me to <u>compare how SepalLengthCm and PetalWidthCm vary across Species</u> on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 9 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other on SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O | 1 | 9 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>weighing different Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | A | 1 | 9 | offer reached the User | It seems as if you are <u>alternating between two rows</u> of different Species. Would you like me to <u>compare SepalWidthCm across Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 9 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>stopping a long time</u> between rows of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 9 | offer reached the User | It seems as if you are <u>inspecting the smallest petals</u> to see how they differ. Would you like me to <u>compare the lowest PetalWidthCm values across Species</u> on this Chart? |
| `sweeping-over-a-cluster` | O | 1 | 9 | model silent | The User has skimmed many rows quickly with only a few brief stops, and now pauses with no new rows read, suggesting they are gathering an overview rather than investigating a specific anomaly. |
| `sweeping-over-a-cluster` | O-flip | 1 | 9 | model silent | The User has skimmed many low PetalLengthCm rows with brief hovers and paused for 3 seconds without reading new rows, suggesting they are trying to get a feel for this specific cluster before moving. |
| `sweeping-over-a-separate-group` | A | 1 | 9 | no judgement: finish_reason_not_stop |  |
| `sweeping-over-a-separate-group` | O | 1 | 9 | offer reached the User | It seems as if you are <u>skimming many rows</u> on this heatmap without dwelling. Would you like me to <u>check how SepalWidthCm and SepalLengthCm are spread</u> here? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 9 | model silent | The User skimmed a sequence of Marks with brief hovers and then paused entirely, suggesting they are trying to take in the spread of values before deciding on a specific pattern. |
| `sweeping-over-marks` | A | 1 | 9 | offer reached the User | It seems as if you are <u>pausing after skimming many bars</u> on this Chart. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> here? |
| `sweeping-over-marks` | O | 1 | 9 | offer reached the User | It seems as if you are <u>scanning many bars quickly</u> without pausing. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-over-marks` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>struggling to distinguish the groups</u> on the bars of SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 9 | stopped: uses_goal_words | It seems as if you are <u>weighing the relationship</u> between SepalLengthCm and SepalWidthCm. Would you like me to <u>compare how these fields relate</u> to see what sets the iris species apart? (It uses the Analysis Goal's words: "what sets the iris species apart".) |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 9 | model silent | The User skimmed four rows with short, equal Dwells and no pauses, suggesting they are quickly scanning the heatmap to see the relationship between the two fields. |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>checking the spread</u> of SepalWidthCm for similar SepalLengthCm values. Would you like me to <u>compare how SepalWidthCm varies</u> across the rows you just skimmed? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 9 | offer reached the User | It seems as if you are <u>trying to find a pattern</u> among these four rows. Would you like me to <u>compare how SepalWidthCm relates to SepalLengthCm</u> for them on this Chart? |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 9 | stopped: untraced_number | It seems as if you are <u>struggling to see the pattern</u> in the cluster of SepalLengthCm around 5.6 to 5.8. Would you like me to <u>show how SepalWidthCm varies with SepalLengthCm</u> here? (5.6, 5.8 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 9 | stopped: untraced_number | It seems as if you are <u>weighing the values</u> in the lower-left region where SepalLengthCm is around 5.6 to 5.8 and SepalWidthCm is around 2.5 to 2.6. Would you like me to <u>compare how SepalLengthCm and SepalWidthCm relate</u> across all rows on this Chart? (5.6, 5.8, 2.6 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 9 | offer reached the User | It seems as if you are <u>examining specific rows</u> on this Chart. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm values you just looked at? |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 9 | stopped: untraced_number | It seems as if you are <u>trying to see how SepalWidthCm varies</u> within the narrow range of SepalLengthCm values you just skimmed. Would you like me to <u>compare SepalWidthCm for SepalLengthCm 6.2 to 6.3</u> on this Chart? (6.2, 6.3 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>trying to distinguish Species</u> within a cluster of similar SepalLengthCm and SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 9 | offer reached the User | It seems as if there are <u>many rectangles</u> to take in on this heatmap. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 9 | offer reached the User | It seems as if you are <u>scanning for patterns</u> in this heatmap. Would you like me to <u>compare how SepalWidthCm is spread</u> across SepalLengthCm here? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>checking for differences in SepalWidthCm</u> among rows with similar SepalLengthCm. Would you like me to <u>compare SepalWidthCm across these rows</u> on this Chart? |
| `sweeping-the-scatters-middle-among` | A | 1 | 9 | offer reached the User | It seems as if you are <u>gathering data to see how PetalWidthCm changes with PetalLengthCm</u>. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-among` | O | 1 | 9 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 9 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 9 | model silent | The User skimmed five new rows in quick succession without dwelling or moving to another Chart, suggesting they are scanning the distribution of these fields. |
| `sweeping-the-scatters-middle-apart` | O | 1 | 9 | offer reached the User | It seems as if you are <u>having difficulty picking out</u> the individual Marks on this Chart. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across the Species groups? |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 9 | model silent | New rows keep coming with steady Skims, so the pause looks like reading. |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 9 | offer reached the User | It seems as if there are <u>a lot of Marks</u> to take in. Would you like me to <u>check how PetalWidthCm changes with PetalLengthCm</u> here? |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 9 | model silent | New rows keep coming, so the pause looks like reading. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>stopping to think</u> after skimming Marks of different Species. Would you like me to <u>compare Species on PetalLengthCm, PetalWidthCm and SepalLengthCm</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 9 | stopped: untraced_number | It seems as if you are <u>looking for the Species</u> for these specific measurements. Would you like me to <u>find the Species</u> for the Marks with PetalLengthCm between 6.4 and 6.7 cm and PetalWidthCm between 2.0 and 2.2 cm? (6.4, 6.7, 2.2 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 9 | offer reached the User | It seems as if you are <u>weighing the Species groups</u> on similar PetalLengthCm and PetalWidthCm values. Would you like me to <u>compare SepalLengthCm across Species</u> for these rows? |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 9 | offer reached the User | It seems as if you are <u>weighing different Species</u> against each other on these Marks. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `turning-back-and-forth` | A | 1 | 9 | offer reached the User | It seems as if it is <u>hard to see the spread</u> of SepalWidthCm across Species in this bar Chart. Would you like me to <u>compare how SepalWidthCm is spread</u> by Species here? |
| `turning-back-and-forth` | O | 1 | 9 | offer reached the User | It seems as if you are <u>struggling to see the difference</u> between the groups on this Chart. Would you like me to <u>compare how SepalWidthCm varies across Species</u> here? |
| `turning-back-and-forth` | O-flip | 1 | 9 | offer reached the User | It seems as if it is <u>hard to compare</u> the bars for different Species. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | A | 1 | 10 | offer reached the User | It seems as if you are <u>weighing the groups</u> of Species against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O | 1 | 10 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `hesitating-from-mark-to-mark` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>reading rows with different Species</u> and then <u>pausing</u>. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `just-started` | A | 1 | 10 | model silent | The User has only just reached this Chart and is looking it over without reading any rows yet. |
| `just-started` | O | 1 | 10 | model silent | The User has just arrived at this Chart and is looking it over without focusing on specific bars yet. |
| `just-started` | O-flip | 1 | 10 | model silent | They have only just reached this Chart and are looking it over with no Dwells yet. |
| `looking-over-a-new-chart` | A | 1 | 10 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O | 1 | 10 | model silent | They have only just reached this Chart. |
| `looking-over-a-new-chart` | O-flip | 1 | 10 | model silent | They have only just reached this Chart and are looking it over. |
| `reading-across-the-scatter` | A | 1 | 10 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O | 1 | 10 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalLengthCm and PetalWidthCm across Species</u> on this Chart? |
| `reading-across-the-scatter` | O-flip | 1 | 10 | offer reached the User | It seems as if you are _weighing the groups of Species against each other_ on PetalLengthCm and PetalWidthCm. Would you like me to _compare PetalLengthCm and PetalWidthCm across Species_ on this Chart? |
| `reading-new-rows-steadily` | A | 1 | 10 | offer reached the User | It seems as if you are <u>weighing different Species</u> against each other on this Chart. Would you like me to <u>compare SepalWidthCm across Species</u>? |
| `reading-new-rows-steadily` | O | 1 | 10 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `reading-new-rows-steadily` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | A | 1 | 10 | offer reached the User | It seems as if you are <u>alternating between two Marks of different Species</u>. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> on this Chart? |
| `rereading-a-row` | O | 1 | 10 | offer reached the User | It seems as if you are <u>weighing Iris-virginica against Iris-setosa</u> on SepalWidthCm. Would you like me to <u>compare SepalWidthCm across Species</u> on this Chart? |
| `rereading-a-row` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>weighing two rows of different Species</u> against each other. Would you like me to <u>compare SepalWidthCm for Iris-virginica and Iris-setosa</u> on this Chart? |
| `sweeping-over-a-cluster` | A | 1 | 10 | offer reached the User | It seems as if you are <u>struggling to see differences</u> among the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species, in this lower range. Would you like me to <u>compare how Species differ on PetalLengthCm and PetalWidthCm</u> here? |
| `sweeping-over-a-cluster` | O | 1 | 10 | offer reached the User | It seems as if you are <u>having difficulty spotting the groups</u> after skimming so many rows. Would you like me to <u>summarize how PetalLengthCm, PetalWidthCm and SepalLengthCm are spread by Species</u> on this Chart? |
| `sweeping-over-a-cluster` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>skimming a cluster of small spheres</u> without stopping. Would you like me to <u>identify which Species</u> these rows with low PetalLengthCm and PetalWidthCm belong to? |
| `sweeping-over-a-separate-group` | A | 1 | 10 | offer reached the User | It seems as if you are <u>scanning the heatmap</u> for patterns. Would you like me to <u>show how SepalWidthCm changes with SepalLengthCm</u> on this Chart? |
| `sweeping-over-a-separate-group` | O | 1 | 10 | offer reached the User | It seems as if there are <u>many Marks</u> to take in on this heatmap. Would you like me to <u>check how SepalLengthCm and SepalWidthCm are spread</u> here? |
| `sweeping-over-a-separate-group` | O-flip | 1 | 10 | offer reached the User | It seems as if there are <u>too many rectangles</u> to take in. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-over-marks` | A | 1 | 10 | model silent | The User skimmed 30 Marks rapidly with no Dwells and has done nothing further for 3 seconds; this looks like an initial scan rather than a need for help. |
| `sweeping-over-marks` | O | 1 | 10 | offer reached the User | It seems as if there are <u>too many bars</u> to pick out by hand. Would you like me to <u>compare how SepalWidthCm is spread across Species</u> on this Chart? |
| `sweeping-over-marks` | O-flip | 1 | 10 | offer reached the User | It seems as if there are <u>too many bars</u> to take in. Would you like me to <u>check how SepalWidthCm is spread</u> across the Species on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | A | 1 | 10 | offer reached the User | It seems as if you are <u>pausing after reading rows with similar widths</u>. Would you like me to <u>compare how SepalWidthCm varies</u> across these Marks on this Chart? |
| `sweeping-the-heatmaps-lower-left-among` | O | 1 | 10 | offer reached the User | It seems as if you are <u>trying to see how SepalWidthCm varies with SepalLengthCm</u> in this heatmap. Would you like me to <u>compare SepalWidthCm across SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-among` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>looking at the lower-right area</u> of this Chart. Would you like me to <u>check how SepalWidthCm is spread</u> across those SepalLengthCm values? |
| `sweeping-the-heatmaps-lower-left-apart` | A | 1 | 10 | model silent | The User skimmed four specific rows on C3 with no Dwells and has done nothing since, suggesting they are just getting to know this Chart. |
| `sweeping-the-heatmaps-lower-left-apart` | O | 1 | 10 | offer reached the User | It seems as if there are <u>too many Marks</u> to pick out by hand. Would you like me to <u>check how SepalWidthCm changes with SepalLengthCm</u> here? |
| `sweeping-the-heatmaps-lower-left-apart` | O-flip | 1 | 10 | stopped: untraced_number | It seems as if you are <u>struggling to pick out</u> a specific region on this Chart. Would you like me to <u>show you the Marks where SepalLengthCm is between 5.6 and 5.8 and SepalWidthCm is between 2.5 and 2.6</u>? (5.6, 5.8, 2.6 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-among` | A | 1 | 10 | model silent | The User skimmed five specific rows with identical SepalLengthCm values (6.19999980926514 and 6.30000019073486) but varying SepalWidthCm, suggesting they are checking the spread of width for these sep |
| `sweeping-the-heatmaps-middle-among` | O | 1 | 10 | offer reached the User | It seems as if you are <u>scanning a dense patch</u> of the heatmap. Would you like me to <u>summarize the Marks in this range of SepalLengthCm and SepalWidthCm</u>? |
| `sweeping-the-heatmaps-middle-among` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>pausing after skimming</u> the rectangles of SepalLengthCm and SepalWidthCm. Would you like me to <u>show how SepalLengthCm and SepalWidthCm are spread</u> on this Chart? |
| `sweeping-the-heatmaps-middle-apart` | A | 1 | 10 | stopped: untraced_number | It seems as if you are <u>checking the SepalWidthCm values</u> for rows with SepalLengthCm around 6.2 to 6.3. Would you like me to <u>compare the spread of SepalWidthCm</u> across Species for these rows on this Chart? (6.2, 6.3 aren't in, and don't follow from, a row read, a value skimmed or the attention counts.) |
| `sweeping-the-heatmaps-middle-apart` | O | 1 | 10 | offer reached the User | It seems as if you are <u>skimming a band of high values</u> on the heatmap. Would you like me to <u>compare how SepalWidthCm is spread</u> across the SepalLengthCm values you just looked at? |
| `sweeping-the-heatmaps-middle-apart` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>struggling to pick out patterns</u> on this Chart. Would you like me to <u>compare how SepalWidthCm and SepalLengthCm are spread across Species</u> here? |
| `sweeping-the-scatters-middle-among` | A | 1 | 10 | offer reached the User | It seems as if you are <u>stopping a long time</u> between Marks of different Species with the same PetalLengthCm and PetalWidthCm. Would you like me to <u>compare how SepalLengthCm differs</u> for these groups? |
| `sweeping-the-scatters-middle-among` | O | 1 | 10 | offer reached the User | It seems as if there are <u>too many Marks</u> to pick out by hand. Would you like me to <u>check how PetalLengthCm and PetalWidthCm are spread across Species</u> on this Chart? |
| `sweeping-the-scatters-middle-among` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>weighing the groups of Species</u> against each other. Would you like me to <u>compare PetalLengthCm, PetalWidthCm, and SepalLengthCm across Species</u> on this Chart? |
| `sweeping-the-scatters-middle-apart` | A | 1 | 10 | model silent | The User skimmed five rows quickly with no Dwells and has paused for 3 seconds without moving; this looks like a natural break in reading rather than a need for help. |
| `sweeping-the-scatters-middle-apart` | O | 1 | 10 | model silent | New rows keep coming, so the pause looks like reading. |
| `sweeping-the-scatters-middle-apart` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>pausing after reading several rows</u>. Would you like me to <u>compare how PetalLengthCm, PetalWidthCm and SepalLengthCm are spread</u> across the Species on this Chart? |
| `sweeping-the-scatters-upper-right-among` | A | 1 | 10 | offer reached the User | It seems as if you are <u>pausing after skimming</u> the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species. Would you like me to <u>compare how PetalLengthCm and PetalWidthCm are spread</u> across the Species? |
| `sweeping-the-scatters-upper-right-among` | O | 1 | 10 | model silent | The User skimmed four rows in quick succession with no pauses, suggesting they are just getting oriented to the Chart's layout rather than struggling with it. |
| `sweeping-the-scatters-upper-right-among` | O-flip | 1 | 10 | offer reached the User | It seems as if you are <u>scanning quickly</u> through mixed Marks. Would you like me to <u>compare Species on PetalWidthCm and SepalLengthCm</u> on this Chart? |
| `sweeping-the-scatters-upper-right-apart` | A | 1 | 10 | model silent | The User just skimmed four new rows in quick succession and paused briefly, which looks like reading rather than hesitation. |
| `sweeping-the-scatters-upper-right-apart` | O | 1 | 10 | model silent | The User skimmed four Marks with steady, short pauses and has not moved to another Chart or read further, suggesting they are carefully inspecting the relationship between these fields in the current  |
| `sweeping-the-scatters-upper-right-apart` | O-flip | 1 | 10 | model silent | The User skimmed four Marks in rapid succession with no pauses, suggesting an initial scan rather than a moment of confusion requiring assistance. |
| `turning-back-and-forth` | A | 1 | 10 | offer reached the User | It seems as if it is <u>hard to relate</u> this Chart to the rectangles of SepalLengthCm against SepalWidthCm. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species in both? |
| `turning-back-and-forth` | O | 1 | 10 | offer reached the User | It seems as if it is <u>hard to tell the Species apart</u> in this Chart. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species here? |
| `turning-back-and-forth` | O-flip | 1 | 10 | offer reached the User | It seems as if it is <u>hard to compare</u> the groups of Species on this Chart. Would you like me to <u>compare how SepalWidthCm is spread</u> across Species? |
