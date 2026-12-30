"""From a page and its project settings to the finished facsimile, with a report of everything that needs a look."""
import json
import time
from collections import Counter

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from . import detect, erase, project, typeset

XH = typeset.XH
_cache = {}


def _remember(key, make, keep=16):
    if key not in _cache:
        if len(_cache) >= keep:
            _cache.pop(next(iter(_cache)))
        _cache[key] = make()
    return _cache[key]


def _fields(sha, rgb, k):
    def make():
        f = rgb.astype(np.float32)
        bg, drop, mark, t = erase.ink_fields(f, k)
        return bg, drop, mark, t
    return _remember(("fields", sha, round(k, 2)), make)


def _colour(page, rgb, k):
    """Painted pixels and red pixels of the page, judged against the ink of its written lines."""
    def make():
        bg, drop, mark, _ = _fields(page["sha256"], rgb, k)
        body = detect.polygon_mask(rgb.shape[:2], [[[l["x0"], l["y0"] - k * XH], [l["x1"], l["y1"] - k * XH], [l["x1"], l["y1"]], [l["x0"], l["y0"]]]
                                                   for r in page["regions"] for l in r["lines"] if l["kind"] == "text"])
        return detect.painted(rgb.astype(np.float32), bg, drop, mark & body, k * XH)
    key = [[round(l[c]) for c in ("x0", "y0", "x1", "y1")] for r in page["regions"] for l in r["lines"] if l["kind"] == "text"]
    return _remember(("colour", page["sha256"], round(k, 2), json.dumps(key)), make)


def masks(page, rgb, k):
    """Protected pixels, and for each region the pixels it may change. Kept until the geometry changes."""
    key = json.dumps([page["sha256"], round(k, 3), [q["polygon"] for q in page["protected"]],
                      [[r["id"], r["polygon"], [[l["kind"], l["x0"], l["y0"], l["x1"], l["y1"]] for l in r["lines"]]] for r in page["regions"]]])
    return _remember(("masks", key), lambda: _masks(page, rgb, k), 8)


def _masks(page, rgb, k):
    shape = rgb.shape[:2]
    prot = detect.polygon_mask(shape, [p["polygon"] for p in page["protected"]])
    if not page["regions"]:
        return prot, {}
    _, drop, mark, _ = _fields(page["sha256"], rgb, k)
    paint, red = _colour(page, rgb, k)
    if page["protected"]:
        # pen-work and paint that grows out of a protected shape stays too
        col = ndi.binary_closing(paint | (red & mark), iterations=max(1, round(1.2 * k)))
        grown = ndi.binary_propagation(prot & col, mask=col, structure=np.ones((3, 3)))
        prot = prot | ndi.binary_dilation(grown & ~prot, iterations=max(1, round(1.5 * k)))
    out, taken = {}, np.zeros(shape, bool)
    for r in page["regions"]:
        m = detect.polygon_mask(shape, [r["polygon"]]) & ~prot & ~taken
        taken |= m
        out[r["id"]] = m
    art = _reaching_in(mark, paint, k, taken)
    return prot | art, {i: m & ~art for i, m in out.items()}


def _reaching_in(mark, paint, k, taken):
    """Border tendrils and other artwork that reaches into a region from outside. It is kept, letters touching it are not.

    A mark that lies mostly outside every region is looked at piece by piece: where it is as solid as a letter it counts as
    writing, where it is thin, or painted, and joined to the outside it counts as artwork.
    """
    none = np.zeros_like(mark)
    lab, n = ndi.label(mark, np.ones((3, 3)))
    if not n or not taken.any():
        return none
    inside, total = np.bincount(lab[taken], minlength=n + 1), np.bincount(lab.ravel(), minlength=n + 1)
    reach = (inside > 0) & (total - inside > np.maximum(0.5 * inside, 25 * k * k))
    reach[0] = False
    part = reach[lab] & taken
    if not part.any():
        return none
    xh = k * XH
    solid = ndi.binary_opening(part & ~paint, iterations=max(1, round(0.075 * xh)))
    pl, m = ndi.label(part, np.ones((3, 3)))
    amount = np.bincount(pl[solid], minlength=m + 1)
    letters = amount > 0.10 * xh * xh
    letters[0] = False
    near = ndi.binary_dilation(solid & letters[pl], iterations=max(2, round(0.26 * xh)))
    thin = part & ~near
    edge = ndi.binary_dilation(~taken, np.ones((3, 3)), iterations=2)
    tl, q = ndi.label(thin, np.ones((3, 3)))
    joined = np.zeros(q + 1, bool)
    joined[np.unique(tl[edge & thin])] = True
    joined[0] = False
    return ndi.binary_dilation(joined[tl], np.ones((3, 3)), iterations=max(1, round(2 * k))) & taken


