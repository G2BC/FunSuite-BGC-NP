# T747 · Web: the About page's annotator list does not mention ConTP (found by T541's agent)

**Status:** done (branch t729-t731-web-small-batch, the `fix(web)(T747)` commit; measured in headless Chrome 157 at 1280 and 390 px, light and dark, before and after: the page's text held ConTP 0 times and 6 after, one encyclopedia row, no sideways page scroll; the guideline block pins the entry, the licence words against NOTICE and the DOI with 17 mutants; not read by a screen reader)

**Feature:** About page (`#/pipeline`)

Web, phase 1 · effort S · depends on: T540, T541 · found by T541's agent, 2026-11-07

## Why this card exists

The About page (`pages/AboutPipelinePage.tsx`) lists the tools FunSuite wraps (the encyclopedia: step, category, method, role, `wrapped` / `heuristic`, a status note, the citation and DOI) and names the annotators of BGC Annotate in a paragraph.
ConTP 1.0.0 (T540, the user's answers of 2026-10-29: a default annotator, its nearest TC prototype a vote for the role `transport`, under the non-commercial "ConTP Research and Non-Commercial License") was in neither. Measured on the base,
headless Chrome 157, 1280 and 390 px, light and dark: the About page's text holds `ConTP` 0 times (`TargetP` once, `TCDB` once). A reader of the About page, the page that is meant to say what runs and under what licence, would not learn
that a default annotator is limited to non-commercial use.

## Task card

Add ConTP to the About page's own data like the virulence tools' (T687): an encyclopedia entry (`ConTP 1.0.0 (annotator contp)`, BGC Annotate, `wrapped`, the method, the role as a vote and no "not a transporter" output, a status note with
the licence words of `NOTICE`, the citation and DOI `10.1038/s42003-026-11044-8`), and a clause for it in the paragraph of annotators beside TCDB. The web spells no switch of its own (T527): the status note names the launcher's box
("Vote for transporters with ConTP"), not `--no-contp`. Pin it in `frontendGuidelines.test.mjs` with mutants, and keep the page's other pins that quote the paragraph in step.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web)(T747): list ConTP, a default annotator under a non-commercial licence, on the About page`

## Outcome

*2026-11-07, branch t729-t731-web-small-batch.*

`pages/AboutPipelinePage.tsx`: the entry `ConTP 1.0.0 (annotator contp)` (step BGC Annotate, category Transporter Prediction, `wrapped`: upstream's own model code and released checkpoints in `funsuite-contp`, downloaded by `funsuite setup` after a printed
notice, never shipped; "a vote, beside a TCDB call and a Pfam transporter family, for the role transport of a gene that already has a transport class or reference; no 'not a transporter' output; it sets no role and no evidence level alone";
"under the ConTP Research and Non-Commercial License: research, teaching and internal evaluation are permitted, commercial use is not without the authors' authorisation"; on by default, the launcher's box leaves it out; Feng et al. (2026) Commun. Biol.,
10.1038/s42003-026-11044-8) and the clause "(DIAMOND against TCDB, and the nearest TC prototype of ConTP 1.0.0, run locally: a vote for the role transport that sets no level)" in the paragraph of annotators. The words of the licence are `NOTICE`'s
(research, teaching and internal evaluation; commercial use needs the authors' written authorisation) and the test reads `NOTICE` and fails when it stops saying them or the DOI. Measured after: the text names ConTP 6 times at 1280 and 390 px, light and dark,
one encyclopedia row (inside the page's labelled scroll region), no sideways page scroll. The T253-era pin of the paragraph's exact words moved with the clause.

`frontendGuidelines.test.mjs`: a T747 block (the entry's step, status, category, method, role words, licence words, set-up and launcher words, citation and DOI, the paragraph's clause, and NOTICE as the source of the licence and the DOI; 17 mutants).
