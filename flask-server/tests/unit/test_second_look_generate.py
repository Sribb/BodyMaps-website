"""scripts/second_look_generate.py: the check plan, the practice wording, and whole runs on a tiny synthetic PanTS,
including the learning guide built from a teaching case that is never checked."""

import importlib
import json
import sys
from pathlib import Path

import nibabel as nib
import numpy as np
import pytest
from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import second_look_generate as G  # noqa: E402
from services.second_look_guide_assets import CHECKED  # noqa: E402

LPS = np.diag([-1.5, -1.5, 3.0, 1.0])
SHAPE = (90, 90, 30)
# Every structure the guide teaches, plus the aorta, on a 3 x 3 grid 40 mm apart (voxel centres, radii in voxels).
ORGANS = {"liver": ((18, 18, 15), 7), "gall_bladder": ((18, 45, 15), 7), "kidney_right": ((18, 72, 15), 7),
          "pancreas": ((45, 45, 15), 7), "aorta": ((45, 72, 15), 6), "stomach": ((72, 18, 15), 7),
          "spleen": ((72, 45, 15), 7), "kidney_left": ((72, 72, 15), 7)}
PILOT = ("liver", "spleen", "kidney_left", "kidney_right")
PRACTICE = [("original", "liver"), ("spill", "kidney_left"), ("missing", "kidney_right"), ("original", "stomach"),
            ("fragment", "spleen"), ("missing", "gall_bladder")]


def test_cases_are_parsed_from_ranges():
    assert G.parse_cases("1-3,7, 5-5,2") == [1, 2, 3, 5, 7]
    for bad in ("0-2", "5-3"):
        with pytest.raises(ValueError):
            G.parse_cases(bad)


def _counts(slots) -> dict[str, int]:
    gold = [s for s in slots if s["gold"]]
    regular = [s for s in slots if not s["gold"]]
    return {"gold": len(gold), "gold_broken": sum(s["variant"] != "original" for s in gold),
            "regular": len(regular), "regular_broken": sum(s["variant"] != "original" for s in regular)}


def test_the_plan_mixes_mistakes_evenly_and_hides_gold_among_both_kinds():
    slots = G.plan_slots(75, 0.4, 0.2, np.random.default_rng(7))
    variants = [s["variant"] for s in slots]
    assert len(slots) == 75 and variants.count("original") == 45
    assert [variants.count(v) for v in ("spill", "fragment", "missing")] == [10, 10, 10]
    assert _counts(slots) == {"gold": 15, "gold_broken": 6, "regular": 60, "regular_broken": 24}


def test_gold_takes_the_regular_broken_share_unless_told_otherwise():
    default = G.plan_slots(75, 0.4, 0.2, np.random.default_rng(7))
    explicit = G.plan_slots(75, 0.4, 0.2, np.random.default_rng(7), gold_broken_share=0.4)
    assert default == explicit


def test_a_balanced_gold_set_with_a_realistic_broken_share():
    slots = G.plan_slots(75, 0.15, 0.2, np.random.default_rng(7), gold_broken_share=0.5)
    assert _counts(slots) == {"gold": 15, "gold_broken": 8, "regular": 60, "regular_broken": 9}
    variants = [s["variant"] for s in slots if s["variant"] != "original"]
    assert sorted(variants.count(v) for v in ("spill", "fragment", "missing")) == [5, 6, 6]
    # someone who always answers "Looks right" is right on 7 of 15 gold checks: accuracy 8/17, weight 0
    from services.second_look_scoring import volunteer_weight
    assert volunteer_weight(7, 15) == 0.0
    # the same shares without balancing would hand that volunteer weight: 13 of 15 gold checks are correct outlines
    unbalanced = _counts(G.plan_slots(75, 0.15, 0.2, np.random.default_rng(7)))
    assert unbalanced["gold_broken"] == 2 and volunteer_weight(13, 15) > 1.5


