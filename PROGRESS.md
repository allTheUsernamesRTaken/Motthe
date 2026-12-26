# Progress

**State (2026-12-26):** first milestone done on CPU, plus one coverage extension. Nothing is running.

- Latest commit: see `git log -1`. Milestone: `d11abaa`. Extension bank: `255e2f6` and later.
- Ran: `fetch`, `build-bank`, `examples`, `compare`, `mockup`, `pytest` (14 passed).
- Slurm jobs: none submitted. No job IDs.

| Result | 160v only | Extended bank |
|---|---|---|
| Lowercase letters with an original crop | 20 of 26 | 26 of 26 |
| Capitals | 4 of 26 | 11 of 26 |
| Test sentence, original glyphs | 83.6% | 98.2% |
| Test paragraph, original glyphs | 95.7% | 100% |

## Artifacts (not in Git, rebuilt by the commands in README.md)

| Path | What |
|---|---|
| `out/comparison_sheet.png` | original lines against renders |
| `out/mockup_160v_region.png`, `out/mockup_160v_region_extended.png` | page mockups; mask in `out/mockup_mask_160v.png` |
| `out/alphabet_coverage.png`, `out/alphabet_coverage_extended.png` | every letter, digit, mark, alternate and ligature with its status |
| `out/{sentence,paragraph}_{font,authentic,authentic_scribal,authentic_extended}.png` | one output per method, with `.json` and `_overlay.png` |
| `out/spacing_failures.png`, `out/bank_contact_sheet.png`, `out/extension_contact_sheet.png` | failure examples, all crops |
| `reports/coverage.json`, `reports/mockup.json`, `reports/mockup_extended.json` | numbers (in Git) |

## Blockers

- `ssh tiramisu` fails from this machine: the host name does not resolve. Nothing here needed the cluster.
- The archive server is unreliable (stalls, errors 520 and 525). `fetch` stops on a failed download; run it again.

## Open points for a person

- 161r, the assigned held-out folio, has no text. 162v was added for the held-out comparison.
- No human has checked the glyph labels, the transcription of 162v or the mockup mask.
- Is the hand on the extension pages the same as on 160v? It looks so, but a palaeographer should say.
- Rights: CC0 on the archive page, CC BY-SA 3.0 on the W.211 page.

## Next

1. A human check of the 188 + 35 labels, using the two contact sheets.
2. More pages for the capitals B F G H J K M N Q R U W X Y Z, if they are wanted.
3. Contextual alternates or an OpenType export, only after the check.

Next command: `.venv/bin/python -m scribe fetch && .venv/bin/python -m scribe build-bank && .venv/bin/python -m pytest -q tests`
