"""Second Look: volunteers, the check loop and their votes.

What a volunteer sees is decided here, and so is what they never see. A check served by ``next_item`` carries the
case, the structure and its plain explanation and nothing else: not the planted truth, not the variant, not
whether it is a known-answer (gold) check, not which picture was changed. Gold checks are mixed in at about one in
five, at a position within each run of five that differs per volunteer, so they cannot be spotted by counting.

A volunteer belongs to the signed-in account that made it, and every call checks that. A volunteer that does not
exist and one under another account are answered alike (LookupError), so ids cannot be probed. A volunteer has to
finish the tutorial before their answers are taken, and answers each check once.

The review page, the pilot report and the hand-off to experts live in services/second_look_review.py.
"""

import hashlib
import os
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from constants import Constants
from models.engine import session_scope
from models.second_look import SecondLookItem, SecondLookVolunteer, SecondLookVote
from services import second_look_scoring as scoring
from services.second_look_text import explanation_for, label_for, where_for

NICKNAME_MAX = 40
GOLD_EVERY = 5                       # about one served check in this many is a gold one
MAX_ELAPSED_MS = 60 * 60 * 1000      # a check left open longer than an hour is stored as an hour
POINTER_INPUTS = ("mouse", "touch", "pen", "keyboard")
MAX_POINTER_TRAVEL_PX = 10_000_000
MAX_POINTER_PAUSES = 100_000
IMAGES_PER_ITEM = 3
TUTORIAL_ORDER = ("original", "spill", "missing", "fragment")


class SecondLookError(ValueError):
    """A refused request. ``reason`` is machine readable; the API maps it to fixed wording and a status."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ---- input checks ---------------------------------------------------------------------------------------------

def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def clean_nickname(raw) -> str:
    """Whitespace collapsed, 1 to NICKNAME_MAX characters."""
    if not isinstance(raw, str):
        raise SecondLookError("bad_nickname")
    nickname = " ".join(raw.split())
    if not 1 <= len(nickname) <= NICKNAME_MAX:
        raise SecondLookError("bad_nickname")
    return nickname


def clean_answer(raw) -> str:
    if not isinstance(raw, str) or raw not in scoring.ANSWERS:
        raise SecondLookError("bad_answer")
    return raw


def clean_tap(raw) -> tuple[int, float, float] | None:
    """None, or (picture 0..2, x 0..1, y 0..1). NaN and infinities fail the range test and are refused."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise SecondLookError("bad_tap")
    k, x, y = raw.get("image_index"), raw.get("x"), raw.get("y")
    if not _is_int(k) or not 0 <= k < IMAGES_PER_ITEM:
        raise SecondLookError("bad_tap")
    for v in (x, y):
        if not _is_number(v) or not 0.0 <= v <= 1.0:
            raise SecondLookError("bad_tap")
    return k, float(x), float(y)


def clean_elapsed(raw) -> int | None:
    if raw is None:
        return None
    if not _is_number(raw) or not 0 <= raw < float("inf"):
        raise SecondLookError("bad_elapsed")
    return int(round(min(raw, MAX_ELAPSED_MS)))


def clean_pointer(raw) -> dict | None:
    """The answer's pointer summary as the four stored columns, or None.

    It is a care signal, not part of the answer, so a missing or malformed summary is dropped (stored as NULL) instead
    of refusing the answer: a bug in it must never cost a volunteer's check. A number out of range drops just that
    number, clamped where a ceiling exists."""
    if not isinstance(raw, dict):
        return None

    def count(v, ceiling):
        return int(round(min(v, ceiling))) if _is_number(v) and 0 <= v < float("inf") else None

    kind = raw.get("input")
    return {
        "pointer_on_images_ms": count(raw.get("on_images_ms"), MAX_ELAPSED_MS),
        "pointer_travel_px": count(raw.get("travel_px"), MAX_POINTER_TRAVEL_PX),
        "pointer_pauses": count(raw.get("pauses"), MAX_POINTER_PAUSES),
        "answer_input": kind if isinstance(kind, str) and kind in POINTER_INPUTS else None,
    }


# ---- shapes ----------------------------------------------------------------------------------------------------

def check_item(item: SecondLookItem) -> dict:
    """What a volunteer may see about a check. The API adds the picture URLs and the reference picture, which comes
    from the teaching scan and so says nothing about this item's answer."""
    return {
        "id": item.id,
        "case_number": item.case_number,
        "structure": item.structure,
        "structure_label": label_for(item.structure),
        "plain_explanation": explanation_for(item.structure),
        "where": where_for(item.structure),
    }


def _volunteer_dict(v: SecondLookVolunteer) -> dict:
    return {"id": v.id, "nickname": v.nickname, "tutorial_done": bool(v.tutorial_done)}


