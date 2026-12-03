# Proactive-VLM

An immersive analytics space where a user explores a tabular dataset through 3D charts, assisted by a proactive AI agent.

## Language

**Dataset**:
The tabular data loaded from a single CSV file that a Space is built from.
_Avoid_: File, table, data source

**User**:
The person in the headset who explores a Space.
_Avoid_: Participant, player, viewer

**Space**:
The immersive scene opened for exactly one Dataset, containing one Chart for each Spec written for that Dataset.
_Avoid_: Environment, scene, world, room

**Spec**:
A researcher-written description of one Chart: which fields of the Dataset it shows and how each one sets its Marks' position, size or colour.
_Avoid_: Config, template, chart definition

**Chart**:
A three-dimensional visual encoding of part of a Dataset placed in the Space.
_Avoid_: Graph, plot, visualization

**Mark**:
A single graphical element of a Chart that represents one row of the data the Chart draws, such as one bar or one point.
_Avoid_: Element, glyph, item

## Data

**Filter**:
Which rows of the Dataset stay visible, across every Chart in the Space at once: a range for a numeric field, or the categories left out of a categorical field. A Filter hides Marks; it never recombines rows.
_Avoid_: Query, selection, slice

**Identifier Field**:
A field of a Dataset, named by the researcher, that tells rows apart rather than describing them, such as Iris's `Id`.
_Avoid_: Key, ID column, primary key

**Analysis Goal**:
What a researcher tells the User to look for in a Dataset before its Space opens, and gives the agent in the same words. The User never declares or changes it.
_Avoid_: Objective, task, query, intent

## Attention

**Dwell**:
One continuous stretch in which the User's ray rests on one Mark long enough to read its tooltip.
_Avoid_: Hover (a hover too short to read is not a Dwell), fixation, gaze

**Chart Visit**:
One continuous stretch in which the User faces one Chart. Every Dwell happens within a Chart Visit.
_Avoid_: View, look

**Skim**:
A row the User's tooltip showed during a Chart Visit too briefly to be a Dwell, with the values it showed.
_Avoid_: Glance, short hover

**Attention History**:
Every Dwell and Chart Visit in a session so far, in time order.
_Avoid_: Provenance, interaction log

**Seen Rows**:
The rows the User has read in a tooltip during a Dwell, on any Chart. A row the ray only swept past is not a Seen Row.
_Avoid_: Visited rows, viewed data

## Agent

**Help-Needed Moment**:
A moment when the agent judges, from a long pause or repeated actions, that the User may need help.
_Avoid_: Trigger, Breakpoint, idle moment

**Observation**:
What the agent says, at a Help-Needed Moment and before it judges, the User did: which Marks on the faced Chart their tooltip showed, described together, as a group, by the range of values of the fields that place them, and how they moved among them and between Charts. Logged, never shown, and never a source a Card's numbers may trace to.
_Avoid_: Perception, description, Inferred Focus

**Pace Facts**:
What the agent works out, at a Help-Needed Moment, from the Dwells and Chart Visits the request holds, about how the User has read in the Chart Visit going on, or the latest one when none is: how many Dwells, on how many rows, and how many of those rows were new and how many read before, in an earlier Dwell the request holds; the typical and longest gap, a stretch with no Dwell going on, the typical Dwell, and how long since the last ended; how many times the User came back to the Chart without reading a new row; and a pace word, by a stated rule, the first of these that holds: Slowing, the last two gaps each long against those before; Slow, the typical gap longer than the typical Dwell; Steady, no gap long; Uneven; or none with too few Dwells to tell: fewer than three, or fewer than two gaps between them. With none read, they say so, and how long since the Chart Visit started, with the returns when the User has been on the Chart before, or since the User's last action with no Chart Visit. A few plain lines after the totals, given to both the Observation's call and the judgement's when a model setting turns them on. The same setting adds one rule saying what each pace word means, has each few-shot example quote its own, and pairs the hesitating and sweeping examples each with a silent partner on the same Chart that differs only in pace, keeping the turning and looking-over examples singly. Logged, never shown, and never a source a Card's numbers may trace to.
_Avoid_: Pace hint, reading speed, pace features

**Row Findings**:
Whether a Finding may be about rows the User read, a model setting fixed for the session, off by default: on, each step is given the moment's Attention History, and a Finding is either about the rows of the Dwells it cites, stating their values exactly as the User saw them, or about the whole Chart, citing none, with any number marked approximate; it is checked before it is answered, and the first check it fails ends the run unfinished. Off, a step is sent what it was before, and a Finding is about the whole Chart, unchecked. The Finding eval decides whether it is deployed.
_Avoid_: Row mode, row arm, cited Findings

**Examples setting**:
Which few-shot examples the agent's system message shows, a model setting fixed for the session: `current`, the examples as they were before it; `reworded`, the same tasks with each example's reading of the User, the words saying what the User seems to be doing, in another wording, picked by the Space's Dataset name; `attended`, offers about the Marks the User attended. A control can tell copied wording from the range of tasks. The offer eval also runs the Diagnostic examples settings.
_Avoid_: Prompt variant, example mode, few-shot arm

