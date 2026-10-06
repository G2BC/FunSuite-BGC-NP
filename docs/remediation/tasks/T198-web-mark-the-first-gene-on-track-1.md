# T198 · Web: mark the BGC's first gene on Track 1, the gene the captain's orientation is judged against (found in T193; a proposal, not requested)

Phase 5 · effort S · depends on: T193 (the orientation views), T196 (which genes count as the BGC's genes: its answer decides which gene this card marks; do not start before the user has chosen) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-06, after T193)

T193 says, in the BGC Explorer, the dashboard, the Mobilome tab and on Track 2, whether the nearest candidate captain is oriented like the BGC's first gene, and names that gene (`first_gene_id`, a button in the Mobilome tab that opens it in the gene panel). Track 1, which draws the BGC's genes, does not show which one it is: a reader who sees "Oriented like the BGC's first gene (AFUA_6G00690)" has to find the gene in the arrows or in the table. The first gene is a fact the report records (`nearest_captain.first_gene_id` and `first_gene_strand`), so marking it needs no new data.

## Task card

**T198 · Mark the first gene of the nearest captain on Track 1** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (`GeneArrow`, the legend), `web/src/utils/captainOrientation.ts` (it already returns `firstGeneId`), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Draw a mark on the gene whose `locus_tag` is the nearest captain's `first_gene_id`: a cue that is not colour alone and follows T174 / T181 (a class pair, a width in CSS px with `vectorEffect="non-scaling-stroke"`, `paintOrder`, no hex attribute, and not the selected gene's outline: the two states can be on one gene, so the cues must tell them apart), with its words in the gene's popover and accessible name ("First gene of the BGC for the nearest captain AFUA_...: + strand, oriented like it") and one legend entry. Only when the report records the first gene; nothing for an older report, never a guess at "the first gene" from the coordinates.
2. Measure: contrast of the mark in both themes, the selected-and-first gene, the keyboard ring of a first gene (T181's `SvgFocusRing` rules), 1280 / 390 / 320 px, every element's rect on the BGC page base vs branch 0 moved for a BGC with no captain.
3. Extend the guideline test (a scan with a mutant per rule, as T193's).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8198 --no-browser   # RESULTS = a copy of a report consolidated with --captain-max-distance-bp 100000000
```

Done when: the first gene is marked on Track 1 wherever the report records it, distinguishable from the selected gene without colour, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `feat(web): mark the BGC's first gene on Track 1 when a captain's orientation is judged against it`
