# Automatic composition for Motthe

> **Now part of the app (2026-12-30).** The composer and the choice between wordings are in `motthe/typeset.py` and `draft.py`, results in
> `EXPERIMENTS.md`, E5. These files record the trial. `proof.py` and `measure.py` need the app as it was at commit 4401513.
> Still open from the list below: hyphenation, matching initials, blind reader checks, and a test on ten new folios.

The first milestone is to reproduce the visual fit of the 160v proof starting with unbroken English paragraphs and the page geometry. Freeze the wording for this test. The second milestone is to reach that standard from a fresh translation on unseen pages. Keep the current app as a control.

## Starting material

- Open [the comparison](compare.html) and toggle Current, Latin, Wording only and Latin opening. The right panel stays fixed. [Initial comparison](initials.png) shows the two treatments.
- The baseline is handwriting commit 05d50b6 and the local w211-160v project. The app detected a 36.2 px letter body. The glyph bank for this same page uses 34 px. Calibrate by measuring the scan and a known-size rendering with the same method before picking a permanent size threshold.
- [proof.py](proof.py) uses manually chosen wording and line breaks, the bank’s annotated baselines, small offsets on rows 5 and 8, and an explicit right edge. It samples up to 32 word drawings using the existing bank, searches combinations by rounded width, and adjusts word spaces. [measure.py](measure.py) includes a rough paragraph feasibility scorer for screening wording options. Its width ranges are optimistic, so use the actual renderer for acceptance.
- The English is an editorial trial. In particular, review “pray we merit” against “pray for us … that we merit”, the agency of the opening sentence, the uncertain abbreviation for Christ, and the request implicit in “may”. The first phrase continues the preceding page. Preserve existing reviewed text. Trials belong in separate outputs.

The scripts belong to the app at commit 4401513, when it still lived in a folder called handwriting. To recreate the trials, check that version out
beside this one, start it once and open the W.211 example, stop it with Ctrl+C, then run both scripts. They read that copy's own project, and their
assertions assume the original example settings and scan.

```sh
git worktree add ../motthe-trial 4401513
cd ../motthe-trial/handwriting
./run
PYTHONPATH=. .venv/bin/python ../shared/160v-fit/proof.py
PYTHONPATH=. .venv/bin/python ../shared/160v-fit/proof.py --incipit
```

## Independent work orders

Use separate branches or isolated experiment folders. Use the same frozen scans and baseline. Report per-page failures and show the worst cases. Each worker can start now.

1. **Page geometry** · Work from motthe/pipeline.py, slots and masks. Return ordered rows with a baseline, writable spans, target left and right rulings, protected pixels, and a role for each row. Distinguish ordinary, rubric-adjacent, initial-adjacent, terminal and unused rows. On 160v require runs of 3 + 2 + 6 rows. Put the red versicle at row 4 and the prayer at row 6. Preserve six blank rules by default. Compare annotated and detected baselines. Never expand an erase mask to fix a layout fault.
2. **Composer** · Extend motthe/typeset.py flow, _cost and draw in an experiment. Start with the trial paragraphs with internal line breaks removed, retaining only the two structural boundaries. Use dynamic programming over row, word position and optional hyphenation state. Penalize actual unfilled width, excessive spacing and consecutive hyphens. Match a final line to the source’s ending style. Reuse the chosen placements for drawing. Check ink masks before accepting a line. First try whole words, then dictionary hyphens with the visible hyphen measured. Avoid breaking names or splitting a ligature. The old scribe/render.py _split_point is only a reference for unmarked historical splits.
3. **Glyph alternatives** · Start with proof.py select. Expose a bounded list of narrow, typical and wide drawings of each word at one body height, using the actual crops and pair distances. Record ink footprints, letters, fallback counts and repeat costs. Cache variants. Compare 1, 4, 12 and 32 draws with identical text and breaks. Measure speed, fit and repeated shapes. Preserve spelling and readability. If needed test up to 2% horizontal adjustment as a separate experiment.
4. **Translation** · In a separate fixture, split the source by prayer and response. Offer 3–5 natural versions per unit with a literal gloss and protected facts. Never change checked English automatically. Score actual rendered widths, including narrow rows, then request a local revision only where needed. Compare faithful longer and shorter versions blind to fit. Use W.172/120 as a regression for loss of “three times”, “went apart” and “your own”. If no faithful version works, flag it or request explicit permission to use another ruled line.
5. **Initials** · Give each protected initial its letter, source word, occupied rows, and first English word. For matching letters consume the English first character exactly once. For mismatches compare a preserved Latin opening, an ornamental initial, and a separately labeled adaptation with a matching illuminated letter from the same volume if available. In the adaptation, preserve the frame and evidence of provenance. A matching letter must read naturally in the translation. Ask readers what word they read first.
6. **Evaluation** · Reserve at least ten new populated folios before tuning. Include end-of-prayer gaps, red rubrics, mismatched initials, full pages and an overlong passage. Use 160v as development and W.172/120 as a known regression. Test unchanged control, wording only, compositor only, both, then both plus glyph alternatives. Use the same text for each typography comparison. Count failures even when the tool declines to fit.

## Proposed acceptance criteria

- Zero unreported omissions, overflow, missing characters, clipped strokes, overlaps with artwork or changed pixels outside permitted masks. Compare the reconstructed text with the approved candidate, including initials and discretionary breaks.
- Match anchor rows and the original number of occupied lines in strict mode. Any extra rule is an explicit exception. Keep a common body height. Report measured size relative to the source.
- First target for ordinary lines is a right-edge error below one quarter of a letter body on 90% of lines. Measure against the intended span excluding a rubric. Report word-gap distributions, optically short punctuation, and terminal lines separately. Compare with the scribe's own variation.
- Blind reader checks come before adoption. At thumbnail scale ask which block looks like the Latin. At reading size ask readers to transcribe the first word and a dense line. Have a Latin reader independently check the meaning. Reject gains that come from losing content.
