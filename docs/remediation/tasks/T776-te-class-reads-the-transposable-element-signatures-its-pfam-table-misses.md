# T776 · The TE class reads the transposable-element signatures its Pfam table misses

**Status:** done (t776-te-class-reads-missed-te-signatures; the user decided Q1 and Q2 on 2026-11-11, "follow recommendations"; verified: the unit tier 13,647 passed and 2 failed (the two Ctrl-C tests of `test_starbase_batch`, which a backgrounded run inherits SIGINT-ignored for), `ruff check src workflow tests` 0, `npm --prefix web test` 3,584 passed, web build, and the replay of reconciliation on the 25,294 genes of the kept EBC batch, base against branch; not verified: a fresh BGC Annotate run, which the card did not ask for)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T279 (reconciliation and the class map), T401 (decision 48: `tf/te_domains.tsv` confirmed) · spec:
`docs/bgc_annotate.md` §6.1 rule 3, `src/funsuite_bgc_np/resources/annotation_class_map.yaml` class `transposable_element` · opened by the
user's D2 of 2026-11-11 (card T287, Phase 0 of the "A11" plan)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11, base `aa160648`)

The role `te_derived` comes from one class, `transposable_element`. It matches the Pfam accessions of `tf/te_domains.tsv`: 148 Pfam 38.2
families, chosen by a recorded query on their names and confirmed by decision 48. The TF annotator also reads that table (P12's `te_confusable`
discount), so its meaning stays as it is.

On the kept EBC batch (368 Starships, 25,294 genes), 863 genes are `te_derived`. No gene with a Pfam row in the table was left out. But 1,300
`unknown_conserved` genes carry InterPro or eggNOG labels that a keyword search reads as transposable-element ones. This is an upper bound:
the keywords include broad terms. The most frequent signatures:

- **Not in the table:**
  - Pfam: PF03184 DDE superfamily endonuclease (128 genes), PF13358 DDE superfamily endonuclease (77), PF05699 hAT family C-terminal
    dimerisation region (39), PF14214 Helitron helicase-like domain (20), PF25597 retroviral polymerase SH3-like (17), PF22936 Pol polyprotein
    beta-barrel (11), and the PEG10/RTL capsid and protease domains PF30863, PF30901, PF16297 (9 each).
  - InterPro: IPR038717 Tc1-like transposase DDE domain (77), IPR047655 transposase IS630-like (41), IPR050863 "Centromere and Transposable
    Element-Derived Protein" (125).
- **In the table by Pfam, missed through another member:** IPR001584 "Integrase, catalytic core" (75 genes). Pfam `rve` PF00665 is in the
  table, but these genes match the entry through another member database, and the class matches Pfam accessions only.
- **Ambiguous** (host proteins share them, so they are not TE-specific): chromo / chromo shadow domains (IPR000953, IPR023780, PF00385), CCHC
  zinc knuckles (IPR001878, PF00098), ribonuclease H (IPR002156, PF00075), BRCT (PF00533), the ZBED1 RNase-like domains (PF27041, PF27039),
  PIF1-like helicase (PF05970), Piwi (PF02171). Some of them (ZBED, CENP-B) are domesticated transposases, which raises the question whether
  the role names an origin or a current activity.

## Decision needed

- **Q1.** Which of the signatures above are TE-specific? Recommended: the Pfam and InterPro entries under "Not in the table" and IPR001584, not
  the ambiguous ones.
- **Q2.** Does a domesticated-transposase family (CENP-B, ZBED) take `te_derived`? The role's meaning is "a transposable-element-derived gene",
  an origin. Recommended: yes, with the class label saying "domesticated" where InterPro's family says so.

## Task card

Files:
- `src/funsuite_bgc_np/resources/annotation_class_map.yaml`: `transposable_element` gains an `interpro:` list and a second Pfam table.
- `src/funsuite_bgc_np/resources/tf/te_signatures_added.tsv` (new): the PI-signed additions with their source and `curation_status`. Kept
  apart from `te_domains.tsv`, so the TF annotator's discount does not change.
- `src/funsuite_bgc_np/resources/tf/README.md`
- `docs/bgc_annotate.md` §6.1
- `docs/features_and_rules.md`
- `tests/test_annotation_reconcile.py`, with real cut-down rows of the batch, one per signature family.

