"""Second Look for managers: the ranked review, the pilot report, the training labels, and handing flagged cases to
experts.

Every number here is computed fresh from the votes with services/second_look_scoring.py, so a volunteer's early
answers start to count the moment their gold record earns them weight, and the review page, the pilot report, the
command line report and the training labels can never disagree.

The review never shows the planted truth. The pilot report is the one place that uses it: it scores the regular
(non-gold) checks against the mistakes we planted, which is only possible because we planted them, and the page
says so. A flagged case is handed to an expert as an ordinary assignment of one case (services/assignment_store.py),
marked flagged, with the crowd's answers, tapped spots and shown slices in its note, so it shows up in the expert's
existing Assignments tab with nothing new to learn.
"""

import os
from collections import defaultdict

import nibabel as nib
from sqlalchemy import select
from sqlalchemy import update as sql_update

from constants import Constants
from models.engine import session_scope
from models.project import DEFAULT_PROJECT_ID
from models.second_look import SecondLookItem, SecondLookVote
from services import assignment_store, mount_health
from services import second_look_care as care
from services import second_look_scoring as scoring
from services.second_look_store import SecondLookError, volunteer_records
from services.second_look_text import label_for

MAX_HANDOFF_CASES = 500
_ANSWER_WORDS = {scoring.ANSWER_RIGHT: "looks right", scoring.ANSWER_TOO_MUCH: "covers too much",
                 scoring.ANSWER_TOO_LITTLE: "misses part"}


def _round(v: float | None) -> float | None:
    return None if v is None else round(v, 4)


def _scored(s) -> tuple[list[dict], dict[str, dict]]:
    """Every non-tutorial item with its votes, answer counts, taps, concern and flag; and the volunteer records."""
    volunteers = volunteer_records(s)
    items = {i.id: {
        "id": i.id, "case_number": i.case_number, "case_id": i.case_id, "structure": i.structure,
        "structure_label": label_for(i.structure), "is_gold": bool(i.is_gold), "truth": i.truth,
        "slices": list(i.slices or []), "image_paths": list(i.image_paths or []),
        "handed_out_assignment_id": i.handed_out_assignment_id,
        "answers": {a: 0 for a in scoring.ANSWERS}, "taps": [], "weighted": [], "elapsed": [], "voters": [],
    } for i in s.execute(select(SecondLookItem).where(SecondLookItem.is_tutorial.is_(False))).scalars()}
    for vote in s.execute(select(SecondLookVote).order_by(SecondLookVote.created_at)).scalars():
        rec = items.get(vote.item_id)
        if rec is None:
            continue
        w = volunteers[vote.volunteer_id]["weight"] if vote.volunteer_id in volunteers else 0.0
        rec["answers"][vote.answer] = rec["answers"].get(vote.answer, 0) + 1
        rec["weighted"].append((vote.answer, w))
        rec["voters"].append((vote.volunteer_id, vote.answer))
        if vote.elapsed_ms is not None:
            rec["elapsed"].append(vote.elapsed_ms)
        if vote.tap_image_index is not None and vote.tap_x is not None and vote.tap_y is not None:
            rec["taps"].append({"image_index": vote.tap_image_index, "x": vote.tap_x, "y": vote.tap_y})
    for rec in items.values():
        rec["votes"] = len(rec["weighted"])
        rec["concern"] = scoring.item_concern(rec["weighted"])
        rec["flagged"] = scoring.item_flagged(rec["votes"], rec["concern"])
    return list(items.values()), volunteers


def item_status(s) -> dict[str, dict]:
    """{item id: {flagged, handed_out}} for every non-tutorial item, scored exactly as the review page scores it.
    The volunteer hours page uses it to count the problems a volunteer spotted that the crowd also flagged."""
    items, _ = _scored(s)
    return {r["id"]: {"flagged": r["flagged"], "handed_out": r["handed_out_assignment_id"] is not None} for r in items}


def _by_concern(rec: dict) -> tuple:
    """Highest concern first, unscored last, then the most votes, then case and structure for a stable order."""
    c = rec["concern"]
    return (c is None, -(c or 0.0), -rec.get("votes", 0), rec["case_number"], rec.get("structure", ""))