def volunteer_records(s, volunteer_ids: list[str] | None = None) -> dict[str, dict]:
    """checks_done, gold_answered, gold_correct, accuracy and weight per volunteer, from their votes.

    Tutorial items never take votes, so every vote is a real check. Shared with the review module so the volunteer
    table and the weights behind every concern score come from one computation."""
    q = select(SecondLookVote.volunteer_id, SecondLookVote.answer, SecondLookItem.is_gold, SecondLookItem.truth).join(
        SecondLookItem, SecondLookItem.id == SecondLookVote.item_id)
    vq = select(SecondLookVolunteer)
    if volunteer_ids is not None:
        q = q.where(SecondLookVote.volunteer_id.in_(volunteer_ids))
        vq = vq.where(SecondLookVolunteer.id.in_(volunteer_ids))
    out = {v.id: {"id": v.id, "nickname": v.nickname, "user_id": v.user_id, "tutorial_done": bool(v.tutorial_done),
                  "checks_done": 0, "gold_answered": 0, "gold_correct": 0}
           for v in s.execute(vq.order_by(SecondLookVolunteer.created_at)).scalars()}
    for vid, answer, is_gold, truth in s.execute(q).all():
        rec = out.get(vid)
        if rec is None:
            continue
        rec["checks_done"] += 1
        if is_gold:
            rec["gold_answered"] += 1
            rec["gold_correct"] += int(scoring.is_correct(truth, answer))
    for rec in out.values():
        rec["accuracy"] = scoring.accuracy(rec["gold_correct"], rec["gold_answered"])
        rec["weight"] = scoring.weight(rec["accuracy"])
    return out


# ---- volunteers ------------------------------------------------------------------------------------------------

def _owned(s, volunteer_id, user_id: str) -> SecondLookVolunteer:
    v = s.get(SecondLookVolunteer, volunteer_id) if isinstance(volunteer_id, str) and len(volunteer_id) <= 36 else None
    if v is None or v.user_id != user_id:
        raise LookupError("volunteer")
    return v


def owned_volunteer(s, volunteer_id, user_id: str) -> SecondLookVolunteer:
    """The volunteer if it belongs to this account. LookupError otherwise: a missing one and a foreign one look alike."""
    return _owned(s, volunteer_id, user_id)


def create_volunteer(user_id: str, nickname) -> dict:
    nickname = clean_nickname(nickname)
    with session_scope() as s:
        v = SecondLookVolunteer(id=str(uuid.uuid4()), user_id=user_id, nickname=nickname, tutorial_done=False)
        s.add(v)
        s.flush()
        return _volunteer_dict(v)


def volunteer_summary(volunteer_id, user_id: str) -> dict:
    with session_scope() as s:
        v = _owned(s, volunteer_id, user_id)
        rec = volunteer_records(s, [v.id])[v.id]
        return {**_volunteer_dict(v), "checks_done": rec["checks_done"], "gold_answered": rec["gold_answered"],
                "accuracy": round(rec["accuracy"], 4)}


def mark_tutorial_done(volunteer_id, user_id: str) -> None:
    with session_scope() as s:
        _owned(s, volunteer_id, user_id).tutorial_done = True


# ---- items -----------------------------------------------------------------------------------------------------