@pytest.mark.parametrize("gold_broken_share", [0.0, 1.0])
def test_gold_can_be_all_correct_or_all_broken(gold_broken_share):
    slots = G.plan_slots(20, 0.25, 0.5, np.random.default_rng(1), gold_broken_share=gold_broken_share)
    assert _counts(slots) == {"gold": 10, "gold_broken": int(10 * gold_broken_share), "regular": 10,
                              "regular_broken": 2}


def test_practice_explanations_are_plain():
    for variant in ("original", "spill", "missing", "fragment"):
        text = G.practice_explanation(variant, "Left kidney", 1)
        assert "left kidney" in text and "—" not in text and "–" not in text
        assert text.endswith(".") and ("picture 2" in text) == (variant != "original")


def _ellipsoid(centre, radii):
    grids = np.ogrid[tuple(slice(0, n) for n in SHAPE)]
    return sum(((g - c) / r) ** 2 for g, c, r in zip(grids, centre, radii)) <= 1.0


def _dataset(root: Path, cases=(1, 2, 4)) -> None:
    """Small LPS cases: a soft-tissue body with eight ellipsoid organs, plus case 3 whose CT does not match its masks
    (like a stub left behind by a test)."""
    body = _ellipsoid((45, 45, 15), (44, 44, 40))
    ct = np.where(body, 40, -1000).astype(np.int16)
    for n in cases:
        case = f"PanTS_{n:08d}"
        (root / "image_only" / case).mkdir(parents=True)
        (root / "mask_only" / case / "segmentations").mkdir(parents=True)
        nib.save(nib.Nifti1Image(ct, LPS), str(root / "image_only" / case / "ct.nii.gz"))
        for name, (centre, radius) in ORGANS.items():
            mask = _ellipsoid(centre, (radius, radius, 5)).astype(np.uint8)
            nib.save(nib.Nifti1Image(mask, LPS), str(root / "mask_only" / case / "segmentations" / f"{name}.nii.gz"))
    stub = root / "image_only" / "PanTS_00000003"
    stub.mkdir(parents=True)
    nib.save(nib.Nifti1Image(np.zeros((3, 4, 5), np.int16), np.eye(4)), str(stub / "ct.nii.gz"))
    (root / "mask_only" / "PanTS_00000003" / "segmentations").mkdir(parents=True)
    nib.save(nib.Nifti1Image(np.ones(SHAPE, np.uint8), LPS),
             str(root / "mask_only" / "PanTS_00000003" / "segmentations" / "liver.nii.gz"))


@pytest.fixture()
def generator(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'gen.db'}")
    import constants
    importlib.reload(constants)
    import models.engine as engine
    importlib.reload(engine)
    engine.reset_engine_for_tests()
    engine.create_all()
    module = importlib.reload(G)
    yield module
    engine.reset_engine_for_tests()


def run(module, monkeypatch, *args) -> int:
    monkeypatch.setattr(sys, "argv", ["second_look_generate.py", *args])
    return module.main()


@pytest.mark.parametrize("flag,value", [("--gold-broken-share", "1.5"), ("--gold-broken-share", "-0.1"),
                                        ("--broken-share", "2")])
def test_shares_outside_zero_to_one_are_refused(generator, tmp_path, monkeypatch, flag, value):
    with pytest.raises(SystemExit) as exit_info:
        run(generator, monkeypatch, "--data", str(tmp_path), "--out", str(tmp_path / "out"), flag, value)
    assert exit_info.value.code == 2


