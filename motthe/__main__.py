"""./run                 start the app
./run SCAN            start the app with a scan or a folder of scans
./run export ID       write the PNGs of a saved project without the app
./run install-ocr     add automatic line finding and reading
"""
import subprocess
import sys

from . import project, server


def main():
    a = sys.argv[1:]
    if a and a[0] in ("-h", "--help"):
        print(__doc__)
    elif a and a[0] == "install-ocr":
        import hashlib
        import urllib.request
        from .detect import MODEL
        py = project.ROOT / ".venv-ocr"
        if not (py / "bin/python").exists():
            subprocess.run([sys.executable, "-m", "venv", str(py)], check=True)
        subprocess.run([str(py / "bin/python"), "-m", "pip", "install", "-r", str(project.ROOT / "requirements-ocr.txt")], check=True)
        want = "227d10f15a936c2492105b7796a6152647c742f248af117856f417008eadbc9c"
        if not MODEL.exists() or hashlib.sha256(MODEL.read_bytes()).hexdigest() != want:
            MODEL.parent.mkdir(exist_ok=True)
            print("Downloading the CATMuS medieval model")
            data = urllib.request.urlopen("https://zenodo.org/api/records/21488839/files/catmus-medieval-1.6.0.mlmodel/content", timeout=300).read()
            if hashlib.sha256(data).hexdigest() != want:
                raise SystemExit("The model download is damaged. Try again.")
            MODEL.write_bytes(data)
        print("Automatic reading is ready.")
    elif a and a[0] == "export":
        from . import pipeline
        for pid in a[1:]:
            for pg in project.load(pid)["pages"]:
                f, rep = pipeline.export(pid, pg["id"])
                print(f, f"| changed {rep['changed']} px, outside the regions {rep['export']['changed_outside_regions']}")
    else:
        flags = [x for x in a if x.startswith("--")]
        port = next((int(x.split("=")[1]) for x in flags if x.startswith("--port=")), 8211)
        paths = [x for x in a if not x.startswith("--")]
        ids = [project.open_path(x) for x in paths]
        if ids:
            print("Opened as", ", ".join(ids))
        server.serve(port, "--no-browser" not in flags)


if __name__ == "__main__":
    try:
        main()
    except project.ProjectError as e:
        raise SystemExit(str(e))
