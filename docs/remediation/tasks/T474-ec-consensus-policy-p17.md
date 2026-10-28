# T474 · EC consensus across independent method families (policy P17)

**Status:** todo

**Feature:** BGC Annotate · reconciliation · annotation pack 2026-10-28, lane EC, position 6 (the EC deliverable)

Python · effort L · depends on: T489, T490, T471; uses T492/T493 when present · related: T438 (EC depth table, decision 56), T445
(claim-level ECO) · spec §5 rule 3, §6.2, §23 · comparison rows A10, A12, A19

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.
- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- D5 resolved: `GeneAnnotation.ec` holds **only consensus ECs**. ECs from a single method family stay visible as votes (`ec_votes`) and in the summary, never in `ec`.
- The reference vote uses decision 56's EC depth table (T438) unchanged. If T438 has not landed, this card adds the table to `TOOL_DEFAULTS["bgc_annotate"]["ec_depth_by_relation"]` exactly as decided, and T438 reads it from there.

## Why this card exists

- Today `ec` is the union of eggNOG ECs (`reconcile.py:1358–1382`), so wrong ECs, compound-specific ones included, reach every export.
  - 332 of 1,066 Af293 BGC genes carry one.
  - Four HR-PKS carry EC 2.3.1.161 (lovastatin nonaketide synthase).
  - gliI carries EC 4.4.1.14 (ACC synthase) while its E1 reaction class is EC 2.6.1.-.
- *R. edulis* (§12, Table S-F3) required at least 2 of 3 votes (HIT-EC, orthology counted once, strict Swiss-Prot). That gave 932 accepted qualifiers on 899 CDS, every one supported by HIT-EC or Swiss-Prot beyond orthology.
- Under the earlier rule with four sources, 734 of 1,631 proteins rested on eggNOG + KofamScan alone. This is why orthology is one vote.
- Literature motivating a consensus:
  - EC transfer is unreliable at moderate identity (Rost 2002, doi:10.1016/S0022-2836(02)00016-5; Tian & Skolnick 2003, doi:10.1016/j.jmb.2003.08.057).
  - Homology and contrastive ML both assign ECs to active-site-destroyed decoys (EnzymARC, Sartori et al. 2026 preprint, doi:10.64898/2026.08.21.746242).

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A10 · Gene-level 'ec' = union of eggNOG ECs, no consensus or filter.** FunSuite today: call_protein sets GeneAnnotation.ec to every ec_number row's id. Today only eggNOG-mapper writes ec_number rows (T286 is not built). The field reaches the report, the merged consolidated report and the gene table's 'ec' column. It is labelled 'supporting evidence only' but has no per-EC provenance, no consensus, no class-consistency check and no removal of pathway-specific transfers.
  Measured: R. edulis §12 and S-F3 numbers above. FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 332 of 1,066 genes carry ec, all from eggNOG. Examples: four HR-PKS carry EC 2.3.1.161 ('lovastatin nonaketide synthase', ENZYME 2 Sep 2026) plus the FAS ECs 2.3.1.179 and 2.3.1.85 (AFUA_1G01010, AFUA_2G01290, AFUA_3G01410, AFUA_3G02530). gliI (AFUA_6G09640, E1 reaction class EC 2.6.1.-) carries EC 4.4.1.14 (ACC synthase). The P450 pyr3 (AFUA_6G13940) carries 1.11.1.7 (peroxidase). PKS-NRPS psoA (AFUA_8G00540) carries 2.3.1.179 and 2.3.1.85. fsqF (AFUA_6G03480) carries 6.2.1.3. The MFS GliA carries 6.3.5.3 (spec §18).
  Code: src/funsuite_bgc_np/bgc_annotate/reconcile.py:1358-1360; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1382; src/funsuite_bgc_np/consolidation/models.py:461-462; src/funsuite_bgc_np/bgc_annotate/export.py:80-99; src/funsuite_bgc_np/annotation_vocab.yaml:305-310; docs/bgc_annotate.md:118-119; docs/bgc_annotate.md:2159