def test_a_whole_run_writes_pictures_rows_and_a_manifest(generator, tmp_path, monkeypatch):
    data, out = tmp_path / "PanTS", tmp_path / "out"
    _dataset(data)
    args = ["--data", str(data), "--out", str(out), "--cases", "1-3", "--structures", ",".join(PILOT),
            "--per-case", "2", "--broken-share", "0.5", "--gold-share", "0.25", "--gold-broken-share", "1.0",
            "--seed", "3", "--guide-case", "4"]
    assert run(generator, monkeypatch, *args) == 0

    from models.engine import session_scope
    from models.second_look import SecondLookItem
    manifest = json.loads((out / "seed3" / "manifest.json").read_text())
    with session_scope() as s:
        rows = s.query(SecondLookItem).all()
        checks = [r for r in rows if not r.is_tutorial]
        tutorial = sorted((r for r in rows if r.is_tutorial), key=lambda r: r.created_at)
        assert len(checks) == 4 and {r.case_number for r in checks} == {1, 2}          # case 3 is skipped
        assert sum(r.truth != "right" for r in checks) == manifest["stats"]["broken"] >= 1
        assert sum(r.is_gold for r in checks) == manifest["stats"]["gold"]
        assert all(r.truth != "right" for r in checks if r.is_gold)                   # --gold-broken-share 1.0
        assert manifest["stats"]["gold_broken"] == manifest["stats"]["gold"]
        assert manifest["args"]["gold_broken_share"] == 1.0
        assert [(r.variant, r.structure) for r in tutorial] == PRACTICE                  # plan order, six organs
        assert {r.case_number for r in tutorial} == {4} and all(r.explanation for r in tutorial)
        for r in tutorial:
            if r.variant == "original":
                assert r.correct_image_paths is None and r.marker is None
                continue
            assert r.marker["image_index"] == r.changed_image_index and set(r.marker) == {"image_index", "x", "y", "r"}
            assert [p.split("/")[0] for p in r.correct_image_paths] == ["guide"] * 3
            assert all((out / p).is_file() for p in r.correct_image_paths)
        assert not any(r.correct_image_paths or r.marker for r in checks)
        for r in rows:
            assert len(r.slices) == 3 and len(r.image_paths) == 3
            assert (r.changed_image_index is None) == (r.variant == "original")
            for path in r.image_paths:
                assert not any(word in path for word in ("spill", "fragment", "missing", "original", "gold"))
                with Image.open(out / path) as image:
                    assert image.size == (448, 448)
    assert manifest["stats"]["items"] == 4 and manifest["stats"]["tutorial"] == 6
    assert manifest["stats"]["skipped_cases"] == [3]
    guide = json.loads((out / "guide" / "guide.json").read_text())
    assert guide["case_number"] == 4 and len(guide["maps"]) == 1                     # one slice shows all of them
    assert {e["structure"] for e in guide["maps"][0]["legend"]} == set(ORGANS)        # the aorta is on the map too
    assert [c["structure"] for c in guide["structures"]] == list(CHECKED)
    assert [m["variant"] for m in guide["mistakes"]] == ["spill", "fragment", "missing"]
    files = [m["file"] for m in guide["maps"]] + [c[k] for c in guide["structures"] for k in ("plain", "outlined")]
    files += [m[k] for m in guide["mistakes"] for k in ("correct", "broken")]
    assert all((out / "guide" / f).is_file() for f in files)

    assert run(generator, monkeypatch, *args) == 1                       # the batch already exists
    assert run(generator, monkeypatch, *args, "--reset") == 0            # replaced, not added to
    with session_scope() as s:
        assert s.query(SecondLookItem).count() == 10                       # 4 checks and 6 practice items again


def test_the_guide_case_must_not_be_checked(generator, tmp_path, monkeypatch):
    with pytest.raises(SystemExit) as exit_info:
        run(generator, monkeypatch, "--data", str(tmp_path), "--cases", "1-5", "--guide-case", "4")
    assert exit_info.value.code == 2


def test_an_unusable_guide_case_stops_the_run_before_anything_is_written(generator, tmp_path, monkeypatch):
    data, out = tmp_path / "PanTS", tmp_path / "out"
    _dataset(data)
    assert run(generator, monkeypatch, "--data", str(data), "--out", str(out), "--cases", "1-2",
               "--structures", ",".join(PILOT), "--guide-case", "3") == 1               # case 3 is a stub
    from models.engine import session_scope
    from models.second_look import SecondLookItem
    with session_scope() as s:
        assert s.query(SecondLookItem).count() == 0
    assert not (out / "seed7").exists()
