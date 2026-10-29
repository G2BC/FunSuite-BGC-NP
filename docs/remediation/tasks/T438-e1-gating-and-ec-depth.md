# T438 · Transfer reliability is separated from catalytic integrity: only a destroyed site blocks E1, and the reaction class's EC depth scales with identity

**Status:** done (t438-e1-gating-and-ec-depth, this commit; unit tier 7,700 passed, ruff 0, web 2,031 passed and build ok; Af293 A/B on the cached tree: E1 77 to 258 genes (181 enter, none leaves), no role, class, EC or other flag changes, reaction class cut by identity; the antiSMASH active-site finder and the reference-name-to-class table are card T534; the taxon relation of a reference waits for T437)

**Feature:** BGC Annotate · reconciliation (P1, P16)

Python (+ the contract and the web's mirrors) · effort M · decided by the user (board decision 56, 2026-10-28, development plan §7 "Q2, T438": D-A1 and D-A2, both as
recommended) · audit issues C06 (an integrity of `not_assessed` blocks E1 and roles: 169 candidates blocked, gliP at 100 % identity among them) and C09 (E1 transfers a full
EC at identity 0.50) · plan row 7 · builds on T474 (`ec_depth_by_relation`, `reference_relation()`), T468 (the level and the function that transfers), T277 (the integrity states)

## Why this card exists

- **C06.** P16 let a characterized reference give E1 only when the gene's integrity was `competent` or `not_applicable`. `catalytic_integrity` (T277) has residue rules for a
  small set of Pfam models, so a gene whose domains no rule covers is `not_assessed` and its reference at 100 % identity gave E3. On Af293 (policies 1.23.0) 177 genes with a
  characterized reference at the E1 thresholds sat at E3 for that reason alone, gliP (the gliotoxin NRPS, Swiss-Prot Q4WMJ7) and gliT among them; the audit's measure of 169 was
  taken before T445 and T468 moved the counts.
- **C09.** The reaction class P1 transfers is the E1 reference's four-digit EC, so a compound-specific EC (EC 2.1.1.293, 6-hydroxytryprostatin B O-methyltransferase) transferred at
  identity 0.50. EC transfer is unreliable below about 60 % identity for the fourth digit (Tian and Skolnick, J. Mol. Biol. 2003; Addou et al., J. Mol. Biol. 2009). T474 already cut
  the EC of P17's REF family by decision 56's table; the reaction class kept the whole EC.

## Decided (board decision 56; development plan §7 Q2)

- `not_assessed` does **not** block E1 for any relation. Only `degraded` blocks it. `truncated_model` warns, unless the truncation covers the catalytic position itself.
- An E1 without an integrity check carries `integrity_checked: false` and the phrase `e1_without_integrity_check`, which the web shows.
- The EC depth is decision 56's table (both coverages 0.80 or more; the family rows stay empty until T441 and T282 calibrate them): R0 0.98 or more 4 fields; R1 0.80 or more 4,
  0.60 to 0.80 3; R2 and R3 0.70 or more 4, 0.50 to 0.70 3, 0.40 to 0.50 2; R4 0.60 or more 3, 0.40 to 0.60 2; any below 0.40 none. T437 builds the taxon relation; until then a hit's
  relation is `not_assessed` and takes the R4 row.

## Do

1. P16 as data (`annotation_policies.yaml`): `e1_blocking_integrity: [degraded]`, `e1_truncated_blocks_when` (a `truncated_model` row blocks when its `uncovered_essential_sites` or
   `lost_essential_sites` is not empty), the two flags; policies 1.26.0; the vocabulary 1.17.0 renames E1 "Characterized reference, no catalytic site lost" and adds the flags
   `e1_without_integrity_check` and `e1_truncated_integrity`; `GeneAnnotation.integrity_checked` (models.py, `bgc.ts`, the data dictionary, the web's mirrors).
2. `reconcile._e1_integrity_gate` and the flags; the model no longer asks for a positive integrity on E1 (only: no `degraded`).
3. `ec_consensus.reference_ec_depth` and `cut_ec`, read by P17's REF family and by `reconcile._reaction_class`, so the two never disagree; a cut is said in the gene's summary.
4. Tests (`tests/test_annotation_reconcile.py`: `TestP16E1Gate`, `TestP1ReactionClassDepth`, the existing tests that assumed the old gate), the web's mirrors (`annotationRecord.test.mjs`,
   `frontendGuidelines.test.mjs`), the spec (§5, §6.2 P1 and P16, §23 item 18), the data dictionary.
5. Af293 A/B on the cached tree (base `6d5bba36` against the branch): the genes whose level, reaction class or EC change.

## Not done (card T534)

