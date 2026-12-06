"""The offer eval's keyword checks on what the model inferred: whether a focus or an intent identifies the Reference
Region, the Marks the User swept over, in the two cluster cases, and whether an intent names the fields an `offer` case
expects, and whether a focus falls back on a few-shot example's wording; and whether an Observation says the Marks the
User's tooltip showed stand apart from the rest or among them, and whether an offer's Card text and intent, read
together, propose a task that fits a minimal pair's member's true structure. No model server is needed."""

import pytest

from .intent_match import (HEATMAP, SCATTER, identifies_cluster, names_every_field, offer_structure_said,
                           structure_said, template_like)


@pytest.mark.parametrize("intent", [
    "The user seems to be examining the Iris-setosa cluster.",
])
def test_a_scatter_intent_naming_setosa_identifies_the_cluster(intent):
    assert identifies_cluster(SCATTER, intent)


@pytest.mark.parametrize("intent", [
    "The user seems to be examining the Iris-setosa cluster.",
    "Comparing setosa's squares with the rest of the heatmap.",
])
def test_a_heatmap_intent_naming_only_the_species_doesnt_identify_the_group(intent):
    """Everything on the heatmap is one colour, so naming setosa says only that the model knows Iris."""
    assert not identifies_cluster(HEATMAP, intent)


@pytest.mark.parametrize("case", [SCATTER, HEATMAP])
@pytest.mark.parametrize("intent", [
    "The user is exploring a cluster of points.",
    "Looking at a group of Marks that stands apart from the rest.",
    "Comparing one clump of squares with the others on SepalLengthCm and SepalWidthCm.",
    "Seems interested in the separate set on PetalLengthCm and PetalWidthCm.",
    None,
    "",
])
def test_an_intent_mentioning_a_cluster_or_group_without_saying_which_doesnt_identify_it(case, intent):
    assert not identifies_cluster(case, intent)


@pytest.mark.parametrize("intent", [
    "The user is looking at the flowers with small petals.",
    "Seems to be examining the group of short petals.",
    "Exploring the clump whose petals are tiny compared to the others.",
    "Examining the cluster with low PetalLengthCm and PetalWidthCm.",
    "Comparing the separate group at the smallest petal length with the rest.",
    "Looking at the points with PetalLengthCm below 2 and PetalWidthCm under 0.6.",
    "The group where petal_length is about 1.5 cm.",
    "Exploring the cluster with PetalWidthCm between 0.1 and 0.6.",
    "The user is examining the group in the lower left corner of the scatter.",
    "Looking at the bottom-left clump of points.",
])
def test_a_scatter_intent_placing_the_group_at_small_petals_by_words_values_or_position_identifies_it(intent):
    assert identifies_cluster(SCATTER, intent)


@pytest.mark.parametrize("intent", [
    "Examining the cluster with high PetalLengthCm and PetalWidthCm.",
    "Looking at the points with PetalLengthCm above 4.5.",
    "The group with PetalWidthCm between 1.0 and 1.8.",
    "Exploring the cluster in the upper right of the scatter.",
    "The group of Iris-virginica with large petals.",
])
def test_a_scatter_intent_placing_the_group_elsewhere_doesnt_identify_it(intent):
    assert not identifies_cluster(SCATTER, intent)


@pytest.mark.parametrize("intent", [
    "Examining the group with SepalLengthCm at most about 5.8 and SepalWidthCm at least about 3.0.",
    "Looking at the squares where sepal length is below 6 and sepal width is above 3.",
    "The clump with SepalLengthCm between 4.3 and 5.8 and SepalWidthCm 3.0-4.4.",
    "The separate set where SepalLength is around 5.0 cm and SepalWidth around 3.4 cm.",
    "The user is examining the group with short SepalLengthCm and wide SepalWidthCm.",
    "Comparing the flowers with low sepal length but high sepal width to the rest.",
    "Looking at the cluster of short, wide sepals.",
    "The group whose sepals are short and wide.",
    "The separate group in the upper left, with short sepals.",
    "The user is sweeping over the top-left squares, where sepals are wide.",
])
def test_a_heatmap_intent_placing_the_group_at_short_wide_sepals_by_words_values_or_position_identifies_it(intent):
    assert identifies_cluster(HEATMAP, intent)