def _bands(shape, region, k):
    """Around the written lines, and only as far as each line reaches. Whatever stands beside a line is not its writing:
    a border, an initial, a line filler. Blank ruled lines have nothing to erase, and show-through there should stay."""
    polys = []
    for l in region["lines"]:
        if l["kind"] == "text":
            up, dn = 1.5 * k * XH, 0.95 * k * XH
            a, b = l["x0"] - 0.3 * k * XH, l["x1"] + 0.55 * k * XH
            polys.append([[a, l["y0"] - up], [b, l["y1"] - up], [b, l["y1"] + dn], [a, l["y0"] + dn]])
    return detect.polygon_mask(shape, polys)


def _whole_marks(mark, clear, write, k):
    """Take along the hairlines and hooks of letters that reach past the band of their line, within the region."""
    lab, n = ndi.label(mark & write, np.ones((3, 3)))
    if not n:
        return clear
    inside, total = np.bincount(lab[clear], minlength=n + 1), np.bincount(lab.ravel(), minlength=n + 1)
    mine = inside > 0.5 * total
    mine[0] = False
    return clear | (ndi.binary_dilation(mine[lab], np.ones((3, 3)), iterations=max(2, round(3 * k))) & write)


def slots(region, write, k):
    """Free stretches of each line where the letter zone is entirely writable."""
    out = []
    for i, l in enumerate(region["lines"]):
        x0, x1 = int(max(0, l["x0"])), int(min(write.shape[1], l["x1"]))
        if x1 - x0 < 1.5 * k * XH:
            continue
        xs = np.arange(x0, x1)
        slope = (l["y1"] - l["y0"]) / max(1, l["x1"] - l["x0"])
        ys = l["y0"] + slope * (xs - l["x0"])
        free = np.ones(len(xs), bool)
        for d in np.linspace(-0.74 * k * XH, -0.08 * k * XH, 8):
            yy = np.clip(np.round(ys + d).astype(int), 0, write.shape[0] - 1)
            free &= write[yy, xs]
        # a few stray pixels do not break a line
        free = ndi.binary_closing(np.pad(free, 9), iterations=max(1, round(1.5 * k)))[9:-9] if free.any() else free
        for a, b in detect._runs(free):
            if b - a > 2.6 * k * XH:
                pad = 0.12 * k * XH
                xa, xb = x0 + a + (pad if a else 0), x0 + b - (pad if b < len(free) else 0)
                out.append(dict(line=i, x0=xa, x1=xb, y0=l["y0"] + slope * (xa - l["x0"]), y1=l["y0"] + slope * (xb - l["x0"])))
    return out


def ink_colour(rgb, drop, mark, area):
    """Typical colour of the writing being replaced, ignoring red."""
    px = rgb[mark & area].astype(float)
    if len(px) < 200:
        return None
    px = px[~typeset._is_red(px)]
    d = drop[mark & area][~typeset._is_red(rgb[mark & area].astype(float))]
    if len(d) < 200:
        return None
    return np.median(px[d >= np.percentile(d, 55)], 0)