def tutorial_items() -> list[dict]:
    """The practice items of the newest batch that has them, in the order the generator made them.

    Unlike the check loop these carry the answer, an explanation, the correct-outline pictures (paths, for the API to
    turn into URLs; None for a correct outline, whose own pictures are the correct ones) and the mistake's marker:
    practice gives side-by-side feedback after each answer."""
    with session_scope() as s:
        newest = s.execute(
            select(SecondLookItem.batch).where(SecondLookItem.is_tutorial.is_(True))
            .order_by(SecondLookItem.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        if newest is None:
            return []
        rows = s.execute(select(SecondLookItem).where(
            SecondLookItem.is_tutorial.is_(True), SecondLookItem.batch == newest)).scalars().all()
        rank = {name: i for i, name in enumerate(TUTORIAL_ORDER)}
        rows = sorted(rows, key=lambda r: (r.created_at, rank.get(r.variant, len(rank))))
        return [{**check_item(r), "truth": r.truth, "explanation": r.explanation or "",
                 "correct_image_paths": list(r.correct_image_paths) if r.correct_image_paths else None,
                 "marker": dict(r.marker) if r.marker else None} for r in rows]


def _stable_key(*parts: str) -> int:
    return int(hashlib.sha256(":".join(parts).encode("utf-8")).hexdigest()[:12], 16)


def gold_turn(volunteer_id: str, done: int) -> bool:
    """True when the next check this volunteer is served should be a gold one.

    Exactly one position in every run of GOLD_EVERY is gold, picked from a hash of the volunteer and the run, so the
    share is steady but the position cannot be predicted."""
    run = done // GOLD_EVERY
    return done % GOLD_EVERY == _stable_key(volunteer_id, "gold", str(run)) % GOLD_EVERY


def _gold_order(volunteer_id: str, c: tuple[str, bool, int]) -> tuple:
    return (c[2], _stable_key(volunteer_id, c[0]))


def _regular_order(volunteer_id: str, c: tuple[str, bool, int]) -> tuple:
    """Fill to quorum: a regular check still short of MIN_VOTES comes first, the one closest to it first; checks that
    already have MIN_VOTES come after, fewest votes first. A check counts only once it has MIN_VOTES votes, and real
    volunteers stop partway, so finishing checks beats spreading one vote over every check (two volunteers who stop
    after 30 checks each would otherwise leave 60 checks at one vote and none counted)."""
    votes = c[2]
    short = votes < scoring.MIN_VOTES
    return (not short, -votes if short else votes, _stable_key(volunteer_id, c[0]))


def pick_next(volunteer_id: str, done: int, candidates: list[tuple[str, bool, int]]) -> str | None:
    """The id to serve from (item id, is gold, vote count) candidates: the gold or the regular pool as gold_turn says
    (the other one when that pool is empty). Regular checks fill to quorum (``_regular_order``). Gold checks only weigh
    the volunteer, never need a quorum, and go fewest votes first so people sharing a screen see different ones. Ties
    are broken by a per-volunteer shuffle."""
    if not candidates:
        return None
    gold = [c for c in candidates if c[1]]
    regular = [c for c in candidates if not c[1]]
    pool = (gold or regular) if gold_turn(volunteer_id, done) else (regular or gold)
    order = _gold_order if pool[0][1] else _regular_order
    return min(pool, key=lambda c: order(volunteer_id, c))[0]


def next_item(volunteer_id, user_id: str) -> tuple[dict | None, int]:
    """(the next check for this volunteer or None when they have answered everything, how many they have done)."""
    with session_scope() as s:
        v = _owned(s, volunteer_id, user_id)
        if not v.tutorial_done:
            raise SecondLookError("tutorial_needed")
        answered = set(s.execute(select(SecondLookVote.item_id).where(SecondLookVote.volunteer_id == v.id)).scalars())
        counts = (select(SecondLookVote.item_id, func.count().label("n")).group_by(SecondLookVote.item_id).subquery())
        rows = s.execute(
            select(SecondLookItem.id, SecondLookItem.is_gold, func.coalesce(counts.c.n, 0))
            .outerjoin(counts, counts.c.item_id == SecondLookItem.id)
            .where(SecondLookItem.is_tutorial.is_(False))
        ).all()
        candidates = [(i, bool(g), int(n)) for i, g, n in rows if i not in answered]
        chosen = pick_next(v.id, len(answered), candidates)
        item = s.get(SecondLookItem, chosen) if chosen else None
        return (check_item(item) if item else None), len(answered)


def cast_vote(volunteer_id, user_id: str, item_id, answer, tap, elapsed_ms, pointer=None) -> int:
    """Record one answer and return how many checks the volunteer has now done. ``pointer`` is the optional summary of
    how the pointer behaved (clean_pointer), kept for the care signals."""
    answer, tap, elapsed = clean_answer(answer), clean_tap(tap), clean_elapsed(elapsed_ms)
    behaviour = clean_pointer(pointer) or {}
    with session_scope() as s:
        v = _owned(s, volunteer_id, user_id)
        item = s.get(SecondLookItem, item_id) if isinstance(item_id, str) and len(item_id) <= 36 else None
        if item is None:
            raise LookupError("item")
        if item.is_tutorial:
            raise SecondLookError("tutorial_item")
        if not v.tutorial_done:
            raise SecondLookError("tutorial_needed")
        if s.execute(select(SecondLookVote.id).where(SecondLookVote.item_id == item.id,
                                                     SecondLookVote.volunteer_id == v.id)).first():
            raise SecondLookError("repeat_vote")
        try:
            # A double click can race past the check above; the unique constraint is the real guard.
            with s.begin_nested():
                s.add(SecondLookVote(
                    id=str(uuid.uuid4()), item_id=item.id, volunteer_id=v.id, answer=answer,
                    tap_image_index=tap[0] if tap else None, tap_x=tap[1] if tap else None,
                    tap_y=tap[2] if tap else None, elapsed_ms=elapsed, **behaviour,
                ))
        except IntegrityError:
            raise SecondLookError("repeat_vote")
        return s.execute(select(func.count()).select_from(SecondLookVote)
                         .where(SecondLookVote.volunteer_id == v.id)).scalar_one()


def image_file(item_id, k) -> str | None:
    """The absolute path of picture k of an item, or None. Never a path outside Constants.SECOND_LOOK_PATH."""
    if not isinstance(item_id, str) or len(item_id) > 36 or not _is_int(k) or not 0 <= k < IMAGES_PER_ITEM:
        return None
    with session_scope() as s:
        item = s.get(SecondLookItem, item_id)
        paths = list(item.image_paths or []) if item else []
    if len(paths) <= k or not isinstance(paths[k], str):
        return None
    root = os.path.realpath(Constants.SECOND_LOOK_PATH)
    path = os.path.realpath(os.path.join(root, paths[k]))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        return None
    return path
