# T695 · Web: self-resistance and clinical antifungal resistance, told apart in words

**Status:** done (t695-web-resistance-panel, the branch's final commit on vr-pack-wave9; the cluster's Resistance candidates, the gene table's Resistance column, the drawer's term and rows, the step page's value and overview column, the About page's rows and card, under the user's decision 80 (decision 73 stands); web tests 2,863 run, 2,845 passed, 0 failed (71 new), build green, headless-Chrome render at 1280 and 390 px, light and dark, over real Af293 datasets and two derived ones: no sideways scroll, lowest text contrast 6.98:1, every text at 12.33 px or more; unit tier 12,138 passed, 2 timing-dependent failures that pass alone; not verified: keyboard-only access to the tooltips, a real run with a matched panel family or a Gene Prediction run of T694, see Outcome)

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

**Built.** `web/src/utils/annotationRecord.ts` is the one reader of `GeneAnnotation.self_resistance` (`geneSelfResistance`), `BgcAnnotationSummary.resistance_candidates` (`bgcAnnotation(...).summary.resistanceBlock`) and `metadata.reconciliation.resistance` (`resistanceRun`); the T281 scan lists the three fields, and a view property is `resistanceBlock`, never `resistance`. The card's wording table (item 3), the standing clarification (item 2), "No resistance candidate" and "Not assessable — single-sequence input" are constants there and `annotationRecord.test.mjs` parses all of them from this card. `components/annotation/ResistanceCandidates.tsx` draws: the cluster's **Resistance candidates** (one block for each candidate gene: level, BUSCO marker and dataset, copies in the assembly / in the cluster / outside every BGC with the outside copies' locus tags, distance to the nearer boundary and the genes between, the core extent only when the record says it, and, only where the panel matched, the documented family with one line for each case: "Configuration documented for <compound> in <species>", the kind of evidence in the record's own words, the reference as DOI and PubMed links); the gene table's **Resistance** column (a candidate, or a bacterial AMR profile in the card's Resfams words; a co-location is the drawer's alone); the drawer's **Resistance** term and the rows behind it in the existing evidence-rows table (the marker's OrthoDB description stays in the row's own label, "OrthoDB group: ...", never the gene's function); the step page's value (`Resistance candidates: 17 candidate genes in 14 clusters`, `0`, or `not assessable`: undefined is never 0); and a "Resistance candidates" column of the overview table (drawn only when a cluster has one). Under decision 80 the heading's tooltip is the standing sentence, the value's tooltip is the state in the card's words, the producer's recorded reason, the clusters with no candidate, the candidates whose panel was not read and the standing sentence (the same words in an `sr-only` description), and the family block's tooltip is the record's own `documented_words` and the panel's claim: none of them is a sentence of the page. **About page:** HMMER 3.4 via pyhmmer (`wrapped`), the BUSCO odb12.2 datasets (`heuristic`: BUSCO's own program is not run), the self-resistance rule (`heuristic`, constants provisional until T696, the panel `proposed` for the PI to review), Resfams (`wrapped`, run by antiSMASH) and **FunARTS `not integrated`** with one sentence of reason, each with its DOI (resolved against Crossref), and a card "Resistance: Self-Resistance Is Not Antifungal Susceptibility" that carries the standing sentence and says FunSuite does not annotate how a strain responds to antifungal drugs, never that it is coming. `README.md` (the three rows and a paragraph), `docs/bgc_annotate.md` §33.11 and `CLAUDE.md` follow.

**Verified.** `npm --prefix web ci && npm test`: 2,863 tests, 2,845 passed, 0 failed (the 18 others are skipped, as on the base's 2,792 / 2,774), `npm run build` green. 71 new tests: 14 checks and 41 mutants of the helper in `annotationRecord.test.mjs` (every mutant is noticed), `resistanceRender.test.mjs` (12 SSR renders), the T695 block of `frontendGuidelines.test.mjs` (the shapes of the components with 37 mutated sources, a scan of every web source and of the resistance records for the five forbidden phrases, the T281 reader scan with 4 mutants); the existing pins of the gene table (seven cells), the overview table (a conditional column and its colSpan) and the annotation folder's link and sentence scans were moved for the new column and the one exception (a documented configuration's DOI and PubMed links). Records: `resistance.records.json`, REAL served datasets of T694's live Af293 runs (BGC_040: two candidates and three co-locations, with the panel read (`no_match`) and not read (`not_read`); BGC_002: assessed, none, co-locations; BGC_006: assessed, none) and three DERIVED cases by the producer's own code (`reconcile.reconcile` over the unit tests' rows, written into one field of a real record): a candidate matched to CYP51/ERG11 of the panel, a gene with a bacterial AMR profile and a Gene Prediction single sequence (T686's real Starship record) whose test is not assessable. Headless Chrome 156 against `funsuite view` on port 8695 (this worktree's code and build; copies of T694's tree, a derived copy of it and T686's Step 0 tree with the not-assessable blocks written in), light and dark, 1280 and 390 px (`mobile: true`): both step pages, four BGC tabs and five open drawers, and the About page: 48 overflow checks, none sideways, the innerWidth stays 390; 64 contrast measurements (44 with text) lowest 6.98:1, every text at 12.33 px or more; the visible text of every page (tooltips and `sr-only` text aside) holds none of the absence sentences or the standing sentence; the links carry `target="_blank" rel="noopener noreferrer"`. Ruff 0. Unit tier (`python -m pytest -m "not integration" -q`, no Python file changed): 12,138 passed, 2 failed: `test_ctrl_c_with_two_starships_running_cancels_both_...` and `test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_...` of `tests/test_starbase_batch.py`, signal-timing tests of the batch driver that pass alone (the whole file: 43 passed in 8.5 s) and failed under the load of other agents on this Mac.

**Not verified.** (1) Keyboard-only access to the tooltips: they are `title` attributes with the same words in an `sr-only` description (T687's precedent), so a sighted keyboard user does not see them (the heading and the value are not tab stops); a disclosure would be a sentence on demand and was left out under decision 80. (2) A real run with a matched family (no Af293 candidate is in a family of the panel: the 17 are `no_match` or `not_read`), a bacterial AMR profile on live data (T694's live tree ran no antiSMASH harvest) and a real Gene Prediction run of T694 (the not-assessable records are derived from T686's real Starship tree): all three are DERIVED in the tests and the render, and say so. (3) A Linux or macOS browser other than Chrome 156.

**Choices of the card agent (not the user's).** (a) The step page shows the run's VALUE (`17 candidate genes in 14 clusters`, `0`, `not assessable`) with the explanation as its tooltip, because a tooltip needs a visible thing to hang on and the user's decision says the page shows the candidates as data; "not assessable" and `0` are state words of a value, like the host context chip's, and the sentences of the card are the tooltip. If the PI wants no visible word for an undefined test, `ResistanceRunLine` returns null for `not_assessable` (one line). (b) The card's "Not assessable — single-sequence input" keeps the card's em dash (the brief wrote a colon). (c) The cluster card draws nothing for an assessed cluster with no candidate and nothing for a test that is not assessable: the standing sentence is only on a cluster with candidates (heading tooltip) and on the step page. (d) A gene with a co-location has a drawer term and no cell; a gene whose only block is "not assessable" (every gene of a Step 0 BGC) has neither. (e) The case species is shown as its genus and species (`binomial` of `self_resistance_panel.py`, the first two words: `Aspergillus nomiae`, not the strain), the full string stays in the view; the kind of evidence is the record's `evidence_words` verbatim. (f) Extras beyond the card: the overview column, the gene-table column and the Resfams row of the About page (the wording table names Resfams). (g) BUSCO is `heuristic` on the About page: its program is not run, only its profiles and cutoffs, read unchanged.

**Findings for the PI.** (a) T694's recorded reason for a not-assessable block (`reason`) names "decision 79 D5" and "card T698"; the tooltip prints it verbatim (the producer's words), so an internal card id reaches the browser: if that is unwanted, the sentence is `self_resistance.NOT_ASSESSABLE_SENTENCE`. (b) The OrthoDB group description of a marker appears only in the evidence row's label ("OrthoDB group: AMP-binding enzyme"), which is how the producer labels it; the 17 Af293 candidates' groups include an ABC transporter and a malate synthase, which is why no view derives anything from it. (c) The live trees of T694 record `lineage_status` `class_level` in the rows' qualifiers (a name T701 renamed); the web reads no lineage status, the qualifiers table prints it as recorded.
