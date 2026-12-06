"""The labeled map of the belly that opens the Second Look learning guide.

A first-time volunteer does not know what organs look like on CT, so the guide starts with a whole axial slice in
which every organ they will check is tinted its own colour (about 35%, with a solid edge) and named in white on a dark
box baked into the picture. The slice is shown the way the checks are (patient's right on the left, front at the top;
see services/second_look_render.py), so the map teaches the same picture the checks use.

Labels go inside an organ when they fit and otherwise beside it with a short leader line. A spot is scored so that a
label never lands on another label, avoids sitting on another organ (the way a reader mistakes one organ's name for
another's), and its leader line avoids crossing other organs and other leaders.
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from services import second_look_render as render
from services.second_look_text import label_for

MAP_WIDTH_PX = 640
TINT_ALPHA = 0.35
EDGE_PX = 2
LABEL_FONT_PX = 15
LABEL_PAD_PX = 4
LABEL_GAP_PX = 10                # between an organ and a label placed beside it
LABEL_BOX_RGB = (15, 23, 42)
LABEL_TEXT_RGB = (255, 255, 255)
COLORS = {
    "liver": "#F97316", "spleen": "#A855F7", "kidney_left": "#22C55E", "kidney_right": "#EAB308",
    "stomach": "#3B82F6", "gall_bladder": "#2DD4BF", "pancreas": "#EC4899", "aorta": "#EF4444",
}


def _rgb(hex_colour: str) -> np.ndarray:
    return np.array([int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)


def map_size(shape_xy: tuple[int, int], spacing) -> tuple[int, int]:
    """(width, height) in pixels that keeps the slice's proportions in millimetres."""
    width_mm, height_mm = shape_xy[0] * float(spacing[0]), shape_xy[1] * float(spacing[1])
    return MAP_WIDTH_PX, int(round(MAP_WIDTH_PX * height_mm / width_mm))


def _resize(plane: np.ndarray, size: tuple[int, int], smooth: bool) -> np.ndarray:
    resample = Image.Resampling.BILINEAR
    image = Image.fromarray(plane.astype(np.uint8) if not smooth else plane.astype(np.float32))
    return np.asarray(image.resize(size, resample))


def _font():
    return ImageFont.load_default(size=LABEL_FONT_PX)


def _overlaps(box, others, margin: int = 3) -> bool:
    x0, y0, x1, y1 = box
    return any(x0 < b[2] + margin and b[0] < x1 + margin and y0 < b[3] + margin and b[1] < y1 + margin for b in others)


DIRECTIONS = ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1))
DISTANCES = (LABEL_GAP_PX, 3 * LABEL_GAP_PX)


def _anchor(mask: np.ndarray) -> tuple[int, int]:
    """(x, y) of the organ's most interior pixel: where a label or its leader line points."""
    depth = ndimage.distance_transform_edt(mask)
    ay, ax = np.unravel_index(int(np.argmax(depth)), mask.shape)
    return int(ax), int(ay)


def _candidates(mask: np.ndarray, anchor: tuple[int, int], bw: int, bh: int) -> list[tuple[tuple, bool]]:
    """Label boxes to try: centred inside the organ, then beside it in eight directions at two distances.
    Each comes with whether it needs a leader line back to the organ."""
    rows, cols = np.nonzero(mask)
    top, bottom, left, right = rows.min(), rows.max(), cols.min(), cols.max()

    def centred(cx: float, cy: float):
        x0, y0 = int(round(cx - bw / 2)), int(round(cy - bh / 2))
        return x0, y0, x0 + bw, y0 + bh

    out = [(centred(*anchor), False)]
    for gap in DISTANCES:
        for dx, dy in DIRECTIONS:
            cx = anchor[0] if dx == 0 else (left - gap - bw / 2 if dx < 0 else right + gap + bw / 2)
            cy = anchor[1] if dy == 0 else (top - gap - bh / 2 if dy < 0 else bottom + gap + bh / 2)
            out.append((centred(cx, cy), True))
    return out


def _crosses(p1, p2, q1, q2) -> bool:
    """Whether segment p1-p2 crosses segment q1-q2."""
    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return turn(p1, p2, q1) * turn(p1, p2, q2) < 0 and turn(q1, q2, p1) * turn(q1, q2, p2) < 0


