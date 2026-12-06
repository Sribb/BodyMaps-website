"""Breaking an expert outline on purpose, in the three ways real outlines go wrong, for Second Look's known answers.

A Second Look check shows one structure on three axial slices. To measure whether volunteers catch bad outlines we
need outlines whose answer we know, so scripts/second_look_generate.py copies an expert outline and plants one
mistake in it:

- spill: inside a 15-20 mm ball centred on the edge, the outline grows outward by 6-8 mm, the way a model leaks
  into a neighbouring organ;
- fragment: a separate 8-12 mm blob 15-30 mm away from the structure, on soft tissue, the way a model leaves a
  stray piece behind;
- missing: the outline is cut away inside a 15-25 mm ball centred on the edge, the way a model stops short.

Every size is in millimetres through the voxel spacing, so a mistake looks the same on a 0.6 mm and a 5 mm scan.
Each mistake is centred on one of the three shown slices and kept inside a slab of slices closer to that slice than
to the other two, so exactly one picture shows it and ``changed_image_index`` is honest. The arrays are in
closest-canonical (RAS) voxel order, z running from the feet to the head. Everything here is pure numpy and scipy:
it takes arrays and a random generator and returns a new mask, so it is tested on small synthetic volumes.
"""

import numpy as np
from scipy import ndimage

SLICE_FRACTIONS = (0.3, 0.5, 0.7)      # of the structure's top-to-bottom extent, top first
SPILL_BALL_MM = (15.0, 20.0)           # ball diameter
SPILL_GROW_MM = (6.0, 8.0)
FRAGMENT_SIZE_MM = (8.0, 12.0)         # blob diameter
FRAGMENT_DISTANCE_MM = (15.0, 30.0)    # from the structure to the blob's centre
MISSING_BALL_MM = (15.0, 25.0)         # ball diameter
MIN_VISIBLE_MM2 = 25.0                 # a planted change smaller than this on its picture is too hard to see
MISSING_SHARE = (0.04, 0.45)           # of the structure's area on the picture that a bite may remove
SOFT_TISSUE_HU = (-150.0, 250.0)       # where a stray fragment can sit
BODY_HU = -300.0                       # above this a voxel is tissue, not air or lung
# The Learn screen's three teaching examples are drawn far bigger than any real check, so a first-timer who has never
# seen a CT cannot miss them. Checks and practice items never use these sizes.
TEACH_SPILL_BALL_MM = 40.0
TEACH_SPILL_GROW_MM = 15.0
TEACH_FRAGMENT_SIZE_MM = 22.0
TEACH_FRAGMENT_DISTANCE_MM = (20.0, 35.0)
TEACH_MISSING_BALL_MM = 45.0


def shown_slices(organ: np.ndarray) -> list[int] | None:
    """The three z indices to show, at 30%, 50% and 70% of the way down the structure, each one that holds it.
    None when the structure is too short to give three different slices."""
    zs = np.flatnonzero(organ.any(axis=(0, 1)))
    if len(zs) < 3:
        return None
    lo, hi = int(zs[0]), int(zs[-1])
    picks = []
    for f in SLICE_FRACTIONS:
        target = hi - f * (hi - lo)
        picks.append(int(zs[np.argmin(np.abs(zs - target))]))
    return picks if len(set(picks)) == 3 else None


