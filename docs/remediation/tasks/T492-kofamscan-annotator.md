# T492 · KofamScan annotator: KEGG orthologs under KO-specific adaptive thresholds

**Status:** todo

**Feature:** BGC Annotate · new annotator `kofamscan` · annotation pack 2026-10-28, lane EC, position 4

Python · effort M · depends on: T265 · prerequisite of T493 (S1 support, specificity), T474 (ORTH vote) · spec §18, §6.2 P4 ·
comparison rows A08, A09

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
- KofamScan and eggNOG-mapper are both KEGG/eggNOG orthology, and they agreed on 98.3% of proteins with a complete EC in *R. edulis* (Methods Report v2 §12). They therefore form **one** orthology vote in P17, not two. KofamScan's value is the KO-specific adaptive threshold: it corroborates or contradicts an eggNOG KO (T493) and sharpens the ORTH vote.

## Why this card exists

- *R. edulis* §13: of 1,848 proteins whose KOs came from eggNOG only, 684 had independent support.
  - 251 eggNOG-only pathway-specific protein × KO pairs were flagged; 234 of them had no support.
  - Examples: four helvolic-acid P450 KOs on each of 20 P450s, and compound-specific PKS KOs on 19 PKS.
- On Af293 BGC genes, 38 genes carry 31 KOs of the *R. edulis* flagged list. K20981 (LovB) sits on 4 HR-PKS in 4 BGCs.
- FunSuite has no second KO source to corroborate any of them.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A08 · eggNOG KO over-propagation: pathway- or compound-specific KOs.** FunSuite today: Every KEGG_ko value becomes an E3 kegg_ko row (confidence recorded, unread). There is no KofamScan, no specificity flag and no support check. A KO sets no class (the class map has no kegg_ko identifier) and a role only through P4 (A09). It informs the level.
  Measured: R. edulis §13: R1-R4 flagged 251 eggNOG-only pairs (89 proteins, 68 KOs); 234 pairs (73 proteins, 54 KOs) had no support. Examples: four helvolic-acid P450 KOs on each of 20 P450s, and compound-specific PKS KOs on 19 PKS/PKS-NRPS. Cross-check on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix) against the R. edulis flagged-KO union table (Redulis_v6_eggNOG_only_pathway_specific_KOs_UNION.tsv, 66 KOs): 38 Af293 BGC genes carry 31 of these KOs, and 21 of those KOs sit in more than one BGC. K15394 (ACE1) is on 7 genes in 7 BGCs. K21445, K22726, K22727 and K22728 (HelB1-4 P450s) are each on 6 genes in 5 BGCs. K15390 (PsoA) is on 5 genes in 5 BGCs. K20981 (LovB, lovastatin nonaketide synthase) is on 4 HR-PKS in 4 BGCs.
  Code: src/funsuite_bgc_np/bgc_annotate/eggnog.py:240-242; src/funsuite_bgc_np/resources/annotation_class_map.yaml:36-50; src/funsuite_bgc_np/bgc_annotate/reconcile.py:691-698; docs/bgc_annotate.md:2153-2158

## Task

1. **Environment `funsuite-kofamscan`:** KofamScan 1.3.0 (latest tag, 2020-05-17; on 2026-10-27 GitHub `master` was ahead by a README-only commit), HMMER 3.4, ruby and GNU parallel, from bioconda/conda-forge.
2. **Setup tool `kofamscan`.**
   - `profiles.tar.gz` and `ko_list.gz` from `https://www.genome.jp/ftp/db/kofam/`, pinned by size and sha256 of the release current at implementation, extracted at setup.
   - For reference, the *R. edulis* download of 27 Oct 2026 had 27,981 HMMs, profiles md5 `bc68ad2a52ed48812b5496d15c215a7d`.
   - **Licences (not verified by Claude Science):** read and record KofamScan's code licence and KEGG's terms for the KOfam files, and flag them for decision 13 (AGPL review). Never redistributed. If KEGG's terms rule out a default download, make the tool opt-in from the user's own download (as for SignalP 6) and say so in the Outcome.
3. **Run.** `exec_annotation -f detail-tsv` on the sequence-key FASTA of the BGC proteins, against all profiles.
   - Keep every row with its score and its KO threshold; rows marked `*` are assigned.
   - *R. edulis* gotcha: `-r` (reannotate) with an emptied `tmp` directory writes an empty mapper. Build the mapper from the detail table.
4. **Rows.** `kegg_ko` rows with `source: kofamscan`.
   - Qualifiers: `score`, `threshold`, `score_ratio`, `assigned`, `ko_definition`, and `ec_from_definition` (the `[EC:...]` of the definition, normalised by T489).
   - `method: upstream:kofamscan@1.3.0`.
   - Assigned rows are hinted E3, like eggNOG's KO rows. Unassigned rows never inform the level; they exist only as T493's S1 support.
5. **Wiring and tests.** Cache, the three paths, setup, the README row and the data dictionary. A fixture of 3 tiny HMMs with a synthetic `ko_list` (unit tier).

## Files

`src/funsuite_bgc_np/kofamscan.py` · `src/funsuite_bgc_np/bgc_annotate/kofamscan.py` · `workflow/envs/kofamscan.yaml` ·
`workflow/scripts/adapters/kofamscan.py` · `src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/annotation_vocab.yaml` ·
`tests/test_kofamscan.py` · `docs/bgc_annotate.md` (new section, §8, §9) · `docs/third_party_licenses.md`, `NOTICE`, `README.md`

## Verify

```bash
funsuite setup --tools kofamscan && funsuite setup --check-only --tools kofamscan
python -m pytest tests/test_kofamscan.py -q
funsuite bgc-annotate --annotators kofamscan <Af293 run dir>   # runtime, peak RSS, assigned KOs, agreement with eggNOG KOs
```

## Acceptance

The Outcome tabulates, for Af293 BGC proteins, the per-protein KO agreement between eggNOG and KofamScan: identical, overlap, conflict, KofamScan-only and eggNOG-only, as in *R. edulis* §13.

Commit: `feat(bgc-annotate): KofamScan annotator with KO-specific thresholds (T492)`
