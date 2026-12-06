"""Building the Second Look learning guide and the practice items from one teaching scan (SPEC.md section 9).

A first-time volunteer does not know what organs look like on CT. Before any scored check they see a labeled map of
the belly, a card for each organ they will check (the organ on its own, then with its correct outline), three
mistakes next to the correct outline with the mistake circled, and then six practice items with the same kind of
feedback. Everything comes from one teaching case (26 by default) that is never in the check pool, so nobody
practices on a scan they are later scored on. The three mistake examples are drawn oversized (planting.TEACH_*), since
a first-timer has to see clearly what each mistake looks like; the practice items use realistic sizes.

Files go to ``<out>/guide/``, rebuilt on every run, with ``guide.json`` describing them; the server reads that
(services/second_look_guide.py) and adds the names, explanations and URLs. Practice items are ordinary tutorial rows
whose own pictures sit with the other items, and whose correct-outline pictures and mistake circle sit in the guide.
"""

import json
import os
import shutil
import uuid
from datetime import timedelta

import numpy as np

from models.job import utcnow
from services import second_look_cases as cases
from services import second_look_planting as planting
from services import second_look_render as render
from services.second_look_map import render_map
from services.second_look_text import label_for

GUIDE_DIR = "guide"
MANIFEST = "guide.json"
CHECKED = ("liver", "spleen", "kidney_left", "kidney_right", "stomach", "gall_bladder", "pancreas")
MAP_EXTRAS = ("aorta",)                     # may appear on a map, labeled, but is never checked
MAP_MIN_AREA_MM2 = 150.0                    # an organ counts as "on" a map slice from this area up
ANSWER = {"spill": "too_much", "fragment": "too_much", "missing": "too_little"}
# The three mistakes on the "three answers" screen, each on a different organ.
MISTAKE_PLAN = (
    ("spill", ("spleen", "kidney_left", "liver", "stomach")),
    ("fragment", ("kidney_right", "spleen", "kidney_left", "liver")),
    ("missing", ("kidney_left", "kidney_right", "spleen", "liver")),
)
# Six practice items in the order they are shown, each on a different organ and none repeating a mistake example.
PRACTICE_PLAN = (
    ("original", ("liver", "spleen", "kidney_right")),
    ("spill", ("kidney_left", "stomach", "spleen", "kidney_right")),
    ("missing", ("kidney_right", "spleen", "kidney_left", "liver")),
    ("original", ("stomach", "pancreas", "kidney_left", "spleen")),
    ("fragment", ("spleen", "liver", "kidney_left", "stomach")),
    ("missing", ("gall_bladder", "pancreas", "spleen", "liver", "stomach")),
)


class GuideError(RuntimeError):
    """The teaching case cannot make a guide (missing scan, or a checked organ is not outlined in it)."""


def _area_by_slice(mask: np.ndarray, spacing) -> np.ndarray:
    return mask.sum(axis=(0, 1)) * planting.pixel_area_mm2(spacing)


def map_slices(masks: dict[str, np.ndarray], spacing) -> list[int]:
    """The slice showing the most checked organs (ties: the most organ area), plus a second slice for the checked
    organs the first one misses, when there are any."""
    areas = {s: _area_by_slice(masks[s], spacing) for s in CHECKED if s in masks}
    depth = next(iter(areas.values())).shape[0]

    def best(wanted: list[str]) -> int:
        def score(z: int) -> tuple[int, float]:
            on = [s for s in wanted if areas[s][z] >= MAP_MIN_AREA_MM2]
            return len(on), float(sum(areas[s][z] for s in on))
        return max(range(depth), key=score)

    first = best(list(areas))
    left_out = [s for s in areas if areas[s][first] < MAP_MIN_AREA_MM2]
    return [first, best(left_out)] if left_out else [first]


def _save(folder: str, name: str, image) -> str:
    image.save(os.path.join(folder, f"{name}.png"), optimize=True)
    return f"{name}.png"


def _maps(folder: str, ct, masks, spacing) -> list[dict]:
    out = []
    for n, z in enumerate(map_slices(masks, spacing), start=1):
        on = {s: masks[s][:, :, z] for s in CHECKED + MAP_EXTRAS
              if s in masks and _area_by_slice(masks[s], spacing)[z] >= MAP_MIN_AREA_MM2}
        image, legend = render_map(ct[:, :, z], on, spacing)
        out.append({"file": _save(folder, f"map_{n}", image), "slice": int(z),
                    "legend": [{"structure": e["structure"], "color": e["color"]} for e in legend]})
    return out


def _cards(folder: str, ct, masks, spacing) -> list[dict]:
    """For each checked organ: the slice where it is largest, cropped as a check is, without and with its outline."""
    out = []
    for structure in CHECKED:
        organ = masks[structure]
        z = int(np.argmax(_area_by_slice(organ, spacing)))
        box = render.crop_box(organ, spacing)
        empty = np.zeros(organ.shape[:2], dtype=bool)
        out.append({"structure": structure, "slice": z,
                    "plain": _save(folder, f"organ_{structure}_plain", render.render(ct[:, :, z], empty, box)),
                    "outlined": _save(folder, f"organ_{structure}_outlined",
                                      render.render(ct[:, :, z], organ[:, :, z], box))})
    return out


