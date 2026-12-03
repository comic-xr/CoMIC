# Finding eval: does #217's prompt rule hurt row Findings?

#217 adds a row Finding rule ("name rows by their row number or values, never by an id from the Attention History")
and the live check `records_named_as_seen`. Two demo takes failed on Findings that cited the wrong Dwells, which raised
the question of whether keeping ids out of the label makes the model pair rows with ids less reliably.

## How it was run

The Finding eval's replays (`measure_findings`), row Findings on only, as the off setting is the same in both:
the 190 accepted offers of `Recordings/offer-eval-arms-attended/`, 3 runs each, 570 runs per version, against
Qwen/Qwen3.5-9B on vLLM, both versions at once at 4 in flight each, so drift falls on both alike. `master/` is the
agent at 117a52d, `pr/` the agent at #217's branch (PR #223). `finding_on_only.py` ran each; `compare_217.py`
wrote `comparison.txt`. Findings aren't graded on `answers_offer` or `correct`.

## Result

| Row Findings on, 570 runs each | master | #217 |
|---|---|---|
| Unfinished | 141 (24.7%) | 140 (24.6%) |
| `unknown_cited_id` | 48 | 45 |
| `untraced_number` | 41 | 42 |
| `finish_reason_not_stop` | 29 | 21 |
| `names_spec_or_tag` | 23 | 12 |
| `names_record_id` (new) | n/a | 20 |
| Findings given naming a record id | 141 of 429 (33%) | 0 of 430 |

Paired over the 190 offers, #217 leaves 0.2 points fewer runs unfinished; by case, 1.6 points fewer, exact sign-flip
p = 0.52 over 10 cases. The failures that catch a wrong citation (`unknown_cited_id`, `untraced_number`) stay level,
89 against 87, so the rule doesn't hurt how the model cites. 11 of #217's Findings are about the whole Chart, against
none under master.
