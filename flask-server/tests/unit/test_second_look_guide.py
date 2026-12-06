"""The Second Look learning guide's pieces: its wording, the mistake circle, the labeled map and the guide reader."""

import importlib
import json

import numpy as np
import pytest
from PIL import Image

from services import second_look_guide_assets as assets
from services import second_look_map as M
from services import second_look_render as R
from services import second_look_text as T

CHECKED = ("liver", "spleen", "kidney_left", "kidney_right", "stomach", "gall_bladder", "pancreas")


# ---- wording ----------------------------------------------------------------------------------------------------

def test_every_checked_organ_says_where_it_is_and_what_it_looks_like():
    assert set(T.GUIDE_TEXT) == set(CHECKED) == set(assets.CHECKED)
    for structure in CHECKED:
        where, looks = T.where_for(structure), T.looks_like_for(structure)
        assert where.endswith(".") and looks.endswith(".")
        assert "—" not in where + looks and "–" not in where + looks
    assert T.where_for("liver").startswith("On the left side of the picture (the person's right), under the ribs.")
    assert T.looks_like_for("pancreas") == ("A long, thin, slightly bumpy gray strip. It is the hardest one to "
                                            "spot, so take your time.")


def test_organs_the_guide_does_not_teach_have_no_guide_text():
    assert T.where_for("aorta") == "" and T.looks_like_for("veins") == ""


# ---- the mistake circle -----------------------------------------------------------------------------------------

def blank(size=100):
    return Image.new("RGB", (size, size), (40, 40, 40))


def test_the_marker_surrounds_every_changed_pixel_with_room_to_spare():
    correct, broken = blank(), blank()
    a = np.asarray(broken).copy()
    a[30:41, 60:71] = (34, 211, 238)                 # an 11 x 11 patch centred on (65.5, 35.5)
    broken = Image.fromarray(a)
    m = R.marker(correct, broken)
    assert m["x"] == pytest.approx(0.655) and m["y"] == pytest.approx(0.355)
    rows, cols = np.nonzero(R.changed_pixels(correct, broken))
    farthest = np.sqrt((cols + 0.5 - m["x"] * 100) ** 2 + (rows + 0.5 - m["y"] * 100) ** 2).max()
    assert farthest < m["r"] * 100 <= (farthest + 0.5) * (1 + R.MARKER_PAD) + 0.01      # r is rounded to 4 places


def test_the_marker_is_in_fractions_of_the_width_and_never_too_small():
    correct, broken = blank(200), blank(200)
    a = np.asarray(broken).copy()
    a[150, 20] = (255, 255, 255)                     # one pixel
    m = R.marker(correct, Image.fromarray(a))
    assert m["x"] == pytest.approx(20.5 / 200) and m["y"] == pytest.approx(150.5 / 200)
    assert m["r"] == pytest.approx(R.MIN_MARKER_R)


def test_no_change_no_marker_and_sizes_must_match():
    assert R.marker(blank(), blank()) is None
    with pytest.raises(ValueError):
        R.changed_pixels(blank(100), blank(90))


# ---- the map ----------------------------------------------------------------------------------------------------

def disc(shape, cx, cy, r):
    xs, ys = np.ogrid[:shape[0], :shape[1]]
    return (xs - cx) ** 2 + (ys - cy) ** 2 <= r ** 2


def test_the_map_slice_shows_the_most_organs_and_a_second_slice_catches_the_rest():
    shape = (40, 40, 10)
    masks = {s: np.zeros(shape, bool) for s in CHECKED}
    for i, s in enumerate(CHECKED[:-1]):
        masks[s][4 + 5 * i:8 + 5 * i, 5:20, 2:6] = True           # six organs on slices 2-5
    masks["pancreas"][10:30, 25:35, 7:9] = True                    # one organ only on slices 7-8
    spacing = (3.0, 3.0, 1.0)                                      # 540 mm2 per organ per slice, over the 150 floor
    first, second = assets.map_slices(masks, spacing)
    assert 2 <= first <= 5 and second in (7, 8)
    masks["pancreas"][10:30, 25:35, 3] = True
    assert assets.map_slices(masks, spacing) == [3]


