# T824 · Integrity check: InterProScan's own site rules (PIRSR, SFLD) as a second source

**Status:** done (t820-integrity-check; option A, the user's answer of 2026-11-21; see the Outcome)

**Feature:** BGC Annotate · the integrity check (BA-9)

Python · effort M · depends on: T820, T822 item 5 · spec: `docs/bgc_annotate.md` §4.4, §16

## The request

T822 item 5, the user's answer of 2026-11-21 ("5 b"): read InterProScan's site rules as a second source of the catalytic-integrity verdict, after
checking what a match guarantees. This card starts with that check, as recommended.

## What InterProScan 6.0.3.0 reports (read in the installed pipeline, 2026-11-21)

**PIRSR** (`pipeline/modules/pirsr/main.nf`, `PARSE_PIRSR`, rules `data/pirsr/2025_05/sr_uru.json`, 1,957 rules). Each rule has one or more
*groups* of positions, each position a match state of the rule's model with a residue condition (`"condition": "K"`, patterns with `x` and
`(n)`). InterProScan searches the models (`hmmsearch -E 0.01`), and for each hit location tests every group: **a group's sites are reported only
when every position of the group meets its condition (`passCount == positions.size()`), and a location with no passing group is dropped, so the
whole match disappears.** Consequences:

- A PIRSR match in the output is **positive evidence**: at least one group of the rule holds its residues (each reported site carries its label,
  `ACT_SITE`, `BINDING`, `METAL`, `NP_BIND`, `MOD_RES` or `SITE`, its residue and position).
- A **lost** residue is invisible: the group, and when no group passes the match itself, is silently dropped. Absence cannot be told from "no
  hit", so PIRSR can never give `degraded`.
- A group may hold binding sites only (NAD binding), which says nothing of catalysis; the labels tell the groups apart.

**SFLD** (`pipeline/modules/sfld/main.nf`): the sites come from the external `sfld_postprocess --site-info`, and a match is kept whether or not it
carries sites. Not verified here: whether `sfld_postprocess` lists only the residues that match or every annotated position.

**Measured on the kept *Fusarium avenaceum* run (`GCA_012959155.1`):** 1,311 PIRSR locations, every one with sites (as the code implies); site
labels BINDING 544, ACT_SITE 412, METAL 169, NP_BIND 143, MOD_RES 81, SITE 29. SFLD: 46 locations, 28 without any site. Of the 167 enzyme genes
whose catalytic integrity is still `not_assessed` after T820-T822, 50 carry a PIRSR match and **21** a reported ACT_SITE or METAL group
(carbohydrate-active enzymes 9, peptidases 8, a PKS, a type III PKS, an SDR, a TCDB accessory factor).

## Options (the user's choice)

- **A. PIRSR as a positive-only source.** A gene with no verdict from FunSuite's rules and a reported PIRSR group holding an `ACT_SITE` or `METAL`
  site reads `competent` (kind `catalytic`), with the PIRSR rule, the group's sites and InterProScan's version as the evidence and a qualifier
  saying the source cannot report a loss. Never `degraded`, never over a verdict of FunSuite's own rules, no E2 effect (P16's E2 sources are keyed
  by Pfam). 21 genes of the measured run. Cost: the verdict becomes one-sided (a broken gene simply stays `not_assessed`), which the labels and
  the docs must say.
- **B. Re-test the PIRSR conditions in FunSuite** to also see the failing groups. Rejected in advance: it would reimplement InterProScan's
  `PARSE_PIRSR`, which the project's rules forbid (wrap the tool, never reimplement it).
- **C. Leave PIRSR and SFLD as cross-references** (today's behaviour: `upstream_sites` beside FunSuite's own sites).
- SFLD stays out under every option until `sfld_postprocess`'s site output is verified.

**Recommendation: A**, as a separate, labelled source (`verdict_source: pirsr`), shown and exported as such.

## Outcome (option A)

**Decision:** A (the user, 2026-11-21: "a").

- `catalytic_integrity` (`catalytic.pirsr_rows`, catalytic version 5) writes one `integrity_status` row `<PIRSR rule>:competent` for each PIRSR
  location InterProScan reported with an `ACT_SITE` or `METAL` site: `funsuite-heuristic:pirsr-integrity`, `db_name` `PIRSR` and its release,
  score and E-value, qualifiers `integrity_source` `pirsr`, `positive_only` true, the reported sites and their labels; a binding-only group gives
  none; the summary counts them apart (`pirsr`).
- Reconciliation (policies 1.54.0, `integrity.positive_only`, `integrity.sources`) reads a PIRSR row only for a gene no other integrity row or
  Starship component reads; it gives `competent`, kind `catalytic`, and says so in the summary. `GeneAnnotation.integrity_source` names the source of
  every verdict (`residue_rule`, `antismash_asf`, `starship_component`, `pirsr`; the model refuses a source without a verdict and a PIRSR source
  that is not `competent`); exports `fs_integrity_source` and the column `integrity_source`.
- Web: `IntegrityVerdictSource` in `types/bgc.ts`; the reader gives each verdict `source` and `sourceWords`; the gene tables say "Catalytic
  integrity: competent (PIRSR)", the drawer "From InterProScan's PIRSR rule (positive only: it reports no loss)".
- **The count was wider than the 21 first measured:** that number counted only the enzyme-class genes. The rule as described ("a gene with no
  verdict from FunSuite's rules") also reads genes with no protein class: on the *Fusarium avenaceum* replay 81 genes gain a PIRSR verdict (21 of an
  enzyme class, 60 with no class: protein kinases, sulfatases, dioxygenases, amidohydrolases the class map does not classify); 11 E1 genes lose
  `e1_without_integrity_check`. On the kept batch of 368 Starships: 887 genes (168 of an enzyme class, 719 with none), 55 E1 genes. No level, role
  or class changes in either.
- Tests: `tests/test_annotation_catalytic.py` (the PIRSR rows on the real Af293 fixture, a binding-only group, one row per rule),
  `tests/test_annotation_reconcile.py` (positive only, never over another source, the sources of every verdict, the model's checks),
  `web/src/tests/integrityKinds.test.mjs` (the source read from the record, "(PIRSR)", a mutant that hides it).
