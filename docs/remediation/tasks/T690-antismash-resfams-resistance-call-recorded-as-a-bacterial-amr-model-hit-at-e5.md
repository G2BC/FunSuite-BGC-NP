# T690 · antiSMASH's Resfams `resistance` call recorded as a bacterial AMR model hit at E5

**Status:** done (branch `t690-resfams-bacterial-amr-model-hit`, its tip commit; the row is written, documented and tested; live on the real whole-genome Af293 antiSMASH 8.0.4 JSON the base and the branch differ by exactly 2 new `bacterial_amr_model_hit` rows and by nothing else: 0 of 1,066 genes, 0 of 61 BGC summaries and 0 of 4 exports differ; unit tier 11,579 passed and 3 failed in the full run, of which 1 was this card's (a multi-argument `joinpath`, Python 3.10: fixed, `tests/test_python_310_compat.py` and the harvest tests re-run green) and 2 are the `tests/test_starbase_batch.py` ctrl-c tests that fail the same way in T680's full run and pass alone and after `tests/test_server.py` on the base and on this branch (218 passed each); ruff 0; no vocabulary or policies bump; the P15 E4 contribution of the generic Resfams row is left as it is and stays a decision, see Outcome)

**Feature:** BGC Annotate (Step 2) · resistance submodule · annotator `antismash_harvest` (T267) extended

Zero-cost card, and the one that stops an existing signal being both invisible and over-readable. It is the
first R-track card to land after the decision.

## Why this card exists

antiSMASH 8 already emits a `resistance` gene function on every FunSuite run, derived from Resfams, with no
taxon gate. Today that call is either dropped or absorbed into `antismash_gene_function` without a statement of
what the model set is. A reader who sees "resistance" on a fungal gene has no way to know it came from a
bacterial clinical-AMR profile.

## Evidence

Measured for this pack (`resistance_review.md` §4.4, §6.1); the full numbers are in T689's evidence section:

- antiSMASH 8 runs the 123 Resfams profiles with `hmmscan --cut_ga` and maps **every** hit to
  `GeneFunction.RESISTANCE`, with **no taxon gate**. The database is already installed and version-pinned with
  antiSMASH (20.1 MB, 123 profiles, plus a 21.7 MB pressed index), so this card adds **no download**.
- On fungal protein sets the profiles fire on **0.03–0.33 %** of proteins, and what fires is **ABC transporters
  and MBL-fold biosynthetic enzymes** — in the MIBiG Ascomycota set, 10 ABC transporters plus 3 cluster-resident
  biosynthetic enzymes (endocrocin AFUA_4G00220, fusaric acid FVEG_12526), and nothing else.
- Resfams is distributed by the Dantas Lab; **its licence terms could not be verified from a primary source**.
  Using the copy antiSMASH already installs avoids the question entirely — this card must not vendor or
  redistribute Resfams independently.

## Task

