# Curated-match benchmark, Af293 only (partial)

Run id: `af293-tree-new-2026-10-31-diamondbfb8adba8d` (every number below is in `curated_match_2026-10-31.holdout.json`, same run id, with the sha256 of the 2 x 3 kept DIAMOND tables, the curated tables' provenance and the match rule version `1`).

**Scope, stated plainly.** Af293 is the source organism of many of its own references, so this measures retrieval and what survives removing the genome's own taxa. It is NOT the maintainers' held-out set: the held-out genomes (A. nidulans FGSC A4, A. terreus NIH2624, P. rubens Wisconsin 54-1255, F. graminearum PH-1, B. cinerea B05.10) and their truth sets were not in the repository when this was measured (they are now in `tests/benchmark/truth_sets/`), and no whole-genome run was made. No tool or search was run: the entry rows are computed by the pure functions that make the `mibig_entry_similarity` and `funbgcs_entry_similarity` rows, over the kept DIAMOND tables of the 2026-10-29 Af293 tree (21 literature loci of `tests/fixtures/af293/`), then `curated_match.decide_bgc` decides, with the hold-out applied at query time.

**Hold-out modes** (`bgc_annotate/curated_holdout.py`, `decide_bgc(..., excluded_relations=)`; default empty, so production is unchanged). By the taxon relation of the entry's organism (NCBI taxid, pinned taxdump) to Af293 (taxid 330879): `exclude_strain` removes R0-R1, `exclude_species` R0-R2, `exclude_genus` R0-R3. An entry whose taxon is `not_assessed` is kept (never guessed). The KnownClusterBlast corroboration of a removed MIBiG entry goes too. No database is rebuilt.

**Truth (a proxy, not a maintainers' truth set).** The compounds of the cluster's own MIBiG accession in the Af293 ground truth, as the compound table holds them (active or retired), compared by InChIKey skeleton (first block). Clusters with no accession or no structured compound (fumitremorgin, fumisoquin, TAFC, ferricrocin, fumigermin, xanthocillin, fumivaline) have no truth compound: their calls are counted apart (`unscored`) and never as correct. A congener (S2 only) = a recorded missing-gene explanation and a shared MIBiG compound class (NPClassifier was not run: a class proxy). Because the truth entry is Af293's own, `none` is circular by construction; the hold-out rows are the informative ones.

| mode | clusters with truth | S1 precision | S2 precision | recall | S3/S4/none rate |
|---|---|---|---|---|---|
| none | 14 | 10/12 = 0.83 [0.55, 0.95] | 0/1 = 0.00 [0.00, 0.79] | 10/14 = 0.71 [0.45, 0.88] | 1/14 = 0.07 [0.01, 0.31] |
| exclude_strain | 14 | 2/2 = 1.00 [0.34, 1.00] | 1/2 = 0.50 [0.09, 0.91] | 3/14 = 0.21 [0.08, 0.48] | 10/14 = 0.71 [0.45, 0.88] |
| exclude_species | 14 | n/a (0 S1 calls) | 1/2 = 0.50 [0.09, 0.91] | 1/14 = 0.07 [0.01, 0.31] | 12/14 = 0.86 [0.60, 0.96] |
| exclude_genus | 14 | n/a | n/a (0 S2 calls) | 0/14 = 0.00 [0.00, 0.22] | 14/14 = 1.00 [0.78, 1.00] |

Intervals are Wilson 95 %. Labels over all 21 clusters (S1/S2/S3/S4/none): none 15/1/2/0/3; strain 3/2/10/2/4; species 0/2/11/4/4; genus 0/0/13/3/5.

**Reading.** (1) With no hold-out, 15 of 21 clusters are S1, which is retrieval: Af293's own and other A. fumigatus strains' entries. (2) The S1 label depends on same-species references: it vanishes under `exclude_species`, as designed (`s1_taxon_relations` is R0-R2), so no S1 precision under hold-out can be measured on Af293 beyond the strain mode's n = 2. (3) Recall of a truth compound by a transferred S1/S2 record falls from 0.71 to 0.07 once the species is held out; the S3 label then carries the related-but-partial cases. This is the expected effect and shows Af293 cannot calibrate the S1/S2 thresholds. (4) S2 has 2 calls under `exclude_species` (neosartoricin and sartorypyrone, both from R3 same-genus entries): 1 of 2 attaches a truth skeleton; the other is a congener name (neosartoricin vs neosartoricin B).

**S2 claim check (reported, not applied).** Condition: S2 precision under `exclude_species` below 0.80 reverts S2 from `curated_analogue` to `analog_of`. Measured 1/2 = 0.50 [0.09, 0.91]: the point estimate is below 0.80 so `s2_claim_check` reports `condition_met_decision_required`, but n = 2 cannot distinguish 0.50 from 0.80 or 1.00. Nothing was changed: `TOOL_DEFAULTS["curated_match"]["s2_claim"]` stays `curated_analogue` and `rule_version` `1`. Flipping it is a recorded decision of the maintainers (edit the constant and bump `rule_version`); the script never does it. Recommendation: do not decide on this n; decide on the held-out genomes.

## Predicted vs curated (`curated_vs_predicted.tsv`, task 5)

Built from the tree's Chemical Structure report (no join report exists for that older tree) with the same RDKit comparisons as `curated_join.benchmark_rows`, for each S1/S2 record of the `none` mode matched to the consolidated BGC with the largest overlap. Of the 21 clusters, 5 have no S1/S2 record (or no overlapping BGC), 14 have one but no predicted structure (the route is not Assembled or there is no SMILES), and 2 clusters gave 6 compound pairs that were measured: formula agrees in 0 of 6, generic Murcko skeleton in 1 of 6 (hexadehydroastechrome's BGC vs terezine-D), Morgan Tanimoto 0.17 to 0.57. These are 2 clusters: a descriptive count, not an accuracy estimate.

| truth cluster | BGC | label | route | curated compound | formula | skeleton | Tanimoto |
|---|---|---|---|---|---|---|---|
| fumiquinazoline | BGC_045 | S1 | A_ASSEMBLE | fumiquinazoline A | false | false | 0.240 |
| fumiquinazoline | BGC_045 | S1 | A_ASSEMBLE | fumiquinazoline C | false | false | 0.185 |
| fumiquinazoline | BGC_045 | S1 | A_ASSEMBLE | fumiquinazoline D | false | false | 0.173 |
| hexadehydroastechrome | BGC_015 | S1 | A_ASSEMBLE | astechrome | false | false | 0.192 |
| hexadehydroastechrome | BGC_015 | S1 | A_ASSEMBLE | hexadehydroastechrome | false | false | 0.185 |
| hexadehydroastechrome | BGC_015 | S1 | A_ASSEMBLE | terezine-D | false | true | 0.569 |

## Not done (TODO)

The five held-out genomes with the maintainers' truth sets (compound InChIKeys per characterised cluster and the maintainers' own S2 congener rule instead of the class proxy), a current split-tree Af293 run (this used the unsplit tree and the literature loci), the NPClassifier class for the S2 congener test, the thresholds confirmed or revised by the maintainers, and the S2 claim decision on adequate n. The f-BGM (FunBGCs training) and BGC-MAP (MIBiG 4.0) dependencies are not measured here.

Reproduce: `tests/benchmark/curated_holdout_af293.py` (usage in its header; needs the installed `third_party/refhits`, `taxdump`, `curated_bgc`, and the kept tree).
