# T488 · Low-severity bundle from the comparison (tests, labels, small rules)

**Status:** done (t488-low-severity-annotation-bundle, this commit; items 1-7, 9 and 10 done and tested, item 8 (C11) deferred to T450 on the orchestrator's instruction because a comment-only edit of workflow/envs/deeploc2.yaml re-hashes the env; B10 measured, constants unchanged; ruff 0, pytest -m "not integration" 7,073 passed and 1 server test that fails only under full-suite load and passes alone, web suite 1,861 passed; live A/B on the Af293 tree from its caches changes one gene; not run: snakefmt/snakemake -n (no workflow file changed), a headless-Chrome render (no web file changed), reference_homology/kofamscan/cupp/hitec in the live run (this host's databases predate the code))

**Feature:** BGC Annotate · annotation pack 2026-10-28, lane Provenance, position 2 (last)

Python · effort M (split if it exceeds about ten files) · depends on: T477 (B12 part) · comparison rows B04, B07, B09, B10, B18, B22, B26, C11, C20, A01

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.

## Why this card exists

These are the low-severity items of the accepted package that are not folded into another card. Each is small; take them in the order listed.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B04 · P8 sm_overlap family list omits AA4 (vanillyl-alcohol oxidase).** FunSuite today: SM_OVERLAP_FAMILIES = {AA1, AA3, AA7} and P8 cazy_families [AA1, AA3, AA7]. The class map's own sm_oxidoreductase class vao_bbe_flavin_oxidase is "flavin oxidase of the vanillyl-alcohol oxidase / berberine bridge enzyme family" (PF08031, PF01565), i.e. the CAZy AA4 (VAO) fold as well as AA7.
  Measured: Computed here: of 80 R. edulis dbCAN3 AA calls, every AA7 (20) is on FAD_binding_4/BBE, every AA3 (17) on GMC_oxred, every AA1 (4) on Cu-oxidase, and both AA4 calls (REDUTMP_013470, REDUTMP_092650) on FAD_binding_4 + FAD-oxidase_C. Neither AA4 call had CUPP or eggNOG support.
  Code: src/funsuite_bgc_np/bgc_annotate/cazy_families.py:15; src/funsuite_bgc_np/resources/annotation_policies.yaml:208; src/funsuite_bgc_np/resources/annotation_class_map.yaml:165-173; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1312-1328
- **B07 · CAZy subfamily rule.** FunSuite today: No CAZy subfamily is asserted as class or subclass: subclass_from cazy_family uses the family feature_id (GH16), and CAZy subfamilies appear only as the cazy_subfamilies qualifier (from dbCAN HMM subfamily models and DIAMOND names). The cazy_subfamily feature type is a dbCAN-sub eCAMI group (GH3_e265), not a CAZy subfamily.
  Measured: Computed here: 292 R. edulis pairs carry a dbCAN3 subfamily call, but only 72 pass the CUPP-equality rule; dbCAN HMM and DIAMOND subfamilies conflict in 1 pair.
  Code: src/funsuite_bgc_np/bgc_annotate/cazy.py:255-260; src/funsuite_bgc_np/bgc_annotate/cazy.py:270-299; src/funsuite_bgc_np/resources/annotation_class_map.yaml:416-434
- **B09 · MEROPS M77 ("tryptophanyl aminopeptidase") on DMATS prenyltransferases.** FunSuite today: The pinned library holds four M77 units named "tryptophanyl aminopeptidase 7-DMATS/FgaPT1/FtmPT1/cdpNPT-type peptidase" (A. fumigatus, clan MV). Best hits to them give peptidase_family M77 rows; class precedence keeps dmats_prenyltransferase, and "peptidase" is named as another class.
  Measured: None from R. edulis (no M77 hit). FunSuite Af293 run: 7 M77 rows (AFUA_2G17990, 2G18040, 3G12930, 7G00170, 8G00210, 8G00250, 8G00620, several at 100 % identity). Every DMATS gene checked has "Other classes in its evidence: peptidase".
  Code: src/funsuite_bgc_np/resources/annotation_class_map.yaml:119; src/funsuite_bgc_np/resources/annotation_class_map.yaml:405-415; results/GCF_000002655.1/bgc_annotate/evidence/merops.tsv (run output); results/GCF_000002655.1/bgc_annotate/bgc_annotate.json (run output)
