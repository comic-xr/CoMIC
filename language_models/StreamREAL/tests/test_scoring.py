"""Tests for answer scoring in benchmark_dataset.py (no model needed)."""
import pytest

from benchmark_dataset import choice_pairs, extract_choice, question_with_choices, score, settings

PLAIN = ["A book", "A cup", "A phone", "A bag"]
VMME = ["A. Apples.", "B. Candles.", "C. Berries.", "D. The three kinds are of the same number."]


@pytest.mark.parametrize("pred,answer,expected", [
    # the old bug: the article "a" counted as option A
    ("B. A cup", "A", False),
    ("B. A cup", "B", True),
    ("The person picks up a cup.", "A", False),
    ("The person picks up a cup.", "B", True),      # option text only
    # common letter formats
    ("B", "B", True),
    ("(B)", "B", True),
    ("B)", "B", True),
    ("B: A cup", "B", True),
    ("The answer is B.", "B", True),
    ("Answer: (b)", "B", True),
    ("C. A phone", "B", False),
    # answer given as option text rather than a letter
    ("B. A cup", "A cup", True),
    # nothing recognizable
    ("I am not sure.", "B", False),
])
def test_plain_choices(pred, answer, expected):
    assert score(pred, answer, PLAIN)[0] is expected


def test_ambiguous_text_is_not_credited():
    # mentions two options and no letter -> no pick
    assert extract_choice("Either a cup or a phone", choice_pairs(PLAIN)) is None


def test_video_mme_options_keep_letters_and_strip_prefix():
    pairs = choice_pairs(VMME)
    assert pairs[0] == ("A", "Apples.")
    assert pairs[3][0] == "D"
    prompt = question_with_choices("Which is most common?", VMME)
    assert "A. Apples." in prompt and "A. A." not in prompt
    assert score("C.", "C", VMME) == (True, "C")
    assert score("Berries", "C", VMME) == (True, "C")
    assert score("A", "C", VMME) == (False, "A")


def test_dict_choices():
    ch = {"A": "red", "B": "blue"}
    assert score("B", "B", ch)[0]
    assert not score("A", "B", ch)[0]


def test_open_ended():
    assert score("It is a red car.", "red car")[0]
    assert not score("It is a redcar.", "red car")[0]
    assert not score("cardinal", "car")[0]


def test_bad_answer_key_raises():
    with pytest.raises(ValueError):
        score("A", "E", PLAIN)


def test_full_runs_once():
    runs = settings(["full", "uniform", "real_stream"], [64, 128])
    assert runs == [("full", "all"), ("uniform", 64), ("real_stream", 64),
                    ("uniform", 128), ("real_stream", 128)]
