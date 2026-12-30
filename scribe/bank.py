"""Build the glyph bank from the annotation table."""
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from .imaging import ROOT, W, background, extract, load_input, sha256

ANN = ROOT / "annotations" / "160v_glyphs.tsv"
GAPS = ROOT / "annotations" / "160v_wordgaps.json"
BANK = ROOT / "bank" / "bank.json"
EXT_ANN = ROOT / "annotations" / "extension_glyphs.tsv"
EXT = ROOT / "bank" / "extension.json"
CROPS = ROOT / "bank" / "crops"
SOURCE_FOLIO = "160v"
MINIM = {"i", "u", "n", "m"}
TALL = {"b", "d", "h", "l", "ſ", "f", "ſt", "ſſ", "ffi", "fe", "be", "de", "do", "O", "V", "P", "A", "⁊"}
LINE_Y = [357, 412, 466, 519, 572, 624, 678, 731, 785, 838, 893]  # approximate, refined below


def ensure_crops():
    """The crops are cut from scans that are not in Git. A packed copy ships with the repo so the app runs without them."""
    want = [g for f in (BANK, EXT) for g in json.loads(f.read_text())["glyphs"]]
    if all((CROPS / f"{g['id']}.png").exists() for g in want):
        return
    import hashlib
    import zipfile
    CROPS.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ROOT / "assets" / "glyphs.zip") as z:
        for g in want:
            data = z.read(f"{g['id']}.png")
            if hashlib.sha256(data).hexdigest() != g["crop_sha256"]:
                raise ValueError(f"assets/glyphs.zip does not match the bank at {g['id']}. Run: python -m scribe build-bank")
            (CROPS / f"{g['id']}.png").write_bytes(data)


def pack_crops():
    import zipfile
    with zipfile.ZipFile(ROOT / "assets" / "glyphs.zip", "w", zipfile.ZIP_STORED) as z:
        for f in sorted(CROPS.glob("*.png")):
            z.writestr(zipfile.ZipInfo(f.name, (2026, 12, 26, 0, 0, 0)), f.read_bytes())


def read_annotations(path=ANN):
    rows = []
    for ln in Path(path).read_text().splitlines():
        if not ln or ln.startswith("#"):
            continue
        c = (ln.split("\t") + [""] * 9)[:9]
        rows.append(dict(line=int(c[0]), label=c[1], x0=float(c[2]), x1=float(c[3]), q=c[4],
                         ytop=int(c[5]) if c[5] else None, ybot=int(c[6]) if c[6] else None,
                         ext=[int(v) for v in c[7].split(":")] if c[7] else None, note=c[8].strip()))
    return rows


def _save(rgba, path):
    """Write next to the target, then swap in, so a reader never sees a missing or half-written crop."""
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    Image.fromarray(rgba, "RGBA").save(tmp, format="PNG")
    os.replace(tmp, path)


def _write(path, data):
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def _drop_stale(glyphs, extension):
    keep = {f"{g['id']}.png" for g in glyphs}
    for f in CROPS.glob("*.png"):
        if f.name.startswith("ext_") == extension and f.name not in keep:
            f.unlink(missing_ok=True)


def base_label(label):
    return label.split(".")[0] if label != "." else "."


def cell_mask(shape, r, y):
    """Rectangle of the cell plus the overhang rectangle. Half-pixel cuts go to the right-hand cell."""
    b = base_label(r["label"])
    top = r["ytop"] if r["ytop"] is not None else y - (43 if b in TALL else 36)
    bot = r["ybot"] if r["ybot"] is not None else y + (24 if b in {"p", "q", "g", "h", "x", "P", "O"} else 6)
    m = np.zeros(shape, bool)
    m[top:bot, int(np.ceil(r["x0"])):int(np.ceil(r["x1"]))] = True
    if r["ext"]:
        a, t, c, d = r["ext"]
        m[t:d, a:c] = True
    return m


def clean_components(a, cell, min_area=10):
    """Alpha limited to the cell, without specks and without slivers of the neighbouring letters."""
    out = np.zeros_like(a)
    win = ndi.find_objects(cell.astype(int))[0]
    out[win] = _clean(a[win], cell[win], min_area)
    return out


def _clean(a, cell, min_area):
    near_solid = ndi.binary_dilation(a > 0.42, iterations=2)  # drops ruling lines and parchment noise
    a = np.where(cell & near_solid, a, 0)
    lab, n = ndi.label(a > 0.12, np.ones((3, 3)))
    if not n:
        return a
    border = cell & ~ndi.binary_erosion(cell)      # cell outline: neighbours enter through it
    ids = np.arange(1, n + 1)
    area = ndi.sum_labels(np.ones_like(a), lab, ids)
    peak = ndi.maximum(a, lab, ids)
    touch = ndi.maximum(border, lab, ids) > 0
    big = area.max()
    for i in ids[(area < min_area) | (peak < 0.6) | (touch & (area < 0.2 * big))]:
        a[lab == i] = 0
    a[lab == 0] = 0
    return a


