"""Set English in the manuscript hand on given baselines, inside a mask of permitted pixels."""
import random
import re
import unicodedata
from functools import lru_cache

import numpy as np
from PIL import Image

from scribe import render as R
from scribe import spacing as SP

W = np.array([0.30, 0.40, 0.30])
XH = 34            # minim height of the glyph bank, px
ASC, DESC = 45, 20  # room above and below the baseline, bank px
GAP, GAP_MIN, GAP_MAX = 7.0, 5.6, 12.0  # word gap: median on fol. 160v, and how far a line may squeeze or stretch it
GAP_GIVE = 2.2      # a gap this many px off costs as much as a word at its narrowest or widest
DRAWS = 32          # how often each word is drawn; the scribe's letters vary in width, so the drawings do too
EXTRA_ROW = 8.0     # price of going on to a ruled line the scribe left blank
SIZE_PRICE = 30.0   # price of smaller letters: 1% of size weighs as much as 0.3 of a line's cost
RESIDUAL = 0.45    # share of a letter's own ink tone that is kept; matches the variation between neighbours on fol. 160v
SMALLEST = 0.6
# Characters English needs and the scribe did not write as such. All are drawn with the scribe's own strokes, never recut or redrawn.
STAND_IN = {"U": ("V", "the scribe writes U and V with one letter"), "X": ("x", "no usable capital found; the small letter is used"),
            "Y": ("y", "the scribe writes this capital like the small letter")}
BORROWED = {",": "an abbreviation hook by the scribe, set on the line", "'": "an abbreviation hook by the scribe, set high",
            "-": "an abbreviation stroke by the scribe, set lower"}
BUILT = {";": ((".", 0, 17), (",", 0, 0)), "!": (("i", 0, 13), (".", 2, 0)), '"': (("'", 0, 0), ("'", 11, 0))}  # (form, right, up) in px
AMBIGUOUS = {"b_02", "l_01", "l_02",  # short ascenders: b reads as v, l as i. Clearer examples exist on other folios.
             "c_o_03"}  # carries a piece of the margin rule


@lru_cache(maxsize=2)
def bank(which="extended"):
    b = R.load_bank(which)
    for k, v in b["forms"].items():
        clear = [g for g in v if g["id"] not in AMBIGUOUS]
        b["forms"][k] = clear or v
    G = [g for v in b["forms"].values() for g in v]
    rsb, lsb = {}, {}
    for g in G:
        rsb.setdefault(g["label"], []).append(g["advance"] - g["lsb"] - (g["bbox"][2] - g["bbox"][0]))
        lsb.setdefault(g["label"], []).append(g["lsb"])
    b["rsb"] = {k: float(np.mean(v)) for k, v in rsb.items()}
    b["lsb"] = {k: float(np.mean(v)) for k, v in lsb.items()}
    return b


def _is_red(rgb):
    return (rgb[..., 0] - rgb[..., 1] > 45) & (rgb[..., 0] > 95)


def _tone(a, target, red_caps):
    """Pull a crop's brown ink toward the common tone. Red dabs keep their colour, or turn brown if not wanted."""
    rgb, al = a[..., :3], a[..., 3]
    red = _is_red(rgb)
    solid = (al > 235) & ~red
    if solid.sum() < 12:
        solid = (al > 160) & ~red
    if solid.any():
        m = np.median(rgb[solid], 0)
        gain = np.clip((target + RESIDUAL * (m - target)) / np.maximum(m, 1), 0.55, 1.8)
        rgb = np.where(red[..., None], rgb, rgb * gain)
    if not red_caps and red.any():
        lum = (rgb @ W)[..., None]
        ref = np.median((a[..., :3] @ W)[red])
        rgb = np.where(red[..., None], target * np.clip(lum / ref, 0.8, 1.2), rgb)
    return np.dstack([np.clip(rgb, 0, 255), al])


@lru_cache(maxsize=4096)
def _original(path, red_caps):
    b = bank()
    a = np.asarray(R.crop(path), float)
    return Image.fromarray(_tone(a, np.array(b["metrics"]["ink_rgb"], float), red_caps).round().astype(np.uint8), "RGBA")