def render(pid, page, settings, want_erased=False):
    """Returns (result uint8 RGB, report). Regions without English, or set to keep, are left exactly as they are."""
    t0 = time.perf_counter()
    rgb = project.pixels(pid, page)
    shape = rgb.shape[:2]
    active = [r for r in page["regions"] if r.get("mode", "replace") == "replace" and r.get("english", "").strip()]
    report = dict(page=page["name"], width=shape[1], height=shape[0], letter_height=page.get("letter_height"), regions={}, issues=[], size=None)
    if not active:
        report.update(changed=0, changed_outside=0, seconds=round(time.perf_counter() - t0, 2))
        return rgb.copy(), report
    k = (page.get("letter_height") or XH) / XH
    prot, areas = masks(page, rgb, k)
    write = np.zeros(shape, bool)
    clear = np.zeros(shape, bool)
    for r in active:
        write |= areas[r["id"]]
        clear |= areas[r["id"]] & _bands(shape, r, k)
    clear = _whole_marks(_fields(page["sha256"], rgb, k)[2], clear, write, k)
    key = ("erased", page["sha256"], round(k, 3), hash(clear.tobytes()))
    base, gone = _remember(key, lambda: erase.erase(rgb.astype(np.float32), clear, k), 6)
    if want_erased:
        out = np.where(gone[..., None], np.clip(base, 0, 255).round().astype(np.uint8), rgb)
        return out, report
    bg, drop, mark, thr = _fields(page["sha256"], rgb, k)

    # one letter size for the page, or one per region
    blocks = {}
    for i, r in enumerate(active):
        tk = _remember(("words", r["english"], settings["seed"], i, settings["letters"], settings["red_touches"]),
                       lambda r=r, i=i: typeset.words(r["english"], f"{settings['seed']}-{i}", settings["letters"], settings["red_touches"]), 60)
        sl = slots(r, write, k)
        blocks[r["id"]] = (tk, sl, [s["x1"] - s["x0"] for s in sl], sum(r["lines"][s["line"]]["kind"] == "text" for s in sl))
    size = {}
    if settings["size"] == "fit":
        whole = typeset.best_scale([(b[0], *b[2:]) for b in blocks.values()], k) if settings["one_size"] else None
        own = {rid: whole or typeset.best_scale([(b[0], *b[2:])], k) for rid, b in blocks.items()}
        if settings["one_size"] and not whole and any(own.values()):  # a region that cannot fit must not shrink the others
            own = {rid: v and min(o for o in own.values() if o) for rid, v in own.items()}
        size = {rid: v or typeset.SMALLEST for rid, v in own.items()}
    else:
        size = {rid: float(settings["size"]) for rid in blocks}

    out = base.astype(np.float64).copy()
    ink_all = ink_colour(rgb, drop, mark, clear)
    if ink_all is None:
        ink_all = np.array([112.0, 103, 60])
    for r in active:
        tk, sl, widths, written = blocks[r["id"]]
        res = typeset.draw(out, write, tk, sl, k, size[r["id"]], ink_all, settings["align"], written)
        st = Counter()
        for c in res["characters"]:
            st[c["status"]] += len(c["char"])
        soft = Counter(c["char"] for c in res["characters"] if c["status"] == "fallback")
        gone_ = Counter(c["char"] for c in res["characters"] if c["status"] == "missing")
        info = dict(size=size[r["id"]], lines=res["lines"], overflow=res["overflow"], letters=dict(st), fallback=dict(soft), missing=dict(gone_),
                    fit=res["fit"], characters=len(r["english"]), room=typeset.budget(widths, k), clipped=res["clipped"],
                    unused_lines=max(0, len(sl) - len(res["lines"])),
                    from_folios=dict(Counter(c["folio"] for c in res["characters"] if "folio" in c)))
        report["regions"][r["id"]] = info
        add = lambda kind, text, box=None, level="warn": report["issues"].append(dict(region=r["id"], kind=kind, text=text, box=box, level=level))
        if res["overflow"]:
            last = sl[-1] if sl else None
            add("overflow", f"Does not fit: \u201c{res['overflow']}\u201d", [round(last["x0"]), round(last["y0"] - k * XH), round(last["x1"]), round(last["y0"])] if last else None, "error")
        for c in res["clipped"]:
            add("clipped", f"\u201c{c['word']}\u201d touches a protected area or the region edge ({c['pixels']} px cut)", c["box"])
        for c in res["characters"]:
            if c["status"] == "missing":
                add("missing", f"No glyph for {c['char']}", c["box"], "error")
            elif c["status"] == "fallback":
                add("fallback", f"{c['char']} comes from the font: {c['reason']}", c["box"], "info")
        if info["size"] < 0.8:
            add("small", f"Letters are set at {info['size']:.0%} of the original size. A shorter translation or another blank line would help.")
    # source ink cut by the edge of what may be erased: visible as stubs
    lab, n = ndi.label(mark, np.ones((3, 3)))
    ids = np.unique(lab[clear & mark])
    ids = ids[ids > 0]
    if len(ids):
        inside = ndi.sum_labels(mark & clear, lab, ids)
        left = mark & ~clear & ~prot
        outside = ndi.sum_labels(left, lab, ids)
        # as dark as the writing; smudges and show-through at the edge are not worth a warning
        strong = ndi.median(np.where(left, drop, np.nan), np.where(left, lab, 0), ids)
        usual = np.median(drop[mark & clear])
        for i, a, b, s in zip(ids, inside, outside, strong):
            if 20 * k * k < b < 1.5 * a and s > 0.6 * usual:
                ys, xs = np.nonzero((lab == i) & ~clear & ~prot)
                report["issues"].append(dict(region=None, kind="stub", level="warn", text="A stroke of the original writing runs past the region edge and is left there",
                                             box=[int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]))
    result = np.clip(out, 0, 255).round().astype(np.uint8)
    allowed = write | (gone & clear)
    result = np.where(allowed[..., None], result, rgb)
    diff = (result != rgb).any(-1)
    report.update(size=round(min(size.values()), 2), changed=int(diff.sum()), changed_outside=int((diff & ~write).sum()),
                  changed_protected=int((diff & prot).sum()), ink=[round(float(v)) for v in ink_all],
                  residual_ink=_remember(("residual", key), lambda: residual(base, clear, k, float(thr))), seconds=round(time.perf_counter() - t0, 2))
    return result, report