- **A12 · Compound-specific 4th EC digit inherited at E1 identity 0.50.** FunSuite today: E1 needs identity ≥0.50 and both coverages ≥0.80 (0.70 identity for a P450). The class-consistency check reads only the EC prefix (ec_prefixes, e.g. 2.3.1. for a PKS, 2.1.1. for a methyltransferase). The full 4-digit EC of the best E1 reference becomes reaction_class.
  Measured: R. edulis: rules in §12 and S-F4 G3 (18 changes). FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): reaction classes already include compound-specific ECs, for example 2.1.1.293 (6-hydroxytryprostatin B O-methyltransferase, ftmD), 1.14.14.118 (tryprostatin B 6-hydroxylase, ftmC) and 1.14.14.184 (af510). These are correct on Af293 (self-hits at identity 1.0), but the same reference at identity 0.50 in another genome would pass on its methyltransferase EC 2.1.1.293. Literature, DOIs verified via Crossref (cut-off values not re-read, closed access): Rost 2002 J Mol Biol 'Enzyme function less conserved than anticipated' (10.1016/S0022-2836(02)00016-5); Tian & Skolnick 2003 J Mol Biol (10.1016/j.jmb.2003.08.057).
  Code: src/funsuite_bgc_np/defaults.py:90-92; src/funsuite_bgc_np/defaults.py:99-100; src/funsuite_bgc_np/bgc_annotate/reconcile.py:866-878; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1118-1144; src/funsuite_bgc_np/resources/annotation_class_map.yaml:29-31

## The rule (P17, `funsuite-heuristic:ec-consensus`, rule version 1)