@lru_cache(maxsize=1024)
def _fallback(ch):
    """Font glyph with the grain and soft edge of photographed ink, so it sits on the page. Still reported as fallback."""
    from scipy import ndimage as ndi
    im, adv, lsb, bl = R.font_glyph(ch, bank())
    if im is None:
        return None, adv, lsb, bl
    a = np.asarray(im, float)
    a = np.pad(a, ((2, 2), (2, 2), (0, 0)))
    rng = np.random.default_rng(ord(ch))
    n = ndi.gaussian_filter(rng.normal(size=a.shape[:2]), 0.8) * 16 + ndi.gaussian_filter(rng.normal(size=a.shape[:2]), 3) * 40
    rgb = np.array(bank()["metrics"]["ink_rgb"], float) + n[..., None]
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(ndi.gaussian_filter(a[..., 3], 0.7), 0, 255)])
    return Image.fromarray(out.round().astype(np.uint8), "RGBA"), adv, lsb - 2, bl + 2


def _built(c, src, rng):
    """A mark put together from whole strokes of the scribe, such as a semicolon from a full stop over a comma."""
    b = bank()
    parts = []
    for form, right, up in BUILT[c]:
        g = rng.choice(b["forms"][form])
        im = _original(g["crop"], False)
        parts.append((im, right, round(up + g["baseline"]), g))
    top = max(y for _, _, y, _ in parts)
    w, h = max(x + im.width for im, x, _, _ in parts), max(top - y + im.height for im, _, y, _ in parts)
    can = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for im, x, y, _ in parts:
        can.alpha_composite(im, (x, top - y))
    rec = dict(char=src, status="substitution", reason="put together from strokes by the scribe", glyph="+".join(g["id"] for *_, g in parts), folio=parts[0][3]["folio"])
    return dict(im=can, bl=top, lsb=1.0, rsb=1.0, bar=False, rec=rec)


def _glyph(src, label, status, why, rng, last, red_caps, orthography):
    b = bank()
    rec = dict(char=src, status=status, reason=why)
    if not label:
        c = src if src in b["forms"] or src in STAND_IN or src in BUILT else R.FONT_SUBST.get(src, src)  # curly quotes, dashes
        if c in BUILT:
            return _built(c, src, rng)
        if c in STAND_IN:
            label, why = STAND_IN[c]
            rec.update(status="substitution", reason=why)
        elif c in b["forms"]:
            label = c
    if label in BORROWED:
        rec.update(status="substitution", reason=BORROWED[label])
    if label:
        pool = [g for k in label.split("|") for g in b["forms"].get(k, [])]
        fresh = [g for g in pool if g["id"] not in last.get(label, ())] or pool
        g = rng.choice(fresh)
        last[label] = (last.get(label, ()) + (g["id"],))[-2:]
        rec.update(glyph=g["id"], folio=g["folio"])
        return dict(im=_original(g["crop"], red_caps and "red ink" not in g["note"]), bl=g["baseline"], lsb=b["lsb"][g["label"]], rsb=b["rsb"][g["label"]],
                    bar=SP.has_bar(g), rec=rec)
    _, cmap = R.font_setup(b["metrics"]["x_height"])
    c = src
    if ord(c) not in cmap and c in R.FONT_SUBST:
        c = R.FONT_SUBST[c]
        rec["reason"] = f"font lacks {src}, drew {c}"
    if ord(c) not in cmap:
        im, adv, _, bl = R.missing_box(b)
        rec.update(status="missing", reason="in neither the manuscript glyphs nor the font")
        return dict(im=im, bl=bl, lsb=1.5, rsb=1.5, bar=False, rec=rec)
    im, adv, lsb, bl = _fallback(c)
    if c.isdigit():
        rec["reason"] = "the font draws digits as roman numerals"
    return dict(im=im, bl=bl, lsb=lsb, rsb=adv - lsb - im.width, bar=False, rec=rec)


