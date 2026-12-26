"""Find the ink of a page and replace it with parchment made from the page itself."""
import numpy as np
from scipy import ndimage as ndi

W = np.array([0.30, 0.40, 0.30])


def _shrink(a, f):
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    a = a[:h, :w]
    return a.reshape(h // f, f, w // f, f, *a.shape[2:]).mean((1, 3))


def _grow(a, shape, f):
    """Bilinear, sampled at pixel centres; edges are held."""
    y = np.clip((np.arange(shape[0]) + 0.5) / f - 0.5, 0, a.shape[0] - 1)
    x = np.clip((np.arange(shape[1]) + 0.5) / f - 0.5, 0, a.shape[1] - 1)
    y0, x0 = np.minimum(y.astype(int), a.shape[0] - 2), np.minimum(x.astype(int), a.shape[1] - 2)
    fy, fx = (y - y0).astype(np.float32)[:, None], (x - x0).astype(np.float32)[None, :]
    if a.ndim == 3:
        fy, fx = fy[..., None], fx[..., None]
    top = a[y0][:, x0] * (1 - fx) + a[y0][:, x0 + 1] * fx
    low = a[y0 + 1][:, x0] * (1 - fx) + a[y0 + 1][:, x0 + 1] * fx
    return top * (1 - fy) + low * fy


def _norm_blur(v, keep, sigma):
    """Gaussian mean of v over the pixels where keep is set, and how much support it had."""
    k = keep.astype(np.float32)
    f = int(sigma // 2.5)
    if f >= 2 and min(keep.shape) > 6 * f:  # wide blurs lose nothing on a smaller copy
        ks, vs = _shrink(k, f), _shrink(v.astype(np.float32) * k[..., None], f)
        den = ndi.gaussian_filter(ks, sigma / f)
        num = np.stack([ndi.gaussian_filter(vs[..., c], sigma / f) for c in range(v.shape[2])], -1)
        return _grow(num / np.maximum(den, 1e-6)[..., None], keep.shape, f), _grow(den, keep.shape, f)
    den = ndi.gaussian_filter(k, sigma)
    num = np.stack([ndi.gaussian_filter(v[..., c] * k, sigma) for c in range(v.shape[2])], -1)
    return num / np.maximum(den, 1e-6)[..., None], den


def paper(rgb, exclude, scale=1.0):
    """Smooth parchment colour. Fine scale where clean pixels are near, coarser where they are not."""
    out, _ = _norm_blur(rgb, ~exclude, 60 * scale)
    for s in (24, 10, 5):
        m, den = _norm_blur(rgb, ~exclude, s * scale)
        w = np.clip(den / 0.25, 0, 1)[..., None]
        out = out * (1 - w) + m * w
    return out


def ink_fields(rgb, scale=1.0):
    """Coarse paper estimate, darkness against it, and a mask of dark marks. scale = minim height / 34."""
    lum = rgb @ W
    f = max(1, round(3 * scale))
    small = ndi.percentile_filter(ndi.uniform_filter(lum, f)[::f, ::f], 78, size=max(9, round(44 * scale / f)))
    up = ndi.zoom(small, (lum.shape[0] / small.shape[0], lum.shape[1] / small.shape[1]), order=1)
    up = up[:lum.shape[0], :lum.shape[1]]
    contrast = np.percentile(np.clip(up - lum, 0, None), 96)
    t = np.clip(0.22 * contrast, 9, 22)
    mark = up - lum > t
    for _ in range(2):
        bg = paper(rgb, ndi.binary_dilation(mark, iterations=max(1, round(2 * scale))), scale)
        drop = (bg - rgb) @ W
        mark = drop > t
    return bg, drop, mark, float(t)


def ink_mask(rgb, scale=1.0):
    """Pixels to replace: every mark, faint hairlines joined to it, and the soft edge around it."""
    bg, drop, mark, t = ink_fields(rgb, scale)
    lab, n = ndi.label(mark, np.ones((3, 3)))
    if n:
        area = ndi.sum_labels(mark, lab, np.arange(1, n + 1))
        peak = ndi.maximum(drop, lab, np.arange(1, n + 1))
        ok = (area >= 5 * scale ** 2) & (peak > 1.5 * t)
        mark = np.r_[False, ok][lab]
    faint = ndi.binary_propagation(mark, mask=ndi.gaussian_filter(drop, 0.7) > 0.45 * t, structure=np.ones((3, 3))) \
        & ndi.binary_dilation(mark, iterations=max(2, round(5 * scale)))
    return ndi.binary_dilation(mark | faint, np.ones((3, 3)), iterations=max(2, round(2.4 * scale)))


def fill(rgb, hole, scale=1.0, seed=211, avoid=None):
    """Replace the hole: smooth parchment + faint ruling carried along its direction + real grain from clean parchment."""
    if not hole.any():
        return rgb.copy()
    bad = hole | (avoid if avoid is not None else False)
    low = paper(rgb, bad, scale)
    resid = rgb - low
    # ruling: long thin structures survive a blur along the line and vanish in a blur across it
    keep = (~bad).astype(np.float32)
    line = np.zeros_like(low)
    for along, across in (((0.6, 22), (3.0, 22)), ((22, 0.6), (22, 3.0))):
        def mean(sig):
            den = ndi.gaussian_filter(keep, [s * scale for s in sig])
            return np.stack([ndi.gaussian_filter(resid[..., c] * keep, [s * scale for s in sig]) for c in range(3)], -1) \
                / np.maximum(den, 0.05)[..., None]
        part = mean(along) - mean(across)
        lum = part @ W
        # keep only what stands out from the usual wobble of clean parchment, otherwise a woven texture appears
        floor = 2.2 * np.median(np.abs(lum[~bad])) / 0.6745 if (~bad).any() else 0
        gain = np.clip(1 - floor / np.maximum(np.abs(lum), 1e-6), 0, 1)
        line += np.clip(part * gain[..., None], -14, 14)
    smooth = low + line
    grain = np.where(bad[..., None], 0, rgb - smooth)
    lim = 3.2 * np.std(grain[~bad], 0) + 1e-6
    usable = ~bad & (np.abs(grain) < lim).all(-1)
    # copy grain in coherent patches: one shift at a time, from where the shifted pixel is clean parchment
    out, left, rng = rgb.copy(), hole.copy(), np.random.default_rng(seed)
    h, w = hole.shape
    span = max(20, int(90 * scale))
    g = np.zeros_like(low)
    for _ in range(400):
        ys, xs = np.nonzero(left)
        if not len(ys):
            break
        dy, dx = rng.integers(-span, span + 1), rng.integers(-3 * span, 3 * span + 1)
        sy, sx = ys + dy, xs + dx
        ok = (sy >= 0) & (sy < h) & (sx >= 0) & (sx < w)
        ok[ok] = usable[sy[ok], sx[ok]]
        if ok.mean() < 0.02 and len(ys) > 50:
            span = min(span + 10, max(h, w))
        g[ys[ok], xs[ok]] = grain[sy[ok], sx[ok]]
        left[ys[ok], xs[ok]] = False
    out[hole] = np.clip(smooth + g, 0, 255)[hole]
    # soften the seam by a pixel so the patch border does not read as an outline
    edge = ndi.binary_dilation(hole) & ~ndi.binary_erosion(hole)
    soft = np.stack([ndi.gaussian_filter(out[..., c], 0.8) for c in range(3)], -1)
    out[edge & hole] = soft[edge & hole]
    return out


def erase(rgb, allowed, scale=1.0, margin=70):
    """Erase ink inside the allowed mask. Returns (new image, erased mask). Pixels outside allowed never change."""
    out, gone = rgb.copy(), np.zeros(allowed.shape, bool)
    if not allowed.any():
        return out, gone
    ys, xs = np.nonzero(allowed.any(1))[0], np.nonzero(allowed.any(0))[0]
    m = round(margin * scale)
    win = (slice(max(0, ys[0] - m), ys[-1] + m), slice(max(0, xs[0] - m), xs[-1] + m))
    marks = ink_mask(rgb[win], scale)
    hole = marks & allowed[win]
    out[win] = np.where(hole[..., None], fill(rgb[win], hole, scale, avoid=marks), rgb[win])
    gone[win] = hole
    return out, gone
