"""End-to-end tests for Second Look through a Flask test client, behind the real deny-by-default access policy.

Who may do what (a session for everything, the volunteer's own account for its answers, an annotation manager for
the review, report and hand-off), what the check loop may never reveal, how answers are validated, and that a
hand-off turns each flagged case into one ordinary flagged assignment.
"""

import importlib
import json
import uuid

import pytest
from PIL import Image

ANSWER_KEYS = {"id", "case_number", "structure", "structure_label", "plain_explanation", "where", "images",
               "reference_url"}
CHECKED = ("liver", "spleen", "kidney_left", "kidney_right", "stomach", "gall_bladder", "pancreas")
PRACTICE = (("original", "liver"), ("spill", "kidney_left"), ("missing", "kidney_right"), ("original", "stomach"),
            ("fragment", "spleen"), ("missing", "gall_bladder"))
SECRETS = ("truth", "variant", "is_gold", "changed_image_index")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'second_look.db'}")
    monkeypatch.setenv("SECOND_LOOK_PATH", str(tmp_path / "pictures"))
    monkeypatch.setenv("BODYMAPS_LOCAL_AUTO_SIGNIN", "false")
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)

    import constants
    importlib.reload(constants)
    import models.engine as engine
    importlib.reload(engine)
    import models.second_look  # noqa: F401
    import services.auth_store as auth_store
    importlib.reload(auth_store)
    import services.role_store as role_store
    importlib.reload(role_store)
    import services.assignment_store as assignment_store
    importlib.reload(assignment_store)
    import services.second_look_store as sl_store
    importlib.reload(sl_store)
    import services.second_look_review as sl_review
    importlib.reload(sl_review)
    import services.second_look_guide as sl_guide
    importlib.reload(sl_guide)
    import services.second_look_hours as sl_hours
    importlib.reload(sl_hours)
    import api.auth as auth_mod
    importlib.reload(auth_mod)
    import api.auth_blueprint as auth_bp
    importlib.reload(auth_bp)
    import api.assignments_blueprint as asg_bp
    importlib.reload(asg_bp)
    import api.second_look_blueprint as sl_bp
    importlib.reload(sl_bp)
    from api.access_policy import install_access_policy

    engine.reset_engine_for_tests()
    engine.create_all()
    auth_store.ensure_system_user()

    from flask import Flask
    app = Flask(__name__)
    app.register_blueprint(auth_bp.auth_blueprint, url_prefix="/api")
    app.register_blueprint(asg_bp.assignments_blueprint, url_prefix="/api")
    app.register_blueprint(sl_bp.second_look_blueprint, url_prefix="/api")
    install_access_policy(app)
    with app.test_client() as c:
        c.pictures = tmp_path / "pictures"
        yield c
    engine.reset_engine_for_tests()


# ---- helpers ----------------------------------------------------------------------------------------------------

def sign_up(client, email, role=None):
    uid = client.post("/api/auth/register", json={"email": email, "password": "password1"}).get_json()["user"]["id"]
    if role:
        from services import role_store
        role_store.grant(uid, role)
    return uid


def sign_in(client, email):
    client.post("/api/auth/login", json={"email": email, "password": "password1"})