**Diagnostic examples setting**:
An examples setting that is `attended` with one change, to tell which part of it causes a loss: `attended-no-counts`, no count of rows or Marks on any example Card; `attended-no-steady-reread`, the re-reading example without its Steady silent partner; `attended-turning-contrast`, one more silent example of a User taking in a Chart just turned to. Only the offer eval runs them; the sidecar refuses them, as none is ever deployable.
_Avoid_: Ablation arm, diagnostic arm, variant

**Ablation reading**:
The offer eval's reading of each Diagnostic examples setting against `current` and `attended` in the same run. Its gap is the loss `attended` showed against `current` on what the setting targets; recovered is the share of that gap the setting closes. A cause is confirmed if its setting recovers at least half the gap without moving the offer rate elsewhere by more than 5 points, and `attended-no-counts` without offering more than 5 points less on `offer` cases, counting the offers stopped; there's no reading when the gap is under 3 offers or a setting wasn't measured. It switches nothing.
_Avoid_: Ablation verdict, ablation result

**Inferred Intent**:
The analytical task the agent guesses, at a Help-Needed Moment, that the User is after, on named fields, such as comparing groups on a field. An Offer Card proposes it, and may say it tentatively, as in "It seems as if you are comparing...". It is the agent's guess from what the User did, never the Analysis Goal, though the goal informs it.
_Avoid_: Goal, intention, plan

**Inferred Focus**:
Which Marks on the faced Chart the agent says, at a Help-Needed Moment, the User's tooltip showed, named by the values of the fields that place them. The offer eval scores it against a Reference Region.
_Avoid_: Region, attended area, Reference Region

**Card**:
Anything the agent shows the User in the Space without being asked.
_Avoid_: Chime-in, notification, hint, suggestion

**Offer Card**:
A Card proposing what the agent could explore next, which it acts on only if the User accepts.
_Avoid_: Directing Card, prompt, tip

**Finding**:
What the agent says, once the User accepts its offer, about the Chart the offer showed above. It is either what the whole Chart appears to show, read from its views, or what the rows it names show, from the values the User saw in their tooltips. Worded as tentative. It may be wrong.
_Avoid_: View claim, insight, fact

**Chart Projection**:
A flat view of one Chart, rendered straight along one of its own axes (front, side or top), that the agent sees and the User does not.
_Avoid_: Snapshot, screenshot, ortho view

**View Capture**:
An image of what the User sees, taken at the start of each Chart Visit, at each Dwell and at each Help-Needed Moment.
_Avoid_: Screenshot, snapshot, frame

**Image set**:
Which images the agent sends the model with the Attention History, as text, at a Help-Needed Moment, and which of its calls see them. Six, named A to F, show their images to both calls: none; the View Capture; the faced Chart's Chart Projections; both, as the Space sends by default; and both with the front Chart Projection of each other Chart visited, then with the View Capture of its latest Chart Visit too. An Observation-only image set shows its images to the Observation alone. The offer eval runs each under an arm and compares the arms.
_Avoid_: Condition (which names a study condition), image mode, variant

**Arm**:
What the offer eval runs a case under: an image set, plus how the eval prepares the session folder and the posted request before the moment is posted. Most arms take the case as it is and are named after their image set. D-noise runs image set D with each image it shows replaced by a uniform grey one of the same size; H runs image set H with the Attention Picture drawn and added to the request; H0 runs image set H with the plain front Chart Projection in its place, labelled as that, so H0 and H differ in the highlight and its label. D-noise and H0 are arms, not image sets: the sidecar never draws or replaces an image, so it can't run them. The offer eval compares each arm with A.
_Avoid_: Condition (which names a study condition), image set (for D-noise and H0), variant

**Oracle arm**:
O or O-flip: an arm that runs image set A, text only, with the case's Mark structure, as the case writer recorded it, added to the posted request, so the model is shown the Structure Fact. O adds the true Mark structure; O-flip adds its opposite, to tell whether the model follows what the fact says or only reacts to there being a sentence. A case with no Mark structure gets nothing added, so runs as under A. They're arms, not image sets: the eval writes the fact into the request, and the sidecar never decides a structure. They're the one deliberate exception to nothing of a case but its request reaching the model.
_Avoid_: Oracle image set, structure arm, hint arm

**Observation-only image set**:
An image set whose images only the Observation's call sees. The judgement's call is sent what image set A sends, the text alone, with the Observation, so it differs from A only by what the images let the Observation say. D-obs shows D's images this way; set against D and A, it tells whether images hurt the judgement rather than the seeing. H shows the Attention Picture this way.
_Avoid_: Observation arm, vision-only image set

