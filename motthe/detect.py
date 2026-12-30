"""Propose text regions, lines, reading order and protected areas for a page. Everything here is a draft to correct."""
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

from . import erase as X

ROOT = Path(__file__).resolve().parent.parent
OCR_PY = ROOT / ".venv-ocr" / "bin" / "python"
MODEL = ROOT / "models" / "catmus-medieval-1.6.0.mlmodel"
XH = 34.0


def ocr_available():
    return OCR_PY.exists() and MODEL.exists()


def worker(job, timeout=600):
    r = subprocess.run([str(OCR_PY), str(Path(__file__).with_name("ocr_worker.py"))], input=json.dumps(job), capture_output=True,
                       text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError("The OCR worker failed: " + r.stderr.strip()[-400:])
    return json.loads(r.stdout)


# ---------- lines ----------
def _runs(v):
    d = np.diff(np.r_[0, v.astype(int), 0])
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def lines_plain(rgb):
    """Line finder without OCR: rows of letter-sized dark marks. Coarser than Kraken, needs no extra install."""
    small = 2 if max(rgb.shape) > 2600 else 1
    im = rgb[::small, ::small]
    _, drop, mark, _ = X.ink_fields(im, 1.0)
    lum = im @ X.W
    leaf = ndi.binary_opening(ndi.gaussian_filter(lum, 9) > 0.55 * np.percentile(lum, 85), iterations=6)
    lab, n = ndi.label(mark & leaf, np.ones((3, 3)))
    sl = ndi.find_objects(lab)
    hs = np.array([s[0].stop - s[0].start for s in sl])
    ws = np.array([s[1].stop - s[1].start for s in sl])
    ok = (hs >= 10) & (hs <= 130) & (ws >= 4)
    if ok.sum() < 20:
        return []
    size = hs[ok] * 1.0
    hist = np.bincount(size.astype(int), weights=ws[ok])
    xh = int(np.argmax(ndi.gaussian_filter1d(hist.astype(float), 2)))
    keep = (hs >= 0.55 * xh) & (hs <= 2.4 * xh) & (ws <= 14 * xh)
    m = np.r_[False, keep][lab]
    band = ndi.gaussian_filter(m.astype(float), (0.22 * xh, 2.2 * xh))
    out = []
    peak = (band == ndi.maximum_filter(band, (int(1.1 * xh) | 1, 1))) & (band > 0.16)
    ridge, k = ndi.label(ndi.binary_dilation(peak, np.ones((3, 9)), iterations=2))
    for i, s in enumerate(ndi.find_objects(ridge), 1):
        x0, x1 = s[1].start, s[1].stop
        if x1 - x0 < 5 * xh:
            continue
        ys, xs = np.nonzero((ridge[s] == i) & peak[s])
        a, b = np.polyfit(xs + x0, ys + s[0].start, 1) if np.ptp(xs) > 3 * xh else (0.0, ys.mean() + s[0].start)
        if abs(a) > 0.08:
            continue
        row = m[max(0, s[0].start - xh // 2):s[0].stop + xh // 2, x0:x1].any(0)
        cols = np.nonzero(row)[0]
        x0, x1 = x0 + cols[0], x0 + cols[-1] + 1
        half = 0.5 * xh
        out.append([[small * x0, small * (a * x0 + b + half)], [small * x1, small * (a * x1 + b + half)]])
    return sorted(out, key=lambda l: l[0][1])


def _at(line, x):
    (x0, y0), (x1, y1) = line
    return y0 + (y1 - y0) * (np.asarray(x, float) - x0) / max(1, x1 - x0)


def _profile(mark, line, up, down):
    xs = np.arange(int(line[0][0]), int(line[1][0]))
    ys = _at(line, xs)
    out = []
    for d in range(-up, down):
        y = np.round(ys + d).astype(int)
        ok = (y >= 0) & (y < mark.shape[0]) & (xs < mark.shape[1])
        out.append(mark[y[ok], xs[ok]].mean() if ok.any() else 0)
    return np.array(out)


def _overlap(l, m):
    return (min(l[1][0], m[1][0]) - max(l[0][0], m[0][0])) / max(1, min(l[1][0] - l[0][0], m[1][0] - m[0][0]))


def _pitch(lines):
    """Usual distance from a line to the next one under it. None if no two lines stand over each other."""
    d = []
    for l in lines:
        below = [(m[0][1] + m[1][1] - l[0][1] - l[1][1]) / 2 for m in lines if _overlap(l, m) > 0.4]
        below = [v for v in below if v > 12]
        if below:
            d.append(min(below))
    return float(np.median(d)) if d else None


def _belonging(lines):
    """Leave out short marks in borders and pictures: a short line counts only right above or below a long one."""
    if len(lines) < 3:
        return lines
    size = [l[1][0] - l[0][0] for l in lines]
    long = [l for l, s in zip(lines, size) if s > 0.35 * max(size)]
    pitch = _pitch(long)
    if not pitch:
        return long
    return [l for l, s in zip(lines, size) if s > 0.35 * max(size) and (len(long) < 4 or any(
                l is not m and _overlap(l, m) > 0.4 and abs(l[0][1] + l[1][1] - m[0][1] - m[1][1]) / 2 < 3.2 * pitch for m in long))
            or s <= 0.35 * max(size) and any(_overlap(l, m) > 0.7 and 0.6 * pitch < abs(l[0][1] + l[1][1] - m[0][1] - m[1][1]) / 2 < 1.6 * pitch for m in long)
            or s <= 0.35 * max(size) and any(abs(l[0][1] + l[1][1] - m[0][1] - m[1][1]) / 2 < 0.3 * pitch and
                                               min(abs(l[0][0] - m[1][0]), abs(m[0][0] - l[1][0])) < 1.5 * pitch for m in long)]


def _distinct(lines):
    """Drop lines that run through another one: the reader sometimes reports a slanted second copy."""
    if len(lines) < 3:
        return lines
    slope = [(l[1][1] - l[0][1]) / max(1, l[1][0] - l[0][0]) for l in lines]
    usual = float(np.median(slope))
    pitch = _pitch(lines) or 40.0
    order = sorted(range(len(lines)), key=lambda i: (abs(slope[i] - usual) > 0.025, -(lines[i][1][0] - lines[i][0][0])))
    keep = []
    for i in order:
        l = lines[i]
        for j in keep:
            m = lines[j]
            a, b = max(l[0][0], m[0][0]), min(l[1][0], m[1][0])
            if b - a > 0.3 * min(l[1][0] - l[0][0], m[1][0] - m[0][0]) and min(abs(_at(l, a) - _at(m, a)), abs(_at(l, b) - _at(m, b))) < 0.45 * pitch:
                break
        else:
            keep.append(i)
    return [lines[i] for i in sorted(keep, key=lambda i: lines[i][0][1])]


def _refine(mark, line, guess):
    """Move the line onto the feet of the letters and measure the height of the letter body."""
    up, down = int(1.9 * guess), int(0.8 * guess)
    p = ndi.gaussian_filter1d(_profile(mark, line, up, down), 1.0)
    core = p[up - int(0.8 * guess):up - int(0.15 * guess)]
    if not len(core) or np.median(core) < 0.03:
        return line, None
    half = 0.5 * np.median(core)
    c = up - int(0.45 * guess)
    b = c
    while b < len(p) - 1 and p[b] > half:
        b += 1
    t = c
    while t > 0 and p[t] > half:
        t -= 1
    dy = b - up
    return [[line[0][0], line[0][1] + dy], [line[1][0], line[1][1] + dy]], b - t


def _ruling(rgb, left, right, slope):
    """Strength of faint full-width horizontal lines per row, in units of the usual row-to-row wobble."""
    xs = np.arange(int(left), int(right))
    ys = np.arange(rgb.shape[0])
    lum = rgb @ X.W
    acc = np.zeros(len(ys))
    parts = np.array_split(xs, 6)
    each = []
    for part in parts:  # a real rule shows in most parts of the width
        off = np.round((part - left) * slope).astype(int)
        v = lum[np.clip(ys[:, None] + off[None], 0, len(ys) - 1), part[None]]
        r = np.median(v, 1)
        r = r - ndi.median_filter(r, 25)
        r = ndi.gaussian_filter1d(r, 0.8)
        each.append(-r / (1.4826 * np.median(np.abs(r - np.median(r))) + 0.05))
    acc = np.sort(np.array(each), 0)[2:].mean(0)
    return acc


def _nearest_rule(strength, y, reach):
    a, b = int(y - 0.6 * reach), int(y + 1.4 * reach)
    if b >= len(strength) or a < 0:
        return None
    k = a + int(np.argmax(strength[a:b]))
    return k if strength[k] > 2.2 else None


# ---------- painted areas ----------
def _off(rgb, bg, drop, text_mark, parts=False):
    """How far each pixel's colour is from the line between parchment and text ink."""
    d = bg - rgb
    v = np.median(d[text_mark], 0) if text_mark.any() else np.array([65.0, 75, 80])
    u = v / max(1e-6, np.linalg.norm(v))
    along = d @ u
    off = np.linalg.norm(d - along[..., None] * u, axis=-1)
    return (off, along, d) if parts else off


def painted(rgb, bg, drop, text_mark, xh):
    """Colour that is neither parchment nor text ink: gold, blue, green, red."""
    off, along, d = _off(rgb, bg, drop, text_mark, True)
    k = xh / XH
    strong = ndi.binary_opening(ndi.gaussian_filter(off, 0.8 * k) > 27, iterations=max(1, round(k)))
    # pale gold and fine blue pen-work: weaker colour, but spread over an area larger than a letter stroke
    wide = ndi.gaussian_filter(off * (off > 0.45 * np.abs(along)) * (drop > 6), 4 * k) > 11
    p = strong | (wide & (off > 10))
    red = (d[..., 1] > 40) & (d[..., 2] > 25) & (d[..., 1] - d[..., 0] > 38)
    return p, red


def _box(x0, y0, x1, y1):
    return [[int(x0), int(y0)], [int(x1), int(y0)], [int(x1), int(y1)], [int(x0), int(y1)]]


def _blocks(rgb, off, ink_drop, xh):
    """Solid painted shapes: initials, line fillers, miniatures. Returns a mask on a smaller copy and its scale.

    Pen strokes are too thin to survive the opening, whatever their colour, so writing and flourishes drop out even where
    they touch the paint. Darkness is judged against the parchment of the wider area: next to a large painted shape the
    usual local estimate would take the paint itself for parchment.
    """
    f = max(1, round(xh / 11))
    lum = X._shrink(rgb.astype(np.float32), f) @ X.W.astype(np.float32)
    col = X._shrink(off.astype(np.float32), f)
    wide = ndi.gaussian_filter(ndi.percentile_filter(lum[::4, ::4], 80, size=int(6 * xh / f / 4) | 1), 3)
    wide = X._grow(wide, lum.shape, 4)
    dark = (wide - lum > 0.42 * ink_drop) | (col > 24)
    k = xh / f  # letter height on the small copy
    r = 0.165 * k  # half the thickness a shape needs; pen strokes are about a quarter of the letter height across
    y, x = np.ogrid[-int(r + 1):int(r + 1) + 1, -int(r + 1):int(r + 1) + 1]
    disc = x * x + y * y <= r * r + 0.5
    core = ndi.binary_opening(dark, disc)
    lab, n = ndi.label(core)
    if n:  # thick spots in writing have the colour of the ink
        ids = np.arange(1, n + 1)
        ok = (ndi.mean(col > 16, lab, ids) > 0.35) & (ndi.mean(col > 25, lab, ids) > 0.22) & (ndi.sum_labels(core, lab, ids) > 0.08 * k * k)
        core = np.r_[False, ok][lab]
    return core, f, col > 20


def _boxes_in(blocks, x0, y0, x1, y1, xh):
    """Boxes of the painted shapes inside a text column. Clipping first keeps a border that frames the text from boxing it."""
    m, f, colour = blocks
    X0, Y0 = max(0, int(x0 / f)), max(0, int(y0 / f))
    w = m[Y0:int(y1 / f) + 1, X0:int(x1 / f) + 1]
    tint = colour[Y0:int(y1 / f) + 1, X0:int(x1 / f) + 1]
    lab, _ = ndi.label(ndi.binary_dilation(w, iterations=1))
    out = []
    for i, o in enumerate(ndi.find_objects(lab), 1):
        c = (lab[o] == i) & w[o]
        rows, cols = c.sum(1), c.sum(0)  # trim bits of neighbouring letters hanging on the shape
        c[rows < 0.3 * rows.max()] = False
        c[:, cols < 0.3 * cols.max()] = False
        t = c & tint[o]  # and letters standing right against it, which have the colour of ink
        rows, cols = np.nonzero(t.sum(1) > 0.12 * t.sum(1).max())[0], np.nonzero(t.sum(0) > 0.12 * t.sum(0).max())[0]
        if len(rows) and len(cols):
            c[:rows[0]] = c[rows[-1] + 1:] = False
            c[:, :cols[0]] = c[:, cols[-1] + 1:] = False
        yy, xx = np.nonzero(c)
        if not len(yy):
            continue
        bx = [f * (X0 + o[1].start + int(xx.min())), f * (Y0 + o[0].start + int(yy.min())),
              f * (X0 + o[1].start + int(xx.max()) + 1), f * (Y0 + o[0].start + int(yy.max()) + 1)]
        if len(yy) * f * f > 0.3 * xh * xh and bx[2] - bx[0] > 0.55 * xh and bx[3] - bx[1] > 0.45 * xh and bx[0] < x1 - 0.6 * xh:
            out.append(bx)
    return out


def _gold_letters(d, along, off, mark, area, xh):
    """Small initials in gold leaf. Gold swallows blue and throws back red, which no ink does. Their strokes are as thin as
    writing, so they are found by colour alone, and the box takes in the coloured pen-work around them."""
    x0, y0, x1, y1 = (max(0, int(v)) for v in area)
    w = (slice(y0, y1), slice(x0, x1))
    warm = d[w][..., 2] - d[w][..., 0]
    writing = mark[w] & (off[w] < 0.3 * np.abs(along[w]))
    usual = np.median((warm / np.maximum(along[w], 1))[writing]) if writing.any() else 0
    gold = (warm - max(0, usual) * np.maximum(along[w], 0) > 24) & (d[w][..., 2] > 24) & (d[w][..., 1] < 0.72 * d[w][..., 2])  # red ink swallows green as well
    gold = ndi.binary_opening(ndi.gaussian_filter(gold.astype(np.float32), 0.02 * xh) > 0.5, iterations=max(1, round(0.03 * xh)))
    tinted = mark[w] & (off[w] > 0.33 * np.abs(along[w])) & (off[w] > 7)
    joined = ndi.binary_closing(np.pad(gold | tinted, 12), iterations=max(2, round(0.1 * xh)))[12:-12, 12:-12]
    gl, n = ndi.label(ndi.binary_dilation(gold, iterations=max(1, round(0.12 * xh))))
    jl, _ = ndi.label(joined)
    out = []
    for i, o in enumerate(ndi.find_objects(gl), 1):
        g = (gl[o] == i) & gold[o]
        yy, xx = np.nonzero(g)
        if len(yy) < 0.16 * xh * xh or np.ptp(yy) < 0.5 * xh or np.ptp(xx) < 0.45 * xh:
            continue
        b = [o[1].start + xx.min(), o[0].start + yy.min(), o[1].start + xx.max() + 1, o[0].start + yy.max() + 1]
        m = int(0.6 * xh)
        win = (slice(max(0, b[1] - m), b[3] + m), slice(max(0, b[0] - m), b[2] + m))
        ids = np.unique(jl[o][g])
        yy, xx = np.nonzero(np.isin(jl[win], ids[ids > 0]))
        if len(yy):
            b = [min(b[0], win[1].start + xx.min()), min(b[1], win[0].start + yy.min()), max(b[2], win[1].start + xx.max() + 1), max(b[3], win[0].start + yy.max() + 1)]
        out.append([int(b[0] + x0), int(b[1] + y0), int(b[2] + x0), int(b[3] + y0)])
    return out


def _red_touch(red, b, xh):
    """A capital of ordinary size with a red stroke belongs to the writing."""
    w = red[b[1]:b[3], b[0]:b[2]]
    return b[2] - b[0] < 1.15 * xh and b[3] - b[1] < 1.4 * xh and w.mean() > 0.22


def _blocks_of_lines(col, pitch):
    """Split a column where the rows are far apart: a catchword or a note at the foot is not part of the text."""
    col = sorted(col, key=lambda l: l[0][1] + l[1][1])
    out = [[col[0]]]
    for a, b in zip(col, col[1:]):
        if (b[0][1] + b[1][1] - a[0][1] - a[1][1]) / 2 > 2.6 * pitch:
            out.append([])
        out[-1].append(b)
    return out


def _straighten(lines):
    """A line much steeper than its neighbours was traced across two rows. Keep the end that has a row to itself."""
    if len(lines) < 4:
        return lines
    slope = [(l[1][1] - l[0][1]) / max(1, l[1][0] - l[0][0]) for l in lines]
    usual = float(np.median(slope))
    out = []
    for i, l in enumerate(lines):
        if abs(slope[i] - usual) > 0.03:
            others = [m for j, m in enumerate(lines) if j != i and abs(slope[j] - usual) <= 0.03]
            free = [min((abs(float(_at(m, e[0])) - e[1]) for m in others), default=0) for e in l]
            e = l[int(np.argmax(free))]
            l = [[l[0][0], e[1] + usual * (l[0][0] - e[0])], [l[1][0], e[1] + usual * (l[1][0] - e[0])]]
        out.append(l)
    return out


def _first_letter(ink, line, a, xh):
    """Where the first solid letter of a line begins, near the column edge a. Tendrils of a border do not count."""
    x0, x1 = int(max(0, a - 0.35 * xh)), int(a + 1.1 * xh)
    y = float(_at(line, a))
    w = ink[max(0, int(y - 0.9 * xh)):int(y), x0:x1]
    if not w.size:
        return a
    solid = ndi.binary_opening(np.pad(w, 6), iterations=max(1, round(0.075 * xh)))[6:-6, 6:-6].sum(0) > 0.38 * xh
    hit = np.nonzero(solid)[0]
    return x0 + int(hit[0]) - 0.12 * xh if len(hit) else a


def _crowded(dark, x, y0, y1, xh):
    """Is there artwork right beside the text? Then the region has to stop close to the letters."""
    w = dark[max(0, int(y0 - xh)):int(y1), max(0, int(x - 1.0 * xh)):max(1, int(x - 0.15 * xh))]
    return w.size > 0 and w.mean() > 0.035


def _whole_letters(ink, box, xh):
    """Push the left and right edges out so they do not cut through a letter that mostly lies inside."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    m = int(1.5 * xh)
    X0, X1 = max(0, x0 - m), min(ink.shape[1], x1 + m)
    lab, _ = ndi.label(ink[max(0, y0):y1, X0:X1], np.ones((3, 3)))
    for side in (0, 1):
        col = (x0 if side == 0 else x1) - X0
        ids = np.unique(lab[:, max(0, col - 1):col + 2])
        for i in ids[ids > 0]:
            xs = np.nonzero(lab == i)[1]
            out = (xs < col).sum() if side == 0 else (xs > col).sum()
            ys = np.nonzero(lab == i)[0]
            solid = len(xs) > 0.22 * (np.ptp(xs) + 1) * (np.ptp(ys) + 1)  # letters are solid, border tendrils are not
            if xs.min() > 0 and xs.max() < lab.shape[1] - 1 and out < (0.4 if side == 0 else 0.75) * len(xs) and np.ptp(ys) > 0.4 * xh and solid:
                if side == 0:
                    x0 = max(min(x0, X0 + int(xs.min()) - 2), int(box[0] - 0.12 * xh))
                else:
                    x1 = min(max(x1, X0 + int(xs.max()) + 4), int(box[2] + 0.5 * xh))
    # marks standing just outside, such as an abbreviation sign or the flag of a last r
    return [x0, y0, x1, y1]


def polygon_mask(shape, polys):
    from PIL import Image, ImageDraw
    im = Image.new("L", (shape[1], shape[0]), 0)
    d = ImageDraw.Draw(im)
    for p in polys:
        if len(p) >= 3:
            d.polygon([(float(x), float(y)) for x, y in p], fill=255)
    return np.asarray(im) > 0


def propose(path, rgb, use_ocr=True):
    """Returns dict(letter_height, regions, protected, notes, finder)."""
    notes = []
    finder = "kraken" if use_ocr and ocr_available() else "built-in"
    if finder == "kraken":
        try:
            raw = [[l["baseline"][0], l["baseline"][-1]] for l in worker(dict(image=str(path), mode="segment"))["lines"]]
        except Exception as e:  # noqa: BLE001 - any backend failure falls back to the built-in finder
            notes.append(f"Kraken failed ({e}); used the built-in line finder.")
            finder = "built-in"
    if finder == "built-in":
        raw = lines_plain(rgb)
    raw = _distinct(_belonging(_straighten([l for l in raw if l[1][0] - l[0][0] > 25])))
    if not raw:
        return dict(letter_height=None, regions=[], protected=[], notes=notes + ["No text lines found. The page stays untouched until you draw a region."],
                    finder=finder)
    gaps = _pitch(raw)
    pitch = gaps or 54.0
    if pitch > rgb.shape[0] / 9:  # marks scattered over a picture, not lines of writing
        return dict(letter_height=None, regions=[], protected=[], finder=finder, notes=notes + [
            "The marks found here do not look like lines of text. Draw the text regions yourself; everything else stays untouched."])
    guess = 0.62 * pitch
    bg, drop, mark, t = X.ink_fields(rgb, guess / XH)
    fitted = [_refine(mark, l, guess) for l in raw]
    hs = [h for _, h in fitted if h]
    xh = float(np.clip(np.median(hs) if hs else guess, 0.35 * pitch, 0.85 * pitch)) if gaps else float(hs[0] if hs else 30)
    xh = xh * 34 / 31.0  # the profile measures the flat of the letter body; the bank measures head to foot
    lines = [l for l, _ in fitted]

    bands = polygon_mask(mark.shape, [[[l[0][0], l[0][1] - xh], [l[1][0], l[1][1] - xh], l[1], l[0]] for l in lines])
    paint, red = painted(rgb, bg, drop, mark & bands, xh)
    closed = ndi.binary_closing(paint | (red & mark), iterations=max(2, round(0.12 * xh)))
    lab, n = ndi.label(closed, np.ones((3, 3)))
    objs = ndi.find_objects(lab)
    off_all, along_all, d_all = _off(rgb, bg, drop, mark & bands, True)
    blocks = _blocks(rgb, off_all, float(np.median(drop[mark & bands])) if (mark & bands).any() else 60.0, xh)

    # columns: lines whose horizontal extents overlap
    cols = []
    for l in sorted(lines, key=lambda l: l[0][0]):
        for c in cols:
            a, b = np.median([m[0][0] for m in c]), np.median([m[1][0] for m in c])
            if min(b, l[1][0]) - max(a, l[0][0]) > 0.5 * min(b - a, l[1][0] - l[0][0]):
                c.append(l)
                break
        else:
            cols.append([l])
    cols = [part for c in cols for part in _blocks_of_lines(c, pitch)]
    big = max(len(c) for c in cols)
    cols = [c for c in cols if len(c) >= max(2, 0.2 * big) or len(cols) == 1]
    cols.sort(key=lambda c: np.median([l[0][0] for l in c]))

    regions, protected = [], []
    ink = mark & ~closed
    for c in cols:
        c.sort(key=lambda l: l[0][1] + l[1][1])
        left = float(np.percentile([l[0][0] for l in c], 12))
        right = float(np.percentile([l[1][0] for l in c], 88))
        top, bot = c[0][0][1] - 1.35 * xh, c[-1][0][1] + 0.6 * xh
        x0, x1 = left - 0.35 * xh, right + 0.5 * xh
        found = [dict(kind="initial", box=b) for b in _boxes_in(blocks, left - 0.12 * xh, top - 0.4 * xh, right + 0.15 * xh, bot + 0.3 * xh, xh)
                 if not _red_touch(red & mark, b, xh)]
        for b in _gold_letters(d_all, along_all, off_all, mark, (left - 0.12 * xh, top - 0.2 * xh, right + 0.15 * xh, bot + 0.2 * xh), xh):
            for g in list(found):
                o = g["box"]
                if min(b[2], o[2]) > max(b[0], o[0]) and min(b[3], o[3]) > max(b[1], o[1]):
                    if (o[2] - o[0]) * (o[3] - o[1]) > 0.7 * (b[2] - b[0]) * (b[3] - b[1]):
                        break  # the painted block already covers it
                    b = [min(b[0], o[0]), min(b[1], o[1]), max(b[2], o[2]), max(b[3], o[3])]
                    found.remove(g)
            else:
                found.append(dict(kind="initial", box=b))
        nblocks = len(found)
        for i, o in enumerate(objs, 1):
            oy0, oy1, ox0, ox1 = o[0].start, o[0].stop, o[1].start, o[1].stop
            if ox1 < x0 or ox0 > x1 or oy1 < top or oy0 > bot:
                continue
            m = lab[o] == i
            # only the part inside the column matters; the rest is outside every region and safe anyway
            cy0, cx0 = max(0, int(top - xh) - oy0), max(0, int(x0) - ox0)
            sub = m[cy0:max(0, int(bot + xh) - oy0), cx0:max(0, int(x1) - ox0)]
            solid = ndi.binary_opening(sub, iterations=max(1, round(0.11 * xh)))
            body = ndi.binary_opening(sub & ~red[o][cy0:cy0 + sub.shape[0], cx0:cx0 + sub.shape[1]], iterations=max(1, round(0.07 * xh)))
            if body.sum() > 0.5 * xh * xh and body.sum() < 0.8 * solid.sum():  # a blue or gold letter inside red pen-work
                solid = body
            if solid.sum() > 0.10 * xh * xh:
                parts, np_ = ndi.label(ndi.binary_dilation(solid, iterations=max(1, round(0.12 * xh))))
                size = ndi.sum_labels(solid, parts, np.arange(1, np_ + 1))
                sub = solid & np.r_[False, size > 0.25 * size.max()][parts]
            yy, xx = np.nonzero(sub)
            if len(yy) < 0.12 * xh * xh:
                continue
            bx = [ox0 + cx0 + xx.min(), oy0 + cy0 + yy.min(), ox0 + cx0 + xx.max() + 1, oy0 + cy0 + yy.max() + 1]
            w, h = bx[2] - bx[0], bx[3] - bx[1]
            if w < 0.45 * xh:  # a red touch on a capital, or the tip of a border flourish
                continue
            isred = (red[o] & m).sum() > 0.5 * m.sum()
            kind = "rubric" if isred and h < 1.9 * xh else "initial" if h > 1.3 * xh or w > 1.3 * xh else "mark"
            if kind == "mark" and not isred:
                continue
            hit = [b for b in found[:nblocks] if min(bx[2], b["box"][2]) > max(bx[0], b["box"][0]) and min(bx[3], b["box"][3]) > max(bx[1], b["box"][1])]
            if hit:
                m = 0.15 * xh
                if not (isred and h < 1.9 * xh and all(bx[0] - m < b["box"][0] and bx[1] - m < b["box"][1] and b["box"][2] < bx[2] + m and b["box"][3] < bx[3] + m for b in hit)):
                    continue  # already covered by a painted block; what sticks out is pen-work and is kept with it
                for b in hit:  # letters of a red heading that touch were taken for a painted shape: the whole word counts
                    found.remove(b)
                    nblocks -= 1
            found.append(dict(box=bx, kind="rubric" if kind == "mark" else kind))
        # join the words of one rubric line
        found.sort(key=lambda f: (f["kind"], round((f["box"][1] + f["box"][3]) / 2 / pitch), f["box"][0]))
        joined = True
        while joined:  # pieces of one painted initial
            joined = False
            for i, f in enumerate(found):
                for g in found[i + 1:]:
                    a, b = f["box"], g["box"]
                    ox, oy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
                    wide = min(a[2] - a[0], b[2] - b[0])
                    tall = min(a[3] - a[1], b[3] - b[1])
                    if "initial" in (f["kind"], g["kind"]) and (min(ox, oy) > 0 or ox > 0.7 * wide and oy > -0.15 * xh
                                                                or oy > 0.5 * tall and ox > -0.75 * xh):
                        f["box"], f["kind"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])], "initial"
                        found.remove(g)
                        joined = True
                        break
                if joined:
                    break
        merged = []
        for f in found:
            p = merged[-1] if merged else None
            if p and p["kind"] == f["kind"] == "rubric" and abs((p["box"][1] + p["box"][3]) - (f["box"][1] + f["box"][3])) < 0.9 * xh \
                    and f["box"][0] - p["box"][2] < 1.4 * xh:
                p["box"] = [min(p["box"][0], f["box"][0]), min(p["box"][1], f["box"][1]), max(p["box"][2], f["box"][2]), max(p["box"][3], f["box"][3])]
            else:
                merged.append(f)
        # points and hooks in the same red right beside a rubric belong to it
        for f in merged:
            if f["kind"] == "rubric":
                x0_, y0_, x1_, y1_ = f["box"]
                m = int(0.8 * xh)
                win = (slice(max(0, int(y0_ - 0.4 * xh)), int(y1_ + 0.3 * xh)), slice(max(0, x0_ - m), x1_ + m))
                yy, xx = np.nonzero(ndi.binary_opening((red & mark)[win]))
                if len(yy):
                    f["box"] = [min(x0_, win[1].start + int(xx.min())), min(y0_, win[0].start + int(yy.min())),
                                max(x1_, win[1].start + int(xx.max()) + 1), max(y1_, win[0].start + int(yy.max()) + 1)]
        pad = max(2, round(0.09 * xh))
        prot = [dict(kind=f["kind"], box=[f["box"][0] - pad, f["box"][1] - pad, f["box"][2] + pad, f["box"][3] + pad]) for f in merged]
        starts = {0}
        fin, even = [], []

        def beside(bx, y):  # does the box stand in the letter zone of this line
            return min(bx[3], y) - max(bx[1], y - 0.9 * xh) > 0.42 * xh
        for i, l in enumerate(c):
            y = (l[0][1] + l[1][1]) / 2
            a, b = min(l[0][0], left), max(l[1][0], right)
            # walk in from the column edges past anything protected at this height
            for f in sorted(prot, key=lambda f: f["box"][0]):
                bx = f["box"]
                if beside(bx, y):
                    if bx[0] < a + 1.2 * xh and bx[2] > a:
                        a = bx[2] + 0.22 * xh
                        if f["kind"] == "initial" and bx[3] - bx[1] > 1.6 * xh and (i == 0 or c[i - 1][0][1] < bx[1] + 0.45 * xh):
                            starts.add(i)
            for f in sorted(prot, key=lambda f: -f["box"][2]):
                bx = f["box"]
                if beside(bx, y) and bx[2] > b - 1.2 * xh and bx[0] < b and bx[0] > a:
                    b = bx[0] - 0.22 * xh
            a, plain = _first_letter(ink, l, a, xh), a <= left + 0.1 * xh
            if b - a > 2.2 * xh:
                fin.append((i, [[a, float(_at(l, a))], [b, float(_at(l, b))]]))
                if plain:
                    even.append(fin[-1][1])
        # lines that start at the margin start together; one that seems to start earlier has met a leaf of the border
        if even:
            m = float(np.median([l[0][0] for l in even]))
            for l in even:
                if abs(l[0][0] - m) < 0.7 * xh or l[0][0] < m:
                    l[0][0] = m
        # blank ruled lines under the last written one
        blanks = []
        if len(c) >= 3:
            left = float(np.median([l[0][0] for _, l in fin])) if fin else left
            slope = float(np.median([(l[1][1] - l[0][1]) / max(1, l[1][0] - l[0][0]) for l in c]))
            y = c[-1][0][1]
            ruled = _ruling(rgb, left, right, slope)
            while len(blanks) < 14:
                y += pitch
                at = _nearest_rule(ruled, y, 0.22 * pitch)
                box = (slice(int(y - 0.9 * xh), int(y + 0.05 * xh)), slice(int(left), int(right)))
                if at is None or box[0].stop + xh > mark.shape[0]:
                    break
                # real writing or paint here means the line is not blank; show-through is much paler
                dark = drop[box] > 0.55 * np.median(drop[mark & bands])
                if dark.mean() > 0.03 or paint[box].mean() > 0.04:
                    break
                blanks.append([[left, y], [right, y + slope * (right - left)]])
        groups, cur = [], []
        for i, l in fin:
            if i in starts and cur:
                groups.append(cur)
                cur = []
            cur.append((l, "text"))
        cur += [(l, "blank") for l in blanks]
        if cur:
            groups.append(cur)
        for g in groups:
            ly0 = min(l[0][1] for l, _ in g)
            ly1 = max(l[0][1] for l, _ in g)
            lx0 = float(np.min([l[0][0] for l, k in g if k == "text"] or [left]))
            lx1 = max([l[1][0] for l, _ in g] + [right])
            box = [lx0 - (0.14 if _crowded(paint | mark, lx0, ly0, ly1, xh) else 0.6) * xh, ly0 - 1.32 * xh, lx1 + 0.45 * xh, ly1 + 0.52 * xh]
            written = np.zeros_like(ink)
            for l, k in g:
                if k == "text":
                    written |= polygon_mask(ink.shape, [[[0, l[0][1] - 0.95 * xh], [ink.shape[1], l[1][1] - 0.95 * xh], [ink.shape[1], l[1][1] + 0.1 * xh], [0, l[0][1] + 0.1 * xh]]])
            box = _whole_letters(ink & written, box, xh)
            # room for abbreviation strokes over the first line, unless something painted is there
            over = (slice(max(0, int(ly0 - 1.95 * xh)), max(1, int(ly0 - 1.35 * xh))), slice(max(0, box[0]), box[2]))
            if g is groups[0] and paint[over].mean() < 0.01 and mark[over].mean() < 0.05:
                box[1] = max(0, int(ly0 - 1.75 * xh))
            regions.append(dict(polygon=_box(*box),
                                lines=[dict(kind=k, x0=round(l[0][0]), y0=round(l[0][1], 1), x1=round(l[1][0]), y1=round(l[1][1], 1)) for l, k in g]))
        protected += [dict(kind=f["kind"], polygon=_box(*f["box"])) for f in prot]
    if finder == "built-in":
        notes.append("Lines come from the built-in finder. Install the OCR extra for better proposals.")
    return dict(letter_height=round(xh, 1), pitch=round(pitch, 1), regions=regions, protected=protected, notes=notes, finder=finder)
