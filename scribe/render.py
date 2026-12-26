"""Deterministic text renderer: plain font, or authentic glyph crops with a disclosed font fallback.

Every input character ends up in exactly one status, and none is dropped:
  original      drawn from a crop of the same letter
  ligature      drawn from a crop of a fused pair or ligature the scribe wrote
  substitution  drawn from a crop of a different letterform by scribal convention (v->u, j->i, ...)
  fallback      drawn with the licensed font, because the bank has no such glyph
  missing       neither source has it; drawn as an empty box
"""
import hashlib
import json
import random
import unicodedata
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .bank import BANK, EXT, ensure_crops
from .imaging import ROOT

STATUSES = ("original", "ligature", "substitution", "fallback", "missing")
COLORS = {"original": (30, 130, 60), "ligature": (20, 100, 200), "substitution": (200, 130, 0),
          "fallback": (210, 40, 40), "missing": (200, 0, 200)}
LIG_MODERN = ("ffi", "be", "ce", "co", "de", "do", "fe")
LIG_SCRIBAL = LIG_MODERN + ("ſt", "ſſ")
SCRIBAL_SUBST = {"v": "u", "j": "i"}
FONT_SUBST = {"’": "'", "‘": "'", "“": '"', "”": '"', "—": "-", "–": "-"}


def load_bank(which="160v"):
    """which="extended" adds the glyphs cut from other folios. Metrics always come from fol. 160v."""
    ensure_crops()
    b = json.loads(BANK.read_text())
    if which == "extended":
        b["glyphs"] = b["glyphs"] + json.loads(EXT.read_text())["glyphs"]
    elif which != "160v":
        raise ValueError(which)
    forms = {}
    for g in b["glyphs"]:
        if g["quality"] != "R":
            forms.setdefault(g["label"], []).append(g)
    # use joined or mildly degraded crops only when fewer than 3 clean ones exist
    for k, v in forms.items():
        clean = [g for g in v if g["quality"] == "A"]
        forms[k] = clean if len(clean) >= 3 else v
    b["forms"] = forms
    return b


@lru_cache(maxsize=None)
def crop(path):
    return Image.open(BANK.parent / path).convert("RGBA")


@lru_cache(maxsize=None)
def ink_tone(path):
    """Median luminance of the solid ink in a crop."""
    a = np.asarray(crop(path), float)
    return float(np.median((a[..., :3] @ [0.30, 0.40, 0.30])[a[..., 3] > 240]))


@lru_cache(maxsize=None)
def font_setup(x_height):
    """Fallback font at the size where its minim 'i' is as tall as the scribe's minims (4x supersampled)."""
    p = ROOT / "assets" / "Missaali-Regular.otf"
    probe = ImageFont.truetype(str(p), 1000, layout_engine=ImageFont.Layout.BASIC)
    l, t, r, b = probe.getbbox("n", anchor="ls")
    size = 4 * 1000 * x_height / (b - t)
    f = ImageFont.truetype(str(p), round(size), layout_engine=ImageFont.Layout.BASIC)
    # The font maps some characters it does not support (0, parentheses, ...) to a copy of its placeholder box.
    placeholder = bytes(f.getmask("\U0010ffff"))
    from fontTools.ttLib import TTFont
    ok = {c for c in TTFont(str(p)).getBestCmap() if c > 32 and bytes(f.getmask(chr(c))) != placeholder}
    return f, frozenset(ok)


