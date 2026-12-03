"""The offer eval's `report.html`, beside `report.md`: a page standing alone, everything the model wrote escaped, with
#141's decision rule on the Structure Fact, with the rubric and what each verdict leads to, and its verdict, with each
comparison it made and its case-level p, #126's decision rule against A and its verdict, the diagnosis of what D-obs
and D-noise show, #107's decision rule between image sets and its verdict, where each image set stands, #154's decision
rule on the Pace Facts and its verdict, the cluster cases' confounds with A against D on them, each arm against A on
them, with the carry rate, template-like foci and case-level p, each arm's structure match and structure-aware offer
rate, with its rubric, on the minimal pairs, the concurrency the samples were taken at with each arm's median model
latency and model calls that timed out, a section per minimal pair, its members side by side, and a section per case,
with its behaviour, label, reference picture where it has one, and a row per arm. It's drawn from the samples, as
`report.md` is, with the measures offer_eval.py reports, from the cases, for their behaviour and pictures, and from
the graded labels of the pairs' offers, if any, which #141's rule reads."""

import re
from html import escape
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from .decision_rule import (DIAGNOSIS_NOTE, RULE, RULE_AGAINST_A, RULE_AGAINST_A_NOTE, RULE_FACT, RULE_FACT_NOTE,
                            RULE_NOTE, RULE_PACE, RULE_PACE_NOTE, Measures, Verdict, decide, in_points, judged, rate)
from .intent_match import CLUSTER_RULES, structure_said
from .offer_eval import (AGAINST_A, AGAINST_A_HEADINGS, CLUSTER_MEASURES, CONFOUNDS, CONFOUNDS_HEADINGS,
                         DIAGNOSIS_HEADINGS, FACT_GIVEN, GUARDRAIL_HEADINGS, GUARDRAILS_AGAINST_A, LABELS, NO_PAIR,
                         STRUCTURE_HEADINGS, STRUCTURE_MATCH, Case, PairMember, Sample, a_against_d, a_against_d_said,
                         against_a, arm_shown, by_arm, column_name_match, concurrency_said, diagnosis_rows,
                         extra_images_said, fact_given, facts_given, grouped, guardrails_against_a, latency_heading,
                         measures_against_a, measures_by_arm, median_model_latency, member_cells, model_said,
                         model_timeouts,
                         observation, observation_said, of_member, of_minimal_pairs, offers_reached,
                         outcome, pair_members, readings_said, share, structure_against_a, structure_match,
                         structure_match_said, verdict_against_a_said, verdict_said)
from .offer_eval import COMPARISONS_HEADINGS, LEADS_TO_SAID, comparison_rows, fact_reading, fact_verdict_said
from .offer_eval import PACE_HEADINGS, pace_rows, pace_verdict_said, tokens_uncounted, without_pace_facts
from .offer_eval import RULE_EXAMPLES, RULE_EXAMPLES_NOTE, examples_verdict_said
from .offer_eval import OFFERING, OFFERING_HEADINGS, offering_rows
from .offer_eval import (KEYWORD_CHECK_SAID, NO_GRADES, NO_PAIR_OFFERED, RUBRIC_SAID, STRUCTURE_AWARE,
                         STRUCTURE_AWARE_HEADINGS, OfferStructureLabel, counted_labels, graders_said, graded_labelled,
                         offer_reached, offer_structure_keyword, structure_aware, structure_aware_rows, ungraded_said)
from .offer_eval import (ACCEPTED_HEADINGS, NO_QUALITY_GRADES, QUALITY, QUALITY_HEADINGS, QUALITY_RUBRIC_SAID,
                         QualityLabel, accepted_rows, quality_rows, quality_said)
from .offer_eval import (ADR_0010, ADR_0010_HEADINGS, ADR_0010_REASONS, CASE_GROUPS, NO_GROUP_SAMPLES,
                         SETTINGS_HEADINGS, SETTINGS_MEASURED, adr_0010_reading, setting_rows)
