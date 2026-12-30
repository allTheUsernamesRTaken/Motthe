# Motthe

Opens a scan of a manuscript page, takes the old writing out, and sets modern English in its place in a scribe's own
letters. Artwork, parchment and everything outside the regions you choose stay pixel for pixel as they were.

![Left: a page of Latin prayers in brown medieval handwriting beside a painted initial Q. Right: the same page with the Latin replaced by English in the same handwriting; the artwork is unchanged.](images/w211-160v-before-after.jpg)

*Left: the scan, Walters Art Museum, Ms. W.211, fol. 160v. Right: the page made with Motthe. The English is a modern composite, and its
translation has not been checked by an expert.*

## Run it

```
./run
```

This opens the app in your browser at http://127.0.0.1:8211. The first start sets up a private Python environment, which
needs Python 3.11 or newer and a network connection. After that it works offline. See [GUIDE.md](GUIDE.md) for how to use it.

Optional, for automatic line finding and reading (about 1.5 GB):

```
./run install-ocr
```

| Command | What it does |
|---|---|
| `./run scan.jpg` or `./run folder/` | open scans directly |
| `./run export PROJECT` | write a project's PNGs without the browser |
| `.venv/bin/python -m pytest -q tests` | tests |

## What is in here

| Path | What |
|---|---|
| `motthe/` | the app: region finding, ink removal, typesetting, projects, local server, interface |
| `scribe/` | the glyph bank and the first renderer (`python -m scribe --help`) |
| `assets/` | the packed glyph crops and the fallback font, so the app needs no scans |
| `experiments/` | records of finished trials; the app does not use them |
| `examples/` | example projects; their scans are fetched and checked by hash when first opened |
| `projects/` | your projects (not in Git) |

The letters come from Walters Art Museum Ms. W.211, a Book of Hours made in Bruges around 1440. All letters and
punctuation are the scribe's own strokes. Only digits come from a font, Missaali (SIL OFL 1.1), and are always marked.

[PROGRESS.md](PROGRESS.md) says what works and what does not. [EXPERIMENTS.md](EXPERIMENTS.md) has the measurements.

An exported page is a modern composite. Do not present it as the scribe's writing.
