"""Download the pinned inputs and the fallback font, verifying SHA-256."""
import json
import subprocess
import zipfile

from .imaging import MANIFEST, ROOT, sha256


def _get(url, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    subprocess.run(["curl", "-fsSL", "--http1.1", "-m", "100", "--retry", "3", "--retry-all-errors",
                    "-o", str(tmp), url], check=True)
    tmp.replace(dst)


def fetch(all_files=False):
    m = json.loads(MANIFEST.read_text())
    items = m["inputs"] + (m["unused_variants"] if all_files else [])
    for e in items:
        p = ROOT / e["path"]
        if not (p.exists() and sha256(p) == e["sha256"]):
            _get(e["url"], p)
        ok = sha256(p) == e["sha256"]
        print("ok  " if ok else "BAD ", e["folio"], p.relative_to(ROOT))
        if not ok:
            raise SystemExit("hash mismatch")
    f = m["font"]
    p = ROOT / f["path"]
    if not (p.exists() and sha256(p) == f["sha256"]):
        z = ROOT / "data/fonts/missaali.zip"
        _get(f["url"], z)
        with zipfile.ZipFile(z) as zf:
            p.write_bytes(zf.read(f["member"]))
            p.with_name("OFL.txt").write_bytes(zf.read("missaali/OFL.txt"))
    if sha256(p) != f["sha256"]:
        raise SystemExit("font hash mismatch")
    print("ok   font", p.relative_to(ROOT))
