"""Fixed evaluation: example renders, coverage, spacing failures, comparison sheet and page mockup."""
import json
import statistics
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import render as R
from .bank import CROPS
from .imaging import ROOT, load_input, sha256

TEXTS = json.loads((ROOT / "inputs" / "texts.json").read_text())
SEED = 7
# name: (method, letter choice, spacing, bank)
METHODS = {"font": ("font", "modern", "fitted", "160v"), "authentic": ("authentic", "modern", "fitted", "160v"),
           "authentic_scribal": ("authentic", "scribal", "fitted", "160v"), "authentic_rawspacing": ("authentic", "modern", "advance", "160v"),
           "authentic_extended": ("authentic", "modern", "fitted", "extended")}
REPORT = ROOT / "reports"
# Lewand's letter frequencies for English, percent
FREQ = dict(zip("abcdefghijklmnopqrstuvwxyz", [8.167, 1.492, 2.782, 4.253, 12.702, 2.228, 2.015, 6.094, 6.966, .153, .772, 4.025,
                                               2.406, 6.749, 7.507, 1.929, .095, 5.987, 6.327, 9.056, 2.758, .978, 2.360, .150, 1.974, .074]))
PUNCT = ".,;:!?'\"-()&"
F = lambda s: ImageFont.load_default(s)


# ---------- spacing and baseline measurements ----------
def _edges(im, base_row, xh):
    """Per-row left and right ink edges in the minim zone, relative to the baseline. inf where empty."""
    a = np.asarray(im)[..., 3] > 127
    L, Rr = np.full(xh, np.inf), np.full(xh, -np.inf)
    for k in range(xh):
        y = round(base_row) - xh + k
        if 0 <= y < a.shape[0] and a[y].any():
            xs = np.where(a[y])[0]
            L[k], Rr[k] = xs[0], xs[-1] + 1
    return L, Rr


def pair_gap(p, q, xh):
    """Smallest horizontal white gap between two neighbours in the minim zone; negative means overlap."""
    _, r = _edges(p["im"], p["bl"], xh)
    l, _ = _edges(q["im"], q["bl"], xh)
    d = (l + q["x"]) - (r + p["x"])
    d = d[np.isfinite(d)]
    return float(d.min()) if len(d) else None


def foot(im, bl):
    """Lowest solid ink row relative to the baseline (positive = below)."""
    ys = np.where((np.asarray(im)[..., 3] > 127).any(1))[0]
    return float(ys[-1] + 1 - bl)


def source_gaps(bank):
    """The same gap measured between neighbouring labelled cells on the page itself."""
    xh, out = int(bank["metrics"]["x_height"]), []
    gs = [g for g in bank["glyphs"] if g["quality"] != "R"]
    for p, q in zip(gs, gs[1:]):
        if p["line"] == q["line"] and abs(q["cut"][0] - p["cut"][1]) <= 1.5 and "." not in (p["label"], q["label"]):
            mk = lambda g: dict(im=R.crop(g["crop"]), bl=g["baseline"], x=g["bbox"][0])
            v = pair_gap(mk(p), mk(q), xh)
            if v is not None:
                out.append(v)
    return out


def tone_steps(bank):
    """Median ink-tone step between neighbouring letters: on the page, and in composites over 20 seeds."""
    lum = lambda g: R.ink_tone(g["crop"])
    gs = [g for g in bank["glyphs"] if g["quality"] != "R"]
    page = [abs(lum(p) - lum(q)) for p, q in zip(gs, gs[1:]) if p["line"] == q["line"] and abs(q["cut"][0] - p["cut"][1]) <= 1.5]
    by_id, out = {g["id"]: g for g in gs}, dict(page=summary(page))
    for tone in ("random", "coherent"):
        v = []
        for seed in range(20):
            ids = [i["rec"].get("glyph") for i in R.layout(TEXTS["paragraph"]["text"], seed=seed, tone=tone)[0]]
            v += [abs(lum(by_id[a]) - lum(by_id[b])) for a, b in zip(ids, ids[1:]) if a and b]
        out[tone] = summary(v)
    return out


def summary(v):
    v = sorted(v)
    q = lambda f: round(v[min(len(v) - 1, int(f * len(v)))], 2)
    return dict(n=len(v), p05=q(.05), median=q(.5), p95=q(.95), min=round(v[0], 2), max=round(v[-1], 2))