def build(verbose=True):
    full, entry = load_input(SOURCE_FOLIO)
    rows = read_annotations()
    # work on the text block only; everything outside it stays zero, so page coordinates are unchanged
    win = (slice(280, 960), slice(int(min(r["x0"] for r in rows)) - 40, int(max(r["x1"] for r in rows)) + 40))
    bg, alpha, col = np.zeros_like(full), np.zeros(full.shape[:2]), np.zeros_like(full)
    bg[win] = background(full[win])
    alpha[win], col[win] = extract(full[win], bg[win])
    for r in rows:
        r["a"] = clean_components(alpha, cell_mask(alpha.shape, r, LINE_Y[r["line"] - 1]))

    # baselines: robust straight line through the feet of the minim letters of each line
    base = {}
    for ln in range(1, 12):
        pts = []
        for r in rows:
            if r["line"] == ln and base_label(r["label"]) in MINIM and r["q"] != "R":
                ys, xs = np.where(r["a"] > 0.5)
                pts.append(((r["x0"] + r["x1"]) / 2, np.percentile(ys, 99.5) + 1))
        p = np.array(pts)
        slope = 0.0
        if len(p) >= 4:
            i, j = np.triu_indices(len(p), 1)
            dx = p[j, 0] - p[i, 0]
            slope = float(np.median(((p[j, 1] - p[i, 1]) / np.where(dx == 0, np.nan, dx))[dx != 0]))
        base[ln] = (slope, float(np.median(p[:, 1] - slope * p[:, 0])))

    CROPS.mkdir(parents=True, exist_ok=True)
    glyphs, count, heights, inks = [], {}, [], []
    for r in rows:
        ys, xs = np.where(r["a"] > 0)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        s, c = base[r["line"]]
        bl = s * (r["x0"] + r["x1"]) / 2 + c
        n = count[r["label"]] = count.get(r["label"], 0) + 1
        name = f"{'_'.join(f'{ord(ch):04x}' if not ch.isalnum() or ord(ch) > 127 else ch for ch in r['label'])}_{'up_' if r['label'].isupper() else ''}{n:02d}"
        A = r["a"][y0:y1, x0:x1]
        rgba = np.dstack([col[y0:y1, x0:x1] * (A > 0)[..., None], A * 255]).round().astype(np.uint8)
        _save(rgba, CROPS / f"{name}.png")
        if r["q"] == "A" and r["label"] in ("i", "u", "n", "m"):
            yy = np.where(r["a"] > 0.5)[0]
            heights.append(yy.max() + 1 - yy.min())
            inks.append(np.median(col[r["a"] > 0.95], 0))
        glyphs.append(dict(id=name, label=r["label"], char=base_label(r["label"]), quality=r["q"], folio=SOURCE_FOLIO,
                           line=r["line"], bbox=[int(x0), int(y0), int(x1), int(y1)], cut=[r["x0"], r["x1"]],
                           advance=r["x1"] - r["x0"], lsb=round(float(x0 - r["x0"]), 2),
                           baseline_page_y=round(float(bl), 2), baseline=round(float(bl - y0), 2),
                           note=r["note"], provenance="model-assisted", crop=f"crops/{name}.png",
                           crop_sha256=sha256(CROPS / f"{name}.png")))
    gaps = [b - a for a, b in json.loads(GAPS.read_text())["gaps"]]
    ybase = [base[k][0] * 730 + base[k][1] for k in sorted(base)]
    text_bg = bg[300:900, 620:1030]
    metrics = dict(x_height=float(np.median(heights)), line_pitch=round(float(np.median(np.diff(ybase))), 2),
                   word_gap_median=float(np.median(gaps)), word_gap_min=min(gaps), word_gap_max=max(gaps),
                   ink_rgb=[int(v) for v in np.median(inks, 0).round()],
                   parchment_rgb=[int(v) for v in np.median(text_bg.reshape(-1, 3), 0).round()],
                   baselines={k: dict(slope=round(v[0], 5), intercept=round(v[1], 2)) for k, v in base.items()})
    out = dict(source=dict(folio=SOURCE_FOLIO, image=entry["image"], sha256=entry["sha256"]),
               annotation_sha256=sha256(ANN), metrics=metrics, glyphs=glyphs)
    BANK.parent.mkdir(exist_ok=True)
    _write(BANK, out)
    _drop_stale(glyphs, False)
    if verbose:
        used = [g for g in glyphs if g["quality"] != "R"]
        print(f"{len(glyphs)} labelled, {len(used)} usable, {len({g['label'] for g in used})} distinct forms")
        print({k: v for k, v in metrics.items() if k != "baselines"})
    return out