1. **Method families.** Each family votes once, whatever the number of its members.

   | Family | Members | What it proposes |
   | --- | --- | --- |
   | **ORTH** (orthology) | eggNOG-mapper `ec_number` rows, plus `ec_from_definition` of KofamScan-assigned KOs (T492) | their ECs, less those resting only on an unsupported specificity-flagged eggNOG-only KO (T493) |
   | **REF** (characterised reference) | the best Swiss-Prot Fungi `ref_hit` with both coverages ≥ 0.80 | its ECs (T490 records each EC's evidence codes), each truncated to the depth that decision 56's table gives for the hit's relation and identity |
   | **ML** (learned) | HIT-EC (T471); later CLEAN and DeepECtransformer (T286) | ECs above each predictor's threshold |
   | **FAM** (specialised family classifier) | the EC qualifiers of CUPP groups and dbCAN-sub subfamilies (`cazy.py:280`, `:651`) | their ECs; present on CAZymes only |

   The REF depth table (decision 56):
   - R0 ≥ 0.98 → 4 digits;
   - R1 ≥ 0.80 → 4; 0.60–0.80 → 3;
   - R2–R3 ≥ 0.70 → 4; 0.50–0.70 → 3; 0.40–0.50 → 2;
   - R4 ≥ 0.60 → 3; 0.40–0.60 → 2;
   - below 0.40 → none.

   Until T437 gives the relation, it is `not_assessed` and the **R4 row** (the most conservative) applies.
2. **Support of an EC node.** After T489 normalisation, a family supports node *X* (any depth 1–4) when it proposes *X* or a descendant of *X*.
3. **Acceptance.** A node is accepted when at least `ec_consensus_min_families` (2) distinct families support it.
   - `ec` receives the accepted **complete** ECs.
   - It also receives accepted depth-3 partial ECs that have no accepted complete EC below them. Depth ≤ 2 is never reported (`ec_consensus_min_depth: 3`).
   - Example: ORTH proposes 2.3.1.161, ML 2.3.1.86 and REF 2.3.1.- at R4. The accepted EC is **2.3.1.-**, and the compound-specific 2.3.1.161 is not accepted.
4. **Vetoes.** An accepted EC is moved to status `rejected` with a reason, out of `ec`, when:
   - **(a)** its class prefix is consistent with **no** class the gene's rows reach at E3 or stronger (class map `ec_prefixes`; a multi-domain synthase counts each of its classes). Recorded as a conflict.
   - **(b)** T277 integrity is `degraded` for the domain whose class carries that prefix (switch `ec_consensus_block_on_degraded: true`). Homology and ML consensus cannot see a destroyed active site (EnzymARC).
   - **(c)** T489 status is deleted, ambiguous or unknown.
5. **Levels and roles are unchanged.** An EC never raises a level and never gives a role (§5 rule 3). `reaction_class` stays T438/T445's E1 claim.

## Task

1. **Implement P17 as data** in `annotation_policies.yaml`: families, members, `min_families`, `min_depth`, vetoes. The numbers go in `TOOL_DEFAULTS`. Bump the policy version and record the rule version in `metadata.reconciliation`.
2. **Data model.** All additions have defaults, so old reports load.
   - `EcVote` with `ec`, `depth`, `families`, `sources` (each with its evidence id), `status` (`accepted | single_family | rejected`), `reason` and `enzyme_name` (T489).
   - `GeneAnnotation.ec_votes: list[EcVote]` and `ec_rule_version`.
   - `GeneAnnotation.ec` keeps its type and now means accepted ECs only.
3. **Exports.**
   - Gene TSV: `ec` (accepted) and `ec_support`, e.g. `EC:1.14.14.-[ORTH+ML]`.
   - JSON: `ec_votes`.
   - GFF3: `ec=`.
   - The summary template names accepted ECs with their families, plus single-family ECs as "not accepted (one family)".
4. **Tests on synthetic rows:**
   - the example above;
   - ORTH-only gives no EC;
   - ORTH + ML agreeing on a full EC accepts it;
   - REF at R4 with 0.65 identity supports only depth 3;
   - each veto;
   - transferred-EC normalisation;
   - FAM + ML on a CAZyme;
   - a PKS keeps a KR-domain EC through its secondary class.
5. **Af293 regression.** Genes with `ec` before (332) and after, with the family patterns tabulated as in *R. edulis* Table S-F3. The Outcome lists what happens to the genes named above (the four HR-PKS, gliI, pyr3, psoA, fsqF, GliA).
6. **Calibration hook for T441/T282:**
   - per family and for the consensus, precision and recall against Swiss-Prot Fungi ECs with experimental CATALYTIC ACTIVITY (T445's rule), under leave-own-species-out, by identity bin (< 0.30, 0.30–0.50, 0.50–0.70, ≥ 0.70) and EC depth;
   - a HIT-EC threshold sweep (0.4, 0.5, 0.7, 0.9);
   - "not assessed at this depth" below the minimum n (T460).

## Files

`src/funsuite_bgc_np/bgc_annotate/reconcile.py` (or a new `bgc_annotate/ec_consensus.py` called from it) ·
`src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/consolidation/models.py` ·
`src/funsuite_bgc_np/bgc_annotate/export.py` · `src/funsuite_bgc_np/annotation_vocab.yaml` · `tests/test_ec_consensus.py` ·
`tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` §5, §6.2 (P17), §23 · `docs/data_dictionary.md`

## Verify

```bash
python -m pytest tests/test_ec_consensus.py tests/test_annotation_reconcile.py -q
funsuite bgc-annotate <Af293 run dir>   # reconcile on cached rows; diff exports/fungi_bgc_annotated_genes.tsv column ec
```

## Acceptance

- No Af293 gene carries an EC that only one family proposed.
- 2.3.1.161 is absent from the four HR-PKS unless two families propose it; the Outcome shows which.
- Older reports load.
- The data dictionary states the new meaning of `ec`.

Commit: `feat(bgc-annotate): EC consensus across method families, policy P17 (T474)`