def _touching(p, q):
    """Distance from p to q when one of them is punctuation: 3 px clear of the ink at that height."""
    a, b = np.asarray(p["im"])[..., 3] > 127, np.asarray(q["im"])[..., 3] > 127
    ya, yb = np.nonzero(a.any(1))[0] - round(p["bl"]), np.nonzero(b.any(1))[0] - round(q["bl"])
    near = [y for y in ya if yb.min() - 5 <= y <= yb.max() + 5] or list(ya)
    right = max(np.nonzero(a[y + round(p["bl"])])[0][-1] + 1 for y in near)
    near_q = [y for y in yb if ya.min() - 5 <= y <= ya.max() + 5] or list(yb)
    left = min(np.nonzero(b[y + round(q["bl"])])[0][0] for y in near_q)
    return right + 3 - left


_pairs = {}


def _advance(p, q):
    key = tuple((g["rec"].get("glyph"), g["rec"]["char"], g["rec"]["status"]) for g in (p, q))
    if key not in _pairs:
        _pairs[key] = _distance(p, q)
    return _pairs[key]


def _distance(p, q):
    if not (p["rec"]["char"] or "u")[-1].isalpha() or not (q["rec"]["char"] or "u")[0].isalpha():
        return _touching(p, q)
    raw = p["im"].width + p["rsb"] + q["lsb"]
    A, B = (p["im"], p["bl"]), (q["im"], q["bl"])
    dx = 0.75 * raw + 0.25 * SP.place(A, B, XH, bar=p["bar"])
    t = SP.tightest(A, B, dx, XH)
    if t is not None:
        dx += max(-1 - t, 0) - max(t - (0.5 if p["bar"] else 3), 0)
    whole = R.ink_gap((A[0], 0, 0, A[1]), (B[0], 0, 0, B[1]), XH, False)
    if whole is not None:
        dx += max(-1.5 - whole - dx, 0)
    return dx


def _word(text, index, seed, orthography, red_caps, last):
    rng = random.Random(f"{seed}/{index}/{text}")
    gs = [_glyph(*u, rng, last, red_caps, orthography) for u in R.plan(text, bank()["forms"], orthography)]
    x = 0.0
    for k, g in enumerate(gs):
        if k:
            x += _advance(gs[k - 1], g)
        g["x"] = x
    ink = [(np.nonzero((np.asarray(g["im"])[..., 3] > 100).any(0))[0], g["x"]) for g in gs]
    lo, hi = min(i[0] + x for i, x in ink), max(i[-1] + 1 + x for i, x in ink)
    for g in gs:
        g["x"] -= lo
    return dict(text=text, glyphs=gs, width=float(hi - lo))


@lru_cache(maxsize=4096)
def _draws(text, nth, seed, orthography, red_caps):
    """The same word drawn many times with different letter crops, one drawing per whole pixel of width, narrow to wide."""
    d = {}
    for i in range(DRAWS):
        w = _word(text, nth, f"{seed}.{i}", orthography, red_caps, {})
        d.setdefault(round(w["width"]), w)
    return tuple(d[k] for k in sorted(d))


