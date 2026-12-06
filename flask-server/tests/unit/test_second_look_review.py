"""services/second_look_review.py: the hand-off note names the shown slices the way the case viewer numbers them.

The generator stores each shown slice as a closest-canonical (RAS) z index, 0 nearest the feet. The case viewer's axial
slice counter reads Cornerstone's getSliceIndex() + 1, which counts from the head end in world space whatever order the
file stores its slices in. These tests rebuild the counter from the stored file's geometry, independently of the code
under test, on tiny synthetic scans in each storage order PanTS uses plus one with its axes permuted.
"""

import itertools

import nibabel as nib
import numpy as np
import pytest

from services import second_look_review as review

SLICES = 12
# Stored orientation -> (affine, shape). LAI stores the head end first, so its z runs the other way from RAS and LPS.
ORIENTATIONS = {
    "RAS": (np.array([[0.8, 0, 0, -40], [0, 0.8, 0, -60], [0, 0, 2.5, 100], [0, 0, 0, 1]]), (3, 4, SLICES)),
    "LPS": (np.array([[-0.8, 0, 0, 40], [0, -0.8, 0, 60], [0, 0, 2.5, -300], [0, 0, 0, 1]]), (3, 4, SLICES)),
    "LAI": (np.array([[-0.8, 0, 0, 40], [0, 0.8, 0, -60], [0, 0, -2.5, 250], [0, 0, 0, 1]]), (3, 4, SLICES)),
    "IPL": (np.array([[0, 0, -0.8, 40], [0, -0.8, 0, 60], [-2.5, 0, 0, 250], [0, 0, 0, 1]]), (SLICES, 4, 3)),
}


def _write_ct(root, case_id, affine, shape):
    """A CT whose every voxel holds its own flat index in stored order, so a canonical voxel says where it came from."""
    folder = root / "image_only" / case_id
    folder.mkdir(parents=True)
    img = nib.Nifti1Image(np.arange(np.prod(shape), dtype=np.int32).reshape(shape), affine)
    nib.save(img, str(folder / "ct.nii.gz"))
    return img


def _viewer_counter(img, voxel) -> tuple[int, int]:
    """(number, total) on the axial slice counter with the viewer's focal point on ``voxel`` (stored order), worked out
    as Cornerstone does it: the NIfTI loader turns the affine to LPS, the axial view's normal is (0, 0, -1), and
    getImageSliceDataForVolumeViewport measures the focal point from the volume corner furthest against that normal."""
    lps = np.diag([-1.0, -1.0, 1.0, 1.0]) @ img.affine
    normal = np.array([0.0, 0.0, -1.0])
    spacing = np.linalg.norm(lps[:3, :3], axis=0)
    direction = lps[:3, :3] / spacing                         # columns: each stored axis as a unit world vector

    def along(ijk):
        return float((lps @ np.append(np.asarray(ijk, dtype=float), 1.0))[:3] @ normal)

    ends = [along(c) for c in itertools.product(*[(0, n - 1) for n in img.shape[:3]])]
    lo, hi = min(ends), max(ends)
    step = float(np.linalg.norm((direction.T @ normal) * spacing))  # getSpacingInNormalDirection
    total = round((hi - lo) / step) + 1
    index = min(max(int(np.floor((along(voxel) - lo) / (hi - lo) * total)), 0), total - 1)
    return index + 1, total


@pytest.mark.parametrize("orientation", sorted(ORIENTATIONS))
def test_every_shown_slice_maps_to_the_number_on_the_viewer_counter(tmp_path, orientation):
    affine, shape = ORIENTATIONS[orientation]
    img = _write_ct(tmp_path, "PanTS_00000005", affine, shape)
    assert "".join(nib.aff2axcodes(affine)) == orientation
    total = review.axial_slice_total(str(tmp_path), "PanTS_00000005")
    assert total == SLICES

    canon = np.asarray(nib.as_closest_canonical(img).dataobj)  # the generator's voxel order
    for z in range(SLICES):
        stored = np.unravel_index(int(canon[1, 2, z]), shape)
        assert _viewer_counter(img, stored) == (total - z, total), (orientation, z)


def test_on_a_scan_stored_head_first_the_old_wording_named_the_wrong_slice(tmp_path):
    """On an LAI scan, canonical z 9 is the 10th slice from the bottom, which the viewer counts as slice 3 of 12."""
    affine, shape = ORIENTATIONS["LAI"]
    img = _write_ct(tmp_path, "PanTS_00000004", affine, shape)
    total = review.axial_slice_total(str(tmp_path), "PanTS_00000004")
    canon = np.asarray(nib.as_closest_canonical(img).dataobj)
    for z, expected in ((9, 3), (6, 6), (3, 9)):
        assert _viewer_counter(img, np.unravel_index(int(canon[0, 0, z]), shape)) == (expected, total)
    sentence = review._slices_sentence([9, 6, 3], total)
    assert sentence.startswith("Pictures 1, 2 and 3 are axial slices 3, 6 and 9 of 12 in the case viewer at full "
                               "resolution.")
    assert "If the counter's total is not 12, click HD first." in sentence
    assert "counted up from the bottom" not in sentence


def test_without_a_readable_scan_the_note_says_how_to_count(tmp_path):
    wording = ("Pictures 1, 2 and 3 are axial slices N minus 30, N minus 20 and N minus 10 in the case viewer at full "
               "resolution, where N is the total on the axial slice counter.")
    assert review.axial_slice_total(str(tmp_path), "PanTS_00000005") is None   # no file
    assert review.axial_slice_total(None, "PanTS_00000005") is None            # no dataset folder
    (tmp_path / "image_only" / "PanTS_00000006").mkdir(parents=True)
    (tmp_path / "image_only" / "PanTS_00000006" / "ct.nii.gz").write_bytes(b"not a scan")
    assert review.axial_slice_total(str(tmp_path), "PanTS_00000006") is None
    assert review._slices_sentence([30, 20, 10], None) == wording
    # A total that cannot hold the stored slices (a different scan, say) is not trusted either.
    assert review._slices_sentence([30, 20, 10], 25) == wording


def test_a_dataset_mount_that_is_down_is_not_touched(tmp_path, monkeypatch):
    affine, shape = ORIENTATIONS["RAS"]
    _write_ct(tmp_path, "PanTS_00000005", affine, shape)

    class Down:
        def is_ok(self):
            return False

    monkeypatch.setattr(review.mount_health, "get_monitor", lambda: Down())
    assert review.axial_slice_total(str(tmp_path), "PanTS_00000005") is None


def test_the_slice_wording_is_plain():
    for sentence in (review._slices_sentence([30, 20, 10], 146), review._slices_sentence([30, 20, 10], None)):
        assert "—" not in sentence and "–" not in sentence