def add_item(client, *, case, structure="liver", variant="original", gold=False, tutorial=False):
    """One check row plus three small pictures under the server's picture folder. A broken practice item also gets
    its correct-outline pictures in the guide folder and a marker, as the generator makes them."""
    from models.engine import session_scope
    from models.second_look import SecondLookItem
    from services.second_look_planting import TRUTH
    item_id = str(uuid.uuid4())
    paths = []
    for k in range(3):
        rel = f"test/{item_id}/{k}.png"
        (client.pictures / "test" / item_id).mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), (k * 40, 0, 0)).save(client.pictures / rel)
        paths.append(rel)
    correct, marker = None, None
    if tutorial and variant != "original":
        (client.pictures / "guide").mkdir(parents=True, exist_ok=True)
        correct = [f"guide/practice_{item_id}_{k}.png" for k in range(3)]
        for rel in correct:
            Image.new("RGB", (8, 8), (0, 90, 0)).save(client.pictures / rel)
        marker = {"image_index": 1, "x": 0.4, "y": 0.6, "r": 0.1}
    with session_scope() as s:
        s.add(SecondLookItem(
            id=item_id, batch="test", case_number=case, case_id=f"PanTS_{case:08d}", structure=structure,
            variant=variant, truth=TRUTH[variant], is_gold=gold, is_tutorial=tutorial, slices=[30, 20, 10],
            changed_image_index=None if variant == "original" else 1, image_paths=paths,
            explanation="Look closely." if tutorial else None, correct_image_paths=correct, marker=marker,
        ))
    return item_id


def tutorial_set(client):
    """The six practice items, made in the generator's order."""
    return [add_item(client, case=31, structure=structure, variant=variant, tutorial=True)
            for variant, structure in PRACTICE]


def make_guide(client, structures=CHECKED):
    """A guide folder as the generator writes it: one map, an organ card per structure and three mistakes."""
    folder = client.pictures / "guide"
    folder.mkdir(parents=True, exist_ok=True)
    names = ["map_1"] + [f"organ_{s}_{kind}" for s in structures for kind in ("plain", "outlined")]
    names += [f"mistake_{v}_{kind}" for v in ("spill", "fragment", "missing") for kind in ("correct", "broken")]
    for name in names:
        Image.new("RGB", (8, 8), (90, 0, 90)).save(folder / f"{name}.png")
    (client.pictures / "outside.png").write_bytes(b"not part of the guide")
    (folder / "guide.json").write_text(json.dumps({
        "case_number": 31,
        "maps": [{"file": "map_1.png", "legend": [{"structure": s, "color": "#F97316"} for s in structures]}],
        "structures": [{"structure": s, "plain": f"organ_{s}_plain.png", "outlined": f"organ_{s}_outlined.png"}
                       for s in structures],
        "mistakes": [{"variant": v, "answer": a, "structure": st, "correct": f"mistake_{v}_correct.png",
                      "broken": f"mistake_{v}_broken.png", "marker": {"x": 0.5, "y": 0.5, "r": 0.12}}
                     for v, a, st in (("spill", "too_much", "spleen"), ("fragment", "too_much", "kidney_right"),
                                      ("missing", "too_little", "kidney_left"))],
    }))


def volunteer(client, nickname="Ana", tutorial_done=True):
    vid = client.post("/api/second-look/volunteers", json={"nickname": nickname}).get_json()["volunteer"]["id"]
    if tutorial_done:
        assert client.post(f"/api/second-look/volunteers/{vid}/tutorial-done").get_json() == {"ok": True}
    return vid


def vote(client, vid, item_id, answer="right", tap=None, elapsed_ms=4000, pointer=None):
    body = {"volunteer_id": vid, "item_id": item_id, "answer": answer, "tap": tap, "elapsed_ms": elapsed_ms}
    if pointer is not None:
        body["pointer"] = pointer
    return client.post("/api/second-look/votes", json=body)


def world(client):
    """A manager, an annotator and a volunteer account; items in three cases plus two gold checks."""
    from services import role_store
    sign_up(client, "manager@b.com", role_store.ROLE_ANNOTATION_MANAGER)
    annotator = sign_up(client, "annotator@b.com", role_store.ROLE_ANNOTATOR)
    sign_up(client, "volunteer@b.com")
    items = {
        "broken5": add_item(client, case=5, structure="liver", variant="spill"),
        "right5": add_item(client, case=5, structure="spleen"),
        "right6": add_item(client, case=6, structure="kidney_left"),
        "missing7": add_item(client, case=7, structure="pancreas", variant="missing"),
        "gold_right": add_item(client, case=8, structure="stomach", gold=True),
        "gold_broken": add_item(client, case=9, structure="liver", variant="fragment", gold=True),
    }
    tutorial_set(client)
    make_guide(client)
    sign_in(client, "volunteer@b.com")
    return annotator, items


