#!/usr/bin/env python3
"""Make the Second Look checks: pictures of expert outlines, some broken on purpose, and their database rows.

    python flask-server/scripts/second_look_generate.py --data /path/to/PanTS --out flask-server/data/second_look \\
        --cases 1-25 --structures liver,spleen,kidney_left,kidney_right,stomach,gall_bladder,pancreas \\
        --per-case 3 --broken-share 0.15 --gold-broken-share 0.5 --gold-share 0.2 --seed 7 --guide-case 26 --reset

Each case gets ``--per-case`` different structures, picked at random from ``--structures``. ``--gold-share`` of the
checks are gold, the hidden known-answer checks that score volunteers. Some checks are broken on purpose (spill,
fragment or missing, see services/second_look_planting.py): ``--broken-share`` of the regular checks and
``--gold-broken-share`` of the gold ones (by default the same share; 0.5 keeps a volunteer who always says "Looks
right" from earning weight when the regular share is low). Nothing on a check marks it as gold.

The learning guide and the six practice items come from ``--guide-case`` (26 by default), which must not be one of
the checked cases, so nobody practices on a scan they are scored on. See services/second_look_guide_assets.py; its
files go to ``<out>/guide/``.

Pictures go to ``<out>/<batch>/<item id>/<k>.png``; the folder names say nothing about the answer. A manifest with
every answer goes to ``<out>/<batch>/manifest.json`` and is never served. Rows go into the database the server uses
(DATABASE_URL, a .env next to app.py is loaded). The server reads the pictures from Constants.SECOND_LOOK_PATH, so
point ``--out`` there (the default) or set SECOND_LOOK_PATH to the same folder. ``--reset`` first removes every
existing check and its answers. The dataset folder is only read.
"""

import argparse
import json
import os
import shutil
import sys
import time
import uuid

SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(SERVER)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(dotenv_path=os.path.join(SERVER, ".env"))

import numpy as np  # noqa: E402
from sqlalchemy import delete, inspect, select  # noqa: E402

from constants import Constants  # noqa: E402
from models.engine import get_engine, session_scope  # noqa: E402
from models.second_look import SecondLookItem, SecondLookVote  # noqa: E402
from services import second_look_guide_assets as guide_assets  # noqa: E402
from services import second_look_planting as planting  # noqa: E402
# Re-exported: the case helpers used to live here and the validation scripts still reach them through this module.
from services.second_look_cases import (  # noqa: E402,F401
    build_item, case_id, item_row, load_ct, load_mask, practice_explanation, save_images, usable_slices,
)

DEFAULT_STRUCTURES = "liver,spleen,kidney_left,kidney_right,stomach,gall_bladder,pancreas"


def parse_cases(spec: str) -> list[int]:
    """'1-25,31' -> [1, ..., 25, 31]."""
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        lo, _, hi = part.partition("-")
        first, last = int(lo), int(hi or lo)
        if first < 1 or last < first:
            raise ValueError(f"bad case range {part!r}")
        out.extend(range(first, last + 1))
    return sorted(set(out))


def plan_slots(n: int, broken_share: float, gold_share: float, rng: np.random.Generator,
               gold_broken_share: float | None = None) -> list[dict]:
    """n check slots in random order: which are gold, and which are broken (variants evenly mixed over all broken).

    ``broken_share`` is the broken share among the regular (non-gold) checks and ``gold_broken_share`` among the gold
    ones; it defaults to ``broken_share``. They are separate because a realistic broken share is low, and gold with
    that mix would be mostly correct outlines: a volunteer who always answers "Looks right" would score high on gold
    and earn weight. A balanced gold set (0.5) makes that strategy score about a coin flip, so it earns none. No item
    carries anything that marks it as gold, so volunteers still cannot tell which checks are gold."""
    if gold_broken_share is None:
        gold_broken_share = broken_share
    n_gold = int(round(n * gold_share))
    gold_broken = int(round(n_gold * gold_broken_share))
    n_broken = gold_broken + int(round((n - n_gold) * broken_share))
    gold_right = n_gold - gold_broken
    variants = [planting.VARIANTS[i % len(planting.VARIANTS)] for i in rng.permutation(n_broken)]
    slots = [{"variant": v, "gold": i < gold_broken} for i, v in enumerate(variants)]
    slots += [{"variant": "original", "gold": i < gold_right} for i in range(n - n_broken)]
    return [slots[i] for i in rng.permutation(len(slots))]


