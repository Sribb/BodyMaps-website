"""Second Look care signals: cheap hints, from how each answer was given, about how carefully a volunteer is working.

The hidden known-answer (gold) checks stay the real measure of quality: only they set how much a volunteer's votes
count (services/second_look_scoring.py), so nothing here changes the crowd's verdict or the pilot numbers. These
signals flag, for managers and for the volunteer's own page, and exactly one of them costs anything: an answer given in
under FAST_MS is too quick for anyone to have looked at three pictures, so it earns no volunteer hours
(services/second_look_hours.py).

The flags on one answer:
- ``too_fast``: answered in under FAST_MS.
- ``unlooked``: answered with a mouse click in under GLANCE_MS, and the pointer was over the pictures for less than
  LOOK_MS. Only mouse answers can get it: a keyboard user can look without moving the pointer, and a touch screen has
  no pointer hovering at all, so for them the pointer says nothing.
- ``streak``: inside an unlikely run of one answer, RIGHT_RUN "looks right" in a row or WRONG_RUN of the same mistake in
  a row. About 85% of the outlines are right, so 20 "looks right" in a row happens by chance under 1% of the time, and 4
  of the same mistake in a row far less often.

An answer "looks careful" when none of these applies, and the care score is the share of a volunteer's answers that
do. Pointer numbers are a summary the check page sends with each answer (time over the pictures, distance moved, rests
of 300 ms or more, and how the answer was given), never a recording of the movement. Answers saved before these
columns existed have no pointer data, so only their time and runs are judged.

Everything except ``summaries`` is a pure function of plain values.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from sqlalchemy import select

from models.second_look import SecondLookVote
from services import second_look_scoring as scoring

FAST_MS = 1500
GLANCE_MS = 3000
LOOK_MS = 250
RIGHT_RUN = 20
WRONG_RUN = 4


class Answer(NamedTuple):
    """One answer as the care rules see it, in the order it was given."""
    answer: str
    elapsed_ms: int | None
    on_images_ms: int | None = None
    travel_px: int | None = None
    pauses: int | None = None
    input: str | None = None


def too_fast(elapsed_ms: int | None) -> bool:
    return elapsed_ms is not None and elapsed_ms < FAST_MS


def unlooked(a: Answer) -> bool:
    return (a.input == "mouse" and a.on_images_ms is not None and a.on_images_ms < LOOK_MS
            and a.elapsed_ms is not None and a.elapsed_ms < GLANCE_MS)


def runs(answers: Sequence[str]) -> list[tuple[str, int, int]]:
    """(answer, first index, length) for every run of the same answer, in order."""
    out: list[tuple[str, int, int]] = []
    for k, a in enumerate(answers):
        if out and out[-1][0] == a:
            out[-1] = (a, out[-1][1], out[-1][2] + 1)
        else:
            out.append((a, k, 1))
    return out


def in_streak(answers: Sequence[str]) -> list[bool]:
    """For each answer, whether it sits inside an unlikely run (RIGHT_RUN of "looks right", WRONG_RUN of a mistake)."""
    marks = [False] * len(answers)
    for a, start, length in runs(answers):
        if length >= (RIGHT_RUN if a == scoring.ANSWER_RIGHT else WRONG_RUN):
            for k in range(start, start + length):
                marks[k] = True
    return marks


def flags(answers: Sequence[Answer]) -> list[set[str]]:
    """The flags on each answer, in the order given."""
    streak = in_streak([a.answer for a in answers])
    out = []
    for a, s in zip(answers, streak, strict=True):
        f = set()
        if too_fast(a.elapsed_ms):
            f.add("too_fast")
        if unlooked(a):
            f.add("unlooked")
        if s:
            f.add("streak")
        out.append(f)
    return out


def summary(answers: Sequence[Answer]) -> dict:
    """One volunteer's care record: the care score and what went into it."""
    marks = flags(answers)
    longest = max(runs([a.answer for a in answers]), key=lambda r: r[2], default=None)
    mouse = [a for a in answers if a.input == "mouse" and a.on_images_ms is not None]
    measured = [a for a in answers if a.travel_px is not None]
    careful = sum(1 for f in marks if not f)
    travel = scoring.median(a.travel_px for a in measured)
    pauses = scoring.median(a.pauses for a in measured if a.pauses is not None)
    share = scoring.rate(careful, len(answers))
    on_pictures = scoring.rate(sum(1 for a in mouse if a.on_images_ms >= LOOK_MS), len(mouse))
    return {
        "checks": len(answers),
        "careful": careful,
        "care_share": None if share is None else round(share, 4),
        "too_fast": sum(1 for f in marks if "too_fast" in f),
        "unlooked": sum(1 for f in marks if "unlooked" in f),
        "in_streaks": sum(1 for f in marks if "streak" in f),
        "longest_run": {"answer": longest[0], "length": longest[2]} if longest else None,
        "pointer_checks": len(mouse),
        "on_pictures_share": None if on_pictures is None else round(on_pictures, 4),
        "median_travel_px": None if travel is None else round(travel),
        "median_pauses": pauses,
    }


def answers_by_volunteer(s, volunteer_ids: Iterable[str] | None = None) -> dict[str, list[Answer]]:
    """Every volunteer's answers in the order given, as Answer rows."""
    q = select(SecondLookVote.volunteer_id, SecondLookVote.answer, SecondLookVote.elapsed_ms,
               SecondLookVote.pointer_on_images_ms, SecondLookVote.pointer_travel_px, SecondLookVote.pointer_pauses,
               SecondLookVote.answer_input).order_by(SecondLookVote.created_at, SecondLookVote.id)
    if volunteer_ids is not None:
        q = q.where(SecondLookVote.volunteer_id.in_(list(volunteer_ids)))
    out: dict[str, list[Answer]] = defaultdict(list)
    for vid, *fields in s.execute(q).all():
        out[vid].append(Answer(*fields))
    return out


def summaries(s, volunteer_ids: Iterable[str] | None = None) -> dict[str, dict]:
    """{volunteer id: care summary} for every volunteer with at least one answer."""
    return {vid: summary(rows) for vid, rows in answers_by_volunteer(s, volunteer_ids).items()}