def trusted_crowd(client, items, n=3, answers=None):
    """n volunteers who answer both gold checks correctly (weight ln 3 each), then the given answers."""
    vids = []
    for i in range(n):
        vid = volunteer(client, f"Tester {i + 1}")
        vote(client, vid, items["gold_right"], "right", elapsed_ms=3000)
        vote(client, vid, items["gold_broken"], "too_much", elapsed_ms=5000)
        for key, answer in (answers or {}).items():
            tap = {"image_index": 1, "x": 0.25, "y": 0.5} if answer != "right" else None
            assert vote(client, vid, items[key], answer, tap=tap, elapsed_ms=4000).status_code == 201
        vids.append(vid)
    return vids


# ---- who gets in ------------------------------------------------------------------------------------------------

def test_signed_out_is_401_everywhere(client):
    world(client)
    client.post("/api/auth/logout")
    calls = [("post", "/api/second-look/volunteers"), ("get", "/api/second-look/volunteers/x"),
             ("get", "/api/second-look/tutorial"), ("post", "/api/second-look/volunteers/x/tutorial-done"),
             ("get", "/api/second-look/next?volunteer_id=x"), ("post", "/api/second-look/votes"),
             ("get", "/api/second-look/items/x/images/0.png"), ("get", "/api/second-look/review"),
             ("get", "/api/second-look/pilot-report"), ("post", "/api/second-look/handoff"),
             ("get", "/api/second-look/guide"), ("get", "/api/second-look/guide/images/map_1.png")]
    for method, path in calls:
        assert getattr(client, method)(path, json={}).status_code == 401, path


def test_only_a_manager_sees_the_review_report_and_handoff(client):
    world(client)
    for path in ("/api/second-look/review", "/api/second-look/pilot-report"):
        assert client.get(path).status_code == 403
    assert client.post("/api/second-look/handoff", json={"assignee_id": "x"}).status_code == 403
    sign_in(client, "annotator@b.com")
    assert client.get("/api/second-look/review").status_code == 403
    sign_in(client, "manager@b.com")
    assert client.get("/api/second-look/review").status_code == 200
    assert client.get("/api/second-look/pilot-report").status_code == 200


def test_a_volunteer_belongs_to_its_account(client):
    world(client)
    vid = volunteer(client)
    sign_in(client, "annotator@b.com")
    other = volunteer(client, "Ben")
    for path in (f"/api/second-look/volunteers/{vid}", f"/api/second-look/next?volunteer_id={vid}"):
        assert client.get(path).status_code == 404
    assert client.post(f"/api/second-look/volunteers/{vid}/tutorial-done").status_code == 404
    assert client.get("/api/second-look/next?volunteer_id=" + str(uuid.uuid4())).status_code == 404
    assert client.get(f"/api/second-look/volunteers/{other}").status_code == 200


# ---- volunteers and the tutorial --------------------------------------------------------------------------------

@pytest.mark.parametrize("nickname", ["", "   ", "x" * 41, 7, None, ["Ana"]])
def test_bad_nicknames_are_refused(client, nickname):
    world(client)
    r = client.post("/api/second-look/volunteers", json={"nickname": nickname})
    assert r.status_code == 400 and r.get_json()["reason"] == "bad_nickname"


def test_joining_and_the_volunteer_record(client):
    world(client)
    r = client.post("/api/second-look/volunteers", json={"nickname": "  Ana   B  "})
    assert r.status_code == 201
    v = r.get_json()["volunteer"]
    assert set(v) == {"id", "nickname", "tutorial_done"} and v["nickname"] == "Ana B" and v["tutorial_done"] is False
    assert client.post("/api/second-look/volunteers", json={"nickname": "x" * 40}).status_code == 201
    record = client.get(f"/api/second-look/volunteers/{v['id']}").get_json()["volunteer"]
    assert record == {"id": v["id"], "nickname": "Ana B", "tutorial_done": False, "checks_done": 0,
                      "gold_answered": 0, "accuracy": 0.5}