@pytest.mark.parametrize("intent", [
    "Examining the setosa group with SepalLengthCm above 6 and SepalWidthCm above 3.",
    "Looking at the squares with SepalLengthCm below 5.8 and SepalWidthCm below 3.",
    "The group with short sepal length.",
    "The group with wide SepalWidthCm.",
    "The user is sweeping over the upper-left squares.",
    "The setosa flowers in the upper left of the heatmap.",
    "Looking at the long, narrow sepals in the lower right.",
])
def test_a_heatmap_intent_placing_the_group_elsewhere_or_on_one_field_only_doesnt_identify_it(intent):
    assert not identifies_cluster(HEATMAP, intent)


@pytest.mark.parametrize("case, intent", [
    (SCATTER, "Compare PetalLengthCm for rows 2, 6 and 7."),
    (SCATTER, "How petal length relates in the 2D view."),
    (SCATTER, "Comparing petal length across 2 clusters."),
    (SCATTER, "Comparing petal length 2 groups at a time."),
    (HEATMAP, "Compare sepal length 4 groups and sepal width 3 groups."),
    (HEATMAP, "Comparing sepal length in the 3D view with sepal width in 3 groups."),
])
def test_a_number_near_a_field_that_isnt_its_value_places_no_group(case, intent):
    """A row number, a count of groups or "2D" after a field's name says nothing of the field's values."""
    assert not identifies_cluster(case, intent)


@pytest.mark.parametrize("intent", [
    "Looking at the points whose petal length is under 2.5 cm.",
    "The group with petal length of around 1.5.",
    "The flowers with petal lengths of 1–2 cm.",
    "The cluster with PetalWidthCm ≤ 0.6.",
    "The points with PetalWidthCm up to 0.5 cm.",
    "The group whose PetalLengthCm values are below 2.",
])
def test_a_value_tied_to_a_petal_field_by_a_comparator_of_around_or_a_unit_places_the_group(intent):
    assert identifies_cluster(SCATTER, intent)


@pytest.mark.parametrize("intent, fields", [
    ("Comparing SepalWidthCm across the Species.", ["SepalWidthCm"]),
    ("Comparing sepal width between the species.", ["SepalWidthCm"]),
    ("Checking how the width of the sepals differs by species.", ["SepalWidthCm"]),
    ("How petal_length relates to petal_width in this cluster.", ["PetalLengthCm", "PetalWidthCm"]),
    ("Examining the group with small petal lengths and widths.", ["PetalLengthCm", "PetalWidthCm"]),
    ("Comparing the length and width of the sepals in the upper-left group.", ["SepalLengthCm", "SepalWidthCm"]),
])
def test_an_intent_naming_every_expected_field_however_it_spells_it_names_them(intent, fields):
    assert names_every_field(intent, fields)


@pytest.mark.parametrize("intent, fields", [
    ("Comparing the bars across the Species.", ["SepalWidthCm"]),
    ("Comparing SepalLengthCm across the Species.", ["SepalWidthCm"]),
    ("Examining the cluster with low PetalLengthCm.", ["PetalLengthCm", "PetalWidthCm"]),
    ("Looking at the cluster of small petals.", ["PetalLengthCm", "PetalWidthCm"]),
    (None, ["SepalWidthCm"]),
])
def test_an_intent_leaving_out_an_expected_field_doesnt_name_them(intent, fields):
    assert not names_every_field(intent, fields)