**Attention Picture**:
The faced Chart's front Chart Projection with the Marks of exactly the rows the User's tooltip showed on that Chart in the current Chart Visit, its Skims and Dwells, drawn in red, and every other Mark as drawn. It shows where the attended Marks stand among the rest of the Chart, which the text can't. Image set H shows it to the Observation alone. The arm H0 shows the plain front Chart Projection in its place, labelled as that, not as an Attention Picture. Only the offer eval draws it, from a case's Marks and the rows its request names; the Space never sends one.
_Avoid_: Highlight image, heatmap, reference picture (the researcher's picture of a Reference Region)

**Reference Region**:
The area of a Chart that an eval case's behaviour is about, found offline by a fixed rule from where its Marks stand. The agent never sees it.
_Avoid_: Ground truth, cluster, answer

**Minimal pair**:
Two offer eval cases whose requests are the same text, but for their image files, on Charts that differ only in where the Marks the User didn't read stand: in one, the Marks the User's sweep went over stand apart from the rest; in the other, the rest stand around them. Which, its expected structure, is decided offline by a fixed rule from where its Marks stand, before any run, and the agent never sees it. A text-only agent gets the same input for both members, so it can be right on at most one.
_Avoid_: Twin cases, contrast pair, A/B case

**Structure match**:
The share of a minimal pair's samples whose Observation says correctly whether the Marks the User's sweep went over stand apart from the rest of the Chart's Marks or among them, its member's expected structure. A keyword check reads it, and a text that says both, or neither, fails. It's the offer eval's main measure of whether an image shows the model what the text can't. The same check on `focus` is reported beside it, to show whether what the Observation saw carries into the judgement.
_Avoid_: Layout match, position match, structure accuracy

**Mark structure**:
Whether the Marks the User's tooltip showed on the faced Chart in the current Chart Visit are set apart from the Chart's other Marks, with empty space on every side between them (`apart`), or mixed in among them, with other Marks right beside them (`among`). A moment's request may carry it, optionally; the Space never sends it, and only the offer eval puts it there, to give the agent the true fact, or its opposite, as an oracle.
_Avoid_: Layout, clustering, expected structure (a minimal pair member's label, which the agent never sees)

**Structure Fact**:
The one fixed sentence, with no numbers, that states a request's Mark structure to the model, at the end of the Attention History's text, so both the Observation's call and the judgement's see it. It's worded as the Observation's structure question words its two choices. A request without a Mark structure shows none, and its prompt is as before.
_Avoid_: Structure hint, structure label, oracle line

**Structure-aware offer rate**:
The share of a minimal pair member's samples whose offer reached the User and whose Card text or intent proposes a task that depends on the member's true structure, by a rubric fixed before any run: for Marks standing apart, a task that treats them as their own group, comparing them with the rest of the Chart or asking what sets them apart; for Marks standing among the rest, one that tells them apart from the Marks mixed in beside them, or compares them with their neighbours. A task comparing the swept Marks only among themselves, however they're split, fits neither. Each sample is `right`, `wrong` (it fits the opposite structure) or `none`, and a sample with no offer that reached the User counts as `none`, so an agent can't raise the rate by offering less. Unlike structure match, it rewards an offer that uses the structure, not one that only repeats it. Graded labels read it, beside a keyword check; the rate among the offers that reached the User, and `wrong`'s share, are reported beside it.
_Avoid_: Structure offer match, structure-aware rate of offers, offer structure accuracy

**Accepted offer rate**:
Of an agent's samples on the offer eval's `offer` cases, the share whose offer reached the User and that a grader, blind to arm, judged the User would accept, by a rubric fixed before any grading. A sample with no offer counts in the denominator, so a template offer, or offering less, can't raise it; an offer with no grade is left out and counted. It's reported beside the verdicts, not in them.
_Avoid_: Acceptance rate, offer quality score, hit rate (the offer rate on `offer` cases)

**Finding eval**:
The offer eval's replay of offers a grader judged the User would accept: each is run to its Finding, and each Finding is graded blind on whether it answers the offer and whether it is true of the Dataset. The grader may check the Dataset itself, unlike the agent. It judges a change to how the agent works on an accepted offer.
_Avoid_: Step eval, Finding accuracy, insight eval

**Claude grader**:
A Claude Code session that grades the offer eval's offers offline, after a run, against a rubric fixed before any run, and writes each grade as a line of a label file, beside the run's samples or, for a Calibration sheet, beside the sheet, naming itself as the grader. The eval reads the label files alone and never calls a model to grade. A person can grade the same way; a grade from before graders were named reads as `hand`. Its grades aren't yet validated against human raters.
_Avoid_: Judge model, grading API, Laya (the local classifier it replaced)

**Calibration sheet**:
A fixed draw of offers, each with its Card text and intent and nothing of its arm, setting or earlier grades, that every grader grades on the same rubric, so their grades can be compared row by row. Drawn once and never redrawn.
_Avoid_: Quality sheet (one run's blind sheet), test set, gold set

**Agent grader**:
A fresh agent session that grades the Calibration sheet in place of a person, seeing only its rows and the rubric, and joins its grades under its own grader name. The Claude grader's passes are held against it. It is not the proactive agent.
_Avoid_: Human rater, judge model, Agent (the proactive agent)