def test_checks_wait_until_the_tutorial_is_done(client):
    _, items = world(client)
    vid = volunteer(client, tutorial_done=False)
    r = client.get(f"/api/second-look/next?volunteer_id={vid}")
    assert r.status_code == 409 and r.get_json()["reason"] == "tutorial_needed"
    assert vote(client, vid, items["right6"]).status_code == 409
    client.post(f"/api/second-look/volunteers/{vid}/tutorial-done")
    assert client.get(f"/api/second-look/next?volunteer_id={vid}").status_code == 200


# ---- the check loop ---------------------------------------------------------------------------------------------

def test_next_never_leaks_the_answer_and_serves_each_check_once(client):
    _, items = world(client)
    vid = volunteer(client)
    tutorial_ids = {i["id"] for i in client.get("/api/second-look/tutorial").get_json()["items"]}
    served = []
    for _ in range(len(items) + 1):
        r = client.get(f"/api/second-look/next?volunteer_id={vid}")
        payload = r.get_json()
        assert r.status_code == 200 and payload["progress"] == {"done": len(served)}
        if payload["item"] is None:
            break
        item = payload["item"]
        assert set(item) == ANSWER_KEYS
        raw = r.get_data(as_text=True)
        assert not any(secret in raw for secret in SECRETS)
        assert item["images"] == [f"/api/second-look/items/{item['id']}/images/{k}.png" for k in range(3)]
        assert item["plain_explanation"]
        served.append(item["id"])
        assert vote(client, vid, item["id"], "right").get_json() == {"ok": True, "progress": {"done": len(served)}}
    assert sorted(served) == sorted(items.values())
    assert not tutorial_ids & set(served)


def test_about_one_check_in_five_is_gold(client):
    world(client)
    from models.engine import session_scope
    from models.second_look import SecondLookItem
    for n in range(20):
        add_item(client, case=20 + n, structure="liver")
    vid = volunteer(client)
    for _ in range(10):
        item = client.get(f"/api/second-look/next?volunteer_id={vid}").get_json()["item"]
        vote(client, vid, item["id"], "right")
    with session_scope() as s:
        from models.second_look import SecondLookVote
        golds = s.query(SecondLookItem).join(SecondLookVote, SecondLookVote.item_id == SecondLookItem.id).filter(
            SecondLookVote.volunteer_id == vid, SecondLookItem.is_gold.is_(True)).count()
    assert golds == 2           # exactly one in each run of five


def test_next_finishes_checks_that_already_have_votes_before_starting_new_ones(client):
    _, items = world(client)
    first = volunteer(client, "First")
    for key in ("broken5", "right5", "right6"):
        vote(client, first, items[key], "right")
    second = volunteer(client, "Second")
    golds = {items["gold_right"], items["gold_broken"]}
    for _ in range(3):                      # the first regular check served, past any gold one
        item = client.get(f"/api/second-look/next?volunteer_id={second}").get_json()["item"]
        if item["id"] not in golds:
            break
        vote(client, second, item["id"], "right")
    assert item["id"] in {items["broken5"], items["right5"], items["right6"]}


def _serve_run(pool: dict[str, list], volunteer_id: str, stop_after: int) -> None:
    """One volunteer answering stop_after checks from pool {item id: [is_gold, votes]} through pick_next."""
    from services.second_look_store import pick_next
    answered: set[str] = set()
    while len(answered) < stop_after:
        candidates = [(i, g, n) for i, (g, n) in pool.items() if i not in answered]
        chosen = pick_next(volunteer_id, len(answered), candidates)
        if chosen is None:
            return
        pool[chosen][1] += 1
        answered.add(chosen)


