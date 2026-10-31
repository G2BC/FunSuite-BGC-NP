# T612 · Results tree: sortable step folders, one copy of each file, and a complete `h_final_output` (GBK, GFF3, JSON, summary TSVs), with Starship elements and their Pfam/HMM evidence in every final file

**Status:** in progress (branch t612-results-tree-and-final-outputs; lane (a) done as the READ side: layout 2, resolver, manifest, legacy map, `funsuite results migrate|manifest`, readers through the resolver; writers, lanes (b), (c), (d) are in T620)

**Feature:** every step · `step_reports` path constants · CLI, Snakemake, web server · exports · Step 0 → Step 2 Starship evidence

Python + Snakemake + web · effort L, in four parts that can run as lanes: (a) layout and resolver L, (b) one copy and working data M, (c) final outputs L, (d) Starship elements M · depends on: T596-T607 (the curated lane: it runs last, so `bgc_summary.tsv` and `compounds.tsv` carry the curated-match label and compound sets), T569 (starfish in Step 0), board T589 (whole-Starship BGC), T611 (the whole-sequence BGC's class); touches T368 (export downloads), T269 (`context_ingest`)

## Why this card exists (measured 2026-10-30, HEAD `616d02d5`)

Two trees were measured: the Af293 chromosome run `NC_007199.1` (29 Oct; genome input, no Step 0) and the Starship run `results/SSB000082.1` (30 Oct; Step 0 on a Starbase GenBank).

1. **No order, step and tool folders mixed at the root.** Both trees put step folders (`consolidated/`, `bgc_annotate/`, `chemical_structure/`, …) next to tool folders (`antismash/`, `funbgcex/`, `icsbgc/`, `fbgm/`) and `merged/`. No name says which step a folder belongs to, and none sorts in pipeline order. Step 1's folder is `consolidated`, its JSON `fungi_bgc_consolidated.json`.
2. **Exact duplicates.** Counted by sha256 over every non-empty file:

   | Tree | Files | Duplicate groups | Redundant bytes |
   | --- | --- | --- | --- |
   | NC_007199.1 | 424, 474.8 MB | 22 | 12.0 MB |
   | SSB000082.1 | 301, 10.7 MB | 6 | 205 kB |

   The duplicates in both trees:
   - `consolidated/fungi_bgc_consolidated.gbk` = `consolidated/<sample>_consolidated.gbk` (6.7 MB on NC_007199.1).
   - `bgc_annotate/interproscan/interproscan.tsv` = `bgc_annotate/raw/interproscan_ingest/<hash>/interproscan.tsv` (4.8 MB).
   - Every FunBGCeX cluster GBK twice (`funbgcex/all_clusters/` and `funbgcex/results/.../BGCs/`).
   - Two content-identical hint SVGs for BGC_007a and BGC_007b. The module text says each distinct hint SMILES is drawn once.
   - In the Starship run, the input genome three times: `gene_prediction/input/<sample>.fa`, `<sample>.fa.gz` (same sequence) and `fbgm/seq/<n>/contig.fasta`. f-BGM's protein FASTA twice.
   - **A repackaged copy:** antiSMASH's own `<sample>.zip` of its output folder (20.9 MB on NC_007199.1, 0.24 MB on SSB000082.1). FunSuite never passes antiSMASH's skip-zip option.
3. **Working data among results.** On NC_007199.1, BiG-SCAPE's `bigscape.db` (213.9 MB) and `*_full.network` (52.1 MB) are 56 % of the tree. `bgc_annotate/cache/` and `bgc_annotate/raw/` hold chunk caches and raw tool outputs (two InterProScan JSONs, 35.3 MB and 18.4 MB). These are needed to re-run, not to read results.
4. **Per-step copies of the report.** The BGC report is re-written whole as `consolidated/fungi_bgc_consolidated.json`, `chemical_structure/fungi_bgc_consolidated_with_structures.json` and `merged/fungi_bgc_merged.json`. The merged report is the only one with all steps: Steps 1–5 filled for 10/10 BGCs, step status and parameters for all steps, and Step 0 when it ran.
5. **No final export carries the whole analysis:**
   - **Whole-sequence GBK** (`consolidated/…gbk`): Step 1 only. CDS qualifiers are `cluster`, `core_gene`, `gene_kind`, `tool_evidence`; none from Steps 2–5. Step 0's `/inference` is dropped (Step 0's GBK has it).
   - **Per-BGC GBKs** (`bgc_annotate/exports/clusters/`): Step 2's `fs_*` qualifiers only. No antiSMASH `aSDomain`/`aSModule`/`PFAM_domain` features, no structure, class or bioactivity.
   - **GFF3** (`bgc_annotate/exports/fungi_bgc_annotated.gff3`): the 10 clusters and 177 BGC CDS, with Step 2 attributes only. No genes outside BGCs, no exons, no domains, nothing from Steps 0 and 3–5.
   - **TSVs:** one per step (`fungi_bgc_consolidated.tsv` 29 columns, `fungi_bgc_annotated.tsv` 58, `chemical_classification.tsv` 23, `bioactivity_predictions.tsv` 19). No single per-BGC row spans Steps 1–5, and there is no genome summary.
