"""Command line: python -m scribe <command>."""
import argparse
import json
import time
from pathlib import Path

from .imaging import ROOT


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scribe", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch", help="download and verify inputs and font")
    p.add_argument("--all", action="store_true", help="also the unused 300 dpi TIFF variants")
    p = sub.add_parser("build-bank", help="cut the glyph bank from the development folio")
    p = sub.add_parser("render", help="render a string")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--file", type=Path)
    p.add_argument("--method", choices=["authentic", "font", "both"], default="both")
    p.add_argument("--bank", choices=["160v", "extended"], default="160v", help="extended: also glyphs from other folios")
    p.add_argument("--orthography", choices=["modern", "scribal"], default="modern")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--width", type=int, default=600, help="text width in source pixels (the written space is about 600)")
    p.add_argument("--breaks", choices=["word", "scribal"], default="word", help="scribal: also break inside words, no hyphen")
    p.add_argument("--spacing", choices=["fitted", "advance"], default="fitted", help="advance: raw labelled widths")
    p.add_argument("--tone", choices=["coherent", "random"], default="coherent", help="how variants are chosen by ink darkness")
    p.add_argument("--background", choices=["parchment", "transparent"], default="parchment")
    p.add_argument("--out", type=Path, required=True, help="output prefix")
    p = sub.add_parser("examples", help="render the fixed evaluation texts and write the coverage report")
    p.add_argument("--out", type=Path, default=ROOT / "out")
    p = sub.add_parser("compare", help="comparison sheet against the original hand")
    p.add_argument("--out", type=Path, default=ROOT / "out")
    p = sub.add_parser("mockup", help="write the paragraph into the blank ruled lines of fol. 160v")
    p.add_argument("--out", type=Path, default=ROOT / "out")
    a = ap.parse_args(argv)
    t = time.perf_counter()
    if a.cmd == "fetch":
        from .fetch import fetch
        fetch(a.all)
    elif a.cmd == "build-bank":
        from . import bank
        bank.build()
        bank.build_extension()
        bank.pack_crops()
        bank.contact_sheet(ROOT / "out" / "bank_contact_sheet.png")
        bank.contact_sheet(ROOT / "out" / "extension_contact_sheet.png", extension=True)
    elif a.cmd == "render":
        from . import render as R
        text = a.text if a.text is not None else a.file.read_text().strip()
        for m in ("font", "authentic") if a.method == "both" else (a.method,):
            t0 = time.perf_counter()
            img, items, rep = R.render(text, m, a.seed, a.width, a.orthography, a.background, a.breaks, a.spacing, a.tone, a.bank)
            rep["render_seconds"] = round(time.perf_counter() - t0, 4)
            a.out.parent.mkdir(parents=True, exist_ok=True)
            stem = f"{a.out}_{m}" + ("_scribal" if m == "authentic" and a.orthography == "scribal" else "")
            img.save(f"{stem}.png")
            if m == "authentic":
                R.overlay(img, items).save(f"{stem}_overlay.png")
            Path(f"{stem}.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n")
            c = rep["coverage"]
            print(f"{stem}.png  original {c['fraction_original']:.1%}  {c['by_status']}  not original: {c['not_original']}"
                  if m == "authentic" else f"{stem}.png  all characters from the font")
    else:
        from . import evaluate
        getattr(evaluate, a.cmd)(a.out)
    print(f"{a.cmd}: {time.perf_counter() - t:.2f} s")


if __name__ == "__main__":
    main()
