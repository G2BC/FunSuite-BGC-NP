# T785 · BGC Annotate: dark Starship proteins whose structure label is a transposon fold

**Status:** done (branch t785-structure-te-like-flag; option A, decided by the user on 2026-11-12, with the clarification that the flag changes no name; verified by the unit tier, the web tests and build, a read-only measurement and a reconciliation replay on the kept 368-Starship batch, and a live re-read of a real kept Baktfold chunk under a network-deny sandbox; see Outcome for what stayed unverified)

**Feature:** BGC Annotate · structure search (T287) and the transposable-element classes (T776) · opened by the user's G4 answer 7b of
T287 (2026-11-12)

Python · effort S once decided · depends on: T287 split (b) (the structure-search annotator writes the labels) · spec: `docs/bgc_annotate.md`
§6.2 P2 and the class map's `transposable_element` / `domesticated_transposase` classes

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-12, read-only, on the kept 368-Starship batch)

T287's study searched the 4,997 dark protein representatives of 100 aa or more (no named family, no informative reference) with ProstT5 3Di
strings and Foldseek against Swiss-Prot, AFDBClusters, PDB and CATH, and the user approved a setting at its gate G4 (all four databases,
E <= 1e-3, >= 150 bits, coverage >= 0.3, any identity, a hit below 0.15 identity needs >= 250 bits). That setting labels 828 of them.
**114 of the 828 (13.8 %; 2.3 % of all 4,997) look like transposon proteins**: 102 by the name of the hit's target (transposase, integrase,
reverse transcriptase, RNase H, Gag, CCHC, Helitron, Copia ...) and 53 by a transposase-like fold unit (RNase H-like, integrase-like
catalytic core, reverse transcriptase). The study's words and units are in `~/funsuite-batch/a11-study/scripts/p4_te_screen.py`, the 114 in
`phase4/te_screen_G4.txt`.

Twenty such hits were read by hand at S1 (`phase4/te_screen_S1.txt`): 11 are clearly retroelement proteins (reverse transcriptase 5,
integrase catalytic domain 4, GAG-pre-integrase 1, Copia protein 1), 2 are transposon-related (an RNase H domain, a Helitron helicase-like
domain), 4 are "CCHC-type domain-containing protein" (the zinc knuckle of Gag, not specific to transposons by name) and 3 are ambiguous (a
DOD-type homing endonuclease, an endonuclease/exonuclease/phosphatase, a CCHC-family transcription regulator).

**T776's signature lists cannot reach them.** These proteins carry no transposon signature in their InterProScan rows (0 of the 7,426 dark
representatives and their members, T287 Phase 2), which is why they are dark. The structure label is their only evidence.

**A transposon role is a role.** Moving such a gene to `te_derived` (classes `transposable_element` or `domesticated_transposase`) is a role
change, and T287's D4 lets a structure hit give a role only through its mechanisms (A) a calibrated level, (B) corroboration or (C) a signed
list of fold-diagnostic classes. Until this card is decided, a structure label stays at E4 and gives a class and a name only.

Two cautions for any rule:
- **The folds are broad.** The RNase H-like superfamily also holds RNase H itself, RuvC, the PIWI domain of Argonaute and exonucleases; the
  endonuclease/exonuclease/phosphatase fold holds many enzymes. A fold alone is not a transposon.
- **The study's fold units include the tyrosine-recombinase superfamily** (InterPro IPR013762 and IPR011010, CATH 1.10.443.10, SCOP
  SSF56349), which is the fold of the Starship captain itself: 33 of 40 captains of the study's fixture carry Pfam clan CL0382 and 9 CATH
  1.10.443.10. A rule built on those units would fire on captain-like proteins, which belong to `starship_machinery`, not `te_derived`.

## Decision needed

- **A. A review flag, no role.** A dark gene whose structure label is a listed transposon unit, or whose hit's target is named as a
  transposon protein, carries a flag (for example `structure_te_like`) on its summary and in the exports; no role, class, level or name
  changes. The list of units is data with `curation_status: proposed`, the PI signs it, and the tyrosine-recombinase units are not on it.