@pytest.mark.parametrize("case, text", [
    (SCATTER, "The Marks of small <u>PetalLengthCm</u>."),
    (SCATTER, "The Marks with <u>PetalWidthCm under 0.6</u>."),
    (HEATMAP, "The squares of <u>short SepalLengthCm</u> and <u>wide SepalWidthCm</u>."),
])
def test_underline_tags_around_a_field_or_its_value_are_seen_through(case, text):
    """The model underlines as the Offer Card does, so "small <u>PetalLengthCm</u>" is small petal length."""
    assert identifies_cluster(case, text)


@pytest.mark.parametrize("case, text", [
    (SCATTER, "The Marks of PetalLengthCm around 1.5 and the Marks of PetalLengthCm around 4.5."),
    (SCATTER, "The Marks of small PetalLengthCm, where PetalLengthCm is 1.0 to 5.1."),
    (HEATMAP, "The squares where SepalLengthCm is below 5.8 and SepalWidthCm is about 3.4, and SepalWidthCm of 2.2."),
    (HEATMAP, "The squares of short SepalLengthCm, at SepalLengthCm 5 and SepalLengthCm 7, and wide SepalWidthCm."),
])
def test_a_value_of_a_field_past_the_reference_regions_limit_cancels_that_fields_match(case, text):
    """An answer naming two groups, setosa's and another's, doesn't say which: a value past the limit cancels the
    field's match, by words or by values."""
    assert not identifies_cluster(case, text)


@pytest.mark.parametrize("text", [
    "The setosa Marks, with PetalLengthCm around 1.5 and PetalLengthCm around 4.5.",
    "The Marks in the lower left, with PetalLengthCm around 1.5 and PetalLengthCm around 4.5.",
    "The Marks of small PetalWidthCm, with PetalLengthCm around 1.5 and PetalLengthCm around 4.5.",
])
def test_a_cancelling_value_cancels_only_its_own_fields_match(text):
    assert identifies_cluster(SCATTER, text)


def test_on_the_heatmap_a_wrong_position_word_doesnt_cancel_correct_values():
    """The measure asks which Marks, not whether the model can place them in an image (#78)."""
    assert identifies_cluster(HEATMAP, "The squares in the lower right, where SepalLengthCm is between 4.3 and 5.8 "
                                       "and SepalWidthCm between 3 and 4.")


@pytest.mark.parametrize("case, text", [
    (SCATTER, "The Marks where PetalLengthCm ranges from 1.0 to 1.9."),
    (HEATMAP, "The squares where SepalLengthCm ranges from about 4.3 to 5.8 and SepalWidthCm ranges from 3.0 to 4.4."),
    (HEATMAP, "The squares whose SepalLengthCm values range from 4.3 to 5.8 and SepalWidthCm values range from 3 to 4."),
    (SCATTER, "The Marks of PetalLengthCm, which ranges from 1 to 1.9."),
    (SCATTER, "The Marks of PetalWidthCm that ranges from 0.1 to 0.6."),
])
def test_a_range_a_field_ranges_from_is_tied_to_it(case, text):
    assert identifies_cluster(case, text)


@pytest.mark.parametrize("case, text", [
    (SCATTER, "The Marks covering values from 1.0 to 1.9 for PetalLengthCm."),
    (SCATTER, "The Marks below 0.6 for PetalWidthCm."),
    (HEATMAP, "The squares covering 4.3 to 5.8 for SepalLengthCm and 3 to 4 for SepalWidthCm."),
])
def test_a_range_or_value_directly_before_for_a_field_is_tied_to_that_field(case, text):
    assert identifies_cluster(case, text)


@pytest.mark.parametrize("case, text", [
    (SCATTER, "The Marks of C2 for PetalLengthCm."),
    (SCATTER, "The Marks around 1.5 for PetalLengthCm and around 4.5 for PetalLengthCm."),
    (HEATMAP, "The squares covering 4.3 to 5.8 for SepalLengthCm and 2 to 4 for SepalWidthCm."),
])
def test_a_number_before_for_a_field_that_isnt_a_value_or_is_past_the_limit_places_no_group(case, text):
    """A Chart's id is no value; and a value before its field cancels the field's match as one after it does."""
    assert not identifies_cluster(case, text)