6. **Starship elements are lost after Step 0.** SSB000082.1 is a curated Starbase Starship: *Aspergillus jensenii* C4_18042019, 28,403 bp. Its input GenBank's `##Starbase-Data##` comment records family Enterprise, StarshipID and Captain-ID `aspjen1_s01490`, evidence starfish, source dataset `gluck_thaler_2024`, host assembly GCA_021437015.1, five element-boundary rows with direct repeats (DR) and terminal inverted repeats (TIR), and Starbase release 0.4.0-pre.

   Step 0 ran without starfish (`starfish: null`). Its whole-sequence Pfam scan did find the captain-family domain:
   - Pfam 38.2, gathering cut-offs; 16 hits in 13 loci, 3 flagged mobile-element-like.
   - Locus FL001: PF11917.14 (DUF3435, `tyr`), 1,357–2,218 bp, `+`, two hits in frames 1 and 2 (bit score 31.0, i-E-value 4.06e-9; bit score 39.9, i-E-value 7.69e-12).
   - Model `SSB000082.1_g00010` carries `family: {tyr, domain_coverage 0.823, profile DUF3435}`.

   None of it reaches the results:
   - **Merged report:** `starfish_captains` is `[]`, the BGC's `mobilome.nearest_captain` is null, and the Starbase family, captain, DR and TIR fields appear nowhere in `gene_prediction.json` or the merged report.
   - **Step 2:** calls `g00010` `housekeeping_likely` (E3) from a primary-metabolism KEGG ortholog (K01673, map00910). `annotation_role_starship_machinery` is 0 for the Starship's only BGC.
   - **Step 0's GBK:** CDS qualifiers are only `codon_start`, `inference`, `locus_tag`, `transl_table` and `translation`. Its GFF3 has `choice`, `curation`, `family` and `family_domain_coverage`.

   Captain tyrosine recombinases carry DUF3435 (Gluck-Thaler et al. 2022), and starfish classifies them with YR superfamily HMMs (Gluck-Thaler & Vogan 2024).

## The layout (D-O1)

```
results/<sample>/
  a_input/                         the input as given (one copy) + input_record.json (sha256, format, organism, taxid, Starbase comment parsed)
  b_step0_gene_prediction/         gene_prediction.json, <sample>.gbk|gff3|faa, evidence/, candidates/, tools/<tool>/
  c_step1_bgc_mining/              bgc_mining.json (was fungi_bgc_consolidated.json), bgc_mining.tsv, bgc_mining.gff3, tools/{antismash,funbgcex,icsbgc,fbgm,starfish,mibig_search,bigscape,corefinder}/
  d_step2_bgc_annotate/            bgc_annotate.json, evidence/, tables/, tools/{interproscan,eggnog,…}/
  e_step3_chemical_structure/      chemical_structure.json, structure_routes.tsv, drawings/ (one file per distinct SMILES), tools/{raichu,paras,…}/
  f_step4_chemical_classification/ chemical_classification.json, tools/{chamois,npclassifier,…}/
  g_step5_bioactivity_properties/  bioactivity_properties.json, tools/{admet_ai,deeppk}/
  h_final_output/                  the deliverables (part c), README.txt, manifest.tsv
  i_logs/                          pipeline_execution.log, run-<UTC>-<pid>/<step>/
  z_work/                          caches, staging, raw intermediates, BiG-SCAPE database (part b); deletable
  results_manifest.json            layout_version, run ids, every file with step, role, sha256, size, producer
```