- **B. Mechanism (C) for transposon folds.** A signed list of transposon-specific units casts a role vote of kind `structural` for
  `te_derived`, at E3 at most and below every sequence vote (the T605 pattern). It needs a measured precision for transposon status, which
  the study did not measure (its truth was the InterPro family, not "is a transposon").
- **C. Nothing.** The 114 stay labelled by their structure units only.

Recommendation: **A.** It shows the finding at no risk to any role. B can follow once a truth set of known transposon and non-transposon
proteins of these folds measures the units.

## Files (option A)

- `src/funsuite_bgc_np/bgc_annotate/structure_search.py` (T287 split (b)): where the label's units are known.
- `src/funsuite_bgc_np/annotation_vocab.yaml` (the flag), `src/funsuite_bgc_np/resources/` (the list of units, with `curation_status`).
- `src/funsuite_bgc_np/bgc_annotate/export.py` and the final output's gene table: the flag in the exports.
- `docs/bgc_annotate.md`, `docs/features_and_rules.md`: the rule.
- `tests/test_annotation_structure_search.py`: real cut-down rows, a transposon-fold label, a captain-fold label and a kinase-fold label.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`, and a read-only replay on the kept batch (the method of
`~/funsuite-batch/combined-replay-2026-11-11/`) giving the flagged count and showing that no role changes.

Commit: `feat(annotation): flag dark genes whose structure label is a transposon fold`

## Outcome

**Decision (the user, 2026-11-12): option A, "a review flag, no role"**, then, in a clarification: "names are important even for transposon proteins. The names should keep." The flag `structure_te_like` (vocabulary 1.26.0, policies 1.49.0, P2) marks a
**dark gene** (its final role, after P4, is `unknown` or `unknown_conserved`) that has a `structure_hit` row whose label carries a transposon-specific unit, or whose target is named as a transposon protein. It changes no role, class, level,
reaction class, EC, conflict or **name**: the product is decided before the flag is, the naming modules do not read the flag or the list (a source scan pins it), and a flagged gene keeps the rung N6d name its structural label gives it.

**What was built.**
- `bgc_annotate/structure_te_like.py` (pure): the list, its strict parser, the verdict on a row (`assess_row`) and on a gene, the flag's reason. `resources/structure_search/te_like_units.tsv` (`curation_status: proposed`, 84 rows: 12 `te_specific`
  units, 11 `te_specific` name patterns, 48 `excluded` units, 7 `excluded` words, 5 `veto` units, 1 `veto` name), read with the signed `te_specific` Pfam families of `tf/te_domains.tsv` and InterPro entries of `tf/te_signatures_added.tsv` (153 units fire
  in all). **Unlike a naming table an unsigned row fires** (the table's header and the docs say so). Its sha256 is in the reconciliation version.
- **The tyrosine-recombinase units are not on the list**: `ipf:IPR002104`, `isf:IPR013762`, `isf:IPR011010`, `cath:1.10.443.10`, `ssf:SSF56349` and the 18 phage-integrase Pfam families that `te_domains.tsv` lists (clans DNA-mend CL0382 and
  l-integrase_N CL0469 and the phage, lambda and Tn916 integrase names), each an `excluded` row that also removes the imported unit. The broad folds are `excluded` (RNase H-like, DNA/RNA polymerase and the RdRP clan, endonuclease/exonuclease/phosphatase,
  PDDEXK, the CCHC knuckle, homing endonuclease); telomerase is a `veto` by unit and by name. Name patterns that fire: transposase, transposable element, (retro)transposon, reverse transcriptase, "integrase catalytic/core domain", GAG-pre-integrase,
  Gag-Pol, Helitron, copia/gypsy, hAT dimerisation, piggyBac, "DDE-n domain"; not matched, by decision: a bare "integrase", "endonuclease", "polyprotein", "Pol", "CCHC", "RNase H", "chromo".
- **The target's name was available offline**: Baktfold's own pinned `baktfold.db` holds a `product` for every AlphaFold model (by UniProt accession), PDB chain or entry and CATH domain; `baktfold_labels.target_names` reads it (637 of the 640 winning
  targets of the study have a name; the 3 without are CATH domains) and `structure_search` writes it on each row as `target_name` (rows version 2, `baktfold.db`'s sha256 in the reading key). A cache of rows version 1 is read again from its kept hit tables with
  no ProstT5 and no Foldseek.
- Wiring: `AnnotationFlagName` (`models.py`), `types/bgc.ts`, `utils/annotationRecord.ts`, the vocabulary and policies, `docs/bgc_annotate.md` (§4.5, P2, §34), `docs/features_and_rules.md` (BA-29, BA-45, new BA-46), `docs/data_dictionary.md`,
  `docs/cli.md`, `docs/tool_notes.md`, CLAUDE.md. The flag reaches the annotated gene table, the GFF3 and GenBank exports and `genes.tsv` through their existing `flags` columns (no new column).
- Tests: `tests/test_structure_te_like.py` (112: the list, its strict parser, real rows of ten proteins of the study in `tests/fixtures/annotation/structure_te_like.records.json`, synthetic rows for the cases the data lacks, reconciliation with the list on and
  off, the name kept, the source scan), the target-name and reading-key assertions in `tests/test_annotation_structure_search.py`, and the flag in `tests/test_annotation_contract.py` and `tests/test_annotation_reconcile.py`.

**Measured** (read-only, the package's own functions over the study's kept Foldseek tables; the kept batch and the study were not written). Of the 4,997 dark representatives 834 have a label at either level; **77 are flagged** (129 genes through
the study's cluster members): 69 by a unit, 51 by a name, 43 by both; **18 rest on `pf:PF14529` alone** (the LINE endonuclease-reverse transcriptase family, named "Endonuclease/exonuclease/phosphatase domain-containing protein" by the target: the unit
the principal investigator should look at first). The study's rule flagged 115 of them (T786's label tables): 71 are flagged here, 44 are not, none of the 44 for a reason other than the list's (16 CCHC knuckle, 7 RNase H domain proteins, 6 DNA polymerase kappa,
5 "Pol-like protein", 4 "hypothetical protein" with the RNase H-like fold, 3 "chromo", two of them the word inside "Chromosome ...", 2 homing or CRESS-DNA Rep endonucleases, 1 protein kinase), and 6 are flagged here that the study did not flag (a family-level pick
or an "AC transposase" target). **None of the 115 rested on the tyrosine-recombinase fold alone**; 34 of the 37 labelled starfish captains carry that fold and none of them is flagged (two other captains, whose labels carry the DDE superfamily endonuclease unit, would
be, and a captain has the role `starship_machinery`, which never carries the flag). **Reconciliation replay** on the kept trees of the 238 samples that hold a labelled representative (20,935 genes; the structure rows injected on the 834 representatives)
with the list off and on: **78 genes differ, in `flags` and `summary` (the flag's own "Flags:" sentence) and, for 12, in `evidence_ids` (the structure rows the flag cites), and in no other field**; role, level, class, subclass, reaction class, EC, conflicts, product,
product source and the other name fields are equal for every gene; all 78 flagged genes are `unknown_conserved` (61 at E3, 17 at E4) and keep their names (77 rung N6d, 1 rung N6). Live: the real kept chunk of the real Baktfold run on SSB000530.1 (rows version 1)
was read again by this branch under a sandbox that denies the network: 1 chunk re-read, 0 run, 2.3 s, `target_name` from the real `baktfold.db` on all 8 rows (no transposon label in that small tree, so no flag).

**Limits and open points.** (1) The list is `proposed`: the principal investigator signs it, and an unsigned row fires. (2) A unit belongs to the whole target and a name to the whole protein, not to the aligned region, so a flag can rest on a chimeric or mislabelled
target (for example `SSB000347.1_g00240`: the target is named "Acireductone dioxygenase" and carries the plant transposase units); the reason names both, for the reviewer. (3) The 16 CCHC knuckle proteins and the 7 RNase H domain proteins the study's rule flagged are off the
list because the user kept those signatures out of the TE classes (te_signatures_added.tsv, 2026-11-11); signing them would add 23 proteins. (4) The flag does not say that the gene is a transposon: its role is unchanged, and a role through a signed fold list (option B) needs
a truth set that measures the units. (5) The replay injects the structure rows on the 834 representatives only: a real run searches every protein, and the member genes of a cluster would each be flagged by their own search. (6) The full `python -m pytest -m "not integration"`
tier and the web tests are reported in the commit; no integration test was run (none touches this change).
