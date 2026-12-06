"""Second Look: volunteers check outlines, managers see which cases need an expert and hand them out.

Routes (registered under <BASE_PATH>/api; every one but /verify needs a session, through api/access_policy.py and
@require_auth):
  POST /second-look/volunteers                    {nickname}                    -> 201 {volunteer}         (signed in)
  GET  /second-look/volunteers/<vid>                                            -> {volunteer + record}    (its account)
  GET  /second-look/volunteers/<vid>/hours                                      -> {record}: hours page    (its account)
  GET  /second-look/verify/<code>                                               -> {record}                (PUBLIC)
  GET  /second-look/tutorial                                                    -> {items: practice}       (signed in)
  GET  /second-look/guide                                                       -> maps, organs, mistakes  (signed in)
  GET  /second-look/guide/images/<name>.png                                     -> a guide picture         (signed in)
  POST /second-look/volunteers/<vid>/tutorial-done                              -> {ok}                    (its account)
  GET  /second-look/next?volunteer_id=                                          -> {item|null, progress}   (its account)
  POST /second-look/votes   {volunteer_id, item_id, answer, tap|null, elapsed_ms} -> 201 {ok, progress}    (its account)
  GET  /second-look/items/<id>/images/<k>.png                                   -> the picture             (signed in)
  GET  /second-look/review                                                      -> ranked items and cases  (manager)
  GET  /second-look/pilot-report                                                -> pilot numbers           (manager)
  POST /second-look/handoff {assignee_id, case_numbers?}                        -> {created}               (manager)

A manager is an owner of the built-in JHU project (services/project_store.py), the same people who hand out cases on
the Assignments page. A volunteer that does not exist and one under another account both answer 404, so volunteer
ids cannot be probed. The check loop never sends the planted truth, the variant, the gold flag or which picture was
changed; only the practice items and the manager's pilot report know them. The guide and each check's reference
picture come from the teaching scan, which is never checked (services/second_look_guide.py).

/verify is the one public route: a school counselor checks a printed hours record by its code, without an account.
It answers only for a code that exists, shows only the record (services/second_look_hours.py), and is limited per IP.
"""

import os


from flask import Blueprint, jsonify, request, send_file, url_for

from api.auth import current_user, require_auth
from api.rate_limit import Limiter
from models.project import DEFAULT_PROJECT_ID
from services import assignment_store, project_store
from services import second_look_guide as guide_store
from services import second_look_hours as hours_store
from services import second_look_review as review_store
from services import second_look_store as store

second_look_blueprint = Blueprint("second_look", __name__)

# Fixed wording for every refusal, keyed by reason; nothing from an exception is echoed back.
_REFUSALS = {
    "bad_nickname": (400, "Choose a nickname of 1 to 40 characters."),
    "bad_answer": (400, "The answer must be right, too_much or too_little."),
    "bad_tap": (400, "A tapped spot needs a picture number 0, 1 or 2 and x and y between 0 and 1."),
    "bad_elapsed": (400, "The time spent must be a number of milliseconds, 0 or more."),
    "bad_item": (400, "Say which check this answer is for."),
    "bad_volunteer": (400, "Say which volunteer is answering."),
    "tutorial_item": (400, "Tutorial examples are not counted as checks."),
    "tutorial_needed": (409, "Finish the tutorial before checking outlines."),
    "repeat_vote": (409, "This volunteer has already answered this check."),
    "bad_assignee": (400, "Choose who should receive the cases."),
    "bad_cases": (400, "The cases must be a list of case numbers."),
    "not_flagged": (400, "Only flagged cases can be sent to an expert."),
}

# /verify takes no session, so it gets a per-IP ceiling (api/rate_limit.py). A code has about 60 bits of randomness, so
# this is about load, not guessing.
VERIFY_WINDOW_S = 60
DEFAULT_VERIFY_MAX = 30
_verify_limiter = Limiter(VERIFY_WINDOW_S)


