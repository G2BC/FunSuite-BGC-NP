# T490 · Swiss-Prot Fungi reference build: per-EC evidence codes and KEGG cross-references

**Status:** todo

**Feature:** BGC Annotate · `reference_homology` (T270) · annotation pack 2026-10-28, lane EC, position 2

Python · effort M · depends on: none · prerequisite of T493 (S2 KO support), T474 (REF vote), T476 (names) · related: T445 (claim-level
ECO; this card stores the per-EC evidence T445 reads) · spec §17 · comparison rows A11, A08, A09

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U5** The Swiss-Prot reference set stays **Swiss-Prot Fungi** (UniProt's fungal division). A brief Ascomycota-only instruction of the same day was withdrawn by the user; scope = Fungi for Swiss-Prot and MIBiG 5.
- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.

## Why this card exists

- **A11.** `reaction_class` and the REF vote of the EC consensus need evidence **per EC**, not per entry. 14 of the 37 Af293 E1 references behind reaction classes are experimental only through FUNCTION text.
- **A08/A09.** The S2 support of an eggNOG KO (a Swiss-Prot reference linked to the same KO) needs UniProt's `DR KO` cross-references. The builder drops them today.
- **Scope stays Fungi (U5).** The current build has 38,451 entries: 12,724 flagged experimental and 17,090 with an EC. Claude Science counted them from `third_party/refhits/swissprot_fungi.refs.tsv` on 2026-10-28; with the pinned taxdump, 35,345 are Ascomycota and 3,106 other fungi.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A11 · 'Experimentally characterised' not enforced per EC for reaction_class.** FunSuite today: swissprot_reference collects every EC of DE and CATALYTIC ACTIVITY whatever its own evidence tag. The entry is 'experimental' when FUNCTION, an EC or a CATALYTIC ACTIVITY carries ECO:0000269. reaction_class is the confirmed E1 reference's full EC list, from one reference and one source.
  Measured: FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 38 genes have a reaction_class. For 14 of the 37 Swiss-Prot E1 references behind them, the experimental basis is ECO:0000269 on FUNCTION only, with no experimental EC or CATALYTIC ACTIVITY. Examples: gliI Q4WMJ9 ('Probable aminotransferase') → EC 2.6.1.-; psoA Q4WAZ9 → EC 2.3.1.-, 6.3.2.-; fsqF Q4WD47 → EC 6.3.2.-; xanG Q4WED5 → EC 1.14.-.-. 25 of the 37 are self-hits (identity ≥0.99).
  Code: src/funsuite_bgc_np/refhits_db.py:621-651; src/funsuite_bgc_np/bgc_annotate/reconcile.py:909-919; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1352-1357; src/funsuite_bgc_np/resources/annotation_policies.yaml:83-85; docs/bgc_annotate.md:1899; docs/bgc_annotate.md:515-524
- **A09 · P4 primary-metabolism filter relies on uncorroborated eggNOG KOs.** FunSuite today: P4 reads any eggNOG kegg_ko on the 2,900-KO list. It flags housekeeping_candidate and, at a BGC edge, sets role housekeeping_likely unless the gene's own class gives a role at E3. eggNOG confidence is not read, and no KofamScan or Swiss-Prot corroboration is required.
  Measured: R. edulis §13 numbers above. FunSuite's own measured false positives (spec §23 item 10): K00002 from an aldo-keto reductase on a zinc ADH (AFUA_6G00510), K01593 on a transposase-domain protein (AFUA_6G09470), K01113 on a zinc ADH (AFUA_6G09590). On Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 95 genes flagged housekeeping_candidate and 29 housekeeping_likely. 40 of the 101 P4-list KO rows on flagged genes have eggNOG confidence 'low'; 5 of the 29 housekeeping_likely genes rest on a 'low' KO. Af293's own proteins are eggNOG seeds (median seed identity 1.0), so these figures are a best case for a novel genome.
  Code: src/funsuite_bgc_np/resources/annotation_policies.yaml:93-106; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1661-1678; docs/bgc_annotate.md:530-555; docs/bgc_annotate.md:3018-3025; src/funsuite_bgc_np/resources/primary_metabolism_kos.yaml:1-20

## Task

1. **Per-EC evidence.**
   - Parse `DE   EC=<ec> {ECO:...}` and each `CC   -!- CATALYTIC ACTIVITY:` block (its `EC=` and `Evidence={ECO:...}`).
   - Store `ec_evidence: {ec: [ECO codes]}` and `ec_experimental: [ec]`. An EC is experimental when ECO:0000269 sits on its CATALYTIC ACTIVITY block or on its `DE` EC.
   - The entry-level `experimental` flag keeps its current meaning; T445 owns that.
2. **KEGG cross-references.** Parse `DR   KO; Kxxxxx; -.` into `kegg_ko: [..]` (UniProt CC BY 4.0).
3. **Scope record.** The manifest and the `reference_homology` tool run record `taxon_scope: Fungi (UniProtKB taxonomic division; NCBI taxid 4751)`. The constant `REFERENCE_TAXON_SCOPE = {"swissprot": "fungi_division", "mibig": [4751]}` makes the scope explicit (any change is a data bump).
4. **Builder bump.** Same pinned `uniprot_sprot_fungi.dat.gz` (2026_03, same sha256), new builder version. Rebuild the leakage-free benchmark DIAMOND database (gold-set accessions and their neighbours at ≥ 95% identity) and report `benchmark_excluded.tsv` counts.
5. **Af293 regression.** No level or role change is expected; the new fields are read only by T493, T474 and T476. Report that the rows are otherwise identical.

## Files

`src/funsuite_bgc_np/refhits_db.py` · `src/funsuite_bgc_np/bgc_annotate/refhits.py` · `src/funsuite_bgc_np/defaults.py` ·
`src/funsuite_bgc_np/setup_tools.py` · `tests/test_refhits_db.py` · `tests/test_reference_homology.py` · `docs/bgc_annotate.md` §17 ·
`docs/data_dictionary.md`

## Verify

```bash
funsuite setup --tools refhits && funsuite setup --check-only --tools refhits
python -m pytest tests/test_refhits_db.py tests/test_reference_homology.py -q
```

## Acceptance

- Every Swiss-Prot Fungi reference has `ec_evidence`, `ec_experimental` and `kegg_ko` fields (empty lists allowed).
- The Outcome reports:
  - how many of the 17,090 EC-bearing entries have at least one experimental EC (expected ≤ 7,099, the number flagged experimental that carry an EC, memory M11);
  - how many entries carry a KO cross-reference.

Commit: `feat(refhits): per-EC evidence codes and KEGG cross-references in the Swiss-Prot Fungi build (T490)`