def build_extension(verbose=True):
    """Glyphs from other folios, kept in a bank of their own. Each window is matted on its own background."""
    glyphs, count, src = [], {}, {}
    CROPS.mkdir(parents=True, exist_ok=True)
    for ln in EXT_ANN.read_text().splitlines():
        if not ln or ln.startswith("#"):
            continue
        c = (ln.split("\t") + [""] * 10)[:10]
        folio, label, x0, x1, base, q = c[0], c[1], float(c[2]), float(c[3]), float(c[4]), c[5]
        if folio not in src:
            src[folio] = load_input(folio)
        rgb, entry = src[folio]
        if not entry["role"].startswith("development"):
            raise ValueError(f"{folio} has role {entry['role']} and may not supply glyphs")
        r = dict(label=label, x0=x0, x1=x1, ytop=int(c[6]), ybot=int(c[7]), ext=[int(v) for v in c[8].split(":")] if c[8] else None)
        X, Y = max(0, int(x0) - 70), max(0, r["ytop"] - 60)
        win = rgb[Y:r["ybot"] + 60, X:int(x1) + 70]
        bg = background(win)
        alpha, col = extract(win, bg, lo=20.0, hi=55.0)  # these pages have stronger show-through than 160v
        if "red ink" in c[9]:  # take the red strokes only, not the brown writing that shows through
            alpha = alpha * np.clip((win[..., 0] - win[..., 1] - 35) / 25, 0, 1)
        a = clean_components(alpha, cell_mask(rgb.shape[:2], r, base)[Y:r["ybot"] + 60, X:int(x1) + 70])
        ys, xs = np.where(a > 0)
        bx = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        A = a[bx[1]:bx[3], bx[0]:bx[2]]
        n = count[label] = count.get(label, 0) + 1
        name = f"ext_{'_'.join(f'{ord(ch):04x}' for ch in label)}_{n:02d}"
        rgba = np.dstack([col[bx[1]:bx[3], bx[0]:bx[2]] * (A > 0)[..., None], A * 255]).round().astype(np.uint8)
        _save(rgba, CROPS / f"{name}.png")
        box = [bx[0] + X, bx[1] + Y, bx[2] + X, bx[3] + Y]
        glyphs.append(dict(id=name, label=label, char=label, quality=q, folio=folio, line=0, bbox=box, cut=[x0, x1], advance=x1 - x0,
                           lsb=round(box[0] - x0, 2), baseline_page_y=base, baseline=round(base - box[1], 2), note=c[9].strip(),
                           provenance="model-assisted", crop=f"crops/{name}.png", crop_sha256=sha256(CROPS / f"{name}.png")))
    out = dict(sources=[dict(folio=f, sha256=e["sha256"]) for f, (_, e) in sorted(src.items())],
               annotation_sha256=sha256(EXT_ANN), glyphs=glyphs)
    _write(EXT, out)
    _drop_stale(glyphs, True)
    if verbose:
        print(f"extension: {len(glyphs)} glyphs from {', '.join(sorted(src))}: {' '.join(sorted(count))}")
    return out


def contact_sheet(path, zoom=3, extension=False):
    """Every crop on flat parchment with its baseline, grouped by label. Rejected crops are outlined in red."""
    from PIL import ImageDraw, ImageFont
    b = json.loads(BANK.read_text())
    if extension:
        b["glyphs"] = json.loads(EXT.read_text())["glyphs"]
    f = ImageFont.load_default(12)
    gs = sorted(b["glyphs"], key=lambda g: (g["label"].lower(), g["label"], g["id"]))
    cols, cw, ch = 14, 118, 62 * zoom // 2 + 122
    im = Image.new("RGB", (cols * cw, (len(gs) + cols - 1) // cols * ch), tuple(b["metrics"]["parchment_rgb"]))
    d = ImageDraw.Draw(im)
    for i, g in enumerate(gs):
        X, Y = i % cols * cw, i // cols * ch
        c = Image.open(CROPS.parent / g["crop"])
        z = min(zoom, (cw - 6) / c.width)
        c = c.resize((round(c.width * z), round(c.height * z)), Image.LANCZOS)
        by = Y + 18 + round(46 * zoom)
        d.line([(X + 2, by), (X + cw - 4, by)], fill=(60, 110, 200))
        im.paste(c, (X + 3, by - round(g["baseline"] * z)), c)
        d.rectangle([X, Y, X + cw - 2, Y + ch - 2], outline=(200, 0, 0) if g["quality"] == "R" else (150, 150, 120))
        d.text((X + 3, Y + 2), f"{g['id'][:12]} {'L%d' % g['line'] if g['line'] else g['folio']} {g['quality']}", fill=(0, 0, 0), font=f)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
