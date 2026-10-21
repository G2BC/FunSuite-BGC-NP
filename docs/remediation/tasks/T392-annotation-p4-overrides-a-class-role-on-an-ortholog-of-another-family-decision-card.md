# T392 · Annotation: P4 overrides a gene's own class role on a KEGG ortholog of another family (decision card)

**Status:** todo (decision needed: does P4 change a role a gene's own class gave at E3 or stronger? options A-D below)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (A, B), M (C, D) · depends on: T346 (the KO list it measured) · helps: T282, T348

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §6.2 (P4) and §23 item 10
(*T346's KO list*), and `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (`reconcile`, the P4 block).

## Why this card exists

T346 (decision 42) filled P4's KO list (`resources/primary_metabolism_kos.yaml`: 2,900 orthologs of 49 KEGG maps). P4 as
the spec writes it and T279 built it flags a gene whose eggNOG KEGG ortholog is listed and that no miner calls a core
gene, and gives it the role `housekeeping_likely` at a BGC edge **whatever role its own evidence gave** (only
`starship_machinery` is kept). Measured on NC_007199.1 (T346, §23 item 10: 15 genes flagged, 9 `housekeeping_likely`):

- **AFUA_6G00510** (BGC_001, gene 26 of 28): a zinc medium-chain dehydrogenase (UniProt Q4W905, "Zinc-containing alcohol
  dehydrogenase family"), `tailoring` E3 by its class, closest reference the BGC medium-chain dehydrogenase SubH
  (FunBGCs, identity 0.465). eggNOG-mapper gives it K00002, an aldo-keto reductase's ortholog (AKR1A1), listed through
  glycolysis (00010), pyruvate (00620) and glycerolipid (00561) metabolism. P4 makes it `housekeeping_likely` and BGC_001
  loses its only tailoring gene.
- **AFUA_6G09470** (BGC_007, gene 5 of 37): `te_derived` E3 (transposase / RNase H domains, eggNOG COG category X), with
  K01593 (aromatic amino acid decarboxylase), K07188 and K20703 from its seed ortholog at 0.687. P4 makes it
  `housekeeping_likely`.
- **AFUA_6G09590** (BGC_007, gene 15 of 37): a zinc alcohol dehydrogenase (Q4WMK4), `tailoring`, references BGC
  trans-enoylreductases (TazJ 0.34, XenG 0.315); eggNOG gives it K01113 (alkaline phosphatase D, folate map 00790). In the
  middle of its BGC, so only the `housekeeping_candidate` flag.
- On the other side, **AFUA_6G08440** (BGC_006, gene 3 of 27): `tailoring` by its FAD-dependent amine oxidase class, but
  UniProt's Q4WMW9 is a protoporphyrinogen oxidase (its subfamily rule) and Swiss-Prot's yeast and fission yeast
  oxidases are its references (0.27, 0.33); K00231 (porphyrin metabolism). Here P4's `housekeeping_likely` is probably
  right and the class map's role (card T348) the doubtful one.

The left-out maps of T346 (00061, 00100, 00130, 00440, 00460, 00480) already keep four genes off (a mutant list measured
it: the GST AFUA_6G03390, two beta-glucosidases and pyripyropene's Pyr1); these three cases are not a map's: the ortholog
eggNOG transfers is of another enzyme family than the gene's own evidence.

## Options

- **A. Keep P4 as built.** Accept these cases until T282's benchmark measures P4; the summaries say "Role from P4".
- **B. P4 keeps a role the gene's own class gave at E3 or stronger** (`tailoring`, `scaffold_biosynthesis`,
  `precursor_biosynthesis`, `te_derived`, ...): such a gene gets the `housekeeping_candidate` flag (and P13's flag at an
  edge) but keeps its role; only a gene with no role-giving class (`unknown_conserved`, `other_enzymatic`?, `unknown`)
  becomes `housekeeping_likely`. A spec change (§6.2 P4). On NC_007199.1: AFUA_6G00510 stays `tailoring`, AFUA_6G09470
  `te_derived`, and AFUA_6G08440 `tailoring` with the flag (its role is then T348's question).
- **C. P4 counts an ortholog only when it agrees with the gene's class**: the EC numbers eggNOG gives with the ortholog
  must begin as the class's `ec_prefixes` allow (P1's rule), and a class that is no enzyme family (TE-derived,
  transporter, TF) counts none. Catches AFUA_6G09590 (EC 3.1.3.1 on a dehydrogenase) and AFUA_6G09470; not
  AFUA_6G00510 (K00002's EC 1.1.1.2 is an alcohol dehydrogenase's).
- **D. Leave out, in the build script, the orthologs of generic oxidoreductase families** that BGC tailoring enzymes
  share with primary metabolism (alcohol and aldehyde dehydrogenases such as K00001, K00002, K00121, K00128), each with
  its reason. A curation of the list, not of the rule; catches AFUA_6G00510 only.

Recommendation: **B** (a role the gene's own evidence gave is not taken away by an ortholog transfer; the flag still
says what P4 saw), with T282 measuring P4 on the gold set before any further tuning.

## Task

Record the answer in a `## Decided` section here. For B or C, change the P4 block of `reconcile.py` and its policy text in
`annotation_policies.yaml` (the reconciliation version changes with the policies), spec §6.2 P4 and §23, and add tests on
synthetic rows in `tests/test_annotation_reconcile.py`; for D, the curation of `build_primary_metabolism_kos.py` and the
file it writes. Measure on a copy of the cached NC_007199.1 tree (T346's recipe: `$SCRATCH/T346/live.sh`,
`T346/scripts/compare.py`), base against branch.
