"""Names and one-line plain explanations for every structure a PanTS case outlines.

Second Look shows a volunteer one structure at a time. Each check names it in everyday words and adds one friendly
sentence about what it does, so a volunteer learns a little anatomy with every answer. The API sends this text with
every check, so the website keeps no copy of its own and the two can never disagree.

The keys are the file names in a PanTS ``segmentations/`` folder (``liver.nii.gz`` -> ``liver``). The sentences say
what a structure is or does, never anything about disease, and use no em dashes.
"""

STRUCTURES: dict[str, dict[str, str]] = {
    "adrenal_gland_left": {
        "label": "Left adrenal gland",
        "explanation": "The adrenal glands sit on top of the kidneys and make hormones such as adrenaline.",
    },
    "adrenal_gland_right": {
        "label": "Right adrenal gland",
        "explanation": "The adrenal glands sit on top of the kidneys and make hormones such as adrenaline.",
    },
    "aorta": {
        "label": "Aorta",
        "explanation": (
            "The aorta is the body's largest artery. "
            "It carries blood from the heart to the rest of the body."
        ),
    },
    "bladder": {
        "label": "Bladder",
        "explanation": "The bladder is a stretchy bag that stores urine until you go to the bathroom.",
    },
    "celiac_artery": {
        "label": "Celiac artery",
        "explanation": "The celiac artery branches off the aorta and brings blood to the stomach, liver and spleen.",
    },
    "colon": {
        "label": "Colon",
        "explanation": "The colon is the large intestine. It takes water back out of food waste.",
    },
    "common_bile_duct": {
        "label": "Common bile duct",
        "explanation": "The common bile duct is a small tube that carries bile from the liver to the intestine.",
    },
    "duodenum": {
        "label": "Duodenum",
        "explanation": "The duodenum is the first part of the small intestine, right after the stomach.",
    },
    "femur_left": {
        "label": "Left thigh bone",
        "explanation": "The femur is the thigh bone, the longest and strongest bone in the body.",
    },
    "femur_right": {
        "label": "Right thigh bone",
        "explanation": "The femur is the thigh bone, the longest and strongest bone in the body.",
    },
    "gall_bladder": {
        "label": "Gallbladder",
        "explanation": "The gallbladder is a small pouch under the liver that stores bile to help digest fat.",
    },
    "kidney_left": {
        "label": "Left kidney",
        "explanation": "The kidneys clean your blood and turn waste and extra water into urine.",
    },
    "kidney_right": {
        "label": "Right kidney",
        "explanation": "The kidneys clean your blood and turn waste and extra water into urine.",
    },
    "liver": {
        "label": "Liver",
        "explanation": "The liver is the largest organ inside the body. It cleans the blood and helps digest food.",
    },
    "lung_left": {
        "label": "Left lung",
        "explanation": "The lungs bring air into the body so oxygen can pass into the blood.",
    },
    "lung_right": {
        "label": "Right lung",
        "explanation": "The lungs bring air into the body so oxygen can pass into the blood.",
    },
    "pancreas": {
        "label": "Pancreas",
        "explanation": (
            "The pancreas sits behind the stomach. "
            "It makes juices for digestion and insulin for blood sugar."
        ),
    },
    "pancreas_body": {
        "label": "Body of the pancreas",
        "explanation": (
            "This is the middle part of the pancreas, "
            "the gland that helps digest food and control blood sugar."
        ),
    },
    "pancreas_head": {
        "label": "Head of the pancreas",
        "explanation": "This is the wide end of the pancreas, tucked into the curve of the small intestine.",
    },
    "pancreas_tail": {
        "label": "Tail of the pancreas",
        "explanation": "This is the narrow end of the pancreas, the part that reaches toward the spleen.",
    },
    "pancreatic_duct": {
        "label": "Pancreatic duct",
        "explanation": "The pancreatic duct is a thin tube that carries digestive juices out of the pancreas.",
    },
    "pancreatic_lesion": {
        "label": "Pancreas spot",
        "explanation": "This outline marks a spot in the pancreas that experts have labeled for study.",
    },
    "postcava": {
        "label": "Inferior vena cava",
        "explanation": (
            "The inferior vena cava is a large vein that carries blood "
            "from the lower body back to the heart."
        ),
    },
    "prostate": {
        "label": "Prostate",
        "explanation": "The prostate is a small gland below the bladder in men.",
    },
    "spleen": {
        "label": "Spleen",
        "explanation": "The spleen filters your blood and helps fight infection.",
    },
    "stomach": {
        "label": "Stomach",
        "explanation": "The stomach is a stretchy bag that mixes food with acid to start breaking it down.",
    },
    "superior_mesenteric_artery": {
        "label": "Superior mesenteric artery",
        "explanation": "This artery branches off the aorta and brings blood to most of the intestines.",
    },
    "veins": {
        "label": "Veins",
        "explanation": "Veins carry blood back toward the heart after it has delivered oxygen to the body.",
    },
}

# For the seven structures volunteers check: where to find each one on the picture, then what it looks like there.
# The pictures are shown the way a doctor reads them, so the person's right is on the left. The learning guide and
# every check show these lines (SPEC.md section 9 has the agreed wording).
GUIDE_TEXT: dict[str, dict[str, str]] = {
    "liver": {
        "where": "On the left side of the picture (the person's right), under the ribs. "
                 "It is the biggest organ you will see.",
        "looks_like": "A large, smooth, even gray shape that fills much of that side.",
    },
    "spleen": {
        "where": "On the right side of the picture (the person's left), toward the back, tucked against the ribs.",
        "looks_like": "A smooth gray shape like a curved wedge, about the same gray as the liver.",
    },
    "kidney_left": {
        "where": "On the right side of the picture (the person's left), toward the back, beside the spine.",
        "looks_like": "A bean shape. In many scans it looks a little brighter than the liver.",
    },
    "kidney_right": {
        "where": "On the left side of the picture (the person's right), toward the back, beside the spine, "
                 "just below the liver.",
        "looks_like": "A bean shape. In many scans it looks a little brighter than the liver.",
    },
    "stomach": {
        "where": "Near the front, toward the right side of the picture (the person's left).",
        "looks_like": "A bag that can hold food, fluid or air, so its inside can look gray, darker, or partly black. "
                      "Follow its wall.",
    },
    "gall_bladder": {
        "where": "Tucked under the liver, on the left side of the picture (the person's right).",
        "looks_like": "A small, pear-shaped sac, darker than the liver because it holds fluid.",
    },
    "pancreas": {
        "where": "In the middle, behind the stomach and in front of the spine, stretching sideways.",
        "looks_like": "A long, thin, slightly bumpy gray strip. It is the hardest one to spot, so take your time.",
    },
}


def label_for(structure: str) -> str:
    """The everyday name of a structure; a tidied version of the file name for anything not in the map."""
    known = STRUCTURES.get(structure)
    if known:
        return known["label"]
    return structure.replace("_", " ").strip().capitalize() or "This structure"


def explanation_for(structure: str) -> str:
    """One plain sentence about the structure; a neutral line for anything not in the map."""
    known = STRUCTURES.get(structure)
    if known:
        return known["explanation"]
    return "This is one of the structures experts outline on abdominal scans."


def where_for(structure: str) -> str:
    """Where to find a checked structure on the picture; empty for structures the guide does not teach."""
    return GUIDE_TEXT.get(structure, {}).get("where", "")


def looks_like_for(structure: str) -> str:
    """What a checked structure looks like on CT; empty for structures the guide does not teach."""
    return GUIDE_TEXT.get(structure, {}).get("looks_like", "")
