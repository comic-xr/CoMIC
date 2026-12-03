# The agent sends images and the Pace Facts, though #126's rule chose text only

**Amended ([#200](https://github.com/OpenCIVAN/Proactive-VLM/issues/200)):** the sidecar that `docker compose up` starts now runs on image set C, the faced Chart's front and side Chart Projections, with the `attended` examples (`--examples attended`). It keeps the Pace Facts (`--give-pace-facts`) and the Observation's question on where the attended Marks stand (`--observe-structure`). See "Amended: image set C with the attended examples" below. The sections between record the original decision, D with the `current` examples.

**Amended ([#213](https://github.com/OpenCIVAN/Proactive-VLM/issues/213)):** the sidecar's own defaults now hold the best method, and compose passes no method flags. See "Amended: the sidecar's defaults hold the best method" at the end.

The sidecar that `docker compose up` starts, which the Space, the live tests and the demo video use, ran on image set D, the View Capture and the faced Chart's front and side, with the Pace Facts (`--give-pace-facts`) and the Observation's question on where the attended Marks stand (`--observe-structure`). That is the agent the offer eval measured. The sidecar's own defaults stay as they were: image set D, the `current` examples, neither flag.

## It goes against #126's verdict

[#126](https://github.com/OpenCIVAN/Proactive-VLM/issues/126)'s rule, fixed in code before its run, let an image arm replace text only, A, only if it beat A on structure match on the minimal pairs and stayed within 5 points of A's cluster focus match. No arm passed, and the verdict was A: the agent would send no images. D's cluster focus match was 6/20 (30%) against A's 9/20 (45%). The sidecar's default was left at D all the same, and nothing recorded why. This ADR records it.

## Why D with the Pace Facts

The Pace Facts passed [#154](https://github.com/OpenCIVAN/Proactive-VLM/issues/154)'s rule under both A and D in both 160-sample-per-case runs of [#160](https://github.com/OpenCIVAN/Proactive-VLM/issues/160) (`Recordings/offer-eval-pace-facts-160` and `-c45166d`): offers on held-out `silent` cases fell by 26 to 32 points, and offers on `offer` cases moved by no more than 4.2. Of the two arms with them, D + Pace Facts against A + Pace Facts:

| | D + Pace Facts | A + Pace Facts |
|---|---|---|
| Offer reached the User, `offer` cases | 196/240 (82%), 202/240 (84%) | 176/240 (73%), 179/240 (75%) |
| Offer reached the User, `silent` cases | 63/210 (30%), 73/210 (35%) | 89/210 (42%), 76/210 (36%) |
| Of its offers on `offer` cases, would be accepted (first run) | 115/196 (59%) | 107/176 (61%) |
| Accepted offers on `offer` cases, of all its offers (first run) | 115/259 (44%) | 107/265 (40%) |

The quality grades are the first run's, graded blind to arm by `claude-opus-5-5` (`quality-labels.jsonl` there), and grading by an LLM judge isn't yet validated against human raters. D + Pace Facts reaches about 9 points more `offer` cases in both runs, with no more offers on `silent` ones, and its offers are as good. The two arms were never compared with each other by a test: each report holds every arm against A. That the gap holds in two runs is the evidence.

## What it costs

- **The swept group.** D + Pace Facts names the group of Marks the User swept over less often: cluster focus match 10/60 (17%) against 17/60 (28%), and 12/60 (20%) against 31/60 (52%). Under every arm, few offers on the cluster cases are about the swept group (2 of 127 in the first run's grades). This is the measure #126's guardrail protects, and the decision gives it up for reaching more `offer` cases.
- **Tokens.** About 2,800 more prompt tokens per moment: a median of 11,402 against 8,569.

## Considered Options

- **A + Pace Facts**, #126's choice with the Pace Facts added: rejected, as it reaches about 9 points fewer `offer` cases in both runs.
- **D alone**, the agent before this: rejected, as it offered on 139/210 (66%) and 133/210 (63%) of `silent` cases.

## Consequences

- Demo takes and live tests run with the Pace Facts, which hold the model back more often, so a beat may get no Card more often than before.
- `session.json` and each `triggers.jsonl` line record `image_set`, `give_pace_facts` and `observe_structure`, so a session shows which agent it ran.
- Reconsider if a later run loses the gap on `offer` cases, or if offers about the attended Marks become what the study needs most.

## Amended: image set C with the attended examples

The `attended` examples make the agent's offers about what the User attended, not whole-Chart templates. On D + Pace Facts, `current`'s accepted offer rate on `offer` cases was 1/300 and 2/300, against `attended`'s 187/300 and 191/300, in [#191](https://github.com/OpenCIVAN/Proactive-VLM/issues/191) and [#198](https://github.com/OpenCIVAN/Proactive-VLM/issues/198). `attended` failed #176's guardrails, as it shows offers about 20 points less often on `offer` cases. That guardrail counted template offers as successes, and the researcher chose offer quality over it for the demo video.

[#200](https://github.com/OpenCIVAN/Proactive-VLM/issues/200) then ran A–F, each with the Pace Facts and `attended`. That was 3 × 10 samples on the 17 existing cases, at concurrency 8 (`Recordings/offer-eval-arms-attended/`). Every offer that reached the User was graded blind by one `claude-opus-5-5` session, and grading by an LLM judge isn't yet validated against human raters. The measure, fixed before any sample was read, was the share of offers shown on `offer` cases that the User would accept.

| | A | B | C | D | E | F |
|---|---|---|---|---|---|---|
| Would accept, of offers shown on `offer` cases | 91.0% | 89.1% | **92.7%** | 86.7% | 85.6% | 87.6% |
| Offer reached the User, `silent` cases | 24% | 34% | 30% | 39% | 42% | 43% |
| Median prompt tokens per moment | 9,916 | 11,076 | 11,648 | 12,810 | 12,938 | 12,932 |

**What the rule picked:** within the rule's 5-point tie band, A, B and C were tied, and its tie-break, fewest images, picked A.

**What the researcher chose instead: C.** The researcher made this choice after seeing the results, as C's offers scored highest. C is also the only arm clearly ahead of D, with a case-level p of 0.039 over 10 cases. Its lead over A, 1.7 points, is not a measurable difference (p = 0.578).

Against D, C costs nothing measured:
- its offers are better;
- it offers less at `silent` moments;
- it needs about 1,200 fewer prompt tokens.

Against A, C:
- offers more at `silent` moments, 30% against 24%;
- needs about 1,700 more prompt tokens per moment.

Reconsider if a later run with more graders or more cases separates C from A, or if `attended-2` ([#199](https://github.com/OpenCIVAN/Proactive-VLM/issues/199)) is judged on another arm.

## Amended: the sidecar's defaults hold the best method

Until [#213](https://github.com/OpenCIVAN/Proactive-VLM/issues/213) the best method lived in two places that disagreed: compose's flags ran C, `attended`, the Pace Facts and the structure question, and the sidecar's own defaults still ran D, `current` and neither. A hand-started sidecar ran the old agent.

The sidecar's defaults (`ModelSettings` in `agent/sidecar/model.py`, which the command line's defaults read) are now the best method: image set C, the `attended` examples, the Pace Facts on, the Observation and its structure question on, and row Findings on (ADR 0009, "Amended: row Findings", its verdict and the researcher's override below). Compose's sidecar command passes no method flags. So `docker compose up`, a hand-started sidecar and the demo test run the same agent.

- **Where the next change goes:** a change to the best method is made in `ModelSettings`'s defaults alone, with the sidecar's test of its defaults (`BEST_METHOD` in `test_serve.py`), which writes the method out so a drift between the defaults and this ADR fails.
- **Every flag stays.** Each part can still be turned off or on: `--image-set`, `--examples`, `--no-observation`, and `--give-pace-facts`, `--observe-structure` and `--row-findings`, each with its `--no-` form.
- **No eval follows the defaults.** The offer eval and the pointing eval set every method setting they measure ([#207](https://github.com/OpenCIVAN/Proactive-VLM/issues/207)), so moving the defaults changes no measure.
- **Row Findings are on by default.** #213 turned them on before the Finding eval ([#211](https://github.com/OpenCIVAN/Proactive-VLM/issues/211)) judged them; its rule failed them ([#214](https://github.com/OpenCIVAN/Proactive-VLM/issues/214), ADR 0009) and the default flipped off, then the researcher turned it back on (ADR 0009, "The researcher overrides the verdict").