Do: add the signed signatures; measure on a tree with kept caches (reconciliation re-reads the rows, no tool runs). Also measure the batch with
a read-only script over its kept rows: genes that move to `te_derived`, and genes whose role changes from another role. The second list must
be empty, or each entry is explained.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`.

Commit: `feat(annotation): the TE class reads the transposable-element signatures its Pfam table misses`

## Outcome

**Decisions (the user, 2026-11-11, "follow recommendations").** Q1: the nine Pfam families and three InterPro entries under "Not in the table"
and IPR001584 are TE-specific and join the class `transposable_element`; the twelve ambiguous signatures stay out. Q2: a domesticated-transposase
family takes `te_derived` and its class label says so.

**Built.**
- `src/funsuite_bgc_np/resources/tf/te_signatures_added.tsv` (new, `git add -f`, hand-signed, 25 rows): 12 `te_specific` (PF03184, PF13358,
  PF05699, PF14214, PF25597, PF22936, PF30863, PF30901, PF16297, IPR038717, IPR047655, IPR001584), 1 `domesticated` (IPR050863), 12 `excluded`
  (the ambiguous list, recorded as data and matched by no class). Every name, type and integrated entry is read from the installed InterProScan
  6.0.3.0 (InterPro 110.0, Pfam 38.2); an `integration` test compares the table with `entries.json`. Each row carries its `curation_status`
  (`confirmed`) and the decision as its `reason`. Kept apart from `tf/te_domains.tsv`: the TF annotator's `te_confusable` discount is unchanged.
- `annotation_class_map.yaml` 1.10.0: the identifier kind `signature_table: {file, kind}` (Pfam families AND InterPro entries of one kind of the
  table; an InterPro entry matches the domain row of any member), `transposable_element` reads `te_specific`, and the new class
  `domesticated_transposase` (role `te_derived`, ahead of `transposable_element`, label "transposable-element-derived protein of a
  domesticated-transposase family (CENP-B-like)") reads `domesticated`. The simplest mechanism for Q2 is a class of its own: the label is the class's.
- `reconcile.py`: `_te_signatures` (strict reader), `signature_table` in `_matcher`, `parse_resources(te_signatures_text=)`, the table's sha256 in
  the class map's checksum and so in `reconciliation_version`.
- Web: `CLASS_LABELS` has the new class (the test that keeps it equal to the class map); `captainWords.test.mjs` pins version 1.10.0.
- Tests: `TestTransposableElementSignatures` (29 unit + 1 integration) over `tests/fixtures/annotation/te_signatures/rows.json`, the real rows
  of eleven genes of the batch.

**Domesticated entries (Q2), from InterPro's own words.** Only IPR050863 ("Centromere and Transposable Element-Derived Protein", the CENP-B
family; abstract: "... the CENP-B box in alphoid satellite DNA", "others are derived from tigger transposable elements"). No other entry of the table
says "domesticated" or "derived" in `entries.json`. The three PEG10/RTL1 entries (PF30863, PF30901, PF16297; their InterPro abstracts call them
"retrotransposon-derived proteins from animals") stay `te_specific`: the abstract describes the animal genes, and a fungal hit is more likely an
LTR retrotransposon's Gag or protease. PF03184 (the DDE endonuclease domain CENP-B shares, IPR004875) stays `te_specific` for the same reason.

**Measured on the kept EBC batch (368 Starships, 25,294 genes), replay of `_reconcile` on the kept evidence tables, base `061f9e46` against
this branch.** The base replay reproduces the kept role, level, class and predicted product of 25,294 of 25,294 genes.
- `te_derived` 863 to 1,276 (+413, all E3): 369 from `unknown_conserved`, 42 from `regulation`, 2 from `other_enzymatic`. 253 genes take
  `transposable_element`, 160 take `domesticated_transposase`; 230 genes that were already `te_derived` change class label to `domesticated_transposase`
  (role unchanged). No level and no flag changes in the batch; one conflict list gains a duplicate P5 entry (a Starship captain,
  `starship_machinery` before and after).
- Genes moved, by signature (a gene counts under each it carries; sole = the only added signature): PF03184 162 (7), IPR050863 160 (5), PF13358 77 (0),
  IPR038717 77 (0), IPR001584 75 (59: all through a PROSITE profile, none has Pfam `rve`), PF05699 44 (44), IPR047655 41 (0), PF14214 20 (20),
  PF25597 17 (3), PF22936 13 (7), PF30863 9 (9), PF30901 9 (3), PF16297 9 (3). Every moved gene carries at least one added signature; no excluded
  signature moves a gene.
- **Role changes from something other than `unknown_conserved` (44), each explained.** 42 `regulation`: all carry a `te_confusable` DNA-binding
  family of the PI's TF list and a TE signature the discount cannot see because it reads `te_domains.tsv` only: 37 the Psq / CENP-B-type HTH
  (IPR007889) beside the CENP-B family (35 `domesticated_transposase`) or PF03184 alone (2), 5 the BED zinc finger (IPR003656) beside the hAT
  dimerisation region PF05699 (ZBED-like). The TF annotator still writes its `tf` row at E3 for them; the TE class, ahead of the transcription-factor
  class, decides the gene's class and role, and the summary names "transcription factor" among the other classes. 2 `other_enzymatic`: the MEROPS
  A11 "Copia transposon endopeptidase" class with PF22936, a retrotransposon polyprotein protease. `starship_machinery` genes: 0 role changes (P5).
- Overlap with T779 (`t779-tf-list-cdd-panther-signatures`, 18 new signatures in `tf_domains.tsv`): 0 of the 413 moved genes carry any of them.
  Where a gene carries both a TE signature and a TF call the TE classes win by precedence (a unit test).
- Product names: 2 of 413 change. "A11 family peptidase" (rung N4, from the peptidase class) becomes no predicted name for the two A11 genes; the
  class `transposable_element` has `product_name: null`. The other 411 keep their name: 203 an N6 InterPro name ("centromere and transposable
  element-derived family protein" 89, "DDE superfamily endonuclease domain-containing protein" 74, "helitron helicase-like domain-containing protein"
  20, "CCHC-type zinc finger domain-containing protein" 8 ...), 208 none before and after.

**Follow-ups (not done, outside the user's list).** (1) The TF annotator's `te_confusable` discount does not read the new table, by the user's
instruction: the 42 `regulation` genes above keep a `tf` row at E3 beside a `te_derived` role; extending the discount is a decision. (2) CENP-B and ZBED
entries outside the signed list: the CENP-B N-terminal HTH (PF04218 / IPR007889 / IPR006600) leaves 44 `regulation` genes with IPR007889 and no TE
signature of the table, and the ZBED family IPR052035 ("Zinc finger BED domain-containing", 64 genes: 39 `te_derived` after this card, 20
`unknown_conserved`, 5 `regulation`) is not in the table.
