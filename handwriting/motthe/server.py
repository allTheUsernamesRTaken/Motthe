"""Local web app. Listens on this computer only."""
import io
import json
import mimetypes
import re
import tempfile
import threading
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from PIL import Image

from . import detect, draft, pipeline, project

STATIC = Path(__file__).with_name("static")
jobs = {}
render_lock = threading.Lock()
renders = {}


def start_job(fn):
    jid = uuid.uuid4().hex[:10]
    jobs[jid] = dict(state="running")

    def run():
        try:
            jobs[jid] = dict(state="done", result=fn())
        except project.ProjectError as e:
            jobs[jid] = dict(state="failed", error=str(e))
        except Exception as e:  # noqa: BLE001 - shown to the user, details in the terminal
            traceback.print_exc()
            jobs[jid] = dict(state="failed", error=f"{type(e).__name__}: {e}")
    threading.Thread(target=run, daemon=True).start()
    return jid


def rendered(pid, page_id):
    """Result for the saved project state, computed once per revision."""
    p = project.load(pid)
    page = project.page_of(p, page_id)
    key = (pid, page_id, json.dumps([page, p["settings"]], sort_keys=True))
    with render_lock:
        if key not in renders:
            while len(renders) > 5:
                renders.pop(next(iter(renders)))
            img, rep = pipeline.render(pid, page, p["settings"])
            renders[key] = (img, rep)
        return renders[key]