def _cases(items: list[dict]) -> list[dict]:
    """One row per case from its non-gold items: the worst concern, flagged if any item is."""
    grouped: dict[int, list[dict]] = defaultdict(list)
    for rec in items:
        if not rec["is_gold"]:
            grouped[rec["case_number"]].append(rec)
    out = []
    for number, recs in grouped.items():
        recs = sorted(recs, key=_by_concern)
        out.append({
            "case_number": number, "case_id": recs[0]["case_id"],
            "structures": [r["structure_label"] for r in recs],
            "concern": scoring.case_concern(r["concern"] for r in recs),
            "flagged": scoring.case_flagged(r["flagged"] for r in recs),
            "handed_out": any(r["handed_out_assignment_id"] for r in recs),
            "_items": recs,
        })
    return sorted(out, key=lambda c: (c["concern"] is None, -(c["concern"] or 0.0), c["case_number"]))


def _volunteer_row(rec: dict, care_record: dict) -> dict:
    return {"id": rec["id"], "nickname": rec["nickname"], "checks_done": rec["checks_done"],
            "gold_answered": rec["gold_answered"], "accuracy": _round(rec["accuracy"]), "weight": _round(rec["weight"]),
            "care": care_record}


def review(image_urls) -> dict:
    """The manager's page. ``image_urls(item_id)`` returns the three picture URLs (the API knows the routes)."""
    with session_scope() as s:
        items, volunteers = _scored(s)
        cares = care.summaries(s)
    cases = _cases(items)
    return {
        "items": [{
            "id": r["id"], "case_number": r["case_number"], "case_id": r["case_id"], "structure": r["structure"],
            "structure_label": r["structure_label"], "is_gold": r["is_gold"], "votes": r["votes"],
            "answers": dict(r["answers"]), "concern": _round(r["concern"]), "flagged": r["flagged"],
            "taps": [dict(t) for t in r["taps"]], "handed_out_assignment_id": r["handed_out_assignment_id"],
            "image_urls": image_urls(r["id"]),
        } for r in sorted(items, key=_by_concern)],
        "cases": [{k: (_round(v) if k == "concern" else v) for k, v in c.items() if not k.startswith("_")}
                  for c in cases],
        "volunteers": [_volunteer_row(v, cares.get(v["id"]) or care.summary([])) for v in volunteers.values()],
        "settings": {"threshold": scoring.THRESHOLD, "min_votes": scoring.MIN_VOTES},
    }


def _seconds(values_ms: list[int]) -> float | None:
    m = scoring.median(values_ms)
    return None if m is None else round(m / 1000.0, 1)


def pilot_report() -> dict:
    """The pilot numbers, scored against the planted truth on the regular (non-gold) checks.

    An item counts once it has MIN_VOTES votes, the fewest that can flag it; one still waiting for votes is neither
    caught nor missed. Seconds per check is the median over every answered check, gold ones included.

    ``per_volunteer`` scores each volunteer on every check they answered (gold and regular alike) against the
    planted truth: ``accuracy`` is the plain share correct, unlike the smoothed gold accuracy behind the weights."""
    with session_scope() as s:
        items, volunteers = _scored(s)
    regular = [r for r in items if not r["is_gold"]]
    evaluated = [r for r in regular if r["votes"] >= scoring.MIN_VOTES]
    broken = [r for r in evaluated if r["truth"] != scoring.ANSWER_RIGHT]
    correct = [r for r in evaluated if r["truth"] == scoring.ANSWER_RIGHT]
    caught = sum(1 for r in broken if r["flagged"])
    false_flags = sum(1 for r in correct if r["flagged"])
    case_flags: dict[int, bool] = {}
    for r in evaluated:
        case_flags[r["case_number"]] = case_flags.get(r["case_number"], False) or r["flagged"]
    cases_flagged = sum(1 for f in case_flags.values() if f)

    scored: dict[str, list[int]] = defaultdict(lambda: [0, 0])     # volunteer -> [checks, correct]
    for r in items:
        for vid, answer in r["voters"]:
            scored[vid][0] += 1
            scored[vid][1] += int(scoring.is_correct(r["truth"], answer))
    return {
        "items_evaluated": len(evaluated),
        "broken_items": len(broken),
        "caught": caught,
        "missed": len(broken) - caught,
        "false_flags": false_flags,
        "catch_rate": _round(scoring.rate(caught, len(broken))),
        "false_flag_rate": _round(scoring.rate(false_flags, len(correct))),
        "median_seconds_per_check": _seconds([ms for r in items for ms in r["elapsed"]]),
        "cases_total": len(case_flags),
        "cases_flagged": cases_flagged,
        "expert_open_share": _round(scoring.rate(cases_flagged, len(case_flags))),
        "per_volunteer": [{
            "volunteer_id": v["id"], "nickname": v["nickname"], "checks": scored[v["id"]][0],
            "correct": scored[v["id"]][1], "accuracy": _round(scoring.rate(scored[v["id"]][1], scored[v["id"]][0])),
        } for v in volunteers.values()],
    }


