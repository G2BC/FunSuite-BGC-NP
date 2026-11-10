# T774 · MASPR is asked about the gene's protein from the GenBank BGC Mining wrote, as PARAS is

**Status:** done (t774-maspr-reads-the-genbank-protein, this commit; unit tier 13,620 passed, ruff 0, web 3,552 tests 0 failed, build ok, live MASPR on the real *Rickiella edulis* tree: report of the harvest-covered BGCs byte for byte unchanged, REDUTMP_054110 now called `Aad`; Snakemake not exercised, no workflow file changed)

**Feature:** Chemical Structure

Chemical Structure · effort S · depends on: T765 (PARAS reads the GenBank; `GenbankProteins`, the single-A-domain join), T356 and T194 (MASPR's protein and its join) · the user, 2026-11-10

## Decided (the user, 2026-11-10)

T765 gave PARAS the gene's `/translation` from `consolidated/fungi_bgc_consolidated.gbk` (`c_step1_bgc_mining/bgc_mining.gbk` in layout 2) for a gene the antiSMASH harvest holds none of, and left MASPR on the harvest's proteins alone ("MASPR does not read it, on purpose": the answer named PARAS). The user was asked "Should MASPR read that GenBank too, as PARAS now does?" and answered **"yes"**.

## Brief

1. MASPR gets the same proteins as PARAS: the antiSMASH harvest's, else the gene's `/translation` in the BGC Mining GenBank, through the SAME `GenbankProteins` instance (one read of the file per sample, shared with PARAS), in the one place both runners get their proteins (`chemical_structure.gene_proteins`). The statement that PARAS and MASPR are asked about the same whole proteins is true again.
2. A domain with no sequence of its own (f-BGM, FunBGCeX: no antiSMASH sub-sequence, so no window and no place in the protein) in a gene whose protein is the GenBank's takes MASPR's whole-protein answer only when MASPR found exactly one A domain and Chemical Structure isolated exactly one; the call records `join_method` `funsuite-heuristic:maspr-single-a-domain-join` and its `method` stays `upstream:maspr@<commit>`. Any other count joins nothing and the note gives both counts. A domain with a sequence of its own, and a gene the harvest covers, keep today's join (position, then window).
3. Nothing changes for a BGC whose genes the antiSMASH harvest covers (A/B on a real tree below).
4. The count and the contract: `metadata.maspr.domains_joined_single_a_domain` (only when above 0), `ADomainFeature.metadata.maspr_join_method`, `PredictorCall.join_method` (one field for both predictors), `maspr_join_method` in a `funsuite maspr` file; an older report loads unchanged.

## Outcome

### What changed

- `chemical_structure.py`: `gene_proteins(bgc, loci, antismash_data, genbank)` (with `gene_places`, `GeneProteins`) is the one place a gene's protein is found: the antiSMASH harvest's translation (`locus_proteins`), else the gene's `/translation` in the GenBank BGC Mining wrote, through one `GenbankProteins` per sample. `ChemicalStructurePredictor._paras_proteins` and `MasprRunner._gene_groups` both call it. `process_sample` reads the GenBank once (the pre-pass) when the engine is `maspr` or PARAS is asked, whichever; `predict_sample_with_maspr` (`funsuite maspr`) does the same beside its input report.
- `MasprRunner`: `prepare`, `predict`, `_plan` and `_gene_groups` take an optional `genbank`; a gene is a `MasprGene` that knows whether its protein is the GenBank's and why it has none. In a gene whose protein is the GenBank's, a domain with no sequence of its own takes the whole-protein answer only when MASPR found one A domain and Chemical Structure isolated one (`MASPR_SINGLE_A_DOMAIN_JOIN`, `funsuite-heuristic:maspr-single-a-domain-join`, on `PredictorCall.join_method` and `metadata.maspr_join_method`, counted in `metadata.maspr.domains_joined_single_a_domain` when above 0); any other count joins nothing and `maspr_note` gives both counts; a gene with no protein in either place says why with the GenBank's reason. A domain with a sequence of its own, and every gene the harvest covers, are joined exactly as before (the rule is limited to the GenBank-protein path on purpose: the synthetic fixtures and, in rare reports, a harvest entry with no `aSDomain` translation have sequence-less domains beside a harvest protein, and their positional join is the old behaviour). A `funsuite maspr` file carries `maspr_join_method`, which `--maspr-output` hands on to the call.
- Contract: `PredictorCall.join_method` now serves both predictors (docstring and comment only; the field, its serializer rule and the TypeScript type are T765's), `docs/data_dictionary.md` (ADomainFeature metadata, `metadata.maspr`, PredictorCall), `dataIngestion.test.mjs`. An older report loads and is written back as it was. The web needed no change: the core table already prints `[joined by <method>]` for any call's `join_method` (`structureRoute.test.mjs` pins it with the real MASPR call).
- Docs: `docs/chemical_structure.md` (the MASPR "Which sequence is sent" paragraph, the PARAS "What is asked" bullet), `docs/features_and_rules.md` CS-16 (now PARAS and MASPR), `docs/data_dictionary.md`, `docs/tools.md`, `docs/tool_notes.md`, `CLAUDE.md` (the T765 bullet), `CHANGELOG.md`.

### Checked live (real MASPR, `funsuite-maspr`, 2 CPUs, 5.5 GB peak, 6 to 11 s a run; real *Rickiella edulis* results tree, read-only symlinks to its GenBank and tool folders, base `origin/main` bf744522 against this branch, both in their own worktree and PYTHONPATH; `chemical-structure --engine maspr --skip-raichu --skip-bgc-map --skip-ripp --no-paras`)

- Tree A, the four NRPS-like BGCs the harvest covers (BGC_009, 010, 030, 032; MASPR says "No A-domains found" for their four proteins, on both sides): the whole `chemical_structure.json` is identical after removing the run stamps (`created_at`, commit and dirty fields, toolchain, paths).
- Tree B, A plus BGC_042 (REDUTMP_054110, L-2-aminoadipate reductase; its one A domain is f-BGM's, no sequence, no harvest): the four records are identical; the report differs only in `metadata.maspr` (`domains_joined_single_a_domain` 1 and the warning gone) and BGC_042's record. Base: `maspr_note` "no protein sequence for REDUTMP_054110", no call. Branch: MASPR is sent the 1,424-residue protein from `bgc_mining.gbk`, finds one A domain and calls it `Aad` (2-aminoadipic acid, ranking Aad, Glu, Orn, Beta-ala, MeAsp), `method` `upstream:maspr@bf975f77...`, `join_method` `funsuite-heuristic:maspr-single-a-domain-join`. PARAS (T765) calls the same domain `2-aminoadipic acid`.
- With `--paras` as well: one read of the GenBank for both (traced: one `read_gene_translations` call, for REDUTMP_054110), one MASPR and one PARAS driver process, both calls on the same protein, each with its own join label.
- A run with no harvest at all (same tree, `tools/antismash` left out): REDUTMP_003800 (a 3,701-residue PKS-NRPS) has two A domains from f-BGM and MASPR finds one, so no call is joined and the note gives both counts; the other five proteins say "No A-domains found".
- `funsuite maspr` on BGC_042 writes the row with `maspr_join_method`; `funsuite chemical-structure --maspr-output` on that file gives the call with `join_method` and the domain's `maspr_join_method`.

### Test results

- Unit tier (`-m "not integration"`, once, under load from other agents): 13,620 passed, 0 failed, 825 subtests. `ruff check src workflow tests`: 0. `npm --prefix web test`: 3,552 tests, 3,534 passed, 0 failed, 18 skipped (as on the base); `npm --prefix web run build`: ok.
- New: `tests/test_chemical_structure_maspr_genbank.py` (the source of the protein, the join and its refusals with both counts, a gene with no protein and the reasons, `process_sample` end to end, one shared read with PARAS, the harvest-only path that never opens the file, `funsuite maspr` and the `--maspr-output` round trip) and 12 mutants of the join, the label, the protein source, the reason and the hand-over of the GenBank. Three existing tests changed: the standalone-command note (now names the missing GenBank) and the two PARAS mutant texts that moved with the protein code.

### Not done

- The Snakemake rule `chemical_structure` does not declare the GenBank as an input (as T765 left it); both predictors read it beside the report.
- The web job never runs MASPR (no card), so nothing was rendered in a browser.
