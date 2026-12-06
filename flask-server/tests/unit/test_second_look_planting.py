"""Planted Second Look mistakes and the check pictures, on small synthetic volumes.

Each kind of mistake must change only what it claims: a spill adds voxels only outside the structure and only near
the chosen slice, a missing piece removes voxels only from the structure, a fragment leaves the structure itself
alone. Sizes are in millimetres, so the volume here has thick slices on purpose. The pictures must be radiological:
the patient's right on the image's left and the front of the body at the top, whatever the scan's own orientation.
"""

import nibabel as nib
import numpy as np
import pytest
from scipy import ndimage

from services import second_look_planting as P
from services import second_look_render as R

SPACING = (1.0, 1.0, 2.5)          # thick slices: millimetres and voxels differ along z
CYAN = np.array(R.OUTLINE_RGB)


def organ_volume(shape=(90, 90, 40), radii_mm=(22.0, 16.0, 35.0)) -> np.ndarray:
    """An ellipsoid 'organ' in the middle of a volume, with room around it for a fragment."""
    grids = np.ogrid[tuple(slice(0, n) for n in shape)]
    centre = [n / 2.0 for n in shape]
    total = sum(((g - c) * s / r) ** 2 for g, c, s, r in zip(grids, centre, SPACING, radii_mm))
    return total <= 1.0


def soft_tissue_ct(shape=(90, 90, 40)) -> np.ndarray:
    return np.full(shape, 40, dtype=np.int16)


@pytest.fixture()
def organ():
    return organ_volume()


@pytest.fixture()
def slices(organ):
    return P.shown_slices(organ)


def changed_slices(before: np.ndarray, after: np.ndarray) -> set[int]:
    return set(np.flatnonzero((before != after).any(axis=(0, 1))).tolist())


def test_shown_slices_are_top_first_and_hold_the_structure(organ, slices):
    assert len(set(slices)) == 3 and slices == sorted(slices, reverse=True)
    assert all(organ[:, :, z].any() for z in slices)
    zs = np.flatnonzero(organ.any(axis=(0, 1)))
    lo, hi = zs[0], zs[-1]
    for z, f in zip(slices, P.SLICE_FRACTIONS):
        assert abs(z - (hi - f * (hi - lo))) <= 1


def test_a_structure_too_short_for_three_slices_is_refused():
    flat = np.zeros((10, 10, 10), bool)
    flat[3:6, 3:6, 4:6] = True
    assert P.shown_slices(flat) is None


