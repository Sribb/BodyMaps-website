"""The volunteer-hours rules: what time counts, who has earned their hours, and what a record code looks like."""

import pytest

from services import second_look_hours as hours


def test_every_unrushed_check_with_a_time_earns_credit():
    assert hours.credited([4000, 60_000, 1500]) == 3
    assert hours.credited([1499, 200, None]) == 0                    # rushed, or no time recorded
    assert hours.credited([]) == 0


def test_the_credit_per_check_is_the_careful_volunteers_median_time():
    cap = hours.CHECK_CAP_MS
    assert cap == 180_000
    assert hours.standard_ms_from([4000, 6000, 5000], [9000, 9000]) == 5000
    assert hours.standard_ms_from([4000, 800, 6000], []) == 5000      # rushed checks don't set the pace
    assert hours.standard_ms_from([cap * 20, cap * 20, 4000], []) == cap   # a tab left open counts as three minutes


def test_without_careful_volunteers_everyone_sets_the_pace_and_then_a_default():
    assert hours.standard_ms_from([], [3000, 7000]) == 5000
    assert hours.standard_ms_from([900], [3000, 4000, 1000]) == 3500
    assert hours.standard_ms_from([], [None, 500]) == hours.DEFAULT_STANDARD_MS == 5000


@pytest.mark.parametrize("correct,answered,unlocked", [
    (0, 0, False),
    (4, 4, False),      # too few test checks, however good
    (5, 5, True),
    (4, 5, True),       # 80%
    (3, 5, False),      # 60%
    (7, 10, True),      # exactly 70%
    (6, 9, False),      # 66.7%
    (14, 20, True),
])
def test_hours_unlock_at_five_test_checks_with_seventy_percent_right(correct, answered, unlocked):
    assert hours.meets_bar(correct, answered) is unlocked


def test_an_always_right_clicker_never_unlocks():
    """Gold checks are half broken, so answering "looks right" every time scores about 50%."""
    assert not hours.meets_bar(10, 20)
    assert not hours.meets_bar(50, 100)


def test_milestones():
    assert hours.milestones(0) == [{"checks": 10, "reached": False}, {"checks": 50, "reached": False},
                                   {"checks": 100, "reached": False}]
    assert [m["reached"] for m in hours.milestones(50)] == [True, True, False]
    assert all(m["reached"] for m in hours.milestones(250))


def test_codes_are_twelve_unambiguous_characters():
    codes = {hours.new_code() for _ in range(200)}
    assert len(codes) == 200
    for code in codes:
        assert len(code) == 12
        assert not set(code) & set("01IO")
        assert hours.normalize_code(code) == code


@pytest.mark.parametrize("typed", ["ABCD-EFGH-JKLM", "abcd-efgh-jklm", " ABCD EFGH JKLM ", "ABCDEFGHJKLM"])
def test_a_typed_code_is_read_however_it_is_spaced_or_cased(typed):
    assert hours.normalize_code(typed) == "ABCDEFGHJKLM"


@pytest.mark.parametrize("typed", ["", "ABCD-EFGH", "ABCD-EFGH-JKLMN", "ABCD-EFGH-JKL0", "ABCD-EFGH-JKLI",
                                   "ABCD/EFGH/JKLM", None, 123, "A" * 100])
def test_anything_else_is_not_a_code(typed):
    assert hours.normalize_code(typed) is None


def test_display_code_groups_by_four():
    assert hours.display_code("ABCDEFGHJKLM") == "ABCD-EFGH-JKLM"
