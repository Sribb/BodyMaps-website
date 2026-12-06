"""Reading PanTS cases and turning one structure into a Second Look item, for the generator and the learning guide.

scripts/second_look_generate.py makes the scored checks from the pilot cases and services/second_look_guide_assets.py
makes the guide and the practice items from the teaching case. Both load scans, pick the three shown slices, plant
mistakes and save pictures the same way, so that code lives here once. Everything works in closest-canonical (RAS)
voxel order (see services/second_look_render.py). The dataset folder is only read.
"""

import os

import nibabel as nib
import numpy as np

from services import second_look_planting as planting
from services import second_look_render as render

MIN_VOLUME_MM3 = 3000.0          # smaller structures give pictures too small to judge
MIN_SLICE_AREA_MM2 = 80.0        # on each of the three shown slices


def case_id(number: int) -> str:
    return f"PanTS_{number:08d}"


def load_ct(data: str, number: int):
    """(canonical CT array, spacing mm, the original image) or None when the scan is missing or unreadable."""
    path = os.path.join(data, "image_only", case_id(number), "ct.nii.gz")
    if not os.path.isfile(path):
        return None
    img = nib.load(path)
    arr, spacing = render.to_canonical(img)
    return arr, spacing, img


def load_mask(data: str, number: int, structure: str, ct_img) -> np.ndarray | None:
    """The structure's canonical boolean mask, or None when it is missing or not on the CT's voxel grid."""
    path = os.path.join(data, "mask_only", case_id(number), "segmentations", f"{structure}.nii.gz")
    if not os.path.isfile(path):
        return None
    img = nib.load(path)
    if img.shape[:3] != ct_img.shape[:3] or not np.allclose(img.affine, ct_img.affine, atol=1e-3):
        return None
    arr, _ = render.to_canonical(img)
    return np.asarray(arr) > 0


def usable_slices(organ: np.ndarray, spacing) -> list[int] | None:
    """The three shown slices when the structure is big enough to judge on all three, else None."""
    voxel_mm3 = float(np.prod(spacing))
    if organ.sum() * voxel_mm3 < MIN_VOLUME_MM3:
        return None
    slices = planting.shown_slices(organ)
    if slices is None:
        return None
    pixel = planting.pixel_area_mm2(spacing)
    if any(organ[:, :, z].sum() * pixel < MIN_SLICE_AREA_MM2 for z in slices):
        return None
    return slices


def build_item(ct, spacing, organ, slices, variant: str, rng, large: bool = False) -> dict:
    """Plant ``variant`` (falling back to the other mistakes, then to the original) and render three pictures.
    Also returns the crop box and the shown mask, so a caller can render the correct outline on the same frame."""
    box = render.crop_box(organ, spacing)
    shown, k_changed, used = organ, None, "original"
    if variant != "original":
        order = [variant] + [v for v in planting.VARIANTS if v != variant]
        for candidate in order:
            for k in rng.permutation(3):
                broken = planting.plant(candidate, organ, spacing, slices, int(k), rng, ct=ct, region=box, large=large)
                if broken is not None:
                    shown, k_changed, used = broken, int(k), candidate
                    break
            if used != "original":
                break
    images = [render.render(ct[:, :, z], shown[:, :, z], box) for z in slices]
    return {"variant": used, "truth": planting.TRUTH[used], "changed_image_index": k_changed,
            "slices": [int(z) for z in slices], "images": images, "fell_back": used != variant, "box": box}


def save_images(out: str, batch: str, item_id: str, images) -> list[str]:
    """Write an item's pictures to <out>/<batch>/<item id>/<k>.png; the paths come back relative to ``out``."""
    folder = os.path.join(out, batch, item_id)
    os.makedirs(folder, exist_ok=True)
    rel = []
    for k, image in enumerate(images):
        image.save(os.path.join(folder, f"{k}.png"), optimize=True)
        rel.append(f"{batch}/{item_id}/{k}.png")
    return rel


def item_row(item_id: str, batch: str, number: int, structure: str, built: dict, paths: list[str], *,
             gold: bool, tutorial: bool, explanation: str | None = None) -> dict:
    """The database row for a built item (see models/second_look.py)."""
    return {"id": item_id, "batch": batch, "case_number": number, "case_id": case_id(number), "structure": structure,
            "variant": built["variant"], "truth": built["truth"], "is_gold": gold, "is_tutorial": tutorial,
            "slices": built["slices"], "changed_image_index": built["changed_image_index"], "image_paths": paths,
            "explanation": explanation}


def practice_explanation(variant: str, label: str, k: int | None) -> str:
    """The feedback sentence for a practice item, naming the picture that holds the mistake."""
    name = label[:1].lower() + label[1:]
    picture = f"picture {k + 1}" if k is not None else "every picture"
    return {
        "original": f"This outline follows the edge of the {name} closely on all three pictures. "
                    f"The right answer is Looks right.",
        "spill": f"On {picture} the outline bulges past the edge of the {name} and covers tissue next to it. "
                 f"The right answer is Covers too much.",
        "missing": f"On {picture} a bite is missing from the edge of the {name}, so part of it is left uncovered. "
                   f"The right answer is Misses part.",
        "fragment": f"On {picture} a small stray piece of outline sits away from the {name}, on tissue that is not "
                    f"part of it. The right answer is Covers too much.",
    }[variant]