def verify_max() -> int:
    """Read live, settable with SECOND_LOOK_VERIFY_PER_MIN; 0 turns the ceiling off."""
    try:
        return max(0, int(os.environ.get("SECOND_LOOK_VERIFY_PER_MIN", DEFAULT_VERIFY_MAX)))
    except ValueError:
        return DEFAULT_VERIFY_MAX


# assignment_store refusals that a hand-off can meet, in that module's own words.
_ASSIGNMENT_REFUSALS = {
    "no_such_person": "That account was not found.",
    "not_an_annotator": "Only an annotator can be given cases. Make them an annotator first.",
}


def _body() -> dict:
    raw = request.get_json(silent=True)
    return raw if isinstance(raw, dict) else {}


def _refusal(e: store.SecondLookError):
    status, message = _REFUSALS.get(e.reason, (400, "That request could not be done."))
    return jsonify({"error": message, "reason": e.reason}), status


def _no_volunteer():
    return jsonify({"error": "No such volunteer", "reason": "no_such_volunteer"}), 404


def _image_urls(item_id: str) -> list[str]:
    return [url_for("second_look.item_image", item_id=item_id, k=k) for k in range(store.IMAGES_PER_ITEM)]


def _guide_url(name: str) -> str:
    return url_for("second_look.guide_image", name=name)


def _with_images(item: dict | None) -> dict | None:
    """A check with its three picture URLs and the teaching scan's correct outline of the same organ (or null)."""
    if item is None:
        return None
    reference = guide_store.reference_name(item["structure"])
    return {**item, "images": _image_urls(item["id"]), "reference_url": _guide_url(reference) if reference else None}


def _practice(item: dict) -> dict:
    """A practice item: a check plus its answer, explanation, correct-outline pictures and mistake marker."""
    out = _with_images({k: v for k, v in item.items() if k != "correct_image_paths"})
    paths = item.get("correct_image_paths")
    out["correct_images"] = [_guide_url(guide_store.name_of(p)) for p in paths] if paths else list(out["images"])
    return out


def _manager_gate():
    """None when the caller manages the built-in project, else the response to send."""
    user = current_user()
    if user is None:
        return jsonify({"error": "Authentication required"}), 401
    if not project_store.is_owner(user["id"], DEFAULT_PROJECT_ID):
        return jsonify({"error": "You don't have access to this."}), 403
    return None


# ---- volunteers ------------------------------------------------------------------------------------------------

@second_look_blueprint.route("/second-look/volunteers", methods=["POST"])
@require_auth
def create_volunteer():
    try:
        volunteer = store.create_volunteer(current_user()["id"], _body().get("nickname"))
    except store.SecondLookError as e:
        return _refusal(e)
    return jsonify({"volunteer": volunteer}), 201


@second_look_blueprint.route("/second-look/volunteers/<volunteer_id>", methods=["GET"])
@require_auth
def get_volunteer(volunteer_id: str):
    try:
        return jsonify({"volunteer": store.volunteer_summary(volunteer_id, current_user()["id"])}), 200
    except LookupError:
        return _no_volunteer()


@second_look_blueprint.route("/second-look/volunteers/<volunteer_id>/hours", methods=["GET"])
@require_auth
def volunteer_hours(volunteer_id: str):
    try:
        return jsonify({"record": hours_store.volunteer_hours(volunteer_id, current_user()["id"])}), 200
    except LookupError:
        return _no_volunteer()


@second_look_blueprint.route("/second-look/verify/<code>", methods=["GET"])
def verify_record(code: str):
    """Public: the hours record a printed code belongs to. Unknown and malformed codes get the same 404."""
    if _verify_limiter.over(request.remote_addr or "unknown", verify_max()):
        return jsonify({"error": "Too many checks. Wait a minute and try again.", "reason": "rate_limited"}), 429
    record = hours_store.verify(code)
    if record is None:
        return jsonify({"error": "No record matches this code.", "reason": "no_such_record"}), 404
    return jsonify({"record": record}), 200