- **B10 · MEROPS DIAMOND sensitivity and target count.** FunSuite today: TOOL_DEFAULTS["merops"]: --sensitive, E 1e-5, --max-target-seqs 5, --max-hsps 1; best hit by bitscore, then E-value, then MERNUM.
  Measured: Not measured here (no like-for-like rerun).
  Code: src/funsuite_bgc_np/defaults.py:177-182; docs/bgc_annotate.md:2377-2383
- **B18 · P450 definition: PF00067 GA vs InterProScan PF00067/IPR001128.** FunSuite today: Candidate = InterProScan Pfam PF00067 match or any signature integrated in IPR001128 (PF00067, PRINTS PR00385); candidate_by records the signatures.
  Measured: Computed here on the R. edulis InterProScan 6.0.3.0 TSV: 59 proteins with IPR001128, 59 with PF00067, 44 with PR00385, 0 PRINTS-only. FunSuite's rule selects exactly the report's 59.
  Code: src/funsuite_bgc_np/bgc_annotate/p450.py:116-117; docs/bgc_annotate.md:2610-2616
- **B22 · P450 heme-thiolate Cys integrity.** FunSuite today: catalytic rule p450_heme_thiolate: the PF00067 heme-thiolate Cys at its match state (references P450nor Cys352, P450 BM3 Cys401). E2 for cyp_clade needs it competent.
  Measured: R. edulis: Cys present at HMM 411 in 57/59, 2 not covered (truncated domains); canonical FxxGxRxCxG in 45/59 (14 non-canonical with Cys present).
  Code: docs/bgc_annotate.md:1723; src/funsuite_bgc_np/resources/annotation_policies.yaml:282-283
- **B26 · TF list: obsolete InterPro IDs in InterPro 110.0.** FunSuite today: Six deleted accessions (IPR000005, IPR001808, IPR004022, IPR007087, IPR008895, IPR012294) match through the 110.0 entries integrating their former member signatures; IPR012294 matches through SSF55945 (integrated nowhere).
  Measured: R. edulis TF_list_Shelest2017_InterPro_tier_classification.tsv: 7 obsolete rows over the same 6 distinct IDs (IPR008895 maps to IPR046757 and IPR013272). Mappings differ in detail: the report maps IPR012294 -> IPR012295 and IPR000005 -> IPR018060, while FunSuite uses IPR018060, IPR018062 and IPR020449 for IPR000005.
  Code: docs/bgc_annotate.md:1555-1560; docs/tf_list_validation.md:96-100; src/funsuite_bgc_np/resources/tf/tf_domains.tsv (status deleted, match_accessions)
- **C11 · DeepLoc helper env: documented setuptools/pkg_resources boundary is wrong.** FunSuite today: workflow/envs/deeploc2.yaml comment says pkg_resources is "no longer" shipped by setuptools >= 81, and pins setuptools 75.8.2 (also torch 2.5.1, transformers 4.46.3).
  Measured: Checked here from the PyPI wheels: setuptools 80.9.0 and 81.0.0 contain pkg_resources/__init__.py; 82.0.0 does not. R. edulis ran DeepLoc Accurate with setuptools 81.0.0.
  Code: workflow/envs/deeploc2.yaml:25-26; workflow/envs/deeploc2.yaml:44; src/funsuite_bgc_np/deeploc2.py:127