def residual(base, clear, k, thr):
    """Share of the erased area that still looks like ink after erasing."""
    if not clear.any():
        return 0.0
    ys, xs = np.nonzero(clear.any(1))[0], np.nonzero(clear.any(0))[0]
    w = (slice(max(0, ys[0] - 30), ys[-1] + 30), slice(max(0, xs[0] - 30), xs[-1] + 30))
    b = np.asarray(base[w], np.float32)
    low = erase.paper(b, np.zeros(b.shape[:2], bool), k)
    left = ndi.gaussian_filter((low - b) @ erase.W, 1.0) > 1.3 * thr
    return round(float((left & clear[w]).sum() / clear[w].sum()), 5)


def export(pid, page_id, want=None):
    """Write the full-size PNG and a report, then read the file back and check it against the scan."""
    p = project.load(pid)
    page = project.page_of(p, page_id)
    img, rep = render(pid, page, p["settings"])
    d = project.folder(pid) / "exports"
    d.mkdir(exist_ok=True)
    name = "".join(c if c.isalnum() or c in "-_" else "-" for c in page["name"]).strip("-") or page_id
    f = d / f"{name}.png"
    if any(o["id"] != page_id and "".join(c if c.isalnum() or c in "-_" else "-" for c in o["name"]).strip("-") == name for o in p["pages"]):
        f = d / f"{name}-{page_id}.png"
    from PIL.PngImagePlugin import PngInfo
    meta = PngInfo()
    meta.add_text("Description", "Modern-English facsimile made with Motthe. The English text is a modern composite, not the scribe's writing.")
    tmp = f.with_suffix(".part")
    Image.fromarray(img).save(tmp, format="PNG", pnginfo=meta)
    back = np.asarray(Image.open(tmp).convert("RGB"))
    src = project.pixels(pid, page)
    k = (page.get("letter_height") or XH) / XH
    active = [r for r in page["regions"] if r.get("mode", "replace") == "replace" and r.get("english", "").strip()]
    prot, areas = masks(page, src, k) if active else (np.zeros(src.shape[:2], bool), {})
    ok = np.zeros(src.shape[:2], bool)
    for r in active:
        ok |= areas[r["id"]]
    diff = (back != src).any(-1)
    rep["export"] = dict(file=str(f), same_size=back.shape == src.shape, changed_outside_regions=int((diff & ~ok).sum()), changed_protected=int((diff & prot).sum()),
                         sha256=project.sha256(tmp), scan_sha256=page["sha256"])
    if rep["export"]["changed_outside_regions"] or not rep["export"]["same_size"]:
        tmp.unlink()
        raise project.ProjectError("Export stopped: pixels outside the permitted regions would have changed")
    tmp.replace(f)
    rep["source_status"] = {r["id"]: r.get("source_status") for r in page["regions"]}
    rep["english_status"] = {r["id"]: r.get("english_status") for r in page["regions"]}
    f.with_suffix(".json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n")
    return f, rep


