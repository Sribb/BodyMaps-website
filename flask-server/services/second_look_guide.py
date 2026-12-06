"""The Second Look learning guide as the server sends it: maps, organ cards and mistake examples (SPEC.md section 9).

scripts/second_look_generate.py builds the guide's pictures from the teaching case into
``<Constants.SECOND_LOOK_PATH>/guide/`` with a ``guide.json`` that lists them. This module reads that list and adds
everything a person reads (names, explanations, where to look, what to look for) from services/second_look_text.py,
so the wording has one home. The API adds the picture URLs.

The guide's pictures are served by bare name (``organ_liver_outlined``) and only from the guide folder: a name must
be plain letters, digits, ``_`` and ``-``, and the resolved path must still be inside the folder, so no request can
reach another file. Everything in the guide comes from a scan that is never checked, so none of it says anything
about a check's answer.
"""

import json
import os
import re

from constants import Constants
from services.second_look_text import explanation_for, label_for, looks_like_for, where_for

GUIDE_DIR = "guide"
MANIFEST = "guide.json"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")
_cache: dict = {"key": None, "data": None}


def _root() -> str:
    return os.path.realpath(os.path.join(Constants.SECOND_LOOK_PATH, GUIDE_DIR))


def manifest() -> dict | None:
    """The generator's guide.json, or None when no guide has been built. Re-read whenever the file changes."""
    path = os.path.join(_root(), MANIFEST)
    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = (path, stat.st_mtime_ns, stat.st_size)
    if _cache["key"] != key:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        _cache["key"], _cache["data"] = key, data if isinstance(data, dict) else None
    return _cache["data"]


def name_of(file_or_path: str) -> str:
    """The bare picture name a URL uses: guide/organ_liver_plain.png -> organ_liver_plain."""
    return os.path.splitext(os.path.basename(str(file_or_path)))[0]


def image_file(name) -> str | None:
    """The absolute path of guide picture ``name`` (without .png), or None. Never a path outside the guide folder."""
    if not isinstance(name, str) or not _NAME.match(name):
        return None
    root = _root()
    path = os.path.realpath(os.path.join(root, f"{name}.png"))
    if os.path.dirname(path) != root or not os.path.isfile(path):
        return None
    return path


def reference_name(structure: str) -> str | None:
    """The guide's correct-outline picture of ``structure``, the reference a check shows beside its pictures."""
    for card in (manifest() or {}).get("structures", []):
        if card.get("structure") == structure and card.get("outlined"):
            name = name_of(card["outlined"])
            return name if image_file(name) else None
    return None


def guide(image_url) -> dict:
    """The guide for the page. ``image_url(name)`` turns a picture name into its URL. Empty lists when none is built."""
    data = manifest() or {}
    return {
        "maps": [{
            "url": image_url(name_of(m["file"])),
            "legend": [{"structure": e["structure"], "label": label_for(e["structure"]), "color": e["color"]}
                       for e in m.get("legend", [])],
        } for m in data.get("maps", [])],
        "structures": [{
            "structure": c["structure"], "label": label_for(c["structure"]),
            "plain_explanation": explanation_for(c["structure"]), "where": where_for(c["structure"]),
            "looks_like": looks_like_for(c["structure"]),
            "image_plain_url": image_url(name_of(c["plain"])), "image_outlined_url": image_url(name_of(c["outlined"])),
        } for c in data.get("structures", [])],
        "mistakes": [{
            "variant": x["variant"], "answer": x["answer"], "structure": x["structure"],
            "structure_label": label_for(x["structure"]), "correct_url": image_url(name_of(x["correct"])),
            "broken_url": image_url(name_of(x["broken"])),
            "marker": {"x": x["marker"]["x"], "y": x["marker"]["y"], "r": x["marker"]["r"]},
            "exaggerated": bool(x.get("exaggerated", False)),
        } for x in data.get("mistakes", [])],
    }