def test_pick_next_regular_checks_fill_to_quorum_and_gold_ones_spread():
    from services.second_look_scoring import MIN_VOTES
    from services.second_look_store import pick_next
    regular = [("a0", False, 0), ("a1", False, 1), ("a2", False, MIN_VOTES - 1),
               ("a3", False, MIN_VOTES), ("a5", False, MIN_VOTES + 2)]
    assert pick_next("v", 0, regular) == "a2"                    # closest to the quorum
    assert pick_next("v", 0, regular[3:]) == "a3"                # all counted: fewest votes first
    assert pick_next("v", 0, [("g0", True, 0), ("g4", True, 4)]) == "g0"
    assert pick_next("v", 0, []) is None


def test_volunteers_who_stop_partway_still_finish_checks():
    """The real pilot: testers stop around 30 checks. Three of them, 25 checks each, must leave whole checks counted."""
    from services.second_look_scoring import MIN_VOTES
    pool = {f"r{i}": [False, 0] for i in range(60)} | {f"g{i}": [True, 0] for i in range(14)}
    for person in range(MIN_VOTES):
        _serve_run(pool, f"tester-{person}", stop_after=25)
    regular_votes = [n for g, n in pool.values() if not g]
    assert sum(n >= MIN_VOTES for n in regular_votes) == 20      # 20 regular checks each (5 of 25 are gold)
    assert max(regular_votes) == MIN_VOTES


def test_two_spread_out_testers_then_two_more_finish_their_checks():
    """Where the pilot stood on 2026-12-03: two testers' 53 regular votes on 53 different checks, none counted.
    Two more testers who each stop at 30 checks must bring their shared checks to the quorum."""
    from services.second_look_scoring import MIN_VOTES
    pool = {f"r{i}": [False, 1 if i < 53 else 0] for i in range(60)} | {f"g{i}": [True, 0] for i in range(14)}
    for person in ("third", "fourth"):
        _serve_run(pool, person, stop_after=30)
    counted = sum(n >= MIN_VOTES for g, n in pool.values() if not g)
    assert counted == 24                                         # 24 of each 30 are regular, the same 24 for both


@pytest.mark.parametrize("change,reason", [
    ({"answer": "maybe"}, "bad_answer"), ({"answer": None}, "bad_answer"),
    ({"tap": {"image_index": 3, "x": 0.5, "y": 0.5}}, "bad_tap"),
    ({"tap": {"image_index": 0, "x": 1.5, "y": 0.5}}, "bad_tap"),
    ({"tap": {"image_index": 0, "x": -0.1, "y": 0.5}}, "bad_tap"),
    ({"tap": {"image_index": True, "x": 0.5, "y": 0.5}}, "bad_tap"),
    ({"tap": {"image_index": 0, "x": "0.5", "y": 0.5}}, "bad_tap"),
    ({"tap": [0, 0.5, 0.5]}, "bad_tap"),
    ({"elapsed_ms": -1}, "bad_elapsed"), ({"elapsed_ms": "fast"}, "bad_elapsed"),
    ({"item_id": None}, "bad_item"), ({"volunteer_id": 12}, "bad_volunteer"),
])
def test_bad_votes_are_refused(client, change, reason):
    _, items = world(client)
    body = {"volunteer_id": volunteer(client), "item_id": items["right6"], "answer": "too_much",
            "tap": {"image_index": 2, "x": 0.0, "y": 1.0}, "elapsed_ms": 4100, **change}
    r = client.post("/api/second-look/votes", json=body)
    assert r.status_code == 400 and r.get_json()["reason"] == reason