def slab_around(slices: list[int], k: int) -> tuple[int, int]:
    """The z range (both ends included) of slices closer to shown slice k than to either other shown slice."""
    gap = min(abs(s - slices[k]) for j, s in enumerate(slices) if j != k)
    half = max(0, (gap - 1) // 2)
    return slices[k] - half, slices[k] + half


def pixel_area_mm2(spacing) -> float:
    return float(spacing[0]) * float(spacing[1])


def _local_box(center, reach_mm: float, spacing, shape) -> tuple[slice, slice, slice]:
    """Index box around ``center`` reaching ``reach_mm`` in every direction, clipped to the volume."""
    out = []
    for c, s, n in zip(center, spacing, shape):
        steps = int(np.ceil(reach_mm / float(s)))
        out.append(slice(max(0, int(c) - steps), min(int(n), int(c) + steps + 1)))
    return tuple(out)


def _ellipsoid(box, center, radii_mm, spacing) -> np.ndarray:
    """Boolean ellipsoid over the box, with semi-axes in mm."""
    grids = np.ogrid[box[0], box[1], box[2]]
    total = sum(((g - c) * float(s) / float(r)) ** 2 for g, c, s, r in zip(grids, center, spacing, radii_mm))
    return total <= 1.0


def _in_slab(box, slab: tuple[int, int]) -> np.ndarray:
    z = np.arange(box[2].start, box[2].stop)
    return ((z >= slab[0]) & (z <= slab[1]))[None, None, :]


def _edge_points(plane: np.ndarray) -> np.ndarray:
    """(x, y) of the structure's edge pixels on one slice."""
    return np.argwhere(plane & ~ndimage.binary_erosion(plane))


def _apply(organ: np.ndarray, box, change: np.ndarray, add: bool) -> np.ndarray:
    out = organ.copy()
    if add:
        out[box] |= change
    else:
        out[box] &= ~change
    return out


def plant_spill(organ: np.ndarray, spacing, z: int, slab: tuple[int, int], rng: np.random.Generator,
                ct: np.ndarray | None = None, ball_mm=SPILL_BALL_MM, grow_mm=SPILL_GROW_MM,
                tries: int = 24) -> np.ndarray | None:
    """Grow the outline outward inside a ball on its edge at slice z. Adds voxels only outside the structure.

    Several edge points are tried and the one whose growth covers the most tissue (not air) on the shown slice wins:
    a real spill runs into a neighbour, not into the air outside the body."""
    radius = rng.uniform(*ball_mm) / 2.0
    grow = rng.uniform(*grow_mm)
    points = _edge_points(organ[:, :, z])
    if len(points) == 0:
        return None
    best, best_score = None, 0
    for i in rng.choice(len(points), size=min(tries, len(points)), replace=False):
        center = (int(points[i][0]), int(points[i][1]), z)
        box = _local_box(center, radius + grow, spacing, organ.shape)
        local = organ[box]
        distance = ndimage.distance_transform_edt(~local, sampling=spacing)
        added = (_ellipsoid(box, center, (radius,) * 3, spacing) & ~local & (distance <= grow)
                 & _in_slab(box, slab))
        on_slice = added[:, :, z - box[2].start]
        if ct is not None:
            on_slice = on_slice & (ct[box][:, :, z - box[2].start] > BODY_HU)
        score = int(on_slice.sum())
        if score > best_score:
            best, best_score = (box, added), score
    if best is None or best_score * pixel_area_mm2(spacing) < MIN_VISIBLE_MM2:
        return None
    return _apply(organ, best[0], best[1], add=True)


def plant_missing(organ: np.ndarray, spacing, z: int, slab: tuple[int, int], rng: np.random.Generator,
                  ball_mm=MISSING_BALL_MM, tries: int = 24) -> np.ndarray | None:
    """Cut the outline away inside a ball centred on its edge at slice z. Removes voxels only from the structure.

    The bite must remove a visible but partial share of the structure on the shown slice; a bite that would erase
    most of it is retried smaller, since an outline that simply vanishes cannot be judged."""
    plane = organ[:, :, z]
    area = int(plane.sum())
    points = _edge_points(plane)
    if area == 0 or len(points) == 0:
        return None
    radius = rng.uniform(*ball_mm) / 2.0
    while radius >= 4.0:
        for i in rng.choice(len(points), size=min(tries, len(points)), replace=False):
            center = (int(points[i][0]), int(points[i][1]), z)
            box = _local_box(center, radius, spacing, organ.shape)
            removed = _ellipsoid(box, center, (radius,) * 3, spacing) & organ[box] & _in_slab(box, slab)
            on_slice = int(removed[:, :, z - box[2].start].sum())
            share = on_slice / area
            if MISSING_SHARE[0] <= share <= MISSING_SHARE[1] and on_slice * pixel_area_mm2(spacing) >= MIN_VISIBLE_MM2:
                return _apply(organ, box, removed, add=False)
        radius *= 0.8
    return None


def plant_fragment(organ: np.ndarray, spacing, z: int, slab: tuple[int, int], rng: np.random.Generator,
                   region: tuple[int, int, int, int] | None = None, ct: np.ndarray | None = None,
                   size_mm=FRAGMENT_SIZE_MM, distance_mm=FRAGMENT_DISTANCE_MM, tries: int = 200) -> np.ndarray | None:
    """Add a separate blob 15-30 mm from the structure on slice z. Never touches the structure itself.

    ``region`` (x0, x1, y0, y1, end exclusive) is the part of the slice the picture shows; the blob is kept fully
    inside it so the mistake is on screen. With ``ct`` the blob sits on soft tissue, where real stray pieces land."""
    diameter = rng.uniform(*size_mm)
    radii = tuple(diameter / 2.0 * rng.uniform(0.85, 1.15) for _ in range(3))
    plane = organ[:, :, z]
    if not plane.any():
        return None
    distance = ndimage.distance_transform_edt(~plane, sampling=spacing[:2])
    allowed = (distance >= distance_mm[0]) & (distance <= distance_mm[1])
    if region is not None:
        inset = [int(np.ceil((max(radii) + 2.0) / float(s))) for s in spacing[:2]]
        keep = np.zeros_like(allowed)
        x0, x1, y0, y1 = region
        keep[max(0, x0 + inset[0]):max(0, x1 - inset[0]), max(0, y0 + inset[1]):max(0, y1 - inset[1])] = True
        allowed &= keep
    if ct is not None:
        hu = ct[:, :, z]
        allowed &= (hu > SOFT_TISSUE_HU[0]) & (hu < SOFT_TISSUE_HU[1])
    points = np.argwhere(allowed)
    if len(points) == 0:
        return None
    for i in rng.permutation(len(points))[:tries]:
        center = (int(points[i][0]), int(points[i][1]), z)
        box = _local_box(center, max(radii) + 2.0, spacing, organ.shape)
        blob = _ellipsoid(box, center, radii, spacing) & _in_slab(box, slab)
        if blob[:, :, z - box[2].start].sum() * pixel_area_mm2(spacing) < MIN_VISIBLE_MM2:
            continue
        if (ndimage.binary_dilation(blob) & organ[box]).any():
            continue
        return _apply(organ, box, blob, add=True)
    return None


VARIANTS = ("spill", "fragment", "missing")
TRUTH ={"original": "right", "spill": "too_much", "fragment": "too_much", "missing": "too_little"}


def plant(variant: str, organ: np.ndarray, spacing, slices: list[int], k: int, rng: np.random.Generator,
          ct: np.ndarray | None = None, region=None, large: bool = False, teach: bool = False) -> np.ndarray | None:
    """One planted mistake of ``variant`` on shown slice k, or None when this structure has no room for it.
    ``large`` uses the top of every size range, for practice items that should be easy to see. ``teach`` uses the
    oversized TEACH_* sizes, only for the Learn screen's examples, which say on screen that they are exaggerated."""
    z, slab = slices[k], slab_around(slices, k)
    if variant == "spill":
        sizes = ({"ball_mm": (TEACH_SPILL_BALL_MM,) * 2, "grow_mm": (TEACH_SPILL_GROW_MM,) * 2} if teach
                 else {"ball_mm": (SPILL_BALL_MM[1],) * 2, "grow_mm": (SPILL_GROW_MM[1],) * 2} if large else {})
        return plant_spill(organ, spacing, z, slab, rng, ct=ct, **sizes)
    if variant == "missing":
        sizes = ({"ball_mm": (TEACH_MISSING_BALL_MM,) * 2} if teach
                 else {"ball_mm": (MISSING_BALL_MM[1],) * 2} if large else {})
        return plant_missing(organ, spacing, z, slab, rng, **sizes)
    if variant == "fragment":
        sizes = ({"size_mm": (TEACH_FRAGMENT_SIZE_MM,) * 2, "distance_mm": TEACH_FRAGMENT_DISTANCE_MM} if teach
                 else {"size_mm": (FRAGMENT_SIZE_MM[1],) * 2} if large else {})
        return plant_fragment(organ, spacing, z, slab, rng, region=region, ct=ct, **sizes)
    raise ValueError(variant)