from .offer_eval import OFFER_CASES, OFFER_CASES_HEADINGS, offer_case_rows
from .offer_eval import RULE_ABLATIONS, RULE_ABLATIONS_NOTE, ablation_readings_said
from .offer_eval import FINDING_HEADINGS, RULE_FINDINGS, RULE_FINDINGS_NOTE
from .reference_pictures import PICTURES

# How many of an arm's samples of a case report.html shows, with what the model said and inferred: the first.
SHOWN_SAMPLES = 3

PICTURE_CAPTION = ("Its Reference Region, setosa's Marks, bright on the front Chart Projection, the rest faded: for "
                   "the researcher only, never sent to the model.")
# A minimal pair's member's reference picture (#132).
PAIR_PICTURE_CAPTION = ("The Marks its sweep went over bright on the front Chart Projection, the rest faded; its "
                        "expected structure, of the minimal pair `{pair}`, is `{structure}`: for the researcher only, "
                        "never sent to the model.")

PAGE_STYLE = """
:root { --text: #1f2328; --muted: #59636e; --page: #ffffff; --rule: #d1d9e0; --code: #f3f4f6; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { --text: #e6edf3; --muted: #9198a1; --page: #0d1117; --rule: #3d444d;
                                    --code: #1f242c; }
}
:root[data-theme="dark"] { --text: #e6edf3; --muted: #9198a1; --page: #0d1117; --rule: #3d444d; --code: #1f242c; }
body { margin: 0; background: var(--page); color: var(--text); font: 15px/1.5 system-ui, sans-serif; }
main { max-width: 72rem; margin: 0 auto; padding: 1rem 16px 3rem; }
section { border-top: 1px solid var(--rule); padding-top: 0.5rem; margin-top: 1.5rem; }
table { border-collapse: collapse; display: block; overflow-x: auto; margin: 0.75rem 0; }
th, td { border: 1px solid var(--rule); padding: 0.3rem 0.5rem; text-align: left; vertical-align: top; }
td ul { margin: 0; padding-left: 1.1rem; min-width: 24rem; }
code { background: var(--code); padding: 0 0.2rem; border-radius: 3px; }
figure { margin: 0.75rem 0; }
figure img { max-width: 100%; max-height: 32rem; border: 1px solid var(--rule); }
figcaption, footer { color: var(--muted); }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 1rem; }
"""


def inline(text: str) -> str:
    """Report text, Markdown with names in backticks, as HTML: escaped, with each name as code."""
    return re.sub(r"`([^`]*)`", r"<code>\1</code>", escape(text))