def reset(out: str) -> int:
    """Remove every check, its answers and its pictures (the ones under ``out``). Volunteers are kept."""
    with session_scope() as s:
        rows = s.execute(select(SecondLookItem.image_paths)).scalars().all()
        s.execute(delete(SecondLookVote))
        s.execute(delete(SecondLookItem))
    root = os.path.realpath(out)
    for paths in rows:
        if not paths:
            continue
        folder = os.path.realpath(os.path.join(root, os.path.dirname(str(paths[0]))))
        if folder != root and os.path.commonpath([root, folder]) == root and os.path.isdir(folder):
            shutil.rmtree(folder)
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", required=True, help="the PanTS folder holding image_only/ and mask_only/")
    parser.add_argument("--out", default=Constants.SECOND_LOOK_PATH, help="where pictures and the manifest go")
    parser.add_argument("--cases", default="1-25", help="case numbers, such as 1-25 or 1-10,31")
    parser.add_argument("--structures", default=DEFAULT_STRUCTURES, help="comma separated segmentation names")
    parser.add_argument("--per-case", type=int, default=3)
    parser.add_argument("--broken-share", type=float, default=0.4, help="broken share among the regular checks")
    parser.add_argument("--gold-share", type=float, default=0.2)
    parser.add_argument("--gold-broken-share", type=float, default=None,
                        help="broken share among the gold checks (default: --broken-share)")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--guide-case", type=int, default=26,
                        help="the teaching case for the guide and practice; never one of --cases")
    parser.add_argument("--batch", default=None, help="a name for this run (default: seed<seed>)")
    parser.add_argument("--reset", action="store_true", help="remove every existing check and its answers first")
    args = parser.parse_args()
    args.structures = [s.strip() for s in args.structures.split(",") if s.strip()]
    args.out = os.path.abspath(args.out)
    batch = args.batch or f"seed{args.seed}"
    if args.gold_broken_share is None:
        args.gold_broken_share = args.broken_share
    shares = (args.broken_share, args.gold_share, args.gold_broken_share)
    if not (all(0 <= v <= 1 for v in shares) and args.per_case >= 1 and args.structures):
        parser.error("shares must be between 0 and 1, --per-case at least 1, and --structures not empty")
    cases = parse_cases(args.cases)
    if args.guide_case in cases:
        parser.error(f"--guide-case {args.guide_case} is one of --cases; "
                     f"volunteers must not practice on a checked scan")
    if not inspect(get_engine()).has_table("second_look_item"):
        print("The Second Look tables are missing. Run the migration first: alembic upgrade head", file=sys.stderr)
        return 1
    if os.path.realpath(args.out) != os.path.realpath(Constants.SECOND_LOOK_PATH):
        print(f"[note] the server reads pictures from {Constants.SECOND_LOOK_PATH}; set SECOND_LOOK_PATH={args.out} "
              f"for it to find these.")
    if not args.reset:
        with session_scope() as s:
            if s.execute(select(SecondLookItem.id).where(SecondLookItem.batch == batch).limit(1)).first():
                print(f"Batch {batch} already exists. Use --reset, or --batch with a new name.", file=sys.stderr)
                return 1
    try:
        practice, guide = guide_assets.build(args.data, args.out, args.guide_case, batch, args.seed)
    except guide_assets.GuideError as e:
        print(f"The learning guide could not be made: {e}", file=sys.stderr)
        return 1
    print(f"[guide] case {args.guide_case}: {len(guide['maps'])} maps, {len(guide['structures'])} organs, "
          f"{len(guide['mistakes'])} mistakes, {len(practice)} practice items")
    if args.reset:
        print(f"[reset] removed {reset(args.out)} existing checks")

    slots = plan_slots(len(cases) * args.per_case, args.broken_share, args.gold_share, np.random.default_rng(args.seed),
                       gold_broken_share=args.gold_broken_share)
    rows: list[dict] = []
    fell_back, timings, skipped = 0, [], []
    for number in cases:
        started = time.time()
        loaded = load_ct(args.data, number)
        if loaded is None:
            skipped.append(number)
            continue
        ct, spacing, img = loaded
        rng = np.random.default_rng([args.seed, number])
        made = 0
        for structure in [args.structures[i] for i in rng.permutation(len(args.structures))]:
            if made >= args.per_case or not slots:
                break
            organ = load_mask(args.data, number, structure, img)
            slices = usable_slices(organ, spacing) if organ is not None else None
            if slices is None:
                continue
            slot = slots.pop(0)
            built = build_item(ct, spacing, organ, slices, slot["variant"], rng)
            fell_back += int(built["fell_back"])
            item_id = str(uuid.uuid4())
            paths = save_images(args.out, batch, item_id, built["images"])
            rows.append(item_row(item_id, batch, number, structure, built, paths, gold=slot["gold"], tutorial=False))
            made += 1
        if made == 0:
            skipped.append(number)
            continue
        timings.append(time.time() - started)
        print(f"[case {number}] {made} checks in {timings[-1]:.1f} s")

    with session_scope() as s:
        for row in rows + practice:
            s.add(SecondLookItem(**row))
    stats = {
        "items": len(rows), "broken": sum(r["truth"] != "right" for r in rows), "gold": sum(r["is_gold"] for r in rows),
        "gold_broken": sum(r["is_gold"] and r["truth"] != "right" for r in rows), "tutorial": len(practice),
        "variants": {v: sum(r["variant"] == v for r in rows) for v in ("original",) + planting.VARIANTS},
        "fell_back": fell_back, "cases": len(timings), "skipped_cases": skipped,
        "seconds_per_case": round(float(np.mean(timings)), 2) if timings else None,
        "guide": {"case": args.guide_case, "maps": len(guide["maps"]), "structures": len(guide["structures"]),
                  "mistakes": len(guide["mistakes"])},
    }
    manifest = {"batch": batch, "args": {k: v for k, v in vars(args).items()}, "stats": stats, "items": rows + practice}
    os.makedirs(os.path.join(args.out, batch), exist_ok=True)
    with open(os.path.join(args.out, batch, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, default=str)
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