def test_the_slab_never_reaches_another_shown_slice(slices):
    for k in range(3):
        lo, hi = P.slab_around(slices, k)
        assert lo <= slices[k] <= hi
        assert not any(lo <= z <= hi for j, z in enumerate(slices) if j != k)


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("k", [0, 1, 2])
def test_spill_adds_only_outside_the_organ_near_the_chosen_slice(organ, slices, seed, k):
    slab = P.slab_around(slices, k)
    broken = P.plant_spill(organ, SPACING, slices[k], slab, np.random.default_rng(seed), ct=soft_tissue_ct())
    assert broken is not None
    added = broken & ~organ
    assert (broken & organ).sum() == organ.sum()                  # nothing taken away
    assert added[:, :, slices[k]].any()                            # visible on its picture
    assert changed_slices(organ, broken) <= set(range(slab[0], slab[1] + 1))
    distance = ndimage.distance_transform_edt(~organ, sampling=SPACING)
    assert distance[added].max() <= P.SPILL_GROW_MM[1] + 1e-6     # grows at most 8 mm, measured in mm
    assert added.sum() * np.prod(SPACING) <= 4 / 3 * np.pi * (P.SPILL_BALL_MM[1] / 2) ** 3


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("k", [0, 1, 2])
def test_missing_removes_only_from_the_organ_near_the_chosen_slice(organ, slices, seed, k):
    slab = P.slab_around(slices, k)
    broken = P.plant_missing(organ, SPACING, slices[k], slab, np.random.default_rng(seed))
    assert broken is not None
    removed = organ & ~broken
    assert not (broken & ~organ).any()                             # nothing added
    assert changed_slices(organ, broken) <= set(range(slab[0], slab[1] + 1))
    share = removed[:, :, slices[k]].sum() / organ[:, :, slices[k]].sum()
    assert P.MISSING_SHARE[0] <= share <= P.MISSING_SHARE[1]       # a visible bite, not the whole outline
    # every removed voxel lies within one ball of at most 25 mm across
    pts = np.argwhere(removed) * np.array(SPACING)
    assert np.linalg.norm(pts - pts.mean(axis=0), axis=1).max() <= P.MISSING_BALL_MM[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("k", [0, 1, 2])
def test_fragment_leaves_the_organ_alone(organ, slices, seed, k):
    slab = P.slab_around(slices, k)
    box = R.crop_box(organ, SPACING)
    broken = P.plant_fragment(organ, SPACING, slices[k], slab, np.random.default_rng(seed),
                              region=box, ct=soft_tissue_ct())
    assert broken is not None
    blob = broken & ~organ
    assert (broken & organ).sum() == organ.sum()                   # the organ is untouched
    assert not (ndimage.binary_dilation(organ) & blob).any()       # and not even touched
    assert blob[:, :, slices[k]].any()
    assert changed_slices(organ, broken) <= set(range(slab[0], slab[1] + 1))
    # the blob's centre on its slice is 15-30 mm from the organ, measured in mm
    plane_distance = ndimage.distance_transform_edt(~organ[:, :, slices[k]], sampling=SPACING[:2])
    cx, cy = np.argwhere(blob[:, :, slices[k]]).mean(axis=0).round().astype(int)
    assert P.FRAGMENT_DISTANCE_MM[0] - 1.5 <= plane_distance[cx, cy] <= P.FRAGMENT_DISTANCE_MM[1] + 1.5
    # and it stays inside the part of the slice the picture shows
    xs, ys = np.nonzero(blob[:, :, slices[k]])
    assert box[0] <= xs.min() and xs.max() < box[1] and box[2] <= ys.min() and ys.max() < box[3]


def test_fragment_avoids_air(organ, slices):
    air = np.full(organ.shape, -1000, dtype=np.int16)
    slab = P.slab_around(slices, 1)
    assert P.plant_fragment(organ, SPACING, slices[1], slab, np.random.default_rng(0), ct=air) is None


def test_plant_dispatches_and_large_uses_the_top_of_the_range(organ, slices):
    for variant in P.VARIANTS:
        broken = P.plant(variant, organ, SPACING, slices, 1, np.random.default_rng(5), ct=soft_tissue_ct(),
                         region=R.crop_box(organ, SPACING), large=True)
        assert broken is not None and changed_slices(organ, broken)
    with pytest.raises(ValueError):
        P.plant("original", organ, SPACING, slices, 1, np.random.default_rng(5))
    assert P.TRUTH == {"original": "right", "spill": "too_much", "fragment": "too_much", "missing": "too_little"}


def test_teaching_examples_change_more_of_the_shown_slice_than_the_largest_real_mistake(organ, slices):
    """The Learn screen's examples are oversized on purpose; checks and practice never use these sizes."""
    z = slices[1]
    for variant in ("spill", "missing"):
        sizes = {}
        for kind in ("large", "teach"):
            broken = P.plant(variant, organ, SPACING, slices, 1, np.random.default_rng(3), ct=soft_tissue_ct(),
                             region=R.crop_box(organ, SPACING), **{kind: True})
            assert broken is not None
            sizes[kind] = int((broken[:, :, z] != organ[:, :, z]).sum())
        assert sizes["teach"] > 1.5 * sizes["large"], (variant, sizes)
    assert P.TEACH_SPILL_BALL_MM > P.SPILL_BALL_MM[1] and P.TEACH_MISSING_BALL_MM > P.MISSING_BALL_MM[1]
    assert P.TEACH_FRAGMENT_SIZE_MM > P.FRAGMENT_SIZE_MM[1]


# ---- pictures ---------------------------------------------------------------------------------------------------

def cyan_centre(image) -> tuple[float, float]:
    """(row, column) of the outline's pixels, as shares of the picture's height and width."""
    a = np.asarray(image).astype(int)
    rows, cols = np.nonzero(np.abs(a - CYAN).sum(axis=2) == 0)
    return rows.mean() / a.shape[0], cols.mean() / a.shape[1]


def test_radiological_puts_patient_right_on_the_left_and_front_on_top():
    plane = np.zeros((5, 4))
    plane[4, 3] = 1.0          # RAS: highest x is the patient's right, highest y the front
    image = R.radiological(plane)
    assert image.shape == (4, 5) and image[0, 0] == 1.0


@pytest.mark.parametrize("affine,right_index", [
    (np.diag([1.0, 1.0, 1.0, 1.0]), "high"),       # RAS: x grows toward the patient's right
    (np.diag([-1.0, -1.0, 1.0, 1.0]), "low"),      # LPS: x grows toward the patient's left
    (np.diag([-1.0, 1.0, -1.0, 1.0]), "low"),      # LAI
])
def test_a_right_sided_organ_lands_on_the_left_half(affine, right_index):
    shape = (60, 60, 12)
    ct = np.zeros(shape, dtype=np.int16)
    mask = np.zeros(shape, dtype=np.uint8)
    xs = slice(42, 56) if right_index == "high" else slice(4, 18)
    front = slice(42, 56) if affine[1, 1] > 0 else slice(4, 18)    # anterior side of the array
    mask[xs, front, 3:9] = 1
    ct_canon, spacing = R.to_canonical(nib.Nifti1Image(ct, affine))
    mask_canon, _ = R.to_canonical(nib.Nifti1Image(mask, affine))
    organ = np.asarray(mask_canon) > 0
    image = R.render(np.asarray(ct_canon)[:, :, 6], organ[:, :, 6], (0, shape[0], 0, shape[1]))
    row, col = cyan_centre(image)
    assert col < 0.5, "the patient's right must be on the image's left"
    assert row < 0.5, "the front of the body must be at the top"


def test_window_is_soft_tissue():
    out = R.window(np.array([-1000.0, -160.0, 40.0, 240.0, 3000.0]))
    assert out.tolist()[:2] == [0, 0] and out[2] in (127, 128) and out.tolist()[3:] == [255, 255]


def test_crop_is_a_square_in_mm_with_the_margin(organ):
    x0, x1, y0, y1 = R.crop_box(organ, SPACING)
    assert (x1 - x0) * SPACING[0] == pytest.approx((y1 - y0) * SPACING[1], abs=1.0)
    xs = np.flatnonzero(organ.any(axis=(1, 2)))
    assert x0 <= xs[0] - R.MARGIN_MM / SPACING[0] + 1 and x1 >= xs[-1] + R.MARGIN_MM / SPACING[0]


def test_render_draws_a_cyan_outline_over_a_light_fill(organ, slices):
    box = R.crop_box(organ, SPACING)
    image = R.render(soft_tissue_ct()[:, :, slices[1]], organ[:, :, slices[1]], box)
    a = np.asarray(image)
    assert image.size == (R.SIZE_PX, R.SIZE_PX) and a.shape[2] == 3
    assert (np.abs(a.astype(int) - CYAN).sum(axis=2) == 0).sum() > 100           # the 2 px line
    grey = R.window(np.array([40.0]))[0]
    filled = np.round(grey * (1 - R.FILL_ALPHA) + CYAN * R.FILL_ALPHA).astype(int)
    assert (np.abs(a[R.SIZE_PX // 2, R.SIZE_PX // 2].astype(int) - filled) <= 1).all()   # 18% fill inside
