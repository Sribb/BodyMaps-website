"""Care signals through the Flask test client: the pointer summary saved with each answer, rushed checks earning no
hours, and the care record on the hours and review pages."""

from tests.functional.test_second_look_endpoints import (  # noqa: F401  (client is a fixture)
    client, sign_in, volunteer, vote, world,
)
from tests.functional.test_second_look_hours_endpoints import answer_golds, golds, hours_of


def stored(item_id, vid):
    from sqlalchemy import select

    from models.engine import session_scope
    from models.second_look import SecondLookVote
    with session_scope() as s:
        v = s.execute(select(SecondLookVote).where(SecondLookVote.item_id == item_id,
                                                   SecondLookVote.volunteer_id == vid)).scalar_one()
        return v.pointer_on_images_ms, v.pointer_travel_px, v.pointer_pauses, v.answer_input


def test_the_pointer_summary_is_saved_with_the_answer(client):
    _, items = world(client)
    vid = volunteer(client)
    pointer = {"on_images_ms": 2400.4, "travel_px": 812, "pauses": 3, "input": "mouse"}
    assert vote(client, vid, items["right5"], pointer=pointer).status_code == 201
    assert stored(items["right5"], vid) == (2400, 812, 3, "mouse")


def test_a_bad_pointer_summary_never_costs_the_answer(client):
    _, items = world(client)
    vid = volunteer(client)
    assert vote(client, vid, items["right5"], pointer="junk").status_code == 201
    assert stored(items["right5"], vid) == (None, None, None, None)
    bad = {"on_images_ms": -5, "travel_px": True, "pauses": float("inf"), "input": "laser"}
    assert vote(client, vid, items["right6"], pointer=bad).status_code == 201
    assert stored(items["right6"], vid) == (None, None, None, None)
    assert vote(client, vid, items["missing7"]).status_code == 201       # no summary at all
    assert stored(items["missing7"], vid) == (None, None, None, None)


def test_rushed_checks_earn_no_hours_and_show_in_the_care_record(client):
    world(client)
    ids = golds(client, 6)
    vid = volunteer(client)
    answer_golds(client, vid, ids[:5], right_count=5, elapsed_ms=4000)
    from models.engine import session_scope
    from models.second_look import SecondLookItem
    with session_scope() as s:
        truth = s.get(SecondLookItem, ids[5]).truth
    glance = {"on_images_ms": 0, "travel_px": 40, "pauses": 0, "input": "mouse"}
    assert vote(client, vid, ids[5], truth, elapsed_ms=800, pointer=glance).status_code == 201
    rec = hours_of(client, vid)
    assert (rec["checks_done"], rec["credited_checks"], rec["rushed_checks"]) == (6, 5, 1)
    assert rec["standard_seconds"] == 4.0 and rec["counted_ms"] == 5 * 4000
    care = rec["care"]
    assert (care["checks"], care["careful"], care["too_fast"], care["unlooked"]) == (6, 5, 1, 1)
    assert care["care_share"] == round(5 / 6, 4)
    assert (care["pointer_checks"], care["on_pictures_share"], care["median_travel_px"]) == (1, 0.0, 40)


def test_managers_see_each_volunteers_care_record(client):
    _, items = world(client)
    vid = volunteer(client, "Quick")
    for key in ("right5", "right6", "missing7", "broken5"):
        assert vote(client, vid, items[key], "too_much", elapsed_ms=600).status_code == 201
    sign_in(client, "manager@b.com")
    rows = {v["nickname"]: v for v in client.get("/api/second-look/review").get_json()["volunteers"]}
    care = rows["Quick"]["care"]
    assert (care["checks"], care["careful"], care["too_fast"], care["in_streaks"]) == (4, 0, 4, 4)
    assert care["longest_run"] == {"answer": "too_much", "length": 4}
