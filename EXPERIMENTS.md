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

## E3. Whole workflow, scan to English page (2026-12-26)

**Result.** A page goes from scan to finished PNG in the app. On text pages from three other manuscripts, opened for the
first time in the app, regions, reading order and protected areas came out usable without correction once the faults below
were fixed; on the page finished by hand, one region edge had to be moved. Text still needs a person.

All judgments of appearance and all readings are by an AI agent. No palaeographer or translator has checked them.

### Letter spacing

Mean distance between where a rule puts the next letter and where the scribe put it, over 113 pairs on fol. 160v. Side
bearings leave out the pair being tested.

| Rule | Mean error | 90th percentile |
|---|---|---|
| First renderer (tightest point within 1 px) | 0.81 px | 2.0 px |
| Equal white only | 0.79 px | 1.7 px |
| App: 3 parts usual side bearings, 1 part equal white | 0.54 px | 1.2 px |

### Full W.211 page: fol. 160v

| | |
|---|---|
| Regions, order, initial, both rubrics, six blank ruled lines | found automatically, none corrected |
| Letter size | 77% of the original hand |
| Original glyphs | 281 of 297 letters; 16 from the font (10 commas, J, L, W, an apostrophe) |
| Erased area still looking like ink | 0.001% |
| Pixels changed outside the regions, or in protected areas | 0 and 0 |
| Remaining warning | 3 px of the word "merit" cut at the region edge |

The transcription and English in the example are an AI agent's, not the machine draft.

### Pages outside the development set

Image numbers were picked blind and roles recorded in `inputs/outside.json` before opening.

**Test 1** (detection as of 5275937): W.173/131, W.166/151, W.188/201. All three gave readable drafts, but:
- part of the vine border on W.173 was erased, because the region reached into it and its whole width was cleared
- gold parts of initials were not recognised as paint and were damaged
- one slanted duplicate line made two English lines overprint
- pen flourishes made one box swallow a line of text

Fixes: erase only along written lines; find painted shapes by thickness, not colour alone; straighten or drop bad lines.

**Test 2** (af2b8a9): W.172/120, W.197/90, W.168/80, W.173/151. No artwork was damaged. Three faults:
- a catchword at the foot of W.197 was taken for text, so the last English line ran off the page
- hairlines of capitals were left as specks at line starts
- names came back without capitals from the translation

All three were fixed, and the pages were run again with no other change. W.173/151 is a blank leaf and was left alone.

**What a user had to do on W.172/120**, after those fixes:
1. Correct 7 of 19 transcription lines. Four were misreadings (F for f, *fuisti*, *tuis*, *peccatis*), three only different
   signs for an abbreviation.
2. Rewrite the English draft: it had missed *seorsum tribus vicibus* (went apart three times) and *tuis* (your own).
3. Drag the left edge of the region out by 22 px, to take in the tail of one capital. The app had marked the spot.

### Pages that must not change

| Page | Result |
|---|---|
| 160r, miniature with four lines of text | three text lines proposed, rubric protected; exported without English, identical to the scan |
| 161r, blank held-out page | nothing proposed; identical to the scan |
| W.173/151, blank leaf | nothing proposed; identical to the scan |

### Time

On the laptop CPU: find text 9 to 14 s, read 4 to 5 s, English draft 19 to 26 s (through the claude command), first render
about 6 s, later text edits 0.6 to 0.8 s.

### Without the OCR extra

The built-in line finder got 160v and W.188/201 right, missed two lines on W.172/120, and drew W.173/131 too wide. On the
miniature page it reports that it found no text.

## E4. No more font letters (2026-12-30)

**Result.** Every letter and punctuation mark the app sets now comes from strokes by the scribe of W.211. Only digits are
left to the font. Prompted by the font letters looking added.

| Page | Font letters before | After | Letter size before | After |
|---|---|---|---|---|
| W.211 fol. 160v | 16 | 0 | 77% | 75% |
| W.172 image 120 | 18 | 0 | 83% | 83% |

- **Sources.** Gospel readings and Passion (65v-75r) for sentence capitals, calendar (8r-12r) for names. Page ranges were chosen
  from the catalog text and set as development before opening. 53 crops added; 5 of them and 6 older ones rejected for show-through or cut edges.
- **New capitals:** F H J K M N Q R W Z, better A B C D G L P T V. J is the I of "Judas". K is written in red ink and set in brown.
- **L and B** are no longer replaced by the font. L still looks like I.
- **Stand-ins, reported as "substitution":** U uses V (one letter in this hand), X and Y use the small letter, comma and apostrophe
  are abbreviation hooks from the litany responses, the hyphen is an abbreviation stroke, and `;` `!` `"` are put together from strokes.
  `?` is the scribe's own, after "non bibam illum".
- Labels are model-assisted and not checked by a palaeographer. The calendar may be by another hand; its letters look the same to an AI agent.

## E5. Lines that fill the column (2026-12-30)

**Result.** The layout trial in `experiments/160v-fit` is now what the app does on any page, without hand-picked breaks.

Each word is drawn 32 times. Letter crops differ in width, so the drawings do too ("blessed": 136 to 153 px). Line breaks, drawings
and word gaps are chosen together so that lines end at the margin. Gaps aim at 7 px, the scribe's median, within 5.6 to 12.
Letter size is weighed against evenness, and a ruled line the scribe left blank is used only if it pays off.

Same English and same letters, old layout against new. "At the margin" = within a quarter of a letter height, lines that close a
paragraph not counted.

| Page | Letter size | Lines at the margin | Extra ruled lines |
|---|---|---|---|
| W.211 fol. 160v, old wording | 75% to 84% | 5 of 9 to 8 of 9 | 1 to 1 |
| W.211 fol. 160v, wording of the trial | 89% to 92% | 7 of 9 to 7 of 8 | 1 to 0 |
| W.172 image 120 | 83% to 88% | 12 of 18 to 17 of 18 | 0 |
| W.173 image 131 | 78% to 83% | 10 of 20 to 17 of 20 | 0 |
| W.166 image 151 | 73% to 81% | 7 of 13 to 14 of 14 | 0 |
| W.168 image 80 | 79% to 86% | 11 of 13 to 14 of 14 | 0 |
| W.197 image 90 | 100% to 77% | 3 of 9 to 6 of 6 | 4 to 1 |

W.197 is the exception on size: large letters there meant ragged lines and four extra rows. *Letter size* can be set by hand.
The balance between size and evenness was tuned on these same pages, so they are not an independent test.

**Wording.** Drafts now ask for three complete translations, set each in the real letters and keep the best. If that is still under
88%, a second request asks for tighter ones. One run each: W.172 96%, fol. 160v 76%. The other wordings stay on offer. A tighter wording can
lose nuance ("went apart" became "alone"), so the text still needs a reader.

**Also fixed.** Touching letters in a red heading could be taken for a painted initial, leaving the rest of the word unprotected.
Proposals on 11 real pages are unchanged by the fix.
