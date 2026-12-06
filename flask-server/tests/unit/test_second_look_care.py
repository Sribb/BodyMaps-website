"""The care rules: rushed answers, mouse answers that never touched the pictures, and unlikely runs of one answer."""

from services import second_look_care as care
from services.second_look_care import Answer


def test_an_answer_under_a_second_and_a_half_is_too_fast():
    assert care.too_fast(1499) and care.too_fast(0)
    assert not care.too_fast(1500) and not care.too_fast(None)


def test_only_a_quick_mouse_answer_that_never_touched_the_pictures_is_unlooked():
    assert care.unlooked(Answer("right", 2000, on_images_ms=100, input="mouse"))
    assert not care.unlooked(Answer("right", 2000, on_images_ms=300, input="mouse"))      # it rested on them
    assert not care.unlooked(Answer("right", 5000, on_images_ms=0, input="mouse"))        # slow enough to look
    assert not care.unlooked(Answer("right", 2000, on_images_ms=0, input="keyboard"))     # eyes, not the pointer
    assert not care.unlooked(Answer("right", 2000, on_images_ms=0, input="touch"))        # no hover on a phone
    assert not care.unlooked(Answer("right", 2000))                                       # saved before tracking


def test_streaks_need_twenty_looks_right_or_four_of_one_mistake():
    assert not any(care.in_streak(["right"] * 19))
    assert all(care.in_streak(["right"] * 20))
    assert not any(care.in_streak(["too_much"] * 3 + ["right"]))
    assert care.in_streak(["right", "too_little", "too_little", "too_little", "too_little"]) == [False] + [True] * 4
    assert not any(care.in_streak(["too_much", "too_little"] * 4))     # mistakes of two kinds are not one run


def test_the_summary_counts_careful_answers_and_the_pointer_habits():
    answers = [
        Answer("right", 4000, on_images_ms=1800, travel_px=600, pauses=3, input="mouse"),
        Answer("too_much", 5200, on_images_ms=2500, travel_px=900, pauses=4, input="mouse"),
        Answer("right", 900, on_images_ms=0, travel_px=30, pauses=0, input="mouse"),           # too fast, unlooked
        Answer("right", 3500, on_images_ms=0, travel_px=0, pauses=0, input="keyboard"),        # fine: keyboard
    ]
    s = care.summary(answers)
    assert (s["checks"], s["careful"], s["care_share"]) == (4, 3, 0.75)
    assert (s["too_fast"], s["unlooked"], s["in_streaks"]) == (1, 1, 0)
    assert s["pointer_checks"] == 3 and s["on_pictures_share"] == round(2 / 3, 4)
    assert s["median_travel_px"] == 315 and s["median_pauses"] == 1.5
    assert s["longest_run"] == {"answer": "right", "length": 2}


def test_an_empty_record_has_no_score():
    s = care.summary([])
    assert s["checks"] == 0 and s["care_share"] is None and s["longest_run"] is None
    assert s["on_pictures_share"] is None and s["median_travel_px"] is None