# ---- training labels -------------------------------------------------------------------------------------------

def _crowd_label(rec: dict) -> str | None:
    """The crowd's answer for one outline, by the same rule that flags it: "right" unless flagged, and when flagged,
    whichever of "too_much" or "too_little" carries more voter weight (a tie goes to "too_much"). None while no
    trusted vote is in, since nobody trusted having looked is not the same as "looks right"."""
    if rec["concern"] is None:
        return None
    if not rec["flagged"]:
        return scoring.ANSWER_RIGHT
    weight: dict[str, float] = defaultdict(float)
    for answer, w in rec["weighted"]:
        weight[answer] += w
    return max((scoring.ANSWER_TOO_MUCH, scoring.ANSWER_TOO_LITTLE), key=lambda a: weight[a])


def training_labels() -> list[dict]:
    """Every outline the crowd has settled, as one labeled example for a future outline checker: a model that learns
    which AI outlines are wrong, so people only see the ones it is unsure about.

    An outline counts once it has MIN_VOTES votes and at least one trusted vote, the same rule the pilot report uses.
    Gold checks are left out, because their answers are already known and are what weight the volunteers.
    ``planted_truth`` is the answer we planted, there only to measure the crowd in this pilot; crowd labels on real
    model output will not have one."""
    with session_scope() as s:
        items, _ = _scored(s)
    out = []
    for r in sorted(items, key=lambda r: (r["case_number"], r["structure"])):
        label = _crowd_label(r)
        if r["is_gold"] or r["votes"] < scoring.MIN_VOTES or label is None:
            continue
        out.append({
            "item_id": r["id"], "case_id": r["case_id"], "case_number": r["case_number"], "structure": r["structure"],
            "slices": list(r["slices"]), "images": list(r["image_paths"]), "label": label,
            "concern": _round(r["concern"]), "votes": r["votes"], "answers": dict(r["answers"]),
            "taps": [dict(t) for t in r["taps"]], "planted_truth": r["truth"],
        })
    return out


def labels_summary(labels: list[dict]) -> str:
    """One plain paragraph about an export: how many outlines, which labels, and how often the crowd matched the
    mistakes we planted."""
    if not labels:
        return f"No outline has a crowd label yet (each needs {scoring.MIN_VOTES} votes, one of them trusted)."
    counts = {a: sum(1 for r in labels if r["label"] == a) for a in scoring.ANSWERS}
    agree = sum(1 for r in labels if r["label"] == r["planted_truth"])
    kinds = ", ".join(f"{counts[a]} {_ANSWER_WORDS[a]}" for a in scoring.ANSWERS)
    return (f"{len(labels)} outlines with a crowd label: {kinds}. "
            f"The crowd's label matches the planted answer on {agree} of {len(labels)}.")


# ---- hand-off --------------------------------------------------------------------------------------------------

def _task(case: dict) -> str:
    labels = [r["structure_label"] for r in case["_items"] if r["flagged"]] or case["structures"]
    task = "Second Look: " + ", ".join(labels)
    return task if len(task) <= 120 else task[:117].rstrip(", ") + "..."


def axial_slice_total(data: str | None, case_id: str) -> int | None:
    """How many axial slices the case viewer counts for this scan at full resolution, from the CT header alone (no
    voxel data is read). None when there is no dataset folder, its mount is down, or the header cannot be read."""
    if not data or not mount_health.get_monitor().is_ok():
        return None
    try:
        img = nib.load(os.path.join(data, "image_only", case_id, Constants.MAIN_NIFTI_FILENAME))
        # The stored axis that closest-canonical order turns into z (feet to head), whichever way the file runs.
        return int(img.shape[list(nib.io_orientation(img.affine)[:, 0]).index(2)])
    except Exception:  # noqa: BLE001 - any unreadable header only costs the note its exact slice numbers
        return None


