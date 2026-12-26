# Experiments

## E1. Glyph bank, renderer and held-out comparison (2026-12-26)

**Result.** Letters cut from one page can set readable English in the same hand. One page is not enough for all of
English: it has 20 of 26 lowercase letters, 4 capitals and one punctuation mark. In a paragraph not chosen for
coverage, 95.7% of characters came from the original hand.

### Inputs

| Folio | Image | Role | Use |
|---|---|---|---|
| 160v | 000324 | development | only source of glyphs |
| 161r | 000325 | held-out, as assigned | **has no text**: blank page with the 161v miniature showing through |
| 162v | 000328 | held-out, added | real lines to compare with; role fixed before the image was opened |
| 160r | 000323 | protection control | hash checked, never edited, no glyphs taken |

- File variant: `_sap.jpg` (1800 px tall). It has about 19% more linear resolution than the 300 dpi TIFF, but is JPEG.
  Hashes for both are in `inputs/manifest.json`.
- Rights: the archive landing page says CC0. The W.211 description page still says CC BY-SA 3.0. Settle this before
  publishing derivatives.
- Access problems: two of three TIFF downloads were cut off over HTTP/2 and succeeded over HTTP/1.1.
- Same hand? 160v and 162v share the box-shaped a, the g tail, the ſt ligature and the joined do/co/be. 160r looks the
  same in paler ink. *Qualitative, by an AI agent; no palaeographer has checked it.* No pages were pooled.

### Labels

- 188 cells labelled on 11 lines: 151 clean, 32 usable, 5 rejected (paint, blots, flaking). 40 distinct forms.
- **Provenance: model-assisted.** An AI agent read the cut positions off ruler overlays. No human has verified them.
- Labelling time: about 6 minutes of agent wall-clock time, including one cleanup pass, plus a few later corrections.
  Human labelling time was not measured, because no human labelled anything.

### Coverage

| Inventory | Original glyphs | Absent |
|---|---|---|
| a-z | 20 of 26 | j k v w y z |
| A-Z | 4 of 26 (A O P V) | the rest |
| digits | 0 of 10 | the font draws 1-9 as roman numerals and has no 0 |
| punctuation (12 marks) | 1 (full stop) | comma and all others |

The six absent lowercase letters make up 6.3% of English letters (Lewand frequencies), so about 94% is the ceiling for
lowercase text from this page.

| Text | Letter choice | Original | Original or substitution | Character types |
|---|---|---|---|---|
| Sentence, written to include absent letters (55 characters) | modern | 83.6% | 83.6% | 15 of 21 |
| Same | scribal | 83.6% | 90.9% | 15 of 21 |
| Paragraph, UDHR Article 1 (141 characters) | modern | 95.7% | 95.7% | 21 of 24 |
| Same | scribal | 95.7% | 97.9% | 21 of 24 |

Spaces are not counted. Joined pairs count as original, one per letter. No character was dropped.

### Spacing and baseline

Gap = smallest white space between neighbouring letters in the minim zone, in source pixels.

| | Median | 5th to 95th percentile | Pairs outside the page's 5-95% range |
|---|---|---|---|
| Fol. 160v itself (113 pairs) | 0 | -1 to 4 | |
| Paragraph, raw labelled widths | 1.5 | 0 to 4 | 9 of 206 (all three texts) |
| Paragraph, fitted (default) | 1.0 | 0 to 1 | 0 of 617 (all three texts, all fitted versions) |

Fitted spacing is more uniform than the scribe's own. Baseline scatter of the crops is -2 to +2.3 px (5th to 95th
percentile), kept as it is on the page.

Width of three held-out lines, set in the same words. Composites: median over 20 seeds, range in brackets.

| | Line 6 | Line 8 | Line 9 |
|---|---|---|---|
| Original, fol. 162v (read by eye, about 3 px either way) | 610 | 621 | 601 |
| Original glyphs, modern letter choice | 610 (592-620) | 601 (590-623) | 607 (596-618) |
| Original glyphs, scribal letter choice | 586 (566-599) | 603 (589-620) | 593 (579-610) |
| Missaali font | 662 | 626 | 627 |

### Ink tone

Difference in median ink luminance between neighbouring letters, 0-255 scale. Composites: the paragraph over 20 seeds.

| | Median | 95th percentile |
|---|---|---|
| Fol. 160v itself | 2.6 | 8.8 |
| Random variant choice | 5.0 | 15.3 |
| Tone-coherent choice (default) | 2.3 | 8.9 |

