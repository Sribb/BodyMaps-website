"""Second Look volunteer hours: credit for the checks a volunteer answered carefully, the record they can print, and
the public check of that record's code.

Hours follow the amount of careful work, not the clock (changed 2026-12-03 at Sriyan's request). Every answered check
that was not rushed earns the same credit: the standard time per check, the median time careful volunteers actually
take (standard_ms_from). So an hour on the record is an hour of real checking at a normal pace, a slow volunteer gets
no more for the same work, and a tab left open adds nothing. A check answered in under care.FAST_MS is rushed and
earns nothing (services/second_look_care.py has the care signals). The guide and the practice are not counted.

"Careful volunteers" are those who meet the bar below. Until anyone does, the standard is the median of everyone's
unrushed checks, and before any check at all it is DEFAULT_STANDARD_MS. Each check's time is capped at CHECK_CAP_MS
before the median. The standard is recomputed as checks come in, so a record's hours can shift a little over time.

Hours count only for careful volunteers. The hidden known-answer (gold) checks have to show it: at least MIN_GOLD of
them answered and at least MIN_SHARE of those right (the plain share, the number the page shows). Below that bar the
record is locked and the page says how far there is to go. It unlocks again whenever the bar is met, so clicking without
looking never earns hours.

The printed record carries a code. A counselor types it into the public verify page, which shows the record as it is
now (nickname, time, checks, dates and whether the bar is met) and nothing else. The code is random, not derived from
the volunteer id or a server secret, so it survives a restart and says nothing about the account. It is stored the first
time the record unlocks and never changes. The volunteer's real name goes on the printout only: it is typed in the
browser and never sent here.
"""

import secrets
from collections.abc import Iterable
from fractions import Fraction

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from models.engine import session_scope
from models.second_look import SecondLookItem, SecondLookVolunteer, SecondLookVote
from services import second_look_care as care
from services import second_look_scoring as scoring
from services.second_look_review import item_status
from services.second_look_store import GOLD_EVERY, owned_volunteer, volunteer_records

CHECK_CAP_MS = 3 * 60 * 1000
DEFAULT_STANDARD_MS = 5000
MIN_GOLD = 5
MIN_SHARE = Fraction(7, 10)
MILESTONES = (10, 50, 100)
# No 0/O or 1/I, so a code read off paper cannot be mistyped into another valid-looking one.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 12
CODE_GROUP = 4


# ---- pure rules ------------------------------------------------------------------------------------------------

def credited(elapsed: Iterable[int | None]) -> int:
    """How many checks earn credit: those with a recorded time that were not rushed."""
    return sum(1 for e in elapsed if e is not None and not care.too_fast(e))


def standard_ms_from(careful: Iterable[int | None], everyone: Iterable[int | None]) -> int:
    """The credit for one check: the median time of the careful volunteers' unrushed checks, else of everyone's, else
    DEFAULT_STANDARD_MS. Each time is capped at CHECK_CAP_MS first."""
    for pool in (careful, everyone):
        times = [min(int(e), CHECK_CAP_MS) for e in pool if e is not None and not care.too_fast(e)]
        if times:
            return int(round(scoring.median(times)))
    return DEFAULT_STANDARD_MS


def meets_bar(gold_correct: int, gold_answered: int) -> bool:
    """At least MIN_GOLD known-answer checks answered and at least MIN_SHARE of them right."""
    return gold_answered >= MIN_GOLD and Fraction(gold_correct, gold_answered) >= MIN_SHARE


def milestones(checks_done: int) -> list[dict]:
    return [{"checks": m, "reached": checks_done >= m} for m in MILESTONES]


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(raw) -> str | None:
    """The stored form of a typed code (upper case, dashes and spaces dropped), or None when it cannot be one."""
    if not isinstance(raw, str) or len(raw) > 64:
        return None
    code = "".join(ch for ch in raw.upper() if ch not in " -")
    if len(code) != CODE_LENGTH or any(ch not in CODE_ALPHABET for ch in code):
        return None
    return code


def display_code(code: str) -> str:
    """ABCDEFGHJKLM -> ABCD-EFGH-JKLM."""
    return "-".join(code[i:i + CODE_GROUP] for i in range(0, len(code), CODE_GROUP))


def _day(value) -> str | None:
    return value.date().isoformat() if value is not None else None


# ---- records ---------------------------------------------------------------------------------------------------

def standard_ms(s) -> int:
    """The credit per check right now, from every answer (standard_ms_from)."""
    records = volunteer_records(s)
    careful = {vid for vid, r in records.items() if meets_bar(r["gold_correct"], r["gold_answered"])}
    rows = s.execute(select(SecondLookVote.volunteer_id, SecondLookVote.elapsed_ms)).all()
    return standard_ms_from([e for v, e in rows if v in careful], [e for _, e in rows])


