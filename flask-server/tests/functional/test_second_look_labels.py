"""services/second_look_review.training_labels: the crowd's answers as training data for a future outline checker.

An outline is labeled by the same rule that flags it, only once enough people (one of them trusted) have answered,
and gold checks stay out. Built on the endpoint tests' world so the votes go through the real API.
"""

import json

from tests.functional.test_second_look_endpoints import (  # noqa: F401  (client is a fixture)
    client, trusted_crowd, volunteer, vote, world,
)


def test_each_settled_outline_becomes_one_labeled_example(client):
    _, items = world(client)
    # broken5 is caught, right5 is fine, right6 is wrongly flagged, missing7 never gets enough votes
    trusted_crowd(client, items, answers={"broken5": "too_much", "right5": "right", "right6": "too_little"})
    from services import second_look_review as review
    labels = review.training_labels()

    by_id = {rec["item_id"]: rec for rec in labels}
    assert set(by_id) == {items["broken5"], items["right5"], items["right6"]}   # no gold, no unsettled outline
    caught = by_id[items["broken5"]]
    assert set(caught) == {"item_id", "case_id", "case_number", "structure", "slices", "images", "label", "concern",
                           "votes", "answers", "taps", "planted_truth"}
    assert (caught["case_id"], caught["structure"], caught["label"], caught["planted_truth"]) == (
        "PanTS_00000005", "liver", "too_much", "too_much")
    assert caught["concern"] == 1.0 and caught["votes"] == 3
    assert caught["answers"] == {"right": 0, "too_much": 3, "too_little": 0}
    assert caught["taps"] == [{"image_index": 1, "x": 0.25, "y": 0.5}] * 3
    assert caught["slices"] == [30, 20, 10]
    assert caught["images"] == [f"test/{items['broken5']}/{k}.png" for k in range(3)]
    assert by_id[items["right5"]]["label"] == "right"
    # A false flag keeps the crowd's label: the planted answer is only there to measure the crowd.
    assert (by_id[items["right6"]]["label"], by_id[items["right6"]]["planted_truth"]) == ("too_little", "right")
    assert [rec["case_number"] for rec in labels] == sorted(rec["case_number"] for rec in labels)
    json.dumps(labels)                                                          # one JSON line each

    assert review.labels_summary(labels) == (
        "3 outlines with a crowd label: 1 looks right, 1 covers too much, 1 misses part. "
        "The crowd's label matches the planted answer on 2 of 3.")


def test_untrusted_votes_alone_label_nothing(client):
    _, items = world(client)
    for name in ("Lazy 1", "Lazy 2", "Lazy 3"):                 # no gold answered, so every vote weighs zero
        vid = volunteer(client, name)
        assert vote(client, vid, items["broken5"], "too_much").status_code == 201
    from services import second_look_review as review
    assert review.training_labels() == []
    assert review.labels_summary([]) == (
        "No outline has a crowd label yet (each needs 3 votes, one of them trusted).")


def test_a_flagged_outline_takes_the_heavier_kind_of_mistake(client):
    _, items = world(client)
    vids = trusted_crowd(client, items)                          # three trusted testers, no answers yet
    for vid, answer in zip(vids, ("too_little", "too_little", "too_much")):
        assert vote(client, vid, items["missing7"], answer).status_code == 201
    from services import second_look_review as review
    (rec,) = review.training_labels()
    assert (rec["item_id"], rec["label"], rec["planted_truth"]) == (items["missing7"], "too_little", "too_little")
    assert rec["answers"] == {"right": 0, "too_much": 1, "too_little": 2}
