# T695 · Web: self-resistance and clinical antifungal resistance, told apart in words

**Status:** in progress (wip checkpoint on t695-web-resistance-panel: DONE the helper (annotationRecord.ts resistance section), ResistanceCandidates.tsx, the wiring (card, gene table column, drawer, step page value and overview column), the About page rows and card 5, README rows, resistance.records.json (real Af293 + derived), annotationRecord.test.mjs (resistance checks + 41 mutants) and resistanceRender.test.mjs (12 tests), existing pins updated; LEFT: the T695 block of frontendGuidelines.test.mjs (T281 FIELDS, forbidden-phrase scan over web/src, mutants), docs/bgc_annotate.md section, CLAUDE.md note, full web test + build, headless-Chrome render at 1280 and 390 px light and dark, final Status and Outcome)

**Feature:** Web · BGC Annotate step page, BGC panel and the About page

The wording card for the R-track. On a human-pathogen genome this is not cosmetic: the same word names two
different phenomena, and one of them has clinical meaning.

## Why this card exists

A resistance annotator run on *A. fumigatus* will surface CYP51A and the ABC/PDR and MFS pumps for reasons that
have nothing to do with any cluster's product. A reader must never be able to take a BGC self-resistance
candidate for a clinical antifungal-resistance call, or the reverse.

## Evidence

`resistance_review.md` §5.1–§5.4, §10.4:

- **BGC self-resistance** (a cluster carrying a resistant copy of its own product's target) and **clinical
  antifungal resistance** (CYP51A point mutations and TR34/L98H-type promoter tandem repeats, echinocandin FKS1
  hotspot mutations, efflux-pump overexpression, 5-FC/FUR1) are different phenomena with different evidence.
- FunSuite computes **neither** clinical resistance nor mode of action: R3 is not computable, and no clinical
  resource is in the module (T689 D4).
- Efflux pumps are both the commonest real fungal self-protection mechanism and the commonest meaningless hit;
  FunSuite annotates them as **transport**.

## Task

1. The BGC panel gains a **Resistance candidates** section listing T694's block: gene, BUSCO model, copy
   counts, distance to the region boundary and, where present, the documented target family with its compound,
   species and reference link. Empty is rendered as **"No resistance candidate"**, and `not_assessable` as
   **"Not assessable — single-sequence input"**, never as a negative.
2. **A standing clarification sentence** wherever the section appears: *"Self-resistance candidates concern a
   cluster's own product. They are not antifungal-susceptibility predictions and say nothing about clinical
   resistance."* The sentence is a tested string, not a free-text comment.
3. Wording table, fixed in `utils/annotationRecord.ts` and checked by `annotationRecord.test.mjs`:

   | Thing | The page's words |
   |---|---|
   | `self_resistance_candidate` | Duplicated conserved gene in this cluster (self-resistance candidate) |
   | `bgc_colocation` | Conserved single-copy gene in this cluster |
   | `bacterial_amr_model_hit` | Matches bacterial AMR profile `<name>` (Resfams; bacterial model set) |
   | `target_family` present | Configuration documented for `<compound>` in `<species>` |

4. **Forbidden strings, enforced by a test:** no generated sentence may contain "resistant to", "antifungal
   resistance", "confers resistance" or "mechanism of action" anywhere in the R-track output.
5. The About page's tool table gains HMMER 3.4 and the BUSCO datasets with their integration status, and
   records that FunARTS is **not integrated**, with one sentence of reason — so the decision is visible to a
   user, not only to the board. Kept in sync with `README.md`.

## Files

`web/src/utils/annotationRecord.ts`, `web/src/pages/BgcAnnotatePage.tsx`,
`web/src/components/` (the BGC panel), `web/src/pages/AboutPipelinePage.tsx`,
`web/src/tests/annotationRecord.test.mjs`, `web/src/tests/resistance.records.json`, `README.md`.

## Acceptance

A BGC with a candidate renders the section with the clarification sentence; a single-sequence run renders "Not
assessable — single-sequence input"; a `bacterial_amr_model_hit` renders the Resfams wording and never the word
"resistance gene"; the forbidden-string test passes; `npm --prefix web test` and `npm --prefix web run build`
pass.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T685 is board **T695**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Open before this card runs: board decision 73 (T629, T630, "Focus on data").** Since 2026-11-01 a page shows data first: a tool that FAILED keeps one short line, and "not requested", "not computed" or method sentences are not on the page (a tooltip or the About / How to Use page keeps what is worth keeping). The pack was written without that decision, and item 1's "Not assessable — single-sequence input" and "No resistance candidate" and item 2's standing clarification sentence are that kind of sentence. Ask the user which applies here: decision 73 as it stands (the data on the page, the explanation in a tooltip and on the About page) or an exception for this panel.

Since decision 79 (T689 D4) clinical antifungal resistance is card T697, planned and not built: the About page says FunSuite does not annotate it, not that it is coming.

## Decided

Decision 80 (the user, 2026-11-05): **decision 73 stands for this panel.** "Not assessable: single-sequence input", "No resistance candidate" and the clarification that self-resistance is not antifungal susceptibility go in a tooltip and on the About page; the page shows the candidates as data; a tool that failed keeps its one short line.

## Outcome

(empty until the card is run)
