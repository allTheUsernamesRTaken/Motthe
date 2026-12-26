# Scribal handwriting renderer

Sets new English text in the hand of one manuscript page, using letters cut from the photograph. Letters the page
does not have are drawn in a licensed historical font, and every such letter is reported.

Source: Walters Art Museum, Ms. W.211, Book of Hours, Bruges, ca. 1440, fol. 160v.

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m scribe fetch         # inputs and font, checked against pinned SHA-256
.venv/bin/python -m scribe build-bank    # bank/bank.json and bank/crops/
.venv/bin/python -m scribe render --text "Your text here." --seed 1 --out out/mine
.venv/bin/python -m scribe examples      # fixed test texts, alphabet sheet, reports/coverage.json
.venv/bin/python -m scribe compare       # out/comparison_sheet.png (run examples first)
.venv/bin/python -m scribe mockup        # paragraph on the blank ruled lines of fol. 160v
.venv/bin/python -m pytest -q tests
```

`render` writes, per method, a PNG and a JSON that lists the source crop or fallback for every character. The
authentic method also writes an `_overlay.png` with each glyph boxed by status:

| Status | Meaning |
|---|---|
| original | crop of the same letter |
| ligature | crop of a pair the scribe wrote joined (be, ce, co, de, do, fe, ffi, ſt, ſſ) |
| substitution | crop of another letter by scribal convention (u for v, i for j, uu for w, et sign for &) |
| fallback | Missaali font (SIL OFL 1.1) |
| missing | in neither; drawn as an empty box |

`--bank extended` adds letters from other folios of the same manuscript (all of a-z, 11 capitals, colon). The default uses
fol. 160v only. Whether the hand is the same on those folios has not been checked by a palaeographer.

`--orthography scribal` turns on long s, round r and the substitutions. The default, `modern`, does not.
The same text, seed and options always give the same pixels.

Images, crops and renders stay out of Git. `inputs/manifest.json` has sources, hashes and page roles.
Results are in `EXPERIMENTS.md`, current state in `PROGRESS.md`.

Rendered text is a modern composite. Do not present it as the scribe's writing.