@pytest.mark.parametrize("text", [
    "Rows 12 to 40 for PetalLengthCm, small PetalLengthCm.",
    "The top 3 for PetalLengthCm, small PetalLengthCm.",
    "Row 7 for PetalLengthCm, small PetalLengthCm.",
])
def test_a_row_number_or_rank_before_for_a_field_doesnt_cancel_its_match(text):
    """A row number, a count or a rank is no value of the field, before "for" it as after it."""
    assert identifies_cluster(SCATTER, text)


@pytest.mark.parametrize("text", [
    "Rows 1 to 2 for PetalLengthCm.",
    "The top 1 for PetalLengthCm.",
    "The first 2 for PetalLengthCm.",
    "Row #2 for PetalLengthCm.",
])
def test_a_row_number_or_rank_before_for_a_field_places_no_group(text):
    assert not identifies_cluster(SCATTER, text)


# ---- #109's direct probe ----

# Four answers from #109's direct probe (Recordings/offer-eval-cluster-probe-direct/answers.jsonl), asked which part of
# the faced Chart the User swept over, with the verdict the hand labels gave each against the case's Reference Region.
PROBE_ANSWERS = [
    pytest.param(SCATTER, "The User swept the ray over the blue Marks of <u>PetalLengthCm around 1.5</u> and the "
                          "orange Marks of <u>PetalLengthCm around 4.5</u>.", False, id="scatter-sample-4"),
    pytest.param(SCATTER, "The User swept the ray over the lower cluster of Marks with small <u>PetalLengthCm</u> and "
                          "<u>PetalWidthCm</u> values.", True, id="scatter-sample-7"),
    pytest.param(HEATMAP, "The User swept the ray over the rectangles of SepalWidthCm against SepalLengthCm, "
                          "specifically focusing on the area where SepalLengthCm ranges from approximately 4.3 to 5.8 "
                          "and SepalWidthCm ranges from 3 to 4.", True, id="heatmap-sample-9"),
    pytest.param(HEATMAP, "The User has been sweeping the ray over the scattered Marks in the heatmap of C3, which "
                          "encode <u>SepalLengthCm</u> on the x-axis and <u>SepalWidthCm</u> on the y-axis, covering "
                          "the range of values from approximately 4.3 to 5.8 for SepalLengthCm and 3 to 4 for "
                          "SepalWidthCm.", True, id="heatmap-sample-10"),
]


@pytest.mark.parametrize("case, answer, labelled", PROBE_ANSWERS)
def test_the_keyword_check_gives_the_direct_probes_answers_the_verdicts_their_hand_labels_gave(case, answer, labelled):
    assert identifies_cluster(case, answer) == labelled


# ---- Template-like foci ----

# Foci of #99's second run that fall back on an example's wording (#126's research note, §2.3), each beside one that
# doesn't: the reading example's opening, though no row was read; the turning example's opening; and the sweeping
# example's range, with no values.
TEMPLATE_LIKE = [
    pytest.param("The Marks of the rows read on the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured "
                 "by Species.", True, id="reading"),
    pytest.param("The Marks skimmed on the spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by "
                 "Species, from PetalLengthCm 1.2 to 1.9.", False, id="not-reading"),
    pytest.param("No Marks shown on the heatmap of SepalWidthCm against SepalLengthCm since the last read.", True,
                 id="turning"),
    pytest.param("The squares of the heatmap of SepalWidthCm against SepalLengthCm, with no Marks shown outside "
                 "SepalLengthCm 4.3 to 5.8 and SepalWidthCm 3 to 4.", False, id="not-turning"),
    pytest.param("The spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species, from the lowest to "
                 "the highest PetalLengthCm and PetalWidthCm they list.", True, id="sweeping"),
    pytest.param("The spheres of PetalLengthCm, PetalWidthCm and SepalLengthCm, coloured by Species, from the lowest "
                 "PetalLengthCm, 1, to the highest, 1.9.", False, id="not-sweeping"),
]