def words(text, seed=0, orthography="modern", red_caps=True):
    """Tokens in order: word dicts, and None for a line break the user typed.

    A word dict holds its drawings and their narrowest, usual and widest width. "glyphs" and "width" are those of the usual one.
    """
    out, seen = [], {}
    for para in re.split(r"\r?\n", unicodedata.normalize("NFC", text).strip()):
        for w in para.split():
            n = seen[w] = seen.get(w, 0) + 1  # a repeated word gets drawings of its own
            ds = _draws(w, n, seed, orthography, red_caps)
            usual = ds[len(ds) // 2]
            out.append(dict(text=w, draws=ds, lo=ds[0]["width"], hi=ds[-1]["width"], width=usual["width"], glyphs=usual["glyphs"]))
        out.append(None)
    return out[:-1]


def _span(w):
    return max(2.0, w["hi"] - w["lo"])


def _slack(n, usual, hi, slot):
    """Room a line has beyond its usual width, and the most that wider letters and gaps can take up."""
    return slot - usual - GAP * n, hi - usual + (GAP_MAX - GAP) * n


def _cost(n, lo, usual, hi, give, slot, last):
    """How unnatural a line of n + 1 words looks: 0 at usual letter widths and word gaps, growing as both must stretch or shrink
    to reach the margin. None if it cannot fit. give = how readily the words change width, sum of their spans squared."""
    if lo + GAP_MIN * n > slot:
        return None
    slack, most = _slack(n, usual, hi, slot)
    if last and slack >= 0:
        return 0.0
    give += (GAP_GIVE * n) ** 2
    if slack <= most:
        return slack * slack / give
    return most * most / give + 1 + ((slack - most) / 12) ** 1.5  # ends short of the margin


def flow(tokens, widths, scale, written=None):
    """Break words into lines so the whole block looks even. Returns (lines, words left over, cost).

    Words are never split. Breaks the user typed are kept. If not everything fits, lines are filled from the top.
    written: how many of the slots carried text on the page; the ones after them are used only if that pays off.
    """
    slots = [w / scale for w in widths]
    written = len(slots) if written is None else written
    paras, cur = [], []
    for t in tokens:
        if t is None:
            paras.append(cur)
            cur = []
        else:
            cur.append(t)
    paras.append(cur)
    # best[k] = (cost, lines) after placing all earlier paragraphs in the first k slots
    best = {0: (0.0, [])}
    for words_ in paras:
        sums = [(0.0, 0.0, 0.0, 0.0)]
        for w in words_:
            a = sums[-1]
            sums.append((a[0] + w["lo"], a[1] + w["width"], a[2] + w["hi"], a[3] + _span(w) ** 2))
        nxt = {}
        for k0, (c0, l0) in best.items():
            if not words_:
                if k0 < len(slots) and (k0 + 1 not in nxt or c0 < nxt[k0 + 1][0]):
                    nxt[k0 + 1] = (c0, l0 + [[]])
                continue
            state = {0: (c0, l0)}
            k = k0
            while state and k < len(slots):
                step = {}
                more = EXTRA_ROW if k >= written else 0.0
                for i, (c, ls) in state.items():
                    a = sums[i]
                    for j in range(i + 1, len(words_) + 1):
                        z = sums[j]
                        v = _cost(j - i - 1, z[0] - a[0], z[1] - a[1], z[2] - a[2], z[3] - a[3], slots[k], j == len(words_))
                        if v is None:
                            break
                        v += c + more
                        if j not in step or v < step[j][0]:
                            step[j] = (v, ls + [words_[i:j]])
                    # a slot too narrow for the next word is left empty
                    if words_[i]["lo"] > slots[k] and (i not in step or c + 0.3 < step[i][0]):
                        step[i] = (c + 0.3, ls + [[]])
                k += 1
                done = step.pop(len(words_), None)
                if done and (k not in nxt or done[0] < nxt[k][0]):
                    nxt[k] = done
                state = step
        best = nxt
        if not best:
            break
    if best:
        cost, lines = min(best.values(), key=lambda v: v[0])
        return lines, [], cost
    # does not fit: fill greedily and hand back the rest
    lines, rest = [], [t for w in paras for t in w + [None]][:-1]
    for slot in slots:
        line = []
        while rest and rest[0] is not None:
            if sum(w["lo"] for w in line) + GAP_MIN * len(line) + rest[0]["lo"] > slot:
                break
            line.append(rest.pop(0))
        if rest and rest[0] is None:
            rest.pop(0)
        lines.append(line)
    return lines, [w for w in rest if w], float("inf")


def best_scale(blocks, page_scale, largest=1.0, smallest=SMALLEST):
    """One letter size for several (tokens, widths, written lines) blocks, relative to the original hand.

    Weighs size against evenness: the largest letters win unless they force cramped or ragged lines or extra rows.
    """
    return (rate(blocks, page_scale, largest, smallest) or (None, None))[1]


def rate(blocks, page_scale, largest=1.0, smallest=SMALLEST):
    """(price, size) of the best setting, lower is better. None if the text does not fit even at the smallest size."""
    best = None
    for d in range(round((largest - smallest) * 100) + 1):
        s = round(largest - d / 100, 2)
        price = SIZE_PRICE * (largest - s)
        if best and price >= best[0]:
            break  # smaller letters can only cost more
        total = price
        for tokens, widths, written in blocks:
            lines, left, c = flow(tokens, widths, s * page_scale, written)
            if left:
                total = None
                break
            total += c / max(1, len(lines))
        if total is not None and (best is None or total < best[0]):
            best = (total, s)
    return best


def compose(line, room, last=False, align="justify"):
    """Choose one drawing for every word of a line, and the word gap. Returns (drawings, gap, px short of the margin).

    Looks through all combinations by total width, so that usual drawings and the scribe's usual gap win when they reach the margin.
    """
    n = len(line) - 1
    usual, hi = sum(w["width"] for w in line), sum(w["hi"] for w in line)
    slack, most = _slack(n, usual, hi, room)
    if slack >= 0 and (align != "justify" or last and slack > 0.7 * most):
        return [w["draws"][len(w["draws"]) // 2] for w in line], GAP, slack
    paths = {0: (0.0, 0.0, ())}
    for w in line:
        nxt = {}
        for d in w["draws"]:
            charge = ((d["width"] - w["width"]) / _span(w)) ** 2
            for cost, used, path in paths.values():
                u, c = used + d["width"], cost + charge
                if round(u) not in nxt or c < nxt[round(u)][0]:
                    nxt[round(u)] = (c, u, path + (d,))
        paths = nxt
    best = None
    for cost, used, path in paths.values():
        gap = min(max((room - used) / n, GAP_MIN), GAP_MAX) if n else GAP
        short = room - used - gap * n
        c = cost + ((gap - GAP) / GAP_GIVE) ** 2 + short * short * (100 if short < 0 else 1)
        if best is None or c < best[0]:
            best = (c, path, gap, short)
    return list(best[1]), best[2], best[3]


def budget(widths, page_scale, scale=1.0, sample=19.6):
    """Rough number of characters, spaces included, that fit at a letter size."""
    return int(0.95 * sum(widths) / (sample * scale * page_scale))


def _tile(word, k):
    """One word drawn at bank size, then resampled by k. Returns (RGBA array, x offset, y offset, letter boxes) relative to pen and baseline."""
    pad = 24
    w, up, down = int(np.ceil(word["width"])) + 2 * pad, 60 + pad, 40 + pad
    can, boxes = Image.new("RGBA", (w + 8, up + down), (0, 0, 0, 0)), []
    for g in word["glyphs"]:
        if g["im"] is not None:
            x, y = round(g["x"]) + pad, round(up - g["bl"])
            can.alpha_composite(g["im"], (max(0, x), max(0, y)))
            boxes.append((g["rec"], [(x - pad) * k, (y - up) * k, (x - pad + g["im"].width) * k, (y - up + g["im"].height) * k]))
    x0, x1 = int(np.floor(-pad * k)) + 1, int(np.ceil((can.width - pad) * k)) - 1
    y0, y1 = int(np.floor(-up * k)) + 1, int(np.ceil(down * k)) - 1
    t = can.resize((x1 - x0, y1 - y0), Image.BICUBIC if k > 1 else Image.HAMMING,
                   box=(pad + x0 / k, up + y0 / k, pad + x1 / k, up + y1 / k))
    a = np.asarray(t, float)
    a = np.where(a[..., 3:] < 6, 0, a)
    return a, x0, y0, boxes


def _lost(allowed, a, x, y):
    """Ink pixels of a tile that would fall on forbidden ground."""
    h, w = allowed.shape
    ys, xs = np.nonzero(a[..., 3] > 60)
    ys, xs = ys + y, xs + x
    ok = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
    return int((~ok).sum() + (~allowed[ys[ok], xs[ok]]).sum())


def draw(page, allowed, tokens, slots, page_scale, scale, ink_rgb, align="justify", written=None):
    """Paint the words on a float page array in place.

    slots: dicts with x0, x1, y0, y1 = baseline from left to right end. ink_rgb: ink colour of the page being edited.
    Returns a report with one record per drawn character, lines of text, words that did not fit, clipped pixels, and for each
    line its word gap and how far from the margin it ends, in px of the glyph bank.
    """
    k = scale * page_scale
    lines, left, _ = flow(tokens, [s["x1"] - s["x0"] for s in slots], k, written)
    ref = np.array(bank()["metrics"]["parchment_rgb"], float)
    own = np.array(bank()["metrics"]["ink_rgb"], float) / ref
    ends = {id(w) for w, nxt in zip(tokens, list(tokens[1:]) + [None]) if w and nxt is None}  # words that close a paragraph
    chars, texts, clipped, fit = [], [], [], []
    H, WW = allowed.shape
    for n, (line, slot) in enumerate(zip(lines, slots)):
        texts.append(" ".join(w["text"] for w in line))
        if not line:
            continue
        room = (slot["x1"] - slot["x0"]) / k
        last = id(line[-1]) in ends
        slope = (slot["y1"] - slot["y0"]) / max(1, slot["x1"] - slot["x0"])
        best = None
        for inset in (0, 3, 6, 10):  # end a little earlier if the line would touch something protected
            drawn, gap, short = compose(line, room - inset, last, align)
            x = slot["x0"] + (max(0, short) * k / 2 if align == "center" else 0)
            placed = []
            for w in drawn:
                placed.append((w, *_tile(w, k), round(x), slot["y0"] + slope * (x + w["width"] * k / 2 - slot["x0"])))
                x += (w["width"] + gap) * k
            # move the whole line a little if that keeps tails and hooks clear of protected areas
            nudge, cut = min(((d, sum(_lost(allowed, a, px + dx, round(by + d * k) + dy) for _, a, dx, dy, _, px, by in placed)) for d in (0, -1, 1, -2, 2, -3, -4, -5)),
                             key=lambda v: v[1] + abs(v[0]) * 1.5)
            if best is None or cut + 3 * k * k < best[0]:
                best = (cut, placed, nudge, gap, short + inset)
            if cut <= 3 * k * k:
                break
        _, placed, nudge, gap, short = best
        fit.append(dict(line=n, last=last, gap=round(float(gap), 2), short=round(float(short), 1)))
        for w, a, dx, dy, boxes, px, by in placed:
            by += nudge * k
            y0, x0 = round(by) + dy, px + dx
            ty, tx = slice(max(0, -y0), max(0, min(a.shape[0], H - y0))), slice(max(0, -x0), max(0, min(a.shape[1], WW - x0)))
            t = a[ty, tx]
            py, pxs = slice(y0 + ty.start, y0 + ty.start + t.shape[0]), slice(x0 + tx.start, x0 + tx.start + t.shape[1])
            ok = allowed[py, pxs]
            lost = int(((t[..., 3] > 60) & ~ok).sum())
            if lost > 3 * k * k:
                ys, xs = np.nonzero((t[..., 3] > 60) & ~ok)
                clipped.append(dict(word=w["text"], line=n, pixels=lost, box=[int(pxs.start + xs.min()), int(py.start + ys.min()),
                                                                             int(pxs.start + xs.max()) + 1, int(py.start + ys.max()) + 1]))
            reg = page[py, pxs]
            al = (t[..., 3:] / 255) * ok[..., None]
            # ink acts as a filter on this page's parchment; gain moves its colour to this page's ink
            local = np.maximum(np.median(reg.reshape(-1, 3), 0), 1)
            gain = (ink_rgb / local) / own
            ratio = t[..., :3] / ref
            red = _is_red(t[..., :3])[..., None]
            ratio = np.where(red, ratio, ratio * gain)
            page[py, pxs] = reg * (1 - al + al * np.clip(ratio, 0, 1.05))
            for rec, bx in boxes:
                chars.append(dict(rec, line=n, box=[round(px + bx[0]), round(by + bx[1]), round(px + bx[2]), round(by + bx[3])]))
    return dict(lines=texts, overflow=" ".join(w["text"] for w in left), characters=chars, clipped=clipped, fit=fit)