- **C20 · P11 signal-peptide exception: SP source unspecified (policy not yet implemented).** FunSuite today: P11 (annotation_policies.yaml) keeps an unconfirmed-source or ORF-rescue gene ≤E4 unless its BGC holds PF11807 (DUF3328) and the gene has a signal_peptide row. The feature type, not a tool, is named, so SignalP, DeepTMHMM2 and Phobius SIGNAL_PEPTIDE rows would all qualify. reconcile.py has no P11 implementation (grep finds only the docstring mention), consistent with T283/T291 being unbuilt.
  Measured: Af293 SP agreement: SignalP-only 7, DeepTMHMM2-only 12 of 104 SP proteins (C02); R. edulis SignalP-only 24, TMbed-only 73.
  Code: src/funsuite_bgc_np/resources/annotation_policies.yaml:249-253; docs/bgc_annotate.md:680-681; src/funsuite_bgc_np/bgc_annotate/reconcile.py:21
- **A01 · InterProScan release, members, modes.** FunSuite today: Same release and data: INTERPROSCAN_VERSION 6.0.3.0 and INTERPRO_DATA_VERSION 110.0, with upstream's TreeGrafter fix 3c7942b installed at setup, sha256-pinned and in the cache key. Same command flags: --goterms --pathways --formats json,tsv --no-matches-api, NXF_OFFLINE. SignalP-Euk runs in licensed fast mode. FunSuite runs DeepTMHMM2 and SignalP 6 always, does not run TMbed (card T329) and has no Phobius installer.
  Measured: None needed: the two runs use the same software and data. The member differences (DeepTMHMM2 vs TMbed) concern localization, which belongs to the localization track.
  Code: src/funsuite_bgc_np/interproscan.py:6-19; src/funsuite_bgc_np/interproscan.py:108; src/funsuite_bgc_np/interproscan.py:119; src/funsuite_bgc_np/interproscan.py:376-379; docs/bgc_annotate.md:965-979; docs/bgc_annotate.md:1159-1172

## Task