Only the choice of crop changes. The pixels of a crop are never recoloured.

### Time

Bank build about 5 s. Median render, warm: about 10 ms for the sentence, 17 ms for the paragraph. A cold CLI call takes about
0.6 s. Laptop CPU (i7-14700HX), libraries capped at 2 threads.

### Qualitative observations

All of these are one AI agent's visual judgment, not a reader study.

- **Legibility.** The English is readable at 2x, with effort. i has no dot, so i, n, m and u differ only in the number of
  strokes: "beings" can read as "bemgs". The scribe's b can look like v ("born" as "vorn"), and l like u ("All" as "Au").
  Scribal letter choice is harder still, because w becomes uu.
- **Continuity.** Shape, scale, line pitch and texture match the held-out lines closely. Two things give the composite away:
  some edges are ragged, and t is cut short where its bar joined the next letter. Jumps in ink darkness were a third,
  before variants were chosen by tone.
- **Fallback letters** stand out through flat colour and smooth edges, w and T most of all.
- **Repeats.** g, h, f, A, P and V have one crop each, so repeats are identical ("brotherhood" has two equal h).
- **Red dabs.** The page's capitals carry a red stroke; fallback capitals do not.

### Mockup

The paragraph fits the six blank ruled lines of 160v with the scribe's 7 px word gap. It needs word breaks without
hyphens, which the scribe also uses (ali|menta). No pixel outside the mask changed, and the 160r file is unchanged. The
mask was set by an AI agent, not by a person.

### Failures kept

- `out/spacing_failures.png`: widest and tightest pairs, raw spacing included.
- Rejected crops, outlined in red in `out/bank_contact_sheet.png`: g over the painted frame, e with a later blot, flaked
  n and o, m with a green speck.
- Fixed on the way: the font maps 0 and ( ) to a placeholder box, first miscounted as covered. A first word gap of 9 px
  was 2 px too wide. The paragraph first needed seven lines.

### Not done in E1

No human check of labels or transcription, no legibility test with readers, no neural synthesis.

## E2. Extension bank from other folios (2026-12-26)

**Question.** E1 left j k v w y z, most capitals and the comma to the fallback font. Can real letters from the same
manuscript fill that gap, without neural synthesis?

**Result.** For lowercase, yes: all 26 letters now have an original crop. The E1 paragraph renders with 100% original
glyphs. Capitals reach 11 of 26 and punctuation 2 of 12 (full stop and colon). No comma was found.

| | 160v only (default) | Extended (`--bank extended`) |
|---|---|---|
| a-z | 20 of 26 | 26 of 26 |
| A-Z | 4 of 26 (A O P V) | 11 of 26 (A C D E I L O P S T V) |
| Sentence, original | 83.6% | 98.2% (only the comma falls back) |
| Paragraph, original | 95.7% | 100% |

- Pages: 180r, 182v (French prayers), 195v, 196r, 197r, 197v, 198r (litany), 169r, 170v, 172r, 173v, 174r (suffrages).
  They were picked from the catalog text, and each role was recorded in `inputs/roles.json` before the page was opened.
  195v, 170v, 173v and 174r supplied nothing: heavy show-through, or no new letters.
- Where letters came from: w "walburgis", z "elizabeth", k "katherina" and "karitas", y "moy", "loy", "dyaboli",
  v from numerals and "vin", colon after "esto", capitals mostly from 172r.
- 35 crops labelled: 18 clean, 15 usable, 2 rejected (an open v that reads as y or p, and an S broken up by show-through).
  Model-assisted, not human-verified.
- The default bank is still 160v only, so E1 stays reproducible. Every render reports letters per source folio.
- The shape that looks like w in "wus" is v joined to o ("vous"), so it was not labelled as w.

**Cautions**

- *Same hand?* The letterforms look the same to an AI agent, but these pages are 9 to 38 leaves from 160v and no
  palaeographer has checked. If the hands differ, the extended bank is a mix of hands.
- w and z have one crop each, and the top bar of z is faded.
- j is a long i from the end of numerals (ij) and from "prijes". The scribe had no separate letter j.
- L looks like I to a modern reader.
- Show-through is stronger on these pages, so ink extraction uses a higher threshold than on 160v.

- The archive server often stalled or returned errors 520 and 525. Downloads were resumed until each size and hash matched.

**Still absent:** B F G H J K M N Q R U W X Y Z, the comma, other punctuation, digits.

**Neural synthesis: not started.** A model would have only a few crops of this hand to learn capitals from, so more pages are
the better next source. No Slurm job was submitted.