def jpeg(arr, q=93):
    b = io.BytesIO()
    Image.fromarray(arr).save(b, "JPEG", quality=q, subsampling=0)
    return b.getvalue()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Motthe"

    def log_message(self, fmt, *a):
        if a and str(a[1] if len(a) > 1 else "").startswith("5"):
            super().log_message(fmt, *a)

    def send(self, code, body, kind="application/json", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for a, b in (extra or {}).items():
            self.send_header(a, b)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _local(self):
        """Only this computer's own pages may talk to the app, even if some website knows the port."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        origin = self.headers.get("Origin")
        if host not in ("127.0.0.1", "localhost") or origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
            return False
        return self.command == "GET" or self.headers.get("X-Motthe") == "1"

    def handle_any(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 600_000_000:
                self.close_connection = True
                return self.send(413, dict(error="File too large"))
            body = self.rfile.read(length) if length else b""
            if not self._local():
                return self.send(403, dict(error="Not allowed"))
            u = urlparse(self.path)
            return self.route(unquote(u.path), {k: v[0] for k, v in parse_qs(u.query).items()}, body)
        except project.ProjectError as e:
            return self.send(409 if str(e) == "changed elsewhere" else 400, dict(error=str(e)))
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self.send(500, dict(error=f"{type(e).__name__}: {e}"))

    do_GET = do_POST = do_PUT = do_HEAD = handle_any

    def route(self, path, q, body):
        data = lambda: json.loads(body or b"{}")
        if self.command == "GET" and not path.startswith("/api/"):
            f = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if STATIC.resolve() not in f.parents or not f.is_file():
                return self.send(404, dict(error="Not found"))
            return self.send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        if path == "/api/info":
            return self.send(200, dict(projects=project.listing(), examples=project.examples(), ocr=detect.ocr_available(), translators=draft.backends(),
                                       home=str(project.HOME)))
        if path == "/api/open":
            return self.send(200, dict(id=project.open_path(data()["path"])))
        if path == "/api/new":
            return self.send(200, dict(id=project.make(data().get("name") or "Untitled")))
        if m := re.fullmatch(r"/api/example/([\w.-]+)", path):
            return self.send(200, dict(job=start_job(lambda: dict(id=project.open_example(m[1])))))
        if m := re.fullmatch(r"/api/job/(\w+)", path):
            return self.send(200, jobs.get(m[1], dict(state="failed", error="Unknown job")))
        if m := re.fullmatch(r"/api/project/([\w.-]+)", path):
            if self.command == "PUT":
                d = data()
                old = project.load(m[1])
                keep = {pg["id"]: (pg["image"], pg["sha256"], pg["width"], pg["height"]) for pg in old["pages"]}
                for pg in d["pages"]:  # the scan behind a page is fixed
                    if keep.get(pg["id"]) != (pg["image"], pg["sha256"], pg["width"], pg["height"]):
                        raise project.ProjectError("Page images cannot be changed here")
                p = project.save(d, m[1], expect=d["rev"])
                return self.send(200, dict(rev=p["rev"]))
            return self.send(200, project.load(m[1]))
        if m := re.fullmatch(r"/api/project/([\w.-]+)/upload", path):
            name = Path(q.get("name", "scan.png")).name
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / ("scan" + Path(name).suffix.lower())
                f.write_bytes(body)
                return self.send(200, dict(page=project.add_scan(m[1], f, Path(name).stem)))
        if m := re.fullmatch(r"/api/project/([\w.-]+)/page/(\w+)/image/(\w+)", path):
            p = project.load(m[1])
            page = project.page_of(p, m[2])
            if m[3] == "original":
                f = project.folder(m[1]) / page["image"]
                kind = mimetypes.guess_type(f.name)[0]
                if kind in ("image/jpeg", "image/png", "image/webp"):
                    return self.send(200, f.read_bytes(), kind)
                return self.send(200, jpeg(project.pixels(m[1], page)), "image/jpeg")
            if m[3] == "erased":
                return self.send(200, jpeg(pipeline.render(m[1], page, p["settings"], want_erased=True)[0]), "image/jpeg")
            if m[3] == "result":
                return self.send(200, jpeg(rendered(m[1], m[2])[0]), "image/jpeg")
            if m[3] == "thumb":
                im = Image.fromarray(project.pixels(m[1], page))
                im.thumbnail((160, 160))
                import numpy as np
                return self.send(200, jpeg(np.asarray(im), 80), "image/jpeg")
        if m := re.fullmatch(r"/api/project/([\w.-]+)/page/(\w+)/(report|find|read|translate|shorten|export)", path):
            pid, pg, what = m[1], m[2], m[3]
            if what == "report":
                return self.send(200, rendered(pid, pg)[1])
            if self.command != "POST":
                return self.send(405, dict(error="Use POST"))
            d = data()
            if what == "find":
                return self.send(200, dict(job=start_job(lambda: pipeline.find_regions(pid, pg, d.get("ocr", True)))))
            if what == "read":
                return self.send(200, dict(job=start_job(lambda: pipeline.read_source(pid, pg, d.get("region")))))
            if what == "translate":
                return self.send(200, dict(job=start_job(lambda: draft.translate(pid, pg, d.get("backend", "claude"), d.get("region")))))
            if what == "shorten":
                return self.send(200, dict(job=start_job(lambda: draft.shorten(pid, pg, d["region"]))))
            f, rep = pipeline.export(pid, pg)
            return self.send(200, dict(file=str(f), url=f"/api/project/{pid}/exports/{quote(f.name)}", report=rep))
        if m := re.fullmatch(r"/api/project/([\w.-]+)/exports/([^/]+)", path):
            f = project.folder(m[1]) / "exports" / m[2]
            if f.parent.resolve() != (project.folder(m[1]) / "exports").resolve() or not f.is_file():
                return self.send(404, dict(error="Not found"))
            return self.send(200, f.read_bytes(), "image/png" if f.suffix == ".png" else "application/json",
                             {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.name)}"})
        return self.send(404, dict(error="Not found"))


def serve(port=8211, open_browser=True):
    for p in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"No free port between {port} and {port + 19}")
    srv.daemon_threads = True
    url = f"http://127.0.0.1:{srv.server_port}/"
    print(f"Motthe is running at {url}\nProjects are saved in {project.HOME}\nStop it with Ctrl+C.", flush=True)
    if open_browser:
        import shutil
        import subprocess
        import webbrowser
        opener = shutil.which("wslview") or (shutil.which("explorer.exe") if "microsoft" in Path("/proc/version").read_text().lower() else None) \
            if Path("/proc/version").exists() else None
        try:
            subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) if opener else webbrowser.open(url)
        except OSError:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Everything is saved.")
