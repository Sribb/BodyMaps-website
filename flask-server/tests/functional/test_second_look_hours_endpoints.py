"""Volunteer hours through the Flask test client, behind the real access policy: the volunteer's own hours page, the
accuracy bar that unlocks it, the code on the printed record, and the public page that checks a code."""

import pytest

from tests.functional.test_second_look_endpoints import (  # noqa: F401  (client is a fixture)
    add_item, client, sign_in, sign_up, trusted_crowd, volunteer, vote, world,
)

CREDIT_KEYS = {"checks_done", "credited_checks", "rushed_checks", "standard_seconds", "fast_seconds", "counted_ms",
               "hours", "first_check_on", "last_check_on", "unlocked"}
RECORD_KEYS = CREDIT_KEYS | {"volunteer", "gold_answered", "gold_correct", "gold_share", "bar", "code", "milestones",
                             "impact", "care"}
PUBLIC_KEYS = CREDIT_KEYS | {"nickname", "code", "bar"}


def golds(client, n, *, broken_every=2):
    """n gold checks across cases 40.., every other one broken."""
    return [add_item(client, case=40 + i, structure="liver", variant="spill" if i % broken_every else "original",
                     gold=True) for i in range(n)]


def answer_golds(client, vid, ids, *, right_count, elapsed_ms=4000):
    """Answer the given gold checks, the first right_count correctly and the rest wrongly."""
    from models.engine import session_scope
    from models.second_look import SecondLookItem
    with session_scope() as s:
        truth = {i: s.get(SecondLookItem, i).truth for i in ids}
    for k, item_id in enumerate(ids):
        correct = truth[item_id]
        wrong = "right" if correct != "right" else "too_much"
        assert vote(client, vid, item_id, correct if k < right_count else wrong,
                    elapsed_ms=elapsed_ms).status_code == 201


def hours_of(client, vid):
    r = client.get(f"/api/second-look/volunteers/{vid}/hours")
    assert r.status_code == 200, r.get_json()
    return r.get_json()["record"]


def test_a_new_volunteer_has_a_locked_record_and_no_code(client):
    world(client)
    vid = volunteer(client)
    rec = hours_of(client, vid)
    assert set(rec) == RECORD_KEYS
    assert rec["volunteer"] == {"id": vid, "nickname": "Ana"}
    assert (rec["checks_done"], rec["counted_ms"], rec["hours"]) == (0, 0, 0.0)
    assert rec["unlocked"] is False and rec["code"] is None
    assert rec["gold_share"] is None
    assert rec["bar"] == {"min_gold": 5, "min_share": 0.7, "gold_every": 5}
    assert (rec["standard_seconds"], rec["fast_seconds"]) == (5.0, 1.5)    # the default before anyone has checked
    assert rec["care"]["checks"] == 0 and rec["care"]["care_share"] is None
    assert rec["impact"] == {"cases_checked": 0, "problems_confirmed": 0, "cases_sent_to_expert": 0}
    assert [m["reached"] for m in rec["milestones"]] == [False, False, False]


def test_careful_answers_unlock_the_record_with_a_code_that_stays_the_same(client):
    world(client)
    ids = golds(client, 5)
    vid = volunteer(client)
    answer_golds(client, vid, ids[:4], right_count=4)
    assert hours_of(client, vid)["unlocked"] is False          # four test checks are not enough yet

    answer_golds(client, vid, ids[4:], right_count=1, elapsed_ms=10 * 60 * 1000)
    rec = hours_of(client, vid)
    assert rec["unlocked"] is True
    assert (rec["gold_answered"], rec["gold_correct"], rec["gold_share"]) == (5, 5, 1.0)
    assert rec["checks_done"] == 5 and rec["credited_checks"] == 5
    assert rec["standard_seconds"] == 4.0                        # the median: the ten-minute check doesn't drag it up
    assert rec["counted_ms"] == 5 * 4000                         # so it earns what any careful check earns
    assert rec["hours"] == round(20_000 / 3_600_000, 2)
    assert rec["first_check_on"] and rec["last_check_on"]
    code = rec["code"]
    assert code and len(code) == 14 and code.count("-") == 2
    assert hours_of(client, vid)["code"] == code