def test_a_vote_with_a_tap_is_stored_and_a_repeat_is_409(client):
    _, items = world(client)
    vid = volunteer(client)
    r = vote(client, vid, items["broken5"], "too_much", tap={"image_index": 1, "x": 0.3, "y": 0.7})
    assert r.status_code == 201 and r.get_json() == {"ok": True, "progress": {"done": 1}}
    again = vote(client, vid, items["broken5"], "right")
    assert again.status_code == 409 and again.get_json()["reason"] == "repeat_vote"
    assert vote(client, vid, items["right5"], "right", elapsed_ms=None).status_code == 201


def test_votes_on_tutorial_unknown_or_foreign_items_are_refused(client):
    _, items = world(client)
    vid = volunteer(client)
    tutorial_id = client.get("/api/second-look/tutorial").get_json()["items"][0]["id"]
    assert vote(client, vid, tutorial_id).get_json()["reason"] == "tutorial_item"
    assert vote(client, vid, str(uuid.uuid4())).status_code == 404
    sign_in(client, "annotator@b.com")
    assert vote(client, vid, items["right6"]).status_code == 404


def test_pictures_are_served_to_signed_in_users_only(client):
    _, items = world(client)
    r = client.get(f"/api/second-look/items/{items['right6']}/images/2.png")
    assert r.status_code == 200 and r.mimetype == "image/png" and r.data[:4] == b"\x89PNG"
    assert client.get(f"/api/second-look/items/{items['right6']}/images/3.png").status_code == 404
    assert client.get(f"/api/second-look/items/{uuid.uuid4()}/images/0.png").status_code == 404
    client.post("/api/auth/logout")
    assert client.get(f"/api/second-look/items/{items['right6']}/images/0.png").status_code == 401


def test_picture_urls_carry_a_base_path_when_the_site_has_one():
    from flask import Flask
    import api.second_look_blueprint as sl_bp
    app = Flask(__name__)
    app.register_blueprint(sl_bp.second_look_blueprint, url_prefix="/bodymaps/api")
    with app.test_request_context("/"):
        assert sl_bp._image_urls("abc") == [f"/bodymaps/api/second-look/items/abc/images/{k}.png" for k in range(3)]


def test_a_picture_path_cannot_leave_the_picture_folder(client):
    _, items = world(client)
    from models.engine import session_scope
    from models.second_look import SecondLookItem
    with session_scope() as s:
        s.get(SecondLookItem, items["right6"]).image_paths = ["../second_look.db", "/etc/hosts", "test/x/2.png"]
    for k in range(3):
        assert client.get(f"/api/second-look/items/{items['right6']}/images/{k}.png").status_code == 404


# ---- review, report and hand-off --------------------------------------------------------------------------------

def test_review_ranks_by_crowd_concern(client):
    _, items = world(client)
    trusted_crowd(client, items, answers={"broken5": "too_much", "right5": "right", "right6": "right"})
    sign_in(client, "manager@b.com")
    review = client.get("/api/second-look/review").get_json()
    assert review["settings"] == {"threshold": 0.34, "min_votes": 3}
    top = review["items"][0]
    assert top["id"] == items["broken5"] and top["concern"] == 1.0 and top["flagged"] is True
    assert top["votes"] == 3 and top["answers"] == {"right": 0, "too_much": 3, "too_little": 0}
    assert top["taps"] == [{"image_index": 1, "x": 0.25, "y": 0.5}] * 3
    assert top["image_urls"] == [f"/api/second-look/items/{top['id']}/images/{k}.png" for k in range(3)]
    assert not any(secret in json.dumps(review["items"]) for secret in ("truth", "variant", "changed_image_index"))
    cases = {c["case_number"]: c for c in review["cases"]}
    assert set(cases) == {5, 6, 7}                       # gold-only cases are not cases to review
    assert cases[5]["flagged"] and cases[5]["concern"] == 1.0 and cases[5]["structures"] == ["Liver", "Spleen"]
    assert not cases[6]["flagged"] and cases[7]["concern"] is None
    assert review["cases"][0]["case_number"] == 5
    weights = {v["nickname"]: v for v in review["volunteers"]}
    assert weights["Tester 1"]["accuracy"] == 0.75 and weights["Tester 1"]["weight"] == pytest.approx(1.0986, abs=1e-4)
    care = weights["Tester 1"]["care"]                   # five unhurried answers with no pointer data: all careful
    assert (care["checks"], care["careful"], care["care_share"], care["too_fast"]) == (5, 5, 1.0, 0)