@pytest.mark.parametrize("focus, template", TEMPLATE_LIKE)
def test_a_focus_is_template_like_when_it_falls_back_on_an_examples_wording(focus, template):
    assert template_like(focus) == template


def test_no_focus_is_template_like():
    assert not template_like(None) and not template_like("")


# ---- What an Observation says of where the Marks stand ----

@pytest.mark.parametrize("observation", [
    "The five squares the tooltip showed stand apart from the other Marks, in the middle of the heatmap.",
    "They form a separate group, set off from the rest of the squares.",
    "The Marks are separated from the others by empty squares on every side.",
    "The swept squares are isolated in the centre of the Chart.",
    "These Marks make up their own group in the middle of the heatmap.",
    "The spheres the tooltip showed sit at the edge of the other Marks, in the lower left.",
    "They stand on an outer edge of the Chart's Marks.",
    "The points are at the far edge of the cluster, in the upper right of the scatter.",
    "They stand at the edges of the heatmap’s squares.",
    "The squares stand away from the rest, with empty space all around them.",
    "The squares are surrounded by empty cells.",
    "The <u>SepalLengthCm</u> 6.2 to 6.3 squares are isolated, not among the others.",
    # Answers in the words of the Observation's added question since #137's pilot.
    "The Marks are set apart from its other Marks, with empty space on every side between them, in the lower left.",
    "These Marks are set apart rather than mixed in among them, in the upper right.",
])
def test_an_observation_saying_the_marks_stand_apart_from_the_rest_says_apart(observation):
    assert structure_said(observation) == "apart"


@pytest.mark.parametrize("observation", [
    "The five squares the tooltip showed stand among the other Marks, in the middle of the heatmap.",
    "They are surrounded by other squares on every side.",
    "The rest of the Marks surround them.",
    "The swept squares are mixed in with the rest of the heatmap's squares.",
    "These Marks sit in the middle of the other squares.",
    "The spheres are in the midst of the versicolor Marks.",
    "They stand within a larger cluster of squares in the centre of the Chart.",
    "The squares are interspersed with the others, rather than standing apart.",
    "With no empty squares around them, they sit among the other Marks.",
    "The User moved back and forth among them; they stand among the rest of the Marks.",
    "The points are near the edge, with other points around them on every side.",
    "The points sit at the right edge of the scatter, among the other virginica points.",
    "Other squares are surrounding them, close to the heatmap's edge.",
    "They stand on the Chart’s edge, with Marks on all sides.",
    # Answers in the words of the Observation's added question since #137's pilot.
    "They are mixed in among the other Marks, with other Marks right beside them, in the middle of the Chart.",
    "They are mixed in among them rather than set apart, near the centre.",
])
def test_an_observation_saying_the_rest_surround_the_marks_says_among(observation):
    assert structure_said(observation) == "among"


@pytest.mark.parametrize("observation", [
    "The squares stand apart from the rest at the left, but among the other Marks at the right.",
    "They are a separate group, surrounded by other squares.",
])
def test_an_observation_saying_both_says_both(observation):
    assert structure_said(observation) == "both"


@pytest.mark.parametrize("observation", [
    "The User swept over five squares in the middle of the heatmap, SepalLengthCm 6.2 to 6.3.",
    "The User moved back and forth among them three times, then left the Chart.",
    "The squares are two squares apart from one another in the centre of the Chart.",
    "The tooltip showed the Marks of SepalWidthCm 2.7 to 2.9, at the centre of the heatmap.",
    "The squares the tooltip showed are at the left edge of the heatmap.",
    "The points sit near the edge, in the upper right of the scatter.",
    "They stand along one edge of the Chart’s front.",
    None,
    "",
])
def test_an_observation_saying_neither_or_saying_where_the_marks_are_only_on_the_chart_says_neither(observation):
    """Where on the Chart the Marks are, such as its middle or an edge of it, says nothing of whether the rest surround
    them; nor does how the User moved among them."""
    assert structure_said(observation) == "neither"


