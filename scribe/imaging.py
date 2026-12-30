"""Input verification, parchment background estimation and ink alpha extraction."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "inputs" / "manifest.json"
W = np.array([0.30, 0.40, 0.30])  # channel weights: brown ink and red touches both score high


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_input(folio, manifest=MANIFEST):
    """Return (RGB float array, manifest entry); refuses a file whose hash is not the pinned one."""
    for e in json.loads(Path(manifest).read_text())["inputs"]:
        if e["folio"] == folio:
            p = ROOT / e["path"]
            if sha256(p) != e["sha256"]:
                raise ValueError(f"{p} does not match the pinned SHA-256")
            im = Image.open(p).convert("RGB")
            if im.size != (e["width"], e["height"]):
                raise ValueError(f"{p} has unexpected dimensions {im.size}")
            return np.asarray(im, float), e
    raise KeyError(folio)


def background(rgb, sigma=9.0, ink_drop=14.0):
    """Local parchment colour: blur of the pixels that are not ink, iterated twice."""
    lum = rgb @ W
    small = ndi.percentile_filter(ndi.uniform_filter(lum, 2)[::4, ::4], 75, size=11)
    up = np.repeat(np.repeat(small, 4, 0), 4, 1)[:lum.shape[0], :lum.shape[1]]
    ink = lum < up - ink_drop
    for _ in range(2):
        keep = (~ndi.binary_dilation(ink, iterations=2)).astype(float)
        den = ndi.gaussian_filter(keep, sigma) + 1e-4
        bg = np.stack([ndi.gaussian_filter(rgb[..., c] * keep, sigma) / den for c in range(3)], -1)
        ink = (bg - rgb) @ W > ink_drop
    return bg


def extract(rgb, bg, lo=9.0, hi=48.0):
    """Split pixels into alpha and un-mixed ink colour, so alpha*C + (1-alpha)*bg gives the source back."""
    drop = (bg - rgb) @ W
    a = np.clip((drop - lo) / (hi - lo), 0, 1)
    solid = a > 0.6
    safe = np.maximum(a, 1e-3)[..., None]
    col = np.clip((rgb - (1 - a[..., None]) * bg) / safe, 0, 255)
    # colour is unstable where alpha is low: take it from the nearest solid ink pixel
    if solid.any():
        idx = ndi.distance_transform_edt(~solid, return_distances=False, return_indices=True)
        col = np.where(solid[..., None], col, col[idx[0], idx[1]])
    return a, col