The antiSMASH active-site finder as integrity evidence for PKS-type domains (plan Q2.5), and a class for a Swiss-Prot activity reference the class map has none for (through its EC, then a
PI-signed `reference_name_to_class.tsv`).

## Verify

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_annotation_reconcile.py tests/test_ec_consensus.py tests/test_annotation_contract.py -q
npm --prefix web test
# Af293, reconcile only, on a copy of a cached tree (nothing searches):
funsuite bgc-annotate results/<sample> --annotators antismash_harvest,interproscan_ingest,context_ingest,reference_homology,eggnog_mapper,kofamscan,dbcan,merops,tcdb,localization,transcription_factors,catalytic_integrity,p450,ec_predictor_hitec
```

Commit: `feat(bgc-annotate): E1 needs no destroyed catalytic site and the reaction class's EC depth follows identity (T438)`

## Outcome

Built on 2026-10-29 on `t438-e1-gating-and-ec-depth` (off `origin/main` `6d5bba36`). Policies **1.26.0**, vocabulary **1.17.0** (numbers held for the card by the orchestrator; main is
1.23.0 and 1.14.0). Spec: `docs/bgc_annotate.md` §5 (E1), §6.2 (P1, P16) and §23 item 18; the data dictionary §8.B (`integrity_checked`), §8.J (the two flags, the E1 level).

**What was built.**

- P16 as data: `e1_blocking_integrity` (`degraded`), `e1_truncated_blocks_when` (a `truncated_model` row that lists an essential site in `uncovered_essential_sites` or
  `lost_essential_sites`), `e1_unchecked_flag`, `e1_truncated_flag`; the policies' validator refuses a malformed block. `reconcile._e1_integrity_gate` decides; no new switch
  or threshold (nothing in `TOOL_DEFAULTS` moved; the one number, the model coverage under which a domain is `truncated_model`, is T277's `integrity_min_model_coverage`, 0.70, provisional).
- The flags `e1_without_integrity_check` and `e1_truncated_integrity` (vocabulary, `models.py`, `bgc.ts`, `annotationRecord.ts`'s two lists, the dictionary) and
  `GeneAnnotation.integrity_checked`; the model no longer asks E1 for `competent` or `not_applicable` (only: no `degraded`), and ties `integrity_checked` and the flag together.
  E1's name is "Characterized reference, no catalytic site lost".
- `ec_consensus.reference_ec_depth` and `cut_ec`; P17's REF family and P1's reaction class read the same depth, and a cut is said in the gene's summary.
- Tests: `TestP16E1Gate` (12 cases, with the malformed-policy refusals), `TestP1ReactionClassDepth` (6), the contract tests of the flags and `integrity_checked`, the existing tests
  that assumed the old gate or a four-digit reaction class (9), the web's mirrors (`annotationRecord.test.mjs`, `frontendGuidelines.test.mjs`).

**Af293 A/B** (`GCF_000002655.1`, 1,066 genes, the tree of `$SCRATCH/T522/tree-base`, base main `6d5bba36` against the branch, every other annotator from its cache, no tool run; the
orchestrator's `T484/tree-branch` no longer matched the reference_homology cache, so a post-T468 tree was cloned): levels E1 77 to **258**, E3 943 to 762, E2 9 and E5 37 unchanged;
**181 genes enter E1 from E3, none leaves** (177 were blocked by `not_assessed`, 4 by a `truncated_model` domain that still reaches its essential sites; 6 `degraded`, 3 `truncated_model`
that misses an essential site, 8 P450 identity and 3 class-inconsistent stay out). Flags 177 and 4. No role, class, subclass, integrity, EC or other flag changes. Reaction class 27 to 138
genes, 10 previously E1 cut (ftmC, ftmD and `AFUA_8G00510` lose their compound-specific digit), no four-field class left. gliP `AFUA_6G09660`, gliT `AFUA_6G09740` and gliJ `AFUA_6G09650` enter
E1. 35 predicted product names change (all among the 181; P18's N3 reads the confirmed E1 hit). The full list of 191 genes: `$SCRATCH/T438/ab_changes.tsv`.

**Rendered** (headless Chrome, `funsuite view` on the branch tree, light and dark at 1280 px, light at 390 px): the gene table shows gliP at E1 with integrity "not assessed" and the flag
`e1_without_integrity_check`, the level name reads "Characterized reference, no catalytic site lost", no horizontal overflow, no console error.

**Not done, and why.** The antiSMASH active-site finder as integrity evidence and the class for a reference-named gene (card T534; the table is the principal investigator's). The relation
of a reference (T437), so own-species records still transfer three EC fields, not four. T441's calibration of the family rows.
