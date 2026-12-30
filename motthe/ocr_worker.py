"""Runs inside .venv-ocr. Finds text lines and reads them with Kraken. JSON on stdin, JSON on stdout.

{"image": path, "model": path, "mode": "segment"|"read", "lines": [{"id", "baseline": [[x,y],..], "polygon": [[x,y],..]}]}
"""
import json
import sys
import warnings

warnings.filterwarnings("ignore")


def main():
    job = json.load(sys.stdin)
    import torch
    from PIL import Image
    torch.set_num_threads(6)
    im = Image.open(job["image"]).convert("RGB")
    if job["mode"] == "segment":
        from kraken import blla
        s = blla.segment(im)
        out = dict(lines=[dict(baseline=[[int(a), int(b)] for a, b in l.baseline], polygon=[[int(a), int(b)] for a, b in l.boundary])
                          for l in s.lines if l.boundary and len(l.baseline) > 1])
    else:
        from kraken import rpred
        from kraken.containers import BaselineLine, Segmentation
        from kraken.lib import models
        net = models.load_any(job["model"])
        lines = [BaselineLine(id=l["id"], baseline=[tuple(p) for p in l["baseline"]], boundary=[tuple(p) for p in l["polygon"]])
                 for l in job["lines"]]
        seg = Segmentation(type="baselines", imagename=job["image"], text_direction="horizontal-lr", script_detection=False,
                           lines=lines, regions={}, line_orders=[])
        out = dict(lines=[dict(id=l["id"], text=r.prediction, conf=[round(float(c), 3) for c in r.confidences])
                          for l, r in zip(job["lines"], rpred.rpred(net, im, seg))])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    real, sys.stdout = sys.stdout, sys.stderr  # keep library chatter out of the answer
    import io
    buf = io.StringIO()
    sys.stdout, keep = buf, sys.stdout
    main()
    real.write(buf.getvalue()[buf.getvalue().index("{"):])