- A step with nothing to do (Step 0 on a genome input) leaves no folder; the manifest says why.
- Folder names are constants in one module (`results_layout.py`, extending `step_reports`). No other code may spell a folder name.

## Tasks

**(a) Layout, resolver, compatibility**
1. `results_layout.ResultsLayout(sample_root)`: logical names → paths (`step_report("bgc_mining")`, `tool_dir("bgc_mining", "antismash")`, `final("gbk")`, `work("bigscape")`). Every reader and writer uses it: CLI, Snakemake rules (targets from the same constants), web server (`app.py`, `annotation_rows`, `annotation_exports`' allow-list) and tests. `base.extract_sample_name` stops deriving the sample from a tool folder's parent, which would break under `tools/`.
2. `results_manifest.json` with `layout_version: 2`. A tree without it is read through the legacy map (the current names, and the pre-five-step layout `step_reports` already detects). Every older tree loads unchanged in the web and CLI (project constraint 6).
3. `funsuite results migrate <tree>` (optional, opt-in): moves a legacy tree into layout 2 and writes the manifest. It never deletes: duplicates and superseded copies go to `<tree>/trash_to_review/` with a list, for the user to remove.

**(b) One copy of each file; working data apart**
1. Each content is stored once. A step reads another step's file through the resolver. A tool that needs a staged copy stages it in `z_work/<step>/<tool>/staging/`, records its sha256 in the tool's run record, and removes the staging when the tool returns. The input exists only in `a_input/`; a gzip copy is made only in `z_work` if a tool needs it.
2. Specific removals:
   - the second consolidated GBK;
   - the InterProScan TSV copy;
   - FunBGCeX's second cluster folder (keep the tool's own `results/` tree as raw output);
   - the duplicate hint drawing (draw each distinct SMILES once, as documented);
   - antiSMASH's self-archive: pass antiSMASH's skip-zip option, after checking its exact name in the pinned 8.0.4's `--help`;
   - the per-step report copies: Step 3 writes its own report only, and `fungi_bgc_consolidated_with_structures.json` goes once its readers use the resolver, with the readers listed in the PR.
3. To `z_work/`: `bigscape.db`, `*_full.network`, the `bgc_annotate` chunk caches and `raw/` intermediates, MetaEuk and miniprot intermediates. Default retention (D-O2): keep `z_work`, so re-runs reuse caches; `--clean-work` empties it after a successful run. `z_work` is never part of an export or zip.
4. Test: across `a_`–`i_`, no two non-empty files share a sha256. Header-only tables are exempt and are listed in the manifest with `rows: 0`. Zero-byte tool outputs live only in `z_work` or `tools/` and are listed as such.

**(c) `h_final_output/` (built once, after the last step that ran; regenerable from the step reports with `funsuite export`)**
1. **`<sample>.gbk`**: the whole input sequence(s), one record per sequence. It follows antiSMASH's feature conventions, so BGC tools can read it (D-O3); it is not an INSDC submission file.
   - `source` with organism, strain, `db_xref="taxon:…"`.
   - The input's structured comments kept verbatim (Starbase), plus a `##FunSuite-Data##` comment: FunSuite version and commit, layout version, run id, each step's status, tool and database versions.
   - Every `gene`/`mRNA`/`CDS` with Step 0 qualifiers (`/inference`, predictor choice, curation, family, family-domain coverage, support), and Step 2 qualifiers for BGC genes:
     - `/EC_number` holds consensus ECs only (decision 58 U2);
     - `/product` with its source (T475);
     - the predicted product (T476);
     - role, class, subclass, evidence level, integrity, localisation, TF family, CAZy/MEROPS/TCDB family;
     - `/db_xref` for GO, InterPro, Pfam and reference accessions.
   - antiSMASH `region`/`protocluster`/`cand_cluster` and `aSDomain`/`aSModule`/`PFAM_domain` features.
   - One `region` per consolidated BGC with class, tier, core extent, envelope, tools, MIBiG and FunBGCs hits, known-cluster label, Step 3 structure basis and SMILES, Step 4 classes and Step 5 headline properties.
   - The Starship features of part (d).