def _cost(box, leader: bool, anchor, own: np.ndarray, others: np.ndarray, placed, leaders) -> float | None:
    """How bad a label spot is, or None when it is off the picture or on another label.

    A label must not sit on another organ (that is how a reader mistakes one organ's name for another's), its leader
    line should not run across another organ or another leader, and a label beside its organ should not hide it."""
    height, width = own.shape
    x0, y0, x1, y1 = box
    if x0 < 0 or y0 < 0 or x1 > width or y1 > height or _overlaps(box, placed):
        return None
    on_others = float(others[y0:y1, x0:x1].mean())
    on_own = float(own[y0:y1, x0:x1].mean())
    if not leader:
        return 10.0 * on_others + (0.0 if on_own >= 0.9 else 50.0)
    centre = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
    steps = max(2, int(np.hypot(anchor[0] - centre[0], anchor[1] - centre[1])))
    xs = np.linspace(centre[0], anchor[0], steps).astype(int).clip(0, width - 1)
    ys = np.linspace(centre[1], anchor[1], steps).astype(int).clip(0, height - 1)
    line_on_others = float(others[ys, xs].mean())
    crossing = any(_crosses(centre, anchor, a, b) for a, b in leaders)
    return 1.0 + 10.0 * on_others + 5.0 * on_own + 3.0 * line_on_others + 20.0 * crossing + steps / 500.0


def _draw_labels(image: Image.Image, masks: dict[str, np.ndarray]) -> list[dict]:
    """Bake each organ's name into the picture at its cheapest spot. Small organs choose first."""
    draw = ImageDraw.Draw(image)
    font = _font()
    placed: list[tuple[int, int, int, int]] = []
    leaders: list[tuple[tuple[float, float], tuple[int, int]]] = []
    out = []
    union = np.zeros(next(iter(masks.values())).shape, dtype=bool) if masks else None
    for mask in masks.values():
        union |= mask
    for structure, mask in sorted(masks.items(), key=lambda kv: int(kv[1].sum())):
        text = label_for(structure)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        bw, bh = right - left + 2 * LABEL_PAD_PX, bottom - top + 2 * LABEL_PAD_PX
        anchor = _anchor(mask)
        others = union & ~mask
        scored = [(c, box, leader) for box, leader in _candidates(mask, anchor, bw, bh)
                  if (c := _cost(box, leader, anchor, mask, others, placed, leaders)) is not None]
        _, box, leader = min(scored, key=lambda t: t[0]) if scored else (0.0, _candidates(mask, anchor, bw, bh)[0][0],
                                                                         False)
        if leader:
            centre = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
            draw.line([centre, anchor], fill=LABEL_TEXT_RGB, width=1)
            draw.ellipse([anchor[0] - 2, anchor[1] - 2, anchor[0] + 2, anchor[1] + 2], fill=LABEL_TEXT_RGB)
            leaders.append((centre, anchor))
        draw.rectangle(box, fill=LABEL_BOX_RGB)
        draw.text((box[0] + LABEL_PAD_PX - left, box[1] + LABEL_PAD_PX - top), text, font=font, fill=LABEL_TEXT_RGB)
        placed.append(box)
        out.append({"structure": structure, "box": box, "leader": leader})
    return out


def render_map(ct_plane: np.ndarray, organs: dict[str, np.ndarray], spacing) -> tuple[Image.Image, list[dict]]:
    """A whole axial slice with each organ in ``organs`` tinted and labeled, and the legend for it.

    ``ct_plane`` and the organ masks are (x, y) planes in RAS order. Organs that do not show on the slice are left
    out of the picture and the legend. Legend entries are {structure, label, color}."""
    size = map_size(ct_plane.shape, spacing)
    grey = _resize(render.window(render.radiological(ct_plane.astype(np.float32))), size, smooth=False)
    rgb = np.repeat(grey[:, :, None], 3, axis=2).astype(np.float32)
    masks: dict[str, np.ndarray] = {}
    for structure, plane in organs.items():
        mask = _resize(render.radiological(plane.astype(np.float32)), size, smooth=True) >= 0.5
        if not mask.any():
            continue
        colour = _rgb(COLORS.get(structure, "#FFFFFF"))
        rgb[mask] = rgb[mask] * (1.0 - TINT_ALPHA) + colour * TINT_ALPHA
        rgb[mask & ~ndimage.binary_erosion(mask, iterations=EDGE_PX)] = colour
        masks[structure] = mask
    image = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    _draw_labels(image, masks)
    legend = [{"structure": s, "label": label_for(s), "color": COLORS.get(s, "#FFFFFF")} for s in masks]
    return image, legend