def font_glyph(ch, bank):
    f, _ = font_setup(bank["metrics"]["x_height"])
    l, t, r, b = f.getbbox(ch, anchor="ls")
    adv = f.getlength(ch) / 4
    if r <= l or b <= t:
        return None, adv, 0, 0
    l4, t4 = l // 4 * 4 - 4, t // 4 * 4 - 4
    m = Image.new("L", (-(-(r - l4) // 4) * 4 + 4, -(-(b - t4) // 4) * 4 + 4), 0)
    ImageDraw.Draw(m).text((-l4, -t4), ch, font=f, fill=255, anchor="ls")
    m = m.resize((m.width // 4, m.height // 4), Image.BOX)
    im = Image.new("RGBA", m.size, tuple(bank["metrics"]["ink_rgb"]) + (0,))
    im.putalpha(m)
    return im, adv, l4 / 4, -t4 / 4


def missing_box(bank):
    h = round(bank["metrics"]["x_height"])
    im = Image.new("RGBA", (h // 2 + 2, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle([1, 0, h // 2, h - 1], outline=tuple(bank["metrics"]["ink_rgb"]) + (255,))
    return im, h / 2 + 4, 1, h


def plan(word, forms, orthography):
    """Split one word into (characters, label or None, status, why). Label None means the font draws it."""
    scribal = orthography == "scribal"
    ligs = [l for l in (LIG_SCRIBAL if scribal else LIG_MODERN) if l in forms]
    letters = [i for i, c in enumerate(word) if c.isalpha()]
    last = letters[-1] if letters else -1
    out, i = [], 0
    text = list(word)
    if scribal:
        text = ["ſ" if c == "s" and i != last else c for i, c in enumerate(text)]
    while i < len(word):
        hit = next((l for l in ligs if "".join(text[i:i + len(l)]) == l), None)
        if hit:
            out.append((word[i:i + len(hit)], hit, "ligature", "fused form written by the scribe"))
            i += len(hit)
            continue
        c, src = text[i], word[i]
        prev = word[i - 1] if i else ""
        label, status, why = c, "original", ""
        if c == "&":
            label, status, why = "⁊", "substitution", "Tironian et for ampersand"
        elif scribal and c in SCRIBAL_SUBST and c not in forms:
            label, status, why = SCRIBAL_SUBST[c], "substitution", f"{c} written as {SCRIBAL_SUBST[c]}"
        elif scribal and c == "w" and "w" not in forms:
            out += [(src, "u", "substitution", "w written as uu"), ("", "u", "substitution", "second half of w")]
            i += 1
            continue
        elif c == "r" and i == last and "r.fin" in forms and scribal:
            label = "r|r.fin"
        elif c == "r" and scribal and prev and prev in "opbd":
            label, why = "ꝛ", "round r after a bowed letter"
        elif c == "t" and i == last and "t.fin" in forms:
            label, why = "t.fin", "word-final form"
        elif c == "a":
            label = "a|a.hair"
        elif c == "ſ":
            why = "long s, not word-final"
        if not any(k in forms for k in label.split("|")):
            label, status, why = None, "fallback", "not in the glyph bank"
        out.append((src, label, status, why))
        i += 1
    return out


def _rng(seed, *key):
    return random.Random(int(hashlib.sha256(repr((seed,) + key).encode()).hexdigest()[:16], 16))


def _profile(im, bl, xh):
    """Left and right ink edges per row, indexed by row relative to the baseline; one set for the minim zone."""
    a = np.asarray(im)[..., 3] > 127
    y = np.where(a.any(1))[0]
    left, right = a.argmax(1)[y], a.shape[1] - a[:, ::-1].argmax(1)[y]
    rel = y - round(bl)
    return {int(r): (int(l), int(e)) for r, l, e in zip(rel, left, right)}, xh


def ink_gap(p, q, xh, minims_only):
    """Smallest horizontal white gap between two placed glyphs, over shared rows. None if they share none."""
    A, B = _profile(p[0], p[3], xh)[0], _profile(q[0], q[3], xh)[0]
    rows = [r for r in A.keys() & B.keys() if not minims_only or -xh <= r < 0]
    return min((B[r][0] - A[r][1] for r in rows), default=None)


def fit_spacing(got, xh, lo=-1.0, hi=1.0):
    """Shift each glyph so its gap to the previous one stays inside [lo, hi] px, the bulk of what the page shows.

    hi applies in the minim zone; lo applies over the full height, so hooks and ascenders do not collide.
    Returns the advance to use for every glyph.
    """
    adv = [g[1] for g in got]
    for k in range(1, len(got)):
        p, q = got[k - 1], got[k]
        if not (q[4]["char"] or "u")[0].isalpha() or not (p[4]["char"] or "u")[-1].isalpha():
            continue
        shift = adv[k - 1] + q[2] - p[2]
        zone, full = ink_gap(p, q, xh, True), ink_gap(p, q, xh, False)
        if zone is not None and zone + shift > hi:
            adv[k - 1] -= zone + shift - hi
            shift -= zone + shift - hi
        if full is not None and full + shift < lo:
            adv[k - 1] += lo - full - shift
    return adv


def _split_point(got, room):
    """Index of the first glyph that moves to the next line, keeping two letters on each side; None if nothing fits."""
    best, w = None, 0.0
    letters = [sum(c.isalpha() for c in g[4]["char"]) for g in got]
    for k, g in enumerate(got[:-1], 1):
        w += g[1]
        if w <= room and sum(letters[:k]) >= 2 and sum(letters[k:]) >= 2:
            best = k
    return best


def layout(text, method="authentic", seed=0, width=600, orthography="modern", breaks="word", gap=None, spacing="fitted",
           tone="coherent", bank="160v"):
    """Place glyphs. Returns (items, canvas size, bank).

    spacing="advance" uses the cut-to-cut widths as labelled; "fitted" also evens out the gaps (fit_spacing).
    tone="coherent" prefers variants whose ink is close to the letters just written; "random" ignores it.
    breaks="scribal" also breaks inside words without a hyphen, as fol. 160v does (ali|menta, be|ato).
    """
    if method not in ("authentic", "font"):
        raise ValueError(method)
    bank = load_bank(bank)
    M, forms = bank["metrics"], bank["forms"]
    _, cmap = font_setup(M["x_height"])
    text = unicodedata.normalize("NFC", text)
    rng, last_used = _rng(seed, "glyphs"), {}
    level = [None]  # running ink tone of the letters already placed
    pitch, margin = M["line_pitch"], 24
    space = M["word_gap_median"] if gap is None else gap  # the scribe's gap for both methods: the font's own space (about 28 px) is meant for justified setting
    items, line, pos = [], 0, 0

    def fetch(src, label, status, why):
        rec = dict(char=src, status=status, reason=why)
        if label:
            pool = [g for k in label.split("|") for g in forms.get(k, [])]
            fresh = [g for g in pool if g["id"] != last_used.get(label)] or pool
            if tone == "coherent" and level[0] is not None:
                fresh = sorted(fresh, key=lambda g: (abs(ink_tone(g["crop"]) - level[0]), g["id"]))[:max(2, len(fresh) // 3)]
            g = rng.choice(fresh)
            t = ink_tone(g["crop"])
            level[0] = t if level[0] is None else 0.7 * level[0] + 0.3 * t
            last_used[label] = g["id"]
            rec.update(glyph=g["id"], source_folio=g["folio"])
            return crop(g["crop"]), g["advance"], g["lsb"], g["baseline"], rec
        c = src
        if ord(c) not in cmap and c in FONT_SUBST:
            c = FONT_SUBST[c]
            rec["reason"] = (why + "; " if why else "") + f"font lacks {src}, drew {c}"
        if ord(c) not in cmap:
            rec.update(status="missing", reason="in neither the bank nor the font")
            return (*missing_box(bank), rec)
        rec["font"] = "Missaali"
        if c.isdigit():
            rec["reason"] += "; the font draws digits as roman numerals"
        im, adv, lsb, bl = font_glyph(c, bank)
        return im, adv, lsb, bl, rec

    for para in text.split("\n"):
        x = 0.0
        for word in para.split():
            units = plan(word, forms, orthography) if method == "authentic" else \
                [(c, None, "fallback", "") for c in word]
            got = [fetch(*u) for u in units]
            if spacing == "fitted" and method == "authentic":
                got = [(g[0], a, *g[2:]) for g, a in zip(got, fit_spacing(got, int(M["x_height"])))]
            w = sum(g[1] for g in got)
            split = None
            if x and x + w > width:
                if breaks == "scribal":
                    split = _split_point(got, width - x)
                if split is None:
                    line, x = line + 1, 0.0
            for k, (im, adv, lsb, bl, rec) in enumerate(got):
                if k == split:
                    line, x = line + 1, 0.0
                rec.update(line=line, word_start=k == split, x=round(x, 2), advance=round(adv, 2))
                items.append(dict(im=im, x=margin + x + lsb, base=margin + 46 + line * pitch, bl=bl, adv=adv, rec=rec))
                x += adv
            if got:
                items[-len(got)]["rec"]["word_start"] = True
            x += space
        line += 1
    H = round(margin * 2 + 46 + (line - 1) * pitch + 28)
    return items, (width + 2 * margin, H), bank


def paint(items, size, bank, background="parchment"):
    base = Image.new("RGBA", size, tuple(bank["metrics"]["parchment_rgb"]) + (255,) if background == "parchment"
                     else (0, 0, 0, 0))
    for it in items:
        if it["im"] is None:
            continue
        x, y = round(it["x"]), round(it["base"] - it["bl"])
        it["box"] = [x, y, x + it["im"].width, y + it["im"].height]
        base.alpha_composite(it["im"], (max(x, 0), max(y, 0)))
    return base


def overlay(img, items, zoom=2):
    """Disclosure view: every glyph boxed in the colour of its status."""
    im = img.convert("RGB").resize((img.width * zoom, img.height * zoom), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(13)
    for it in items:
        if "box" in it:
            d.rectangle([v * zoom for v in it["box"]], outline=COLORS[it["rec"]["status"]], width=2)
    x = 8
    for s in STATUSES:
        d.rectangle([x, 6, x + 12, 18], fill=COLORS[s])
        d.text((x + 16, 4), s, fill=(0, 0, 0), font=f)
        x += 30 + round(f.getlength(s)) + 12
    return im


def coverage(items, text):
    """Counts over the non-space characters of the input. A ligature counts all its letters."""
    n = {s: 0 for s in STATUSES}
    for it in items:
        n[it["rec"]["status"]] += len(it["rec"]["char"])
    total = sum(n.values())
    expect = sum(not c.isspace() for c in unicodedata.normalize("NFC", text))
    if total != expect:
        raise AssertionError(f"{expect} characters in, {total} accounted for")
    un = {}
    for it in items:
        if it["rec"]["status"] in ("fallback", "missing", "substitution"):
            if it["rec"]["char"]:  # the second half of a w written uu carries no character of its own
                d = un.setdefault(it["rec"]["status"], {})
                d[it["rec"]["char"]] = d.get(it["rec"]["char"], 0) + 1
    types = {c for c in text if not c.isspace()}
    by_char = {}
    for it in items:
        for c in it["rec"]["char"]:
            by_char.setdefault(c, set()).add(it["rec"]["status"])
    strict = {c for c, s in by_char.items() if s <= {"original", "ligature"}}
    folio = {}
    for it in items:
        if "source_folio" in it["rec"]:
            f = it["rec"]["source_folio"]
            folio[f] = folio.get(f, 0) + len(it["rec"]["char"])
    return dict(characters=total, by_status=n, by_source_folio=folio,
                fraction_original=round((n["original"] + n["ligature"]) / total, 4),
                fraction_original_or_substitution=round((n["original"] + n["ligature"] + n["substitution"]) / total, 4),
                character_types=len(types), character_types_original=len(strict),
                character_type_coverage=round(len(strict) / len(types), 4), not_original=un)


def render(text, method="authentic", seed=0, width=600, orthography="modern", background="parchment", breaks="word",
           spacing="fitted", tone="coherent", bank="160v"):
    which = bank
    items, size, bank = layout(text, method, seed, width, orthography, breaks, spacing=spacing, tone=tone, bank=which)
    img = paint(items, size, bank, background)
    rep = dict(text=text, method=method, seed=seed, width=width, breaks=breaks, spacing=spacing if method == "authentic" else "font",
               tone=tone if method == "authentic" else None, orthography=orthography if method == "authentic" else None,
               bank=which, bank_source=bank["source"], coverage=coverage(items, text),
               glyphs=[dict(it["rec"], box=it.get("box")) for it in items])
    return img, items, rep