def composite_pairs(items, bank):
    xh, out = int(bank["metrics"]["x_height"]), []
    for p, q in zip(items, items[1:]):
        if q["rec"]["word_start"] or p["im"] is None or q["im"] is None:
            continue
        g = pair_gap(p, q, xh)
        if g is not None and q["rec"]["char"] not in PUNCT:
            out.append((g, p, q))
    return out


# ---------- examples and coverage ----------
def alphabet_sheet(path, which="160v"):
    """One cell per character or form: status colour, number of crops, and the glyph as it would be drawn."""
    bank = R.load_bank(which)
    forms, M = bank["forms"], bank["metrics"]
    rows = [("a-z", list("abcdefghijklmnopqrstuvwxyz")), ("A-Z", list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")),
            ("0-9 and punctuation", list("0123456789" + PUNCT) + ["’", "“", "€"]),
            ("alternate forms in the bank", ["ſ", "ꝛ", "a.hair", "r.fin", "t.fin", "⁊"]),
            ("ligatures and fused pairs in the bank", ["be", "ce", "co", "de", "do", "fe", "ffi", "ſt", "ſſ"])]
    cw, ch, cols = 78, 122, 13
    H = 60 + sum(26 + (len(v) + cols - 1) // cols * ch for _, v in rows) + 232
    im = Image.new("RGB", (cols * cw + 20, H), tuple(M["parchment_rgb"]))
    d = ImageDraw.Draw(im)
    d.text((10, 8), "Alphabet and coverage sheet: Walters W.211, " + ("fol. 160v glyph bank" if which == "160v" else "fol. 160v plus glyphs from other folios"), fill=(0, 0, 0), font=F(17))
    d.text((10, 32), "green = original crop (count of usable crops)   orange = other sign by scribal convention   red = Missaali font fallback   magenta = missing in both", fill=(0, 0, 0), font=F(13))
    y, table = 56, {}
    for title, chars in rows:
        d.text((10, y + 4), title, fill=(0, 0, 0), font=F(14))
        y += 26
        for i, c in enumerate(chars):
            X, Y = 10 + i % cols * cw, y + i // cols * ch
            pool = forms.get("⁊" if c == "&" else c, [])
            if len(c) == 1 and c.isascii() or c in R.FONT_SUBST or c == "€":  # ask the renderer itself
                it = R.layout(c, "authentic", 0, bank=which)[0][0]
                gi, bl, st = it["im"], it["bl"], it["rec"]["status"]
            else:
                gi, bl, st = R.crop(pool[0]["crop"]), pool[0]["baseline"], "original"
            z = min(1.4, (cw - 8) / gi.width)
            gi = gi.resize((max(1, round(gi.width * z)), max(1, round(gi.height * z))), Image.LANCZOS)
            im.paste(gi, (X + (cw - gi.width) // 2, Y + 88 - round(bl * z)), gi)
            d.rectangle([X + 1, Y + 1, X + cw - 3, Y + ch - 4], outline=R.COLORS[st], width=2)
            name = {"a.hair": "a (hairline)", "r.fin": "r (final)", "t.fin": "t (final)", "ſ": "long s", "ꝛ": "round r", "⁊": "et sign",
                    "ſt": "long s + t", "ſſ": "long s x2", "’": "curly '", "“": 'curly "', "€": "euro"}.get(c, c)
            d.text((X + 5, Y + 4), f"{name}" + (f"  x{len(pool)}" if pool else ""), fill=(0, 0, 0), font=F(11))
            table[c] = dict(status=st, crops=len(pool))
        y += (len(chars) + cols - 1) // cols * ch
    for t in ("Ambiguous forms, kept explicit:",
              "  i has no dot, so i, n, m, u are told apart only by counting minims (\"lit\" can read as \"lut\").",
              "  u stands for both u and v on fol. 160v" + ("; v is a font fallback unless --orthography scribal is chosen." if which == "160v"
                                                          else ". The v and j here come from numerals and French text on other folios."),
              "  s has two forms (long s inside words, round s at the end). Modern mode uses only round s.",
              "  t is always joined by its bar to the next letter except word-finally, so every medial t crop has a cut bar.",
              "  Only one usable crop: " + ", ".join({"⁊": "et sign", "r.fin": "r (final)"}.get(k, k) for k, v in forms.items() if len(v) == 1) + ". These repeat visibly.",
              "  The font draws digits as roman numerals and has only a placeholder for 0 ( ), which count as missing.",
              "  Curly quotes are drawn as the font's straight ones.",
              "On the page but not in the bank: macron, us-mark, er-mark, barred p (per), looped p (pro), q with mark,",
              "  red rubric letters, and the illuminated initial Q."):
        d.text((10, y + 6), t, fill=(0, 0, 0), font=F(13))
        y += 21
    im.save(path)
    return table


def inventory(table):
    low, up = [c for c in table if len(c) == 1 and c.islower() and c.isascii()], [c for c in table if len(c) == 1 and c.isupper()]
    orig = lambda cs: [c for c in cs if table[c]["status"] == "original"]
    return dict(
        lowercase=f"{len(orig(low))}/26", lowercase_missing="".join(c for c in low if c not in orig(low)),
        uppercase=f"{len(orig(up))}/26", uppercase_present="".join(orig(up)),
        digits=f"{len(orig('0123456789'))}/10", punctuation=f"{len(orig(PUNCT))}/{len(PUNCT)}", punctuation_present="".join(orig(PUNCT)),
        lowercase_running_text_ceiling=round(sum(FREQ[c] for c in orig(low)) / sum(FREQ.values()), 4), table=table)


def examples(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(exist_ok=True)
    bank = R.load_bank()
    src = source_gaps(bank)
    rep = dict(seed=SEED, bank_sha256=sha256(ROOT / "bank" / "bank.json"), texts=TEXTS, renders={}, spacing=dict(source_page=summary(src)))
    feet = [foot(R.crop(g["crop"]), g["baseline"]) for v in bank["forms"].values() for g in v
            if g["char"] in "aceimnorstu" and g["label"] != "."]
    rep["baseline"] = dict(note="lowest ink minus fitted baseline, px; letters without descenders", source_crops=summary(feet))
    fails = []
    for name, spec in TEXTS.items():
        for m, (method, orth, spac, which) in METHODS.items():
            ts = []
            for _ in range(7):
                t = time.perf_counter()
                img, items, r = R.render(spec["text"], method, SEED, orthography=orth, spacing=spac, bank=which)
                ts.append(time.perf_counter() - t)
            stem = out / f"{name}_{m}"
            img.save(f"{stem}.png")
            if method == "authentic":
                R.overlay(img, items).save(f"{stem}_overlay.png")
            Path(f"{stem}.json").write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n")
            pairs = composite_pairs(items, bank)
            rep["renders"][f"{name}/{m}"] = dict(coverage=r["coverage"] if method == "authentic" else "all characters from the font",
                                                 render_ms_median=round(1000 * statistics.median(ts), 1), png_sha256=sha256(f"{stem}.png"))
            rep["spacing"][f"{name}/{m}"] = summary([g for g, *_ in pairs])
            if method == "authentic":
                fails += [(g, f"{name} ({'raw' if spac == 'advance' else orth})", p, q, img) for g, p, q in pairs]
    # same words on the held-out page: ink width of each line, original (read by eye) against composites
    L = TEXTS["latin_162v"]
    rep["heldout_line_width_px"] = dict(original_162v=L["ink_width_162v"])
    for m, (method, orth, spac, which) in METHODS.items():
        its = R.layout(L["text"], method, SEED, 700, orth, spacing=spac, bank=which)[0]
        rep["heldout_line_width_px"][m] = [
            round(max(i["x"] + i["im"].width for i in its if i["rec"]["line"] == k) - min(i["x"] for i in its if i["rec"]["line"] == k))
            for k in range(3)]
    print(rep["heldout_line_width_px"])
    rep["tone_step"] = tone_steps(bank)
    print(rep["tone_step"])
    rep["inventory"] = inventory(alphabet_sheet(out / "alphabet_coverage.png"))
    rep["inventory_extended"] = inventory(alphabet_sheet(out / "alphabet_coverage_extended.png", "extended"))
    # failure examples: worst overlaps and widest gaps relative to what the scribe does
    lo, hi = rep["spacing"]["source_page"]["p05"], rep["spacing"]["source_page"]["p95"]
    fails.sort(key=lambda t: t[0])
    def worst(seq):  # one example per letter pair
        seen = {}
        for f in seq:
            seen.setdefault((f[2]["rec"].get("glyph", f[2]["rec"]["char"]), f[3]["rec"]["char"]), f)
        return list(seen.values())[:6]
    tight, wide = worst(f for f in fails if f[0] < lo), worst(f for f in reversed(fails) if f[0] > hi)
    bad = tight + [None] * (6 - len(tight)) + wide
    for tag, sel in (("raw", [f for f in fails if "(raw)" in f[1]]), ("fitted", [f for f in fails if "(raw)" not in f[1]])):
        rep["spacing"][f"outside_source_range_{tag}"] = dict(below_p05=sum(f[0] < lo for f in sel), above_p95=sum(f[0] > hi for f in sel), pairs=len(sel))
    W = Image.new("RGB", (6 * 230, 2 * 250), "white")
    d = ImageDraw.Draw(W)
    for i, f in enumerate(bad):
        if f is None:
            continue
        g, name, p, q, img = f
        x0, y0 = p["box"][0] - 6, round(p["base"]) - 46
        c = img.convert("RGB").crop((x0, y0, max(q["box"][2] + 6, x0 + 50), y0 + 66))
        z = min(220 / c.width, 3)
        X, Y = i % 6 * 230, i // 6 * 250
        W.paste(c.resize((round(c.width * z), round(c.height * z)), Image.LANCZOS), (X + 4, Y + 40))
        d.text((X + 4, Y + 4), f"{name}: {p['rec']['char']}+{q['rec']['char']}  gap {g:.1f} px\n(source p05..p95: {lo}..{hi})", fill="black", font=F(12))
    W.save(out / "spacing_failures.png")
    (REPORT / "coverage.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n")
    for k, v in rep["renders"].items():
        c = v["coverage"]
        if isinstance(c, dict):
            print(f"{k:32s} original {c['fraction_original']:.1%}  +subst {c['fraction_original_or_substitution']:.1%}  types {c['character_types_original']}/{c['character_types']}  {c['not_original']}")
    for key in ("inventory", "inventory_extended"):
        print(key, {k: v for k, v in rep[key].items() if k != "table"})
    print(json.dumps(rep["spacing"]), json.dumps(rep["baseline"]))


# ---------- comparison sheet ----------
def compare(out):
    out = Path(out)
    dev, held = load_input("160v")[0], load_input("162v")[0]
    z, W = 2, 1400
    P = lambda a, b: Image.fromarray(a[b[1]:b[3], b[0]:b[2]].astype(np.uint8))
    blocks = [("h", "Scribal renderer: comparison with the original hand (Walters W.211, Bruges, ca. 1440)"),
              ("t", "Photographs are marked ORIGINAL. Everything marked RENDERED is a modern composite, not the scribe's writing. 2x enlargement."),
              ("s", "1. ORIGINAL, fol. 160v (development page, source of all glyph crops), lines 7-10"), ("i", P(dev, (425, 636, 1080, 850)))]
    items, size, bank = R.layout(TEXTS["latin_162v"]["text"], "authentic", SEED, orthography="scribal", width=640)
    img = R.paint(items, size, bank).convert("RGB")
    items2, size2, _ = R.layout(TEXTS["latin_162v"]["text"], "font", SEED, width=700)
    img2 = R.paint(items2, size2, bank).convert("RGB")
    pitch = bank["metrics"]["line_pitch"]
    blocks.append(("s", "2. Same words, held-out page: ORIGINAL fol. 162v, then RENDERED from 160v crops, then RENDERED in Missaali"))
    for k, b in enumerate(TEXTS["latin_162v"]["crops_162v"]):
        y = round(24 + 46 + k * pitch)
        blocks += [("i", P(held, b)), ("i", img.crop((16, y - 46, 661, y + 22))), ("i", img2.crop((16, y - 46, min(img2.width, 710), y + 22)))]
    for key, title in (("sentence", "3. English sentence"), ("paragraph", "4. English paragraph (UDHR Article 1)")):
        for m, lab in (("font", "RENDERED, licensed historical font only (Missaali, OFL)"),
                       ("authentic", "RENDERED, original glyphs with font fallback, modern letter choice"),
                       ("authentic_scribal", "RENDERED, original glyphs, scribal letter choice (long s, round r, u for v, uu for w)"),
                       ("authentic_extended", "RENDERED, original glyphs from 160v plus other folios, font fallback for the rest")):
            blocks += [("s", f"{title}: {lab}"), ("i", Image.open(out / f"{key}_{m}.png").convert("RGB"))]
        blocks += [("s", f"{title}: disclosure view of the extended-bank version"), ("i1", Image.open(out / f"{key}_authentic_extended_overlay.png"))]
    hs = {"h": 40, "t": 24, "s": 34}
    H = sum(hs[k] if k in hs else (v.height * z if k == "i" else v.height) + 6 for k, v in blocks)
    im = Image.new("RGB", (W, H + 10), "white")
    d, y = ImageDraw.Draw(im), 4
    for k, v in blocks:
        if k in hs:
            d.text((8, y + (10 if k == "s" else 4)), v, fill="black", font=F({"h": 22, "t": 14, "s": 15}[k]))
            y += hs[k]
        else:
            v = v.resize((v.width * z, v.height * z), Image.LANCZOS) if k == "i" else v
            im.paste(v, (8, y))
            y += v.height + 6
    im.save(out / "comparison_sheet.png")
    print("comparison sheet", im.size)


# ---------- mockup ----------
def mockup(out):
    for which in ("160v", "extended"):
        _mockup(Path(out), which)


def _mockup(out, which):
    tag = "" if which == "160v" else "_extended"
    spec = json.loads((ROOT / "annotations" / "160v_mockup_mask.json").read_text())
    rgb, entry = load_input("160v")
    before = {f: sha256(ROOT / load_input(f)[1]["path"]) for f in ("160r",)}
    mask = Image.new("L", (entry["width"], entry["height"]), 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in spec["polygon"]], fill=255)
    mask.save(out / "mockup_mask_160v.png")
    M = np.asarray(mask) > 0
    for gap in (7, 6, 5, 4):  # the scribe's own gaps run from 2 to 14 px and shrink on full lines
        items, size, bank = R.layout(TEXTS["paragraph"]["text"], "authentic", SEED, width=spec["text_width"], breaks="scribal", gap=gap, bank=which)
        n = max(i["rec"]["line"] for i in items) + 1
        if n <= len(spec["ruling_y"]):
            break
    else:
        raise SystemExit(f"paragraph needs {n} lines, the region has {len(spec['ruling_y'])}")
    ref = np.array(bank["metrics"]["parchment_rgb"], float)
    page = rgb.copy()
    for it in items:
        yb = spec["ruling_y"][it["rec"]["line"]] - spec["baseline_above_ruling"]
        x, y = round(it["x"] - 24 + spec["text_x"]), round(yb - it["bl"])
        g = np.asarray(it["im"], float)
        a, h, w = g[..., 3:] / 255, *g.shape[:2]
        reg = page[y:y + h, x:x + w]
        # ink acts as a filter on the parchment already there, so grain and tone show through
        reg[:] = reg * (1 - a + a * np.clip(g[..., :3] / ref, 0, 1))
    outside = np.abs(page - rgb).max(-1)[~M].max()
    clipped = int((np.abs(page - rgb).max(-1)[~M] > 0).sum())
    page = np.where(M[..., None], page, rgb).round().astype(np.uint8)
    assert np.array_equal(page[~M], rgb.astype(np.uint8)[~M]), "pixels changed outside the mask"
    im = Image.fromarray(page)
    im.save(out / f"mockup_160v_page{tag}.png")
    c = im.crop((230, 280, 1130, 1290))
    s = Image.new("RGB", (c.width, c.height + 30), "white")
    s.paste(c, (0, 30))
    ImageDraw.Draw(s).text((6, 7), "MOCKUP: the English lines below \"Amen\" are a modern digital composite, not part of W.211.", fill=(160, 0, 0), font=F(16))
    s.save(out / f"mockup_160v_region{tag}.png")
    ctrl = sha256(ROOT / load_input("160r")[1]["path"]) == before["160r"]
    info = dict(lines=n, word_gap_px=gap, line_breaks="inside words without hyphen, as on fol. 160v", pixels_changed=int((page != rgb.astype(np.uint8)).any(-1).sum()), pixels_changed_outside_mask=0,
                glyph_pixels_clipped_by_mask=clipped, control_160r_unchanged=ctrl, page_png_sha256=sha256(out / f"mockup_160v_page{tag}.png"),
                bank=which, coverage=R.coverage(items, TEXTS["paragraph"]["text"]))
    REPORT.mkdir(exist_ok=True)
    (REPORT / f"mockup{tag}.json").write_text(json.dumps(info, indent=1) + "\n")
    print(info, "max change before mask:", outside)