def _mistakes(folder: str, ct, masks, spacing, rng) -> list[dict]:
    """One example of each mistake, oversized and on the middle shown slice, next to the correct outline. When an organ
    has no room for the oversized version (a fragment must stay inside the picture), the largest realistic size is
    tried before moving on to the next organ."""
    out = []
    for variant, preferences in MISTAKE_PLAN:
        for structure in [s for s in preferences if s in masks]:
            organ = masks[structure]
            slices = cases.usable_slices(organ, spacing)
            if slices is None:
                continue
            box = render.crop_box(organ, spacing)
            broken = planting.plant(variant, organ, spacing, slices, 1, rng, ct=ct, region=box, teach=True)
            exaggerated = broken is not None
            if broken is None:
                broken = planting.plant(variant, organ, spacing, slices, 1, rng, ct=ct, region=box, large=True)
            if broken is None:
                continue
            z = slices[1]
            correct = render.render(ct[:, :, z], organ[:, :, z], box)
            shown = render.render(ct[:, :, z], broken[:, :, z], box)
            circle = render.marker(correct, shown)
            if circle is None:
                continue
            out.append({"variant": variant, "answer": ANSWER[variant], "structure": structure, "slice": int(z),
                        "correct": _save(folder, f"mistake_{variant}_correct", correct),
                        "broken": _save(folder, f"mistake_{variant}_broken", shown),
                        "marker": circle, "exaggerated": exaggerated})
            break
        else:
            raise GuideError(f"no organ in the teaching case could show a {variant} example")
    return out


def _practice(out_dir: str, folder: str, batch: str, number: int, ct, masks, spacing, rng) -> list[dict]:
    """Six tutorial rows in PRACTICE_PLAN order, each with its correct-outline pictures and mistake circle."""
    rows: list[dict] = []
    taken: set[str] = set()
    start = utcnow()
    for variant, preferences in PRACTICE_PLAN:
        for structure in [s for s in preferences if s in masks and s not in taken]:
            organ = masks[structure]
            slices = cases.usable_slices(organ, spacing)
            if slices is None:
                continue
            built = cases.build_item(ct, spacing, organ, slices, variant, rng, large=True)
            if built["variant"] != variant:
                continue
            k = built["changed_image_index"]
            correct = [render.render(ct[:, :, z], organ[:, :, z], built["box"]) for z in built["slices"]]
            circle = render.marker(correct[k], built["images"][k]) if k is not None else None
            if k is not None and circle is None:
                continue
            item_id = str(uuid.uuid4())
            paths = cases.save_images(out_dir, batch, item_id, built["images"])
            row = cases.item_row(item_id, batch, number, structure, built, paths, gold=False, tutorial=True,
                                 explanation=cases.practice_explanation(variant, label_for(structure), k))
            if k is not None:
                row["correct_image_paths"] = [f"{GUIDE_DIR}/{_save(folder, f'practice_{item_id}_{j}', image)}"
                                              for j, image in enumerate(correct)]
                row["marker"] = {"image_index": k, **circle}
            row["created_at"] = start + timedelta(milliseconds=len(rows))     # keeps the plan's order
            rows.append(row)
            taken.add(structure)
            break
        else:
            raise GuideError(f"no organ in the teaching case could make a {variant} practice item")
    return rows


def _fresh_folder(out_dir: str) -> str:
    root = os.path.realpath(out_dir)
    folder = os.path.join(root, GUIDE_DIR)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    return folder


def build(data: str, out_dir: str, number: int, batch: str, seed: int) -> tuple[list[dict], dict]:
    """Make the guide files and the practice rows from teaching case ``number``. Returns (rows, manifest)."""
    loaded = cases.load_ct(data, number)
    if loaded is None:
        raise GuideError(f"the teaching case {number} has no CT")
    ct, spacing, img = loaded
    masks = {}
    for structure in CHECKED + MAP_EXTRAS:
        mask = cases.load_mask(data, number, structure, img)
        if mask is not None and mask.any():
            masks[structure] = mask
    absent = [s for s in CHECKED if s not in masks]
    if absent:
        raise GuideError(f"the teaching case {number} has no usable outline for: {', '.join(absent)} "
                         f"(is its CT the full scan, on the same grid as its masks?)")
    rng = np.random.default_rng([seed, number, 9])
    folder = _fresh_folder(out_dir)
    manifest = {"case_number": number, "case_id": cases.case_id(number), "maps": _maps(folder, ct, masks, spacing),
                "structures": _cards(folder, ct, masks, spacing),
                "mistakes": _mistakes(folder, ct, masks, spacing, rng)}
    rows = _practice(out_dir, folder, batch, number, ct, masks, spacing, rng)
    with open(os.path.join(folder, MANIFEST), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return rows, manifest