def _totals(s, volunteer_id: str) -> dict:
    """Credited time, checks, dates and gold record for one volunteer, plus each answer for the impact numbers."""
    rows = s.execute(
        select(SecondLookVote.item_id, SecondLookVote.answer, SecondLookVote.elapsed_ms, SecondLookVote.created_at,
               SecondLookItem.case_number, SecondLookItem.is_gold, SecondLookItem.truth)
        .join(SecondLookItem, SecondLookItem.id == SecondLookVote.item_id)
        .where(SecondLookVote.volunteer_id == volunteer_id)
        .order_by(SecondLookVote.created_at)
    ).all()
    gold = [r for r in rows if r.is_gold]
    gold_correct = sum(1 for r in gold if scoring.is_correct(r.truth, r.answer))
    standard = standard_ms(s)
    earned = credited(r.elapsed_ms for r in rows)
    ms = earned * standard
    return {
        "rows": rows,
        "checks_done": len(rows),
        "credited_checks": earned,
        "rushed_checks": sum(1 for r in rows if care.too_fast(r.elapsed_ms)),
        "standard_seconds": round(standard / 1000, 1),
        "counted_ms": ms,
        "hours": round(ms / 3_600_000, 2),
        "first_check_on": _day(rows[0].created_at) if rows else None,
        "last_check_on": _day(rows[-1].created_at) if rows else None,
        "gold_answered": len(gold),
        "gold_correct": gold_correct,
        "unlocked": meets_bar(gold_correct, len(gold)),
    }


def _impact(s, rows) -> dict:
    """Cases looked at, problems the volunteer spotted that the crowd also flagged, and cases sent to an expert.

    Only the regular checks count for the last two: a known-answer check is a test, not a real case."""
    status = item_status(s)
    spotted = [r for r in rows if not r.is_gold and r.answer != scoring.ANSWER_RIGHT
               and status.get(r.item_id, {}).get("flagged")]
    return {
        "cases_checked": len({r.case_number for r in rows}),
        "problems_confirmed": len(spotted),
        "cases_sent_to_expert": len({r.case_number for r in spotted if status[r.item_id]["handed_out"]}),
    }


def _bar() -> dict:
    return {"min_gold": MIN_GOLD, "min_share": float(MIN_SHARE), "gold_every": GOLD_EVERY}


def _public(totals: dict) -> dict:
    return {**{k: totals[k] for k in ("checks_done", "credited_checks", "rushed_checks", "standard_seconds",
                                      "counted_ms", "hours", "first_check_on", "last_check_on", "unlocked")},
            "fast_seconds": care.FAST_MS / 1000}


def _ensure_code(s, v: SecondLookVolunteer) -> str:
    """The volunteer's code, made and stored the first time. A clash with another code (about one in 10^18) retries."""
    if v.record_code:
        return v.record_code
    for _ in range(5):
        code = new_code()
        try:
            with s.begin_nested():
                v.record_code = code
                s.flush()
            return code
        except IntegrityError:
            v.record_code = None
    raise RuntimeError("could not make a unique record code")


def volunteer_hours(volunteer_id, user_id: str) -> dict:
    """The volunteer's own hours page. LookupError when the volunteer is missing or belongs to another account."""
    with session_scope() as s:
        v = owned_volunteer(s, volunteer_id, user_id)
        totals = _totals(s, v.id)
        code = _ensure_code(s, v) if totals["unlocked"] else None
        share = scoring.rate(totals["gold_correct"], totals["gold_answered"])
        return {
            "volunteer": {"id": v.id, "nickname": v.nickname},
            **_public(totals),
            "gold_answered": totals["gold_answered"],
            "gold_correct": totals["gold_correct"],
            "gold_share": None if share is None else round(share, 4),
            "bar": _bar(),
            "code": display_code(code) if code else None,
            "milestones": milestones(totals["checks_done"]),
            "impact": _impact(s, totals["rows"]),
            "care": care.summaries(s, [v.id]).get(v.id) or care.summary([]),
        }


def verify(raw_code) -> dict | None:
    """What the public verify page shows for a code, or None when no record has it."""
    code = normalize_code(raw_code)
    if code is None:
        return None
    with session_scope() as s:
        v = s.execute(select(SecondLookVolunteer).where(SecondLookVolunteer.record_code == code)).scalar_one_or_none()
        if v is None:
            return None
        return {"nickname": v.nickname, "code": display_code(code), **_public(_totals(s, v.id)), "bar": _bar()}