def test_pilot_report_scores_against_the_planted_truth(client):
    _, items = world(client)
    # broken5 is caught, right6 is wrongly flagged, right5 is fine, missing7 has too few votes to count
    trusted_crowd(client, items, answers={"broken5": "too_much", "right5": "right", "right6": "too_little"})
    sign_in(client, "manager@b.com")
    report = client.get("/api/second-look/pilot-report").get_json()
    assert {k: report[k] for k in ("items_evaluated", "broken_items", "caught", "missed", "false_flags",
                                   "catch_rate", "false_flag_rate", "cases_total", "cases_flagged",
                                   "expert_open_share")} == {
        "items_evaluated": 3, "broken_items": 1, "caught": 1, "missed": 0, "false_flags": 1, "catch_rate": 1.0,
        "false_flag_rate": 0.5, "cases_total": 2, "cases_flagged": 2, "expert_open_share": 1.0}
    assert report["median_seconds_per_check"] == 4.0
    # each tester: 2 gold right, then broken5 right, right5 right, right6 wrong -> 4 of 5 on every non-tutorial check
    assert len(report["per_volunteer"]) == 3
    tester = report["per_volunteer"][0]
    assert set(tester) == {"volunteer_id", "nickname", "checks", "correct", "accuracy"}
    assert (tester["nickname"], tester["checks"], tester["correct"], tester["accuracy"]) == ("Tester 1", 5, 4, 0.8)


def test_pilot_report_on_a_volunteer_with_no_checks(client):
    world(client)
    volunteer(client, "Idle")
    sign_in(client, "manager@b.com")
    idle = client.get("/api/second-look/pilot-report").get_json()["per_volunteer"][0]
    assert (idle["checks"], idle["correct"], idle["accuracy"]) == (0, 0, None)


def test_handoff_makes_one_flagged_assignment_per_flagged_case(client):
    annotator, items = world(client)
    trusted_crowd(client, items, answers={"broken5": "too_much", "right5": "right", "right6": "right",
                                          "missing7": "too_little"})
    sign_in(client, "manager@b.com")
    r = client.post("/api/second-look/handoff", json={"assignee_id": annotator})
    assert r.status_code == 200
    created = r.get_json()["created"]
    assert [c["case_number"] for c in created] == [5, 7]
    assert client.post("/api/second-look/handoff", json={"assignee_id": annotator}).get_json() == {"created": []}

    review = client.get("/api/second-look/review").get_json()
    cases = {c["case_number"]: c for c in review["cases"]}
    assert cases[5]["handed_out"] and cases[7]["handed_out"] and not cases[6]["handed_out"]
    by_id = {i["id"]: i for i in review["items"]}
    assert by_id[items["broken5"]]["handed_out_assignment_id"] == created[0]["assignment_id"]

    sign_in(client, "annotator@b.com")
    mine = {a["start"]: a for a in client.get("/api/assignments/mine").get_json()["assignments"]}
    assert set(mine) == {5, 7}
    five = mine[5]
    assert (five["start"], five["end"], five["flagged"], five["marks"]) == (5, 5, 1, {"5": "flagged"})
    assert five["task"] == "Second Look: Liver"
    assert "3 said covers too much" in five["note"] and "picture 2 at 25% across and 50% down" in five["note"]
    assert "—" not in five["note"] and "–" not in five["note"]


