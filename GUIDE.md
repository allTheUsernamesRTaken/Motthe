# Using Motthe

Start it with `./run`. It opens http://127.0.0.1:8211 in your browser. Stop it with Ctrl+C. Everything is saved as you work.

## From scan to facsimile

1. **Open a page.** Use *Open scans*, *Open a folder*, drop files in, or type a path. JPEG, PNG, TIFF, WebP and BMP work.
   Two examples are ready on the start screen.
2. **Find text and artwork.** Blue boxes are text regions, numbered in reading order. Red boxes are protected artwork and
   yellow ones are red-ink headings, both kept as they are. Pink lines mark written lines, dashed ones blank ruled lines.
3. **Read the source text.** Letters the reader was unsure of are highlighted. Click a line to see it enlarged, then
   correct it. You can also type or paste the text, several lines at once.
4. **Draft the English**, or type or paste it. A draft is written in several wordings; the one that fits the lines best is used,
   and the rest are under *other wordings*. Compare them with the source: a shorter one may say less. The note under the box says how many characters fit at full size.
5. **Look at the result** on the right and fix what is marked. Click a warning to jump to its place.
6. **Export PNG.** The file has the size of the scan. A JSON report with the same name is saved beside it.

Steps 3 and 4 are drafts. Use *Mark checked* when you have compared a text with the page. Checked regions are left alone
when you draft again.

## Correcting the page

| To do this | Do this |
|---|---|
| Move or reshape a box | click it, then drag it or its corners (Alt-drag a corner for a slanted shape, double-click an edge for a new corner) |
| Add a region or protected area | *Draw text region* (R) or *Draw protected area* (P), then drag |
| Delete a box | select it and press Delete |
| Fix a line | drag it up or down, or drag its ends. Only writing along these lines is erased |
| Give the English more room | *Add blank line below* |
| Change the reading order | arrows in the list |
| Keep a region as it is | tick *Leave as it is*. A region without English also stays unchanged |
| Undo | Ctrl+Z |

## Warnings

| Warning | What helps |
|---|---|
| Does not fit | shorten the English, add a blank line, or use *Make it shorter* |
| Letters are set at ...% | the same; the text fits, but smaller than the original writing |
| Touches a protected area or the region edge | move the box, or change a word |
| A stroke of the original writing runs past the region edge | drag the edge outwards |
| Letters come from the font | only digits do; write the number as a word |
| No glyph | nothing available can draw this character; use another |

## Optional helpers

- **Finding and reading lines** gets much better with `./run install-ocr` (Kraken with the CATMuS medieval model, about
  1.5 GB, runs on this computer). Without it a simpler line finder is used and you type the text.
- **English drafts** use the `claude` command if it is installed and logged in. This sends the transcription, not the
  picture, to Anthropic. Without it, type or paste the English.

## Files

A project is a folder in `projects/`: `project.json` with all text, shapes and settings, the scans in `pages/`, and results in
`exports/`. Copy the folder to move or back up a project. Set `MOTTHE_PROJECTS` to keep projects elsewhere.