def test_the_map_tints_each_organ_and_labels_it_on_the_right_side():
    shape = (120, 100)                                              # (x, y) in RAS: high x is the patient's right
    ct = np.full(shape, 40.0)
    organs = {"liver": disc(shape, 90, 50, 22), "spleen": disc(shape, 20, 50, 12),
              "gall_bladder": disc(shape, 62, 50, 4)}
    captured = []
    real = M._draw_labels
    M._draw_labels = lambda image, masks: captured.append(real(image, masks)) or captured[-1]
    try:
        image, legend = M.render_map(ct, organs, (1.0, 1.0))
    finally:
        M._draw_labels = real
    assert [e["structure"] for e in legend] == ["liver", "spleen", "gall_bladder"]
    assert all(e["color"] == M.COLORS[e["structure"]] and e["label"] == T.label_for(e["structure"]) for e in legend)
    assert image.size == M.map_size(shape, (1.0, 1.0))
    width = image.size[0]
    boxes = {lab["structure"]: lab for lab in captured[0]}
    assert (boxes["liver"]["box"][0] + boxes["liver"]["box"][2]) / 2 < width / 2     # liver label on the left half
    assert (boxes["spleen"]["box"][0] + boxes["spleen"]["box"][2]) / 2 > width / 2
    assert boxes["gall_bladder"]["leader"] is True                                     # too small to hold its name
    placed = [lab["box"] for lab in captured[0]]
    assert not any(M._overlaps(a, [b], margin=0) for i, a in enumerate(placed) for b in placed[i + 1:])
    # a point inside the liver, 15 voxels from its centre, mapped onto the upscaled radiological picture
    height = image.size[1]
    col = int((shape[0] - 1 - 105 + 0.5) * width / shape[0])
    row = int((shape[1] - 1 - 50 + 0.5) * height / shape[1])
    pixel = np.asarray(image)[row, col].astype(float)
    grey = R.window(np.array([40.0]))[0]
    expected = grey * (1 - M.TINT_ALPHA) + M._rgb(M.COLORS["liver"]) * M.TINT_ALPHA
    assert np.abs(pixel - expected).max() <= 2                                         # tinted 35% liver orange


# ---- the guide reader -------------------------------------------------------------------------------------------

@pytest.fixture()
def guide_store(tmp_path, monkeypatch):
    monkeypatch.setenv("SECOND_LOOK_PATH", str(tmp_path))
    import constants
    importlib.reload(constants)
    import services.second_look_guide as G
    importlib.reload(G)
    folder = tmp_path / "guide"
    folder.mkdir()
    for name in ("map_1", "organ_liver_plain", "organ_liver_outlined", "mistake_spill_correct", "mistake_spill_broken"):
        blank(8).save(folder / f"{name}.png")
    (tmp_path / "secret.png").write_bytes(b"not in the guide")
    (folder / "guide.json").write_text(json.dumps({
        "maps": [{"file": "map_1.png", "legend": [{"structure": "liver", "color": "#F97316"}]}],
        "structures": [{"structure": "liver", "plain": "organ_liver_plain.png",
                        "outlined": "organ_liver_outlined.png"}],
        "mistakes": [{"variant": "spill", "answer": "too_much", "structure": "liver",
                      "correct": "mistake_spill_correct.png", "broken": "mistake_spill_broken.png",
                      "marker": {"x": 0.5, "y": 0.25, "r": 0.1}}],
    }))
    return G


def test_the_guide_reader_adds_the_words_and_the_urls(guide_store):
    g = guide_store.guide(lambda name: f"/u/{name}.png")
    legend = [{"structure": "liver", "label": "Liver", "color": "#F97316"}]
    assert g["maps"] == [{"url": "/u/map_1.png", "legend": legend}]
    card = g["structures"][0]
    assert card["where"] == T.where_for("liver") and card["looks_like"] == T.looks_like_for("liver")
    assert card["image_plain_url"] == "/u/organ_liver_plain.png"
    assert card["image_outlined_url"] == "/u/organ_liver_outlined.png"
    mistake = g["mistakes"][0]
    assert mistake["marker"] == {"x": 0.5, "y": 0.25, "r": 0.1} and mistake["structure_label"] == "Liver"
    assert mistake["exaggerated"] is False      # an older guide.json without the flag reads as realistic size
    assert guide_store.reference_name("liver") == "organ_liver_outlined"
    assert guide_store.reference_name("spleen") is None


@pytest.mark.parametrize("name", ["../secret", "..", "", "guide/../../secret", "map_1.png", "/etc/hosts", ".hidden",
                                  "map 1", "x" * 101, None, 7])
def test_guide_pictures_never_leave_the_guide_folder(guide_store, name):
    assert guide_store.image_file(name) is None


def test_a_missing_guide_is_empty_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SECOND_LOOK_PATH", str(tmp_path / "nothing"))
    import constants
    importlib.reload(constants)
    import services.second_look_guide as G
    importlib.reload(G)
    assert G.guide(lambda n: n) == {"maps": [], "structures": [], "mistakes": []}
    assert G.reference_name("liver") is None and G.image_file("map_1") is None
