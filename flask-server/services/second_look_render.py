"""Turning one CT slice and one outline into the picture a Second Look volunteer judges.

A check is meant to take about five seconds, so the picture has to read at a glance and look the same for every
scan: a square crop around the structure with a 25 mm margin, a soft-tissue window (width 400, level 40), 448 pixels
across, and the outline drawn as a 2 pixel cyan line (#22D3EE) over an 18% cyan fill.

Scans arrive in many orientations (PanTS has LPS, RAS and LAI cases), so every volume is first brought to its
closest canonical (RAS) voxel order with nibabel. The slice is then shown the way radiologists read an axial image:
the patient's right on the image's left and the front of the body at the top. A liver therefore always appears on
the left half of the picture, which is the test that this file gets it right.

The crop is one box per check, worked out from the whole structure, so all three pictures share one scale and a
planted mistake never changes the framing.
"""

import nibabel as nib
import numpy as np
from PIL import Image
from scipy import ndimage

SIZE_PX = 448
MARGIN_MM = 25.0
WINDOW_LEVEL = 40.0
WINDOW_WIDTH = 400.0
OUTLINE_RGB = (0x22, 0xD3, 0xEE)
FILL_ALPHA = 0.18
OUTLINE_PX = 2
AIR_HU = -1000.0


def to_canonical(img: nib.spatialimages.SpatialImage) -> tuple[np.ndarray, tuple[float, float, float]]:
    """The voxel array in closest-canonical (RAS) order and its spacing in mm along those axes."""
    canon = nib.as_closest_canonical(img)
    spacing = tuple(float(z) for z in canon.header.get_zooms()[:3])
    return np.asanyarray(canon.dataobj), spacing


def crop_box(organ: np.ndarray, spacing, margin_mm: float = MARGIN_MM) -> tuple[int, int, int, int]:
    """(x0, x1, y0, y1), ends exclusive: a square in mm around the structure's in-plane extent over all slices,
    plus the margin. It may reach past the volume's edge; render pads that part with air."""
    xs = np.flatnonzero(organ.any(axis=(1, 2)))
    ys = np.flatnonzero(organ.any(axis=(0, 2)))
    sx, sy = float(spacing[0]), float(spacing[1])
    side_mm = max((xs[-1] - xs[0] + 1) * sx, (ys[-1] - ys[0] + 1) * sy) + 2.0 * margin_mm
    cx, cy = (xs[0] + xs[-1] + 1) / 2.0, (ys[0] + ys[-1] + 1) / 2.0
    nx, ny = int(round(side_mm / sx)), int(round(side_mm / sy))
    x0, y0 = int(round(cx - nx / 2.0)), int(round(cy - ny / 2.0))
    return x0, x0 + nx, y0, y0 + ny


def _crop(plane: np.ndarray, box: tuple[int, int, int, int], fill: float) -> np.ndarray:
    """plane[x0:x1, y0:y1], padded with ``fill`` wherever the box leaves the slice."""
    x0, x1, y0, y1 = box
    out = np.full((x1 - x0, y1 - y0), fill, dtype=np.float32)
    sx0, sx1 = max(0, x0), min(plane.shape[0], x1)
    sy0, sy1 = max(0, y0), min(plane.shape[1], y1)
    if sx0 < sx1 and sy0 < sy1:
        out[sx0 - x0:sx1 - x0, sy0 - y0:sy1 - y0] = plane[sx0:sx1, sy0:sy1]
    return out


def radiological(plane: np.ndarray) -> np.ndarray:
    """An axial (x, y) slice in RAS order as image rows and columns: row 0 is the front of the body (highest y) and
    column 0 the patient's right (highest x), the way an axial CT is read."""
    return plane[::-1, ::-1].T


def window(hu: np.ndarray, level: float = WINDOW_LEVEL, width: float = WINDOW_WIDTH) -> np.ndarray:
    """Hounsfield units to 0..255 grey through a soft-tissue window."""
    low = level - width / 2.0
    return (np.clip((hu - low) / width, 0.0, 1.0) * 255.0).astype(np.uint8)


def _resize_grey(img: np.ndarray, size: int) -> np.ndarray:
    return np.asarray(Image.fromarray(img).resize((size, size), Image.Resampling.BILINEAR))


def _resize_mask(mask: np.ndarray, size: int) -> np.ndarray:
    """Upsample a mask smoothly (bilinear on 0/1, then a half threshold) so the outline is not a staircase."""
    soft = Image.fromarray(mask.astype(np.float32)).resize((size, size), Image.Resampling.BILINEAR)
    return np.asarray(soft) >= 0.5


def render(ct_plane: np.ndarray, mask_plane: np.ndarray, box: tuple[int, int, int, int],
           size: int = SIZE_PX) -> Image.Image:
    """The check picture for one slice: windowed CT, radiological orientation, cyan fill and outline."""
    grey = _resize_grey(window(radiological(_crop(ct_plane.astype(np.float32), box, AIR_HU))), size)
    mask = _resize_mask(radiological(_crop(mask_plane.astype(np.float32), box, 0.0)), size)
    edge = mask & ~ndimage.binary_erosion(mask, iterations=OUTLINE_PX)
    rgb = np.repeat(grey[:, :, None], 3, axis=2).astype(np.float32)
    colour = np.array(OUTLINE_RGB, dtype=np.float32)
    rgb[mask] = rgb[mask] * (1.0 - FILL_ALPHA) + colour * FILL_ALPHA
    rgb[edge] = colour
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


MARKER_PAD = 0.15                # the circle reaches 15% past the farthest changed pixel
MIN_MARKER_R = 0.04              # of the picture's width, so a tiny change still gets a circle you can see


def changed_pixels(correct: Image.Image, broken: Image.Image) -> np.ndarray:
    """Boolean (row, column) map of the pixels that differ between two pictures of the same slice and crop."""
    a, b = np.asarray(correct.convert("RGB")), np.asarray(broken.convert("RGB"))
    if a.shape != b.shape:
        raise ValueError("the two pictures must be the same size")
    return np.any(a != b, axis=2)


def marker(correct: Image.Image, broken: Image.Image, pad: float = MARKER_PAD) -> dict | None:
    """Where a planted mistake is: {x, y, r}, all fractions of the picture's width, or None when nothing differs.

    The centre is the middle of the changed pixels' bounding box and the radius reaches the farthest changed pixel
    plus ``pad``, so the circle covers the whole change with some room. Fractions of the width keep the circle in
    place at whatever size the page shows the picture."""
    diff = changed_pixels(correct, broken)
    if not diff.any():
        return None
    rows, cols = np.nonzero(diff)
    width = diff.shape[1]
    cy = (rows.min() + rows.max()) / 2.0 + 0.5
    cx = (cols.min() + cols.max()) / 2.0 + 0.5
    reach = float(np.sqrt(((rows + 0.5 - cy) ** 2 + (cols + 0.5 - cx) ** 2).max())) + 0.5
    r = max(reach * (1.0 + pad), MIN_MARKER_R * width)
    return {"x": round(cx / width, 4), "y": round(cy / width, 4), "r": round(r / width, 4)}
