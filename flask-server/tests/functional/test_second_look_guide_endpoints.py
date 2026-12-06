"""Second Look's learning guide through a Flask test client: the guide, its pictures, practice feedback, and the
reference picture and "where to look" line every check now carries (SPEC.md section 9).

Uses the fixture and helpers of test_second_look_endpoints.py, behind the same deny-by-default access policy.
"""

import json

import pytest

from tests.functional.test_second_look_endpoints import (  # noqa: F401  (client is a fixture)
    ANSWER_KEYS, CHECKED, SECRETS, client, make_guide, sign_in, volunteer, vote, world,
)


def test_practice_has_six_items_with_answers_correct_pictures_and_markers(client):
    world(client)
    items = client.get("/api/second-look/tutorial").get_json()["items"]
    assert [(i["structure"], i["truth"]) for i in items] == [
        ("liver", "right"), ("kidney_left", "too_much"), ("kidney_right", "too_little"), ("stomach", "right"),
        ("spleen", "too_much"), ("gall_bladder", "too_little")]
    for i in items:
        assert {"id", "structure", "structure_label", "plain_explanation", "images", "truth", "explanation",
                "correct_images", "marker"} <= set(i)
        assert "correct_image_paths" not in i and i["explanation"]
        assert i["images"] == [f"/api/second-look/items/{i['id']}/images/{k}.png" for k in range(3)]
        if i["truth"] == "right":
            assert i["correct_images"] == i["images"] and i["marker"] is None
        else:
            guide_urls = [f"/api/second-look/guide/images/practice_{i['id']}_{k}.png" for k in range(3)]
            assert i["correct_images"] == guide_urls
            assert i["marker"] == {"image_index": 1, "x": 0.4, "y": 0.6, "r": 0.1}
            for url in i["correct_images"]:
                r = client.get(url)
                assert r.status_code == 200 and r.mimetype == "image/png"



def test_the_guide_has_maps_organ_cards_and_three_mistakes(client):
    world(client)
    g = client.get("/api/second-look/guide").get_json()
    assert set(g) == {"maps", "structures", "mistakes"}
    assert g["maps"][0]["url"] == "/api/second-look/guide/images/map_1.png"
    assert {e["structure"] for e in g["maps"][0]["legend"]} == set(CHECKED)
    assert all(set(e) == {"structure", "label", "color"} for e in g["maps"][0]["legend"])
    assert [c["structure"] for c in g["structures"]] == list(CHECKED)
    liver = g["structures"][0]
    assert set(liver) == {"structure", "label", "plain_explanation", "where", "looks_like", "image_plain_url",
                          "image_outlined_url"}
    assert liver["label"] == "Liver" and liver["where"].startswith("On the left side of the picture")
    assert liver["looks_like"] == "A large, smooth, even gray shape that fills much of that side."
    assert liver["image_outlined_url"] == "/api/second-look/guide/images/organ_liver_outlined.png"
    assert [(m["variant"], m["answer"]) for m in g["mistakes"]] == [
        ("spill", "too_much"), ("fragment", "too_much"), ("missing", "too_little")]
    for m in g["mistakes"]:
        assert set(m) == {"variant", "answer", "structure", "structure_label", "correct_url", "broken_url", "marker",
                          "exaggerated"}
        assert isinstance(m["exaggerated"], bool)
        assert set(m["marker"]) == {"x", "y", "r"}
    for url in [g["maps"][0]["url"], liver["image_plain_url"], g["mistakes"][2]["broken_url"]]:
        r = client.get(url)
        assert r.status_code == 200 and r.mimetype == "image/png" and r.data[:4] == b"\x89PNG"


@pytest.mark.parametrize("path", [
    "..%2Foutside.png", "%2E%2E%2Foutside.png", "..%2F..%2Fsecond_look.db.png", "....png", "map_1.png.png",
    ".hidden.png", "map%201.png", "organ_liver_outlined%00.png", "guide.json", "nope.png", "x" * 120 + ".png",
])
def test_guide_pictures_refuse_anything_outside_the_guide(client, path):
    world(client)
    assert client.get(f"/api/second-look/guide/images/{path}").status_code == 404


def test_without_a_guide_the_page_gets_empty_lists_and_no_reference(client):
    world(client)
    (client.pictures / "guide" / "guide.json").unlink()
    assert client.get("/api/second-look/guide").get_json() == {"maps": [], "structures": [], "mistakes": []}
    vid = volunteer(client)
    assert client.get(f"/api/second-look/next?volunteer_id={vid}").get_json()["item"]["reference_url"] is None


def test_a_check_carries_where_to_look_and_a_reference_but_never_its_answer(client):
    _, items = world(client)
    vid = volunteer(client)
    seen = set()
    while True:
        r = client.get(f"/api/second-look/next?volunteer_id={vid}")
        item = r.get_json()["item"]
        if item is None:
            break
        assert set(item) == ANSWER_KEYS
        assert not any(secret in r.get_data(as_text=True) for secret in SECRETS + ("marker", "correct_image"))
        assert item["reference_url"] == f"/api/second-look/guide/images/organ_{item['structure']}_outlined.png"
        assert item["where"] and item["where"] == json.loads(r.get_data(as_text=True))["item"]["where"]
        assert client.get(item["reference_url"]).status_code == 200
        seen.add(item["structure"])
        vote(client, vid, item["id"], "right")
    assert {"liver", "spleen", "kidney_left", "pancreas", "stomach"} <= seen


def test_a_structure_missing_from_the_guide_has_no_reference(client):
    world(client)
    make_guide(client, structures=("spleen",))
    vid = volunteer(client)
    refs = []
    while (item := client.get(f"/api/second-look/next?volunteer_id={vid}").get_json()["item"]) is not None:
        refs.append((item["structure"], item["reference_url"]))
        vote(client, vid, item["id"], "right")
    assert all((ref is not None) == (structure == "spleen") for structure, ref in refs)