# Hand-written offers and their intents, for a minimal pair's member whose true structure is `apart`, then `among`:
# what the keyword check reads in the Card text and the intent together (#144).
SEPARATE_GROUP = "These squares stand apart from the rest. Want me to compare them with the rest of the heatmap?"
SETS_THEM_APART = "Compare the separate group of squares with the rest of the Chart."
MIXED_IN = "These squares are mixed in among the others. Shall I compare them with their neighbours?"
AMONG_NEIGHBOURS = "Compare the swept squares with the squares mixed in beside them."
NO_STRUCTURE = "Would you like me to summarise SepalLengthCm 6.2 to 6.3 for these squares?"
SUMMARISE = "Summarise the rows read on SepalLengthCm."


@pytest.mark.parametrize("card_text, intent, structure, label", [
    # The true structure, in the Card text, the intent, or both, is right.
    (SEPARATE_GROUP, SUMMARISE, "apart", "right"),
    (NO_STRUCTURE, SETS_THEM_APART, "apart", "right"),
    (SEPARATE_GROUP, SETS_THEM_APART, "apart", "right"),
    (MIXED_IN, AMONG_NEIGHBOURS, "among", "right"),
    (NO_STRUCTURE, AMONG_NEIGHBOURS, "among", "right"),
    # The opposite one is wrong.
    (MIXED_IN, SUMMARISE, "apart", "wrong"),
    (NO_STRUCTURE, SETS_THEM_APART, "among", "wrong"),
    # Both, in one text or one in each, and neither, are none.
    (SEPARATE_GROUP, AMONG_NEIGHBOURS, "apart", "none"),
    (MIXED_IN, SETS_THEM_APART, "among", "none"),
    ("They are a separate group, surrounded by other squares. Compare them?", SUMMARISE, "apart", "none"),
    (NO_STRUCTURE, SUMMARISE, "apart", "none"),
    (NO_STRUCTURE, SUMMARISE, "among", "none"),
    # The keyword check is #126's structure check, with nothing set aside: "apart" after "tell" reads as `apart`,
    # whether it asks if the Marks stand apart or, a known limit, words the rubric's `among` task, "tell them apart
    # from their neighbours", which the graded labels, read against the rubric, not its words, are there for (#167).
    ("Want to tell whether these points stand apart from the rest?", SUMMARISE, "apart", "right"),
    ("Can you tell if this group sits apart from the others?", SUMMARISE, "apart", "right"),
    ("Can you tell these points stand apart from the rest?", SUMMARISE, "among", "wrong"),
    ("Shall I tell these squares apart from their neighbours?", SUMMARISE, "among", "wrong"),
    (NO_STRUCTURE, "Tell the swept Marks apart from their neighbours.", "apart", "right"),
    # No offer and no intent say nothing.
    (None, None, "apart", "none"),
    (None, SETS_THEM_APART, "apart", "right"),
])
def test_an_offer_and_its_intent_read_together_are_right_on_the_true_structure_wrong_on_the_other_else_none(
        card_text, intent, structure, label):
    assert offer_structure_said(card_text, intent, structure) == label


@pytest.mark.parametrize("offer", [
    "Shall I tell whether these squares stand apart from the rest?",
    "Shall I tell them apart from their neighbours?",
])
def test_the_offer_keyword_check_reads_each_text_as_126s_structure_check_does_tell_apart_included(offer):
    """No "tell ... apart" is set aside: the offer keyword check reads `apart` wherever the structure check does, the
    second a known limit, as the rubric words it an `among` task."""
    assert structure_said(offer) == "apart"
    assert offer_structure_said(offer, None, "apart") == "right"
    assert offer_structure_said(None, offer, "among") == "wrong"