def html_table(headings: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    """A table of HTML cells, its headings in report text."""
    return (["<table>", "<tr>" + "".join("<th>" + inline(heading) + "</th>" for heading in headings) + "</tr>"] +
            ["<tr>" + "".join("<td>" + c + "</td>" for c in row) + "</tr>" for row in rows] + ["</table>"])


def html_paragraphs(paragraphs: Sequence[str]) -> List[str]:
    """Report paragraphs as HTML: one whose every line is a "- " item as a list, any other as a paragraph."""
    lines = []
    for paragraph in paragraphs:
        items = paragraph.split("\n")
        if all(item.startswith("- ") for item in items):
            lines += ["<ul>"] + ["<li>" + inline(item[2:]) + "</li>" for item in items] + ["</ul>"]
        else:
            lines.append("<p>" + inline(paragraph) + "</p>")
    return lines


def standing_in(image_set: str, decided: Verdict, measured: Dict[str, Measures]) -> str:
    """Where an arm, `image_set`, stands under the decision rule, in words; an arm it doesn't judge, as none."""
    if not judged(image_set):
        return "not judged"
    if image_set == decided.winner:
        return "wins"
    if image_set in decided.ruled_out:
        return "ruled out"
    if not measured[image_set].main.samples:
        return "no cluster case measured"
    if image_set in decided.tied:
        return "tied, but sends more images"
    if decided.winner is None:
        return "no verdict"
    best = max(rate(measured[name].main) for name in decided.tied)
    return in_points(best - rate(measured[image_set].main)) + " behind the best"


def verdict_html(samples: Sequence[Sample]) -> List[str]:
    """The verdict, which image sets were ruled out, where each arm stands, the arms the rule doesn't judge among
    them, and whether E and F earn their extra images."""
    measured, arms = measures_by_arm(samples), by_arm(samples)
    decided = decide(measured)
    standings = html_table(
        ["Arm", "Images", "Cluster focus match"] + ["Offer reached the User, `" + label + "`" for label in LABELS] +
        ["Standing"],
        [[escape(arm), escape(arm_shown(arm, arms[arm])), share(of_arm.main), share(of_arm.offer),
          share(of_arm.silent), standing_in(arm, decided, measured)] for arm, of_arm in measured.items()])
    return (['<section id="verdict">', "<h2>The verdict between image sets</h2>"] +
            html_paragraphs(verdict_said(measured)) + standings + html_paragraphs(extra_images_said(samples)) +
            ["</section>"])


def rule_html(section: str, heading: str, steps: Sequence[str], note: str) -> List[str]:
    """A decision rule's section: its steps, numbered, then its note."""
    return (['<section id="' + section + '">', "<h2>" + inline(heading) + "</h2>", "<ol>"] +
            ["<li>" + inline(step) + "</li>" for step in steps] + ["</ol>", "<p>" + inline(note) + "</p>",
                                                                   "</section>"])


def fact_rule_html(samples: Sequence[Sample], labels: Optional[Sequence[OfferStructureLabel]]) -> List[str]:
    """#141's decision rule on the Structure Fact, with the rubric and what each verdict leads to, and its verdict,
    given `labels`, the graded labels of the pairs' offers, if any, with each comparison it made beside the
    case-level p of the difference."""
    reading = fact_reading(samples, labels)
    rows = comparison_rows(reading)
    return (['<section id="rule-fact">', "<h2>The decision rule on the Structure Fact (#141)</h2>", "<ol>"] +
            ["<li>" + inline(step) + "</li>" for step in RULE_FACT] + ["</ol>"] +
            html_paragraphs(RUBRIC_SAID + LEADS_TO_SAID + [RULE_FACT_NOTE]) + ["</section>"] +
            ['<section id="verdict-fact">', "<h2>The verdict on the Structure Fact</h2>"] +
            html_paragraphs(fact_verdict_said(reading)) +
            (html_table(COMPARISONS_HEADINGS, [[inline(c) for c in row] for row in rows]) if rows else []) +
            ["</section>"])


def against_a_rule_html(samples: Sequence[Sample]) -> List[str]:
    """#126's decision rule against A, its verdict, with each arm's guardrails beside how far each is from A's and the
    case-level p, and the diagnosis, deciding nothing, with A, D, D-obs and D-noise's cluster focus match against
    A."""
    rows = [[inline(c) for c in row] for row in diagnosis_rows(samples)]
    arms = by_arm(samples)
    guardrails = [[escape(arm), escape(arm_shown(arm, arms[arm]))] + [inline(c) for c in cells]
                  for arm, cells in guardrails_against_a(samples).items()]
    return (rule_html("rule-against-a", "The decision rule against A (#126)", RULE_AGAINST_A, RULE_AGAINST_A_NOTE) +
            ['<section id="verdict-against-a">', "<h2>The verdict against A</h2>"] +
            html_paragraphs(verdict_against_a_said(measures_against_a(samples))) +
            ["<p>" + inline(GUARDRAILS_AGAINST_A) + "</p>"] +
            html_table(["Arm", "Images"] + GUARDRAIL_HEADINGS, guardrails) + ["</section>"] +
            ['<section id="diagnosis">', "<h2>The diagnosis</h2>", "<p>" + inline(DIAGNOSIS_NOTE) + "</p>"] +
            (html_table(DIAGNOSIS_HEADINGS, rows) if rows else []) + html_paragraphs([readings_said(samples)]) +
            ["</section>"])


def pace_html(samples: Sequence[Sample]) -> List[str]:
    """#154's decision rule on the Pace Facts, its verdict, and per arm, its Pace Facts on and off apart, the offer
    rates it reads."""
    return (rule_html("rule-pace", "The decision rule on the Pace Facts (#154)", RULE_PACE, RULE_PACE_NOTE) +
            ['<section id="verdict-pace">', "<h2>The verdict on the Pace Facts</h2>"] +
            html_paragraphs(pace_verdict_said(samples)) +
            html_table(PACE_HEADINGS, [[escape(c) for c in row] for row in pace_rows(samples)]) +
            html_paragraphs(tokens_uncounted(samples)) + ["</section>"])


def examples_html(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> List[str]:
    """#176's decision rule on the examples settings and its verdict, reading the quality grades `labels`."""
    return (rule_html("rule-examples", "The decision rule on the examples settings (#176)", RULE_EXAMPLES,
                      RULE_EXAMPLES_NOTE) +
            ['<section id="verdict-examples">', "<h2>The verdict on the examples settings</h2>"] +
            html_paragraphs(examples_verdict_said(samples, labels)) + ["</section>"])


def confounds_html(samples: Sequence[Sample]) -> List[str]:
    """The cluster cases' confounds, and A against D on them, per cluster case and both together."""
    return (['<section id="confounds">', "<h2>The cluster cases' confounds</h2>", "<p>" + inline(CONFOUNDS) + "</p>"] +
            html_table(CONFOUNDS_HEADINGS, [[inline(c) for c in row] for row in a_against_d(samples)]) +
            ["<p>" + inline(a_against_d_said(samples)) + "</p>", "</section>"])


def against_a_html(samples: Sequence[Sample]) -> List[str]:
    """Each arm against A on the cluster cases: cluster focus match, cluster Observation match, the carry rate and
    template-like foci, each with how far it is from A's and the case-level p of the difference."""
    return (['<section id="against-a">', "<h2>Each arm against A</h2>", "<p>" + inline(AGAINST_A) + "</p>"] +
            html_table(AGAINST_A_HEADINGS, [[inline(c) for c in row] for row in against_a(samples)]) + ["</section>"])


def offering_html(samples: Sequence[Sample]) -> List[str]:
    """Each arm's offering, beside the always-offer and never-offer baselines, as report.md gives it."""
    return (['<section id="offering">', "<h2>Each arm's offering</h2>", "<p>" + inline(OFFERING) + "</p>"] +
            html_table(OFFERING_HEADINGS, [[inline(c) for c in row] for row in offering_rows(samples)]) +
            ["</section>"])


def structure_html(samples: Sequence[Sample]) -> List[str]:
    """Structure match on the minimal pairs, per arm against A, on the Observation and on `focus`, and per member; or
    that no pair was measured."""
    lines = ['<section id="structure-match">', "<h2>Structure match on the minimal pairs</h2>"]
    if not of_minimal_pairs(samples):
        return lines + ["<p>" + inline(NO_PAIR) + "</p>", "</section>"]
    headings, members = member_cells(samples)
    return (lines + ["<p>" + inline(STRUCTURE_MATCH) + "</p>"] +
            html_table(STRUCTURE_HEADINGS, [[inline(c) for c in row] for row in structure_against_a(samples)]) +
            html_table(headings, [[inline(c) for c in row] for row in members]) + ["</section>"])


def latency_html(samples: Sequence[Sample]) -> List[str]:
    """How many samples were in flight at once, and per arm its median model latency, labelled as measured at that
    concurrency, and the model calls that timed out."""
    rows = [[escape(arm), escape(arm_shown(arm, of_arm)), str(len(of_arm)), escape(median_model_latency(of_arm)),
             escape(share(model_timeouts(of_arm)))] for arm, of_arm in by_arm(samples).items()]
    return (['<section id="latency">', "<h2>Concurrency and latency</h2>",
             "<p>" + inline(concurrency_said(samples)) + "</p>"] +
            html_table(["Arm", "Images", "Samples", latency_heading(samples), "Model calls timed out"], rows) +
            ["</section>"])


def structure_aware_html(samples: Sequence[Sample], labels: Optional[Sequence[OfferStructureLabel]]) -> List[str]:
    """The structure-aware offer rate on the minimal pairs, as report.md gives it: what it is and the rubric, and per
    arm the rate, the rate among offers that reached the User and `wrong`'s share, by `labels`, the graded labels, or
    that there are none yet, and by the keyword check; or that no pair was measured."""
    lines = ['<section id="structure-aware">', "<h2>The structure-aware offer rate on the minimal pairs</h2>"]
    if not of_minimal_pairs(samples):
        return lines + ["<p>" + inline(NO_PAIR_OFFERED) + "</p>", "</section>"]

    def rates(read: Optional[Callable[[Sample], Optional[str]]] = None) -> List[str]:
        rows = structure_aware_rows(samples) if read is None else structure_aware_rows(samples, read)
        return html_table(STRUCTURE_AWARE_HEADINGS, [[inline(c) for c in row] for row in rows])

    lines += html_paragraphs([STRUCTURE_AWARE] + RUBRIC_SAID)
    if labels is None:
        lines += html_paragraphs([NO_GRADES])
    else:
        lines += (html_paragraphs([ungraded_said(samples, labels)]) + rates(graded_labelled(samples, labels)) +
                  html_paragraphs([graders_said(counted_labels(samples, labels))]))
    return lines + html_paragraphs([KEYWORD_CHECK_SAID]) + rates() + ["</section>"]


def quality_html(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> List[str]:
    """Offer quality, as report.md gives it: what it is and the rubric, then per arm and label the share of `yes` to
    each question and per arm its accepted offer rate, by `labels`, with who graded them; or that there are none."""
    lines = (['<section id="quality">', "<h2>Offer quality</h2>"] + html_paragraphs([QUALITY, QUALITY_RUBRIC_SAID]))
    if labels is None:
        return lines + html_paragraphs([NO_QUALITY_GRADES]) + ["</section>"]
    intro, graders = quality_said(samples, labels)
    return (lines + html_paragraphs([intro]) +
            html_table(QUALITY_HEADINGS, [[inline(c) for c in row] for row in quality_rows(samples, labels)]) +
            html_table(ACCEPTED_HEADINGS, [[inline(c) for c in row] for row in accepted_rows(samples, labels)]) +
            html_paragraphs([graders]) + ["</section>"])


def settings_html(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> List[str]:
    """Each arm × examples setting, as report.md gives it: a table per case group."""
    lines = ['<section id="examples-measures">', "<h2>Each arm × examples setting (#182)</h2>",
             "<p>" + inline(SETTINGS_MEASURED) + "</p>"]
    for heading, of_group in CASE_GROUPS:
        rows = [[inline(c) for c in row] for row in setting_rows(samples, labels, of_group)]
        lines += (["<p>" + inline(heading) + "</p>"] +
                  (html_table(SETTINGS_HEADINGS, rows) if rows else ["<p>" + NO_GROUP_SAMPLES + "</p>"]))
    rows = [[inline(c) for c in row] for row in offer_case_rows(samples)]
    lines += (["<p>" + inline(OFFER_CASES) + "</p>"] +
              (html_table(OFFER_CASES_HEADINGS, rows) if rows else ["<p>" + NO_GROUP_SAMPLES + "</p>"]))
    return lines + ["</section>"]


def ablations_html(samples: Sequence[Sample]) -> List[str]:
    """#185's ablation reading and its readings, as report.md gives them."""
    return (rule_html("rule-ablations", "The ablation reading (#185)", RULE_ABLATIONS, RULE_ABLATIONS_NOTE) +
            ['<section id="readings-ablations">', "<h2>The ablation readings</h2>"] +
            html_paragraphs(ablation_readings_said(samples)) + ["</section>"])


def adr_0010_html(samples: Sequence[Sample], labels: Optional[Sequence[QualityLabel]]) -> List[str]:
    """ADR 0010 re-read, as report.md gives it."""
    rows, reasons = adr_0010_reading(samples, labels)
    return (['<section id="adr-0010">', "<h2>ADR 0010 re-read (#182)</h2>", "<p>" + inline(ADR_0010) + "</p>"] +
            html_table(ADR_0010_HEADINGS, [[inline(c) for c in row] for row in rows]) +
            html_paragraphs([ADR_0010_REASONS, reasons]) + ["</section>"])


# What a minimal pair's section says above its members' pictures.
PAIR_NOTE = ("Both members are posted the same request text, on Charts that differ only in where the Marks the sweep "
             "didn't go over stand. Each picture is the member's front Chart Projection with the Marks its sweep went "
             "over bright and the rest faded: for the researcher only, never sent to the model. Per arm, each "
             "member's column gives its structure match and its first Observations, with what the keyword check read "
             "in each.")


def member_figure(member: PairMember, picture: Optional[Path]) -> str:
    """A minimal pair's member's reference picture, if there is one, captioned with its expected structure."""
    image = ('<img src="' + PICTURES + "/" + escape(picture.name) + '" alt="The reference picture of ' +
             escape(member.case) + '">') if picture is not None else ""
    return ("<figure>" + image + "<figcaption>" + inline("`" + member.case + "`: expected structure `" +
                                                          member.expected_structure + "`.") + "</figcaption></figure>")


def observations_html(samples: Sequence[Sample]) -> str:
    """The first SHOWN_SAMPLES of `samples`' Observations, each with what the keyword check read in it."""
    return "<ul>" + "".join(
        "<li>Run " + str(s["run"]) + ", sample " + str(s["sample"]) + ", the keyword check reads <code>" +
        structure_said(observation(s["line"])) + "</code>: " + escaped_or_none(observation(s["line"])) + "</li>"
        for s in samples[:SHOWN_SAMPLES]) + "</ul>"


def offers_html(samples: Sequence[Sample], graded: Optional[Callable[[Sample], Optional[str]]]) -> str:
    """The first SHOWN_SAMPLES of `samples`' offers that reached the User, each with its intent, what the keyword check
    labelled it and, given `graded`, the graded labels' reading, its grade or that it has none; or that no offer
    reached the User."""
    offers = [sample for sample in samples if offer_reached(sample)][:SHOWN_SAMPLES]
    if not offers:
        return "<ul><li>No offer reached the User.</li></ul>"
    return "<ul>" + "".join(
        "<li>Run " + str(s["run"]) + ", sample " + str(s["sample"]) + ", the keyword check reads <code>" +
        offer_structure_keyword(s) + "</code>" +
        ("" if graded is None else ", not graded" if graded(s) is None else ", graded <code>" + escape(graded(s)) +
         "</code>") + ": " + escape(s["line"]["card"]["card_text"]) + " <i>Intent:</i> " +
        escaped_or_none(s["line"].get("intent")) + "</li>"
        for s in offers) + "</ul>"


def pair_html(pair: str, members: Sequence[PairMember], samples: Sequence[Sample], pictures: Dict[str, Path],
              graded: Optional[Callable[[Sample], Optional[str]]] = None) -> List[str]:
    """A minimal pair's section: its members side by side, each with its reference picture, from `pictures`, where it
    has one, and its expected structure, its true structure; then a row per arm, with structure match on the
    Observation and on `focus` over the pair, and, per member, its structure match and its first Observations; then
    a row per arm with its structure-aware offer rate over the pair, its rate among offers that reached the User and
    `wrong`'s share, by the graded labels, given `graded`, else by the keyword check, and, per member, its
    structure-aware offer rate and its first offers that reached the User, each labelled by the keyword check and,
    given `graded`, by its grade."""
    read = offer_structure_keyword if graded is None else graded
    lines = ['<section id="pair-' + escape(pair) + '">', "<h2>Minimal pair <code>" + escape(pair) + "</code></h2>",
             "<p>" + inline(PAIR_NOTE) + "</p>", '<div class="pair">']
    lines += [member_figure(member, pictures.get(member.case)) for member in members] + ["</div>"]
    headings = (["Arm", "Images", "Structure match", "Structure match on `focus`, for reference"] +
                ["`" + member.case + "`, `" + member.expected_structure + "`" for member in members])
    rows = [[escape(arm), escape(arm_shown(arm, of_arm)), structure_match_said(of_arm),
             share(structure_match(of_arm, "focus"))] +
            [structure_match_said(of_member(of_arm, member)) + observations_html(of_member(of_arm, member))
             for member in members]
            for arm, of_arm in by_arm(samples).items()]
    aware = [[escape(arm), escape(arm_shown(arm, of_arm))] +
             [share(tally) for tally in structure_aware(of_arm, read)] +
             [share(structure_aware(of_member(of_arm, member), read).rate) +
              offers_html(of_member(of_arm, member), graded)
              for member in members]
             for arm, of_arm in by_arm(samples).items()]
    reading = "the keyword check, as no offer is graded" if graded is None else "the graded labels"
    return (lines + html_table(headings, rows) + ["<h3>The structure-aware offer rate, by " + reading + "</h3>"] +
            html_table(STRUCTURE_AWARE_HEADINGS + headings[4:], aware) + ["</section>"])


def escaped_or_none(text: Optional[str]) -> str:
    """What the model wrote, escaped, or "none" in italics when it wrote nothing."""
    return escape(text) if text else "<i>none</i>"


def samples_html(samples: Sequence[Sample]) -> str:
    """The first SHOWN_SAMPLES of `samples`, each with what became of it, what the model said, its Observation, and
    its focus and intent."""
    return "<ul>" + "".join(
        "<li>Run " + str(s["run"]) + ", sample " + str(s["sample"]) + ", " + escape(outcome(s["line"])) + ": " +
        escape(model_said(s["line"]) or "") + " <i>Observation:</i> " + escaped_or_none(observation(s["line"])) +
        " <i>Focus:</i> " + escaped_or_none(s["line"].get("focus")) + " <i>Intent:</i> " +
        escaped_or_none(s["line"].get("intent")) + "</li>"
        for s in samples[:SHOWN_SAMPLES]) + "</ul>"


def case_html(name: str, of_case: Sequence[Sample], case: Optional[Case], picture: Optional[Path]) -> List[str]:
    """A case's section: its label and moment, its behaviour if its case is given, its reference picture if it has
    one, and a row per arm, with its offer rate, beside it, under an oracle arm, the Structure Fact each arm gave
    it (facts_given), its cluster focus match, cluster intent match and cluster Observation
    match, for reference, and column-name match where scored, and its first samples."""
    moment = of_case[0]["line"]["trigger"]["moment"]
    lines = ['<section id="case-' + escape(name) + '">', "<h2><code>" + escape(name) + "</code></h2>",
             "<p>Label: <code>" + escape(of_case[0]["label"]) + "</code>. Moment: " + escape(moment["id"]) + " " +
             escape(moment["kind"]) + ".</p>"]
    if case is not None:
        lines.append("<p>" + escape(case.behaviour) + "</p>")
    if picture is not None:
        caption = PICTURE_CAPTION if case is None or case.pair is None else PAIR_PICTURE_CAPTION.format(
            pair=case.pair, structure=case.expected_structure)
        lines += ['<figure><img src="' + PICTURES + "/" + escape(picture.name) + '" alt="The reference picture of ' +
                  escape(name) + '">', "<figcaption>" + inline(caption) + "</figcaption></figure>"]
    clustered, fields = name in CLUSTER_RULES, column_name_match(of_case).samples > 0
    facts = facts_given(of_case)
    headings = (["Arm", "Images", "Offer reached the User"] + [FACT_GIVEN] * facts +
                [heading for heading, _ in CLUSTER_MEASURES] * clustered +
                ["Column-name match"] * fields + ["Sample offers, Observations, focus and intent"])
    rows = [[escape(arm), escape(arm_shown(arm, of_arm)), share(offers_reached(of_arm))] +
            [inline(fact_given(of_arm))] * facts +
            [measure(of_arm) for _, measure in CLUSTER_MEASURES] * clustered +
            [share(column_name_match(of_arm))] * fields + [samples_html(of_arm)]
            for arm, of_arm in by_arm(of_case).items()]
    return lines + html_table(headings, rows) + ["</section>"]


def finding_report_html(verdict: Sequence[str], rows: Sequence[Sequence[str]], after: Sequence[str]) -> str:
    """The Finding eval's report.html, a page standing alone: #212's rule, and its verdict, each setting's measures and
    what follows them, as offer_eval.finding_verdict_said gives them."""
    return "\n".join(
        ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">', "<title>Finding eval</title>",
         "<style>" + PAGE_STYLE + "</style>", "</head>", "<body>", "<main>", "<h1>Finding eval</h1>"] +
        rule_html("rule-findings", "The decision rule on row Findings (#212)", RULE_FINDINGS, RULE_FINDINGS_NOTE) +
        ['<section id="verdict-findings">', "<h2>The verdict on row Findings</h2>"] + html_paragraphs(verdict) +
        html_table(FINDING_HEADINGS, [[escape(c) for c in row] for row in rows]) + html_paragraphs(after) +
        ["</section>", "<footer><p>Every run is in <code>report.md</code>, beside this page.</p></footer>", "</main>",
         "</body>", "</html>"]) + "\n"


def report_html(samples: Sequence[Sample], cases: Sequence[Case], pictures: Dict[str, Path],
                offer_structure_labels: Optional[Sequence[OfferStructureLabel]] = None,
                quality_labels: Optional[Sequence[QualityLabel]] = None) -> str:
    """report.html, a page standing alone, everything the model wrote escaped: whether the Observation was on, #141's
    decision rule on the Structure Fact and its verdict, reading `offer_structure_labels`, the graded labels of the
    pairs' offers, #126's decision rule against A, its verdict and the diagnosis, #107's decision rule and its verdict,
    each reading only the samples taken with the Pace Facts off, #154's decision rule on the Pace Facts and its
    verdict, #176's decision rule on the examples settings and its verdict, reading `quality_labels`, the cluster
    cases' confounds with A against D on them, each arm against A on them, structure match and
    the structure-aware offer rate on the minimal pairs, by `offer_structure_labels` if given and by the keyword check,
    offer quality by `quality_labels`, the concurrency and latency, then a section per minimal
    pair and per case, with its reference picture, from `pictures`, linked beside the page, where it has one."""
    graded = None if offer_structure_labels is None else graded_labelled(samples, offer_structure_labels)
    about = {case.name: case for case in cases}
    lines = ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">', "<title>Offer eval</title>",
             "<style>" + PAGE_STYLE + "</style>", "</head>", "<body>", "<main>", "<h1>Offer eval</h1>",
             "<p>" + inline(observation_said(samples)) + "</p>"]
    today = without_pace_facts(samples)
    lines += fact_rule_html(today, offer_structure_labels)
    lines += against_a_rule_html(today) + rule_html("rule", "The decision rule between image sets (#107)", RULE,
                                                    RULE_NOTE)
    lines += verdict_html(today) + pace_html(samples) + examples_html(samples, quality_labels)
    lines += offering_html(samples) + confounds_html(samples)
    lines += against_a_html(samples)
    lines += structure_html(samples)
    lines += structure_aware_html(samples, offer_structure_labels) + quality_html(samples, quality_labels)
    lines += settings_html(samples, quality_labels) + ablations_html(samples) + adr_0010_html(samples, quality_labels)
    lines += latency_html(samples)
    for pair, members in pair_members(samples).items():
        lines += pair_html(pair, members, [s for s in samples if s.get("pair") == pair], pictures, graded)
    for name, of_case in grouped(samples, "case").items():
        lines += case_html(name, of_case, about.get(name), pictures.get(name))
    lines += ["<footer><p>Every sample, and each arm's outcomes by label and by run, are in "
              "<code>report.md</code>, beside this page.</p></footer>", "</main>", "</body>", "</html>"]
    return "\n".join(lines) + "\n"