def test_a_careless_volunteer_stays_locked(client):
    world(client)
    ids = golds(client, 10)
    vid = volunteer(client)
    answer_golds(client, vid, ids, right_count=6)                  # 60%
    rec = hours_of(client, vid)
    assert rec["unlocked"] is False and rec["code"] is None
    assert rec["checks_done"] == 10 and rec["counted_ms"] == 40_000   # the time is still shown, just not confirmed


def test_hours_belong_to_the_volunteers_own_account(client):
    world(client)
    vid = volunteer(client)
    sign_up(client, "other@b.com")
    sign_in(client, "other@b.com")
    assert client.get(f"/api/second-look/volunteers/{vid}/hours").status_code == 404
    assert client.get("/api/second-look/volunteers/nope/hours").status_code == 404
    client.post("/api/auth/logout")
    assert client.get(f"/api/second-look/volunteers/{vid}/hours").status_code == 401


def test_anyone_can_check_a_code_and_sees_only_the_record(client):
    world(client)
    ids = golds(client, 5)
    vid = volunteer(client, "Sky")
    answer_golds(client, vid, ids, right_count=5)
    code = hours_of(client, vid)["code"]
    client.post("/api/auth/logout")

    for typed in (code, code.lower(), code.replace("-", " ")):
        r = client.get(f"/api/second-look/verify/{typed}")
        assert r.status_code == 200, typed
        rec = r.get_json()["record"]
        assert set(rec) == PUBLIC_KEYS
        assert rec["nickname"] == "Sky" and rec["code"] == code and rec["unlocked"] is True
        assert rec["checks_done"] == 5 and rec["counted_ms"] == 20_000


@pytest.mark.parametrize("typed", ["ABCD-EFGH-JKLM", "not-a-code", "0000-0000-0000"])
def test_unknown_and_malformed_codes_are_404(client, typed):
    world(client)
    client.post("/api/auth/logout")
    r = client.get(f"/api/second-look/verify/{typed}")
    assert r.status_code == 404
    assert r.get_json() == {"error": "No record matches this code.", "reason": "no_such_record"}


def test_a_record_that_drops_below_the_bar_shows_as_not_confirmed(client):
    world(client)
    ids = golds(client, 10)
    vid = volunteer(client)
    answer_golds(client, vid, ids[:5], right_count=5)
    code = hours_of(client, vid)["code"]
    answer_golds(client, vid, ids[5:], right_count=0)            # 5 of 10 right: below 70%
    assert hours_of(client, vid)["unlocked"] is False
    assert hours_of(client, vid)["code"] is None                  # the page hides it while locked
    client.post("/api/auth/logout")
    rec = client.get(f"/api/second-look/verify/{code}").get_json()["record"]
    assert rec["unlocked"] is False                               # the counselor sees it is not confirmed


def test_verify_is_rate_limited_per_ip(client, monkeypatch):
    import api.second_look_blueprint as sl_bp
    world(client)
    client.post("/api/auth/logout")
    monkeypatch.setenv("SECOND_LOOK_VERIFY_PER_MIN", "3")
    sl_bp._verify_limiter.reset()
    statuses = [client.get("/api/second-look/verify/ABCD-EFGH-JKLM").status_code for _ in range(5)]
    assert statuses == [404, 404, 404, 429, 429]
    sl_bp._verify_limiter.reset()


def test_impact_counts_problems_the_crowd_confirmed_and_cases_sent_to_an_expert(client):
    annotator, items = world(client)
    # Three trusted testers flag the broken liver in case 5 and say the rest look right.
    vids = trusted_crowd(client, items, answers={"broken5": "too_much", "right5": "right", "right6": "right"})
    rec = hours_of(client, vids[0])
    assert rec["impact"] == {"cases_checked": 4, "problems_confirmed": 1, "cases_sent_to_expert": 0}

    sign_in(client, "manager@b.com")
    assert client.post("/api/second-look/handoff", json={"assignee_id": annotator}).status_code == 200
    sign_in(client, "volunteer@b.com")
    assert hours_of(client, vids[0])["impact"]["cases_sent_to_expert"] == 1