1. **B04.** Add AA4 to P8's `cazy_families` and to `cazy_families.SM_OVERLAP_FAMILIES`; make one read the other, with a test that they stay equal.
2. **B07.** `feature_label` "eCAMI group <model> of <family>" on `cazy_subfamily` rows (label only).
3. **B09.** Regression test: a DMATS with an M77 row keeps `dmats_prenyltransferase`.
4. **B10.** MEROPS DIAMOND A/B on the Af293 proteome: `--sensitive`/5 targets against `--more-sensitive`/25. Change the constant only if a BGC gene changes family.
5. **B18.** A protein with PR00385 only is a P450 candidate whose summary says "PRINTS fingerprint only, no PF00067 match".
6. **B22.** `motif_canonical` qualifier on the heme-Cys integrity row.
7. **B26.** Test that each deleted InterPro accession of the TF list resolves to a current InterPro 110.0 entry or signature.
8. **C11.** Correct the DeepLoc env comment on the setuptools/`pkg_resources` boundary (≥ 82). **Not done here (the orchestrator's instruction): see the Outcome.**
9. **C20.** Specify P11's `exception_gene_sources` (SignalP, then DeepTMHMM2 or Phobius only when SignalP did not run) before T283/T291 are built.
10. **A01.** Name 3c7942b as an unreleased upstream patch on top of InterProScan 6.0.3.0 in the report text. At each release check, test whether a tagged release contains PR #360.

## Files

`src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/bgc_annotate/cazy_families.py` · `src/funsuite_bgc_np/bgc_annotate/cazy.py` · `src/funsuite_bgc_np/bgc_annotate/p450.py` · `src/funsuite_bgc_np/bgc_annotate/catalytic.py` · `workflow/envs/deeploc2.yaml` (comment only) · `tests/` (one file per item) · `docs/bgc_annotate.md` §6.2 P8/P11, §12, §16, §19, §22

## Verify

```bash
python -m pytest tests -q -k "cazy or p450 or merops or tf_list or catalytic"
```

## Acceptance

Each item's test passes. B10's A/B result is in the Outcome.

Commit: `chore(bgc-annotate): low-severity items from the R. edulis comparison (T488)`

## Outcome

Branch `t488-low-severity-annotation-bundle`, based on the local `t483-go-hygiene-overpropagation` (`3040f138`). Policies are **1.16.0** (renumbered at merge from the 1.15.0 the card wrote: T474 merged first and holds 1.15.0)
(T474, the EC consensus, runs in parallel with a version of its own; the orchestrator renumbers at merge). Nine of the ten items are
done; **item 8 (C11) waits for T450** (below). The bundle is nine source files and the tests, so it was not split; T508 is unused.

| Item | Row | What was done |
|---|---|---|
| 1 | B04 | AA4 is in P8's `cazy_families` (`annotation_policies.yaml`) and the list is written **once**: `cazy_families.SM_OVERLAP_FAMILIES` reads it from the policy (`policy_sm_overlap_families()`), `SM_OVERLAP_POLICY` is built from it, and `parse_resources` refuses a list that is not `AA<n>` names once each. Tests: the policy list equals `SM_OVERLAP_FAMILIES`, AA4 rows carry `sm_overlap` (dbCAN, eggNOG-mapper), AA4 + `vao_bbe_flavin_oxidase` is a P8 conflict for dbCAN's row and for the consensus. Rows versions: `dbcan` 3 and `eggnog_mapper` 4 (both in the *reading* key: cached chunks are re-read from their kept files, no tool runs) and `cupp` 3 (in its cache key: an opt-in CUPP tree runs CUPP once more, about 40 s). |
| 2 | B07 | `cazy_subfamily` rows carry `feature_label` = `eCAMI group <model> of <family>` (`cazy.subfamily_label`); nothing else moved. The spec says no CAZy subfamily is a class or a subclass. |
| 3 | B09 | `TestDmatsWithAnM77Row`: a DMATS (PF11991) with an M77 row keeps `dmats_prenyltransferase` / `scaffold_biosynthesis` and names `peptidase` among its other classes, on three real Af293 units; the M77 row alone is a peptidase. No code change (the class-map order is the rule). |
| 4 | B10 | **A/B, no change.** See below. |
| 5 | B18 | A P450 candidate with no Pfam PF00067 match (PRINTS PR00385 only) says `PRINTS fingerprint only, no PF00067 match`: `candidate_by` + `candidate_basis` on every row of its gene, and `candidates.without_pf00067` in the summary (`p450.candidate_basis`; `P450_VERSION` 2). Rows of an ordinary candidate are byte for byte what they were. |
| 6 | B22 | The heme-Cys `catalytic_site` row carries `motif`, `motif_window`, `motif_canonical` (F-x-x-G-x-R-x-C-x-G around the Cys), `motif_source`, `motif_note` (`catalytic.SiteMotif`, `SITE_MOTIFS`; `CATALYTIC_VERSION` 2). Evidence only: the integrity label is unchanged. The motif is in code, not in `catalytic_rules.yaml`, whose sha256 is every row's `db_version`. |
| 7 | B26 | `test_each_deleted_accession_resolves_to_a_current_interpro_110_entry_or_signature` over the new fixture `tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv` (made by `trim_interpro_resolution.py` from the installed InterPro 110.0 `entries.json`; no network and no install in the unit tier), a doc cross-check and an `integration` twin that re-derives the fixture from an installed release (passes here with `FUNSUITE_INTERPROSCAN_DIR` set). |
| 8 | C11 | **Not done here.** `workflow/envs/deeploc2.yaml` is a Snakemake-hashed env file: a comment-only edit renames the env every rule uses and forces `funsuite setup` on every host (CLAUDE.md). The correction (setuptools 80.9.0 and 81.0.0 ship `pkg_resources/__init__.py`; 82.0.0 does not, so the boundary is >= 82, not >= 81; *R. edulis* ran DeepLoc Accurate with 81.0.0) **must be batched with T450 (locked envs)**, which re-hashes the envs anyway. No file under `workflow/envs/` was touched. `src/funsuite_bgc_np/deeploc2.py:127` was not checked for the same sentence. |
| 9 | C20 | P11 carries `exception_gene_sources` (SignalP, then DeepTMHMM2 or Phobius only when SignalP did not run), validated by `parse_resources` and a test that the three names are the tools of `localization`'s `signal_peptide` sources; spec §6.2 P11 says it. Nothing applies it yet (T283/T291). |
| 10 | A01 | The annotator summary carries `unreleased_patch` (`interproscan.treegrafter_patch`, from the run's own record): InterProScan 6.0.3.0 with the unreleased upstream patch `bin/treegrafter.py` of commit `3c7942b` (pull request #360), repeated in the run log; the release check is written in §12 item 10 and was done on 2026-10-29: the newest tag is 6.0.3.0 (script sha256 `bf30c68a…`, the defect), pull request #360 is still open (7 commits, head `67ba715`), and its head file equals the pinned one (`660ae901…`). No tagged release holds the fix. |

**B10 (MEROPS A/B).** `funsuite merops` with `--sensitive` / 5 targets (the constants) against `--more-sensitive` / 25, DIAMOND 2.2.8,
MEROPS 12.5 builder 2, `GCF_000002655.1`. The 1,065 BGC proteins: 29 families in both, **identical in every field**. The whole
Af293 proteome (9,823 proteins, 2 s each): 302 proteins with a family in both and **the same best unit for each**; four
differences in detail (one longer alignment of the same unit S33.973, query coverage 0.77 to 0.987 and bit score 73.6 to 92.4,
and three second-best units) and one protein that gains M38 among its targets. No BGC gene changes its family, so
`TOOL_DEFAULTS["merops"]` is unchanged.

**Live A/B on the real Af293 tree** (`cp -c -R` of `results/GCF_000002655.1` of 2026-10-23, base `3040f138` against this card, the cached
annotators served from their caches, a guard that forbids any annotator search except `merops`, `p450`, `catalytic_integrity`,
`antismash_harvest`, `context_ingest`; 35 s each; InterProScan, eggNOG-mapper and run_dbcan did not run: their chunks were re-read from
the kept files; `localization` failed in both runs on the guard, one protein of a stale cache; `reference_homology`, `kofamscan`,
`cupp` and `hitec` were left out of both runs because this host's databases are older than the code): **of 1,066 genes one changes**,
AFUA_1G17520 (dbCAN AA4 on `vao_bbe_flavin_oxidase`, `tailoring`, E3), which gains a P8 conflict, its evidence id and its note; no
role, level, class, subclass, integrity or flag changes anywhere and no BGC summary changes. The evidence tables that differ are
`dbcan.tsv` (labels, AA4 `sm_overlap`) and `catalytic_integrity.tsv` (motif qualifiers: 30 heme-Cys rows on the 32 P450 genes, 21
canonical, 9 not); `p450.tsv` is byte-identical (no PRINTS-only candidate: all 32 have PF00067, 23 PR00385). The seven M77 genes
stay `dmats_prenyltransferase`.

**Verification.** `ruff check src workflow tests` 0; the unit and heuristic tiers and the web suite as in the commit report;
`snakefmt` and `snakemake -n` not run (no workflow file changed).

**Noticed, not done.** (a) `src/funsuite_bgc_np/deeploc2.py:127` (cited by the C11 row) holds no boundary sentence: it maps the import name
`pkg_resources` to `setuptools`. The wrong sentence is the comment at `workflow/envs/deeploc2.yaml:25-26` alone; CLAUDE.md's
"setuptools < 81" for that env and `corefinder.py:110`'s `setuptools<81` (CoreFinder's own env) state pins, not the boundary, so
T450 can re-pin or keep them. (b) A cached tree's `cupp` runs CUPP once more because its rows version is
in its cache key (the other two annotators re-read); if that cost matters, `cupp` would need a reading key, as `dbcan` and
`eggnog_mapper` have. (c) T474 (EC consensus) and this card both bump `annotation_policies.yaml` and `eggnog.ROWS_VERSION`: expect
a mechanical conflict at merge (policies version, the changelog line, the `eggnog_mapper` rows version).
