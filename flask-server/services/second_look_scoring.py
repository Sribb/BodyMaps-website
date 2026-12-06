"""Second Look scoring: how much each volunteer's answers count, and how worried the crowd is about each outline.

This module is the one place the formulas live, so the review page, the pilot report and the command line report
always agree. Everything here is a pure function of plain values: no database, no Flask.

- Accuracy comes only from the hidden known-answer (gold) checks. It is smoothed, ``(correct + 1) / (answered + 2)``,
  so one lucky or unlucky answer cannot swing it to 0 or 1.
- The weight is the log odds of that accuracy, clamped to 0..3. A new volunteer (accuracy 0.5) weighs 0, so their
  answers count only once gold checks show they are better than a coin flip. Weights are recomputed from the
  current record every time, so early votes start counting as soon as the volunteer earns weight.
- An item's concern is the weighted share of answers that say something is wrong. The flag threshold is low on
  purpose: a false flag costs an expert a few seconds, a missed bad outline stays in the data.
"""

import math
from collections.abc import Iterable

ANSWER_RIGHT = "right"
ANSWER_TOO_MUCH = "too_much"
ANSWER_TOO_LITTLE = "too_little"
ANSWERS = (ANSWER_RIGHT, ANSWER_TOO_MUCH, ANSWER_TOO_LITTLE)

THRESHOLD = 0.34
MIN_VOTES = 3
MAX_WEIGHT = 3.0


def is_correct(truth: str, answer: str) -> bool:
    """A vote is correct when it agrees on right versus not right; which kind of wrong is extra detail."""
    return (truth == ANSWER_RIGHT) == (answer == ANSWER_RIGHT)


def accuracy(correct_gold: int, gold_answered: int) -> float:
    """Smoothed share of gold checks answered correctly: (correct + 1) / (answered + 2)."""
    return (correct_gold + 1) / (gold_answered + 2)


def weight(acc: float) -> float:
    """Log odds of the accuracy, clamped to 0..MAX_WEIGHT. Worse than a coin flip counts for nothing."""
    if acc <= 0.0:
        return 0.0
    if acc >= 1.0:
        return MAX_WEIGHT
    return min(max(math.log(acc / (1.0 - acc)), 0.0), MAX_WEIGHT)


def volunteer_weight(correct_gold: int, gold_answered: int) -> float:
    return weight(accuracy(correct_gold, gold_answered))


def item_concern(votes: Iterable[tuple[str, float]]) -> float | None:
    """Weighted share of answers that say the outline is wrong, from (answer, voter weight) pairs.

    None while no vote carries any weight: nobody trusted has looked yet, which is not the same as "looks fine"."""
    total = 0.0
    worried = 0.0
    for answer, w in votes:
        total += w
        if answer != ANSWER_RIGHT:
            worried += w
    if total <= 0.0:
        return None
    return worried / total


def item_flagged(vote_count: int, concern: float | None,
                 threshold: float = THRESHOLD, min_votes: int = MIN_VOTES) -> bool:
    """Flagged once enough people have answered and the weighted concern reaches the threshold."""
    return vote_count >= min_votes and concern is not None and concern >= threshold


def case_concern(item_concerns: Iterable[float | None]) -> float | None:
    """A case is as worrying as its most worrying checked structure. Pass the non-gold items only."""
    known = [c for c in item_concerns if c is not None]
    return max(known) if known else None


def case_flagged(item_flags: Iterable[bool]) -> bool:
    """A case is flagged when any of its non-gold items is."""
    return any(item_flags)


def rate(part: int, whole: int) -> float | None:
    """part / whole, or None when there is nothing to divide by."""
    return part / whole if whole else None


def median(values: Iterable[float]) -> float | None:
    ordered = sorted(values)
    if not ordered:
        return None
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0