2. **`<sample>.gff3`**: GFF3 1.26.
   - `##gff-version 3` and `##sequence-region` headers.
   - Every gene, mRNA, exon and CDS of the sequence, not only BGC genes.
   - BGC features with the core extent as a child feature; antiSMASH and InterProScan domains as `protein_match` lines in genome coordinates, mapped through the CDS segments, one shared ID per discontinuous match, with `Target`, `Dbxref`, score and E-value.
   - Starship features (part d).
   - Types are Sequence Ontology names checked against a pinned SO release. Attribute values are escaped as the spec requires. FunSuite's own attributes are lower-case (GFF3 reserves capitalised names), with `Ontology_term` for GO and `Dbxref` for databases.
3. **`<sample>.json`**: the merged report, which already holds Steps 1–5, plus:
   - Step 0's report (gene prediction summary, family domain, Pfam scan, starfish);
   - `input_record` (with the parsed Starbase comment) and the results manifest;
   - `schema_version`, with a shipped JSON Schema (`resources/schema/final_report.schema.json`) that tests validate.

   It is the only full report in the tree; step folders keep their own step reports.
4. **TSVs**, each column defined in `docs/data_dictionary.md` and `h_final_output/README.txt`:
   - `<sample>.bgc_summary.tsv`: one row per BGC across Steps 1–5. Identity and coordinates; class, tier, core; tools; MIBiG and FunBGCs hits and the known-cluster label (and the curated-match label and compounds when T600–T602 land); Step 2 role and level counts; Starship context; structure basis, route, SMILES and completeness; Step 4 classes; Step 5 properties and activity scores; each step's status for the BGC.
   - `<sample>.compounds.tsv`: one row per BGC × structure (predicted or curated), because a BGC row cannot hold several compounds (curated pack D-C5).
   - `<sample>.genes.tsv`: one row per gene of the sequence. Identity and coordinates, Step 0 provenance, BGC membership, and Step 2 annotation for BGC genes.
   - `<sample>.genome_summary.tsv`: one wide row (D-O4) so cohort runs concatenate. Sample, organism, taxid, assembly or Starbase accession, length, sequences, genes; BGCs by tier, class and known-cluster label; structures by basis; Starship captain candidates; step status; versions.
   - `<sample>.starship_summary.tsv`: part (d), written when Step 0 ran or starfish found an element.
5. Web downloads (T368) serve `h_final_output/` from the manifest's allow-list. The per-BGC GenBank download is cut from `<sample>.gbk` on request, not stored a second time (D-O5).

