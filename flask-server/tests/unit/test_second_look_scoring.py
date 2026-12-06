"""Second Look scoring, checked against numbers worked out by hand from the formulas in the build contract."""

import math

import pytest

from services import second_look_scoring as S


@pytest.mark.parametrize("truth,answer,correct", [
    ("right", "right", True), ("right", "too_much", False), ("right", "too_little", False),
    ("too_much", "too_much", True), ("too_much", "too_little", True), ("too_much", "right", False),
    ("too_little", "too_little", True), ("too_little", "too_much", True), ("too_little", "right", False),
])
def test_a_vote_is_correct_when_it_agrees_on_right_versus_not_right(truth, answer, correct):
    assert S.is_correct(truth, answer) is correct


@pytest.mark.parametrize("correct,answered,acc", [
    (0, 0, 0.5), (1, 1, 2 / 3), (3, 3, 0.8), (0, 2, 0.25), (7, 10, 8 / 12),
])
def test_accuracy_is_smoothed(correct, answered, acc):
    assert S.accuracy(correct, answered) == pytest.approx(acc)


def test_a_new_volunteer_weighs_nothing():
    assert S.volunteer_weight(0, 0) == 0.0


@pytest.mark.parametrize("correct,answered,w", [
    (1, 1, math.log(2)),        # a = 2/3 -> odds 2
    (3, 3, math.log(4)),        # a = 4/5 -> odds 4
    (7, 10, math.log(2)),       # a = 8/12 -> odds 2
    (0, 2, 0.0),                # a = 1/4 -> log odds -1.1, clamped up to 0
    (1, 2, 0.0),                # a = 1/2 -> 0
    (20, 20, 3.0),              # a = 21/22 -> log 21 = 3.04, clamped down to 3
])
def test_weight_is_clamped_log_odds(correct, answered, w):
    assert S.volunteer_weight(correct, answered) == pytest.approx(w)


def test_weight_at_the_ends():
    assert S.weight(0.0) == 0.0 and S.weight(1.0) == S.MAX_WEIGHT


def test_concern_is_the_weighted_share_of_worried_answers():
    assert S.item_concern([("right", 1.0), ("too_much", 1.0), ("too_little", 2.0)]) == pytest.approx(0.75)
    assert S.item_concern([("right", 2.0), ("right", 1.0)]) == 0.0
    assert S.item_concern([("too_much", 0.5)]) == 1.0


def test_concern_is_unknown_until_someone_with_weight_answers():
    assert S.item_concern([]) is None
    assert S.item_concern([("too_much", 0.0), ("too_little", 0.0)]) is None


def test_a_worked_example_just_under_the_threshold():
    # weights ln 2 and ln 4 say "too much" and "right"; a new volunteer (weight 0) also says "too much".
    # concern = ln 2 / (ln 2 + ln 4) = 1/3, under 0.34, so not flagged although 2 of 3 people worried.
    votes = [("too_much", S.volunteer_weight(1, 1)), ("right", S.volunteer_weight(3, 3)), ("too_much", 0.0)]
    concern = S.item_concern(votes)
    assert concern == pytest.approx(1 / 3)
    assert S.item_flagged(len(votes), concern) is False
    # one more trusted "too little" (weight ln 4): (ln 2 + ln 4) / (ln 2 + 2 ln 4) = 3/5
    votes.append(("too_little", S.volunteer_weight(3, 3)))
    assert S.item_concern(votes) == pytest.approx(0.6)
    assert S.item_flagged(len(votes), S.item_concern(votes)) is True


@pytest.mark.parametrize("votes,concern,flagged", [
    (3, 0.34, True), (3, 0.3399, False), (2, 1.0, False), (5, None, False), (10, 0.9, True),
])
def test_flag_needs_three_votes_and_the_threshold(votes, concern, flagged):
    assert S.item_flagged(votes, concern) is flagged


def test_settings_match_the_contract():
    assert (S.THRESHOLD, S.MIN_VOTES, S.MAX_WEIGHT) == (0.34, 3, 3.0)


def test_a_case_is_as_worrying_as_its_worst_item():
    assert S.case_concern([None, 0.2, 0.5]) == 0.5
    assert S.case_concern([None, None]) is None
    assert S.case_flagged([False, True]) is True and S.case_flagged([]) is False


def test_rate_and_median():
    assert S.rate(3, 4) == 0.75 and S.rate(1, 0) is None
    assert S.median([4, 1, 3]) == 3.0 and S.median([4, 1, 3, 2]) == 2.5 and S.median([]) is None