1. New feature type **`bacterial_amr_model_hit`** (owner: this card), gene scope, evidence class
   `imported_tool_output`, **`level_hint` E5 — recorded, never informing a level, never setting a role**, under
   the existing P15 (antiSMASH's bacterial-trained predictions are capped and TTA-style rows never inform).
2. Written by `antismash_harvest` from the antiSMASH `resistance` gene function, with `qualifiers` carrying the
   Resfams profile name and accession, the bitscore, the threshold mode (`--cut_ga`) and the explicit field
   `model_set: "Resfams (bacterial clinical AMR)"`.
3. **The row's own prose is part of the card.** The summary sentence is of the form *"matches bacterial AMR
   profile `<name>`"* and must never read "resistance gene". A unit test asserts the string.
4. The gene's role is unchanged. A BGC-resident ABC transporter keeps `transport` (its TCDB/Pfam evidence),
   which is the correct annotation: efflux pumps are both the commonest real fungal self-protection mechanism
   and the commonest meaningless hit, and without expression or knock-out evidence the two are
   indistinguishable.
5. `docs/bgc_annotate.md` §11 (the antiSMASH harvest) and §9 (fungal applicability) record the model set, the
   measured fungal yield and the reason for E5.

## Files

`src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/bgc_annotate/reconcile.py`,
`docs/bgc_annotate.md`, `tests/test_annotation_antismash_harvest.py`.

## Acceptance

On a fixture antiSMASH JSON carrying a `resistance` gene function, one `bacterial_amr_model_hit` row is written
at E5 with the profile name and `model_set`; the gene's role and level are byte-identical to the pre-card
values on a copy of the Af293 results tree; the summary string test passes.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T680 is board **T690**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

Verify first where antiSMASH's `gene_functions` `resistance` goes today: on the recovery head neither `bgc_annotate/antismash_harvest.py` nor `antismash_module_map.yaml` names it, so it is either an `antismash_gene_function` row with no statement of its model set or a mapped-to-other snippet.

## Decided

(empty until the user decides)

## Outcome

Built 2026-11-04 on `vr-pack-wave4`, branch `t690-resfams-bacterial-amr-model-hit`.

**Where the call went before the card** (checked on the recovery head, not assumed). `antismash_harvest` read it twice and said nothing of the model set: (1) the
`genefunctions` tool `resist` of the JSON is mapped by `antismash_module_map.yaml` to an `antismash_gene_function` row at E4 (database `Resfams`, qualifiers
`function: resistance` and `genefunctions_tool: resist`); (2) the CDS qualifier `gene_kind` gives an `antismash_gene_kind` row, which is `resistance` only for a gene
whose single function is `resistance` (smCOG wins otherwise). Neither names a class of the class map or P6, so neither ever set a role; both inform the level at E4
(P15's cap). Nothing was dropped and nothing said "bacterial".

**What antiSMASH 8.0.4 writes** (read in the `funsuite-antismash` env: `antismash/detection/genefunctions/tools/resistance.py` and `tools/core.py`):
`hmmscan --cut_ga` of every CDS against `resfam/Resfams.hmm`, the best hit of each CDS, every hit mapped to `GeneFunction.RESISTANCE`, no taxon gate. The JSON keeps, per
hit, `reference_id` (the profile NAME), `bitscore`, `evalue`, `query_start`, `query_end` and `function_mapping[<cds>]: "resistance"`; the CDS gets the line
`resistance (resist) <profile>`. **It keeps neither the accession, nor the description, nor the GA cut-offs, nor the threshold mode** (`--cut_ga` is the constant of
`resistance.py`). Those three are fields of the profile in the installed `Resfams.hmm` (123 profiles, unique NAMEs and ACCs, `GA` on every profile).

**What changed.**

- `src/funsuite_bgc_np/bgc_annotate/antismash_resfams.py` (new): the constants (`MODEL_SET`, `THRESHOLD_MODE`, the wording `matches bacterial AMR profile <name>`), the reader of
  the installed `Resfams.hmm` through pyhmmer (HMMER's own reader; 8 ms for the real file; the file's size and sha256), and `row_qualifiers`.
- `antismash_module_map.yaml` 1.3.0: `genefunction_tools.resist.also: {feature_type: bacterial_amr_model_hit, level_hint: E5}`; `antismash_harvest.py` (`HARVEST_VERSION` 7): the
  second row of each Resfams best hit, the file read once per run, its identity in the cache key (`parameters.resfams`), the summary's `resistance_models`, one warning
  when a row was made without the file.
- **Design choices.** (a) The generic `antismash_gene_function` row and the `antismash_gene_kind` row are left byte for byte as they were: the acceptance is that no role and no
  level moves, and the E4 they give is P15's, a policy this card does not change. The new row is in `never_informs_level` (and capped at E5), so it adds no support item
  to P14 and is never a deciding row: there is no double counting, and the old rows cannot inform a resistance role (nothing names them). (b) The accession and GA cut-offs
  come from the host's copy of `Resfams.hmm`, optional: without it (or with an unreadable one) the row is written with the JSON's name, `profile_metadata:
  "file_not_read"`, null accession, a run-summary reason (never a path) and one warning. The file is not vendored or copied (its licence could not be read from a primary
  source). (c) The row's prose lives in `feature_label` and is a tested string; the only place "resistance" appears in the row is `antismash_function`, upstream's own label, a qualifier.
- Docs: `docs/bgc_annotate.md` §9 (the antiSMASH row), new §9.2 (the two rows side by side, what the JSON keeps, the measured fungal yield with the Af293 row, the reason for E5, no
  double counting), §9.1 item 3, §11 (table row, item 5, new item 8), §4.1, the declared-overlaps row, §33; `docs/data_dictionary.md` (the type's row, the row's fields and the
  summary's `resistance_models`); `README.md`; `CLAUDE.md`.
- Tests: `tests/test_annotation_antismash_harvest.py` (the foundation's exemption for this type DELETED; `TestBacterialAmrModelHit` 10 tests, `TestResfamsFile` 3, 2 map
  mutants; the shared fixture now has a synthetic `Resfams.hmm` made of real pyhmmer-built profiles with made-up accessions), `tests/test_annotation_asf_integrity.py` (the
  pinned harvest version).

**Verified.**

- Unit: `tests/test_annotation_antismash_harvest.py` 51 passed (35 before); four source mutants each fail the tests (wording "resistance gene": 2 fail; hint E3 with the type off
  `never_informs_level` and uncapped: the no-role/no-level test and the E5 test fail; no `also` row: 13 fail; the file never read: 6 fail). Full unit tier on this branch: 11,579 passed, 3 failed, 804 subtests passed, 710 s (the 3: the joinpath finding above, fixed; the two starbase ctrl-c tests, load- or order-dependent, not touched by this card: both pass alone, and `tests/test_server.py` + `tests/test_starbase_batch.py` is 218 passed on `vr-pack-wave4` and on this branch). After the fix: `test_python_310_compat`, `test_annotation_reconcile`, `test_virulence_resistance_foundation`, `test_docs_layout` and the harvest and ASF tests, 629 passed; `ruff check src workflow tests` 0. No workflow, web or contract file changed, so no snakefmt, `snakemake -n`, npm or browser check was due.
- **Live, real data, no antiSMASH run.** `funsuite bgc-annotate --annotators antismash_harvest --cpus 2` on copies of the real Af293 whole-genome tree (the BGC Mining
  consolidation of 61 BGCs and 1,066 genes and the 106 MB antiSMASH 8.0.4 JSON, 9,823 CDS, from the T443d scratch tree of an earlier session, read-only; copies in
  `$SCRATCH/t690/af293-{base,branch}`), base `bd3dc25c` against this branch, the real installed `Resfams.hmm` (sha256 `780a0afd…bfdc0`) through
  `FUNSUITE_ANTISMASH_DIR`, 6.5 s and 1.1 GB each: **2 new rows, nothing else**. `bacterial_amr_model_hit` on AFUA_6G03470 (`ABC_efflux`, RF0007, GA 245, bitscore 256.9, E-value
  2.3e-78, span 115-617, gene role `unknown_conserved`, E3) and on AFUA_4G00220 (`ClassB`, RF0054, GA 79, bitscore 79.7, 1.3e-24, span 47-229, the endocrocin
  cluster's metallo-beta-lactamase-fold enzyme, `unknown_conserved`, E3); their generic `antismash_gene_function` rows stay E4. 4,657 base evidence rows unchanged; 7,199
  BGC rows identical; **0 of 1,066 `GeneAnnotation`s differ in any field** (role, level, class, integrity, flags, conflicts, EC, summary, evidence ids), **0 of 61 BGC
  summaries**, and the four exports (`fungi_bgc_annotated.tsv`, `.gff3`, `_genes.tsv`, `fungi_bgc_curated_compounds.tsv`) are byte-identical. Of the 138 Starship trees of the
  Starbase batch on this Mac none has a Resfams hit (0 of 138 JSONs), so Af293 is the real tree with hits; the committed 183 KB fixture has one (ABC_efflux).
- A tree annotated before harvests again once (cache key); here that is the 6 s above, no other annotator's cache is touched.

**Not verified.** The role and level of the Af293 genes were compared with the harvest as the only annotator (reconciliation runs on its rows alone); a full 17-annotator
re-run of Af293 was not made (the other annotators' tables are not in the tree available here), but no code of reconciliation, the policies, the class map or the vocabulary
changed and the new type is in `never_informs_level`, which the unit tests prove at the row and at the run level. The web does not show the row (T695 owns the words;
the row is in no gene's `evidence_ids`, so the evidence drawer never lists it). A Linux run was not made (no platform-dependent code: pyhmmer reads the file).

**Decision for the user (not taken here).** The generic `antismash_gene_function` row of the Resfams hits, and the `antismash_gene_kind` row when it is `resistance`, still
inform their gene's level at E4 (P15), as before. T689's R1 says a bacterial AMR model hit is E5 and informs no level; the card's own acceptance (byte-identical level)
keeps the old rows as they are. If the user wants those two rows to stop informing the level too, it is one data change in `annotation_policies.yaml` (a `caps` row with
`qualifier: {genefunctions_tool: [resist]}` at E5, or a `never_informs_level.qualifiers` entry) plus a policies version bump; on the two Af293 genes it moves nothing (both are E3
by other evidence), and it would change a gene whose only evidence is a Resfams hit from E4 to E5. No Af293 gene is in that case.

**Follow-ups noticed.** (1) T695 should read `bacterial_amr_model_hit` rows from the BGC-level rows endpoint family or add a gene-row path: the gene evidence endpoint serves
only the rows a gene's `evidence_ids` name, and this row is in none. (2) Resfams' own licence text is still unread from a primary source (carried by the review's §11).
