"""Editable projects: one folder with project.json, copies of the scans, and exports."""
import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("MOTTHE_PROJECTS", ROOT / "projects"))
EXAMPLES = ROOT / "examples"
IMAGES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
SETTINGS = dict(size="fit", one_size=True, letters="modern", align="justify", red_touches=True, seed=7)
Image.MAX_IMAGE_PIXELS = 250_000_000
lock = threading.RLock()


class ProjectError(Exception):
    pass


def new_id(prefix):
    return prefix + uuid.uuid4().hex[:8]


def folder(pid):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", pid):
        raise ProjectError("Bad project name")
    return HOME / pid


def slug(name):
    s = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()[:50] or "project"
    k, out = 1, s
    while (HOME / out).exists():
        k += 1
        out = f"{s}-{k}"
    return out


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(p, pid, expect=None):
    with lock:
        f = folder(pid) / "project.json"
        if expect is not None and f.exists():
            now = json.loads(f.read_text())["rev"]
            if now != expect:
                raise ProjectError("changed elsewhere")
        validate(p)
        p["rev"] = p.get("rev", 0) + 1
        p["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(p, indent=1, ensure_ascii=False) + "\n")
        os.replace(tmp, f)
        return p


def load(pid):
    f = folder(pid) / "project.json"
    if not f.exists():
        raise ProjectError(f"No project called {pid}")
    p = json.loads(f.read_text())
    if p.get("format") != "motthe-project":
        raise ProjectError("Not a Motthe project")
    if p.get("version", 1) > 1:
        raise ProjectError("This project was made by a newer version of Motthe")
    p["settings"] = {**SETTINGS, **p.get("settings", {})}
    return p


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v):
        raise ProjectError("Coordinates must be numbers")


def validate(p):
    if p.get("format") != "motthe-project" or not isinstance(p.get("pages"), list):
        raise ProjectError("Not a Motthe project")
    for pg in p["pages"]:
        if not re.fullmatch(r"pages/[A-Za-z0-9._-]+", pg.get("image", "")) or ".." in pg["image"]:
            raise ProjectError("Bad page image path")
        for s in pg["regions"] + pg["protected"]:
            if len(s["polygon"]) < 3:
                raise ProjectError("A shape needs three corners")
            for x, y in s["polygon"]:
                _num(x), _num(y)
        for r in pg["regions"]:
            if not isinstance(r.get("english", ""), str):
                raise ProjectError("English must be text")
            for l in r["lines"]:
                for k in ("x0", "y0", "x1", "y1"):
                    _num(l[k])


def make(name):
    pid = slug(name)
    p = dict(format="motthe-project", version=1, name=name, created=time.strftime("%Y-%m-%dT%H:%M:%S%z"), rev=0,
             settings=dict(SETTINGS), pages=[])
    save(p, pid)
    return pid


def add_scan(pid, src, name=None):
    """Copy a scan into the project unchanged. Rotated photos are stored upright as PNG, since coordinates refer to pixels."""
    src = Path(src)
    if src.suffix.lower() not in IMAGES:
        raise ProjectError(f"{src.name}: not a supported image ({', '.join(sorted(IMAGES))})")
    with lock:
        p = load(pid)
        page_id = new_id("p")
        dst = folder(pid) / "pages" / f"{page_id}{src.suffix.lower()}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            with Image.open(src) as im:
                turned = im.getexif().get(0x0112, 1) != 1
                im.load()
                if turned:
                    dst = dst.with_suffix(".png")
                    ImageOps.exif_transpose(im).convert("RGB").save(dst)
                else:
                    shutil.copyfile(src, dst)
            with Image.open(dst) as im:
                w, h = im.size
        except (OSError, Image.DecompressionBombError) as e:
            dst.unlink(missing_ok=True)
            raise ProjectError(f"{src.name}: cannot read this image ({e})") from None
        page = dict(id=page_id, name=name or src.stem, image=f"pages/{dst.name}", sha256=sha256(dst), width=w, height=h,
                    letter_height=None, regions=[], protected=[], notes=[])
        p["pages"].append(page)
        save(p, pid)
        return page_id


def open_path(path, name=None):
    path = Path(path).expanduser()
    if path.is_dir():
        files = sorted(f for f in path.iterdir() if f.suffix.lower() in IMAGES and not f.name.startswith("."))
        if not files:
            raise ProjectError(f"No images in {path}")
    elif path.is_file():
        files = [path]
    else:
        raise ProjectError(f"Nothing at {path}")
    pid = make(name or path.stem)
    for f in files:
        add_scan(pid, f)
    return pid


def listing():
    out = []
    for f in sorted(HOME.glob("*/project.json"), key=lambda f: -f.stat().st_mtime):
        try:
            p = json.loads(f.read_text())
            out.append(dict(id=f.parent.name, name=p["name"], pages=len(p["pages"]), updated=p.get("updated")))
        except (ValueError, KeyError):
            continue
    return out


def examples():
    return [dict(id=f.parent.name, name=json.loads(f.read_text())["name"]) for f in sorted(EXAMPLES.glob("*/project.json"))]


def _download(url, dst, want, tries=12):
    """Fetch a pinned file. The archive often drops connections, so continue where the last try stopped."""
    import http.client
    import urllib.request
    part = dst.with_suffix(dst.suffix + ".part")
    for n in range(tries):
        have = part.stat().st_size if part.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=20) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                while chunk := r.read(16384):
                    f.write(chunk)
        except (OSError, http.client.HTTPException):
            pass
        if part.exists() and sha256(part) == want:
            part.replace(dst)
            return
        if part.exists() and part.stat().st_size == have and have:  # complete but wrong, or refused: start over
            part.unlink()
        time.sleep(min(1 + n, 5))
    raise ProjectError(f"The scan could not be downloaded from {url}. The archive is often overloaded. Try again later, "
                       f"or download it yourself and put it in {ROOT / 'data/inputs'}.")


def open_example(eid):
    """Copy an example into the projects folder. Scans are not in Git, so fetch them by pinned hash if they are not at hand."""
    src = EXAMPLES / eid / "project.json"
    if not re.fullmatch(r"[A-Za-z0-9._-]+", eid) or not src.exists():
        raise ProjectError("No such example")
    dst = folder(eid)
    if (dst / "project.json").exists():
        return eid
    p = json.loads(src.read_text())
    near = [f for d in ("data/inputs", "data/outside") for f in (ROOT / d).glob("*") if f.is_file()]
    for pg in p["pages"]:
        t = dst / pg["image"]
        t.parent.mkdir(parents=True, exist_ok=True)
        name = pg["url"].rsplit("/", 1)[-1]
        local = next((f for f in near if f.name == name and sha256(f) == pg["sha256"]), None)
        if local:
            shutil.copyfile(local, t)
        else:
            _download(pg["url"], t, pg["sha256"])
    p["rev"] = 0
    save(p, eid)
    return eid


def page_of(p, page_id):
    for pg in p["pages"]:
        if pg["id"] == page_id:
            return pg
    raise ProjectError("No such page")


_pixels = {}


def pixels(pid, page):
    """Decoded page as uint8 RGB. The file must still be the one the geometry was drawn on."""
    key = (pid, page["id"], page["sha256"])
    if key not in _pixels:
        f = folder(pid) / page["image"]
        if sha256(f) != page["sha256"]:
            raise ProjectError(f"{page['image']} is not the scan this project was made with")
        if len(_pixels) > 6:
            _pixels.pop(next(iter(_pixels)))
        with Image.open(f) as im:
            _pixels[key] = np.asarray(im.convert("RGB"))
    return _pixels[key]