**(d) Starship elements, with their Pfam and HMM evidence, in every final file**
1. **Curated element record.** Parse the input's `##Starbase-Data##` comment into `input_record.starbase`: accession, SSA accession, StarshipID, Captain-ID, family, navis, haplotype, curation status, evidence, source dataset, host assembly and genome, every `Element-Feature` row (host-contig coordinates, `boundaryType`, upDR/downDR, upTIR/downTIR), sequence sha256 and Starbase release.
   - These are curated values, shown and never re-derived.
   - No boundary row is chosen as canonical (Starbase's own note OQ-004).
   - A row is placed on the record's coordinates only when its span equals the record length (row 178, `flank`, 29,320–57,722 = 28,403 bp).
2. **Starship-family genes.** For every gene in a starfish family (`tyr`, `duf3723`, `fre`, `myb`, `nlr`, `plp`), record each source of evidence:
   - Step 0's Pfam scan: accession, name, bit score, i- and c-E-value, envelope, frame, Pfam release, cut-off;
   - starfish's profile HMMs (T569): profile, E-value, score, MetaEuk score;
   - `domain_coverage` and the chosen model.

   Report `evidence: pfam | starfish_hmm | both` per gene, and record a domain split across reading frames as `split_across_frames` (FL001's two hits are in frames 1 and 2). The Pfam loci flagged mobile-element-like are listed as well.
3. **Captain candidates.** A `tyr`-family gene from either source is a captain candidate, labelled by its evidence. A Pfam-only call says "captain-family domain (Pfam DUF3435)", not "captain": starfish's YR superfamily profiles are what classify a captain. The candidates enter:
   - the final JSON's `starship_captains`, with `source: step0_family_domain | starfish`; the existing `starfish_captains` keeps its meaning (constraint 6);
   - each BGC's `mobilome`;
   - BGC Annotate's `context_ingest`, as `starship_machinery` evidence. A primary-metabolism KO alone can no longer make that gene `housekeeping_likely`; the contradiction is flagged (D-O5 sets the level).
4. **In the final files:**
   - GBK: a `mobile_element` feature over the element (`/mobile_element_type` per INSDC feature table 11.x, family and accession in `/note`); `repeat_region` features for DR and TIR when placeable; `misc_feature` for each Pfam and HMM hit on the gene (`/db_xref="PFAM:PF11917"`, score, E-value, frame); captain-candidate qualifiers on the CDS.
   - GFF3: the same as SO `transposable_element`, `direct_repeat`, `inverted_repeat` and `protein_match` lines.
   - JSON: a `starship` block.
   - TSVs: Starship columns in `genes.tsv` and `genome_summary.tsv`.
5. **`<sample>.starship_summary.tsv`**, one row per element:
   - Starbase curated fields: accession, StarshipID, family, navis, haplotype, curation status, source dataset, host assembly, boundary rows, DR, TIR.
   - Element length; genes kept, rejected and unsupported by Step 0.
   - Captain candidates (locus tag, evidence, Pfam accession:bit score:E-value, HMM profile, domain coverage, start, strand, distance from the element's 5′ end, `split_across_frames`).
   - Agreement with the curated Captain-ID where it can be compared.
   - Counts of genes per cargo family and of mobile-element-like Pfam loci.
   - BGCs on the element (count, ids, classes, whether the whole-sequence rule made the only BGC, known-cluster labels, structure bases); step status.

## Decided (the user, 2026-10-30: "follow recommendations")

- **D-O1 = A:** letter prefixes with the step number in the name (`a_input` … `h_final_output`, `i_logs`, `z_work`).
- **D-O2 = A:** `z_work` is kept by default so re-runs reuse caches; `--clean-work` empties it after a successful run.
- **D-O3 = A:** the final GBK uses antiSMASH's feature keys for BGC data and INSDC keys elsewhere. It is an analysis GenBank, not an INSDC submission file.
- **D-O4 = A:** `genome_summary.tsv` is one wide row with a fixed column order.
- **D-O5 = A:**
  - A Pfam (gathering cut-off) or starfish HMM `tyr` call with domain coverage ≥ 0.5 makes the gene's Step 2 role `starship_machinery`, at E3 from one source and E2 when both agree. The primary-metabolism KO becomes a recorded contradiction. The coverage floor is a provisional constant in `TOOL_DEFAULTS`.
  - Per-BGC GenBanks are cut from `<sample>.gbk` on request and not stored.

## Options that were offered (kept for the record)

- **D-O1 folder names.** A: the letter prefixes above (the user's scheme, with the step number kept in the name). B: two-digit prefixes (`00_input` … `70_final_output`).
- **D-O2 `z_work` retention.** A: keep by default, `--clean-work` to empty it (re-runs reuse caches). B: clean by default, `--keep-work`.
- **D-O3 GBK convention.** A: antiSMASH's feature keys (`region`, `aSDomain`, …) plus INSDC keys elsewhere, readable by BGC tools. B: strict INSDC keys only, with BGC data in `misc_feature`/`/note` (submittable, but other BGC tools cannot read it).
- **D-O4 genome summary shape.** A: one wide row (concatenates across a cohort). B: long key–value.
- **D-O5 Starship evidence level in Step 2, and the per-BGC GBK.**
  - Level, A: a Pfam (gathering cut-off) or starfish HMM `tyr` call with domain coverage ≥ 0.5 makes the role `starship_machinery` at E3 (E2 when both sources agree), and the housekeeping flag becomes a recorded contradiction. Level, B: record only, no role change.
  - Per-BGC GBK, A: cut on request from the whole-sequence GBK. B: stored in `h_final_output/clusters/`, the only copy.

## Acceptance

1. NC_007199.1 and SSB000082.1 re-run from their caches:
   - the sample root holds only lettered folders and `results_manifest.json`;
   - no duplicate content across `a_`–`i_` (the test of b4);
   - `z_work` holds the 266 MB of BiG-SCAPE working data and the caches;
   - no `<sample>.zip` from antiSMASH;
   - the input exists once.
2. `h_final_output/` holds the GBK, GFF3, JSON, `bgc_summary.tsv`, `compounds.tsv`, `genes.tsv`, `genome_summary.tsv`, README and manifest, plus `starship_summary.tsv` for SSB000082.1.
   - The GFF3 passes GenomeTools' `gt gff3validator`.
   - The GBK parses with Biopython, and its `region` features are read by a BGC tool's GenBank reader (a test with BiG-SCAPE 2's or clinker's parser).
   - The JSON validates against the schema.
3. SSB000082.1:
   - The GBK and GFF3 carry the `mobile_element` (1–28,403) and the two PF11917.14 hits on `SSB000082.1_g00010` (frames 1 and 2, bit scores 31.0 and 39.9).
   - `starship_summary.tsv` has one row: family Enterprise (Starbase), captain candidate `g00010` (evidence `pfam`, coverage 0.823, `split_across_frames`), DR and TIR from the `flank` row.
   - The final JSON's `starship_captains` lists `g00010` with `source: step0_family_domain`.
   - Step 2's role of `g00010` is `starship_machinery` (E3, one source: Pfam) with the K01673 contradiction flagged (D-O5 = A).
4. The 22 Oct Af293 tree, the 29 Oct NC_007199.1 tree and the 30 Oct SSB000082.1 tree load in the web and CLI unchanged through the legacy map.
5. Every number in a summary TSV equals the value in the final JSON (a round-trip test).

**Found while measuring, outside this card's fix (registered as bug card T611 on 2026-10-30, fixed before this card):** SSB000082.1's only BGC is the whole-sequence BGC (`whole_sequence.method: funsuite-heuristic:whole-starship-bgc`, `detector_predictions: 0`), yet its `consensus_class` is "Alkaloid" and it lists one tool prediction, while `docs/gene_prediction.md` (board T589) says class `Other` and no tool prediction. Check which is intended.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm test`; `gt gff3validator h_final_output/<sample>.gff3`; Snakemake dry run on the new targets; the two trees re-run from caches.

## References

- Gluck-Thaler E et al. (2022) Giant *Starship* elements mobilize accessory genes in fungal genomes. *Mol Biol Evol*. doi:10.1093/molbev/msac109
- Gluck-Thaler E, Vogan AA (2024) Systematic identification of cargo-mobilizing genetic elements reveals new dimensions of eukaryotic diversity (starfish). *Nucleic Acids Res*. doi:10.1093/nar/gkae327
- Gremme G, Steinbiss S, Kurtz S (2013) GenomeTools: a comprehensive software library for efficient processing of structured genome annotations. *IEEE/ACM Trans Comput Biol Bioinform*. doi:10.1109/TCBB.2013.68
- Stein L (2020) Generic Feature Format Version 3 (GFF3), version 1.26. Sequence Ontology specification (github.com/The-Sequence-Ontology/Specifications, `gff3.md`).
- INSDC Feature Table Definition (insdc.org); feature keys and the `mobile_element_type` vocabulary checked against the current version at implementation.

## Outcome (lane (a), 2026-10-31)

Measured against HEAD `fac70d74`: the writers spell folder names in about 1,170 places of `src/` and `workflow/` (about 160 in the rules), so changing what a run WRITES is its own lane; this session made every path that READS a tree go through one resolver, so both layouts load.

- `results_layout.py`: the layout-2 folder names (`FOLDERS`), `ResultsLayout.locate` (a layout-1 relative path, which is every `step_reports` constant, to the file of the tree; layout 2 first when the tree is one, else unchanged), `plan_migration` / `migrate_tree` (never deletes; a second copy of the consolidated GBK goes to `trash_to_review/`), `build_manifest` / `write_manifest` (`results_manifest.json`, `layout_version`, sha256, `legacy_map`). `docs/results_layout.md`.
- Readers through it: `step_reports` (`first_report`, `pre_five_step_problem`, `sample_dir_of_report`), `base.extract_sample_name`, `curated_join`, `bgc_annotate.export.load_annotation_features`, `cli` (`_resolve_consolidated_input`, new `funsuite results`), the server (`app.py` sample list and load, `pipeline_runner.merge_step_reports` and the drawings, `annotation_rows`, `annotation_exports`, `gene_prediction_files`).
- Verified: `tests/test_results_layout.py` (7 tests, synthetic trees); live on COPIES of `results/SSB000082.1` (309 files): the merged dataset served from the layout-1 copy and from the migrated copy is identical (`load_merged_dataset`, no failures).
- Unverified: the Snakemake rules and the web job still write layout 1; a migrated tree is read, not re-run.