def test_handoff_names_the_slices_as_the_case_viewer_numbers_them(client, tmp_path, monkeypatch):
    """Case 5's scan is stored head first (LAI), so its z runs opposite to the closest-canonical order the items keep:
    shown slices 30, 20 and 10 of 40 are the viewer's slices 10, 20 and 30. Case 7 has no scan on the server, so its
    note says how to count instead of giving a number that could be wrong."""
    import nibabel as nib
    import numpy as np
    import services.second_look_review as sl_review

    pants = tmp_path / "pants"
    folder = pants / "image_only" / "PanTS_00000005"
    folder.mkdir(parents=True)
    lai = np.array([[-0.8, 0, 0, 40], [0, 0.8, 0, -60], [0, 0, -2.5, 250], [0, 0, 0, 1]])
    nib.save(nib.Nifti1Image(np.zeros((3, 4, 40), np.int16), lai), str(folder / "ct.nii.gz"))
    monkeypatch.setattr(sl_review.Constants, "PANTS_PATH", str(pants))

    annotator, items = world(client)
    trusted_crowd(client, items, answers={"broken5": "too_much", "missing7": "too_little"})
    sign_in(client, "manager@b.com")
    assert [c["case_number"] for c in client.post("/api/second-look/handoff", json={"assignee_id": annotator})
            .get_json()["created"]] == [5, 7]

    sign_in(client, "annotator@b.com")
    notes = {a["start"]: a["note"] for a in client.get("/api/assignments/mine").get_json()["assignments"]}
    assert ("Pictures 1, 2 and 3 are axial slices 10, 20 and 30 of 40 in the case viewer at full resolution."
            in notes[5])
    assert "If the counter's total is not 40, click HD first." in notes[5]
    assert "N minus 30, N minus 20 and N minus 10" in notes[7]
    for note in notes.values():
        assert "counted up from the bottom" not in note
        assert "—" not in note and "–" not in note


def test_handoff_refusals(client):
    annotator, items = world(client)
    trusted_crowd(client, items, answers={"broken5": "too_much", "right6": "right"})
    plain = sign_up(client, "plain@b.com")
    sign_in(client, "manager@b.com")
    for body, reason in (({"assignee_id": plain}, "not_an_annotator"), ({"assignee_id": None}, "bad_assignee"),
                         ({"assignee_id": annotator, "case_numbers": [6]}, "not_flagged"),
                         ({"assignee_id": annotator, "case_numbers": [404]}, "not_flagged"),
                         ({"assignee_id": annotator, "case_numbers": "5"}, "bad_cases"),
                         ({"assignee_id": annotator, "case_numbers": [True]}, "bad_cases")):
        r = client.post("/api/second-look/handoff", json=body)
        assert r.status_code == 400 and r.get_json()["reason"] == reason, body
    assert client.get("/api/assignments?project=jhu").get_json()["assignments"] == []
    ok = client.post("/api/second-look/handoff", json={"assignee_id": annotator, "case_numbers": [5]})
    assert [c["case_number"] for c in ok.get_json()["created"]] == [5]


def test_handoff_of_the_flagged_cases_named_by_the_page(client):
    """The review page sends the flagged cases it shows as not yet handed out, by number."""
    annotator, items = world(client)
    trusted_crowd(client, items, answers={"broken5": "too_much", "right6": "right", "missing7": "too_little"})
    sign_in(client, "manager@b.com")
    cases = client.get("/api/second-look/review").get_json()["cases"]
    wanted = [c["case_number"] for c in cases if c["flagged"] and not c["handed_out"]]
    assert wanted == [5, 7]
    r = client.post("/api/second-look/handoff", json={"assignee_id": annotator, "case_numbers": wanted})
    assert r.status_code == 200 and [c["case_number"] for c in r.get_json()["created"]] == [5, 7]
    again = client.post("/api/second-look/handoff", json={"assignee_id": annotator, "case_numbers": wanted})
    assert again.status_code == 200 and again.get_json() == {"created": []}
    assert all(c["handed_out"] for c in client.get("/api/second-look/review").get_json()["cases"] if c["flagged"])