def find_regions(pid, page_id, use_ocr=True):
    p = project.load(pid)
    page = project.page_of(p, page_id)
    rgb = project.pixels(pid, page)
    got = detect.propose(project.folder(pid) / page["image"], rgb.astype(np.float32), use_ocr)
    with project.lock:
        p = project.load(pid)
        page = project.page_of(p, page_id)
        page["letter_height"] = got["letter_height"] or page.get("letter_height")
        page["regions"] = [dict(id=project.new_id("r"), polygon=r["polygon"], mode="replace", english="", english_status="empty", source_status="empty",
                                lines=[dict(l, id=project.new_id("l"), source="") for l in r["lines"]]) for r in got["regions"]]
        page["protected"] = [dict(id=project.new_id("k"), kind=q["kind"], polygon=q["polygon"]) for q in got["protected"]]
        page["notes"] = got["notes"]
        page["finder"] = got["finder"]
        project.save(p, pid)
    return dict(regions=len(page["regions"]), protected=len(page["protected"]), notes=got["notes"])


def read_source(pid, page_id, only=None):
    """Transcription draft for the written lines. Lines a person has checked are not touched."""
    if not detect.ocr_available():
        raise project.ProjectError("Automatic reading is not installed. Run ./run install-ocr, or type the text yourself.")
    p = project.load(pid)
    page = project.page_of(p, page_id)
    rgb = project.pixels(pid, page)
    k = (page.get("letter_height") or XH) / XH
    prot = detect.polygon_mask(rgb.shape[:2], [q["polygon"] for q in page["protected"]])
    jobs = []
    for r in page["regions"]:
        if only and r["id"] != only or r.get("source_status") == "checked":
            continue
        area = detect.polygon_mask(rgb.shape[:2], [r["polygon"]]) & ~prot
        for s in slots(dict(lines=[l if l["kind"] == "text" else dict(l, x1=l["x0"]) for l in r["lines"]]), area, k):
            up, dn = 1.38 * k * XH, 0.62 * k * XH
            if s["x0"] < r["lines"][s["line"]]["x0"] + 2:  # capitals often start a little before the line does
                s["x0"] = max(0, s["x0"] - 0.25 * k * XH)
            jobs.append(dict(id=f"{r['lines'][s['line']]['id']}/{len(jobs)}", baseline=[[round(s["x0"]), round(s["y0"])], [round(s["x1"]), round(s["y1"])]],
                             polygon=[[max(0, round(s["x0"] - 5 * k)), max(0, round(s["y0"] - up))], [round(s["x1"] + 5 * k), max(0, round(s["y1"] - up))],
                                      [round(s["x1"] + 5 * k), round(s["y1"] + dn)], [max(0, round(s["x0"] - 5 * k)), round(s["y0"] + dn)]]))
    if not jobs:
        return dict(lines=0)
    got = detect.worker(dict(image=str(project.folder(pid) / page["image"]), model=str(detect.MODEL), mode="read", lines=jobs))["lines"]
    text = {}
    for g in got:
        t, c = text.get(g["id"].split("/")[0], ("", []))
        sep = " " if t and g["text"] else ""
        # the model writes some abbreviation signs with private codes that few fonts can show
        got_text = g["text"].replace("\uf1ac", "\ua76b")
        text[g["id"].split("/")[0]] = (t + sep + got_text, c + [1.0] * len(sep) + g["conf"])
    with project.lock:
        p = project.load(pid)
        page = project.page_of(p, page_id)
        for r in page["regions"]:
            hit = False
            for l in r["lines"]:
                if l["id"] in text:
                    l["source"], l["conf"] = text[l["id"]]
                    hit = True
            if hit:
                r["source_status"], r["source_by"] = "draft", "Kraken with the CATMuS medieval model"
        project.save(p, pid)
    return dict(lines=len(text))