@second_look_blueprint.route("/second-look/volunteers/<volunteer_id>/tutorial-done", methods=["POST"])
@require_auth
def tutorial_done(volunteer_id: str):
    try:
        store.mark_tutorial_done(volunteer_id, current_user()["id"])
    except LookupError:
        return _no_volunteer()
    return jsonify({"ok": True}), 200


# ---- the check loop --------------------------------------------------------------------------------------------

@second_look_blueprint.route("/second-look/tutorial", methods=["GET"])
@require_auth
def tutorial():
    return jsonify({"items": [_practice(i) for i in store.tutorial_items()]}), 200


@second_look_blueprint.route("/second-look/guide", methods=["GET"])
@require_auth
def guide():
    return jsonify(guide_store.guide(_guide_url)), 200


@second_look_blueprint.route("/second-look/guide/images/<name>.png", methods=["GET"])
@require_auth
def guide_image(name: str):
    path = guide_store.image_file(name)
    if path is None:
        return jsonify({"error": "Not found"}), 404
    return send_file(path, mimetype="image/png", max_age=0)


@second_look_blueprint.route("/second-look/next", methods=["GET"])
@require_auth
def next_check():
    volunteer_id = request.args.get("volunteer_id", "")
    if not volunteer_id:
        return _refusal(store.SecondLookError("bad_volunteer"))
    try:
        item, done = store.next_item(volunteer_id, current_user()["id"])
    except LookupError:
        return _no_volunteer()
    except store.SecondLookError as e:
        return _refusal(e)
    return jsonify({"item": _with_images(item), "progress": {"done": done}}), 200


@second_look_blueprint.route("/second-look/votes", methods=["POST"])
@require_auth
def cast_vote():
    body = _body()
    volunteer_id, item_id = body.get("volunteer_id"), body.get("item_id")
    if not isinstance(volunteer_id, str) or not volunteer_id:
        return _refusal(store.SecondLookError("bad_volunteer"))
    if not isinstance(item_id, str) or not item_id:
        return _refusal(store.SecondLookError("bad_item"))
    try:
        done = store.cast_vote(volunteer_id, current_user()["id"], item_id, body.get("answer"), body.get("tap"),
                               body.get("elapsed_ms"), body.get("pointer"))
    except store.SecondLookError as e:
        return _refusal(e)
    except LookupError as e:
        if e.args and e.args[0] == "item":
            return jsonify({"error": "No such check", "reason": "no_such_item"}), 404
        return _no_volunteer()
    return jsonify({"ok": True, "progress": {"done": done}}), 201


@second_look_blueprint.route("/second-look/items/<item_id>/images/<int:k>.png", methods=["GET"])
@require_auth
def item_image(item_id: str, k: int):
    path = store.image_file(item_id, k)
    if path is None:
        return jsonify({"error": "Not found"}), 404
    return send_file(path, mimetype="image/png", max_age=0)


# ---- managers --------------------------------------------------------------------------------------------------

@second_look_blueprint.route("/second-look/review", methods=["GET"])
def review():
    refused = _manager_gate()
    if refused:
        return refused
    return jsonify(review_store.review(_image_urls)), 200


@second_look_blueprint.route("/second-look/pilot-report", methods=["GET"])
def pilot_report():
    refused = _manager_gate()
    if refused:
        return refused
    return jsonify(review_store.pilot_report()), 200


@second_look_blueprint.route("/second-look/handoff", methods=["POST"])
def handoff():
    refused = _manager_gate()
    if refused:
        return refused
    body = _body()
    try:
        created = review_store.handoff(current_user()["id"], body.get("assignee_id"), body.get("case_numbers"))
    except store.SecondLookError as e:
        return _refusal(e)
    except assignment_store.AssignmentError as e:
        message = _ASSIGNMENT_REFUSALS.get(e.reason, "Those cases could not be handed out.")
        return jsonify({"error": message, "reason": e.reason}), 400
    return jsonify({"created": created}), 200
