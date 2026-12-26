# Progress

**State (2026-12-26):** first milestone done on CPU: glyph bank, CLI, coverage report, comparison sheet, mockup.

- Latest commit: see `git log -1`. Milestone commit subject: "Glyph bank, renderer and held-out comparison".
- Ran: `fetch`, `build-bank`, `examples`, `compare`, `mockup`, `pytest` (12 passed).
- Slurm jobs: none submitted.

## Artifacts (not in Git, rebuilt by the commands in README.md)

| Path | What |
|---|---|
| `out/comparison_sheet.png` | original lines against renders |
| `out/alphabet_coverage.png` | every letter, digit, mark, alternate and ligature with its status |
| `out/{sentence,paragraph}_{font,authentic,authentic_scribal}.png` | one output per method, with `.json` and `_overlay.png` |
| `out/mockup_160v_region.png`, `out/mockup_mask_160v.png` | page mockup and its mask |
| `out/spacing_failures.png`, `out/bank_contact_sheet.png` | failure examples, all crops |
| `reports/coverage.json`, `reports/mockup.json` | numbers (in Git) |

## Open points

- 161r, the assigned held-out folio, has no text. 162v was added for the held-out comparison.
- No human has checked the labels, the transcription of 162v or the mockup mask.
- Rights: CC0 on the archive page, CC BY-SA 3.0 on the W.211 page.

## Next

Look for j k v w y z, more capitals and a comma on other text pages of W.211, as a separate bank with its own folio role.

Next command: `.venv/bin/python -m scribe fetch && .venv/bin/python -m scribe build-bank && .venv/bin/python -m pytest -q tests`