def _slices_sentence(slices: list[int], total: int | None) -> str:
    """Where the three pictures are, numbered the way the case viewer's axial slice counter numbers them.

    The counter (PanTS-Demo SliceJumpInput) shows Cornerstone's getSliceIndex() + 1, and Cornerstone counts along the
    axial view's normal, which points to the feet: slice 1 is the one nearest the head, whatever order the file stores
    its slices in. ``slices`` are closest-canonical z indices, 0 nearest the feet, so the counter shows total - z."""
    shown = [total - z for z in slices] if total else []
    if shown and all(1 <= n <= total for n in shown):
        return (f"Pictures 1, 2 and 3 are axial slices {shown[0]}, {shown[1]} and {shown[2]} of {total} in the case "
                f"viewer at full resolution. To jump to one, click the slice counter at the bottom right of the axial "
                f"view and type its number. If the counter's total is not {total}, click HD first.")
    return (f"Pictures 1, 2 and 3 are axial slices N minus {slices[0]}, N minus {slices[1]} and N minus {slices[2]} "
            f"in the case viewer at full resolution, where N is the total on the axial slice counter.")


def _note(case: dict, total: int | None = None) -> str:
    """The crowd's answers in plain sentences, for the expert's Assignments tab. ``total`` is the case's axial slice
    count (axial_slice_total), which turns the shown slices into the numbers the case viewer shows."""
    lines = [f"Second Look volunteers think an outline in this case may be wrong. "
             f"Crowd concern is {round((case['concern'] or 0) * 100)} out of 100."]
    for r in case["_items"]:
        if not r["flagged"]:
            continue
        counts = ", ".join(f"{r['answers'][a]} said {_ANSWER_WORDS[a]}" for a in scoring.ANSWERS if r["answers"][a])
        lines.append(f"{r['structure_label']}: {r['votes']} checks. {counts}.")
        if len(r["slices"]) == 3:
            lines.append(_slices_sentence(r["slices"], total))
        if r["taps"]:
            spots = "; ".join(f"picture {t['image_index'] + 1} at {round(t['x'] * 100)}% across and "
                              f"{round(t['y'] * 100)}% down" for t in r["taps"][:6])
            more = f" and {len(r['taps']) - 6} more" if len(r["taps"]) > 6 else ""
            lines.append(f"Spots they tapped: {spots}{more}.")
    lines.append("Open the case and check these outlines. Volunteers only flag; nothing was changed.")
    note = "\n".join(lines)
    return note if len(note) <= 2000 else note[:1997] + "..."


def _clean_case_numbers(raw) -> list[int] | None:
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) > MAX_HANDOFF_CASES:
        raise SecondLookError("bad_cases")
    for n in raw:
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise SecondLookError("bad_cases")
    return sorted(set(raw))


def handoff(manager_id: str, assignee_id, case_numbers=None) -> list[dict]:
    """Send flagged cases to an expert: one assignment per case, marked flagged, its id stored on the case's items.

    With no ``case_numbers`` every flagged case not yet handed out is sent. Named cases must be flagged; any already
    handed out are skipped, so a second click sends nothing twice. The assignee is checked by assignment_store,
    whose AssignmentError reaches the caller before anything is created."""
    if not isinstance(assignee_id, str) or not assignee_id or len(assignee_id) > 36:
        raise SecondLookError("bad_assignee")
    wanted = _clean_case_numbers(case_numbers)
    with session_scope() as s:
        items, _ = _scored(s)
    cases = {c["case_number"]: c for c in _cases(items)}
    if wanted is None:
        targets = sorted(n for n, c in cases.items() if c["flagged"] and not c["handed_out"])
    else:
        if any(n not in cases or not cases[n]["flagged"] for n in wanted):
            raise SecondLookError("not_flagged")
        targets = [n for n in wanted if not cases[n]["handed_out"]]
    created = []
    for n in targets:
        case = cases[n]
        note = _note(case, axial_slice_total(Constants.PANTS_PATH, case["case_id"]))
        a = assignment_store.create(assignee_id=assignee_id, start=n, end=n, task=_task(case), note=note,
                                    created_by=manager_id, force=True, project_id=DEFAULT_PROJECT_ID)
        assignment_store.set_case_status(a["id"], n, assignment_store.STATUS_FLAGGED,
                                         acting_user_id=manager_id, is_manager=True)
        with session_scope() as s:
            s.execute(sql_update(SecondLookItem).where(
                SecondLookItem.case_number == n, SecondLookItem.is_tutorial.is_(False),
                SecondLookItem.handed_out_assignment_id.is_(None),
            ).values(handed_out_assignment_id=a["id"]))
        created.append({"case_number": n, "assignment_id": a["id"]})
    return created
