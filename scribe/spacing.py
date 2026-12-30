"""Optical letter spacing: equal white between letters, with the amount measured on the page."""
import json
from functools import lru_cache

import numpy as np

from .bank import BANK

CAP = 12  # px: white beyond this no longer reads as part of the letter gap (open sides of c, e, r)


_seen = {}


def edges(im, bl, xh):
    """Left and right ink edge per row of the minim zone. NaN where the row has no ink. Remembered per crop: fitting asks often."""
    key = (id(im), round(bl), xh)
    if key not in _seen:
        if len(_seen) > 4000:
            _seen.clear()
        _seen[key] = (im, *_edges(im, bl, xh))  # holding the image keeps its id from being used again
    return _seen[key][1:]


def _edges(im, bl, xh):
    a = np.asarray(im)[..., 3] > 127
    left, right = np.full(xh, np.nan), np.full(xh, np.nan)
    top = round(bl) - xh
    for k in range(xh):
        y = top + k
        if 0 <= y < a.shape[0]:
            xs = np.flatnonzero(a[y])
            if len(xs):
                left[k], right[k] = xs[0], xs[-1] + 1
    return left, right


def white(p, q, dx, xh, cap=CAP):
    """Mean capped white between p and q when q's image starts dx px right of p's image."""
    d = edges(q[0], q[1], xh)[0] + dx - edges(p[0], p[1], xh)[1]
    return float(np.mean(np.minimum(np.nan_to_num(d, nan=cap), cap)))


def tightest(p, q, dx, xh):
    d = edges(q[0], q[1], xh)[0] + dx - edges(p[0], p[1], xh)[1]
    d = d[np.isfinite(d)]
    return float(d.min()) if len(d) else None


def page_pairs(bank=None):
    """Neighbouring letters as the scribe placed them: (p, q, true dx, p's record, q's record)."""
    from .render import crop
    b = bank or json.loads(BANK.read_text())
    gs = [g for g in b["glyphs"] if g["quality"] != "R" and g["label"] != "." and g["folio"] == "160v"]
    out = []
    for p, q in zip(gs, gs[1:]):
        if p["line"] == q["line"] and abs(q["cut"][0] - p["cut"][1]) <= 1.5:
            out.append(((crop(p["crop"]), p["baseline"]), (crop(q["crop"]), q["baseline"]), q["bbox"][0] - p["bbox"][0], p, q))
    return out


def has_bar(rec):
    """Crops whose bar was cut at the right-hand side: the next letter must touch it."""
    return "bar" in rec.get("note", "") and "cut" in rec.get("note", "") or "bar joins" in rec.get("note", "")


@lru_cache(maxsize=None)
def target(cap=CAP):
    b = json.loads(BANK.read_text())
    xh = int(b["metrics"]["x_height"])
    return float(np.median([white(p, q, dx, xh, cap) for p, q, dx, *_ in page_pairs(b)]))


def place(p, q, xh, want=None, lo=-1.0, hi=3.0, bar=False, cap=CAP):
    """dx that gives the wanted white, with the tightest point kept between lo and hi."""
    want = target(cap) if want is None else want
    a, b = 0.0, p[0].width + cap + 10.0
    for _ in range(12):
        m = (a + b) / 2
        a, b = (m, b) if white(p, q, m, xh, cap) < want else (a, m)
    dx = (a + b) / 2
    t = tightest(p, q, dx, xh)
    if t is not None:
        dx += max(lo - t, 0) - max(t - (0.5 if bar else hi), 0)
    return dx
