# Progress

**State (2026-12-30):** Motthe runs from this repo alone. Start it with `./run`. Nothing is running in the background.

## What works

- Open scans or folders, several pages per project. Autosave, undo, reopen.
- Automatic proposals for regions, reading order, lines, blank ruled lines, painted initials and rubrics, all editable.
- Transcription drafts on this computer (Kraken), English drafts through the `claude` command, or typed text with neither.
  Machine drafts, edited text and checked text are marked differently. Uncertain letters and readings are shown.
- Ink removal that keeps ruling, grain and show-through. English in the scribe's letters, in the ink colour of the page.
- Lines that fill the column like the scribe's: letters and word gaps are chosen together, blank ruled lines are left alone
  unless needed (E5). English drafts come in several wordings, and the one that sits best is kept.
- Warnings for overflow, small letters, cut words, font letters, missing characters and leftover strokes.
- Full-size PNG export. It is read back and refused if any pixel outside the regions changed.

Checked by 29 tests (`.venv/bin/python -m pytest -q tests`) and 17 steps in a real browser (`tests/browser_check.py`).

## What still needs a person

- Transcription and English. On the outside test page 4 of 19 lines had misreadings, and the draft lost two details.
- Shortening. English runs longer than abbreviated Latin, so letters often end up at 77 to 88% of the original size.
  On fol. 160v a wording fitted by hand reaches 92%, the automatic draft 76%.
- Some artwork. Small gold initials and line fillers can be boxed only in part. Check the red boxes before exporting.
- Readings, translations and glyph labels in this repo come from an AI agent. No expert has checked them.

## Known weak spots

- Only digits still come from the font. X, Y and U use another letterform by the scribe; comma, apostrophe and hyphen are
  abbreviation strokes moved into place; `;`, `!` and `"` are put together from strokes. Reports count these as "substitution".
- L looks like I to a modern reader, and I and J are one letter in this hand. K, W and Z have one crop each.
- i, n, m and u look alike in this hand, so words such as "times" take a moment to read.
- The letters suit textura pages. On other scripts the workflow runs, but the style will not match. Not tested.
- Only pages of about 1200 x 1800 px were tested. Much larger scans would enlarge the glyph crops and look soft.

## Where things are

| Path | What |
|---|---|
| `out/app/*.png` | scan and facsimile side by side |
| `projects/w211-160v/exports/`, `projects/w172-120/exports/` | full-page exports with reports |
| `examples/` | the two example projects (in Git) |
| `EXPERIMENTS.md`, section E3 | tests, failures, exact manual steps |

`out/` and `projects/` are not in Git. `./run export w211-160v w172-120` writes the exports again.
`assets/glyphs.zip` (0.5 MB of letter crops) is in Git on purpose: without it the app could not start without the archive.

## Blockers

- `ssh tiramisu` does not resolve from this machine. No Slurm job was submitted, and nothing needed one.
- The Walters archive is often down. Examples then cannot fetch their scans on a new machine. The app says what to do.

## Next

Real capitals are done (E4). Next: complete boxes for small gold initials and line fillers, and a check of the labels and readings by an expert.
