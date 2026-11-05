# Step 2 — BGC Annotate: specification

Written by card T262 on 2026-10-19 from the user's decisions 30–38 (`docs/remediation/README.md`) and the science of the
annotation card pack v1.4.1, which decision 37 supersedes. Cards T263–T291 cite this file by section; a rule a later card needs
is here or in a decision, never in the pack. Nothing below is an open question: the answers of 2026-10-19 (decision 38) are
written into §1 (scope), §4 (roles), §5 (level names) and §8 (tool list).

**Names (decision 30).** BGC Annotate is Step 2 of five: 1 BGC Mining, 2 BGC Annotate, 3 Chemical Structure (the old Step 2),
4 Chemical Classification, 5 Bioactivity & Properties. The step is `bgc-annotate` in CLI commands and web ids (the command is
`funsuite bgc-annotate`) and `bgc_annotate` in config keys, modules, rules, result directories and files. The step number
appears only in UI badges, stage order and docs titles. T249 holds the full rename table; any other name used below follows
decision 30's pattern and gives way to T249's table where the two differ. In this file "Step 2" is BGC Annotate and "Step 3"
is Chemical Structure, as after the renumbering train (T250–T254).

**Facts marked *unverified*** were not measured when this spec was written; the card named next to each measures it against
the upstream source before it is coded (board protocol, rule 3). **References:** `§n.m` is item or subsection `m` of section
`n`; `Pn` is policy `n` of §6.2.

## 1. Scope

1. **The genes annotated are the genes of every consolidated BGC, and no others, for a genome; with Gene Prediction (Step 0)
   they are every protein Step 0 kept.** For each `ConsolidatedBGC` of the sample's
   consolidated report, the genes are `ConsolidatedBGC.genes`: every CDS that overlaps the consensus span `[max_start,
   max_end]`, which is the union of the Step 1 tools' predictions (`ConsensusMerger._consolidate_genes`; the user's choice of
   2026-10-07, T196 option A, so a CDS that no tool claims but that lies in the span is included). **When the sample's input came
   from Step 0** (`metadata.input_from_step` `gene_prediction`, T552) **the scope is every CDS Step 0 kept** (T614, decided by the
   user on 2026-10-31: "if execute step 0, all predicted proteins must be annotated in step 2, including corefinder"): the genes
   of the BGCs and the genes **no BGC lists**, which BGC Mining records once in `ConsolidatedSampleReport.genes_outside_bgcs`
   (data dictionary §3.B) and `load_scope` adds to the scope with **no BGC** (`bgc_ids` empty). A genome input keeps today's scope
   exactly (its report has no such key, and `metadata.scope` no new one). A Step 0 report written before T614 records none
   ("not recorded", never inferred from the BGCs' genes): only the genes of its BGCs are annotated, `metadata.scope` says so with
   the command that records them (`GENES_OUTSIDE_BGCS_NOT_RECORDED`), and re-running `funsuite bgc-mining --from-gene-prediction`
   on the sample annotates the rest.
2. **No flank genes** (decision 38). Nothing outside `[max_start, max_end]` is annotated, however close, **for a genome**: a gene
   outside every BGC is not annotated. The BGC's borders are Step 1's (consolidation, CASSIS); Step 2 never moves them. With Step 0
   the genes outside every BGC are annotated because Step 0 kept them, not because they flank a BGC: they are the gene models of
   the input and the whole sequence is the unit of analysis.

   **A gene no BGC lists (T614)** is keyed, annotated and reported as any other gene, with these differences, each recorded:
   - Its `GeneAnnotation` (role, level, product, flags, conflicts, evidence ids) is in `bgc_annotate.json` with `bgc_ids` `[]`; its
     evidence rows are in the gene evidence tables with an empty `bgc_ids` cell. No `BgcAnnotationSummary` lists it, so no BGC-level
     count includes it; every BGC's counts are its own genes'.
   - The caches are by protein sequence, so a protein already annotated as a BGC gene is served from the cache (no new InterProScan,
     eggNOG-mapper or DeepLoc run); only the proteins the cache does not hold run.
   - The reconciliation policies that read a BGC's context (P4's edge, P9's partner gene, P12's adjacent gene, P10's detector votes
     of a BGC) see "no BGC" and decide the gene on its own rows (`is_edge` is false, a partner list is empty); CoreFinder's
     label of the gene is a P10 vote like any other (§13).
   - `metadata.scope` and `metadata.reconciliation.scope` count the genes of the BGCs and the genes outside them apart (the second
     also by role and by level); `metadata.reconciliation.genes`, `by_role` and `by_level` count all of them.
   - The exports: the gene table (`fungi_bgc_annotated_genes.tsv`) has one row for each, with an empty `bgc_id`; the annotated GFF3
     has a `CDS` line for each, with no `Parent` and the same `fs_*` attributes; no per-BGC GenBank holds them
     (`exports/clusters/` is per BGC) and `fungi_bgc_annotated.tsv` is the BGC table. `load_annotation_features` returns their rows
     with `bgc_id` `""` (`outside_bgcs()`).
   - The web lists them in a section "Genes outside every BGC" of the BGC Annotate step page, with the gene table and the evidence
     drawer of a cluster (`GET /api/results/annotation-evidence?bgc=outside-bgcs` answers their rows). Since T640 the page also
     reconciles the counts in one line ("Gene Prediction kept N genes; BGC Annotate annotated N (X in BGCs, Y outside every BGC);
     CoreFinder labelled N", an amber line naming the locus tags of a shortfall) and lists every gene in one coordinate-ordered
     "All genes" table with a BGC column (a link to the BGC's BGC Annotate tab, or "none"), beside the genes outside every BGC (a
     switch); each gene of a Gene Prediction dataset shows CoreFinder's label and the scope of its run, in the BGC page's gene table
     too. The evidence drawer asks the rows of a gene under its own BGC, or under `outside-bgcs`.
3. **One genome per sample** (decisions 7 and 36). Nothing is compared across genomes.
4. **Identity comes from the input files, function from the pipeline** (decision 34). From the input annotation and proteome
   files Step 2 takes only identifiers (locus tag, protein id), coordinates, strand, the gene model, the translation and the
   `gene` / `product` labels. `gene` and `product` stay **identity labels** (decision 38): they are shown as the names the
   submitter gave, are never evidence, never set a role, a class or a level, and are not parsed for keywords. No functional
   note of an input file (InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS, CAZy, db_xref) is read
   (T261 stops reading them).
5. **One protein, one sequence key.** A protein's sequence key is the lower-case hexadecimal `sha256` of the UTF-8 bytes of its
   normalized translation. Normalization, in this order: remove all whitespace; upper-case; remove one terminal `*`. A
   translation that is empty after normalization, or that holds an internal `*`, gets no key: the gene is reported with level
   `E5`, role `unknown` and the flag `no_usable_translation` (with the reason), and no annotator is run on it. Every annotator
   runs once per distinct key, and its rows are reported at every locus tag that carries that key (a duplicated gene, or a gene
   that two overlapping BGCs share, is computed once). The key is internal: every consumer-facing table leads with the gene's
   identity (§2, §3).
6. **Out of scope** (each belongs elsewhere or is excluded by a decision): gene prediction and ORF rescue (Step 1; T291, opt-in);
   BGC detection, borders and families (Step 1); the chemical structure and A-domain substrate calls (Step 3, which runs in
   parallel with Step 2, decision 30); Starship element boundaries, cargo, naves, haplotypes and Starbase/FungAGE delimiting
   (decision 36: never approximated).
7. **Two submodules beside the roles: virulence and resistance (decision 79, T677 and T689; §32 and §33).** Effector and virulence status, and
   resistance evidence, are carried as **typed evidence rows and blocks of their own, alongside the role, never replacing it**. "Effector" is a
   statement about host interaction, not about what a gene does in a cluster, and the approved roles (§4.3) are functional: a BGC tailoring enzyme
   can also be a virulence determinant, and a Starship cargo gene can be virulence-associated with the role `unknown_conserved`. The scope is
   Pezizomycotina **including the human and animal pathogens** (the user, 2026-11-04: "when I say animal pathogens, include humans"), which is why the
   host is an explicit input (`host_context`, §32.2) and not an inference. No row of these submodules sets a role or raises a gene's level (§5 rule 7,
   `never_informs_level`); the one resistance role, `resistance_immunity`, still needs a confirmed E1 reference (P6). The foundation (T677 + T689) built
   only the declarations and the `host_context` option; the annotators, setup assets, reconciliation and web panels are the lane cards named in §32.6
   and §33.5, and nothing there is described as built until its card is done. Four are built: T679's `phibase` (§32.9), T680's `virulence_families` (§32.7), T682's `effector_predict` (§32.12) and T692's `self_resistance` (§33.7). T685 built the two Starship cargo rows of `context_ingest` (§13 item 10, §32.8).

## 2. Outputs

1. **Where** (decision 31). Everything Step 2 writes for a sample is under `results/{sample}/bgc_annotate/`:
   - `evidence/<annotator>.tsv`: one gene-evidence table per annotator (§3.1), `locus_tag` first, one row per feature.
   - `evidence/<annotator>.bgc.tsv`: one BGC-evidence table per annotator that has BGC-level rows (§3.2), `bgc_id` first.
   - `raw/<annotator>/`: the upstream tool's own output files, kept unchanged for provenance (the files a row was parsed from),
     for an annotator that runs a tool (`raw/interproscan_ingest/<chunk>/`: one InterProScan run and its SMIPS run per chunk,
     T316; `raw/catalytic_integrity/<chunk>/alignments.sto`: HMMER's `hmmalign` alignments of the chunk's domains, T277,
     §16; `raw/reference_homology/<chunk>/diamond_<db>.tsv`: DIAMOND's tables of the four reference databases, T270, §17; `raw/eggnog_mapper/<chunk>/emapper.emapper.*`: eggNOG-mapper's annotations, seed orthologs, hits and dropped queries, T271, §18; `raw/dbcan/<chunk>/`: run_dbcan's `overview.tsv`, `dbCAN_hmm_results.tsv`, `dbCANsub_hmm_results.tsv` (and its `dbCANsub_hmm_raw.tsv`) and `diamond.out`, T272, §19; `raw/cupp/<chunk>/query.faa.tsv` and `.log`: CUPP's own table and log, T339 (opt-in), §24; `raw/merops/<chunk>/diamond_merops.tsv`: DIAMOND's table against the MEROPS units, T273, §20; `raw/tcdb/<chunk>/diamond_tcdb.tsv`: DIAMOND's table against the TCDB proteins, T274, §21; `raw/p450/<chunk>/`: MMseqs2's own `cluster_<level>_cluster.tsv`, `_rep_seq.fasta`, `_all_seqs.fasta` and `search_<level>.m8` with the FASTA sent, when it ran in that chunk, and `assignments.tsv`, the project groups the chunk's rows are made from, T278, §22). An ingest annotator (T267, T269) copies nothing: its tool-run record (§3.4) names the Step 1 files it read.
   - `interproscan/`: the InterProScan run of the scope's proteins that `interproscan_ingest` assembles from its chunks (decision
     41, T316; §12): InterProScan's own results of the scope's sequence keys (`interproscan.json`, `interproscan.tsv`), the
     proteins sent (`proteins.fasta`) and the record (`<sample>_interproscan_run.json`, data dictionary §0d), rewritten on every
     run (from the cache too) and removed when `interproscan_ingest` does not finish; `localization`, `transcription_factors`,
     `catalytic_integrity` and `p450` read it in the same step run.
   - the step report `bgc_annotate.json` (decision 30's `<step>/<step>.json` pattern; T249's table names it if it differs):
     the per-gene and per-BGC summaries (§2.2), the tool runs (§3.4), the policy and vocabulary versions (§6.1) and the
     step's warnings (the list's name follows T249's table).
   - `tables/<annotator>.<table>.tsv`: derived tables an annotator makes from its rows and its input, written by the
     runner on every run (from the cache too) and removed when the annotator does not run or fails (T276:
     `transcription_factors.family_counts.bgc_genes.tsv`, the counts of the PI's TF list in the layout of the PI's
     workbook, §15.5 (a second table, `.interproscan_run.tsv`, was dropped by decision 48, T401); T278:
     `p450.candidates.tsv`, one line per P450 gene, §22.7).
   - `cache/<annotator>/`: the runner's cache (T265), not a consumer's input: `manifest.json` (the tool's version, the
     databases with their release and sha256, the parameters, and the cache key made of them) and `chunks/`, the rows of
     every protein each chunk searched (`[]` for a protein with no hit). A chunk is written whole or not at all, so a
     re-run with nothing changed runs no tool, and a re-run after a failure searches only the proteins no chunk holds.
     An annotator whose rows also read something of each protein that a change of the scope can change gives a digest
     of it per protein, kept in the chunk (`digests`, by sequence key; T345: `localization`, whose rows read the
     protein's own result in the run of the scope, §14.4): a cached protein is served only while its digest is the
     current one, so a protein whose digest changed is searched again, alone, and the others are served; the chunk file
     of an annotator that gives no digest is as it was. **The reading key** (card T333, decision 42, option B): an
     annotator whose rows are made from its chunks' kept raw files alone may give apart what decides only how it reads
     its tool's output (`AnnotatorDescription.reading_parameters`: its module's reading version, a FunSuite rule, a
     pinned table, the vocabulary) from what decides the tool run (`parameters`, the tool, its version, the databases).
     The cache key is then the tool run's alone and keys the chunks and their raw files; the reading key (the sha256 of
     the annotator and its reading parameters) is kept in each chunk (`reading_key`) and the manifest
     (`reading_key`, `reading_parameters`). A cached chunk of the cache key whose reading key is another is **re-read**
     from its raw files (`Annotator.reread`, which makes the rows `annotate` makes from the same files), the tool not
     run, and written again with the current reading; one whose raw files are gone, or whose annotator cannot re-read,
     runs again (the log says so); rows of another reading are never served. A re-read that fails fails the annotator
     and keeps the chunk and its raw files, so the next run reads them again (removing the chunk's raw directory runs
     the tool on its proteins instead). A cache written before the annotator had a reading key (one key for the run and
     its reading) is re-read too when its `manifest.json` shows its tool run is this one: the manifest's values give the
     key it records, and without the current reading parameters they give the current cache key; its chunks and raw
     files then move to the chunk ids of the current key (a failed re-read leaves that manifest as it is, since it is
     the proof). BGC rows are never re-read: another reading runs them again. Only `interproscan_ingest` (§12.6),
     `dbcan` (T399: its rows version, the candidate rule and the vocabulary, §19.6) and `eggnog_mapper` (T478: its rows version and the vocabulary, §18) have a reading key; every other annotator's cache key, chunk files and manifest are as before T333. One annotator keeps a state of its own there: `cache/p450/project_groups.json`, the representative table that keeps
     the ids of the P450 project groups stable from run to run (T278, §22.3).
   - `exports/` (T280, data dictionary §8.K): the summaries in the flat formats, written by the runner last in every
     run (from the cache too) from the report and the BGC Mining report only, and removed when the run has no summary:
     `fungi_bgc_annotated.tsv` (the consolidation's BGC table with each BGC's counts, fractions, tailoring profile, TF
     and TC families after its columns), `fungi_bgc_annotated.gff3` (the consolidation's GFF3 with each gene's
     `protein_id`, `product`, `product_source`, `fs_role`, `fs_class`, `fs_subclass`, `fs_level`, `fs_integrity`, `fs_method` and `Note` on its
     `CDS` line), `fungi_bgc_annotated_genes.tsv` (the gene table) and `clusters/<consolidated_id>.gbk` (one GenBank
     per BGC, cut from the consolidation's GenBank over the span widened to the BGC's genes, the same qualifiers, a
     `/product` and a `/note` on each gene's CDS, matched by `/locus_tag`, for clinker and BiG-SCAPE). The product is the input's own when
     the input annotated the gene, byte for byte, and FunSuite's only for the rest (§29, T475). The consolidation's own exports
     (`consolidated/`) are never rewritten, and the summaries' BGC-level evidence rows are in no export (they are the
     evidence tables). No whole-genome GenBank is exported (a third copy of the genome, 67 to 105 MB on the host's
     genomes); the GFF3 carries the summaries at genome coordinates. **These are the annotated TSV, GFF3 and GenBank**
     (board decision 51, 2026-10-22, T368): `consolidated/` stays as BGC Mining wrote it, because Chemical Structure and
     BGC Annotate read it, and no summary column is added to its files. They are made visible in three places: this
     document and the README name them; the web offers them as downloads (`GET /api/results/annotation-exports`, data
     dictionary §8.N: the BGC Annotate page lists each file, the GenBank files and one ZIP of all of them, a cluster's tab
     offers its own GenBank); and the results ZIP (`GET /api/results/download`) archives the whole tree, exports included.
   - `logs/` as for every command (`reporting.resolve_log_root`).
   The web shows the summaries on the BGC page (T281, item 7 below). Every consumer-facing table (the exports) leads with the sample id, `locus_tag` and `protein_id`
   (and `bgc_id` where relevant; the BGC table is the consolidation's, which leads with the consolidated id); the
   evidence tables are written per sample, so they lead with `locus_tag` (decision 31). The sequence key is never a
   consumer's join key.
2. **The summary blocks in the consolidated report** (decision 31). Each `GeneFeature` gets an `annotation` block and each
   `ConsolidatedBGC` an `annotation` block (T263 names the models: `GeneAnnotation`, `BgcAnnotationSummary`, the report
   `BgcAnnotateReport`, the row `AnnotationEvidence`). They hold only what reconciliation (§6) decides:
   - per gene: `role` (§4.3), `protein_class` and `subclass` (from the class map, §6.1), `reaction_class` (only from an E1
     reference that shows an activity, P1) and, for an E1 gene without one, `function_withheld` (why, T468), `ec` (the accepted EC numbers, P17: supporting evidence only, never a level on its own) and `ec_votes` (the EC consensus behind it), `level` (§5) and `level_independent` (T437, §17 item 15: the level without the hits to references of the same strain or species), `integrity` (§4.4),
     `localization` and `tm_count` (T275), `flags[]` and `conflicts[]` (§4.5), `evidence_ids[]` (the rows behind every value),
     `tools_run[]` (so "searched, no hit" differs from "not run"), `summary` (template text, §6.1), and the names of the gene
     (T475, §29): the input's `gene_name`, the final `product` with its `product_source` (`input_annotation`, `funsuite:<rule>` or
     `none`) and the `predicted_product` FunSuite computes beside it (policy P18, T476, §29); the input's product and gene name are identity
     labels, never evidence;
   - per BGC: the member locus tags; counts per role and per level; the tailoring profile (counts per tailoring class); the TF
     families; the transporter TC families; the integrity fraction (genes `competent` / genes assessed); the unknown fraction
     (`unknown` + `unknown_conserved` / genes); the BGC-level context rows (§3.2) by evidence id, **in the report only** (T350,
     decision 42: the dataset the web loads leaves them out, 70 % of its bytes on NC_007199.1, and the server gives one BGC's on
     request, item 7); and the captain proximity as consolidation recorded it (`mobilome.nearest_captain`, read, never
     recomputed; decision 36).

   **Where the blocks are written (T263, T368).** Step 2 runs in parallel with Step 3, which reads
   `consolidated/fungi_bgc_consolidated.json` (`docs/pipeline_five_steps.md` §5), so Step 2 never writes that file. It
   writes the blocks in its own report (`bgc_annotate.json`, §2.1), and the server's merge of the step reports
   (`merge_step_reports`, which already brings Steps 3-5's records into the dataset) sets `GeneFeature.annotation` and
   `ConsolidatedBGC.annotation` in the dataset the web reads, a BGC's without its `context_rows` (T350). In
   `consolidated/fungi_bgc_consolidated.json` they are `null`, on every path and for ever (board decision 51, T368).
   **The merged dataset** is the same merge written to disk, `merged/fungi_bgc_merged.json`: BGC Mining's report with the
   summaries of this step and the records of Steps 3-5 merged in, byte for byte what `GET /api/results` serves for the
   sample (`write_merged_dataset`, `server/pipeline_runner.py`). One function writes it for the three paths: a web job at
   its end (after both branches ended), `funsuite merge-reports results/<sample>` for a CLI tree (after the steps; it runs no
   tool and skips a step that has not run), and the Snakemake rule `merged_dataset` (after the reports of the steps the run
   makes; a target of every sample). It is a file of its own, beside `consolidated/` and not in it, because a rewrite of
   `consolidated/fungi_bgc_consolidated.json`, an input of the `chemical_structure` and `bgc_annotate` rules, makes
   Snakemake plan both again (a real dry run after such a rewrite planned `bgc_annotate`, `chemical_structure`,
   `chemical_classification`, `bioactivity_properties` and the merge; after a rewrite of `merged/` it planned nothing). Until
   T368 a web job rewrote the consolidated file in place; it no longer does, so the three paths leave BGC Mining's report as
   BGC Mining wrote it (a web job's thresholds record, `metadata.parameters`, aside: it is written before the steps start).
3. **The data contract changes in its four places together**: `consolidation/models.py` → `web/src/types/bgc.ts` →
   `docs/data_dictionary.md` (new §8 BGC Annotate) → `web/src/tests/dataIngestion.test.mjs` (T263).
4. **Old reports need not load** (decisions 30, 31, 34). A reader that meets a report or results tree written before the
   five-step layout stops with a message saying it predates the five-step layout and must be re-run.
5. **One-way data flow.** Step 2 reads Step 1's outputs read-only and never runs antiSMASH (decision 35: it ingests the single
   Step 1 run). It runs InterProScan itself, on the proteins of the consolidated BGCs only (decision 41, which amends decision
   32's genome-wide run in Step 1; §12), and SMIPS on that run. Step 1 never reads Step 2. Step 3 runs in parallel with Step 2 and does not read it
   (decision 30); Steps 4 and 5 keep their inputs (decision 30). A consumer of Step 2 reads the summary blocks or T280's reader,
   never the evidence tables or raw outputs, with one exception: **the web server** reads Step 2's own files to give the page
   the rows the dataset does not carry (T350, decision 42; `server/annotation_rows.py`): a BGC's BGC-level rows from
   `bgc_annotate.json` (`GET /api/results/annotation-context`, data dictionary §8.L) and, since T352, the rows behind a BGC's
   genes' summaries from `evidence/<annotator>.tsv` (`GET /api/results/annotation-evidence`, §8.M): the lines of the gene tables
   whose `(locus_tag, evidence_id)` the genes' `evidence_ids` and `predicted_product_evidence_ids` (T509) name, read line by line and validated as §3.1 declares, never a
   table whole. It reads a file only when it resolves inside the sample's results tree and writes nothing. The reader is `load_annotation_features(sample_dir)`
   (`bgc_annotate/export.py`, data dictionary §8.K): typed rows with the gene table's columns, read once and at once,
   never waiting for Step 2 and never guessing: `not_available` (no report yet: Step 2 runs beside Step 3, so it may
   still be running), `no_summary` and `stale` (a report written for another BGC Mining result) each say why and give
   no row. No step calls it: Step 3 must not (decision 30). Steps 4 and 5 now wait for Step 2, through the join of Steps 2 and 3 (T602, the user's decision of 2026-10-31: the edge card T349 asked for, `docs/pipeline_five_steps.md` §5.2); the join reads BGC Annotate's report and not this reader.
6. **Determinism.** A re-run on the same inputs, tools and databases writes byte-identical evidence tables and summaries; the
   run's date is recorded once, in the report's metadata, never in a row. Rows are sorted by `locus_tag`, `annotator`,
   `feature_type`, `feature_id`, `q_start`; BGC rows by `bgc_id` then the same keys.
7. **The web (T281).** The BGC page's "Step 2: BGC Annotate" tab (the first tab, `web/src/components/annotation/`) shows the
   summaries the server merged into the dataset (item 2): the cluster's genes per role and per level, its tailoring profile,
   TF and TCDB families, integrity and unknown fractions and the annotators that ran on it; one row per gene with its role,
   protein class (the class map's label), level, integrity, localization and flags; and, behind each gene's "Evidence"
   button, a drawer with the template summary as reconciliation wrote it, every decided value in the vocabulary's words, the
   flags and conflicts with their policies, the annotators that searched the gene (`tools_run`: "searched" against "did not
   search this gene" and "not run on this cluster") and the evidence rows. A gene's evidence rows are not in the dataset (the
   server sends the summaries, item 5), and neither are the cluster's own BGC-level rows (`context_rows`; T350, decision 42,
   option B). The tab asks the server for what it shows when it shows it, through two hooks of the same shape and one endpoint
   family (`server/annotation_rows.py`, item 5): the BGC-level rows of the BGC it shows (`GET /api/results/annotation-context`,
   `web/src/utils/useBgcContextRows.ts`), grouped by annotator and feature type, each with tool, version, method, database,
   level hint and evidence class; and, when the first gene's "Evidence" button is opened, the rows behind the summaries of
   all of the cluster's genes (`GET /api/results/annotation-evidence`, `web/src/utils/useBgcGeneEvidenceRows.ts`, T352, §3.1):
   the drawer shows the rows named by the gene's `evidence_ids`, each with the same columns and its qualifiers behind a button,
   and says the others are in `evidence/<annotator>.tsv`. A rows section says loading, the server's refusal in the server's
   words (with a button to ask again; the button leaves the page once the rows are asked for again, so the gene drawer, or the
   BGC-level rows section, takes the keyboard focus when it is pressed, T352, T412), "opened from a file" for a dataset the server
   did not serve, none, or the rows; an id
   the tables hold no row of the gene for is listed apart, never given a row. A dataset written before T350 that still holds
   the BGC-level rows inline is read as it stands. The role the gene table, the gene panel, the MIBiG
   Synteny tab and the track show is BGC Annotate's where it has a summary of the gene from a run with an annotator, with its
   level, and the BGC Mining tools' role otherwise, each named with its source (T371, decision 42: reconciliation already
   combines the sources the user named, the TF annotator and its known regulators, TCDB with DeepTMHMM2's segments under P7,
   and the BGC Mining tools' gene kinds and core calls; one helper, `web/src/utils/geneColour.ts` `geneRole`, never a
   second weighing in the browser); the track can also be coloured by the BGC Mining tools alone.
   One file reads the records, `web/src/utils/annotationRecord.ts`: its words for roles, levels, integrity values, flags,
   policies, evidence classes and protein classes are this file's, `annotation_vocab.yaml`'s, `reconcile.py`'s `ROLE_WORDS`
   and the class map's (`web/src/tests/annotationRecord.test.mjs` compares them), and nothing missing is worded as a finding:
   no summary in the dataset, a run with no annotator (every gene `E5` / `unknown`: "Not computed"), an annotator that did not
   search a gene ("Not run") and one that searched it and found nothing are each said apart. The step's own page
   (`#/bgc-annotate`, T351, `docs/pipeline_five_steps.md` §3.8) lists one row per cluster of the dataset with the same summary in a
   table (genes per role and per level, the catalytic-integrity and unknown shares, the TF and TC families, the annotators that ran
   and those that did not; `annotationRecord.ts` `annotationOverview`), and the cluster's id opens the BGC page on this tab
   (`#/bgcs/<id>?tab=annotate`, `web/src/utils/bgcRoute.ts`). When no cluster of the dataset has a summary, or every summary is of a run
   that ran no annotator, the page says so for the sample (the two sentences of the tab, "any cluster" for "this cluster") with the
   command, and lists nothing; a cluster with none among clusters that have one says so in its own row.

   **The other pages (T368, decision 42 C223).** BGC Annotate's results reach every page that lists clusters or summarises the
   sample, each through `annotationRecord.ts` (`annotationCell` for a cluster, `annotationSample` for the sample): the dashboard (the
   BGC Mining page) has a BGC Annotate card (clusters with a summary, genes per role and per evidence level added up, the genes of
   unknown role, the catalytic-integrity share where it can be added up, the reconciliation method, and a button to the step
   page) and a BGC Annotate column in its top hits; the BGC Explorer, the Chemical Classification table and the Bioactivity &
   Properties table have the same column (a cluster's genes, the roles that hold one with their counts, the share of genes of
   unknown role); the GCF network's details drawer has a row. A cluster with no summary, or from a run that ran no annotator, says
   "Not computed" and why in a few words in every one of them and shows no role or count; the sentences in full are the tab's and
   the step page's. The step page also lists the annotated exports as downloads (§2.1) and a cluster's tab offers its own GenBank.

   **How the run ended: an annotator that did not run is named (T432, decision 52).** The user's rule of 2026-10-22 (*when a tool such
   as ClassyFire is not able to run, this information must be shown in the web interface; do not show empty frontend components*)
   applies to this step. The summaries carry `tools_run` and nothing of why an annotator is not in it, and `attach_bgc_annotation` copies
   only the summaries, so the report's `tool_runs` (§3.4) never reached the web: a failed annotator, one the run did not list and the
   opt-in `cupp` were one sentence. The server's merge (`merge_step_reports`) therefore puts a small record in the dataset's
   `metadata.bgc_annotate` (`BgcAnnotateStates`, data dictionary §8.O): each tool run's annotator, tool, `status`, the `reason` the
   report records (unchanged), the tool's version and the proteins searched and with a row, reconciliation's run included, the report's
   `status` and `reconciliation_version`, and `not_placed` (the summaries the merge could not place). `annotationRecord.ts`
   (`bgcAnnotateStates`) is its one reader: an annotator is `ran` (every tool done), `partial` (a tool of it did not run: Phobius is not
   installed on a host without the licensed copy, which the report records as `not_requested`), `failed` or `not_requested`, and nothing
   is inferred ("The record gives no reason." where none is recorded; an annotator the record does not list, and a dataset opened from a
   file that records none, name no cause and keep the fixed sentences above; a sample the server served with no record has no report,
   because the merge writes the record whenever one exists, and says "The server found no BGC Annotate report for this sample"). The step page, the tab and the dashboard card say each state once, failures first,
   with annotators that share a state and a reason as one group (twelve annotators left out by one `--annotators` list are one row);
   the opt-in `cupp` left out is one plain line. A failed reconciliation (the dataset then has no summary) says its recorded reason in
   place of the three-way sentence; summaries that were not placed say so with the counts. A table cell that has no value for an
   annotator says its state (Failed, Not requested, Not searched), the tab's gene table leaves out a column no gene has a value for (a
   line above it says why), and the Progress card shows the whole reason of a tool that did not run. `web/src/tests/annotateStates.test.mjs`
   renders the real components over real trees and fails an empty component or a state that is not the report's.

## 3. Evidence row

### 3.1 Gene evidence (`evidence/<annotator>.tsv`)

One row per feature an annotator found on a protein, written once per locus tag that carries the protein's sequence key
(§1.5). A missing optional value is empty in the TSV and `null` in JSON, never an invented default.

| Column | Type | Req | Meaning |
|---|---|---|---|
| `locus_tag` | string | yes | first column, the gene's identity (§1.4) |
| `protein_id` | string | no | as the input file gives it |
| `bgc_ids` | string | yes | the consolidated ids of every BGC that lists the gene, `;`-joined, sorted |
| `evidence_id` | string | yes | first 20 hex digits of `sha256("annotator\|seq_key\|feature_type\|feature_id\|q_start\|q_end\|tool_version\|db_version")`; the same raw output re-parsed gives the same id, and the rows of one protein at several locus tags share it (one fact, computed once) |
| `seq_key` | string | yes | §1.5; internal, kept for joins |
| `annotator` | string | yes | the annotator id (§8, snake_case: `antismash_harvest`, `interproscan_ingest`, `eggnog_mapper` …) |
| `tool` | string | yes | the upstream tool, or `funsuite` for a FunSuite rule |
| `tool_version` | string | yes | captured from the running tool (§3.4) |
| `db_name`, `db_version` | string | no | the database searched and its release (§3.4) |
| `method` | string | yes | `upstream:<tool>@<version>` when the value is the tool's; `funsuite-heuristic:<name>` when a FunSuite rule produced it (PTS rules, TF calls, integrity, P450 housekeeping and fusion flags); the T01 convention (`models.METHOD_LABEL_PATTERN`) |
| `feature_type` | string | yes | §4.1; must belong to the annotator that writes it |
| `feature_id` | string | yes | stable id: `PF00067`, `IPR001128`, `2.A.1.2`, `GT2`, `S09.A01`, `EC:1.14.14.1`, `K00001`, `<db>:<accession>` |
| `feature_label` | string | no | the human-readable name the source gives |
| `q_start`, `q_end` | int | no | 1-based inclusive positions on the protein |
| `score`, `score_kind` | float, string | no | tool-native score and its kind (`bitscore`, `probability`, …) |
| `evalue` | float | no | |
| `identity`, `q_coverage`, `t_coverage` | float | no | 0–1 |
| `evidence_class` | string | yes | §4.2 |
| `level_hint` | string | yes | `E1`…`E5`, the annotator's proposal under §5; reconciliation decides (§6) |
| `qualifiers` | string | yes | a JSON object, `{}` allowed; each annotator's card documents its keys |

### 3.2 BGC evidence (`evidence/<annotator>.bgc.tsv`)

The same columns with `bgc_id` first and `locus_tag`, `protein_id`, `seq_key` empty; `q_start`/`q_end` hold genome coordinates
(1-based inclusive) with the qualifier `"coord_system": "genome"` where a row has a position. The `evidence_id` hashes `bgc_id`
in place of `seq_key`.

### 3.3 Rules

1. **Annotators emit evidence, never roles or final levels.** Only reconciliation (T279) sets `role`, `level`, `flags` and the
   summary (§6).
2. **No row without provenance.** `tool`, `tool_version`, `method` and, for a database search, `db_name` and `db_version` are
   always filled.
3. **A new feature type is a contract change**: it is added to §4.1, to the package vocabulary (`annotation_vocab.yaml`, T263)
   and to the four contract places together.
4. A row exists only when something was computed. "Not computed" is said by the tool-run record (§3.4) and the gene's
   `tools_run`, never by an empty row.

### 3.4 Tool runs and versions

Each annotator records one tool-run entry per sample in the report: annotator, tool, `tool_version`, databases with
`db_version` and the sha256 that `funsuite setup` pinned, command line, number of distinct sequence keys searched, number with
at least one row, wall time, and the status (`done`, `failed`, `not_requested` for an opt-in tool left off). An annotator that
runs several tools records one entry per tool, its keys with rows counted from the rows that name the tool, and a tool that
did not run in the sample (a licensed tool not installed, a member the InterProScan run left out) is `not_requested` with the
reason (T275, §14: `AnnotatorDescription.tool_runs`). An annotator whose positive class needs a declared host (EffectorP, T682, built, §32.12, and FunVFPred, T683, not built yet; `virulence_families`, T680, does so for its plant-track part, §32.7)
is to record `not_requested` with the reason `host_context.host_gate_reason` gives when the run's `host_context` (§32.3) is `unknown` ("host context
undeclared") or the other track's host, so the absence is stated and never silent. Versions are
**captured live**: `tool_version` from the running tool's own version output; `db_version` from the database's own release
file as installed by `funsuite setup`. Where a tool or database exposes no version, the version pinned at setup is recorded
with the qualifier `"version_source": "pinned"`. Nothing is downloaded or configured at run time (AGENTS.md Mandatory Rule); a
missing binary, database or model is a pre-flight failure.

## 4. Vocabulary

The machine-readable copy is `src/funsuite_bgc_np/annotation_vocab.yaml` (T263), versioned. Only a card adds a term. A card
retires a feature type by naming itself in the entry's `retired` (T370, vocabulary 1.3.0): the type stays in the vocabulary,
so a report written before still loads with its rows, and no annotator writes one again (`AnnotationEvidence.create` refuses
it).

Vocabulary 1.24.0 (T677 + T689, decision 79) declares in one bump the five annotators and nine feature types of the virulence and resistance
submodules (§32.4, §33.4) and retires `resistance_candidate`, so the lane cards that build the annotators add no term. The foundation builds none of
those annotators: each of the five carries `built: false` in the vocabulary's `annotators` (an optional key, absent for a built annotator), which the card
that builds it deletes when it registers the annotator (a test fails while the registry and the file disagree); `resolve_annotators` names an unbuilt
one with its card, `default_annotator_names()` and the web's list of annotators leave it out, and no row of these types is written before its card. Where an existing annotator will write a new type (`context_ingest`, `antismash_harvest`), the "Owner" column
holds that annotator's card (T269, T267: the contract ties an emitter's card to its annotator's) and the "Source" column names the card that owns the
type.

### 4.1 Feature types

Gene scope unless marked **BGC**. "Owner" is the only card allowed to emit the type.

| Feature type | Owner | Evidence class | Source |
|---|---|---|---|
| `antismash_domain` | T267 | imported_tool_output | antiSMASH hmm_detection rule profiles |
| `antismash_nrps_pks_domain` | T267 | imported_tool_output | NRPS/PKS domains, modules and per-domain predictions |
| `antismash_terpene_domain` | T267 | imported_tool_output | terpene module domains and subtypes |
| `antismash_smcog` | T267 | imported_tool_output | smCOG (with the `--smcog-trees` path) |
| `antismash_gene_function` | T267 | imported_tool_output | genefunctions (halogenases, MITE, Resfams, …) |
| `antismash_active_site` | T267 | imported_tool_output | `--asf` |
| `antismash_pfam` | T267 | imported_tool_output | `--clusterhmmer` / `--fullhmmer` |
| `antismash_tigrfam` | T267 | imported_tool_output | `--tigrfam` |
| `antismash_go` | T267 | imported_tool_output | `--pfam2go` |
| `antismash_rre` | T267 | imported_tool_output | `--rre` |
| `antismash_gene_kind` | T267 | imported_tool_output | gene kind (biosynthetic, additional, transport, regulatory, other) |
| `antismash_ripp_precursor` | T267 | imported_tool_output | RiPP precursor predictions |
| `antismash_tfbs` (**BGC**) | T267 | imported_tool_output | `--tfbs` (bacterial PWMs). **Retired** by T370 in vocabulary 1.3.0 (decision 42): every PWM of antiSMASH 8.0.4's TFBS finder is a bacterial regulator's, so the harvest counts the hits and writes no row (§11); kept so a report written before still loads (BGC scope since 1.1.0, T267: a hit lies between genes) |
| `antismash_tta` | T267 | imported_tool_output | TTA codons (bacterial; §5, P15) |
| `antismash_other` | T267 | imported_tool_output | any module output not mapped above, gene or **BGC** scope, never dropped |
| `cassis_motif` (**BGC**) | T267 | genomic_context | `--cassis` motifs and sites (the borders are Step 1's) |
| `antismash_bgc_prediction` (**BGC**) | T267 | imported_tool_output | polymer / product predictions |
| `mibig_similarity` (**BGC**) | T267 | imported_tool_output | KnownClusterBlast and ClusterCompare MIBiG |
| `antismash_clusterblast` (**BGC**) | T267 | imported_tool_output | ClusterBlast general and SubClusterBlast |
| `miner_core_call` | T267, T268, T269 | imported_tool_output | a core gene named by a Step 1 miner: antiSMASH cores (T267), SMIPS anchors (T268), the core calls the consolidated report records per gene for the other miners (T269, measured: f-BGM's `putative_core_enzyme` and icsbgc's PF05141 anchors; since T327 FunBGCeX's per-protein core calls, `core_genes` with `core_labels`; a CASSIS cluster's core gene is the anchor it was given; §13) |
| `domain` | T268 | sequence_model_match | an InterProScan member match |
| `domain_architecture` | T268 | sequence_model_match | ordered domains of the protein |
| `go_term` | T268, T271 | sequence_model_match (T268), orthology_transfer (T271) | InterPro2GO, eggNOG GO |
| `pathway` | T268, T271 | sequence_model_match (T268), orthology_transfer (T271) | InterProScan pathways, eggNOG KEGG pathways |
| `corefinder_gene_role` | T269 | ml_prediction | CoreFinder gene role (§13) |
| `corefinder_product_class` (**BGC**) | T269 | ml_prediction | CoreFinder product class |
| `gcf_membership` (**BGC**) | T269 | imported_tool_output | BiG-SCAPE family |
| `mibig_hit` (**BGC**) | T269 | imported_tool_output | the BGC's top MIBiG hit and the rank-1 hit of each of its tool predictions as consolidation recorded them (antiSMASH's KnownClusterBlast, or consolidation's MIBiG search), each with its coverage metrics, one-to-one similarity and label eligibility (T479); names only |
| `mibig_entry_similarity` (**BGC**) | T270 | sequence_similarity | a BGC's gene-level hits to one fungal entry of MIBiG 5.0rc1 (a pre-release; T480, decision 58 U4; vocabulary 1.10.0), made by `reference_homology` from its own `ref_hit` rows of the `mibig` database: the pairs, the one-to-one similarity and the label eligibility of §17 item 13, hinted **E4** like `mibig_hit` (`funsuite-heuristic:mibig-entry-coverage`); similarity, never an identification or a novelty claim |
| `funbgcs_entry_similarity` (**BGC**) | T270 | sequence_similarity | a BGC's gene-level hits to one entry of FunBGCs (T598, curated pack 2026-10-30, board decision 68; vocabulary 1.20.0), made by `reference_homology` from its own `ref_hit` rows of the `funbgcs` database and the curated FunBGCs table of `funsuite setup --tools curated_bgc` (T596): the pairs with the entry's own positions, the one-to-one similarity over the entry's genes, the genes it did not pair and the label eligibility of §17 item 16, hinted **E4** like `mibig_entry_similarity` (`funsuite-heuristic:funbgcs-entry-coverage`); FunBGCeX's own call is recorded beside it, never recomputed; similarity, never an identification or a novelty claim |
| `curated_match` (**BGC**) | T600 | sequence_similarity | the consolidated record of one locus a BGC matches in MIBiG 5.0rc1 and FunBGCs, with its label S1 `same_cluster` to S4 `weak` and both databases' accounts (T600, curated pack 2026-10-30, board decisions 56 and 68; vocabulary 1.21.0; `funsuite-heuristic:curated-match`, E4): a FunSuite rule over the `mibig_entry_similarity` and `funbgcs_entry_similarity` rows and the curated tables, similarity and a label of what it may claim, never an identification and never a novelty claim (§31) |
| `funbgcs_similar_bgc` (**BGC**) | T269 | imported_tool_output | FunBGCeX "Similar BGC" (`funbgcs_similar_bgc`); names only |
| `starship_captain` | T269 | imported_tool_output | the starfish candidate captain gene and its family, or a Step 0 Pfam captain-family call (decision 36; T621; since T628 also a captain on a gene outside every BGC, with its Starship component's state) |
| `starship_family_gene` | T269 | imported_tool_output | a gene of one of starfish's other five gene families on a Step 0 sequence (DUF3723, FRE, MYB, NLR, PLP): one row for each source that calls it, a starfish profile or a Pfam entry of the family at the domain-coverage floor (T628, board decision 72, D6 and D7; vocabulary 1.23.0) |
| `captain_proximity` (**BGC**) | T269 | genomic_context | consolidation's `nearest_captain` (distance and strand relation; `boundary_method: not_computed`) |
| `ref_hit` | T270 | sequence_similarity | DIAMOND hit to a characterized reference |
| `orthology_og` | T271 | orthology_transfer | eggNOG orthologous group |
| `kegg_ko` | T271, T492 | orthology_transfer (T271), sequence_model_match (T492) | KEGG ortholog: eggNOG-mapper's transfer, and (T492, decision 58; vocabulary 1.8.0) a KofamScan hit that reaches its KO's own score threshold, E3 (§27) |
| `kegg_ko_candidate` | T492 | sequence_model_match | KofamScan (T492, decision 58; vocabulary 1.8.0): a KOfam profile hit below its KO's score threshold, or of a KO that has none; hint **E4**, listed in `never_informs_level` (§5, §6.2 P4): it informs no level and no policy, and is the support the KO corroboration of T493 reads (§27.3) |
| `cog_category` | T271 | orthology_transfer | COG functional category; eggNOG 7's `S` is "no COG assigned", not NCBI's "Function unknown", and informs no level (T478, §18 item 5) |
| `ec_number` | T271, T286 | orthology_transfer (T271), ml_prediction (T286) | EC number (supporting evidence only, §5; checked against ExPASy ENZYME, §25; a vote of the ORTH family of the EC consensus, P17) |
| `ec_prediction` | T471 | ml_prediction | an EC number HIT-EC 2.0.0 predicts from the sequence alone, complete or partial (supporting evidence only, §5; it votes only in the EC consensus, the ML family of P17, §26) |
| `transporter_contp` | T540 | ml_prediction | ConTP 1.0.0 (Feng et al., *Commun. Biol.* 2026; vocabulary 1.18.0): the nearest TCDB prototype of a protein, a row only for a protein called (the distance to the prototype is at most the cut-off, 0.55, a FunSuite rule: ConTP has no "not a transporter" output) or not assessed (over 2,000 residues, no row means beyond the cut-off); hint **E4** (**E5** not assessed), listed in `never_informs_level`: it informs no level and no class, and is one vote of P7's rule for the role `transport` (§30) |
| `orthology_cazy` | T271 | orthology_transfer | eggNOG-mapper's `CAZy` column (T395, decision 45; vocabulary 1.5.0): a CAZy family transferred from the seed ortholog's orthologs, E3 as every eggNOG-mapper row (§5: "eggNOG orthology"), one vote of reconciliation's CAZy consensus and **never a class alone** (§6.2 P8, §18.5) |
| `cazy_family`, `cazy_subfamily` | T272 | sequence_model_match | run_dbcan |
| `cazy_family_candidate` | T272 | sequence_model_match | run_dbcan (T399, decision 46; vocabulary 1.6.0): a CAZy family one dbCAN profile method (the dbCAN HMM or dbCAN-sub, **never DIAMOND alone**) names on the protein where the two-of-three-methods rule kept no `cazy_family` row; hint **E4**, dbCAN's vote in reconciliation's CAZy consensus and **never a class alone** (§6.2 P8, §19.5) |
| `cupp_group` | T339 | sequence_model_match | CUPP 4.0.0 with its 2023.1 library (opt-in, decision 42): a CUPP group CUPP marks significant on a domain, with its CAZy family, subfamily and EC numbers (§24; vocabulary 1.4.0); its family is a vote of the CAZy consensus (§6.2 P8) |
| `peptidase_family` | T273 | sequence_similarity | MEROPS 12.5: DIAMOND's best hit to a peptidase or inhibitor unit (§20); a best hit that is a non-peptidase homologue (identifier `X.9nn`) is labelled so and hinted E4 (T477, §20.9) |
| `transporter_tc` | T274, T285 | sequence_similarity (T274), ml_prediction (T285) | TCDB family/subfamily: DIAMOND's best hit to a TCDB protein, each TC level at its own thresholds (§21) |
| `transporter_substrate` | T274, T285 | sequence_similarity (T274), ml_prediction (T285) | substrate transfer: a ChEBI substrate TCDB gives the best hit's system (§21) |
| `signal_peptide`, `tm_topology` | T275 | ml_prediction | the InterProScan run's SignalP 6 (fast, eukaryotic; the user's licensed copy, chosen and installed by `funsuite setup --licensed-package`, decisions 39 and 40, T293 and T668), DeepTMHMM2 (InterProScan 6.0.3.0's own image, decision 40) and Phobius (run only when the user chose it at setup and installed their licensed archive, decisions 39 and 77, T668). TMbed, InterProScan's other topology predictor, is not run (decision 41, card T329: its output was a near subset of DeepTMHMM2's, §14.8). `signal_peptide` also holds TargetP 2.0's rows (T681: run by `localization` itself on the user's licensed copy when they chose it; level hint E4; §14.12) |
| `subcellular_location` | T275 | ml_prediction | DeepLoc 2.1, Fast model (ESM-1b), run on the BGC genes in Step 2 from the user's licensed copy when it is installed (decision 40, T293; `funsuite deeploc2` runs it alone): one row per localization and per membrane type it called, with the probability, every probability and the sorting signals it called in the qualifiers (§14), `method` `upstream:deeploc@2.1` |
| `peroxisomal_signal` | T275 | rule_based_inference | PTS1 / PTS2 rules (§9, §14) |
| `er_retention_signal` | T275 | rule_based_inference | the C-terminal `[HKR]DEL` rule (`funsuite-heuristic:er-retention`, E4) and, as a reporting flag at E5, PROSITE PS00014's broader `[KRHQSA][DENQ]EL` pattern (T481, vocabulary 1.9.0; §14.10); listed in `never_informs_level` |
| `tm_topology_check` | T275 | rule_based_inference | a protein DeepTMHMM2 gave no full-length topology, as T482's check found (`funsuite-heuristic:deeptmhmm2-full-length-check`, E5): its transmembrane segments are not assessed (T481, vocabulary 1.9.0; §14.10): reconciliation leaves the gene's `tm_count` null (Phobius's where Phobius ran) and sets the flag `tm_topology_not_assessed` (T501, vocabulary 1.13.0); listed in `never_informs_level` |
| `tf_dbd_family`, `tf_subtype`, `tf_candidate` | T276 | rule_based_inference | TF rules on the PI's domain list |
| `tf_known_ortholog` | T276 | sequence_similarity | DIAMOND to known regulators |
| `catalytic_site` | T277 | rule_based_inference | residue checks on HMM alignments |
| `integrity_status` | T277, T267 | rule_based_inference | residue checks on HMM alignments (T277), and (T534, vocabulary 1.19.0) the residue checks of antiSMASH's active-site finder `--asf` on the PKS-type domains, harvested by `antismash_harvest` with the method `upstream:antismash-asf@<version>` (§11 item 7) |
| `cyp_clade`, `cyp_housekeeping`, `cyp_fusion` | T278 | sequence_model_match (clade), rule_based_inference (flags) | P450 grouping and flags: the PANTHER family, and subfamily when InterProScan assigns one (§22.2); the housekeeping classes CYP51 and CYP61 and the secondary-metabolism side of the split (§22.4); P450-reductase fusions (§22.5) |
| `cyp_project_group` | T278 | sequence_similarity | MMseqs2 grouping of the sample's P450s at 40 % and 55 % identity, with stable ids (§22.3; vocabulary 1.2.0, T278: a grouping by identity is no model match and never a family or a CYP clade, so it is not `cyp_clade`) |
| `fsm_family` | T283 | sequence_model_match | fungal SM family library (opt-in) |
| `core_subtype` | T284 | rule_based_inference | core-enzyme sub-annotation Step 3 lacks (opt-in) |
| `structure_hit` | T287 | structural_similarity | Foldseek / ESMFold (opt-in) |
| `resistance_candidate` | T288 | genomic_context | FunARTS (opt-in). **Retired** by T689 in vocabulary 1.24.0 (decision 79): FunARTS is not wrapped (§9.1), no annotator ever wrote this type, and `self_resistance_candidate` and `bgc_colocation` replace it; it stays in the vocabulary, retired, so its card is not lost (it had no annotator, so the contract could never validate a row of it and no report holds one) |
| `promoter_motif_hit`, `tf_motif` (**BGC**) | T289 | genomic_context | MEME 4.11.2 / JASPAR 2026 fungi (opt-in) |
| `coevolution_group` | T290 | genomic_context | FunOrder (opt-in) |
| `phi_hit` | T679 | sequence_similarity | **Declared in 1.24.0 (T677), written by `phibase` (T679, built).** One row per claim of a DIAMOND hit to a PHI-base 4.19 protein, in the host-track partition(s) `host_context` allows: it transfers a virulence **phenotype** (loss of pathogenicity, reduced or increased virulence, effector, tested negative), never a function; E2 to E4, E1 is not claimed at first release (§32.9) |
| `virulence_family` | T680 | sequence_model_match | **Declared in 1.24.0 (T677), written by `virulence_families` (built by T680, §32.7).** A curated effector- or virulence-associated Pfam / InterPro / MEROPS family read from rows the pipeline already holds, with its class (`effector_specific`, `virulence_associated`, `context_only`) and its host track; `context_only` is E5 |
| `effector_prediction` | T682 | ml_prediction | **Declared in 1.24.0 (T677), written by `effector_predict` (built by T682, §32.12).** EffectorP 3.0, plant track only (`host_context` plant or both): an ML classifier that starts at E4 and may rise only to the level T688's measured constants give (decision 79, T677 D3 = B); never a role |
| `virulence_prediction` | T683 | ml_prediction | **Declared in 1.24.0 (T677), written by `funvfpred` when T683 builds it.** FunVFPred, animal / human track (`host_context` animal or both), trained on *Candida*: E5 until locally calibrated, then no higher than the level T688's measured constants give; never a role |
| `starship_cargo_position` | T269 | genomic_context | **Built by T685 (declared in 1.24.0 by T677), written by `context_ingest` (§13 item 10, §32.8).** Where a gene that is not starfish machinery lies in the Starship element it is on: the element (id, family), the distance to each end, the place against every captain, the anchor of the claim (`assembly_accession`). On a Step 0 input the input record is the element; a genome input delimits none and gets no row. A position: E5, informs no level and no role |
| `starship_cargo_bgc` (**BGC**) | T269 | genomic_context | **Built by T685 (declared in 1.24.0 by T677), written by `context_ingest` (§13 item 10, §32.8).** A consolidated BGC that lies in, or overlaps, the Starship element of a Step 0 input: `containment` `contained` or `partial` with the overlapping fraction, the distance to each end, the place against every captain, `whole_sequence` for the BGC a Step 0 run made of the whole sequence. A position and never a detection, E5 |
| `bacterial_amr_model_hit` | T267 | imported_tool_output | **Declared in 1.24.0 (T689), written by `antismash_harvest` since T690 (§11 item 8, §9.2).** A match to one of the 123 bacterial clinical-AMR Resfams profiles as antiSMASH's `resistance` gene function records it (R1): E5, a resemblance to a bacterial determinant that informs no level and sets no role (§33). Its sentence is `matches bacterial AMR profile <name>`, never "resistance gene" |
| `self_resistance_candidate` | T692 | genomic_context | **Declared in 1.24.0 (T689), written by `self_resistance` (T692, §33.7).** R2: a BGC gene that matches a BUSCO model of the lineage dataset and has at least one further copy outside every BGC in the same assembly (the two-allele duplicated-core-gene test): E3, flags the cluster and never sets a role |
| `bgc_colocation` | T692 | genomic_context | **Declared in 1.24.0 (T689), written by `self_resistance` (T692, §33.7).** A conserved single-copy BUSCO gene inside a BGC with no second allele outside every BGC, kept apart from a candidate: E4, recorded and never a candidate, never a role |

Dropped from the pack: `starship_machinery` / `starship_context` element calls (decision 36), `bgc_mac_class_scores` (BGC-MAC
stays in Chemical Classification), `cluster_homology` (cblaster dropped: one genome per sample), `transit_peptide` (no standalone transit-peptide tool has a card;
DeepLoc 2.1 reports the sorting signals behind its call; T275 records them in the qualifiers of its `subcellular_location`
rows, §14),
`a_domain_specificity` (Step 3's). `subcellular_location` came back with decision 40 (DeepLoc 2.1 from the user's own copy), and
`cupp_group`, dropped from the pack because no offline licensed CUPP existed then, with decision 42 (T339: the CC BY 4.0 CUPP
2023 release its authors put on Zenodo on 2026-10-08, an opt-in annotator, §24).

### 4.2 Evidence classes

ECO ids looked up on 2026-10-19 in the ECO release `2026-07-10` (EBI OLS4, `versionIri`
`http://purl.obolibrary.org/obo/eco/releases/2026-07-10/eco.owl`); every term is the "used in automatic assertion" child,
because no assertion of the pipeline is manual. None is obsolete.

| Evidence class | ECO id | ECO label |
|---|---|---|
| `sequence_model_match` | ECO:0000256 | match to sequence model evidence used in automatic assertion |
| `sequence_similarity` | ECO:0000249 | sequence similarity evidence used in automatic assertion |
| `orthology_transfer` | ECO:0000265 | sequence orthology evidence used in automatic assertion |
| `structural_similarity` | ECO:0007194 | structural similarity evidence used in automatic assertion |
| `ml_prediction` | ECO:0008004 | machine learning method evidence used in automatic assertion |
| `rule_based_inference` | ECO:0000363 | computational inference used in automatic assertion |
| `imported_tool_output` | ECO:0000313 | imported information used in automatic assertion |
| `genomic_context` | ECO:0007327 | genomic context evidence used in automatic assertion |

### 4.3 Roles

The approved role list (decision 38). Roles are assigned only by reconciliation (§6). The MIBiG categories are the `name`
enum of the MIBiG gene-function schema, `mibig-secmet/schema` commit `1af03a0` (2026-04-04), `schemas/mibig/gene/function.json`
(the MIBiG 4 schema line). T263 pinned the full commit `1af03a014d9008d42a65d40e98c97ff653cf39aa` and the file's sha256 in
`annotation_vocab.yaml`: the file was last changed upstream by `a7db6d9` (2024-02-27), so every commit since, the MIBiG 4.0
release (Nucleic Acids Res. 2025, doi:10.1093/nar/gkae1115) included, has the same ten names (the repository has no
release tags; read on 2026-10-19).

| Role | MIBiG category | Meaning |
|---|---|---|
| `scaffold_biosynthesis` | Scaffold biosynthesis; Precursor (a RiPP precursor peptide) | builds the core scaffold: core enzymes (PKS, NRPS, terpene cyclase, DMATS, …) and RiPP precursors |
| `tailoring` | Tailoring | modifies the scaffold (oxidoreductases, transferases, cyclases, …) |
| `precursor_biosynthesis` | Precursor biosynthesis | makes a building block the scaffold enzyme uses |
| `activation_processing` | Activation / processing; Maturation | activates an enzyme or processes a precursor (PPTase, leader-peptide protease, …) |
| `transport` | Transport | moves the product or an intermediate |
| `regulation` | Regulation | pathway-specific or global regulator (P12) |
| `resistance_immunity` | Resistance/immunity | self-resistance (P6) |
| `other_enzymatic` | Other | an enzymatic class with no biosynthetic role above |
| `starship_machinery` | — (FunSuite) | the candidate captain gene only (decision 36, P5): a starfish YR-profile call or, since T621 (board decision 70, D-O5), a Step 0 Pfam captain-family call whose `domain_coverage` reaches `starship_min_domain_coverage` (provisional 0.5): E3 from one source, E2 when both agree (the one E2 that needs no `competent` integrity); a primary-metabolism KO on the gene is a recorded P5 conflict, never a housekeeping role (policies 1.32.0, vocabulary 1.22.0). **The word follows the input (T634, board decision 74, the user's decision of 2026-11-01):** on a Starship sequence (Step 0's output: `metadata.input_from_step` is `gene_prediction`, the run's `AnnotationScope.input_from_step`) a starfish YR call is a *captain*, on a whole genome a *candidate captain* (one genome delimits no element); `captain_words.py` is the one place that decides, the class map's `label_step_0` (`Starship captain (tyrosine recombinase)`, class map 1.9.0) replaces the class label and `Resources.captain_words` the word in the reconciliation's sentences (P4 keeps the captain's role; the P5 precedence conflict) for such a run; only words change, no role, level, class or checksum |
| `te_derived` | — (FunSuite) | a transposable-element-derived gene (transposase, reverse transcriptase, integrase domains) |
| `housekeeping_likely` | — (FunSuite) | a primary-metabolism gene at a BGC edge (P4) |
| `unknown_conserved` | — (FunSuite) | has a family or orthology assignment but no class that gives a role |
| `unknown` | — (FunSuite) | no informative evidence (level `E5`) |

Gold labels (T264) map MIBiG categories to roles by this table; MIBiG `Other` maps to `other_enzymatic` only when its
`details` name an enzymatic activity, otherwise the gene is left out of the gold labels; `Maturation` →
`activation_processing` and `Precursor` → `scaffold_biosynthesis` are FunSuite's mapping and are reviewed with the gold labels
(T264 stops for that review).

### 4.4 Integrity (T277)

`competent` (every essential residue present), `degraded` (at least one essential residue lost), `truncated_model` (the
alignment covers less than 70 % of the model; the number is the pack's, calibrated by T282), `not_assessed` (no residue rule
for the family, or no alignment), `not_applicable` (not an enzyme family). `degraded` does not mean nonfunctional:
non-catalytic partners exist (the viriditoxin dirigent-like α/β-hydrolase VdtD lacks its catalytic serine; P9). antiSMASH
`--asf` already checks NRPS/PKS active sites (harvested by T267, §7); T277 does not repeat them. The one exception is the
thioester reductase (R) domain (PF07993), which `--asf` does not check: the user's decision 43 (2026-10-21) gave it a rule
(T365, §16). Since T534 (board decision 56, Q2.5; §11 item 7) the finder's residue checks are `integrity_status` rows too, one
per checked PKS-type domain (`PKS_KS:competent`, written by `antismash_harvest` with the method `upstream:antismash-asf@<version>`),
read by reconciliation beside T277's: no NRPS domain is checked by the finder, so an NRPS gene keeps `not_assessed`.

T277 (§16) labels each Pfam domain of a rule, one `integrity_status` row per domain; a gene's one label is reconciliation's
(T279). Two precisions, measured: "the model" is the model's **extent**, the span of match states the rule's cited
references align to (Pfam's FMO-like model is covered over its first ~220 of 532 states by every FMO and BVMO, so the whole
model would make each of them `truncated_model`; for the other 26 models the extent is the whole model, or all but a few
states), and an essential site the alignment does not reach is `truncated_model` too (the protein ends first), while one the
protein had the residues to reach but HMMER left unaligned is lost (`degraded`). "No residue rule" gives no row (§3.3 rule 4):
T277 writes `not_assessed` only for a domain whose stretch aligns to no match state, and never `not_applicable`. The extent
reading departs from the decided wording; card T335 asks the user to confirm it (one label of the 32 measured depends on it).

### 4.5 Flags and conflicts

Flags set by reconciliation (each policy of §6 names the ones it sets): `no_usable_translation` (§1.5), `housekeeping_candidate`
(P4), `dirigent_like_candidate` (P9), `core_ml_only` and `core_disagreement` (P10), `membership_support_weak` (P13),
`tm_unchecked` (P7, T485), `tf_without_dbd_check_gene_model`, `possible_split_tf` and `dbd_motif_noncanonical` (P12, T484),
`possible_fused_gene_model` (§6.1 rule 3, T484), `tm_topology_not_assessed` (P7, T501: DeepTMHMM2 gave the protein no
full-length topology and no other transmembrane source answered, so its transmembrane count is not assessed) and
`transport_role_withheld` (P7, T522, T540: a class or a reference would give the transport role and the vote (a TCDB call, a ConTP call or a Pfam transporter family) or the transmembrane segment
it needs is missing; the class stays, the reason names the missing half), `e1_without_integrity_check`
and `e1_truncated_integrity` (P16, T438: an E1 gene no residue rule read, and one whose truncated catalytic domain still reaches its essential sites); the
four of T484 and the two of T438 are review flags that change no role, level or class. A
conflict is recorded as `{policy, evidence_ids, note}` and never resolved by overriding a source silently.

## 5. Evidence levels

Five levels, named `E1`–`E5` (decision 38) so they collide with nothing in the repository: consolidation's consensus tiers
are High/Medium/Low, Step 3 has its structure routes and the alias Tier A, and card ids start with T. Only reconciliation
assigns a gene's level (P16); an annotator writes `level_hint`.

| Level | Definition |
|---|---|
| `E1` | **Characterized reference, no catalytic site lost.** A `ref_hit` (T270) to a protein with experimental evidence of its function (since T468, board decision 61, §17 item 14: **the level** is any experimental evidence, a Swiss-Prot claim read per claim, T445, of an activity, a hedged activity, membership of a pathway or a phenotype (T526: a localisation or another statement alone gives no level), a MIBiG gene function with any evidence method; a function that rests on similarity never gives E1) with identity ≥ 0.50 and query and target coverage ≥ 0.80 (the pack's A03 thresholds, config `TOOL_DEFAULTS`, calibrated by T282; for a P450 identity ≥ 0.70, P1), class-consistent with the gene's other evidence, and with **no catalytic domain of the gene degraded** (since T438, board decision 56, §23 item 18: an integrity that is `not_assessed`, `not_applicable` or not recorded does not block E1, and the gene carries the flag `e1_without_integrity_check` when no residue rule read it; a `truncated_model` domain blocks it only when the truncation covers an essential site). The only path to a `reaction_class`, which **transfers only from a shown activity** (the function, P1): a gene whose E1 references show none keeps the level and says why (`function_withheld`). |
| `E2` | **Specialized classifier or curated model, catalytic site verified.** A family or subfamily from a specialized classifier or curated model (dbCAN, MEROPS, TCDB subfamily, the P450 clade (`cyp_clade`, never a `cyp_project_group`), a curated family HMM) **and** T277 integrity `competent` for that family. |
| `E3` | **Family from sequence models or orthology.** A domain or family assignment (InterProScan members, antiSMASH domain-level calls, eggNOG orthology, dbCAN/MEROPS/TCDB family or CUPP group without a verified site, a TF call from a `dbd` domain), or a `ref_hit` with identity ≥ 0.30 that misses E1, or a TF `tf_known_ortholog` match (identity ≥ 0.40, coverages ≥ 0.60): **a known-ortholog TF match is E3, never E2**, because E2 requires a verified catalytic site and a TF has none to verify (P12). |
| `E4` | **ML, structural or heuristic only.** Evidence only from ML predictors (CoreFinder, ConTP, EC predictors), structural similarity, FunSuite heuristics (PTS rules, the TF coregulator and conditional classes), antiSMASH's bacterial-trained predictions (A-domain and AT specificity, KR stereochemistry, T2PKS, RRE, Resfams, smCOG), the opt-in fungal SM library before it is confirmed (P11), a `ref_hit` with identity < 0.30, or a MEROPS family from a best hit that covers less than half of its peptidase or inhibitor unit (`reconcile_merops_min_unit_coverage`, 0.5: decision 42, card T340; the row keeps its E3 hint, §23 item 9), or a MEROPS family from a best hit that is a non-peptidase homologue (identifier `X.9nn`: a protein of a peptidase family that lacks catalytic residues; the row itself is hinted E4, card T477, §20.9), or a CAZy family only one dbCAN profile method names (dbCAN's `cazy_family_candidate`, decision 46, card T399: dbCAN's own recommendation asks for two methods, so the row is support, hinted E4 and capped there by P8). |
| `E5` | **Nothing informative.** No row, or only rows that never inform a role: antiSMASH TTA codons (P15), identity labels (§1.4). antiSMASH's TFBS hits are no rows at all (T370, §11). |

Rules:

1. Localization rows (T275) say where a protein goes, not what it does: SignalP 6, DeepTMHMM2 and Phobius rows are hinted E3
   and the PTS rules E4 (the pack's A08 hints), and none of them sets a role or raises a gene's level on its own. DeepLoc 2.1's
   `subcellular_location` rows (decision 40) are localization rows under the same rule: a hint, never a role; T275 hints
   them E4 (an ML predictor alone), and E5 a call that does not apply to a fungal cell (a plastid, §14).
2. A gene's level is the strongest level its evidence reaches after every cap of §6 (P2, P3, P11, P15) and the MEROPS
   unit-coverage floor (P16, card T340); a MEROPS non-peptidase homologue's row is hinted E4 by the annotator (T477).
3. An EC number alone never raises a level: EC numbers are supporting evidence only, and `GeneAnnotation.ec` holds only the ones at least two independent method families support (P17, card T474). Nor does eggNOG 7's COG `S`: it says
   that eggNOG mapped the group to no COG, not what the protein does (`never_informs_level` `qualifiers`, card T478, §18 item 5).
   Nor does a GO term that GO itself says is no longer valid or not to be used for direct annotation: a `go_term` row whose
   `go_status` is `obsolete`, `obsolete_replaced_by:<id>` or `do_not_annotate` (the runner's check against the pinned release,
   `go_hygiene` of the policies, card T483, §28). A GO row tagged as over-propagated still informs.
4. The identity and coverage numbers above are starting values in `TOOL_DEFAULTS["bgc_annotate"]` (one place, read through
   the defaults module); T282 calibrates them on the leakage-free gold set (T264).
5. **Leakage-free benchmark.** When T282 measures or calibrates, the gold-set accessions and their ≥ 95 % identity neighbours
   (a DIAMOND self-search of the reference set) are removed from every reference database searched, so no gene is scored
   against itself; CoreFinder's core labels are compared with antiSMASH's on that set only, because the published fungal
   benchmark may include CoreFinder's training clusters.
6. **CAZy families** (decision 45, card T395). dbCAN's `cazy_family` and CUPP's `cupp_group` rows are E3 (a family from a
   specialized classifier without a verified site) and eggNOG-mapper's `orthology_cazy` row is E3 (orthology). None is
   E2: no rule of `resources/catalytic_rules.yaml` covers a CAZy family. A family gives its class by dbCAN's own row or
   by the consensus of at least two of the three (§6.2 P8); the level of the class is the strongest of the rows that
   name the family, so it is E3 either way. dbCAN's `cazy_family_candidate` row (decision 46, card T399: a family one dbCAN
   profile method names where its own two-method rule kept no `cazy_family` row) is E4: it is less than dbCAN's own
   recommendation, so it is support, votes in the consensus, informs a gene's level at E4 and gives no class alone (P8
   caps it at E4 as well); the class it helps to give is E3 through the other annotator's row.
7. **The virulence and resistance rows sit beside the role** (decision 79, T677 D1 and D3 = B, T689 D1; vocabulary 1.24.0, policies 1.34.0). A row of
   `phi_hit`, `virulence_family`, `effector_prediction`, `virulence_prediction`, `starship_cargo_position`, `starship_cargo_bgc`,
   `bacterial_amr_model_hit`, `self_resistance_candidate` or `bgc_colocation` is evidence, recorded and exported, and is in `never_informs_level`: it changes
   no role, class, EC or level of the gene (the gene's level is its functional annotation). The gene `virulence` block (T686, P19) and the BGC
   resistance-candidate block (T694) read the rows for their own levels. The starting caps are data (`caps` of the policies): `effector_prediction`
   E4 (P3: an `ml_prediction` is E4 at most), `virulence_prediction` E5, `bacterial_amr_model_hit` E5, `starship_cargo_*` E5,
   `self_resistance_candidate` E3, `bgc_colocation` E4. **T677 D3 = B (the user, against the recommendation):** a classifier row may rise above its cap
   once calibrated, with no further decision, to the level T688's measured constants give for that classifier and host track; until those constants
   exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and a physico-chemical
   "small, secreted, cysteine-rich" heuristic is E5 by definition (it is not built).

## 6. Policies

### 6.1 How reconciliation works (T279)

1. One component, `annotation_reconcile` (T279), turns every evidence row of a sample into one `role`, `level`, `flags`,
   `conflicts` and `summary` per gene and one summary per BGC. It is deterministic, rule-based and traceable: every value
   lists the `evidence_ids` it rests on.
2. **Data, not code.** The policies are data in `annotation_policies.yaml`; the mapping from a domain or family to a protein
   class and a default role is `annotation_class_map.yaml`; the primary-metabolism KO list is `primary_metabolism_kos.yaml`
   (P4). Each policy has a unit test on synthetic evidence. The reconciliation version is
   `<sha256 of policies>-<sha256 of class map>-<vocabulary version>` and is recorded in the report.
3. **Role.** The default role comes from the class map applied to the gene's strongest evidence; the policies below then
   decide. A gene with family or orthology evidence but no role-giving class is `unknown_conserved`; a gene at `E5` is
   `unknown`; a gene whose class is a TE domain (transposase, reverse transcriptase, integrase) is `te_derived`. As T279
   built it (§23): the gene's class is the first class of the class map, in its precedence order, among those its rows
   reach at their strongest level; a role is given only by evidence at `E3` or stronger (E4 evidence, ML, heuristics,
   bacterial-trained predictions, a reference under the E3 identity, a MEROPS family under the unit-coverage floor, is
   support and never a role alone, P2, P3, P11, P15, P16), so a gene whose rows reach E4 but name no role-giving class is `unknown_conserved` too; and the role votes are,
   strongest level first and at one level in this order, a characterized reference's own role (P1), a rule-based miner's
   core call (P10) and the class's role, after the captain's (P5), which takes precedence over all. The class order keeps
   one class for a protein that two classes describe; where those classes are two enzyme or transport classes on domains that
   do not overlap, the gene carries the review flag `possible_fused_gene_model` (T484, §23 item 16), which changes nothing
   above.
4. **Summary** is template text filled from the decided values, never generated by a language model.
5. Consolidation's consensus tiers and Step 3's routes are different things and stay untouched; Step 2 never changes the
   consolidated BGC (borders, class, tier, members).

### 6.2 The policies

Renumbered P1–P16 in the pack's order (I01), with three fixes: the primary-metabolism filter reads eggNOG KEGG orthologs (P4;
in the pack it needed both EC predictors, which are opt-in, so it never fired by default); a known-ortholog TF match is E3, not
E2 (P12, §5); antiSMASH TTA codons and bacterial-trained predictor outputs never set a role (P15; its TFBS hits are not
ingested at all since T370).

- **P1 Sequence similarity is family evidence.** A `ref_hit` gives a family; a `reaction_class` is set only from an E1 reference
  (T270's characterized labels from MIBiG, MITE and Swiss-Prot). For a P450 the reference needs identity ≥ 0.70 (config).
  P450 clades (T278) and family models never name a reaction. *As built (T279, §23):* "class-consistent" is read on the
  reference's EC numbers, when it states any: they must begin as the gene's class allows (`ec_prefixes` of the class map;
  a class that is no enzyme family allows none); an inconsistent E1 candidate counts as E3 and is a P1 conflict. A
  characterized reference's own role (its MIBiG gene-function category through §4.3's table, `Other` and two roles giving
  none; a MITE entry's tailoring reaction) is a role vote from an experimental E1 candidate only (T270's thresholds,
  confirmed or not); a weaker hit gives a family, never its reference's role in its own cluster. A vote that differs from
  the gene's class role is a P1 conflict. The `reaction_class` is the confirmed reference's EC numbers (Swiss-Prot,
  `EC 2.6.1.-`), **each cut to the EC fields decision 56's table gives for the hit's identity** (T438, row C09: `ec_depth_by_relation`, the table and function P17's REF family reads; the relation is the hit's `taxon_relation` since T437, and a hit whose relation is `not_assessed` takes the R4 row: three fields from 0.60, two from 0.40), or its MITE tailoring reaction; a MIBiG reference states none. *T445 (decision 56, policies 1.6.0) made a
  Swiss-Prot entry `experimental` only through an experimentally evidenced claim of an activity, and a hit whose entry has
  experimental evidence of cluster membership, a phenotype or a localisation counted E3 (`e1_withheld`).* **Since T468 (board
  decision 61, the user's answer of 2026-10-29, policies 1.23.0) E1 is split into the level and the function that transfers
  (§17 item 14).** *The level:* a hit at the E1 identity and coverages to a reference with **any** experimental evidence of its
  function is an E1 candidate again, as before T445: a Swiss-Prot entry with an experimentally evidenced claim of a category of
  `ref_hit_e1_claim_categories` (`activity`, `activity_hedged`, `pathway_membership`, `phenotype`; **T526, the user's answer of
  2026-10-29: a `localisation` or an `other` statement alone gives no level**) or an EC number with experimental
  evidence of its own, a MIBiG gene function recorded with any evidence method (`Activity assay`, `Heterologous expression`,
  `Knock-out`, `Other in vivo study`), a MITE reaction with an evidence code other than inference; a function that rests on
  similarity (`ECO:0000250`, `ECO:0000305`) never gives E1. *The function:* **a reaction class, an EC number (P17's REF family) and a
  reference product name (P18, rung N3) transfer only from a shown activity**: a Swiss-Prot entry with an experimentally
  evidenced `activity` claim (a `CATALYTIC ACTIVITY` line with `ECO:0000269` is one; all its EC numbers transfer; **T526: an EC
  tagged `ECO:0000269` on the description line alone, on an entry that claims no activity, transfers nothing**, switch
  `ref_hit_ec_own_evidence_transfers`); a MIBiG gene
  function with an activity assay or a heterologous expression (a knock-out or another in vivo study shows that the gene is
  needed for a product, not what it does); a MITE reaction as before. The class check above still reads **every** EC number
  the reference states: it vetoes and transfers nothing. A gene whose E1 references show no activity keeps the level E1, has no
  `reaction_class`, and says why in `function_withheld` and in its summary ("Characterized reference X gives the level E1 and
  transfers no function: its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity, so no reaction class,
  EC number or reference name is transferred from it (P1)."). The role votes of P1 are unchanged: a MIBiG category still gives its
  role vote from an E1 candidate, whatever its evidence method. The sentence the web shows beside such a gene is: The level is E1
  because the reference has experimental evidence of its function; a reaction class, an EC number and a name transfer only from a shown activity (P1).
  *T534 (board decision 56, Q2; policies 1.30.0): a gene with no protein class of its own takes one from its confirmed E1 reference.* The
  class map names a family by the identifiers of its rows, so a reference to an enzyme of a family the map has no class for (GliT, Arp1,
  the trypacidin enzymes ...) left the gene at E1 with the role `unknown_conserved`. Two routes, in this order, only for a gene whose rows
  match no class (`policies.P1.class_from_reference`): **(1) the reference's EC numbers.** The EC numbers of a Swiss-Prot Fungi reference
  that show an activity (`ec_transferable`, T468), as the pinned ENZYME release normalised them (T489: a dropped EC names nothing), each map
  to the class whose `ec_defines` group is the longest to open them; the reference gives a class when every EC that some class defines names
  the same one. `ec_defines` is a key of the class map (`curation_status: proposed`, with the rest of the file; T348's review applies), the EC
  groups whose IUBMB name *is* the protein class: `2.1.1.` methyltransferase, `2.4.` glycosyltransferase, `2.5.1.18` glutathione
  S-transferase, `2.7.8.7` phosphopantetheinyl transferase, `3.4.` peptidase. It is not `ec_prefixes`, which is the allow-list of the
  consistency check and lists `3.` for the alpha/beta-hydrolase class and `4.2.3.` for the terpene cyclase (every hydrolase and every C-O lyase
  would be named so); each group must lie inside its class's `ec_prefixes` and be claimed by one class (`reference_class.defining_prefixes`).
  **(2) A signed row of the PI's table** `resources/refhits/reference_name_to_class.tsv` (header, `version` and `curation_status` in `#` lines;
  columns `database accession entry_name reference_name ec protein_class status signed_by signed_on basis note`): the entry's UniProt accession,
  a class of the class map and a `status`, `proposed` (a seed for the PI) or `signed` (with who and when). **No class comes from an unsigned
  row.** The class must be consistent with the reference's EC numbers, as any class is (a signed row that is not is said in the summary and
  skipped), and the entry need not show an activity (`name_table_needs_shown_activity: false`: the PI's signature on the entry is the evidence for the
  class, not Swiss-Prot's claim category). The class gives its role through the class map like any class, at E1 (`Role from the class X (named by
  the characterized reference ...)`), and its sha256 is in the reconciliation version. The seeds are the entries the card names (gliK, gliT, ayg1,
  arp1, tpcI, tpcK, tpcL, helE), all `proposed`: ayg1's Swiss-Prot SIMILARITY line ("AB hydrolase superfamily") proposes `alpha_beta_hydrolase`, the
  others have no class in the class map that fits (or, for gliK, a family line that contradicts the EC) and an empty `protein_class`. The entries
  that got no class are the report's **unmapped list** (`metadata.reconciliation.reference_class.unmapped`: by entry, with the genes it leaves
  classless, whether it shows an activity, and the table's row for it), so the PI sees what is left to sign (§23 item 20).
- **P2 Structural hits** (T287, opt-in) set a class only when no sequence class exists and the probability is ≥ 0.9; the level
  stays ≤ E4; never a reaction. (T287 is not built; the class map maps no structure hit, so until it does one sets no
  class: only its E4 cap is applied.)
- **P3 ML-only evidence never sets a role alone** (CoreFinder, ConTP, EC predictors); its level stays ≤ E4. Localization rows
  never set a role either (§5).
- **P4 Primary-metabolism filter (fixed).** A gene whose eggNOG or KofamScan KEGG ortholog (T271, T492 `kegg_ko`; KofamScan's hits below
  their KO's threshold are `kegg_ko_candidate` rows and count for nothing, §27.3) is in
  `primary_metabolism_kos.yaml` and that no miner calls a core gene is flagged `housekeeping_candidate`; the flag's reason
  names each such ortholog with the listed KEGG maps that hold it ("a primary-metabolism KEGG ortholog (P4): K00002
  (map00010, map00561, map00620)", card T392). Its role becomes `housekeeping_likely` only when it lies at a BGC edge: no
  gene with a `miner_core_call` or an E1–E3 biosynthetic role (`scaffold_biosynthesis`, `tailoring`,
  `precursor_biosynthesis`, as P1–P3 and P5–P12 decide them; P4 and P13 are applied last) lies between it and the end of
  `ConsolidatedBGC.genes` on its side; **and only when its own class gives it no role** (below). EC predictors (T286,
  opt-in) may add support; they are not needed. The edge is read in every BGC that lists the gene, and a gene a miner calls
  a core gene anchors its BGC and is never an edge gene (for P4 and P13).
  *A class role is kept (decision 44, the user's choice of 2026-10-21, card T392, option B):* "P4 keeps a role the gene's
  own class gives at E3 or better and only adds its flag" (it no longer takes that role away on a primary-metabolism KO:
  an ortholog eggNOG transfers from another enzyme family does not undo the gene's own evidence). "The gene's own class
  gives a role at E3 or better" is read as reconciliation reads it, not from a list of roles: the gene's class (§6.1 rule
  3) has a role in the class map and its rows reach `role_giving_max_level` (E3) or stronger, which is exactly when the
  class casts its role vote. Such a gene keeps its role, whichever vote won it (the class's, or a stronger characterized
  reference's, P1), and gains the flag and, at an edge, P13's `membership_support_weak`; its summary says "P4 keeps the
  role: the class medium-chain dehydrogenase/reductase gives tailoring at E3 (card T392), at a BGC edge with the
  primary-metabolism KEGG ortholog K00002 (map00010, map00561, map00620)." Every role a class gives counts, `te_derived`
  and `other_enzymatic` included (the class map gives both, §4.3); a class with no role (the TCDB accessory factor) or a
  class whose rows reach E4 only gives none (a MEROPS family under T340's floor did, until T477 took the class away from a
  capped row: `reconcile_class_from_capped_rows` `true` brings it back), so such a gene, like one with no class,
  whose role came from nothing stronger than the ortholog, becomes `housekeeping_likely` at an edge as before ("Role from
  P4: a primary-metabolism KEGG ortholog at a BGC edge, K01613 (map00564)."). The candidate captain keeps
  `starship_machinery` (P5) as before and, at an edge, now carries P13's flag too. A characterized reference's own role
  (P1) on a gene whose class gives no role is no class role, so P4 still changes it at an edge (no such gene on
  NC_007199.1; card T396 asks whether it should, and whether `other_enzymatic` should count). The switch is data
  (`annotation_policies.yaml` P4 `class_role_kept: true`; `false` is T346's rule).
  *Only a supported KO moves a role (card T493, board decisions 58 and 59, comparison row A09; policies 1.12.0).* eggNOG-mapper
  transfers its KEGG orthologs with no score of their own: of the 101 listed-KO rows on the flagged genes of the Af293 tree
  40 had eggNOG confidence `low` and 5 of the 29 `housekeeping_likely` genes of its tree rested on one (the seed identity beside this
  count, T487: P4's pool, the 105 Af293 genes with a KEGG ortholog of its list, has a median seed identity of 1.0 and 91 of them, 86.7 %,
  are at 0.99 or above, because most of Af293's proteins are eggNOG seeds themselves; the count is a best case, §18 item 6 and 9). P4 now asks of every
  listed KO what the specificity flags of §18 ask of every pathway-specific one: that a KofamScan row of the same KO on the same
  protein supports it (S1, §27.9: an assigned `kegg_ko` row, or a `kegg_ko_candidate` whose score is at least
  `ko_support_min_score_ratio`, 0.5, of the KO's threshold). `P4.require_ko_support: true`. A KO that is not supported (a KO
  KofamScan cannot judge, one without a KOfam threshold, included; and every KO when KofamScan did not run) leaves the gene
  its role: the flag stays, its reason says "uncorroborated eggNOG KO" with KofamScan's answer ("KofamScan has no hit for
  K00002"; "KofamScan's best hit for K03103 is at 0.49 of its threshold, under 0.5"), P13 still flags an edge gene, and the
  summary says "P4 keeps the role at a BGC edge with the primary-metabolism KEGG ortholog K01613 (map00564): it is an
  uncorroborated eggNOG KO, which no KofamScan row supports (card T493)." A gene with several listed KOs moves for the supported
  ones and names the others as uncorroborated. A KofamScan-assigned KO is its own support. `require_ko_support: false` is T392's
  rule.
  *The KO list (decision 42, the user's choice of 2026-10-21, card T346, option A).* T279 read KEGG's terms on 2026-10-21:
  the legal page (https://www.kegg.jp/kegg/legal.html) calls KEGG "an original database product, copyright Kanehisa
  Laboratories", requires a commercial licence for non-academic use and says nothing about copying or redistributing its
  data or identifiers; its API is "made available only for academic use by academic users" (https://www.kegg.jp/kegg/rest/).
  The user chose to commit the list all the same, accepting the terms' silence, and the file is flagged for decision 13's
  review (`NOTICE`, `docs/third_party_licenses.md`). `primary_metabolism_kos.yaml` holds the **2,900 KEGG orthologs of 49
  KEGG maps** (KEGG Release 120.0, October 1, 2026, as served on 2026-10-21; `status: listed`, `version` 1), written once
  by the maintainer script beside it, `resources/build_primary_metabolism_kos.py`, which records the release (`/info/kegg`
  states no release number: the script reads KEGG's release notes page and records `/info/kegg`'s entry counts and last
  updates of `pathway`, `brite` and `ko`), every query with the sha256 of its answer (five: `/info/kegg`, the release
  notes, the map hierarchy `br08901`, the maps KEGG draws for *A. fumigatus* Af293 `list/pathway/afm`, every map's
  orthologs `link/ko/pathway`), each map with its title, category, reason and orthologs, and each map left out with its
  reason; nothing queries KEGG at setup or at run time. The selection, one line of reason a map: the maps of the
  categories decision 42 names (KEGG's br08901 Metabolism categories Carbohydrate (central carbon only: glycolysis and
  gluconeogenesis 00010, TCA cycle 00020, pentose phosphate 00030, pyruvate 00620, glyoxylate and dicarboxylate 00630),
  Energy, Lipid, Nucleotide, Amino acid, Metabolism of other amino acids and Metabolism of cofactors and vitamins), less
  every map KEGG draws no Af293 pathway for (photosynthesis, the prokaryotic carbon fixation pathways, cutin and wax,
  mycolic acid, bile acids, steroid hormones, retinol, sulfoquinovose), the Calvin cycle (00710), and the maps that hold a
  secondary-metabolite step fungal BGCs make with their own enzymes: **00061** fatty acid biosynthesis (the
  sterigmatocystin cluster's own fatty acid synthase makes its hexanoate starter, PMID 8962148), **00100** steroid
  biosynthesis (the self-resistance CYP51 copies of the restricticin and lanomycin clusters, `resources/p450/
  housekeeping.yaml`; squalene synthase and monooxygenase shared with the triterpenoid map 00909), **00130** ubiquinone
  and other terpenoid-quinone biosynthesis (UbiA prenyltransferases and 4-coumarate-CoA ligase: pyripyropene's Pyr6 and
  Pyr1, UniProt Q4WLD0 and Q4WLD5; eggNOG gives Pyr1 K01904), **00480** glutathione metabolism (gliotoxin's glutathione
  S-transferase GliG and gamma-glutamyl cyclotransferase GliK, UniProt A4GYZ0 and E9R9Y3, PMIDs 21513890, 21749092,
  22903976), **00440** phosphonate and phosphinate metabolism (shared with the antibiotic map 00998) and **00460**
  cyanoamino acid metabolism (its fungal orthologs are glycoside hydrolases KEGG also draws in 00946 and 00999). The
  overview maps (01100, 01110 and the rest), the secondary-metabolite categories (the 009xx maps and their kin), glycan,
  xenobiotic and chemical structure transformation maps are left out whole; the two 009xx numbers that are listed,
  00910 nitrogen and 00920 sulfur metabolism, are KEGG energy maps. The cost of the left-out maps: of the KEGG orthologs of T264's
  eight negative controls only IMP dehydrogenase's is listed (K00088, purine metabolism); those of both fatty acid
  synthase subunits (K00667, K00668: 00061), CYP51 and CYP61 (K05917, K09831: 00100) and the primary HMG-CoA reductase
  (K00021: 00900) are not (the p450 annotator's housekeeping classes name CYP51 and CYP61), and actin and beta-tubulin are
  in no metabolism map. *Measured on NC_007199.1* (§23 item 10): 15 genes flagged, 9 of
  them `housekeeping_likely` under T346's rule; no core gene and no gene of a characterized cluster is flagged. Since
  decision 44 (card T392) 5 are `housekeeping_likely`: the medium-chain dehydrogenase AFUA_6G00510 (`tailoring`), the
  TE-derived AFUA_6G09470 (`te_derived`), the FAD amine oxidase AFUA_6G08440 (`tailoring`, a likely protoporphyrinogen
  oxidase whose class role is card T348's question) and the serine palmitoyltransferase AFUA_6G00300 (`other_enzymatic`)
  keep their class's role with both flags.
- **P5 Starship machinery precedence** (decisions 36 and 72). A `starship_captain` row (T269) or, since T628 (board decision 72, D7), a `starship_family_gene` row gives the gene the role `starship_machinery`,
  over any other class: the genes of starfish's **six** families on a Starship sequence are Starship machinery (the YR captain family, DUF3723, FRE, MYB, NLR, PLP), a captain through the class `starship_captain` and
  the other five through `starship_family_component`. No other gene gets `starship_machinery`; the cargo and the element's position stay out. The BGC's captain proximity is context, never a role. A gene
  outside every BGC gets the row too (T614's scope). A disrupted or truncated component keeps its role and its name; its state is a note of the gene's summary.
- **P6 Resistance** (rewritten by T689, decision 79, policies 1.34.0). `resistance_immunity` needs a confirmed E1 reference whose own role is
  resistance. **No computational duplication, proximity or AMR-model signal sets this role**: such evidence is recorded as rows of
  `bacterial_amr_model_hit` (R1, E5), `self_resistance_candidate` (R2, E3) and `bgc_colocation` (E4), and populates the BGC-level
  resistance-candidate block and the gene's `self_resistance` block (T694, policies 1.37.0, §33.10), never the role. The FunARTS clause is deleted: FunARTS is not wrapped
  (§9.1, T288 is superseded). antiSMASH Resfams hits (bacterial-trained) never set the role either (P15). The same rule holds for a syntenic
  ortholog or a characterized reference that names the role: only a confirmed E1 reference gives it. **The guarantee is a property of the data, checked when the
  resources load** (`resistance_block.parse_rule`, policy `P6.candidate_block`): each of the three types is in `never_informs_level`, is capped (`caps`) no stronger
  than P6 declares (E5, E3, E4), is named by no class of the class map and is never the feature type of P1's reference votes, else the policies fail to load naming
  the type; `tests/test_resistance_block.py` proves it on the rows at their strongest hint, alone and beside other evidence, and runs mutants of the data and of the module.
- **P7 Transporter consistency.** The TC subfamily, the TM count (T275) and the ABC domain order must agree; a mismatch is a
  conflict. *As built (T279, T342):* a TC subfamily or family row of a membrane transport class on a protein with no
  transmembrane segment (DeepTMHMM2's helices and beta strands, Phobius's when DeepTMHMM2 did not run; no check when
  neither ran, or since T501 when neither assessed this protein, below) is a P7 conflict, and a class that such rows alone name is not the protein's, so **a TCDB family counts as
  transport only with a membrane segment** (decision 42, card T342's option A: the switch
  `TOOL_DEFAULTS["bgc_annotate"]["reconcile_p7_family_level"]` is `true`; `false` checks subfamily rows only and takes no
  class away, as T279 built it). The membrane transport classes are every TCDB class the class map counts as transport
  (`tcdb_transport_system`, classes 1 to 5, and `tcdb_putative_transport_system`, class 9, Incompletely Characterized
  Transport Systems, since T342 and T485): 1 to 5 and 9; class 8 (Accessory
  Factors Involved in Transport) gives no role and is not checked, and a test keeps the two lists equal. A protein that
  another class makes a transporter (an MFS_1 domain) keeps its role with the conflict; otherwise its summary says "TC
  family 9.A.48 gives no transport role: the protein has no transmembrane segment (P7, card T342)." The TC rows themselves
  are unchanged. *Two caps on the family rows (T485, decision 58, comparison rows B16 and B17; `family_caps` of P7 in
  `annotation_policies.yaml`; a TC subfamily row is never capped):* (1) **no TM source ran.** When neither DeepTMHMM2 nor Phobius ran,
  P7 cannot check a TC row against a membrane segment (before T485 it checked nothing and the family gave the transport role), so a TC
  family row of a membrane class counts at most **E4** and the gene carries the flag **`tm_unchecked`** (the reason names the rows;
  the switch `reconcile_p7_require_tm_source`, **true**; `false` is P7 checking nothing then). At E4 the class gives no role
  (`role_giving_max_level` is E3), so a gene whose transport call rests on TCDB alone is `unknown_conserved` with the class named; a gene
  another class makes a transporter (an MFS_1 domain) keeps its role and carries the flag. The summary says "TC family 2.A.57 counts at
  most E4: no transmembrane source (DeepTMHMM2, Phobius) ran, so the membrane transport could not be checked (P7, card T485)."
  *The TM source is the protein's own (T501, decision 58).* DeepTMHMM2 writes a record only for the proteins it calls membrane
  proteins, so a protein it gave no full-length topology (T482's check; a `tm_topology_check` row of `localization`) would read as
  a protein with no transmembrane segment. For such a protein DeepTMHMM2 is skipped as the TM source (`tm_count_sources`,
  `not_assessed_feature_type`) and the next source counts, Phobius when its tool run is done: its `GeneAnnotation.tm_count` is that
  source's count (the summary says so) or, when none answers, **`null` (not assessed), never `0`**, and the gene carries the flag
  **`tm_topology_not_assessed`** (reason: DeepTMHMM2's problem; the check row is the evidence). The mismatch above cannot be made of it
  (`tm_count == 0` is false), and its TC family rows of a membrane class are capped at E4 and flagged `tm_unchecked` exactly like a
  run with no TM source (the reason then says "DeepTMHMM2 gave the protein no full-length topology and no other transmembrane
  source answered", not that no source ran), unless a segment of its partial prediction exists: that is a membrane segment, so
  the family is consistent and not capped (the segments are a lower bound, never the count). The classical-secretion class (§14.10) reads the same source. A protein the check does
  not name, and every protein of a run whose proteins all have a full-length topology, is unchanged.
  *The transport role needs a TCDB call and a membrane segment (T522, board decision 61, the user's rule of 2026-10-29: "Transporters must
  be covered by TCDB AND contain transmembrane").* A gene gets the role `transport`, from a transport class of the class map (the Pfam and
  InterPro families MFS_1, ABC, permease, P-type ATPase as well as the TCDB classes) or from a characterized reference's category, only when
  (a) a `transporter_tc` row, family or subfamily, of a membrane transport class (`membrane_tc_classes`: 1 to 5 and 9, so a class 8 accessory
  factor is no call) covers it and (b) a TM source that assessed the protein found at least one transmembrane segment (`tm_count` of 1 or
  more; a segment of a partial DeepTMHMM2 prediction counts too, T501). When either half is missing the vote for `transport` is not cast: the
  protein keeps its class and its level (the evidence of what it looks like is not hidden), the role is what the other evidence gives
  (`unknown_conserved` where nothing else does) and the gene carries the flag **`transport_role_withheld`** (P7; a flag, not a conflict,
  because no evidence contradicts another: the rule asks for a second kind of evidence), whose reason names the half: "no TCDB call covers
  the protein (no TC family or subfamily of a solute-transport subclass (1.A, 1.B, 2.A, 3.A) that is not on the list of families and entries that hold enzymes or machinery)" (or "tcdb did not run, so ..."), "the protein has no transmembrane
  segment", or "no transmembrane source (DeepTMHMM2, Phobius) ran, so its transmembrane segments are not assessed" (DeepTMHMM2 gave the
  protein no full-length topology and nothing else answered). The summary says "The role transport that the class ... would give is withheld:
  ... (P7, decision 61, card T522)." *The user's answer for an unknown topology (2026-10-29, "Keep the role, flagged"):* when no TM source
  assessed the protein (none ran, or T501's case) a **TC subfamily** row keeps the role, flagged `tm_unchecked` (T485), exactly as before; a
  family-only TCDB row with an unknown topology stays under T485's cap and gives no role, even where an MFS_1 domain would, and a protein a TM
  source assessed and found no segment in gives none (the P7 mismatch, unchanged). TCDB class 8 and class 9 behave as before (class 9's family
  rows are still capped at E4). The switch `reconcile_transport_requires_tcdb_and_tm` (`TOOL_DEFAULTS["bgc_annotate"]`, **true**) turns the rule off
  (a class or a reference gives the role alone, as before); it is independent of `reconcile_p7_require_tm_source`, so a run that turns T485's
  switch off still withholds the role from a family-only call. The rows are unchanged (policies 1.24.0, vocabulary 1.15.0; the class map
  is not changed). *Measured* (Af293, 1,066 genes, the cached tree, DeepTMHMM2 ran on every protein): `transport` 97 to 89 genes; the eight
  genes that lose it keep their class and level and carry the flag, all with 5 to 13 helices and no TCDB row: `AFUA_3G02610`,
  `AFUA_3G15300`, `AFUA_4G00260`, `AFUA_4G01480`, `AFUA_5G10140`, `AFUA_7G00220`, `AFUA_8G00140` (MFS_1) and the cation diffusion facilitator
  `AFUA_6G00440` (its best TCDB hit, `2.A.4`, misses T485's coverage floors); no other gene, level, class, conflict or flag changes.
  **T540 (the user's answers of 2026-10-29, policies 1.28.0, vocabulary 1.18.0) widened the first half of that rule:** the role `transport` needs a
  transmembrane segment (as above) **and one of three votes**, which are data (`transport_role.votes` of P7 in `annotation_policies.yaml`: a
  curated family is one more entry, no code): (1) **a TCDB call** (a TC family or subfamily row of a membrane transport class, as T522 had it; since T539 one that casts a transport vote, below); (2) **a
  ConTP call** (`contp`, §30: a `transporter_contp` row of status `called`, whose nearest TC prototype is within the distance cut-off **and counts as
  transport through the same data as a TCDB row (T539, the user's decision of 2026-10-29: a prototype of the solute subclasses 1.A, 1.B, 2.A or 3.A that is not in a family on the list; a
  prototype of 4.C, 1.I, 3.D, class 5, 8 or 9 casts no vote; T540 had counted TCDB classes 1 to 5 whole)**); (3) **a Pfam transporter family** (a Pfam match of InterProScan's run that is one of the listed
  accessions: PF07690 MFS_1, PF00083 Sugar_tr, PF00664 ABC_membrane, PF01061 ABC2_membrane, PF12698, PF13520 and PF00324 amino acid permeases, PF02535
  Zip, PF00230 MIP, PF01545 Cation_efflux, PF00122 E1-E2_ATPase, PF00689 and PF00690 (the C- and N-terminal domains of the P-type cation ATPases); `curation_status: proposed`, the
  principal investigator reviews the list; every accession is a family the class map's transport classes already name, a test keeps the two inside
  each other). ConTP cannot create the role: it has no output for a protein that is not a transporter (it was trained on transporters only), so a
  vote is only unlocked for a protein a class or a reference already calls a transporter (the gate decides *whether the role may be given*, never
  *which class a protein has*), and an annotator that did not run or did not assess the protein (ConTP's `not_assessed` row, over 2,000 residues)
  is said so in the flag's reason, never read as "no vote". With **no transmembrane source** that assessed the protein the role is kept, flagged
  `tm_unchecked`, for a TC subfamily row (as T522) **and for a ConTP call together with a TCDB call** (the user's answer 3: both call it a
  transporter and the topology is unknown); a protein a TM tool assessed and found soluble stays withheld whatever the votes say, and a family-only
  TCDB call with an unknown topology stays under T485's cap. The flag's reason names every vote that is missing ("no TCDB call covers the protein
  ...; no ConTP call covers the protein (...); no Pfam transporter family matches the protein") and the missing half, and the summary of a gene whose role
  rests on no TCDB call says which votes carried it ("The role transport rests on ConTP's nearest TC prototype 2.A.1.2 at distance 0.43 and the Pfam
  family PF07690 and a transmembrane segment: no TCDB call covers the protein (P7, card T540)"). The switch `reconcile_transport_requires_tcdb_and_tm`
  keeps meaning what it did: off, a class or a reference gives the role alone. *Measured* (Af293, 1,066 genes, the cached tree of T522 with ConTP and
  the new gate; the base is the main of the day, `aad01094`): `transport` 89 to 97 genes; the eight genes T522 withheld all return, each from the
  Pfam vote (MFS_1 ×6, Sugar_tr, Cation_efflux), five of them also from a ConTP call (`AFUA_3G15300` 2.A.1.2 at 0.35, `AFUA_4G01480` 2.A.1.2 at 0.43,
  `AFUA_5G10140` 2.A.1.3 at 0.23, `AFUA_6G00440` 2.A.4.5 at 0.21, `AFUA_8G00140` 2.A.1.2 at 0.31); `AFUA_3G02610`, `AFUA_4G00260` and `AFUA_7G00220` are
  beyond the cut-off and keep the role through the Pfam vote alone; no other gene, level, class, conflict or flag changes, and `transport_role_withheld`
  falls from 8 to 0. Each gene was compared field by field: only `role` of those eight changes (and the summaries' lists of the annotators that ran).
  **T539 (the user's decision of 2026-10-29, options A and B, policies 1.29.0, class map 1.6.0) decides which TCDB rows are a "TCDB call" at all (§21 item 12).** A
  `transporter_tc` row counts as a transport vote (**`tcdb_transport_vote`**) only when its TC number is in the solute-transport subclasses **1.A, 1.B, 2.A or 3.A**
  and not on a list of families and TCDB entries that hold enzymes or protein and RNA machinery (`resources/tcdb/transport_calls.yaml`, `curation_status: proposed`:
  the principal investigator reviews it; `bgc_annotate/tcdb_transport.py`, `TransportRules.verdict`). Reconciliation writes the vote, its basis (`solute_subclass`,
  `putative_class`, `excluded_entry`, `excluded_family`, `subclass_not_solute`, `class_not_transport`) and, for a row that does not vote, the reason on its own view of
  each row, once per protein; the evidence rows are unchanged. Everything that said "a TC row of a membrane transport class" reads that vote: the class map's
  `tcdb_transport_system` (and `mfs_transporter`, `abc_transporter`, `p_type_atpase`, which also take their subclass from a voting row only), the mismatch above, T485's
  caps and the TCDB vote of `transport_role.votes` (so "ConTP and TCDB together" with the topology unknown needs a TCDB *vote* too), and the BGC summary's `tc_families`. A `called` ConTP row is judged by the same data through its nearest TC prototype
  (`prototype_verdict`; the user's agreement of 2026-10-29), and its vote is the qualifier `tcdb_transport_vote` of the row: one data source for both votes. A row
  that does not vote (a class 4 or 5, 1.C toxin, 1.I nuclear pore, 3.D respiratory-complex or listed row, and TCDB class 9 while the data lists no putative class) stays
  evidence at its level and names no transport class, casts no vote, is no P7 mismatch and no cap, and the summary says "TC family 5.B.1 gives no transport class or vote:
  TCDB subclass 5.B names no solute transport system (only 1.A, 1.B, 2.A, 3.A do) (P7, card T539); the row stays evidence." A TC family row that only the tcdb
  annotator's identity waiver of its coverage floors gave (`family_floors_waived`) and whose hit casts no vote is no evidence at all here. `membrane_tc_classes`
  stays the list of TCDB classes the data judges; T485's `tcdb_putative_transport_system` matches nothing while the data lists no putative class
  (`putative_classes: []`). *Measured* (Af293 as in item 12: `transport` 102 -> 94 genes, P7 conflicts 66 -> 14.)
  (2) **TCDB class 9** (Incompletely Characterized Transport Systems) is its own class, `tcdb_putative_transport_system` (label
  "putative transport system", default role `transport`): its family rows count at most E4 whatever the TM source says, so the class gives no role,
  and a gene reaches the transport role only through a TC subfamily row (E3) of class 9 or another class's evidence. Class 8 and the
  enzymes of class 4 are unchanged (an SDR keeps `short_chain_dehydrogenase`: its domain class precedes the TCDB-only classes).
  The ABC order check compares the protein's first NBD and TMD Pfam match with the order recorded for its TC
  subfamily. *The table (T347, read 2026-10-21; each entry quoted with its source in `annotation_policies.yaml`):* TCDB
  describes no subfamily of `3.A.1` beyond its name, and the name of each eukaryotic exporter subfamily places it in one
  HUGO subfamily ("3.A.1.205: The Pleiotropic Drug Resistance (PDR) Family (ABCG)"); two reviews of the fungal ABC
  proteins give each HUGO subfamily its order: ABC-G's "reverse topology, i.e. the nucleotide-binding domain precedes the
  transmembrane domain", the others' "'forward orientation' where a TMD is most N-terminal" (Kovalchuk and Driessen 2010,
  BMC Genomics 11:177, PMID 20233411; Claus et al. 2022, BMC Genomics 23:22, PMID 34998388). So `NBD-TMD` for `3.A.1.204`
  (EPP) and `3.A.1.205` (PDR), and `TMD-NBD` for `3.A.1.201` (MDR), `.202` (CFTR), `.203` (P-FAT), `.206` (STE), `.208`
  (DCT, the ABC-C/MRP transporters), `.209` (TAP), `.210` (HMT), `.211` (CPR) and `.212` (MPE). TCDB's own descriptions of the
  systems agree wherever they state an order (M for the membrane domain, C for the ATPase: "CMCM domain order" for AtrF,
  `3.A.1.205.30`; "a domain order MCMC" for P-glycoprotein, `3.A.1.201.35`): 60 systems of these subfamilies state one,
  none the other order. No order is inferred from a protein's Pfam architecture, which is what the check compares with.
  Left out: `3.A.1.207` (E-ABC3: no HUGO subfamily, no description states an order, and its FtsX-like membrane domain is
  no TMD Pfam of P7) and the prokaryotic subfamilies (`3.A.1.1` to `3.A.1.152`: no HUGO subfamily in their names, no
  source read). The NBD is PF00005, the TMD PF00664, PF01061 or PF12698 (added by T347: the ABC-A TMD, on human ABCA1,
  `3.A.1.211.1`, in InterPro's Pfam matches), so an ABC-A protein is compared too; a protein without both has no order.
  A P7 order conflict names the TC row and the two Pfam rows that gave the order. *Measured* (NC_007199.1, every
  annotator from its cache, `origin/main` against T347): the one protein of the nine BGCs with a `3.A.1` subfamily,
  FsqE (`AFUA_6G03470`, `3.A.1.201`, PF00664 at 55 before PF00005 at 396), is `TMD-NBD` as its subfamily: no conflict
  raised or cleared, no gene record changed; no BGC of any tree read holds an ABC-G with Pfam rows (§23.10).
- **P8 CAZy labels never override SM oxidoreductase classes** (AA1, AA3, AA4, AA7; AA4 since T488, see the end of this item). *As built (T395, decision 45, the user's
  choice of 2026-10-22: "consensus between dbcan, cupp and eggnog mapper"):* a CAZy family gives the gene its CAZy class
  (`glycosyltransferase` for GT, role `tailoring`; `carbohydrate_active_enzyme` for GH, CE and PL and
  `cazy_auxiliary_activity` for AA, role `other_enzymatic`) when **at least two of dbCAN, CUPP and eggNOG-mapper name the
  same family**: dbCAN's `cazy_family` row (its own two-of-three-methods rule, §19.5), CUPP's `cupp_group` row (the
  family of its `family` qualifier: `GT31` of `GT31:36.1`) and eggNOG-mapper's `orthology_cazy` row (its `CAZy` column,
  §18.5). Families compare at the family level (`GH5_7` is `GH5`: the class map tells its classes apart by the letters
  GT, GH, CE, PL and AA and nothing finer), an annotator votes once whatever its number of rows (CUPP's two domains of
  one family are one vote), and a family that opens no class of the map (a CBM) gives none. **dbCAN alone still gives the
  class, as before** (its `cazy_family` row keeps its `feature` identifier in the class map): the consensus only adds
  classes and never takes one dbCAN gives away; where it would add a class of another kind than the one dbCAN's own
  family gives (dbCAN names GH16, CUPP and eggNOG-mapper GT31) the class dbCAN's family gives stands and the
  disagreement is a P8 conflict naming the rows. A family that only CUPP or only eggNOG-mapper names gives no class
  (neither `cupp_group` nor `orthology_cazy` is named by a `feature` identifier of the class map: the `cazy_consensus`
  identifier is their only way to a class), so the consensus adds a class only where dbCAN's rule kept no row for the
  family. **dbCAN's vote** (decision 46, card T399, the user's choice of 2026-10-22, against the card's recommendation to
  leave it) **is its `cazy_family` row or, where its two-method rule kept none, its `cazy_family_candidate` row**: a
  family that the dbCAN HMM or dbCAN-sub names on the protein and the agreement rule kept no row for, **never a family
  only DIAMOND names** (§19.5). A candidate is E4, no class of the class map names it, so it gives no class alone; it
  votes as dbCAN does, once for a family whatever dbCAN's rows (a family row and a candidate of one family never both
  exist, and would count once), and the summary says that dbCAN's vote for the family is its candidate row. With it a
  run without `--cupp` has two voters that can add a class (dbCAN's candidate and eggNOG-mapper), and a run with it three:
  AFUA_6G00520 (CUPP GT31, dbCAN-sub GT31, DIAMOND GT0) becomes a `glycosyltransferase`, role `tailoring`, E3 (§23.12). The class's evidence is the rows
  of the annotators that agreed and its summary names them (`CAZy family GT31 is named by CUPP and eggNOG-mapper (at
  least 2 of dbCAN, CUPP, eggNOG-mapper agree), which gives the class glycosyltransferase`); the subclass of a CAZy
  class takes the consensus family where no dbCAN row names it. An AA1, AA3, AA4 or AA7 label, from dbCAN's row or from the
  consensus, is P8's: the SM oxidoreductase class stands and the label is a P8 conflict. The data: `consensus` of P8 in
  `annotation_policies.yaml` (`min_annotators` 2, the three `sources`) and the `cazy_consensus` identifier of the three
  CAZy classes in `annotation_class_map.yaml`; §23.11. A source lists its `feature_types` (dbCAN's two) and, for dbCAN,
  the `candidate_feature_type` that stands in its vote.
  **AA4 (T488, comparison row B04, policies 1.16.0).** P8's list of AA families was AA1, AA3 and AA7. The class map's own
  `vao_bbe_flavin_oxidase` (`sm_oxidoreductase`: "flavin oxidase of the vanillyl-alcohol oxidase / berberine bridge enzyme
  family", PF08031 BBE and PF01565 FAD_binding_4) is also the fold of CAZy AA4 (vanillyl-alcohol oxidase), so an AA4 label
  overrides that class no more than an AA7 one does. On the *R. edulis* NMJ514 dbCAN3 run both AA4 calls
  (REDUTMP_013470, REDUTMP_092650) sit on FAD_binding_4 + FAD-oxidase_C, none with CUPP or eggNOG support. The list is
  written **once**, `cazy_families` of P8 in `annotation_policies.yaml`; `bgc_annotate/cazy_families.py`
  (`SM_OVERLAP_FAMILIES`, which `dbcan`, `cupp` and `eggnog_mapper` read for the `sm_overlap` qualifier of their rows) reads
  it from there, and the loader refuses a list that is not `AA<n>` names once each, so the qualifier and the policy cannot
  differ. The three annotators' rows versions went up (`dbcan` 3 and `eggnog_mapper` 4 are re-read from their kept
  files, no tool runs; `cupp` 3 is in its cache key, so an opt-in CUPP tree runs CUPP once more). *Measured* (`GCF_000002655.1`,
  the 23 Oct tree from its caches, base `3040f138` against this card, 1,066 genes): one gene changes, AFUA_1G17520 (dbCAN AA4
  on `vao_bbe_flavin_oxidase`, `tailoring`, E3), which gains a P8 conflict and its note; no role, level, class, flag or BGC
  summary changes.
- **P9 Dirigent-like partners.** A `degraded` α/β-hydrolase in a BGC that also holds a multicopper oxidase is flagged
  `dirigent_like_candidate` (a non-catalytic role is possible). *As built (T504, policies 1.21.0):* the hydrolase is a gene of the
  `alpha_beta_hydrolase` class whose `integrity_status` label for one of `hydrolase_integrity_pfams` (PF00561, PF07859, PF12697 and,
  since T504, PF00135, the COesterase family of T486, to which VdtD belongs) is `degraded`, **whichever essential site of the model's rule
  is lost** (the nucleophile, the histidine and, for PF00135, the acid; §23 item 17 has the reasons); the partner is any other gene of
  one of its BGCs of the class `multicopper_oxidase`. The flag cites the degraded row and the partner's rows; it changes no role, level,
  class or integrity label.
- **P10 Core calls.** A `miner_core_call` from antiSMASH or SMIPS makes the gene `scaffold_biosynthesis` unless other evidence
  contradicts it (a conflict is recorded, nothing is overridden). CoreFinder `biosynthetic` is an independent vote: agreement
  is recorded as support; a core called only by CoreFinder stays a ≤ E4 candidate flagged `core_ml_only` (P3); an antiSMASH or
  SMIPS core that CoreFinder labels otherwise is flagged `core_disagreement`. *As built (T279):* icsbgc's PF05141 anchor
  (a profile HMM, E3, §13) counts as antiSMASH's and SMIPS's do, f-BGM's core-enzyme call (ML, E4) as CoreFinder's;
  FunBGCeX's per-gene core calls (T327, §13) count by class (decision 42, the user's choice of 2026-10-21, card T354,
  option D): a class FunBGCeX 1.0.1 names from a hmmscan against its own core-enzyme profiles and its domain rules
  (`NRPS`, `HR-PKS`, `TC (SHC/OSC)`, `PT (UbiA)`, ...; E3) is a rule-based call, as antiSMASH's, SMIPS's and icsbgc's,
  and `RiPP PP`, which a signal-peptide model and a repeat search name (E4), is an ML vote, as f-BGM's. The policies say
  it as data (`annotation_policies.yaml` P10: `rule_based_miners` lists FunBGCeX, `ml_labels: {FunBGCeX: [RiPP PP]}`
  names the labels of a rule-based miner that are ML votes) and reconciliation reads each `miner_core_call` row's kind
  from its feature id `<miner>:<label>` (`reconcile.core_call_kind`); a malformed entry (a miner in both lists, an
  `ml_labels` key that is no rule-based miner, a label list that is empty or repeats a label) is refused when the
  resources are read. A call of a miner neither list names casts no vote and raises no flag; every `miner_core_call`,
  counted by P10 or not, informs the level and anchors its BGC (P4, P13);
  "contradicts" is a reference vote or the gene's class giving another role at the same or a stronger level, unless the
  class is one a miner may call a core gene (`core_compatible`: a UbiA prenyltransferase SMIPS anchors as `DMATS`, a
  polyprenyl diphosphate synthase); a contradicted call sets no role and is a P10 conflict.
- **P11 Unconfirmed sources.** A gene whose only family evidence is the unconfirmed fungal SM library (T283), or a gene from
  ORF rescue (T291), stays ≤ E4 unless the BGC holds a DUF3328 protein and the ORF has a signal peptide.
  **Whose signal peptide (T488, comparison row C20, policies 1.16.0; specified before T283 and T291 build the exception, so
  `reconcile.py` applies nothing of it yet).** The exception named the feature type `signal_peptide`, not a tool, so a
  SignalP 6, a DeepTMHMM2 or a Phobius row would all have qualified, and they disagree (Af293: SignalP alone calls 7 of the 104
  signal-peptide proteins, DeepTMHMM2 alone 12; *R. edulis*: SignalP alone 24, TMbed alone 73). The policy now carries
  `exception_gene_sources`: **SignalP 6 decides when its tool run ran** (`localization`'s tool run `SignalP` is `done`,
  whether or not it found a peptide on this gene), and **DeepTMHMM2 or Phobius are read only when SignalP did not run**
  (the licensed copy is not installed, or its run failed), each by the tool name written on the row
  (`only_when_not_run: [SignalP]`). A tool run that did not run writes no row, so the order never mixes two tools'
  opinions about one gene. The loader checks the list (a tool once, a fallback only after the tools it waits for) and a test
  keeps the three names equal to the tools of `localization`'s `signal_peptide` sources.
- **P12 Transcription factors (fixed).** The role `regulation` needs a T276 `tf_candidate = tf` (at least one `dbd` domain of
  the PI's list; a `te_confusable` DBD does not count when a TE domain is present) or a `tf_known_ortholog`. A known-ortholog
  match is E3, not E2. `tf_coregulator` and `conditional_only` never set `regulation` alone (a GNAT-only protein keeps its
  enzymatic class). **Review flags (T484, decision 58 U7, comparison rows B23 and B27; they change no role, level or class,
  and the MHR-only call keeps E3: the proposed cap, D3, was not done):** a `tf` call that rests on the fungal-specific TF
  domains (PF04082, PF11951) alone, which the list flags `tf_specific_non_dbd` (TF-specific, not DNA-binding), carries
  `tf_without_dbd_check_gene_model` (in the *R. edulis* verification of 15 such models, 6 had a gene-model or assembly
  problem); when the gene of the BGC next to it, on the same strand, holds a Zn(2)Cys(6) domain and no fungal-specific domain
  (the *R. edulis* pair REDUTMP_056730/056740) it also carries `possible_split_tf`; and a call whose only DNA-binding domain
  is the Zn(2)Cys(6) one, whose six cysteines have not the canonical spacing and whose PF00172 integrity is not `competent`
  (a missing verdict counts as not competent, as P16 reads it) carries `dbd_motif_noncanonical`. §15 item 12, §23 item 16.
- **P13 Membership support.** An edge gene (P4's definition) that P4 flags (whether P4 made it `housekeeping_likely` or kept
  its role, card T392), or that CoreFinder calls `other`, and has no co-evolution support (T290, when enabled) is flagged
  `membership_support_weak`: a flag, never a change of the BGC.
  T290 is not built, so no gene has co-evolution support yet.
- **P14 Declared overlaps are counted once** (§7). The same fact from antiSMASH and another annotator (same accession or GO term
  and overlapping coordinates) is one support item that lists both sources, never counted twice for a level or a role. The
  same CAZy family named by two annotators (dbCAN's `cazy_family` or `cazy_family_candidate`, CUPP's `cupp_group`,
  eggNOG-mapper's `orthology_cazy`) is one item (T395, T399), however many of them name it: the consensus of P8 rests on one fact reported by several sources.
  **A KEGG ortholog on a gene is one item whichever of eggNOG-mapper (T271) and KofamScan (T492) gave it** (`same_term_feature_types` lists `kegg_ko`; a `kegg_ko_candidate` informs nothing and is never counted).
  **A GO term on a gene is one item whichever source gave it** (T400, decision 47): InterProScan's InterPro2GO term
  (`go_term`, `db_name` `InterPro`), PANTHER's own tree-node term (`go_term`, `db_name` `PANTHER`, both
  `interproscan_ingest`'s), eggNOG-mapper's and antiSMASH's Pfam-to-GO (`antismash_go`) are one item for the same term, the
  two InterProScan sources included (until policies 1.5.1 a term was merged only across annotators, so the two rows of
  `interproscan_ingest` counted twice, and which pairs that reached depended on the order of the rows). Every row stays in
  the evidence with its source; nothing but the count in the gene's `summary` ("N support item(s) in M informative row(s)")
  reads the items, no role, level, class, flag or conflict does.
  **The term is its `go_primary_id`** (T483, §28): an `alt_id` one source wrote and the primary term another wrote are one
  item, and an obsolete or do-not-annotate term is no item at all (it informs no level).
- **P15 Bacterial-only outputs never set a role (fixed).** antiSMASH TTA rows are E5 and never set a role or a level;
  antiSMASH's bacterial-trained predictions (A-domain and AT specificity, KR stereochemistry, T2PKS, RRE, Resfams, smCOG) are
  ≤ E4 and never set a role alone. **Since T694 (board decision 80, policies 1.37.0) antiSMASH's generic rows for a Resfams hit, the `antismash_gene_function` row of the
  `resist` genefunctions tool and the `antismash_gene_kind` row `resistance`, are capped at E5** like the `bacterial_amr_model_hit` row they accompany (R1: an
  AMR-profile hit informs no level); the rows are as the harvest wrote them, only what they count for changes, and the loader of the policies refuses a file whose caps
  no longer hold them there. On Af293 it moves no gene (both Resfams genes are E3 by other evidence); a gene whose only evidence was a Resfams hit goes from E4 to E5. antiSMASH's TFBS hits are not ingested (T370, decision 42: every PWM of its finder is a
  bacterial regulator's; §11), so no row of them reaches reconciliation.
- **P16 Levels exactly as §5**; `E1` additionally needs **no destroyed catalytic site** (T438, board decision 56, Q2 D-A1 and D-A2: transfer reliability and catalytic integrity are two axes). `degraded` blocks it; `truncated_model` blocks it only when the `integrity_status` row lists an essential site the alignment does not reach or that is lost (`uncovered_essential_sites`, `lost_essential_sites`) and otherwise warns (the flag `e1_truncated_integrity`); `not_assessed`, `not_applicable` and an integrity not recorded (`catalytic_integrity` did not run) do not block it, and an E1 gene no residue check read carries the flag `e1_without_integrity_check` and `GeneAnnotation.integrity_checked` `false`. `E2` still needs `competent`. *Decided (decision 42,
  the user's choice of 2026-10-21, card T340, option B):* a MEROPS family (`peptidase_family`, T273) from a best hit that
  covers less than `TOOL_DEFAULTS["bgc_annotate"]["reconcile_merops_min_unit_coverage"]` (0.5) of its MEROPS unit
  (`t_coverage`) counts at most E4, so it gives no role and is never an E2 source; the row keeps the E3 hint the annotator
  wrote (a hit at the floor, or with no unit coverage recorded, is not capped), the gene's summary says why, and T282
  calibrates the floor. MEROPS's own batch BLAST applied no coverage rule; the floor is FunSuite's (§23 item 9).
  *Card T477 (the annotation pack of 2026-10-28, board decision 58; policies 1.7.0, class map 1.2.0).* Three changes, each
  measured on Af293 (`GCF_000002655.1`, §20.9). (1) **A MEROPS non-peptidase homologue is no peptidase.** A best hit whose
  MEROPS identifier is `X.9nn` (`non_peptidase_homologue`: a protein of a peptidase family that lacks catalytic residues,
  e.g. S33.971 an epoxide hydrolase, C56.972 an FGAM synthase, S09.979 an acetylcholinesterase) is a row at E4 labelled
  "<family> non-peptidase homologue"; the class map's `peptidase` class takes a `peptidase_family` row only when
  `inhibitor` and `non_peptidase_homologue` are both `false` (`subclass_qualifier`: such a row is not the peptidase's
  subclass either), and P16's `e2_sources` for `peptidase_family` carry `qualifier: {non_peptidase_homologue: [false]}`, so
  no homologue is ever an E2 source, whatever hint it carries. The gene's summary says "MEROPS S09.979 (acetylcholinesterase)
  is a non-peptidase homologue of family S09: it counts as family evidence at E4 and names no peptidase class (card
  T477)." A row with no `non_peptidase_homologue` qualifier (written before T477) names no peptidase class; the annotator's
  cache key moved (builder version 2, rows version 2), so every run searches again. There is no inhibitor class: an
  inhibitor unit's row (`inhibitor` true, among them the 115 homologues of inhibitor families) names none. (2) **S10 is an
  E2 source:** `by_feature_id` lists `S10: [PF00450]` beside S08 (PF00082) and S09 (PF00326), so a MEROPS S10 family on a
  gene whose PF00450 domain T277's `serine_carboxypeptidase_triad` (T334, T388) reads `competent` is E2 (AFUA_6G00310,
  S10.014 carboxypeptidase O at 79.6 %, and AFUA_5G14610). (3) **A capped row names no class.**
  `reconcile_class_from_capped_rows` (**false**, §23 item 9) takes the class away from a MEROPS family T340's floor capped:
  the row still counts at E4 for the gene's level and the summary still says why it is capped, but the protein class is
  chosen from the other rows, and a gene whose only class source was such a row has none (AFUA_4G03270: no domain row,
  "Unknown, conserved (E3). Class: peptidase (S33)." became "Unknown, conserved (E3)."); `true` is T340 as built.
  *Card T478 (the annotation pack of 2026-10-28, board decision 58, comparison row A06; policies 1.8.0).* **eggNOG 7's COG
  `S` informs no level.** eggNOG 7 writes `S` for every orthologous group it maps to no COG, functional groups included
  (§18 item 5), so its `cog_category` row (`cog_assigned: false`, labelled "no COG assigned (eggNOG 7 'S')") says that no COG
  was assigned, not that the function is unknown. `never_informs_level` gains a `qualifiers` rule, `{feature type:
  {qualifier: [values]}}` (here `cog_category: {cog_assigned: [false]}`), and `informs_level` skips a row of that feature type
  whose qualifiers hold one of the values for every qualifier named. The category letters NCBI's COG 2024 definition gives a
  real COG (including a COG whose only category is S) are unchanged and inform E3 as before. Measured on Af293
  (`GCF_000002655.1`, §18 item 9): no gene's level, role, class, flag or conflict changes, because each of the 630 genes with
  such a row also has `orthology_og` rows at E3; their summaries count one informative row fewer, and 185 of them cite the
  orthology rows in `evidence_ids` where they cited the `S` row.
  *Card T486 (the annotation pack of 2026-10-28, board decision 58; class map 1.3.0, the policies unchanged).* **PF00135
  (COesterase, the carboxylesterase / cholinesterase family) is in the `alpha_beta_hydrolase` class**, as Pfam's clan
  CL0028 (AB_hydrolase) has it with PF00561, PF07859, PF12697 and PF00975 (InterPro API, read 2026-10-28), and T277's
  `carboxylesterase_triad` rule (§16) labels its domain. The class map lists the classes in precedence order and the TCDB-only
  ones come last, so a carboxylesterase whose other evidence is a TCDB class 8 row no longer takes `tcdb_accessory_factor`.
  Measured on Af293 (`GCF_000002655.1`, §16 item 1, T486's rule): AFUA_7G01180 (S09.979 acetylcholinesterase as a non-peptidase
  homologue, 8.A.117, PF00135 only) goes from "Unknown, conserved (E3). Class: accessory factor of a transport system (TCDB
  class 8) (8.A.117)", integrity `not_assessed`, to "Tailoring (E3). Class: alpha/beta hydrolase", integrity `competent` (its
  Ser237, Glu367 and His476 are the triad); no other gene of the 1,066 changes in role, level, class, subclass, integrity,
  flag or conflict. P9's list of the hydrolase Pfams (`hydrolase_integrity_pfams`) was left unchanged by this card, which put
  PF00135 in the class and the rule; the card T504 added it (policies 1.21.0, §23 item 17), so a `degraded` PF00135 protein beside a
  multicopper oxidase is a dirigent-like candidate (§4.4 names VdtD, which is one).

  *T534 (board decision 56, Q2.5; policies 1.30.0): antiSMASH's active-site finder is integrity evidence for the PKS-type domains.* The
  `integrity_status` rows of `antismash_harvest` (`PKS_KS:competent`, `upstream:antismash-asf@<version>`, §11 item 7) are read beside T277's. A
  domain of the finder counts toward the gene's `integrity` label, and blocks E1 when `degraded`, only when `policies.P16.asf.integrity_domains`
  lists it: `PKS_KS` (the cysteine and the histidine pair), `PKS_AT` and `ACP` (the active serines) and `Thioesterase` (the serine), what the
  chain-building domains need to work at all. A `PKS_KR` or `PKS_DH` that lost its catalytic triad changes the reduction of the product, not whether
  the gene does what its reference shows (two characterized E1 PKSs of Af293, AFUA_8G00540 and AFUA_8G00370, have a DH the finder calls
  degraded), and the finder's profiles (bacterial type I PKS, CLUSEAN) find no DH triad in 3 of 3 judged *A. fumigatus* domains: those rows stay
  evidence and the gene's summary says "antiSMASH's active-site finder reads the PKS_DH domain(s) of the gene as degraded (DH catalytic triad
  not found); P16 counts only PKS_KS, PKS_AT, ACP and Thioesterase toward the gene's integrity and E1". `GeneAnnotation.integrity` is also
  set when only `antismash_harvest` ran on the gene (the model refuses it when neither it nor `catalytic_integrity` did); with `catalytic_integrity`
  run and no counted row, the label is `not_assessed`, as before.
- **P17 EC numbers need independent agreement.** *(Card T474, the annotation pack of 2026-10-28, board decision 58 U2, comparison rows
  A10, A12 and A19; policies 1.15.0, rule version 1, `method` `funsuite-heuristic:ec-consensus`; `bgc_annotate/ec_consensus.py`, §23
  item 13.)* `GeneAnnotation.ec` holds an EC only when at least `ec_consensus_min_families` (2) independent **method families**
  support it, as the *R. edulis* annotation required (its §12 and Table S-F3: 2 of 3 votes, orthology counted once). Before this card
  `ec` was the union of eggNOG-mapper's ECs, so a compound-specific or wrong EC reached every export (four HR-PKS carried 2.3.1.161,
  lovastatin nonaketide synthase; gliI carried 4.4.1.14, ACC synthase), and EC transfer is unreliable at moderate identity (Rost 2002,
  doi:10.1016/S0022-2836(02)00016-5; Tian & Skolnick 2003, doi:10.1016/j.jmb.2003.08.057), while homology and learned predictors alike
  assign ECs to proteins whose active site is destroyed (EnzymARC, Sartori et al. 2026, doi:10.64898/2026.08.21.746242).
  *The families* (`ec_places` of each member are the `ec_fields` the annotator declares; a family votes once whatever its members):

  | Family | Members | What it proposes |
  |---|---|---|
  | `ORTH` orthology | eggNOG-mapper `ec_number`; KofamScan `kegg_ko` (`ec_from_definition`) | their ECs, less an eggNOG EC that rests only on a withheld KEGG ortholog (below) |
  | `REF` characterised reference | the best Swiss-Prot Fungi `ref_hit` with both coverages >= `ec_ref_min_coverage` (0.80) | its ECs (T526: all of them; with `ec_ref_require_shown_activity` true only the hit's `ec_transferable`, T468), each cut to the fields `ec_depth_by_relation` gives |
  | `ML` learned | HIT-EC `ec_prediction` with probability >= `ec_ml_min_probability` (0.4) | complete ECs and the partial ECs the annotator writes |
  | `FAM` specialised family | CUPP `cupp_group` (`ec_best`, `ec_full`); dbCAN-sub `cazy_subfamily` (`ec`) | their ECs (CAZymes only) |

  *REF's depth* is decision 56's table (development plan §7 Q2; `TOOL_DEFAULTS["bgc_annotate"]["ec_depth_by_relation"]`, rows
  `[minimum identity, fields]`, family rows empty until T441 and T282 calibrate them): R0 >= 0.98 gives 4 fields; R1 >= 0.80 gives 4 and
  0.60 to 0.80 gives 3; R2 and R3 >= 0.70 give 4, 0.50 to 0.70 give 3 and 0.40 to 0.50 give 2; R4 >= 0.60 gives 3 and 0.40 to 0.60 gives 2;
  below 0.40 no EC. **The relation is the hit's `taxon_relation` qualifier (T437, §17 item 15)**: a hit whose relation is `not_assessed` (the
  genome records no taxon, the reference's taxon does not resolve, or the row was written before T437) takes the R4 row
  (`ec_depth_default_relation`, the most conservative; so does a relation the table does not list, R5), so a hit to the genome's own record
  (R0) at identity 0.98 or more proposes four fields and a hit to a reference of another genus at 0.65 three; `reference_relation()` is the one
  function that reads it, and the note of a proposal names the row and the relation ("R2 row (same species)"). *Support:* after ENZYME's
  normalisation (T489: a transfer is followed to its single target) a family supports the EC node X, of 3 or 4 fields
  (`ec_consensus_min_depth`; a node of fewer fields is never reported), when it proposes X or a **descendant** of X (a proposal of an
  ancestor does not support X). A node is **accepted** when `ec_consensus_min_families` families support it. `ec` receives the accepted
  complete ECs and the accepted partial ECs that have no accepted EC below them; every other proposed EC stays a vote (`ec_votes`,
  data dictionary §8.B1). Example: ORTH proposes 2.3.1.161, ML 2.3.1.86 and REF (identity 0.65, R4) 2.3.1.85 cut to 2.3.1.-: the accepted EC is
  2.3.1.- (ORTH+REF+ML), and 2.3.1.161 and 2.3.1.86 are single-family votes. *Vetoes*, on an accepted EC, which becomes `rejected` with the
  reason and leaves `ec`: **(a)** its class prefix agrees with no class the gene's rows reach at E3 or stronger (`ec_prefixes` of the
  class map; a multi-domain synthase counts each of its classes, so a PKS keeps a KR-domain EC through its short-chain dehydrogenase
  class; a class that states no prefix and is an enzyme family cannot contradict; a class that is no enzyme family contradicts every EC),
  also recorded as a P17 conflict; **(b)** T277 reads the catalytic domain of every class that carries the prefix as `degraded`
  (`ec_consensus_block_on_degraded`: homology and a learned predictor cannot see a destroyed active site); **(c)** ENZYME lists the
  number as deleted, an ambiguous transfer or unknown (such an EC is never a proposal; it is a rejected vote whatever the number of
  families that name it). *The tie of an eggNOG EC to a KEGG ortholog (card T493, `ko_evidence`).* eggNOG-mapper writes its `EC` and
  `KEGG_ko` columns from the same orthologs and says nothing of which KO an EC came from, so the tie is read from KEGG's own
  definition and never guessed: an eggNOG EC *rests on* a **withheld** KO (a KO the specificity table flags and no KofamScan row
  supports) exactly when that KO's definition (`resources/kegg/ko_specificity.tsv`, or `ec_from_definition` of a KofamScan row of the KO
  on the protein) lists the EC, and it rests *only* on it when no other KO the protein is asserted to have (a KO that is not withheld)
  lists it in a definition that is known. Such an EC is left out of `ORTH` (a rejected vote, or, when another family also proposes the
  node, a note on that vote); a KO whose definition is not known neither ties nor excludes an EC. An EC never raises a level and never
  gives a role (§5 rule 3); `reaction_class` stays P1's E1 claim. The summary says the accepted ECs with their families, the
  single-family ones as "Not accepted (one family)" and the rejected with their reasons. `metadata.reconciliation.ec_consensus`
  tabulates the accepted ECs by the families that agree (Table S-F3), the single-family ones by family and the rejected by reason.
  *The numbers are provisional* (`ec_consensus_min_families`, `ec_consensus_min_depth`, `ec_consensus_block_on_degraded`,
  `ec_ml_min_probability`, `ec_ref_min_coverage`, the depth table): T441 (leave-own-species-out, by identity bin 0.30 / 0.50 / 0.70 and
  EC depth, with the HIT-EC sweep 0.4 / 0.5 / 0.7 / 0.9 and "not assessed" below the minimum n of T460) and T282 calibrate them; the
  code path that sets the family, the depth and the threshold is data, and the per-family votes are in `ec_votes`, so the
  measurement needs no new field (T441 is not built; the card T507 holds what remains).

- **P18 Predicted product names: a ranked ladder, ENZYME names first.** *(Card T476, the annotation pack of 2026-10-28, board decision 58 U3,
  comparison rows A15, A12 and B19; policies 1.19.0, rule version 1 (2 since T605: rung N1b), `method` `funsuite-heuristic:product-name`; `bgc_annotate/product_names.py`,
  §29, §23 item 15.)* Every gene gets a **predicted product name** (`GeneAnnotation.predicted_product`, with `predicted_product_source`
  `funsuite:<rung>`, its evidence ids and its INSDC `/inference` values). It becomes the gene's `product` only where the input product is
  uninformative (T475, §29), and **no role, class, level, flag or conflict reads a name**. The first rung that yields a name that passes the cleaning
  rules wins; a gene no rung names is rung N7, `hypothetical protein` (`product_source` `none`). The numbers are `TOOL_DEFAULTS["bgc_annotate"]`
  `product_*`; the tables are `resources/naming/` (all `curation_status: auto` until the principal investigator reviews them).

  | Rung (`funsuite:<id>`) | The name | Reads |
  |---|---|---|
  | `N0_starship_component` | **T628, board decision 72 (D4 to D6; the top rung, rule version 3).** A gene that carries a Starship component row names itself by its family, in the pattern the user decided (`resources/naming/starship_component_names.yaml`, never typed in code, `curation_status: decided`): a **starfish YR call** (a `starship_captain` row whose `captain_source` is `starfish`) is `Starship captain <captain family> (tyrosine recombinase)`, e.g. `Starship captain prometheusFam (tyrosine recombinase)` (the family as starfish's YR family search writes it; with no family hit `Starship captain (tyrosine recombinase)`: decided by the user on 2026-11-01, T634, board decision 74), and a gene of another family (a `starship_family_gene` row) is `Starship <FAMILY> (<function>)`: `Starship DUF3723 (DUF3723 domain protein)`, `Starship FRE (ferric reductase)`, `Starship MYB (Myb DNA-binding protein)`, `Starship NLR (NACHT/HET domain protein)`, `Starship PLP (patatin-like phospholipase)`. A Pfam-only captain-family gene (no starfish YR call) is no captain call and takes no N0 name; **a disrupted or truncated component keeps its name** (INSDC product names carry no status words: the state is in the gene's summary, hence the exports' `/note` and `Note`, and in the components table). | the `starship_captain` and `starship_family_gene` rows (`context_ingest`) |
  | `N1_enzyme_name` | one accepted **complete** consensus EC (P17) gives ENZYME's accepted name as written (`EcVote.enzyme_name`: the pinned release through `ec_nomenclature`, never typed); two give `bifunctional <name 1>/<name 2>` in the order of the votes' first positions on the protein, else in EC order; more than `product_enzyme_max_ecs` (2) give no N1 name (the ECs stay in `ec`). **Refused** when the name carries a compound's name (the stems of `mibig_compound_stems.yaml`) or its EC is listed by the definition of a KEGG ortholog the KO specificity table flags (`n1_specific_ecs`: 970 ECs of 1,770 flagged orthologs; a pathway-specific EC), unless the scaffold rule below is met. **Scaffold-forming classes** (`scaffold_classes`: PKS, type III PKS, NRPS, NRPS-like, terpene cyclase, DMATS, isocyanide synthase; serial ECs named after one product, 2.3.1.161 lovastatin nonaketide synthase) take an N1 name **only when the REF family proposed the complete EC at four fields**, which decision 56's table gives a close reference alone (since T437 a hit to the genome's own record, R0, at identity 0.98 or more; a hit whose relation is not assessed takes the R4 row, which gives three) | the vote of P17 |
  | `N1b_syntenic_curated_name` | **T605, board decision 68.** The gene is a **syntenic ortholog**: an S1 or S2 curated cluster match (§31) pairs it, one to one, with a gene of its reference entry, and MIBiG or FunBGCs curates a protein name for that gene (`facts.gene_functions[].product`). The name is cleaned like any name (`name_rules.yaml`, the gene symbol removed) and kept even when it is pathway-specific, because the pair is the gene's own place in the locus the entry describes. It needs a pair at an identity of at least `syntenic_min_pair_identity` (0.30, provisional until T607), prefers a name with function evidence (MIBiG) to one without, then MIBiG to FunBGCs, then the higher identity. It sits **below an informative input product** (T475: the input still wins and the name stays beside it as `predicted_product`) and **below N1** (ENZYME's name wins where the EC consensus holds), above N2; a gene with **no pair is never named by it**. Reads no tool | the gene's pairs (`syntenic_ortholog.syntenic_genes`) and the `ref_hit` rows that are those pairs |
  | `N2_core_architecture_name` | a scaffold class and the antiSMASH domains the harvest called (`antismash_nrps_pks_domain` feature ids) give a reviewed name: highly reducing PKS, non-reducing PKS, PKS-NRPS hybrid, NRPS, NRPS-like protein, terpene cyclase, UbiA family prenyltransferase, DMAT-family prenyltransferase, isocyanide synthase, type III PKS (`core_architecture_names.yaml`, first matching rule). No new detection | the classes reached at `class_level` (E3) and the domain rows |
  | `N3_reference_name` | the cleaned name of a **confirmed E1** Swiss-Prot Fungi reference **that shows an activity** (T468: `experimental_activity`; the level E1 on a phenotype or a pathway claim names nothing) whose identity reaches `product_ref_min_identity_by_relation` for its taxon relation (R0 and R1 0.80, R2 and R3 0.70; `not_assessed` 0.80; R4 and R5 no row: no name) and both coverages `product_ref_min_coverage` (0.80). The gene symbols of the entry (`GN` names, the entry-name mnemonic), its locus tags and ORF names, its organism, its location suffix and its hedge words are removed (§29). **A name specific to one pathway** (a biosynthesis protein, a cluster protein, a compound's name) transfers only from the gene's own record: identity at least `product_own_record_min_identity` (0.98) and both coverages `product_own_record_min_coverage` (0.95). MIBiG and FunBGCs names are never transferred | `ref_hit` rows of `swissprot_fungi`, `ProteinCall.e1_rows` |
  | `N4_family_name` | the family that gave the gene's class at E3 or stronger names it: a TCDB family (`family_name_templates.yaml` `tcdb`, only families of TC classes 1-3; class 8 and 9 give none), a transcription factor's DNA-binding domain (`tf`), a CAZy family (`cazy`: one catalytic family names the gene, two do not) or a MEROPS family (`merops`: `<family> family peptidase`, an inhibitor `<family> family peptidase inhibitor`; unit coverage at `reconcile_merops_min_unit_coverage`, never a non-peptidase homologue); else the class's `product_name` (`annotation_class_map.yaml`; P450: `cytochrome P450`, no CYP family is named, comparison row B19). A gene with an accepted **partial** EC takes its class name here | the class match rows |
  | `N5_ko_definition` | the protein-name part (before `[EC:...]`) of the definition of a KEGG ortholog that **KofamScan assigns and eggNOG-mapper gives too**, cleaned, never a pathway-specific name. With `ko_flagged: refuse` a KO the KO specificity table flags is never read, supported or not (Af293: 60 of the 321 KOs both annotators give are flagged and every one of their definitions names a compound or a cluster: "chanoclavine-I aldehyde reductase", "helvolic acid biosynthesis cytochrome P450 monooxygenase"). A Swiss-Prot reference corroborates nothing: it carries no KO (decision 59) | `kegg_ko` rows of `kofamscan` and `eggnog_mapper` |
  | `N6_interpro_name` | an InterPro **Family** entry whose member signatures cover at least `product_family_min_coverage` (0.60) of the protein gives `<name> family protein`, else the **Domain** entry of the longest coverage `<name> domain-containing protein`; a family named after a toxin, a cluster, a virulence factor or an organism group, or after one founding member (`Hri1`, `AsaB`, `At2g23090`), is replaced by the domain name; a homologous superfamily, a repeat and a site are not used. The entry's name is cleaned like the others; a DUF identifier is kept (`DUF3328 family protein`) | `domain` rows of `interproscan_ingest` |
  | N7 | no name: `hypothetical protein`, `product_source` `none` (decided by §29, not a predicted name) | |

  *The evidence of a name.* `predicted_product_evidence_ids` are the rows the name rests on (N1: the sources of the accepted votes; N2 and N4: the class rows
  and the family or domain rows; N3: the reference; N5: the two KO rows; N6: the entry's signature rows). `predicted_product_inferences` are INSDC
  `/inference` values for the evidence INSDC has a category for (`similar to AA sequence:UniProtKB:<accession>`, `similar to AA sequence:TCDB:<TC number>`,
  `profile:KOfam:<KO>`, `protein motif:Pfam:<accession>`, `protein motif:InterPro:<accession>`, `profile:antiSMASH:<domain>`: the `inferences` of the policy), at
  most `product_max_inferences` (4); a learned predictor's output (HIT-EC) is evidence and is cited by no `/inference`. *Cleaning* (`name_rules.yaml`, the
  International Protein Nomenclature Guidelines, §29): American spelling, Greek letters in full, diacritics removed, lower case except acronyms,
  the entry's gene symbols, locus tags, ORF names, EC numbers and database identifiers removed or refused, no organism name, no location suffix, no hedge
  word (`putative`, `probable`, `possible`, `predicted`, `potential`, `likely`; the confidence is the gene's `level` and the name's source), no `homolog`;
  a hard QC then refuses a name with a colon or semicolon (an enzyme name excepted), a comma outside a chemical name, unbalanced brackets, non-ASCII
  characters, a bare symbol or `protein <symbol>`, a first word `Uncharacterized`, a dangling `subunit`, or one of the Guidelines' phrases and terms to
  avoid. *Not done by P18:* a name is never built by parsing a database title; the input product is never read (decisions 34 and 38; §29).

- **P19 The virulence axis: a property beside the role.** *(Card T686, board decision 79 with T677 D1 = A and D3 = B; policies 1.36.0, rule version 1, `method` `funsuite-heuristic:virulence-axis`;
  `bgc_annotate/virulence_axis.py`, §32.11.)* Effector and virulence status is a **recorded property of a gene beside its role, never a role**: `GeneAnnotation.virulence` (`VirulenceAnnotation`,
  data dictionary §8.B3) is filled from the gene's `phi_hit`, `virulence_family`, `effector_prediction`, `virulence_prediction` and `starship_cargo_position` rows, **every one in `never_informs_level`**,
  and it changes no `role`, `protein_class`, `reaction_class`, `ec` or `level`. A row makes a claim only when it says so (a `phi_hit` or classifier row by `polarity`; a family row by its class); its level
  is its hint held to the policies' `caps` (a family's read with the gene's secretion class, `virulence_family_table.family_level`; T681's `virulence.secretion_gate`, which P19 reads from the same file).
  **`supported`** needs one positive row at E1-E3 that is **not a classifier** (a PHI-base hit that transfers a virulence phenotype, or a curated `effector_specific` / `virulence_associated` family) **and
  T688's release gate open**: `release_gate.measurements` is empty until T688 records its measurements, so a gene that would be supported is a **`candidate`** that says why
  (`association_withheld`). **`candidate`**: only classifier rows, or non-classifier rows weaker than E3 but not below `candidate_floor` (E4); a non-classifier row below the floor (the E5 of a `context_only`
  family) makes no association and stays in `evidence_ids`. **`tested_negative`**: the only claims are PHI-base tested negatives and nothing positive exists. **`none`**: assessed, nothing. `null`: not
  assessed. **Correlated sources are counted once** (`independent_supports`): two rows tied by `correlated_with`, or by the same PHI-base protein, are one support. **A classifier starts at its cap and
  rises** (T677 D3 = B) only to a measured constant of `classifier_calibration` once it exists (none does): a classifier never gives `supported`, whatever its level. **Secretion gates strength, never
  existence.** The BGC summary carries the Starship cargo position (`starship_cargo`, a position only). Numbers and switches are data (`policies.P19`); `metadata.reconciliation.virulence` records the
  host context, what became of each annotator of the axis (the reasons of the ones that did not run), the release gate, the counts by association and by evidence kind.


## 7. Declared overlaps

Each row is a fact two sources can report; reconciliation counts it once (P14) and records both sources. Independent
predictions of one property (a gene role, a product class) are separate votes, not overlaps.

| Fact (Step 1 source) | Also from | Rule |
|---|---|---|
| Pfam domains, antiSMASH `--fullhmmer` / `--clusterhmmer` | InterProScan 6 Pfam (T268) | T268 is the domain source; `antismash_pfam` is confirmation; same accession + overlapping coordinates = one item (measured by T268 on NC_007199.1's 177 BGC genes: 182 (gene, accession) pairs shared, every one with overlapping coordinates; 6 only in antiSMASH's Pfam 35.0, 33 only in InterProScan's Pfam 38.2) |
| TIGRFAM domains, antiSMASH `--tigrfam` | InterProScan 6 NCBIfam, which holds the former TIGRFAMs (T268) | as above. Measured by T268 on NC_007199.1's 177 BGC genes: the accessions are the same `TIGRnnnnn` identifiers, and each of antiSMASH's 14 (gene, accession) pairs is an NCBIfam match of the same gene at overlapping coordinates; NCBIFAM 20.0 adds 7 (3 `TIGR`, 4 `NF` models) |
| GO terms, antiSMASH `--pfam2go` | InterPro2GO (T268), PANTHER's tree-node GO terms (T343, T344: `interproscan_ingest`'s too, `db_name` `PANTHER`), eggNOG GO (T271) | one GO term on a gene is one item listing every source, whichever annotator or `db_name` gave it (T400, decision 47: InterPro and PANTHER are one annotator's two sources; T344 on the same 177 genes: PANTHER's 223 `go_term` rows on 73 genes share 60 (gene, term) pairs on 42 genes with InterPro2GO's) (T268 on NC_007199.1: 187 (gene, term) pairs shared, 5 only from Pfam2GO, 98 only from InterPro2GO; T271 on the same 177 genes: eggNOG-mapper's 1,196 (gene, term) pairs on 99 genes share 81 with InterPro2GO's 285 (1,115 only from eggNOG, 204 only from InterPro2GO) and 56 with Pfam2GO's 192) |
| MITE labels, antiSMASH genefunctions (identity ≥ 60 %, region genes) | T270's MITE search (all BGC genes, sensitive settings, reaction metadata) | T270 stays the only E1 path; antiSMASH's label is confirmation |
| BGC similarity to MIBiG, antiSMASH `--cb-knownclusters` / `--cc-mibig` (T267) | consolidation's MIBiG search and BiG-SCAPE families (T269); protein-level MIBiG hits (T270) | BGC context only; never a protein function. A `mibig_hit` row (T269) whose `method` is antiSMASH's is the KnownClusterBlast hit T267's `mibig_similarity` rows also hold for the BGC's region (same accession): one item (§13) |
| ClusterBlast general, antiSMASH `--cb-general` | none (cblaster dropped) | BGC context only |
| CASSIS borders, antiSMASH `--cassis` and `cassis.pl` (decision 35) | none in Step 2 | borders are Step 1's; Step 2 harvests only `cassis_motif` |
| TF binding sites, antiSMASH `--tfbs` (bacterial PWMs) | T289 promoter motifs (opt-in) | antiSMASH's TFBS hits are read and not ingested (T370, §11), so they are never fungal TF evidence |
| Resistance, antiSMASH genefunctions Resfams (the 123 bacterial clinical-AMR profiles) | T690's `bacterial_amr_model_hit` row (R1, E5; built): antiSMASH's own call, recorded honestly; FunARTS (T288) is not wrapped and runs the same profiles (§9.1) | P6: neither sets `resistance_immunity`; the `antismash_gene_function` row stays the harvest's record exactly as T267 wrote it and the new row is the labelled reading of it. The new row is in `never_informs_level` (and capped at E5), so it adds no support item to P14 and changes nothing a gene's summary counts (§9.2); since T694 (decision 80) the generic rows are capped at E5 too |
| NRPS/PKS active sites, antiSMASH `--asf` | T277 integrity | T277 does not check what `--asf` checks (no rule is written on an NRPS or PKS domain family but the thioester reductase (R) domain, PF07993, which `--asf` does not check and the user's decision 43 gave a rule, T365; a test keeps it so). Since T534 the finder's residue checks are `integrity_status` rows of `antismash_harvest` (the PKS-type domains; §11 item 7), read by reconciliation beside T277's; the two never write a row for the same domain |
| P450 active-site cysteine, antiSMASH `--asf` (its `p450` check, on the P450s of its regions only) | T277 `p450_heme_thiolate` | one fact, counted once (P14): the same residue; the finder's sentence stays in the `antismash_active_site` row and is not an `integrity_status` row (T534: a second source for PF00067 would override T277's verdict by severity, `not_assessed` outranking `competent`); T277 checks every P450 domain of the InterProScan run. Measured on NC_007199.1 (§16.8): `--asf` says "active site cysteine inconclusive" for AFUA_6G08460, T277 finds its heme cysteine |
| PANTHER family of a P450, InterProScan (T268: the `domain` row of the PANTHER match) | `cyp_clade` (T278) | one fact, counted once (P14): `cyp_clade` repeats the PANTHER match of a P450 candidate (same accession, same location; the subfamily when TreeGrafter assigns one, which it does since T343) so the P450's grouping is read in one place (§22.2) |
| CYP51/CYP61 KEGG ortholog (T271 `kegg_ko`) and characterized CYP51/CYP61 references (T270 `ref_hit`) | `cyp_housekeeping` (T278) | the class row is made from those rows and names each by its evidence id (`supports`): one fact, counted once (P14); the class is evidence for P4 and P6, never a role by itself (§22.4) |
| KEGG ortholog, eggNOG-mapper (T271: `kegg_ko`, the KOs of the seed ortholog's group) | KofamScan (T492: `kegg_ko`, a KOfam profile hit that reaches its KO's own threshold) | one fact, counted once (P14): a KO on a gene is one item listing both sources. KofamScan is the stricter source: a KO only eggNOG names has support when KofamScan assigns it or has a hit near its threshold (card T493, S1). The two agree on 292 of the 1,065 BGC proteins of Af293 for the same KOs, 29 for some and conflict on 15 (§27.7). KofamScan's hits below their thresholds (`kegg_ko_candidate`) are evidence of no fact |
| Gene kind, antiSMASH (rule-based, antiSMASH regions only) | CoreFinder gene role (T269) | independent votes (P10, P13); ML ≤ E4 |
| Product class, consolidation `consensus_class` | CoreFinder product class (T269) | votes recorded; never change the consolidated BGC (BGC-MAC stays in Chemical Classification) |
| CAZy family, eggNOG-mapper's `CAZy` column (T271: the families eggNOG transfers from the seed ortholog's group) | dbCAN (T272) | dbCAN is the CAZy source: eggNOG-mapper's column is turned into no row (it stays in T271's raw table), so the fact is never counted twice. Measured on NC_007199.1's 177 BGC genes (§19.8): eggNOG-mapper names 7 (gene, family) pairs on 5 genes, 5 of them `cazy_family` rows of `dbcan` (GH3, GH16, GH18, GH55, AA9); its 2 others (CBM1 on the AA9 LPMO AFUA_6G09540, CBM14 on the GH18 chitinase AFUA_6G09780) are families DIAMOND alone (CBM1) or no dbCAN method (CBM14; DIAMOND names CBM18) names, and `dbcan` has 7 families eggNOG names none of (GH75, CBM50, GH128, AA7 twice, GH93, GT32) |
| Peptidase family, MEROPS (T273: `peptidase_family`, DIAMOND's best hit to a MEROPS unit) | InterProScan's Pfam, PANTHER, CDD and Gene3D peptidase families (T268); eggNOG-mapper's EC 3.4 numbers and GO terms (T271) | independent assignments in different vocabularies (MEROPS family `M19`, Pfam `PF01244`, EC 3.4.13.19): reconciliation (T279) counts agreement as support for one family-level fact, never two, and maps nothing here. Measured on NC_007199.1's 177 BGC genes (§20.8): the 4 MEROPS families with a full-length hit (S10, M03, M20, M19) each have the Pfam peptidase family of the same MEROPS family on the same gene (PF00450, PF01432, PF01546 + PF07687, PF01244), and 3 of them an eggNOG EC 3.4 number; the fifth, S09 on the alpha/beta-hydrolase AFUA_6G09520, has no peptidase domain in any member (its MEROPS hit covers 7.3 % of the protein and 22.9 % of the unit, so reconciliation counts it at most E4, and, since T477, names no class from it: decision 42, card T340, P16); InterProScan's only other peptidase-named Pfam match, PF01828 "Peptidase A4 family" (MEROPS G01) at E 0.046 on the ankyrin-repeat protein AFUA_6G09800, has no MEROPS hit even at E 10 |
| S8, S9 and S10 catalytic triads | T277 `subtilase_triad` (PF00082), `prolyl_oligopeptidase_triad` (PF00326) and `serine_carboxypeptidase_triad` (PF00450, T334, T388; S10 since T477) | MEROPS gives the family (E3), T277 the catalytic site: a MEROPS family whose domain T277 labels `competent` is E2 (§5), reconciliation's to decide (T279), unless its hit covers less than half of its unit (then E4, never E2: card T340, P16) or its best hit is a non-peptidase homologue (E4, never E2: card T477); T273 checks no residue. No BGC protein of NC_007199.1 has PF00082 or PF00326, so those two never met there; its one S10 gene, AFUA_6G00310, has PF00450 `competent` and is E2 since T477 (on the whole genome's BGC genes, AFUA_5G14610 too, §20.9); on the whole Af293 proteome MEROPS names 5 S08 and 47 S09 proteins (§20.8), one of them the kexin AFUA_4G12970 (KEX2-type, the RiPP maturation peptidase the card names) |
| Transporter class, TCDB (T274: `transporter_tc` / `transporter_substrate`, DIAMOND's best hit to a TCDB protein) | DeepTMHMM2's transmembrane helices (T275, `tm_topology`), eggNOG-mapper's `KEGG_TC` column (T271) and InterProScan's transporter families (T268: Pfam's `PF07690` MFS_1, `PF00083` Sugar_tr, `PF00005` / `PF00664` ABC, ...) | independent facts in different vocabularies: reconciliation (T279) counts agreement as support for one transporter fact, never two, and P7 compares the TC family with the TM count and the ABC domain order. eggNOG-mapper's `KEGG_TC` column is turned into no row (T271): a TC number is TCDB's alone. Measured on NC_007199.1's 177 BGC genes (§21.8): `KEGG_TC` is `-` for all 172 genes eggNOG-mapper annotated; the 13 TCDB family rows on proteins with DeepTMHMM2 helices (6 to 14) each sit on the transporter's own Pfam family or domains (`PF07690` or `PF00083` on the six MFS, `PF00005` + `PF00664` on the ABC-B, `PF13520` on the APC permease, `PF02535` on the ZIP, `PF00230` on the MIP, the P-type ATPase's five domains, `PF04479` RTA1 on the LTE, `PF20684` fungal rhodopsin on the 7DCP), and the other 6 are on proteins with no helix and no transporter domain (two SDR oxidoreductases in `1.A.115` Ayr1, a GRASP in `9.A.48`, a P450 in `2.A.57` through a fusion entry, an FKBP in `8.A.11`, a 4-coumarate-CoA ligase in `4.C.1`): P7's case, card T342, decided (decision 42): P7 checks the family level, so the five in a class that counts as transport (all but the FKBP, TCDB class 8) are P7 conflicts and none of the six is a transporter (§23 item 10). Two proteins with a transporter domain have no row: the best hit misses the family's query coverage (the CDF AFUA_6G00440, 6 helices, `2.A.4` at 38.7 % over 55.3 % of it; the ABC-F ATPase AFUA_6G03580, `PF00005` and no helix, `3.A.1.121` at 27.8 % over 47.8 %) |
| A-domain substrate, antiSMASH NRPS predictions (T267) | Step 3's `predictor_calls` (antiSMASH, Stachelhaus-NN, MASPR, PARAS) | Step 2 records antiSMASH's call as E4 evidence and runs no predictor; Step 3's calls stay Step 3's |

## 8. Tool list

**Command and keys.** `funsuite bgc-annotate` (decision 30) runs the step; the Snakemake rule, config keys
(`tools.bgc_annotate`, `timeouts.bgc_annotate`, `bgc_annotate.<tool>.enabled`) and web stage follow decision 30's names and
T249's table. The step starts after Step 1 and runs in parallel with Step 3 (decision 30). T265 builds the strategy, command,
rule, runner and pre-flight; T266 the web runner and stage (a web job runs `funsuite bgc-annotate` with its default annotators
at the same time as Chemical Structure, each with the job's CPUs, and shows one card, "Annotation runner", filled from the
report). Each annotator is wired on the three paths (CLI, Snakemake adapter +
`ToolAdapterFactory`, web runner), in `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry if it runs in its own env,
`KNOWN_TOOLS`) and in the package `ToolRegistry`; its assets go through `tool_assets.tool_asset_root`; threads default to
`defaults.available_cpus()`; every subprocess goes through `reporting.run_process` / `run_command` with a `TimeLimit`.

**The host context** (T677 D2, decision 79) is an option of the step on every path, not of one annotator: `funsuite bgc-annotate --host-context`,
the Snakemake key `bgc_annotate.host_context`, a web job's JSON string `host_context` and the launcher's list (§32.2).

**Default** (decision 38): run by every Step 2 run, verified at pre-flight.

| Annotator | Card | What it does |
|---|---|---|
| `antismash_harvest` | T267 | harvests every annotation of the single Step 1 antiSMASH run (decision 35); runs no tool |
| `interproscan_ingest` | T268 | runs InterProScan 6 (every installed member, the deep-learning ones included, GO terms and pathways) and then SMIPS on the proteins of the consolidated BGCs, chunk by chunk through the runner's cache (decision 41, T316; it ran no tool and ingested Step 1's genome-wide run until then); its run of the scope is what `localization` and `transcription_factors` read |
| `context_ingest` | T269 | ingests CoreFinder, BiG-SCAPE, the MIBiG hits, FunBGCeX and the starfish captains (decision 36); runs no tool |
| `reference_homology` | T270 | DIAMOND against characterized references: MIBiG 5.0rc1 (pre-release; fungal entries), MITE 1.32, Swiss-Prot Fungi 2026_03 and FunBGCs, one database each, on the BGC proteins; the E1 path (§17; setup tool `refhits`) |
| `eggnog_mapper` | T271 | orthology, KEGG, COG, GO and EC with the latest eggNOG-mapper and eggNOG database (decision 33): eggNOG-mapper 3.0.0-beta6 with the eggNOG 7 data on the BGC proteins (§18; setup tool `eggnog`) |
| `kofamscan` | T492 | KEGG orthologs under KO-specific adaptive thresholds with KofamScan 1.3.0 and the KOfam profile HMMs of release 2026-09-01 (28,000 profiles) on the BGC proteins: a `kegg_ko` row (E3) for each KO whose hit reaches the KO's own score threshold, and a `kegg_ko_candidate` row (E4, informs no level) for every other hit, the support the KO corroboration of T493 reads (decision 58, §27; setup tool `kofamscan`; the KOfam files are KEGG data, §9) |
| `dbcan` | T272 | CAZymes with run_dbcan 5.2.9 and its pinned dbCAN databases (`db_v5-2-9_5-5-2026`) on the BGC proteins: a CAZy family when at least two of its three methods (CAZy DIAMOND, dbCAN HMM, dbCAN-sub HMM) name it, the dbCAN-sub subfamilies of such a family with their substrates, and a candidate (E4) for each family the dbCAN HMM or dbCAN-sub alone names, dbCAN's vote in the CAZy consensus (T399, §19.5; setup tool `dbcan`) |
| `merops` | T273 | peptidase families with DIAMOND against the peptidase and inhibitor units of MEROPS 12.5 (`meropsscan.lib`) on the BGC proteins: one family per protein from its best hit, with its clan, catalytic type, inhibitor flag and second-best target (§20; setup tool `merops`) |
| `tcdb` | T274 | transporter classes with DIAMOND against the TCDB proteins as pinned in the snapshot of 2026-11-04 (TCDB has no numbered release; T665 re-pinned the three generated tables, the FASTA being the same bytes as in 2026-10-21) on the BGC proteins: from each protein's best hit, its TC family (identity >= 0.20, query coverage >= 0.40, target coverage >= 0.40: calibrated by T538; or, at identity >= 0.30, whatever its coverages: T539's waiver), subfamily (identity >= 0.40, both coverages >= 0.70) and system's substrates (identity >= 0.60, both coverages >= 0.80), the class, subclass and family names from TCDB's own tables (§21; setup tool `tcdb`) |
| `localization` | T275 | signal peptide and topology from the InterProScan run (SignalP 6 fast, DeepTMHMM2, Phobius), plus PTS1/PTS2 rules, plus DeepLoc 2.1 (Fast) when the user's licensed copy is installed |
| `transcription_factors` | T276 | TF calls from the PI's domain list |
| `catalytic_integrity` | T277 | catalytic-site and integrity checks on HMM alignments: 12 cited residue rules on `hmmalign` alignments of the Pfam domains of `interproscan_ingest`'s run, one integrity label per domain (§16; setup tool `catalytic_integrity`: the rules' Pfam models from the InterProScan install) |
| `ec_predictor_hitec` | T471 | EC numbers predicted by HIT-EC 2.0.0 (Dumontet et al. 2026), the ML voter of the EC consensus, on the BGC proteins: a complete EC for each level-4 class above the threshold (0.4), else a partial EC from the deepest level above it; `ec_prediction` rows, E4, never informing a level (§26; setup tool `hitec`; `--no-hitec`, `bgc_annotate.hitec.enabled: false` turn it off) |
| `contp` | T540 | ConTP 1.0.0 (Feng et al., *Commun. Biol.* 2026, doi:10.1038/s42003-026-11044-8), a second transporter vote on the BGC proteins: the nearest TC prototype of ConTP's TC head (ESM-2 650M, a small MLP, 1,064 prototypes) and its substrate head; a `transporter_contp` row for a protein within the distance cut-off (0.55) and for a protein it could not assess, E4, never informing a level; one of the votes of P7's transport rule next to a TCDB call and a Pfam transporter family (§30; setup tool `contp`; **default**, `--no-contp`, `bgc_annotate.contp.enabled: false`; the licence is ConTP's research and non-commercial licence, flagged for decision 13) |
| `phibase` | T679 | DIAMOND against the host-track partitions (plant-host, animal-host) of PHI-base 4.19 (setup asset T678, tool `phibase`; `host_context` chooses the partition, `both` and `unknown` search both) on the scope's proteins: one `phi_hit` row per claim of each hit, transferring a virulence phenotype of a mutant, never a function; informs no role, class, EC or level (§32.9) |
| `virulence_families` | T680 | curated effector- and virulence-associated Pfam / InterPro / MEROPS families (`resources/virulence/virulence_families.yaml`, 23 entries, `curation_status: proposed`) read from the `domain` and `peptidase_family` rows of `interproscan_ingest` and `merops` of the same step run: a `virulence_family` row for each family a protein carries, E3 (`effector_specific` E2 when the gene is classically secreted, applied by P19 from the row's `level_if_classically_secreted`) or E5 (`context_only`); plant-track families only under `host_context` plant or both; runs no tool, downloads nothing, informs no level (§32.7) |
| `effector_predict` | T682 | EffectorP 3.0 (Sperschneider & Dodds 2022) with WEKA 3.8.4, run as its own process (`python EffectorP.py`, setup tool `effectorp`, helper env `funsuite-effectorp`) on every protein in scope, default but host-gated: only under `host_context` plant or both; one `effector_prediction` row per protein, E4 at most, with the probabilities EffectorP printed, the authors' stated false-positive rate of the class called, `correlated_with: [sscp_features]` and `training_overlap_unmeasured`; under any other host context it records itself `not_requested` with the reason and writes no row; never a role (§32.12) |
| `funvfpred` | T683 | **Declared, not built yet; T683 builds it.** FunVFPred, default but host-gated (`host_context` animal or both), E5 until locally calibrated: a `virulence_prediction` row; under any other host context it records itself `not_requested` with the reason (§32) |
| `self_resistance` | T692 | the two-allele duplicated-core-gene test (R2 of T689), `bgc_annotate/self_resistance.py`, default, no switch: HMMER 3.4 (pyhmmer, in process) with the profiles and the per-marker score cutoffs of the BUSCO odb12.2 dataset of the sample's lineage (setup asset T691, T701, `funsuite setup --tools busco_lineages`; the dataset is chosen from the NCBI taxonomy among eight, a class, an order or a phylum or the kingdom Fungi as the recorded fallback; §33.9) against the WHOLE proteome of the assembly, read from the consolidated GenBank; a gene of a BGC with at least one further copy of the same conserved single-copy marker outside every BGC is a `self_resistance_candidate` (E3), one with none a `bgc_colocation` (E4); both flag the cluster and set no role, level or class; since T693 a candidate whose protein belongs to a family of the curated target panel (assigned from `interproscan_ingest`'s `domain` rows of the same run) also gains the configurations documented elsewhere for it, without any change of level (§33.8); a Step 0 single sequence is `not_assessable: single_sequence_input` and its pre-flight verifies no BUSCO dataset (§33.7, §33.9) |
| `curated_match` | T600 | the curated-match decision S1 to S4 (`bgc_annotate/curated_match.py`, §31): from the BGC rows of `reference_homology` (the MIBiG 5.0rc1 and FunBGCs entry rows) and `context_ingest` (the KnownClusterBlast hits) and the curated tables of `funsuite setup --tools curated_bgc`, one consolidated record per locus with a label of what the match may claim; runs no tool, searches no protein, derived on every run and never cached; no switch |
| `p450` | T278 | the P450s of `interproscan_ingest`'s run: their PANTHER family (and subfamily, when InterProScan's TreeGrafter assigns one: since T343 setup installs upstream's fixed script), project groups by MMseqs2 at 40 % and 55 % identity with stable ids, the CYP51/CYP61 housekeeping classes and the secondary-metabolism side of the split from the rows of `reference_homology` and `eggnog_mapper`, P450-reductase fusions (§22; setup tool `mmseqs2`) |
| `annotation_reconcile` | T279 | §6, §23: one role, level and summary per gene and per BGC, from the rows of the annotators that finished; it runs last in every run, is never listed in `--annotators` / `tools.bgc_annotate`, runs no tool and records its own tool run |

**Licensed tools** (decisions 39, 40, 77 and 78): SignalP 6 (fast), DeepLoc 2.1 and Phobius 1.01 are the user's choice at `funsuite setup`
(T668: setup asks which to use, or `--licensed signalp6,deeploc2,phobius|all|none`, and requires the files of each one chosen) and are installed
only from the user's own copies (`funsuite setup --tools signalp6,deeploc2 --licensed-package signalp6=<dir> --licensed-package deeploc2=<dir>`, T293).
They run only when chosen: a chosen tool is verified by the pre-flight and must work (`annotator_tools`; a chosen tool whose copy is missing or
broken stops the run, naming `funsuite setup`); one the user did not choose is "not chosen at setup" in the pre-flight and in the tool run of
the annotator (`not_requested`, never "not installed"), and `localization` records no row from it. An installation made before T668 has no recorded
choice: an installed copy counts as chosen until the user answers at the next `funsuite setup`. SignalP 6 runs inside the InterProScan run (its `signalp_euk` member, T255); DeepLoc 2.1 runs standalone in
its own environment `funsuite-deeploc2`: `localization` runs it on the BGC genes in Step 2 (T275, §14; `funsuite deeploc2`
runs it alone). DeepTMHMM2 replaces DeepTMHMM
1.0: InterProScan 6.0.3.0 runs it from its own image `interpro/deeptmhmm2:0.1.0-ffccb76` (weights inside), so it needs no
licensed archive and is in the default set (decision 40).

The contract (T263), the gold set (T264), exports and the reader (T280), the web tab (T281) and the benchmark (T282) are part
of the step, not annotators.

**Opt-in** (decision 38, following decision 15): off by default on all three paths, switched on by an explicit CLI flag, a
`bgc_annotate.<tool>.enabled: true` key and a launcher checkbox; a report states "not requested" for a tool left off; the
pre-flight checks a tool only when it is enabled. Each is opened only on the user's go. A built opt-in annotator is named in
backticks (the vocabulary's `default: false`, decision 42 for T339): `funsuite bgc-annotate --<id>`,
`bgc_annotate.<id>.enabled: true` and a web job's JSON boolean `<id>` add it to the annotators (an explicit `--annotators` /
`tools.bgc_annotate` list may also name it), and a run that leaves it off records it `not_requested`, "opt-in, not asked for".

| Annotator | Card |
|---|---|
| `cupp`: CUPP 4.0.0 with its 2023.1 library (the CUPP 2023 release, Zenodo record 23248714, CC BY 4.0) on the BGC proteins, the CUPP group, CAZy family, subfamily and EC numbers of each annotation it marks significant (§24; setup tool `cupp`; the launcher's box, T394) | T339 |
| fungal SM family HMM library (Pyr4, Fsa2, LepI, MBL thioesterases, dirigent hydrolases, ICS and KEP rules) | T283 |
| core-enzyme sub-annotation Step 3 does not provide (NR-PKS product-template groups, terpene synthase class) | T284 |
| ConTP transporter TC and substrate prediction | T285 |
| CLEAN and DeepECtransformer EC predictions (further members of the ML family of the EC consensus; HIT-EC, the first, is built as the default annotator ec_predictor_hitec, T471, §26) | T286 |
| Foldseek (ProstT5) and ESMFold structural neighbours, P450 structural recall | T287 |
| FunARTS self-resistance targets: **closed as superseded by T689 (decision 79)**; FunARTS is not wrapped, its useful criterion is built natively as the default annotator in the table above (T691, T692, §9.1) | T288 |
| promoter motifs with MEME 4.11.2 and JASPAR 2026 fungi | T289 |
| FunOrder co-evolution | T290 |
| RiPP precursor ORF rescue (a Step 1 option whose genes Step 2 then annotates, P11) | T291 |

## 9. Fungal applicability and licences

"Applicability" says how a tool's output is used on fungal genes: **primary** (made for or valid on fungi, informs a role at its
level), **secondary** (valid but supporting only), **capped** (bacterial-trained or bacterial-only; ≤ E4 or E5 under P15), or
**reference** (a database searched for characterized labels). Licences marked "verified" were read on 2026-10-19 from the
upstream repository's declared licence (GitHub API); every other licence is *unverified* and checked by the card named, which
also adds the tool to `docs/third_party_licenses.md` and `NOTICE`. Tools already integrated in Step 1 keep the licences that
`docs/third_party_licenses.md` records.

| Tool / data | Card | Applicability on fungi | Licence |
|---|---|---|---|
| antiSMASH 8.0.4 (`--taxon fungi`) | T267 | rule detections, Pfam/TIGRFAM, GO, CASSIS motifs: primary/secondary; NRPS/PKS specificity, KR stereochemistry, T2PKS, RRE, smCOG: capped (E4); Resfams (the `resistance` gene function): capped (E4) as the generic `antismash_gene_function` row and, since T690, also a `bacterial_amr_model_hit` row at E5 that informs nothing (§9.2); TTA codons: capped (E5, never a role); TFBS (all 50 PWMs bacterial): read and not ingested (T370). Since T379 (decision 43) the default profile `full` runs neither `--tfbs` nor `--rre` nor `--cb-subclusters`, whose models or data are bacterial only (`docs/bgc_mining.md`), so their output is read only from an antiSMASH run made before. Measured by T267 on two 13-toggle runs of A. fumigatus Af293 (chromosomes 5 and 6): the RiPP modules (lanthi-, lasso-, sacti-, thiopeptides), RRE, T2PKS, TTA (antiSMASH skips it below a GC content of 0.65; Af293 is 0.49) and the halogenase, MITE and extra-profile gene functions emit nothing; every other module does (§11) | AGPL-3.0 (verified) |
| InterProScan 6 and its members | T268, T275 | taxon-agnostic models: primary; SignalP 6 in its eukaryotic mode, DeepTMHMM2, Phobius: secondary (localization: E3 hints, never a role, §5). T255 pins and installs 6.0.3.0, released upstream on 2026-10-15 (decision 39), with upstream's fixed `bin/treegrafter.py` in place of the release's since T343 (decision 42, §12.6); T268 ingests its run (§12) | InterProScan Apache-2.0 (verified), the fixed `bin/treegrafter.py` of commit `3c7942b` too (the same repository's `LICENSE`, downloaded at setup, never shipped: `docs/third_party_licenses.md` §3.4.1); member licences per decision 32. SignalP 6.0: DTU Health Tech academic licence (verified: the licence file of the user's package, read 2026-10-19), installed only from the user's own copy (decision 40, T293) and never redistributed; DeepTMHMM2: "The downloadable version is free for academic use. Please inquire for commercial licensing." (README of `fteufel/DeepTMHMM2`; no LICENSE file, GitHub API `license: null`; its pyproject classifier says MIT; verified 2026-10-19), run from InterProScan's own image; Phobius run only when installed (decision 39). All three are flagged for the AGPL review (decision 13). TMbed (Apache-2.0, GitHub API `spdx_id`, read 2026-10-20) is not run (decision 41, card T329, §14.8) |
| DeepLoc 2.1 (Fast model, ESM-1b) | T275 (install T293) | secondary: a eukaryotic localization predictor, localization evidence only (a hint, never a role, §5); its Fast model reads at most 1022 residues (the first and last 511 of a longer protein). Fungal cells have no plastid: a "Plastid" call and the chloroplast and thylakoid transit-peptide signals are kept as DeepLoc wrote them, marked not applicable on fungi and hinted E5 (§14) | DTU Health Tech academic licence (verified: the licence file of the user's package, read 2026-10-19): use and copies for internal research at one site, no redistribution, no modification; installed only from the user's own copy (decision 40) and never redistributed; flagged for the AGPL review (decision 13). The ESM-1b weights it reads come from fair-esm (`facebookresearch/esm`, MIT), downloaded at setup |
| SMIPS anchors | T268 | primary (made for fungal NRPS/PKS anchors) | as `docs/third_party_licenses.md` records |
| CoreFinder, BiG-SCAPE, FunBGCeX, starfish (`find` + `classify`), and the core genes f-BGM, icsbgc and FunBGCeX name | T269, T327 | CoreFinder: ML, capped at E4 (P3); BiG-SCAPE families, FunBGCeX similar BGC: BGC context; starfish: the captain gene only (decision 36); f-BGM's core enzymes: its core-enzyme model, ML, E4; icsbgc's PF05141 anchors: a profile HMM, E3; FunBGCeX's core calls: its own fungal core-enzyme profiles and domain rules, E3, a `RiPP PP` precursor (a signal-peptide model and a repeat search) E4 (§13) | as `docs/third_party_licenses.md` records |
| DIAMOND | T270 | primary (search engine; the latest release is v2.2.8, 2026-09-20; the repository already runs DIAMOND in `mibig_blast.yaml`; the pre-flight of `refhits`, `merops`, `tcdb` and `tf_known_regulators` requires the runtime's version to equal the one that built their databases, T487, §17 item 2; the exact env pin `diamond==2.2.8` is owed to T450. eggNOG-mapper's own DIAMOND is 2.1.24, the one exception to the newest-release rule: §18 item 2) | GPL-3.0 (verified) |
| MIBiG, MITE, Swiss-Prot Fungi, FunBGCs | T270 | reference (`taxon_is_fungal` on every row; leakage-free: gold-set accessions and their ≥ 95 % identity neighbours are excluded from the benchmark databases, §17.3) | Swiss-Prot: CC BY 4.0 (verified: the `LICENSE` of the UniProt FTP site); MIBiG: CC BY 4.0 (verified by T264 on 2026-10-20: the metadata of Zenodo record 14835872, MIBiG 4.0.1, and the MIBiG site footer); MITE: CC0 1.0 (verified by T270 on 2026-10-20: Zenodo record 23469341's metadata, the `LICENSE` and README of `mite-standard/mite_data`); FunBGCs: MIT (verified by T270 on 2026-10-20: the `LICENSE` of `ydmatsd/funbgcex`, whose `funbgcex/data/proteins.csv` is the table used, and of the data repository `ydmatsd/funbgcex-data`; the FunBGCs site and its Zenodo deposit state no licence of their own; card T336 asks the user to confirm) |
| eggNOG-mapper v3 with eggNOG 7 | T271 | primary (eukaryotic orthology; `--tax_scope auto` caps a fungal seed's transfer at Eukaryota, curated-only donors); the pinned tag is `v3.0.0-beta6` (2026-08-13, the newest on 2026-10-20), a beta by name; v2.1.15 is the newest 2.x tag (decision 33's risks apply, §18) | eggNOG-mapper AGPL-3.0 (verified: `LICENSE.txt` of the tag and the GitHub API; its `setup.cfg` says GPLv3 and a string of its `common.py` GPL v2, §18.8); eggNOG 7 data: **no licence stated** anywhere upstream (checked by T271 on 2026-10-20: eggnogdb.org, the data server, the eggNOG 7 paper's data-availability statement; the eggNOG 5 data were CC BY-NC 4.0), downloaded at setup, never redistributed, flagged for the AGPL review (decision 13) |
| CUPP 4.0.0 (the CUPP 2023 release) and its 2023.1 library | T339 | secondary, like dbCAN's: taxon-agnostic CAZy peptide patterns (E3, §5); opt-in. The newest of the two offline releases of 2026-10-08 (§24.1): the authors' prebuilt `cupp` (x86_64 macOS and Linux) with the 2023.1 library | CC BY 4.0 (verified by T339 on 2026-10-21: the metadata of Zenodo records 23248714 and 23248690); the archive's `LICENSE-MIT` (DTU, 2021), `LICENSE-APACHE` and `LICENSE-MPL` apply "through its dependencies" (its readme). Downloaded at setup, never redistributed; attribution in `NOTICE` |
| KofamScan 1.3.0 and the KOfam profile HMMs and KO list | T492 | primary for the KEGG orthologs of enzymes with a KOfam profile (27,930 profiles, taxon-agnostic; the thresholds are KOfam's own, derived per profile from its F-measure): `kegg_ko` E3, a hit below its threshold E4 and informing nothing (§27) | KofamScan **MIT** (verified by T492 on 2026-10-28: `LICENSE.txt` of tag `v1.3.0`, GitHub API `mit`). The KOfam files: **KEGG data, copyrighted by Kanehisa Laboratories** (verified: the KOfam `README` of 2026-10-16 and https://www.kegg.jp/kegg/legal.html of 2024-10-01): academic users may use them freely, commercial users must obtain KEGG's authorization; the public GenomeNet directory asks for no registration. Downloaded at setup with the notice printed, never redistributed (the fixture holds no KEGG data), flagged for decision 13's review; the user decided (decision 61, card T500, option A) that it stays a default download with the notice, §27.6 |
| run_dbcan and its databases | T272 | secondary: taxon-agnostic CAZy models (E3, §5); AA1/AA3/AA4/AA7 overlap SM oxidoreductases (P8, the `sm_overlap` qualifier). The newest release is v5.2.9 (2026-05-27), with its pinned database release `db_v5-2-9_5-5-2026` (dbCAN HMMdb V14, dbCAN-sub 2025, the CAZy DIAMOND database of 4,098,879 sequences, §19) | run_dbcan GPL-3.0 (verified: `LICENSE` of the tag, GitHub API `gpl-3.0`, its `pyproject.toml` classifier; its Docker image's `about.license` label says MIT, a label, not the licence). The dbCAN databases: **no licence stated** (verified by T272 on 2026-10-21: the dbCAN site's footer "Copyright 2012-now © YIN LAB, UNL. All rights reserved.", the dbCAN3 paper's data availability "All the data are free available online at https://bcb.unl.edu/dbCAN2/", the S3 release, the repository); they are built from CAZy, which states no licence either (cazy.org: "© Copyright 1998-2026" AFMB, CNRS, Aix-Marseille Université, INRAE, and a citation request on its "Citing CAZy" page). Nothing forbids downloading and using them, which run_dbcan's own `database` command exists to do; nothing grants redistribution: downloaded at setup by upstream's command, never redistributed, flagged for decision 13's review; card T338 asks the user to confirm (§19.7) |
| MEROPS 12.5 (`meropsscan.lib`, `family.sql`) | T273 | secondary (all organisms: the units of the family type examples and holotypes); a family without a verified site is E3, with T277 integrity `competent` E2 (§5); active sites belong to T277 (§20) | GNU Library General Public License, no version stated (verified by T273 on 2026-10-21: the MEROPS *Availability* page, linked as its "Terms of use": "The MEROPS database is is [sic] provided under the terms of the GNU Library General Public License and the complete content of the database is referred to as the 'Library'"; EMBL-EBI's terms of use add no restriction and expect attribution; the files carry no header of their own). It permits downloading, using and redistributing the data under its terms: downloaded at setup, the test fixture holds 37 units and 13 family statements with the notice (§20.7), flagged for decision 13's review |
| TCDB (as served on 2026-11-04 (T665): the FASTA of every protein, the family, substrate and TC-System tables) | T274 | secondary: family and subfamily E3 (with T277 integrity `competent`, E2: reconciliation's); substrate transfer E4 (family identity ≥ 0.20, query coverage ≥ 0.40 and target coverage ≥ 0.40, calibrated by T538 on held-out fungal proteins, §21 item 11; subfamily identity ≥ 0.40 and both coverages ≥ 0.70; substrate identity ≥ 0.60 and both coverages ≥ 0.80: the pack's, T282's to calibrate). TCDB holds transport systems of every kingdom and, in classes 4, 8 and 9 and a few families of class 1, enzymes and accessory proteins it counts as transport-related (§21.8) | the one licence tcdb.org states, in the footer of every page: "The text of this website is available for modification and reuse under the terms of the Creative Commons Attribution-Sharealike 3.0 Unported License and the GNU Free Documentation License" (verified by T274 on 2026-10-21: the home, download, FAQ, About and help pages); the downloads carry no header of their own, and the TCDB 2021 update (Nucleic Acids Res. 49:D461, CC BY 4.0) calls TCDB "a freely accessible reference resource". Nothing forbids downloading and using the files, and read as the site's terms CC BY-SA 3.0 lets them be reused with attribution under the same licence: downloaded at setup, the test fixture holds 91 records and 149 table and page lines with the attribution (§21.7), flagged for decision 13's review |
| PTS1 / PTS2 rules | T275 | `funsuite-heuristic:pts1` / `pts2`, E4. PTS1 = C-terminal `[SAC][KRH][LM]$`; PTS2 = `[RK][LVI].{5}[HQ][LAF]` wholly within the first 30 residues. **Read by T275 (2026-10-20), the patterns are not letter for letter the papers'**: Gould et al. 1989 (J. Cell Biol. 108:1657–1664, PMID 2654139, doi:10.1083/jcb.108.5.1657; the scanned paper, PMC2115556) state the PTS1 consensus Ser/Ala/Cys, Lys/His/Arg, **Leu** (Met was not tested; Ile, Val, Ser, Glu, Lys and Phe at the last position abolished import), so Met is the rule's extension, whose source T275 did not find; Swinkels et al. 1991 (EMBO J. 10:3255–3262, PMID 1680677, doi:10.1002/j.1460-2075.1991.tb04889.x) found the amino-terminal signal of rat thiolase (its full text was not reachable here, only its abstract), the canonical PTS2 consensus (R/K)(L/V/I)X5(H/Q)(L/A) is Glover et al. 1994 (J. Biol. Chem. 269:7558–7563) as Kunze et al. 2011 (J. Biol. Chem. 286:45048–45062, PMID 22057399) cite it, Phe at the last position comes from Petriv et al. 2004's wider consensus (J. Mol. Biol. 341:119–134, PMID 15312767), and the motif `[RK]-[LVI]-x5-[HQ][LAF]` itself is the genome screen of Kechasov et al. 2020 (Front. Cell Dev. Biol. 8:593922, PMID 33330478). Every row says whether its motif is also the classical consensus (`classical_consensus`); card T330 asks whether to keep the two extensions | FunSuite (AGPL-3.0) |
| PI's TF domain list (Shelest 2017, Front. Genet. 8:53, PMID 28523015, 79 InterPro entries and IPR012340, the PI's own addition; MycoCosm, 109 Pfam families; 189 accessions: 86 `dbd`, 55 `coregulator`, 48 `conditional`) | T276 | primary for `dbd` (E3); `coregulator` / `conditional` capped (E4, P12); a `bacterial_type` DBD hit inside a BGC is flagged for HGT or contamination review (§15) | project data from the PI (the workbook, kept in `resources/tf/`); Shelest 2017 is CC BY (verified by T276: Europe PMC's licence of PMC5415576 and the article's statement; 79 of the 80 InterPro entries are its Table 1, IPR012340 is not: it is the PI's own addition, kept with source `PI` by decision 42, `docs/tf_list_validation.md`); the MycoCosm names are Pfam's own descriptions (Pfam CC0); the MycoCosm page itself was not reached (login) |
| Known regulators (UniProtKB/Swiss-Prot entries of the pack's 13 seed names, pinned by entry version and sequence key) | T276 | sequence similarity (DIAMOND): `tf_known_ortholog` E3, never E2 (P12) | UniProtKB CC BY 4.0 (verified: the `LICENSE` of the UniProt FTP site); only accessions, versions and sequence keys are committed, `funsuite setup --tools tf_known_regulators` downloads the sequences |
| catalytic-site rules | T277 | `funsuite-heuristic:catalytic-site-check` / `enzyme-integrity` on HMMER `hmmalign` alignments (pyhmmer) to Pfam 38.2 models; every residue cited per rule (M-CSA, UniProtKB features with their evidence, papers by PubMed id; §16.1). Why it exists, read by T277 (2026-10-20): the EnzymARC benchmark (Sartori, Guimarães and de Almeida Machado, bioRxiv 2026, doi:10.64898/2026.08.21.746242, its abstract via Europe PMC PPR1303247) built decoys by "structure-guided, systematic disruption of active sites" and found that "Both DIAMOND and CLEAN exhibited false positive rates exceeding 90% for low-perturbation decoys, confidently assigning the original EC numbers despite the destruction of the catalytic machinery" | the rules: FunSuite (AGPL-3.0); the models: Pfam CC0 1.0 (copied from the InterProScan install at setup); the references: UniProtKB CC BY 4.0 (identity in the rules, sequences only in the tests' fixture, `NOTICE`); M-CSA cited by entry id (its About page states no licence; only ids and residue names are copied) |
| P450 grouping (PANTHER families, and subfamilies when assigned, of the InterProScan run; MMseqs2 project groups; housekeeping CYP51/ERG11, CYP61/ERG5; P450–reductase fusion) | T278 | clades are groupings, not functions (P1); no CYP names, no reaction claims. **InterProScan 6.0.3.0's own `bin/treegrafter.py` assigns no PANTHER subfamily** (card T326: it pads each query to the summed length of the family's whole reference alignment, so EPA-ng refuses every query); upstream's fix (pull request #360) is in no release, so since card T343 (decision 42) `funsuite setup` puts the fixed file in its place and the pre-flight refuses any other (`docs/bgc_mining.md` §2.1.2, §12.6): the run gives PANTHER subfamilies where TreeGrafter places a match (measured, card T344: all six P450s of NC_007199.1, 142 of the 149 PANTHER matches of its BGC proteins, §22.11), and every run says what it gave (§12.5, §22.2). Project groups group one sample's P450s and inform no role (E5, §22.3). The housekeeping classes come from KEGG orthologs found by name and characterized Swiss-Prot references at P1's P450 identity; a CYP51 copy a cluster carries as its self-resistance target is told apart only by being closer to such a reference (§22.4) | PANTHER as decision 32 records. MMseqs2 18-8cc5c: MIT (verified: `LICENSE.md` of the tag and the GitHub API, read 2026-10-21), installed by `funsuite setup --tools mmseqs2` from bioconda, never redistributed. `resources/p450/housekeeping.yaml`: UniProtKB accessions and versions only (CC BY 4.0), PubMed ids, and KEGG's ortholog ids and definitions as its REST API answered (Kanehisa Laboratories; whether KEGG's terms allow committing them is the question T279 carries for its KO list, P4) |
| ExPASy ENZYME (`enzyme.dat`, `enzclass.txt`, the release of 02-Sep-2026) | T489 | reference for the EC nomenclature, not a search: it checks the EC numbers the other annotators state (§25) and gives the IUBMB accepted name of an EC; supporting only (an EC never raises a level, §5 rule 3) | CC BY 4.0 (`enzyme.get`, the header of `enzyme.dat` and the Expasy resource page, read 2026-10-28 and 2026-11-04); downloaded at setup; attribution in `NOTICE` (the maintainers also prepare the two unmodified files for a Zenodo record, T495, T673) |
| HIT-EC 2.0.0 (tag `v2.0.0`, commit `c4779b6cbd88`; the release asset `model.ckpt`) | T471 | secondary: a sequence-only EC predictor trained on UniProt, PDB and KEGG sequences, so its accuracy on a genome those hold is in-sample; E4, ML (P3), a vote in the EC consensus and nothing else (§26). Independent benchmarks find it less reliable than its paper does (EC-Bench, Davoudi et al. 2026, doi:10.1093/bioadv/vbag004; EnzymARC, Sartori et al. 2026, doi:10.64898/2026.08.21.746242) | code MIT (verified by T471 on 2026-10-28: the `LICENSE` of the tag, "Copyright (c) 2025 DataX Lab@University of Nevada, Las Vegas", the GitHub API and the repository's README; the paper's code-availability statement says MIT). The weights are the `model.ckpt` release asset of the same repository, which states no licence of its own; they are downloaded at setup, never redistributed |
| opt-in tools T283–T291 | each card | measured by each card before it is wired | *unverified*, each card |

### 9.1 FunARTS: the runtime verdict and the six measurements behind it (T689, decision 79)

**FunARTS is not wrapped; T288 is closed as superseded; the criteria worth keeping are built natively (T691, T692).** The user decided D2 = A of
T689 on 2026-11-04. T288 ("self-resistance targets with FunARTS") was written on 2026-10-19 on the assumption that FunARTS would be wrapped and that
its support could feed P6; the review of the pack of 2026-11-04 (`docs/remediation/claude_science_pack_2026-11-04/evidence/resistance_review.md`
§4, §6, §9) measured what FunARTS ships. The evidence travels with the code:

1. **Its known-resistance criterion is bacterial Resfams.** `knownresistance.hmm`, extracted from the distributed FunARTS reference bundle, holds 137
   profiles, of which the **123 Resfams core clinical-AMR profiles are an exact subset**, plus 14 additions. Six of the additions (DNA gyrase B,
   topoisomerase IV, bacterial RNA polymerase, Qnr pentapeptide repeats, `rpoB`, `dnaN`) describe proteins that do not exist in a fungus. The set has
   no CYP51/ERG11, no FKS1, no SDH, no β-tubulin and no fungal PDR/CDR.
2. **Run on fungal proteins at its own threshold it finds almost nothing, and what it finds is wrong.** *Rickiella edulis* proteome (11,077
   proteins): 7 flagged (0.06 %), `ABC_efflux` and `msbA` only. MIBiG 5.0rc1 Ascomycota BGC proteins (427 clusters, 3,949 proteins): 13 flagged
   (0.33 %), 10 ABC transporters and 3 metallo-β-lactamase-fold **biosynthetic** enzymes (AFUA_4G00220 in the *A. fumigatus* endocrocin cluster,
   FVEG_12526 in the *F. verticillioides* fusaric acid cluster). 138 curated Starship elements (3,352 proteins): 1 flagged (0.03 %).
3. **FunSuite already carries this signal, unlabelled.** antiSMASH 8 runs the same 123 profiles (`hmmscan --cut_ga`), maps every hit to
   `GeneFunction.RESISTANCE` and applies no taxon gate; the Resfams database is on disk in antiSMASH's database directory (20.1 MB, 123 profiles). T690
   (built, §9.2) records it honestly, as `bacterial_amr_model_hit` at E5 (R1).
4. **There is no fungal benchmark.** MIBiG 4.0 and 5.0rc1 each carry 43 `Resistance/immunity` gene annotations across 25 active BGCs (21 with
   experimental evidence); **every one of the 25 producers is bacterial**, with zero overlap with the 427 Ascomycota entries. The only fungal
   evaluation data are FunARTS's 13 positive controls (strict recall of the duplication-plus-proximity signal 2/13) and FRIGG's 72 families. No tool in
   the lineage reports a precision figure or uses a negative set.
5. **As a runtime it fails the project's asset rules.** GPL-3.0; one release (v1.0.0, 13 Nov 2023); last commit Feb 2024; no PyPI or Bioconda package;
   a **6,572 MB linux/amd64-only** image (Rosetta on a Mac); **antiSMASH 6.1.1 pinned** against FunSuite's antiSMASH 8; a **397,579,876-byte**
   reference bundle at an unversioned URL with no published checksum (the review hashed it, sha256 `158c3e6d…83e47b`, stable since 2023-11-10); no
   phylogeny module (ARTS-DB 2.0 records `N/A` for fungal HGT); its core set is BUSCO `ascomycota_odb10` (1,706 markers), which is why four of its own
   thirteen controls missed.
6. **Every criterion it applies can be reproduced from assets FunSuite has or can pin cleanly.** BGC proximity is an interval operation on data in hand;
   the known-resistance models are antiSMASH's own Resfams copy; core-gene duplication is HMMER 3.4 plus a BUSCO lineage dataset and arithmetic,
   labelled a FunSuite heuristic and not a reimplementation of a wrapped tool's algorithm. Class-level odb12.2 sets hold 3,424-4,064 markers against
   FunARTS's 1,706 and are pinnable by the MD5s of the BUSCO `file_versions.tsv`.

The consequences are P6 (§6.2), the R1 / R2 / R3 separation (§33.1) and the decided exclusions of §33.6 (no HGT / phylogenetic-incongruence
criterion, no domain-of-unknown-function mode).

### 9.2 antiSMASH's Resfams call on a fungus: a bacterial AMR model hit at E5 (T690, R1 of T689, decision 79)

antiSMASH 8.0.4 runs `hmmscan --cut_ga` of every CDS against `resfam/Resfams.hmm` and maps EVERY CDS with a hit to the gene function `resistance`
(`antismash/detection/genefunctions/tools/resistance.py`; `tools/core.py` `scan_profiles_for_functions` keeps the best hit of each CDS; no score
tuning, no per-profile policy, no taxon gate; read in the `funsuite-antismash` env on 2026-11-04). The database is the Resfams core set of the Dantas Lab
(Gibson, Forsberg and Dantas, ISME J. 2014, doi:10.1038/ismej.2014.106): 123 profiles of bacterial clinical antibiotic resistance, 20.1 MB plus the
pressed indices, installed with antiSMASH's databases and not redistributed by FunSuite (its licence could not be read from a primary source,
`resistance_review.md` §11). Since T690 `antismash_harvest` records the hit twice, and only the second row says what it is:

| | `antismash_gene_function` (T267, unchanged) | `bacterial_amr_model_hit` (T690) |
|---|---|---|
| level hint | E4 (P15's cap for `resist` was E4; since T694, decision 80, it counts at **E5** and informs no level, like its companion) | **E5**, in `never_informs_level` and capped at E5: informs no level |
| role, class, EC | none (no class of the class map names the type) | none (named by no class; `resistance_immunity` stays P6's: a confirmed E1 reference only) |
| `feature_id` / `feature_label` | the profile NAME / empty (antiSMASH's `description` is empty for this tool) | the profile NAME / **`matches bacterial AMR profile <name>`**, never "resistance gene" (a test pins the string) |
| qualifiers | `function: resistance`, `genefunctions_tool: resist` | `model_set: "Resfams (bacterial clinical AMR)"`, `profile`, `profile_accession`, `profile_description`, `threshold_mode: "hmmscan --cut_ga"`, `gathering_threshold`, `profile_metadata`, `antismash_function: "resistance"` (upstream's own label, kept as a qualifier), `genefunctions_tool: resist` |
| numbers | bitscore, E-value, span of the best hit on the protein | the same, copied from the same hit |

**What the JSON holds, and what the harvest reads elsewhere.** The antiSMASH JSON keeps, for a hit, `reference_id` (the best profile's NAME), `bitscore`,
`evalue`, `query_start` and `query_end` (`HMMHit.to_json`) and `function_mapping[<cds>]: "resistance"`; the CDS carries the line `resistance (resist) <profile>` in its
`gene_functions`. It holds neither the profile's accession, nor its description, nor its GA (gathering) cut-offs, nor the threshold mode. `--cut_ga` is
the constant of `resistance.py` (`THRESHOLD_MODE`, recorded as such); the accession (`RF0007` for `ABC_efflux`), the description (with its ARO
accession) and the GA cut-offs are fields of the profile in the installed `Resfams.hmm`, which the harvest reads through pyhmmer (HMMER's own reader)
from `<antiSMASH databases>/resfam/Resfams.hmm` (`mining.antismash_database_dir()`; `bgc_annotate/antismash_resfams.py`). The file is optional for the
row: without it (a tree moved to a host that has no antiSMASH databases, or a file pyhmmer cannot read) the row is still written with the JSON's name,
`profile_accession`, `profile_description` and `gathering_threshold` null and `profile_metadata: "file_not_read"`, the run's summary says why and the run
carries one warning; a readable file with no profile of that name gives `profile_not_in_file`. Nothing is downloaded, copied or vendored.

**Measured yield on fungal proteins, the reason for E5** (`docs/remediation/claude_science_pack_2026-11-04/evidence/resfams_on_fungal_proteins.tsv`,
`resistance_review.md` §4.4 and §6.1; the exact model file and threshold antiSMASH uses):

| Protein set | Proteins | Flagged | % | Profiles that fired |
|---|---|---|---|---|
| *Rickiella edulis* NMJ514 proteome (Pezizomycotina) | 11,077 | 7 | 0.063 | `ABC_efflux` (7), `msbA` (6) |
| MIBiG 5.0rc1 Ascomycota BGC proteins (427 clusters) | 3,949 | 13 | 0.329 | `ABC_efflux` (10), `msbA` (7), `ClassB` (3), `SubclassB1` (1) |
| 138 curated Starship elements, Step 0 CDS | 3,352 | 1 | 0.030 | `ABC_efflux` (1), `msbA` (1) |
| *A. fumigatus* Af293, the whole-genome antiSMASH 8.0.4 JSON (T690's check; both hits are genes of consolidated BGCs) | 9,823 CDS | 2 | 0.020 | `ABC_efflux` (AFUA_6G03470, an ABC transporter), `ClassB` (AFUA_4G00220, the metallo-β-lactamase-fold enzyme of the endocrocin cluster) |

Everything that fires on a fungus is an ABC transporter or a metallo-β-lactamase-fold biosynthetic enzyme (AFUA_4G00220, FVEG_12526 of the fusaric acid
cluster); not one β-lactamase, aminoglycoside-modifying enzyme, *van*, *erm* or *tet* profile. A BGC-resident efflux pump is both the commonest real fungal
self-protection mechanism and the commonest meaningless hit, and the model cannot tell them apart. So the row is an annotation of the MODEL, not of the protein:
the protein resembles a profile built from characterised bacterial resistance proteins, nothing more. It is E5 (the weakest level), it never raises another
row's level, it sets no role (a BGC-resident ABC transporter keeps `transport`, from its TCDB, transmembrane and Pfam evidence), and the wording never says the
gene confers resistance. The run's summary (`metadata.annotator_summaries.antismash_harvest.resistance_models`) says the model set, the threshold mode, the
installed `Resfams.hmm` (profiles, size, sha256; never its path) and the profiles that fired.

**No double counting.** The generic row is untouched: it is antiSMASH's gene-function projection as T267 recorded it, E4 by P15's cap, and it informs
the level of its gene exactly as before (changing that is a change of P15, a decision of its own, and this card's acceptance is that no role and no level
moves). The new row is in `never_informs_level`, so it is never a support item of P14 and never a deciding row. The third place the word appears is the `antismash_gene_kind` row (E4): antiSMASH's `gene_kind` of a gene whose only function is `resistance` is `resistance` (`GeneFunctionAnnotations.get_classification`: the smCOG function wins, else the functions all tools agree on), and that row is antiSMASH's own classification, kept as written; neither Af293 gene has it (their smCOG decides: `biosynthetic-additional` for AFUA_4G00220, `transport` for AFUA_6G03470). Measured on Af293: 1,066 genes, 61 BGCs, 0
genes and 0 BGC summaries differ in any field between the base and the branch (§11 item 8).

## 10. Benchmark data (T264)

The gold set and the tiny protein set are test fixtures in `tests/fixtures/annotation/`, whose README holds the sources,
the pins, the rules, the counts and the licences. `make_gold_set.py` there writes them from pinned, checksummed files;
nothing in the pipeline reads them or downloads anything for them.

1. **Sources.** MIBiG 4.0, the newest release (2024-11-15; Zenodo 10.5281/zenodo.14835872, MIBiG 4.0.1, CC BY 4.0):
   the JSON entries, the lineage of each GenBank record and the protein FASTA, each pinned by sha256. UniProtKB/Swiss-Prot
   (CC BY 4.0): entries pinned by accession and entry version and read from UniSave, each with the query that chose it.
2. **Gold labels** (`gold/gold_expected.tsv`). A gene is labelled when MIBiG records a function for it, and its expected
   role is the one §4.3 maps the category to (read from `annotation_vocab.yaml`, never copied). The card's 13 compounds
   give 5 labels: of their entries only viriditoxin's (BGC0001866) records gene functions; gliotoxin's only entry is
   retired in MIBiG 4.0, and fumigermin and xanthocillin have none. The other 31 active fungal entries that record gene
   functions give 146 labels, an extension the user reviews. Every label is `curation_status=auto` until that review, and
   T282 publishes no metric on an `auto` label.
3. **Controls.** Eight negative controls from Swiss-Prot (CYP51, CYP61, β-tubulin, actin, the primary HMG-CoA reductase
   and IMP dehydrogenase, both fatty acid synthase subunits) carry no expected role: a biosynthetic role given to one is a
   false positive. Eight class exemplars stand for tiny-set classes no labelled gene names; they carry no role either.
4. **Leakage list** (`gold/leakage.tsv`): every protein of the gold table by sequence key and accession. §5 rule 5
   removes them, and their ≥ 95 % identity neighbours, from every reference database searched in benchmark mode (T270,
   T274).
5. **Tiny protein set** (`tiny.faa`): 21 proteins, one per class the annotator cards need (P450, Zn2Cys6 and C2H2 TFs,
   MFS, ABC-G, GST, S8 and S9 peptidases, DUF3328, Pyr4-family cyclase, NR-PKS, HR-PKS, NRPS, α/β-hydrolase, SDR,
   O-methyltransferase, FAD monooxygenase, multicopper oxidase, PLP enzyme, CYP51, actin), named by sequence key (§1.5)
   exactly as the runner writes an annotator's input; each is a row of the gold table (`tiny_class`).
6. **Not covered.** No fungal gene of MIBiG 4.0 records `Resistance/immunity`, `Other`, `Maturation` or `Precursor`, so
   `resistance_immunity` and `other_enzymatic` have no gold label and the two FunSuite mappings of §4.3 touch no gene.

## 11. The antiSMASH harvest (`antismash_harvest`, T267)

The annotator `antismash_harvest` (`src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py`) is the first built annotator
and a default one (decision 38). It runs no tool: it reads the antiSMASH JSON report BGC Mining wrote,
`results/<sample>/antismash/<genome>.json` (decisions 35 and 43: one antiSMASH 8.0.4 run per sample with the profile `full`,
13 toggles until T379 and 10 since, without the bacterial-only `--cb-subclusters`, `--rre` and `--tfbs`), and turns each
module output into evidence rows. `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (package data, from the
pack's `resources/antismash/antismash_module_map.yaml`, checked on 2026-10-20 against two real 13-toggle JSONs and
against the antiSMASH 8.0.4 source of each module's `to_json`) maps every key the JSON holds; the code reads it through
the repository's readers where they exist (`consolidation.parsers.antismash`: the report files, the CASSIS predictions,
a KnownClusterBlast entry as a MIBiG hit; `routing_evidence`: the `active_site_finder` checks and the NRPS/PKS region
predictions) and has one reader per module for the rest.

1. **What it reads, and where the rows go.** Gene rows are written for the genes of the consolidated BGCs (§1), tied by
   locus tag (antiSMASH names a CDS by its locus tag, else gene name, else protein id) and checked by sequence key: a
   gene whose antiSMASH translation is not the one BGC Mining's GenBank gives gets no row and a warning. A module output
   on any other gene (`--fullhmmer` covers the whole genome) is counted (`outside_scope`), not ingested. BGC rows are
   written for the consolidated BGCs that hold the antiSMASH region the result belongs to, by the consolidated report's
   own link (a `tool_predictions` entry `antiSMASH_8` with the region's id); a CASSIS prediction goes to the BGCs that
   hold its anchor gene. A protein two locus tags carry gets the union of the two genes' facts (spec §1.5), each row
   naming the antiSMASH CDS it was read on (`antismash_cds`).

   | Module (option) | Feature type | Level hint | Rows |
   |---|---|---|---|
   | `hmm_detection` (always, `relaxed`) | `antismash_domain`, `miner_core_call` | E3, E3 | each rule profile a CDS hits (`sec_met_domain`: bitscore, E-value, seeds, the rules it defines); a CDS whose hits define a rule is an antiSMASH core gene, `antiSMASH:<rule>` |
   | `nrps_pks_domains` (always) | `antismash_nrps_pks_domain` | E3 | each `aSDomain` (with its subtypes), `CDS_motif` (`motif:<name>`) and `aSModule` (`module:<type>`, its flags) |
   | `nrps_pks` (always) | `antismash_nrps_pks_domain`; `antismash_bgc_prediction` (**BGC**) | E4; E4 | each per-domain prediction: `consensus:<substrate>` (A or AT domain, with antiSMASH's NRPyS, Minowa and ATSignature results as snippets), `<method>:<value>` (KR activity and stereochemistry, C-domain checks); each candidate cluster's polymer and SMILES (`nrps_pks:candidate_cluster<n>`) |
   | `genefunctions` (smcogs, resist, mite, halogenases, extras) and `smcog_trees` (`--smcog-trees`) | `antismash_smcog`; `antismash_gene_function`; `bacterial_amr_model_hit` (the `resist` hits only, T690) | E4; E4 (resist, extras), E3 (MITE, halogenases); E5 | each tool's best hit on a CDS (function, subfunctions, EC groups; an smCOG row names its tree and the tree image under `antismash/smcogs/`); a Resfams hit is also one `bacterial_amr_model_hit` row, `matches bacterial AMR profile <name>` (item 8) |
   | `cluster_hmmer` (`--clusterhmmer`), `full_hmmer` (`--fullhmmer`) | `antismash_pfam` | E3 | each Pfam hit, by accession without version; the two hmmer runs' hits of one accession and position are one row (`sources`) |
   | `tigrfam` (`--tigrfam`) | `antismash_tigrfam` | E3 | each TIGRFAM hit |
   | `pfam2go` (`--pfam2go`) | `antismash_go` | E3 | each GO term of a gene's Pfam rows, as antiSMASH's own `Pfam2GoResults.from_json` maps them (`pfam`: the accessions that carry it) |
   | `active_site_finder` (`--asf`) | `antismash_active_site`; `integrity_status` | E3; E3 | each checked domain with antiSMASH's findings as written; and (T534, item 7 below) one integrity row for each domain with a residue check |
   | `terpene` (always) | `antismash_terpene_domain`; `antismash_bgc_prediction` (**BGC**) | E3; E4 | each terpene domain (subtypes, reactions); each predicted product (`terpene:<product>`) |
   | `t2pks` | `antismash_bgc_prediction` (**BGC**) | E4 | each protocluster prediction (snippet) |
   | `rrefinder` (`--rre`; not in `full` since T379) | `antismash_rre` | E4 | each RRE hit |
   | `lanthipeptides`, `lassopeptides`, `sactipeptides`, `thiopeptides` | `antismash_ripp_precursor` | E4 | each precursor (`<module>:<core>`); CompaRiPPson hits are kept as `antismash_other` |
   | `tfbs_finder` (`--tfbs`) | none: read and not ingested (T370; `antismash_tfbs` is retired) | — | each binding-site hit is counted (`not_ingested` in the summary, with the map's reason) and none is a row (item 2) |
   | `tta` (always) | `antismash_tta` | E5 | each TTA codon, on the CDS that holds it |
   | `cassis` (`--cassis`) | `cassis_motif` (**BGC**) | E4 | each CASSIS prediction of an anchor a consolidated BGC holds: its span, motifs, scores and abundances; the borders are Step 1's |
   | `clusterblast` (`--cb-knownclusters`, `--cb-general`, `--cb-subclusters`, the last in no profile since T379 and T387) | `mibig_similarity`; `antismash_clusterblast` (**BGC**) | E4 | every ranked reference of each region: `knownclusterblast:<MIBiG accession>` (the fields of a `MibigHit` and, for the BGC the row is written on, its coverage metrics, one-to-one similarity and label eligibility, T479, §13.9), `clusterblast:` / `subclusterblast:<accession>:<cluster>` (scores, the query genes it pairs) |
   | `cluster_compare` (`--cc-mibig`) | `mibig_similarity` (**BGC**) | E4 | every scored MIBiG reference of each region and mode (`clustercompare:<mode>:<reference>`) |
   | `sideloader` (`--sideload`, never passed) and any module the map does not know | `antismash_other` | E5 | one row per consolidated BGC of the record, with the JSON path and a snippet of at most 2 KB, and a warning |

   The `gene_kind` qualifier of a CDS gives `antismash_gene_kind`, E3 when a source of the kind (the tool of its
   `gene_functions` lines) is the rule-based detection, MITE or a halogenase profile, else E4 (smCOG, Resfams, extra
   profiles). Every other CDS qualifier is either a projection of a module harvested above (`gene_functions`,
   `sec_met_domain`, `NRPS_PKS`), the gene's identity (`translation`, `locus_tag`, `protein_id`, `gene`, `product`,
   `transl_table`) or the input file's own note, which antiSMASH keeps as it was and which is never read (decision 34:
   `EC_number`, `db_xref`, `note` ...). The feature types of the record are projections of the modules (`PFAM_domain`,
   `promoter`, `subregion`), Step 1's catalogue (`region`, `protocluster`, `proto_core`, `cand_cluster`, read by
   consolidation) or the input's (`gene`, `mRNA`, `tRNA` ...); one antiSMASH made that the map does not know is kept as
   `antismash_other`.
2. **TFBS hits on a fungus: read and not ingested (T370, decision 42).** antiSMASH 8.0.4's TFBS finder reads one matrix
   file, `antismash/modules/tfbs_finder/data/PWMs.json` (`PWM_PATH` of its `tfbs_finder.py`; its `run_on_record` passes no
   taxon and `--tfbs` takes no other file), whose 50 position weight matrices carry 24 species strings, every one a
   bacterium's (16 matrices of Streptomyces coelicolor, 6 of E. coli K-12, then Pseudomonas, Mycobacterium, Caulobacter,
   Geobacter, Bacillus, Vibrio, Listeria ...; read in the `funsuite-antismash` env on 2026-10-21, and by the integration
   test `test_every_pwm_of_the_installed_tfbs_finder_is_bacterial_as_the_map_says`). A hit on a fungal genome is a match
   of a bacterial regulator's model, evidence of nothing, so the user decided to leave it out ("remove TFBS hits, is
   bacterial"). The map gives the module `status: not_ingested` with that reason; the harvest counts every hit of every
   region (`modules["antismash.modules.tfbs_finder"].not_ingested`, the reason under `keys.modules`, the module in
   `coverage.modules_not_ingested`, and the run log) and writes no row. Until T370 each hit was an `antismash_tfbs` BGC
   row at E5 (vocabulary 1.1.0 made it BGC scope); that feature type is retired in vocabulary 1.3.0 and kept so a report
   written before still loads, with its rows. Since T379 (decision 43) the default profile `full` no longer runs
   `--tfbs` (nor `--rre` or `--cb-subclusters`, also bacterial only: `docs/bgc_mining.md`): a new antiSMASH run has no
   `tfbs_finder` module, which the summary then lists `absent`, and an output made before keeps its matches in its
   JSON, HTML and GenBank, which the harvest counts as above (BGC Mining reuses a completed antiSMASH output).
   Measured on NC_007199.1 (T280's tree, every other annotator from the cache, base `5769ba7` against T370): exactly the
   209 `antismash_tfbs` rows go (30, 38, 17, 66, 31 and 27 on BGC_001, 003, 006, 007, 008 and 009, all E5; 50 of them
   matches of Streptomyces coelicolor matrices), the antiSMASH BGC rows fall from 1,070 to 861 and the BGC summaries'
   `context_rows` from 1,097 to 888, every gene's role, level, class, integrity, flags, conflicts and summary is
   unchanged (177 of 177), every other evidence table is byte-identical, the report shrinks from 2,228,679 to 1,909,986
   bytes and the merged dataset from 1,663,471 to 1,455,503; the harvest ran again (its cache key holds the harvest
   version, now 2) in 0.37 s, the whole cached step in 8.5 s.
3. **Provenance.** Every row carries `tool` `antiSMASH`, `tool_version` and `method` `upstream:antiSMASH@<version>`
   from the JSON's own `version`. A row of a database search names it: `Pfam-A` with the release in the path antiSMASH
   records (35.0), `MIBiG` with KnownClusterBlast's `data_version` (4.0), `MITE` with its version (1.3); the databases
   whose release the JSON does not record (TIGRFAMs, Resfams, ClusterBlast, ClusterCompare's MIBiG) carry
   `antismash-<version>` with `"version_source": "pinned"`: the release antiSMASH's own download step installs and
   checks for that antiSMASH version (spec §3.4). antiSMASH's bundled profiles (rule profiles, NRPS/PKS domains,
   smCOGs, terpene, halogenase and extra profiles, the Pfam-to-GO map) are named by the tool's version alone.
4. **Coverage.** The report's `metadata.annotator_summaries.antismash_harvest` lists every key of the JSON (modules, CDS
   qualifiers, feature types, record and top-level keys) with what became of it, the rows per feature type and, per
   module, the rows on the consolidated BGCs' genes, the entries on other genes, the BGC rows and the entries read and
   not ingested (`not_ingested`; `coverage` counts such modules apart: `harvested`, `not_ingested`, `antismash_other`). The
   coverage is 100 % by construction: a key is harvested, read and not ingested with its reason, declared or kept as
   `antismash_other`, never dropped unseen.
5. **Re-harvest.** The cache key holds the sha256 of the JSON, the map's version and sha256, the harvest's own version
   (`HARVEST_VERSION`, 2 since T370, 7 since T690), the identity of the installed `Resfams.hmm` (its size and sha256, or why it was not read: item 8) and a
   fingerprint of the scope (the proteins' locus tags and the BGCs' antiSMASH regions), so a run on an unchanged JSON, scope and Resfams file reads the cache
   and writes the same bytes; any change harvests again (nothing runs either way).
6. **No antiSMASH in BGC Mining.** The annotator then has nothing to read (`Annotator.reads_bgc_mining_tools`): Snakemake
   refuses `antismash_harvest` in `tools.bgc_annotate` without `antismash` in `tools.bgc_mining` when it parses the
   config, a config without `tools.bgc_annotate` and a web job run the default annotators whose BGC Mining input they
   have, and `funsuite bgc-annotate` on such a tree records the annotator as failed, saying why.

7. **The active-site finder as integrity evidence (T534, board decision 56 Q2.5; vocabulary 1.19.0, policies 1.30.0).**
   `modules["antismash.modules.active_site_finder"]` (`--asf`; in the default profile `full`) holds, for each domain it checked, the
   sentences of its twelve analyses (`antismash/modules/active_site_finder/analysis.py`, 8.0.4): `pairings` is `[domain_id, [sentence, ...]]`.
   Every sentence stays whole in the domain's `antismash_active_site` row (T267). The harvest also reads each through
   `bgc_annotate/antismash_asf_messages.yaml` (package data, `curation_status: proposed`, written from that source file: one entry per format string with
   the domain it is written on, `bgc_annotate/antismash_asf.py`), which says what it means:

   | domain | sentence (`{x}` is `True` or `False`) | meaning | state |
   | --- | --- | --- | --- |
   | `PKS_KS` | `found active site cysteine: {x}, scaffold matched GSSS: {y}` | check: the KS cysteine | `{x}`: `competent` / `degraded`; `{y}` is the qualifier `scaffold_matched`, never part of the state |
   | `PKS_KS` | `found active site histidines: {x}` | check: the KS C-terminal histidine pair | `competent` / `degraded` |
   | `PKS_AT` | `found active site serine: {x}, scaffold matched GHGE: {y}` | check: the AT serine | `competent` / `degraded`; `{y}` as for the KS |
   | `ACP` | `found active site serine: {x}` | check: the phosphopantetheinylation serine | `competent` / `degraded` |
   | `PKS_DH`, `PKS_KR` | `catalytic triad H,G,P found: {x}`, `catalytic triad S,Y,N found: {x}` | check: the triad | `competent` / `degraded` |
   | `PKS_DH`, `PKS_KR` | `catalytic triad H,G,P inconclusive`, `catalytic triad S,Y,N inconclusive` | the alignment does not carry the scaffold the check needs | `not_assessed` |
   | `Thioesterase` | `active site serine present: {x}`; `active site serine inconclusive` | check; inconclusive | `competent` / `degraded`; `not_assessed` |
   | `PKS_AT` | `Malonyl-CoA specific`, `Methylmalonyl-CoA specific`, `Neither malonyl-CoA or methylmalonyl-CoA specific`, `(Methyl)Malonyl-CoA specificity inconclusive` | prediction (AT substrate) | none |
   | `PKS_KR`, `PKS_ER` | `KR domain putatively catalyzing {D,L}-configuration product formation`, `ER domain putatively catalyzing {2S,2R}-configuration product formation`, `ER configuration inconclusive` | prediction (stereochemistry); the finder checks no ER residue | none |
   | `ACP` | `beta-branching ACP`, `non-beta-branching ACP` | prediction | none |
   | `p450` | `active site cysteine present: {x}`, `active site cysteine inconclusive` | recognised, not ingested: `catalytic_integrity` reads PF00067 itself (§16), and a second `integrity_status` row of the same Pfam would override its verdict by severity (`not_assessed` outranks `competent`) | none |

   A domain's state is the most severe of its checks (`degraded`, then `not_assessed`, then `competent`, the order of `integrity.severity`); a domain
   with predictions only gets no row. One `integrity_status` row per domain with a state: `feature_id` `<aSDomain>:<state>`, `tool` `antiSMASH`, `method`
   `upstream:antismash-asf@<antiSMASH version>`, evidence class `rule_based_inference`, level hint E3, `q_start` / `q_end` the domain's span on the protein, and in the
   qualifiers the sentences read (with their analysis, `site` and state), `lost_essential_sites`, `scaffold_motif` / `scaffold_matched`, the antiSMASH
   version and the table's file, version and sha256. **A sentence the table does not list for its domain stops the harvest** with
   `UnrecognisedActiveSiteMessage` (the annotator fails, saying the sentence, the domain, the antiSMASH version and the table): antiSMASH has changed the
   finder, and a silent skip would hide a lost catalytic residue. The check covers every pairing of the JSON, for a gene of a consolidated BGC or not. The
   finder has no NRPS analysis: an A, C or T domain gets no row and an NRPS gene stays `not_assessed`. The summary's `active_site_finder` says the table
   (file, version, sha256), the domains checked, the sentences by meaning, the domains by type and state, and the sentences recognised and not
   ingested; the cache key holds the table's sha256 and `HARVEST_VERSION` (5). Measured: all 117 pairings of the Af293 JSON read (53 PKS-type domains and 64
   P450 pairings, 20 distinct sentences: 55 checks, 9 inconclusive, 29 predictions, 64 not ingested), and the Rickiella edulis, `GCF_000585535.1` and
   `GCF_000219625.1` JSONs of the author's host add no sentence (`tests/test_annotation_asf_integrity.py`; with `FUNSUITE_ANTISMASH_ENV` an
   integration test compares the table with the installed `analysis.py`).

8. **antiSMASH's Resfams `resistance` call as a bacterial AMR model hit (T690, R1 of T689, decision 79; map 1.3.0, `HARVEST_VERSION` 7; no vocabulary or
   policies bump: 1.24.0 and 1.34.0 had already declared the type, put it in `never_informs_level` and capped it at E5).** The `resist` tool of the
   `genefunctions` module is the only tool with a second row (`genefunction_tools.resist.also` of `antismash_module_map.yaml`): beside the
   `antismash_gene_function` row of T267 (E4, untouched) each best hit gives ONE `bacterial_amr_model_hit` row on the same gene: `feature_id` the profile
   NAME, `feature_label` `matches bacterial AMR profile <name>`, level hint E5, `score` (`bitscore`), `evalue` and the span of the hit on the protein as
   antiSMASH recorded them, database `Resfams` (`antismash-8.0.4`, pinned), `method` `upstream:antiSMASH@<version>`, and the qualifiers `model_set`
   (`Resfams (bacterial clinical AMR)`), `profile`, `profile_accession`, `profile_description`, `threshold_mode` (`hmmscan --cut_ga`),
   `gathering_threshold`, `profile_metadata` (`read`, `profile_not_in_file` or `file_not_read`), `antismash_function` (`resistance`, upstream's label) and
   `genefunctions_tool`. §9.2 holds the table of the two rows, what the JSON does and does not keep, the measured fungal yield and the reason for E5. The
   row sets no role and changes no level, class, EC, flag or conflict of its gene (it is in `never_informs_level`; `tests/test_annotation_antismash_harvest.py`
   `TestBacterialAmrModelHit` compares every gene and BGC summary of a run with the row and of one without it, field by field: identical). The run's
   summary adds `resistance_models` (model set, threshold mode, the installed file's profiles / size / sha256 or the reason it was not read, the profiles that
   fired); a hit on a gene no consolidated BGC holds is counted in `modules["antismash.detection.genefunctions"].outside_scope` and gives no row, like every
   other module. **A tree annotated before T690 harvests again once** (the cache key holds the harvest's version and the file's identity): on the whole-genome
   Af293 JSON (106 MB) that is 6 s and 1.1 GB; nothing else is invalidated (no other annotator reads the harvest's rows, and `reconciliation_version` is
   unchanged).

## 12. The InterProScan run (`interproscan_ingest`, T268, T316)

The annotator `interproscan_ingest` (`src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py`) is a default one (decision
38). Until T316 it ran no tool and ingested the genome-wide InterProScan run of BGC Mining (decision 32, T256). **Since
decision 41 (the user, 2026-10-20: "InterProScan must be run only on BGC proteins (from all BGC mining tools).") it runs
InterProScan 6 itself, on the proteins of the consolidated BGCs only** (the union of every BGC Mining tool's BGCs, §1; no
flanks), and SMIPS on that run, and writes gene rows for them. It is the first of the step's annotators to touch InterProScan:
its run is the one `localization` (§14) and `transcription_factors` (§15) read.

1. **How it runs, and how a gene finds its result.** Through the runner's per-key cache and chunks (§2.1, T265; at most 1,000
   proteins a chunk, chunks one after the other with every CPU of the step): `describe` reads the install
   (`funsuite_install.json`: the release, the member data releases, the image digests) and the members it holds
   (`interproscan.expected_applications`: the 19 free members FunSuite runs and SignalP-Euk when the user's licensed copy is
   installed; the deep-learning ones, DeepTMHMM2 and SignalP 6, are always run; TMbed is not run, decision 41, card T329,
   §14.8), which with the SMIPS clone's commit and the FunSuite version make the cache key, while this module's reading
   version, its architecture and pathway rules (item 3) and the vocabulary's version make the reading key (card T333,
   item 6), so a re-run with nothing changed starts no InterProScan, a scope that gained proteins runs InterProScan on
   the new ones alone, and a new reading re-reads the chunks' kept raw files (`reread`) without running it. `annotate` verifies InterProScan again
   (`interproscan.prepare_interproscan`: the container engine must answer), writes one FASTA record per locus tag of each
   sequence key of its chunk (the normalized translation, §1.5) and runs `interproscan.run_interproscan_on_proteins` on it:
   the command and record of `funsuite interproscan` (`build_interproscan_command` with every member, `--goterms --pathways
   --formats json,tsv --no-matches-api`, `NXF_OFFLINE=true`, `--max-workers N` (the step's CPUs) and `--cpus 1` (one thread a task; item 11, T591), the licensed members'
   `licensed.conf` and `funsuite_run.config`: the trace, `--network none` for Docker and Podman containers, the executor's
   memory raised to the 8 GB of a deep-learning task when the engine has less, which the record and the progress say and the pre-flight bounds: item 9; data dictionary §0d), bounded by the step's time limit
   (`timeouts.bgc_annotate`). Then SMIPS on that run (`cassis.run_smips_on_interproscan_run`: the rows of its five members of
   every protein of the run, `smips.pl`, its tables beside them in `smips/`). Both stay unchanged under
   `bgc_annotate/raw/interproscan_ingest/<chunk>/`. The rows are made from the chunk's own JSON, read one result at a time
   (`interproscan.RunJsonStream`, the standard library's decoder on a read buffer, never `json.load`); the TSV is not read here:
   the JSON has every value the TSV has, and the scores, E-values, model bounds, fragments, sites, entry types and pathway names
   the TSV does not. InterProScan writes one result per distinct sequence, with every identifier that carries it (`xref`), a
   protein with no match included (`"matches": []`); the annotator computes each result's sequence key (§1.5) and gives a
   protein the rows of the result with its key, so its rows depend on its sequence only, are computed once and are reported by
   the runner at every locus tag that carries the key (§1.5). A protein InterProScan wrote no result for fails its chunk (the
   next run searches it again). Once every chunk is done, `finish` assembles the run of the scope in `bgc_annotate/interproscan/`
   (§2.1; `assemble_run`: the results of the scope's sequence keys from the chunks' JSON, unchanged, the chunks' TSV rows of
   those proteins, the proteins sent and a record in the layout of `funsuite interproscan`'s, with every chunk's run and
   `chunks`); the runner hands it to `localization` and `transcription_factors` only when `interproscan_ingest` finished in
   the same step run (`Annotator.provides_run` / `reads_runs`, `AnnotatorContext.runs`: an annotator list that names one of
   them without `interproscan_ingest` is refused, and a run left by an earlier step run is removed, never read). A cached chunk
   whose raw files are gone is run again (the run is made from them).

   | Feature type | Level hint | Rows |
   |---|---|---|
   | `domain` | E3 for a domain or family model (Pfam, NCBIFAM, PANTHER, CDD, CATH-Gene3D, CATH-FunFam, SUPERFAMILY, PIRSF, PIRSR, SFLD, HAMAP, PRINTS, PROSITE patterns and profiles, SMART); E5 for COILS, MobiDB-lite and AntiFam (a coiled coil, a disordered region and AntiFam's "likely spurious ORF" never inform a role, §5); E4 for an ML-based member's domain prediction (InterPro-N, which FunSuite does not run) | one per location of every member match: `feature_id` the member's accession, `feature_label` its description, `q_start`/`q_end` the location, `db_name`/`db_version` the member and its release (the JSON's `signatureLibraryRelease`) |
   | `domain_architecture` | E3 | one per protein with a Pfam or NCBIfam match: the ordered non-overlapping Pfam and NCBIfam matches, `feature_id` their accessions joined by `-` (`PF01546-PF07687`), a FunSuite rule (below) |
   | `go_term` | E3 | one per GO term and source of the protein: the InterPro entries of its matches (InterPro2GO, `db_name` `InterPro` and the InterPro release), and PANTHER's own terms when its TreeGrafter step assigned a subfamily (`db_name` `PANTHER`); a term both give a gene is two rows, one per source, and one support item (P14, T400); the runner adds the GO check to each row's qualifiers (§28): `go_primary_id`, `go_status`, `go_release`, the over-propagation tags and, for PANTHER's, `go_basis` `phylogenetic_inference` (T483) |
   | `pathway` | E3 | one per MetaCyc pathway and per Reactome event of a fungal species the InterPro entries of the protein's matches cross-reference (`<database>:<id>`, `MetaCyc:PWY-2941`, `Reactome:R-SCE-1614635`), as InterPro gives them; the Reactome events of the other species InterPro lists are counted in the summary, not written (the pathway rule, item 3; decision 41, card T325) |
   | `miner_core_call` | E3 | SMIPS's anchor type of an anchor gene (`SMIPS:<anchor type>`, `SMIPS:NRPS`), read through `consolidation.parsers.smips` from `smips.pl`'s `*.anchor_genes.csv`; the gene ids are tied to sequences through the FASTA SMIPS read (`smips/proteins.fasta`), else the run's identifiers |

   The qualifiers of a `domain` row: `member`, `signature_type` and `signature_name`, `interproscan_model` (the model
   InterProScan reports), `representative` (InterProScan's own representative-location flag), the InterPro entry
   (`interpro`, `interpro_name`, `interpro_description`, `interpro_type`) when the signature is integrated, the match-level
   `match_evalue` and `match_score`, the model bounds (`hmm_start`, `hmm_end`, `hmm_length`, `hmm_bounds`), the envelope,
   PRINTS' `pvalue`, `motif_number` and `graphscan`, PROSITE's `level`, `fragments` of a discontinuous location,
   `sites` (PIRSR, CDD and SFLD residues), MobiDB-lite's `sequence_features` (two locations of one span, its consensus
   region and a named sub-feature, are one row with `locations` 2), PANTHER's `subfamily`, `protein_class`,
   `graft_point` and `ancestral_node` when TreeGrafter gave them, and, on a PIRSF or PIRSR row, `search_proteins`
   (card T332, decision 42): the number of distinct sequences of the InterProScan run that searched the protein, its
   chunk's (`interproscan_ingest.search_size`: the sequences of the chunk's own `proteins.fasta`, so a locus tag that
   shares another's sequence adds none). InterProScan 6.0.3.0 runs those two members' `hmmsearch` with the run's
   sequences as the target database and no `-Z` (`modules/pirsf/main.nf`, `subworkflows/pirsr/main.nf`; Pfam, NCBIfam,
   PANTHER, CATH-Gene3D and SFLD fix the database size with `-Z`), so their E-values (`evalue`, `match_evalue`) are a
   probability times that number: the row keeps them as InterProScan wrote them, and a reader can rescale or discount
   them (item 6). A run searches its distinct sequences in batches of 5,000 (`params.batchSize`), each batch alone, and
   a chunk holds at most 1,000, so a chunk is one search; a run of more is refused (`INTERPROSCAN_BATCH_SIZE`), never
   given a size that is not its search's. The score: `score` with its `score_kind`, HMMER's and
   RPS-BLAST's domain `bitscore` (Pfam, NCBIFAM, PANTHER, CDD, CATH, PIRSF, PIRSR, SFLD, SMART, AntiFam), pfsearch's
   `normalized_score` (HAMAP, PROSITE profiles) and FingerPRINTScan's `motif_id_score` (PRINTS); a score of a member this
   table does not name is kept in the qualifiers (`score`), never given a kind. `evalue` is the location's;
   `t_coverage` is the share of the model the location aligns (`(hmm_end - hmm_start + 1) / hmm_length`, the coverage
   §4.4's `truncated_model` names). A `go_term` row lists the `category`, `source`, the InterPro entries
   (`interpro`) and the member signatures (`signatures`, `<member>:<accession>`) that carry it; a `pathway` row its
   `database`, `interpro` and `signatures`, the rule that chose it (`selected_by`, `funsuite-heuristic:fungal-pathways`,
   item 3) and, for a Reactome event, the species its stable id names (`species_code`, `species`, `ncbi_taxon`). A
   `miner_core_call` row from SMIPS: `anchor_type`, `domain_arrangement`, the merged `domains` (name, type, start, stop, InterPro accessions and descriptions), `cassis_anchor_candidate`
   (`smips2cassis.pl` would pass it to `cassis.pl`), `smips_genes` and `source_file`.
2. **The localization members (T275) and the deep-learning members (decision 41).** SignalP 6, DeepTMHMM2,
   Phobius (and DeepTMHMM 1.0, SignalP-Prok and, since card T329, TMbed, which FunSuite does not run) predict signal
   peptides and topology: those facts are the localization annotator's `signal_peptide` and `tm_topology` (§4.1, §8,
   §14: it writes the rows of SignalP 6, DeepTMHMM2 and Phobius, the sources §4.1 names), with the evidence class of an
   ML prediction, and §5 rule 1 keeps them from raising a gene's level. The
   ingest writes no row from them: it counts their locations on the scope's proteins, per member, in its summary. The
   deep-learning members are always run (decision 41: there is no `--skip-deep-learning` in BGC Annotate; the standalone
   `funsuite interproscan` keeps the option). The record says which members the run had (`members.run`,
   `members.deep_learning`) and why each other did not run (`members.not_run`: a licensed member whose copy the user did not
   install, a member FunSuite does not offer), and the summary repeats it per member; a member the run did not have gives
   no row. Measured before decision 41 on T256's two product runs of the 37-protein gliotoxin slice of Af293 chromosome 6
   (every member, and `--skip-deep-learning`): byte-identical evidence tables (11,840 rows on 34 genes), the localization
   members giving no row here either way.
3. **The architecture rule** (`funsuite-heuristic:domain-architecture`, `tool` `funsuite`): the Pfam locations first,
   then the NCBIfam locations that share no residue with a kept one; within a member the lowest E-value first (then the
   highest score, the start, the accession); a location that shares a residue with a kept one is left out (`left_out`),
   overlap being read on the fragments of a discontinuous location, so a domain inserted in another's gap is kept
   (PF07687 in PF01546's gap); the kept ones ordered by start (`domains`, with the Pfam and NCBIfam `releases`).
   InterProScan's own `representative` selection is not used: it chooses among every member, so on Af293 chromosome 6
   it marks no Pfam or NCBIfam location of 810 of the 1,035 proteins with one. On that run no two Pfam (12 pairs) or
   NCBIfam (40) locations of a protein overlap by less than half the shorter one: they are nested copies, not
   neighbours that touch.

   **The pathway rule** (`funsuite-heuristic:fungal-pathways`; decision 41, the user, 2026-10-20: "keep only fungal
   reactome pathways plus MetaCyc", card T325). InterPro cross-references an entry to MetaCyc pathways and to the
   **Reactome events of every species Reactome projects them to** (one entry lists the same event for human, mouse, rat,
   fly, *S. cerevisiae*, *S. pombe* ...), so without a rule a fungal protein gets the human, mouse and rat copies of each
   event (96 % of the rows on Af293 chromosome 6, item 7). The rule writes a `pathway` row for **every MetaCyc pathway and
   every Reactome event of a fungal species**, and counts every other cross-reference in the summary (item 5), never
   silently dropping one:
   - *How an event's species is read.* Neither InterProScan's JSON (`pathwayXRefs`: `name`, `databaseName`, `id`) nor
     InterPro's own `pathways.json` (id → database code and name) gives a species: it is read from the event's stable id.
     Reactome's FAQ ["Explain the identifiers associated with entities and events"](https://reactome.org/documentation/faq/37-general-website/201-identifiers)
     gives its form, `R-<three-letter species code>-<DB_ID>` (optionally `.<version>`): "For manually annotated events,
     the species code is that of the species in which the event occurs", and "For computationally inferred events, the
     species code is that of the model organism species" (the DB_ID being the human event's it was inferred from). An id
     that does not have that form is no row (`Reactome:?`).
   - *The species codes.* `REACTOME_SPECIES` in the module, a table pinned on 2026-10-20 from Reactome's Content Service
     (release 97; Reactome's data is CC0): the 16 species of `/data/species/main`, the species of Reactome's events (human,
     curated, and the 15 its orthology inference projects human events to), which are exactly the 16 codes of the 14,022
     Reactome events of InterPro 110.0's `pathways.json` (`BTA`, `CEL`, `CFA`, `DDI`, `DME`, `DRE`, `GGA`, `HSA`, `MMU`,
     `MTU`, `PFA`, `RNO`, `SCE`, `SPO`, `SSC`, `XTR`), and the two fungal species of `/data/species/all`, *Candida albicans* (`CAL`) and
     *Penicillium chrysogenum* (`PCH`), which name physical entities of Reactome's pathways and have no event of their own
     in release 97 (`/data/pathways/top/<taxon>` finds none). A code the table does not hold is no row.
   - *What counts as fungal.* A species whose NCBI Taxonomy lineage holds Fungi (taxid 4751), read from NCBI Taxonomy the
     same day: `SCE` (*Saccharomyces cerevisiae*, 4932), `SPO` (*Schizosaccharomyces pombe*, 4896), `CAL` (5476) and
     `PCH` (5076). *Dictyostelium discoideum* (`DDI`, Amoebozoa) and *Plasmodium falciparum* (`PFA`) are not fungi.
   - *What a kept row is.* InterPro's cross-reference, unchanged (`method` `upstream:InterProScan@<version>`, `db_name`
     `InterPro`, `feature_id` `<database>:<id>`, its `evidence_id` the same as before the rule); the rule that chose it is
     `selected_by`. Every *S. cerevisiae* and *S. pombe* event is computationally inferred (every top-level pathway of the
     two species is `isInferred` in release 97): a kept row says that a human event has an orthology projection to a yeast
     (`R-SCE-193144`, "Estrogen biosynthesis", is one of the rows kept on Af293 chromosome 6), so the rows stay E3 hints that
     no policy of §6.2 reads (P4 reads eggNOG's KEGG orthologs, T271).
   - *What is no row.* The Reactome events of a species that is not a fungus, which is the rule at work; a species code
     the table does not hold, an id that is no Reactome stable id and a pathway database other than MetaCyc and Reactome,
     each of which is also a note of the run (`bgc_annotate_warnings`), since a later Reactome or InterPro release may need
     the table. An event InterPro lists with no fungal copy gives no row: on Af293 chromosome 6, 11,941 of the 14,435
     (gene, event number) pairs have no fungal copy, and 8 of the 117 genes with a cross-reference keep no `pathway` row
     (item 7).
4. **Provenance.** `tool` `InterProScan`, `tool_version` the JSON's own `interproscan-version`, `method`
   `upstream:InterProScan@<version>`. Three tool runs (§3.4): `InterProScan` (the install's release, `version_source`
   `live`; InterPro and every member's data release from the install record as `databases`; `command` the run's command
   with `<chunk>` for each chunk's directory, every chunk's own command with its paths being in its record; `wall_time_s`
   the InterProScan time of the chunks run now), `SMIPS` (the clone's commit, `perl smips.pl <chunk>/smips/proteins.fasta.tsv`)
   and `funsuite` (the architecture rule). No `inputs`: the proteins are the scope's (§1), the runs are this annotator's own.
   SMIPS's rows carry `tool` `SMIPS` and `upstream:smips@<clone commit>` from its record
   (`parsers.smips.smips_method_label`).
5. **Coverage.** The report's `metadata.annotator_summaries.interproscan_ingest` gives the run of the scope (its
   directory, `bgc_annotate/interproscan`; its scope; proteins and sequence keys; the chunks and the chunks run now; the
   seconds of the chunks' InterProScan runs; results, bytes and largest result of the JSON; TSV rows; the members and
   deep-learning members run), every member with its status (`run`, or `not_run` and why), whether it is a deep-learning
   member, what became of its matches and its locations and proteins on the scope, the scope (proteins, found in the run,
   with a match, with an InterProScan row, with no match), the rows per feature type and the `domain` rows per member as
   the table holds them, SMIPS (its method, what it read, its anchor genes, anchor types and the genes with a row), and the
   pathway cross-references (`pathways`, card T325: the rule of item 3, its `method`, the source of the species table
   (`reactome_species`) and the fungal codes (`fungal_reactome_species`); `cross_references`, every one InterPro gives the
   scope's proteins, which is `kept` (the `pathway` rows) plus `left_out`, all counted as the table counts rows, once per
   locus tag; `genes_with_cross_references` and `genes_with_rows`; and `by_group`, per `MetaCyc`, `Reactome:<code>` or
   other database: `kept`, the species with its `ncbi_taxon` and `fungal` flag, `cross_references`, `genes` and, for one
   that is no row, `why`), and what TreeGrafter gave the PANTHER matches (`panther_subfamilies`, card T326: the run of the
   scope's `results.panther`: `ran`, `matches`, `sequences`, `placed_by_treegrafter` (an `ancestralNode` written),
   `with_subfamily` (a `model-ac` `PTHR<n>:SF<n>`), `distinct_subfamilies`, `status` (`assigned`, `none_placed`,
   `no_subfamily`, `no_match`, `not_run`), `statement` and `known_cause`, the diagnosis of `docs/bgc_mining.md` §2.1.2 when
   the run's TreeGrafter script is InterProScan 6.0.3.0's own, whose sha256 a chunk run since T326 records (and since T343
   its upstream commit, `treegrafter_script_commit`: the fix's `3c7942b…` for every chunk run since, so the cause is named
   only for a chunk made before); a run that placed no match also writes the statement, with that cause, as a note
   (`bgc_annotate_warnings`), so a reader of subfamilies (T278) is never left to infer it from qualifiers that are absent),
   read from the run of the scope, so a cached run says the same. A member the table does not know (a later release's) is
   ingested as `domain` rows at E3 with a warning.
6. **Cache.** The cache key holds the tool run: the install (InterProScan's release and commit, InterPro and every
   member's data release, the image digests, PANTHER's TreeGrafter script (card T343, below), the licensed members and
   their modes), the members asked for, GO terms and pathways, the SMIPS clone's commit and the FunSuite version (which
   runs the two tools: the command, the run's configuration, SMIPS's input). The **reading key** (card T333, decision 42,
   §2.1) holds what decides only how a chunk's runs are read (`interproscan_ingest.reading_parameters`): this module's
   reading version (`ingest_version`), the architecture rule, the pathway rule and its fungal species codes (card T325)
   and the vocabulary's version (the evidence class of each row). So a re-run with nothing changed runs no InterProScan
   task and no `smips.pl`, rebuilds `bgc_annotate/interproscan/` from the chunks' raw files (the same bytes) and writes
   the same tables; a new release, member data, TreeGrafter script or SMIPS commit runs InterProScan again on every
   protein; a scope that gained proteins runs it on the new ones alone; and a new reading **re-reads** every chunk's kept
   files (`InterProScanIngest.reread`: the chunk's record, `interproscan.json`, `proteins.fasta` and `smips/`, by the
   code `annotate` reads a fresh run with), so its rows are the ones a run of InterProScan would give and no
   InterProScan task or `smips.pl` runs (a chunk whose raw files are gone runs again). **The E-values of PIRSF and PIRSR
   depend on the number of proteins in the chunk** (and CATH-Gene3D's resolution near its threshold on the proteins
   searched with it), so a protein keeps those of the chunk it was first run in: two chunks of one run (a scope of more
   than 1,000 proteins), and the run of a scope and the proteins a later run adds, are searches of different sizes, and
   neither is a genome-wide run of the same release nor the EBI's precalculated matches (measured in item 7). Decision
   42 (card T332, option A) keeps the rows as InterProScan writes them and records the size: every PIRSF and PIRSR row
   carries its chunk's `search_proteins` (item 1), so a reader can rescale or discount its E-values; no reconciliation
   rule reads an E-value (§6), and T282 (thresholds and calibration) is where a rule that read them would have to account
   for it. CATH-Gene3D's rows carry no size: InterProScan searches it with a fixed database size (`-Z 65245`), in
   sub-batches of at most 500 sequences (`params.subBatchSize`), so the chunk's count is not the size of its search.
   Until card T333 the key was one key for the run and its reading: T325 changed the reading (version 3) and a tree
   annotated before it ran InterProScan once more on every protein (82 min on Af293 chromosome 6's 177 BGC proteins,
   item 7). **T332 changed it again (version 4):** a chunk made before it, whose PIRSF and PIRSR rows have no
   `search_proteins`, is never served, so no row is read without its size; since T333 such a chunk is re-read, not run
   again, and the size is read from its kept files (the chunk's `proteins.fasta`). A cache written before T333 (one key)
   is re-read too when its manifest shows that its tool run is this one (§2.1), its chunk moving to the chunk id of the
   tool run's key: on T333's code a tree annotated by `main` before T332 (ingest version 3) cost a re-reading, measured
   in item 8 (7 s on those 177 proteins). Since card T343 no cache written before it shows this tool run (its chunks
   were made with the release's TreeGrafter script, which its manifest does not name), so such a tree runs InterProScan
   once more instead (below). Card T329 took TMbed out of the
   members asked for: the members and their images are in the key, so a chunk made with TMbed (its JSON holding TMbed's
   matches) is never served, and a tree annotated before T329 runs InterProScan once more on every protein, without
   TMbed (about 59 min of tasks on those 177 proteins: item 8's 83 min less TMbed's 24). Card T326 changed no row and
   left the key as it was (this module's version stayed 3): `panther_subfamilies` and its note are made by `finish` from the
   run of the scope on every run, cached or not, and `assemble_run` counts the PANTHER matches from the results it writes,
   so a chunk made before T326 (no `results.panther`, no script sha256 in its record) is served and costs no InterProScan
   run; its `known_cause` stays null, since that chunk's record does not name its script. **Card T343 (decision 42) puts
   PANTHER's TreeGrafter script in the cache key** (`treegrafter_script`: the install's `pipeline/bin/treegrafter.py`,
   its sha256 and the upstream commit it comes from; this module's reading version, `ingest_version`, stays 4):
   `funsuite setup` replaces the release's script, with which no match gets a subfamily, by upstream's fix
   (`docs/bgc_mining.md` §2.1.2), the output changes, so no chunk made with the release's script is served. **What an
   existing tree pays:** the next `funsuite bgc-annotate` (or a Snakemake run or web job) runs InterProScan and
   `smips.pl` once more on every protein of the scope, with every member, not PANTHER alone: the cache is per annotator
   and key, and a chunk is one InterProScan run of all the members asked for (about 59 min of tasks on Af293 chromosome
   6's 177 BGC proteins on this host, item 8, of which PANTHER is 6 min). Card T333's reading key does not spare it:
   here the tool's output changes, not only its reading, so the script is in the cache key and not in the reading key (a
   re-reading of the kept raw files would give the release's script's rows again). The annotators that read the run
   (`localization`, `transcription_factors`, `catalytic_integrity`, `p450`) read the new run of the scope in the same
   step run; `localization` runs DeepLoc again only for a protein whose own result in it changed (T345), which a PANTHER
   placement does not touch.
7. **Wiring and the pre-flight.** The annotator reads no BGC Mining tool's output (`reads_bgc_mining_tools` is empty):
   every run has it, a config without `tools.bgc_annotate` and a web job run it whatever their BGC Mining tools, and the
   `bgc_annotate` rule declares no InterProScan input. Its `required_tools` are `interproscan` (the install, every
   member's data and image, `licensed.conf`, Nextflow from `funsuite-smips`, upstream's fixed TreeGrafter script in the
   pipeline (card T343: the release's own, or any other, fails with `Run 'funsuite setup --tools interproscan'`) and the
   container engine, which must answer, a stopped Docker Desktop being named before any work, and, for a run with DeepTMHMM2, report
   at least the memory it needs: item 9) and `smips` (the clone and its
   perl), verified by
   `funsuite bgc-annotate`, the Snakemake `onstart` gate and the web runner's pre-flight; nothing is downloaded or
   installed at run time. InterProScan and SMIPS are no BGC Mining tools any more: `funsuite bgc-mining`, the web launcher
   and the Snakemake parse refuse them there (`docs/bgc_mining.md` §2.1.2), and `cassis.anchors_from_smips` is refused,
   since no SMIPS anchor exists before BGC Mining's CASSIS. `funsuite interproscan` and `funsuite smips` stay standalone
   commands on a genome.
8. **Measured** (T316, 2026-10-20, the author's host: macOS/arm64, Docker Desktop VM of 8.3 GB and 10 CPUs, member images
   linux/amd64 under emulation; Af293 chromosome 6, `NC_007199.1`, T276's tree: its 9 consolidated BGCs, 177 genes and 177
   distinct proteins, 92,348 residues, 15 % of the chromosome's; `funsuite bgc-annotate` with the five built annotators on 10
   CPUs, nothing cached). **InterProScan on the BGC proteins: one chunk, 21 members (the deep-learning ones and SignalP 6
   included), exit status 0, 4,943 s (82 min) wall**, 61 tasks whose times add up to 83 min: TMbed 24 min, CATH (Gene3D and
   FunFam) 19 min, DeepTMHMM2 16 min, PANTHER 6 min, NCBIFAM 4 min, Pfam 4 min, SignalP 6 3 min, the 13 other members and the input and output steps 7 min together;
   the deep-learning members are 43 min, 52 % (68 % genome-wide; since card T329 TMbed is not run, §14.8, and the same
   run would be about 59 min of tasks, the deep-learning members 19 min). The largest task peak was TMbed's, 7.75 GB (DeepTMHMM2
   6.99 GB, SignalP 6 3.19 GB), inside the 8.3 GB VM (the container samples, every 30 s, never passed 6.4 GiB); `smips.pl`
   took 0.8 s on the chunk's 595 rows of its five members. The whole step took 5,292 s (88 min): InterProScan 82 min,
   DeepLoc 2.1 5.6 min (`localization`), the other annotators seconds; the step's process peaked at 0.47 GB and its largest
   child (DeepLoc's driver) at 5.5 GB. T256's genome-wide run of the same chromosome took 488 min of tasks, about 8.0 h wall,
   for 1,248 proteins: the BGC proteins cost about a sixth of it here. Outputs: the chunk's own run (35 MB of InterProScan's
   indented JSON, 4.8 MB TSV, 42 MB in `raw/interproscan_ingest/` with SMIPS's files) and the run of the scope in
   `bgc_annotate/interproscan/` (18.5 MB compact JSON, the same TSV; 2,819 matches on 170 proteins, 420 with GO terms, 766
   with pathways). **A cached re-run** started no InterProScan task and no `smips.pl` (0 chunks run, 177 proteins from the
   cache, no container): 7.4 s, 0.67 GB, and every evidence table, derived table and file of `bgc_annotate/interproscan/`
   byte-identical to the first run's. **The rows against T276's (genome-wide run, same 177 proteins):** the tables of
   `antismash_harvest`, `context_ingest`, `localization` (SignalP 6, DeepTMHMM2, the PTS rules and DeepLoc 2.1) and
   `transcription_factors` are byte-identical, and so are the `bgc_genes` family counts; `interproscan_ingest` has 58,735
   rows against 58,722, every `domain_architecture`, `pathway` and SMIPS `miner_core_call` row and every row of Pfam, NCBIFAM,
   PANTHER, CDD, SMART, SUPERFAMILY, PRINTS, PROSITE, HAMAP, SFLD, AntiFam, COILS, MobiDB-lite and CATH-FunFam identical,
   and three members differing as their upstream searches make them: **PIRSF and PIRSR E-values** are 6.7 to 7.4 times
   smaller on every one of their 241 shared rows (the ratio of the sequences searched, 1,248 / 177 = 7.05: those searches
   take the query proteins as their target database, so an E-value scales with how many proteins one run is given), their
   scores unchanged; 11 PIRSR locations (E-values 0.08 to 0.65) are new and 8 PIRSR rows keep the match-level
   `match_evalue` / `match_score` of another location of the same match; and **CATH-Gene3D** resolves the domains of 2
   proteins differently (AFUA_6G03440 and AFUA_6G12010: 6 rows replaced by 8), which adds one InterPro entry to the
   qualifiers of 2 `go_term` rows of AFUA_6G12010. The same scaling holds between chunks of one run (at most 1,000 proteins
   each) and between the run of a scope and the proteins a later run adds: each PIRSF and PIRSR row records the size of
   its search, `search_proteins` (item 1; card T332, decision 42). **T332 replayed** (2026-10-21, a copy of T280's tree
   of this chromosome with every default annotator cached, the cached chunk of the 177 proteins copied into the chunk
   the new key names, no InterProScan task): the 252 PIRSF (8) and PIRSR (244) rows on 44 genes carry
   `search_proteins` 177 and are otherwise the base's; the other 89 of the step's 94 files, every other annotator's
   table, the exports and the run of the scope's JSON, TSV and FASTA are byte-identical (the run's record differs only by
   the chunk's name). **T333 re-read** (2026-10-21, a copy of the same tree cached by `main` before T332, ingest version 3, whose
   `interproscan_ingest` cache key `main` 9815f9a6 computes too; the branch's code with InterProScan's and `smips.pl`'s
   runs refused, in a sandbox with no network): the cache written before the reading key was recognised from its
   manifest, its one chunk re-read from its kept files and moved to the tool run's chunk id; no InterProScan task and no
   `smips.pl` ran (0 calls), the step took 7.4 s (0.40 GB) and every other annotator was served from its cache. Against
   T332's replay (the rows a run of InterProScan gives T332's reading): 90 of the step's 94 files byte-identical, the
   evidence table among them (8,149 rows, the 252 PIRSF and PIRSR rows with `search_proteins` 177), every derived
   table, the exports and the run of the scope's JSON, TSV and FASTA; the four others differ only by the cache keys,
   the chunk's id and the cache counters (the report, the chunk file, the manifest, and the run's record by the chunk's
   name). A second run served the re-read chunk (93 of 94 files byte-identical, the report by its date and counters). **SMIPS:** the 10 anchor genes it calls
   on the BGC proteins are exactly T256's genome-wide SMIPS anchors (all 10 of them lay in a BGC), with the same anchor type,
   domain arrangement and domains; T256 called none outside the BGCs on this chromosome, and the consolidation without SMIPS
   gives the same 9 BGCs and 177 genes (no BGC rested on SMIPS alone). The `interproscan_run` family-count table was then the
   `bgc_genes` one byte for byte (8 entries carried, against 46 genome-wide: §15.5, decision 43) and is dropped since
   decision 48 (T401). Before decision 41 (T268, Af293 chromosome 6, `NC_007199.1`: T256's measured run of every member on its 1,248 proteins, 384 MB
   JSON, in the record `funsuite interproscan` writes; the 9 consolidated BGCs and 177 genes of T267's tree; SMIPS run on
   it by `funsuite smips --interproscan-run`: 10 anchors): every one of the 177 proteins was in the run; 58,722 rows on
   167 genes (1,979 `domain`, 139 `domain_architecture`, 285 `go_term`, 56,309 `pathway`, 10 `miner_core_call`), 27 MB
   of TSV; 3 genes matched only localization members and 7 nothing; 560 DeepTMHMM2, 243 TMbed and 21 SignalP 6 locations
   left to T275; 5 s and 630 MB of resident memory, almost all of it the rows (the stream alone: 164 MB); a re-run reads
   the cache and writes the same bytes. 97 % of the `pathway` rows are Reactome events of 16 species (13,720 human,
   2,101 *S. cerevisiae*, 2,195 *S. pombe*), as InterPro cross-references them; decision 41 keeps MetaCyc and the
   fungal ones (card T325, the pathway rule of item 3, measured below).
   The run assigned no PANTHER subfamily: TreeGrafter's three tasks ended with status 0 and an empty `epang.tsv` (EPA-ng:
   "The reference and query alignment files do not seem to have the same alignment width"), so `subfamily` is never
   set. Card T326 found the cause in InterProScan 6.0.3.0's own `bin/treegrafter.py`, on any host (`docs/bgc_mining.md`
   §2.1.2); since then the summary says it (`panther_subfamilies`, item 5), and since card T343 setup installs upstream's
   fix (item 6), so a run made now places them (measured on four P450s in `docs/bgc_mining.md` §2.1.2; on the 177 BGC
   proteins of this tree, card T344, §22.11: TreeGrafter placed 143 of the 149 PANTHER matches and gave 142 a subfamily,
   `assigned`, and PANTHER's own GO terms came with them, 223 `go_term` rows of `db_name` `PANTHER` on 73 genes, none on a
   P450). **Replayed with T326's code** (2026-10-21, a
   copy of T274's tree of Af293 chromosome 6, the ten annotators of T274's cached run, every one served from its cache):
   the same cache keys, no InterProScan task, every evidence and derived table byte-identical to the base's, and only
   `panther_subfamilies` (149 PANTHER matches on 149 sequences, none placed, `none_placed`), its note and
   `results.panther` of `bgc_annotate/interproscan/` added (5.2 s against the base's 7.0 s).
   **The pathway rule** (T325, 2026-10-20, the same tree and the same tool run: `funsuite bgc-annotate` with the five
   annotators, T316's cached chunk of the 177 proteins replayed into the chunk the new cache key names, InterProScan and
   `smips.pl` not run again, the other annotators from their caches): `interproscan_ingest` has 8,149 rows against 58,735
   (a 4.9 MB table against 27.2 MB, a 7.8 MB cache chunk against 46.2 MB). Its 2,426 rows of every other feature type are
   T316's byte for byte; its `pathway` rows are 5,723 against 56,309: 1,427 MetaCyc (42 genes), 2,195 *S. pombe* and
   2,101 *S. cerevisiae* events (100 genes each), each one T316's row with `selected_by` (and, for a Reactome event,
   `species_code`, `species`, `ncbi_taxon`) added to its qualifiers and the same `evidence_id`. The summary counts the
   50,586 cross-references left out per species, the events of the 14 species that are not fungi (13,720 human, 8,748
   mouse, 7,033 rat, 4,133 fly, 3,845 cow, 3,568 worm, 2,537 *Dictyostelium*, 2,290 zebrafish, 1,401 pig, 1,290
   chicken, 942 *Xenopus*, 753 dog, 273 *Plasmodium*, 53 *M. tuberculosis*), and no cross-reference the rule cannot place
   (no note). 109 of the 117 genes with a cross-reference keep a `pathway` row; the 8 others (AFUA_6G03375, AFUA_6G07220,
   AFUA_6G08630, AFUA_6G09505, AFUA_6G09745, AFUA_6G11970, AFUA_6G11980, AFUA_6G13890) carry only events with no fungal
   copy (antigen processing, WNT and GABA B signalling, platelet degranulation ...). The tables of the four other
   annotators, the derived tables and `bgc_annotate/interproscan/` are T316's byte for byte (its record but for the
   chunk's name, which the cache key gives). The run took 7.7 s (0.41 GB) with the new cache key (1 chunk run, 0 reused:
   T316's chunk was not served) and a cached re-run 4.3 s, every file the same bytes.

9. **The engine's memory, whether the images ran emulated, and DeepTMHMM2's topologies** (T482, annotation pack of
   2026-10-28, board decision 58, comparison rows C03, C21 and C02; `interproscan.py`).
   - *Memory pre-flight.* DeepTMHMM2's task is the `mem_high` label of the pinned pipeline (`modules/deeptmhmm2/main.nf`,
     `conf/profiles/base.config`: `8.GB * task.attempt`, `cpus` = `params.cpus`, `LARGEST_TASK_MEMORY_MB` = 8192), and it
     peaked at 7.4 GB (6.9 GiB; 6.99 GB on the 177 BGC proteins, item 7) in a VM of 7.75 GiB. Before T482 an engine with less
     was not refused: the local executor's memory (`engine_memory_bytes`, `docker info`'s `MemTotal`, `podman info`'s
     `host.memTotal`) was raised to 8192 MiB without a word and Nextflow scheduled tasks the engine could not hold (the
     *R. edulis* run, on a hand-written configuration, lost 4 batches and aborted 2). The pre-flight of any run that includes
     DeepTMHMM2 (`interproscan.engine_memory_problem`, in `check_interproscan`, `check_interproscan_health`, `prepare_interproscan`,
     so also `funsuite setup --check-only`, the Snakemake `onstart` gate and the web launcher) now **refuses** an engine that
     reports less than `TOOL_DEFAULTS["bgc_annotate"]["deeptmhmm2_min_engine_memory_mb"]` = 7,680 MiB (7.5 GiB), naming that
     number, the memory the engine reports, what the task asks and how to raise it (Docker Desktop: Settings, Resources,
     Memory; Podman: `podman machine set --memory`). It does not skip DeepTMHMM2 instead: a member left out changes the cache
     key (`applications`), so the engine's memory would decide the data of every later step and an InterProScan run of hours
     would be repeated whenever a VM was resized; the explicit way out is `funsuite interproscan --skip-deep-learning`
     (BGC Annotate always runs it, decision 41). The number is measured, not upstream's: the peak plus about 0.5 GiB for the
     engine's own processes, rounded; it admits Docker Desktop's "8 GB" setting (MemTotal 7,934 MiB, the VM of every run
     measured here) and refuses its "7 GB" one. The card named `LARGEST_TASK_MEMORY_MB` (8,192 MiB) as the bar, which would
     refuse that VM and with it every default run on the author's host, cached re-runs included (the pre-flight runs before
     the cache is read); change the one value to move the bar. An engine that reports no memory (Apptainer and Singularity
     run on the host) is not judged and the record says `null`. Between the requirement and 8,192 MiB the executor is still
     given 8,192 MiB, one deep-learning task at a time, and that is now said: `scheduling.executor_memory_floored`, and a
     progress line.
   - *Emulation record.* The run record's `scheduling` holds what the engine and the images say, read by `docker info`
     (`Architecture`) or `podman info` (`host.arch`) and `image inspect` (`Os/Architecture`), never from the host, so a
     remote engine is described by itself: `engine_architecture`, `image_platforms`, `emulated` and `emulated_images`
     (data dictionary §0d). On Apple silicon the member images (linux/amd64 only, `INTERPROSCAN_IMAGE_PLATFORM`) run in an
     arm64 VM and the record says `emulated: true` (13 of 13 images on the author's host; DeepTMHMM2 took 5.4 to 6.3 s per
     protein that way, item 7). The summary of `localization` repeats it (`interproscan.container`, and per member
     `image_platform` and `emulated`); a record written before T482 has none of it and the summary says `recorded: false`.
   - *Full-length check (C21).* DeepTMHMM2 writes a record to InterProScan's result only for a protein it calls a membrane
     protein (`PARSE_DEEPTMHMM2` drops the inside and outside segments of the others and a protein with no segment left
     has no match), so a protein it never predicted reads as one with no transmembrane segment. The pinned image's code
     (`deeptmhmm2_predictor` 0.1.0, `main.py`, `utils/esm_embed.py`) writes, per input sequence, `segments` (`[name, start, end]`,
     1-based and inclusive from residue 1) and a `topology_string` of one letter a residue, and embeds a sequence over 1,022
     residues in chunks of 1,022 tokens, so a PKS or NRPS of 8,515 residues is predicted whole by design; a failing protein
     fails its task and the run (`errorStrategy`), so a protein left out is not expected. The run does not rely on it:
     `run_interproscan_on_proteins` reads the raw `predictions.json` of every `RUN_DEEPTMHMM2_CPU` task (renamed
     `deeptmhmm2.json` in the task directory, before Nextflow's directories are removed), keeps their records unchanged
     as `deeptmhmm2_predictions.json` beside the outputs, and checks every protein sent, found by InterProScan's own
     id (the upper-case MD5 of its sequence, the `md5` of each result): its segments must run from residue 1 to the protein's
     length with no gap and its topology string must have that length (`interproscan.deeptmhmm2_prediction_problem`).
     The result is `results.deeptmhmm2` of the run's record, with the longest protein and its verdict; the assembled run
     of the scope judges the scope's proteins from each chunk's kept file (`status` `full_length`, `not_full_length`,
     `partly_checked`, `not_recorded` for a chunk made before the card, `not_run`). A protein with no full-length topology
     is named (with its genes) in the summary of `localization` and in a note of the report, and the run goes on. The run's
     record names every such protein (`not_full_length`, the first 200 with their genes, and `not_full_length_rest`, the others:
     `md5`, `length`, `problem`), and card T501 made the gene's `tm_count` "not assessed" with a flag (§14, item 10, and §6.2 P7).
   - *SignalP mode (C02).* The model mode is `TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"]` (`fast`, the distilled model;
     `slow-sequential`, the full model run sequentially, needs `ensemble_model_signalp6.pt` in the licensed copy; `slow`
     is not offered, more than 14 GB of RAM). `funsuite setup` writes it into `licensed.conf`, the pre-flight compares that file
     with it and refuses a mode the installed copy cannot run, the run record names it (`tool_version.licensed`), and so does
     the cache key (the `licensed` entry of `describe`'s parameters, already there before T482): with the default `fast`
     every cache key is what it was, and Af293's cached chunks (`3f843dcc...`) are served with no InterProScan task. The tool
     run of `SignalP` records the command InterProScan's module runs, with that mode, and the summary the mode.
10. **The one patched file, said in the report (T488, annotation pack of 2026-10-28, comparison row A01).** The run uses the
    same software and data as the *R. edulis* annotation (InterProScan 6.0.3.0, InterPro 110.0, `--goterms --pathways
    --formats json,tsv`, offline), with **one file that is not the release's**: `bin/treegrafter.py` of upstream commit
    `3c7942b` ("Fix panther alignment width", pull request #360 of `ebi-pf-team/interproscan6`), which `funsuite setup`
    puts in place of the release's own script (item 6, card T343). A report that names only "InterProScan 6.0.3.0" would
    take it for the tagged release alone, so the annotator's summary carries `unreleased_patch` (from the run's own record,
    `tool_version.treegrafter_script_sha256`, so a cached run says the same; `null` when the run used the release's script
    or its record names none): `base_release` `6.0.3.0`, `status` `unreleased upstream patch`, `file`, `commit`,
    `pull_request`, `sha256`, `license`, `replaces_sha256` (the release's script) and a `statement`, which the run's log
    line repeats. `interproscan.treegrafter_patch` makes it. **The release check** (do it at each InterProScan release,
    and when pull request #360 moves): fetch `bin/treegrafter.py` at the new tag and compare its sha256 with
    `interproscan.TREEGRAFTER_FIX_SHA256` (`660ae901…`, the fix) and `TREEGRAFTER_DEFECT_SHA256` (`bf30c68a…`, the release's
    script up to 6.0.3.0); when a tag holds the fix, drop the replacement, the `treegrafter_script` entry of the cache key
    and this statement together. *Checked 2026-10-29*: the newest tag is 6.0.3.0 (2026-10-15) and its script is `bf30c68a…`;
    pull request #360 is open (7 commits, head `67ba715`), and its head file is byte for byte the pinned one.

11. **How the run is scheduled (T591, the user's request of 2026-10-30: "verify interproscan call to check if embedded tools are running
    in parallel mode and using all cores. adjust parameters to ensure that interproscan run as fast as possible").** InterProScan 6's
    `--max-workers N` is the number of tasks the local executor runs at once and `--cpus N` the threads of **one** task (upstream's
    `docs/options.md`, `docs/interproscan5.md`). Until T591 FunSuite passed both as the CPU count, and 6.0.3.0 gives every process of
    its `dynamic` label (Pfam, NCBIfam, PIRSF, PIRSR, SMART, HAMAP, PROSITE profiles, PANTHER, CATH-Gene3D and FunFam, SUPERFAMILY,
    MobiDB-lite, DeepTMHMM2, SignalP's parse ...) `params.cpus`, so each of them asked for the whole executor and **they ran one after
    the other**: the user's run on 27 proteins took 2,745 s, and the sum of its tasks' times is 2,631 s. Their threads were idle too:
    `hmmsearch --cpu 10` threads over blocks of 1,000 target sequences, and a chunk holds fewer, so every HMMER member ran at 97 to
    117 % CPU (the task's time is the parse of the member's HMM file, 2.2 GB for Pfam and 2.9 GB for NCBIfam, the same for 1 protein and
    for 1,000). Now `interproscan.scheduling_settings` gives `--max-workers` the run's CPUs, `--cpus` 1, and, in `funsuite_run.config`
    (`process { withName: ... { cpus = N } }`), more threads to the two members whose traces show they use them (DeepTMHMM2 730 to 830 %
    of 10, MobiDB-lite 700 to 810 %): DeepTMHMM2 half the CPUs (its tasks ask 8 GB, so about two run at once), MobiDB-lite two
    (`TOOL_DEFAULTS["interproscan_schedule"]`: `task_cpus`, `threaded_processes`, `sub_batch_size`;
    the schedule is in the run record's `scheduling`, data dictionary §0d). It is speed only: results are the same (below), so none of it
    is in the cache key (`describe` puts a sub-batch in it only when one is set, which none is by default), and a cached tree is served.
    *Measured* (the 27 proteins of Starship SSB000029.1, the user's run as the baseline; the host was saturated by other jobs during
    both new runs, load average 35 to 47 against about 9, so every task ran 1.5 to 2.2 times slower than in the baseline: Pfam 450 s
    against 242, Gene3D 852 against 623): 2,745 s (tasks one after the other) to **1,222 s** (`--max-workers 10 --cpus 1`, DeepTMHMM2
    4 threads, MobiDB-lite 2), a run whose critical path is now CATH-Gene3D then CATH-FunFam, which depend on each other (623 s + 182 s in
    the baseline's own times: about 3.3 times faster on a quiet host). `--subBatchSize 15`, which splits DeepTMHMM2 (3 proteins a task), PANTHER,
    CATH, SUPERFAMILY, MobiDB-lite and PRINTS into parallel tasks, took 1,443 s, slower (each split task pays the member's fixed
    cost), so it stays at the pipeline's 500. **Identical results**: both new runs' `interproscan.tsv` hold the baseline's 135 rows, and
    their JSON the same matches of every protein (the order of a protein's matches in the JSON list differs, as task completion order
    differs from run to run; the rows `interproscan_ingest` makes from them are identical, order included). PIRSF and PIRSR E-values did not
    move: `--batchSize` (5,000, which decides their target database, T332) is untouched. **The emulation**: all 14 member images are
    `linux/amd64` single-platform images (no arm64 build of any pinned tag exists) and run under Rosetta 2 on Apple silicon; one
    `hmmsearch` of Pfam on 1 protein, one thread, takes 229 to 303 s in `interpro/hmmer:3.3` (the HMM file in `/dev/shm`: still 229 s, so not
    I/O) and 20 s with a native arm64 HMMER 3.4, a factor of 11 to 15 that no scheduling removes (the run record says `emulated: true`).

12. **DeepTMHMM2 can be left out of the run (T655, the user's decision of 2026-11-01: "I will disable DeepTMHMM2 from this batch run").**
    Measured in the six-Starship pilot of the same day (Apple silicon, 10 CPUs, 32 GB, Docker), InterProScan is 60 to 85 % of every
    Starship run and its critical path is DeepTMHMM2 (`RUN_DEEPTMHMM2_CPU`): 1,546 s for 79 proteins (about 20 s a protein) at about 98 % of
    one CPU, while every other member finished within about 9 minutes. Its image is amd64-only and runs under Rosetta 2, and
    `dtm2 --threads 8` was *slower* than `--threads 1` (168 s against 130 s on the same 6 proteins), so no scheduling removes it (item 11).
    The switch is **on by default, so a run that does not use it is what it was**: `funsuite bgc-annotate --no-deeptmhmm2`,
    `bgc_annotate.deeptmhmm2.enabled: false` in the Snakemake config (a key of `CONFIG_SECTION_KEYS`; `_deeptmhmm2_switched_off` in
    `common.smk`; the rule passes `--no-deeptmhmm2`, and the `onstart` gate verifies InterProScan without it) and a web job's JSON boolean
    `deeptmhmm2` (`POST /api/pipeline/start`; on when absent, false only as a JSON boolean, anything else is a 400 as for `hitec` and
    `contp`; the launcher's box under the BGC Annotate options is ticked by default and sends `deeptmhmm2: false` only when unticked). It is an
    error to ask for it when `interproscan_ingest` is not among the annotators (`--annotators`, `tools.bgc_annotate`): there is no run to
    leave it out of. It reaches the annotator as `AnnotatorContext.options["deeptmhmm2"]` (the eggNOG-mapper `sensitive` mechanism, T594).
    *What changes.* `describe` asks for `interproscan.expected_applications(licensed, deeptmhmm2=False)`: every member installed but
    DeepTMHMM2 (SignalP-Euk and Phobius, when the user's copies are installed, are kept). The application list and the image digests are
    in the cache key (item 6), so the chunks of a run with DeepTMHMM2 are never served to one without it, and the reverse; nothing else of the
    key moves, and a run that leaves nothing out has the key it had. The run's record says why the member is absent: `members.not_run`
    holds `DEEPTMHMM2_LEFT_OUT_REASON` ("left out of this run at the user's request ..."), `parameters.left_out` names it (a key written
    **only** by such a run), `results.deeptmhmm2` is `not_run`, the summary's `members.DeepTMHMM2` is `not_run` with the same `why`, and
    `scheduling.engine_memory_required_mb` is `null`. **Its demands go with it** (T482, item 9): the pre-flight of every path
    (`check_tool_health("interproscan", deeptmhmm2=False)`, `ensure_tool_ready(..., deeptmhmm2=False)`, `preflight_check_tools(...,
    deeptmhmm2=False)`: the CLI, the web job and the Snakemake gate) checks the data, the images and the engine's memory of the other members
    alone, so a container engine with less than the 7,680 MiB (`deeptmhmm2_min_engine_memory_mb`) of a run with it is not refused; the
    launcher's availability answer carries the same check as `bgc_annotate_without_deeptmhmm2`, which the page follows while its box is
    unticked. A web job's `metadata.parameters.bgc_annotate.interproscan` lists the applications without it and gains
    `deeptmhmm2: {requested: false, reason}` (a job that leaves nothing out has no such key). The member is never left out silently: the
    memory of the engine (or, on a native install, of the host: item 13) does not decide it, only this switch. What is lost, and that it is said, is in §14.11. Since T657 a native Linux install runs DeepTMHMM2 too (item 13), so the switch means the same on every platform; with T306's Phobius (the user's licensed copy) a Linux run has a transmembrane source whichever of the two the user leaves out.

13. **Without containers (T656, the user's decision of 2026-11-02 for the EBC workstation: no root, no Docker access, no Podman or Apptainer, a full home disk: "no containers. interpro is linux native. just install it").**
    InterProScan 6's own documentation lists a container runtime as a requirement, so this is FunSuite's deployment, not upstream's documented one,
    and it is recorded as such everywhere (`execution: native`). The pipeline does not need the containers: without `-profile <engine>` Nextflow
    ignores each process's `container` directive and runs its script on the host, which finds its tool by name on `PATH` (the project's `bin/` is
    added by Nextflow itself). Every member image is therefore an installation problem, solved at `funsuite setup` by installing each tool at the version
    of upstream's own Dockerfile (`pipeline/modules/<member>/Dockerfile` and `docker/groovy.Dockerfile` at tag 6.0.3.0):
    `src/funsuite_bgc_np/interproscan_native.py` holds the one table (`NATIVE_TOOLS`: tool, version, origin, Dockerfile, programs, the probe that states
    the version; `PINNED_FILES`, `DOWNLOADS`), and `tests/test_interproscan_native.py` keeps `workflow/envs/interproscan_native.yaml`,
    `interproscan_signalp.yaml`, `interproscan_deeptmhmm2.yaml` and the two post-deploy scripts equal to it. *Where it is installed.* On Linux x86_64 `funsuite setup` does it by default (`--interproscan-engine`, default `auto`: an
    existing install keeps its execution, otherwise native on Linux x86_64 and the first usable container engine elsewhere; `native`, or a container
    engine, can be chosen on Linux; `native` on any other platform is a `ValueError` that names why, so macOS keeps the container route and its install
    record is not even rewritten). Three conda environments, created by setup's phase 1 only for a native install (`CondaEnvSpec.native_only`):
    `funsuite-interproscan-native` (`FUNSUITE_INTERPROSCAN_NATIVE_ENV`: HMMER 3.3, HMMER 2.3.2 as `hmmpfam`, EPA-ng 0.3.8, BLAST+ `rpsblast` 2.15.0, pftools
    3.2.12, perl, Biopython 1.83, Python 3.12, OpenJDK 17, zip, unzip, procps; and, by the post-deploy script, each pinned by size and sha256, cath-resolve-hits
    v0.16.10, RpsbProc, fingerPRINTScan, sfld_postprocess, ncoils 2.2.1 built with its own Makefile and gcc 13, idrpred 1.0.3 and Apache Groovy 4.0.27) and,
    only when the user's licensed SignalP 6 copy is installed, `funsuite-interproscan-signalp` (`FUNSUITE_INTERPROSCAN_SIGNALP_ENV`: the pip lines of the
    SignalP image on conda-forge's PyTorch 1.13.1, Python 3.8 because conda-forge has no PyTorch 1.13.1 for the image's 3.7) and, for every native install,
    `funsuite-interproscan-deeptmhmm2` (`FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV`, T657, below). The four files upstream serves
    unversioned (rpsbproc, fingerPRINTScan, sfld_postprocess) or as a release asset conda lacks (cath-resolve-hits; bioconda has 0.16.5) were compared byte
    for byte with the file inside the pinned image on 2026-11-02 and are the same; the programs conda installs are the Dockerfile's versions (HMMER 3.3 from
    source there, `rpsblast` 2.15.0 from NCBI's binary there). *What a launcher does.* Two executables need more than `PATH`: `groovy` (the module scripts
    `add-xrefs.groovy` and `select-repr-locations.groovy` pass the container path `/opt/interproscan6/lib` as groovy's classpath, where the groovy image
    keeps the pipeline's `lib/`; upstream's files are not edited, because the clone is shared with the container route, so the environment's `groovy` is
    a FunSuite launcher that maps that path to `FUNSUITE_INTERPROSCAN_LIB`, the clone's `lib/`, and starts Apache's own groovy with the environment's JDK) and
    `rpsbproc` (NCBI's executable links `libdw.so.1` and `libgomp.so.1` and has no RPATH: a launcher gives it the environment's `lib/`); `hmmpfam` is
    bioconda's `hmmpfam2` behind a symlink, the name the SMART module starts, and its `--cpu` is the threaded build's.
    *What a run does differently* (`interproscan.build_interproscan_command(engine="native")`, `interproscan_run_environment(..., scratch=out_dir)`,
    `run_config_text(..., signalp_bin=, deeptmhmm2_bin=)`; a container run is untouched): no `-profile`; `PATH` led by the native environment's `bin/`; no `PYTHONPATH` and no
    perl library variable of the caller's shell; `FUNSUITE_INTERPROSCAN_LIB`; Nextflow's home and temporary directory (`NXF_HOME`, `NXF_TEMP`, `TMPDIR`) and the cache
    directories the tools would put in `HOME` (`MPLCONFIGDIR`, `XDG_CACHE_HOME`) in
    `<run directory>/.funsuite_native/`, removed after the run, never in the user's `HOME` or `/tmp` (the EBC home disk is full: it is where a default
    Nextflow run keeps its home and plugin directory); the SignalP processes (`withName: 'RUN_SIGNALP_.*'`: `subworkflows/signalp` includes the module's two processes under the aliases `RUN_SIGNALP_CPU_EUK`, `RUN_SIGNALP_GPU_EUK` and the `_PROK` pair, and `withName` matches the alias) put the SignalP runtime's `bin/` first on their
    own `PATH` through a `beforeScript` of the run's Nextflow config, so no other process sees its `python`, and the DeepTMHMM2 processes
    (`withName: 'RUN_DEEPTMHMM2_.*'`: `RUN_DEEPTMHMM2_CPU` and `_GPU`) put theirs first the same way (T657); the executor's memory is the host's usable memory
    (T657, below: the smaller of the machine's and the cgroup's, floored at the 8 GiB a DeepTMHMM2 task asks, as an engine's is; before T657 it was not set), there is no `--network none` (nothing is downloaded at run time: the pipeline has no plugins, `NXF_OFFLINE` is set, and every
    data directory was installed by setup). *What the records say.* `funsuite_install.json` has `execution` (`native`; a record without the key is `container`, so
    every earlier install is unchanged), `container_engine` `null`, `images` `[]`, every application and a `native` section (the environments, each
    tool's version as it stated it, `deeptmhmm2` (T657), `not_installed`, empty since T657); a run's `<sample>_interproscan_run.json` has `tool_version.execution` `native`, `container_engine` `null`, `images` `{}`,
    `native` (a copy of the install's section) and `scheduling.emulated` `false` with `engine_architecture` the host's, the host's memory in `engine_memory_bytes` with `memory_source` (T657) and no container
    network; the localization annotator's `container` facts gain `execution` and its log says "native, no containers, x86_64, nothing emulated".
    *The pre-flight* (`interproscan.check_interproscan`, item `interproscan_native`; no image or engine item): the platform, the variable (naming the remedy as
    every helper variable does), each program of the members asked for at its pinned version (the probes the programs answer, the conda record of `pftools`,
    the Python distributions), the pinned files by size (by sha256 in `funsuite setup` and `--check-only`), the `groovy` launcher, the clone's `lib/` and, with
    SignalP-Euk, the SignalP runtime's packages at their pinned versions, with DeepTMHMM2 its runtime and the host's memory (below). Only the tools of the members a run asks for are checked.
    **DeepTMHMM2 runs natively (T657, the user's decisions of 2026-11-02 and 2026-11-04: a transmembrane source on Linux for the next release; free for
    academic use, README of `fteufel/DeepTMHMM2`, so no licensed tool: installed by default and not on T668's list).** InterProScan runs it in the 16.7 GB image
    `interpro/deeptmhmm2:0.1.0-ffccb76` (`modules/deeptmhmm2/Dockerfile` at 6.0.3.0): `python:3.12-slim`, `pip install torch==2.10.0` from the cu128 index,
    `git clone --branch add-threads-option https://github.com/matthiasblum/DeepTMHMM2` at commit `ffccb760dbfd25af978cf3ee0b4955b9f590d9b6`, `pip install .`
    (which pins `torch==2.10.0`, `biopython==1.86`, `fair-esm==2.0.0`, `tqdm==4.67.2`, `pandas==3.0.0`, `lightning==2.6.1`, `matplotlib==3.10.8` and
    `omegaconf==2.3.0`; pip resolved numpy 2.5.3, pytorch-lightning 2.6.6 and torchmetrics 1.9.0 beside them), the repository's ten checkpoints moved to
    `/opt/deeptmhmm2`, and a test run that left ESM-2 650M in `TORCH_HOME=/opt/torch`. The process runs `dtm2 --model-dir /opt/deeptmhmm2 --device cpu
    --threads ${task.cpus} --simplify-io <fasta> outdir`, then moves `outdir/predictions.json` to `deeptmhmm2.json`. *The native environment*
    `funsuite-interproscan-deeptmhmm2` (`workflow/envs/interproscan_deeptmhmm2.yaml` + `.post-deploy.sh`; the table is `interproscan_native.DEEPTMHMM2_PACKAGES`,
    `DEEPTMHMM2_SOURCE`, `ESM2_FILES`, `FAIR_ESM_WHEEL`) holds the same software: Python 3.12 and conda-forge's CPU PyTorch 2.10.0 (`cpu_mkl`) with the image's versions
    of the packages above; fair-esm 2.0.0 from PyPI's wheel (conda-forge's needs torch-scatter); the package's 18 modules, `pyproject.toml` and README fetched one file
    at a time from `raw.githubusercontent.com/fteufel/DeepTMHMM2/ffccb760.../` (the authors' repository holds that commit, merged by its pull request #3; the image's
    fork holds the same bytes, compared on 2026-11-04: not an archive, whose compression GitHub may change), and built with `pip install --no-deps
    --no-build-isolation --no-index` and `pip check` (which verifies the package's exact requirements against the environment); the ten checkpoints
    in `opt/deeptmhmm2/` and ESM-2 650M in `opt/torch/hub/checkpoints/`, all 30 installed files pinned by size and sha256 (the checkpoints and ESM-2 equal the image's by
    sha256; the ESM-2 pins equal ConTP's). The environment keeps its own 2.6 GB copy of ESM-2 650M: it is self-contained, as the image is, and the shared torch cache of the other
    tools is neither read nor changed. About 3 GB are downloaded and the environment takes 4.2 GB. *The launcher.* The module script passes the image's `/opt/deeptmhmm2`: upstream's file
    is not edited (the clone is shared with the container route), the environment's `dtm2` is a FunSuite launcher (not pip's console script) that maps that argument to
    the installed checkpoints, sets `TORCH_HOME` to `opt/torch` (fair-esm finds both ESM-2 files there and downloads nothing), bounds the OpenMP, MKL and OpenBLAS pools to
    `--threads` unless the caller set them (a task given N threads uses N on a shared host) and starts `deeptmhmm2_predictor.main:main` with the environment's interpreter in
    isolated mode. Only the DeepTMHMM2 processes put the environment first on their `PATH`. *The pre-flight* (`interproscan_native.deeptmhmm2_env_problems`, when DeepTMHMM2 is
    among the applications): the variable, the 12 distributions at their pinned versions and the package's own exact requirements (`tool_envs.unmet_requirements`), the 30 pinned
    files by size (by sha256 in `funsuite setup` and `--check-only`), the launcher's marker, and `dtm2 --help`, which starts the launcher and imports everything a run imports
    (PyTorch, fair-esm, Lightning, pandas, Biopython, Matplotlib and the package) without loading the weights. A run without DeepTMHMM2 (T655, item 12) checks none of it.
    *The memory check on a native install* (T482 asked for the engine's memory; `interproscan.native_memory_problem`): there is no engine, so the pre-flight reads what the
    process itself can use (`interproscan_native.host_memory`: the smaller of `MemTotal` in `/proc/meminfo` and the lowest cgroup limit above the process, cgroup v2 `memory.max`
    or v1 `memory.limit_in_bytes`, which is also what the JVM that runs Nextflow reports as the machine's memory) and compares it with **the same floor**,
    `deeptmhmm2_min_engine_memory_mb` (7,680 MiB). That number is DeepTMHMM2's measured peak (7.4 GB), a property of the task and not of how it is started, and one task asks
    Nextflow for 8 GiB (label `mem_high`), which Nextflow refuses on a smaller executor; a native run has no VM or daemon on top of it, so the floor is the more conservative
    reading, and a host below it is refused before the run starts, never started with DeepTMHMM2 silently left out (that changes the cache key and the data every later step reads),
    exactly as for an engine. It is a limit, not what is free at that moment: another user's jobs on a shared host are not predictable, and the answer must be the same when the
    pre-flight is repeated. A host that reports nothing is not judged (`engine_memory_bytes: null`). The executor's `memory` is the same number (floored at 8,192 MiB and then
    recorded as `executor_memory_floored`), and the record says where it was read (`scheduling.memory_source`). One run holds about two DeepTMHMM2 tasks at once (half the run's CPUs
    each, item 11), so a run in DeepTMHMM2's phase holds up to about 15 GB; twelve runs at once (the EBC batch) up to about 180 GB.
    *An install made by T656* lists one application fewer (no DeepTMHMM2): its pre-flight says the record does not list what is expected and asks for `funsuite setup --tools
    interproscan`, which creates the environment and rewrites the record and keeps the pipeline and the data.
    *Measured* (T656, 2026-11-02, a linux/amd64 `ubuntu:22.04` container on the Apple-silicon development host, 4 CPUs, run as an unprivileged user with
    no container engine; the clone and data of the Mac's install mounted read-only, SignalP 6 fast from the user's copy; native environments built by
    `funsuite setup --tools interproscan --interproscan-engine native`: about 4.5 minutes for the three environments (native 0.7, SignalP 1.6 and the
    Nextflow one 1.5 minutes, conda's downloads at their speed, the data already in place), 1 min 49 s with the environments there). The same six proteins (human CDK2, human insulin, human GSTP1, *S. cerevisiae* GCN4 and TDH1, *E. coli* RpsH: 1,151 residues, chosen
    for matches in many members), every installed member but DeepTMHMM2 (19, SignalP-Euk among them), through the container route (Docker, member images
    emulated, `execution` `container`) and the native route (`execution` `native`), both with the code of this card: **165 TSV rows and 18 analyses
    (AntiFam gave none) identical row for row** (the run date of the TSV masked), **the JSON identical** after order-insensitive normalisation, TreeGrafter's
    five PANTHER subfamilies the same, SignalP's peak memory 2.63 GB in both. Run times (1,863 s native, 1,430 s container) are not a comparison: both ran
    at once on a host shared with other work, the native one in a 4-CPU container on emulated x86-64. Native HMMER 3.3 (bioconda, built differently from the image's
    source build), `rpsblast` 2.15.0 (bioconda, not NCBI's binary), PyTorch 1.13.1 on Python 3.8 (not 3.7) and perl 5.32 (not 5.38) therefore gave the same
    matches here; a difference on other proteins would be a floating-point last digit of one of them and is for a later card to measure. A second native run of two proteins
    with SignalP-Euk, SMART and MobiDB-lite and the final code took 70 s and left no `~/.nextflow` and no Matplotlib cache in the home directory. Found
    by running it: SignalP's processes are the pipeline's aliases `RUN_SIGNALP_CPU_EUK`..., so the config's selector is `RUN_SIGNALP_.*` (the first selector,
    `RUN_SIGNALP_CPU|RUN_SIGNALP_GPU`, would have left SignalP without its `python`); bioconda's HMMER 2 names its programs `hmmpfam2`...; RpsbProc needs
    `libdw.so.1`; gcc 14 refuses ncoils's sources. Under Rosetta (Apple silicon, OrbStack) a Python process that starts many subprocesses can hang in `vfork`;
    the container's root environment had `subprocess._USE_VFORK = False` set in a `sitecustomize.py`, a property of that emulation and of nothing FunSuite does.
    *Measured for DeepTMHMM2* (T657, 2026-11-04, a linux/amd64 `ubuntu:22.04` container on the same Apple-silicon host, 4 CPUs, 7.75 GiB, run as an
    unprivileged user; x86 by Rosetta 2, so every time is an upper bound for a real CPU). **Setup path:** `mamba env create` of the spec 30 s (warm cache, 357 MB
    of conda packages), the post-deploy script 4 min (2.7 GB), `setup_envs.ensure_tool_env` on the spec (the named environment, the script and the recorded fingerprint) 131 s, and the script again 1 min on the same environment (every pinned file already complete: nothing is
    downloaded, the package is rebuilt and `pip check` passes); `interproscan.bootstrap_interproscan(engine_choice="native")` on a scratch install (the
    clone and data of the Mac's, read-only) 36 s including the sha256 of every pinned file (ESM-2's 2.6 GB among them) and `dtm2 --help` (2.8 s, 466 MiB);
    the record lists the 19 free members, `native.not_installed` `{}`, `table_version` 2 and the 12 packages with the version each stated;
    `check_interproscan_health` ready and `interproscan_deep_problems` empty. **`dtm2` against the image's `dtm2`** on the same proteins, both
    `--model-dir /opt/deeptmhmm2 --device cpu --threads 4 --simplify-io`: six *A. fumigatus* proteins of 76 to 558 residues (the localization fixture): native 39.2 s
    (5.25 s a protein), peak resident memory 5.55 GB; image 40.3 s (5.24 s), 5.98 GB; `predicted_topologies.3line`, `TMRs.gff3` and `membrane_types.tsv`
    byte-identical and `predictions.json` identical but for its own `metadata` timing record (start, end, total and average time). The 13 proteins of the dbCAN
    fixture (57 to 3,955 residues, so the long-sequence path of ESM-2 that cuts a sequence into chunks of 1,022): native 223.5 s, peak 5.57 GB; image 225.1 s, 5.99 GB; the
    13 prediction records identical (six `Globular + SP`, three `Alpha TM` and four `Globular`). **Through InterProScan's run function** (`run_interproscan_on_proteins`,
    DeepTMHMM2 alone, the six proteins, `--cpus 4` so two threads for its task): the native run 88 s (the DeepTMHMM2 task 59.0 s, peak 5.80 GB) and the container route on the Mac
    (Docker, the same code, `execution` `container`, the image emulated) 89 s (61.8 s, 6.18 GB): the six prediction records, the 49 TSV rows and the JSON (order-insensitive)
    identical, `results.deeptmhmm2` 6 of 6 full-length in both, and the native run's config carried the `beforeScript` of `RUN_DEEPTMHMM2_.*` and the host's memory
    (7,934 MiB, floored to 8,192, recorded). No `~/.nextflow` was written. **Not measured:** the speed on a real x86 CPU (the EBC host: `docs/linux_host.md` section 4.6 has the
    commands), a DeepTMHMM2 task of 100 proteins as the pipeline cuts them (the peak here is that of the largest of these runs, 5.6 GB; T482's 7.4 GB was measured on the container route
    and the floor stays), and a full `funsuite bgc-annotate` on a native install (the run function BGC Annotate calls was run, not the annotator).

## 13. The context ingest (`context_ingest`, T269)

The annotator `context_ingest` (`src/funsuite_bgc_np/bgc_annotate/context_ingest.py`) is a default one (decision 38) and
runs no tool. It reads one file, BGC Mining's consolidated report (`consolidated/fungi_bgc_consolidated.json`), and never a
tool's own output again: consolidation already read CoreFinder, BiG-SCAPE, the MIBiG search, FunBGCeX and starfish into
it. It turns what the report records about the consolidated BGCs and their genes (§1) into evidence rows, each with the
`method` its Step 1 source recorded (a value the report records without one gives no row and a warning, §3.3 rule 2).
Input files give identity only (decision 34): no row is read from an input annotation, and the fields below are tool
outputs consolidation recorded.

1. **The rows.**

   | Feature type | Level hint | From the consolidated report | Rows |
   |---|---|---|---|
   | `corefinder_gene_role` | E4 (ML, P3) | a gene's `origins` with `tool_name` `CoreFinder` and a `function` (the `corefinder_annotation` rule's run on the antiSMASH regions, read by consolidation as gene roles, T108), and `annotations.corefinder_function` (consolidation's own run of the BGC, `--run-corefinder`: `funsuite bgc-mining`, `consolidate --run-corefinder`, a web job), the same labels of a BGC no detector called (T611: its genes' `annotations` are written as for any BGC) | one per gene and CoreFinder label (`biosynthetic`, `biosynthetic-additional`, `transport`, `regulatory`, `other`): `feature_id` the label; `sources` name the way (`via`), the BGC, CoreFinder's input (`corefinder_input`: the antiSMASH region, or the consolidated BGC) and its product class, and `is_core` / `is_tailoring` where recorded. The two ways' labels of one gene by one CoreFinder are one row naming both. `biosynthetic` is an independent core vote (P10), never a miner's core call |
   | `corefinder_product_class` (**BGC**) | E4 | the `raw_class` of those CoreFinder records, or, for a BGC no detector called (the whole-sequence BGC of a Step 0 input), of the BGC's `metadata.corefinder_evidence` record, which keeps CoreFinder's answer as evidence only (T611: no `tool_predictions` entry, no class; the source says `evidence_only`) | one per BGC and product class, its `sources` naming each CoreFinder input and how many of the BGC's genes it labelled (with Step 0 the input is the whole sequence and the source says `scope` `whole_sequence`, T614) |
   | `miner_core_call` | E4 (f-BGM), E3 (icsbgc), E3 (FunBGCeX; `RiPP PP` E4) | the BGC's `tool_predictions`: f-BGM's `metadata.putative_core_enzyme` (gene → its core-enzyme labels; f-BGM's `CoreEnzymeIdentificationModel`, `src/model/fbgm/bgc_prediction.py` of the pinned clone), icsbgc's `metadata.core_genes` (the PF05141 anchor and its co-anchors) with the anchor scan's own `metadata.anchor_method` (`upstream:pyhmmer-PF05141@<version>`, not the record's `cassis.pl` method), FunBGCeX's `metadata.core_genes` with their classes in `metadata.core_labels` (T327: the proteins its `<genome>_analysis.csv` calls core inside the BGC's span; a class from its own core-enzyme profiles, `data/hmm/core/core.hmm`, and domain rules, `BGfinder.Core_extractor` / `CoreAnnotation.Annotation`, E3; `RiPP PP` from a signal-peptide model and a repeat search, `BGfinder.RiPPppFinder`, E4: funbgcex 1.0.1) | one per gene and label: `f-BGM:<label>` (`f-BGM:NRPS`), `icsbgc:Isocyanide`, `FunBGCeX:<class>` (`FunBGCeX:chimeric TS`); `sources`: the tool prediction, f-BGM's labels, icsbgc's `anchor` flag and `anchor_evalue`, FunBGCeX's classes of the gene and the prediction's `Core enzymes` (`raw_class`) |
   | `starship_captain` | E3 | `starfish_captains` | one for a candidate captain that is a gene of a consolidated BGC: an `existing` captain (starfish renamed metaeuk's model to the input gene it overlaps) whose `gene_id` is that gene's locus tag on the BGC's scaffold. `feature_id` `captain:<family>` (`captain:no_family_hit` without a family hit), the family's full-sequence bit score and E-value from `YRsuperfams.p1-512.hmm` (`db_version` `starfish-<version>`, pinned); qualifiers: the captain gene, its coordinates and strand as starfish gave them, `gene_origin`, `scope`, `boundary_method` (`not_computed`) and the policy (P5). Decision 36: nothing about an element, its cargo, its naves or a position inside one; the `sketch` neighbourhood is not copied. **T628 (board decision 72):** also a captain on a gene no BGC lists (`genes_outside_bgcs`, T614's scope: a Step 0 sequence's every protein is annotated), and, for a report that records the Starship components (`ConsolidatedSampleReport.starship_components`), the qualifiers `component_id`, `component_family`, `component_state` (`intact`, `disrupted`, `truncated`), `component_reasons`, `component_domain_coverage` and `component_lesions` (the call ids) of the component the gene is: evidence and a note of the gene's summary, never part of its name |
   | `starship_family_gene` | E3 | `starship_components` | **T628 (board decision 72, D6 and D7).** One row for each source that calls a gene of one of starfish's other five families on a Step 0 sequence (DUF3723, FRE, MYB, NLR, PLP): a starfish profile (`component_source` `starfish`, the component's starfish profile with its score and E-value) and a Pfam entry of the family (`pfam`) whose `domain_coverage` reaches `TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]` (the floor of a Pfam captain row, T621; a component with no gene, a remnant, has no row). `feature_id` `<family>:<source>`; the same `component_*` qualifiers as the captain row; a gene of a BGC or a gene outside every BGC alike. Reconciliation (P5) gives the gene the role `starship_machinery` (E2 when both sources agree, E3 from one) and P18's top rung names it (`Starship FRE (ferric reductase)`) |
   | `starship_cargo_position` | E5 (a position, `never_informs_level`) | the genes of the consolidated BGCs and `genes_outside_bgcs`, the input record and its length (Step 0's report), the `Starbase-Data` comment of the BGC Mining GenBank and `starfish_captains` | **T685 (board decision 79).** On a **Step 0 input only**, one row for each gene that is not starfish machinery (item 10): `feature_id` `cargo:<element id>:<locus tag>`, `method` `funsuite-heuristic:starship-cargo-position`, the element, the gene's place and distances to the record's two ends, its place against every captain, `assembly_accession`. A genome input gets none and the summary says why |
   | `captain_proximity` (**BGC**) | E5 (P5: context, never a role) | `mobilome.nearest_captain` | one per BGC with a captain within the report's `captain_max_distance_bp`: `feature_id` `captain:<gene>`, every field of the record as consolidation wrote it (distance, side, the captain's and the first gene's strands, `strand_relation`), the threshold in force, `boundary_method` `not_computed`. Read, never recomputed; `tool` `funsuite` (the method is `funsuite-heuristic:captain-proximity`) |
   | `starship_cargo_bgc` (**BGC**) | E5 (a position) | the same, with each BGC's envelope (`max_start`, `max_end`) and `whole_sequence` | **T685.** On a Step 0 input, one per consolidated BGC that shares a base with the element: `feature_id` `cargo:<element id>`, `method` `funsuite-heuristic:starship-cargo-bgc`, `containment` `contained` or `partial` with `overlap_fraction`, the distances, the place against every captain, `whole_sequence`. Never a detection |
   | `gcf_membership` (**BGC**) | E4 | the BGC's `tool_predictions[].metadata.gcf_id` and `metadata.bigscape` | one per BiG-SCAPE family a record of the BGC was put in (`feature_id` the family, `FAM_00001`): the records in it (`<tool>_<scaffold>_<id>`, as staged), the other consolidated BGCs with a record in the family, whether it is the BGC's `gcf_id`, the run's below-cutoff edges that touch the records, and the run's label, cutoff, classify mode and `mix` |
   | `mibig_hit` (**BGC**) | E4 | `mibig_top_hit` and each tool prediction's `metadata.mibig_hits[0]` | one per BGC for each accession it was ranked first for (T479, comparison row C16; until then only the top hit): `feature_id` `MIBiG:<accession>`, the hit's fields (description, compound, cluster type, similarity as the score, `kcb_similarity_percent`, hits, core-gene hits, scores, synteny genes) and, written by the consolidation beside antiSMASH's unchanged score, the coverage metrics, the one-to-one similarity and `label_eligible` / `label_reason` / `label_failed` / `label_flags` / `known_cluster` (§13.9; data dictionary §5, read, never recomputed), `top_hit` (whether this is the BGC's `mibig_top_hit`), `db` MIBiG with the hit's `data_version`, `source` (antiSMASH's KnownClusterBlast of the region, or consolidation's MIBiG search, `upstream:antismash-kcb-algorithm@8.0.4`, by the method) and the tool predictions whose search ranked it first (`tool_predictions_ranked_first`: an antiSMASH prediction records its first hit since T479). A hit that pairs no gene of the BGC (the prediction spans another part of a split BGC) is no row. Names only, never a structure (D4) |
   | `funbgcs_similar_bgc` (**BGC**) | E4 | `funbgcs_similar_bgc` | one per BGC with FunBGCeX's "Similar BGC": `feature_id` `FunBGCs:<accession>`, the metabolite, the similarity score (`funbgcex_similarity_score`), `db` FunBGCs `funbgcex-<version>` (pinned: the database FunBGCeX's package ships). Names only |

   **With Step 0 (T614)** CoreFinder reads each whole sequence (`docs/bgc_mining.md` §2.3), so its labels reach every gene of it: the genes of the
   BGCs (`annotations.corefinder_function` of each gene of a BGC) **and the genes no BGC lists** (`genes_outside_bgcs[].annotations`), read
   as `corefinder_gene_role` rows of the gene (an outside gene's row has `bgc_ids` empty and the source `{"via": "consolidation --run-corefinder",
   "scope": "sequence", "bgc": null, "evidence_only": true}`). Its product class is the **sequence's**, and each BGC takes it as a genome input's
   BGC takes its cluster's (the user's decision of 2026-10-31, "Yes, for detector BGCs"): a BGC a detector called has it as a `CoreFinder`
   entry of its `tool_predictions` (`metadata.scope` `whole_sequence`, `original_id` the sequence's id, the sequence's span) and so gets a
   `corefinder_product_class` row (E4) whose source says `scope` `whole_sequence` and `corefinder_input` the sequence, as do the
   `corefinder_gene_role` rows of its genes; the whole-sequence BGC (no detector) gets the row from its `corefinder_evidence` record, the
   source marked `evidence_only` as well as `whole_sequence`. The class is also in `metadata.corefinder.sequences` (data dictionary §1.N). The summary says so: `annotator_summaries.context_ingest.sources.corefinder`
   has `scope` `sequence`, `genes_labelled_outside_bgcs` and, for a run that was skipped (a sequence over the 127-CDS cap) or failed, its
   `consolidation_run` with the recorded reason; a skipped sequence gives no label, and every other annotator still annotates every protein.

2. **The core calls, measured** (spec §4.1 `miner_core_call`). The report records a gene as a core gene of a tool
   prediction in `tool_predictions[].metadata.core_genes` and in the gene's `origins` (`metadata.role` `core_enzyme`). Read
   per tool: f-BGM, icsbgc and FunBGCeX name genes, and are this annotator's; antiSMASH's are `antismash_harvest`'s
   (T267, from its JSON) and SMIPS's `interproscan_ingest`'s (T268, from its table); a `CASSIS` cluster's core gene is the
   anchor `cassis.pl` was given (SMIPS's or the user's), not a call of CASSIS; CoreFinder's labels are
   `corefinder_gene_role` rows. Until T327 **FunBGCeX's `core_genes` held its "Core enzymes" class label, never a gene**
   (`NRPS, chimeric TS`); consolidation now reads its per-protein calls from its `<genome>_analysis.csv`
   (`docs/bgc_mining.md` §2.1). A report written before T327 has no `core_labels` on its FunBGCeX predictions: no row is
   made from the label, and the summary (`funbgcex_core_calls_not_recorded`, the predictions) and a warning say so, as they
   do for a FunBGCeX run without its analysis file. A tool this table does not know whose prediction names a gene of the
   BGC as core is not ingested and is a warning, never a guess. P10 names antiSMASH's and SMIPS's calls; T279 counts
   icsbgc's as rule-based and f-BGM's as ML (T348, choice 7); FunBGCeX's count by class since T354 (decision 42, §6.2
   P10): its profile classes (E3) are rule-based calls and `RiPP PP` (E4) an ML vote, the split of the level hints above.
3. **CoreFinder's method in the report (a Step 1 change of T269).** The `corefinder_annotation` rule's labels reach the
   report as gene `origins`, which had no `method`; consolidation now copies each record's `method` onto the origins it
   makes (`ConsensusMerger._consolidate_genes`), and CoreFinder's parser reads the JSON summary's
   (`upstream:bgc-finder@<commit>`). A report written before carries none, and its CoreFinder labels give no row (the
   summary names the genes).
4. **A source the run did not have.** `reads_bgc_mining_tools` is empty: the consolidated report, which the `bgc_annotate`
   rule already waits for, holds every source, so the annotator runs in every run and web job and ingests what the report
   has. `metadata.annotator_summaries.context_ingest` says, per source (`corefinder`, `core_calls`, `bigscape`, `mibig`,
   `funbgcs`, `starfish`), what the report records (`core_calls`: the genes `ingested` per miner, the miners
   `read_by_another_annotator_or_not_a_call` and `not_read`, and `funbgcex_core_calls_not_recorded`, item 2): `ingested` with its counts, `not_run` with why (no CoreFinder label, no
   BiG-SCAPE run, no FunBGCeX or starfish run), a BiG-SCAPE run `skipped` with its reason, a CoreFinder run `skipped` or
   `failed` (a warning, with its message), the captains on a gene of the scope, those metaeuk predicted (a gene model the
   input does not have, so no gene of the scope) and those outside every BGC, and the BGCs with no family or no MIBiG hit
   (the report records a BGC's top hit, not whether the search ran for it). It also counts the rows per feature type.
5. **Provenance.** The tool run is `tool` `funsuite`, `tool_version` the package's (live), `inputs` the consolidated report (and, for a Step 0
   input whose element was read, Step 0's report and the BGC Mining GenBank, T685),
   and `databases` the ones the rows name (MIBiG, FunBGCs, the starfish family profiles). Each row's `tool` and
   `tool_version` are its method's (`upstream:bgc-finder@<commit>`, `upstream:big-scape@2.0.3`, `upstream:f-bgm@<commit>`,
   `upstream:funbgcex@<version>`, `upstream:starfish@<version>`, ...); a `funsuite-heuristic` row (the captain's proximity)
   says the version is this FunSuite's, the report recording none of the consolidation that computed it.
6. **Re-ingest.** The cache key holds the report's sha256, the ingest's version and the FunSuite version, so a run on an
   unchanged report reads the cache and writes the same bytes, and a new consolidation ingests again. For a Step 0 input it also holds what the cargo rows read
   beside the report (item 10: the sha256 of Step 0's report, the input record and its length, the hash of the Starbase comment, where the captains come from), so
   a changed Step 0 report or comment makes the rows again. `INGEST_VERSION` is 5 since T685: a tree annotated before is ingested once more, which runs no tool and
   takes a moment (it adds the two cargo feature types and, for a genome input, the one `starship_cargo` summary entry).
7. **Measured** (T269, Af293 chromosome 6, `NC_007199.1`: T268's tree, with CoreFinder run on its six antiSMASH regions
   by `funsuite corefinder` (776 s, 10.8 GB peak resident memory), the demo's starfish output of the same genome (three
   candidate captains) and `funsuite consolidate --run-corefinder --captain-max-distance-bp 100000` (826 s, CoreFinder
   again on the nine consolidated clusters), so both ways of CoreFinder and two captains within reach; then
   `funsuite bgc-annotate` with the three built annotators, 5.1 s and 664 MB of resident memory in all, `context_ingest`
   0.02 s of it): 176 gene rows on 173 of the 177 genes and 27 BGC rows on the nine BGCs. `corefinder_gene_role` 173 (126
   `other`, 32 `biosynthetic-additional`, 9 `biosynthetic`, 6 `transport`; the 164 genes both CoreFinder runs labelled,
   one on the antiSMASH region and one on the consolidated cluster, got the same label from both, one row each);
   `corefinder_product_class` 9 (NRP 4, Other 3, Polyketide 1, RiPP 1); `miner_core_call` 3 (f-BGM: AFUA_6G09660 NRPS,
   AFUA_6G13930 PKS, AFUA_6G13950 TC; icsbgc found no anchor on this chromosome; the report's antiSMASH and SMIPS core
   genes, 10 each, are the other two annotators', and FunBGCeX's name no gene); `gcf_membership` 7 on 6 BGCs (BiG-SCAPE
   2.0.3, cutoff 0.3: every family holds the records of one consolidated BGC only, so on one genome a family says which
   tools' records of a locus BiG-SCAPE grouped; BGC_007 has two, its `gcf_id` FAM_00005 and FAM_00004 with f-BGM's record;
   3 BGCs have none); `mibig_hit` 4 (all antiSMASH's own KnownClusterBlast hits, which consolidation prefers by
   similarity); `funbgcs_similar_bgc` 5; `captain_proximity` 2 (AFUA_6G09300 at 56,506 bp from BGC_007 and the
   metaeuk-predicted `tyr1` at 95,650 bp from BGC_008, both opposite to the first gene; with the default 1,000 bp there is
   none); `starship_captain` 0 (no captain is a gene of a BGC: AFUA_6G09300 and AFUA_6G10150 lie outside every BGC,
   `tyr1` is no input gene). A re-run read the cache and wrote the same bytes. The A/B of the consolidation (the base
   commit's code against this card's, on two copies of the tree, every run reused): the JSON reports differ only in the
   372 gene `origins` that now carry a `method` (CoreFinder 328, SMIPS 10, f-BGM 14, FunBGCeX 20; antiSMASH's tool
   predictions record no method, so neither do their origins), once the CoreFinder record's `core_genes` and
   `tailoring_genes`, which consolidation wrote in the order of a Python set until T328, are compared as sets; the TSV,
   GFF3 and GenBank exports are byte-identical.
8. **FunBGCeX's core calls, measured** (T327, 2026-10-21, the same chromosome; the A/B of `origin/main` `5769ba7` against
   T327 on card T279's tree, every annotator but `context_ingest` read from the cache, `PYTHONHASHSEED=0`; consolidation's
   side in `docs/bgc_mining.md` §2.1): `context_ingest` writes 190 gene rows instead of 176, the 14 new ones
   `miner_core_call` rows of FunBGCeX on its 14 core genes (13 E3, `AFUA_6G00690` `RiPP PP` E4), and its 22 BGC rows
   are the same but for BGC_007's `mibig_hit`, whose `tool_predictions_ranked_first` now also names FunBGCeX's `BGC8`
   (the MIBiG search scores its core genes since T327). Reconciliation (option A of card T354: no P10 vote): no gene changes
   role, class or level; the 14 genes count one support item more; `AFUA_6G00690` and `AFUA_6G06710`, the BGC_002 and
   BGC_004 genes only FunBGCeX calls core, are no longer edge genes and lose `membership_support_weak` (73 → 71). Twelve
   of the 14 already had an antiSMASH or SMIPS core call. *P10 by class* (T354, decision 42, option D; the A/B of T327
   `79eb752` against T354 on two copies of T327's annotated tree, every annotator from its cache, `PYTHONHASHSEED=0`, 6 s
   and 0.40 GB a side): one gene changes role, `AFUA_6G06710` (FunBGCeX `TC (SHC/OSC)` alone, BGC_004)
   `unknown_conserved` → `scaffold_biosynthesis` (E3) with `core_disagreement` (CoreFinder labels it `other`), so BGC_004
   counts one scaffold gene and its unknown fraction falls from 0.5 to 0.25; `AFUA_6G00690` (`RiPP PP` alone, BGC_002)
   keeps `unknown_conserved` and is flagged `core_ml_only`; no level changes (genes per role: `scaffold_biosynthesis` 12 →
   13, `unknown_conserved` 81 → 80; flags `core_disagreement` 5 → 6, `core_ml_only` 1 → 2, `membership_support_weak` 71).
   Of the other 12, 11 now name FunBGCeX's call beside antiSMASH's or SMIPS's where the core call is cited: the role's
   source in 10 summaries, the `core_disagreement` flags of `AFUA_6G00460`, `AFUA_6G07240`, `AFUA_6G13950` and
   `AFUA_6G13980` and FmqC's (`AFUA_6G12050`) P10 conflict, each with one more evidence id; FmqA (`AFUA_6G12080`), whose
   role comes from its characterized reference, is unchanged. The evidence tables are byte-identical, the reconciliation
   version moves with the policies' sha256, and the gene exports follow the summaries; a re-run wrote the same summaries
   and exports.

9. **MIBiG hits: eligibility, one-to-one similarity and the choice of the analogue** (T479, board decisions 56 and 58, comparison rows C14-C16).
   KnownClusterBlast's similarity (antiSMASH 8.0.4 `core.py:518-540`, and FunSuite's port) is
   `int(100 * |reference genes hit by ANY query| / |reference genes|)`: a gene hit twice counts once, but two reference genes hit by one query
   gene count twice, and a reference of one or two genes reads "100 %" from a single hit (MIBiG 4.0's KnownClusterBlast set holds 65 references of one
   gene and 53 of two). antiSMASH's number and score stay as they are; `consolidation/mibig_label.py` adds, beside them and from the hit's
   own recorded pairs (`synteny_genes`) and the reference's gene count (`ref_genes_total`, new in the hit record: `len(tags)`):
   the coverage metrics (`funsuite-heuristic:kcb-coverage`: `ref_genes_total`, `ref_genes_hit`, `query_genes_hit` / `query_genes_in_bgc`, `core_gene_hit`),
   the **one-to-one similarity** (`funsuite-heuristic:mibig-one-to-one`: a maximum bipartite matching, `scipy.sparse.csgraph.maximum_bipartite_matching`,
   Hopcroft and Karp 1973, doi:10.1137/0202019; `similarity_one_to_one`, `overcount`) and the **eligibility**
   (`funsuite-heuristic:mibig-label-eligibility`): `label_eligible` is `true` when the reference has at least `mibig_label_min_ref_genes` (3) genes, a core
   gene of the BGC is among the paired genes (`mibig_label_require_core_match`), the paired genes are at least `mibig_label_min_query_coverage` (0.20) of the
   genes of the BGC's **core extent** (T503, board decision 61, below; `mibig_label_query_coverage_basis` `core`) and the one-to-one similarity is at least
   `mibig_label_min_similarity_one_to_one` (0.50); `"borderline"` when it is exactly 0.50; `false`
   otherwise, with `label_reason` (`weak_small_reference` for the first three checks, decision 56; `below_one_to_one_floor`, decision 58) and the checks failed. For
   a RiPP reference whose core gene no query matched (a fungal RiPP's precursor is a short peptide) the core check is waived and the hit carries
   `ripp_core_rule_exempt`. The numbers are `TOOL_DEFAULTS["bgc_annotate"]` `mibig_label_*`, provisional, recorded in
   `metadata.mibig_label_rule` (rule version 2 since T503). The rule runs in **BGC Mining's consolidation** (`merger.judge_mibig_hits`), because Chemical Structure reads it from the
   consolidated report and never from BGC Annotate: each tool prediction's rank-1 hit is judged against the BGC's own genes, the BGC's `mibig_top_hit`
   is the hit that may name it with the highest KnownClusterBlast score (else the best one, as evidence, `label_eligible` `false`), and Chemical
   Structure's `analog_hit` lists no hit that may not (`structure_routing.analog_hits`; `chemical_structure_routing.md` §3.5). This annotator **reads** the
   verdicts into the rows above; the summary's `sources.mibig.known_cluster` groups the BGCs by `known_cluster` (decision 56): `curated_match` (the top hit
   may name the BGC), `weak_similarity` (it may not) and `no_reference_match` (no hit, and the consolidated report records that the MIBiG search ran;
   "No qualifying match in MIBiG <release> or FunBGCs. Absence of a match is not evidence of novelty ..."), apart from `not_assessed` (the search was
   skipped, or the report records none), `funbgcs_entry_only` (FunBGCeX names a FunBGCs entry, which this rule does not judge) and `not_recorded` (a report
   written before T479). `antismash_harvest` (§11) applies the same functions to every ranked KnownClusterBlast reference of a region for each BGC that holds
   it, with antiSMASH's `biosynthetic` CDS as the core genes. Measured on *A. fumigatus* Af293 (T479, 2026-10-28; fixtures in
   `tests/fixtures/mibig_label/`): of the 27 BGC top hits of the unsplit consolidation 14 pass the *R. edulis* rule (3 genes, 50 % one-to-one, a core gene)
   and a 15th (asperipin 2a, a RiPP, 2 of 4 genes) is borderline; with decision 56's query-coverage floor of 0.20 on the whole BGC it is 10 and the
   borderline one, because four clear hits (nidulanin A, fumiquinazoline A, hancockinone A, sartorypyrone A) cover 8 to 19 % of the 27 to 38 genes of their
   BGC (card T503); 0 of the 123 ranked entries of the genome count a gene twice. With the T443 part (c) split the 61 BGCs hold 29 hits (12 may name their BGC).

   **The query-coverage denominator is the core extent (T503, board decision 61, option B).** The floor of decision 56 was calibrated on *R. edulis*
   with antiSMASH regions as the denominator, which here is the envelope (the union of the tools' spans, 26 to 38 genes on Af293, since T443 part b the
   `ConsolidatedBGC.envelope`). The rule is now read over the genes of the BGC's **core extent** (`ConsolidatedBGC.core`: the genes the detectors agree on),
   and the number stays 0.20. The merger computes the core extent before the MIBiG analogue (`merger._build_bgc`), a hit records both counts
   (`query_genes_in_bgc` and `query_genes_in_core`, with `query_genes_hit` and `query_genes_hit_in_core`, and `query_coverage_basis` for the pair the floor was
   read on), and a BGC whose report records no core extent, or an empty one, is **not assessable** (`label_eligible` `null`): an empty core is never the
   envelope. `antismash_harvest` reads the same core extent from the consolidated report for the KnownClusterBlast rows it judges, and the MIBiG 5 side
   (item 13 below) reads the same denominator (`mibig_entry_query_coverage_basis` `core`; a test keeps the two constants equal). Measured on Af293 (the
   unsplit consolidation, 27 BGC top hits): **14 `true` and the borderline asperipin 2a on the core extent, against 10 and the borderline one on the
   envelope**; the four hits the envelope vetoed pass (nidulanin A: 3 of 8 core genes, 3 of 38 envelope genes; fumiquinazoline A: 5 of 5, 5 of 27; hancockinone A:
   5 of 19, 5 of 31; sartorypyrone A: 6 of 17, 6 of 31), none of the 12 that fail is lost to the coverage alone, and no BGC has an empty core. With the split (61
   BGCs) the 29 hits are 14 `true`, 1 `borderline` and 14 `false`. Chemical Classification gives no `mibig_chemical_class` from a hit with `label_eligible`
   `false` (`chemical_classification.mibig_class_of_hit`), the web words every BGC by its status (`web/src/utils/knownCluster.ts`) and the consolidation's
   exports say it in `mibig_known_cluster`. Chemical Structure's gate G3 (an iterative-NRPS signature, `chemical_structure_routing.md` §5.1) matches no hit with `label_eligible` `false` either (T524, the user's decision of 2026-10-29; `borderline` passes), so a hit that names nothing nominates nothing; on Af293 (53 BGCs, 61 with the split) no route changes.

10. **Starship cargo position** (T685, board decision 79; the virulence submodule, §32). Two context rows say where a gene, and where a predicted BGC, lies in the
    Starship element it is on. **A cargo row is a position: it is `genomic_context` at E5, both feature types are in the policies' `never_informs_level`, and no
    role, class, level, flag or conflict reads one** (`tests/test_starship_cargo.py` reconciles the same tree with and without the rows and compares every gene and every
    BGC summary). It records how the gene sits in the element and nothing about what it does or how it arrived there.

    *What FunSuite can delimit.* starfish delimits an element only against empty insertion sites in other genomes, so a run on one genome delimits none
    (`StarfishCaptain.boundaries` is `None`; the `sketch` neighbourhood is never a boundary). Therefore:

    * **Step 0 input** (`metadata.input_from_step` `gene_prediction`): the **input record is the element**, as the person gave it. FunSuite delimits no boundary; the
      distances are to the two ends of the record and every row says so (`boundary_basis` `input_record_ends`, `element_basis`). Its identity is the
      `##Starbase-Data##` comment of the input when it has one (`starship.parse_starbase_comment`: the accession is `element_id`, `Family` is `element_family`, with
      `Navis`, `Haplotype` and `StarshipID`; a value Starbase writes as `not recorded` is `null`; Starbase's boundary rows are all kept, none is canonical, Starbase
      OQ-004, and only their count and whether one spans the record are recorded), else the record id (`element_id_source` `input_record`, `element_family` `null`).
      Starfish's own family call is a captain's (`captain_families`, the YR profile of each captain) and is never written as the element's family.
    * **Genome input**: **not assessable.** No row is written and `metadata.annotator_summaries.context_ingest.sources.starship_cargo` is
      `{"status": "not_assessable", "input": "genome", "why": ...}` with the one sentence of `starship_cargo.GENOME_NOT_ASSESSABLE`. The absence of a row is never "not
      cargo", and it is no warning (a property of the input, not a problem of the run). A Step 0 input whose element cannot be read (Step 0's report missing, unreadable or not
      the one BGC Mining read) is also `not_assessable`, with the reason, and that one is a warning of the run.

    *The gene row* (`starship_cargo_position`, one for each gene of the consolidated BGCs and of `genes_outside_bgcs` that is **not machinery**). `feature_id`
    `cargo:<element id>:<locus tag>`; `qualifiers`: the element (`element_id`, `element_id_source`, `element_family`, `element_family_source`, `element_navis`,
    `element_haplotype`, `starbase_starship_id`, `starbase_release`, `element_start`, `element_end`, `element_length_bp`, `element_basis`, `boundary_basis`,
    `starbase_boundary_rows`, `starbase_boundary_row_equals_record`), the anchor of the claim (below), the gene (`contig`, `gene_start`, `gene_end`, `gene_strand`:
    `null` when the strand is not recorded), `distance_to_element_start_bp` and `distance_to_element_end_bp` (the bases of the element before and after the gene; signed,
    negative when the feature reaches past that end), `captain_positions` (the place against **every** captain, below), `captains_from` (`step0` or `bgc_mining`, as
    `starship.captains_of` says), `captain_families`, `machinery` (`false`), `rule_version` and `policy`. A row belongs to a protein, so it names its gene by `locus_tags`
    and a reader takes a gene's own row by that list (two loci that carry one protein have a row each, and the table lists both rows at both loci).

    *The BGC row* (`starship_cargo_bgc`, BGC scope, one for each consolidated BGC that shares a base with the element). `feature_id` `cargo:<element id>`;
    `qualifiers`: the same element and anchor, `bgc_id`, `bgc_start`, `bgc_end` (the envelope, the union of its tools' predictions: `bgc_extent_basis`),
    **`containment`** (`contained` when the whole extent lies in the element, `partial` otherwise, with `overlap_bp` and `overlap_fraction`; **never rounded to
    "inside"**: a BGC that crosses an edge is another observation from one the element holds whole), the two distances, `captain_positions` and **`whole_sequence`**
    (`true` for the BGC a Step 0 run made of the whole sequence because no tool called one, T589: it is trivially `contained` and is **no detection**; `false`
    otherwise). On a Step 0 input every BGC is `contained` (the record holds every gene); `partial` is the general rule, kept for an element with real boundaries
    and exercised by a BGC whose extent reaches past the record. A BGC on another record than the input has no row and is listed in `bgcs_off_the_element`.

    *The captain's place.* Every starfish YR call is a captain and none is *the* captain (T628, board decision 72): `captain_positions` lists the place of the feature
    against each one on the record, in coordinate order: `distance_bp` (`0` on overlap or contact, else the gap), `side` (`overlaps`, `3prime` when the feature lies
    downstream of the captain on the captain's own strand, else `5prime`: the words of `CaptainProximity.bgc_side`, kept equal by a test), `record_side` (`left`,
    `right` or `overlaps`) and, for a gene, `strand_relation` (`same` or `opposite`; `undetermined` when a strand is not recorded, never forward; `null` for a BGC).

    *Machinery is not cargo.* A gene that is a starfish captain, a Pfam captain-family candidate, a gene of any of the six family loci (`starship_components`, in whatever
    state and at whatever domain coverage) or another model that overlaps such a locus gets no cargo row; the first three have their own role `starship_machinery` and
    rows (`starship_captain`, `starship_family_gene`). A gene with family evidence under the coverage floor has no machinery row (so no role) and no cargo row either: a
    cargo row says the gene is not machinery, and that is not known for it. The summary lists the genes left out by reason (`machinery_genes_left_out`) and those with
    family evidence and no machinery row (`machinery_evidence_without_a_machinery_row`).

    *The anchor of the claim* (effector_review.md §9.3 implication 3: Starships vary among isolates of one nominal reference strain, so a claim about cargo is anchored to
    the sequence analysed and never to the species). `assembly_accession` is the accession of **the sequence that was analysed**, the input record, and
    `assembly_accession_basis` says so (`input_record`); `input_sequence_sha256` is Step 0's hash of its bases. `host_assembly` is a different fact: the comment's
    `Host-Assembly` as Starbase records it, the assembly the Starship was cut from and not analysed here (`host_assembly_basis` `starbase_comment`,
    `host_assembly_is_insdc` whether it is a `GCA_` / `GCF_` accession; a portal name is kept as written and not turned into one). Neither is invented; without a comment
    `host_assembly` is `null` and its basis `not_recorded`. The `DBLINK Assembly:` line is not read.

    *What a position does not establish* (`effector_review.md` §9.2; the limits travel with the code in `starship_cargo.POSITION_POLICY` and in every row's `policy`):

    * That Starship cargo is **enriched** for effectors or virulence factors as a general rule. The documented cases are individual elements; the *A. fumigatus*
      result (519 strains, 20 Starships, Gluck-Thaler et al. 2025, *mBio*, doi:10.1128/mbio.01092-25) is that cargo is functionally diverse and *includes*
      virulence factors and biosynthetic gene clusters, which is weaker than enrichment.
    * That being cargo is evidence a gene **is** a virulence factor. A cargo row is evidence about *where the gene sits*, not about what it does; ToxA's function was
      established by wheat pathology independently of the transposon work.
    * That a transfer between organisms of a given gene occurred, **from a single assembly.** Every inference of that kind in the cited work compares several
      assemblies, usually long-read, with flanking non-coding sequence; a single-sequence Step 0 run cannot support it.

    The legitimate claim is conjunctive and positional: *"the gene lies within this Starship element and, independently, carries virulence evidence of class Y at
    level Z"* (the sentence is T686's, built: §32.11). For a Starship-borne BGC of a human-pathogenic fungus such as *Aspergillus fumigatus*, the virulence statement for the locus comes from the
    metabolite, FunSuite's own Steps 1-5 output, not from an effector predictor. `tests/test_starship_cargo.py` scans every string a row and the module write, and every
    source file of the package and the web, for the three phrases the review forbids.

## 14. The localization annotator (`localization`, T275)

The annotator `localization` (`src/funsuite_bgc_np/bgc_annotate/localization.py`) is a default one (decision 38). It says
where a protein of the consolidated BGCs (§1) goes, never what it does: its rows are hints, never a role, and never raise a
gene's level on their own (§5 rule 1, P3). It has three sources, and the report records one tool run for each tool
(§3.4): `SignalP`, `DeepTMHMM2`, `Phobius`, `funsuite` (the rules), `DeepLoc` and, since T681, `TargetP` (item 12).

1. **The InterProScan run's localization members** (decision 41; read, never run again). The run is the one
   `interproscan_ingest` makes of the scope's proteins earlier in the same BGC Annotate run (§12.1,
   `bgc_annotate/interproscan/`), handed over by the runner (`AnnotatorContext.runs`): a run that did not finish, whose
   JSON was changed after it or that lacks a protein of the scope fails the annotator, and so does `interproscan_ingest`
   not having made it in this run (its own tool run says why). The JSON is streamed one result at a time. The sources are
   the members §4.1 names, each mapped by its signature accessions as InterProScan 6.0.3.0's own parsers write them
   (`modules/signalp`, `modules/deeptmhmm2`, `modules/phobius` of the pinned release):

   | Member (tool) | `signal_peptide` | `tm_topology` |
   |---|---|---|
   | SignalP-Euk (`SignalP`, fast; only with the user's licensed copy, chosen at setup, decisions 39, 40 and 77, T668) | every `SignalP-<type>` (`SignalP-Sec-SPI` ...), `score` the probability SignalP 6 gives the signal peptide (its GFF3 score, which InterProScan keeps), `score_kind` `probability` | none |
   | DeepTMHMM2 (`DeepTMHMM2`, the default set, decision 40) | `SIGNAL_PEPTIDE` | `TM_HELIX`, `TM_BETA`, `REENTRANT`, `INTERFACIAL`, `INSIDE`, `OUTSIDE` (written by InterProScan for a membrane protein only) and `TRANSIT_PEPTIDE` (a segment of its topology; DeepTMHMM2's README names no organelle for it) |
   | Phobius (`Phobius`; only when the user chose it at setup and installed their licensed copy, decisions 77 and 78, cards T306 and T668) | `SIGNAL_PEPTIDE` and its `SIGNAL_PEPTIDE_N_REGION`, `_H_REGION`, `_C_REGION` | `TRANSMEMBRANE`, `CYTOPLASMIC_DOMAIN`, `NON_CYTOPLASMIC_DOMAIN` |

   **Phobius (card T306, decision 77; the user's choice at setup since T668)** is installed by `funsuite setup --tools phobius,interproscan --licensed-package phobius=<dir>` from the
   user's own copy (`docs/third_party_licenses.md` §3.8; `phobius.py`): InterProScan's `licensed.conf` then names `params.appsConfig.phobius.dir`
   and the member joins the run (`Phobius`, library release `1.01` whatever the copy states). It is the TM source behind DeepTMHMM2 in
   `tm_count_sources`: a run with `--no-deeptmhmm2`, or a protein DeepTMHMM2 gave no full-length topology, reads Phobius's helices. Measured
   on five proteins of Af293 chromosome 6 (container route): the twelve-helix transporter `AFUA_6G13780` got **eight** `TRANSMEMBRANE` rows
   (DeepTMHMM2: twelve), `AFUA_6G14060` a signal peptide with its N-, H- and C-regions plus one helix, and two soluble proteins no row at
   all; so Phobius's `tm_count` can undercount a multi-helix protein, and the transmembrane/soluble call it feeds to P7 is unaffected.
   **A protein InterProScan does not give Phobius** (a `B`, `J`, `O` or `Z`, or a character outside its protein alphabet: `WRITE_FASTA` of the
   release) has no Phobius match either, which reads as "no helix and no signal peptide"; the run's record lists such proteins
   (`results.phobius`, `proteins_not_given`) and no row says so yet (a protein's translation from a CDS holds none of those letters; if
   one ever does, give Phobius the DeepTMHMM2 treatment of §12.9: a `tm_topology_check` row and a `not_assessed_feature_type`).

   One row per location: `feature_id` `<tool>:<accession>` (`DeepTMHMM2:TM_HELIX`), `q_start`/`q_end` the location,
   `tool` the member's tool and `tool_version` its release as the JSON gives it (`signatureLibraryRelease`; the tag of
   the image the run's record pinned when the member matched nothing in the whole run, `version_source` `pinned`),
   `method` `upstream:<tool>@<release>` (`upstream:deeptmhmm2@0.1.0`), level hint E3 (§5 rule 1), and the qualifiers
   `source` `interproscan6`, `interproscan_version`, `member`, `library`, `signature_name`, `signature_description`,
   `model` (InterProScan's `model-ac`, `SignalP_fast_eukarya`) and `fragments` of a discontinuous location. An accession
   of a source this table does not map (a later release's) gives no row and a warning naming it. **TMbed**, InterProScan's
   other topology predictor, is not run (decision 41, card T329: item 8; `interproscan.NOT_OFFERED`, so the run's record
   lists it among the members not run, with why); a TMbed match found in a run's JSON would be counted in the summary
   (`other_localization_members`) and give no row anywhere, like DeepTMHMM 1.0's or SignalP-Prok's. **A member the run
   did not have** (the record's `members.not_run`: a licensed member whose copy is not installed) is a `not_requested`
   tool run whose reason is the record's, and gives no row: nothing is made up for it.
2. **The peroxisomal-signal rules** (`tool` `funsuite`, `tool_version` the package's, level hint E4,
   `rule_based_inference`), on every protein of the scope. PTS1 (`funsuite-heuristic:pts1`): the C-terminal tripeptide
   `[SAC][KRH][LM]` (after the terminal `*` the sequence key removes), one row `PTS1:<tripeptide>` at its three residues.
   PTS2 (`funsuite-heuristic:pts2`): every nonapeptide `[RK][LVI].{5}[HQ][LAF]` lying wholly within residues 1-30, one row
   `PTS2:<nonapeptide>` each. The qualifiers give the rule, the motif, the window and `classical_consensus`: whether the
   motif is also the consensus the literature states without the rule's extension (PTS1 `[SAC][KRH]L`, Gould et al. 1989;
   PTS2 `[RK][LVI].{5}[HQ][LA]`, the canonical consensus), with the citation (§9, card T330).
3. **DeepLoc 2.1** (decision 40; the user's licensed copy, T293; the user's choice at setup, T668). Not chosen (the user left it out at
   `funsuite setup`, or no choice is recorded and no copy is installed): the pre-flight says `deeploc2: not chosen at setup ...` and the run goes on;
   the `DeepLoc` tool run is `not_requested` with that reason and no row is made. Chosen: the pre-flight verifies it
   (`check_deeploc2_health`, an installed copy that is not ready stops the run, nothing is downloaded), and the annotator
   runs upstream's Fast model through `deeploc2.DeepLoc2Driver` (T293: one process of the `funsuite-deeploc2`
   environment calling upstream's own `DeepLoc2.deeploc2.main`, ESM-1b loaded once, no network) on the
   proteins of each chunk of the runner (500 proteins a chunk; chunks run one after the other with every CPU of the run;
   the step's time limit, `timeouts.bgc_annotate`, bounds the driver), each protein named by its sequence key. Upstream's
   own table is kept unchanged as `raw/localization/<chunk>/deeploc2_results.csv` (§2.1). Rows: one per localization and
   one per membrane type upstream called (its own thresholds, and its fallback to the label with the largest margin when
   none passes: every protein has at least one of each), `feature_id` `DeepLoc:<label>` (`DeepLoc:Cell_membrane`) and
   `DeepLoc:membrane_type:<label>`, `score` its probability (`probability`), `tool` `DeepLoc`, `tool_version` the version
   the installed copy states (`2.1`, `version_source` `pinned`: DeepLoc prints none), `method` `upstream:deeploc@2.1`,
   level hint E4; the qualifiers hold `call` (`localization` or `membrane_type`), every localization and membrane-type
   probability, the localizations, membrane types and **sorting signals** upstream called (the signals are recorded
   here, not as rows: they carry no probability), the model, the embedding, the sequence length, the residues the Fast
   model read and, for a protein longer than 1022 residues, `clipped` (upstream's `clip_middle`: its first and last 511).
   **Not applicable on fungi:** fungal cells have no plastid. A `Plastid` call is kept as DeepLoc wrote it, with
   `fungal_applicability` saying so and level hint E5; a chloroplast or thylakoid transit-peptide signal stays in
   `signals` and is listed in `signals_not_applicable_on_fungi` (T293 saw both on AFUA_6G12670).
4. **Cache and chunks.** The cache key (§2.1) holds what every protein's rows depend on and no change of the scope
   changes: InterProScan's release, the members the run's record says ran and did not, the rules, DeepLoc's state (not
   installed, or its version, the installed copy's manifest sha256, the ESM-1b files and the environment pins), this
   module's version and the FunSuite version. What a protein's rows read of the run is a digest per protein (T345): the
   sha256 of the rows its own result gives (its matches, their release and InterProScan's version, as this module reads
   them), kept with the chunk (§2.1), so the rows of the run follow the run, while DeepLoc 2.1, which reads the
   sequence alone, does not run again on a protein it read. Until T345 the key held the sha256 of the whole run's JSON
   and the releases met in it; since T316 that JSON is the run of the scope (§12.1), which a change of the scope
   rewrites, so one gene more or less annotated every protein again, DeepLoc included (335 s on the 177 proteins of
   Af293 chromosome 6, T278). Now a scope that gains a protein predicts that protein alone, one that loses a protein
   predicts none (the chunk keeps serving the others), and a protein whose own result changed (InterProScan run again
   on it) is annotated again, alone, DeepLoc included. A protein that leaves the scope and comes back is predicted
   again when no chunk kept it: a chunk that holds no protein of the scope is removed (§2.1, every annotator), so a
   protein added alone, in a chunk of its own, is gone once the scope drops it. A re-run with nothing changed runs no DeepLoc and writes the same
   bytes; a failed chunk fails the annotator (every tool that was to run is `failed`, no table is written) and keeps the
   chunks that succeeded, so the next run predicts only the others. Installing DeepLoc, another InterProScan release or
   member set, or another FunSuite version changes the key, and DeepLoc runs again on every protein (the first run of
   T345's code on a tree annotated before it too: the key changed). Measured in item 7.
5. **Coverage.** `metadata.annotator_summaries.localization`: the run (the members and deep-learning members run), each
   source (run or not and why, deep learning, version, its locations and proteins on the scope, the
   genes with its rows), the other localization members found in the JSON (counted, no row; none in a run since card
   T329, which stopped running TMbed), the accessions not mapped, the PTS hits
   (genes, classical and extended rows), DeepLoc (status, or why not; version, manifest sha256, proteins predicted now
   and from the cache, driver runs, wall time, the calls per localization, membrane type and signal, the calls not
   applicable on fungi and the clipped genes), and the rows per feature type and per tool.
6. **Wiring.** `reads_runs` `interproscan` (T316): `funsuite bgc-annotate --annotators` and the Snakemake parse refuse
   `localization` without `interproscan_ingest` in the same list; a config without `tools.bgc_annotate` and a web job run
   both. The rule declares no InterProScan input (the run is made in the same job).
   `optional_licensed_tools` `deeploc2`: `required_tools_for_step("bgc_annotate")` lists it only when it is installed
   (the CLI, the Snakemake `onstart` gate and the web pre-flight verify it then), and the CLI and the web job's log say it
   is not installed otherwise. The rule runs in the root environment; the driver reaches `funsuite-deeploc2` through
   `FUNSUITE_DEEPLOC2_ENV`.
7. **Measured** (T316 on the run of the BGC proteins: §12.8. Before decision 41, T275, Af293 chromosome 6, `NC_007199.1`: T269's tree, its 177 BGC genes, the genome-wide run of T256
   with every free member and SignalP 6; DeepLoc 2.1 from the user's copy, `funsuite bgc-annotate` with the four built
   annotators on 8 CPUs): 1,000 rows on all 177 genes, 538 `tm_topology` (46 genes), 416 `subcellular_location` (177),
   43 `signal_peptide` (24) and 3 `peroxisomal_signal`; by tool SignalP 21 rows on 21 proteins, DeepTMHMM2 560 on 66,
   DeepLoc 416 on 177, the rules 3 (PTS1 SKL of AFUA_6G03540, PTS2 of AFUA_6G03480 and AFUA_6G11980, all three the
   classical consensus); Phobius `not_requested` (not installed: the T306 installer did not exist yet); TMbed's 243 locations on 56 proteins counted
   and given no row (TMbed still ran then: card T329, item 7). DeepLoc 2.1's calls: Cytoplasm 97, Nucleus 42,
   Extracellular 27, Endoplasmic reticulum 18, Cell membrane 14, Lysosome/Vacuole 10, Mitochondrion 9, Golgi apparatus 4, Peroxisome 3 genes; membrane types Soluble
   129, Transmembrane 41, Peripheral 19, Lipid anchor 3; no Plastid call (AFUA_6G12670, whose Plastid call T293 saw, is
   no BGC gene); 16 proteins longer than 1,022 residues. The step took 332 s, 325 s of them DeepLoc's one driver process
   (ESM-1b loaded once; T293 measured 55 s on 20 proteins), whose maximum resident set was 6.3 GB (the runner's own
   process 0.8 GB); the 177 answers are those of `funsuite deeploc2` on the same proteins. A re-run read every cache and
   wrote the same bytes (evidence tables and DeepLoc's table) in 5.3 s; the three other annotators' tables are
   byte-identical to T269's. On T256's two real runs of the 37-protein gliotoxin slice (every member, and
   `--skip-deep-learning`): 72 s each, DeepLoc's maximum resident set 9.8 and 10.6 GB (more than on the 177 proteins:
   the driver's peak varied from run to run, not with the number of proteins); without the deep-learning members SignalP and DeepTMHMM2 are
   `not_requested` with the record's reason and give no row, and the DeepLoc rows are byte-identical to the full run's;
   with DeepLoc not installed the pre-flight says so, its tool run is `not_requested` and the other rows are the full
   run's.
   *A change of the scope* (T345, 2026-10-21, the author's host, 10 CPUs shared with another session's test suite, load
   average 12 to 21): copies of T280's tree of `NC_007199.1` with every annotator cached (177 BGC proteins), the twelve
   default annotators, AFUA_6G13945 left out of BGC_009's genes and then put back. With the code before T345:
   DeepLoc 2.1 predicted 176 proteins (374 s; the step 380 s) and then 177 (406 s; 412 s). With T345's code, on a tree
   annotated before it (the key changed once): 176 (362 s; 371 s), then only the gene put back (1 protein, 14 s: one
   driver process, ESM-1b loaded once; the step 22 s); a third run without the gene predicted none (the step 7 s), and
   a fourth with it predicted it again (14 s; its one-protein chunk had served no protein of the third run's scope and
   was removed, item 4). InterProScan ran on no protein in any run (`interproscan_ingest` served from its cache), and
   every evidence table (14), derived table (3), export (12) and file of `bgc_annotate/interproscan/` (4) is byte for
   byte the base's on the same scope (and the whole-scope ones T280's tree's).
8. **TMbed against DeepTMHMM2: DeepTMHMM2 is kept, TMbed is not run** (decision 41, the user, 2026-10-20: "TMbed and
   DeepTMHMM2 are complementary or generate the same kind of output. If the output of both tools are complementary keep
   both, else keep just one and choose it by the best cost-benefit."; card T329, whose Outcome holds every number).
   Measured on both tools' own outputs as InterProScan 6.0.3.0 reports them (TMbed 1.0.2, DeepTMHMM2 0.1.0), Af293
   chromosome 6 (`NC_007199.1`): T256's genome-wide run (1,248 proteins, 1,245 distinct sequences) and T316's run of the
   177 BGC proteins; each tool's predictions of those 177 proteins are identical in the two runs, so every difference
   below is between the tools, not run-to-run noise.
   - *Complementary* was defined before the call: a tool complements the other when it reports a kind of output the
     other has no equivalent for, or when its own calls that the other lacks (proteins with a transmembrane segment,
     segments, signal peptides) reach 5 % of its calls of that kind and most of them are supported by an independent
     predictor (DeepLoc 2.1's membrane type, SignalP 6). Under 5 % a tool's own calls change at most one or two of the
     36 to 41 transmembrane proteins of a 177-protein scope, and these rows are E3 hints that never decide a role (§5
     rule 1).
   - *Kinds of output.* TMbed writes five: `Signal_peptide` and transmembrane helices and beta strands, each with its
     orientation (`TMhelix_in-to-out`, `TMhelix_out-to-in`, `TMbeta_*`). DeepTMHMM2 writes those (`SIGNAL_PEPTIDE`,
     `TM_HELIX`, `TM_BETA`; the orientation is its `INSIDE` / `OUTSIDE` regions) and three TMbed has none of:
     `REENTRANT`, `INTERFACIAL` and `TRANSIT_PEPTIDE`. Neither membrane type reaches FunSuite (DeepTMHMM2 predicts one,
     InterProScan's parser drops it; TMbed predicts none), nor a score.
   - *Agreement.* Genome-wide: a transmembrane segment on 223 proteins by both, 42 by DeepTMHMM2 only, 2 by TMbed only
     (the 177 BGC proteins: 35, 6, 1); the same number of segments on 182 of the 223 (82 %); 1,450 of TMbed's 1,473
     segments overlap one of DeepTMHMM2's 1,551 (98.4 %), with the same orientation on 1,409 (97.2 %) and a median
     boundary difference of 1 to 2 residues; the one beta barrel (AFUA_6G05110, Tom40/porin) has the same 19 strands in
     both. Signal peptides: 100 by both, 4 by TMbed only, none by DeepTMHMM2 only (BGC proteins: the same 22).
   - *What one finds that the other does not.* TMbed's own calls: 2 transmembrane proteins (0.9 % of its 225), neither
     supported by DeepLoc 2.1 (AFUA_6G00480, a 12-residue helix at the N terminus of a 107-residue protein; AFUA_6G04470,
     two lone 5- and 6-residue beta strands; both Soluble), 23 segments (1.6 %) and 4 signal peptides (3.8 %), three of
     them residues 1-5 before a helix and one (AFUA_6G00570) that SignalP 6 also calls. DeepTMHMM2's own: 42
     transmembrane proteins (15.8 % of its 265), 32 of them DeepLoc 2.1 "Transmembrane" (76 %; the BGC proteins: 5 of
     6), mostly single anchors near a terminus that TMbed misses (the ER-anchored cytochromes P450 AFUA_6G03090,
     AFUA_6G08460 and AFUA_6G14360, FAD monooxygenases, type II glycosyltransferases and mannosidases, Alg14), and 101
     segments (6.5 %), including helices it splits in two around one residue (39 such pairs). Under the definition
     DeepTMHMM2 complements TMbed and TMbed does not complement DeepTMHMM2: the outputs are not complementary.
   - *Cost* (Docker Desktop, linux/amd64 images under emulation): genome-wide TMbed 181 min and DeepTMHMM2 132 min of
     task time (8.7 and 6.3 s per protein; 699 and 501 CPU-minutes; peaks 7.7 and 7.4 GB); on the 177 BGC proteins 24
     and 16 min (8.1 and 5.4 s per protein; 219 and 122 CPU-minutes; peaks 7.75 and 6.99 GB); images 16.5 and 16.7 GB
     on disk. Licences: TMbed Apache-2.0; DeepTMHMM2 free for academic use (decision 40, flagged for decision 13's
     review), the one point in TMbed's favour.
   - *The call.* Keep DeepTMHMM2: cheaper (TMbed takes 1.4 to 1.5 times its time and 1.4 to 1.8 times its CPU), and
     richer (every kind TMbed reports plus three, and the extra calls an independent predictor supports). TMbed leaves
     the member set (`interproscan.NOT_OFFERED`, so a run's record says why); setup no longer pulls its image (one
     already pulled stays); BGC Annotate's InterProScan run is about 59 instead of 83 min of tasks on these 177
     proteins. Should decision 13's review exclude an academic-only member from the default set, TMbed is the licence-
     clean replacement, and these numbers are what it would lose.

9. **How the members ran and DeepTMHMM2's topologies** (T482, comparison rows C03, C21 and C02; §12.9). The tool runs of `SignalP` and
   `DeepTMHMM2` record the command InterProScan's modules run in the member's container (`modules/signalp/main.nf`,
   `modules/deeptmhmm2/main.nf` of the pinned release; `<chunk>` stands for each task's batch FASTA), with SignalP's model
   mode and the thread count of the run that was read. The summary adds `interproscan.container` (the engine, its architecture
   and memory, the executor's memory and whether it was raised, the memory the pre-flight required, `emulated`,
   `emulated_images`; `recorded: false` for a run made before T482) and, for a member that ran, `image`, `image_platform`,
   `emulated`, SignalP's `mode` and DeepTMHMM2's `full_length_check` (the run record's `results.deeptmhmm2`: `status`, the
   counts, the longest protein, the first 20 proteins and genes with no full-length topology, each chunk's state). Proteins
   with no full-length topology, or a check that could not be made in a run of this card, are a note of the report
   (`bgc_annotate_warnings`); a run made before the card is `not_recorded` and warns nothing. The rows are DeepTMHMM2's own
   matches, unchanged, plus (T481, item 10) one `tm_topology_check` row for each protein the check names, which the
   secretion class and `tm_count` read as "not assessed" (T501, §6.2 P7). On Af293's cached tree (cloned;
   1,065 proteins, 998 with InterProScan rows) the annotator re-reads its caches in 37 s with no InterProScan, `smips.pl` or DeepLoc
   run, the evidence tables and the cache directories byte-identical to the base's.

10. **Where a protein goes, as far as it is known: the secretion class, ER retention and the GPI proxy** (T481, annotation pack of
    2026-10-28, board decision 58 (U1, U6); comparison rows C04 to C10; policies 1.13.0, vocabulary 1.9.0). DeepLoc 2.1 stays on its
    Fast model (U6: the Accurate model's ProtT5-XL encoder is 11,275,562,724 bytes and the *R. edulis* kit needed a VM of 24 GB or
    more). What the pack added is what a reader of `localization = Extracellular` was missing, and the facts a reader needs to
    trust a call. None of it sets a role or a level.
    - *A call from part of the protein (C04).* The Fast model reads at most 1,022 residues (the first and last 511 of a longer
      protein). On Af293 78 of 1,065 BGC proteins are clipped, 26 of the 27 PKS and NRPS among them (median share read 0.46).
      Each gene's summary carries `localization_fraction_read` (`residues_read / sequence_length` of DeepLoc's rows) and
      `localization_partial_sequence` (under `TOOL_DEFAULTS["bgc_annotate"]["localization_partial_min_fraction"]`, 0.5); the template
      summary of such a gene says `Localisation from N% of the sequence`, and the annotator's summary counts them
      (`deeploc.partial_sequence_genes`, `least_fraction_read`, `median_fraction_read`).
    - *Top label, label set and Plastid (C09, C10).* `localization` is the called labels in order of probability, so the same labels
      can be two strings (`Nucleus; Cytoplasm` on 87 Af293 genes, `Cytoplasm; Nucleus` on 83). `localization_top` is the label of
      the highest probability and `localization_set` the labels sorted alphabetically, one string for one set; `localization` is
      kept. A DeepLoc call whose every label does not apply to a fungus (a Plastid row, hint E5) gives `localization = "none
      applicable (Plastid only)"` and no top or set, so an empty `localization` means DeepLoc did not run.
    - *ER retention (C07), `er_retention_signal`, `funsuite-heuristic:er-retention`.* The last four residues (after the terminal
      `*` is dropped) are `[HKR]DEL` (KDEL in animals, Munro and Pelham 1987, Cell 48:899; HDEL in yeast, Pelham, Hardwick and Lewis
      1988, EMBO J. 7:1757): a row at E4 with `classical_basis` true. PROSITE PS00014 (`ER_TARGET`, `[KRHQSA]-[DENQ]-E-L>`, read on
      prosite.expasy.org on 2026-10-29) is broader; a protein it matches without the classical rule gets a row at E5 with
      `classical_basis` false, and every row has `ps00014_broad` true: a reporting flag that decides nothing. InterProScan gives
      no PS00014 row on these proteins (C07 found none on Af293, probably its skip of high-frequency PROSITE patterns, not
      verified), so the rule is FunSuite's and says so. The rows are made from the protein and the InterProScan run alone and ride
      with the run's rows: they are in the protein's digest (item 4) and in no cache key, so a tree annotated before the card gets
      them by annotating again only the proteins that have one, DeepLoc included.
    - *A topology DeepTMHMM2 did not give (T482's check, `tm_topology_check`).* One row (`funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY`,
      E5, `funsuite-heuristic:deeptmhmm2-full-length-check`) for each protein the run's `results.deeptmhmm2` names, however many
      (`not_full_length` holds the first 200 with their genes and, since T501, `not_full_length_rest` the others, found by
      checking every chunk's kept `deeptmhmm2_predictions.json` with the same checker; a record made before T501 names 200 at
      most, and a longer list is a note). It is not a prediction: it says the protein's transmembrane segments are not assessed.
      Reconciliation reads it per protein (T501): DeepTMHMM2 is skipped as the TM source of a protein that has the row, so its
      `tm_count` is Phobius's where Phobius ran and `null` (not assessed, never `0`) otherwise, the gene carries the flag
      `tm_topology_not_assessed` with the row as evidence, P7 makes no "no transmembrane segment" mismatch of it, and its TC
      family rows of a membrane class are capped like those of a run with no TM source (§6.2 P7).
    - *GPI proxy (C06), `funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor`.* No GPI predictor is available (NetGPI is a web
      service only). The proxy is a SignalP Sec/SPI signal peptide and DeepLoc's membrane type "Lipid anchor". In the *R. edulis*
      comparison the DeepLoc half matched NetGPI with sensitivity 0.90 and PPV 0.93 on 896 SignalP-positive proteins, under the
      Accurate model; under Fast it is **measured before it is used**. `tests/benchmark/gpi_proxy_calibration.py` builds a
      reference set from the pinned Swiss-Prot Fungi file the `refhits` setup downloads (release 2026_03, size and sha256 checked
      against `refhits_db.SWISSPROT_FUNGI`): positives are entries with a signal peptide and a GPI anchor with ECO:0000269 (the
      card's definition, `FT LIPID` "GPI-anchor amidated", only 7 entries; and the `extended` set, which adds the entries whose
      `SUBCELLULAR LOCATION` names "GPI-anchor" with ECO:0000269 on that term, 36 entries and the one the gate reads); negatives are
      entries with a signal peptide whose `SUBCELLULAR LOCATION` says "Secreted" with ECO:0000269 and that name no GPI or lipid
      anchor, no `TRANSMEM` and are not fragments (560 in the pool; a seeded sample of 300 is run, each standing for 560/300
      negatives in the PPV at the pool's prevalence). DeepLoc Fast runs on the set through FunSuite's driver, and the record
      `resources/localization/gpi_proxy_calibration.json` keeps the counts, the sensitivity, specificity and PPV with Wilson 95 %
      intervals, the DeepLoc model and release, the reference file's pin and the errors. Every entry has a signal peptide by
      selection, so what is measured is DeepLoc's lipid-anchor call among signal-peptide proteins (SignalP is not run on the set).
      DeepLoc 2.1 was trained on UniProt sequences with experimental evidence (UniProt release 2022_10, Ødum et al. 2024, Nucleic
      Acids Res. 52:W215), so most of these entries were probably in its training data: the numbers are optimistic, and the
      record says so and gives the stratum of entries integrated after October 2022 (no positive among them).
      **The proxy decides only while it is usable** (`gpi_proxy.proxy_usability`): the record exists, was made under the
      DeepLoc model and release that wrote the gene's rows, and its PPV reaches `gpi_proxy_min_ppv` (0.80). Otherwise it is recorded
      on the gene (`gpi_proxy`) and not used, and a protein that would be classical is `gpi_not_assessed`. The record's sha256 is
      part of `reconciliation_version` and the record is a database of reconciliation's tool run.
      **Measured** (2026-10-29, this host, DeepLoc 2.1 Fast through the driver, 9 processes of 40 proteins, 336 proteins in 1,645 s,
      peak resident memory 6.0 GB): the `extended` set, 36 positives and the 300 negatives sampled from 560 (each standing for
      560/300): sensitivity 35/36 = 0.972 (Wilson 95 % interval 0.858 to 0.995), specificity 296/300 = 0.987 (0.966 to 0.995), **PPV
      0.824 (0.694 to 0.917)** at the pool's prevalence (6 % of the signal-peptide entries) and 0.897 (35/39) as sampled; at 5, 10, 15
      and 20 % of the proteins GPI-anchored the PPV is 0.79, 0.89, 0.93 and 0.95 (it depends on the prevalence, not only on the
      tool: the BGC proteins of Af293 have 12 lipid-anchor calls in 92 signal-peptide proteins, *R. edulis* 82 GPI in 896). The
      gate reads this set, so the proxy is used at the minimum 0.80 by 0.024, with a lower bound under it. The `card` set (the
      7 positives with `FT LIPID` evidence, the card's definition) has sensitivity 7/7 (0.646 to 1.0) and PPV 0.484 (0.268 to
      0.732) at the pool's prevalence, 0.636 (7/11) as sampled: it fails the minimum, because the 29 other experimentally
      evidenced GPI proteins are left out of the positives *and* of the negatives, which puts the prevalence at 1.2 % instead of 6 %.
      The `extended` set is the one a reader should hold the proxy to, and the one that keeps both counts honest; the card's is in
      the record. The 4 false positives (PLB1_ARTBC, SCP76_VERDV, SCP41_VERDV, PLB1_CRYN9: phospholipases B and secreted
      proteins whose anchoring Swiss-Prot does not state) may be GPI proteins; the 1 false negative is DSE2_YEAST. No positive is
      newer than the training data (0 of 86 post-October-2022 entries are positives; 1 of them is a false positive), so the
      training overlap cannot be measured away: the PPV is optimistic by an amount this set cannot give.
    - *Classical secretion (C05), `funsuite-heuristic:classical-secretion`, hint E4.* Reconciliation reads it from the rows
      (`reconcile._secretion`, the `secretion` section of the policies); it is `GeneAnnotation.secretion_class` with
      `secretion_reasons`, and it never sets a role or a level. The *R. edulis* report's definition A is SignalP Sec/SPI, no
      transmembrane helix after the signal peptide, no GPI anchor and no `[HKR]DEL`; its definition B (DeepLoc's "Extracellular")
      held 179 SignalP-negative proteins there, so it is reported apart and never merged:

      | Class | Meaning |
      |---|---|
      | `classical` | a SignalP Sec/SPI signal peptide, no `TM_HELIX` of the TM source (the one `tm_count` uses) starting after the signal peptide's end, no ER-retention `[HKR]DEL`, no GPI proxy, and each of these assessed |
      | `sp_retained` | a signal peptide and a reason: `tm_helix_after_signal_peptide`, `er_retention_signal`, `gpi_anchor_proxy` (the proxy usable and positive) |
      | `topology_not_assessed` | a signal peptide, no reason against, and the helix half not assessed: `deeptmhmm2_no_full_length_topology` (a `tm_topology_check` row and no other TM source answering the protein, T501) or `no_tm_source_run` |
      | `gpi_not_assessed` | the same, topology assessed, and the GPI half not: `gpi_proxy_not_used` (never measured, measured under another model or release, or PPV under the minimum) or `deeploc_not_run` |
      | `targetp_only` | no SignalP signal peptide, TargetP 2.0 calls one (`targetp_disagrees_with_signalp`): a second opinion, never classical |
      | `deeploc_extracellular_only` | no SignalP signal peptide, DeepLoc called Extracellular |
      | `not_secreted` | no SignalP signal peptide and no DeepLoc Extracellular call |

      A reason against secretion wins over what is not assessed (`sp_retained`); with both halves not assessed the topology is
      named first. SignalP not run gives no class (`null`). `metadata.reconciliation.secretion` records the class counts, the
      reasons, the calibration read and one sentence per case of the proxy's use. Since T681 (policies 1.35.0) TargetP 2.0, when the user chose it, is a second
      opinion: the class `targetp_only` above, and the reason `targetp_disagrees_with_signalp` added, last, to a gene with a SignalP signal peptide that TargetP does not call `SP`
      (item 12); `metadata.reconciliation.secretion.targetp` counts the disagreements.
    - *The web's words (T505, `web/src/utils/annotationRecord.ts`, checked against this section by `annotationRecord.test.mjs`).* The
      BGC page's gene table (since T629 the class is the chip of the merged Localization and secretion cell, drawn when some gene of the
      cluster has a value in either half; the reasons are in the evidence drawer, which the Genes tab's gene panel was merged into) say each
      class and reason as below, with the class's meaning from the table above, and never as a finding for a value that is
      not there: a gene SignalP did not run on says the state the run recorded for SignalP in the drawer (`Not requested`, `Failed`) and nothing in
      the table, and a report written before vocabulary 1.9.0 says `Not recorded` in the drawer. The server dumps such a report through the current model, so its genes carry the keys as
      null and a gene SignalP did not run on cannot be told from one the report predates by the gene alone: the page tells them by the
      vocabulary version, the last part of the report's `reconciliation_version`. The localization cell says the top label and, when more than
      one label was called, the set (`Called: Cytoplasm; Nucleus`); a call under `localization_partial_min_fraction` of the sequence says
      `From N% of the sequence` in words (N as the template summary rounds it: Python's `.0f`, an exact half to the even number), and the drawer
      and the panel say `Read by DeepLoc: N% of the sequence` for every call. A call whose labels all do not apply to a fungus says the
      recorded `none applicable (Plastid only)` and that no top label or set is recorded. The proxy's calibration, minimum PPV and the run's
      own sentences on its use are read from the dataset's `metadata.reconciliation.secretion`, which the server's merge copies from the report
      (data dictionary §8.O); where the dataset has none the page says so.

      | Class | The page's words |
      |---|---|
      | `classical` | Classical secretion |
      | `sp_retained` | Signal peptide retained |
      | `topology_not_assessed` | Topology not assessed |
      | `gpi_not_assessed` | GPI anchor not assessed |
      | `targetp_only` | TargetP signal peptide only |
      | `deeploc_extracellular_only` | DeepLoc Extracellular only |
      | `not_secreted` | Not secreted |

      | Reason | The page's sentence |
      |---|---|
      | `tm_helix_after_signal_peptide` | a transmembrane helix starts after the signal peptide |
      | `er_retention_signal` | the protein ends in an ER-retention signal, [HKR]DEL |
      | `gpi_anchor_proxy` | the GPI proxy is positive: a signal peptide and DeepLoc's membrane type Lipid anchor |
      | `no_tm_source_run` | no transmembrane source ran (DeepTMHMM2 or Phobius), so helices after the signal peptide are not assessed |
      | `deeptmhmm2_no_full_length_topology` | DeepTMHMM2 gave this protein no full-length topology, so helices after the signal peptide are not assessed |
      | `deeploc_not_run` | DeepLoc did not run, so the GPI proxy was not read |
      | `gpi_proxy_not_used` | the GPI proxy is not used (never measured, measured under another DeepLoc model or release, or its PPV is under the minimum) |
      | `targetp_disagrees_with_signalp` | SignalP 6 and TargetP 2.0 disagree on whether the protein has a signal peptide |

      `gpi_proxy_not_used` is three cases in one word. Where the run records exactly one case of the proxy not being used
      (`metadata.reconciliation.secretion.gpi_proxy.genes_by_usability`, a `not used: <why>` sentence), the page words the reason with that
      sentence, unchanged (`the GPI proxy is not used: the proxy was never measured against a reference set (no calibration record)`);
      with none or several it keeps the generic sentence above, and the run's own sentences are listed under the proxy's reading.

    - *Peroxisome concordance (C08).* The annotator's summary gives, by locus tag, the genes with a PTS1 or PTS2 rule row only,
      with a DeepLoc `Peroxisome` call only, and with both (`peroxisomal_signals.concordance`; `null` for the DeepLoc side without
      DeepLoc).
    - *The gene table* (`fungi_bgc_annotated_genes.tsv`, §2.6) gains `localization_top`, `localization_set`,
      `localization_fraction_read`, `localization_partial_sequence`, `gpi_proxy`, `secretion_class` and `secretion_reasons`;
      `localization` is kept. The GFF3 and GenBank exports are unchanged.

11. **Without DeepTMHMM2 (T655, §12.12).** When the run left DeepTMHMM2 out at the user's request, `localization` reads a run whose record
    lists it under `members.not_run`, so its `DeepTMHMM2` tool run is **`not_requested`** (never `failed`, never "not installed") with the
    reason `DeepTMHMM2 was not part of the InterProScan run: left out of this run at the user's request (funsuite bgc-annotate
    --no-deeptmhmm2, bgc_annotate.deeptmhmm2.enabled: false or a web job's deeptmhmm2: false) ...`, its summary's `sources.DeepTMHMM2` is
    `not_run` with the same reason, and the annotator is cached under a key of its own (the members run are in it). The step is not
    degraded by it: a tool that was not asked for is `not_requested`, as Phobius is when the user did not choose it at setup. **What is lost**, by rules that
    were already decided and are unchanged: no `tm_topology` or DeepTMHMM2 `signal_peptide` row is made; with no other transmembrane source
    (Phobius is a licensed member, the user's choice at setup, installed only from the user's copy, `funsuite setup --licensed-package phobius=<dir>`, cards T306 and T668) `GeneAnnotation.tm_count` is `null`, "Not assessed", never `0` (T501), so P7
    makes no "no transmembrane segment" mismatch; a TC family row of a membrane class is capped at E4 and the gene is flagged `tm_unchecked`
    (T485, `reconcile_p7_require_tm_source`); the role `transport` is kept, flagged, only for a TC subfamily or for ConTP and TCDB together
    (T522, T540) and is otherwise withheld (`transport_role_withheld`); the secretion class is `topology_not_assessed` where it would need the
    topology (T481, §14.10); and DeepTMHMM2's full-length check and its `tm_topology_check` rows are not made (T482, §12.9: there is nothing to
    check). SignalP's signal peptides (when the user's licensed copy is installed), DeepLoc and the PTS rules are unaffected. The web words
    a null count as "Not assessed" (`annotationRecord.ts`, T505) and a tool that was not requested draws no line (T629, T630).

12. **TargetP 2.0 (T681, board decision 79, policies 1.35.0; `targetp.py`, `localization.py`).** A fifth tool of the annotator, the second opinion of the secretion class. **Licence and terms**
    (DTU's download page, read 2026-11-04): TargetP 2.0 is distributed free to staff and students of publicly funded academic institutions, for "personal and internal research use at one Site"; the program
    may not be given to third parties or sublicensed, its source not modified without DTU's written consent, not commercialised, and benchmark results not published to third parties without written consent;
    the link and the licence are emailed to an academic address, and the page lists Linux and Darwin builds (FunSuite runs the Linux one: T706 below). These are SignalP 6's terms, so it follows T668's rule: it is in `licensed_tools.PACKAGES`, `funsuite setup` asks about it
    with the others (`--licensed targetp,...`; the prompt's line names DTU and the academic licence), `funsuite setup --licensed targetp --licensed-package targetp=<dir>` (or `FUNSUITE_TARGETP_PACKAGE`) installs the
    directory the user extracted (`tar -xzf targetp-2.0.Linux.tar.gz` makes `targetp-2.0/`: `bin/targetp`, `lib/`, `test/`) into `third_party/targetp` (`FUNSUITE_TARGETP_DIR`) with the manifest of every file's size and sha256,
    a copy chosen is required and verified on every path (`check_targetp_health`: `targetp-2.0/bin/targetp` present, executable and not the macOS build, every size, with `--check-only` and setup every sha256, and, since T706,
    that the program loads: `targetp -version`, below), and one not chosen is `not_requested`, "not chosen at setup". The GitHub repository the service page links (CC BY-NC-SA) holds the code for training and testing the network, not the distributed program, and FunSuite uses none of it. The version is the one the
    directory's name states (`2.0`); what `targetp -version` prints is recorded in the summary (`version_output`) and, since T706, the pre-flight judges it (below). **How it runs:** one process per runner chunk of `localization`, as FunSuite's own process under
    the step's time limit (natively, or in a container on macOS: T706 below), `targetp -fasta <chunk> -org non-pl -format short -tmp <dir> -prefix <prefix>` (the options the program's documented users pass; fungi are non-plant), its `<prefix>_summary.targetp2` kept unchanged beside
    the chunk (`raw/localization/<chunk>/targetp_summary.targetp2`). **What it writes:** a `signal_peptide` row (tool `TargetP`, method `upstream:targetp@2.0`, `feature_id` `TargetP:SP`, level hint `E4`: an ML predictor alone)
    for each protein it calls `SP`, residues 1 to the last residue of the presequence (`CS pos: 22-23` is residues 1 to 22) with the probability of `SP` as its score and the three class probabilities and the cleavage site in the
    qualifiers; a protein it calls `mTP` (a mitochondrial transit peptide) or `noTP` has no row, and the summary counts them (`calls`, `genes_by_call`, `probable_fragments`, read from the kept summaries, the cache included).
    **The cache:** the key holds a `targetp` entry (version, manifest sha256, organism group, rows version) only when the user chose TargetP, so a tree annotated without it keeps its key and DeepLoc is not run again; choosing it runs
    both tools on the chunks once more. **The format and what was not verified.** No copy of TargetP was available when this was built: the command line and the summary layout are what independent users of the program document
    (Predector's `targetp_non_plant.sh` and its `get_targetp2_version`, a Galaxy wrapper, the Fungi_BFD `TARGETP` module) and what DTU's own precomputed proteome predictions (`.../TargetP-2.0/predictions/*_summary.targetp2.gz`) show: a
    tab-separated file with `#` lines, a header `# ID  Prediction  <noTP|OTHER>  SP  <mTP|MT>  CS Position`, one line per protein and a cleavage-site cell `CS pos: 23-24. VLA-VT. Pr: 0.6430` or `CS pos: ?. Probable protein fragment`.
    The reader (`targetp.parse_summary`) takes the probability columns by the header, accepts both spellings of the labels and **refuses anything else** (an unrecognised header or label, a protein answered twice, a protein sent and not answered,
    an answer for a protein not sent); on DTU's precomputed *S. cerevisiae* file it reads all 6,049 lines. What the user's copy then showed (below): the labels the installed program writes, that it answers every sequence (the web server states
    a minimum length of 10 residues and a maximum of 5,000 sequences; the command line has neither), the residues it accepts; the Darwin build cannot load on macOS 27.2 (T706).
    **The secretion class.** `targetp_only`: SignalP found no signal peptide and TargetP calls `SP`; its one reason is `targetp_disagrees_with_signalp`, its evidence the TargetP row, and no transmembrane, ER-retention or GPI check
    is made of a signal peptide SignalP did not find (it is never `classical`). A protein with a SignalP signal peptide that TargetP does not call `SP` keeps the class the SignalP rules give it and carries the reason, last. Both calling
    it, or neither, is no disagreement. With SignalP not run there is no class, TargetP or not (TargetP is read beside SignalP, never in its place). `metadata.reconciliation.secretion.targetp` counts the genes in agreement and in
    each direction of disagreement, and says `null` (not assessed) when TargetP did not run. §32.10 states the gate rule and the animal track's GPI row.

    **What the user's copy showed (2026-11-05, `targetp-2.0.Linux.tar.gz`, 556,899,939 bytes, sha256 `d99d8390…de3ae1`, run in a
    `linux/amd64` container with no network).** The archive holds 17 entries: `targetp-2.0/bin/targetp` (an x86-64 ELF), `lib/libtensorflow.so` and
    `lib/libtensorflow_framework.so` (its readme: keep `bin/` and `lib/` side by side, so the program finds the libraries), `test/example.fsa` with
    `example_short_summary.targetp2`, `example_long_summary.targetp2` and the long format's per-protein files, and `targetp-2.0.readme`; no licence
    file (DTU's licence is the separate `targetp-2.0_license.txt`, which the user puts beside `targetp-2.0/`, T668's rule). The readme states
    the command and options the runner uses (`-fasta -org non-pl -format short -prefix -tmp`), and the program writes `noTP` / `SP` / `mTP`: the
    first line `# TargetP-2.0<TAB>Organism: Non-Plant<TAB>Timestamp: <yyyymmddhhmmss>`, then `# ID<TAB>Prediction<TAB>noTP<TAB>SP<TAB>mTP<TAB>CS Position`;
    a `noTP` line ends with an empty cleavage cell. Its own test gives the shipped summary byte for byte but for the timestamp line (3 proteins,
    4 s under emulation). `-version` prints `TargetP version 2.0 Linux x86_64` and exits 1. On six PHI-base proteins and five edge cases it answered
    every sequence: an 8-residue peptide (`SP`, `CS pos: ?. Probable protein fragment`, so the command line has no 10-residue minimum), a terminal
    `*` (the same answer as without it), the letters B, Z, U, O, J, lower case with digits, and 6,000 residues. `targetp.parse_summary` reads both
    files, the fragment included. **The Darwin archive** (`targetp-2.0.Darwin.tar.gz`, 565,314,719 bytes, sha256 `56b55f50…caee8c`; the same licence file) holds an x86_64-only, unsigned Mach-O `bin/targetp` dated 2019-09-24 (minimum macOS
    10.14). Extracted from the quarantined download Gatekeeper kills it (exit 137); copied without quarantine it still cannot load: `dyld[<pid>]: segment '__DWARF' filesize exceeds vmsize`, exit 134, on macOS 27.2 (build 26B123), also under
    `arch -x86_64`. `otool -l` shows the cause: a `__DWARF` debug-info segment with `vmsize` 0 and `filesize` 2,450,701, a layout the loaders of 2019 accepted and today's refuses. DTU's licence forbids modifying the program, so it is not patched,
    stripped or re-signed; a rebuilt binary can only come from DTU (the readme's technical contact). Still to be run: a whole `localization` run on Linux (the Linux host, `docs/linux_host.md` §4.7).

    **Where it runs: natively on Linux, in a pinned container on macOS, and the pre-flight loads it (T706, board decision 80: "also a container route on macOS").** FunSuite runs the user's **Linux x86-64 build** everywhere. On a Linux x86-64 host
    it starts `bin/targetp` by its path (`targetp.host_route()` is `native`, the same test as InterProScan's native route: `interproscan_native.native_platform_problem`). On any other host (macOS, Apple silicon included) it runs the SAME
    files in a `linux/amd64` container (`container`): the public image `ubuntu:22.04` **pinned by the digest of its index** (`targetp.TARGETP_IMAGE_REFERENCE`, `ubuntu@sha256:076e7bf8…b5e11`, 29.8 MB for amd64), which holds none of TargetP;
    the installed `targetp-2.0/` is mounted read-only at `/pkg/targetp-2.0` (DTU's licence forbids giving the program to third parties and an image built from it would be one more copy; the licence file and the manifest beside the
    directory are not mounted) and the chunk's scratch directory read-write at `/work` (FASTA in, `-tmp` and `-prefix` out, removed after the run; it is made under `TMPDIR`, which on macOS Docker Desktop and the Podman machine share with the VM by default: a `TMPDIR` the engine cannot see ends in `wrote no ... summary` with the engine's message). The command is `docker run --rm --init --name <unique> --platform linux/amd64 --network none
    --cpus N --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --user <uid>:<gid> -e OMP_NUM_THREADS=N ... -v ...:ro -v ...:/work <image> /pkg/targetp-2.0/bin/targetp -fasta ... -org non-pl -format short -tmp ... -prefix ...`
    through `reporting.run_process` under the step's time limit (`--user` is Docker's only: rootless Podman maps root to the caller already; `--cpus` is clamped to the engine's CPUs, which it refuses to exceed; a run past its limit has its
    container removed by name). The engine layer is InterProScan's (`interproscan.container_engine_problem`, `image_digests`, `engine_architecture`, `engine_cpus`, `container_engine_remedy`, `engine_image_reference`): Docker, then Podman,
    the first that answers **and already holds the image**; Apptainer and SingularityCE would need the image as a file and are not used. **`funsuite setup --tools targetp` pulls the image** (`docker pull --platform linux/amd64
    ubuntu@sha256:…`, by digest, with the engine InterProScan was installed with when that is Docker or Podman, else the first that answers; 3 s here) and refuses it unless the engine holds that digest; **a run never pulls**, and a host
    with no engine or no image fails the pre-flight naming the cause and the command. Smaller images were checked and ran DTU's example identically (`debian:12-slim`, 28 MB; `gcr.io/distroless/cc-debian12`, 9 MB, no shell); `ubuntu:22.04` was
    kept: Docker Hub is the one registry the InterProScan images already need, it is the image the first measurement used, and InterProScan's engine helpers work on it unchanged. **Which build goes where:** on macOS the user installs the Linux
    archive (`tar -xzf targetp-2.0.Linux.tar.gz`); a Darwin build is refused at setup and by the pre-flight (`LicensedPackage.wrong_builds`, read from the first four bytes of `bin/targetp`) with the measured reason above and the archive to get. **The
    pre-flight loads the program** (`targetp.load_check`, part of `check_targetp_health`, so of `funsuite setup`, `--check-only`, the CLI, the web job and the Snakemake gate): `targetp -version`, natively or in the container, **once per pre-flight
    and never per chunk**, accepted only with exit status 0 or 1 and the text `TargetP version 2.0` (Predector accepts the same two statuses; the Linux build prints `TargetP version 2.0 Linux x86_64` and exits 1, in the container too). Anything
    else fails it, naming the cause: a loader error (`error while loading shared libraries ...`, exit 127), a signal (`exited with 134 (signal 6, SIGABRT)`, `137 (signal 9, SIGKILL)`, `-11`), the engine's own statuses (125 the engine failed,
    126 the command cannot be invoked, 127 not found), no text or another version, a program that cannot start or one past its limit, each with what it printed. **The record:** the run's `metadata.annotator_summaries.localization.targetp` carries
    `route` (`kind` `native` or `container`, and for a container the `engine`, `image`, `image_digest`, `platform`, `engine_architecture`, `emulated`, `engine_cpus`: read from the engine, never guessed from the host), `version_output` (the text
    and status the load check read) and `chunks_by_route`, counted from `raw/localization/<chunk>/targetp_run.json`, which each chunk keeps beside its summary (`not recorded` for a chunk made before T706); the tool run's `command` is the process
    as it started (the `docker run ...` with placeholders for the paths, the container's name and the caller's ids). **The route is not in the cache key:** the build is the same file (its manifest sha256 is in the key) and the container only supplies
    a Linux userland; DTU's own example gives the shipped summary (made by DTU's native Linux run) byte for byte in the container. **Not measured:** the same proteins on a native Linux host against this Mac's container run (no Linux host was available to the card; the EBC
    commands of `docs/linux_host.md` §4.7 do it). Floating-point differences between an emulated and a native CPU are possible in the last digit of a probability (six decimals), and `chunks_by_route` says which chunks came from which. Measured 2026-11-05 on this Mac (Docker Desktop 29.7.2, an arm64 VM, so the amd64 image is emulated; `docker
    info`: 10 CPUs): the pre-flight (`funsuite setup --check-only --tools targetp`) takes 1.5 s in all; `localization` on the 7 proteins of the trimmed Af293 fixture, 3 CPUs, took 6.6 s (TargetP's process 5.6 s), its summary equal to a direct container run of the same
    proteins (rows and parsed calls identical: 1 `SP`, 1 `mTP`, 5 `noTP`), and the 11 proteins of the first measurement (8 residues to 6,000, a terminal `*`) gave the same summary under the hardened flags as under the plain recipe.

## 15. The transcription-factor annotator (`transcription_factors`, T276)

The annotator `transcription_factors` (`src/funsuite_bgc_np/bgc_annotate/tf.py`) is a default one (decision 38). It
classifies the regulators among the proteins of the consolidated BGCs (§1) with the PI's domain list, and finds the known
fungal regulators among them. It writes evidence, never the role: `regulation` is reconciliation's (P12).

1. **The PI's list** (`src/funsuite_bgc_np/resources/tf/`, README there). `tf_domains.tsv` holds the 189 accessions of the
   PI's workbook (`TFs_user_list_20260928.xlsx`, kept beside it and never read at run time): 80 InterPro entries of
   its Shelest sheet (79 are Shelest 2017's Table 1, `source` `Shelest2017`; IPR012340 is not in the table nor named in
   the paper's text and is the PI's own addition, `source` `PI`: decision 42, card T331) and 109 Pfam families of
   MycoCosm, with the roles the PI proposed, `dbd` (86), `coregulator` (55) and `conditional` (48), **confirmed as
   proposed** (decision 39: `curation_status` `confirmed`). `te_domains.tsv` (the 147 Pfam 38.2 families of a recorded
   name query, the transposable-element families a `te_confusable` DBD is discounted beside) is `confirmed` too:
   decision 42 kept it "as the query built it", which decision 48 (the user, 2026-10-22, card T401) takes for the PI's
   confirmation (its `curation_status` was `proposed`).
   `build_tf_resources.py` validated it against the InterPro and Pfam releases of the InterProScan run (InterPro 110.0,
   Pfam 38.2) and wrote every issue to `docs/tf_list_validation.md`; nothing was dropped. Six InterPro accessions are no
   longer in InterPro (IPR000005, IPR001808, IPR004022, IPR007087, IPR008895, IPR012294, read in InterPro's own history):
   each matches through the 110.0 entries that integrate its former member signatures, and through those of its
   signatures no entry integrates (`match_accessions`; IPR012294's only signature, SUPERFAMILY SSF55945, is integrated
   nowhere, so it matches that signature, and decision 42 keeps it so, `conditional`). 14 entries are homologous
   superfamilies: decision 39 confirmed their roles and decision 42 keeps all fourteen as they are, the seven that are not
   `conditional` included. The six questions card T331 left for the PI and the user's answers (decisions 42 and 43) are
   the first section of `docs/tf_list_validation.md`.
2. **Matching** (InterProScan's run read as `interproscan_ingest` and `localization` read it, §12.1: the record checked,
   the JSON streamed one result at a time, a protein of the scope found by its sequence key, a protein the run lacks a
   BGC Mining defect that fails the annotator). A Pfam entry of the list matches its own signature; an InterPro entry
   matches any member signature InterProScan integrates in it (the match's `signature.entry`). The list's entries make
   **families**: entries that share an accession (a Pfam family integrated in a listed InterPro entry, or in the successor
   of a deleted one, or two Pfam families integrated in one InterPro entry) are one family, keyed by its InterPro entry
   (`tf.tf_families`; 149 families of the 189 entries; one, IPR007087's C2H2 family, mixes `dbd` and `conditional`
   entries, PF12874 being `conditional`). The annotator reads InterProScan's matches only: §7 makes InterProScan the
   domain source and antiSMASH's Pfam a confirmation, and antiSMASH's TFBS hits (bacterial PWMs) are not ingested at all
   (T370, §11), so they are never TF evidence.
3. **Rows**, by FunSuite's rules (`tool` `funsuite`, `rule_based_inference`, `db_name` `tf_domains` and its sha256's first
   16 digits as `db_version`, so a new list gives new evidence ids):

   | Feature type | `feature_id` | Level hint | Rows |
   |---|---|---|---|
   | `tf_dbd_family` (`funsuite-heuristic:tf-domain-list`) | the family's key (`IPR001138`, `PF04082`) | E3 for a `dbd` family that counts, E4 otherwise (a `coregulator` or `conditional` family, a discounted DBD; §5) | one per family a protein matches: `q_start`/`q_end` the extent of its matched locations; qualifiers `tf_role` (the strongest role of the entries that matched: `dbd`, then `coregulator`, then `conditional`), `list_entries` (each entry that matched, its list - `Shelest2017`, `MycoCosm`, or `PI` for IPR012340 - the PI's name, role and flags, `status` `deleted` for a deleted entry), `member_signatures`, `locations` (each with its signature, InterPro entry and E-value), `flags`, `discounted` and `te_domains` for a discounted DBD, `review` for a `bacterial_type` DBD ("check for horizontal gene transfer or contamination", §9: every gene of the scope lies in a BGC), and, since T484, `homologous_superfamily_only` (every DNA-binding entry of the family is an InterPro homologous superfamily) and `held_back` (the switch of item 12 is off and no other DNA-binding family counts beside it: the row is then E4) |
   | `tf_candidate` (`funsuite-heuristic:tf-candidate`) | `tf`, `tf_coregulator` or `conditional_only` | E3 for `tf`, E4 otherwise | one per protein with a family: `tf` when a `dbd` family counts; a family whose `dbd` entries are all `te_confusable` does not count when the protein also matches a transposable-element family of `te_domains.tsv` (it then counts as `conditional`); else `tf_coregulator` with a `coregulator` family; else `conditional_only`. Qualifiers: the rule, the families of each kind, `discounted_dbd_families` and `te_domains`, `bacterial_type_families` and `review`, and, since T484 (item 12), `tf_basis`, `dbd_detected`, `zn2cys6_only_dbd`, `homologous_superfamily_families` and `held_back_dbd_families` |
   | `tf_subtype` (`funsuite-heuristic:zn2cys6-subtype`) | `Zn2Cys6:<N-terminal\|C-terminal>:<fungal_specific_domain\|no_fungal_specific_domain>` | E4 | one per Zn(2)Cys(6) protein (an entry IPR001138 or PF00172): `q_start`/`q_end` the domain's extent; qualifiers `dbd` (span and signatures), `cysteine_spacing` (the pattern C-X2-C-X6-C-X5-12-C-X2-C-X6-8-C of the pack's card B02 searched within the domain's residues: `canonical` and every motif with its 1-based positions), `dbd_position` (N-terminal when the domain's middle lies in the first half of the protein; the rule is written in the row), `protein_length`, `fungal_specific_domain` (PF04082 / PF11951, or their InterPro entries IPR007219 / IPR021858) and `coiled_coils` (COILS) |
   | `tf_known_ortholog` (`upstream:diamond@<version>`, `sequence_similarity`) | `UniProt:<accession>` | E3, never E2 (§5, P12) | one per known regulator (seed) a protein matches: the best DIAMOND match among the seed's entries (bit score, then E-value, then accession) at identity >= 0.40 and query and target coverage >= 0.60 (`TOOL_DEFAULTS["bgc_annotate"]`, constants until T282 calibrates them); `score` the bit score, `evalue`, `identity`, `q_coverage`, `t_coverage`, `q_start`/`q_end` the query's aligned span; qualifiers the seed, its class (`pathway_specific`, `coactivator`, `global`), the entry (accession, entry and sequence versions, protein name, organism, taxon), its citation, the subject's aligned span and length, the thresholds and the seed's other entries that pass |

4. **The known regulators** (`resources/tf/known_regulators.tsv`, `src/funsuite_bgc_np/tf_known_regulators.py`). The
   annotation pack's seed names (AflR, AflS/AflJ, GliZ, LovE, Tri6, Tri10, Fum21, LaeA, VeA, VelB, CreA, PacC, AreA)
   were turned into UniProtKB entries by a recorded rule, never from memory: the reviewed Swiss-Prot entries of Fungi
   with that gene name whose FUNCTION comment carries experimental evidence (ECO:0000269) and describes a regulator, the
   citation being the PubMed ids of that evidence. 60 entries are kept, pinned by accession, entry version, sequence
   version and sequence key; 33 are listed as left out with the reason. 59 are the rule's; **LovE's Q9Y7D3**
   (*Aspergillus terreus*, 503 residues) is the one the board added (decision 42, card T331): its two Swiss-Prot entries
   carry no experimental evidence (UniProt's FUNCTION comment is a curator's inference, ECO:0000305), so the rule keeps
   neither, and the decision keeps Q9Y7D3 with the citation PMID:10334994 (Kennedy et al. 1999, the lovastatin cluster
   paper) and PMID:19781329 (Huang and Li 2009, the cloning of the regulatory gene lovE); its row is `confirmed`, the
   other 59 stay `auto` (decision 48, the user, 2026-10-22, card T401: the PI never reviewed the rule's choice of every
   characterized ortholog, and the user kept it as built without confirming it). The rest of the
   question (one organism per seed, the optional `funregulation` lists) has no recommendation and stays as built (every
   ortholog the rule keeps; no other list). `funsuite setup --tools tf_known_regulators` downloads
   those sequences from UniSave, refuses any whose sequence key is not the pinned one, and builds the DIAMOND database
   with the DIAMOND of `funsuite-mibig-blast` (`FUNSUITE_MIBIG_BLAST_ENV`) in `third_party/tf_known_regulators`
   (`FUNSUITE_TF_KNOWN_REGULATORS_DIR`), whose manifest names the list's sha256. The pre-flight (`tf_known_regulators`,
   `required_tools` of the annotator) verifies DIAMOND, that its version is the one the manifest records (T487, §17 item 2) and that installation (the manifest, the files it records, the
   pinned sequence keys); nothing is downloaded or built at run time. The search is `diamond blastp --very-sensitive
   --evalue 0.001 --max-target-seqs 0` (DIAMOND's wiki: the very-sensitive mode covers identities under 40 %, and
   `-k 0` reports every target, measured: 69 targets a query against a database holding each regulator three times),
   one process per chunk of the runner with every CPU of the run, its table kept unchanged in
   `raw/transcription_factors/<chunk>/diamond_known_regulators.tsv`.
5. **The counts** (a derived table, §2.1). `tables/transcription_factors.family_counts.bgc_genes.tsv` counts, for every
   entry of the list, the genes of the consolidated BGCs whose `tf_dbd_family` rows name it. **Decided (decision 43, card
   T331): the BGC-gene counts are enough and no genome-wide domain source is added** (antiSMASH's `--fullhmmer` Pfam
   rows, which `antismash_harvest` counts as `outside_scope`, stay unread). **Decided (decision 48, the user, 2026-10-22,
   card T401): this is the only counts table.** T276 to T331 also wrote
   `tables/transcription_factors.family_counts.interproscan_run.tsv`, the genes of the InterProScan run that carry each
   entry (every identifier the run names for a result is a gene), which counted the whole run, whatever it covered; since
   decision 41 (T316) the run covers the BGC proteins only, so the two files were byte for byte equal (measured on
   `NC_007199.1`, T331 and T401) and the second was no genome-wide count (the PI's workbook counts every gene of a
   genome). **That file is gone, and so is the `interproscan_run` entry of the annotator's `counts` summary**
   (`metadata.annotator_summaries.transcription_factors.counts` keeps `bgc_genes` and `tables`; the number of genes the
   run names is still `interproscan.genes_in_run`): a script that read the file reads `bgc_genes.tsv` instead, same
   layout and same bytes. A results tree written before still holds the file until its next BGC Annotate run, which
   removes every table an annotator no longer writes (§2.1). The table is in the layout of the PI's workbook: a row per
   entry in the workbook's order (`list`, the workbook's sheet, `(Shelest, 2017)` also for IPR012340, whose `source` is
   `PI`; `accession`; `name`, the PI's) and a column per genome, the sample's id, so the tables of several samples are
   joined by their rows. An entry carried by no gene is 0.
6. **Coverage.** `metadata.annotator_summaries.transcription_factors`: the run read (versions, results, the genes it
   names: `genes_in_run`), the list (sha256, entries, roles, the InterPro release it was validated against, the TE families), the genes
   of each candidate class, the genes of each combination of class and known ortholog, the Zn(2)Cys(6) subtypes and their
   genes, the known-regulator search (status, DIAMOND's version, the database version, the thresholds, the proteins
   searched now and from the cache, DIAMOND's hits, wall time, the genes of each regulator found), the genes flagged for
   a bacterial-type DBD and those whose DBD was discounted, the counts and the rows per feature type. Two tool runs:
   `funsuite` (the rules; the databases `tf_domains`, `te_domains` and InterPro, the run's record and JSON as inputs) and
   `DIAMOND` (its version, the database, the command).
7. **Cache and wiring.** The cache key holds the InterProScan JSON's sha256 and InterPro release, the sha256 of
   `tf_domains.tsv` and `te_domains.tsv`, the known-regulator database (list and FASTA sha256), DIAMOND's version and
   options, the thresholds, the rules, this module's version and the FunSuite version; a re-run with nothing changed runs
   no DIAMOND and writes the same bytes, tables included. `reads_runs` `interproscan` (T316: it reads the run
   `interproscan_ingest` makes in the same BGC Annotate run, handed over as for §14; `funsuite bgc-annotate` and the
   Snakemake parse refuse the annotator without `interproscan_ingest` in the same list, a web job runs both); the web job
   records the thresholds
   (`metadata.parameters.bgc_annotate.thresholds`).
8. **Measured** (T316 on the run of the BGC proteins: §12.8. Before decision 41, T276, Af293 chromosome 6, `NC_007199.1`: T275's tree, its 9 BGCs and 177 genes, the genome-wide run of
   T256 (1,248 proteins), `funsuite bgc-annotate` with the five built annotators on 8 CPUs, the other four from their
   caches): 39 rows on 13 genes, 17 `tf_dbd_family`, 13 `tf_candidate`, 8 `tf_subtype`, 1 `tf_known_ortholog`. Eleven
   genes are `tf` (eight Zn(2)Cys(6) proteins, four of them with a fungal-specific domain, PF04082; two with the
   fungal-specific domain alone, AFUA_6G00400 with PF11951 and AFUA_6G12020 with PF04082; one bZIP, AFUA_6G12150), two
   `conditional_only` (a Nab2-type zinc finger, AFUA_6G08450; a PA14 domain, AFUA_6G12010), none `tf_coregulator`; one
   Zn(2)Cys(6) domain has no canonical cysteine spacing (AFUA_6G03430, matched through CDD and PROSITE only); no
   bacterial-type DBD and no discounted DBD on these genes. **GliZ is found**: AFUA_6G09630 of the gliotoxin cluster
   matches Q4WMK0 (Af293's own GliZ) at identity 1.0; DIAMOND's seven other hits on the scope are under the thresholds
   (Fum21, W7LKW1, three times at 23-52 % identity, the two above 40 % over 33 and 42 residues; AflR, P52957 and
   M2YIY2, at 46 and 37 % over 35 and 52 residues; LaeA, A0A437A6S9 and A0A0J9UBD6, at 26 and 22 %). The counts: 8 entries of the list carry a BGC gene (IPR001138 8 genes, PF00172 7, PF04082 5); 46 carry one
   of the run's 1,248 genes (106 genes; IPR001138 34, PF00172 32, PF04082 22, IPR007087 10). The step took 6.8 s
   (the annotator: 1.3 s to read the 384 MB JSON, 0.05 s of DIAMOND), 0.77 GB of maximum resident memory; a fresh run
   and a cached re-run wrote the same bytes (evidence table, the two count tables of the time, DIAMOND's table), and the four other
   annotators' tables are byte-identical to T275's. Outside the BGCs the run holds the case the TE rule is for: a Psq
   DNA-binding domain (IPR007889, `te_confusable`) beside a Tc5 transposase DNA-binding domain (PF03221) on AFUA_6G09940,
   which the tests use.
9. **Applied decisions of card T331** (decisions 42 and 43, the user, 2026-10-21; T331's own `NC_007199.1` A/B, the cached
   tree of T334 completed with current code, `funsuite bgc-annotate --annotators` with ten of the twelve defaults, all
   but `eggnog_mapper` and `catalytic_integrity` that this measurement does not touch, identical on both sides; the
   InterProScan and SMIPS run replayed from T316's real chunk, the TF annotator and DIAMOND run for real): the list gained no entry and lost none; IPR012340's `source` is `PI` and the
   known-regulator database has 60 entries (LovE's Q9Y7D3 added). Against the base (`origin/main`, the same cached tree,
   the 59-entry database): the 39 transcription-factor rows (17 `tf_dbd_family`, 13 `tf_candidate`, 8 `tf_subtype`, 1
   `tf_known_ortholog`) on the same 13 genes are identical in every field but the evidence ids and `db_version` (they
   follow the sha256 of `tf_domains.tsv`) and one E-value: DIAMOND scales it with the database size, so GliZ's hit on
   AFUA_6G09630 reads 5.95e-293 where it read 5.85e-293 (identity 1.0, bit score 793, unchanged). The role, level,
   class, flags, conflicts and summary of all 177 reconciled genes are unchanged (the 11 TF genes of the gene table
   differ in their `evidence_ids` column only), and both counts tables (T401 dropped the second) are identical byte for
   byte (IPR012340 is 0 genes; its row stays in the `(Shelest, 2017)` sheet). LovE adds one DIAMOND hit, AFUA_6G12160 (a Zn(2)Cys(6) protein) to
   Q9Y7D3 at 40.5 % identity over 37 residues, below the coverage threshold: no `tf_known_ortholog` row, and the gene
   keeps its three TF families and Zn(2)Cys(6) subtype. A fresh DIAMOND search of the committed fixture's twelve
   proteins against the 60-entry database finds the same three hits as against 59 (the E-values only a little larger;
   the fixture's table was regenerated).
10. **Applied decision of card T401** (decision 48, the user, 2026-10-22; T401's own `NC_007199.1` A/B on the same cached
   tree, the base being T331's tip `bf03fb67` and the branch this one, the same ten annotators, the same 60-entry
   known-regulator database, InterProScan and SMIPS replayed from T316's chunk, the TF annotator and DIAMOND run for real):
   the three resource files were rebuilt by `build_tf_resources.py` with the same inputs offline (T331's cache): only
   `te_domains.tsv` changed, its 147 rows' `curation_status` `proposed` to `confirmed` and nothing else in a row;
   `tf_domains.tsv`, `known_regulators.tsv` (the 59 rule rows stay `auto`, LovE's `confirmed`) and the database
   `funsuite setup --tools tf_known_regulators` builds are untouched, so no setup is rerun. Of the 89 files of the
   tree's `bgc_annotate/` that both runs hold, 87 are byte-identical (the evidence tables of every annotator, the
   exports, the counts table `bgc_genes.tsv`, every gene's role, level, class, flags, conflicts and summary: 177 genes,
   0 differ); the two others are `bgc_annotate.json` and the TF cache manifest, which differ in the sha256 of
   `te_domains.tsv` (the cache key and the annotator's database record), the TF chunk's new key and name (its rows and
   the raw DIAMOND table are byte-identical: one re-search of the 177 proteins, 0.06 s), the reconciliation version (its
   second part is the sha256 of the class map with the TE table it names, and the reconciliation reads `te_domains.tsv`
   too), the wall times, and the summary's `counts`: `interproscan_run` (177 genes, 13 with an entry, 8 entries) and the
   second table's path are gone. The dropped file was, in the base tree, byte for byte `bgc_genes.tsv` (9,725 bytes, 8
   entries carried), and the branch's next run removed it from the cloned tree.
11. **The deleted accessions resolve (T488, annotation pack of 2026-10-28, comparison row B26).** Six accessions of the list
    are not in InterPro 110.0 (IPR000005, IPR001808, IPR004022, IPR007087, IPR008895, IPR012294; `docs/tf_list_validation.md`).
    A test (`tests/test_annotation_tf.py`) checks that each matches through accessions the release holds now: an entry of
    the database InterPro or a member signature, never itself or another deleted entry, and that `no_successor_entry` is
    in its issues exactly when only signatures are left. The release's state of every accession is the fixture
    `tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv` (written by `trim_interpro_resolution.py`
    from the `entries.json` of the InterPro 110.0 data InterProScan installs; no network and no install in the unit tier),
    and an `integration` twin re-derives it from the installed release and compares. The *R. edulis* Methods Report maps
    two of the six differently: IPR012294 to IPR012295 (TBP domain superfamily; FunSuite keeps SSF55945, the signature the
    entry had, which no entry integrates in 110.0: board decision 42, question 1, chose it over the TBP-domain superfamily entry) and
    IPR000005 to IPR018060 alone (FunSuite also matches through IPR018062 and IPR020449, the entries that now integrate its
    other former signatures PS00041 and PR00032). The list is unchanged.

12. **What a TF call rests on, and the superfamily switch (T484, annotation pack of 2026-10-28, decision 58 U1 and U7, comparison rows B23, B24 and B27).**
    The `tf_candidate` row now says what its call rests on, so that reconciliation can flag a call worth a second look (P12, item 16
    of §23) without changing it: `tf_basis` is `dbd` (a DNA-binding family of the list that is not a fungal-specific TF domain),
    `homologous_superfamily` (such families, all of them InterPro homologous superfamilies), `tf_specific_non_dbd` (only the
    fungal-specific TF domains PF04082 and PF11951, which the list flags TF-specific and not DNA-binding), `coregulator` or
    `conditional`; `dbd_detected` is true when a DNA-binding family of the list that is not one of those two domains counts toward
    the call (false for the MHR-only basis, for the other two classes and for a discounted DBD); and `zn2cys6_only_dbd` (only for
    a protein with such a family) is true when every one of them is the Zn(2)Cys(6) domain (IPR001138, PF00172). The list's
    `entry_type` is now read (`TfListEntry.entry_type`). **The switch** `tf_superfamily_only_counts_as_dbd`
    (`TOOL_DEFAULTS["bgc_annotate"]`, **True**: today's behaviour, decision 42 kept all fourteen homologous superfamilies as
    they are; **decided by the user on 2026-10-29, board decision 61 (card T523), option A, against the orchestrator's recommendation:
    it stays true**, a DNA-binding family of homologous superfamilies counts by itself; nothing changes, and the switch remains for a
    later decision): with False, a DNA-binding family whose DNA-binding list entries are all
    homologous superfamilies (IPR008917, IPR008967, IPR010919, IPR016032 and IPR025659 are the five that carry the role `dbd`)
    counts only beside another DNA-binding family that counts (two superfamilies count beside each other; a fungal-specific domain
    is such a family by the list's role); on its own it is held back to a conditional family: its row is E4 with `held_back`, the
    protein is `conditional_only`, not `tf`, and reconciliation gives it no regulation. The switch is a constant, no option and no
    config key, and it is in the annotator's cache key (`TF_VERSION` 2, the switch's value among the parameters), so flipping it
    annotates every protein again; the summary records it (`superfamily_only_counts_as_dbd`) and the genes of each basis (`tf_basis`).
    *Measured* (Af293, the 1,065 proteins of the 53 BGCs, InterProScan 6.0.3.0 and the other annotators from their caches; the
    transcription_factors rows and its DIAMOND search were the only thing run): 66 `tf` genes, 56 with a `dbd` basis and 10 with
    the `tf_specific_non_dbd` basis; no BGC gene matches a homologous-superfamily DNA-binding family, so the switch at False
    changes no gene of this genome (the *R. edulis* replay found one, REDUTMP_022960, IPR025659 alone: the single FunSuite-only
    call a superfamily explains).

## 16. The catalytic-integrity annotator (`catalytic_integrity`, T277)

The annotator `catalytic_integrity` (`src/funsuite_bgc_np/bgc_annotate/catalytic.py`) is a default one (decision 38). A
family label is not a working enzyme: homology and EC predictors keep the original function on proteins whose catalytic
residues are gone (§9 quotes the EnzymARC benchmark). It checks, on the proteins of the consolidated BGCs (§1), the
residues a cited source makes essential for a family and labels each domain's integrity (§4.4). It writes evidence, never a
role or a level (§3.3): reconciliation reads the labels (P9, P16; E2 needs integrity `competent` for the family, §5).

1. **The rules** (`src/funsuite_bgc_np/resources/catalytic_rules.yaml`, package data, written by
   `resources/build_catalytic_rules.py`: edit the script's curation, never the file). One rule per family, each with its
   Pfam models (pinned by accession version, HMMER `CKSUM`, length and the sha256 of the model's text), its sites on each
   model (a **match state** and the residues allowed there; `essential` or supporting), its cited reference proteins
   (UniProtKB, pinned by entry and sequence version and sequence key) with the residue each cites at each site and the
   source of that residue, its citations, its known exceptions and a `status` (`active` or `draft`; only an active rule
   makes rows). **The match states were not typed**: the build aligns each reference to the model with `hmmalign` (the
   annotator's own function) and takes the state the cited residue lands on; it refuses a rule whose references disagree
   on a site's state, whose reference does not read `competent`, or whose reference with an essential residue mutated
   (to alanine, glycine for an alanine) does not read `degraded`, and the tests repeat both checks on every reference
   (the card's "Done when"). A site's allowed residues are the residues its references cite, plus an alternative only
   where a source names it. Every residue has a source: an M-CSA catalytic residue of the reference's entry (by entry id),
   a UniProtKB feature of the pinned entry with its evidence code (the build checks the feature is at the cited position),
   or a paper by PubMed id whose title, journal and year the build resolved (E-utilities `esummary`, no user identifier
   sent) and whose words the citation quotes (abstracts and two CC BY full texts, read on 2026-10-20 by T277; on
   2026-10-21 T334 read one more CC BY full text, the GD passage of one of T277's and two PMC author manuscripts, and T365
   ten more: three CC BY (PMC8660799, PMC5826065, PMC6609556), one CC BY-NC (PMC2709555), one CC BY-NC-SA (PMC5921575), a
   PMC author manuscript (PMC3943900), three free PMC full texts (PMC2581544, PMC515057, PMC169889) and the eScholarship
   copy of a PNAS article (PMID 31061132), and T388 quotes two of those full texts (PMC6609556, PMC5921575) and three
   abstracts (PMIDs 7727362, 2639680, 9685740) for carboxypeptidase Y; a source whose full text is not open access, or
   could not be read here, leaves its item in `left_out`). M-CSA is cited as Ribeiro et al. 2018 (Nucleic Acids Res.
   46:D618, PMID 29106569), the citation its About page asks for. The eighteen rules (twelve by T277, three by T334, two
   by T365, one by T486), on 28 Pfam 38.2 models with 65 references (T388 added carboxypeptidase Y):

   | Rule | Models (essential sites; supporting) | References and sources |
   |---|---|---|
   | `p450_heme_thiolate` | PF00067 (heme-thiolate Cys) | P450nor of *Fusarium oxysporum* (P23295, Cys352; M-CSA M0473 "metal ligand"), P450 BM3 (P14779, Cys401; UniProtKB binding site, ECO:0000269) |
   | `alpha_beta_hydrolase_triad` | PF00561, PF07859, PF12697 (nucleophile, His; acid) | prolyl aminopeptidase (P52279, Ser110/His294/Asp266; ECO:0000269, M-CSA M0412), haloalkane dehalogenase (P22643, Asp124/His289/Asp260; M-CSA M0415), epoxide hydrolase (O31243, Asp107/His275/Asp246; M-CSA M0847), brefeldin A esterase (O68884; M-CSA M0453), O68884's PF07859 and Q75WN8's PF12697 (M-CSA M0437); since T334 the class III PHA synthase PhaC of *Allochromatium vinosum* (P45370: Cys149 an active site, C149A "No PHA synthase activity", ECO:0000269 PMID 9888824; His331, PMID 19711985, full text: "a catalytic dyad: histidine (H331) and cysteine (C149)"), so PF00561's nucleophile is Ser, Asp or Cys. Ollis et al. 1992 (PMID 1409539): "Only the histidine in the nucleophile-histidine-acid catalytic triad is completely conserved, with the nucleophile and acid loops accommodating more than one type of amino acid"; the nucleophile of PF00561 is Ser or Asp (its references), the acid supporting (LinB's acid Glu132, M-CSA M0467, aligns to state 101, not 210: measured) |
   | `sdr_tyr_lys` | PF00106, PF13561 (Tyr, Lys of YxxxK; Ser) | *Drosophila* ADH (P00334; ECO:0000269, M-CSA M0255), dihydropteridine reductase (P11348; M-CSA M0491), (3R)-hydroxyacyl-CoA dehydrogenase (P97852; M-CSA M0470), tetrahydroxynaphthalene reductase of *Pyricularia oryzae* (Q12634; M-CSA M0891, ECO:0000269), pteridine reductase (O76290; M-CSA M0237, PDB). Filling et al. 2002 (PMID 11976334): the Asn-Ser-Tyr-Lys tetrad |
   | `fad_class_a_monooxygenase` | PF01494 (the three glycines of GxGxxG, the Asp and Gly of the DG pair, and since T334 the Gly and Asp of the GD motif) | PHBH of *P. aeruginosa* (P20586) and of *P. fluorescens* (P00438): Crozier-Reabe and Moran 2012 (PMID 23443084, full text PMC3546652): "GxGxxG(x)16–19D(E) (PHBH 9–27)", "An aspartate-glycine pair at positions 159 and 160 ... conserved" and "the FxxGD sequence from 282 to 286 ... where the conserved aspartate residue hydrogen bonds to O3′ of the uncyclized ribityl" (Gly285 and Asp286 on match states 290 and 291; Asp286 a UniProtKB FAD binding site, ECO:0000269, in both); Eppink et al. 1997 (PMID 9385648): "Asp 159, Gly 160, and Arg 166 are necessary for maintaining the structure" |
   | `bvmo_fmo_motif` | PF00743 (His of FxGxxxH; Phe, Gly) | 4-hydroxyacetophenone monooxygenase (Q93TJ5: His296Ala "Almost no activity", ECO:0000269 PMID 11997015), PAMO (Q47PU3) and CHMO (P12015), each located by the motif. Fraaije et al. 2002 (PMID 11997015): the BVMO motif FXGXXXHXXXW(P/D) and the FMO motif FXGXXXHXXX(Y/F) |
   | `class_i_terpene_synthase_metal` | PF19086, PF06330 (first Asp of DDxx(D/E), N, S, E of NSE/DTE; fifth residue of DDxx(D/E)) | aristolochene synthase of *Aspergillus terreus* (Q9UR08; Mg2+ binding sites ECO:0000269), pentalenene synthase (Q55012; M-CSA M0089), trichodiene synthase of *Fusarium sporotrichioides* (P13513; ECO:0000269, M-CSA M0262). Vedula et al. 2008 (PMID 17996718): "D(100)DXX(D/E)" and the "NSE/DTE" motif, whose plant-like DDXXTXXXE form keeps the enzyme active: N or D, S or T are allowed |
   | `duf3328_hxxhc` | PF11807 (the His, His and Cys of each HxxHC) | CctR of *Talaromyces islandicus* (A0A0U1LR74): Huang et al. 2025 (PMID 40847539, full text PMC12435403): alanine at "the conserved histidine and cysteine residues" of the HxxHC(x)nHxxHC motif left no activity; UstYa of *A. flavus* (B8NM67; UniProtKB motifs, ECO:0000305 PMID 26703898) |
   | `abc_nbd_atpase` | PF00005 (Walker A Lys, since T365 the Walker B Asp, the catalytic Glu next to it) | since T365 FhuC of *Escherichia coli* (P07821: K50Q and D172E "Lack of activity", ECO:0000269 PMID 1551849; E173A "Lack of activity", ECO:0000269 PMID 34887516, full text PMC8660799, CC BY 4.0: "the ATPase null-mutant (E173A, in the Walker-B domain of FhuC) was used as a negative control as it had no detectable activity") and MacB of *E. coli* (P75831: K47L and D169N "Lack of activity", ECO:0000269 PMID 17214741; E170Q, ECO:0000269 PMID 29109272). T277's references, BmrA (O06967: Lys380Ala and Glu504Ala/Cys/Asp/Gln/Ser "Complete loss of ATPase activity", ECO:0000269 PMIDs 15182191, 12968023) and HisP (P02915), are references no more: no read source names their Walker B aspartate (both read competent with the three sites, measured); BmrA's paper (PMID 12968023) stays the rule's citation for the catalytic glutamate |
   | `zn2cys6_zinc_cluster` | PF00172 (six Cys) | Gal4 (P04386: the six Zn2+ binding sites, ECO:0000269 PMID 18611375, PDB 3COQ). Not an enzyme: `competent` means the cluster's ligands are there (T276's `tf_subtype` checks the spacing as text) |
   | `subtilase_triad` | PF00082 (Asp, His, Ser) | subtilisin BPN' (P00782; ECO:0000269 PMID 5249818, M-CSA M0723); since T334 proteinase K of *Parengyodontium album* (P06873: Asp144, His174, Ser329, the mature chain's Asp39, His69 and Ser224 of Masuda et al. 2017, PMID 28361898, full text PMC5374539, CC BY 4.0: "a catalytic triad (Ser-His-Asp)", "Ser224, which is a member of the catalytic triad") |
   | `prolyl_oligopeptidase_triad` | PF00326 (Ser, Asp, His) | prolyl oligopeptidase (P23687; ECO:0000269, M-CSA M0901), DPP IV (P27487; M-CSA M0169) |
   | `plp_schiff_base_lysine` | PF00155, PF00202, PF00266, PF00291, PF01212, PF01041, PF00282 (the lysine of the Schiff base) | fifteen references, each with the UniProtKB "N6-(pyridoxal phosphate)lysine" modified residue (ECO:0000269 for nine) or the M-CSA entry (serine racemase of *S. pombe*, O59791, among them) |
   | `serine_carboxypeptidase_triad` (T334, T388) | PF00450 (Ser, His; Asp) | serine carboxypeptidase II of wheat (P08819: Ser158, Asp361, His413, UniProtKB active sites ECO:0000269 PMID 8636973; M-CSA M0005) and, since T388 (the user's decision 44, 2026-10-21), carboxypeptidase Y of *Saccharomyces cerevisiae* (P00729, the precursor's numbering; its papers number the 421-residue mature chain, UniProtKB's chain 112-532, so mature + 111): Ser257 (UniProtKB active site, ECO:0000269 PMID 7727362), His508 (active site, ECO:0000269 PMID 2639680; H->A/R "Inactivates enzyme", ECO:0000269 PMID 7904479; PMID 2639680's abstract: His-397 to Ala and Arg reduced "the catalytic efficiency ... by a factor of 2 X 10(4) and 7 X 10(2)"; PMID 9685740's: "the proton-relay system composed of Ser146 and His397 is the sole catalytic center of CPY") and Asp449 (Makino et al. 2019, PMID 31173671, full text PMC6609556, CC BY 4.0: "The residues that form the catalytic triad, S146, H397, and D338"; its UniProtKB active site is a curator inference, ECO:0000305). The aspartate is a supporting site (decision 44, as the acid of `alpha_beta_hydrolase_triad`): Parzych et al. 2018 (PMID 29514932, full text PMC5921575, CC BY-NC-SA 3.0): "Mutation of either Ser257 or His508 to alanine drastically reduces the activity of Prc1 (Bech and Breddam, 1989; Stennicke et al., 1996), whereas mutating Asp449 has only a minor effect (Stennicke et al., 1996)"; the experiment itself (Stennicke et al. 1996, PMID 8679540) is not open access and was not read. A domain is `degraded` only without its serine or its histidine |
   | `beta_lactamase_fold_ser_lys_tyr` (T334) | PF00144 (the Ser and Lys of SxxK, the Tyr general base) | class C beta-lactamase (P05364; M-CSA M0257), esterase EstB (Q9KX40; M-CSA M0466, S75A "Complete loss of esterase activity", ECO:0000269), D-aminopeptidase (Q9ZBA9; M-CSA M0782, S62G and K65N "Abolishes enzymatic activity", ECO:0000269), and the lovastatin acyltransferase LovD of *Aspergillus terreus* (Q9Y7D1: Ser76 an active site, ECO:0000269; PMID 19875080, full text: "the LovD catalytic triad Ser76-Lys79-Tyr188", "Site-directed mutation of either Tyr188 or Lys79 to alanine resulted in complete loss of activity") |
   | `methyltransf_2_catalytic_histidine` (T334) | PF00891 (the catalytic His) | caffeate O-methyltransferase of *Medicago sativa* (P28002, His269; M-CSA M0621), chalcone O-methyltransferase (P93324, His278; ECO:0000269 PMID 11224575) and MpaG' of *Penicillium brevicompactum* (A0A0B5L781, His306; ECO:0000269, H306A "Completely abolishes the methyltransferase activity", PMID 39150221) |
   | `tgs1_cap_methyltransferase` (T365) | PF09445 (the Asp contacting the AdoMet amino group, the acid holding the AdoMet ribose hydroxyls, D or E, and the Trp stacking on the m7G cap) | human TGS1 (Q96RS0: D696A, D719A and W766A "Loss of catalytic activity", ECO:0000269 PMIDs 18775984, 19386620; full texts PMC2581544: "Four of the mutants, F655A, D696A, D719A, and W766A, had <1% of wild-type specific activity", and PMC2709555, CC BY-NC 2.0 UK, which finds Asp696's mutants insoluble) and yeast Tgs1 (Q12052: D103A, D126A and W178A, ECO:0000269 PMIDs 11983179, 12907733, 15340060, 18840651; full texts PMC515057, PMC2581544 and PMC169889, in vivo readouts: "the methyl transfer activity of Tgs1p is inactivated"). The ribose acid may be an E: Giardia Tgs2's Glu-91 is the residue equivalent to human Asp-719 (PMID 18775984, "the equivalent conserved amino acids in Giardia Tgs2 (Phe-18, Asp-68, Glu-91, and Trp-143, respectively)") |
   | `thioester_reductase_tyr_lys` (T365, decision 43) | PF07993 (the Tyr and Lys of the R domain's YxxxK) | ATEG_03630 of *Aspergillus terreus* (Q0CRQ4: Y863F "Almost completely abolishes" and K867A "Completely abolishes the catalytic activity", ECO:0000269 PMID 24412543; full text PMC3943900, a PMC author manuscript: "The substitution of the catalytic residue lysine with alanine completely abolishes its activity, while mutant Y863F still retains 0.060±0.008% activity") and the carboxylic acid reductase of *Neurospora crassa* (Q7RW48: Y844A and K848A "Abolishes CAR activity", ECO:0000269 PMID 29515539; full text PMC5826065, CC BY: "Tyr 844, and Lys 848 of the GYxxxKxxxE(S) motif (Table 2, entry 10) are essential for catalysis"). The two references the decision named are not references: ATR12 of *A. nidulans* (A0A1U8QWA2; its paper, PMID 31061132, names the R1 tyrosine only, "Y811F", UniProtKB's Tyr812, and no lysine) and the *Nocardia* CAR (Q6RKB1; PMID 17102130 mutates Ser689, the carrier domain's phosphopantetheine serine, and its Tyr956 and Lys960 are HAMAP-rule sites only); both read competent (measured) |
   | `carboxylesterase_triad` (T486) | PF00135 COesterase (the Ser, the His and the acid, a Glu or an Asp: all three essential) | human carboxylesterase 1 (P23141: Ser221, Glu354, His468, UniProtKB active sites and S221A, E354A, H468A "Loss of activity", ECO:0000269 PMID 12022871, abstract: "yielded a catalytically inactive enzyme"), human acetylcholinesterase (P22303: S234A, E365A, H478A "Loss of activity", ECO:0000269 PMID 1517212, abstract: Ser-203, His-447 and Glu-334 of the mature chain, 31 less, "unique in abolishing detectable enzymatic activity"; the Ser-His-Asp variant "did not yield effective AChE activity"), mouse acetylcholinesterase (P21836; M-CSA M0922), bile salt-activated lipase of *Bos taurus* (P30122: Ser212, Asp338, His453; M-CSA M0401, the Asp acid), the lipases of the fungi *Geotrichum candidum* (P22394; M-CSA M0520) and *G. fermentans* (P79066; UniProtKB active sites, ECO:0000269 PMID 8464065) and the para-nitrobenzyl esterase of *Bacillus subtilis* (P37967; M-CSA M0900). Ser, acid and His lie on the match states 191, 316 and 432 in all seven (measured). Unlike the acid of `alpha_beta_hydrolase_triad`, which is supporting, the acid is essential here: the family's own mutants lose all activity with an alanine, and Ollis et al.'s "more than one type of amino acid" is here the Glu or the Asp. **The PI's sign-off of these residues is pending**, as for every rule |

   **Left out** (listed in the file's `left_out` with why; T334 sourced three of T277's five: proteinase K, the GD motif
   and, on PF00561, a cysteine nucleophile; T365 the Walker B aspartate, by FhuC and MacB, whose three ABC residues all
   carry an experimental mutant, and two of T334's families, PF09445 and PF07993): a cysteine nucleophile in PF07859 and
   PF12697 (no reviewed UniProtKB entry of the two models has an experimental cysteine active site), the BVMO catalytic
   arginine (sourced, PAMO Arg337, ECO:0000269, but on no match state of PF00743: PAMO aligns to states 4-216), and three
   families the BGC proteins of Af293 chromosome 6 carry without a rule (T334's survey): PF01565 FAD_binding_4 (no residue
   of the model is shared by its M-CSA entries: vanillyl-alcohol oxidase's Asp170 and cytokinin dehydrogenase's Asp169 are
   an Ala in MurB and cholesterol oxidase, a Trp in berberine bridge enzyme and an Arg in both Af293 proteins),
   PF01593 Amino_oxidase (the sourced lysine of state 286, L-amino-acid oxidase Lys344 and polyamine oxidase Lys328, is a
   Val in phytoene desaturase CrtI, M-CSA M0969, and in AFUA_6G08440) and PF10017 (no M-CSA entry, no experimental site).
   A residue of a subfamily of PF01565 or PF01593 would need a rule keyed by more than the Pfam model (one model takes one
   rule), a design change made only on the user's request (T365, item 4).
   **Known exceptions** (in each rule's `exceptions`, measured): the carboxylesterase rule's, on the 165 reviewed UniProtKB
   entries of PF00135 (searched 2026-10-28): 121 carry Ser, Glu or Asp, and His on its three states (102 SEH, 19 SDH), the
   neuroligins have a Gly and the thyroglobulins an Arg where the serine is, and three fungal members of
   secondary-metabolite and detoxification clusters read `degraded`: VdtD of *Paecilomyces variotii* (A0A443HK52, UniProtKB
   'Inactive carboxylesterase-like protein', Asp for the serine: the example P9 names, §6.2), aacG of *Aspergillus aculeatus*
   (A0A1L9X9H4, Ser for the histidine) and FDB34 of *Fusarium verticillioides* (W7MSI0, Asn for the acid); P450cam aligns to
   48 % of PF00067; FabI-type enoyl-ACP reductases (M-CSA M0606) carry Tyr-X6-Lys, so their Tyr is not on the SDR rule's
   state; sedolisins (M-CSA M0380) align to 65 % of PF00082; GABA aminotransferase's Lys357 (M-CSA M0854) falls in an
   insertion of PF00202; kynureninase aligns to 29 % of PF01041; the fungal polyketide transferase GrgF (Cys115) aligns to
   43 % of PF00561 (carboxypeptidase Y, T365's exception here, is a reference of `serine_carboxypeptidase_triad` since
   T388, the user's decision 44 making that rule's aspartate a supporting site);
   the *Streptomyces* methyltransferase DnrK and hydroxylase RdmB have a Leu on PF00891's histidine state (degraded), and
   GedA of *A. terreus* aligns to 69 % of PF00891's extent (truncated_model, its His373 on the state); T277's ABC
   references BmrA and HisP, PotA and MalK (their Walker A lysine and catalytic glutamate unsourced), ATR12 and the
   *Nocardia* CAR, human Tgs1's Phe655 (on no match state of PF09445, structural by PMID 19386620) and its Asn704 and Asn731
   (no yeast source) are in the exceptions too. **No rule covers an NRPS or PKS domain but one**: antiSMASH's `--asf`
   checks those (T267, §7), and a test keeps the rules off the NRPS/PKS domain families. The exception is the thioester
   reductase (R) domain (PF07993), which antiSMASH 8.0.4's `--asf` does not check (its profiles are KS, AT, ACP, KR, DH,
   ER, thioesterase and P450): the user's decision 43 (2026-10-21, against the recommendation of no rule) gave it
   `thioester_reductase_tyr_lys`, and the test allows that one rule alone. It labels the R domain of every NRPS-like
   reductase (A-T-R) and of every PKS or NRPS whose terminal reductase PF07993 models. Since T534 the finder's residue checks are
   `integrity_status` rows too, written by `antismash_harvest` and not by this annotator (§11 item 7): one per checked PKS-type domain,
   keyed by the `aSDomain` name (`PKS_KS:competent`), read by reconciliation beside this annotator's (P16 `asf`).
2. **The models** (`funsuite setup --tools catalytic_integrity`, `src/funsuite_bgc_np/catalytic_rules.py`). The 28 models
   come from the Pfam release of the installed InterProScan, the release of the run this annotator reads (decision 41):
   setup copies them byte for byte from `data/pfam/38.2/pfam_a.hmm` of the InterProScan 6.0.3.0 install (2.2 GB, read
   once, 1.7 s here) into `third_party/catalytic_integrity/pfam_rules.hmm` (`FUNSUITE_CATALYTIC_INTEGRITY_DIR`) with a
   `manifest.json`, and refuses a model whose version, checksum or sha256 is not the pinned one, or an install of another
   Pfam release; nothing is downloaded (Pfam is CC0). The pre-flight (`catalytic_integrity`, the annotator's
   `required_tools`) verifies pyhmmer and that every model of the rules is installed as pinned; nothing runs. A rules
   change that adds a model (T334's three, T365's two, T486's one) makes it refuse an earlier install ("... holds no PF00135
   (COesterase), a model of the rules") until `funsuite setup --tools catalytic_integrity` runs again.
3. **The domains** (the InterProScan run read as §12.1 says readers read it: the record checked, the JSON streamed, a
   protein of the scope found by its sequence key, a protein the run lacks failing the annotator). §7 makes InterProScan
   the domain source, so the domains assessed are its Pfam matches of a model an active rule names: the same domains as
   the `domain` rows. A run whose Pfam matches name another release than the rules' fails the annotator (the match
   states are those of Pfam 38.2). Locations of one model that follow each other along the model (the next starts after
   the previous one's end, 10 states of tolerance: a divergent domain HMMER split in two) are one domain; a location that
   starts the model again is another copy (the two nucleotide-binding domains of an ABC transporter). Each domain's
   stretch of the protein runs from the protein's start, or halfway from the previous copy, to halfway to the next copy,
   or the protein's end, and is aligned to the model with HMMER's own `hmmalign` (pyhmmer, in process; every consensus
   column kept, nothing trimmed), the alignment kept in `bgc_annotate/raw/catalytic_integrity/<chunk>/alignments.sto`
   (one Stockholm block per domain, `#=GF ID` the model, `#=GF DE` the rule).
4. **The labels** (§4.4; `catalytic.assess`). A site reads the residue on its match state: `present` (an allowed residue),
   `substituted`, `deleted` (a deletion on the state, or a state outside the aligned span that the stretch had the residues
   to reach), or `not_covered` (outside the aligned span where the stretch ends first). The domain is `truncated_model`
   when the aligned match states cover less than `TOOL_DEFAULTS["bgc_annotate"]["integrity_min_model_coverage"]` (0.70,
   the pack's number, calibrated by T282) of the **model's extent**, or when an essential site is `not_covered`; else
   `degraded` when an essential site is `substituted` or `deleted`; else `competent`; `not_assessed` when the stretch
   aligns to no match state. The extent is the span of match states the rule's references align to (recorded per model
   by the build, `extent`): for 27 of the 28 models it is the whole model or all but a few states, but Pfam's FMO-like
   model (532 states) is covered over its states 3-220 by every reference and by the yeast FMO (P38866, measured), so a
   coverage of the whole model would make every BVMO and FMO `truncated_model`. `degraded` is not "nonfunctional"
   (non-catalytic partners exist, P9): the rows say so. `not_applicable` (a gene with no enzyme family) is reconciliation's:
   a protein with no domain of a rule gets no row (§3.3 rule 4).
5. **Rows** (`tool` `funsuite`, `rule_based_inference`, `db_name` `catalytic_rules` and the rules file's sha256's first 16
   digits as `db_version`, level hint E3, the card's):

   | Feature type | `feature_id` | Rows |
   |---|---|---|
   | `catalytic_site` (`funsuite-heuristic:catalytic-site-check`) | `<rule>:<site>` | one per site of a domain whose state holds a residue of the protein: `q_start` = `q_end` that residue; qualifiers the rule, family, kind, model and its version, the Pfam release, the InterProScan locations, the aligned stretch, `match_state`, `expected`, `observed`, `state` (`present` / `substituted`), `essential`, HMMER's `posterior_probability` of the aligned residue, `residues_source`, and `upstream_sites`: the sites InterProScan's PIRSR, CDD and SFLD members annotate at the same residue (their own words, never an input of the label) |
   | `integrity_status` (`funsuite-heuristic:enzyme-integrity`) | `<Pfam accession>:<label>` (`PF00067:competent`), tied to the `domain` row of the same model | one per domain: `q_start`/`q_end` the residues aligned to the model (the InterProScan location when nothing aligned), `t_coverage` the coverage of the extent; qualifiers `status`, `reason`, `status_rule`, `coverage`, `model_extent`, `model_coverage` (of the whole model), `min_model_coverage`, `aligned_match_states`, every site's call, `lost_essential_sites`, `uncovered_essential_sites`, `degraded_means` |
6. **Coverage.** `metadata.annotator_summaries.catalytic_integrity`: the run read (versions, Pfam releases, results), the
   rules (sha256, version, release, active and draft ids, left out, models), the installed models (root, sha256), the
   aligner, the threshold and the label rule, the domains (assessed, genes, per label, per rule and label, aligned now,
   wall time), the genes (in scope, with and without a rule domain, per most severe label in the order degraded,
   truncated_model, not_assessed, competent, and the genes of each label), `flagged` (each domain not `competent`: gene,
   rule, model, span, reason), `catalytic_sites` (rows, essential, per state, and how many InterProScan's PIRSR, CDD or
   SFLD annotate at the same residue), and the rows per feature type. One tool run, `funsuite` (databases
   `catalytic_rules` and Pfam with the installed models' sha256; inputs the run's record and JSON).
7. **Cache and wiring.** The cache key holds the InterProScan JSON's sha256, the rules' and the installed models' sha256,
   the Pfam release, pyhmmer's version, the threshold, the chaining tolerance, the label rule, this module's version and
   the FunSuite version; a re-run with nothing changed aligns nothing and writes the same bytes. `reads_runs`
   `interproscan` (it reads the run `interproscan_ingest` makes in the same BGC Annotate run; `funsuite bgc-annotate` and
   the Snakemake parse refuse it without `interproscan_ingest` in the same list, a web job runs both) and no BGC Mining
   tool; the web job records the threshold (`metadata.parameters.bgc_annotate.thresholds`).
8. **Measured** (2026-10-20; Af293 chromosome 6, `NC_007199.1`: T316's tree, its 9 BGCs and 177 genes, the InterProScan
   run of the BGC proteins replayed from T316's chunk, `funsuite bgc-annotate --annotators=interproscan_ingest,
   catalytic_integrity` on 10 CPUs): 32 domains on 30 genes (147 genes have no domain of a rule), 125 rows (93
   `catalytic_site`, 32 `integrity_status`): 26 `competent` (4 P450, 6 PLP, 7 Zn2Cys6, 4 ABC domains on two
   transporters, 2 SDR, 1 class A FAD monooxygenase, 1 FMO-like, 1 DUF3328), 5 `truncated_model` (two P450 domains whose
   alignments start at match state 175 and 188, AFUA_6G09730 and AFUA_6G13945, both with their heme cysteine; an
   alpha/beta-hydrolase domain at 41 % of PF07859, AFUA_6G09520; a terpene-synthase domain at 42 % of PF19086 in the
   787-residue AFUA_6G09770; a class A FAD monooxygenase whose GxGxxG lies before its alignment, AFUA_6G12060, two
   InterProScan locations chained into one domain) and **1 `degraded`**: AFUA_6G13970 (BGC_009), a class A FAD
   monooxygenase whose motif reads `GGSIAG` (the second glycine of GxGxxG is a serine, residue 9), its DG pair intact.
   62 of the 93 site rows have a PIRSR, CDD or SFLD site at the same residue (every PLP lysine, for instance). The
   annotator read the 18 MB JSON in 0.08 s and aligned the 32 domains in 0.03 s; the step took 5.5 s at 0.25 GB of
   maximum resident memory, and a cached re-run aligned nothing and wrote the same evidence table, byte for byte.
   antiSMASH's own `--asf` P450 check on AFUA_6G08460 says "active site cysteine inconclusive"; this rule finds its heme
   cysteine on state 411 (`competent`): the declared overlap of §7.

   **T334's rules** (2026-10-21; the same tree, every other annotator from its cache, `catalytic_integrity` and
   reconciliation rerun, base `5769ba7` against the branch): 35 domains on 33 genes (144 genes without a rule domain),
   139 rows (104 `catalytic_site`, 35 `integrity_status`): 28 `competent`, 6 `truncated_model`, 1 `degraded`. The three
   new rules found one domain each: the serine carboxypeptidase AFUA_6G00310 (BGC_001, PF00450 `competent`: Ser205,
   Asp410, His489), GliM, the gliotoxin O-methyltransferase AFUA_6G09680 (BGC_007, PF00891 `competent`: His338, where
   PIRSR annotates "ACT_SITE: Proton acceptor"), and AFUA_6G03375 (BGC_003, a 107-residue fragment of a PF00144 domain at
   23 % of the model's extent, `truncated_model`, its tyrosine present). The GD motif added two `present` sites to each
   of the three FAD monooxygenase domains and changed no label (AFUA_6G13970 stays `degraded` by its GxGxxG serine); no
   PF00561 or PF00082 domain is on the chromosome, so PhaC's cysteine and proteinase K change nothing here. The base's 125
   rows are all there with the same labels, residues and reasons; they differ only in `db_version` (the rules file's
   sha256) and the `evidence_id` made from it, and the three FAD monooxygenase labels list the two GD sites. Reconciliation
   (P16: E1 needs integrity `competent` or `not_applicable`, and both genes were `not_assessed` without a rule) moved
   **two genes from E3 to E1, their roles unchanged**: AFUA_6G00310 (other_enzymatic; Swiss-Prot Fungi
   carboxypeptidase cpdS, P52719, identity 0.76; reaction class EC 3.4.16.-) and AFUA_6G09680 (tailoring; Swiss-Prot Fungi
   GliM, Q4WMJ5, identity 1.00; EC 2.1.1.-); AFUA_6G03375's integrity went from `not_assessed` to `truncated_model`
   (role unknown_conserved, E3, unchanged). Levels E1 13 → 15, E3 158 → 156; roles unchanged; `integrity_fraction`
   BGC_003 1.0 → 0.83 and BGC_007 0.625 → 0.667.

   **T365's rules** (2026-10-21; a copy of the same tree, every other annotator from its cache, base `bad22b2` against the
   branch, its 27 models installed by `bootstrap_catalytic_integrity` into a scratch asset root, no network): 38 domains on
   35 genes, 153 rows (115 `catalytic_site`, 38 `integrity_status`; 35, 33, 139, 104 and 35 before): 31 `competent`, 6
   `truncated_model`, 1 `degraded`. The thioester reductase rule found the R domains of the chromosome's two NRPS-like
   A-T-R proteins, both `competent`: AFUA_6G08560 (BGC_006, the domain decision 43 named: Tyr840 and Lys844 of its YAQSK,
   coverage 1.0) and FsqF, AFUA_6G03480 (BGC_003: Tyr1064 and Lys1068, coverage 0.94; T334's survey of the genes without
   a rule domain did not list it, its PLP domain, PF00266, having one). The Tgs1 rule found the Tgs1-family
   methyltransferase AFUA_6G08610 (BGC_006, `competent`: Asp80, Glu105 on the ribose acid's state, Trp157 of its SPPW
   motif). The Walker B aspartate is present on the four ABC domains (AFUA_6G03470 Asp549 and Asp1208, AFUA_6G03580 Asp625
   and Asp970), whose labels stay `competent`. The base's 139 rows are all there with the same labels, residues and
   reasons; they differ in `db_version` and `evidence_id` (the rules' sha256), and the ABC rows in their
   `residues_source` (the new references' residues) and the labels' `sites` (the aspartate). Reconciliation: AFUA_6G08560
   and AFUA_6G08610 go from integrity `not_assessed` to `competent`; no gene's level, role or flag and no BGC record
   changes (levels E1 15, E2 1, E3 156, E5 5 on both sides). A cached re-run aligned nothing and wrote the same evidence
   table, byte for byte.

   **T388's change** (2026-10-21, the user's decision 44; a copy of T365's tree, base `f07e7c6` (T365) against the branch,
   T365's 27 installed models, no network): the same 38 domains on 35 genes and the same 153 rows (115 `catalytic_site`,
   38 `integrity_status`) with the same labels, residues and reasons. The one PF00450 domain of the chromosome,
   AFUA_6G00310 (BGC_001), stays `competent` with its Ser205, Asp410 and His489 present; its Asp410 row now says
   `essential: false` and the label's `sites` list the aspartate as supporting. Every row differs in `db_version` and
   `evidence_id` (the rules' sha256), and AFUA_6G00310's three site rows in `residues_source` (CPY's residues). No gene's
   level, role, integrity or flag and no BGC record changes (levels E1 15, E2 1, E3 156, E5 5); the p450 rows are byte
   for byte the base's. The model set is unchanged, so an install made for T365's rules serves these (the pre-flight
   passed on it) and `funsuite setup --tools catalytic_integrity` need not run again. A cached re-run aligned nothing and
   wrote the same evidence table, byte for byte.

   **T486's rule** (2026-10-28; a copy of the main checkout's Af293 tree of 2026-10-23, `GCF_000002655.1`, every annotator
   but MEROPS and the P450 grouping from its cache, `reference_homology` left out because this host's reference databases
   are builder 1; base `6480a2f8` against the branch, 28 models installed by `bootstrap_catalytic_integrity` into a scratch
   asset root, no InterProScan run: `interproscan_ingest` ran 0 chunks): 159 domains on 148 genes where the base has 158
   on 147 (degraded 13, truncated_model 20 on both sides, competent 125 to 126). The one added domain is the PF00135
   domain of AFUA_7G01180 (BGC_048_NC_007200.1, coverage 0.9494 of the model's extent, `competent`): its serine is Ser237, its histidine
   His476 and its acid Glu367, each `present`. Of the 1,066 genes that one changes (role, class, subclass, integrity and
   summary; §6.2, card T486), and BGC_048's role counts, tailoring profile and unknown fraction with it; the 1,065 other
   genes keep every field but `evidence_ids`, in which each catalytic row has a new id because `db_version` is the rules
   file's sha256. Every other label is the base's.
9. **The heme-Cys motif (T488, annotation pack of 2026-10-28, comparison row B22; catalytic version 2).** The
   `catalytic_site` row of the P450 heme-thiolate Cys (`p450_heme_thiolate:heme_cys`) carries `motif_canonical`: whether the ten
   residues around the Cys (seven before, two after) are the canonical heme-binding signature **F-x-x-G-x-R-x-C-x-G**,
   with `motif`, `motif_window` (the residues, `null` and `motif_canonical` `null` when the protein ends first),
   `motif_source` and a `motif_note`. It is evidence beside the label and no rule of it: the label rests on the cited
   residue alone, and the *R. edulis* run has the Cys in 57 of 59 P450s (2 not covered: truncated domains) but the canonical
   motif in 45 (14 with another motif and the Cys present), so a non-canonical motif does not degrade a domain. PROSITE
   PS00086 (`[FW]-[SGNH]-x-[GD]-{F}-[RKHPT]-{P}-C-[LIVMFAP]-[GAD]`) is the looser pattern of the same region; the signature
   counted is the report's. The motif is a FunSuite heuristic (`funsuite-heuristic:catalytic-site-check`) in code
   (`catalytic.SITE_MOTIFS`), not in the rules file, whose sha256 is the rows' `db_version`. *Measured* (`GCF_000002655.1`,
   the 23 Oct tree from its caches, 32 P450 genes): 30 heme-Cys rows, 21 canonical and 9 not; no label, role or level
   moves; the only table that changes is `catalytic_integrity.tsv` (the qualifiers).

## 17. The characterized-reference annotator (`reference_homology`, T270)

The annotator `reference_homology` (`src/funsuite_bgc_np/bgc_annotate/refhits.py`) is a default one (decision 38) and
the only E1 path (§5): a reaction-level claim needs a characterized reference. It searches every protein of the
consolidated BGCs (§1; decision 41's scope, the BGC proteins of every BGC Mining tool) with DIAMOND against four
reference databases, one per source (clean provenance: a derived subset is never a database of its own), and writes one
`ref_hit` row per hit. It writes evidence, never a role or a level (§3.3): its level hint marks an **E1 candidate**, which
reconciliation (T279: class consistency, P1's P450 identity) and integrity (T277) confirm or not.

1. **The sources** (`src/funsuite_bgc_np/refhits_db.py`; every file pinned by size and sha256, downloaded only by
   `funsuite setup --tools refhits`; licences read on 2026-10-20):

   | Database (`db_name`) | Release (`db_version`) | Files | Licence | What a reference carries; `experimental` when |
   |---|---|---|---|---|
   | `mibig` | `5.0rc1 (pre-release)` (T491, board decision 58 U4: a release candidate, the newest MIBiG 5 file, flagged in every version string; item 12) | `mibig_json_5.0rc1.tar.bz2` (the pinned entries; `dl.secondarymetabolites.org`), `mibig_json_4.0.tar.gz` (the loci of 4.0) and `mibig_prot_seqs_4.0.fasta` (Zenodo record 14835872, version 4.0.1; T264's pins), and the NCBI nuccore records of the entries 4.0 does not cover (fetched by setup, pinned by content) | CC BY 4.0 (MIBiG's licence for 4.0, the record's metadata and the site footer; the 5.0rc1 archive states none of its own: to be confirmed when 5.0 final is published); NCBI places no restriction on its records (the submitters may claim rights) | the proteins of the **active** entries whose taxon has **Fungi** (NCBI taxid 4751) in its lineage (`<entry>:<protein id>`; pending entries and the 125 retired fungal entries are left out and counted), the product, the gene-function categories and details of the entry's gene annotation (`mibig_category`), the organism; experimental when the gene's function carries evidence (the four methods of the pinned schema `gene/function.json` are all experiments: Activity assay, Heterologous expression, Knock-out, Other in vivo study) |
   | `mite` | `1.32` (Zenodo record 23469341, 2026-10-19) | `mite_data-1.32.zip` (`mite_data/data/*.json`, `fasta/`, `metadata/summary.csv`) | CC0 1.0 (the record's metadata; `LICENSE` and README of `mite-standard/mite_data`) | the protein of every **active** entry (`MITE#######`), the enzyme name and description, the MIBiG accession, the reactions (`tailoring` terms, description, evidence codes) and the organism's kingdom (`Not found`: `taxon_is_fungal` unknown); experimental when a reaction has an evidence code other than `Inference from genomic data and chemical structure` (`mite_schema` 1.8.5's codes: In vitro assay, Heterologous expression, Knock-out studies, Site-directed mutagenesis, Chemical probe, Isothermal titration calorimetry, Surface plasmon resonance) |
   | `swissprot_fungi` | `2026_03` (02-Sep-2026) | `uniprot_sprot_fungi.dat.gz`, UniProt's fungal taxonomic division of the current release | CC BY 4.0 (UniProt's `LICENSE`; each entry's copyright lines) | every reviewed fungal entry (primary accession; secondary accessions, entry and sequence version, gene names kept), the recommended name, the `FUNCTION` text (evidence tags removed), the EC numbers of the description and the catalytic activities, each with the `ECO` codes written on it (since T490: `ec_evidence`, `ec_experimental`), the `DR   KO;` KEGG Orthology cross-references (`kegg_ko`: none in this release, item 11); experimental (since T445) when a `FUNCTION` sentence of the category `activity`, or a `CATALYTIC ACTIVITY` line, carries `ECO:0000269` (an EC number alone, cluster membership, a phenotype and a localisation do not; item 10), the PubMed ids of that evidence kept |
   | `funbgcs` | `2026-10-02+654b43f` | `funbgcex/data/proteins.csv` of `ydmatsd/funbgcex` at commit `654b43f`, and its `LICENSE` | MIT (the repository's `LICENSE`, Copyright (c) 2025 Yudai Matsuda; the data repository `ydmatsd/funbgcex-data` is MIT too; the FunBGCs site and its Zenodo deposit, 10.5281/zenodo.8126803, state no licence of their own: "other-open") | the protein (`PROT######`), its curated name, organism, FBGC/FPROT entry and metabolite; **never experimental**: FunBGCs records the BGC's metabolite and a curated name, no per-protein evidence |

   Swiss-Prot's division file is replaced at every UniProt release, so its pin holds until 2026_04. After that, setup
   reads the same release from `previous_releases/release-2026_03/knowledgebase/uniprot_sprot-only2026_03.tar.gz`,
   streamed (only its first member, `uniprot_sprot.dat.gz`, is read; checked on release 2026_02's archive), keeps the
   entries whose lineage holds Fungi, and refuses the result unless the database it gives has the sha256 the division
   file's gives (`ReferenceSource.built_sha256`). Measured on the current release's full `uniprot_sprot.dat.gz`: 38,451
   fungal entries, the same two sha256 as the division file (the 2026_03 archive itself is not published yet).
2. **The build** (`bootstrap_refhits`, the setup tool `refhits`, `KNOWN_TOOLS`, helper `mibig_blast`). Each source becomes
   `<db>.faa` (normalized sequences named by reference id), `<db>.refs.tsv` (`<ref id>\t<json>`, the keys below) and
   `<db>.dmnd` (`diamond makedb`, the DIAMOND of `funsuite-mibig-blast`), in `third_party/refhits`
   (`FUNSUITE_REFHITS_DIR`). A protein with no usable sequence (§1.5) is left out and counted; a repeated record of one
   protein is kept once; two records of one id with two sequences fail the build. Everything is built in a staging
   directory and lands only once all of it is built; the downloads are then deleted. `manifest.json` records the builder
   version, DIAMOND's version, each source's pins, route, parse counts, entries, fungal and experimental counts, the
   sha256 of its FASTA and metadata, every file's size, its taxonomic scope (`taxon_scope`, and
   `reference_taxon_scope`: item 11) and, for Swiss-Prot, the per-EC and KO counts (`ec_and_ko`) and, for MIBiG (T491, item 12), the entries
   by status, the proteins by route, the taxonomy archive and the content manifest. The setup step requires `taxdump`
   (`SetupStep.requires`): the fungal MIBiG scope is resolved with the pinned NCBI Taxonomy, installed first. The pre-flight (`refhits`, the
   annotator's `required_tools`; `required_tools_for_step("bgc_annotate")` lists `refhits` alone, never `taxdump`) verifies DIAMOND and that the
   manifest names this builder, these pins, the package's leakage list, the sha256 of the committed MIBiG content manifest and the sha256 of
   the taxonomy archive the fungal entries were chosen with, and that every file has the recorded size; nothing is built and the taxonomy index
   is not read. **The DIAMOND that searches is the DIAMOND that built the databases** (T487, annotation pack of 2026-10-28, comparison row A17):
   the pre-flight runs `diamond version` in `funsuite-mibig-blast` and compares it with the manifest's `diamond_version`, and any difference (or a
   manifest that records none) fails it, naming both versions and `funsuite setup --tools refhits`, which finds the installation not ready and
   builds the databases again with the DIAMOND now installed (`diamond_build_problem` of `mibig_blast.py`; `check_refhits_health` reports
   `diamond_version` and `diamond_version_at_build`). The runner's cache key already held the runtime version; until T487 two installs could
   still search the same references with different releases. The same check guards the other DIAMOND databases of the same env, which record the
   same field: MEROPS (§20), TCDB (§21) and the known regulators (§15.4). The env file still says `diamond>=2.1.21` (`workflow/envs/mibig_blast.yaml`;
   the host here has 2.2.8): the exact pin `diamond==2.2.8` is **owed to T450** with the other env-file changes, because a comment-only edit of that file
   renames Snakemake's env on every host; once it is made, a host whose env was built with another DIAMOND fails this check until `funsuite setup`
   rebuilds its four databases (about 112 MB downloaded for `refhits`).
3. **Benchmark mode** (§5 rule 5, §10). Setup also builds `<db>_benchmark.faa` / `.dmnd` for each source without the
   leakage proteins (`src/funsuite_bgc_np/resources/refhits/leakage.tsv`, package data, a copy of
   `tests/fixtures/annotation/gold/leakage.tsv` that a test keeps equal; the benchmark databases are rebuilt when it
   changes) and their neighbours: a reference is a leakage protein when it has the sequence key of one, or one of its
   accessions (protein or UniProt, compared without the version); the leakage proteins' sequences (from those references)
   are searched against each database with the search's options and every target (`--max-target-seqs 0`), and a target
   at >= 95 % identity is a neighbour. `benchmark_excluded.tsv` names each reference left out and why; the metadata is
   shared. The benchmark databases are searched by `funsuite refhits --benchmark` and by the annotator when
   `ReferenceHomology.benchmark` is set (T282 drives it; the step itself never sets it), whose cache key and database
   names (`<db>_benchmark`) differ.
4. **The search** (DIAMOND's options, each verified in DIAMOND 2.2.8's `diamond help` and its wiki): `diamond blastp
   --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50 --outfmt 6
   qseqid sseqid pident length qlen slen qstart qend sstart send evalue bitscore qcovhsp scovhsp --threads <CPUs>`, once
   per database, on chunks of 500 proteins named by sequence key, each chunk with every CPU (like DeepLoc's in
   `localization`), under the step's time limit; DIAMOND's four tables are kept in
   `raw/reference_homology/<chunk>/diamond_<db>.tsv`.
5. **Rows** (`ref_hit`, `sequence_similarity`, `tool` `DIAMOND`, `method` `upstream:diamond@<version>`): one per hit,
   database by database in the order above, best first (bit score, E-value, reference id). `feature_id`
   `<db>:<reference id>`, `feature_label` the reference's name and organism, `q_start`/`q_end`, `score` the bit score,
   `evalue`, `identity` (`pident`/100), `q_coverage` and `t_coverage` (DIAMOND's `qcovhsp` and `scovhsp`/100). The
   qualifiers carry the reference's metadata, the same keys for every source (`null` / `[]` where it records nothing):
   `database`, `release`, `reference_id`, `accession`, `name`, `function`, `ec`, `ec_evidence` (T490: Swiss-Prot's
   EC number, each with the `ECO` codes written on it; `null` for the other sources), `ec_experimental` (the ECs with
   `ECO:0000269` on their own `CATALYTIC ACTIVITY` line or description tag), `kegg_ko` (the `DR   KO;` ids), `organism`,
   `taxon_id`, `taxon_is_fungal`, `experimental` (since T468 the E1 *level* flag of the row, made when the rows are read: any experimental
   evidence of the function, item 14), `experimental_activity` (T468, the *function* flag: a shown activity), `ec_transferable` (T468: the EC
   numbers that may transfer), `experimental_basis`, `experimental_claims` (T445: Swiss-Prot's claim categories with
   experimental evidence, `null` for the sources that are not read per claim), `activity_claims` (the experimentally evidenced
   activity claims that make the entry experimental: section, category, sentence, evidence codes and PubMed ids, the
   pattern that decided, how its evidence was found), `mibig_accession`, `mibig_category`, `mite_accession`,
   `mite_reaction`, `source_details` (per source: MIBiG's entry version, gene id and name, compounds and whether a
   function was recorded without evidence; MITE's UniProt and GenPept ids, references and evidence codes; Swiss-Prot's
   entry name, secondary accessions, versions, gene names and the PubMed ids of its experimental evidence; FunBGCs' entry,
   metadata and why it is not experimental), plus `rank` (in its database), `s_start`, `s_end`, `q_length`, `s_length`,
   `alignment_length`, `e1_candidate`, `level_rule` and `level_note`, and, on an E1 hit whose reference shows no activity,
   `function_withheld` (the reason, T468; it replaces T445's `e1_withheld`). **Level hint**
   (`TOOL_DEFAULTS["bgc_annotate"]`, a `FIXED_SECTIONS` constant until T282 calibrates it; the web job records it):
   `E1` for a reference with experimental evidence of its function (`experimental`) at identity >= `ref_hit_e1_min_identity` (0.50) with both coverages >=
   `ref_hit_e1_min_coverage` (0.80), the pack's A03 thresholds; `E3` at identity >= `ref_hit_e3_min_identity` (0.30);
   `E4` below. P1's P450 identity (0.70) is reconciliation's: the annotator does not class the protein.
6. **Coverage.** `metadata.annotator_summaries.reference_homology`: per database its title, release, entries, gene rows,
   genes with a hit and genes with an experimental hit; the genes in scope, with a hit, with a fungal hit, with an
   experimental hit (the level), with a hit to a reference that shows an activity (`genes_with_experimental_activity_hit`), with an E1 candidate (and which) and the E1 candidates none of whose references shows an activity (`genes_with_e1_function_withheld`, `e1_function_withheld_genes`, T468); gene rows per level hint; the evidence rules (`evidence_rules`); the thresholds; the rows; DIAMOND's
   version, options, proteins searched now and from the cache, hits now and wall time; `benchmark`; the taxonomic scope of
   each database (`taxon_scope`, T490), and the MIBiG release of this search apart from KnownClusterBlast's data version (T491:
   `refhits_mibig_release` `5.0rc1`, `refhits_mibig_release_status` `pre-release` and a note; the KnownClusterBlast rows record antiSMASH's
   bundled `data_version`, 4.0, on their own database record, decision 56). One tool run, `DIAMOND`, with the four databases (release,
   `db_version` `5.0rc1 (pre-release)` for MIBiG, and the sha256 of the FASTA searched); the scope is also in the run's parameters, so a
   change of scope or of release runs every protein again.
7. **Cache and wiring.** The cache key holds DIAMOND's version, the options, each database's release and FASTA and
   metadata sha256, the builder version, the taxonomic scope and `benchmark`; **what decides only how DIAMOND's tables are
   read** (the level-hint thresholds, the evidence rules that say what counts as experimental and as a shown activity, this
   module's rows version and the vocabulary version) is the **reading key** since T468 (as T333 gave `interproscan_ingest`,
   `dbcan`, `kofamscan` and `eggnog_mapper`): a change of it makes the runner read each cached chunk's kept tables
   `raw/reference_homology/<chunk>/diamond_<db>.tsv` again (`ReferenceHomology.reread`) and run DIAMOND on nothing, and a cache
   written before T468 is read again the same way when its tool run is this run's (a chunk whose tables are gone is searched again);
   a re-run with nothing changed runs no DIAMOND and writes the same bytes, and the rows do not depend on the CPU count. No BGC Mining tool and
   no run of another annotator is read, so every Snakemake run, CLI run and web job has it (`annotators_for_bgc_mining`);
   `refhits` is pre-flighted before BGC Mining in a web job. The standalone `funsuite refhits` (Snakemake adapter
   `refhits`, `timeouts.refhits`) searches a sample's BGC proteins, writing `<sample>/refhits/` (`refhits.tsv`: one line
   per hit with the query, its locus tags and BGCs, the reference's metadata and the level hint; `refhits.json`; DIAMOND's
   tables in `raw/`), or the proteins of `--fasta` into `--output`, `--benchmark` on the benchmark databases.
8. **The legacy MIBiG search** (card step 5). Consolidation's MIBiG search (`mibig_blast`) also runs DIAMOND against
   MIBiG proteins, but it is antiSMASH's KnownClusterBlast scoring of a whole BGC against antiSMASH's MIBiG data: it ranks
   MIBiG clusters (`mibig_top_hit`, read by Chemical Classification, Chemical Structure's analog hit and
   `context_ingest`), never a protein's function, and §7 keeps it BGC context. It does not overlap this annotator at the
   protein level, so its retirement is not proposed.
9. **Measured** (2026-10-20, this host, DIAMOND 2.2.8, 10 CPUs). *Build*: 195 MB downloaded and 85,402 reference
   proteins in 102 s at 0.71 GB of maximum resident memory, 260 MB installed: MIBiG 40,007 proteins of the 2,437 active
   entries (6,978 records of pending entries and 2 repeated records left out; 4,033 fungal, 908 experimental), MITE 519
   (17 retired entries left out; 160 fungal, 493 experimental), Swiss-Prot Fungi 38,451 (12,724 experimental by T270's entry-level reading, 4,363 read per claim since T445, item 10), FunBGCs
   6,425 (2 proteins with an internal stop left out; none experimental). *Benchmark*: the 167 leakage proteins (166
   sequences) were all found; left out: MIBiG 158 + 3 neighbours, MITE 7 + 0, Swiss-Prot 130 + 17, FunBGCs 121 + 26;
   the 166 sequences searched with `funsuite refhits --benchmark` have 0 hits at >= 95 % identity (467 against the full
   databases, 426 of them identical). *Search*, on Af293 chromosome 6 (`NC_007199.1`, T277's tree, 9 BGCs, 177 proteins):
   4,185 rows on 118 genes (MIBiG 1,255 rows on 88 genes, MITE 171 on 30, Swiss-Prot 1,611 on 112, FunBGCs 1,148 on 74);
   104 genes with a hit to an experimental reference, 115 with a fungal reference, 45 with an E1 candidate (80 rows
   `E1`, 2,232 `E3`, 1,873 `E4`). The known clusters find themselves: gliotoxin (BGC_007: gliZ, gliI, gliJ, gliP, gliC,
   gliM, gliG, gliK, gliA, gliN, gliF and gliT at identity 1.0 to their Swiss-Prot entries with experimental evidence),
   fumisoquin (BGC_003: fsqA-fsqG), fumiquinazoline (BGC_008: fmqA-fmqD to MIBiG BGC0000355, fmqE to Swiss-Prot) and
   pyripyropene (BGC_009: pyr1-pyr9), and AFUA_6G09760/09770 to the sesterfisheric acid and sesterfisherol synthases of
   *A. fischeri* (identity 0.76 and 0.87). Fumagillin and pseurotin lie on chromosome 8, outside this sample. 11.4 s and
   0.51 GB for `funsuite refhits` on the sample; in a run of the seven default annotators (the others from their caches)
   15.5 s; a cached re-run 4.7 s and the same bytes; a fresh run at 2 CPUs (26.6 s of DIAMOND) the same bytes.

10. **Swiss-Prot evidence is read per claim (T445, decision 56, plan section 7 "Q3", audit C05).** T270 called a Swiss-Prot
    entry experimental when `ECO:0000269` stood anywhere on its `FUNCTION`, on an `EC=` of its description or on a
    `CATALYTIC ACTIVITY`: 12,724 of the 38,451 fungal entries, among them every cluster enzyme whose only experiment
    shows that its gene belongs to a cluster ("part of the gene cluster that mediates the biosynthesis of X" with the
    deletion that abolishes X). On Af293, 65 of the 72 E1 genes rested on Swiss-Prot alone. Now:
    - **What the flat file holds** (checked on the pinned 2026_03 file, 33,253 `FUNCTION` comments): the evidence of a
      `FUNCTION` comment is written once, as a trailing group `{ECO:0000269|PubMed:149131, ECO:0000305|PubMed:123642}`
      (30,995 comments carry one group, the others none, none a group in the middle), and each sentence is attributed
      inline, `(PubMed:149131)`, `(By similarity)`, `(Probable)`. UniProt's own JSON keeps the union too. So a sentence's
      evidence is read back (`refhits_claims`): the codes the group gives the PubMed ids the sentence cites; `(By
      similarity)` is `ECO:0000250`, `(Probable)` `ECO:0000305`; a sentence that cites nothing in a comment where others
      cite has the evidence no sentence cites; a comment that cites nowhere has the whole group for every sentence; a cited
      id the group does not list gives no evidence.
    - **Categories** (one per sentence): `activity` (the protein itself is the agent of a chemical transformation, of
      binding or of the transport of a substrate, judged from the reviewed verb list), `activity_hedged` (a hedge inside
      the activity's own clause: supports E2 or E3 only, so it gives no E1), `pathway_membership`, `phenotype`,
      `localisation`, `other`. A membership pattern wins unless the protein is the subject of "catalyzes"; a regulator's
      "regulates X" is an activity only with a DNA-binding or direct-control statement (`directly`, EMSA, ChIP, reporter, "binds
      to the promoter"), a transporter's or regulator's knockout phenotype never is. The agent is the protein only when the
      sentence says so: an implicit subject ("Catalyzes ..."), "<class> that <verb>", "It/This enzyme", one of the entry's
      own names (gene, ORF and locus names, and the gene-like last word of its names) as the subject, as the agent of a
      passive ("oxidized by gliT") or of a transformation noun ("helB3-mediated oxidation", "the hydroxylation of X by
      psoD"); the steps of the neighbouring enzymes that a cluster entry narrates are `other`.
    - **Other sections.** A `CATALYTIC ACTIVITY` line with `ECO:0000269` on its `Reaction` is an `activity`; an EC number with
      the evidence is not (kept as `source_details.ec_with_experimental_evidence`); a Rhea id counts only from a segment of
      such a line (`source_details.rhea_experimental`). `PATHWAY`, `DISRUPTION PHENOTYPE` and `SUBCELLULAR LOCATION` give
      their own category to `experimental_claims`.
    - **What a reference carries** (builder version 2, 3 since T490: item 11): `experimental` (as the parser stores it: an experimentally
      evidenced activity, the E1 path of T445; **since T468 the rows no longer copy it for Swiss-Prot**: their `experimental` is the E1
      level flag and `experimental_activity` the function flag, item 14), `experimental_claims` (the categories with experimental
      evidence) and `activity_claims`; the manifest records the patterns file's version, sha256 and curation status. T445 had
      `reference_homology` write `e1_withheld` on a hit that T270's reading would have made an E1 candidate (E3 with the reason);
      T468 removed it (that hit is E1 again, with `function_withheld`). **Users re-run `funsuite setup --tools refhits`** (the
      pre-flight refuses databases of an earlier builder version and names the command).
    - **The patterns are data and the PI's** (`resources/refhits/function_sentence_patterns.yaml`, `version` 1.0.0,
      `curation_status: proposed`): the verbs (3rd person, base, participle, -ing, by kind), the nouns of a transformation,
      the membership, phenotype and localisation patterns, the hedges and negations, the clause boundaries. Decision 56 leaves
      the verb and pattern lists to the PI: **approval is pending**. `tests/test_refhits_claims.py` pins what they decide on
      real sentences.
    - **Validation (provisional).** `tests/fixtures/annotation/claims/validation_sample.tsv` holds 275 sentences drawn by a
      seeded hash from the 39,555 experimentally evidenced `FUNCTION` sentences of the pinned file (150 of the category
      `activity`, 125 of the others, for the PI and a second annotator: `validation_sample.blind.tsv` has no category).
      One annotator, the one who wrote the patterns, read them blind (the sentence, the entry and its own names; 5 of the
      275 not blind): 149 of the 150 sentences called `activity` are activities (0.993; the miss is ice nucleation, a
      phase transition); of the 160 sentences that annotator called activity, the patterns call 149 (0.93; the others are
      compound sentences where a membership pattern wins, a plural subject, "mediates the transport of"). A fresh draw of 60
      `activity` sentences with another seed (`heldout_activity_check.tsv`), read after the patterns were final, gave 57
      (0.95); two of its three misses were then fixed, the third is the complex as the agent. The decision's pass (two
      annotators, `activity` precision of 0.90 or more) is **not yet met**: the second annotator and the PI have not read it.
    - **Known limits of the rule as decided**: a membership pattern wins over an activity in the same sentence unless the
      verb is "catalyzes" (432 experimentally evidenced sentences of the 2026_03 file have both, 428 of them with another verb; "Binds X and is required for
      Y" is membership); a regulator or a transporter whose text says no assay is E3 (gliZ, gliA, atrC); "involved in" is
      membership however specific the step ("pyr3 and pyr9 are involved in the conversion of ... through cycles of oxidation
      and acetylation").
    - **Measured** (2026-10-28, the whole Af293 tree of `GCF_000002655.1`, 1,066 genes, DIAMOND 2.2.8; base and branch both
      re-run on a copy of the tree, the other annotators' caches reused and InterProScan not run, the base reproducing the
      tree's own 72 E1 genes). Swiss-Prot Fungi: 4,363 of 38,451 entries experimental (12,724 before, none gained): of the
      8,361 that lose it, 9 had an EC number only, 1 no category with experimental evidence, 83 a hedged activity among other
      claims, and the rest experiments of cluster membership, a phenotype, a localisation or other statements (membership
      alone 1,166, a phenotype alone 199). The reference hits of 123 genes at the E1 thresholds are withheld (258 genes had an
      E1 candidate before, 149 have one now). Gene levels: E1 72 to 31, E2 9 to 14, E3 948 to 984, E5 37 unchanged (41 genes
      leave E1: 5 to E2, 36 to E3; none enters); no role changes; 13 genes lose their `reaction_class` and 2 change it (it
      comes only from an E1 reference). Of the 31 that stay, 24 rest on Swiss-Prot alone, 4 on MIBiG alone (3 of them on a
      knock-out only: card T468), 1 on MITE alone and 2 on MITE and Swiss-Prot.
11. **Evidence per EC number, KEGG Orthology cross-references and the taxonomic scope (T490, board decision 58, comparison rows
    A11, A08 and A09; builder version 3).** What T445 already covered is the entry: it reads each claim of a Swiss-Prot entry
    on its own (`refhits_claims.py`: the `FUNCTION` sentences, the `CATALYTIC ACTIVITY` lines with their EC numbers and their
    own `Evidence=`), and the entry's `experimental` is an experimentally evidenced *activity*. T490 adds, on the same
    parser and without a second one, what the EC consensus and the KO support need **per EC number**, and it leaves the entry's
    flag, every level and every role as T445 made them.
    - **Per EC** (`refhits_claims.ec_evidence`, Swiss-Prot only; `null` in the other sources, which record no evidence per EC):
      `ec_evidence` maps each EC number of `ec` (the description's, then the `CATALYTIC ACTIVITY` lines'; the stored JSON
      has sorted keys, so `ec` keeps the order) to the `ECO` codes written on it, sorted: the tag that follows `EC=<ec>` in the description (it belongs
      to that EC alone, the other ECs of the entry have their own), and the `Evidence=` of the reaction of each `CATALYTIC
      ACTIVITY` line that names it, united where an EC has both; `[]` where the EC carries none. `ec_experimental` lists the
      ECs with `ECO:0000269` among their codes, that is on their own `CATALYTIC ACTIVITY` line or their own description tag.
      This is a different question from the entry's flag: an EC number with the evidence is **experimental for that EC** and
      still no claim of an activity, so an entry can have an experimental EC and not be `experimental` (487 of the 3,470
      entries that have one), and an `experimental` entry can have no experimental EC (780 of its 3,763 with an EC): the
      entry's flag is E1's, the per-EC lists are for the EC consensus and `reaction_class`, which names the ECs of one
      reference whatever their own evidence (A11: 14 of the 37 Af293 E1 references behind a `reaction_class` are
      experimental only through `FUNCTION` text). Nothing reads them yet: no level, role or class moves. The ECs and their
      order equal what T445 stored in `ec` for all 38,451 entries; `source_details.ec_with_experimental_evidence` keeps its
      meaning (an experimental tag on a description EC).
    - **Measured on the pinned 2026_03 division file** (the manifest's `swissprot_fungi.ec_and_ko`): 17,090 entries have an EC
      (19,050 ECs, 6,910 of them with no tag at all); 3,470 entries have at least one experimental EC (3,989 ECs), all among the
      7,099 entries that T270's reading flagged experimental and had an EC; 3,763 of the 4,363 entries that T445 keeps
      experimental have an EC.
    - **KEGG Orthology** (`kegg_ko`, the `DR   KO; K13953; -.` lines): the parser reads them (a `DR   KO` line with no
      `K#####` id fails the build) and **the pinned release has none**: 0 of 38,451 entries. UniProt stopped writing the KO
      cross-reference with release 2020_06 (the entry history of P00330, ADH1_YEAST: its release 2020_05 has `DR   KO;
      K13953; -.`, 2020_06 and every later one none; the REST service of 2026_03 rejects `xref_ko` as a return field and its
      ID-mapping tool offers KEGG but no KO), so the S2 support of an eggNOG KO that T493 wants (a Swiss-Prot reference linked to the
      same KO) cannot rest on this field. What the entries do carry is `DR   KEGG; <organism>:<gene>; -.` (27,505 lines): a
      KEGG *gene*, not a KO, whose mapping to a KO is KEGG's. Card T496 asks how a KO is to reach the references.
    - **The taxonomic scope** (board decision 58, U4 and U5): Swiss-Prot is UniProt's fungal division, read whole, never narrowed
      to Ascomycota (35,345 of its 38,451 entries have Ascomycota in their own lineage, 3,106 are other fungi). The constant
      `refhits_db.REFERENCE_TAXON_SCOPE = {"swissprot": "fungi_division", "mibig": [4751]}` states it; since T491 (builder
      version 4) the MIBiG database is the fungal MIBiG 5.0rc1 set (item 12) and `TAXON_SCOPE_RECORD` says in words for each
      database what it holds (MITE is not narrowed: it flags the fungal entries with `taxon_is_fungal`). The manifest records `reference_taxon_scope` and, per database, `taxon_scope` (Swiss-Prot: `Fungi (UniProtKB
      taxonomic division; NCBI taxid 4751)`); the annotator's parameters and its summary carry the scope of each database,
      and the pre-flight refuses an installation built for another one: a change of scope is a data bump.
    - **Rebuilt** (builder version 3, the same pinned `uniprot_sprot_fungi.dat.gz`, sha256 `f48c3750...`): the four FASTA
      files and the benchmark FASTA files are byte for byte what builder 2 gave (same sha256), the `<db>.refs.tsv` carry the
      three new keys and nothing else changed (0 of 38,451 Swiss-Prot entries differ in any other key; the MIBiG, MITE and
      FunBGCs entries gain the three keys as `null`), and `benchmark_excluded.tsv` is the same file (Swiss-Prot 130 leakage
      proteins and 17 neighbours left out, MIBiG 158 and 3, MITE 7 and 0, FunBGCs 121 and 26). **Users re-run `funsuite setup
      --tools refhits` once** (the pre-flight refuses builder version 2); `ROWS_VERSION` 3 runs every protein again
      (DIAMOND only).
12. **MIBiG 5.0rc1, fungal entries (T491, board decision 58 U4; builder version 4).** MIBiG 4.0 retired the gliotoxin entry
    (BGC0000361: "Entry is spread over multiple contigs"), so Af293's gliotoxin BGC found a 2-gene sesterfisherol reference at
    100 %; 5.0rc1 has BGC0003307 "Gliotoxin" active, so the reference set moves to MIBiG 5. The latest-release rule applies:
    **5.0rc1 is a pre-release** (the newest MIBiG 5 file on 2026-10-28; `mibig_json_5.0rc1.tar.bz2`, 701,537 bytes, md5
    `6fac5c08...`, sha256 `a8082602...`) and every version string says `5.0rc1 (pre-release)` (`db_version`, the manifest's
    `release`, the reference's `release`); re-pin to 5.0 final when it is published. The release publishes **no protein FASTA and
    no GenBank archive** (4.0 has both), so the proteins come from two routes:
    - **Selection.** Status `active` and the entry's `taxonomy.ncbiTaxId` with Fungi in its lineage in the pinned NCBI
      Taxonomy (`taxdump`, merged taxids resolved). Of 3,173 entries: 2,598 active, 452 active and fungal (427 Ascomycota, 25 other
      fungi), 60 pending and 125 retired fungal (left out and counted; **T439 will index the retired ones with their status as
      `weak_similarity` only**, decision 56) and 2,536 of other taxa. The KnownClusterBlast route (all taxa) was unchanged by this card and
      reads MIBiG 5.0rc1 too since T536 (`docs/bgc_mining.md` §5.2).
    - **Proteins, route 1: the 4.0 FASTA.** An entry whose loci (accession.version and coordinates, in order) equal the ones
      MIBiG 4.0 recorded takes its proteins from `mibig_prot_seqs_4.0.fasta` (423 entries, 3,999 proteins; BGC0002224 has none in that
      FASTA). **Route 2: NCBI nuccore** (29 entries, 274 proteins): the 26 entries new in 5.0rc1 and the 3 whose locus changed
      (BGC0000088, BGC0001124, and BGC0001857, whose 4.0 locus `MK425157.1:1-28117` is `0..0` in 5.0rc1: the same record, and the
      NCBI route reproduces its 4.0 proteins exactly). Setup fetches each locus' record with E-utilities `efetch`
      (`db=nuccore`, `rettype=gbwithparts`, with `seq_start`/`seq_stop` when the entry names coordinates, the whole record when it
      names `0..0`), at most 3 requests a second with the `tool` parameter (`FunSuite-BGC-NP`) and, when the person running setup
      sets them, `email` (`FUNSUITE_NCBI_EMAIL`) and `api_key` (`FUNSUITE_NCBI_API_KEY`); the policy asks for the developer's registered
      address, which the package does not hold (open point in the card's Outcome). Only a CDS wholly inside the locus is
      translated, by the package's one translator (`genome_io.derive_cds_translation`: `codon_start`, `transl_table`), and it
      must equal the record's own `/translation` or it is left out and counted (`ncbi_nuccore.py`). 14 of the 29 NCBI-route entries
      name an accession with no version in the pinned release: NCBI serves the latest, and the content manifest pins the version served, which setup then
      fetches. An entry that lists `genes.to_add` (MIBiG's own translations) cannot take route 2 and fails the build (none does).
      The gene function, its evidence and the product come from the 5.0rc1 JSON in both routes (the schema of `genes.annotations[*].functions`
      and its four evidence methods is the one of 4.0; 5.0rc1 adds the entry-level `retirement_reasons`, `see_also` and `comment`, which
      are not read; 5.0rc1 records no gene function for BGC0003307).
    - **Pinned by content.** `resources/refhits/mibig_5.0rc1_fungi.tsv` (written by the maintainer script
      `resources/refhits/build_mibig5_manifest.py`, committed) has one line per selected entry: the entry, its version, its loci, the NCBI
      record each locus was translated from, the route, the number of proteins and the sha256 of the sorted sequences. Setup rebuilds the
      set and **refuses to install on any difference** (`MibigContentMismatch`: a source moved, an NCBI record was re-annotated, the
      taxonomy changed); the file's sha256 is recorded in the refhits manifest and the pre-flight compares it. The built FASTA's size and
      sha256 go into the manifest like every source's.
    - **Leakage.** T264's leakage list and its >= 95 % neighbours are applied to the new database like to the others, and the
      benchmark database is rebuilt.
    - **Refresh.** When MIBiG 5.0 final publishes a protein FASTA, re-pin `refhits_db.MIBIG_*` to it (a data bump: the builder version
      moves) and drop route 2 for every entry the FASTA covers; run `build_mibig5_manifest.py` again.

13. **BGC-level similarity to the fungal entries of MIBiG 5.0rc1, from the rows above (T480, board decision 58 U4, comparison rows
    C15 and C17; `bgc_annotate/mibig_entry_similarity.py`; vocabulary 1.10.0).** KnownClusterBlast stays on antiSMASH's bundled
    MIBiG 4.0 (decision 56), which has no gliotoxin (BGC0000361 is retired there); item 12's database holds BGC0003307. Grouping a
    BGC's `ref_hit` rows of the `mibig` database by entry gives a BGC-level similarity with **no new search**: the *R. edulis* method
    (§19), DIAMOND hits, a one-to-one bipartite matching, then the label rule. `reference_homology` writes one
    `mibig_entry_similarity` BGC row per BGC and entry whose matching pairs at least `mibig_entry_min_matched_genes` (2, T523, the
    floor below) genes of the BGC (`Annotator.derives_bgc_rows`: made again from the
    annotator's own gene rows on every run, the cache included, never cached, so never older than the rows they come from; benchmark
    mode makes none; the cache key and `describe()` are unchanged, so no protein is searched again).
    - **A pair** is a `ref_hit` row of the `mibig` database on a gene of the BGC with identity of at least
      `mibig_entry_min_identity` (0.30) and query coverage of at least `mibig_entry_min_query_coverage` (0.25, the *R. edulis*
      number). The search already keeps only hits with both coverages of 0.50 or more (`--query-cover 50 --subject-cover 50`) and at
      most 25 targets per query and database, so the coverage floor adds nothing the search has not done and **a pair to an entry
      outside a protein's 25 best MIBiG hits is not seen**; both are recorded (`search_limits` in the summary). Nothing is searched
      again.
    - **Similarity** (`funsuite-heuristic:mibig-entry-coverage`): `similarity_one_to_one` is the whole percent of the entry's
      reference genes a maximum one-to-one matching of the pairs covers
      (`consolidation.mibig_label.one_to_one_matching`, `scipy.sparse.csgraph.maximum_bipartite_matching`, as T479), over the entry's
      gene count: its proteins in the committed content manifest `resources/refhits/mibig_5.0rc1_fungi.tsv` (the set setup builds
      and refuses to differ from). `ref_genes_hit` is the any-hit count, `overcount` the points it gains over the one-to-one one. A
      synthetic 4-gene entry matched by 3 BGC genes, one hitting two reference genes, is 4 of 4 any-hit and 3 of 4 one-to-one.
    - **Eligibility**: T479's rule and numbers unchanged (item 9 of §13: at least 3 reference genes, a core gene of the BGC paired,
      the paired genes at least 0.20 of the genes of the BGC's core extent, one-to-one similarity at least 0.50, `borderline` exactly at it). The core
      genes are the BGC's genes the consolidated report marks `is_core` (the union of the BGC Mining tools' calls). **The
      query-coverage denominator** is the genes of the BGC's core extent (T443 part b), the same as T479's rule reads it for a KnownClusterBlast hit
      since T503 (board decision 61; item 9): the constant `mibig_entry_query_coverage_basis` is `core` and a test keeps it equal to
      `mibig_label_query_coverage_basis`; `envelope` (all the BGC's genes) is still accepted, the one-to-one similarity unchanged. A BGC whose
      report records no core extent, or an empty one, cannot be judged on it. **The RiPP adaptation is not applied**: it needs the entry's biosynthetic class, which neither
      the reference table nor the content manifest records, so `entry_class` is `null` and a RiPP entry whose precursor no gene paired is
      `core_gene_not_hit` (card T510; MIBiG 5.0rc1 has six fungal entries of class `ribosomal`: BGC0000627 ustiloxin B, BGC0001306
      asperipin 2a, BGC0001398 phomopsin, BGC0002746 dendrothelin A, BGC0002747 lentinulin A, BGC0003175 omphalotin; asperipin 2a is
      3 of 4 genes on Af293 BGC_053 and fails on this alone).
    - **Row**: `feature_id` `mibig:<entry>`, `db_name` `mibig`, `db_version` `5.0rc1 (pre-release)` (the release is written wherever the
      version is), `score` the one-to-one percent, hint **E4** like `mibig_hit`, `evidence_class` `sequence_similarity`, `tool`
      `funsuite`; the qualifiers hold the entry (accession, version, compounds, organism), the release and its status, the metrics, the
      eligibility (`label_eligible`, `label_reason`, `label_failed`, `known_cluster`), the matched pairs with DIAMOND's numbers, their
      method, and, since T437, the relation of the entry's organism to the genome (`taxon_relation`, `entry_taxid`) and `non_independent` (the entry
      is of the same strain or species: BGC0003307 is Af293's own gliotoxin; `null` when not assessed; the row counts either way, and the BGC's
      `mibig_analogue` carries both on its hit). Data dictionary §8.J1. Similarity, never an identification or a novelty claim.
    - **The floor on matched genes (T523, board decision 61, the user's answer of 2026-10-29 on T480, option B).** T480 wrote a row for
      every entry with a pair: on Af293 1,980 rows for 53 BGCs (400 entries), 1,588 of them one matched gene, and the report grew by
      6.4 MB for them (13.3 to 19.7 MB). A row is now kept only when the maximum one-to-one matching pairs at least
      `mibig_entry_min_matched_genes` (`TOOL_DEFAULTS["bgc_annotate"]`, **2**, a plain constant: no option, no config key) genes of
      the BGC with genes of the entry. The test is on the matching, not the hits: one gene that hits three reference genes is three
      hits and one matched gene. A row of one matched gene could never be eligible, because T479's rule needs a reference of at
      least `mibig_label_min_ref_genes` (3) genes with at least `mibig_label_min_similarity_one_to_one` (0.50) of them matched, which is 2 genes
      at the smallest size (`TestTheFloorOnMatchedGenes`: a row of one matched gene is `false` for every reference size from 1 to 60 and BGCs of 1, 2, 4 and 10
      genes, and for references of 3 to 20 genes at every matched count the floor removes no `true` or `borderline` row), so **no label and no chosen analogue depends on a row the floor drops**. The ranks count the rows kept. The entries it
      leaves out are counted, not written: the annotator's summary (`metadata.annotator_summaries.reference_homology.mibig_entry_similarity`)
      has `floor` with `rows_left_out`, `rows_before_floor`, `entries_left_out` (entries that are a row in no BGC),
      `bgcs_with_rows_left_out` and `rows_left_out_by_bgc`, and `entries_with_a_pair` (before the floor) beside
      `entries_with_a_row`; the rule record holds the floor. Nothing is searched again and the cache key is unchanged (the rows are
      derived on every run). **Measured** (Af293, both trees cloned from the T484 tree, BGC Annotate on the cached rows with no
      tool allowed to search, base `294ba217` against this branch): **392 rows** of the 1,980 are left (1,588 dropped, every one with
      one matched gene; the 392 are exactly the base's rows with two or more matched genes, row for row but for the rank; 22 `true`
      and 2 `borderline` stay, 0 of the dropped were eligible), 31 of the 52 BGCs that had a row keep one (the other 21 have none),
      and 216 of the 400 entries remain a row (184 are a row in no BGC); the report is **15.7 MB** against 20.6 MB and
      `evidence/reference_homology.bgc.tsv` 0.75 MB against 3.2 MB. The chosen `mibig_analogue` of all 53 BGCs is the same
      (`status`, `analogue`, `alternatives`, `sources`, `eligible` and **`known_cluster`** equal in 53 of 53; BGC_044 still reports
      BGC0003307 at 100 % of 12 genes), no gene summary differs, and the three exports are byte for byte the base's. **The dropped
      entries are counted, not forgotten** (the user's decision was to drop the rows and count them, not to change what a BGC's
      analogue says): `MibigAnalogue.judged_below_floor` (data dictionary §8.E1) holds, per source, the entries the source judged for
      the BGC and did not write, taken from the summary's `floor.rows_left_out_by_bgc` (`below_floor_by_bgc`, handed by the runner to
      `reconcile`), and they count as hits judged for `known_cluster`: the 18 BGCs that have no KnownClusterBlast hit and whose only
      MIBiG 5 entries were one-gene ones keep `weak_similarity` (a `null` would read "not assessed" although the search ran). On
      Af293 `judged` plus `judged_below_floor` equals the base's `judged` in every BGC and source (1,588 in all, in 52 BGCs).
      `judged_below_floor` is `null` in a summary written before T523 (not recorded).
    - **Size** (before the floor of T523). A row was written for every entry with a pair, as the card says: on Af293 1,980 rows for 53
      BGCs (400 entries), 1,588 of them one matched gene. They are in `evidence/reference_homology.bgc.tsv` (3.3 MB; 0.75 MB with the
      floor) and the report's `context_rows` (13.3 to 19.7 MB with them; 15.7 MB with the floor, on the tree of T523), not in the dataset
      the web loads, and the server gives one BGC's at a time (T350).
    - **Measured** (2026-10-29, *A. fumigatus* Af293, `GCF_000002655.1`; the T479 consolidation re-run with the T443 split on and off,
      BGC Annotate on the cached rows of a T491 run, no tool run). The gliotoxin BGC reports BGC0003307: BGC_044 of the unsplit
      consolidation pairs all 12 reference genes (12 of 37 genes of the BGC, identity 0.93 to 1.00), `similarity_one_to_one` 100,
      core gene paired, eligible (KnownClusterBlast gave it sesterfisherol, 2 genes, ineligible); BGC_044a of the split one is the
      same (12 of 31 genes). The 27 BGCs with a KnownClusterBlast hit: 11 are eligible (T479); 12 BGCs have an eligible MIBiG 5 entry
      (10 of them also the KnownClusterBlast one), two have only MIBiG 5 (BGC_002 fungisporin BGC0003248, 71 % of 21 genes, and BGC_044
      gliotoxin) and one only KnownClusterBlast (BGC_053 asperipin 2a, above); the analogue is KnownClusterBlast's in 11 BGCs and
      MIBiG 5's in 2, never different from the eligible KnownClusterBlast hit where one exists. The split consolidation (61 BGCs): 16
      BGCs with an eligible MIBiG 5 entry and 6 analogues from MIBiG 5 (BGC_002b fungisporin, 044a gliotoxin, 044b betaestacin,
      047a neosartoricin B, 047b fumionoceroid C, 050c pseurotin); in BGC_047a it is chosen over an eligible KnownClusterBlast hit
      (hancockinone A, 83 % of 6 genes) because it is 100 % of 5. On the `core` basis the unsplit tree has 16 BGCs with an eligible
      MIBiG 5 entry and six reached only from MIBiG 5 (nidulanin A in BGC_002, scytalone in BGC_010, gliotoxin, fumiquinazoline A in
      BGC_045, neosartoricin B in BGC_047, sartorypyrone A in BGC_052): three of the four references the envelope floor drops from
      KnownClusterBlast are reached from the MIBiG 5 side (T503 then made the KnownClusterBlast side read the core extent too, item 9: the four pass there as well).

14. **The level and the function that transfer (T468, board decision 61, the user's answer of 2026-10-29: "swiss-prot high similarity,
    restricted to fungi taxonomy, should give E1", and "Split: level vs function"; policies 1.23.0, `ROWS_VERSION` 4, vocabulary 1.14.0; the four levers T468 left were decided by T526, policies 1.25.0, vocabulary 1.16.0: see the last bullet).**
    T445 (item 10) made E1 depend on an experimentally evidenced *activity*; card T468 found the same reading wanting for MIBiG
    (632 of its 908 experimental references rest on a knock-out or another in vivo study) and the user decided that a hit at the E1
    thresholds to any reference with experimental evidence of its function gives E1 again, while what the protein is *said to do*
    transfers only from a shown activity.
    - **The level** (`experimental` of the row): a Swiss-Prot Fungi entry read per claim (item 10) with an experimentally evidenced claim
      of a category in `ref_hit_e1_claim_categories` (as T468 built it all six: `activity`, `activity_hedged`, `pathway_membership`,
      `phenotype`, `localisation`, `other`, from the `FUNCTION` sentences and the `CATALYTIC ACTIVITY`, `PATHWAY`, `DISRUPTION PHENOTYPE`
      and `SUBCELLULAR LOCATION` comments; **since T526 the first four**) or an EC number with experimental evidence of its own (`ec_experimental`, T490); a MIBiG gene
      function recorded with any evidence method; a MITE reaction with an evidence code other than inference; never FunBGCs. A
      reference whose function rests on similarity (`ECO:0000250`, `ECO:0000305`) never gives E1. On the pinned release 15,656 of the
      38,451 Swiss-Prot entries have it (T270: 12,724; T445: 4,363; the three differ because T270 read the entry's whole text and the
      sections above are claims T445 reads on their own).
    - **The function** (`experimental_activity` and `ec_transferable` of the row): a reaction class (P1), an EC number (P17's REF
      family) and a reference product name (P18, rung N3) transfer only from a shown activity. Swiss-Prot: an experimentally
      evidenced claim of a category in `ref_hit_activity_claim_categories` (`activity`; a `CATALYTIC ACTIVITY` line with `ECO:0000269`
      is one), whose EC numbers all transfer; T468 let an EC number with experimental evidence of its own (T490) transfer from an
      entry that claims no activity, **T526 does not** (`ref_hit_ec_own_evidence_transfers` false). MIBiG: a gene function whose methods include one of
      `ref_hit_activity_methods` (`Activity assay`, `Heterologous expression`); the reference records the union of the methods of
      a gene's functions, so a gene with an assay on one function and a knock-out on another counts as showing an activity. MITE:
      as before (every experimental reaction code shows a reaction). An E1 hit whose reference shows no activity carries
      `function_withheld`, the reason ("its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity"; "its MIBiG
      gene function is recorded with Knock-out, not with Activity assay or Heterologous expression"), reconciliation gives the gene
      the level E1, no `reaction_class`, `GeneAnnotation.function_withheld` and a sentence in its summary, and P18 names nothing from
      it; P17's REF family proposed none of that reference's ECs under T468 (`ec_ref_require_shown_activity` true; **false since T526**: it
      proposes every EC of the best hit again).
    - **Where the rules are and what a user re-runs.** The categories, the methods and the switch are
      `TOOL_DEFAULTS["bgc_annotate"]` (the principal investigator's to narrow), applied when the rows are read from the reference
      metadata the databases already hold (`experimental_claims`, `ec_experimental`, `experimental_basis`): **no database is rebuilt
      (builder version 4, `funsuite setup` is not run again) and no DIAMOND search is repeated**. The thresholds, the evidence
      rules, the rows version and the vocabulary version are the annotator's reading key (item 7), so the first `funsuite
      bgc-annotate` after the update re-reads each cached chunk's kept DIAMOND tables (seconds; on the Af293 tree 3 chunks, 1,065
      proteins, 42 s for the whole step); a cache whose tables were removed searches those proteins again. The yaml header of
      `function_sentence_patterns.yaml` still says that only an activity makes a reference `experimental`; it is left as it is
      because its sha256 is recorded in every installed manifest and a changed byte would force a rebuild (the next change of the
      patterns corrects it).
    - **What does not change.** The categories and the patterns (the PI's approval is still pending); the E1 thresholds; the class
      check of P1, which reads every EC number a reference states (it vetoes, it transfers nothing); P1's role votes (a MIBiG category
      gives its role vote from an E1 candidate, whatever its method); P450's housekeeping classes (a curated list of references,
      read with the level flag, as before T445); every role, class, flag and name.
    - **Measured** (2026-10-29, the whole Af293 tree of `GCF_000002655.1`, 1,066 genes; base main `294ba217` and branch both on a
      copy of the same tree, every other annotator from its cache; DIAMOND run again on the branch because the copy kept no raw
      tables, and a copy with the branch's tables put back re-read them, 42 s, the evidence table byte for byte the search's). Gene
      levels, base to branch: E1 31 to 77, E2 15 to 9, E3 983 to 943, E5 37 (46 genes enter E1, 40 from E3 and 6 from E2; none
      leaves). **No role, class, flag or predicted product changes.** 47 genes carry `function_withheld` (44 of the 46 that enter, and
      3 that stay: the MIBiG knock-out references of the *hasA/hasC/hasH* genes). Of the 46, 37 rest on a claim of membership of a pathway
      or cluster (alone or with a phenotype, a localisation or other statements), 5 on a phenotype without it and 4 on a localisation
      alone (`AFUA_1G13210`, `AFUA_4G11240`, `AFUA_5G14610`, `AFUA_6G03580`: the lever for them is `ref_hit_e1_claim_categories`); by
      role 19 transport, 12 regulation, 8 tailoring, 3 unknown_conserved, 2 scaffold_biosynthesis, 2
      other_enzymatic. `reaction_class`: 25 to 27 genes, two gained (`AFUA_3G03440` `EC 7.-.-.-` and `AFUA_5G00120` `EC 1.-.-.-`,
      both from an EC number whose description tag has `ECO:0000269` on an entry with a pathway claim only). ECs: 19 genes lose an
      accepted EC because the REF family no longer proposes the EC of a reference that shows no activity (with
      `ec_ref_require_shown_activity` false the ECs are exactly the base's); none gains one. P1 conflicts 3 to 6 (three
      class-inconsistent E1 candidates, all counted as E3).
    - **The four levers, decided (T526, the user, 2026-10-29; policies 1.25.0, vocabulary 1.16.0; no rebuild, no new search: the cached
      chunks were re-read from their kept DIAMOND tables).** (1) *Drop `localisation` and `other` from the level*
      (`ref_hit_e1_claim_categories` is `activity`, `activity_hedged`, `pathway_membership`, `phenotype`): 30 reference rows of 27 genes
      leave E1 (26 on a localisation alone, 1 on a localisation and `other`, 3 on `other` alone), four genes leave the level E1
      (`AFUA_1G13210`, `AFUA_4G11240`, `AFUA_6G03580` to E3, `AFUA_5G14610` to E2: its S10 family and competent site) and the three genes
      the card named for `other` (`AFUA_2G17960`, `AFUA_3G01400`, `AFUA_5G04080`) were E3 before and stay E3 (their E1 row goes). (2) *Any experimental
      entry*: `ec_ref_require_shown_activity` is **false** (against the recommendation): the REF family proposes every EC of the best
      Swiss-Prot Fungi hit, as T474 built it, and the 19 ECs T468 withheld are accepted again (the genes are listed in the card; the
      ECs, and the `ec` of all 1,066 genes, equal the pre-T468 ones). Of the 19, nine rest on a best hit that has experimental evidence of some kind (none of an activity)
      and ten on a best hit with none at all (a function transferred by similarity): the rule that the REF family needs experimental
      evidence of any kind is not built (card T533). (3) *Only `CATALYTIC ACTIVITY`*: `ref_hit_ec_own_evidence_transfers` is false, an EC
      tagged `ECO:0000269` on the description line alone transfers no reaction class: `AFUA_3G03440` (`EC 7.-.-.-`) and `AFUA_5G00120`
      (`EC 1.-.-.-`) have none again: 25 genes with a `reaction_class`, the same genes and classes as before T468 (1,066 of 1,066
      equal); their reason says "an EC number of its name". The level an EC tag gives is unchanged (one Af293 E1 reference row,
      `P9WET1`, rests on it, and its gene is E3 for another reason). (4) *MIBiG's union of methods*: left as it is, nothing built.
      Gene levels, T468 to T526: E1 77 to 73, E2 9 to 10, E3 943 to 946 (before T468: E1 31, E2 15, E3 983); no role, class, flag,
      conflict or predicted product changes; 45 genes carry `function_withheld` (47 under T468).

15. **The taxon relation of every reference hit, and E-levels with and without the same-species donors (T437, board decisions 56 and 57, development
    plan 2026-10-27 §7 "Q4", audit C03).** On Af293 most E1 genes cite a reference of the genome's own species (51 of the 72 E1 genes of the audit's run cite an
    *Aspergillus fumigatus* reference, 41 of them Af293 itself, and 43 would not be E1 without it): a hit to a protein of the same strain or species is not
    independent evidence. **Decision 56: such hits count by default, flagged `non_independent`, and the report shows both numbers.** Every `ref_hit`
    row now says how the organism of its reference is related to the genome (`bgc_annotate/` `taxon_relation.py`, `funsuite-heuristic:taxon-relation`,
    data dictionary §8.J3):

    | Code | Name | Rule |
    | --- | --- | --- |
    | `R0` | `own_record` | the same strain-level taxid, identity >= `taxon_own_record_min_identity` (0.98) and both coverages >= `taxon_own_record_min_coverage` (0.95) |
    | `R1` | `same_strain` | the same taxid, below the species (a paralogue of the genome's own protein is possible: AFUA_1G10370 at 0.546) |
    | `R2` | `same_species` | the same species (two records at the species rank with the same taxid are `R2`: the strain is not known) |
    | `R3` | `same_genus` | the same genus |
    | `R4` | `same_family_order` | the same family, or the same order |
    | `R5` | `other` | anything else |

    R0, R1 and R2 are `non_independent` (`TOOL_DEFAULTS["bgc_annotate"]["reference_non_independent_relations"]`). **Where the taxa come from, never guessed:**
    lineages are the pinned NCBI taxdump's (T458, `funsuite setup --tools taxdump`; a run reads only the installed index, and the pre-flight now verifies
    it: `required_tools` of `reference_homology` is `refhits`, `enzyme`, `taxdump`). The reference's taxid is the one its source records (Swiss-Prot's
    `OX NCBI_TaxID`, MIBiG's `taxonomy.ncbiTaxId`: `ref_taxid_source` `reference_record`); MITE and FunBGCs record an organism name only, which is resolved against
    `names.dmp` (the scientific name or a synonym; a name with a strain label is cut back to its species or genus and is then never a strain) and the
    reviewed `resources/refhits/taxon_synonyms.tsv` (a reason and a source for every row, `curation_status: proposed`: a name the taxdump does not
    resolve, and species taxids that are one species after a revision, the *P. chrysogenum* / *P. rubens* pair of Houbraken et al. 2011 among them). A name that
    resolves to nothing or to several taxa leaves the relation `not_assessed`. The genome's own taxon is the consolidated report's `tax_id`, else its
    `organism` with its `strain` (the sample sheet, the GenBank `/db_xref="taxon:..."` or `--tax-id`); a genome that records neither gives every row
    `not_assessed` and the summary and the CLI say so. No same-assembly or BioSample test: the references record none.

    **A reading change, not a rebuild.** The relation is made when the rows are read from DIAMOND's kept tables (`ROWS_VERSION` 5); the genome's taxon, the
    taxonomy's archive, the synonym table's sha256 and the relation rules are in the annotator's reading key (`reading_parameters()["taxon_relation"]`), so the first
    run after the update re-reads each cached chunk's tables (seconds), `funsuite setup --tools refhits` is not run again and no DIAMOND search is repeated; a
    run on another genome taxon re-reads again. **What reads it.** P17's REF family and P18's rung N3 read `taxon_relation` where they read `not_assessed` before
    (decision 56's EC depth table and four-digit identity floors: a hit to the genome's own record proposes four EC fields at 0.98, a hit of another family
    three only from 0.60, and R4 and R5 transfer no name); a FunSuite-named CDS cites a non-independent donor with INSDC's own qualifier, `similar to AA
    sequence (same species):UniProtKB:...`; the BGC-level MIBiG 5.0rc1 rows (item 13) record the relation of the entry's organism, and the analogue's hit carries it.

    **Both numbers.** Reconciliation reads each gene's rows a second time without the `non_independent` hits and records the level that gives
    (`GeneAnnotation.level_independent`, `BgcAnnotationSummary.level_counts_independent`, `metadata.reconciliation.donor_independence`: the genes' levels with
    every hit and without the same-strain and same-species ones, the genes whose level is lower without them, and "E1: 77 (33 without them)"). It is `null`
    ("not assessed", never read as equal to `level`) for a gene with a hit that can inform a level whose relation is not assessed, for a run without a reference search
    and for a report written before T437; the run's summary says why none could be assessed. The first number is unchanged: **no level, role, class or flag moves**. The
    annotator's summary counts the E1 candidates the same way (`taxon_relation.e1_candidate_genes_with_independent_donor` and `..._only_non_independent_donors`).
    The standalone `funsuite refhits` on a FASTA has no genome and writes no relation.

    **Measured** (2026-10-29, the whole Af293 tree of `GCF_000002655.1`, 1,066 genes, genome taxid 330879 from its report; base main `6d5bba36` and branch on copies of
    the same tree, every other annotator from its cache and DIAMOND not run: the three cached chunks were re-read from their kept tables, 71 s for the whole step).
    Rows by relation (gene rows): R0 357, R1 590, R2 261, R3 6,279, R4 3,316, R5 12,310, not assessed 10 (the MITE organism "Not found"). How the 23,123
    rows' references were resolved: by their source's own taxid 15,283 (Swiss-Prot 9,314, MIBiG 5,969), by a scientific name or a synonym of the taxdump 3,763 (MITE and FunBGCs),
    by a name cut to its species or genus 4,010, by the reviewed synonym table 57, unresolved 10. **E1 genes: 77 with every hit; of the 76 assessed, 33 stay E1 without hits to same-strain or same-species references (13 become E2, 30 E3); 44
    genes have a lower level without them** (1 E1 gene is not assessed). By level, assessed genes with and without: E1 76 and 33, E2 9 and 22, E3 943 and 972, E5 37 and 38.
    Of the 272 E1 candidates (rows at the E1 thresholds), 154 have a donor of another species and 118 only same-strain or same-species donors. With the relation on the
    rows: **13 genes gain a four-field EC** (their reference is the genome's own record at identity >= 0.98 or the same species at >= 0.70: AFUA_4G14770
    5.4.99.32, protostadienol synthase, among them) and **9 predicted names become the ENZYME name of that EC** (rung N1: three *terpene cyclase* names, e.g.
    AFUA_4G14770 "protostadienol synthase", and three *dimethylallyl tryptophan synthase family prenyltransferase* names, e.g. AFUA_3G12930 "7-dimethylallyltryptophan
    synthase"); 29 genes cite a same-species donor in their `/inference`; no other gene changes (levels, roles,
    classes, flags, conflicts byte for byte). The 392 BGC-level MIBiG 5.0rc1 rows: 23 non-independent (BGC0003307, Af293's gliotoxin cluster, is R0 on BGC_044; BGC0003354
    of *A. fumigatus* A1163 is R2), 369 of another species; the analogues are unchanged.

    **Not done** (card T535): the per-hit `self_match` / `conspecific_match` of KnownClusterBlast's MIBiG 4.0 hits (T444), `--exclude-reference-taxon <taxid>` for
    benchmarks, `fs_level_independent` in the GFF3 and GenBank exports, and the web's dashboard counts of both numbers (the gene table and the evidence drawer show
    the lower level in words).

16. **BGC-level similarity to the entries of FunBGCs, from the same rows and the curated FunBGCs table (T598, the curated retrieval pack of 2026-10-30, board decision 68;
    `bgc_annotate/funbgcs_entry_similarity.py`; vocabulary 1.20.0).** FunBGCs reached a BGC only through FunBGCeX's "Similar BGC" (`funbgcs_similar_bgc`, §13 item 9), which
    `context_ingest` ingests and does not judge and Chemical Classification never reads. FunBGCeX 1.0.1 computes it as the mean identity of the reference genes it hit (identity of at
    least 45 %, alignment of at least 50 % of the reference's length) times the share of the reference's genes hit: **one call per FunBGCeX cluster**, a number that mixes identity and
    completeness (a value of 50 has no single reading), with one best homologue per gene (a paralogue-prone gene loses its second target), and **a cluster that holds two parts of a split BGC
    (T443 part c) gives both the same entry** (T473's `funbgcs_similar_bgc_from`). On the run of NC_007199.1 of 2026-10-29 BGC_007b, the six-gene terpene part split from the gliotoxin
    locus, carries FBGC00058 (gliotoxin) from the cluster that spans both parts, and BGC_005 passes FBGC00814 (asperpentyn, score 5.1) on unjudged. `reference_homology` already searches
    every BGC protein against the proteins of FunBGCs (item 5; at most 25 targets per query, both coverages of 50 % or more), so grouping its `ref_hit` rows of the `funbgcs` database
    by entry and matching them one to one over each BGC's own genes gives a similarity with **no new search**, by the method of item 13 (the pure functions are written once:
    `mibig_entry_similarity.judge_entry`, `consolidation.mibig_label`):
    - **Pairs**: a `ref_hit` of the `funbgcs` database on a gene of the BGC at identity of at least `funbgcs_entry_min_identity` (0.30, provisional, `TOOL_DEFAULTS["bgc_annotate"]`) and
      query coverage of at least `funbgcs_entry_min_query_coverage` (0.25). The reference is a `PROT######` id of FunBGCs' `proteins.csv`; the entry and each gene's place in it come from the
      **curated FunBGCs table of `funsuite setup --tools curated_bgc`** (T596, `curated_bgc.load_funbgcs_clusters`: genes, curated names, NCBI protein ids, and positions and strand from the
      entry's own GenBank record for the 800 entries that have one, else the order alone, `position_basis`). A hit to an `FPROT` entry (one protein, no cluster) makes no pair and is
      counted; **a `PROT` id the table does not know, or knows in another entry, fails the annotator naming `funsuite setup --tools curated_bgc`** (the tables and the databases are not the
      ones one setup built), never a dropped pair. A pair outside a protein's 25 best FunBGCs hits is not seen: the summary records `search_limits` and `proteins_at_the_target_cap`.
    - **Similarity** (`funsuite-heuristic:funbgcs-entry-coverage`): `similarity_one_to_one` is the whole percent of the entry's genes a maximum one-to-one matching covers, over **the entry's
      gene count in the curated table** (every gene of the entry, the two whose sequence holds an internal stop included: `ref_genes_not_searchable`); the row lists the entry's genes
      that no pair reaches (`ref_genes_unmatched`, with positions), so where one FunBGCs entry holds two pathways (FBGC00287: fumagillin and pseurotin, 21 genes) the row of a part that carries
      one of them lists the other's genes (T600 decides what that says; this card makes no claim). **Per BGC or part**: only the genes of the part count, each part is judged alone.
    - **Floor and eligibility**: an entry is a row only when the matching pairs at least `funbgcs_entry_min_matched_genes` (2) genes of the BGC (the entries left out are counted in
      `floor`, as item 13 does, and in `MibigAnalogue.judged_below_floor`); eligibility is T479's rule with its `mibig_label_*` numbers, the query-coverage floor read over the genes of the BGC's
      core extent (`funbgcs_entry_query_coverage_basis`, `core`, T503). FunBGCs records no class: the RiPP adaptation is not applied (`entry_class` `null`).
    - **Pairs and collinearity (T599)**: each row's `pairs` are the matched pairs in the synteny pair schema both curated databases share (`funsuite-curated-synteny-pair/1`, data dictionary §5.B;
    - **The MIBiG entry rows in the same schema (T615)**: a `mibig_entry_similarity` row's `pairs` are written in that one schema too (`pairs_schema`, percent identity and coverages, `target_id` the whole reference id, `target_order` the protein's place in the entry as the curated MIBiG table lists it, `position_basis` `mibig_protein_order`, or, **since T625**, `kcb_data` with `target_start` / `target_end` / `target_strand` when the curated table holds the entry's positions) with a `collinearity` made by the same function (`mibig_entry_similarity.match_collinearity`, shared with the FunBGCs rows). **MIBiG's JSON holds no gene position** (its gene annotations carry a protein id, a symbol, a product and functions; only `genes_to_add` has locations, and no protein of the refhits database is one), so T615's pairs had an order and no place. **Since T625 the positions are a pinned column of the curated MIBiG table** (`protein_positions`, built at `funsuite setup --tools curated_bgc` from the KnownClusterBlast 5.0 build of `kcb_mibig5`, which that step now requires; the genes are tied to the `refhits` proteins by sequence within the entry: 451 of 451 entries tie completely, and the `refhits` order differs from the cluster order in 102 of them, so `target_order` is the place by start whenever positions exist): the pairs carry `target_start` / `target_end` / `target_strand` (the reference cluster's own frame) with `position_basis` `kcb_data` and the web draws the ladder to scale through `utils/syntenyPairs.ts`; a table without positions, or an entry the build could not tie, keeps the gene order and a ladder. The KnownClusterBlast rows `antismash_harvest` writes carry their `collinearity` as well (`HARVEST_VERSION` 6: `annotate_hit(query_genes=...)` with the BGC's genes and strands in the BGC's order). A row written by T480 (pairs `locus_tag` / `reference`, a fraction identity, no schema) loads unchanged; the web says its pairs are in a shape it does not read.
      T598 recorded a draft, `0-t598-draft`): the BGC's gene (`source_locus`, `query_index`, `query_start`/`end`/`strand`) and the entry's gene (`target_locus`, its NCBI protein id else its `PROT` id;
      `target_id`, `target_name` the curated protein name, `target_gene` the symbol, `target_order` its place in the entry) with its place in the entry's own GenBank record (`target_start`/`end`/`strand`,
      `position_basis` `genbank`; **no position and `proteins_csv_order` for the 72 entries FBGC00801 onward, which have no record: gene order only**) and DIAMOND's identity and coverages as percents,
      in the order of the BGC's genes. `collinearity` (`funsuite-heuristic:curated-collinearity`, §5.C, `consolidation/curated_synteny.py`) says how well those pairs keep that order: |Kendall tau|
      (tau-b, over the pairs that have a place on both sides, null below 3), the inversions, the collinear blocks (maximal runs that keep one direction in the entry and one relative orientation)
      and the BGC's genes inside the matched span with no pair. The same record is written by the consolidation on each judged KnownClusterBlast hit (`MibigHit.collinearity`), whose stored
      `synteny_genes` read as pairs of the schema with `position_basis` `kcb_data` and are never rewritten. The web's Synteny tab draws both references with the same geometry.
    - **FunBGCeX's call is recorded, not recomputed**: each row carries `funbgcex_similar_bgc` (the BGC's own call as the consolidated report records it, with the FunBGCeX cluster a part of
      a split BGC shared it from) and `funbgcex_call_is_this_entry`; the summary's `funbgcex_comparison` lists, per BGC, FunBGCeX's call, the best row, whether they are one entry and, when
      FunBGCeX's entry has no row, why (below the floor, or no pair reaches it). Step 1's output is unchanged.
    - **Rows and wiring**: `funbgcs_entry_similarity` BGC rows (E4, `sequence_similarity`, `db_name` `funbgcs`, `db_version` FunBGCs' pinned snapshot `2026-10-02+654b43f`), derived again on every run
      with the MIBiG rows (`Annotator.derives_bgc_rows`, never cached: a new number or a new curated table costs no search and no re-read; benchmark mode makes none). `reference_homology`
      **requires `curated_bgc`** (`required_tools_for_step`): `funsuite bgc-annotate`, a web job and the Snakemake gate stop at the pre-flight naming `funsuite setup --tools curated_bgc`
      when the tables are missing, and the annotator itself fails the same way (no run without the FunBGCs rows, no silent fallback). The runner's scope carries each BGC's gene
      coordinates and FunBGCeX's call (`BgcInput.gene_coordinates`, `funbgcex_similar_bgc`; not in the cache fingerprint). The BGC's analogue (§23 item 14) takes these rows as its third
      source (`funbgcs_entry`); the field keeps the name `mibig_analogue`. Data dictionary §8.J1a.
    - **Measured** (2026-10-30, *A. fumigatus* Af293 chromosome 6, `NC_007199.1`, the run of 2026-10-29 re-derived on this branch from the cached rows with no tool allowed to search; the curated
      tables of T597's scratch build, builder version 2): 73 rows for 5 of the 10 BGCs (72 entries; 363 more entries left out below two matched genes; 22 hits to `FPROT` entries; 35 of the 177
      proteins have as many FunBGCs hits as the search keeps per query). **BGC_007b's best row is FBGC00426** (sesterfisheric acid, 2 of 2 genes, mean identity 0.81, not eligible: a reference
      of fewer than 3 genes), not FBGC00058: no pair of its six terpene genes reaches the gliotoxin entry; **BGC_005 has no FunBGCs row** (FBGC00814 is matched by one gene, under the floor);
      **FBGC00189 (fumisoquin, 7 of 7, BGC_003), FBGC00058 (gliotoxin, 12 of 12, BGC_007a), FBGC00343 (fumiquinazoline, 5 of 5, BGC_008) and FBGC00001 (pyripyropene A, 9 of 9, BGC_009)** are the best row of
      their BGC, eligible, collinear on the entry's positions (|tau| = 1), the entry FunBGCeX called. Of the 6 BGCs with a FunBGCeX call the best row is its entry for 4 and another entry for 1 (BGC_007b);
      BGC_005's call has no row. The analogue changes for one BGC: **BGC_003** was `none_eligible` (KnownClusterBlast's imizoquin, 20 %, ineligible, and no MIBiG 5 entry) and is now a curated match named by
      FBGC00189; the others keep their analogue (KnownClusterBlast before the FunBGCs entry on a tie) and gain the FunBGCs entries among their alternatives. The BGC rows table grows from 0.14 to 0.53 MB
      (the pairs carry positions). **The Af293 whole genome with the T443c split (FBGC00287 on the two parts of the fumagillin and pseurotin locus, acceptance 2) was not verified**: no current whole-genome tree with the split and kept rows is on this host (the newest, T538's, is unsplit, 53 BGCs, written before the core extent, and its cache is not served by the current reading). Applying the pure function to that tree's kept DIAMOND tables (no search; the labels are not assessable there, the report records no core extent) gives BGC_044 FBGC00058 12 of 12 genes and BGC_050, which holds the fumitremorgin, fumagillin and pseurotin genes in one BGC, FBGC00043 (fumitremorgin A) 8 of 8 and **FBGC00287 (fumagillin/pseurotin) 20 of its 21 genes**: on the two T443c parts each part's row can only carry its own pathway's genes and lists the other's among `ref_genes_unmatched` (`TestTheGenesTheEntryHasThatNoPairReaches` runs that shape on a synthetic entry).

## 18. The eggNOG-mapper annotator (`eggnog_mapper`, T271)

The annotator `eggnog_mapper` (`src/funsuite_bgc_np/bgc_annotate/eggnog.py`) is a default one (decision 38): it transfers
orthologous groups, KEGG orthologs and pathways, COG categories, GO terms and EC numbers to every protein of the
consolidated BGCs (§1; decision 41's scope) with eggNOG-mapper and the eggNOG database. Decision 33 asks for the latest
of both, pinned with checksums when the card runs. It writes evidence, never a role or a level (§3.3); P4 (T279) reads
its `kegg_ko` rows. **Since T594 (the user's decision of 2026-10-30: "Fungi DB + default sens"; "opt-in sensitive mode. DB must
be only Fungi") its DIAMOND search is of a Fungi-only database that setup derives from the installed eggNOG 7 database, at DIAMOND's
default sensitivity; `--eggnog-sensitive` is the opt-in for the sensitive one, on the same database, and no path searches the whole
database (items 3, 4 and 10). The rows are the reported rows, not a preview, and they say which search made them.** Its cost,
stated wherever the rows are shown: function that eggNOG would transfer from a non-fungal ortholog is not found (measured: 1 of 22
proteins of SSB000029.1, whose best seed in the whole database is a bacterium, lost 9 KEGG orthologs and 24 GO terms; the 1,065 BGC proteins
of Af293 lost none), and an E-value is that of the smaller database, so it is lower.

1. **The release** (read on 2026-10-20 from the GitHub API, the tag's sources and the data server). The newest tag of
   `eggnogdb/eggnog-mapper` is `v3.0.0-beta6` (2026-08-13, commit `b3757a6`, the head of `main`; the GitHub release is
   not marked a pre-release, its notes call it a beta "For testing"); the newest 2.x tag is `v2.1.15` (eggNOG 5). Its
   `eggnogmapper/version.py` says `__VERSION__ = '3.0.0-beta6'`, `__DB_VERSION__ = '7.0.0'`: it reads only the eggNOG 7
   data of data release `emapper-3.0` (every 3.0.x reuses them) on `https://data.cgmlab.org/eggnog-mapper/emapper-3.0/data/`.
   Neither PyPI (2.1.13) nor bioconda (2.1.15) carries v3. Upstream's README still says v3 "has not been officially
   released"; the user chose the latest version, accepting it (decision 33). **The 404 the card names** (issue #604,
   2026-05-25) came from an earlier beta's downloader, which fetched `https://downloads.eggnogdb.org/emapper/emapperdb-7.0.0/`
   and stopped on a missing `manifest.json`; beta6's downloader fetches the data server above, which answers every file
   (its `manifest.json` still answers 404, which beta6's downloader handles: it warns that the downloads "will NOT be
   checksum-verified" and goes on). Measured below: the download succeeded.
2. **The environment** (`workflow/envs/eggnog.yaml`, conda env `funsuite-eggnog`, `FUNSUITE_EGGNOG_ENV`, a helper env
   without the funsuite package): Python 3.12.15 and DIAMOND 2.1.24, the interpreter and the DIAMOND of upstream's own
   Apptainer image for the tag (`apptainer/eggnog-mapper.def`). **DIAMOND 2.1.24 is a justified exception to the newest-release rule**
   (decisions 33 and 37; T487, annotation pack of 2026-10-28, comparison row A16): the newest DIAMOND is 2.2.8 (2026-09-20, read on
   2026-10-29 from the GitHub API); the other annotators run `funsuite-mibig-blast`'s DIAMOND (2.2.8 on this host, §17) or, for `run_dbcan`, the
   newest release with an osx-64 build (2.2.6, §19). The reason is upstream's own pin, read on 2026-10-29 from the tag's sources
   (`https://github.com/eggnogdb/eggnog-mapper/blob/v3.0.0-beta6/apptainer/eggnog-mapper.def`, git blob `9181ad0`, the raw file's sha256
   `dc8da6e8d55d...`): the `%arguments` block (line 8) sets `DIAMOND_VERSION=2.1.24` and the image downloads DIAMOND's release `v2.1.24` from
   DIAMOND's own repository. The tag's README and `setup.cfg` state no DIAMOND version and its `eggnogmapper/common.py`
   (`get_diamond_version`) only prints the one it finds, so the image is the only statement of the release upstream built the tag with. What is
   **not** known is whether a later DIAMOND would change eggNOG-mapper's output: the 40-minute search of the 23 GB eggNOG database was not
   repeated with one (for `run_dbcan`, DIAMOND 2.2.8 wrote the same bytes as the pinned 2.2.6 on 177 proteins, §19), so the exception rests on
   upstream's pin and on nothing measured. The pre-flight keeps the pin exact (it fails on any other DIAMOND in the env) and every summary of
   the annotator carries the exception (`eggnog_mapper.diamond_pin`: `exception_to`, `diamond_version`, `newest_diamond_when_recorded`,
   `reason`, `source`, `source_detail`, `source_sha256`, `read_on`, `not_measured`; `eggnog.DIAMOND_PIN_EXCEPTION`). Revisiting it is a card: pin
   a later DIAMOND, repeat the search on Af293 and compare the four output files. The env also holds biopython, psutil and xlsxwriter (`setup.cfg`'s
   `install_requires`), setuptools and wheel; `eggnog.post-deploy.sh` installs the tag's source archive
   (`archive/refs/tags/v3.0.0-beta6.tar.gz`, sha256 `dd01913f...`) with `pip install --no-deps --no-build-isolation
   --require-hashes`, then `pip check`. Cython is left out on purpose: upstream's `setup.py` then builds no extension and
   its codec uses the pure-Python implementation it documents as byte-identical (`eggnogmapper/annotator/codec.py`), so
   no C compiler is needed. MMseqs2, HMMER and Prodigal are not installed (DIAMOND mode on proteins only). One upstream
   packaging bug is worked around without touching its code: the pip-installed `download_eggnog_data.py` sets its default
   data directory, `data/` beside the installed package, before it reads `--data_dir`, and stops when that directory does
   not exist (`TypeError: not a valid directory ".../site-packages/data"`, measured; in the source checkout upstream's
   README uses, `data/` exists); the post-deploy script creates the empty directory. Native on osx-arm64.
3. **The data** (setup tool `eggnog`, `eggnog.bootstrap_eggnog`, `FUNSUITE_EGGNOG_DIR`, default `third_party/eggnog`):
   upstream's own `download_eggnog_data.py -y --data_dir <root>`, run in the helper env, fetches its default set; every
   file is then checked against the size and sha256 pinned in `eggnog.DATA_FILES` (the server's `Content-Length` and the
   sha256 of the files downloaded on 2026-10-20; the server publishes no checksum); a file that does not match is deleted
   and setup fails, a file left short by an interrupted download is deleted before the downloader runs (it skips any file
   that exists). Setup then downloads NCBI's two COG 2024 tables into `ncbi_cog/` (5.), each checked against NCBI's own md5
   (`checksums.md5` of the directory) and a pinned sha256, writes `funsuite_eggnog_manifest.json` once those files are checked, and
   **derives the Fungi-only database** (T594, below), adding its record to the manifest:

   | File | Bytes | sha256 (first 12) | What |
   |---|---|---|---|
   | `eggnog.db` | 22,862,725,120 | `a7e9a76c0239` | the annotation database (SQLite; its `version` table says `7.0.0`) |
   | `eggnog.db.taxids.bin` | 237,556,580 | `5ffff76e71cd` | prebuilt taxid cache |
   | `eggnog.db.fieldpresence.bin` | 118,621,114 | `b3e885c1b51b` | prebuilt field-presence mask |
   | `go-basic.obo` | 32,126,692 | `a77e356737da` | the Gene Ontology, `data-version: releases/2026-03-25` |
   | `eggnog.taxa.db` | 3,989,504 | `bbbcfe175f13` | eggNOG's NCBI taxonomy (ete `taxa.sqlite`) |
   | `eggnog.taxa.db.traverse.pkl` | 86,222 | `25f06909caf7` | its traversal cache |
   | `eggnog_proteins.dmnd` | 23,174,399,623 | `2e3c3f855b94` | the DIAMOND database: 59,310,557 proteins, 21,584,125,582 letters (`diamond dbinfo`) |
   | `ncbi_cog/cog-24.def.tab` | 409,510 | `f4f0007b356e` | NCBI COG 2024 definitions (md5 `1df3d05b...`, NCBI's) |
   | `ncbi_cog/cog-24.fun.tab` | 1,284 | `26416055f827` | NCBI COG 2024 categories (md5 `47e95258...`, NCBI's) |
   | `eggnog_proteins.fungi.dmnd` | 3,340,030,774 | the host's (`d0626d322761` on macOS arm64; T664) | **derived at setup (T594): the only protein database searched**: the 7,004,677 proteins of the Fungi, 3,152,019,864 letters |

   **The Fungi-only database** (`funsuite_bgc_np/eggnog_fungi.py`, built by `funsuite setup --tools eggnog` itself, `method`
   `funsuite-heuristic:eggnog-fungi-subset`: a FunSuite derivation of eggNOG's data, never an upstream output). Upstream has no tool for it on
   eggNOG 7: eggNOG-mapper 3.0.0-beta6's `create_dbs.py` is the v2 script (it downloads eggNOG **5**'s `e5.proteomes.faa`, 9 GB, and
   `e5.taxid_info.tsv`, whose protein ids are not the integer ids of eggNOG 7's `eggnog_proteins.dmnd` and `eggnog.db`) and the eggNOG 7 data
   release ships no proteome FASTA or taxid table. The derivation reads only the installed, pinned files and downloads nothing: (1) the Fungi
   are the 1,748 taxa of `eggnog.taxa.db`'s `species` table (eggNOG's own copy of the NCBI taxonomy) whose lineage (`track`, split at the commas,
   never matched by prefix) holds taxid 4751 (`TOOL_DEFAULTS["eggnog_mapper"]["database_taxid"]`), and their proteins are the 7,004,677 ids that
   `eggnog.db`'s `protein_names` table gives such a taxid (11.8 % of the database's 59,389,145; a one-byte-per-id flag array, read in 4 s);
   (2) `diamond getseq` of `eggnog_proteins.dmnd` (the helper env's DIAMOND, one pass over the 23 GB, about 1.5 minutes) prints every protein
   titled by its integer id, and the Fungi are kept in the order DIAMOND prints them, hashed (sha256 `393b974f160d...`) and counted as they are written,
   so the titles stay eggNOG 7's ids and `emapper.py --dmnd_db` annotates exactly as before (its annotation phase reads `eggnog.db`, unchanged);
   (3) `diamond makedb` (1 minute) makes `eggnog_proteins.fungi.dmnd`, 3.3 GB against 23.2 GB, the same bytes with 3 and with 10 threads; the 3.3 GB
   FASTA is deleted (about 7 GB are needed in the data directory's file system while it builds, and 3.3 GB stay). Every number is pinned (`FUNGI_TAXA`, `FUNGI_PROTEINS`, `FUNGI_LETTERS`, `FUNGI_FASTA_SHA256`, `DMND_SIZE`,
   `BUILDER_VERSION`): a difference (other data, another DIAMOND) installs nothing and fails the setup naming it. The built database is checked by
   what `diamond dbinfo` reads in it (its sequences and letters) and by its size, never by its bytes: the linux-64 build of DIAMOND 2.1.24 wrote another
   file of the same size from the same FASTA (T664, 2026-11-02), so `DMND_SHA256` is macOS arm64's, a record. The manifest's `fungi_database`
   block records the pins, the sha256 of the file this host built (`sha256_basis` says so), what `diamond dbinfo` read (`dbinfo`), DIAMOND's version and the size and sha256 of the three files it was derived from. **Why part of
   `--tools eggnog` and not a tool of its own:** it is the only protein database the annotator searches, so it is one more file of the same
   installation: one name for every caller (the annotator's `required_tools`, `funsuite eggnog`, the web job's availability and the Snakemake gate
   all verify `eggnog`) and no state in which the data are ready and the annotator cannot run. An installation made before T594 is completed with
   this one step (about 3 minutes, no download, the 46 GB neither fetched nor checked again), and its pre-flight until then fails naming that
   command. The scratch build of T594's card (116 s and 63 s at load 20) and a build by the setup tool on this host (149 s with 3 threads at load 10)
   wrote the same FASTA and the same database.

   The release the annotation database states (`SELECT * FROM version`, the query of upstream's `get_db_version`, read
   without writing, `immutable`) is `7.0.0`; it is the rows' `db_version`. The pre-flight (`eggnog`, the
   annotator's `required_tools`) checks the env (`python`, `emapper.py`, `download_eggnog_data.py`, `diamond`, the packages,
   eggnog-mapper `3.0.0b6`, DIAMOND `2.1.24`) and that the manifest records these pins with every file at its pinned size, the Fungi-only database
   among them (a missing one fails naming `funsuite setup --tools eggnog`); the sha256 are checked by setup only (46 GB, and 3.3 GB).
4. **The run** (`eggnog.run_emapper`): `emapper.py -i <query>.faa -m diamond --itype proteins --tax_scope auto
   --target_orthologs all --donor_pool closest --evalue 0.001 --annot_evalue 0.001 --dmnd_sensmode default
   --dmnd_iterate yes --dmnd_algo auto --dmnd_block_size 2 --dmnd_index_chunks 1 --report_dropped --data_dir <root>
   --dmnd_db <root>/eggnog_proteins.fungi.dmnd --output_dir <chunk> --temp_dir <tmp> -o emapper --cpu <CPUs> --override`, every flag of the pinned `emapper.py`
   argument parser (`TOOL_DEFAULTS["eggnog_mapper"]`, a `FIXED_SECTIONS` constant: upstream's defaults written out but **`--dmnd_sensmode default`
   and the Fungi-only database named by `--dmnd_db` since T594**, so emapper never falls back to the whole `eggnog_proteins.dmnd`; and
   a fixed DIAMOND block size and number of index chunks, which upstream would otherwise pick from the host's memory
   (4 and 2 from 32 GB), so a run does not depend on the host; **since T593 the block size is DIAMOND's own 2 and the index
   chunks are 1, not DIAMOND's 4: item 10**). **The opt-in sensitive search** (`TOOL_DEFAULTS["eggnog_mapper_sensitive"]`,
   `{"dmnd_sensmode": "sensitive"}` laid over the table: DIAMOND's `--sensitive --iterate`, the setting of T593, ladder `faster, fast,
   linclust-20, default, sensitive`) is asked for by `funsuite bgc-annotate --eggnog-sensitive` (`funsuite eggnog --sensitive`),
   `bgc_annotate.eggnog_mapper.sensitive: true` in the Snakemake config, or the web job's `eggnog_sensitive` JSON boolean (the launcher's box);
   it is off by default everywhere, needs `eggnog_mapper` in the run (the CLI and the parse refuse it otherwise), and is still on the Fungi-only database. The process gets the env's `bin/` first on `PATH` (upstream finds
   `diamond` with `shutil.which`) and none of upstream's `EGGNOG_DATA_DIR`, `EGGNOG_DATA_ROOT`, `EGGNOG_SELFTEST_URL`.
   Proteins are named by sequence key, **5,000 a chunk since T593** (2,000 before; item 10), each with every CPU (one search of the Fungi-only DIAMOND database per
   chunk), under the step's time limit; eggNOG-mapper's own `emapper.emapper.annotations`, `.seed_orthologs`, `.hits` and
   `.dropped` are kept in `raw/eggnog_mapper/<chunk>/`. Offline: eggNOG-mapper's only network code is `--selftest`, never
   called. Measured: the runs below ran under `sandbox-exec` with every network access and every write into the data
   directory denied, and the data directory's files kept their modification times.
5. **Rows** (all `orthology_transfer`, `tool` `eggNOG-mapper`, `method` `upstream:eggnog-mapper@3.0.0-beta6`, `db_name`
   `eggNOG`, `db_version` the database's release, level hint **E3**, §5): for each protein with a row in
   `.emapper.annotations` (22 columns, checked against the header line; the per-field `annotation_confidence` is decoded
   with the order the file's own legend line gives), one row per value:
   - `orthology_og`: each group of `eggNOG_OGs`, `feature_id` as eggNOG-mapper writes it: `<cluster>@<taxid>|<clade>`,
     where eggNOG 7 ends 180,552 group names with `!` and 112,875 with `*` (of 3,182,553 in `eggnog.db`; their meaning is
     documented nowhere upstream, so the mark is kept as `mark` and never read), or `<cluster>|<subfamily>@<taxid>` (a
     form `eggnog.db`'s `ogs` table does not list); qualifiers `cluster`, `taxid`, `clade`, `mark`, `position`,
     `groups`, and the level's `level_name` (also the `feature_label`), `level_rank` and `level_depth` from eggNOG's own
     taxonomy (`eggnog.taxa.db`, its lineage). The **narrowest** group, flagged `primary` (with `preferred_name`, its
     confidence and `farthest_donor_lineage`), is the one whose level lies deepest in that taxonomy, every group at that
     depth when several families tie (the NRPS GliP: three families, each at cellular organisms). eggNOG-mapper's own order
     is not used: its code assumes the deepest level comes last ("deepest level appears last",
     `eggnogmapper/annotator/e7/annotate.py`), but a protein with domains of two families lists each family's groups in
     turn (`ATPgrasp_N@131567, ATPgrasp_N@4751, ATP-grasp_4@4751, ATP-grasp_4@131567` for FsqD), and GliG lists its
     deepest group first;
   - `kegg_ko`: each KEGG ortholog of `KEGG_ko`, `feature_id` `K#####` as written (`value`). Since T493 the runner also writes,
     when it assembles the evidence table (never in the cache), `ko_specificity` (the flags R1-R4 of `resources/kegg/
     ko_specificity.tsv`, `[]` for a KO the table does not list) and, because only a KofamScan row supports an eggNOG KO,
     `ko_support` (`kofamscan_assigned`, `kofamscan_score_ratio` or `none`), `ko_support_reason`, `ko_support_evidence_id` (when
     a KofamScan row backs the KO) and `ko_withheld` (§27.9);
   - `cog_category`: one row per COG functional category, labelled with NCBI's COG 2024 description (`cog-24.fun.tab`).
     eggNOG-mapper writes the category of the narrowest group it holds a description for (`og_info`), and in eggNOG 7 that
     value is either `S` or a COG accession: of the 3,182,553 groups of `eggnog.db`, 3,056,542 say `S` and 126,011 a COG
     accession (`COG0439`), no other letter occurs (measured, `SELECT cog_cat FROM ogs`). A COG accession gives the
     categories NCBI's COG 2024 definition of that COG lists (`cog-24.def.tab`, in its order of importance, `rank`; `from`
     `ncbi_cog_definition`, with `cog_name` and `cog_gene`); an accession NCBI does not define gives no row. `value`
     keeps eggNOG-mapper's value. **`S` is not NCBI's category S ("Function unknown")** (card T478, comparison row A06):
     eggNOG 7 gives `S` to every group it maps to no COG, functional groups included (the *R. edulis* methods report §14
     counts COG letters for the 2,505 genes with a COG id only), and the spec text itself says that `S` only means that
     eggNOG mapped no COG. So the value `S` (`from` `eggnog_category`) is one row, `feature_id` `S`, `feature_label` "no COG
     assigned (eggNOG 7 'S')", `cog_assigned: false`, and reconciliation lets it inform no level
     (`never_informs_level` `qualifiers`, policies 1.8.0, §6.2). The rows of a real COG are as before (no `cog_assigned`
     qualifier), including a COG whose only NCBI category is S, which keeps NCBI's "Function unknown". Any other letters of
     a value are kept as written (eggNOG 7 writes none). The summary adds `genes_no_cog_assigned` to
     `genes_with_cog_category_from`; rows version 3 (item 7);
   - `go_term`: each term of `GOs`, labelled with its name and `namespace` from the release's own `go-basic.obo` (the one bundled with
     the eggNOG data, data-version `releases/2026-03-25`: the tool's own label); the runner then checks the term against the pinned
     Gene Ontology release of §28 and tags a bulk transfer (T483): the label stays the tool's, the check is in the qualifiers;
   - `ec_number`: each EC number of `EC` (eggNOG-mapper writes `ec:2.5.1.18`), `feature_id` `EC:2.5.1.18`, supporting
     evidence only (§5 rule 3: `supporting_only`); the runner adds `ec_status`, `ec_normalised` and `enzyme_release` (T489, §25);
   - `pathway`: each KEGG pathway of `KEGG_Pathway` (eggNOG-mapper writes the bare map number, `00480`), `feature_id`
     `map00480` (`kegg_ids`, `database` `KEGG`);
   - `orthology_cazy` (T395, decision 45; vocabulary 1.5.0; rows version 2, which was in the cache key then, so the cache of an
     earlier run was searched again): each CAZy family of `CAZy`, which eggNOG-mapper writes as `<family>|<description>` joined with commas
     (`CBM14|Carbohydrate-Binding Module Family 14.,GH18|Glycoside Hydrolase Family 18.`): `feature_id` the family
     (`GH18`), `feature_label` its description as written, qualifiers `family` (at the family level: the part before the
     first `_`), `value` (the column's own text), `confidence` (eggNOG-mapper's own cascade tier of the field, `high`,
     `medium` or `low`; recorded, never a threshold of the consensus), `vote_only` (what the row is for) and, on an AA1,
     AA3 or AA7 family, `sm_overlap` and `sm_overlap_policy` as dbCAN's rows carry them (P8). The value is a transfer
     from the orthologs of the seed ortholog (eggnog.db's own `prots.kegg_cazy` column, which only 5,649 proteins of its
     `prots` table carry, read on 2026-10-22: its 239 distinct values are all `<family>|<description>` of GH, GT, CBM, PL
     or AA families, none a subfamily), so the row is **orthology evidence** (`orthology_transfer`, ECO:0000265)
     and **E3**: §5 names "eggNOG orthology" as an E3 family assignment, as it does every other eggNOG-mapper row; not E2
     (that needs a specialized classifier or curated model with its catalytic site verified: eggNOG's is neither), not E4
     (not an ML, structural or heuristic call). A value that is not `<family>|<description>` fails the chunk, naming it.
     The row is **one vote of reconciliation's CAZy consensus** (§6.2 P8, §23.11) and **gives no class alone**: the class
     map names no `orthology_cazy` feature, so a family only eggNOG-mapper names changes no gene's class or role (the
     protein's other eggNOG rows already hold it at E3);

   **Every row says the search that made it** (rows version 5, T594): `search_database` `fungi`, `search_database_method`
   `funsuite-heuristic:eggnog-fungi-subset` (the database is FunSuite's derivation; the row's own `method` stays `upstream:eggnog-mapper@...`),
   `dmnd_sensmode` (`default`, or `sensitive` for the opt-in) and `dmnd_iterate` (`yes`).

   Every row of a protein carries the seed ortholog's DIAMOND alignment (`.emapper.seed_orthologs`) as its evidence:
   `q_start`/`q_end`, `score` (bit score), `evalue`, `identity` (`pident`/100), `q_coverage` and `t_coverage` (`qcov`,
   `scov`/100), with `seed_ortholog`, `tax_ceiling` and `basis` `seed_ortholog_alignment` in the qualifiers, and the
   field's confidence (`high`, `medium`, `low`) where eggNOG-mapper gives one. Not turned into rows: `PFAMs`
   (InterProScan, T268), and `KEGG_Module`, `KEGG_Reaction`, `KEGG_rclass`, `BRITE`, `KEGG_TC`,
   `BiGG_Reaction` (no feature type of §4.1 holds them; adding one is a contract change): they stay in the raw table. A
   protein with no seed ortholog, or whose seed gave no annotation (`.emapper.dropped` says why), has no row.
6. **Coverage.** `metadata.annotator_summaries.eggnog_mapper`: the genes in scope, with a seed ortholog, with a row and
   dropped (per reason); per feature type the gene rows and the genes; genes per taxid of the primary group; genes per
   CAZy family (`cazy_families`, T395); genes per COG letter; the level hint; the columns not turned into rows; and `eggnog_mapper` (version, commit, data and database
   release, DIAMOND's version and, since T487, `diamond_pin` (the exception of item 2), the options, **since T594 `search`** (`mode` `default` or
   `sensitive`, `dmnd_sensmode`, `dmnd_iterate`, `database_scope` `fungi`, `database_taxid` 4751, the database's record (`file`, `method`, `proteins`,
   `whole_database_proteins`, `letters`, `fasta_sha256`, `derived_from`, `diamond_version`), `whole_database_searched` `false` and `cost`: the sentence
   above, `eggnog_fungi.SCOPE_NOTE`), proteins searched now and from the cache, wall time). **Since T487 (comparison rows A21 and A16) the summary says the seed ortholog's identity beside every KEGG-ortholog and P4
   statistic** (`seed_identity`, method `funsuite-heuristic:seed-identity-distribution`, bands `TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"]`
   0.30, 0.50, 0.70, 0.90 and 0.99, the last the self-hit identity of A21): the Af293 statistics are best cases, most of its proteins being eggNOG seeds
   themselves, and a count of KEGG orthologs reads very differently at identity 1.0 and at 0.4. Five distributions, each with `n`, `no_identity` (a row
   with no recorded identity, counted apart and never as 0), `min`, `q1`, `median`, `q3`, `max`, `mean`, the genes or rows `bands` and the share at
   or above the self-hit identity: `genes_with_row` (the baseline), `genes_with_kegg_ko` (beside `genes_with.kegg_ko`), `kegg_ko_rows` (beside
   `rows_by_feature_type.kegg_ko`, one value per gene row), `genes_with_p4_kegg_ko` and `p4_kegg_ko_rows` (the same for the KEGG orthologs of
   P4's primary-metabolism list, `primary_metabolism_kos.yaml`, `p4_kos_listed` of them: the pool P4 flags from; whether P4 then flags a gene or
   moves its role also needs a KofamScan row and a BGC edge, so these are P4's candidates and not the genes it flagged, whose counts are
   `metadata.reconciliation.ko_evidence`). The identity is read from the rows (every row of a protein carries its seed's), so the numbers need no
   raw file and are made on every run, from the cache too: the cache key and the reading key do not change, and a cached tree runs and re-reads
   nothing because of it. One tool run,
   `eggNOG-mapper`, with two databases (`eggNOG`, its live release and the pinned sha256 of `eggnog.db`; the DIAMOND
   database, `eggNOG proteins (DIAMOND, Fungi only, eggnog_proteins.fungi.dmnd)`, the eggNOG release and the pinned sha256 of its FASTA), and its
   `command` names `--dmnd_sensmode` and `--dmnd_db`.
7. **Cache and wiring.** The cache key holds the version, the options (**since T594 the sensitivity and the database scope: a run of the default
   and a run of `--eggnog-sensitive` have two keys, and so does a database derived again from other data**), DIAMOND's version, the data release,
   every data file's sha256, the Fungi-only database's record (the sha256 of its FASTA) and the commit; **a tree searched before T594, on the whole
   database, is searched once more** (the cache keeps one key at a time: a run of the other search removes the first one's chunks, as any change of key
   does). `AnnotatorContext.options` carries the opt-in from the CLI flag, the config key or the web boolean to the annotator
   (`run_bgc_annotate(annotator_options={"eggnog_mapper": {"sensitive": True}})`). This module's rows version (5 since T594: the search qualifiers; 3 since T478) and the vocabulary's version are the annotator's
   **reading key** (the runner's mechanism of T333, as for `dbcan`, T399): the rows are made from eggNOG-mapper's kept
   `emapper.emapper.annotations`, `.seed_orthologs` and `.dropped` alone, so `EggnogMapper.reread` reads a cached chunk's
   files again when only the reading changed and eggNOG-mapper does not run (DIAMOND's search of the 23 GB eggNOG database
   takes about 40 minutes for Af293's 1,065 BGC proteins). A tree written with rows version 2, which had it in the cache key,
   is recognised from its manifest and re-read the same way. No BGC Mining tool and no other annotator's run is read, so
   every Snakemake run, CLI run and web job has it (`annotators_for_bgc_mining`); `eggnog` is pre-flighted before BGC
   Mining in a web job, whose `metadata.parameters.bgc_annotate.eggnog_mapper` records the version, commit, eggNOG
   release, data release, `sensitive`, the options and (T594) the database (`scope`, `taxid`, `file`, `method`, and the `note` of its cost). The standalone `funsuite eggnog` (Snakemake adapter `eggnog`, `timeouts.eggnog`)
   runs it on a sample's BGC proteins, writing `<sample>/eggnog/` (`eggnog.tsv`: one line per protein with its locus tags
   and BGCs, the seed ortholog and its alignment, the narrowest and every group, the tax ceiling, the preferred name, the
   COG category, the KEGG orthologs, EC numbers, GO terms, KEGG pathways and CAZy families (T395), and why it was dropped; `eggnog.json`;
   eggNOG-mapper's own files in `raw/`), or on the proteins of `--fasta` into `--output`.
8. **Licences.** eggNOG-mapper: AGPL-3.0 (`LICENSE.txt` of the tag and the GitHub API; its `setup.cfg` says `GPLv3` and
   the `LICENSE` string of `eggnogmapper/common.py` "GPL v2 terms": the licence file is taken). eggNOG 7 data: **no
   licence is stated** (eggnogdb.org, its downloads and documentation pages, the data server, and the eggNOG 7 paper,
   Hernández-Plaza et al. 2026, Nucleic Acids Res. 54:D402, PMC12807745, whose data-availability statement says only "All
   data are available through web queries and as bulk downloads at https://eggnogdb.org"); the eggNOG 5 data were
   CC BY-NC 4.0 (that same string of `common.py`), and eggNOG 7 integrates KEGG (July 2024), UniProt, COG (2024) and BiGG
   cross-references (the paper's Methods). KEGG's legal page (updated 2024-10-01) lets academic users use the website freely,
   asks an academic service provider licence of those who provide services with it and a commercial licence of
   non-academic users, and says nothing of identifiers or lists; P4's primary-metabolism KO list is built from KEGG's own
   maps, not from eggNOG's data, and committed by decision 42 (card T346, §6.2 P4). The data are downloaded at setup and
   never redistributed; flagged for decision 13's review.
9. **Measured** (2026-10-20, this host: Apple M5, 10 CPUs, 32 GB; **these are the measurements of the whole database at `sensitive` that preceded T594: the
   times and the memory are those of that search, the rows are as then**). *Setup*: the env builds in 9 s from conda's package cache plus the pip build of the
   source archive; upstream's downloader fetched the 46,429,504,855 bytes of the seven files in 3,970 s (66 min, 11.7 MB/s on this
   connection, 59 MB of resident memory; its log: "No manifest.json on the server; downloads will NOT be checksum-verified"),
   and the checks of every sha256 and NCBI's two tables took 20 s; 43 GiB installed. *Run*, on Af293 chromosome 6
   (`NC_007199.1`, T270's tree, 9 BGCs, 177 proteins, one chunk): 2,220 s at 10 CPUs (19,642 CPU-s, nearly all of it
   DIAMOND's iterative search of the 21.6 G letters; eggNOG-mapper's annotation itself took 5.6 s), 6.1 GB of maximum
   resident memory (DIAMOND's; block size 2, 4 index chunks); a second run of the annotator and `funsuite eggnog` side by
   side at 5 CPUs each took 4,254 s and 4,245 s (19,638 and 19,560 CPU-s, 5.9 and 6.0 GB each). *Rows*: 176 proteins
   have a seed ortholog, 172 an annotation, 4 were dropped (`no_donor_orthologs`) and 1 (AFUA_6G00380) has no seed; 2,257
   rows on 172 genes: `orthology_og` 501 (172 genes), `kegg_ko` 120 (100 genes), `cog_category` 171 (167 genes: 112
   `S` as eggNOG wrote it, since T478 "no COG assigned", 55 from the COG accession NCBI defines), `go_term` 1,196 (99 genes; 383 `high`, 813 `low`),
   `ec_number` 83 (65 genes), `pathway` 186 (64 genes). The primary group's level: Fungi 63 genes, cellular organisms 30,
   Eukaryota 25, leotiomyceta 25, Eurotiales 20, Aspergillus 8, Aspergillaceae, Pezizomycotina and Eurotiomycetidae 6 each,
   Dikarya 4, Eurotiomycetes 2, Ascomycota 1; 157 proteins have one primary group, 10 two, 4 three, 1 seven.
   *Determinism*: the three runs (10 CPUs; 5 CPUs as the annotator; 5 CPUs as `funsuite eggnog`) wrote the same data lines
   in all four of eggNOG-mapper's files, and the fixture's ten proteins searched alone (the integration test, 4 CPUs, 3,552 s) gave the same annotations and seed orthologs as in the sample's chunk, so a protein's rows do not depend on the chunk it is searched in; a cached re-run took 0.9 s and wrote the same bytes; the eight default annotators
   (the others from their caches) took 7.2 s and left the other seven evidence tables byte-identical to T270's. *Known
   clusters*: every gene of the gliotoxin cluster (BGC_007; MIBiG 4.0 retired its entry, so the reference is the
   literature) has its own name as `Preferred_name` and a gli-specific KEGG ortholog (gliZ K21546, gliI K22121, gliJ
   K01273, gliP K22118, gliC K21294, gliM K23323, gliG K22119, gliK K22120, gliA K22134, gliN K22123, gliF K22122, gliT
   K22124), 10 of the 12 a GO "gliotoxin biosynthetic process" or "mycotoxin biosynthetic process" (not gliC and gliA),
   gliP the category `Q` (COG1020); the fumiquinazoline genes (BGC_008, MIBiG BGC0000355) fmqA-fmqD have K23665-K23668
   and GO "fumiquinazoline C biosynthetic process"; the pyripyropene P450 Pyr9 has K17826 and the terpene cyclase Pyr4
   K18387. Transfers to read with care (the evidence of reconciliation, T279, never a role by itself): the O-methyltransferase
   GliM carries GO "glutathione transferase activity", the MFS transporter GliA the EC 6.3.5.3 (low confidence), the
   GGPP-synthase-terpene-synthase AFUA_6G09770 animal terms ("oogenesis", "Z disc", "embryonic heart tube development")
   at high confidence, and 16 proteins a number as `Preferred_name` (`20340736`), all as eggNOG-mapper wrote them.
   *The `CAZy` column* (T395, decision 45; the same 177 proteins, the rows made again from the kept
   `.emapper.annotations`, no new search): 7 `orthology_cazy` rows on 5 genes, all `low` confidence and E3: GH3 (bglE,
   AFUA_6G03570), GH16 (AFUA_6G08510), GH55 (EXG1, AFUA_6G11980), AA9 and CBM1 (the LPMO AFUA_6G09540), CBM14 and GH18
   (the chitinase AFUA_6G09780); dbCAN names the same family on all five genes and eggNOG-mapper adds CBM1 and CBM14
   (no class of the map). eggnog.db's `prots.kegg_cazy` is set for only 5,649 proteins, so the column is a sparse source:
   the consensus (§23.11) hears from eggNOG-mapper only where an ortholog of the seed carries a value.
   *Card T478* (2026-10-28; the whole Af293 tree of `GCF_000002655.1`, 1,066 genes, 1,065 proteins in one cached chunk; base
   and branch both run on a copy of the tree with `reference_homology` left out and every annotator but `merops`, `p450`,
   `antismash_harvest` and `context_ingest` forbidden to search): the branch re-reads the chunk from `raw/eggnog_mapper/`
   ("a cache stored before its reading key") in a run of 32 s (the base, 36 s), eggNOG-mapper not run, and a second run
   reuses the chunk and writes the same bytes. 997 genes have a `cog_category` row, 630 of them the no-COG `S` (the card's
   count) and 5 an `S` of a real COG, which keeps "Function unknown"; the evidence table differs in those 630 rows only. No
   gene's level, role, class, flag or conflict changes (levels E2 29, E3 999, E5 38 before and after): every one of the 630
   also has `orthology_og` rows at E3, so none had the `S` as its only informing row. The 630 summaries count one informative
   row fewer ("7 support item(s) in 8 informative row(s)" for "8 in 9") and the 185 genes whose `evidence_ids` cited the `S`
   row cite the orthology rows instead.
   *Card T487* (2026-10-29; the same Af293 tree as T484's, 1,066 genes, 1,065 proteins in one cached chunk; main's code and the branch's
   both run on a clone with `eggnog_mapper`'s search forbidden: the chunk was re-read from its kept `.emapper.*` files by both, 44.5 s
   and 42.4 s, 1.9 GB at most, and DIAMOND did not run): **the seed identity of the Af293 statistics is that of a best case.** Of the 1,026 genes
   with an eggNOG row, the median seed identity is 1.0 (first quartile 1.0, minimum 0.406, mean 0.987) and 886 (86.4 %) are at 0.99 or
   above, the bands of item 6 being `<0.3` 0, `0.3-0.5` 2, `0.5-0.7` 10, `0.7-0.9` 25, `0.9-0.99` 103, `>=0.99` 886. The 535 genes with a KEGG
   ortholog: median 1.0, minimum 0.476, 459 (85.8 %) at 0.99 or above (the bands 0, 1, 8, 8, 59, 459), and the 801 KO rows 678 (84.6 %). P4's
   pool, the genes with a KEGG ortholog of its list: 105 genes, median 1.0, minimum 0.659, 91 (86.7 %) at 0.99 or above (the bands 0, 0, 4,
   1, 9, 91), 111 rows of which 97 (87.4 %); the comparison's "median seed identity of P4 KO rows is 1.0" is reproduced, and it is the
   proteins' own entries (or near-identical copies), not a transfer from a relative, that make most of these KEGG orthologs. Nothing else moves: the genes (roles, levels,
   classes, flags, conflicts, summaries), the BGC summaries, every evidence table, export and table are identical byte for byte, and the
   two reports differ in `metadata.annotator_summaries.eggnog_mapper` (the new `seed_identity` and `diamond_pin`) and the wall times of the tool
   runs only. A genome whose proteins are not in eggNOG's database is the check the comparison asks for (the held-out genomes of T441).

10. **Speed of the search (T593, the user's request of 2026-10-30: "eggnog_mapper is also slow. check it for a faster setting").** The cost
    of a run is DIAMOND's search of the 21.6 G-letter database (eggNOG-mapper's annotation phase is 78 s wall for 1,061 seeds: 22 s to load the
    taxid cache, 32 s of setup of ten workers, 24 s at exit; `--cpu 2` is slower, 108 s; beta6 has no `--dbmem`; the search's temporary files are
    1.4e-5 GB, so `--temp_dir` is no lever; `--dmnd_top` is upstream's default 1, which is already `--top 0`; `--dmnd_algo auto` picks the
    query-indexed algorithm, which `emapper.py` does for a query file under 5 MB). The search is `diamond blastp --sensitive --iterate`,
    whose ladder is `faster, fast, linclust-20, default, sensitive` (verbose log): 11 reference blocks of 2 G letters, 50 passes of each
    (1 + 1 + 30 + 2 + 16 seed shapes per step), and each pass builds the reference seed array of the block again, so the cost is nearly the same for 27
    and 1,065 proteins. Measured on this host (Apple M5, 10 CPUs, 32 GB, DIAMOND 2.1.24; other jobs were running, so CPU-s, not wall time, is
    compared; user + system CPU-s of the whole `emapper.py` run, `/usr/bin/time`-style `RUSAGE_CHILDREN`, maximum resident set of its largest
    process):

    | run (27 proteins of SSB000029.1 unless stated) | CPU-s | wall | peak memory | hits |
    |---|---|---|---|---|
    | 4 index chunks, block 2 (DIAMOND's default, until T593) | 18,365 and 18,988 (two runs) | 2,862 s at load 13; 3,891 s at load 12-29 | 5.5 GB | 21 (both) |
    | **1 index chunk, block 2 (T593)** | **7,316** (7,110 in an earlier run) | 1,093 s at load 4-12 | 5.5-8.0 GB | 22 |
    | 1 chunk, Af293's 1,065 BGC proteins | 7,025 | 1,527 s at load 19-28 | 6.0 GB | 1,078 (4 chunks: the same) |
    | 1 chunk, 5,000 proteins (the 1,065, the 27 and 3,908 more of Af293) | 9,136 | 1,375 s at load 15 | 5.6 GB | the subsets' hits identical to their own runs |

    The first pass of the 27 proteins alone (`--fast`, one level, 11 blocks) isolates the two DIAMOND settings: 4, 2 and 1 index chunks cost 301, 209
    and 138 CPU-s at the same 2.8-3.1 GB, because the query-indexed search scans the whole block again for each chunk and keeps only the seeds
    of its own part (the hash join and the alignment are 0.1 s); block sizes 2, 4, 6 and 8 G letters at one chunk cost 138, 142, 146 and 152
    CPU-s and need 3.1, 5.4, 7.1 and 8.2 GB, so the larger blocks (which upstream picks from 32 GB: 4 with 2 chunks) only cost memory here.
    So the table has **block size 2 and 1 index chunk**, and the runner's chunk is **5,000 proteins** (a search costs the same up to a few
    thousand proteins: three chunks of 2,000 cost three searches, 5,000 proteins in one cost 1.3 times one; `emapper.py` keeps DIAMOND's
    query-indexed search while the query file is under 5 MB, 5,000 proteins of 500 residues being 2.6 MB, and above it uses the double-indexed
    one). **Same rows, with one exception that is why the key moves:** at 1 chunk the four files of the Af293 chunk (`.hits`, `.seed_orthologs`,
    `.annotations`, `.dropped`) are identical line for line to the 4-chunk run of T538 (0 differences in 1,078, 1,061, 1,027 and 34 lines), and a
    protein's hits are the same searched alone or among 5,000 (both subsets compared); but the 27 proteins gain one weak seed ortholog (a protein
    with 30.9 % identity, E-value 2.3e-9, found only by the last, `sensitive`, step of the ladder), and the other 21 hits are identical
    to the 4-chunk run, which was itself reproduced (the user's own job on this sample and the T593 run have the same 21 hits). The number of chunks therefore decides a
    rare weak hit and stays in the cache key (`parameters.options`), as do the chunk's contents: **a tree cached before T593 is searched again once**, at
    2.6 times less cost, and the rows of that chunk are then those of one chunk. What was measured in T594 and is now the decision: `--dmnd_sensmode default` (ladder `faster, fast, linclust-40, default`) 2,607 CPU-s for the 27 proteins and
    3,235 for Af293 (7,110 and 7,025 at `sensitive`), 21 hits of the 22 and, on Af293, the same 1,061 seeds with 2 different best hits (1 protein's orthologous
    groups differ, no KEGG ortholog, GO term or EC); `--mid-sensitive` 4,141 and 4,255 CPU-s, the same rows as `default`; `--dmnd_iterate no` (one pass
    at `sensitive`) 2,275 and 5,328 CPU-s, 22 hits of which 4 have another, higher-scoring best hit (the iterated search stops at the first
    level that aligns a query) and, on Af293, 9 of 1,061 seeds changed and 1 to 3 of 1,027 proteins differ in orthologous groups, KEGG
    ortholog, GO, EC, name, COG category or pathway. Not tried: `diamond makeidx` (a seed index of the 23 GB database, far larger than the
    database, and not an eggNOG-mapper option), `--dmnd_algo ctg` (upstream: a sensitivity trade-off), eggNOG-mapper's MMseqs2 mode (another
    index of the 59 M-protein database), `--query_cover` and `--subject_cover` (filters after the search, no speed). A 24 GB or 16 GB host runs the same
    settings: the memory is DIAMOND's 3-8 GB, not the 40 GB that upstream's formula gives for 32 GB.
    **The Fungi-only database and the default sensitivity (T594, decided 2026-10-30).** The scratch build of T594's card (116 s and 63 s at a load of
    20) took the proteins of the Fungi from the installed database (item 3: 7,004,677 proteins, 11.8 %, 3.15 G letters, 14.6 %, 3.3 GB against 23.2 GB).
    The search then costs 1,156 CPU-s for the 27 proteins and 1,204 for Af293's 1,065 at `sensitive` (7,316 and 7,025 on the whole database, 6.3 and 5.8
    times less; 339-385 s wall at load 20-33; the annotation phase, 78 s, is unchanged and becomes a fifth of the run), and DIAMOND's default sensitivity
    cost 2.2 to 2.7 times less than `sensitive` on the whole database. Rows against the whole database at `sensitive` (the Fungi-only database at the
    same sensitivity): Af293 has the same 1,061 seeds, 14 of them another fungal protein at the same identity, 1 protein's orthologous groups
    differ and no KEGG ortholog, GO term or EC is lost; in the 27 proteins of SSB000029.1 the same 22 seeds, 2 changed, **and one protein whose best seed in
    the whole database is a bacterium (56.2 % identity) takes a fungal seed at 52.1 % and loses its 9 KEGG orthologs and 24 GO terms**, so 1 of 22 proteins loses function
    transferred from a non-fungal ortholog (the bacterial-like enzymes of BGCs are the proteins at stake; Af293 is a best case, the unknown genomes of T441's
    held-out set are where it would show); E-values are those of the smaller database (lower, so a hit near the 0.001 cut-off can appear). **The user's
    decision (2026-10-30, replacing his first answer "Option E --dmnd_sensmode default + Fungi DB", an opt-in preview): "It's not a preview mode. should be the
    default mode --dmnd_sensmode default"; "Fungi DB + default sens"; "opt-in sensitive mode. DB must be only Fungi".** So the default of every path is the
    Fungi-only database at DIAMOND's default sensitivity, `--eggnog-sensitive` is the opt-in for `sensitive` with `--iterate` on the same database, no code
    path searches the whole `eggnog_proteins.dmnd` (it stays installed: the Fungi-only one is derived from it, and `emapper.py`'s annotation phase reads `eggnog.db`
    and `eggnog.taxa.db`), the rows are the reported rows (they carry the search in their qualifiers, item 5), and the cost is said in the CLI help, the run log, the summary
    (`search.cost`) and the job's parameters. The live check of the two searches on this host (the new default and the opt-in on the Fungi database, run end to
    end through `funsuite bgc-annotate`) is in the Outcome of card T594.

## 19. The dbCAN annotator (`dbcan`, T272)

The annotator `dbcan` (`src/funsuite_bgc_np/bgc_annotate/cazy.py`) is a default one (decision 38): it names the CAZy
families and dbCAN-sub subfamilies of every protein of the consolidated BGCs (§1; decision 41's scope) with run_dbcan, the
standalone dbCAN3. It writes evidence, never a role or a level (§3.3); P8 (T279) reads its `sm_overlap` qualifier.

1. **The release** (read on 2026-10-21 from the GitHub API, PyPI, bioconda and the tag's sources). The newest release of
   `bcb-unl/run_dbcan` is `v5.2.9` (2026-05-27, commit `614c93f`; PyPI and bioconda `dbcan` 5.2.9; the repository's
   default branch moved on to 2026-07-28 without a release). Its `dbcan/constants/databases_constants.py` pins the
   database release `S3_DATABASE_RELEASE = "db_v5-2-9_5-5-2026"`, which its own `run_dbcan database --aws_s3` fetches
   from `https://dbcan.s3.us-west-2.amazonaws.com/db_v5-2-9_5-5-2026/`; without `--aws_s3` the command reads the moving
   HTTP `db_current` snapshot, which FunSuite never uses. The dbCAN site released HMMdb V15 (built on CAZyDB 07/24/2026)
   on 2026-08-06; no run_dbcan release pins it yet, so it is not used (an upgrade is a card, decision 37).
2. **The environment** (`workflow/envs/dbcan.yaml`, conda env `funsuite-dbcan`, `FUNSUITE_DBCAN_ENV`, a helper env
   without the funsuite package): bioconda's noarch `dbcan` 5.2.9 with the exact versions its `pyproject.toml` pins
   (pyhmmer 0.11.0, pandas 2.2.3, biopython 1.85 ...; bioconda's recipe leaves them open), DIAMOND 2.2.6 (upstream pins
   none; the newest release bioconda builds for osx-arm64, osx-64 and linux-64: 2.2.7 and 2.2.8 have no osx-64 build, and
   2.2.8 wrote byte-identical tables on the 177 proteins of 8.), Python 3.12.15. Native on osx-arm64, solved for osx-64 and
   linux-64; no post-deploy script.
3. **The databases** (setup tool `dbcan`, `dbcan.bootstrap_dbcan`, `FUNSUITE_DBCAN_DIR`, default `third_party/dbcan`):
   upstream's own `run_dbcan database --db_dir <root> --aws_s3 --no-cgc`, run in the helper env, fetches the four files
   of the CAZyme annotation (`--no-cgc` leaves out the TCDB, TF, STP, PUL, peptidase and sulfatase databases of CAZyme
   gene clusters, which FunSuite does not run); every file is then checked against the size and sha256 pinned in
   `dbcan.DATA_FILES` (the bucket's own listing and the sha256 of the files downloaded on 2026-10-21; the bucket publishes
   no checksum, and its ETags are md5 sums only for single-part uploads: they match the files for the three small ones);
   a file that does not match is deleted and setup fails; `funsuite_dbcan_manifest.json` is written last. No file states
   a release of its own, so each is identified once and recorded as `pinned` (§3.4):

   | File | Bytes | sha256 (first 12) | What |
   |---|---|---|---|
   | `CAZy.dmnd` | 2,177,198,564 | `aed31a864ee6` | CAZy's sequences for DIAMOND: 4,098,879 (`diamond dbinfo`), the count the dbCAN site gives HMMdb V14's CAZyDB |
   | `dbCAN.hmm` | 129,842,960 | `396c791fb13d` | dbCAN HMMdb **V14** (2025-08-26, built on CAZyDB 07/10/2025): byte for byte the site's `dbCAN-HMMdb-V14.txt`, 875 models (514 family, 356 CAZy-subfamily, 5 cellulosome) |
   | `dbCAN-sub.hmm` | 5,132,429,983 | `8e58b9441082` | dbCAN-sub: 53,411 eCAMI subfamily models, the size of the site's `dbCAN_sub_2025.hmm` |
   | `fam-substrate-mapping.tsv` | 94,399 | `6d31a84cac27` | dbCAN-sub's family-and-EC to substrate table, 1,017 rows |

   The pre-flight (`dbcan`, the annotator's `required_tools`) checks the env (`python`, `run_dbcan`, `diamond`, the
   packages, `dbcan` 5.2.9, pyhmmer 0.11.0, DIAMOND 2.2.6) and that the manifest records these pins with every file at
   its pinned size; the sha256 are checked by setup only.
4. **The run** (`dbcan.run_cazyme_annotation`): `run_dbcan CAZyme_annotation --input_raw_data <query>.faa --output_dir
   <chunk> --db_dir <root> --mode protein --methods diamond,hmm,dbCANsub --e_value_threshold 1e-102
   --e_value_threshold_dbcan 1e-15 --coverage_threshold_dbcan 0.35 --e_value_threshold_dbsub 1e-15
   --coverage_threshold_dbsub 0.35 --no-run_signalp --no-run_deeptmhmm --threads <CPUs>`: upstream's defaults written out
   (`TOOL_DEFAULTS["dbcan"]`, a `FIXED_SECTIONS` constant, with FunSuite's `min_methods_agree`), no SignalP and no
   topology (the localization annotator owns them, T275), no CAZyme gene clusters (`gff_process`, `cgc_finder` are never
   called). The three methods: DIAMOND `blastp --max-target-seqs 1` against `CAZy.dmnd`, pyhmmer `hmmsearch` of the dbCAN
   and the dbCAN-sub models with Z fixed to the number of models (run_dbcan 5.2.9's "Z parameter" fix: an E-value does
   not depend on how many proteins a run holds), and the overview run_dbcan writes from them. The process gets the env's
   `bin/` first on `PATH` (run_dbcan starts `diamond` by name); run_dbcan 5.2.9 exits non-zero when a method fails, which
   fails the chunk. Proteins are named by sequence key, 2,000 a chunk, each with every CPU, under the step's time limit;
   run_dbcan's own tables are kept in `raw/dbcan/<chunk>/` (its copy of the input, `uniInput.faa`, is removed). Offline:
   `CAZyme_annotation` has no network code. Measured below: the runs ran under `sandbox-exec` with every network access
   and every write into the database directory denied, and the database files kept their modification times.
5. **Rows** (all `sequence_model_match`, `tool` `run_dbcan`, `method` `upstream:run_dbcan@5.2.9`, `db_name` `dbCAN`,
   `db_version` the database release, level hint **E3**, §5: a dbCAN family without a verified catalytic site). The four
   tables are checked against run_dbcan 5.2.9's headers. A method's family is run_dbcan's own reading of a name, the part
   before the first `_` (`process_dbcan_sub.get_substrates`): a dbCAN HMM of a CAZy subfamily (`GH16_18`), a dbCAN-sub
   model (`GH16_e150`) and DIAMOND's subject (run_dbcan's `extract_cazy_id` reading of it, its overview's `DIAMOND`
   column: `GH16_18+GH16_18`) all name `GH16`.
   - `cazy_family`: one row per family that at least `min_methods_agree` (2) of the three methods name on the protein:
     dbCAN's own recommendation of two tools, which run_dbcan applies to a whole protein (`#ofTools` >= 2, `Recommend
     Results`), applied to each family. Its position, i-Evalue and model coverage (`t_coverage`) are those of the
     family's best dbCAN HMM domain (lowest i-Evalue), else its best dbCAN-sub domain, else the DIAMOND alignment
     (`score` the bit score, `identity`); qualifiers: `methods`, `methods_agreeing`, `min_methods_agree`,
     `agreement_rule`, `family_rule`, `position_from`, `position_model`, every method's hits of the family (`hmm_hits`,
     `dbcan_sub_hits` with their substrates, `diamond_hit` with its subject, identity and positions), the CAZy
     subfamilies named (`cazy_subfamilies`, e.g. `GH16_18`), and run_dbcan's own `upstream_tools` (`#ofTools`) and
     `upstream_recommendation` for the protein.
   - `cazy_family_candidate` (T399, decision 46, vocabulary 1.6.0; level hint **E4**): one row per family that the dbCAN
     HMM or dbCAN-sub names on the protein and that the agreement rule kept no `cazy_family` row for (with the default
     rule, a family one profile method names: `AFUA_6G00520`'s dbCAN-sub GT31 beside DIAMOND's GT0). **Never DIAMOND
     alone**: its single top hit is the transfer that labelled the NRPS FmqA GH45 (§19.8), so a family only DIAMOND names
     gives no row of either type. The row has a `cazy_family` row's evidence and qualifiers (`methods` names the one
     method and `methods_agreeing` is under `min_methods_agree`; the position is the best dbCAN HMM domain's, else the
     best dbCAN-sub domain's; `upstream_tools` and `upstream_recommendation` are run_dbcan's own call for the protein, which
     for AFUA_6G00520 is the dbCAN-sub model GT31_e197: run_dbcan recommends a protein from two tools of any family,
     `OverviewGenerator.determine_best_result`, and FunSuite's rule is stricter) and two more: `candidate_rule` and
     `vote_only`. A family has a `cazy_family` row or a candidate, never both. It is **dbCAN's vote in reconciliation's
     CAZy consensus** (§6.2 P8) and gives no class alone: E4, and no class of the class map names it. Why a feature type
     and not a qualifier of `cazy_family`: every reader of that type (the class map's `feature` identifiers, P8's AA
     label, CUPP's comparison, the summary) means dbCAN's own recommendation, and a row that gave a class alone had to be
     told apart in each of them; a type of its own gives none by construction. A dbCAN-sub domain of a candidate's family
     gets no `cazy_subfamily` row (its model, substrates and EC numbers are in the candidate's `dbcan_sub_hits`).
   - `cazy_subfamily`: one row per dbCAN-sub domain whose family has a `cazy_family` row, `feature_id` the dbCAN-sub
     model (`GH3_e265`: an eCAMI group of a CAZy family, `subfamily_kind`), with `family`, `substrates`, `ec` (each EC
     number and how many members carry it) and `composition` (the CAZy families and subfamilies of its members) as
     run_dbcan derives them from the model and its substrate table. Its `feature_label` is `eCAMI group GH3_e265 of GH3`
     (T488, comparison row B07; rows version 3): a label only, because the feature type is a dbCAN-sub group (an eCAMI
     group of a CAZy family) and **not a CAZy subfamily**. No CAZy subfamily is asserted as a class or a subclass anywhere
     (`subclass_from` of the CAZy classes is `cazy_family`, the family `feature_id`); CAZy subfamily names appear only in the
     `cazy_subfamilies` qualifier of a family row (dbCAN HMM and DIAMOND names). On the *R. edulis* run 292 pairs carry a
     dbCAN3 subfamily call and 72 pass a CUPP-equality rule, and dbCAN's HMM and DIAMOND subfamilies conflict in 1 pair, which is
     why none is promoted.
   - `sm_overlap` (`true`, with `sm_overlap_policy`) on every row of AA1, AA3, AA4 or AA7 (P8: a CAZy label never overrides
     an SM oxidoreductase class; reconciliation reads it, T279; the list is P8's `cazy_families`, T488, §6.2).
   A family only DIAMOND names and a dbCAN-sub domain whose family has no `cazy_family` row give no row (they stay in the
   raw tables and are counted in the summary; a profile method's family is a candidate): EC numbers stay qualifiers
   (`ec_number` is not this annotator's, §4.1).
6. **Coverage and wiring.** `metadata.annotator_summaries.dbcan`: the genes in scope and with a row; per feature type the
   gene rows and genes; per method the genes with a hit and its hits; the families kept per combination of methods; the
   candidates per combination of methods (T399); the family names a method gave that no `cazy_family` row keeps, per
   method; the dbCAN-sub hits left out; the genes run_dbcan itself recommends; genes per family, candidate, subfamily and
   substrate; the `sm_overlap` genes; and `dbcan` (version, commit, database release,
   DIAMOND's and pyhmmer's versions, the options, proteins searched now and from the cache, wall time). One tool run,
   `run_dbcan`, with the four databases (identity, `pinned`, sha256). The cache key holds the version, the options,
   `min_methods_agree`, DIAMOND's and pyhmmer's versions, the database release, every file's sha256 and the commit; **the
   reading key** (T399, the runner's mechanism of T333) holds this module's rows version, the candidate rule and the
   vocabulary version, because the rows are made from run_dbcan's kept tables alone: a change of any of them re-reads each
   cached chunk's tables (`Dbcan.reread`, seconds) and never runs run_dbcan, which loads 5.1 GB of models per chunk of
   2,000 proteins. No BGC Mining tool and no other annotator's run is read, so every Snakemake run, CLI run and web
   job has it; `dbcan` is pre-flighted before BGC Mining in a web job, whose `metadata.parameters.bgc_annotate.dbcan`
   records the version, commit, database release and options. The standalone `funsuite cazy` (Snakemake adapter `cazy`,
   `timeouts.cazy`) runs it on a sample's BGC proteins, writing `<sample>/cazy/` (`cazy.tsv`: one line per protein with
   its locus tags and BGCs, the families kept, the candidates with their method (`GT31:dbcan_sub`), the dbCAN-sub
   subfamilies, substrates and EC numbers, each method's hits,
   the methods behind each family, run_dbcan's `#ofTools` and recommendation, `sm_overlap`; `cazy.json`; run_dbcan's own
   tables in `raw/`), or on the proteins of `--fasta` into `--output`.
7. **Licences.** run_dbcan: GPL-3.0 (`LICENSE` of the tag, the GitHub API and the `pyproject.toml` classifier; the
   `about.license` label of its Docker image says MIT, a label, not the licence). The dbCAN databases state **no licence**:
   the dbCAN site's footer says "Copyright 2012-now © YIN LAB, UNL. All rights reserved.", the dbCAN3 paper (Zheng et
   al., Nucleic Acids Res. 51:W115, 2023, PMC10320055) says "All the data are free available online at
   https://bcb.unl.edu/dbCAN2/", and neither the S3 release nor the repository holds a licence file. They are built from
   CAZy (`dbCAN.hmm` and `dbCAN-sub.hmm` model CAZy families; `CAZy.dmnd` holds GenBank and JGI proteins with their CAZy
   families), which states no licence either: cazy.org says "© Copyright 1998-2026" (AFMB, CNRS, Aix-Marseille Université,
   INRAE) and asks to be cited ("Citing CAZy"); a HUBzero listing of CAZy (sciencegateways.org) shows a CC BY-NC-SA 2.5
   badge, the listing site's own, not a statement of CAZy's. Nothing forbids downloading and using the databases, which
   run_dbcan's own `database` command exists to do; nothing grants their redistribution. So `funsuite setup` downloads
   them with upstream's command, they are never committed, vendored or redistributed, the test fixture holds only
   run_dbcan's per-protein output for thirteen RefSeq proteins (no model, sequence or table of the databases), and they
   are flagged for decision 13's review; card T338 asks the user to confirm this reading.
8. **Measured** (2026-10-21, this host: Apple M5, 10 CPUs, 32 GB). *Setup*: the committed env solves and builds in 20 s
   from conda's package cache (dry-run solves for linux-64 and osx-64 pass); upstream's downloader fetched the 7,439,565,906 bytes of the four files in 654 s (11 min,
   11.4 MB/s, 53 MB of resident memory) and setup's checks of every sha256 took 5 s; 7.4 GB installed. *Run*, on Af293
   chromosome 6 (`NC_007199.1`, T271's tree, 9 BGCs, 177 proteins, one chunk): 54 s at 10 CPUs the first time (the 7.4 GB
   read from disk), 35 s at 10 CPUs and 38 s at 4 CPUs with the databases in the page cache, 4.1 GB of maximum resident
   memory. *Rows*: 25 rows on 12 genes, 12 `cazy_family` and 13 `cazy_subfamily`. The dbCAN HMMs hit 11 genes, dbCAN-sub
   14 (15 domains), DIAMOND 48; 9 families are named by all three methods, 2 by the dbCAN HMM and dbCAN-sub (AA7 twice), 1
   by dbCAN-sub and DIAMOND (CBM50); 43 family names come from DIAMOND alone and 2 from dbCAN-sub alone (GT31, CBM67),
   which give no row. run_dbcan's own per-protein rule recommends 14 genes: the 12 plus AFUA_6G00520 (dbCAN-sub GT31,
   DIAMOND GT0) and AFUA_6G12030 (dbCAN-sub CBM67, DIAMOND GH78), whose methods name different families. Families: AA7
   2 genes, AA9, CBM50, GH3, GH16, GH18, GH55, GH75, GH93, GH128 and GT32 one each; substrates (dbCAN-sub): beta-glucan 2,
   arabinan, chitin and chitosan 1 each. **The DIAMOND-only names are mostly false transfers**, which the agreement rule
   keeps out: DIAMOND's single top hit, at E-values under 1e-102 because the alignments are long, labels the
   fumiquinazoline NRPS FmqA (AFUA_6G12080, 3,955 residues) GH45 and CBM1 from a JGI *Trichoderma gamsii* gene model
   (29.2 % identity over 3,693 residues), the gliotoxin NRPS GliP (AFUA_6G09660) GT1 (26.9 % over 2,071) and the
   pyripyropene NR-PKS Pyr2 (AFUA_6G13930) GH75 (34.4 % over 1,032). **`sm_overlap`**: both AA7 genes are SM
   oxidoreductases, the FAD-dependent monooxygenase FmqD of the fumiquinazoline cluster (AFUA_6G12070, BGC_008) and a
   FAD-binding oxidoreductase of the pyripyropene cluster (AFUA_6G14050, BGC_009): P8's case. *Determinism*: the runs at
   10 and 4 CPUs, `funsuite cazy`, and DIAMOND 2.2.8 against the pinned 2.2.6 wrote the same bytes in every run_dbcan table
   and the same evidence table; the
   fixture's 13 proteins run alone (the integration test, 4 CPUs, 35 s) gave the same overview, dbCAN and dbCAN-sub
   tables and the same DIAMOND rows in another order (DIAMOND writes in its own order; the rows read them by protein), so
   a protein's rows do not depend on its chunk; a cached re-run took 0.7 s and wrote the same bytes; the nine default
   annotators (the others from their caches) took 7.2 s and left the other ten evidence tables and the two TF tables
   byte-identical to T271's. *eggNOG-mapper's CAZy column* (T271; rows since T395, `orthology_cazy`, §18.5, the consensus of §6.2 P8): 7 (gene, family) pairs on 5
   genes, 5 shared with `dbcan`'s rows; eggNOG alone gives CBM1 to the AA9 LPMO AFUA_6G09540 (DIAMOND alone names it in
   dbCAN) and CBM14 to the GH18 chitinase AFUA_6G09780 (no dbCAN method; DIAMOND and dbCAN-sub's composition say CBM18);
   `dbcan` alone gives 7 (GH75, CBM50, GH128, AA7 twice, GH93, GT32). Since T399 (decision 46) the 2 family names
   dbCAN-sub alone gave (GT31, CBM67) are `cazy_family_candidate` rows, dbCAN's vote in the consensus, and the 43 DIAMOND
   alone gave still give nothing (§19.5, §23.12).
9. **CUPP.** The card asked for CUPP only if an offline licensed standalone exists. One does since 2026-10-08 (two Zenodo
   records of the CUPP authors, CC BY 4.0). T272 left it to card T339, which the user decided on 2026-10-21 (decision 42,
   option A: an opt-in annotator; decision 38's default list is unchanged): §24, with its comparison with this
   annotator's families on NC_007199.1 (§24.6). Since decision 45 (card T395) CUPP's and eggNOG-mapper's CAZy families
   vote with dbCAN's in reconciliation: a family at least two of the three name gives its class, and dbCAN's own row
   still gives it alone (§6.2 P8, §23.11); since decision 46 (card T399) dbCAN's vote is also the family one of its
   profile methods names where its own rule kept no row (§19.5, §23.12).

## 20. The MEROPS annotator (`merops`, T273)

The annotator `merops` (`src/funsuite_bgc_np/bgc_annotate/merops.py`) is a default one (decision 38): it names the MEROPS
peptidase family of every protein of the consolidated BGCs (§1; decision 41's scope) that DIAMOND finds in MEROPS's
peptidase and inhibitor units. It writes evidence, never a role or a level (§3.3); the active sites of a family are the
catalytic-integrity annotator's (T277, §16).

1. **The release** (read on 2026-10-21 from the MEROPS site, `https://www.ebi.ac.uk/merops/`, and its download area,
   `https://ftp.ebi.ac.uk/pub/databases/merops/`). The site names **Release 12.5** (8 September 2023: "This release is a
   data update ... Because of computing issues at EBI, at present the sequence, code and family tables have not yet been
   updated"); nothing newer exists. No file states a release, so it is recorded as `pinned` (§3.4). `current_release/`
   holds two scan libraries: `merops_scan.lib` (2019-05-17, 5,009 units), the file the download page still links under
   "MEROPS Scan Sequences" (the site's copy of that page names Release 12.4, the download area's 12.1), and
   `meropsscan.lib` (2023-01-19, 5,098 units: 101 new, among them eight of family C111, 12 dropped and 192 headers
   changed, e.g. "CG10872 protein" became "CG10872 g.p."). The newer one is pinned (decision 37: the newest release when
   a card runs): 5,096 of its units are in `current_release/pepunit.lib`
   (2023-02-22, the 1,227,939 units of every MEROPS sequence) with the same sequence, the 101 new ones among them; of
   `merops_scan.lib`'s, 4,993. A scan library holds "the peptidase units for all the family type examples and
   peptidase/inhibitor holotypes" (the download page), the library MEROPS's own batch BLAST searched, which reported a match
   at "an E value of e-04 or less".
2. **The files and the build** (setup tool `merops`, `merops_db.bootstrap_merops`, `FUNSUITE_MEROPS_DIR`, default
   `third_party/merops`; DIAMOND from `funsuite-mibig-blast`, as `reference_homology`'s):

   | File (`current_release/`) | Bytes | sha256 (first 12) | What |
   |---|---|---|---|
   | `meropsscan.lib` | 1,996,257 | `300ef75b1732` | the 5,098 peptidase and inhibitor units (FASTA; Windows-1252, CRLF) |
   | `database_files/family.sql` | 108,782 | `5283ba2a6cf0` | MEROPS's `family` table (2022-01-12): 594 `INSERT` statements that name their columns (`family, name, clan, subclan, audit_to, published, for_internet, type`), 593 families (`DEL`, the placeholder of deleted families, twice) |

   A header reads `>MER0001944 - carboxypeptidase O (Aspergillus saitoi) [S10.014]#S10#{peptidase unit: 68-512}~source
   PEPS_ASPSA~`: MERNUM, name, organism (the last parenthesized group; empty for a virus polyprotein's `togavirin ()`),
   the MEROPS identifier (the last bracketed word before `#`: a name may hold brackets of its own, `ubiquitin-specific
   peptidase 43 [misleading]`), the subfamily (`S01A`; the family itself when it has none), the peptidase or inhibitor
   unit's ranges on the source protein (1-based inclusive; `298-652, 690--727, 765-863` and, with Windows-1252's en dash,
   `34–247` occur once each) and the source accession. A family is a letter and two or three digits (`S10`, `C111`, `I100`),
   or an unsequenced peptidase's code (`S9G`: the catalytic type, 9 and the kind of activity, MEROPS glossary). A header in
   another layout fails the build; the pinned library has none. Each unit is joined to its family's row (clan, subclan,
   name, kind); every family of the library has one but `S9G` (`family_in_table` false, clan `null`). The catalytic type is
   the family's first letter as the MEROPS glossary names it ("Catalytic type", "Clan"): A aspartic, C cysteine, G
   glutamic, M metallo, N asparagine, P mixed, S serine, T threonine, U unknown; an `I` family is a family of peptidase
   inhibitors, with no catalytic type. **A non-peptidase homologue** (T477, builder version 2) is a unit whose identifier
   has a nine as the first digit after the dot (`merops_db.NON_PEPTIDASE_HOMOLOGUE_ID`, `^[A-Z]\d+[A-Z]?\.9\d\d$`: `S33.971`,
   `C56.972`, `S09.979`): the MEROPS glossary, "Non-peptidase homologue", says "A protein of known sequence that can be
   placed in a peptidase family but lacks one or more of the expected catalytic residues is described as a non-peptidase
   homologue. Some non-peptidase homologues are enzymes of other kinds ... In order to classify every human and mouse
   peptidase homologue, we have used some special MEROPS ID identifiers for non-peptidase homologues in these species.
   These all have a nine as the first digit after the dot. An example is haptoglobin-1 (S01.972)" (read 2026-10-28,
   `https://www.ebi.ac.uk/merops/about/glossary.shtml`; the glossary names human and mouse, and no other MEROPS page states
   the numbering for other organisms). The pinned library applies it to every organism: of its 5,098 units 465 have such an
   identifier (350 in peptidase families and 115 in inhibitor families; 222 of *Homo sapiens*, 110 of *Mus musculus*, and,
   among the fungal ones, *S. cerevisiae* GMP synthase C26.957 and *S. pombe* acyl-protein thioesterase S09.952; the
   brefeldin A esterase S09.951 of *B. subtilis* and the haloalkane dehalogenase S33.990 of *Xanthobacter autotrophicus* are
   enzymes of other kinds), 465 is also the number of units whose first character after the dot is a nine, and the
   1,492 identifiers that open with a letter there (`S01.A33`, an uncharacterized peptidase of a model organism) are not
   flagged. The flag is FunSuite's reading of that convention, applied to the identifier alone and recorded as the unit's
   `non_peptidase_homologue`. The build writes `merops.faa` (the units named by MERNUM, normalized as §1.5; the same bytes as builder version 1's),
   `merops.refs.tsv` (`<MERNUM>\t<json>`, the keys of `merops_db.METADATA_KEYS`) and `merops.dmnd` (`diamond makedb`), then
   `manifest.json` (the builder version, DIAMOND's version, the pins, parse counts, the units per catalytic type, the
   `non_peptidase_homologue_units` with the rule and their count per kind of family, the
   sha256 of the FASTA and the metadata, every file's size); everything lands only once all of it is built, and the
   downloads are deleted. The pre-flight (`merops`, the annotator's `required_tools`) verifies DIAMOND, that its version is the one the
   manifest records (T487, §17 item 2) and that the manifest names this builder, this release and these pins and that every file has the
   recorded size; nothing is built. `current_release`
   is a moving directory: when MEROPS publishes another release the pins stop matching, setup fails saying so, and the
   upgrade is a card.
3. **The search** (`TOOL_DEFAULTS["merops"]`, a `FIXED_SECTIONS` constant): the card's `diamond blastp --sensitive --evalue
   1e-5 --max-target-seqs 5 --max-hsps 1 --outfmt 6 qseqid sseqid pident length qlen slen qstart qend sstart send evalue
   bitscore qcovhsp scovhsp --threads <CPUs>` on chunks of 500 proteins named by sequence key, each chunk with every CPU,
   under the step's time limit; DIAMOND's table is kept in `raw/merops/<chunk>/diamond_merops.tsv`. No coverage filter: a
   peptidase unit is a part of its protein (the query's coverage says little), and the unit's own coverage is recorded
   (`t_coverage`). The annotator writes every best hit; reconciliation, not the annotator, counts a family from a hit
   under half of its unit at most E4 (decision 42, card T340: P16, §23 item 9). **Sensitivity and targets (T488,
   comparison row B10): measured, not changed.** `--sensitive` with 5 targets was set against `--more-sensitive` with 25
   (the `merops` of this card's `funsuite merops`, same database, DIAMOND 2.2.8, 2026-10-29): on the 1,065 BGC proteins of
   Af293 both give the same 29 families, the same best unit and the same value in every field of `merops.tsv`; on the whole
   Af293 proteome (9,823 proteins, 2 s) both give the same 302 proteins a family and the same best unit for each, and the
   only differences are four alignments (one longer alignment of the same unit, S33.973: query coverage 0.77 to 0.987 and
   bit score 73.6 to 92.4) and three second-best units, plus one protein that gains a family among its targets (C26 gains
   M38). No gene changes its family, so the constants stay.
4. **Rows** (`peptidase_family`, `sequence_similarity`, `tool` `DIAMOND`, `method` `upstream:diamond@<version>`, `db_name`
   `MEROPS`, `db_version` `12.5`, level hint **E3**, §5: a MEROPS family without a verified catalytic site; **E4** when the
   best hit is a non-peptidase homologue, T477, item 9). One row per
   protein with a hit, from its **best hit** (highest bit score, then lowest E-value, then MERNUM): `feature_id` the MEROPS
   family (`S09`), `feature_label` the family and its name when the family table gives one (`S09 prolyl oligopeptidase`),
   `q_start`/`q_end`, `score` the bit score, `evalue`, `identity`, `q_coverage` and `t_coverage` (DIAMOND's `qcovhsp` and
   `scovhsp`/100). Qualifiers: `database`, `release`, the unit hit's metadata (`mernum`, `merops_id`, `name`, `organism`,
   `family`, `subfamily`, `family_name`, `family_kind`, `family_in_table`, `clan`, `subclan`, `catalytic_type`,
   `inhibitor`, `non_peptidase_homologue` (T477), `unit_kind`, `unit_text`, `unit_ranges`, `source_accession`, `length`),
   `catalytic_type_rule`, `rank`,
   `best_hit_rule`, `s_start`, `s_end`, `q_length`, `s_length`, `alignment_length`, `targets` (DIAMOND's targets, at most
   five), `families_hit` and `other_family_hit` (every family among them), `second_best` (the next target: its MERNUM,
   MEROPS identifier, name, organism, family, clan, catalytic type, inhibitor and non-peptidase-homologue flags, bit score,
   E-value, identity, positions, unit coverage and `same_family`; `null` with one target) and `level_rule`. A protein without a hit gets no row (§3.3
   rule 4).
5. **Coverage and wiring.** `metadata.annotator_summaries.merops`: the genes in scope and with a row, the genes per family,
   clan and catalytic type (an inhibitor unit counted as `inhibitor`), the genes with an inhibitor unit, the genes whose best
   hit is a non-peptidase homologue (`genes_with_non_peptidase_homologue_hit`, T477), the genes whose
   targets name another family, the level hint, the rows, and `diamond` (version, options, release, proteins searched now
   and from the cache, hits now, wall time). One tool run, `DIAMOND`, with the database `MEROPS` (release `12.5`, `pinned`,
   the sha256 of the pinned `meropsscan.lib`). The cache key holds DIAMOND's version, the options, the release, the sha256
   of the library, of the FASTA and of the metadata built, the builder version and this module's rows version; a re-run
   with nothing changed runs no DIAMOND and writes the same bytes. No BGC Mining tool and no other annotator's run is read,
   so every Snakemake run, CLI run and web job has it; `merops` is pre-flighted before BGC Mining in a web job, whose
   `metadata.parameters.bgc_annotate.merops` records the release, the library and its sha256 and the options. The
   standalone `funsuite merops` (Snakemake adapter `merops`, `timeouts.merops`) searches a sample's BGC proteins, writing
   `<sample>/merops/` (`merops.tsv`: one line per protein with a family, its locus tags and BGCs, family, subfamily, clan,
   catalytic type, inhibitor flag, non-peptidase-homologue flag, the unit hit, identity, coverages, E-value, bit score,
   positions, the second-best target and the families hit; `merops.json`; DIAMOND's table in `raw/`), or the proteins of `--fasta` into `--output`.
6. **Not done.** MEROPS's active-site residues (`msd_actsite.txt`, the batch BLAST's "active site residues") are not read:
   catalytic sites are T277's, on its cited rules. The annotator has no benchmark copy (§5 rule 5): none of the gold set's
   167 leakage proteins is a unit of the library, by accession or by sequence key (checked 2026-10-21); the ≥ 95 % neighbour
   search was not run, T282 decides whether it needs one.
7. **Licence.** "The MEROPS database is is [sic] provided under the terms of the GNU Library General Public License and the complete
   content of the database is referred to as the 'Library'" (the site's *Availability* page, linked as its "Terms of use";
   no version is stated, the link goes to `https://www.gnu.org/copyleft/lgpl.html`). EMBL-EBI's terms of use place "no
   additional restrictions on the use or redistribution of the data available via its Data Resources and Tools other than
   those provided by the original data owners" and expect attribution; the files carry no header of their own. The licence
   permits downloading, using and redistributing the data under its terms, so setup downloads them, and the test fixture
   (`tests/fixtures/annotation/merops/`) holds 44 units of the library and 15 statements of the family table, unchanged but
   for their line ends, with the notice in its README and `NOTICE` and the licence's text (`COPYING.LIB`: version 2, whose
   title the page names; the link serves LGPL-3.0 today). A copyleft licence for data is flagged for decision 13's
   review. Cite Rawlings et al. 2018 (Nucleic Acids Res. 46:D624, doi:10.1093/nar/gkx1134), the reference the MEROPS home
   page gives.
8. **Measured** (2026-10-21, this host: Apple M5, 10 CPUs, DIAMOND 2.2.8). *Setup*: the two files (2.1 MB) downloaded and
   built in 1.6 s at 0.1 GB; 5,098 units of 365 families, 683 inhibitor units, 5.0 MB installed. *Run*, on Af293 chromosome
   6 (`NC_007199.1`, T272's tree, 9 BGCs, 177 proteins, one chunk): 1.0 s for `funsuite bgc-annotate --annotators merops`
   (DIAMOND alone on the chromosome's 1,248 proteins 0.27 s, 79 MB), with the network and writes into the database denied
   (`sandbox-exec`); 24 hits on 5 genes, **5 rows on 5 genes**: M19 (clan MJ, metallo) on AFUA_6G09650, the gliotoxin
   cluster's dipeptidase GliJ, at 97.4 % identity to MEROPS's own GliJ (M19.013), the full unit; S10 (SC, serine) on
   AFUA_6G00310, carboxypeptidase O of *A. saitoi* (S10.014) at 79.6 %; M03 (MA, metallo) on AFUA_6G08640, the
   mitochondrial intermediate peptidase of *S. cerevisiae* (M03.006) at 39.1 %; M20 (MH, metallo) on AFUA_6G09600 at
   36.0 % (carboxypeptidase Ss1, M20.008); and S09 (SC, serine) on the alpha/beta-hydrolase AFUA_6G09520 at E 3.39e-8,
   covering 7.3 % of the protein and 22.9 % of the unit, a weak partial match in the fold clan SC shares with the
   alpha/beta-hydrolases (no InterProScan member calls a peptidase domain there; T277 says `truncated_model` for its
   PF07859 domain): card T340 asked whether such a row needs a coverage floor, and the user chose one of 0.5 of the unit,
   applied by reconciliation (decision 42; the row stays, and counts at most E4: §23 items 9 and 10). Every second-best
   target was of the same family. No inhibitor unit and no S8 among the BGC genes. The ten default annotators (the others from their caches)
   took 6.7 s and left the other eleven evidence tables and the two TF tables byte-identical to T272's. *Determinism*:
   the evidence table and DIAMOND's table were byte-identical at 10, 2 and 1 CPUs, and `funsuite merops` gave the same
   table; a cached re-run took 0.5 s and wrote the same bytes. *The whole Af293 proteome* (9,823 proteins, `funsuite merops
   --fasta`): 302 proteins with a family in 1.1 s at 10 CPUs (identical at 2 CPUs), 70 families of 34 clans: serine 119,
   metallo 84, cysteine 60, threonine 19, aspartic 9, glutamic 3, mixed 1, and 7 inhibitor units (among them the
   *Aspergillus* elastase inhibitor AFUA_3G14940, I78, at 100 %); S08 5 (the kexin AFUA_4G12970 among them, KEX2-type,
   S08.070 at 56.6 %), S09 47, S10 11; 33 rows cover less than half of their unit.

9. **Non-peptidase homologues (card T477, the annotation pack of 2026-10-28, board decision 58).** A best hit whose MEROPS
   identifier is `X.9nn` (item 2) says the protein is placed in a peptidase family and is not shown to be a peptidase, and
   until T477 the annotator wrote it as any family (E3, `inhibitor` false) and reconciliation named the class `peptidase`
   from it: three Af293 proteins are an epoxide hydrolase (S33.971), an FGAM synthase (C56.972) and an acetylcholinesterase
   (S09.979), and S09 and S33 are the alpha/beta-hydrolase folds that are common tailoring enzymes in BGCs. Now the row is
   labelled `<family> non-peptidase homologue`, its qualifier `non_peptidase_homologue` is `true`, its level hint is **E4**
   and its `level_rule` says why; the qualifier is on every row (`false` for a peptidase unit and for an inhibitor unit),
   and `second_best` carries its target's own flag (the best hit decides the row: a protein whose best hit is a peptidase
   unit and whose second best a homologue is a peptidase row). Setup is a rebuild: the pre-flight refuses an installation of
   builder version 1 and names `funsuite setup --tools merops` (2 MB, seconds; `merops.faa` and `merops.dmnd` are the same
   bytes, `merops.refs.tsv` gains the key), and the annotator's cache key (builder version 2, rows version 2) searches every
   protein again. What reconciliation does with it is P16's (§6.2). *Measured* (2026-10-28, this host, the Af293 results tree
   `GCF_000002655.1` of 2026-10-23, 1,065 BGC proteins; the other annotators from their caches, MEROPS searched again with
   the rebuilt database in 2 s, base `5e4fd9b9` against the branch with the same annotators and nothing else changed):
   **5 of the 29 MEROPS best hits are non-peptidase homologues** (AFUA_4G03260 and AFUA_4G03270, S33.971, epoxide hydrolase,
   over 22.0 % and 29.5 % of the unit; AFUA_5G02720, C56.972, 97 %; AFUA_7G01180, S09.979, 94.6 %; AFUA_8G01700, S33.990,
   haloalkane dehalogenase, 41.0 %); the rebuilt library holds 465 such units (350 peptidase families, 115 inhibitor
   families). Of the 1,066 genes 11 change, each by this card: the four homologue genes whose class was `peptidase`
   (AFUA_4G03260, AFUA_4G03270, AFUA_5G02720, AFUA_7G01180) lose it, and AFUA_5G02720 and AFUA_7G01180 the role
   `other_enzymatic` (both are `unknown_conserved` at E3 by their other rows, AFUA_7G01180 with the class TCDB class 8
   accessory factor its TCDB row gives); AFUA_8G00530, whose only class source was
   an S09 family over 40.8 % of its unit, loses it (capped rows name no class); AFUA_3G13760, AFUA_6G09520, AFUA_8G00570
   and AFUA_8G01700 lose the "Other classes in its evidence: peptidase" of their summary and keep their alpha/beta-hydrolase
   class and `tailoring` role; and the two S10 carboxypeptidases AFUA_6G00310 and AFUA_5G14610 (PF00450 `competent`) rise
   from E3 to E2 (levels E2 27 to 29, E3 1,001 to 999; `other_enzymatic` 52 to 50 and `unknown_conserved` 507 to 509). The
   P1 conflict of AFUA_5G02720 (its Swiss-Prot reference of EC 6.3.5.3 against the class peptidase, EC 3.4.) goes with its
   class, which the unit tests reproduce with the real numbers; the reference rows themselves were not in this run
   (`reference_homology` needs a database rebuilt by T445's builder, which this host has not run).
10. **The M77 units and the DMATS prenyltransferases (T488, annotation pack of 2026-10-28, comparison row B09).** The pinned
    library holds four M77 units named "tryptophanyl aminopeptidase 7-DMATS / FgaPT1 / FtmPT1 / cdpNPT-type peptidase" (*A.
    fumigatus*, clan MV; `M77.001` to `M77.004`), which are the DMATS prenyltransferases themselves. A best hit to one is a
    `peptidase_family` M77 row at E3 (Af293: AFUA_2G17990, 2G18040, 3G12930, 7G00170, 8G00210, 8G00250 and 8G00620, several at
    100 % identity). The class map lists `dmats_prenyltransferase` before `peptidase`, so a gene with the Trp_DMAT domain
    (PF11991) keeps `dmats_prenyltransferase` and `scaffold_biosynthesis`, and "peptidase" is named among its other classes in
    the summary; the M77 row alone (no DMATS domain) is a peptidase. The precedence is the rule and
    `tests/test_annotation_reconcile.py` (`TestDmatsWithAnM77Row`) pins it on the real numbers; the seven Af293 genes are
    `dmats_prenyltransferase`, `scaffold_biosynthesis`, E3 in the 23 Oct tree, each with "Other classes in its evidence:
    peptidase".

## 21. The TCDB annotator (`tcdb`, T274)

The annotator `tcdb` (`src/funsuite_bgc_np/bgc_annotate/tcdb.py`) is a default one (decision 38): it names the transporter
class of every protein of the consolidated BGCs (§1; decision 41's scope) that DIAMOND finds in TCDB, the Transporter
Classification Database (https://www.tcdb.org/, the Saier Lab, UCSD). It writes evidence, never a role or a level (§3.3);
a transporter's consistency with its topology is reconciliation's (P7, T279).

1. **The snapshot** (read on 2026-10-21 from tcdb.org and its download page, `download.php`, and again on 2026-11-04). TCDB has **no numbered
   release**: the download page serves the database as it is ("The links below run scripts that extract the most recent
   information available in TCDB, so you will get the most up-to-date data every time you follow the links"). Four of its
   downloads are pinned by size and sha256 with the date they were downloaded, **2026-11-04** (T665; first **2026-10-21**, with the substrate
   table renewed on 2026-10-22 by T428), which every run records as
   the database's version (`version_source` `pinned`, §3.4). **T665 (2026-11-04):** by 2026-11-03 the family table had grown (141,797 to 142,267 bytes) and the substrate script
   answered HTTP 404 (it answered 200 on each of the four requests of 2026-11-04, with the same sorted lines each time), so a new installation (the EBC
   workstation, 2026-11-02) failed the pins. The user decided (decision 78) to re-pin the current state and recalibrate. What changed between the pins: the FASTA
   is the same file (`Last-Modified` 2025-08-04, sha256 `b0c74f910da3`); the family table has 2,301 lines (2,294), no longer has `9.B.62` (The Copper Resistance
   (CopD) Family), the only family of the FASTA whose row changed; the substrate table has 9,227 systems (9,224) and none of the 8,805
   systems of the FASTA that have substrates gained or lost one; the TC-System page names 8 classes and 57 subclasses (56). The database built from the new pins is
   byte for byte the old `tcdb.faa`, `tcdb.dmnd` and benchmark copy, and its `tcdb.refs.tsv` differs in the 29 lines of the proteins of `9.B.62` alone
   (`family_in_table` false, no family name; class `9`, so no transport vote): DIAMOND's hits are the same, and the `tcdb` annotator's cache key (the snapshot date is in it)
   moves, so a results tree searches TCDB again at its next BGC Annotate run (10 s on Af293's 1,065 proteins) and writes `db_version` 2026-11-04. The four raw files
   are kept for a Zenodo record (`zenodo-pinned-data/`, prepared by T665, published by the maintainers; setup reads it once published: card T673). Measured on 2026-10-21: the static FASTA `/public/tcdb` has
   `Last-Modified` 2025-08-04 and 24,281 records, while the home page counted 24,776 proteins and 2,294 families; the three
   tables are written by scripts at each request (no `Last-Modified`), and the substrate script writes its lines in another
   order at each request (two downloads minutes apart: the same lines, two sha256). In the Internet Archive the family table
   (`families.py`) has 20 different digests in 23 captures from 2020-10-29 to 2025-11-08 (two captures six days apart, 2023-06-02 and 2023-06-08, already differ), so TCDB changes what FunSuite
   reads every few weeks to months: when it does, setup fails saying so (card T341 asks how the pins are to be renewed).
2. **The files and the build** (setup tool `tcdb`, `tcdb_db.bootstrap_tcdb`, `FUNSUITE_TCDB_DIR`, default
   `third_party/tcdb`; DIAMOND from `funsuite-mibig-blast`, as `reference_homology`'s and `merops`'s):

   | Download (`https://www.tcdb.org/...`) | Pinned digest of | Bytes | sha256 (first 12) | What |
   |---|---|---|---|---|
   | `public/tcdb` | the file | 13,590,695 | `b0c74f910da3` | "All proteins in TCDB (FASTA format)": every protein with its accession and TC number |
   | `cgi-bin/projectv/public/families.py` | its lines, sorted | 142,267 (141,797 until T665) | `8fa8d4c66615` (`a71dbda0d09a`) | "Tab-delimited table with TC family definitions": `<family>\t<name>`, 2,301 families (2,294 until T665) |
   | `cgi-bin/substrates/getSubstrates.py` | its lines, sorted | 449,841 (449,735 until T665, 449,693 until T428: on 2026-10-22 TCDB added calcium ion and hydron to TC 2.A.106.1.7, the one line that changed) | `df89b16789fb` (`4041a02b8fa4`) | "Tab-delimited table mapping TC systems to their substrates and ChEBI IDs": `<system>\tCHEBI:<n>;<name>\|...`, 9,227 systems (9,224 until T665) |
   | `browse.php` (the TC-System page) | the class and subclass names read from it, `<id>\t<name>` lines sorted | 2,915 (2,862 until T665) | `d512fd90835c` (`91591fd93b48`) | the names of the 8 classes and 57 subclasses (56 until T665), which no table of the download page gives (the page also lists every family, which `families.py` pins already) |

   A FASTA header reads `>gnl|TC-DB|P0A334|1.A.1.1.1 Voltage-gated potassium channel OS=Streptomyces lividans ...`:
   accession, TC number of the system, description (the organism read from UniProt's `OS=` field or NCBI's trailing
   `[organism]`; an old Swiss-Prot "NAME - Organism." keeps its whole text and no organism). A TC number `V.W.X.Y.Z` reads,
   in the TC-System page's own words, V the transporter class, W the subclass, X the family ("sometimes actually a
   superfamily"), Y the subfamily and Z the substrate or range of substrates transported: so `2.A.1.2.1` is class `2`,
   subclass `2.A`, family `2.A.1` and subfamily `2.A.1.2`, and each name comes from TCDB's own table (the class and
   subclass from the TC-System page, the family from `families.py`); TCDB's tables name no subfamily, so none is named.
   What the pinned files hold that is not as the format says, each kept as TCDB wrote it and recorded in the manifest: 19
   headers with a space after the accession and 2 with a tab before the description (`>gnl|TC-DB|P00387 |5.B.1.2.11`),
   two records written twice with the same sequence (`3.A.1.157.1|OLS27678` and `|OLS27679`: kept once), one TC number of
   six components (`1.A.1.9.2.3`), seven families with proteins and no row in the family table (`1.B.162` to `1.B.167`, and `9.B.62` since T665:
   `family_in_table` false, no name), one substrate line whose id is no TC number (`1.A.165.1..1`: kept as written, it joins
   no protein) and one whose id has a space after it (`2.A.89.1.13 `), one subclass name that reads `wertwret` (`1.T`) and
   one substrate line naming a ChEBI id twice (kept once). A header in another layout, or a record named twice with two
   sequences, fails the build. The build writes `tcdb.faa` (the 24,279 proteins named `<TC number>|<accession>`, since an
   accession can stand in several systems: 119 do; normalized as §1.5), `tcdb.refs.tsv` (`<id>\t<json>`, the keys of
   `tcdb_db.METADATA_KEYS`: accession, TC number, class, subclass, family and subfamily with their names, description,
   name, organism, the system's substrates, length) and `tcdb.dmnd` (`diamond makedb`), the benchmark copy
   `tcdb_benchmark.faa` / `.dmnd` and `benchmark_excluded.tsv` (item 6), then `manifest.json` (the builder version,
   DIAMOND's version, the pins with what was downloaded, parse counts, the proteins per class, the sha256 of the FASTA and
   the metadata, every file's size); everything lands only once all of it is built, and the downloads are deleted. The
   pre-flight (`tcdb`, the annotator's `required_tools`) verifies DIAMOND, that its version is the one the manifest records (T487,
   §17 item 2) and that the manifest names this builder, this snapshot and these pins, that every file has the recorded size and that
   the benchmark copy was built from the package's leakage list; nothing is built.
3. **The search** (`TOOL_DEFAULTS["tcdb"]`, a `FIXED_SECTIONS` constant): the card's `diamond blastp --more-sensitive
   --evalue 1e-5 --max-target-seqs 10 --max-hsps 1 --outfmt 6 qseqid sseqid pident length qlen slen qstart qend sstart send
   evalue bitscore qcovhsp scovhsp --threads <CPUs>` on chunks of 500 proteins named by sequence key, each chunk with every
   CPU, under the step's time limit; DIAMOND's table is kept in `raw/tcdb/<chunk>/diamond_tcdb.tsv`. No coverage filter in
   the search: each TC level has its own.
4. **Rows** (`method` `upstream:diamond@<version>`, `tool` `DIAMOND`, `db_name` `TCDB`, `db_version` the snapshot date,
   evidence class `sequence_similarity`). A protein's **best hit** (highest bit score, then lowest E-value, then TCDB id)
   transfers what its identity and coverages reach (`TOOL_DEFAULTS["bgc_annotate"]`, the annotation pack's card A06),
   each level needing the ones before it: the **family** (`transporter_tc`, `feature_id` `2.A.1`,
   `feature_label` the family and its name) at identity >= 0.20 with query coverage >= 0.40 and target coverage >= 0.40 (the three floors
   `tcdb_family_min_identity`, `tcdb_family_min_q_coverage` and `tcdb_family_min_t_coverage`, **calibrated by T538 on held-out fungal proteins,
   item 11**: they were 0.25, 0.60 and, since T485, decision 58, comparison row B13, 0.40 for a hit to a piece of a long TCDB entry, the
   last the user's answer of 2026-10-29, decision 61, option A, kept as provisional until a calibration), **or, at an identity of at least
   0.30, whatever its coverages** (T539, the user's decision of 2026-10-29: `tcdb_family_coverage_waiver_min_identity`, item 12; the row says
   `family_floors_waived: true` and its level rule says so; the subfamily and the substrates keep their own coverages); `ROWS_VERSION` 3, and the floors
   and the waiver are in the cache key, so a cached tree searches TCDB again after a change: seconds); the **subfamily**
   (`transporter_tc`, `feature_id` `2.A.1.2`, labelled "2.A.1.2, a subfamily of 2.A.1 <name>") at identity >= 0.40 with
   query and target coverage >= 0.70, both level hint **E3** (§5: a TCDB family or subfamily without a verified site; E2
   is reconciliation's, with T277 `competent`); and the **substrates** of the hit's system, one `transporter_substrate` row
   per ChEBI id TCDB gives it (`feature_id` `CHEBI:15377`, `feature_label` TCDB's name), at identity >= 0.60 with both
   coverages >= 0.80, level hint **E4**: TCDB's substrates rarely name a fungal metabolite (drugs, sugars, ions, water).
   Each row carries the best hit's identity, coverages (DIAMOND's `qcovhsp` and `scovhsp`/100), E-value, bit score and
   positions. Qualifiers: `database`, `snapshot_date`, the hit's metadata (`ref_id`, `accession`, `tc_id` the hit's
   system, `tc_class` and `tc_class_name`, `tc_subclass` and `tc_subclass_name`, `tc_family` and `tc_family_name`,
   `family_in_table`, `tc_subfamily`, `description`, `name`, `organism`, `length`), `hit_system_substrates` (the
   substrates TCDB gives that system, named apart from a transfer), `tc_number_rule`, `tc_level`, `levels_reached`,
   `thresholds`, `level_rule`, `rank`, `best_hit_rule`, `s_start`, `s_end`, `q_length`, `s_length`, `alignment_length`,
   `targets`, `families_hit` and `other_family_hit` (every family among DIAMOND's targets), `second_best` (the next target:
   its id, accession, TC number, family, subfamily, name, organism, bit score, E-value, identity, coverages,
   `same_family`, `same_subfamily`; `null` with one target), and on a substrate row `transferred_from`. A protein whose best
   hit misses the family's thresholds gets no row (§3.3 rule 4), even when another target would reach them: one hit
   decides, as for MEROPS (§20).
5. **Coverage and wiring.** `metadata.annotator_summaries.tcdb`: the genes in scope and with a row, the genes per class,
   subclass, family (with `family_names`) and subfamily, the genes with a substrate row and per substrate, the genes
   whose targets name another family, the level hints, the thresholds, the rows per feature type, and `diamond`
   (version, options, snapshot date, `benchmark`, proteins searched now and from the cache, hits now, proteins with hits and
   with hits below the family's thresholds now, wall time). One tool run, `DIAMOND`, with the database `TCDB` (version the
   snapshot date, `pinned`, the sha256 of the pinned FASTA). The cache key holds DIAMOND's version, the options, the
   snapshot date and every pin, the sha256 of the FASTA and metadata built, the thresholds, `benchmark`, the builder
   version and this module's rows version; a re-run with nothing changed runs no DIAMOND and writes the same bytes. No BGC
   Mining tool and no other annotator's run is read, so every Snakemake run, CLI run and web job has it; `tcdb` is
   pre-flighted before BGC Mining in a web job, whose `metadata.parameters.bgc_annotate.tcdb` records the snapshot date,
   the FASTA's URL and sha256 and the options (the thresholds are the `tcdb_*` entries of `thresholds`). The standalone
   `funsuite tcdb` (Snakemake adapter `tcdb`, `timeouts.tcdb`) searches a sample's BGC proteins, writing `<sample>/tcdb/`
   (`tcdb.tsv`: one line per protein with a TC family, its locus tags and BGCs, class, subclass, family and their names, the
   subfamily when reached, the hit's system, the levels reached, the substrates transferred, the hit, identity, coverages,
   E-value, bit score, positions, the second-best system and the families hit; `tcdb.json`; DIAMOND's table in `raw/`), or
   the proteins of `--fasta` into `--output`; `--benchmark` searches the benchmark copy.
6. **Benchmark mode** (§5 rule 5; T282 drives it: `Tcdb.benchmark`, `funsuite tcdb --benchmark`, the adapter's
   `config["benchmark"]`; the step itself never sets it). The benchmark copy leaves out the TCDB proteins the gold set's
   leakage list names (`resources/refhits/leakage.tsv`, T270's, read through `refhits_db`: the same sequence key, or one of
   its accessions among the protein's) and the proteins DIAMOND aligns to one of them at >= 95 % identity (a search of
   TCDB with the search's options and every target, `--max-target-seqs 0`), each named in `benchmark_excluded.tsv`, as
   `reference_homology`'s databases do (§17). Measured on the pinned snapshot: none of the 167 leakage proteins is a TCDB
   protein, by sequence key or accession, so the benchmark copy holds all 24,279 (the manifest names the 167 as
   `leakage_not_found`); searched against TCDB with the same options, the 166 distinct leakage sequences (read from T270's
   reference databases) give 1,588 hits from 57 of them and none at 95 % identity or more (the closest, 69.1 %, a tubulin
   of `8.A.173.1.2`), so no neighbour would be left out either.
7. **Licence.** tcdb.org states one licence, in the footer of every page (the home, download, FAQ, About and help pages,
   read 2026-10-21): "The text of this website is available for modification and reuse under the terms of the Creative
   Commons Attribution-Sharealike 3.0 Unported License and the GNU Free Documentation License". The downloads carry no
   header of their own, and the TCDB 2021 update (Nucleic Acids Res. 49:D461, an open-access article under CC BY 4.0) calls
   TCDB "a freely accessible reference resource" and gives tcdb.org as its data availability. Nothing forbids downloading
   and using the files (the download page exists for it), and read as the site's terms, CC BY-SA 3.0 lets them be reused and
   shared with attribution under the same licence: setup downloads them, and the test fixture (`tests/fixtures/annotation/
   tcdb/`) holds 91 records of the FASTA, 12 family lines, 71 substrate lines and 66 lines of the TC-System page, unchanged,
   with the attribution in its README and `NOTICE`. Whether the footer covers the data as well as the text is TCDB's to say:
   flagged for decision 13's review. Cite Saier et al. 2021 (Nucleic Acids Res. 49:D461-D467, doi:10.1093/nar/gkaa1004),
   the first reference of the TCDB home page.
8. **Measured** (2026-10-21, this host: Apple M5, 10 CPUs, DIAMOND 2.2.8). *Setup*: the four downloads (14.9 MB; 17 s of
   the 23 s are the substrate script's answer) parsed and built in 23 s at 141 MB: 24,279 proteins of 19,217 systems and
   1,548 families (class 1 7,109, 2 4,844, 3 5,168, 4 477, 5 266, 8 2,187, 9 4,228), 8,805 systems with substrates; 58 MB
   installed (the benchmark copy is half of it). *Run*, on Af293 chromosome 6 (`NC_007199.1`, T273's tree, 9 BGCs, 177
   proteins, one chunk): 1.7 s for `funsuite bgc-annotate --annotators tcdb` (DIAMOND alone on the 177 proteins 1.0 s, 130
   MB), with the network and writes into the database denied (`sandbox-exec`); 251 hits on 41 genes, **26 rows on 19 genes**
   (25 `transporter_tc`, 1 `transporter_substrate`); 22 genes with hits below the family's thresholds. Families: MFS
   `2.A.1` on six genes, among them the gliotoxin cluster's efflux pump GliA (AFUA_6G09710), the one MFS that reaches a
   subfamily, `2.A.1.3` (DHA2), at 47.2 % (best hit an *Alternaria alternata* MFS, `2.A.1.3.79`); ABC `3.A.1` with
   subfamily `3.A.1.201` (ABC-B, MDR) on AFUA_6G03470 at 43.9 % to *A. fumigatus* Mdr1; the P-type ATPase `3.A.3` with
   `3.A.3.2` (55.2 %), the aquaporin `1.A.8` with `1.A.8.9` and its system's water (77.5 %: the only substrate row), the
   APC permease `2.A.3`, the ZIP `2.A.5`, the RTA1-like LTE `9.A.26` with `9.A.26.1`, the fungal-rhodopsin 7DCP
   `9.B.313`; and, on six proteins with no transmembrane helix (§7): `1.A.115` (the pore-forming Ayr1 reductase family) on
   two SDR oxidoreductases, `9.A.48` on a GRASP, `8.A.11` with `8.A.11.1` on an FKBP, `4.C.1` (acyl-CoA ligases) on a
   4-coumarate-CoA ligase, and `2.A.57` on a P450 (AFUA_6G09760) whose best hit, `2.A.57.3.3|OXN28687` (746 residues), is
   a TCDB entry that carries a P450 region (query coverage 0.935, target 0.568): what the card's thresholds let through, for
   P7 and T282 (card T342; since decision 42 the five in a class that counts as transport, all but the FKBP, are P7
   conflicts, and none of the six is a transporter, §23 item 10). The eleven default annotators (the others from
   their caches) took 5.5 s and left the other twelve evidence tables and the two TF tables byte-identical to T273's.
   *Determinism*: the evidence table and DIAMOND's table were byte-identical at 10, 2 and 1 CPUs (1.7, 3.3 and 5.7
   s), DIAMOND run alone wrote the same lines, and `funsuite tcdb` the same table; a cached re-run took 0.5 s and
   wrote the same bytes. *The whole Af293 proteome* (9,823
   proteins, `funsuite tcdb --fasta`): 1,543 proteins with a TC family, 563 with a subfamily and 127 with substrates in 3.1
   s at 10 CPUs (DIAMOND alone 2.4 s, 198 MB; identical at 2 CPUs, 8.3 s); classes 2: 563, 3: 289, 1: 241, 9: 211, 8: 186,
   4: 38, 5: 15; MFS `2.A.1` 281 (DHA1 `2.A.1.2` 19, DHA2 `2.A.1.3` 10 at the subfamily's thresholds, of 62 and 26 whose
   best hit is in them), ABC `3.A.1` 55 (ABC-G/PDR `3.A.1.205` 12, ABC-B `3.A.1.201` 5, ABC-C `3.A.1.208` 3, of 13, 11
   and 12); among the substrate rows the azoles of *A. fumigatus*'s PDR transporters (`3.A.1.205.32`, *Trichophyton* MDR3:
   itraconazole, voriconazole) and the drugs of AtrB (`3.A.1.205.7`); Mdr1 (AFUA_5G06070) and AtrF (AFUA_6G04360) are
   *A. fumigatus* proteins of TCDB (99.9 and 100 %). FUM19 of the fumonisin cluster of *Gibberella moniliformis* (`3.A.1.208.40`) is
   the best hit of AFUA_5G00340 at 41.1 %, an ABC-C subfamily without its substrates.
9. **Not done.** TCDB's other downloads are not read: the superfamily table (`listSuperfamilies.py`, whose superfamily of
   `3.A.1.1.1` reads "ArsA ATPase (ArsA) Superfamily"), the accession, RefSeq, GO, PDB and Pfam mappings, and `tcDoms`
   (precomputed domains). The TC system itself (`2.A.1.2.1`, the transporter) gives no row: the card names the family, the
   subfamily and the substrates. Which TC families are not transporters (enzymes and accessory proteins TCDB counts as
   transport-related) is reconciliation's to weigh with the topology: P7 at the family level (decision 42, card T342's
   option A), so a TCDB family counts as transport only with a membrane segment; no annotator change.

10. **Transporter calls: a subject-coverage floor, a capped call when no TM source ran, TCDB class 9 as putative** (card T485,
    board decision 58, comparison rows B13, B15, B16, B17; policies 1.18.0, class map 1.4.0, vocabulary 1.11.0). (1) The family
    needs `tcdb_family_min_t_coverage` (0.40, the *R. edulis* report's floor on the subject; kept by the user as provisional until T282
    calibrates it, board decision 61, card T523) beside identity
    0.25 and query coverage 0.60 (item 4; card T538, item 11, then calibrated the three floors: 0.20, 0.40 and 0.40; T539, item 12, then took TCDB class 9 out of the transport vote: the package's data lists no putative class, so `tcdb_putative_transport_system` matches nothing until `putative_classes: ["9"]` restores it); `ROWS_VERSION` was 2 (3 since T539), so the cache key moves and a cached tree runs the TCDB search
    again (seconds: DIAMOND against 24,279 proteins; no other annotator is touched). (2) and (3) are reconciliation's, §6.2 P7 and
    §23: the family rows of a membrane class count at most E4 where no TM source ran (flag `tm_unchecked`) and the family rows of
    class 9 always (`tcdb_putative_transport_system`); a TC subfamily is not capped. The `transporter_tc` rows are unchanged by the two caps.
    *Measured* (Af293 `GCF_000002655.1`, 1,066 genes, 53 BGCs, the tree of the previous cards re-reconciled from its caches with
    no tool searching but TCDB; base `round14-tip` against T485, the host's DeepTMHMM2 rows): six genes lose their only TC row
    to the floor (`AFUA_3G02740` 8.A.104 at 0.176 of the TCDB protein, `AFUA_3G03295` 1.A.7 at 0.201, `AFUA_4G11250` 2.A.53 at 0.383,
    `AFUA_4G14440` 4.C.1 at 0.244, `AFUA_4G14740` 1.A.9 at 0.320, `AFUA_5G10140` 2.A.1 at 0.346; 171 genes with a TC row become
    165, 220 rows 214); four P7 conflicts go with them (55 to 51) and the class `tcdb_accessory_factor` of `AFUA_3G02740` and the subclass of
    the MFS `AFUA_5G10140` (its class comes from its Pfam domain); no role or level changes. Of the 16 genes with a class 9 row, the
    12 that were `transport` through `tcdb_transport_system` are now `tcdb_putative_transport_system`: the 3 that reach a TC subfamily
    (`AFUA_3G02585` 9.B.36.14, `AFUA_5G10250` 9.B.230.1, `AFUA_6G09550` 9.A.26.1) keep E3 `transport`, the other 9 (`AFUA_2G17890`,
    `AFUA_3G01430`, `AFUA_3G03310`, `AFUA_3G13810`, `AFUA_3G15100`, `AFUA_4G14640`, `AFUA_5G02650`, `AFUA_6G13800`, `AFUA_8G00590`)
    become `unknown_conserved` with the class named; their gene level stays E3, because the genes' other rows (PANTHER, eggNOG,
    InterPro) reach it, so the class and its role are what the cap lowers (`transport` 106 to 97 genes, `unknown_conserved` 505 to 514,
    the levels unchanged); the four class 9 genes of other classes (`AFUA_3G13610` medium-chain dehydrogenase, `AFUA_5G12820`
    peptidase, `AFUA_4G12060` and `AFUA_6G08620` with a P7 conflict) do not change, and `AFUA_8G00590` loses a P17 conflict
    (EC 1.14.19.18 was refused because it agrees with no class the gene reaches at E3 or stronger, and `tcdb_transport_system` at E3 was
    one; the putative class is at E4, so P17's veto no longer reads it and the EC is accepted). Run with no TM source (DeepTMHMM2 and Phobius removed
    from the tool runs of the same rows, in process): 150 genes carry `tm_unchecked` and 35 genes change class, role, level or subclass:
    12 genes with 1 to 12 helices fall from `transport` to `unknown_conserved` (a TC family is all that names them, now at E4), 19 lose their P7
    conflict, since nothing is checked (the 51 conflicts of 43 genes become 1), and name a TCDB class again (5 of them `transport`), 4 change a
    label; `transport` 97 to 93 genes. With the switch off the same run flags none and 23 genes differ from the run that had a TM
    source (T279's behaviour). *The P450 of the card's acceptance,
    `AFUA_6G09760`, keeps its `2.A.57` row* : its best hit covers 0.568 of the TCDB fusion entry, above the card's floor of 0.40
    (the base and the branch give it the same row, `cytochrome_p450`, `tailoring`, one P7 conflict); the floor that would drop it
    is above 0.568, and the Af293 distribution says what each floor costs: a floor of 0.50 would drop 6 more family rows
    and 0.60 20 more (the 6 included), among them the 2.A.57 hits of the 11 P450s (0.465 to 0.578) but also real transporters (the 12-helix
    MFS `AFUA_6G06730` at 0.423, the ABC `AFUA_3G03430` at 0.577); **the user chose (2026-10-29, decision 61, option A) to keep 0.40,
    provisional until a calibration** (T538, item 11, confirmed 0.40 and lowered the other two floors), so `AFUA_6G09760` keeps its row and the card's first acceptance line stays unmet by his decision
    (his new transporter rule is card T522's, not this one's). B15's SDRs
    (1.A.115) keep `short_chain_dehydrogenase`/`tailoring` with a TM source that saw no helix (a P7 conflict) and with none (the family
    is capped and flagged), pinned by `tests/test_annotation_reconcile.py::TestP7TransporterCaps`.

11. **The three family floors, calibrated on held-out fungal proteins** (card T538, the transporter part of T282; user's priority of
    2026-10-29, "don't miss this transporter": `AFUA_6G00440`; `bgc_annotate/tcdb_calibration.py`, `resources/tcdb/floor_calibration.json`,
    `tests/benchmark/tcdb_floor_calibration.py`, `tests/test_tcdb_floor_calibration.py`; no policies, class-map or vocabulary change, the rows'
    rules are those of `ROWS_VERSION` 2). **Why.** Since T522 a gene gets the role `transport` only with a TCDB call and a transmembrane
    segment, so a real transporter whose best TCDB hit misses a floor loses its role: the cation diffusion facilitator `AFUA_6G00440` (521
    residues, best hit `2.A.4.5.5` at identity 0.388 over 54.7 % of the protein and 72.8 % of the TCDB entry) missed the query-coverage
    floor of 0.60. The floors (0.25, 0.60, and T485's 0.40, kept as provisional by the user) had never been measured.
    **Gold set** (`tests/benchmark/tcdb_floor_calibration.py`, which reads the pinned Swiss-Prot Fungi 2026_03 and Gene Ontology 2026-08-05
    files, size and sha256 checked, and downloads nothing at run time; the record keeps the accession lists and their sha256): reviewed fungal
    entries, no fragment, of at least 50 residues. *Positives* (622): 444 with a `DR TCDB` cross-reference to a TC number of subclass 1.A,
    1.B, 2.A or 3.A in a family that is not protein or RNA machinery (TCDB's family name says Sec, Tim/Tom, peroxisomal importer, ESCRT,
    TREX, ER insertion and the like: 143 more proteins, a stratum of their own), and 178 with no TCDB cross-reference and a GO term below
    *transporter activity* or *transmembrane transport* with an experimental evidence code (so not in TCDB, like a protein of a new
    genome); 62 are Pezizomycotina. *Negatives* (5,290; 2,146 Pezizomycotina, 689 with a transmembrane helix, 1,190 "part of the gene
    cluster" enzymes): an experimentally evidenced non-transport function (an EC number or catalytic-activity comment with ECO:0000269, or a
    GO function below catalytic activity, transcription regulator activity or structural molecule activity) and no sign of transport
    anywhere (no TCDB cross-reference, no GO term below transport, no transport keyword, no EC class 7, no transport word in the name).
    *The target clade's recall* adds 484 reviewed Pezizomycotina entries Swiss-Prot curated as transporters by similarity (a transport
    keyword, a GO transport term of any evidence and a transmembrane helix; labels that are homology-based, so a stratum in no count of the
    gate), because the BGC genes come from this clade and it has only 62 experimentally evidenced or TCDB-listed positives: 543 known
    transporters with a helix in all (59 + 484). **Hold-out.** Each protein is searched against the whole pinned TCDB with the annotator's own
    DIAMOND options (`--more-sensitive --evalue 1e-5 --max-hsps 1`, DIAMOND 2.2.8) but 50 targets; every target that is one of its own
    accessions or aligns to it at >= 95 % identity (T282's neighbour rule, `refhits_db.BENCHMARK_NEIGHBOUR_MIN_PIDENT`) is dropped, the first
    ten left are the hits and the best of them (item 4's rule) decides; the "own accession only" and ">= 80 %" hold-outs choose the same floors.
    **Measurement.** A protein is *called* when its best hit reaches the three floors and is of a TC class the class map counts as transport (1 to
    5 and 9). The grid is identity 0.15-0.40 x query coverage 0.20-0.70 x target coverage 0, 0.2-0.8 (288 points; the record keeps every
    point's counts); intervals are Wilson's, and for the shortlist a bootstrap over clusters of the proteins (single linkage at >= 40 %
    identity and 60 % coverage of both, so a family of 100 yeast paralogues is one unit; 2,000 resamples). **The rule** (the user's priority
    as a computation, `tcdb_calibration.choose`): among the points that call a TC family for at least 99 % of the known transporters of the
    target clade, the one with the highest precision of the end-to-end call (a TC family is called AND the protein has a transmembrane helix:
    P7's check and T522's rule; helices are Swiss-Prot's `FT TRANSMEM`, a stand-in for DeepTMHMM2's call) over the experimentally evidenced
    gold set; within 0.005 of that precision, the highest recall, then the highest floors. **Result: identity 0.20, query coverage 0.40,
    target coverage 0.40** (the first two lowered, the third confirmed). Over the gold set, provisional floors -> chosen (bootstrap 95 %
    intervals): recall of the known Pezizomycotina transporters 0.949 [0.907, 0.974] -> **0.993** [0.984, 0.999] (+0.044 [+0.020, +0.083];
    the experimentally evidenced ones 58 of 59 at both points, the curated ones 94.4 % -> 99.4 %); sensitivity of the end-to-end call 0.897 ->
    0.943 (+0.046 [+0.029, +0.067]); sensitivity of the TC call 0.850 -> 0.905; specificity 0.931 -> 0.898 (-0.033 [-0.041, -0.025]); precision
    of the end-to-end call 0.790 -> 0.726 (-0.064 [-0.090, -0.040]); false calls among the 5,290 negatives 365 -> 540, among those with a
    helix 133 -> 199. The TC family a called TCDB-listed protein gets is right for 99.0 % (414 of 418; an upper bound, TCDB classifies its
    entries by their similarity to one another). **The cost is real and is stated**: 18.7 % of the false calls are TCDB's `2.A.57`
    (its ENT entries include a P450 fusion), 14.8 % the nuclear pore `1.I.1`, 10.7 % the Ayr1 reductase `1.A.115`, then `4.C.1`, `5.B.14`,
    `4.D.1`, `2.A.108`, `3.A.16`: families that hold enzymes or components of machinery, which no floor removes (card T539 took them out of the transport vote: item 12) and which the class
    map's domain classes mostly keep from becoming a transport role (item 10). **What the data do not settle**: the target-coverage floor
    (0, 0.4 and 0.5 win in 36 %, 32 % and 24 % of the resamples; the exact point in 25 %, identity 0.20 in 87 %, query coverage 0.40 in
    74 %); the rule's choice for other recall targets is in the record's `frontier` (0.95: 0.20/0.40/0.60; 0.97: 0.25/0.40/0.50; 0.98:
    0.20/0.50/0.50; 0.995: 0.20/0.40/0), so a reader who wants more precision reads it there. **The first draft of the rule**, the highest
    end-to-end sensitivity over the pooled gold set with the precision within 0.02 of the provisional floors', chooses 0.20/0.40/**0.60**
    (precision 0.857): a target-coverage floor of 0.60 removes the P450 fusion hits (their coverage is 0.55 to 0.58) but gives the known
    Pezizomycotina transporters no gain (recall 0.950) and, on Af293, loses four real transporters (below); the yeast-heavy positives do not
    show it, which is why the target clade's recall is the rule. **Not calibrated**: the subfamily floors (identity 0.40, both coverages 0.70:
    the subfamily is right for about 99 % of the TCDB-listed proteins that reach it at every setting from identity 0.30 to 0.60, so only the
    false calls vary: 51 negatives reach it at the current floors, 247 at identity 0.30 and coverage 0.50) and the substrate floors (no gold
    set of the substrates of fungal transporters independent of TCDB); both stay T282's. **Af293** (`GCF_000002655.1`, the tree of T468 re-reconciled
    on its caches by this branch, TCDB searched again, nothing else run; the base is `main` with T522): genes with a TC family row 165 -> 193,
    rows 230 -> 258 (the TC rows 214 -> 242), 28 genes gain one and none loses one (two floors are lowered and the third is unchanged, so the
    new rows are a superset); `transport` genes **89 -> 98**, none lost, no level changes, `transport_role_withheld` 8 -> 4, P7 conflicts 51 -> 66
    (the new TC rows on proteins with no helix). Of the 8 genes T522 left without the role, 4 are back: `AFUA_6G00440` (CDF `2.A.4`),
    `AFUA_3G02610` and `AFUA_4G01480` (MFS, `2.A.1`, identity 0.22 to 0.23 over 87 % and 99 % of the protein) and `AFUA_7G00220` (MFS); the
    other four stay out (`AFUA_3G15300` has no TCDB hit, `AFUA_4G00260` and `AFUA_8G00140` cover 30 % of the protein, `AFUA_5G10140` is
    71 % identical over 80 % of the protein but covers 34.6 % of a long TCDB entry). Five more genes gain `transport`: the threonine/serine
    exporter `AFUA_3G01440` (`2.A.79`, 10 helices; real), the Mpv17/PMP22 protein `AFUA_1G10340` (`1.A.126`; unclear), and three that are no solute
    transporters, two TCDB class 5 "transmembrane electron carriers" (`AFUA_2G01270`, an NADPH oxidase / ferric reductase, and
    `AFUA_5G10060`, a cytochrome b5 reductase, both `5.B.1`) and a sulfatase (`AFUA_2G17610`, `2.A.127`): the class map counts TCDB classes
    1 to 5 as transport, and class 5 and the enzyme-holding families were card T539's (item 12: the three lose the role). A floor of 0.60 on the target coverage would lose
    `AFUA_3G03430` (ABC, 12 helices), `AFUA_6G06730`, `AFUA_8G02460` and `AFUA_8G06410` (MFS, 12 helices) and 0.50 `AFUA_6G06730`.
    **Not verified**: DeepTMHMM2 and the domain classes stand in the gold set for Swiss-Prot's `FT TRANSMEM` and the class map's
    precedence (the pooled precision is a lower bound of the pipeline's); the gene-level effect is that of one genome; no web render
    (a threshold of the rows). Re-run: `python tests/benchmark/tcdb_floor_calibration.py --swissprot uniprot_sprot_fungi.dat.gz --go-obo
    go-basic.obo --work <dir> --af293-tree <results tree> --write-record` with `FUNSUITE_MIBIG_BLAST_ENV` and `FUNSUITE_TCDB_DIR` set; after
    a TCDB snapshot change or another rule the record and `TOOL_DEFAULTS` are changed together (the test fails until they agree).

12. **Which TCDB calls count as transport, and the identity waiver of the coverage floors** (card T539, the user's decision of 2026-10-29, options A and B
    together; `bgc_annotate/tcdb_transport.py`, `resources/tcdb/transport_calls.yaml` (the data, `curation_status: proposed`),
    `resources/tcdb/transport_call_calibration.json` (the record), `tests/benchmark/tcdb_transport_calls.py`, `tests/test_tcdb_transport_calls.py`; policies 1.29.0,
    class map 1.6.0, no vocabulary change; the rows' rules are those of `ROWS_VERSION` 3). **Why.** T538's floors left two kinds of error that no floor separates
    (item 11): TCDB families and entries that hold enzymes or machinery (540 of the 5,290 gold negatives get a TC family of a transport class, 199 of the 689 with a
    helix), and a real transporter lost to a coverage floor at a high identity (`AFUA_5G10140`: 70.9 % identical over 80.3 % of the protein, 34.6 % of the long TCDB
    entry `2.A.1.3.68`). **A. What counts as transport.** A TCDB row **casts a transport vote** only when its TC number is in the solute-transport subclasses **1.A, 1.B,
    2.A or 3.A** and not on the list. Out by subclass (the user's words): 1.C pore-forming toxins, 1.I the nuclear pore, 3.D the respiratory complexes, class 4
    group translocators and class 5 transmembrane electron carriers; and, since the user's rule says "only", every other subclass, **TCDB class 9 included**
    (T485 made it the putative class `tcdb_putative_transport_system`; the measurement below puts its calls at 2 true to 57 false with a helix, so the package's data lists no
    putative class: `putative_classes: []`, and `["9"]` restores T485 exactly) and class 8 (accessory factors, which never voted). **The list** (the families and
    TCDB entries, the protein DIAMOND's best hit names, `ref_id` `<TC number>|<accession>`, of the solute subclasses that hold enzymes or machinery; each with
    its `reason` and `measured` block in the data, `curation_status: proposed`: the principal investigator reviews it) has three bases and a stated rule for each
    (`tcdb_transport.py`): (1) **`machinery_name`**: the 20 families whose TCDB name says they move, insert or sort proteins or RNA, or build the complexes that do
    (T538's machinery stratum: Sec, Tim/Tom, the peroxisomal importer, ESCRT-III, TREX, the ER insertion and retrotranslocation complexes, the i-AAA protease, `1.A.101` Pex11
    ...), solutes they are not; (2) **`enzyme_named_entries`**: the families at least half of whose TCDB entries have a name that ends an enzyme name (`-ase`,
    `synthase`) and no word of transport and at most 10 % of which say transport (5 or more entries; TCDB's own tables, independent of the gold set), 5 families:
    `1.A.115` the Ayr1 reductase family (3 of its 5 entries are SDR oxidoreductases), `2.A.127` the "Enterobacterial Cardiolipin Transporter" family (10 of 17 entries
    are PAP2 phosphatases and LTA synthases: the sulfatase `AFUA_2G17610`'s family), `2.A.50` the MBOAT acyltransferases, `1.A.54` presenilin (signal peptide
    peptidases) and `1.B.84` OMPLA (a phospholipase); (3) **`false_calls`**: a unit (an entry or a family) with at least **5** held-out gold proteins called through it that are
    gold negatives and at least **three in four** of the proteins it calls are, a family only when its false calls come from two or more of its TCDB systems (the family
    itself holds the enzymes), else its entries alone, so a family of real transporters keeps its other entries: `2.A.57.3.3|OXN28687` (an *A. fumigatus* protein
    TCDB lists in the ENT family: 101 of 101 calls are cytochrome P450s, 88 with a helix; its family's real transporters, `2.A.57.5.3` BTN1 and the others, keep the
    vote), `2.A.108.1.7|Q1P9T1` (the Fet3 multicopper oxidase of an iron-uptake system: 7 of 8 calls are laccases) and `3.A.23.6.1|B3ET62` (a glyceraldehyde-3-phosphate
    dehydrogenase TCDB lists in a type VI secretion system: 6 of 6). **Measured on T538's gold set and hold-out** (5,912 reviewed fungal proteins, the pinned
    Swiss-Prot Fungi 2026_03; floors 0.20, 0.40, 0.40; the record keeps every number; intervals are cluster-bootstrap 95 %, 2,000 resamples; end to end = a TC call
    AND a transmembrane helix): T538's call (any class the class map counted as transport) -> subclasses only -> subclasses with the list: false calls with a helix 199 ->
    110 -> **8**; end-to-end precision 0.727 [0.662, 0.782] -> 0.826 [0.763, 0.879] -> **0.985 [0.969, 0.997]** (+0.259 [+0.204, +0.321] against T538);
    end-to-end sensitivity 0.943 [0.918, 0.962] -> 0.929 -> **0.925 [0.897, 0.948]** (-0.018 [-0.030, -0.008]: of the 10 gold transporters with a helix it gives up, 2 hit class 9, 6 other non-solute subclasses and 2 the list); the TCDB-listed transporters of the target clade keep their
    call (34 of 35 before and after). **What the decision costs, stated**: T538's recall of the known Pezizomycotina transporters (543, 484 curated by similarity)
    falls from 0.993 to **0.866**, because 46 of them are subunits of the respiratory complexes (3.D: cytochrome b, cytochrome c oxidase, NADH-ubiquinone
    oxidoreductase), 13 are autophagy and ER-mitochondria tether proteins (9.A), 9 are protein-import translocase subunits (the machinery families) and 1 is a fatty-acid
    group translocase (4.C): proteins the user's decision says are no solute transport system, which T538's keyword-and-GO definition of "transporter" had counted.
    **The list generalises** (a 5-fold cross-validation over the protein clusters: the list derived without a fold and applied to it): end-to-end false calls 96 -> 8
    and precision 0.844 -> 0.985 out of fold, sensitivity 0.927 -> 0.922, the same as in sample; a looser threshold (3 false calls) lists 6 units, cuts the in-sample false
    calls from 8 to 4 and cuts none out of fold (8), a stricter one (8 false calls, 1 unit) leaves them where they are (8): the threshold is not what the
    result rests on. **B. The identity waiver.** `tcdb_family_coverage_waiver_min_identity` (**0.30**, `tcdb_family_coverage_waiver` true; `TOOL_DEFAULTS["bgc_annotate"]`):
    a best hit at an identity of at least X gets its TC family whatever its query and target coverage (the identity floor 0.20 is never waived; the subfamily and substrate
    levels keep their own coverages, so a waived hit reaches only the family), and the row says `family_floors_waived: true` and its level rule says so
    (`ROWS_VERSION` 3; the two numbers are in the cache key, so a cached tree searches TCDB again: seconds). **The rule for X** (`tcdb_transport.choose_waiver`, T538's
    spirit): among the identities of a grid 0.20, 0.25 ... 0.80 whose end-to-end precision, over the gold set with A's list applied, is within 0.005 of the precision
    without the waiver, the one that calls the most transporters ("do not miss one"), then the highest; no waiver when none calls more. **Result: 0.30.** End-to-end true
    calls 520 -> 533 (+13: sensitivity +2.3 points [+1.1, +3.7]) for 8 -> 10 false calls (precision 0.985 -> 0.982, -0.3 points [-0.9, +0.04]); 0.25 and 0.20 gain 6
    more and cost more precision than the tie allows (-0.6 and -0.8 points), 0.35 gains 8 for -0.15 points, 0.40 gains 4; **the data determine X within 0.25 to 0.35**
    (the rule picks 0.25, 0.30 and 0.35 in 39 %, 37 % and 20 % of the bootstrap resamples) and the gain is small whichever is chosen. The rule
    chooses 0.30 under the two other hold-outs too (own accessions only, >= 80 %). Both floors are waived because the transporters gained fail both (`P0CD90`, an aquaporin, at
    89.8 % identity over 33 % of itself and 21 % of its entry, `P50537` at 94.1 % over 39 % and 8 %): waiving one floor only gains +5 (target coverage) or +3 (query coverage)
    against +13. The waiver mints a TC
    family row for any hit at that identity, so **reconciliation ignores a waived row whose hit casts no transport vote** (a toxin, a group translocator, a listed
    entry: on Af293 the waiver at 0.30 adds a family row to 38 genes and only 8 of them are transport calls), and the summary says so; a waived row that votes is the evidence
    it is (E3). **Where each part lives.** Reconciliation asks the data once per protein (`TransportRules.verdict`, written on its own view of each `transporter_tc` row as
    `tcdb_transport_vote`, `tcdb_transport_basis`, `tcdb_transport_reason`; the evidence rows are unchanged, so a change of the list needs no search and moves
    `reconciliation_version`), and everything reads that one vote: the class map's `tcdb_transport_system`, `mfs_transporter`, `abc_transporter` and `p_type_atpase`
    (and their `subclass`), P7's mismatch check, caps and the TCDB vote of `transport_role.votes`, which T540's "ConTP and TCDB together with the topology unknown" rule uses
    too, ConTP's own vote (a called row is judged by its nearest TC prototype through the same data, `prototype_verdict`: the user's agreement of 2026-10-29) and the BGC summary's TC families. A row that casts no vote stays evidence (it keeps its level) and gives no transport class, no vote, no P7 mismatch and no cap; the
    summary says "TC family 5.B.1 gives no transport class or vote: TCDB subclass 5.B (Transmembrane Electron Carriers) names no solute transport system (only 1.A, 1.B,
    2.A, 3.A do) (P7, card T539)". **Af293** (`GCF_000002655.1`, 1,066 genes, 53 BGCs; the cached tree of T540 and T437 re-run against current main `64d8d4a3` (policies 1.28.0) with only the
    reference homology (main's cache key moved), p450 and tcdb searched again, no other annotator touched; base main, branch this card): `transport` genes **102 -> 94** (nine lose it,
    one gains it; `unknown_conserved` 509 -> 517), **P7 conflicts 66 -> 14**, genes with a TC family row 193 -> 231 (the waiver's 38 genes, of which 8 are transport calls and
    30 are ignored by reconciliation), 77 genes change something. *The three false roles T538 found lose it*: `AFUA_2G01270` and `AFUA_5G10060` (5.B.1, electron carriers:
    the class `tcdb_transport_system` and the subclass go, the E3 row stays) and `AFUA_2G17610` (the sulfatase, 2.A.127: the list). Six more lose it: `AFUA_1G17270` (5.B.1, the
    ferric reductase component B), `AFUA_3G13650` (5.B.2), `AFUA_5G14940` (5.B.1) and the three class 9 genes that reached a TC subfamily and kept the role under T485,
    `AFUA_3G02585` (9.B.36.14), `AFUA_5G10250` (9.B.230.1) and `AFUA_6G09550` (9.A.26.1), whose class `tcdb_putative_transport_system` goes with class 9 (the other ten genes of
    that class lose only the class name; they had no role). *One gains it*: `AFUA_2G17475` (9 helices; 31.3 % identical over 49.8 % of itself and 33.1 % of a `1.A.131`
    "putative TRP-like channel" entry: it rests on the waiver, and is not verified as a transporter). *The MFS transporters the waiver was for keep the role*:
    `AFUA_5G10140` (70.9 % over 80.3 % of itself and 34.6 % of `2.A.1.3.68`) and `AFUA_8G00140` (32.1 %, 11 helices) have `transport` on main already, through T540's Pfam and
    ConTP votes; the waiver gives each its own TCDB family row (`2.A.1`, so the subclass `2.A.1` and a TCDB call). Two genes go from E3 to E1 (`AFUA_1G17270`, `AFUA_8G00590`: their
    characterized reference was class-inconsistent with the wrong transport class, P1 and P17 conflicts, and is E1 again; `e1_without_integrity_check` +3). The waiver's voting rows on
    five soluble proteins (`AFUA_4G11250`, `AFUA_4G14740`, `AFUA_4G14760`, `AFUA_5G02580`, `AFUA_6G08570`) are new P7 conflicts (a transport family on a protein with no helix) and change no
    role or level. *ConTP and the subclass restriction* (the user agreed on 2026-10-29: a ConTP call votes through the same data, by its nearest TC prototype, `TransportRules.prototype_verdict`): ConTP called
    154 Af293 proteins; 20 have a nearest prototype of TCDB class 1 to 5 in a non-solute subclass (4.C x7, 1.I x3, 3.D x2, 4.D x2, 4.F x2, 5.B, 1.C, 1.F, 1.Q: adenylate-forming enzymes,
    glycosyltransferases, UbiA prenyltransferases, nuclear pore proteins) and now cast no vote; none of them had the role `transport` or a transport flag (ConTP creates no role; the one gene whose
    summary names ConTP as a vote, `AFUA_3G15300`, is a 2.A.1.2 prototype), and re-running reconciliation alone on the same rows changes no Af293 gene.  **Not verified**: the target clade's labels are keyword- and GO-based (a stratum), Swiss-Prot's `FT TRANSMEM` and
    DeepTMHMM2 stand for each other, the list is measured on the same negatives it is derived from (the cross-validation above is the out-of-sample number), and the gene-level
    effect is one genome; no web render (nothing in the web changed). Re-run: `python tests/benchmark/tcdb_transport_calls.py --swissprot uniprot_sprot_fungi.dat.gz --go-obo go-basic.obo
    --work <dir> --af293-tree <results tree> --write-record` with `FUNSUITE_MIBIG_BLAST_ENV` and `FUNSUITE_TCDB_DIR` set (it needs T538's record, the same gold set); after a TCDB snapshot
    change the data, the record and `TOOL_DEFAULTS` are changed together (the tests fail until they agree).

13. **The re-pin of 2026-11-04 and the calibration run again on it** (card T665, the user's decision 78: "Re-pin the current releases and recalibrate"). The pins of item 1 moved to
    TCDB's state of 2026-11-04 (`tcdb_db.SNAPSHOT_DATE`; item 1 has what changed). *Calibration.* Both maintainer scripts were run again, unchanged and with their rules unchanged,
    on the new database (`FUNSUITE_TCDB_DIR` a scratch build), the pinned Swiss-Prot Fungi 2026_03 file (62,662,468 bytes, sha256 `f48c3750...`, still what UniProt serves as
    `current_release`) and the pinned Gene Ontology 2026-08-05 (T538: 622 positives, 5,290 negatives, 484 curated-by-similarity and 143 machinery entries, 543 target-clade
    transporters with a helix; DIAMOND 2.2.8, 4 threads, the cluster bootstrap of 2,000 resamples; a few minutes each). **Every number is the one T538 and T539 recorded**: the
    288-point grid, the floors the rule chooses (identity 0.20, query coverage 0.40, target coverage 0.40), the bootstrap intervals, the 25 families and 3 entries of
    `transport_calls.yaml` (the regenerated file is byte for byte the committed one, so the reconciliation version does not move), the waiver (0.30) and the cross-validation. This
    is expected and was checked rather than assumed: the FASTA is the same file, so DIAMOND finds the same hits, and the only database difference is the family name of the 29
    proteins of `9.B.62`, a class 9 family that neither calibration reads as transport. The records are written again with the new `measured_on`, `tcdb.snapshot_date`,
    `funsuite_version` (0.2.0) and, in the transport record, `floors.record_sha256`; their `af293` sections are kept as T538 and T539 recorded them (each is a reading of that card's own
    Af293 tree: the script run on the user's older tree of 2026-10-23 gives the same genes, best hits and counts, 165 and 193 genes with a TC family row, and differs only in the
    `role` and `protein_class` the older tree itself carries). *Effect on Af293* (the real tree of the results ZIP, `GCF_000002655.1`, 1,066 BGC genes, 1,065 distinct proteins; base = the installed
    2026-10-22 database, branch = the 2026-11-04 database; today's floors, waiver and transport rules): DIAMOND against the new database writes the 1,493 hit rows the tree kept, identical as
    sets; the 296 `transporter_tc` and `transporter_substrate` rows the `tcdb` annotator writes are identical on both databases (0 proteins and 0 genes differ; 231 genes have a TC family
    row on both); the transport verdict of the 280 `transporter_tc` rows is identical (134 vote, 146 do not); so no gene changes its TC family, its transport vote or its role. Only three
    proteins (`AFUA_2G17530`, `AFUA_2G17540`, `AFUA_4G14490`) have a hit in `9.B.62` at all (`9.B.62.1.5|Q4KCN4`, never the best hit). What changes for every results tree is the `tcdb`
    annotator's cache key (the snapshot date is in it): the next BGC Annotate run searches TCDB again (10 s on Af293) and writes `db_version` 2026-11-04 on the same rows.
    *Substrates.* `getSubstrates.py` answered 200 on every request of 2026-11-04 (TCDB's static `/public` directory has no substrate file), so nothing about `transporter_substrate` needed to change;
    were the script to disappear, `fetch_pin` would fail loudly (`Failed to download ...`) and setup would install nothing. *Setup on this Mac and on Linux:* `funsuite setup --tools tcdb`
    builds the new snapshot (a scratch run against tcdb.org took 33 s); an installation of the older snapshot fails the pre-flight, naming that command (`docs/linux_host.md` §4.1).
    The raw bytes of the four pins are prepared for a Zenodo record, and card T673 makes setup fall back to it once the maintainers have published it.

## 22. The P450 annotator (`p450`, T278)

The annotator `p450` (`src/funsuite_bgc_np/bgc_annotate/p450.py`) is a default one (decision 38). "PF00067 hit" says
little: it gives each cytochrome P450 of the consolidated BGCs (§1) a grouping, says whether it belongs to a
housekeeping P450 class of fungi and whether it is fused to a P450 reductase. It writes evidence, never a role or a level
(§3.3), names no CYP family of the nomenclature and claims no reaction (P1: reactions come only from characterized
references). It reads the InterProScan run of the BGC proteins that `interproscan_ingest` makes in the same step run
(decision 41, `reads_runs` `interproscan`) and, when they ran in the same step run, the rows of `reference_homology`,
`eggnog_mapper`, `localization` and `catalytic_integrity` (`Annotator.reads_rows`, T278: the runner hands over, by
sequence key, the rows of each listed annotator that finished in this step run, from its chunks and its cache alike;
optional, so an annotator that is not in the list is said not read, never read from an earlier run's tables).

1. **Candidates.** A protein of the scope whose result in the run holds a Pfam `PF00067` (p450) match or a match of a
   signature InterPro integrates in `IPR001128` (Cytochrome P450: Pfam PF00067 and PRINTS PR00385 in InterPro 110.0),
   read from the run's JSON one result at a time, as `catalytic_integrity` reads it (a protein the run lacks fails the
   annotator). `candidate_by` names the signatures.
2. **PANTHER clades** (`cyp_clade`, `upstream:InterProScan@<version>`, `tool` `InterProScan`, `db_name` `PANTHER` and
   its release, `sequence_model_match`, level hint E3): one row per PANTHER match of a candidate, as InterProScan wrote
   it: `feature_id` the subfamily when InterProScan's TreeGrafter assigned one (`model-ac` `PTHR46206:SF10`, a
   `PTHR<n>:SF<n>` of the match's own family, with its `graft_point` and `ancestral_node`), else the family
   (`PTHR46206`); `rank`, `family`, `family_name`, `subfamily`, `panther_name`, `protein_class`, `locations`,
   `panther_release`, `candidate_by` and `not_a_cyp_name` in the qualifiers. A subfamily is never inferred from a family:
   a match without one, or whose `model-ac` names another family's subfamily, is a family row that says why
   (`subfamily_reason`: TreeGrafter did not place it, or placed it at a node with no subfamily; `subfamily_known_cause`,
   the run's diagnosis of card T326 when its record names the defective script). The counts of the run (its
   `results.panther`, §12.5: `status`, `statement`) are the summary's, so a row depends on its protein alone. InterProScan
   6.0.3.0's own TreeGrafter script assigns no subfamily (card T326); since card T343 (decision 42) `funsuite setup` puts
   upstream's fix of `bin/treegrafter.py` in its place (§12.6, `docs/bgc_mining.md` §2.1.2), so **subfamilies exist**: the
   same code writes them, with no change (tested on the PANTHER matches of a real run with that fix, T326's: four P450s
   of NC_007199.1 placed, `PTHR24287:SF5`, `PTHR46206:SF10`, `PTHR24305:SF162`, `PTHR46206:SF6`; T343 placed the same four
   with the script setup installed). A tree annotated before T343 has family rows until its next run, which runs
   InterProScan again (§12.6). **Measured (card T344, item 11):** on the 177 BGC proteins of NC_007199.1 TreeGrafter
   places all six P450s and gives each a subfamily (T326's four and GliC `PTHR24303:SF31`, Pyr9 `PTHR46206:SF3`):
   `rows_by_rank` `{family: 0, subfamily: 6}`, every candidate-table line `assigned`, no `subfamily_reason`. The
   gene's `subclass` is then the subfamily (`PTHR24287:SF5`), its role and level are what they were, and P14 still
   counts the PANTHER match once (the `domain` row keeps the family id, the `cyp_clade` row's subfamily is compared by its
   family part).
3. **Project groups** (`cyp_project_group`, `funsuite-heuristic:p450-project-group`, `tool` `funsuite`,
   `sequence_similarity`, level hint **E5**: a grouping of one sample's P450s by identity informs no role, and is never a
   family, a CYP clade or E2): the candidates grouped with MMseqs2 (`funsuite-mmseqs2`, `FUNSUITE_MMSEQS2_ENV`; release
   18-8cc5c, `mmseqs version` checked by the pre-flight) at each identity of `p450_project_group_identities` (40 % and
   55 %, the card's) with both coverages >= `p450_project_group_min_coverage` (80 %; `TOOL_DEFAULTS["bgc_annotate"]`,
   calibrated by T282), one row per level, `feature_id` `id<level>:<group>` (`id40:0004`). The ids are **stable** by a
   persisted representative table, `bgc_annotate/cache/p450/project_groups.json` (per level: each group's
   representative, its sequence and locus tags; each protein's group, how it was assigned, its identity and coverages to
   the representative when measured and the MMseqs2 version that assigned it): a protein the table holds keeps its group;
   a new one joins the group of the representative it matches best (`mmseqs easy-search <new> <representatives>
   --min-seq-id <identity> -c 0.8 --cov-mode 0 --alignment-mode 3`: highest bit score, then identity, then the lowest
   group); the rest are clustered among themselves (`mmseqs easy-cluster <new> --min-seq-id <identity> -c 0.8
   --cov-mode 0 --cluster-reassign 1`, MMseqs2's own correction so every member meets the criteria against its
   representative) and each cluster opens a group, numbered after the last one in the order of its representative's
   sequence key. Every other option is MMseqs2's default (options read from `mmseqs easy-cluster -h` and `easy-search -h`
   of 18.8cc5c). A row is made from the table alone (`assignment` `representative`, `clustered` or
   `representative_match`, `assigned_with` `upstream:mmseqs2@<version>`), so a protein's rows repeat byte for byte
   whatever run assigned it; a table made under another definition (identities, coverage, options) is started again and
   the run says so in a note. The groups are a sample's (one genome per sample, §1.3): no table is shared between samples.
   A fresh run on the same proteins gives the same ids (sorted input, deterministic MMseqs2; the integration test runs it
   at 1 and 4 threads); a run that adds proteins keeps every earlier id, which a fresh run on all of them need not give
   (it may choose other representatives). MMseqs2's own files (`cluster_<level>*`, `search_<level>.m8`, the FASTA sent)
   are kept in `raw/p450/<chunk>/` with `assignments.tsv`, the table's entries of the chunk's P450s.
4. **Housekeeping classes and the split** (`cyp_housekeeping`, `funsuite-heuristic:p450-housekeeping-class`, `tool`
   `funsuite`, `db_name` `p450_housekeeping` and the first 16 digits of the classes file's sha256, `rule_based_inference`,
   level hint E3). The classes are `src/funsuite_bgc_np/resources/p450/housekeeping.yaml`, written by its
   `build_housekeeping.py` (read on 2026-10-21; `--check` compares today's answers with the file):
   - **CYP51** (ERG11, sterol 14alpha-demethylase, EC 1.14.14.154) and **CYP61** (ERG5, sterol 22-desaturase, EC
     1.14.19.41), both of ergosterol biosynthesis, the card's two;
   - their **KEGG orthologs, looked up by name** with KEGG's REST API (`find/ko/sterol 14alpha-demethylase`,
     `find/ko/CYP51`, `find/ko/sterol 22-desaturase`, `find/ko/CYP61`, cross-checked with `link/ko/ec:<EC>`; every query
     and answer line kept): `K05917` (CYP51) and `K09831` (ERG5, CYP61A); left out with why: `K26422` (a Mimiviridae
     protein), `K09832` (CYP710A, the plant enzyme), `K21475` and `K21293` (other P450 families the name searches return);
   - their **characterized references**: every reviewed UniProtKB/Swiss-Prot entry of Fungi with the class's EC number
     (`(ec:<EC>) AND (reviewed:true) AND (taxonomy_id:4751)`, release 2026_03: 21 for CYP51, 6 for CYP61), pinned by
     accession, entry version and sequence version, each with its role: `ergosterol`, or `bgc_self_resistance` for the
     three CYP51 copies a biosynthetic gene cluster carries as the self-resistance target of its CYP51-inhibiting product,
     restricticin's Rstn2 (A0A0L1JEW4) and lanomycin's ORF1 (P0DXV0) (Liu et al. 2021, J Am Chem Soc 143:6043, PMID
     33857369: "using colocalizations of genes encoding self-resistant CYP51 as the query, we identified and validated
     the biosynthetic gene cluster") and *A. sclerotiorum*'s ResB (P0DXU9; Lu et al. 2024, J Agric Food Chem 72:18520,
     PMID 39105744), a curation the build checks against each entry's FUNCTION comment (an entry that says "part of the
     gene cluster" and is not curated stops it). The gold set's negative controls (T264: cyp51B E9QY26 and erg5 Q4WK25 of
     Af293, and cyp51A Q4WNT5, which the CYP51 control's query returned) are references of their class.

   A class row is written when a `kegg_ko` row of `eggnog_mapper` names the class's ortholog, or a `ref_hit` of
   `reference_homology` to one of its references reaches P1's P450 identity (`p450_reference_min_identity`, 0.70) with
   query and target coverage >= `p450_reference_min_coverage` (0.80, the E1 coverage) and the reference is experimental
   (T270's `experimental`, the E1 path). Its `status` is `housekeeping` unless a self-resistance reference passes too:
   `bgc_self_resistance` when it is closer than every primary enzyme, `undetermined` at the same identity, because
   identity alone barely tells them apart (measured below: Af293's own CYP51A is 78.6 % identical to *A. flavus* cyp51C
   and to Rstn2 alike). The qualifiers name each supporting row by its evidence id (`supports`), the closest reference of
   each role, the sources read and the note that a CYP51 inside a BGC can be the cluster's self-resistance target: the
   class is evidence for P4 and P6, never a role. The other side of the split is a `secondary_metabolism` row (same
   method) when a `ref_hit` at the same identity and coverages is a protein of a characterized secondary-metabolite
   cluster: MIBiG, MITE or FunBGCs (`clusters`, the MIBiG, FunBGCs or MITE entries; `compounds`); a Swiss-Prot reference is
   never read for it (its FUNCTION text would have to be parsed). A gene with both keeps both rows, each naming the other
   (`secondary_metabolism_too`, `housekeeping_classes_too`), and the summary lists it (`genes_with_both`): reconciliation
   decides. Without `eggnog_mapper` or `reference_homology` in the run that route is not taken (`sources_read`).
5. **P450-reductase fusions** (`cyp_fusion`, `funsuite-heuristic:p450-reductase-fusion`, `tool` `funsuite`,
   `rule_based_inference`, level hint E3): a candidate whose Pfam matches hold PF00067 and at least one P450-reductase
   partner domain, `PF00258` (Flavodoxin_1), `PF00667` (FAD_binding_1) or `PF00175` (NAD_binding_1) (the Pfam 38.2 names
   of the install's `pfam_a.dat`), the architecture of the self-sufficient P450 BM3 (Narhi and Fulco 1986, J Biol Chem
   261:7160, PMID 3086309) and of the fungal P450foxy (Nakayama, Takemae and Shoun 1996, J Biochem 119:435, PMID
   8830036: "the same as those of bacterial P450BM3 of Bacillus megaterium, a catalytically self-sufficient fused protein
   of P450 and its reductase"). `feature_id` the ordered architecture (`PF00067-PF00258-PF00667-PF00175`), the span from
   the first domain to the last; qualifiers the domains, the partners found and missing, `complete_reductase_module`
   (all three) and `order` (`p450_first` or `reductase_first`).
6. **Rows**, by feature type:

   | Feature type | `feature_id` | Method | Level hint |
   |---|---|---|---|
   | `cyp_clade` | `PTHR<n>` or `PTHR<n>:SF<n>` | `upstream:InterProScan@<version>` | E3 |
   | `cyp_project_group` | `id40:<group>`, `id55:<group>` | `funsuite-heuristic:p450-project-group` | E5 |
   | `cyp_housekeeping` | `CYP51`, `CYP61`, `secondary_metabolism` | `funsuite-heuristic:p450-housekeeping-class` | E3 |
   | `cyp_fusion` | the ordered Pfam architecture | `funsuite-heuristic:p450-reductase-fusion` | E3 |

7. **The candidate table** (`tables/p450.candidates.tsv`, made on every run, from the cache too): one line per P450
   gene: `locus_tag`, `bgc_ids`, `length`, `candidate_by`, `p450_domains` (the PF00067 spans), `panther_family`,
   `panther_subfamily`, `panther_subfamily_status` (`assigned`, else the run's status), `project_group_40`,
   `project_group_55`, `housekeeping` (`<class>:<status>`), `secondary_metabolism` (the clusters),
   `characterized_reference` (the closest experimental reference of any of T270's databases at P1's identity and the E1
   coverage, `<feature id> <name> (<organism>) identity <x>`: a pointer for the reader, never a row or a name given to
   the gene), `fusion`, `integrity` (the labels of T277's `p450_heme_thiolate` rule on the PF00067 domains) and
   `tm_helices` / `first_tm_helix` (DeepTMHMM2's helices, T275); a column whose annotator did not run says so
   (`catalytic_integrity not run`).
8. **Coverage.** `metadata.annotator_summaries.p450`: `interproscan` (the run read), `candidates` (`rule`, `proteins`,
   `genes`, `locus_tags`, `by_signature`), `panther` (`subfamilies`: the run's `status`, `statement`, `known_cause`;
   `rows_by_rank`, `genes_by_family`, `genes_by_subfamily`, `rule`), `project_groups` (`table`, `definition`, its
   sha256, `reset`, `groups` per level in the scope, and per level `groups_in_scope`, `groups_in_table`,
   `proteins_in_table`, `largest_group`, `singletons`, `assignments`), `housekeeping` (`classes`, the file, its sha256
   and release, `genes_by_status`, `genes_by_class`, `supports_by_route`, `candidates_without_either`,
   `genes_with_both`, `thresholds`), `fusions` (`rule`, `genes`, `list`), `rows_read` (per annotator read: `read`,
   `what`), `rows_by_feature_type`, `rows` and `mmseqs2` (`version`, `commands_now`, `proteins_assigned_now`,
   `wall_time_s`). Three tool runs: `InterProScan` (the run read, PANTHER's release; rows `cyp_clade`), `MMseqs2` (its
   version and the two commands; it writes no row of its own: the groups are `funsuite` rows), `funsuite` (the
   housekeeping classes file and the group table's definition as databases).
9. **Cache and wiring.** The cache key holds the InterProScan JSON's sha256, the classes file's sha256, the thresholds,
   the group table's definition and its contents, MMseqs2's version, which of `reference_homology` and `eggnog_mapper`
   ran and the sha256 of what their rows say of the candidates, this module's version and the FunSuite version. A run
   that assigns groups therefore changes the table, and the next run makes the rows again from it (no MMseqs2, the same
   bytes); the run after that reads the cache. `required_tools` `mmseqs2` (the setup tool `mmseqs2` creates
   `funsuite-mmseqs2` from `workflow/envs/mmseqs2.yaml` and stores `FUNSUITE_MMSEQS2_ENV`; nothing is downloaded: the
   classes are package data); `reads_runs` `interproscan`, so `funsuite bgc-annotate` and the Snakemake parse refuse it
   without `interproscan_ingest` (`BGC_ANNOTATE_READS_RUNS`); `reads_rows` needs no refusal. It reads no BGC Mining tool,
   so every Snakemake run, CLI run and web job has it; a web job records `metadata.parameters.bgc_annotate.p450` (the
   pinned MMseqs2 and the classes file) and the `p450_*` thresholds. No standalone command: the card names none.
10. **Not done.** A clade scheme of the
    CYP nomenclature (clans, families by name) is not built: P450Atlas is not available to the project and nothing here
    names a CYP. A characterized Swiss-Prot P450 of a secondary-metabolite pathway (GliC, Pyr3) is not on the
    secondary-metabolism side unless MIBiG, MITE or FunBGCs holds it (its FUNCTION text is not parsed): the candidate
    table points at it. Structural recall (TM-align on predicted structures) is card T287's.
11. **Measured** (2026-10-21, this host, 10 CPUs; Af293 chromosome 6, `NC_007199.1`, T274's tree, its 9 BGCs and 177
    proteins, every other annotator served from its cache; MMseqs2 18.8cc5c in a scratch build of
    `workflow/envs/mmseqs2.yaml`). *Candidates*: 6 P450s (all PF00067, 3 also PRINTS PR00385): AFUA_6G08460 (BGC_006),
    GliC AFUA_6G09670 and GliF AFUA_6G09730 (gliotoxin, BGC_007), AFUA_6G09760 (BGC_007), Pyr3 AFUA_6G13940 and Pyr9
    AFUA_6G13945 (pyripyropene, BGC_009); the fumiquinazoline cluster (BGC_008) holds no P450, and fumagillin's lies on
    chromosome 8. *Clades*: 6 family rows, PANTHER 19.0: PTHR24287 (08460), PTHR24303 (GliC), PTHR24305 (09760),
    PTHR46206 (GliF, Pyr3, Pyr9); subfamilies `none_placed` (149 PANTHER matches of the run, made with the release's TreeGrafter
    script: the subfamilies are measured at the end of this item). *Project groups*: six
    groups of one at 40 % and at 55 % (no two of the six reach 40 % identity over 80 % of both; at 30 % MMseqs2 would join
    GliF, Pyr3 and Pyr9). *Housekeeping*: no CYP51 or CYP61 (eggNOG names K21294 for GliC, K22122 for GliF, K19511 for
    Pyr3, K17826 and K23892 for Pyr9, four orthologs of 09760, none for 08460; CYP51A, CYP51B and ERG5 lie on chromosomes
    4, 7 and 1). *Split*: 5 `secondary_metabolism` rows, GliC and GliF (FunBGCs FBGC00058, 1.0 and 0.996), 09760 (MIBiG
    BGC0002162, sesterfisheric acid, 0.755; FBGC00426), Pyr3 and Pyr9 (MIBiG BGC0000129 and FunBGCs, 0.992 and 1.0); their
    closest characterized references are Swiss-Prot's gliC (E9RCR4, 1.0), gliF (Q4WMJ0, 1.0), *A. fischeri*'s
    sesterfisheric acid synthase (A1DN29, 0.755), pyr3 (A4D9R2, 0.992) and pyr9 (A4D9R3, 1.0); AFUA_6G08460 has none at
    0.70 (its closest, FunBGCs PvhE, 0.468). *Fusions*: none. *Rows*: 23 (6 + 12 + 5 + 0) on 6 genes. *Integrity and
    topology* (the table): PF00067 `competent` on 4, `truncated_model` on GliF and Pyr9 (T277); one N-terminal DeepTMHMM2
    helix on 4 (08460 35-49, GliF 13-27, Pyr3 39-53, Pyr9 12-26), none on GliC and 09760. *Runs*: the twelve default
    annotators took 8.9 s (the base's eleven 8.4 s), MMseqs2's two `easy-cluster` runs 3.8 s and 0.95 GB of maximum
    resident memory (the base 0.32 GB); the next run 5.6 s (the rows made again from the grown table, no MMseqs2, the same
    bytes), the one after 5.5 s (the cache); every evidence and derived table of the other eleven annotators, and
    `bgc_annotate/interproscan/`, byte-identical to the base's. *One sequence added* (`interproscan_ingest`,
    `reference_homology`, `eggnog_mapper`, `localization`, `catalytic_integrity` and `p450`): a run without Pyr9's gene,
    then with it: the five earlier P450s keep their ids (`id40:0001`..`0005` as before) and their 19 rows byte for byte;
    Pyr9 was searched against the five representatives (`search_<level>.m8`: no match at 40 or 55 %) and opens group
    `0006` at both levels (each of the two runs took about 345 s because `localization`'s cache key held the InterProScan
    JSON's sha256, which a change of the scope changes, so DeepLoc 2.1 ran again on every protein: T275's behaviour,
    keyed per protein since T345, §14.4).
    *The gold controls through the real tools* (`funsuite refhits --fasta`, full and benchmark databases, and `funsuite
    eggnog --fasta` on cyp51B E9QY26, cyp51A Q4WNT5, erg5 Q4WK25 and GliC; eggNOG-mapper 85 s, 5.8 GB): eggNOG names
    K05917 for cyp51A and cyp51B, K09831 for erg5, K21294 for GliC; cyp51B is `CYP51` `housekeeping` by both routes, and in
    benchmark mode (its own entry left out as a leakage protein, §5 rule 5) by *A. flavus* cyp51B (B8NFL5, 0.845); erg5's
    entry carries no experimental evidence ("Probable"), so only the KEGG route names `CYP61`; cyp51A is `housekeeping`
    (its own entry, 1.0) but its other references put the primary enzymes and the self-resistance copies side by side
    (B8NUK6 0.786, Rstn2 0.786, B8N2C8 0.779, ResB 0.762), so without its own entry the class would be `undetermined`,
    and FunBGCs' Rstn2 (restricticin, FBGC00529, 0.786) gives it a `secondary_metabolism` row too: both stand. GliC is no
    class. The MMseqs2 integration test (the six P450s at 1 and 4 threads, then one added) took 37 s.

    **Subfamilies** (card T344, 2026-10-22, the same host; the same tree, whose InterProScan chunk is T316's, made with the
    release's TreeGrafter script). *PANTHER on the BGC proteins:* PANTHER alone, the one member whose output card T343
    changes, through `run_interproscan_on_proteins` (`-profile docker`, `--cpus 6`), on the 177 proteins of the chunk's own
    `proteins.fasta`, on a scratch copy of the installed `third_party/interproscan-6.0.3.0` that carries the file `funsuite
    setup` installs (`bin/treegrafter.py`, sha256 `660ae901…`, upstream commit `3c7942b…`; the copy's `pipeline/` is the
    release's with that file, its `data/` a link to the real data; the main checkout's own install still has the release's
    script, so its pre-flight refuses every PANTHER run until `funsuite setup --tools interproscan` is run there). Exit 0,
    649 s wall (`SEARCH_PANTHER` 492 s, `RUN_TREEGRAFTER` 90 s against 1.3 s on four proteins, the rest 67 s),
    `results.panther` `assigned`: **149 PANTHER matches on 149 sequences, 143 placed by TreeGrafter, 142 with a subfamily
    (140 distinct), `known_cause` null**. The seven matches with no subfamily are on seven genes that are no P450: six
    TreeGrafter did not place (no node: AFUA_6G00510 `PTHR42683`, AFUA_6G06720 `PTHR24350`, AFUA_6G06740 `PTHR42861`,
    AFUA_6G08490 `PTHR10286`, AFUA_6G09740 `PTHR48105`, AFUA_6G12150 `PTHR19304`) and AFUA_6G03430 (`PTHR31668`), placed at
    the node `AN0` with no subfamily; the node does not tell (`AN0` is also GliC's, which has one), `model-ac` does. Against
    the release's run of the same proteins the 149 matches are the same (accession, E-value, score and coordinates of
    every location); TreeGrafter adds `model-ac`, `ancestralNode` and `graftPoint` to 143, GO terms (`goXRefs`) to 73, and
    turns `representative` on for one location of ten matches, none a P450. *The six P450s, all placed* (family, then
    subfamily with its ancestral node and graft point; the first four are T326's and T343's, unchanged, the last two are new):
    AFUA_6G08460 (BGC_006) `PTHR24287` to `PTHR24287:SF5` (AN49, PTN002800988); GliF AFUA_6G09730 (BGC_007) `PTHR46206` to
    `PTHR46206:SF6` (AN7, PTN002920933); AFUA_6G09760 (BGC_007) `PTHR24305` to `PTHR24305:SF162` (AN157, PTN002802355); Pyr3
    AFUA_6G13940 (BGC_009) `PTHR46206` to `PTHR46206:SF10` (AN52, PTN002920944); **GliC AFUA_6G09670 (BGC_007) `PTHR24303`
    to `PTHR24303:SF31`** (AN0, PTN007792746; PANTHER's name "HEME-BINDING MONOOXYGENASE FAMILY", E 1.1e-38, the weakest
    of the six); **Pyr9 AFUA_6G13945 (BGC_009) `PTHR46206` to `PTHR46206:SF3`** (AN48, PTN002920941). GliF, Pyr3 and Pyr9
    share a family and are in three different subfamilies; no two P450s share one (`genes_by_subfamily` one gene each).
    None of the six matches carries a PANTHER GO term (`goXRefs` empty): no P450 gets a `go_term` row of `db_name`
    `PANTHER`, while 223 such rows (157 distinct terms) are on 73 other genes.
    *Through the runner.* A full `funsuite bgc-annotate` with every member is about an hour of InterProScan (item 7) and was
    not repeated; instead the product's own command ran twice on two clones of the tree (CLI, the twelve default
    annotators, `--cpus 4`, no network, nothing cached for the tool run's key), with a verification-only wrapper that
    serves the one InterProScan chunk from the tree's kept chunk: the **control** with the chunk as it is (the release's
    TreeGrafter script's matches, recorded as such), the **fixed** run with its 149 PANTHER matches replaced by the run
    above, the proteome checked equal (sha256) and the record saying so. Everything else is the product's, run for real:
    `smips.pl`, every ingest reading, the other annotators (from their caches where the key holds; `catalytic_integrity`
    and `p450` made again, and `transcription_factors` in the fixed run, whose key holds the run's sha256), the
    reconciliation and the exports; so control against fixed differs by card T343 alone (the
    kept chunk is T316's, with TMbed's rows, which card T329 later took out of the members: the same in both runs). The
    control `p450` has `status` `none_placed`, six family rows and the note; the fixed one: `metadata.annotator_summaries.
    interproscan_ingest.panther_subfamilies` `assigned` (the numbers above), no note, and `p450`'s `panther`
    `rows_by_rank` `{family: 0, subfamily: 6}`, `genes_by_subfamily` six subfamilies of one gene, six `cyp_clade` rows with
    `feature_id` the subfamily, `rank` `subfamily`, `graft_point` and `ancestral_node` and no `subfamily_reason`, and a
    candidate table whose six lines read `assigned`. *What changed, control to fixed* (28 s and 22 s of wall time, 0.44
    and 0.53 GB of resident memory; a third run from the fixed tree reads every cache and writes the same bytes): of the
    29 evidence, table and export files 16 are byte-identical and 13 differ (`evidence/interproscan_ingest.tsv`: 8,149 to
    8,372 rows, the 223 PANTHER `go_term` rows added, the `domain` rows of 143 matches gaining `ancestral_node` and
    `graft_point` and, for 142, `subfamily`; `evidence/p450.tsv`: only the six `cyp_clade` rows; `tables/p450.candidates.tsv`,
    the gene table, the GFF3 and eight of the nine BGC GenBank files: summary text). Of the 177 genes, **no role, level,
    protein class, integrity, flag, conflict or tool list changes, and neither does any BGC record or
    `metadata.reconciliation`**; 79 gene records differ: the six P450s, whose `subclass` (the most specific `cyp_clade` id)
    is now the subfamily and whose summary says "Class: cytochrome P450 (PTHR24287:SF5)" (their support items are the
    same, 140 for AFUA_6G08460 before and after: P14 still counts the PANTHER match once), and 73 genes whose summary only
    counts more support items (for example 21 to 23) because of the PANTHER GO terms. That count is P14's and counted
    twice 60 (gene, GO term) pairs on 42 genes: the term PANTHER gives is the one InterPro already gave for the same
    gene, both rows are `interproscan_ingest`'s, and P14 then merged a GO term only across annotators.
    **Card T400 (decision 47, 2026-10-22) counts a GO term once per gene whichever source gave it** (policies 1.4.0 to
    1.4.1 on its branch, 1.5.0 to 1.5.1 once merged after T399; §6.2 P14). *Re-run from the cache* on two clones of this section's `fixed` tree (the same splice of the real
    PANTHER rows, T344's tip against the T400 branch, 6 to 9 s each, no network; the base reproduces the tree it started
    from: genes, BGC records and `metadata.reconciliation` equal): of the 60 pairs, **39 on 32 genes had been counted
    twice** and are now one item (26 genes lose 1 item, 5 lose 2, one loses 3; for example AFUA_6G12020, three pairs,
    "20 support item(s) in 24 informative row(s)" became "17 in 24"), and **21 on 18 genes (10 of them with no change at
    all) had already been merged by the old rule's row order**: it joined a row to the FIRST row of the term only when
    its annotator differed, so where eggNOG-mapper's or antiSMASH's row of the term came before the two InterProScan
    rows both joined it, and where an InterProScan row came first the second one stayed apart. The new rule does not
    depend on the order (the 39 are exactly the pairs whose first row, in the rows the rule was given, is
    InterProScan's). The 177 gene records differ in **nothing but the `summary` of those 32**, and in it only the number
    of support items (the number of informative rows is the same: AFUA_6G03490's "181 support item(s) in 184
    informative row(s)" is "180 in 184"); the evidence tables are byte-identical (both rows of a term stay, each with its
    source). No role, level, protein class, subclass, integrity, flag, conflict or tool list moved and no BGC record
    changed; `metadata.reconciliation` differs only in its `version` and in the policies file's `version` and `sha256`.
    Of the exports, the gene table and the GFF3 differ on 32 lines each and six GenBank files on the qualifiers of the
    same 32 genes, all in the support-item number. No role or level reads the count (it is only a sentence of the
    summary), so nothing else could move.
12. **A candidate that only the PRINTS fingerprint supports (T488, annotation pack of 2026-10-28, comparison row B18; `p450`
    version 2).** IPR001128 integrates PRINTS' fingerprint PR00385 as well as Pfam PF00067, so a protein only PR00385 matches
    is already a candidate (item 1). The rule is unchanged (on the *R. edulis* InterProScan 6.0.3.0 run: 59 proteins with
    IPR001128, 59 with PF00067, 44 with PR00385, none PRINTS-only; on Af293's 32 P450 genes: all 32 have PF00067, 23 PR00385),
    but such a candidate now says so: every row of its gene carries `candidate_by` and `candidate_basis` (`PRINTS fingerprint
    only, no PF00067 match`; any other signature set without the Pfam match is worded `<signatures> only, no PF00067 match`),
    and the summary's `candidates.without_pf00067` lists those genes (`statement`, `proteins`, `genes`: locus tag,
    `candidate_by`, `basis`; "every candidate has a Pfam PF00067 match" when there is none). A row of a candidate with the
    Pfam match is byte for byte what it was (the version is in the cache key, so a tree runs the annotator once more, seconds).

## 23. Reconciliation (`annotation_reconcile`, T279)

`src/funsuite_bgc_np/bgc_annotate/reconcile.py` is the one place a gene's role, level, integrity, flags, conflicts and
summary, and a BGC's counts, are decided (§6.1; `method` `funsuite-heuristic:annotation-reconcile`). It runs last in every
BGC Annotate run, on the rows of the annotators that finished in that run (never a table an earlier run left), runs no
tool and reads three package resources: `resources/annotation_policies.yaml` (P1-P19 as data), `annotation_class_map.yaml`
(42 protein classes in precedence order, each with its default role, the Pfam, InterPro, antiSMASH and feature identifiers
that name it, whether it is an enzyme family, the EC numbers a characterized reference of it may state and, for five classes, the EC groups
that define it (`ec_defines`, T534); `curation_status: proposed`, card T348 asks the user to review the choices it embodies) and
`primary_metabolism_kos.yaml` (P4's KEGG orthologs: the 2,900 orthologs of 49 named KEGG maps, decision 42, card T346,
§6.2 P4). It is not an annotator a run lists (`--annotators`,
`tools.bgc_annotate`): it always runs, and records its own tool run (`annotator` `annotation_reconcile`, `tool`
`funsuite`, the package's version, the three resources as its databases with their `version` and sha256,
`keys_searched` the proteins summarised and `keys_with_rows` those whose summary rests on at least one row). A failure
is a `failed` tool run with the reason and a warning, and the report then has no summary (`reconciliation_version`
`null`); the annotators' tables stand and the command exits 1.

1. **The rows.** Each gene's rows are those of its sequence key (§1.5: one protein, one decision, reported at every tag),
   less the sources a switch ignores. A row counts at its hint, capped (`caps` of the policies: P2, P3, P11, P15, and
   card T340's MEROPS floor); only a `ref_hit` can reach E1 and only a specialized family with its site verified E2 (§5),
   so every other hint counts at most E3; a `ref_hit` counts E3 at the E3 identity and E4 below until P1 confirms an E1
   candidate. A row that never raises a level (`never_informs_level`: localization, EC numbers, antiSMASH TTA codons,
   P450 project groups, CoreFinder's and antiSMASH's `other`, eggNOG 7's COG `S`: `qualifiers`, T478) is evidence of nothing for
   the level. antiSMASH's TFBS hits
   are no rows (T370), so the policies name them no more (`annotation_policies.yaml` 1.1.0).
2. **The class** (§6.1 rule 3): the class map's classes the gene's rows match, at the level each reaches (an `all` class:
   the weakest of its groups); the gene's class is the first in precedence order at the strongest level. Scaffold classes
   come first, so a polyketide synthase's ketoreductase or methyltransferase domain never makes it a tailoring enzyme; the
   two classes TCDB alone names (a transport system, an accessory factor of TCDB's class 8) come last, so an enzyme that a
   TCDB entry holds (Pyr1, a 4-coumarate-CoA ligase of `4.C.1`; AFUA_6G09760, a P450 of a fusion entry) keeps its enzyme
   class. A TC family TCDB places in the MFS, ABC or P-type ATPase superfamilies joins that class. The `subclass` is the
   most specific feature id of the class's `subclass_from` type (a P450's PANTHER family, or its subfamily when TreeGrafter assigned one (T344), a transporter's TC subfamily, a
   TF's DNA-binding family, a peptidase's MEROPS family, a CAZyme's family). The three CAZy classes also match a family
   that at least two of dbCAN, CUPP and eggNOG-mapper name (`cazy_consensus`, item 11).
3. **Integrity** (§4.4): the most severe label of the gene's `integrity_status` rows (`degraded`, `truncated_model`,
   `not_assessed`, `competent`); without a row, `not_applicable` for a class that is no enzyme family (transporters,
   transcription factors) and `not_assessed` otherwise; `null` when `catalytic_integrity` did not run.
4. **The level** (§5, P16): the strongest level an informing row reaches, once P1 confirms an E1 candidate (class-consistent,
   P1's P450 identity on a P450, no `degraded` domain and no `truncated_model` domain that misses an essential site, T438) and P16 an E2 source (`cyp_clade` with PF00067,
   a MEROPS S08 or S09 family with PF00082 or PF00326, a TC subfamily of `3.A.1` with PF00005, each `competent`, the gene
   too). The candidates P1 does not confirm are named in the summary with the reason.
5. **The role**: §6.1 rule 3 as built, with P4, P9 and P13 applied last on the BGCs that list the gene; P4 changes no
   role the gene's own class gives at E3 or stronger (the class's role vote), nor the captain's, and only flags such a
   gene (decision 44, card T392, §6.2 P4). A
   `miner_core_call` row counts for P10 by its feature id `<miner>:<label>` (`core_call_kind`): a rule-based call when
   its miner is in `rule_based_miners` (antiSMASH, SMIPS, icsbgc, FunBGCeX), an ML vote when it is in `ml_miners`
   (f-BGM) or its label is in `ml_labels` for its miner (FunBGCeX's `RiPP PP`: decision 42, card T354, §6.2 P10), no
   vote otherwise; a rule-based call votes `scaffold_biosynthesis` at its level when that is E3 or stronger, and an ML
   vote with no rule-based call flags `core_ml_only`.
6. **The summary** is template text: the role and level, the class and subclass, where the role came from, the support
   items (P14: the facts, a fact two sources report counted once) and the rows, the integrity, the reaction class, the
   other classes the evidence names, the E1 candidates not confirmed and why, the flags and the conflicts by policy.
   `evidence_ids` are the rows behind each value: the class's rows, the rows that reach the level (the confirmed reference,
   the verified family, else the class's rows at that level, else the rows of one feature type), the integrity, EC,
   localization and TM rows, and every flag's and conflict's rows.
7. **Per BGC** (§2.2): the genes in the BGC's order, counts per role and level, the tailoring profile (the tailoring genes
   per class), the TF families (the counting DNA-binding families of its regulators), the TC families of its
   transporters, the integrity and unknown fractions, every BGC-level row by evidence id, the captain proximity
   consolidation recorded and the annotators that searched it.
8. **The report**: `genes`, `bgcs`, `reconciliation_version` (§6.1: the first part is the sha256 of the policies as
   applied: the file, the values it reads from `TOOL_DEFAULTS["bgc_annotate"]` and the KO list; the second the sha256 of
   the class map with the TE table it names) and `metadata.reconciliation` (the version, the resources, the thresholds and
   switches in force with their cards, the genes per role, level and class, the flags, the conflicts per policy, the
   genes with a reaction class, P4's KO list (`p4`: `kos`, `maps`, `kegg_release`, `status`, `decision_card` and a
   `note`, which says plainly when the list is empty) and P7's ABC order table
   (`p7_abc_domain_order`: `subfamilies_recorded`, `orders`, the TC subfamily to its order, and a `note`; 11 subfamilies
   since T347, §6.2 P7).
9. **The switches of the decision cards**, in `TOOL_DEFAULTS["bgc_annotate"]`, each at the spec's behaviour until its card
   is decided: `reconcile_merops_min_unit_coverage` (**0.5**, decided: decision 42, card T340's option B; a MEROPS family
   from a hit whose unit coverage `t_coverage` is under 0.5 counts at most E4, so it gives no role and no E2, and the
   gene's summary says "MEROPS family S09 counts at most E4: its best hit covers 22.9 % of its MEROPS unit, under the
   floor of 0.5 (card T340)."; `null` turns the floor off, every best hit an E3 family as T273 built it; T282 calibrates
   it), `reconcile_class_from_capped_rows` (**false**, the annotation pack's card T477, board decision 58: a MEROPS family
   that the floor capped at E4 names no protein class, so a gene whose only class source was such a row has none and is
   `unknown_conserved`; its row still counts at E4 for the level and the summary still says "MEROPS family S09 counts at
   most E4 ...": `true` lets the capped row name the class as T340 built it), `reconcile_p7_family_level` (**true**, decided: decision 42, card T342's option A; P7 checks TC family rows as well
   as subfamily rows, so a TC family of a class that counts as transport, on a protein with no transmembrane segment, is
   a P7 conflict and gives no transport role, §6.2 P7; `false` checks subfamily rows only), `reconcile_p7_require_tm_source`
   (**true**, the annotation pack's card T485, board decision 58: when no transmembrane source ran, a TC family of a membrane class
   counts at most E4 and the gene is flagged `tm_unchecked`; `false` is P7 checking nothing then, as T279 built it),
   `reconcile_transport_requires_tcdb_and_tm` (**true**, card T522, board decision 61: the role `transport` needs a TCDB call and a transmembrane
   segment (T540: or a ConTP call or a Pfam transporter family instead of the TCDB call), else the class stays, the role is withheld and the gene is flagged `transport_role_withheld`, §6.2 P7; `false` lets a class or a
   reference give the role alone, as before), `contp_max_distance` (**0.55**) and `contp_substrate_min_probability` (**0.034**, upstream's) (T540, §30),
   `reconcile_ignored_reference_databases` and `reconcile_ignored_annotators` (`[]`; T336 would ignore `FunBGCs`, T338
   `dbcan`),
   `reconcile_ignored_interproscan_members` (`[]`; T332's option C would leave out PIRSF and PIRSR; no rule reads an
   E-value). T330 (the PTS extensions) and T335 (the integrity extent) change no reconciliation rule: a peroxisomal signal
   never informs a role or a level, and integrity labels are read as T277 wrote them.
10. **Measured** (2026-10-21, this host, 10 CPUs; Af293 chromosome 6, `NC_007199.1`, T278's tree with every default
    annotator served from its cache): the step 5.5-6.9 s (the base 7.5 s), reconciliation 0.18 s, 0.36 GB of maximum
    resident memory (the base 0.32 GB); a re-run wrote the same gene and BGC summaries byte for byte, and every evidence
    table, derived table and `bgc_annotate/interproscan/` is byte-identical to the base's. The 177 genes: E1 13, E2 1
    (AFUA_6G08460, a P450 with its PANTHER family and its heme cysteine competent), E3 158, E4 0, E5 5; roles
    `unknown_conserved` 81, `tailoring` 33, `other_enzymatic` 19, `transport` 15, `scaffold_biosynthesis` 12, `regulation`
    11, `unknown` 5, `te_derived` 1 (no `precursor_biosynthesis`, `activation_processing`, `resistance_immunity`,
    `starship_machinery` or `housekeeping_likely`); integrity `not_assessed` 130, `competent` 24, `not_applicable` 17,
    `truncated_model` 5, `degraded` 1 (Pyr5's FAD domain); 8 genes with a reaction class; flags `membership_support_weak`
    73, `core_disagreement` 5, `core_ml_only` 1; conflicts P8 2 (FmqD and AFUA_6G14050: AA7 beside a VAO/BBE oxidase),
    P1 1 and P10 1 (both on FmqC). The report grew from 107 KB to 2.2 MB, nearly all of it the 1,097 BGC-level rows the
    BGC summaries carry (`context_rows`, §2.2); the merged dataset carries every gene's and BGC's block (177 and 9). Since
    T370 the 209 antiSMASH TFBS rows among them are not written: 888 rows, a 1.9 MB report (§11 item 2), every gene's
    decision the same.
    *The known clusters, gene by gene* (the gold set, T264, labels FmqA and FmqC only; the others against the function
    their characterized Swiss-Prot entries state): fumiquinazoline 5 of 5 (FmqA `scaffold_biosynthesis`; FmqC `tailoring`,
    MIBiG's own category for it, with the P1 and P10 conflicts its NRPS class and its antiSMASH and SMIPS core calls
    raise; FmqB, FmqD `tailoring`; FmqE `transport` E1); fumisoquin 6 of 7 (FsqA `regulation` E1, FsqB, FsqC, FsqG
    `tailoring`, FsqE `transport` E1, FsqF `scaffold_biosynthesis` E1; FsqD, an ATP-grasp enzyme, `other_enzymatic`);
    pyripyropene 8 of 9 (Pyr2, Pyr4 and Pyr6 `scaffold_biosynthesis`, the last two with `core_disagreement`: CoreFinder
    calls them `other`; Pyr3, Pyr5, Pyr7, Pyr8, Pyr9 `tailoring`; Pyr1, the nicotinic acid-CoA ligase, `other_enzymatic`);
    gliotoxin 8 of 12 (GliZ `regulation` E1, GliP `scaffold_biosynthesis`, GliC E1, GliF, GliM, GliN, GliG `tailoring`, GliA
    `transport` E1; GliI (aminotransferase) and GliJ (dipeptidase) `other_enzymatic` by their class; GliK and GliT
    `unknown_conserved`: the class map names no class for a gamma-glutamyl cyclotransferase or a thioredoxin reductase, and
    GliT's self-resistance role needs MIBiG's label, P6, which gliotoxin's retired entry no longer gave; since T491 MIBiG 5.0rc1's active
    entry BGC0003307 holds the 12 proteins but records no gene function, so it gives names and still no P6 label, §17 item 12). The misses are
    the class map's proposals, not the evidence (card T348).
    *P7's ABC order table* (T347, 2026-10-21; T280's copy of this tree, every annotator from its cache, `origin/main`
    `5769ba7` against T347, 10 s and 0.43 GB a side): two of the 177 proteins carry an NBD or a TMD Pfam match, FsqE
    (`AFUA_6G03470`: PF00664 55, PF00005 396, PF00664 707, PF00005 1061; TCDB subfamily `3.A.1.201`, so `TMD-NBD` against
    `TMD-NBD`) and `AFUA_6G03580` (two PF00005, no TMD, no TC row: no order); no P7 conflict is raised or cleared, the 177
    gene and 9 BGC summaries and every other file of the tree are byte-identical, and only `metadata.reconciliation`
    changes (the policies' sha256, so the version, and `p7_abc_domain_order`). With `3.A.1.201` recorded as `NBD-TMD` (a
    mutant of the table, not committed) the same run raises one P7 conflict, on FsqE, naming its TC row and its PF00005
    and PF00664 rows. No tree of this host holds an ABC-G in a BGC with Pfam rows (chromosome 5, `NC_007198.1`, was
    annotated without InterProScan and reaches only the family `3.A.1` on `AFUA_5G12720`), so the ABC-G case is tested on
    a real protein outside any BGC: AtrF (`AFUA_6G04360`, UniProt Q4WDD4, TCDB's own `3.A.1.205.30`), whose Pfam matches
    in InterPro (PF00005 at 213 before PF01061 at 532) are `NBD-TMD` as `3.A.1.205` (`tests/test_annotation_reconcile.py`).
    *T340's MEROPS floor* (decision 42, 2026-10-21; this chromosome's tree with every annotator served from its cache,
    `origin/main` `b1bac33a` against T340, about 9 s and 0.42 GB a side): of the five MEROPS rows of the 177 BGC proteins
    one is under the floor, S09 on AFUA_6G09520 (22.9 % of the unit, §20 item 7); the other four cover 89.3 % to 100 % of
    theirs. That row now counts E4, but the gene's level, role, class and flags do not change (E3 `tailoring`, class
    alpha/beta hydrolase from its PF07859 domain and the rest of its evidence; `peptidase` stays among the other classes of
    its evidence): only its summary gains the sentence of item 9. No other gene record, no BGC summary and no evidence table
    changes; the report's `reconciliation_version` and `metadata.reconciliation` (`thresholds`, `switches`, the policies'
    sha256) do, and the exports only by that gene's summary (the GFF3, the gene table and BGC_007's GenBank). Where
    MEROPS's row is the protein's only evidence (the fixture of `tests/test_annotation_merops.py`), the same protein goes
    from E3 `other_enzymatic` (class peptidase) to E4 `unknown_conserved`. On the whole Af293 proteome 33 of MEROPS's 302
    rows cover less than half of their unit (§20 item 7): those are the rows the floor caps.
    *T342's P7 at the family level* (decision 42, 2026-10-21; this chromosome's tree with every annotator served from its
    cache, T340's branch `b084cd11` against T342, about 15 s and 0.44 GB a side): of the 25 `transporter_tc` rows on 19
    genes, the 6 genes with no DeepTMHMM2 helix are T274's six (§21 item 7). Five gain a P7 conflict ("TC family 1.A.115
    (class 1) is a membrane transport system; the protein has no transmembrane segment") and the summary sentence of §6.2
    P7: the GRASP AFUA_6G08620 (`9.A.48`, PF04495) goes from E3 `transport` (class `tcdb_transport_system`, subclass
    `9.A.48`, integrity `not_applicable`) to E3 `unknown_conserved` (no class, integrity `not_assessed`), and its BGC,
    BGC_006, counts one transporter fewer and lists `1.A.8` alone among its TC families; the two SDRs AFUA_6G03520 and
    AFUA_6G13830 (`1.A.115`, PF13561), the acyl-CoA ligase AFUA_6G13920 (`4.C.1`, PF00501) and the P450 AFUA_6G09760
    (`2.A.57`, E1) keep their level, role, class and flags and lose `transport system (TCDB family)` from the other classes
    of their summary. The FKBP AFUA_6G12170 (`8.A.11`, `8.A.11.1`: class 8, no role) does not change, nor do the 13 genes
    with 6 to 14 helices, among them the 12-helix MFS AFUA_6G06730 whose best hit covers 42 % of a longer TCDB protein
    (E3 `transport`, `mfs_transporter`, `2.A.1`). Roles: `transport` 15 to 14, `unknown_conserved` 80 to 81; P7 conflicts
    0 to 5; no flag changes. The switch alone (TCDB classes 1 to 5) gives the same four conflicts on the enzymes and no
    role change: the GRASP stays `transport`, which is why class 9 joined P7's classes. Every evidence table is
    byte-identical; `bgc_annotate.json` (the five gene records, BGC_006, `reconciliation_version`, `metadata.reconciliation`:
    the policies' version 1.2.0 and sha256, the switch, `by_role`, `by_class`, `conflicts`) and the exports (the gene and
    BGC tables, the GFF3, and the GenBank files of BGC_003, BGC_006, BGC_007 and BGC_009) change, and a re-run wrote the
    same gene and BGC records and version.
    *T346's KO list* (decision 42, 2026-10-21; this chromosome's tree with every annotator served from its cache, the
    T342 tip's tree with `origin/main` `9815f9a6` against T346, every annotator but `p450` (whose key moved, MMseqs2 in
    seconds) reused, the step about 7 s and 0.39 GB of maximum resident memory a side): eggNOG-mapper gives 100 of the 177 proteins 120
    `kegg_ko` rows, and 15 genes carry a listed ortholog that no miner calls a core gene, so P4 flags 15
    `housekeeping_candidate` (0 before) and makes 9 of them `housekeeping_likely` at a BGC edge; no level, class,
    integrity or conflict changes, P13 adds `membership_support_weak` to the 4 of the 9 that did not have it (71 to 75),
    and roles go `tailoring` 33 to 31, `other_enzymatic` 19 to 18, `te_derived` 1 to 0, `unknown_conserved` 81 to 76,
    `housekeeping_likely` 0 to 9. The 9: AFUA_6G00260 (phosphatidylserine decarboxylase, K01613, 00564), AFUA_6G00300
    (serine palmitoyltransferase, E1 from Swiss-Prot's LCB2 P40970, K00654, 00600), AFUA_6G00510 (a zinc
    medium-chain dehydrogenase, `tailoring` by its class, K00002, 00010/00620/00561), AFUA_6G03530 (glutamine synthetase,
    K01915), AFUA_6G03540 (malate synthase, K01638), AFUA_6G03590 (K27797; Swiss-Prot's 2-methylcitrate synthases are its closest references), AFUA_6G08440 (a
    protoporphyrinogen oxidase, `tailoring` by its FAD amine oxidase class, K00231, 00860), AFUA_6G09440
    (folylpolyglutamate synthase, K01930, 00790) and AFUA_6G09470 (`te_derived`, K01593, 00350/00360/00380); candidates
    only, in the middle of their BGC: AFUA_6G00490 (K09123, 00330), AFUA_6G03510 (a flavin polyamine oxidase, `tailoring`,
    K13366, 00330/00410), AFUA_6G08470 (glycerol kinase, K00864), AFUA_6G08490 (inorganic pyrophosphatase, K01507),
    AFUA_6G08520 (adenylate cyclase, K01768) and AFUA_6G09590 (a zinc medium-chain dehydrogenase, `tailoring`, K01113,
    00790). No core or scaffold gene is flagged (FsqF, AFUA_6G03480, carries K01897 of 00071 but antiSMASH, SMIPS and
    FunBGCeX call it a core gene), and no gene of the characterized fumiquinazoline, fumisoquin (`fsqA`-`fsqG`,
    AFUA_6G03430-03490), gliotoxin or pyripyropene clusters. *Likely false positives* (card T392): AFUA_6G00510 loses
    its `tailoring` role and AFUA_6G09470 its `te_derived` one on an ortholog eggNOG transfers from another family (an
    aldo-keto reductase's K00002 on a zinc alcohol dehydrogenase, UniProt Q4W905, whose closest reference is the BGC
    medium-chain dehydrogenase SubH at 0.465; an aromatic amino acid decarboxylase's K01593 on a transposase-domain
    protein of COG category X), and AFUA_6G09590's flag rests on alkaline phosphatase D's K01113 on a zinc alcohol
    dehydrogenase (Q4WMK4) whose references are BGC trans-enoylreductases; AFUA_6G08440 (UniProt Q4WMW9,
    protoporphyrinogen oxidase subfamily; Swiss-Prot's yeast and fission yeast oxidases at 0.27 and 0.33) is more likely a
    housekeeping gene the class map calls tailoring than a P4 error, and AFUA_6G03510 (Q4WD50, FMS1-like) is not one of
    the fumisoquin genes. *The left-out maps, measured* (a mutant list with 00061, 00100, 00130, 00440, 00460 and 00480
    added back, 3,118 orthologs, not committed): 4 more genes are flagged, the glutathione S-transferase AFUA_6G03390 of
    BGC_003 (K00799, `tailoring` to `housekeeping_likely`), the beta-glucosidases AFUA_6G03570 and AFUA_6G12010 (K05349,
    to `housekeeping_likely`) and pyripyropene's Pyr1 (AFUA_6G13920, K01904, a candidate). Every evidence table is
    byte-identical; `bgc_annotate.json` (the 15 gene records, BGC_001, BGC_003, BGC_006 and BGC_007's role counts,
    tailoring profiles and unknown fractions, `reconciliation_version`, `metadata.reconciliation`: `by_role`, `flags`,
    `p4`, the KO file's version 1 and sha256) and the exports (the gene and BGC tables, the GFF3, and the GenBank files of
    BGC_001, BGC_003, BGC_006 and BGC_007) change, and a re-run wrote the same gene and BGC records and version.
    *T392's kept class roles* (decision 44, 2026-10-21; a copy of T346's fully cached tree, T346's tip `7a010691`
    against T392, every annotator served from its cache, about 7 s and 0.39-0.41 GB of maximum resident memory a side):
    the 15 flagged genes stay flagged (`housekeeping_candidate` 15, `membership_support_weak` 75) and four edge genes get
    their class's role back: AFUA_6G00510 `tailoring` (medium-chain dehydrogenase, K00002; BGC_001's tailoring profile
    regains `medium_chain_dehydrogenase`), AFUA_6G09470 `te_derived` (K01593), AFUA_6G08440 `tailoring` (FAD amine
    oxidase, K00231; BGC_006's tailoring profile gains `flavin_amine_oxidase`) and AFUA_6G00300 `other_enzymatic` (PLP
    class; E1 from Swiss-Prot's serine palmitoyltransferase LCB2, K00654). Each keeps P13's flag, now set because P4
    flags it at an edge. Roles: `housekeeping_likely` 9 to 5 (AFUA_6G00260, AFUA_6G03530, AFUA_6G03540, AFUA_6G03590 and
    AFUA_6G09440, whose class gives no role), `tailoring` 31 to 33, `other_enzymatic` 18 to 19, `te_derived` 0 to 1; no
    level, class, integrity, conflict or flag set changes, and the six genes flagged in the middle of their BGC (among
    them AFUA_6G09590, `tailoring`) keep their role and their one flag. AFUA_6G08440 is the case T346 judged P4 right on
    (UniProt Q4WMW9, protoporphyrinogen oxidase subfamily; Swiss-Prot's yeast and fission yeast oxidases its references):
    under decision 44 it is `tailoring` with both flags, as card T392 foresaw, and whether its FAD amine oxidase class
    should give `tailoring` is card T348's question; AFUA_6G00300's own E1 reference is a primary-metabolism enzyme as
    well, and whether `other_enzymatic` is a role P4 keeps is card T396's. The words change on more records: the 15
    `housekeeping_candidate` reasons name their orthologs and maps, the 75 `membership_support_weak` reasons state the
    new rule and the 9 summaries of the genes P4 acted on at an edge name the ortholog (81 gene records in all, 66 by the
    P13 reason alone). Every evidence table is byte-identical; `bgc_annotate.json` (those records, BGC_001, BGC_006 and
    BGC_007's role counts, BGC_001 and BGC_006's tailoring profiles, `reconciliation_version`,
    `metadata.reconciliation`: `by_role` and `resources`, the policies' version 1.3.0 and the two sha256s) and the exports
    (the gene and BGC tables, the GFF3, and the GenBank files of BGC_001, BGC_003, BGC_006 and BGC_007) change, and a
    re-run wrote the same gene and BGC records and version.

11. **The CAZy consensus** (decision 45, card T395, the user's choice of 2026-10-22 of none of the card's options: "consensus
    between dbcan, cupp and eggnog mapper", made precise as: a CAZy family gives the gene its CAZy class when at least two
    of the three name the same family; dbCAN alone still gives it as before; the consensus only adds classes). It is
    data and one function: P8's `consensus` block of `annotation_policies.yaml` (`min_annotators` 2; the three sources:
    dbCAN's `cazy_family` rows by feature id, CUPP's `cupp_group` rows by their `family` qualifier, eggNOG-mapper's
    `orthology_cazy` rows by feature id) and the `cazy_consensus` identifier of the three CAZy classes in
    `annotation_class_map.yaml` (GT; GH, CE, PL; AA), read by `reconcile.cazy_consensus`: the families, at the family
    level (the part before the first `_`), that at least two *annotators* name among the gene's informing rows (the rows
    of an ignored or unfinished annotator are not there: the switch of T338 and an annotator the run did not finish
    give no vote); each with the annotators that named it, in the order P8 lists them, and their rows. Those rows match
    the class like any row (the class's evidence names the tools that agreed, and its summary says it: "CAZy family
    GT31 is named by CUPP and eggNOG-mapper (at least 2 of dbCAN, CUPP, eggNOG-mapper agree), which gives the class
    glycosyltransferase (P8, decision 45, card T395)."); the class keeps the level of its strongest row (E3: every
    voter's hint is E3, §5 rule 6). **No class alone**: dbCAN's own `cazy_family` row keeps its `feature` identifier in
    the class map (the dbCAN-alone rule of before, untouched), and no `feature` identifier names `cupp_group` or
    `orthology_cazy` (`tests/test_annotation_reconcile.py` checks it), so CUPP alone and eggNOG-mapper alone, or two
    families of two annotators, give none. **Adds, never removes**: a class the consensus would add while dbCAN's own
    family already gives the gene a CAZy class of another kind (dbCAN GH16; CUPP and eggNOG-mapper GT31, where GT
    precedes GH in the map) is held back, the class dbCAN's family gives stands and the disagreement is a P8 conflict
    naming the rows; a CBM family (no class of the map) gives none. An AA1, AA3, AA4 or AA7 family of the consensus is a P8
    label like dbCAN's own: an SM oxidoreductase class stands and the label is a P8 conflict whose evidence lists the
    agreeing rows. The `subclass` of a CAZy class (`subclass_from` `cazy_family`) takes the consensus family where no dbCAN
    row names it (a glycosyltransferase has no subclass in the map). P14 counts the same CAZy family from two annotators
    as one support item (`same_cazy_family_from`). `metadata.reconciliation.cazy_consensus` says what it found
    (`genes_with_consensus`, `genes_by_family`, `families_by_annotators`, `classes_added`: the genes whose class the
    consensus gave beyond the rows' own). **With P4's class vote** (decision 44, card T392; this card was rebased onto it): the
    class a consensus gives is a class that gives its role at E3, so `ProteinCall.class_vote` is built from the class chosen
    *after* the consensus (`call_protein` replaces the matches with the consensus's before it chooses the class), and P4 keeps
    that role at a BGC edge with a listed ortholog and only flags; a family one annotator names gives no class, so P4 still
    gives `housekeeping_likely`; a class the consensus holds back leaves dbCAN's class as the vote
    (`tests/test_annotation_reconcile.py::TestP8CazyConsensus::test_p4_keeps_the_role_a_consensus_class_gives_at_a_bgc_edge`).
    The class map is 1.1.0, the policies 1.4.0 (1.3.0 is T392's `class_role_kept`; both cards' rules are in it), the
    vocabulary 1.5.0.
    *Measured* (2026-10-22, this host, 10 CPUs; T339's NC_007199.1 tree, 9 BGCs and 177 genes, every annotator from its
    cache; the base is T339's tip `78bd3a5e` and the branch this card, eggNOG-mapper's rows re-made by the new code from the
    `.emapper.*` files its 2,220 s run kept (the rows version changed, so a cache would search again; nothing else of it
    is touched), CUPP run again for real (10.9 GB: its rows version changed too); the whole run takes 6 s without `--cupp`
    and 30 s with it). **Class, role, level, subclass, integrity and flags: identical on all 177 genes, with `--cupp` and without; the
    consensus added no class** (`classes_added` empty): every family two annotators name is one dbCAN names too. The
    genes that change are those whose family two or three annotators name: with `--cupp`, 10 (GH75, GH3, GH16, AA9, GH18,
    GH128, GH55, AA7, GH93, GT32: dbCAN with CUPP on 5, with CUPP and eggNOG-mapper on the other 5) gain the sentence and
    the voters' rows in the class's `evidence_ids`; FmqD's (AFUA_6G12070) P8 conflict, an AA7 label beside the VAO/BBE
    class that stands, lists CUPP's AA7 row too; without `--cupp`, the 5 genes whose family eggNOG-mapper names beside
    dbCAN (GH3, GH16, AA9, GH18, GH55) change the same way. The informative rows of a gene grow by its eggNOG-mapper
    CAZy values (7 rows on 5 genes) and its CUPP row (11), and its support items (P14: a family two or three annotators
    name is one) by none of those that another annotator names too, so with `--cupp` every gene has the support items
    of the default run but AFUA_6G00520 (CUPP's GT31, one more) and AFUA_6G09540 and AFUA_6G09780, one more each (CBM1 and
    CBM14, which only eggNOG-mapper names); T339's tip counted a CUPP row as one more item. No BGC summary changes; the
    report's counts by role, level, class, flag and conflict are equal. The three tools, gene by gene (every gene with a
    family from any of them; eggNOG-mapper's seven values are all `low` confidence, its own cascade tier, which no rule
    reads):

    | gene | dbCAN | CUPP | eggNOG-mapper | consensus |
    |---|---|---|---|---|
    | AFUA_6G00500 | GH75 | GH75 | - | GH75 (dbCAN, CUPP) |
    | AFUA_6G00520 | - | GT31 | - | none: CUPP alone |
    | AFUA_6G03570 | GH3 | GH3 | GH3 | GH3 (all three) |
    | AFUA_6G08510 | GH16 | GH16 | GH16 | GH16 (all three) |
    | AFUA_6G09540 | AA9 | AA9 | AA9, CBM1 | AA9 (all three); CBM1 only eggNOG-mapper, no class |
    | AFUA_6G09780 | GH18 | GH18 | GH18, CBM14 | GH18 (all three); CBM14 only eggNOG-mapper, no class |
    | AFUA_6G09790 | CBM50 | - | - | none: dbCAN alone, no class for a CBM |
    | AFUA_6G11960 | GH128 | GH128 | - | GH128 (dbCAN, CUPP) |
    | AFUA_6G11980 | GH55 | GH55 | GH55 | GH55 (all three) |
    | AFUA_6G12070 | AA7 | AA7 | - | AA7 (dbCAN, CUPP): a P8 label, the VAO/BBE class stands |
    | AFUA_6G12120 | GH93 | GH93 | - | GH93 (dbCAN, CUPP) |
    | AFUA_6G14040 | GT32 | GT32 | - | GT32 (dbCAN, CUPP) |
    | AFUA_6G14050 | AA7 | (marked `!`) | - | none: dbCAN alone, a P8 label as before |

    No gene has the tools name different families that give different classes. **AFUA_6G00520**, the gene T339 and this
    card's question were about (CUPP GT31, 197.9; dbCAN's dbCAN-sub GT31 and DIAMOND GT0, so no dbCAN row), **stays
    `unknown_conserved` at E3**: eggNOG-mapper has no CAZy value for it (a Fungi-level group of no known family,
    `UNK.G5X4@4751|H-4`, COG category `S`, no KEGG ortholog; InterPro calls it a β1,3-galactosyltransferase, PANTHER
    PTHR23033, which the class map does not read), and dbCAN's single-method family name is no `cazy_family` row, so no
    two annotators name GT31. Whether a dbCAN method's own family name should be a vote was card T399's question, which the
    user answered yes on 2026-10-22 (decision 46): §23.12.
    *Re-measured after the rebase onto T392 and T339's merge* (2026-10-21, the same two trees, `--cupp` and without, the
    reconciliation alone: the annotators' kept evidence tables, 16,801 and 16,812 gene rows, read back into the merged
    `reconcile`, because T343 put the TreeGrafter script's sha256 in InterProScan's cache key and the CLI would have run
    InterProScan again, 82 min; the harness reproduces T392's own report on T392's tree for all 177 genes, summary, evidence
    ids and conflicts included). Against this card's report the 15 genes P4 flags differ and nothing else (T346's list, T392's
    rule: AFUA_6G00510 `tailoring`, AFUA_6G09470 `te_derived`, AFUA_6G08440 `tailoring`, AFUA_6G00300 `other_enzymatic`,
    `housekeeping_likely` on 5 genes); against T392's report class, role, level, subclass, integrity and flags are identical
    on all 177 genes, with and without `--cupp`, and only the consensus's own changes remain (5 genes without `--cupp`,
    10 with it and the AA7 conflict's CUPP row; every summary with `--cupp` counts one annotator more). The consensus added
    no class (`classes_added` empty), so P4's class vote met no consensus class on this chromosome: the unit test above does.

12. **dbCAN's vote where its own rule kept no row** (decision 46, card T399, the user's choice of 2026-10-22, option A of the
    card, against its recommendation to leave it as built: "a family named by dbCAN-sub or dbCAN-HMM alone (never DIAMOND
    alone) counts as dbCAN's vote in decision 45's CAZy consensus where dbCAN's two-of-three-methods rule kept no
    `cazy_family` row"). *What the tool gives*: run_dbcan's overview records each method's call in its own column
    (`dbCAN_hmm`, `dbCAN_sub`, `DIAMOND`, `#ofTools`, `Recommend Results`: `dbcan/IO/OverviewGenerator.py`,
    `determine_best_result`, and `dbcan/constants/OverviewGenerator_constants.py` of the 5.2.9 tag), and its own
    recommendation takes any two tools whatever their family (`MIN_TOOLS_FOR_RECOMMENDATION` 2: a protein with a dbCAN-sub
    hit and a DIAMOND hit of another family is recommended by its dbCAN-sub model), where FunSuite's rule asks the same
    family twice; a protein only DIAMOND hits is never recommended (`#ofTools` 1). *What was built*: a feature type of its own,
    `cazy_family_candidate` (vocabulary 1.6.0, §4.1, §19.5), written by `dbcan` for each family the dbCAN HMM or dbCAN-sub
    names and the agreement rule kept no `cazy_family` row for, never for a family only DIAMOND names, E4 (§5; P8's caps
    hold it there too). A feature type and not a qualifier of `cazy_family` because that type means dbCAN's own
    recommendation in every reader (the class map's `feature` identifiers give a class alone from it, P8's AA label, CUPP's
    comparison, the summary) and a type of its own gives no class alone by construction: no `feature` identifier of the class
    map names it (`tests/test_annotation_reconcile.py` checks it) and its hint is E4, so even a drifted E3 hint is capped
    (P8's cap). Each P8 source now lists its `feature_types` and dbCAN's names its `candidate_feature_type`: the
    annotator votes once for a family whatever its rows (a `cazy_family` row and a candidate of one family never both exist
    and would count once; two candidates of one family are one vote), and a summary says that dbCAN's vote is its candidate
    row. The policies are 1.5.0, the vocabulary 1.6.0, the class map's comment only (its version stays 1.1.0). *The cache*:
    the rows are made from run_dbcan's kept tables alone, so the annotator's rows version moved from the cache key
    (which a change re-runs run_dbcan for: 35 to 54 s a chunk on a quiet host, 126.5 s here at 4 CPUs beside two other
    jobs, 4.1 GB of memory, per chunk of 2,000 proteins) to the runner's reading key (T333) with `Dbcan.reread`: a tree
    written before this card re-reads its chunk from `raw/dbcan/<chunk>/` (T395's NC_007199.1 tree: **1.5 s**, run_dbcan
    not run; the rows of that re-read and of a real run from nothing are byte-identical).
    *Measured* (2026-10-22, this host; T395's NC_007199.1 trees, 9 BGCs and 177 genes, with `--cupp` and without; dbCAN
    through the real `funsuite bgc-annotate --annotators dbcan` from the cache, reconciliation alone for the rest because
    T343's cache key forbids the CLI's full run, the harness of T395): **dbCAN writes 27 rows where it wrote 25; the 25
    are byte-identical and the two new ones are the candidates** AFUA_6G00520 `GT31` (dbCAN-sub `GT31_e197` at 166-279,
    i-Evalue 3.3e-35, 0.99 of the model; DIAMOND GT0; run_dbcan's own recommendation `GT31_e197`) and AFUA_6G12030 `CBM67`
    (dbCAN-sub `CBM67_e56` at 129-227, 1.0e-27, 0.53 of the model; DIAMOND GH78; recommendation `CBM67_e56`); no dbCAN HMM
    names a family alone on these 177 proteins, and the 43 family names DIAMOND alone gave (T272, §19.8) give nothing.
    **Without `--cupp`: no gene's class, role, level, subclass, integrity or flags changes** (the two genes' summaries count
    one more support item: 14 and 30 where there were 13 and 29), `by_role`, `by_level` and `by_class` are equal and
    the consensus found nothing new (eggNOG-mapper names no CAZy family for either gene). **With `--cupp`: AFUA_6G00520
    becomes `glycosyltransferase`, role `tailoring`, E3** (CUPP's GT31 and dbCAN's candidate: "CAZy family GT31 is named by
    dbCAN and CUPP (at least 2 of dbCAN, CUPP, eggNOG-mapper agree), which gives the class glycosyltransferase (P8, decision
    45, card T395). dbCAN's vote for GT31 is its candidate row: a family one of its methods names, for which its own
    agreement rule kept no family row (E4, decision 46, card T399)."), its evidence naming both rows; its level stays E3
    (the gene had E3 evidence already) and its flag `membership_support_weak` stays. AFUA_6G12030 (CBM67, no CUPP call and
    a CBM maps to no class) is unchanged. **One more gene changes, by the rules of P4 and P13 and not of this card:**
    AFUA_6G00510 (BGC_001's medium-chain dehydrogenase, `tailoring`, E3, class and role and level unchanged) loses
    `membership_support_weak` and P4's sentence ("P4 keeps the role ... at a BGC edge with the primary-metabolism KEGG
    ortholog K00002") and keeps `housekeeping_candidate`: P4's edge is "no gene with a miner core call or an E1-E3
    biosynthetic role lies between it and the end of the BGC's genes on its side", and AFUA_6G00520, now an E3 `tailoring`
    gene, lies between it and the end of BGC_001 (AFUA_6G00530 is the last gene). The BGC records follow: BGC_001's
    `role_counts` (`tailoring` 1 to 2, `unknown_conserved` 13 to 12), `tailoring_profile` (`glycosyltransferase` 1 added)
    and `unknown_fraction` (0.536 to 0.5); the run's `by_role` (`tailoring` 33 to 34, `unknown_conserved` 76 to 75),
    `by_class` (`glycosyltransferase` 1 to 2), `flags` (`membership_support_weak` 75 to 74), and `cazy_consensus`
    (`genes_with_consensus` 10 to 11, `families_by_annotators` `dbcan+cupp` 5 to 6, `classes_added` `glycosyltransferase` 1).
    The levels are equal on all 177 genes. A consensus class that moves a BGC's biosynthetic edge moves P4's edge the same
    way (T395's consensus had added no class on this chromosome, so this is the first time it shows). The eggNOG-mapper
    `low` confidence values of the card's second question stay as built: every value votes, its tier recorded, read by no
    rule (not put to the user).

13. **The EC consensus** (P17, card T474, decision 58 U2, comparison rows A10, A12 and A19; policies 1.15.0). The rule, the families, the
    vetoes and the tie to a KEGG ortholog are §6.2 P17; the code is `bgc_annotate/ec_consensus.py` (a pure function of one protein's
    rows, the classes and integrity labels reconciliation chose, T493's assessments and the settings), called from `call_protein`
    where `_gene_ecs` was; `ec_calibration.py` is the calibration path (below). `GeneAnnotation.ec` is the accepted ECs, `ec_votes` the
    votes (`EcVote`, `EcVoteSource`, data dictionary §8.B1, §8.B2), `ec_rule_version` `"1"`; the gene table adds `ec_support`, the GFF3 and
    GenBank `fs_ec` and `fs_ec_support`; the summary says the accepted ECs with their families ("EC numbers (P17 consensus): EC:2.3.1.-
    (ORTH+REF)."), the single-family ones ("Not accepted (one family): ...") and the rejected ones with their reasons; the veto of a
    class prefix is also a P17 conflict. The runner opens the pinned ENZYME release to name the votes (`_ec_names`: `enzyme_name`, the
    accepted name of a complete EC, the class name of a partial one) and `ec_predictor_hitec` declares `ec_fields` and requires `enzyme`
    since T474, so its ECs are checked like the others. `metadata.reconciliation.ec_consensus` is the account (data dictionary §8, the
    report's `metadata`). **Measured on Af293** (`GCF_000002655.1`, the 1,066 genes of its 53 BGCs; the tree of T493 with the caches of
    T491's `reference_homology` (builder 4), T471's `ec_predictor_hitec` and T477's `merops`, every annotator served from its cache
    except `antismash_harvest`, `context_ingest`, `catalytic_integrity`, `merops` and `p450`, which a guard allowed to run (in
    process or in seconds) while it refused every other annotator's tool, so InterProScan could not run; the base is the same tree reconciled by `round14-base`'s code, policies 1.12.0;
    32 s and 2.05 GB each, `--cupp`, 4 CPUs): **genes with an EC 332 to 173** (188 lose every EC, 29 gain one, 144 keep one; EC
    assignments 445 to 178, distinct ECs 274 to 107). **No gene's role, level, class, subclass, reaction class, integrity, localization,
    flags or conflicts but P17's changed** (the 643 summaries that mention an EC changed in words; 3 genes gained a P17 conflict).
    Accepted ECs by the families that support them, as *R. edulis* Table S-F3 tabulates them: `ORTH+ML` 102, `ORTH+REF` 36,
    `ORTH+REF+ML` 19, `ORTH+ML+FAM` 8, `REF+ML` 7, `ORTH+FAM` 5, `ML+FAM` 1 (178 accepted votes, 100 of 3 fields and 78 complete);
    single-family votes: `ORTH` 390, `ML` 338, `REF` 61, `FAM` 4; rejected: 18 eggNOG ECs left out of the orthology vote for a
    withheld KO (13 distinct (EC, KO) pairs, among them 2.3.1.161 / K20981 on 4 genes, 1.14.14.119 / K17826 on 3), 3 by a class
    prefix (veto a), 1 by a degraded catalytic domain (veto b) and 3 by ENZYME (veto c: CUPP's `2.4.1.0` twice and `1.10.3.0`, a `0`
    serial that is no EC), 631 proposals of fewer than 3 fields never listed. **No gene carries an EC one family alone proposed** (every
    accepted vote has at least two families; the model refuses one with fewer). The genes the card names: the four HR-PKS
    AFUA_1G01010, AFUA_2G01290, AFUA_3G01410 and AFUA_3G02530 carried 2.3.1.161 (with 2.3.1.179 and 2.3.1.85); **2.3.1.161 is on none of
    them**: eggNOG-mapper names it through K20981 (LovB), a KO the specificity table flags (R1, R2, R4) and KOfam gives no threshold,
    so it is unsupported and the EC is left out of the orthology vote, and no other family proposes it; AFUA_1G01010 ends with `EC:2.3.1.-`
    (ORTH from the FAS ECs 2.3.1.85 and 2.3.1.179, REF from its Swiss-Prot hit), the other three with no EC (2.3.1.85 and 2.3.1.179 stay
    ORTH votes). gliI (AFUA_6G09640) loses 4.4.1.14 (ACC synthase, ORTH alone) and carries `EC:2.6.1.-` (ORTH+REF), the aminotransferase class
    (on this tree its level is E3 and it has no reaction class). pyr3 (AFUA_6G13940) loses 1.11.1.7 (ORTH alone), psoA (AFUA_8G00540, E1) 2.3.1.179 and 2.3.1.85 for `EC:2.3.1.-` (ORTH+REF),
    fsqF (AFUA_6G03480) loses 6.2.1.3 (ORTH alone), and GliA (AFUA_6G09710) and the three other genes with 6.3.5.3 (three of the four are MFS
    transporters) lose it (ORTH alone). Observations. (1) **The R4 row costs the complete ECs of characterised proteins**: until T437 a
    reference proposes three fields even at identity 1.0, so a complete EC needs two other families (ORTH+ML, ORTH+FAM, ML+FAM) and
    `REF+ML` accepts the parent (7 accepted votes); T437 and T438 lift it. (2) Two of the three class vetoes are oxidoreductases (1.16.1.-,
    1.14.19.18) on proteins whose only class is `tcdb_transport_system` from a TCDB class 5 row (redox carriers): its `ec_prefixes`
    (`7.`) leave no room for them, so the veto is right by the class map and probably wrong about the protein (curation of the class map,
    card T348). (3) HIT-EC proposes for most proteins (338 single-family votes, 631 proposals of 1 or 2 fields): the votes are the
    record, the consensus needs a second family. (4) `bgc_annotate.json` grows from 12.56 to 13.34 MB (the votes with their sources).
    **Not measured**: precision and recall by identity bin and EC depth (T441's leave-own-species-out on Swiss-Prot Fungi's experimental
    ECs, T445's rule, T460's minimum n) and the HIT-EC sweep 0.4, 0.5, 0.7, 0.9: neither T441 nor T460 is built. `ec_calibration.py` is
    the path and the report structure: `calibrate(decisions, truth, min_n=...)` gives, for the consensus and for each family, the
    precision and recall by identity bin (`<0.30`, `0.30-0.50`, `0.50-0.70`, `>=0.70`) and EC depth (3, 4), or `not_assessed` with `n`
    below `min_n` (an argument with no default: T460 sets it), and `sweep(cases, rule, values, "ec_ml_min_probability", (0.4, 0.5,
    0.7, 0.9), truth, min_n=...)` decides every gene again for each value of any one setting.

14. **The BGC's MIBiG analogue (T480, decision 58 U4, comparison rows C15 and C17; `mibig_entry_similarity.choose_analogue`,
    `funsuite-heuristic:mibig-analogue`).** `BgcAnnotationSummary.mibig_analogue` (`MibigAnalogue`, data dictionary §8.E1) is the best
    reference among the eligible BGC rows of three sources (since T598 the third is FunBGCs; the field keeps its name): the `mibig_hit` rows of `context_ingest` (KnownClusterBlast on MIBiG 4.0, all
    taxa; item 9 of §13), the `mibig_entry_similarity` rows of `reference_homology` (MIBiG 5.0rc1, fungal entries; §17 item 13) and the `funbgcs_entry_similarity` rows of `reference_homology`
    (the entries of FunBGCs, source `funbgcs_entry`, whose release is FunBGCs' pinned snapshot and never worded as MIBiG's; §17 item 16).
    Order: the highest `similarity_one_to_one`, then the larger reference, then KnownClusterBlast (a final release) before
    `reference_homology` (a pre-release) before `funbgcs_entry`, then the accession. A summary written before T598 has the first two sources in each per-source record and loads unchanged, saying nothing of FunBGCs. The record carries the hit's source, release (`4.0`, `5.0rc1
    (pre-release)`), release status, similarity, genes and evidence id, the other eligible hits as `alternatives`, which sources ran
    in this run and how many hits each judged and found eligible. `status` is `chosen`, `none_eligible` (a source ran and no hit may
    name the BGC) or `not_assessed` (neither ran); `known_cluster` is `curated_match` or `weak_similarity` and never a novelty claim
    (`no_reference_match` stays `context_ingest`'s, which knows whether the MIBiG search ran). It is made in the BGC summary loop from
    the BGC rows of the annotators that finished and reads no number of its own (eligibility is in the rows); a summary written before
    has `null`, which says nothing. The annotated BGC table gets `annotation_mibig_analogue`, `_source`, `_release`, `_similarity` and
    `annotation_mibig_known_cluster` (data dictionary §8.K). Chemical Structure and the steps after do not read it (decision 30;
    Chemical Structure keeps T479's `analog_hit` from the consolidated report). The web reads it since T524, in ONE place, `web/src/utils/annotationRecord.ts` `mibigAnalogue()` (the T281 and T503 one-reader scans keep `.annotation` and `mibig_analogue` there and the consolidation's top hit out of that file); `web/src/utils/knownCluster.ts` `bgcKnownCluster()` joins it to the verdict on the top hit: a chosen analogue makes the BGC a curated match named by it, and the cell, the dashboard's top-hits table, the Explorer, the network's drawer and the BGC Annotate tab say which reference names the BGC, which source said so (KnownClusterBlast, or the similarity to the fungal MIBiG entries) and the MIBiG release the hit records (`5.0rc1 (pre-release)`; since T536 KnownClusterBlast itself may be 5.0rc1); the top hit stays beside it as evidence. An analogue that is `none_eligible` or `not_assessed` changes no status and is said in the wording. Similarity of gene content, never an identification or a novelty claim.
    Since T523 (decision 61) the `mibig_entry_similarity` rows it reads are those with at least two matched genes (§17 item 13): none
    of the dropped rows could be eligible, so the chosen analogue and its alternatives are the same on Af293 (53 of 53), and the entries
    left out are counted per BGC in `judged_below_floor` (reconciliation's `mibig_below_floor`, from the annotator's summary) and count
    as hits judged, so every `known_cluster` is what it was (`weak_similarity` for a BGC whose only entries were below the floor, 18 BGCs);
    only `judged` falls, by exactly that count.
15. **Predicted product names** (P18, card T476, decision 58 U3, comparison rows A15, A12 and B19; policies 1.19.0, class map 1.5.0). The rule, the rungs and the
    tables are §6.2 P18 and §29; the code is `bgc_annotate/product_names.py` (a pure function of one protein's rows, the classes and EC votes reconciliation
    decided and four package tables), called from `reconcile` through `naming.predict_product` for every gene, after the call. `ProteinCall.rows` and
    `e1_rows`, `GeneInput.protein_length` and `ProteinClass.product_name` carry what it reads. It moves no role, class, level, flag or conflict (base against
    branch on Af293: no field of any summary outside the seven product fields differs). `metadata.reconciliation.product_names` adds
    `predicted_product_by_rung`, `predicted_product_method`, `predicted_product_rule_version` and `predicted_product_tables`.

16. **Review flags: a TF call without a DNA-binding domain, a split TF gene, a Zn2Cys6 motif, a fused gene model (T484, decision
    58 U7, comparison rows B21, B23 and B27; policies 1.20.0, vocabulary 1.12.0).** Four flags, each a gene's `AnnotationFlag` with
    its reason and the rows it rests on, and none changes a role, a level, a class, an integrity label, a conflict or the EC
    (the MHR-only call keeps E3; capping it, D3, and capping orthology-only genes, D2, were not done). **`tf_without_dbd_check_gene_model`**
    (P12): the protein's `tf_candidate` row says `tf_basis` `tf_specific_non_dbd`; the reason names the fungal-specific domain(s)
    and the causes to check (a truncated 5' end, a split gene, a frame error, an assembly break). **`possible_split_tf`** (P12,
    set beside the first): the previous or the next gene of one of the gene's BGCs (the BGC's gene list is in genomic order),
    on the same strand (`GeneInput.strand`, from the consolidation; a strand that is not recorded, `0` or absent, is never the
    same), has a `tf_subtype` row (a Zn(2)Cys(6) protein) whose `fungal_specific_domain` is empty; only the MHR-only gene carries
    it, and a neighbour outside the scope's BGCs is not seen. **`dbd_motif_noncanonical`** (P12): the `tf_candidate` row says
    `zn2cys6_only_dbd`, the `tf_subtype` row's `cysteine_spacing.canonical` is false and the integrity label of PF00172 (the
    rule `zn2cys6_zinc_cluster` of `catalytic_integrity`) is not `competent` - or the protein has none, because a Zn(2)Cys(6)
    domain that only CDD and PROSITE match has no Pfam domain to assess; the reason says which. **`possible_fused_gene_model`**
    (§6.1 rule 3, the `fused_gene_models` section of the policies): two classes whose default role is an enzyme or transport
    role (`tailoring`, `precursor_biosynthesis`, `activation_processing`, `other_enzymatic`, `transport`), each with at least one
    InterProScan `domain` row that has a position, and no domain of one sharing a residue with a domain of the other (the
    project's overlap formula). A protein that matches a class of `exempt_roles` (`scaffold_biosynthesis`, `starship_machinery`,
    `te_derived`) is not assessed: a PKS carries methyltransferase and reductase domains in its modules, and a PKS-NRPS hybrid is
    two scaffold classes. The domains of the two cited natural fusions are no span: the P450-reductase partner (PF00258, PF00667,
    PF00175, the domains p450 flags as `cyp_fusion`; the fungal P450foxy, PMID:8830036) and the animal heme peroxidase domain of
    the fatty acid dioxygenase-P450 fusions (PF03098; PpoA of *Aspergillus nidulans*, PMID:19286665); today's class map names
    none of the four, so a P450-reductase or P450-peroxidase protein has one class in any case, and the exclusion keeps them out
    should a class ever name one (a test maps PF03098 to a class to prove it). The flag cannot tell a merged gene model from a
    natural bifunctional enzyme: it says there may be two genes, and the class order's single class is the first of them.
    *Measured* (Af293, the same run as §15 item 12, base `round14-tip` `8352b730` against the branch, both from the same cached
    tree, 1,066 genes): **no gene's role, level, class, subclass, integrity, EC, conflicts or any other field changed** (0 of
    1,066), the pre-existing flags are unchanged, and the only differences are the new flags and, on those 14 genes, their
    `evidence_ids` and the `Flags:` sentence of their summary (the summaries are equal once that sentence is removed):
    `tf_without_dbd_check_gene_model` **10** (AFUA_1G17240, 2G17895, 3G03515, 3G14600, 3G14750, 4G14680, 4G14712, 5G01662, 6G00400,
    6G12020: the 10 of 66 TF genes that rest on PF04082 or PF11951 alone), `possible_split_tf` **0** (none of the ten has a
    Zn2Cys6 gene next to it in its BGC; the only TF neighbour of any of them is AFUA_5G01650, a bZIP), `dbd_motif_noncanonical`
    **3** (AFUA_4G14660, 5G00290, 6G03430: the three Zn(2)Cys(6) proteins with no canonical spacing; each is matched by CDD and
    PROSITE only, so PF00172 has no integrity row), `possible_fused_gene_model` **1** (AFUA_8G00440, FAD-dependent monooxygenase
    PF00743 12-215 and SAM-dependent methyltransferase 582-881). Two PKS genes (AFUA_2G01290, AFUA_3G14700) were flagged before
    the exemption of the scaffold roles: the methyltransferase and medium-chain reductase domains of their modules. AFUA_8G00440 is
    PsoF, UniProt Q4WAZ0 "Dual-functional monooxygenase/methyltransferase" of the pseurotin cluster (PMID:24939566): a
    characterized natural bifunctional enzyme, which the flag, by design, does not tell from a merge. A follow-up could let an E1
    characterized reference that covers both domains lift it; it is not done.
17. **A protein DeepTMHMM2 gave no full-length topology has its transmembrane count not assessed** (T501, decision 58, comparison row C21's
    second half; policies 1.22.0, vocabulary 1.13.0; `reconcile._tm_source`, `localization.topology_failures`). T482 made the check and T481 the
    `tm_topology_check` row; this card makes reconciliation read it per protein. *The rule:* `tm_count_sources` names, for DeepTMHMM2, the
    `not_assessed_feature_type` `tm_topology_check`; a protein with such a row skips DeepTMHMM2 as its TM source (when DeepTMHMM2's tool run is
    done) and the next source counts (Phobius, when its tool run is done, `tm_count` is then its count and the summary says so); when none does,
    `GeneAnnotation.tm_count` is `null` (**not assessed, never `0`**) and the gene carries the flag `tm_topology_not_assessed` (P7; the check row is its
    evidence, and so are the segments of the partial prediction, a lower bound that is never the count). *What reads the source:* P7's mismatch
    (`tm_count == 0`) cannot fire for such a protein; its TC family rows of a membrane class are capped at E4 and flagged `tm_unchecked` exactly like a
    run with no TM source (the reason names DeepTMHMM2's missing topology), unless a segment of the partial prediction exists (that is a membrane
    segment: the row is consistent); the classical-secretion class reads the same per-protein source and still counts a helix of the partial prediction
    after the signal peptide as a reason against; the candidate table of `p450` (`tm_helices`) says `not assessed (no full-length DeepTMHMM2
    topology)` instead of `0`. *Every protein, however many:* the run's record names the first 200 with their genes (`not_full_length`) and every other
    failing protein apart (`not_full_length_rest`: `md5`, `length`, `problem`), because `interproscan_ingest` asks the checker for all of them
    (`check_deeptmhmm2_topologies(listed=None)`) when it assembles the run of the scope from each chunk's kept `deeptmhmm2_predictions.json`;
    `localization` makes a row for each (and the proteins' digest holds it). *The contract:* `models.py` (`AnnotationFlagName`, `tm_count`'s
    comment), `bgc.ts`, `annotationRecord.ts` (`tmCount` is `value`, `not_run` or `not_assessed`, with the flag's reason after "Not assessed:"; a
    count of `0` is a count), data dictionary §8, `dataIngestion.test.mjs`; a report written before the card loads unchanged (an integer stays a
    count, a `null` is a `null`). *Measured on Af293* (`GCF_000002655.1`, 1,066 genes, the tree of T484 cloned twice, base `12812f3c` against this branch,
    reconciled on the caches with no tool searching but the annotators allowed to re-read: 40 s): the cached chunks of `interproscan_ingest` were run
    before T482, so the run's record says `not_recorded` (0 of 1,065 proteins checked): **how many Af293 proteins DeepTMHMM2 gave no full-length
    topology is not known from this tree** and no row is made; every gene summary, evidence table, derived table and export is byte for byte the
    base's (78 of 80 files; the other two are the report, which differs in the versions, the four reading keys of the annotators whose reading key
    holds the vocabulary version and the new flag's zero count, and the run's record, which gains an empty `not_full_length_rest`).

17. **P9 reads PF00135 (T504, split off T486, the annotation pack of 2026-10-28, board decision 58; policies 1.21.0).** P9's list of
    the hydrolase models, `hydrolase_integrity_pfams`, was `[PF00561, PF07859, PF12697]` (Abhydrolase_1, _3, _6). T486 gave PF00135
    (COesterase, the type B carboxylesterase / cholinesterase family) the rule `carboxylesterase_triad` (§16) and the class
    `alpha_beta_hydrolase`, but left the list alone, so a `degraded` PF00135 protein beside a multicopper oxidase was not flagged,
    although it is the spec's own example (§4.4): VdtD of *Paecilomyces variotii* (UniProtKB A0A443HK52, "Inactive
    carboxylesterase-like protein VdtD"; Hu, Li and Chooi, *J. Am. Chem. Soc.* 2019, PMID 31045362: "an α/β hydrolase-like protein
    lacking the catalytic serine" that "acts like a dirigent protein to control the stereoselectivity of the coupling catalyzed by"
    the multicopper oxidase VdtB; Urquhart et al., *Fungal Biol. Biotechnol.* 2019, PMID 31304040: the serine of the G-X-S-X-G
    motif is an aspartate in VdtD, as the serine is absent from the neuroligins and thyroglobulin). The list is now
    `[PF00561, PF07859, PF12697, PF00135]`. Nothing else in P9 moved: the class of the hydrolase (`alpha_beta_hydrolase`), the partner
    class (`multicopper_oxidase`, Pfam PF00394 and the class map's other matches), the flag, its reason and the rows it cites.
    **Decision: any lost essential site, not the nucleophile alone.** The flag reads the integrity label of the domain, as it does
    for the other three models, and a label is `degraded` when any essential site of the model's rule is lost. For PF00135 the three
    sites (the serine, the histidine and the acid) are each essential because each one, replaced by alanine, leaves the enzyme
    without detectable activity in the two references that were mutated (human carboxylesterase 1, PMID 12022871; human
    acetylcholinesterase, PMID 1517212; §16). The flag says that a hydrolase of the family is catalytically dead and sits beside an
    oxidase, and it adds that a non-catalytic role is possible; a dead enzyme lacking the histidine or the acid is as dead as one
    lacking the serine. The literature that names the nucleophile is the evidence for VdtD itself (UniProtKB's caution: "Lacks the
    conserved active serine at position 228 and does not have carboxylesterase activity"; measured here, Asp at 228) and a
    diagnostic for inactivity (the G-X-S-X-G motif), not a finding that a hydrolase which lost another site cannot act as a dirigent
    protein, and no report of one was found: the two other fungal members that read `degraded` are aacG of *A. aculeatus* (the
    aspkyncin diketopiperazine cluster, PMID 40137209; UniProtKB: "the function of aacG within the pathway has still to be
    characterized") and FDB34 of *F. verticillioides* (the benzoxazolinone detoxification cluster FDB2, PMID 26808652), and the
    entries read here describe no dirigent role for either. Requiring the nucleophile would also put PF00135 on a different footing from the three other models, whose `degraded`
    is the loss of the nucleophile or of the histidine. No switch was added: the flag is a review pointer that changes no role, level or
    class, and it cites the degraded `integrity_status` row, whose `lost_essential_sites` qualifier names the site, so a reviewer who
    wants the narrower reading reads it there. *Measured, the real sequences* (the package's own `hmmalign` and labels on the
    pinned PF00135 model, the three UniProtKB sequences): VdtD (583 residues) `degraded`, coverage 0.90, nucleophile substituted
    (D228, the serine's state), histidine H479 and acid E361 present; aacG (A0A1L9X9H4) `degraded`, histidine substituted (S434);
    FDB34 (W7MSI0) `degraded`, acid substituted (N339). *Measured, Af293* (`GCF_000002655.1`, 1,066 genes, the tree of 29 October
    re-run on its caches with no tool searching, base `12812f3c` against this card): **no gene changed in any field, flag, conflict,
    summary or evidence id**; `dirigent_like_candidate` stays at 0. There was no case to find: the genome has one PF00135 protein,
    AFUA_7G01180 (BGC_048, `competent`), and its three multicopper oxidases (AFUA_2G17530, AFUA_2G17540, BGC_010; AFUA_4G14490,
    BGC_026) share no BGC with any of its eight `alpha_beta_hydrolase` genes. The VdtD case is shown by unit tests
    (`tests/test_annotation_reconcile.py::TestP9Dirigent`): a `degraded` PF00135 protein beside PF00394 is flagged, a `competent`,
    `truncated_model` or unlabelled one and one with a P450 or a multicopper oxidase of another BGC is not, and the state before the card
    (PF00135 in no list) does not flag.

18. **Transfer reliability is separated from catalytic integrity: E1 needs no destroyed site, and the reaction class is cut by identity (T438, board
    decision 56, Q2 D-A1 and D-A2, comparison rows C06 and C09; policies 1.26.0, vocabulary 1.17.0).** Until this card E1 needed a *positive*
    integrity verdict (`competent` or `not_applicable`), so a characterized reference at 100 % identity gave nothing for a gene no residue rule
    covers (gliP, the gliotoxin NRPS, with Swiss-Prot Q4WMJ7; gliT; 177 genes of Af293, whose domains no §16 rule covers) and a four-digit,
    compound-specific EC transferred at identity 0.50 (below the 60 % Tian & Skolnick, J. Mol. Biol. 2003, give for the fourth digit; Addou et al.,
    J. Mol. Biol. 2009). The user's decision of 2026-10-28 (decision 56): `not_assessed` no longer blocks E1 for any relation; only `degraded`
    blocks it, and `truncated_model` warns unless the truncation covers the catalytic position.
    - **The gate** (P16 in `annotation_policies.yaml`: `e1_blocking_integrity`, `e1_truncated_blocks_when`, `e1_unchecked_flag`,
      `e1_truncated_flag`; `reconcile._e1_integrity_gate`). A characterized reference is E1 (P1's other conditions unchanged) unless a catalytic
      domain of the gene is `degraded` (an essential residue of a T277 rule is lost), or is `truncated_model` **and** its `integrity_status` row lists
      an essential site in `uncovered_essential_sites` (the alignment does not reach it) or `lost_essential_sites` (a substituted or deleted one):
      the truncation then covers the catalytic position. A `truncated_model` domain whose essential sites are all reached (the alignment is only
      shorter than `integrity_min_model_coverage` of the model's extent) keeps the E1 and the gene carries `e1_truncated_integrity`. An integrity that
      is `not_assessed` (no rule covers the gene's domains), `not_applicable` (a class that is no enzyme family) or not recorded
      (`catalytic_integrity` did not run) does not block; an E1 gene **no residue check read** carries `e1_without_integrity_check` and
      `GeneAnnotation.integrity_checked` is `false` (`true` when at least one domain was assessed; `null` for a gene that is not E1, one whose class
      is no enzyme family, and a report written before the card). The flags change no role, class or other level; E2 still needs `competent`. The
      blocked references are named in the summary as before (`not E1: integrity degraded (PF00891: an essential residue is lost) (P16)`).
    - **The depth** (P1, `reconcile._reaction_class`, `ec_consensus.reference_ec_depth` / `cut_ec`). The reaction class of an E1 reference that
      shows an activity (T468) is its transferable EC numbers, **each cut to the number of fields decision 56's table gives** for the hit's taxon
      relation and identity: the table and the function P17's REF family reads (`TOOL_DEFAULTS["bgc_annotate"]["ec_depth_by_relation"]`, the family
      rows empty until T441 and T282 calibrate them). When T438 was built the taxon relation (T437) was not, so every hit took the R4 row: three fields from
      identity 0.60, two from 0.40, none below; since T437 only a hit whose relation is `not_assessed` does. `EC 2.1.1.293` is `EC 2.1.1.-`; an EC the reference states with fewer fields is left as written
      (`EC 1.-.-.-` stays); the summary says each cut (`The reaction class of ... is cut to 3 EC field(s) by decision 56's R4 row (taxon relation not
      assessed): EC 2.1.1.293 gives EC 2.1.1.- (P1, card T438).`). T437 gave the relation through `reference_relation()`, the one function that
      changed, and an own-species record (R0, identity 0.98 or more) transfers four fields again (`reference_ec_depth` words the relation's row). A MITE reaction is not an EC and is not cut.
    - **Split off, done by card T534 (items 19 and 20 below):** the antiSMASH active-site finder as integrity evidence for PKS-type domains (spec Q2.5;
      `antismash_harvest` reads `antismash.modules.active_site_finder` from the JSON), and a class for an E1 Swiss-Prot reference the class map has
      none for (first through its EC, then a PI-signed `reference_name_to_class.tsv`): 79 of the 181 genes that enter E1 had no protein class and kept
      the role their other evidence gave (68 of the 181 were `unknown_conserved`).
    - **Measured** (2026-10-29, the whole Af293 tree of `GCF_000002655.1`, 1,066 genes; base main `6d5bba36` against this branch, both on a copy of
      the same tree with every other annotator read from its cache, no tool run). Gene levels, base to branch: **E1 77 to 258**, E2 9, E3 943 to
      762, E5 37 (181 genes enter E1 from E3; none leaves). Of the 200 genes whose summary says a characterized reference was "not E1", 177 were
      blocked by `not_assessed`, 4 by a `truncated_model` domain that still reaches its essential sites, 6 by `degraded` (they stay), 3 by a
      `truncated_model` domain that misses an essential site (they stay), 8 by P450's identity (they stay) and 3 by a class-inconsistent EC
      (they stay): the 177 and the 4 are the 181. Flags: `e1_without_integrity_check` 177, `e1_truncated_integrity` 4. **No role, class, subclass,
      integrity, EC (`ec`, `ec_votes`) or other flag changes**; 3 genes' P1 conflict notes now say "the reference decides at E1" where they said E3. Reaction class: 27 to 138
      genes (111 of the new E1 genes have one; 68 carry `function_withheld` instead of, or beside, one); 10 genes that were E1 have their
      reaction class cut (`AFUA_8G00510` `EC 1.14.14.184` to `EC 1.14.14.-`, `AFUA_8G00200` `EC 2.1.1.293` to `EC 2.1.1.-`, `AFUA_8G00190`
      `EC 1.14.14.118` to `EC 1.14.14.-`, `AFUA_6G00300` `EC 2.3.1.50` to `EC 2.3.-.-` at identity under 0.60), 17 keep it; no E1 gene carries a
      four-field class. gliP `AFUA_6G09660` E3 to E1 (`nonribosomal_peptide_synthetase`, `EC 6.3.2.-`, `e1_without_integrity_check`), gliT
      `AFUA_6G09740` E3 to E1 (`EC 1.8.1.-`; its role stays `unknown_conserved`, no class), gliJ `AFUA_6G09650` E3 to E1. Predicted product
      names (P18, rung N3 reads the confirmed E1 Swiss-Prot hit): 35 genes change, all of them among the 181 (22 `N4_family_name`, 9 none, 5
      `N6_interpro_name` and 2 `N5_ko_definition` give way to `N3_reference_name`, e.g. `AFUA_2G17580` "scytalone dehydratase",
      `AFUA_2G17960` "chanoclavine-I aldehyde reductase").

19. **antiSMASH's active-site finder is integrity evidence for the PKS-type domains (T534, board decision 56 Q2.5, development plan §7 Q2; vocabulary
    1.19.0, policies 1.30.0).** The finder's residue checks were only text in an `antismash_active_site` row, so the PKS and NRPS genes of a BGC were
    `not_assessed` whatever antiSMASH found. `antismash_harvest` now reads every sentence through `antismash_asf_messages.yaml` and writes one
    `integrity_status` row per checked domain (§11 item 7: the table of sentences and what each means, the method `upstream:antismash-asf@<version>`,
    the scaffold half of a KS or AT sentence as a qualifier, an unrecognised sentence stopping the harvest). Reconciliation reads the rows beside T277's
    (§4.4, P16 `asf`): `integrity_domains` (`PKS_KS`, `PKS_AT`, `ACP`, `Thioesterase`) decide which domain counts toward the gene's label and blocks E1
    when degraded; a degraded `PKS_KR` or `PKS_DH` is evidence and a note of the summary. `GeneAnnotation.integrity` is also set when `antismash_harvest` is
    the only integrity source on the gene. **Measured** (2026-10-29, the Af293 tree of `GCF_000002655.1`, 1,066 genes; base main `1797e4c6` against this
    branch, on a copy of the same tree, every other annotator read from its cache, no tool run): 117 pairings read without an unrecognised sentence (53
    PKS-type domains, 64 P450); **14 genes gain an integrity of `competent`** from `not_assessed` (13 PKS genes and gliP `AFUA_6G09660`, whose ACP serine is
    found), 9 of 53 BGCs change `integrity_fraction`, and `e1_without_integrity_check` falls from 167 to 157 genes (9 E1 PKS genes and gliP are now read
    by a residue check). **No level, role, class, EC or conflict changes** (E1 244, E2 10, E3 775, E5 37 before and after); five genes carry the note that a
    domain the policy does not count is degraded: `AFUA_8G00540` (the pseurotin PKS-NRPS, E1), `AFUA_8G00370` (the fumagillin PKS, E1), `AFUA_6G13930` (E1)
    and `AFUA_1G17740`, `AFUA_3G01410` (E3), the reason for P16's list: counted as degraded, a DH in which the bacterial profiles find no triad (3 of 3 judged)
    would have taken E1 from three E1 PKS genes. Not done: the finder checks no A, C or T domain (an NRPS stays `not_assessed`), and the
    list of counted domains is the PI's to review (T571).
20. **A class for an E1 reference the class map has none for (T534, board decision 56 Q2; policies 1.30.0, class map 1.7.0).** P1 (§6.2) names a class for a gene
    with none from its confirmed E1 Swiss-Prot Fungi reference: by the reference's transferable EC numbers lying in an EC group a class `ec_defines`, then by a
    **signed** row of `resources/refhits/reference_name_to_class.tsv` (`reference_class.py`). `ec_defines` is a key of the class map, five groups (`2.1.1.`,
    `2.4.`, `2.5.1.18`, `2.7.8.7`, `3.4.`); the table has the eight seeds the card names, all `proposed`, so **no class comes from the table until the PI
    signs a row**. The unmapped entries are in `metadata.reconciliation.reference_class` (data dictionary §8). **Measured** (same trees): 244 genes are E1;
    **72 have no protein class** (the card counted 79 of 181 on its tree), of which 61 have the role `unknown_conserved`. **2 gain a class by the EC route**,
    both at E1 with a shown activity and the role their class gives: `AFUA_5G00130` (afumC, Swiss-Prot B0Y567, EC 2.4.1.-) `glycosyltransferase`, role
    `unknown_conserved` to `tailoring`, and `AFUA_8G00360` (cwhA, Q4WAY2, EC 3.4.-.-) `peptidase`, role `unknown_conserved` to `other_enzymatic`; the other 70
    stay without one and are the 68 unmapped entries (27 show an activity), 8 of them the seeds (gliK, gliT, ayg1, arp1, tpcI, tpcK, tpcL, helE, 8 genes).
    Seven seeds propose no class because no class of the class map fits their family (a pyridine nucleotide-disulfide oxidoreductase, a scytalone
    dehydratase, a questin oxidase, an EthD-domain protein, an anthrone oxygenase, a FAD-dependent 3-oxosteroid dehydrogenase) or, for gliK, Swiss-Prot's family
    line contradicts the EC; ayg1 proposes `alpha_beta_hydrolase` (Swiss-Prot: "AB hydrolase superfamily"), which the report counts as the 1 gene the table
    would name once signed (`proposed_would_give`). The classes the table can name are the class map's: a family it has no class for needs the class first (T348).
    The EC route reaches few genes because the EC groups that *define* a protein class are few (most oxidoreductase ECs, 1.-, belong to many classes
    and to none); a larger list is a PI decision (T571).

## 24. The CUPP annotator (`cupp`, T339)

The annotator `cupp` (`src/funsuite_bgc_np/bgc_annotate/cupp_groups.py`; the release, setup, pre-flight and run in
`src/funsuite_bgc_np/cupp.py`) is **opt-in** (decision 42, option A, following decision 38's opt-in pattern and decision
15): it runs only when asked for, and decision 38's default list is unchanged. It names the CUPP group, CAZy family,
subfamily and EC numbers of the CAZyme domains of every protein of the consolidated BGCs (§1; decision 41's scope) with
CUPP, the conserved-unique-peptide-pattern classifier of Barrett and Lange (Biotechnol. Biofuels 12:102, 2019,
doi:10.1186/s13068-019-1436-5; the online platform: Barrett et al., Nucleic Acids Res. 48:W110, 2020,
doi:10.1093/nar/gkaa375). It writes evidence, never a role or a level (§3.3).

1. **The release** (read on 2026-10-21 from the two Zenodo records and their archives). The CUPP authors (DTU) put two
   offline releases on Zenodo on 2026-10-08, both CC BY 4.0, both "isSupplementTo" doi:10.1093/nar/gkad385, which
   `cupp.info`'s downloads page points to:
   - record 23248690, "CUPP (Python v1.0.14)", `CUPP_v1.0.14.tar.gz` (140,768,686 bytes, md5 `eced8ed0...`): the Python
     programs `CUPPprediction.py` / `CUPPclustering.py` (psutil, scipy, numpy, matplotlib) with a 1.16 GB JSON library
     `8x2_90_v1.0.14_CUPPlibrary.json` whose newest families are GT105 and PL28. Run here on its readme's example (a scratch
     env of Python 3.12 and scipy 1.18), it answered in 26 s with 9.1 GB of maximum resident memory, and warned that
     `scipy.ndimage.measurements` goes in SciPy 2.0;
   - record 23248714, "CUPP 2023 release", `CUPP_2023.tar.gz` (373,084,597 bytes, md5 `91ab072e...`): `cupp`, "the
     implementation of the CUPP predication algorithm in RUST, offering increased annotation speed with a significant
     reduction in memory overhead" (its `readme.md`), prebuilt for x86_64 macOS, x86_64 Linux and Windows, with the library
     and meta files of release 2023.1 and a documented command line and table.
   FunSuite installs the **2023 release**: the newer library, the authors' current program (the one their readme documents
   flag by flag), and a table that states its own versions. Its readme calls it "v: 2.0.0 (before, it was called 4.0.0 but
   changed to 2.0.0)"; the binaries in the archive still answer `CUPP 4.0.0` to `--version` and write `# Version: 4.0.0`
   in their table, so the version recorded (`live`) is 4.0.0 and the provenance `upstream:cupp@4.0.0`.
2. **The installation** (setup tool `cupp`, `cupp.bootstrap_cupp`, `FUNSUITE_CUPP_DIR`, default `third_party/cupp`; no
   conda environment: the macOS binary links only system frameworks and the Linux one the C library). Setup downloads the
   archive from the Zenodo record, checks its size, the md5 Zenodo publishes and the sha256 pinned in `cupp.ARCHIVE`, and
   copies out of it, by member name (no path of the archive is ever written), only these files, each checked against its
   pinned size and sha256 (`cupp.INSTALLED_FILES`) before it replaces anything; it removes the archive and writes
   `funsuite_cupp_manifest.json` last. A member that does not match fails the setup and leaves nothing of it.

   | Installed as | Member | Bytes | sha256 (first 12) |
   |---|---|---|---|
   | `bin/x86_64-apple-darwin/cupp` | `CUPP_2023/x86_64-apple-darwin/cupp` | 2,158,768 | `86452d939867` |
   | `bin/x86_64-unknown-linux-gnu/cupp` | `CUPP_2023/x86_64-unknown-linux-gnu/cupp` | 6,734,088 | `9f24e07fd35d` |
   | `lib/2023_CUPP_lib_CUPPlibrary.lib` | `CUPP_2023/lib/2023_CUPP_lib_CUPPlibrary.lib` | 1,773,329,978 | `0b6549fcba5f` |
   | `lib/2023_CUPP_lib_CUPPlibrary.meta` | `CUPP_2023/lib/2023_CUPP_lib_CUPPlibrary.meta` | 910,236 | `738da0bf0889` |
   | `readme.md`, `LICENSE-MIT`, `LICENSE-APACHE`, `LICENSE-MPL` | the archive's own | 25,131, 1,087, 11,359, 16,724 | pinned too |

   The Windows binary, the reduced GH30/GH43/GH124 library and the examples stay in the archive. The binaries are x86_64
   only: Apple silicon runs the macOS one under Rosetta 2, and linux-aarch64 has none. The pre-flight (`cupp`, the
   annotator's `required_tools`, `cupp.check_cupp_health`) checks that the manifest records these pins, that every file
   has its pinned size (the sha256 are checked by setup only) and that this platform's binary runs and answers its pinned
   version; a host that cannot run it (no build, no Rosetta 2) is named with what to do. Setup installs it with every tool
   (opt-in governs running, never installing, as for Deep-PK and PARAS).
3. **The run** (`cupp.run_cupp`): `cupp --query <chunk>.faa --library <root>/lib/2023_CUPP_lib_CUPPlibrary.lib --cwd
   <chunk> --eratio 0.01 --posthreshold 0.2 --domainmin 16 --overlap 0.4 --cratio 0.5 --cuppconfidence 5
   --subfamilyconfidence 3 --output TABS --nproc <CPUs>`: the defaults `cupp --help` states, written out
   (`TOOL_DEFAULTS["cupp"]`, a `FIXED_SECTIONS` constant), and `TABS`, the table without the annotated FASTA; no
   `--genomic`, no `--experimental` groups, no profile mode. The binary reads the meta file beside the library. It writes
   `<query>.tsv` and `<query>.log` in `--cwd`, kept in `raw/cupp/<chunk>/`. One process loads the library once (about 40
   s and 10-11 GB here) and annotates every protein of its chunk in under a second, so a chunk holds 10,000 proteins and
   every CPU (`--nproc`): a sample's BGC proteins are one run. Proteins are named by sequence key. The table (the readme's
   "TSV" section): four `#` lines (the title, `# Version`, `# Library file version`, `# Meta file version`), a `#`-prefixed
   column header (`Significant`, `Accession`, `Family`, `CUPP_Group`, `CUPP_Branch`, `Score`, `EC_Best`,
   `SubFamily_Best`, `Start`, `End`, `Coverage`, `Protein_Length`, `EC_Full`, `SubFamily_Full`) and one line per
   annotation; a field of several values joins them with `-`, and a group, EC number or subfamily whose score does not
   pass its confidence threshold is prefixed `!`, as is the line's `Significant`. Positions are on the protein, 1-based
   inclusive (the readme's example: AAU40201.1's domain 49..326 of its 328 residues are the capitals of its annotated
   FASTA). A table whose header or versions are not the pinned ones, a line of another width or a line about a protein the
   run did not ask about fails the chunk. Offline: the run reads its two library files and the query and writes two files
   (measured below under `sandbox-exec` with every network access and every write into the installation denied).
4. **Rows** (all `cupp_group`, `sequence_model_match`, `tool` `CUPP`, `method` `upstream:cupp@4.0.0`, `db_name` `CUPP
   library`, `db_version` `2023.1`, level hint **E3**). One row per annotation CUPP marks significant (`Significant`
   empty: its score passes `--cuppconfidence`), `feature_id` the CUPP group (`GH16:21.3`), the domain's positions, `score`
   CUPP's (`score_kind` `cupp_score`), `q_coverage` the domain's share of the protein; qualifiers `family` (the CAZy
   family), `branch`, `ec_best`, `ec_full`, `subfamily_best`, `subfamily_full` (CUPP's values in its own spelling:
   `GH18:3.2.1.14`, `GH16_18`, `Unk`), `covered_positions` (CUPP's `Coverage`: the positions its peptides cover in the
   domain), `protein_length` and `significance_rule`. An annotation CUPP marks `!` gives no row: it stays in CUPP's own
   table and is counted in the summary, per family (the dbCAN rule's reading, §19.5: what the upstream tool does not stand
   behind gives no row). **Why E3** (§5): a CUPP group is a family (and subfamily) assignment from a specialized
   classifier whose models are conserved peptide patterns of each CAZy family's members, a sequence model
   (`sequence_model_match`, ECO:0000256), with no catalytic site verified, the level §5 gives a dbCAN family; not E2,
   which needs T277 integrity `competent` for the family and no rule of `resources/catalytic_rules.yaml` covers a CAZy
   family; not E4, which is for ML predictors, structural similarity and heuristics. EC numbers stay qualifiers
   (`ec_number` is not this annotator's, §4.1; an EC alone never raises a level, §5 rule 3). Reconciliation's class map
   names no `cupp_group` feature (decision 45, card T395, the user's choice of 2026-10-22: none of the card's options, "consensus
   between dbcan, cupp and eggnog mapper"): the CAZy family of a CUPP row, its `family` qualifier (`GT31` of `GT31:36.1`), is
   one vote of the CAZy consensus (§6.2 P8, §23.11), so a CUPP row gives its gene a CAZy class only where dbCAN or
   eggNOG-mapper names the same family, and alone it is family evidence at E3: a gene CUPP alone annotates is
   `unknown_conserved` (§6.1 rule 3), as T339 measured, and a gene with a dbCAN family keeps its CAZy class from that
   family. A row of AA1, AA3, AA4 or AA7 carries `sm_overlap` and `sm_overlap_policy` as dbCAN's does (rows version 3 since T488:
   AA4; 2 since T395; the version is in CUPP's cache key, so a cached CUPP run is searched again once).
5. **Coverage and wiring.** `metadata.annotator_summaries.cupp`: the genes in scope and with a row, rows per feature type,
   genes per family, group and best subfamily, CUPP's annotations `significant` and `not_significant` (per gene),
   `not_significant_by_family`, the significance rule, the level hint, `dbcan_comparison` (when `dbcan` finished in the
   same step run, read through `Annotator.reads_rows`, never an earlier run's tables: genes where both name the same
   families, where both name families that differ, where only CUPP or only dbCAN names one, by locus tag; else
   `not_compared` and why; dbCAN's side is its `cazy_family` rows, its own recommendation, not the candidates of T399) and
   `cupp` (version, library version, record, options, proteins searched now and from the cache, wall time). One tool run, `CUPP` (live version), with the library and meta files as databases (release 2023.1,
   stated by every table, `live`; pinned sha256). The cache key holds the version, the options, the record, the archive's
   and the binaries' sha256 and this module's rows version. **Opt-in on the three paths**: `funsuite bgc-annotate --cupp`
   adds it to the default annotators or to `--annotators` (`annotator.with_opt_in`); Snakemake's
   `bgc_annotate.cupp.enabled: true` adds it to `tools.bgc_annotate` or the default list (`common.smk`
   `_bgc_annotate_annotators`, read like the adapters' switches: `true` or the strings `"true"`, `"yes"`, `"on"`, `"1"`),
   and the `onstart` gate then verifies `cupp`; a web job's JSON boolean `cupp` (`POST /api/pipeline/start`, anything else
   refused) adds it and is recorded in `metadata.parameters.bgc_annotate.cupp` (`requested`, and when asked the version,
   library, record, archive sha256 and options); the launcher has a box for it (T394): *Add CUPP groups for the CAZymes (CUPP 4.0.0, runs locally, sends nothing anywhere;
   about 40 s and 11 GB of memory)* in the launcher's BGC Annotate options, unticked by default and unticked again by *Defaults*
   and by a replaced genome, which sends `cupp: true` only when ticked (a JSON boolean, never a path or a library). Its status
   line is the server's: `GET /api/tools/availability` carries `cupp: {ready, errors}`, `check_tool_health("cupp")`, the same
   check the job's pre-flight runs (§24.2: the installation, every file at its pinned size, and this platform's binary
   answering `cupp --version`, the one thing it runs; nothing is downloaded or sent), shown as ready, not ready with the first
   error, checking, or could not check, and a ticked box that is not ready blocks *Start Pipeline* naming `funsuite setup --tools
   cupp`. Naming `cupp` in an
   explicit list runs it too. A run that leaves it off records it `not_requested` with "opt-in, not asked for: funsuite
   bgc-annotate --cupp, bgc_annotate.cupp.enabled: true in the config, or a web job's cupp option". The standalone
   `funsuite cupp` (Snakemake adapter `cupp`, `timeouts.cupp`) runs it on a sample's BGC proteins, writing `<sample>/cupp/`
   (`cupp.tsv`: one line per protein with its locus tags and BGCs, its significant CUPP groups, families, subfamilies, EC
   numbers and positions, and the annotations CUPP marked not significant; `cupp.json`; CUPP's own table and log in
   `raw/`), or on the proteins of `--fasta` into `--output`.
6. **Measured** (2026-10-21, this host: Apple M5, 10 CPUs, 32 GB, the macOS binary under Rosetta 2). *Setup*: the 373 MB
   archive downloaded, checked and installed in 81 s (1.8 GB installed, 192 MB of resident memory). *The Linux binary*, run
   in a linux/amd64 container (emulated, `--network none`), answers `CUPP 4.0.0` and writes the same lines as the macOS one
   on the archive's reduced GH30/GH43/GH124 library and its five example proteins (the full library needs more memory than
   the container's 8 GB). *Run*, on Af293
   chromosome 6 (`NC_007199.1`, a copy of T342's cached tree, 9 BGCs, 177 proteins, one chunk): 41 s the first time with the
   library read from disk (9.7 GB of maximum resident memory), 23-26 s with it in the page cache (11.0 GB), the same lines
   at `--nproc` 1 and 8 in another order (CUPP writes its lines as its threads finish; the rows read them by protein);
   `funsuite bgc-annotate --cupp` with the twelve default annotators served from their caches took 28.5 s, 22.6 s of it
   CUPP's. *Rows*: 11 `cupp_group` rows on 11 genes, and 7 annotations marked `!` on 6 genes (no row: GH9 twice, GT4, AA3,
   AA7 and two secondary GH18 groups of the GH18 chitinase). Groups: GT32:19.1 (AFUA_6G14040, EC 2.4.1.257), GT31:36.1
   (AFUA_6G00520), GH3:3.1 (AFUA_6G03570, EC 3.2.1.21), GH18:45.1 (AFUA_6G09780, EC 3.2.1.14), GH16:21.3 (AFUA_6G08510,
   subfamily GH16_18), AA9:17.2 (AFUA_6G09540), GH75:1.1 (AFUA_6G00500, EC 3.2.1.132), AA7:17.1 (AFUA_6G12070, FmqD),
   GH128:15.1 (AFUA_6G11960), GH55:2.3 (AFUA_6G11980, EC 3.2.1.58), GH93:17.1 (AFUA_6G12120). *Against `dbcan`* (§19.8,
   the same run): 10 genes with the same families; CUPP alone gives GT31 to AFUA_6G00520, where dbCAN-sub says GT31 and
   DIAMOND GT0, so dbCAN's agreement rule keeps no row (run_dbcan itself recommends the gene); dbCAN alone gives CBM50 to
   AFUA_6G09790 (CUPP has no line for it) and AA7 to AFUA_6G14050, the pyripyropene cluster's FAD-binding oxidoreductase,
   which CUPP marks `!` (score 0.411); both name GH16_18 on AFUA_6G08510. *Reconciliation*: no gene's role, level, class,
   integrity or evidence ids changed; every gene's `tools_run` and summary name 13 annotators instead of 12, and the 11
   genes with a CUPP row count one more support item and informative row (since T395 a family dbCAN and CUPP both name is
   one support item, P14: the count of such a gene is the default run's, and the CAZy consensus of §23.11 adds a sentence
   and the CUPP row to the class's evidence). *The default run* (A/B on the same tree:
   `origin/main` 9815f9a6 against this card, no `--cupp`): every evidence table, the tables and every export are
   byte-identical; `bgc_annotate.json` differs in `vocabulary_version` (1.3.0 to 1.4.0), the vocabulary part of
   `reconciliation_version` (and `metadata.reconciliation.version`) and one more tool run, `cupp` `not_requested` with the
   opt-in reason; every gene and BGC summary is identical.
7. **Licences.** The Zenodo record is CC BY 4.0 (its metadata; record 23248690 says the same); the archive carries
   `LICENSE-MIT` ("Copyright (c) 2021 Technical University of Denmark"), `LICENSE-APACHE` and `LICENSE-MPL`, which its
   readme says "apply to this project through its dependencies" (rust-bio's FASTA reader among them). All are compatible
   with AGPL-3.0 and none is redistributed: setup downloads the release for the user's own use, `NOTICE` and the installed
   readme give the attribution CC BY asks (Barrett and Lange 2019; Barrett et al. 2020), and the test fixture holds CUPP's
   output table for thirteen proteins only (`tests/fixtures/annotation/cupp/`).


## 25. EC numbers checked against ExPASy ENZYME (T489, decision 58)

eggNOG 7 integrates a KEGG of July 2024, UniProt keeps the ECs of Swiss-Prot in step with ENZYME, and CUPP and dbCAN-sub state theirs
as their databases did: an EC that IUBMB has since transferred to another number, or deleted, still reads as a valid number. The
*R. edulis* annotation (Methods Report v2 §12) normalised every EC against ENZYME of 2 September 2026 (a transferred EC followed to
its single active target, an ambiguous or deleted EC dropped, a partial EC kept when its sub-subclass exists); this section is that
rule as part of BGC Annotate. It is the first card of the EC lane (the EC consensus is T474, the product names T476).

1. **The data.** `funsuite setup --tools enzyme` (`enzyme_db.py`) installs `enzyme.dat` and `enzclass.txt` of
   `https://ftp.expasy.org/databases/enzyme/`, byte for byte, each pinned by size and sha256, into `third_party/enzyme`
   (`FUNSUITE_ENZYME_DIR`), with `manifest.json` last (the pins, the release, the counts). The release is the one the header of
   `enzyme.dat` states (`Release of 02-Sep-2026`, and the same day in `enzclass.txt`): 8,472 entries (6,939 active, 41
   preliminary, 1,314 transferred, 178 deleted) and 410 classes. The data are CC BY 4.0 (`enzyme.get`, the header, the Expasy
   resource page: read 2026-10-28; the setup refuses a download whose header stops saying so); the attribution is in `NOTICE`.
   ExPASy replaces the files in place at each release and keeps no archive, so a fresh setup fails naming the release now served
   once the pin is stale (an installation made before keeps working); the refresh procedure is in `enzyme_db.py`. **Checked
   again on 2026-11-04 (T495 part 1, decision 78): ExPASy still serves the release of 02-Sep-2026, byte for byte the pinned files,
   so the pin did not move and no EC changes its status, no gene its `ec`, `ec_votes` or product name.** The two files, unmodified,
   are prepared with their source, date and licence (CC BY 4.0) for a Zenodo record, which setup will read when ExPASy serves a
   later release (T673). The pre-flight verifies both files by size and sha256 (25 ms) and the four annotators below require the
   tool (`required_tools`).
2. **The reader** (`ec_nomenclature.py`, standard library only). `Nomenclature.status(ec)`: `active`, `preliminary` (an `n` serial,
   `3.5.1.n3`, which ENZYME and Swiss-Prot use and IUBMB has not published), `transferred` (with the targets ENZYME names, in
   its order), `deleted`, `partial` (`3.2.1.-`, when every level written exists in `enzclass.txt`) or `unknown` (not in the
   release, a partial EC of a class that does not exist, or not an EC: `2.4.1.0`, `3.2.1`). `normalise(ec)` gives `(EC to use,
   reason)`: the EC itself when active, preliminary or partial; the target of a transfer, followed through a chain of single targets
   (reason `transferred`); `None` for `deleted`, `unknown`, `ambiguous_transfer` (a transfer to several ECs at any point of the
   chain: 102 of the 1,314 transfers of the pinned release), `transfer_target_deleted` (6), `transfer_target_unknown` (0 in the
   release; a target the release does not hold) and `transfer_cycle` (0). Nothing is guessed. `accepted_name(ec)` is the `DE` line
   of an active or preliminary entry without its full stop, a line that ends in a hyphen continuing the word on the next one
   (`2.3.1.161`: `lovastatin nonaketide synthase`); the 6,980 names of the release equal the `prefLabel` of ENZYME's own RDF file.
   `class_name(ec, depth)` is the name `enzclass.txt` gives the class, subclass or sub-subclass. `depth`, `parent(ec, depth)`
   (`parent('3.2.1.15', 3)` is `3.2.1.-`) and `is_ancestor(a, b)` (strict; `3.2.-.-` is an ancestor of `3.2.1.15`) are the
   hierarchy and need no data.
3. **Where an EC is checked.** An annotator whose rows carry ECs declares where (`Annotator.ec_fields`, by feature type) and
   requires `enzyme`: `eggnog_mapper` (`ec_number`, the row's `feature_id`), `dbcan` (`cazy_subfamily`, `qualifiers.ec`, objects
   with a count), `cupp` (`cupp_group`, `qualifiers.ec_best` and `ec_full`, strings `GH28:3.2.1.15`) and `reference_homology`
   (`ref_hit`, `qualifiers.ec`, the reference's ECs as its source records them: Swiss-Prot, MITE, MIBiG). Registering an
   annotator with `ec_fields` and no `enzyme` requirement is an error. The runner checks the ECs of these rows **each time it
   assembles an annotator's rows**, cached chunks included, and writes `ec_status`, `ec_normalised` (`null` when the EC is
   dropped), `ec_reason` (only for an EC that is not kept as it is), `enzyme_release` and `ec_check_method`
   (`funsuite-heuristic:enzyme-ec-normalise`: the transfer, deletion and partial-EC rules are FunSuite's, over ENZYME's data) in the row's
   qualifiers, scalars for a row that is one EC and objects keyed by the EC for a row that lists them (data dictionary §8.A). The
   EC as the source wrote it stays where it was and no row is removed. The cache holds what the tool said and is never rewritten,
   so a new ENZYME release re-checks the ECs of a finished run without running a tool, and the annotator's cache key does not
   change. A value that is no EC number is reported `unknown`, never skipped. The annotator's summary (`ec_nomenclature`, data
   dictionary §8.I, `metadata.annotator_summaries`) records the release, the sha256 of `enzyme.dat`, the distinct ECs by status and the ones changed or dropped.
   A run whose ENZYME release is missing fails the annotator naming `funsuite setup --tools enzyme`, and leaves its cache as it was.
4. **Reconciliation.** The EC consensus of T474 (P17, §6.2, §23 item 13) reads the stamps: a family proposes a row's `ec_normalised`
   (a transfer followed to its single target), and an EC the release deleted, transfers to several ECs (or to a deleted or unknown one) or
   does not hold is a rejected vote that says so, never a proposal (policies 1.15.0; between T489 and T474, policies 1.6.1 to 1.14.0,
   `GeneAnnotation.ec` was each `ec_number` row's `ec_normalised`). `ec_predictor_hitec` declares its `ec_prediction` rows' `feature_id` since
   T474, so HIT-EC's ECs are checked the same way (its partial ECs are `partial`). The EC still never raises a level (§5 rule 3), and P1's
   class-consistency check still reads a reference's ECs as the reference wrote them.
5. **Measured on Af293** (`GCF_000002655.1`, 1,065 proteins, the tree of 23 October re-run from its cache with no tool searching:
   0 proteins searched, InterProScan not run; ENZYME of 2 September 2026): the 445 `ec_number` rows (274 distinct ECs) are all
   `active`, so `GeneAnnotation.ec` is unchanged on all 1,066 genes (332 with an EC); dbCAN-sub's 7 distinct ECs are active; CUPP's 18
   rows name 15 distinct ECs, 13 active and 2 `unknown` (`1.10.3.0` and `2.4.1.0`: CUPP writes a `0` serial that is no EC);
   the reference hits of the tree (checked offline, `reference_homology` could not be re-read on this host because its
   installed databases are of the earlier builder): 6,816 rows name an EC, 436 distinct ECs, 352 active, 83 partial
   (`1.1.1.-`, `1.-.-.-`) and 1 preliminary (`1.14.19.n5`), none transferred or deleted.

## 26. The EC-predictor annotator (`ec_predictor_hitec`, T471)

The annotator `ec_predictor_hitec` (`src/funsuite_bgc_np/bgc_annotate/hitec.py`; the release, setup, pre-flight and driver
launcher in `src/funsuite_bgc_np/hitec.py`; the batch driver in `src/funsuite_bgc_np/hitec_driver.py`) is **default** (board
decision 58, the user's answer U2 of 2026-10-28: "EC consensus is essential in BGC annotation. More EC sources are useful, and
an EC predictor joins the consensus"; `--no-hitec`, `bgc_annotate.hitec.enabled: false` and a web job's JSON boolean `hitec`
leave it out). It predicts the EC numbers of every protein of the consolidated BGCs (§1; decision 41's scope) with HIT-EC
(Dumontet et al., *Nat. Commun.* 17:1146, 2026, doi:10.1038/s41467-026-68727-3), a hierarchical transformer that runs on a CPU
and needs no embedding model and no structure. It writes evidence, never a role or a level (§3.3), and it is the ML voter of the
EC consensus (P17, card T474): the first member of that family, with CLEAN and DeepECtransformer (card T286) later. Independent
benchmarks (EC-Bench, Davoudi et al., *Bioinformatics Advances* 2026, doi:10.1093/bioadv/vbag004; EnzymARC, Sartori et al.,
preprint 2026, doi:10.64898/2026.08.21.746242) find ML EC predictors less reliable than their papers do, which is why it **only
votes**: its feature type `ec_prediction` is in the policies' `never_informs_level` (policy version 1.7.0), so it changes no gene's
level or role (§5 rule 3).

1. **The release** (read from the GitHub API and the files on 2026-10-28). Tag `v2.0.0` of `datax-lab/HIT-EC` is the commit
   `c4779b6cbd88b90c92f1c4aeaafeee5c16d95645`; its release has one asset, `model.ckpt` (445,155,959 bytes, sha256
   `f9e84975d7e06dbd2fd96e218ddad37fdab51c4ff2ee6d10b65b58b8fcbc9da8`, the API's own `digest`), and the tag's source archive
   (`archive/refs/tags/v2.0.0.tar.gz`, 4,788,982 bytes, sha256 `80251e9f...0c8c`, the same bytes in two downloads) holds
   `model/model.py` (upstream's class `Model`, a `pytorch_lightning.LightningModule`), `utils/tokenizer.pickle` (a pickled
   `keras_preprocessing.text.Tokenizer`, character level, case-insensitive; `requirements.txt` does not list that package),
   `utils/label_encoder.pkl` (a `LabelEncoder` of the 4,255 level-4 EC numbers) and `Demo.ipynb`. The code is **MIT**
   ("Copyright (c) 2025 DataX Lab@University of Nevada, Las Vegas (UNLV)", the tag's `LICENSE` and README; the paper's
   code-availability statement says MIT); the weights are the release asset, which states no licence of its own and is taken to
   come under the repository's (§9; `NOTICE`). `data/SwissProt_PDB_2022.csv` of the archive is a git-lfs pointer and
   `data/new-28245.fasta` the authors' external set (28,245 sequences with their ECs), neither installed.
2. **The installation** (setup tool `hitec`, `hitec.bootstrap_hitec`, `FUNSUITE_HITEC_DIR`, default `third_party/hitec`; helper
   environment `funsuite-hitec`, `FUNSUITE_HITEC_ENV`, `workflow/envs/hitec.yaml`). Setup downloads the checkpoint and the archive,
   checks each against the size and sha256 pinned in `hitec.py`, and keeps of the archive only the four files a run reads
   (`LICENSE`, `model/model.py`, `utils/label_encoder.pkl`, `utils/tokenizer.pickle`: looked up by member name and written to
   fixed targets, so no path of the archive is ever written, each pinned by size and sha256), after checking that the archive's
   global header names the pinned commit. The pre-flight (`check_tool_health("hitec")`, run by every path) checks the five files
   by size and sha256 (about a second) and the environment's packages at their pinned versions; it loads no model and downloads
   nothing.
3. **The environment, and why it is not the authors'** (card T471, measured 2026-10-28). The authors' `requirements.txt` pins
   python 3.9.16, torch 1.13.1, pytorch-lightning 1.9.0, numpy 1.23.5, scikit-learn 1.2.2 and tqdm 4.65.0. Python 3.9 is past its end
   of life, so the checkpoint was first run on the current stack and compared with the authors' (built here from PyPI wheels, since
   conda-forge's osx-arm64 torch 1.13.1 has no `torch.distributed`, which pytorch-lightning 1.9.0 imports): on 150 proteins of the
   authors' external set (a seeded sample of its single-EC sequences of at most 1,000 residues), **python 3.12.16 with torch 2.14.1
   and pytorch-lightning 2.6.6 gives every one of the 4,602 class probabilities of each protein within 3.9e-6 of the authors'
   stack** (the mean over proteins of the largest difference is 2.4e-7), **0 of 690,300 threshold decisions at 0.4 differ** and the
   level-4 top-1 class is the same for 150 of 150 (top-1 equal to the true prefix at levels 1 to 4: 145, 130, 131 and 115 of 150, on
   both stacks). So the pins are the current ones and no exception to the latest-release rule is taken. torch 2.6 and later read a
   Lightning checkpoint only with `torch.load(weights_only=False)`, which the driver passes for this one sha256-pinned file.
   Speed: conda-forge's osx-arm64 torch uses OpenBLAS (0.74 s per 1,023-residue window on 3 threads, a Mac under load) where the
   authors' 1.13.1 wheel used Accelerate (0.17 s), and linux-64 and osx-64 resolve to MKL builds. **On macOS the environment is
   created from `workflow/envs/hitec_macos.yaml`** (card T497, board decision 61, the user's option A; `CondaEnvSpec.macos_file`
   of the `hitec` entry in `setup_envs.py`, as for the starfish toolkit): the same pins with `libblas=*=*accelerate`, so torch
   links Apple's Accelerate framework. Measured 2026-10-29 on the same 150 proteins of the authors' external set, 3 threads, batch
   8, each build twice in alternation on a Mac running other jobs (a window is one 1,024-position input whatever the protein's
   length): osx-arm64 (native) OpenBLAS 101.1 s and 105.8 s (0.674 and 0.705 s a window), Accelerate 22.6 s and 21.3 s (0.150 and
   0.142 s), **4.7 times faster**; osx-64 (Rosetta 2, no Intel Mac was available) MKL 153.1 s and 174.5 s (1.021 and 1.163 s),
   Accelerate 98.5 s and 110.3 s (0.657 and 0.735 s), **1.55 times faster**, MKL running there on its SSE4.2 path because Rosetta
   exposes no AVX (so a native Intel Mac may gain less). The probabilities hold: against the authors' stack the largest difference
   over the 150 x 4,602 probabilities is 3.87e-6 (osx-arm64 OpenBLAS), 3.93e-6 (osx-arm64 Accelerate), 9.83e-6 (osx-64 MKL) and
   6.88e-6 (osx-64 Accelerate); between Accelerate and the same platform's default build 3.81e-6 and 5.78e-6; in every pair 0 of
   690,300 threshold decisions at 0.4 differ and the level-4 top-1 class is the same for 150 of 150. The pins are those of
   `hitec.yaml` (a test keeps both files equal to `HITEC_PINNED_VERSIONS` and to each other but for the BLAS line), no Snakemake
   rule names either file (so no Snakemake environment is renamed), and a Mac that already has `funsuite-hitec` keeps passing the
   pre-flight (same package versions) until `funsuite setup --tools hitec` rebuilds it from the macOS spec (its recorded
   fingerprint changed). linux-64 keeps `hitec.yaml` (MKL).
4. **What the driver does** (`hitec_driver.py`, run as `python -I -B hitec_driver.py <request.json> <response.json>` with the
   environment's interpreter, one process per runner chunk). It imports upstream's `model.model.Model` unchanged, builds it with
   the configuration of `Demo.ipynb` (`ah` 2, `dr` 0.1, `beta` 0.59, `output_dims` [7, 72, 268, 4255]), loads the checkpoint's
   `state_dict`, tokenizes with upstream's pickled tokenizer (a residue it does not know, such as `U` or `*`, is dropped, as in the
   demo), puts the token 22 in front and pads with zeros to the model's 1,024 positions, and calls `model(x, mode='infer')` under
   `torch.no_grad()`: the 4,602 outputs are the four levels' logits, a sigmoid each. Nothing of the architecture is rewritten.
   - *Windowing* (`funsuite-heuristic:hitec-windowing`). Upstream cannot score a protein of more than 1,023 residues (the
     positional table has 1,024 rows). Such a protein is cut in windows of `TOOL_DEFAULTS["hitec"]["max_tokens"]` (1,023)
     residues every `stride` (512) residues, the last window ending at the C-terminus, each window is scored as above and each
     class keeps its **maximum** probability over the windows. A protein that fits is one window and upstream's own answer. The
     row's `windowed` and `n_windows` say it.
   - *The names of levels 1 to 3.* The release ships the level-4 classes only; the classes of levels 1 to 3 are the sorted
     distinct prefixes of the 4,255 (7, 72 and 268, the heads of the checkpoint: the driver refuses any other count). That this is
     the model's own order was measured: top-1 equal to the true prefix at level 1 to 3 of 145, 130 and 131 of 150 proteins with
     that order, against 17, 0 and 0 with the reversed order and 7, 25 and 0 with a shuffled one.
5. **The rule and the rows.** `TOOL_DEFAULTS["bgc_annotate"]["hitec_min_probability"]` is 0.4, the threshold upstream's demo applies
   to the level-4 probabilities (`thresh=0.4`, `probs_l4 > thresh`: strictly above). A protein gets one `ec_prediction` row for
   each level-4 class above it, a **complete EC** (`feature_id` `EC:3.2.1.4`, `depth` 4). A protein with none gets, from the
   **deepest level that has a class above 0.4**, one row per such class, a **partial EC** (`EC:3.2.1.-`, `EC:3.2.-.-`,
   `EC:3.-.-.-`, `depth` 3 to 1): the partial rule is FunSuite's (`partial_method` `funsuite-heuristic:hitec-partial-ec`; upstream
   gives no rule below level 4), and a protein with no class above 0.4 at any level **abstains** (no row: "searched, no hit"). A row:
   `tool` `HIT-EC`, `tool_version` `2.0.0` (`version_source` `pinned`: the model exposes none), `method` `upstream:hit-ec@2.0.0`,
   `db_name` `HIT-EC checkpoint (model.ckpt)`, `db_version` `v2.0.0` (the database record carries the checkpoint's sha256),
   `score` the class's probability (`score_kind` `probability`), no position, evidence class `ml_prediction`, level hint **E4**
   (§5: an ML prediction is at most E4, P3). Qualifiers: `ec`, `depth`, `complete`, `rank` (by decreasing probability among the
   rows of the protein), `level_probabilities` (the probability of each ancestor class down to the row's own, from the same
   per-class maxima), `model` (`HIT-EC 2.0.0`), `threshold`, `threshold_rule`, `partial_method`, `windowed`, `n_windows`,
   `windowing_method`, `tokens` and `level_rule`. The EC's status in the ENZYME nomenclature (a transferred or deleted number) is
   card T489's and T474's: the row records the number the model gave and nothing else.
6. **Cache and wiring.** The runner caches by sequence key and chunk (250 proteins a chunk, each with every CPU: one driver
   process per chunk, the checkpoint loaded once in it, 1.6 to 2.0 s). The cache key is the tool version, the checkpoint's
   database record and the parameters: the threshold, `max_tokens`, `stride`, `batch_size` (a batch can change a probability in
   the sixth digit), the checkpoint's sha256, the upstream commit, the four code files' sha256 and `ROWS_VERSION`, so a changed
   number scores every protein again. The driver's whole answer for the chunk (every protein's tokens, windows and the classes
   above the threshold, the abstentions too) is kept in `raw/ec_predictor_hitec/<chunk>/hitec_answer.json`, which the summary
   reads (`chunk_dirs`). The three paths: CLI (`funsuite bgc-annotate`, default; `--no-hitec`; the standalone `funsuite hitec`
   writes `<sample>/hitec/hitec.tsv`, `hitec.json` and `raw/`; `funsuite bootstrap-hitec`), Snakemake (`ec_predictor_hitec` in
   `tools.bgc_annotate`, `bgc_annotate.hitec.enabled`, the `HitecAdapter` registered as `hitec`, `timeouts.hitec`, the `onstart` gate
   through `required_tools_for_step`) and the web runner (`hitec` JSON boolean, `metadata.parameters.bgc_annotate.ec_predictor_hitec`
   with `requested`, the version, commit, checkpoint sha256 and options; `launcher_tool_availability()["hitec"]`). Pre-flight
   requires `hitec` (`required_tools_for_step`) unless the run leaves the annotator out. **The launcher box** (card T497): *Predict
   EC numbers with HIT-EC (on by default; runs locally on the CPU, sends nothing anywhere; a 445 MB model, minutes)*, in the
   launcher's BGC Annotate options between the InterProScan status and the CUPP box, ticked by default, ticked again by *Defaults*
   and by a replaced genome (PARAS's pattern, the server's default being on); the request carries `hitec: false` only when it is
   unticked (a JSON boolean, never a path or a model) and carries no `hitec` key otherwise. Its status line is the server's:
   `GET /api/tools/availability` carries `hitec: {ready, errors}` (`check_tool_health("hitec")`: the helper environment's packages
   at their pinned versions, the checkpoint and the four code files at their pinned size and sha256, nothing loaded or
   downloaded), the browser infers nothing, a ticked box that cannot run says that the job would stop at its pre-flight and blocks
   *Start Pipeline* naming `funsuite setup --tools hitec`, and unticking it lifts the block. A job sent with the box unticked
   records `ec_predictor_hitec: {requested: false}` and runs without the annotator; its BGC Annotate report lists the annotator
   `not_requested` with the reason the runner records (`runner.not_requested_reason`), which the page, the tab and the cards word as "Not requested" with that
   reason (decision 52).
7. **Leakage.** HIT-EC was trained on UniProt, PDB and KEGG sequences, so its accuracy on a genome whose proteins those hold
   (*A. fumigatus* Af293 is) is in-sample, as f-BGM's and FunBGCeX's is on their training data. T441's hold-out modes filter the
   *reference databases* the annotators search (§17.3, §21), not a model's training data, so no filter applies to these rows; the
   rows carry the model's probability and say nothing about its training set.
8. **Measured** (card T471, 2026-10-28, branch `t471-hit-ec-annotator`, `funsuite bgc-annotate --annotators ec_predictor_hitec` on a
   copy of the Af293 tree of 2026-10-23, 4 threads on a Mac running other jobs, the OpenBLAS build of the environment). The
   1,065 distinct BGC proteins (1,066 genes, 53 BGCs) were scored in **14.8 minutes** (885 s over 5 chunks; 1,242 windows, 0.71 s per
   window) with a **peak resident memory of 2.25 GB** (the process tree, polled every 2 s). 78 proteins were windowed (more than
   1,023 residues). **196 proteins** (196 genes) have a complete EC (211 rows, 133 distinct numbers; the commonest `EC:2.3.2.27`,
   RING-type E3 ubiquitin ligases, on 37 genes), **681** a partial EC only, and **188** abstained: 950 rows on 877 of 1,066 genes
   (by depth: 353 at level 1, 132 at level 2, 254 at level 3, 211 at level 4). A depth-1 call (`EC:2.-.-.-`) on a protein that is
   no enzyme is weak evidence; whether the consensus (T474) counts partial votes at all, and from which depth, is calibrated by T441
   on the gold set. **No role and no level changed**: the real rows of the 13 annotators of 2026-10-23 (112,075 rows) were
   reconciled with and without these rows under policy 1.7.0, and of 1,066 genes none changed role, level, class, integrity, flag or
   conflict (E1 72, E2 9, E3 948, E5 37 on both sides); the only text that differs is the gene summary's count of annotators that
   ran (13 and 14) and `tools_run`, and a BGC summary's `tools_run`.
9. **Done since, and not done.** The EC consensus reads these rows (T474, P17, built); the ENZYME status of the numbers is checked
   by the runner (T489, built since T474); the launcher box and its readiness notice (T497, item 6) and the macOS environment
   with Accelerate (T497, item 3) are built. Not done: the release's native-Intel-Mac speed (the osx-64 figures are Rosetta 2's),
   and the not-requested reason, which for a default annotator left out names the list and the CLI option but not the launcher's
   box or `--no-hitec` (card T527).

## 27. The KofamScan annotator (`kofamscan`, T492)

The annotator `kofamscan` (`src/funsuite_bgc_np/bgc_annotate/kofamscan.py`; the release, setup, pre-flight and run in
`src/funsuite_bgc_np/kofamscan.py`) is a **default** annotator (decision 38's list gained it by decision 58, the annotation pack
of 2026-10-28) and the second source of KEGG orthologs after eggNOG-mapper's (§18). It runs KofamScan (Aramaki et al.,
Bioinformatics 36:2251, 2020, doi:10.1093/bioinformatics/btz859) on every protein of the consolidated BGCs (§1; decision 41's
scope). It writes evidence, never a role or a level (§3.3).

1. **Why a second source of KEGG orthologs.** eggNOG-mapper transfers every KEGG ortholog (KO) of its seed ortholog's group
   (§18.5) with no score a KO has to reach: the *R. edulis* audit found 234 of 251 pathway- or compound-specific KOs that only
   eggNOG gave without independent support (four helvolic-acid P450 KOs on 20 P450s, compound-specific PKS KOs on 19 PKSs).
   KofamScan is the other way of naming a KO: one profile HMM per KO (KOfam, built from KEGG GENES with CD-HIT, MAFFT and HMMER)
   and, for each profile, its **own score threshold**, chosen by KOfam for the best F-measure on the KO's members, so a KO is
   assigned only to a protein that scores at least as high as that profile's own members. KofamScan and eggNOG-mapper are both
   KEGG orthology and agreed on 98.3 % of the proteins with a complete EC in *R. edulis* (the pack's Methods report v2 §12): they
   are **one** orthology vote in P17 (T474), not two. What KofamScan adds is the corroboration or contradiction of an eggNOG KO
   (card T493: S1) and the sharpened vote.
2. **The release.** KofamScan **1.3.0** (https://github.com/takaram/kofam_scan, tag `v1.3.0` = commit `62cee39`, 2020-05-17, the
   newest tag on 2026-10-28; `master` was ahead by a README-only commit; MIT, `LICENSE.txt`: "Copyright (c) 2019 Takuya Aramaki")
   from bioconda's noarch `kofamscan` 1.3.0, with HMMER 3.4 (the newest), Ruby 3.4.8 (its `exec_annotation` is a Ruby script;
   `.ruby-version` says 2.4.1, the code needs 2.4 or later) and GNU parallel 20260922 in the helper env `funsuite-kofamscan`
   (`workflow/envs/kofamscan.yaml`, `FUNSUITE_KOFAMSCAN_ENV`; native on osx-arm64, no post-deploy). The KOfam profiles and
   `ko_list` of the dated release **`archives/2026-09-01`** of https://www.genome.jp/ftp/db/kofam/ (published 2026-10-27; 27,930
   profile HMMs, 28,453 KOs in `ko_list`, of which 1,866 have no threshold: too few sequences). The files at the top of that
   directory are replaced every month (on 2026-10-28: `profiles.tar.gz` of 2026-10-27, 1,567,491,980 bytes, against the archive's
   1,565,093,840), so they cannot be pinned; an archive directory does not change. The release is a constant of the code
   (`kofamscan.DATABASE_RELEASE`): moving it is a review of the pins, not a setting.
3. **The rows.** `exec_annotation -f detail-tsv` runs HMMER's `hmmsearch -T 0` of each of the 27,930 profiles on the proteins
   (through GNU parallel, one process per profile) and lists **every hit with a score of at least 0**, marked `*` when its
   score reaches the KO's threshold (`score_type` `full`: the whole-sequence score; `domain`: the best domain's). KofamScan's own
   defaults are written out (`TOOL_DEFAULTS["kofamscan"]`, a constant of the code): no `-E`, no `-T`, all profiles. Each hit is one
   row, `upstream:kofamscan@1.3.0`, evidence class `sequence_model_match` (a match to a profile HMM; ECO:0000256), the KOfam release
   as its database (`KOfam`, `2026-09-01`):
   - **`kegg_ko`** (level hint `E3`, like eggNOG-mapper's): a hit KofamScan marked `*`. `feature_id` the KO (`K00001`),
     `feature_label` its KOfam definition. It is ordinary KO evidence: it informs the gene's level (E3: a family from sequence
     models or orthology, §5) and sets no class (the class map has no `kegg_ko` identifier), and P4 reads it as it reads
     eggNOG's.
   - **`kegg_ko_candidate`** (level hint `E4`, vocabulary 1.8.0): every other hit, below its KO's threshold or of a KO that has none
     (KofamScan never assigns such a KO). Decision 58 keeps every KofamScan row, the unassigned ones too, because the KO
     corroboration of T493 reads them: a KofamScan row for the same KO whose score is at least half of its threshold is some
     support for an eggNOG KO (the *R. edulis* audit's F20: under half it is none). A separate feature type is how reconciliation
     keeps them out of the level and of P4 without code: `kegg_ko_candidate` is in the policies' `never_informs_level` (policies
     1.11.0), so a gene whose only KofamScan evidence is below its thresholds stays at E5 `unknown`, and P4's `feature_type: kegg_ko`
     never sees them.
   Qualifiers of both: `assigned`, `score_type` (`full`, `domain` or `null` for a KO with no threshold), `threshold`,
   `score_ratio` (`score` / `threshold`, `null` for no threshold), `rank_by_score` (the hit's place among the protein's hits, 1 the
   best), `ko_definition` and `ec_from_definition` (the EC numbers in the definition's `[EC:...]`, each as KEGG writes it, an
   incomplete number such as `2.4.-.-` included). The row's `score` is the table's bit score (one decimal; `score_kind`
   `bitscore`). **No position and no E-value**: the table has no domain coordinates, and HMMER's E-value is against the number of
   proteins in the search, so it changes with how many a chunk holds and would make a protein's rows depend on its neighbours;
   it stays in the kept table.
4. **Run, cache and re-reading.** 2,000 proteins a chunk with every CPU (`cpus_per_chunk` `None`): one pass over the 27,930 profiles
   costs about the same whatever the chunk holds (13 proteins: 194 s at 4 CPUs; §27.7), so a chunk is as large as the runner's
   default allows. KofamScan's temporary directory (one `hmmsearch` table per profile, 28,000 files) is removed after the run and
   only `kofamscan.tsv` is kept in `raw/kofamscan/<chunk>/`; the rows are made from that table and the installed `ko_list`
   alone, so a change of the module's reading (`kofamscan.reading_parameters`: `rows_version`, the vocabulary version, the support
   band) makes the runner read each cached chunk's table again (`Kofamscan.reread`, T333) and run KofamScan on nothing. The cache
   key holds the tool and HMMER versions, the options, the release, the archives' and `ko_list`'s sha256 and the profile listing's.
5. **Setup and the pre-flight** (`funsuite setup --tools kofamscan`, `kofamscan.bootstrap_kofamscan`, `FUNSUITE_KOFAMSCAN_DIR`,
   default `third_party/kofamscan`). Setup prints the licence notice (§27.6), downloads `profiles.tar.gz` (1,565,093,840 bytes,
   sha256 `6f5e69cd...`) and `ko_list.gz` (915,450 bytes, sha256 `4131a8ae...`) from the release directory through `.part` files
   (an interrupted download resumes with an HTTP `Range` request), refuses and deletes any size or sha256 but the pinned ones
   (GenomeNet publishes none: the sha256 are FunSuite's, of two independent downloads of 2026-10-28 that agreed), unpacks the
   profiles into `profiles/` (members read by name, a path outside `profiles/`, a `..` or a link refused) and `ko_list.gz` into
   `ko_list` (size and sha256 pinned), removes the archives and writes `funsuite_kofamscan_manifest.json` last (7.2 GB installed).
   The pre-flight (`check_kofamscan_health`) checks the manifest's pins, `ko_list`'s sha256 and the profile directory's 27,930 names
   and sizes (a stat of each file, never a read of 7 GB), and `exec_annotation`, `hmmsearch`, `ruby` and `parallel` each at its
   pinned version. Nothing is downloaded at run time.
6. **Licences.** KofamScan is MIT. **The KOfam profiles and `ko_list` are KEGG data**, copyrighted by Kanehisa Laboratories. The KOfam
   `README` (last updated 2026-10-16) says: "KEGG Orthology (KO) definitions ('ko_list.gz') are provided by KEGG and are copyrighted by
   Kanehisa Laboratories. Academic and non-academic use of KEGG data is subject to the applicable KEGG licensing terms. Commercial
   users are required to obtain appropriate authorization from KEGG."; KEGG's Copyright and Disclaimer page (updated 2024-10-01):
   "Academic users may freely use the KEGG website", "Non-academic use of KEGG requires a commercial license". GenomeNet serves the
   KOfam directory publicly, with no registration and no agreement, so the terms do not rule out an academic user's download, and
   `funsuite setup` downloads it by default like the other databases of this step (§9). It does ask commercial users for an
   authorization the default download does not check: setup prints that sentence before it downloads, `NOTICE` and
   `docs/third_party_licenses.md` record it, and it stays **flagged for decision 13's public-release review**. **The user decided on
   2026-10-29 (board decision 61, card T500, option A) that the download stays a default of `funsuite setup` with the notice printed
   before it**, not an opt-in from the user's own download (the pattern of SignalP 6, decision 40, options B and C of the card, not
   taken); a commercial user who runs setup is told and is responsible for KEGG's authorization. FunSuite never redistributes the
   files; the test fixture holds no KEGG data (invented KO names).
7. **Measured on A. fumigatus Af293** (`GCF_000002655.1`, the 1,065 distinct proteins of its consolidated BGCs, 2026-10-28, KOfam
   2026-09-01, the tree of the 23 October run with every other annotator served from its cache):

   - **Run** (`GCF_000002655.1`, 53 consolidated BGCs, 1,066 genes, 1,065 distinct proteins; one chunk, 4 CPUs, a host that also ran
     other jobs): **465 s** of KofamScan (the 13 proteins of `tests/fixtures/annotation/dbcan/proteins.fasta` take 194 s at
     the same 4 CPUs, so the pass over the 27,930 profiles is most of the cost), a **peak of 3.3 GB resident** for the whole
     `funsuite bgc-annotate` process tree (the runner with the other annotators described accounts for 1.3 GB of it; KofamScan's own
     processes stay under 1 GB). A second run serves every protein from the cache and starts no tool (the evidence table is
     byte-identical); a new reading (`ROWS_VERSION` raised) re-reads `raw/kofamscan/<chunk>/kofamscan.tsv` in 10 s and gives the
     same table. KofamScan's table is 8.6 MB and the evidence table 28 MB.
   - **Rows**: 59,977 on 945 of 1,066 genes (944 of 1,065 proteins). 389 `kegg_ko` rows on 369 genes (326 distinct KOs; 349
     genes with one assigned KO, 20 with two) and 59,588 `kegg_ko_candidate` rows on 925 genes (576 of them genes with no assigned
     KO). By score against the threshold, the candidates are 6,419 of KOs with no threshold, 51,557 under half of their
     threshold (86 % of all rows) and 1,612 at half or more.
   - **KOs against eggNOG-mapper's** (`eggnog_mapper` ran in the same step run; per protein, the 1,065 distinct sequences; the
     relation of the KOs KofamScan assigns to the `kegg_ko` rows eggNOG-mapper gave):

     | relation | proteins |
     |---|---|
     | identical (the same KOs) | 292 |
     | overlap (some KO in common) | 29 |
     | conflict (both give KOs, none in common) | 15 |
     | KofamScan only | 33 |
     | eggNOG-mapper only | 199 |
     | neither | 497 |

     535 proteins carry an eggNOG KO, 369 a KofamScan-assigned one. Of eggNOG's 801 (protein, KO) pairs, KofamScan assigns 321
     (40 %), has a hit at half of its threshold or more for 102 (13 %), under half for 228 (28 %), a hit of a KO with no
     threshold for 50 (6 %) and no hit for 100 (12 %): 423 (53 %) have some independent support (the *R. edulis* audit found 684 of
     1,848 proteins with KOs from eggNOG only). The KOs the audit flagged as eggNOG-only pathway-specific fall as it found:
     the four helvolic-acid P450 KOs (K21445, K22726-K22728) are on 6 genes each, KofamScan assigns each on one and has a hit under
     half of the threshold on the other five; ACE1 (K15394) on 7 genes, none assigned (6 under half); LovB (K20981, 4 HR-PKS), PsoA
     (K15390, 5) and K15391 (4) are KOs **with no threshold**, which KofamScan cannot assign and card T493's S1 cannot support. The
     cases of §23 item 10: K00002 on AFUA_6G00510 and K01593 on AFUA_6G09470 have no KofamScan hit at all, K01113 on AFUA_6G09590
     a candidate at 0.75 of its threshold, and the glutamine synthetase AFUA_6G03530 (K01915) is assigned (score 300.8, threshold 32.6).
   - **Reconciliation** (the same cached rows with and without `kofamscan`; `reference_homology`, `cupp`, and the `context_ingest`
     and `p450` chunks the guard that forbade a second InterProScan run refused to search are not in either): levels are unchanged
     (E2 2, E3 1,026, E5 38) and **6 genes differ, all through P4**, which reads the KOs KofamScan assigns as it reads eggNOG's:
     three edge genes become `housekeeping_likely` (AFUA_1G00890, a carbonic anhydrase, K01673; AFUA_3G02470, an amidase, K01426;
     AFUA_8G02270, a 4-hydroxy-tetrahydrodipicolinate synthase, K01714) and three gain the `housekeeping_candidate` flag
     (AFUA_2G17500, K01501; AFUA_3G02550, K01673; AFUA_8G01630, K03885): none had an eggNOG KO in P4's list. Genes at E5: unchanged.
     The 59,588 candidates change nothing.
8. **The EC numbers of the definitions.** `ec_from_definition` keeps the numbers as KEGG writes them, and the runner checks each
   against the pinned ENZYME release (T489, §25): the annotator declares `ec_fields = {"kegg_ko": ("qualifiers.ec_from_definition",)}`
   and requires the `enzyme` tool, so a `kegg_ko` row gets `ec_status`, `ec_normalised` and `enzyme_release` beside them. A
   `kegg_ko_candidate` row, which informs nothing, is not checked. The orthology vote of P17 (T474) reads the ECs of an assigned KO's definition; a `kegg_ko_candidate` proposes none. A
   `kegg_ko_candidate` row has no use for the rows below half of a threshold (the bulk of them); decision 58 keeps them, and a
   floor would be a setting for a later card. The KO specificity flags and the `ko_support` qualifier (S1) are item 9.
9. **KO specificity and KO support (T493, decisions 58 and 59, comparison rows A08 and A09; policies 1.12.0).** The second source of
   KEGG orthologs is what lets BGC Annotate judge the first. `bgc_annotate/ko_evidence.py` reads two facts about each `kegg_ko` row:
   - *Specificity*, `resources/kegg/ko_specificity.tsv`: the KOs with at least one of four flags (a KO the table lacks has none), written
     once by the maintainer script `resources/kegg/build_ko_specificity.py` from KEGG's REST API in the style of
     `build_primary_metabolism_kos.py` (card T346): eight queries, each with the sha256 of its answer, the KEGG release (120.0) and
     the date (2026-10-28) in the table's header; nothing queries KEGG at setup or at run time. **R1**: every KEGG map of the KO
     that is not an overview map ("Global and overview maps", "Chemical structure transformation maps" of `br08901`) is a
     secondary-metabolite map ("Metabolism of terpenoids and polyketides", "Biosynthesis of other secondary metabolites", less map00900,
     the mevalonate pathway sterols and ubiquinone share), and it has one; **R2**: member of BRITE `ko01008`; **R3**: the definition
     names the compound a pathway makes ("helvolic acid biosynthesis cytochrome P450 monooxygenase": K21445, K22726-K22728, which
     are in no map and no module, so only the definition sees them), by the template and the exclusions of the versioned pattern
     list `ko_specificity_patterns.yaml` (the template matches 105 products on 348 of the 28,558 KOs; the cell's own structures and
     cofactors are left out, each class with its reason, and 48 products on 145 KOs remain); **R4**: at least one KEGG module and every one a secondary-metabolite module (`ko00002`'s
     "Biosynthesis of terpenoids and polyketides" and "Biosynthesis of other secondary metabolites", less "Terpenoid backbone
     biosynthesis"). 1,770 of the 28,558 KOs are flagged (R1 1,524, R2 541, R3 145, R4 695). The script stops when KEGG places a map,
     a module or a category it does not, or no longer gives a fact the card cites (LovB K20981 is R1, R2 and R4; ACE1 K15394, PsoA
     K15390 and K15391 are R2; the four helvolic-acid P450 KOs are R3; K00002, K01593, K01113 and K01915 carry no flag).
     **The table is flagged for the AGPL-3.0 public-release review (decision 13: KEGG data, committed on the terms of card T346) and
     `curation_status: proposed`: the R3 pattern list and the choice of secondary-metabolite classes await the principal
     investigator's review.**
   - *Support* (S1; **decision 59: there is no S2**, UniProt writes no KO cross-references since release 2020_06, so a Swiss-Prot
     reference corroborates no KO): a KofamScan row of the same KO on the same protein that is an assigned `kegg_ko` row or a
     `kegg_ko_candidate` with `score_ratio` at least `ko_support_min_score_ratio` (`TOOL_DEFAULTS["bgc_annotate"]`, 0.5, inclusive:
     the *R. edulis* audit's F20). **A KO KofamScan cannot judge is unsupported** (item 1 of T492's follow-up: KOfam gives 1,866 of
     its 28,453 KOs no threshold, LovB's K20981 among them; a hit of such a KO has no ratio): the conservative reading, so a
     compound-specific PKS KO of this kind, which KofamScan can never assign, never informs a level on eggNOG's word alone, and
     the row says so ("KofamScan has a hit for K20981, but KOfam gives the KO no threshold, so KofamScan cannot judge it"). When
     KofamScan did not run, no KO is supported. A KofamScan `kegg_ko` row is its own support.
   - *What it changes* (`ko_evidence` in the policies; reconciliation computes it from the rows, the runner writes the same facts
     on the evidence tables). (a) An eggNOG-mapper KO that carries a flag and is not supported is **withheld**: it informs no level
     (it is not in the gene's informative rows or support items), and the orthology vote (P17, T474) and the naming (T476) read
     `ProteinCall.ko_assessments` to leave it out; the row stays in `evidence_ids` and the summary says "KEGG ortholog K15394
     (eggnog_mapper) is specific to one pathway or compound (R2); KofamScan's best hit for K15394 is at 0.42 of its threshold, under
     0.5; it informs no level and is not read by the orthology vote or the naming (card T493)." An unflagged eggNOG KO keeps
     informing: orthology-only genes keep their level (D2 is not done, decision 58 U7). `withhold_unsupported_flagged: false` gives
     back every level. (b) P4 needs a supported KO to move a role (§6.2). (c) The qualifiers `ko_specificity`, `ko_support`,
     `ko_support_reason`, `ko_support_evidence_id` and `ko_withheld` on the rows (data dictionary §8), the table as the fourth
     database of reconciliation's tool run and in its version, and `metadata.reconciliation.ko_evidence` (the table in force, the
     rows by support, the withheld KOs with their genes, the genes P4 flagged without moving).
   - *Measured* (2026-10-29; the Af293 tree of `GCF_000002655.1`, T492's cached tree, every annotator but `reference_homology` and
     `merops` (their host installs predate T270's and T477's builder versions) served from its cache or, for `context_ingest` and `p450`,
     run (no tool of theirs but MMseqs2), InterProScan forbidden; base `origin/main` `6480a2f8` against this branch, both on a
     clone of the tree, 41 s and 1.8 GB a side): levels, classes and flags are equal, and 2 of the 31 `housekeeping_likely` genes
     lose the role. eggNOG-mapper's 801 (gene, KO) rows: 321 assigned by KofamScan, 102 at half of the threshold or more, 378
     unsupported (228 under half, 50 with a KO that has no threshold, 100 with no hit). 243 `kegg_ko` rows (eggNOG-mapper's and
     KofamScan's, per gene) sit on a flagged KO (R1 128, R2 45, R3 86, R4 99); of the 168 eggNOG rows among them (114 genes) 60 are assigned, 17 are at half or more and 91
     (on 38 genes, 41 KOs) are withheld; no gene's level changes (every one of the 38 has other informative rows). LovB (K20981,
     R1 R2 R4) on its 4 HR-PKS (AFUA_1G01010, AFUA_2G01290, AFUA_3G01410, AFUA_3G02530) and PsoA (K15390, 5 genes) and K15391 (4)
     are withheld for want of a threshold; ACE1 (K15394) on 7 genes is withheld on 6 (hits at 0.11 to 0.42 of its threshold) and
     supported on AFUA_6G13930 (0.58); each of the four helvolic-acid P450 KOs is withheld on 5 genes (hits at 0.03 to 0.12) and
     assigned on one (AFUA_4G14780-14830, BGC_027). `housekeeping_candidate` stays 101 (the flag is kept) and `housekeeping_likely`
     goes from 31 to 29: AFUA_5G02580 (K02147, map00190; no KofamScan hit) and AFUA_7G01240 (K03103, map00010; a hit at 0.49 of its
     threshold) keep `unknown_conserved`; the 27 genes P4 flagged without KofamScan support carry "uncorroborated eggNOG KO" in the
     flag's reason. The false positives of §23 item 10 (K00002 on AFUA_6G00510, K01593 on AFUA_6G09470, K01113 on AFUA_6G09590)
     keep their role as they did under T392 and now say why, and the glutamine synthetase AFUA_6G03530 (K01915, assigned: score
     300.8, threshold 32.6) stays `housekeeping_likely`. (The card's 95 and 29 are from the 23 October tree and policies 1.5.1; on
     this tree main gives 101 and 31.)

## 28. GO terms: one pinned release, term status and over-propagation tags (T483, decision 58)

BGC Annotate reads GO terms from three sources that do not share a release: eggNOG-mapper labels its terms from the `go-basic.obo`
bundled with the eggNOG data (data-version `releases/2026-03-25`), and InterProScan's InterPro2GO mapping and PANTHER's own terms
carry the ids and names of the InterPro release the run used. Nothing looked at `is_obsolete`, `replaced_by`, `alt_id` or the
`gocheck_do_not_annotate` subset, so an evidence table mixed two GO releases and marked no obsolete term. The *R. edulis* annotation
(Methods Report v3 §14 and Supplementary Table S-F4) generalised or removed such terms for GenBank. FunSuite does not change or
delete a row (a row is evidence): it **checks** each `go_term` row against one pinned release and **tags** the rows the
over-propagation rules mark. It is the first card of the Orthology lane of the annotation pack of 2026-10-28.

1. **The data.** `funsuite setup --tools go` (`go_db.py`) installs `go-basic.obo` of the Gene Ontology Consortium's release
   **2026-08-05** (data-version `releases/2026-07-26`; 48,340 terms: 38,092 current, 10,248 obsolete; 459 of the
   current terms are in the `gocheck_do_not_annotate` subset; 3,646 alt_ids), byte for byte, pinned by size (32,227,785) and sha256
   (`b08d45b2...`), from `https://release.geneontology.org/2026-08-05/ontology/go-basic.obo` into `third_party/go`
   (`FUNSUITE_GO_DIR`), with `manifest.json` last. The release archive keeps every release, so unlike ENZYME's the pin stays
   fetchable; `current.geneontology.org` pointed at the same file when the pin was set. The data are **CC BY 4.0** (GO's citation
   policy, section *License*, read 2026-10-29, and `property_value: terms:license` in the file's header, which the setup requires
   again); the attribution is in `NOTICE` and `docs/third_party_licenses.md`. The pre-flight verifies the file by size and
   sha256 (0.1 s) and the two annotators that carry GO terms require the tool (`required_tools`).
2. **The reader** (`go_ontology.py`, standard library and PyYAML). `GoOntology.check(id)` gives the term an id resolves to
   (an `alt_id` to its primary term, an obsolete term to itself) and its status (`go_status`): `current`; `obsolete` or
   `obsolete_replaced_by:<id>` (an obsolete term with exactly one `replaced_by` that is a live term; none, several or a dead one is
   plain `obsolete`); `do_not_annotate` (`subset: gocheck_do_not_annotate`; obsolete wins when both hold); `not_in_release` (the
   release holds the id neither as a term nor as an `alt_id`, or it is no GO id; **this fifth status is not in the card's list**:
   it is the honest answer for an id the pinned release cannot judge, and such a row informs a level as it did). `ancestors(term)`
   follows `is_a` and `part_of`; `non_redundant(ids)` keeps the terms that are no ancestor of another of the set.
3. **Where a GO term is checked.** An annotator whose rows *are* GO terms declares `Annotator.go_terms` (the feature types;
   `go_term` for `eggnog_mapper` and `interproscan_ingest`) and requires `go`; registering one without it is an error. The runner
   checks them **each time it assembles an annotator's rows**, cached chunks included (the design of the EC check, §25): the cache
   holds what the tool said and is never rewritten, so a new GO release, new rules or a new threshold re-checks a finished run
   without any tool running and without changing a cache key or a reading key (neither InterProScan nor eggNOG-mapper runs).
   A row gets, in its qualifiers: `go_primary_id`, `go_name` (the primary term's name in the pinned release; `feature_label` stays
   the tool's), `go_status`, `go_release` (`2026-08-05`) and `go_check_method` `funsuite-heuristic:go-hygiene`. A run whose GO
   release is missing, or whose rules do not fit the installed release (`rules_problems`: a term the rules name that the release
   renamed, obsoleted or lost), fails the annotator naming `funsuite setup --tools go` or the term, and leaves its cache as it was.
   The annotator's summary (`go_hygiene`, data dictionary §8.I) records the release, the sha256 of `go-basic.obo` and of the rules,
   the rows by status and by tag, the rows whose id was an alt_id and the proteins with a bulk transfer.
4. **The over-propagation tags** (`resources/go/overpropagation_rules.yaml`, the rules G1, G1r, G2, G2b and G3 of the *R. edulis*
   filter; `go_tags`, `go_tag_rules` (tag to rule), `go_tag_method` `funsuite-heuristic:go-overpropagation`). A tag marks a row as
   evidence that is likely over-propagated or off target; it removes nothing.

   | Tag | Rule | What it marks |
   | --- | --- | --- |
   | `go_compound_specific` | G1 | a term strictly below GO:0019748 (secondary metabolic process, `is_a` and `part_of`) that is not one of the 13 class-level terms (`secondary metabolite biosynthetic process`, `polyketide`/`terpenoid`/`alkaloid`/`melanin`/`siderophore` metabolic and biosynthetic processes, `nonribosomal peptide biosynthetic process`): it names one compound or one class of compounds (`helvolic acid biosynthetic process`, `mycotoxin biosynthetic process`) |
   | `go_compound_specific` | G1r | a term that `regulates`, `positively_regulates` or `negatively_regulates` a G1 process |
   | `go_compound_specific` | G3 | the three function terms that name one enzyme: GO:0050637 (lovastatin nonaketide synthase activity), GO:0046572 (versicolorin B synthase activity), GO:0140398 (versicolorin B desaturase activity) |
   | `go_symbiont_interaction` | G2 | GO:0044403 (biological process involved in symbiotic interaction) and the terms below it |
   | `go_symbiont_interaction` | G2b | a symbiont- or attacker-side term outside that subtree, by name: `symbiont...`, `development of symbiont in host`, `venom-mediated...`, `hematophagy` (host-side defence terms are not tagged) |
   | `go_bulk_transfer` | (threshold) | every GO row of a protein that has more than `TOOL_DEFAULTS["bgc_annotate"]["go_bulk_transfer_max_terms"]` (50) non-redundant current terms from an annotator that transfers terms by orthology (`Annotator.go_bulk_transfer`: `eggnog_mapper`); the rows carry `go_bulk_transfer_terms`, the count |

   "Non-redundant" is the *R. edulis* count: the distinct primary terms that are `current` (an obsolete, do-not-annotate or
   unknown term does not count), an ancestor of another of them left out. Some of the 13 class-level terms are not below
   GO:0019748 at all (`terpenoid metabolic process`); the list is the filter's, as data. PANTHER's own GO terms are kept and carry
   `go_basis` `phylogenetic_inference` (TreeGrafter's inference from the ancestral node, `go_basis` of the rules file, by `db_name`).
5. **What reconciliation does with the stamps** (policies 1.14.0, `go_hygiene` of `annotation_policies.yaml`).
   - A row whose `go_status` kind is `obsolete`, `obsolete_replaced_by` or `do_not_annotate` **never informs a level**
     (`informs_level`), so it is no P14 item, no deciding row and no cited evidence; a row the runner did not stamp (a report written
     before) informs as it did.
   - P14 counts a GO term on its `go_primary_id`.
   - A tagged row is evidence and may still inform a level, but it is not the deciding row of a gene while an untagged row of that
     level exists, and **a summary names no tagged term**: the gene's summary says "GO terms: N obsolete or do-not-annotate (they inform
     no level) and M tagged as over-propagated (K go_bulk_transfer, ...; evidence rows, not product evidence) (card T483)." and
     nothing else of them. `go_product_evidence(rows)` (`reconcile.py`) is the one function that gives the GO rows a product name may
     rest on (current, untagged, stamped); the product names of T476 read it.
6. **Measured on Af293** (`GCF_000002655.1`, the tree of 23 October re-run from its cache with no tool searching: 0 proteins
   searched, InterProScan and eggNOG-mapper not run, 28 s; GO 2026-08-05): 9,191 GO rows (eggNOG 6,289; InterPro 1,570; PANTHER 1,332)
   (per locus tag, as the evidence tables list them). By status: 9,119 `current`, 29 `obsolete_replaced_by`, 19 `obsolete`, 24 `do_not_annotate`, 0 `not_in_release`,
   0 alt_ids (48 obsolete: eggNOG 13, PANTHER 35; 24 do-not-annotate: eggNOG 12, InterPro 7, PANTHER 5; the card's numbers). By tag:
   `go_compound_specific` 154 rows on 111 genes and 35 terms (G1 135 rows and 26 terms, G1r 8, G3 11; 16 genes carry `helvolic acid
   biosynthetic process` in 7 BGCs, 6 genes `dehydroaustinol biosynthetic process` in 5 BGCs), `go_symbiont_interaction` 17 rows on 15 genes
   (all eggNOG, all G2; no G2b term on Af293), `go_bulk_transfer` 892 rows on 9 genes (53 to 104 non-redundant terms; 17 genes carry more
   than 50 eggNOG GO rows before the redundant ancestors are left out, at most 135). No gene's role, level, class, integrity, flags,
   conflicts or EC changed; no `evidence_ids` changed; 72 excluded rows on 62 genes informed no level (0 informed one, 0 were cited);
   62 genes' support counts fell by one or more; 178 summaries gained the GO note.
   One difference from the card's measure: `mycotoxin biosynthetic process` (15 rows) is tagged `go_compound_specific` because the
   *R. edulis* filter does not list it among its 13 class-level terms (it generalised it too); the card's 120 compound-specific rows
   leave it out. The list is data (`class_level_terms`): one line to add if the term should not be tagged.

## 29. Product names: an informative input product is kept, FunSuite names only the rest (T475, decision 58 U3)

Step 2 wrote no gene name before this card: `GeneAnnotation` had no product, the gene table and the GFF3 carried none, and the per-BGC
GenBank copied the input's `/product` as given, "uncharacterized protein" included (comparison row A15 of the annotation pack of
2026-10-28). The user's rule (decision 58 U3, 2026-10-28): **a product already annotated in the input (anything other than 'hypothetical
protein' / 'uncharacterized protein') keeps its original product and gene name**; enzyme names come from a specialised enzyme database
and the other products from a ranked scientific method (policy P18, card T476). T475 is the first half: the field, the rule that keeps an
informative input product, its provenance and the exports. T476 is the second half (policy P18, items 6 to 11): the ladder that names the rest. An
uninformative input that no rung names stays `hypothetical protein`.

1. **Decisions 34 and 38 stand.** The input `gene` and `product` are identity labels. They are never evidence, never set a role, a
   class, a level, a flag or a conflict, and are never parsed for what the protein does. The only test applied to an input product is the
   whole-name match of item 2, which decides **preservation**, not function ("polyketide synthase" as an input product does not make a
   gene one; a P450 whose input product says "transcription factor" stays a P450). `tests/test_product_names.py` changes every input product
   and checks that no role, class, level, flag, conflict, EC, evidence id or summary moves. FunSuite never assigns a gene symbol:
   `gene_name` is the input's, or `null`.
2. **The rule** (`bgc_annotate/naming.py`, data `resources/naming/uninformative_products.yaml`, `method`
   `funsuite-heuristic:uninformative-product`). An input product is **uninformative** when it is missing or blank, when it is the gene's own
   locus tag or protein id (with or without the protein id's version), or when the **whole** of it is a name of the list. It is compared after
   its whitespace is normalised (runs of whitespace, no-break space included, are one space), its case folded and a **trailing**
   identifier removed, repeatedly and never down to nothing: the gene's own locus tag or protein id, or a token of `identifier_tokens`
   (a locus-tag-like word with an underscore and a digit, `AFUA_1G00910`, `ANI_1_1234`; a RefSeq protein accession, `XP_747123.1`; a GenBank
   protein accession with its version, `EAL12345.1`), each alone or in parentheses or square brackets. The list:
   - **decided by the user (decision 58 U3, 2026-10-28):** `hypothetical protein`, `uncharacterized protein`;
   - **the six equivalents, which card T475 proposed "for the user to confirm or trim" and the user decided whole** (T523, board decision
     61, 2026-10-29, option A; the file's `curation_status` is `decided` and its version 1.1.0, 1.0.0 having been `proposed`): `conserved
     hypothetical protein`, `putative uncharacterized protein`, `uncharacterised protein`, `predicted protein`, `unnamed protein product`,
     `protein of unknown function`. All eight names are listed under `names.decided` and `names.proposed` is empty; the loader accepts a
     `curation_status` of `decided` or `proposed` only and requires `decided` exactly when no name is proposed, so a name added later is
     listed under `proposed` and makes the file `proposed` until the user decides it. No product moves: on Af293 the six match none of the
     271 uninformative products (all `uncharacterized protein`), and `reconciliation_version` changes only because the list's sha256 is part of it.

   Every other product is **informative**: `putative MFS transporter`, `DUF3328 domain-containing protein`, `protein of unknown function
   DUF1234`, `hypothetical protein, conserved`, `uncharacterized protein 2` (a bare number is no identifier) and `uncharacterized AFUA_1G00910
   protein` (an identifier inside a name is part of it). The patterns are tight on purpose: a wrong "uninformative" replaces an annotation the
   user asked to keep, a wrong "informative" only keeps a poor name.
3. **The fields** (data dictionary §8.B): `gene_name`; `product` and `product_source`; `predicted_product`, `predicted_product_source`,
   `predicted_product_evidence_ids`, `predicted_product_rule_version` and `predicted_product_inferences`. For an **informative** input,
   `product` is the input's product **verbatim** (no cleaning, no case change, no rewording; the consolidation records it without the
   whitespace around it), `product_source` is `input_annotation` and `gene_name` is the input's. Otherwise `product` is `predicted_product`
   (`product_source` `funsuite:<rule>`) if there is one, else `hypothetical protein` (`none`). `predicted_product` is computed for **every**
   gene, informative-input genes included, and is shown beside the input product; it never replaces it. The input labels reach
   reconciliation through the scope (`GeneInScope.gene_name` / `product`, read from the BGC Mining report's `GeneFeature`) and
   `GeneInput`; a gene with no usable translation gets its product like any other (the rule reads no evidence). A report written before
   T475 has `product` `null`: "not recorded", never inferred, and every export of it is as it was.
4. **The exports** (data dictionary §8.K).
   - Gene table: `gene_name`, `product`, `product_source`, `predicted_product`, `predicted_product_source`, right after `protein_id`.
   - GFF3 first `CDS` line of the gene (T627; its `gene` line when the GenBank gives it no exon structure): `product=` and `product_source=`, after `protein_id`.
   - Cluster GenBank: `/product` is the product. For a FunSuite-named CDS (`funsuite:<rule>`): `/note="product name: FunSuite <rule> (<rule
     version>)"` and one INSDC `/inference` per `predicted_product_inferences` (`similar to AA sequence:UniProtKB:P12345`, `protein
     motif:InterPro:IPR001128`: the model accepts only an INSDC type, a colon and a basis). A CDS the input annotated gets **nothing of the
     kind** (only the `fs_*` qualifiers and the summary note every annotated CDS has). `/gene` is the input's gene name and nothing else: a CDS
     keeps its own `/gene`, one that has none gets the input's `gene_name`.
   - **EC numbers of a hypothetical protein.** FunSuite writes no `/EC_number` (the accepted ECs are `/fs_ec`, T474). When the product is
     `hypothetical protein` and the gene has accepted ECs, a `/note` names them and says why they are not an `/EC_number`: table2asn refuses
     an EC number on a hypothetical protein (`SEQ_FEAT.BadProteinName`; the *R. edulis* annotation had 149 such CDS).
5. **Version and run summary.** `annotation_policies.yaml` 1.17.0 (1.19.0 with P18, item 6). The list's sha256 is part of `reconciliation_version`, the list is one
   of the reconciliation tool run's databases, and `metadata.reconciliation.product_names` records the split (informative input kept,
   uninformative by reason and by listed name, genes by `product_source`, genes with a predicted product, genes with an input gene
   name; data dictionary §8.I).
6. **The ladder** (policy P18, §6.2; card T476, board decision 58 U3, the user's answer: enzyme names come from a specialised enzyme database and the
   other products from a ranked scientific method). `naming.predict_product(call, gene, res, values, syntenic)` delegates to `bgc_annotate/product_names.py`, which
   returns a `naming.PredictedProduct` (`name`, `source` `funsuite:<rung>`, `evidence_ids`, `rule_version` `"3"` since T628 (`"2"` since T605), `inferences`) from the first of the rungs
   `N0_starship_component` (T628, board decision 72: the name of a Starship component), `N1_enzyme_name`, `N1b_syntenic_curated_name` (T605), `N2_core_architecture_name`, `N3_reference_name`, `N4_family_name`, `N5_ko_definition` and `N6_interpro_name` that gives a name that
   passes the cleaning rules; none is N7, `hypothetical protein`. Everything downstream (`product`, the five predicted fields, the gene table, the GFF3, the
   GenBank `/note` and `/inference`, the run summary) reads it as T475 built it; the `/note` of a FunSuite-named CDS reads `product name: FunSuite
   N4_family_name (1)`. The rungs and their conditions are the table of §6.2 P18; what follows is what is not in it.
7. **The tables** (`resources/naming/`, all `curation_status: auto`: **the principal investigator reviews the three name tables before the card is
   done**, and the cleaning rules and the compound list with them). (a) `core_architecture_names.yaml`: ten rules over the classes and antiSMASH domains
   (N2). The highly-reducing rule is the card's KS-AT-DH-KR without SAT or PT **plus an active KR** (`kr_activity:active`), because Af293's pyr2 (a
   KS-AT-DH-KR protein whose KR antiSMASH reads as inactive, a non-reducing PKS in the literature) was named "highly reducing" without it; an ER domain
   is not required (a reducing PKS without one is "partially reducing" in the fungal PKS literature: the PI may add a rule). (b)
   `family_name_templates.yaml`: 15 TCDB families, 12 DNA-binding domains, the CAZy and MEROPS templates (N4). (c) `annotation_class_map.yaml` 1.4.0:
   `product_name` on every class (43: 34 names and 9 `null` with their reason: the starship captain, the transposable-element class, the transcription factor,
   the secondary transporter, the two CAZy classes and the three TCDB-only classes, T485's class 9 one included at merge), in the style of the Guidelines and of NCBI's PGAP names ("SDR family
   oxidoreductase", "zinc-binding alcohol dehydrogenase family protein"). (d) `name_rules.yaml`: the cleaning rules (below). (e)
   `mibig_compound_stems.yaml`: 404 trivial compound names of MIBiG 5.0rc1's fungal entries (T491; `build_compound_stems.py` reads the `mibig.refs.tsv` that
   `funsuite setup --tools refhits` builds; CC BY 4.0, `NOTICE`). **The compound test is as good as MIBiG's list**: tryprostatin, fumitremorgin,
   chanoclavine, versiconal and fumagillol are not in it, which is why N1 also refuses the ECs of pathway-specific KEGG orthologs and N5 refuses the
   flagged ones. `tests/test_product_name_rungs.py` holds every name any table writes to the QC of the cleaning rules and checks each is a fixed point of the
   cleaning. The four tables are part of `reconciliation_version` and the reconciliation tool run's databases.
8. **The cleaning rules follow the Guidelines** (EMBL-EBI, NCBI, PIR, SIB; INSDC recommends them since 2018; github.com/ncbi/International-Protein-Nomenclature-Guidelines,
   `internatprot_nomenguide.md`, last updated 07-AUG-2025, sha256 `581d9417...f1e80`, read 2026-10-29): section 2.A American spelling, no diacritics; 2.B
   symbols (a name carries no gene symbol: the card's rule, stricter than the Guidelines, which let a eukaryotic name carry one); 2.C punctuation (no
   colon, semicolon or comma except in a chemical name or an enzyme name, brackets balanced); 2.E lower case except acronyms, Greek letters in full, no
   "protein" after an enzyme name, **identifier types to avoid** (EC numbers, COG, GO, locus tags), no kingdom, species or location; 2.F phrases and
   terms to avoid (the Guidelines' lists verbatim); 3.A sources (ENZYME names "strong preference", expert override allowed for names ending in a
   parenthesised qualifier: **P18 keeps ENZYME's accepted name as written**, the card's rule; the PI may ask for the override), 3.B multifunctional proteins
   ("bifunctional", functions in the order of the domains, separated by a slash; more than two: no N1 name) and "XXX family protein" / "XXX
   domain-containing protein" for a family or a domain. The Guidelines' rules this module does not enforce are listed in `name_rules.yaml` `not_enforced`
   (linking words, Roman numerals, the hyphens of compound modifiers).
9. **What the cleaning does to the names the card cites.** Swiss-Prot "Cytochrome P450 monooxygenase easK" (symbols `easK` and the entry mnemonic `EASK`
   come from the entry's own `GN` and `ID` lines, recorded in `source_details`) becomes "cytochrome P450 monooxygenase"; "D-lactate dehydrogenase
   [cytochrome], mitochondrial" becomes "D-lactate dehydrogenase (cytochrome)"; "Smr domain-containing protein C11H11.03c" loses the ORF name; "Zinc finger,
   C2H2-type" becomes "C2H2-type zinc finger"; "Protein RTA1" and "Uncharacterized X" are refused. The *R. edulis* failures (Table S-F2) are the tests'
   cases: symbol-keyed names, KO names tied to one pathway (N5 refuses the flagged KOs, N1 the ECs they list), location suffixes and invented `_N` symbols (a
   trailing symbol is removed, never made up: FunSuite assigns no symbol).
10. **Measured on Af293** (`GCF_000002655.1`, 1,066 genes of 53 BGCs; the tree of T474 reconciled on its caches by `round14-tip` `65db8384` (base) and by this
    branch; CUPP is not run (its cache is a rows version behind), DeepLoc ran for the one protein whose digest changed; no other tool searched).
    **No field of any of the 1,066 gene summaries or 53 BGC summaries outside the seven product fields differs from the base**; `reconciliation_version` is the
    only other change. Predicted names: **745 of 1,066 genes** (N1 61, N2 61, N3 17, N4 323, N5 109, N6 174; 321 genes get none). Of the **271 genes with no
    informative input product, 78 get a name** (N1 1, N2 5, N4 37, N5 10, N6 25; 193 stay `hypothetical protein`); of the **795 informative** ones 667. Against the
    input product (an instrument for the evaluation only): of the 667 informative genes with a predicted name **13.8 % agree exactly, 22.8 % after normalisation
    and 53.1 % in the head noun** (11.6 / 19.1 / 44.5 % of all 795); by rung (genes, head-noun agreements) N1 60 (37), N2 56 (34), N3 17 (13), N4 286 (203),
    N5 99 (36), N6 149 (31). In a leave-own-species-out emulation (every reference hit of *A. fumigatus* removed from the cached references; T441's real mode is
    not built) N3 names none (the 17 self-hits go to N4), E1 falls from 31 to 11 genes, and the agreement is 13.8 / 22.3 / 51.3 %. A hand review of 50 head-noun
    disagreements (seed 7; an approximate classification): about 36 are the same function at another level of generality or in other words ("cytochrome P450" for
    "cytochrome P450 monooxygenase", "terpene cyclase" for "terpene cyclase/mutase family protein", "pectin lyase" for "polysaccharide lyase family 1 protein"),
    about 11 are related but not the same name (a family for a function, KEGG's wording for a gene's own name), **3 are different functions** (AFUA_3G15140
    "isochorismatase family hydrolase" named "isopropylmalate dehydrogenase-like domain-containing protein", AFUA_5G10090 a VOC family protein named after a
    ubiquinone methyltransferase family, AFUA_5G14880 an aminoglycoside-phosphotransferase-fold protein named "mitochondrial inheritance protein 9 family protein":
    all three are N6 names from a Domain or Family entry that covers part of the protein) and two doubtful ones (AFUA_1G10160, a UbiA family terpene synthase named
    "terpene cyclase" by the class map; AFUA_3G03510, a sugar phosphate isomerase fold named "3-dehydroshikimate dehydratase" by both KO annotators). Other
    findings for the PI: the TF DNA-binding table names a protein with a C2H2 domain "C2H2-type zinc finger transcription factor" whatever else it does
    (AFUA_5G02420 is a splicing factor; the TF annotator's call); the terpene-cyclase class names prenyl synthases "terpene cyclase"; the N1 names that remain
    pathway-specific without a MIBiG stem ("5-dehydro-6-demethoxyfumagillol dioxygenase", "versiconal hemiacetal acetate reductase") were refused by
    `n1_specific_ecs`, and an N3 name at R0 keeps one ("tryprostatin B 6-hydroxylase" for ftmC, correct for Af293's own record).
    `resources/naming/evaluate_product_names.py <results/sample>` prints these figures from a tree.
11. **Not done.** T441 (leave-own-species-out calibration) is not built; T437 (the taxon relation of a reference hit) is (§17 item 15): a hit takes the
    floor of its relation (R0 and R1 0.80, R2 and R3 0.70, R4 and R5 no name) and `not_assessed` the 0.80 row; card T512 re-measures with it. N1 has no ER-aware "partially reducing" rule; the PKS, NRPS and terpene rules name
    the class's architecture and no substrate; the integrity of a gene is not read (a `degraded` hydrolase is named like a competent one; the Guidelines'
    "inactive" is not used because the loss of activity is a prediction).
12. **T475's own measurement** (before P18 named anything): `GCF_000002655.1`, 1,066 genes of 53 BGCs, the tree of 29 October re-run on its caches, no tool searching but
   DeepLoc for the one protein whose digest the merged policies changed): **795 genes keep an informative input product and 271 do not**
   (all 271 are `uncharacterized protein`; the six equivalents (decided since decision 61) match none, so they change nothing on
   Af293); 218 genes have an input gene name. Base (`c56422fa`) against this branch on the same caches: no field of any gene summary
   outside the new ones differs (role, level, class, subclass, EC, flags, conflicts, evidence ids, summaries, the 53 BGC summaries);
   `reconciliation_version` is the only other change. The BGC table is byte for byte the base's; the GFF3 and the gene table equal the
   base's once the new attributes and columns are removed; of the 1,066 CDS of the 53 cluster GenBanks 795 keep the input's `/product`
   byte for byte (the consolidation's own, no naming note, no `/inference`), 271 are `hypothetical protein` and differ from the base
   only in `/product` (265) and, for the 6 with accepted ECs (AFUA_3G01460, AFUA_4G12010, AFUA_5G12690, AFUA_5G15020, AFUA_6G00310,
   AFUA_6G09790), in one `/note` that names the EC; no `/gene` is added or changed.

13. **The web shows the product, its source and the predicted name** (card T509; `web/src/utils/annotationRecord.ts` `geneProduct`, the one reader). The gene
   table's Product cell prints the final `product` with its source under it (`Input annotation` for `input_annotation`, `Named by FunSuite: <rung label>` for
   `funsuite:<rung>`, `No name found` for `none`: FunSuite's word, never the input's); the gene panel and the evidence drawer say the source in full (the
   unchanged input product, a rung of §6.2 P18 with the naming-rule version, or no name), what became of an input label that was not kept (or that the input
   gave none), the predicted name beside an input-kept product labelled a prediction (never the gene's product), the INSDC `/inference` values the cluster
   GenBank cites for it, and the evidence rows it rests on, in the same table as the gene's other rows. A name's evidence is not a value of the gene, so
   `evidence_ids` does not list it (on Af293, 294 of the 745 genes with a predicted name cite a row outside `evidence_ids`): the server's
   `GET /api/results/annotation-evidence` (data dictionary §8.M) cites `predicted_product_evidence_ids` after `evidence_ids`. A gene whose summary records no
   product (a dataset written before T475) shows the input's label as the views always did and nothing beside it. The searches (the gene table's, the BGC
   Explorer's) find a gene by the input's label, the final product and the predicted name. The track's popover and arrow names carry the product and its
   source.

## 30. The transporter annotator (`contp`, T540)

The annotator `contp` (`src/funsuite_bgc_np/bgc_annotate/contp.py`; the release, setup, pre-flight and driver launcher in
`src/funsuite_bgc_np/contp.py`; the batch driver in `src/funsuite_bgc_np/contp_driver.py`) is **default** (the user's answer of
2026-10-29 to the licence question: a default download with a printed notice, as for KofamScan; `--no-contp`,
`bgc_annotate.contp.enabled: false` and a web job's JSON boolean `contp` leave it out). It gives the proteins of the consolidated BGCs
(§1; decision 41's scope) a **second, independent vote that a protein is a transporter**, so that a real transporter is not missed when
TCDB has no hit for it ("prioritize transporters cards ... another consensus tool maybe. ConTP can give another vote to avoid miss real
transporters", the user, 2026-10-29). It writes evidence, never a role or a level (§3.3); its feature type `transporter_contp` is in the
policies' `never_informs_level` (policy version 1.28.0, vocabulary 1.18.0): it is one vote of P7's rule for the role `transport`, which
can only *unlock* a role that a class of the class map or a characterized reference already casts (§6.2 P7).

1. **The tool** (read from the repository and the files on 2026-10-29, `docs/remediation/tasks/T540-contp-transporter-vote.md`). ConTP 1.0.0
   (Feng, He, ..., Gao, *Communications Biology* 2026, doi:10.1038/s42003-026-11044-8; repository `Wonka1999/ConTP`, tag `v1.0.0`, commit
   `943033b4b312380402db0a0edf983d48483aa613`) embeds a protein with ESM-2 650M (`esm2_t33_650M_UR50D`, the mean of the last layer's residue
   vectors, 1,280 numbers) and maps it with a small MLP (1280 -> 640 -> 640 -> 320, supervised contrastive loss) into a space where each
   class has a prototype: the **substrate head** has 70 substrate classes (a multi-label rule: every class whose `softmax(-distance)` reaches
   0.034, the top one if none does) and the **TC head** 1,064 TCDB prototypes (the nearest by `torch.cdist` of L2-normalised vectors; the
   paper counts 1,352 TC families). It was trained on **transporters only** (TCDB plus UniRef90 homologues): **it has no "not a transporter"
   output** and no cut-off of its own, so every protein gets a nearest prototype. A call is therefore a FunSuite rule (item 3), never
   upstream's. It is not independent of TCDB (it was trained on TCDB's sequences): its value here is a different method (a sequence embedding,
   not an alignment) for the proteins TCDB's alignment floors (T485) miss. The paper's own benchmark is among known transporters
   (TC weighted F1 0.96 with a random split, about 0.22 to 0.25 below 0.90 identity), taxon-agnostic, with no fungal result.
2. **The licence** is "ConTP Research and Non-Commercial License" (copyright 2026 Wenjia He, added 2026-08-09): research, teaching and internal
   evaluation, **commercial use not permitted** without written authorisation, redistribution only for non-commercial research with the
   licence. It is incompatible with vendoring into this AGPL package, so `funsuite setup --tools contp` downloads the pinned files from the
   repository at the commit above and prints the notice (`contp.LICENCE_NOTICE`); `NOTICE` and `docs/third_party_licenses.md` record it, flagged
   for decision 13's review (the KofamScan precedent, T492 / T500). A user who cannot accept it passes `--no-contp` to every run.
3. **The call.** Per protein the TC head's nearest prototype and its distance (the Euclidean distance between the L2-normalised vectors) are
   kept. A protein is **called** when the distance is at most `TOOL_DEFAULTS["bgc_annotate"]["contp_max_distance"]` (**0.55**, the user's answer
   of 2026-10-29; `funsuite-heuristic:contp-distance-cutoff`; **provisional** until T282 / T538 calibrate it on the gold set) and, for P7's
   vote, the prototype counts as transport **through the same data as a TCDB row** (T539, the user's decision of 2026-10-29, `tcdb_transport.TransportRules.prototype_verdict`,
   `resources/tcdb/transport_calls.yaml`: a prototype of the solute-transport subclasses 1.A, 1.B, 2.A or 3.A that is not in a family on the list; a prototype of 4.C, 1.I, 3.D,
   class 5, class 8 (accessory factors) or class 9 casts no vote, and TCDB entries (`ref_id`) do not apply to a prototype). T540 had counted TCDB classes 1 to 5 whole. 0.55 is the 99th percentile of ConTP's own held-out transporters (500 sampled from the shipped test
   split: 0.28 at the 95th, 0.39 at the 97.5th, 0.55 at the 99th; top-1 equals the labelled TC id on 479 of 498): a number from upstream's data,
   not from any genome. On the Af293 cached tree (the probe in `docs/remediation/references/T540_contp_probe/`) 85.4 % of the 89 genes with
   a TCDB call and a segment lie within it and 6.2 % of the 372 enzymes and factors (9.1 % of those with a segment: the membrane enzymes of the
   BGCs, UbiA prenyltransferases, acyltransferases and terpene cyclases, enter above it); the false calls never become a role by themselves
   (item 7). The substrate head is **not** a detector (AUROC 0.65 for the same question; it gives every protein a label by construction) and
   votes nothing: its labels are kept on a call as evidence for a reader.
4. **The rows.** A `transporter_contp` row (`ml_prediction`, `upstream:contp@1.0.0`, `score_kind` `distance`) for a protein called (hint **E4**:
   the nearest TC prototype's TCID as `feature_id`, the family and description as the label; qualifiers `status` `called`, `tc_class`, `tc_family`,
   `tc_family_name`, `distance`, `second_tcid`, `second_distance`, `substrates` with their probabilities, `cutoff`, `cutoff_rule`,
   `call_method`, `model`, `length`) and for a protein it **could not assess** (hint **E5**, `status` `not_assessed`, `reason_code` `too_long`
   over `TOOL_DEFAULTS["contp"]["max_residues"]` (2,000 residues: ESM-2 has rotary positions and runs past 1,022, but ConTP's training set has
   65 of 47,420 sequences over 1,022, at most 1,049, and attention memory grows with the square of the length), `empty` or `unknown_residue`,
   with the reason in words). A protein it scored whose distance is beyond the cut-off has **no row**: its distance is in the chunk's kept
   answer and in the summary's histogram. A `not_assessed` row is **never read as "no vote"**: P7's reason says that ConTP did not assess the
   protein and why.
5. **Setup, environment, driver.** `funsuite setup --tools contp` (`bootstrap_contp`; `SetupStep("contp")`, after `bgc_mac_map` and `maspr`, which
   already fetch ESM-2 650M's two files into torch's hub cache) installs, in `third_party/contp` (`FUNSUITE_CONTP_DIR`), ten files of the
   pinned commit, each by size and sha256 (`LICENSE`, `model/ConTP.py`, the two Lightning checkpoints `ckpt/lightning_logs/{substrate,tc}/checkpoints/last.ckpt`
   of 5,768,824 bytes each, the two `class_embeddings.pth` prototype files and their `select_cluster.npy`, the two mapping CSVs: 7.4 MB in
   all) with `funsuite_contp_manifest.json` last, and the helper environment `funsuite-contp` (`workflow/envs/contp.yaml`: Python 3.12.15,
   conda-forge PyTorch 2.5.1, numpy 2.1.3 and PyPI's fair-esm 2.0.0, the stack of `funsuite-deeploc2`: torch 2.6's `weights_only` default
   breaks fair-esm's own load of the ESM-2 checkpoint; the osx-arm64 build has Apple's MPS backend), whose prefix is `FUNSUITE_CONTP_ENV`. Nothing
   downloads at run time: the pre-flight (`check_tool_health("contp")`) checks the ten files, ESM-2's two files in the hub cache and the
   environment's packages at their pinned versions. The driver (`contp_driver.py`, JSON in and out, run by path with `-I -B` in that
   environment, one process per runner chunk) imports **upstream's own `model/ConTP.py`** from the pinned copy, loads the checkpoint's weights
   through an allow-listed `pickle.Unpickler` (upstream's Lightning pickles hold only inert `omegaconf` containers; upstream loads them with
   `weights_only=False`, which FunSuite does not), embeds as upstream's `ESMWrapper` does and calls upstream's `forward` and
   `find_nearest_cluster`; it sets `TORCH_HOME`, refuses a missing file and has no network code.
6. **The device** is the Apple GPU (MPS) or CUDA when the host has one, else the CPU (`device: auto`; the run record's `contp.device`,
   `device_requested`, `torch` and `fair_esm` say what was used; the device is not in the cache key). The **vote is the same on the CPU and
   the GPU**: on the 56 Af293 proteins nearest the cut-off (49 of them with a distance between 0.50 and 0.60, plus the 8 transporter genes of
   item 7) the same real driver gave, against the GPU run of the whole sample, a maximum distance difference of **4.0e-6**, the same nearest
   prototype for **56 of 56** and **0 flips** of the call at 0.55 (38 proteins first: 1.5e-6, 0 flips). CUDA was not available and is not
   tested; torch's MPS and CPU kernels agree to the sixth digit on this model, so a flip would need a distance within 1e-5 of 0.55.
7. **Cache and wiring.** The runner caches by sequence key and chunk (250 proteins a chunk). The cache key is the tool version, the pinned
   files' sha256 (the two checkpoints, the two prototype tables, ESM-2's file), the commit, the driver's protocol version and the options
   (`TOOL_DEFAULTS["contp"]`: `max_residues`, `batch_tokens`, `top_substrates`, `top_tc`); the **reading key** (`reading_parameters`:
   `ROWS_VERSION`, the vocabulary version, the cut-off, the substrate threshold) is kept beside it, so changing `contp_max_distance` re-reads
   every chunk's kept `contp_answer.json` (every protein's top TC prototypes and substrate probabilities) and runs **no model** (T333's
   mechanism, `Contp.reread`). The three paths: CLI (`funsuite bgc-annotate`, default, `--no-contp`; the standalone `funsuite contp [--fasta F]
   [--device D] -o DIR` writes `contp.tsv`, `contp.json` and `raw/`; `funsuite bootstrap-contp`), Snakemake (`contp` in `tools.bgc_annotate`,
   `bgc_annotate.contp.enabled`, the `ContpAdapter` registered as `contp`, `timeouts.contp`, the `onstart` gate through
   `required_tools_for_step`) and the web runner (`contp` JSON boolean, `metadata.parameters.bgc_annotate.contp` with `requested`, the version,
   commit, the checkpoints' sha256 and the options; `launcher_tool_availability()["contp"]`). A web job sent with `contp: false` records `requested: false`
   and runs without the annotator, which its report lists `not_requested`. **The launcher has no box for it yet** (a follow-up card, T541: the
   server default is on and a job unticks nothing).
8. **P7 and the Af293 measurement** (§6.2 P7). The role `transport` needs a transmembrane segment that a TM source assessed **and one of three
   votes**: a TCDB call, a ConTP call (a `called` row whose nearest prototype is of a solute-transport subclass not on T539's list) or a Pfam transporter family (data in `annotation_policies.yaml`,
   `curation_status: proposed`); with no TM source that assessed the protein a TC subfamily, or a ConTP call and a TCDB call together, keep the
   role flagged `tm_unchecked`; a protein a TM tool found soluble stays withheld. On the cached Af293 tree (1,066 genes, 53 BGCs; DeepTMHMM2 and
   InterProScan from the earlier run, TCDB, MEROPS, localization and the other annotators from the cache), `funsuite bgc-annotate` with
   `contp` on the 1,065 distinct proteins: **154 called, 25 not assessed (every one over 2,000 residues: 2,019 to 8,515), 886 beyond the
   cut-off**; of the called, 124 in TCDB classes 1 to 5 and 30 in classes 8 and 9; **496.6 s on the Apple GPU** (5 chunks, 5 driver
   processes, the whole step 568 s), peak resident memory **5.98 GB** (the process tree; the 2.6 GB ESM-2 weights plus the batches). The base
   (`aad01094`, T522's rule) and the branch were compared gene by gene on every field: **`transport` 89 to 97 genes; exactly the eight genes
   T522 withheld change, and only their `role`** (`unknown_conserved` to `transport`, class and level E3 unchanged, `transport_role_withheld` 8
   to 0): `AFUA_3G15300` (ConTP 2.A.1.2 at 0.346), `AFUA_4G01480` (2.A.1.2, 0.431), `AFUA_5G10140` (2.A.1.3, 0.230), `AFUA_6G00440` (2.A.4.5,
   0.211, the cation diffusion facilitator: the right family) and `AFUA_8G00140` (2.A.1.2, 0.307) by a ConTP call and the Pfam vote, and
   `AFUA_3G02610`, `AFUA_4G00260` and `AFUA_7G00220` (ConTP 0.64, 0.71 and 0.58, beyond the cut-off) by the Pfam vote alone. No other gene's role,
   class, level, integrity, flag or conflict changed, and no gene lost `transport`. The Pfam vote alone gives all eight; the ConTP vote alone gives
   five; the three together are the "second opinion" the user asked for. A tree reconciled with `--no-contp` (no ConTP row, no driver process) gives the same eight changes through
   the Pfam vote alone and no other; a gene with neither a Pfam family nor a TCDB call would carry the flag with "contp did not run" as the
   missing vote's reason.
9. **What the vote does and does not say.** A ConTP call is similarity to a characterized transporter family in a learned space, never an
   identification: its substrate labels are the head's on its training distribution (taxon-agnostic, no fungal benchmark), the distance is not
   a probability, and the cut-off is a heuristic whose false calls on soluble TCDB-adjacent proteins (an eIF4A helicase at 0.25) are
   harmless only because the vote cannot create a role and a segment is still required where a TM source assessed the protein. Not done: the
   launcher box (T541), CUDA, calibrating the cut-off and the Pfam list on the gold set (T282 / T538) and the PI's review of the Pfam list.

## 31. The curated-match decision (`curated_match`, T600, board decisions 56 and 68)

The annotator `curated_match` (`src/funsuite_bgc_np/bgc_annotate/curated_match.py`; the constants `TOOL_DEFAULTS["curated_match"]`, the gene-role data
`resources/curated_match/reference_gene_roles.yaml`) says **what a BGC's match to a curated reference may claim**. `reference_homology` already says how well
a BGC matches each entry of the two curated databases (§17 items 13 and 16: the `mibig_entry_similarity` rows of MIBiG 5.0rc1, a pre-release, and the
`funbgcs_entry_similarity` rows of FunBGCs, with the order of the pairs, T599); decision 56 fixed four labels for a match (S1 to S4) and the 2026-10-30
measurements of the curated pack corrected four details of them, which is this rule. It is **default**, has **no switch** (name the annotators to leave it out) and
**runs no tool and searches no protein**: it is a lookup over the BGC rows of the annotators before it (the shape of `context_ingest`, §13), derived on every run and
never cached (a new constant, a new gene-role rule or a new curated table changes the labels and costs no search). It is an annotator of its own, not a third
derived feature type of `reference_homology`, because it reads `context_ingest`'s `mibig_hit` rows too (`Annotator.reads_bgc_rows`, T600: the runner hands an
annotator the BGC rows and the summary of the annotators it names that finished in the same step run), has its own tool run (so a lookup that did not happen is said
with its recorded reason: decision 52) and is the one place the labels are decided. Its pre-flight is `curated_bgc` (the tables) and `taxdump` (the taxon
relation); its feature type `curated_match` (vocabulary 1.21.0) is E4, `funsuite-heuristic:curated-match`: similarity and a label, never an identification and
never a novelty claim.

1. **The labels** (every number in `TOOL_DEFAULTS["curated_match"]`, PROVISIONAL until T607 measures them under leave-own-species-out; `rule_version` is on every record):
   - **S1 `same_cluster`**: the reference's organism is of the genome's strain or species (T437's R0 to R2, **by NCBI taxid**: FunBGCs' "Neosartorya fischeri NRRL 181"
     is *Aspergillus fischeri*, so a name decides nothing; an entry with no taxid, or one the pinned taxonomy does not resolve, is `not_assessed` and cannot be S1 or S2);
     the one-to-one matching covers at least 0.90 of the reference's genes at a mean identity of at least 0.95; no backbone gene and no tailoring gene of the reference is
     missing (an `unknown`-role gene counts as tailoring: not knowing what a gene does is never a reason to let its absence pass); over at least three positioned pairs
     (T599, `curated_collinearity_min_pairs`) the match keeps the gene order, |Kendall tau| of at least 0.80 (the case of FBGC00592, which T479's rule calls eligible and whose
     tau is 0.17 over five blocks); the reference has at least `mibig_label_min_ref_genes` (3, T479's number, read and never retyped) genes and the match pairs a backbone gene.
     A missing transporter or regulator does not cost the label.
   - **S2 `orthologous_cluster`**: up to the same genus (R0 to R3), coverage at least 0.80, a backbone identity (the lowest of the matched backbone genes) of at least 0.80,
     no missing backbone gene, at most one missing tailoring gene. What it may claim is `s2_claim`: `curated_analogue` (the reference compound replaces predictions, not
     claimed identical, missing and extra genes listed: board decision 68 D-C2) or `analog_of` (the reversion D-C2 names if T607 measures an S2 precision under 0.80);
     one constant.
   - **S3 `related_partial`**: the backbone is matched and its identity reaches 0.50 or the coverage reaches 0.50 (decision 56: "0.50 or more on either measure"); name, class
     and `analog_of` only. A missing backbone gene (with another backbone gene matched) caps the label here.
   - **S4 `weak`**: listed, nothing propagated: every other match, a reference of fewer than three genes, a match that pairs no backbone gene.
2. **Gene roles of the reference** (`funsuite-heuristic:reference-gene-role`, `curation_status: proposed`, the PI reviews it): a missing reference gene costs what its role says.
   The role is MIBiG's own function category where the entry has one (`Scaffold biosynthesis` backbone; `Tailoring`, `Precursor biosynthesis`, `Activation / processing`
   tailoring; `Regulation`; `Transport`; 66 of the 452 active fungal entries), else the genes MIBiG names in the biosynthesis section (a gene of a module, a synthase of a
   terpene class: backbone), else a keyword rule on the curated protein name (FunBGCs' protein names are descriptive, "nonribosomal peptide synthetase GliP"; MIBiG's are
   mostly gene symbols, "GliP", which say nothing: `unknown`). Each rule lists examples and counter-examples a test runs. Each missing gene is listed with its role, the basis
   of the role and whether any search could have matched it (a protein with an internal stop cannot: it is listed and never counted missing). Where the reference records no
   backbone gene at all, the genes the BGC Mining tools call core and a pair reaches stand in (`backbone.basis` `query_core_gene`), and a match that pairs none is S4.
3. **Locus evidence and quality are recorded, never decide** (D-C7). MIBiG's `quality` is `questionable` for 451 of 451 fungal entries (a gate on it would block every fungal
   transfer) and 276 of 451 record no locus-evidence method, among them pyripyropene A, helvolic acid, fumigaclavine C and trypacidin; Af293's active gliotoxin entry BGC0003307
   records only "gene expression correlated with compound production". Each source record keeps them (`curated`), the web shows them, no label reads them.
   **A retired entry never decides** (D-C3): it is a compound and structure dictionary and corroboration, never the only basis of a label. A source whose entry the curated table
   does not hold as `active` has `decides: false` with the reason (the retirement reasons MIBiG records); a compound a retired entry names is listed in the record's merged compound
   set (`retired_entry_corroborates`). The crosswalk (T596) covers active entries only (the retired entries' proteins are T609's), so no retired entry reaches a match today.
4. **Superclusters.** FBGC00287 is one 21-gene fumagillin and pseurotin entry; after T443c each Af293 part misses the other pathway's backbone, so a whole-entry rule would label
   both parts S4, while MIBiG keeps BGC0001067 and BGC0001037 apart. A FunBGCs entry the crosswalk shows at the locus of at least two MIBiG entries
   (`supercluster_min_mibig_partners`; relations `same_locus` and `overlapping_locus`), or one no MIBiG entry covers whose name joins several compounds (T597's `slash_separated`
   and `several_compounds` rules), is a **supercluster reference**: the finer MIBiG entries decide, and the entry is judged on the **contiguous sub-span** of its genes that the BGC
   matches (the other pathway's genes lie outside it and are not missing), with a label of at most `supercluster_max_label` (S3) and the flag `supercluster_reference`.
5. **One consolidated record per locus** (`CuratedMatchRecord`, data dictionary §8.E5 to §8.E10). A MIBiG entry and the FunBGCs entry the crosswalk puts at its locus (`same_locus`
   or `overlapping_locus`; the FunBGCs entry attaches to the MIBiG entry among the BGC's own that shares most genes with it, so no entry is in two records) are ONE record with
   both `source_records`: they are not two independent votes (the databases share literature, and f-BGM was trained on FunBGCs). The record's label is the better of the DECIDING
   sources' labels and both are kept (`source_labels`, `label_source`); the compound sets are merged by InChIKey (T597; the curated facts of each compound are T601's, item 7), and a difference between the
   sources' compound names is the flag `compound_name_disagreement` (31 of 197 same-locus pairs on 2026-10-30, mostly FunBGCs family names; `name_agreement` `agree`,
   `substring`, `differ`). The KnownClusterBlast hit of the same MIBiG entry (`context_ingest`'s `mibig_hit` row) corroborates it and gives its pairs' order (T599's `collinearity`, or
   made from the hit's pairs); a MIBiG entry with no such hit has no gene order to judge, said in the record (`collinearity_basis` `not_available`; the MIBiG entry rows' positions are
   card T615).
6. **What reaches the report.** One BGC row per record (`evidence/curated_match.bgc.tsv`: every S1 to S3 record and the best `s4_listed_max` (3) S4 records of the BGC, the rest counted
   in `weak_not_listed`), and reconciliation writes on each BGC's summary `curated_match_lookup` (decision 52: `searched` or `not_searched` with the recorded reason; a BGC that was not
   searched has NO statement, never `no_reference_match`) and `curated_match` (the label, the best record whole, the others in brief) and **`known_cluster` follows the label**
   (T503: S1 and S2 `curated_match`, S3 and S4 `weak_similarity`, a BGC searched with no record and no hit `no_reference_match`: never a novelty claim). `mibig_analogue` (T480, T598) is
   unchanged beside it. The annotated BGC table gains `annotation_curated_match`, `annotation_curated_match_label` and `annotation_curated_match_known_cluster`. A gene no BGC lists
   (T614) has no curated match: a match is a BGC's. The web words it through `utils/annotationRecord.ts` `curatedMatch()` and `utils/knownCluster.ts` (the status follows the label);
   the curated-chemistry panel is T606's (`web/src/components/structure/CuratedChemistryPanel.tsx`, `web/src/utils/curatedChemistry.ts`: the match, the compound cards and the curated / predicted switch on the Chemical Structure tab).
7. **The curated facts behind a match (T601, board decision 68 D-C5: every compound is a record, no headline; `bgc_annotate/curated_match_facts.py`, `funsuite-heuristic:curated-facts`).** A reliable match retrieves and stores what the entries curate, read from the installed curated tables by accession through the match's own one-to-one pairs (T599): nothing is searched, computed or invented, and a field a source does not record is `null` or absent. **S1 and S2** store the full facts, **S3** the compounds' names and classes and MIBiG's biosynthesis classes (no structure, module, gene function), **S4** nothing (no compound, no `facts`; the contract refuses an S4 record that has either). (a) `CuratedMatchRecord.compounds`: EVERY compound of the entries (MIBiG lists several for a cluster and records no product role), each with its synonyms, RDKit's SMILES, formula and mass (T597's structure and its `structure_source`), `structure_conflict` and `stereo_discrepancy` (T597: the structure kept is shown with the disagreement, never resolved silently), `reason` when there is none, MIBiG's database ids, classes, curated bioactivities (name, observed, references) and the evidence that establishes the structure (NMR, MS, X-ray ...). (b) `facts.biosynthesis`: MIBiG's classes, the modules (type, active, the genes each spans, the domains in MIBiG's order: the A domain's substrates with SMILES and proteinogenic flag and their evidence, C-domain subtypes, modification domains, carriers) and the paths, each module gene mapped to the BGC's gene through the pairs (`query_locus`, or `mapped: false` = unpaired). (c) `facts.gene_functions`: for each pair, MIBiG's function categories and their evidence (Knock-out, Activity assay ...) or FunBGCs' curated protein name, with `scope: reference_gene` (a fact about the reference's gene; the gene-level use is T605's, item 9). (d) `facts.source_facts`: for each entry its database, accession, version, status and retirement reasons, organism and taxid, the locus evidence (MIBiG: accession, span and methods, e.g. gliotoxin's "Gene expression correlated with compound production", doi:10.1016/j.femsle.2005.05.046), every reference it cites (MIBiG: the DOIs and PubMed ids of loci, compounds, genes, modules, paths and the legacy list; FunBGCs: the primary PMID and DOI), MIBiG's quality and completeness (recorded, never used: D-C7) and the repository URL (none for FunBGCs: it has no page per entry). **Size:** the whole record lives in the BGC-level row `curated_match:<record id>` (11 to 15 KB for an S1 record on NC_007199.1, 8 KB for the S3 one that names five compounds); a BGC's summary carries a thin copy (`detail: summary`: each compound's identity and classes, no facts; `CuratedMatch.best_evidence_id` names the row), so the dataset the web loads grows by about 2 KB for the whole chromosome, the report `bgc_annotate.json` by 56 KB of 2.62 MB (2 %) and `evidence/curated_match.bgc.tsv` by 49 KB. **Exports:** `exports/fungi_bgc_curated_compounds.tsv` (one row per BGC, record and compound: `CURATED_COMPOUND_COLUMNS`, data dictionary §8.K), the BGC table's `annotation_curated_compounds` and the annotated GFF3's `curated_match`, `curated_match_label` and `curated_compounds` attributes on a BGC's `biosynthetic_gene_cluster` line. A report written before T601 has no `facts` and loads unchanged; the web draws none of it yet (T606's panel). **Measured** (NC_007199.1 copy, re-derived from cache, no tool run): BGC_008 stores fumiquinazoline A, C and D with their three MIBiG structures, the FmqA module A domains (anthranilic acid and its five alternative substrates, tryptophan, alanine; Structure-based inference, ATP-PPi exchange assay), the five MIBiG gene annotations with Knock-out and Activity-assay evidence mapped to AFUA_6G12040 to 12080, and FBGC00343 with doi:10.1021/bi1012029 and PMID 20804163; BGC_007a stores gliotoxin with BGC0003307's evidence and FunBGCs' PMID 15979823; BGC_007b (S3) names terpestacin and the preterpestacins with their class only.
8. **Measured and unverified.** Every number is provisional until T607. On the real NC_007199.1 tree (re-derived from its cache, no tool run) BGC_007a is S1 from one record of
   both databases, BGC_003 S1 from FunBGCs alone and BGC_007b S3, not gliotoxin. The 21 characterised Af293 clusters were labelled with the pure functions over the kept DIAMOND tables of
   an older unsplit whole-genome tree (`tests/benchmark/curated_match_af293_labels.py`, the literature gene sets as the loci): S1 15, S2 1 (neosartoricin: the same genus, by taxid), S3 2
   (sphingofungin; TAFC, a supercluster by its name), no record 3; the task card T600 has the table. A run on a current tree with the T443c split is not verified.

9. **The gene level: a reliable match lifts the curated names and functions to the paired genes (T605, board decision 68; `bgc_annotate/syntenic_ortholog.py`, `funsuite-heuristic:syntenic-ortholog`).** Inside an S1 or S2 match a pair rests on identity AND on its place in a complete locus that keeps the reference's gene order (T599, T600): positional orthology, stronger than the best hit of the protein alone. `syntenic_genes(rows, bgc_id, min_identity=)` reads the pairs of one BGC from its BGC-level rows: a record counts when its label is S1 or S2 and it holds the curated facts, a source record when it decides (an `active` entry, D-C3) and its OWN label is S1 or S2, a pair at an identity of at least `syntenic_min_pair_identity` (0.30, the floor the pairs are made at; provisional until T607); each pair carries what the sources record of the reference gene (T601's `gene_functions`: the curated protein name and symbol, MIBiG's function categories and evidence). **(a) The stamp.** The runner writes the qualifier `syntenic_ortholog` (`record_id`, `label`, `label_name`, `source`, `accession`, `reference`, `identity`, `abs_tau`, `locus_tags`, the row's `taxon_relation` and `non_independent`, `method`, `rule_version`) on the `ref_hit` rows of `reference_homology` that are a pair, in place, before the tables are written (`runner._stamp_syntenic_evidence`, like T493's KO qualifiers); the cache is never rewritten and the evidence ids do not hash it, so a tree annotated before is served from its cache and gets the stamp. T437's relation and T438's E1 gate are unchanged: the stamp carries the relation of the row beside the pair, and no level moves. **(b) The name.** Rung `N1b_syntenic_curated_name` of P18 (§6.2, §29; P18 `rule_version` 2): below an informative input product and below ENZYME's name, above N2; a gene with no pair is never named. **(c) The role.** P1's `syntenic_ortholog` block: the MIBiG function categories of the paired reference gene, where the entry records evidence for them (any method: the same reading as a reference vote's `experimental`), give a role through the vocabulary's role table when exactly one role results, as ONE vote of kind `syntenic` (the pair of the highest identity), at the level of the pair's own `ref_hit` row held to E3 (`max_vote_level`: never E1, the thresholds of an E1 candidate are not asked of a pair; the vote cites that row, so the original evidence stays on the gene and its summary quotes the methods and references). It ranks **below a class's and a core call's vote** at the same level, takes no part in P10's contradiction of a core call, and a role that differs from the winner's is a P1 conflict; the checks of a reference vote hold (P6: a Starship role needs a confirmed E1 reference; P12: regulation needs a transcription-factor call; P7: transport needs a membrane segment and a vote). FunBGCs records no function categories, so its pairs name genes (b) and give no role. **What can change:** the `predicted_product` (and the `product` where the input is uninformative) of a gene with a pair; the `role` of a gene in an S1 or S2 BGC that a class gives none and that MIBiG curates with evidence (it adds a role where none was given; `level`, class, flags, EC and the BGC counts of E-levels do not move); policies 1.31.0 and `reconciliation_version`. **What does not change:** the three naming tables stay `curation_status: auto`, every input product that is informative, S3 and S4 matches (named, never paired for genes), genes with no pair. **Measured** (NC_007199.1 copy re-derived from cache with the four annotators, no tool run, every input product set to `hypothetical protein` in the copy's consolidated JSON): 59 pairs of S1 BGCs, 59 `ref_hit` rows stamped; the 12 gliotoxin genes of BGC_007a (gliZ to gliT, AFUA_6G09630 to 09740) are all named by N1b from FBGC00058 and BGC0003307 (thioredoxin reductase for gliT, nonribosomal peptide synthetase for gliP, glutathione S-transferase for gliG ...), the unpaired genes of the locus (AFUA_6G09600, 09610, 09620, 09745 ...) are not; 33 genes of the four S1 BGCs take N1b (BGC_003 7, BGC_007a 12, BGC_008 5, BGC_009 9), 19 of them with another name than before; no role, level or class moves on the chromosome (the four MIBiG pairs of BGC_008 with evidence vote the role their class already gives); with the real input products no `product`, role or level moves and the 33 `predicted_product_source` become N1b. The E1 and ENZYME-name behaviour needs the eggNOG, HIT-EC and KofamScan annotators, which this tree does not hold.

## 32. The virulence submodule (decision 79: foundation T677, lane cards T678-T688)

**Status: the foundation (T677), PHI-base's asset (T678), the `phibase` (T679, §32.9), `virulence_families` (T680, §32.7) and `effector_predict` (T682, §32.12) annotators, the two Starship cargo rows of `context_ingest` (T685, §13 item 10, §32.8), TargetP and the secretion gate (T681, §32.10) and reconciliation's virulence axis with the contract and the exports (T686, P19, §32.11) and the web panel (T687, §32.13) are built.** T677 declared the vocabulary, the policies' starting rules and the `host_context` option.
No other virulence annotator or setup asset exists yet; each is a lane card named in §32.6.


### 32.1 Why a separate axis

The user's requirement (2026-11-04) is a submodule that deep-annotates effector genes and other virulence-related genes of Pezizomycotina, **human
and animal pathogens included**. The review of the pack (`docs/remediation/claude_science_pack_2026-11-04/evidence/effector_review.md` §5.5-§5.7,
§10.3, §11) found that the evidence that works for plant-pathogenic fungi and the evidence that works for human and animal pathogens are largely
disjoint, and that the field's classifiers are plant-pathogen artefacts:

- PHI-base's only effector term is `effector (plant avirulence determinant)`. On the pinned release (4.19, `releases/phi-base_v4-19_2026-02-27.csv`)
  **2 of 2,473** fungal interactions with animal hosts carry it. The experimentally validated Pezizomycotina effector set is **151 proteins over 33
  species** (611 interactions); the virulence signal is an order of magnitude larger (`reduced virulence` 4,025 interactions, `unaffected
  pathogenicity` 2,602, `loss of pathogenicity` 790, `increased virulence` 311, `lethal` 142). Mammalian-host Pezizomycotina material is small: 372
  interactions over **258 proteins** in 13 species, **0** effector-labelled, 182 with `reduced virulence` or `loss of pathogenicity`.
- Exactly two reviewed predictors were trained on human-pathogen material (FungalRV, 2011; FunVFPred, *Candida*, 2026). EffectorP 1/2/3, Predector,
  ApoplastP, LOCALIZER and the rest are plant-pathogen trained; ApoplastP's positive class is the plant apoplast and LOCALIZER's destinations are plant
  organelles, so neither has a meaning for an *Aspergillus fumigatus* or *Trichophyton* protein.
- There is no independent third-party benchmark of fungal effector predictors, and no EffectorP 4.
- FunSuite's approved roles (§4.3) are **functional**, and the MIBiG enum they map has no effector or virulence category.

### 32.2 The decisions (T677, the user, 2026-11-04, decision 79)

- **D1 = A: "effector" is not a role.** Effector and virulence status are typed evidence rows and a gene-level `virulence` block (T686) **alongside the
  role, never replacing it**, following the `localization` / `secretion_class` precedent (T275, T481): a recorded property that sets no role. Options
  B (a role `virulence_associated`) and C (a role `effector`, undefined for the 0 of 372 mammalian-host interactions) were not chosen.
- **D2 = A: `host_context` is an explicit sample parameter** (`plant` | `animal` | `both` | `unknown`, default `unknown`), never inferred from the
  organism (*Fusarium oxysporum* is in PHI-base with 339 plant and 13 mammalian host interactions) and never replaced by "run everything".
  Plant-host-specific tools run only under `plant` or `both`, animal-track tools only under `animal` or `both`; under `unknown` only the host-agnostic
  layers run and a gated tool records itself `not_requested`, "host context undeclared": the absence is visible and explainable.
- **D3 = B (against the recommendation, "Allow > E4 once calibrated"):** a classifier starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and rises, with no
  further decision, to the level T688's measured constants give for that classifier and host track; until they exist the starting cap holds. A
  classifier never sets a role (P3), and nothing on the virulence axis touches the role (D1). The rule is §5 rule 7.
- **D4 (answered with the pack): every annotator of the submodule runs by default**; none is opt-in. Default does not mean ungated: EffectorP and
  FunVFPred run only under the `host_context` D2 allows. TargetP 2.0 (T681), a DTU academic-licence tool, follows the licensed-tool rule of T668 (chosen at
  `funsuite setup`, otherwise `not_requested`, "not chosen at setup"). `funsuite setup` installs the EffectorP 3.0 + WEKA 3.8.4 assets and the
  FunVFPred weights unconditionally (both small and CPU-only).

### 32.3 Host context (built by the foundation)

| Where | How |
|---|---|
| CLI | `funsuite bgc-annotate --host-context {plant,animal,both,unknown}` (default `unknown`) |
| Snakemake | `bgc_annotate.host_context` in `config/config.yaml` (`BGC_ANNOTATE_CONFIG_KEYS` and a parse-time check in `workflow/rules/common.smk`); the rule passes `--host-context` unless it is `unknown` |
| Web job | the JSON string `host_context` of `POST /api/pipeline/start` (HTTP 400 for anything but the four values; a boolean or another spelling is refused, never coerced) |
| Launcher | a labelled list "Where the host of this organism lives"; the job is sent the value only when it is not `unknown` |

It is validated before anything runs (`funsuite_bgc_np.host_context.check_host_context`), handed to every annotator as
`AnnotatorContext.options["host_context"]` (always present), and recorded in the report's `metadata.host_context` and, for a web job, in
`metadata.parameters.bgc_annotate.host_context`. The runner gates nothing on it. An annotator of the virulence track reads it with
`host_context_of(context.options)` and decides its gate with `host_gate_reason(host, tracks, what)`, which gives the one wording: under `unknown`
"host context undeclared (how to declare it)", under the other track's host "host context is animal; EffectorP's positive class does not occur in this
input". The cache key of an annotator includes the host context only if the annotator's rows depend on it (its card decides). The curated-Starship
batch (`scripts/starbase_batch`) passes no host context, so its runs are `unknown`; a per-sample host would be one more key in the batch's job options,
which needs a table of hosts per Starship that does not exist yet.

### 32.4 What the vocabulary declares (1.24.0)

| Annotator (default) | Card | Feature type | Scope | Evidence class | Level rule |
|---|---|---|---|---|---|
| `phibase` | T679 | `phi_hit` | gene | sequence_similarity | E2-E4 by phenotype, identity, coverage and genus; **no E1 at first release**; a `tested_negative` row is evidence against (built, §32.9) |
| `virulence_families` | T680 | `virulence_family` | gene | sequence_model_match | `effector_specific` E3 (E2 when the gene is classically secreted: `level_if_classically_secreted`, applied by P19), `virulence_associated` E3, `context_only` E5; **built** (§32.7) |
| `effector_predict` | T682 | `effector_prediction` | gene | ml_prediction | E4 at most (P3), rising only to T688's measured level |
| `funvfpred` | T683 | `virulence_prediction` | gene | ml_prediction | E5 until locally calibrated, then T688's measured level at most |
| `context_ingest` (T269) | T685 | `starship_cargo_position` | gene | genomic_context | E5, a position; **built** (§32.8) |
| `context_ingest` (T269) | T685 | `starship_cargo_bgc` | BGC | genomic_context | E5, a position, never a detection; **built** (§32.8) |

All six types are in `never_informs_level` and carry their starting caps in the policies' `caps` (§5 rule 7).

### 32.5 What a virulence call may claim

A PHI-base hit says "homologous to a protein whose disruption changed virulence in a stated pathogen-host pair", never "this gene is a virulence factor in
this organism" and never a function. A family row says the protein carries a domain curated as effector- or virulence-associated, with the secretion and
size caveats of its card. A classifier row is a prediction, capped, from a tool trained on other material, and on the animal track the only classifier
is a *Candida*-trained one at E5. The Starship cargo rows are a position (anchored to the assembly analysed, because Starships vary among isolates of
the same reference strain), never a virulence claim. The wording of an absence (a gated tool under `unknown`) is the web's (T687, §32.13): a tooltip and the About page, never a sentence of the page.

### 32.6 What each card builds

| Card | Builds | State |
|---|---|---|
| T677 | decision, vocabulary 1.24.0, policies 1.34.0, `host_context` on every path, this section | **built** |
| T678 | PHI-base 4.19 pinned at setup in two host-track partitions (`docs/phibase.md`) | **built** |
| T679 | the `phibase` annotator and `funsuite phibase` (§32.9) | **built** |
| T680 | the `virulence_families` annotator and its curated family table | **built** |
| T681 | TargetP 2.0 as a licensed tool in the secretome, the secretion class as a gate on strength | **built** (§14.12, §32.10; the live check waits for the user's copy) |
| T682 | the `effector_predict` annotator (EffectorP 3.0) | **built** (§32.12) |
| T683 | the `funvfpred` annotator | not built |
| T684 | Foldseek structural effector families | withdrawn by the user (kept for its evidence; a later 3D package) |
| T685 | Starship cargo position (genes and BGCs) in `context_ingest` | **built** (§13 item 10, §32.8): the rows; the summary fields and the conjunctive sentence are T686's, built (§32.11) |
| T686 | reconciliation (P19), the gene `virulence` block, the contract, the exports | **built** (§32.11, §6.2 P19): `supported` is gated by T688's release gate, which is data and empty |
| T687 | the web virulence panel, the declared host context, the wording of an absence | **built** (§32.13; board decision 80: decision 73 stands, so a tooltip and the About page, not a banner) |
| T688 | calibration and the release gate | not built |

### 32.7 The `virulence_families` annotator (T680)

**Built.** A curated lookup over rows the pipeline already holds: no tool, no new scan, no download and no licence question
(`bgc_annotate/virulence_families.py`; the table, the matching and the level rule are the pure `bgc_annotate/virulence_family_table.py`, which
reconciliation and the web read without importing an annotator). On the human and animal track, where no validated effector predictor exists,
family evidence plus curated homology is the only defensible machinery (`effector_review.md` §5.7), and this is its family half.

**The table** `resources/virulence/virulence_families.yaml` (`curation_status: proposed`: the PI has not reviewed the classes and tracks) has 24
entries: the 21 Pfam entries of the pack's table (`effector_pfam_entries.tsv`, protein-match counts read from the InterPro API on 2026-11-04,
Pfam 38.2, InterPro 110.0) the MEROPS families `S08` and `M36` by id and, since T681, the animal track's `gpi_anchored_cell_wall` (below). Each entry has its Pfam and InterPro accessions, a display name, the host
`track` (`plant`, `animal`, `both`), the `class`, the protein-match count with the date it was read (none for a MEROPS family), a `caveat` where the
review asks for one (`effector_review.md` §8.1: CFEM's matches include membrane proteins, LysM, NUDIX and chitin-binding domains are mostly in
non-effector proteins, Pfam has five matches for MAX) and at least one primary reference with a DOI and the statement it supports. No entry
without a reference (`parse_table` refuses it). The classes:

| Class | Meaning | Entries |
|---|---|---|
| `effector_specific` | specific to effector or toxin proteins | PF11584 ToxA, PF18224 ToxB, PF18661 AvrLm4-7, PF11529 AvrL567-A, PF23364 MAX, PF08995 NIP1, PF14856 Hce2 (plant track); PF09044 KP4, PF30480 and PF25139 secreted LysM effector (both) |
| `virulence_associated` | a documented association with virulence or host interaction, also present in other proteins | PF05730 CFEM, PF07249 cerato-platanin, PF11327 Egh16-like, PF01185 and PF06766 hydrophobins, PF08881 CVNH, PF12296 HsbA, MEROPS S08 and M36 (both); PF05630 NPP1 (plant) |
| `context_only` | overwhelmingly in non-effector proteins | PF00293 NUDIX, PF01476 LysM, PF00187 chitin recognition (both) |

`PF11917` (DUF3435, the Starship captain's domain) is read by the same InterProScan scan but is no virulence family: it keeps its
`starship_machinery` role (T621) and has no entry. The classes of PF12296 (HsbA), PF09044 (KP4) and PF08881 (CVNH) are the weakest: the cited studies report
developmental and surface roles (HsbA, where a deletion raised virulence in *Mucor lusitanicus*), growth inhibition of other fungi and no necrosis (KP4), and
expression and localisation without a deletion phenotype (CVNH); the entry's `caveat` says so and the PI may demote them. **Every DOI was resolved against
Crossref on 2026-11-04** by the maintainer script `resources/virulence/check_virulence_families.py` (46 references with the two of `gpi_anchored_cell_wall`, T681; title and year compared, 0
problems; `--counts` re-reads the InterPro counts, none had moved). The unit tests check each DOI's shape and never use the network.

**What it reads.** The rows of the annotators earlier in the same step run (`Annotator.reads_rows`: `interproscan_ingest`, `merops`, `dbcan` and, since T681, `localization`),
never an earlier run's tables. A `domain` row matches an entry by its Pfam accession (a Pfam row) or by the InterPro entry in its `interpro` qualifier (any
member: a PROSITE profile of the CFEM entry is the CFEM entry too); a `peptidase_family` row by its family id unless it is a non-peptidase homologue (MEROPS
`X.9nn`, T477) or an inhibitor; a `cazy_family` row by its family id (the schema reads them; the table lists no CAZy family yet, because the pack gives none
with a reference). One row for each family a protein carries, spanning its source rows.

**The `gpi_anchored_cell_wall` entry (T681 item 4, animal track).** The one entry that is not read from a family: its source is `gpi_proxy`, a reading of `localization`'s rows, a SignalP 6
Sec/SPI signal peptide and DeepLoc 2.1's membrane type "Lipid anchor" (`funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor`), the same proxy the secretion class reads
(`gpi_proxy.read_proxy`; `tests/test_targetp.py` keeps it equal to `reconcile._secretion`'s reading on the same rows). In animal-pathogenic fungi GPI-anchored cell-wall proteins are a
principal adhesin and immune-evasion class (Dranginis et al. 2007, doi:10.1128/MMBR.00037-06; the adhesins of human fungal pathogens, Chaudhuri et al. 2011, doi:10.1186/1471-2164-12-192;
`effector_review.md` §3.2, §5.7), so under `host_context` `animal` or `both` a positive proxy also writes a `virulence_family` row `gpi_anchored_cell_wall` (class `virulence_associated`,
level `E3`, its two source rows as evidence, the reading and the proxy's usability sentence in the qualifier `gpi_proxy`). **The proxy-usability gate of the secretion class applies unchanged**: the row
is written only while the proxy is usable (a calibration made under the DeepLoc model and release of the rows, with a PPV at or above `gpi_proxy_min_ppv`); otherwise it is not written and the
secretion class says `gpi_not_assessed` as before. Under `plant` (and under `unknown`) the entry is not evaluated, a tool run `funsuite (animal track)` `not_requested` with the usual reason, and
the proxy keeps only the effect it had on `secretion_class` (`sp_retained`, `gpi_anchor_proxy`): a GPI-anchored cell-wall protein is a negative for apoplastic-effector candidacy on the plant track. The
calibration's sha256 and the PPV floor are in the annotator's cache key, so a new measurement makes the rows again.

**The level** (the card's rule, `family_level`, the one place it is written):

| Class | Level hint | When the gene's `secretion_class` is `classical` |
|---|---|---|
| `effector_specific` | `E3` | `E2` |
| `virulence_associated` | `E3` | `E3` |
| `context_only` | `E5` | `E5` |

**The secretion class is a reconciliation output** (`GeneAnnotation.secretion_class`, T481, from SignalP, the transmembrane helices, the ER-retention rule and
the GPI proxy of all the gene's rows) and no annotator can read it, so the annotator does not invent one: every row's `level_hint` is the level without it
(`level_without_secretion`), and the row carries `level_if_classically_secreted` and `secretion_class_read: false` as data for P19 (T686), which applies
`family_level(family_class, gene.secretion_class)`. A source row hinted below `E3` caps the family row (`apply_ceiling`), and a MEROPS hit that covers under
`reconcile_merops_min_unit_coverage` of its unit (T340, the same constant as reconciliation's) is capped at `E4` (`level_cap`). `virulence_family` is in `never_informs_level`
(decision 79 D1): none of this changes a gene's role, class, EC or level, which `tests/test_annotation_virulence_families.py` proves by reconciling a gene with and
without the rows. No "small, secreted, cysteine-rich" rule exists: it would be `E5` by T677 D3 and double-counts EffectorP's own features (`effector_review.md` §11.5 item 4); and
no structural family assignment (the MAX gap stays open; Foldseek is the withdrawn T684).

**The row** (data dictionary §8.J4): `feature_id` the Pfam or MEROPS id, `feature_label` the display name, `tool` `funsuite`, `method`
`funsuite-heuristic:virulence-families`, `db_name` `FunSuite virulence families` with the table's `version` as `db_version`, `evidence_class` `sequence_model_match`, and the
qualifiers `family_class`, `track`, the identifiers, `source_annotator`, `source_feature_type`, `source_evidence_ids` (the evidence ids of the source rows, so the provenance chain is explicit),
the two levels, `references` (the DOIs) and `caveat`.

**The host context** (§32.3). An entry of the plant track is evaluated only under `host_context` `plant` or `both`, an entry of the animal track only under `animal` or `both`, an entry
of the `both` track always. A track not evaluated is a tool run of the annotator, `funsuite (plant track)`, `not_requested` with the reason of `host_gate_reason`
(under the default `unknown`: "host context undeclared (...)"; under `animal`: "host context is animal; the plant-track family set does not occur in this input"), so the absence is stated.

**Sources and failure.** `interproscan_ingest` is required (`reads_runs`: `resolve_annotators` and the Snakemake parse refuse a list without it; if it failed in the same run the
annotator fails with that reason, never "no hit"); `merops` and `dbcan` are read when they finished in the same run, and a table part whose source did not run is a tool run
`funsuite (peptidase_family rows)` `not_requested` with the reason. The cache key holds the table's sha256, the host context, the rule version, the MEROPS floor and a digest of the
source rows the entries match, so a new InterProScan or MEROPS run, a new table or another host context makes the rows again (a lookup of milliseconds, one chunk).

### 32.8 The Starship cargo rows (T685)

**Built; the rows only.** `context_ingest` writes `starship_cargo_position` (a gene) and `starship_cargo_bgc` (a consolidated BGC) from the pure rule in
`bgc_annotate/starship_cargo.py`; §13 item 10 is the full specification (what is an element, the qualifiers, containment, the machinery exclusion, the anchor, the
three points the literature does not establish). The summary fields of `BgcAnnotationSummary` and the conjunctive sentence of the gene summary are **T686's** (built, §32.11); this
subsection fixes what T686 reads.

**What a cargo row is.** A position, `genomic_context`, E5, in `never_informs_level` (policies 1.34.0, unchanged by T685: no vocabulary or policies bump). No role,
class, level, flag, conflict or product name reads it; a test reconciles one tree with and without the rows and compares every gene and BGC summary. The conjunctive
claim is the only one a cargo row supports: *"lies within Starship element <id> (<family>) and carries <evidence class> at <level>"*, never that the gene is an effector,
a virulence factor or was transferred, which a single assembly cannot show (§13 item 10).

**What a reader of the rows (T686, T687) takes from them**

| Need | Where |
|---|---|
| Is the gene cargo? | a gene row exists **and** `locus_tag in qualifiers.locus_tags` (a row belongs to a protein: two loci with one protein have a row each and the table lists both at both loci). No row means *not assessable* or *machinery*, never "not cargo" |
| Finding the row | `evidence/context_ingest.tsv` (a BGC's row in `context_ingest.bgc.tsv`). A gene's row is **not** in its `evidence_ids` (they list the rows a decision rests on, and a cargo row decides nothing: `never_informs_level`); T686's `virulence` block cites its evidence id itself. A BGC's row is in the summary's `context_rows`, like every BGC-level row (served by `GET /api/results/annotation-context`) |
| Was cargo position assessable? | `metadata.annotator_summaries.context_ingest.sources.starship_cargo.status`: `ingested`, or `not_assessable` with `why` (a genome input: `starship_cargo.GENOME_NOT_ASSESSABLE`; a Step 0 input whose report is unreadable: the reason, and a run warning) |
| Element id and family | `qualifiers.element_id` and `element_family` (`null` when the input has no `Starbase-Data` comment; `element_family_source` says which), `element_id_source` (`starbase_accession` or `input_record`) |
| Containment of a BGC | `qualifiers.containment` (`contained` \| `partial`), `overlap_fraction`, `overlap_bp`; `whole_sequence` (`true`: the Step 0 no-detection BGC, no detection) |
| Distances | `distance_to_element_start_bp`, `distance_to_element_end_bp` (to the record's ends; `boundary_basis` `input_record_ends`) |
| The captains | `captain_positions` (every captain, none is *the* captain), `captains_from`, `captain_families` |
| The anchor | `assembly_accession` (the sequence analysed; `assembly_accession_basis` `input_record`), `input_sequence_sha256`; `host_assembly` (Starbase's, not analysed; `host_assembly_is_insdc`) |
| The rule | `method` `funsuite-heuristic:starship-cargo-position` / `...-bgc`, `rule_version` `1`, `level_hint` `E5` |

**Three points left open for the cards that follow.**

1. *`assembly_accession` is the record, not the host assembly.* On a Step 0 input the sequence analysed is the Starship record (a Starbase accession such as `SSB000003.1`),
   and the assembly it was cut from is a separate, unanalysed fact (`host_assembly`). A sentence that must name "the assembly" should say which of the two it names.
2. *`element_family` is Starbase's curated family, absent without the comment.* starfish's own family call is the captain's profile (`captain_families`) and the element's
   family is not inferred from it; a sample without the comment has no element family to word.
3. *No element is delimited by FunSuite.* The record is the element because the person gave it as one; if Gene Prediction later accepts a record that is not a Starship, the
   rows still say "the input record is the element" (`element_basis`). The distances are to the record's ends, never to a boundary a tool found.

### 32.9 The `phibase` annotator (T679)

`bgc_annotate/phibase.py`; default; required tools `phibase` (the PHI-base partitions and DIAMOND of `funsuite-mibig-blast`, `docs/phibase.md`) and `taxdump` (the pinned NCBI
Taxonomy that gives each claim its genus verdict); `chunk_size` 500, every CPU a chunk; the standalone `funsuite phibase` (below).

**1. A hit is a virulence phenotype, never a function.** PHI-base records that a pathogen gene was deleted or mutated and that the mutant's virulence was lost, reduced,
increased or unchanged on a stated host. That is a phenotype of a mutant, so the annotator writes its own feature type, `phi_hit`, and **PHI-base is not a fifth database
of `reference_homology`**: no `phi_hit` row feeds P1, a protein class, a reaction class, an EC number or a product name (no module that gives one reads the type; a test
scans them), and `phi_hit` is in `never_informs_level` (decision 79, T677 D1), so a gene's role, class, EC and level are byte-identical with and without the rows (a test
reconciles a gene with and without the rows the annotator wrote). T686 reads them for the gene's `virulence` block.

**2. Which partition.** The host context of the run chooses (`host_context_of(context.options)`; §32.3): `plant` searches `phibase_plant` only, `animal` `phibase_animal`
only, and `both` and `unknown` (the default: PHI-base is host-agnostic, only the classifier tools of the track are gated) both. One DIAMOND search per partition searched,
`--ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50` (`TOOL_DEFAULTS["phibase"]`, T270's search), one tool run per
partition (`DIAMOND (PHI-base plant-host partition)`, `... animal-host partition)`) with `db_version` the release tag `PHIbase_release_v4.19`; a partition a declared host
leaves out is a tool run `not_requested` with `host_gate_reason`'s wording ("host context is plant; an animal-host PHI-base reference does not occur in this input"). The
cache key holds the DIAMOND options and the partitions searched and what they were built from, **not** the host context itself: `both` and `unknown` share one cache, and
a narrower context is a search of its partition only. A protein with interactions on both kingdoms (`host_dual`, 79) is in both partitions and each partition's row reads
only the interactions of its own host kingdom; the 79 proteins whose hosts are neither plant nor animal (a fungus, an amoeba) are in the whole-set database only and are
**not searched** (recorded limit). The whole-set database `phibase` is not searched.

**3. One row per claim.** A PHI-base protein is a list of interactions. The annotator groups the interactions of a hit on the partition's host kingdom by phenotype class and by
the genus verdict (`group_interactions`), so a row never mixes "loss of pathogenicity" with "unaffected pathogenicity" and its level, polarity and genus verdict are about all
its interactions alike. The representative interaction (closest pathogen to the genome, then a Pezizomycotina, then PHI-base's record number) gives the card's scalar
qualifiers (`phi_base_id`, `pathogen_species`, `pathogen_taxid`, `host_species`, `host_kingdom`, `phenotype`, `pubmed`); `interactions` lists every one. The qualifiers are in
`docs/data_dictionary.md` §8.J6.

**4. The level hint** (`level_hint`; `TOOL_DEFAULTS["bgc_annotate"]["phibase"]`, T270's thresholds, **provisional until T688**, which measures them separately for the plant and
animal tracks and for within- and cross-genus transfer). Reconciliation (T686) may cap a hint, never raise it.

| Level | Rule |
|---|---|
| `E2` | `loss of pathogenicity` or `effector (plant avirulence determinant)`, in a pathogen of the **genome's genus** (`same_genus` true), identity >= `e2_min_identity` 0.50 and both coverages >= `e2_min_coverage` 0.80 |
| `E3` | the same two phenotypes otherwise (another genus, or the genome's genus below the E2 floors); `reduced virulence` and `increased virulence (hypervirulence)` at any distance; and a **tested negative** (`unaffected pathogenicity`), all at identity >= `e3_min_identity` 0.30, both coverages >= `e3_min_coverage` 0.50 (the search's own floor) and bit score >= `min_bitscore` (0: T270 has none) |
| `E4` | an alignment below those floors, and every phenotype that is no virulence phenotype (`lethal`, `chemistry target: ...`, `enhanced antagonism`, none recorded): a row with `polarity` `none` and `virulence_phenotype` false that makes no virulence claim and that a reader counts nothing of |
| `E1` | **not claimed at first release.** An E1 is a characterized reference whose *function* is experimentally shown (§5); a knock-out phenotype shows a contribution to virulence, a different claim. Whether a within-genus `loss of pathogenicity` transfer earns E1 on the virulence axis is a measurement T688 makes, and a policy bump then applies |

A **tested negative** (`unaffected pathogenicity`, 5,851 interactions in the release) is evidence AGAINST a virulence association, not a missing signal: its row has `polarity`
`negative` and `tested_negative` true, is E3 at most (E4 under the floors) and is never a positive vote; reconciliation reports it in the gene's summary (T686:
`conflicts_with_tested_negative`). Hits to bacterial and other non-fungal pathogens are rows like the others, with `pathogen_group` recorded and `same_genus` false: any
cap by pathogen group is T688's measurement.

**5. The genus verdict** is the genome's genus against the pathogen's in the pinned NCBI Taxonomy (`taxon_relation.py`, T437; the genome's taxon is the consolidated report's,
`AnnotatorContext.sample_taxon`), `null` when the genome records no taxon or a taxon does not resolve (`same_genus_basis` says which), and a `null` is read as another genus: **E2
needs a verdict of true**. The standalone command on a `--fasta` takes `--organism` or `--tax-id` for the genome.

**6. The reading key.** The floors, the phenotype table, the rows version, the vocabulary version, the sha256 of the references and the genome's taxon with the taxonomy and
rules are the reading key (`reading_parameters`; `Phibase.reread` reads the kept `raw/phibase/<chunk>/diamond_<database>.tsv` again), so a new floor re-reads every cached chunk
and runs DIAMOND on nothing (a test counts the searches).

**7. `funsuite phibase`** (the standalone search; `<sample>/phibase/` or `--output`, `--fasta`, `--host-context`, `--organism`, `--tax-id`, `--cpus`, `--timeout-min`,
`timeouts.phibase`; the Snakemake adapter `PhibaseAdapter` wraps it): `phibase.tsv` (one line per claim), `phibase.json` (the options, the partitions searched and not, the
thresholds, the genome's taxon, the level counts) and DIAMOND's tables (`raw/`).

**Not done here (lane cards).** The calibration of the floors (T688), the PHI-base records with only a GenBank
or EMBL protein id (T700). The gene's `virulence` block and P19 are built (T686, §32.11).

### 32.10 TargetP 2.0 and the secretion class as a gate on strength, never on existence (T681)

**TargetP 2.0** (Almagro Armenteros et al. 2019, *Life Sci. Alliance*, doi:10.26508/lsa.201900429) is read in `localization` (§14.12) as a second opinion beside SignalP 6: it had the
highest signal-peptide recall of any secretion caller on experimentally confirmed fungal effectors (92 %, Jones et al. 2021, doi:10.1038/s41598-021-99363-0) and tells a mitochondrial presequence from a
signal peptide. It is a DTU academic-licence program installed from the user's own copy under T668's rule (§14.12), never shipped or downloaded. The secretion class gains **one value, `targetp_only`**
(SignalP finds no signal peptide, TargetP calls one) and **one reason, `targetp_disagrees_with_signalp`** (whenever the two differ on whether a protein has a signal peptide), and no existing class changes
meaning; with TargetP not run every class, reason and GPI reading is what it was (`tests/test_targetp.py` compares sixteen scenarios with what the code before the card said). The count of disagreements, in each
direction, is `metadata.reconciliation.secretion.targetp`, so the recall penalty is visible for every run. The web's wording of the new class and reason is `utils/annotationRecord.ts`'s (`SECRETION_CLASS_WORDS`, `SECRETION_REASON_WORDS`).

**The gate rule** is data, in the `virulence` section of `annotation_policies.yaml` (`virulence.secretion_gate`, policies 1.35.0), for P19 (T686) to apply: the secretion class **may raise or lower the level of a
virulence evidence row** (T680's `family_level`: an effector-specific family is `E3`, `E2` when the gene's class is `classical`; T682 and T686 add the levels of the other feature types) **and may never decide
whether the row exists**. A known 8-16 % of confirmed effectors fail signal-peptide prediction (FolSix12, BghBEC3, Vdlsc1, BgtAVRk1 among the named cases), so a hard secretome filter discards real effectors
silently. A protein that is not secreted and carries PF11584 still gets its row, at `E3` instead of `E2`, with `level_if_classically_secreted` recording the other; a gene with no secretion class (SignalP did not run) is
not assessed, never "not secreted". `targetp_only` does not raise a level (a signal peptide that one of two tools finds is not the classical class), a choice recorded in the data and open to the PI. **GPI anchoring is
track-dependent** (`virulence.gpi_track_dependence`, §32.7): positive evidence on the animal track (the `gpi_anchored_cell_wall` row), a negative for apoplastic-effector candidacy on the plant track.

### 32.11 The virulence axis, policy P19: the gene's `virulence` block and the BGC's cargo position (T686)

**Built.** Reconciliation turns the evidence rows of the lane into **one readable statement per gene, beside its role and never in its place** (`bgc_annotate/virulence_axis.py`, the data `policies.P19` of
`annotation_policies.yaml`, policies 1.36.0; the contract is data dictionary §8.B3 and §8.E22). The statement is `GeneAnnotation.virulence` (`VirulenceAnnotation`); the BGC's is `BgcAnnotationSummary.starship_cargo`
(`BgcStarshipCargo`). The web draws it (T687, §32.13).

**The invariant (T677 D1 = A).** The block changes no `role`, `protein_class`, `reaction_class`, `ec` or `level` of the gene, no flag, no conflict and no count of a BGC: every feature type the axis reads is in
`never_informs_level`, and `tests/test_virulence_axis.py` compares every gene of the trimmed real Af293 chromosome 6 tree with and without PHI-base rows (and the synthetic genes, under every host context, with the gate closed
and open): the same bytes but for `virulence`, `summary` and the ids of the rows. The one text of a gene's `summary` the axis adds is the conjunction below, only for a gene with both a cargo row and a claim.

**What a row says.** The rows of the lane, as the annotators write them: a `phi_hit` (T679) is a claim by its `polarity` (`positive`: a virulence phenotype; `negative`: a tested negative; `none`: a phenotype that is
no virulence phenotype, E4, no claim); a `virulence_family` (T680) is a positive claim of its class (`effector_specific`, `virulence_associated`, `context_only`); a classifier row (`effector_prediction` T682,
`virulence_prediction` T683) is a positive claim only when its **`polarity` is `positive`** (T682 and T683 write `none` on a non-effector call: **a row with no `polarity` makes no claim**, nothing is inferred); a cargo
row (T685) is a position. A row's level on the axis is its hint held to the policies' `caps` (a PHI-base hit is never raised, E1 is not claimed at first release); a family's is read with the gene's own
`secretion_class` by `virulence_family_table.family_level` and held by the row's own ceilings (`level_without_secretion`, `level_if_classically_secreted`: the MEROPS floor, a weak source row).

| `association` | When |
|---|---|
| `supported` | one positive row at E1-E3 that is **not a classifier** (a PHI-base hit of E2-E3, or an `effector_specific` / `virulence_associated` family) **and T688's release gate open** (below) |
| `candidate` | the only positive rows are classifier rows, or non-classifier rows at E4; **or a `supported` the gate withheld** (`association_withheld` names the missing measurements) |
| `tested_negative` | the only claims are PHI-base tested negatives (evidence AGAINST an association, E3 at most) and no positive row exists |
| `none` | the axis was assessed and nothing is on it; a non-classifier row **below `candidate_floor`** (the E5 of a `context_only` family) makes no association |
| `null` | no annotator of the axis finished in this run; the block, if there is one, records the Starship position alone |

*What was chosen where the card was open.* (1) **E4 and E5 rows.** The card says "candidate when the only positive rows are classifier rows or E4/E5 rows". An E4 non-classifier row is a candidate (T679 noted that E4
PHI-base rows are noisy: 40 E4 claims for one Af293 gene; the number of claims is not counted, so it is one candidate at E4 and the rows are in `evidence_ids`). An **E5 non-classifier row** (a `context_only` family: NUDIX, LysM,
chitin-binding) is **not** a candidate: T680 recorded it at E5 because those domains sit overwhelmingly in non-effector proteins, and E5 is "no informative evidence" (§5), so it would label every NUDIX protein.
`policies.P19.candidate_floor` is the one value (`E4`; `E5` gives the card's literal reading). A classifier row is a candidate at any level (E5 included: FunVFPred's cap). (2) **`conflicts_with_tested_negative`** is true
whenever a tested-negative row exists, as the card says, also when it is the gene's only association. (3) **`effector_candidate`** is `false` (assessed, conditions not met), not `null`, on the plant track; `null` where
the concept has no reference material and when `virulence_families` did not run.

**The release gate is data and a test sees it** (`policies.P19.release_gate`; T688 owns the values). The card's gate: `supported` may not be set, and no classifier may rise above its cap, until measurement 1 (PHI-base
transfer thresholds) and 2 (EffectorP 3.0) exist for the plant track, 1 and 3 (FunVFPred on *A. fumigatus*) for the animal track; measurement 4 (the secretome recall penalty) before the secretion gate lowers any level.
`measurements` is **empty at this release**, so every gene that would be `supported` is a `candidate` that says so, and `supported_requires` (`both` and `unknown` need all three: the evidence may come from either track;
the PI or T688 may relax `unknown`) makes the gate visible to a test (`tests/test_virulence_axis.py` opens it with a policies variant). `metadata.reconciliation.virulence.release_gate` states it per run.

**D3 = B: a classifier starts at its cap and rises, with no further decision, to a measured constant.** `policies.P19.classifier_calibration` holds, per classifier and host track, `null` (none measured) or
`{level, min_score, measured, source}`; reconciliation raises a classifier row to `level` when its score reaches `min_score` **and** the measurements `classifier_requires` names are recorded, never lowers it below its cap
and never makes it `supported` (a calibrated classifier raises `association_level` only). None exists at this release, so none is applied (`classifier_calibration.rows_raised` is 0). T682 and T683 add their annotators and
nothing here: they write rows with `polarity`, `correlated_with` and a `track` qualifier, and P19 handles them by feature type (tested with synthetic rows).

**Correlated sources count once** (`independent_supports`, `correlated_evidence_ids`): two positive rows are one support when one names the other's annotator or a token the other names in `correlated_with` (T682's
`correlated_with: [sscp_features]` on an EffectorP row and on an SSCP-correlated row), or when they hit the same PHI-base protein (`accession`); the relation is transitive. Three families of one protein are three
supports. The count does not move the association: it is what a reader weighs, and what shared training data must not inflate.

**Secretion gates strength, never existence** (T681 item 3; `policies.virulence.secretion_gate`, which P19 **reads** and does not type again: `parse_rule` refuses a gate that disagrees with
`family_level`). The classes the gate raises for (`classical`) lift an `effector_specific` family from E3 to E2 (`level_raised_by_secretion` records the class), add the evidence kind `secretion` to a
`supported` or `candidate` association and decide `effector_candidate`; `targetp_only` raises nothing. A protein that is not secreted keeps its row at the level it has without the class. No level is lowered
(`secretion_gate.rows_lowered` is 0), and none may be until measurement 4.

**The Starship cargo position** (T685's rows, §13 item 10 and §32.8). A gene's block reads its **own** `starship_cargo_position` row (the one whose `locus_tags` holds its locus tag; a row belongs to a protein) and
records `cargo_element_id`, `cargo_element_family`, `cargo_assembly_accession` (the input record analysed, never the species) and the evidence kind `cargo_position`; the row is not in the gene's `evidence_ids`, so the block
cites it in its own `evidence_ids` (the gene rows endpoint serves them). A BGC's `starship_cargo` is its `starship_cargo_bgc` row: `element`, `family`, `containment` (`contained` | `partial` with `overlap_fraction`),
`whole_sequence`, copied; no row, no block (never "not cargo"). A cargo position **is not a reason of any decision** and the only claim it supports is the conjunction, in the shape T685 fixed: for a gene with a cargo row and a
`supported` or `candidate` association, the summary ends with *"Lies within Starship element <id> (<family>) and carries <evidence class> at <level>."* (one clause for each evidence class the association rests on, strongest
first; the class is the vocabulary's id). It never says that the gene is an effector because it is on the element, that it was horizontally transferred, or anything about an origin: a single assembly cannot show it
(`tests/test_virulence_axis.py` scans every sentence the axis writes for the three forbidden phrasings, beside T685's scan of the sources).

**Exports.** The gene table (`fungi_bgc_annotated_genes.tsv`) gains `virulence_association`, `virulence_level`, `virulence_evidence_kinds`, `effector_candidate` and `predicted_virulence_role`; the annotated GFF3 and
GenBank gain `fs_virulence_association`, `fs_virulence_level`, `fs_virulence_evidence_kinds`, `fs_effector_candidate` and `fs_predicted_virulence_role` (the final output's GFF3 and GenBank write the same through
`gene_annotation_export_facts`); the final output's `genes.tsv` has the five columns, for a gene outside every BGC as for any other; the BGC table, the BGC's `gene_cluster` attributes and `bgc_summary.tsv` gain
`starship_element`, `starship_family` and `starship_containment`. An axis that was not assessed writes no association (never `none`). `metadata.reconciliation.virulence` records the host context, what became of each
annotator of the axis with the reasons of the ones that did not run (so the host-context gate is explainable from the report alone), the release gate, and the counts; the server's merge copies it into the dataset.

**Older reports** load unchanged: `virulence` and `starship_cargo` are absent ("not recorded", never inferred); the 93 real Af293 summaries of `web/src/tests/localizationSecretion.records.json` are validated and exported in
`tests/test_virulence_axis.py`. T694 (the resistance block) adds its own block beside these and changes the same contract places after this card.

### 32.12 The `effector_predict` annotator (T682)

`bgc_annotate/effector_predict.py`; default (T677 D4), **host-gated** (T677 D2); required tool `effectorp` (`effectorp.py`: the pinned files and the helper environment); `chunk_size` 1,000, one
CPU a chunk (EffectorP is single-threaded: chunks run side by side); the standalone `funsuite effectorp` (item 7).

**1. The tool, as its own process.** EffectorP 3.0 (Sperschneider & Dodds, *Mol. Plant-Microbe Interact.* 35:146-156, 2022, doi:10.1094/MPMI-08-21-0201-R) is two ensembles of 30
WEKA 3.8.4 classifiers each (naive Bayes and J48), one trained on apoplastic and one on cytoplasmic effectors of plant-pathogenic fungi and oomycetes, on 34 composition,
charge, hydrophobicity, disorder and secondary-structure features. `python EffectorP.py -i <fasta> -o <table>` is run through `reporting.run_process` under the step's time limit
with the helper environment's interpreter and its OpenJDK on `PATH` (upstream starts `java` by name; conda puts it in `lib/jvm/bin`) and `JAVA_HOME`; FunSuite reads upstream's own
tab-delimited table (`effectorp.parse_table`: the header, five columns, the label and the agreement of the label with the printed probabilities are all checked, anything else is an
error) and re-implements nothing. **Upstream pin:** the repository has one tagged release, `v3.0.0-beta` (2021-03-22), and later commits; setup downloads the source archive of the
head of 2026-03-31 (commit `157a99d54c`, 66,917,368 bytes, sha256 pinned), which keeps two fixes the tag lacks (stop codons removed from the sequence; per-protein identifiers so
that duplicate FASTA headers cannot break a run). Of it 97 files (14 MB) are kept in `third_party/effectorp` (`FUNSUITE_EFFECTORP_DIR`), each pinned by size and sha256 in
`resources/effectorp/effectorp_files.tsv`: `EffectorP.py`, `functions.py`, the 90 `.model` files they name, the licences, and `weka-3-8-4/weka.jar` out of the WEKA 3.8.4 zip the
repository ships (55,903,656 bytes, sha256 pinned; its 2,186 members are byte-identical to SourceForge's official `weka-3-8-4.zip`, which differs only in the zip container). The
27 MB of training data of the repository are not kept. The environment `funsuite-effectorp` (`workflow/envs/effectorp.yaml`) is python 3.12 and OpenJDK 17 and nothing else; both
build natively on osx-arm64 and solve for linux-64. Licence: the CSIRO Open Source Software License Agreement (GPLv3) and WEKA's GNU GPL, run only as a separate process
(`docs/third_party_licenses.md`, `NOTICE`).

**2. Host-gated (T677 D2).** The annotator runs under `host_context` `plant` or `both`. Under `animal` or `unknown` it runs nothing, writes no row and its tool run (`EffectorP`)
is `not_requested` with `host_gate_reason`'s sentence: `host context is animal; EffectorP's positive class does not occur in this input` (under `unknown`: `host context
undeclared (...)`). The sentence is recorded in every such run, because the annotator is default (T677 D4): the absence is stated, not silent. The pre-flight still verifies the
tool (the host context is a sample parameter it does not see), so a default run needs the files and the Java environment on every host. The cache key holds whether the gate
stopped the run and the pinned files, **not** the host context itself: a `plant` and a `both` run share one cache and a gated run is another key, so a table is never served to it;
the host context is in the reading key, so `plant` after `both` re-reads the kept tables and runs no model.

**3. A row for every protein, at E4 at most.** One `effector_prediction` row for each protein in scope (the genes of the BGCs and, with Step 0, every gene Step 0 kept), a
non-effector included, `evidence_class` `ml_prediction`, `level_hint` `E4`: the cap of P3 and of T677 D3 = B. A calibrated level above E4 comes from T688's measured constants
and is applied by reconciliation (P19), never by this module; a row starts at its cap. The type is in `never_informs_level`: it changes no role, class, EC or level of the gene
(D1), and no module that gives one reads it. EffectorP is not a secretome predictor (its authors: signal-peptide prediction is essential before it, because the cytoplasmic
ensemble recognises its signal in intracellular, non-secreted proteins too), so the secretion class decides how strong the evidence is, in reconciliation (T681, T686), and never
whether the row exists (`input_not_filtered_to_secretome`). Measured on the 178 BGC proteins of NC_007199.1's chromosome 6 (host context `plant`; secretion was not assessed in that check): 40 effector
calls (32 cytoplasmic, 6 apoplastic, 2 both) and 138 non-effectors, an 18 % cytoplasmic rate on proteins that are mostly biosynthetic enzymes, which is the behaviour its authors warn
of and the reason for the cap.

**4. What a row says.** `feature_id` the classes called (`cytoplasmic_effector`, `apoplastic_effector`, `cytoplasmic_apoplastic_effector`, `apoplastic_cytoplasmic_effector`) or
`non_effector`; `polarity` `positive` for a call and `none` for a non-effector (the qualifier P19 reads); `score` the probability of the first class called. The cytoplasmic,
apoplastic and non-effector probabilities are separate qualifiers and are **never summed**, and are exactly what EffectorP printed: it prints a class's probability only from
its call threshold of 0.5 (`probabilities_printed_from`), so the probability of a class it did not call is `null` ("not printed by EffectorP"), never 0 and never FunSuite's own
arithmetic. `stated_false_positive_rate` is the authors' estimate for the class called (3 % apoplastic, 8 % cytoplasmic, "low estimated false-positive rates of 3 and 8%,
respectively", on fungal and oomycete secretomes, verified in the abstract); at a realistic prevalence of effectors those rates leave a precision below 25 %, and the rate does not
describe a protein that is not secreted. `training_overlap_unmeasured: true` until T688 measures the overlap of the training positives with the reference sets FunSuite evaluates against
(PHI-base 4.19's 151 Pezizomycotina effector proteins of 33 species); `model`, `mode` and `level_rule` complete the row (data dictionary §8.J7).

**5. Correlated with the size / cysteine / charge heuristic.** EffectorP's features are size, composition and charge, so a row carries `correlated_with: [sscp_features]` and
reconciliation (P19, T686) counts an EffectorP call and any size / cysteine / charge observation as one support, never two (`effector_review.md` §11.5 items 4 and 5). No
"small, secreted, cysteine-rich" rule is built here.

**6. Mode and cache.** The default mode (`TOOL_DEFAULTS["effectorp"]["fungal_mode"]` false) is the one the authors' rates and README example describe; EffectorP's `-f` fungal
mode (the cytoplasmic ensemble trained on fungal effectors only) is a constant of the code that the paper states no rate for. Each chunk keeps EffectorP's own table, its console
and its input in `raw/effector_predict/<chunk>/`; a new rows version, stated rate or host context re-reads those tables (`reread`) and runs no model. WEKA is started once for each of the
60 models of a run, a fixed cost of seconds a chunk: 3 proteins take 3.7 s and 1,000 take 10.5 s on a Mac (native Apple silicon, one CPU).

**7. `funsuite effectorp`** (the standalone run; `<sample>/effectorp/` or `--output`, `--fasta`, `--timeout-min`, `timeouts.effectorp`; the Snakemake adapter `EffectorpAdapter` wraps it;
`funsuite bootstrap-effectorp` installs the files): `effectorp.tsv` (one line per protein), `effectorp.json` (the options, the stated rates, the caveats, `host_gate`: not applied by the
command, since a person who runs the tool asked for it) and EffectorP's own files (`raw/`).

**Not done here (lane cards).** The web panel (T687), the calibration and the rise above E4 (T688) and the measurement of the training overlap (T688). The reconciliation of the row into the
gene's `virulence` block and P19 (T686, §32.11) and the secretome gate (T681, §32.10) were built by their own cards, which read this card's row and change nothing of it.


### 32.13 The web panel (T687, board decisions 73 and 80)

**Built.** `web/src/utils/annotationRecord.ts` is the one reader of `GeneAnnotation.virulence`, `BgcAnnotationSummary.starship_cargo` and `metadata.reconciliation.virulence` (`geneVirulence`, `starshipCargoView` through `bgcAnnotation`, `virulenceRun`, `virulenceRowsOf`; `frontendGuidelines.test.mjs` fails a read of `.virulence` or `.starship_cargo` anywhere else). The user's decision 80 (2026-11-05): **decision 73 ("focus on data") stands for this panel**, so the page shows the virulence data and the declared host context as a value, and why a tool that needs a declared host did not run is a tooltip and the About page, never a sentence of the page. A tool that failed keeps the tab's one failure line (`AnnotatorFailures`). A report written before T686 draws nothing of it.

| Where | What | Words |
|---|---|---|
| Gene table (BGC Annotate tab, step page tables of Gene Prediction genes) | a **Virulence** column, drawn only when some gene of the cluster has a claim (`supported`, `candidate`, `tested_negative`, or an effector candidate); a gene with no claim has an empty cell | the card's table: `supported` "Virulence-associated (curated or family evidence)", `candidate` "Virulence candidate (prediction only)", `tested_negative` "Tested, no virulence phenotype", `none` "No virulence evidence", `null` "Not assessed" (the last two are said in the evidence drawer only); the level of the strongest positive row, the evidence kinds, a tested negative as "Evidence against: <phenotype> in <species> (<kingdom> host), PubMed <id>", "Also tested negative (evidence against)" beside a positive claim |
| Effector chip | the separate chip **Effector candidate**, only when `effector_candidate` is true **and** the block's host track is `plant` or `both` | never on the animal track, where the concept has no reference material |
| Starship position of a gene | a chip "Starship element <id> (<family>)" beside a claim, and a line in the drawer for every gene with a cargo row; with the producer's conjunctive sentence (its `summary`) | a position; nothing about how the gene got there |
| Evidence drawer | a **Virulence** term (the association, level, kinds, host track, strongest reference or evidence against, the family role, independent supports, the position and the producer's sentence) and a table of the rows behind it: evidence, tool and database release, level, polarity, reference. A tested negative is a row marked "Evidence against" | the rows are served by the gene rows endpoint (`virulence.evidence_ids`); while they are on their way the ids are listed and the state is drawn once |
| Cluster summary card | **Starship position**: "Lies within Starship element <id> (<family>), wholly within." or "..., partly overlapping, <n> %." | drawn only when the summary carries the row; no row is never "not cargo" |
| BGC Annotate page | the declared **host context** as a value (the launcher's words), and the genes with a claim ("Virulence: 10 candidate genes") | the tooltip of the host context (and the same words for a screen reader) holds, per annotator that was not requested, the reason the report records, verbatim, after "Not requested — ", the closed release gate's own note, and the statement that no validated host-matched effector predictor exists for human or animal-pathogenic fungi |
| About page | the tools of the pack with their integration status and DOIs (PHI-base 4.19 and TargetP 2.0 `wrapped`, the virulence families and the axis `heuristic`, EffectorP 3.0 and FunVFPred `not integrated`: the vocabulary declares both `built: false`) and a card "Virulence: Two Host Tracks" | the same two-track statement; `README.md` carries the same rows |

No sentence of the web says that a gene is an effector because it lies in an element, that it was transferred, or anything about an origin (`tests/test_starship_cargo.py` scans `web/src`; `virulenceRender.test.mjs` and `frontendGuidelines.test.mjs` scan the rendered text and the sources). The wording `candidate` = "(prediction only)" is the card's; a candidate may rest on a curated PHI-base hit at E4 or on a `supported` the release gate withheld, and the kinds and level beside the chip say which.

## 33. The resistance submodule (decision 79: foundation T689, lane cards T690-T696)

**Status: the foundation (T689), the antiSMASH Resfams record (T690, §9.2, §11 item 8), the BUSCO datasets (T691; the eight datasets and the lean install of decision 80, T701, §33.9), the `self_resistance` annotator (T692, §33.7), the curated target panel (T693, §33.8) and the BGC-level block with the contract and the exports (T694, §33.10) are built.** The web (T695) and the calibration (T696) are not (§33.5).

### 33.1 Three claims, kept apart (T689 D1 = A)

| | Claim | Evidence class | Maximum level unaided | May set `resistance_immunity`? |
|---|---|---|---|---|
| **R1** | resembles a known resistance determinant | `bacterial_amr_model_hit` | **E5** | **No** |
| **R2** | duplicated core / essential gene inside a BGC | `self_resistance_candidate` | **E3** | **No**: it flags the cluster, not the gene's role |
| **R3** | is the self-resistance target of this cluster's product | none | not computable | Only from a characterized reference, today's P6 |

The evidence model collapses if the three share one class. A co-located single-copy conserved gene is `bgc_colocation` (E4), recorded and never a candidate.

### 33.2 The decisions (T689, the user, 2026-11-04, decision 79)

- **D1 + D3 = A:** the R1 / R2 / R3 separation and P6 (§6.2): `resistance_immunity` needs a confirmed E1 reference whose own role is resistance; no
  computed duplication, proximity or AMR-model signal sets it. The FunARTS clause is deleted. Option B (a duplication hit at E3 sets the role) was
  rejected: the same observation fits self-resistance, biosynthetic recruitment and ordinary paralogy.
- **D2 = A:** FunARTS is not wrapped; its useful criterion is built natively (T691, T692); T288 is closed as superseded (§9.1).
- **D4 = A:** clinical antifungal resistance stays out of this module, verbally and structurally (T695); card **T697** plans it apart. FungAMR
  (35,792 rows, 95 species, 59.9 % negative confidence scores, Pezizomycotina 6.9 %) and ChroQueTas v1.0.1 are CC BY-NC-ND 4.0, which blocks vendoring in
  an AGPL distribution; MARDy and AFRbase are unverified as maintained, licensed, downloadable assets.
- **D5 = A:** on a Step 0 single-sequence input the second allele is not in the input, so the two-allele test is **undefined, not negative**: R2 records
  `not_assessable: single_sequence_input` and emits no candidate. Card **T698** plans the test against the host assembly when Step 0 found one.

### 33.3 What the foundation changed in the code

P6's text and the vocabulary/policy declarations only. `resistance_immunity` is still given by P1's reference votes (`reconcile.py` reads
`P6.role`), and a reference or syntenic ortholog that names it without a confirmed E1 reference is still refused with the P6 note. The three new
resistance types are in `never_informs_level`, so they cannot raise a level, and they are named by no class of the class map, so they cannot give a
role.

### 33.4 What the vocabulary declares (1.24.0)

| Annotator | Card | Feature type | Scope | Evidence class | Level rule |
|---|---|---|---|---|---|
| `antismash_harvest` (T267) | T690 (built) | `bacterial_amr_model_hit` | gene | imported_tool_output | E5, never informs a level, sets no role; worded "matches bacterial AMR profile `<name>`", never "resistance gene" |
| `self_resistance` (default, built by T692) | T692 | `self_resistance_candidate` | gene | genomic_context | E3, never sets a role |
| `self_resistance` (default, built by T692) | T692 | `bgc_colocation` | gene | genomic_context | E4, recorded, never a candidate |

`resistance_candidate` (T288, FunARTS, `annotator: null`) is **retired** by T689: no annotator ever wrote one, so no report holds a row; the two new
types replace it. The entry stays, retired, so its card is not lost; because it never had an annotator the contract could not validate a row of it (`check_feature_type` needs an emitter that names the annotator), so no report holds one and none needs to still load.

### 33.5 What each card builds

| Card | Builds | State |
|---|---|---|
| T689 | decision, P6, vocabulary 1.24.0 (with T677), §9.1 and this section | **built** |
| T690 | antiSMASH's Resfams `resistance` call recorded as `bacterial_amr_model_hit` at E5 | **built** |
| T691 | BUSCO odb12.2 class-level lineage datasets pinned at setup | **built** (`busco_lineages.py`, `funsuite setup --tools busco_lineages`) |
| T701 | decision 80: eight BUSCO datasets, a lean install, the kingdom fallback and no BUSCO check for a Step 0 run | **built** (§33.9) |
| T692 | the `self_resistance` annotator, the two-allele test | **built** (§33.7) |
| T693 | the curated fungal self-resistance target panel (the interpretation layer) | **built** (§33.8) |
| T694 | P6 in reconciliation, the BGC resistance-candidate block, the gene's `self_resistance` block, the contract, the exports; antiSMASH's Resfams generic rows capped at E5 (decision 80) | **built** (§33.10) |
| T695 | web: self-resistance and clinical resistance told apart | not built |
| T696 | resistance calibration and the release gate | not built |
| T697, T698 | clinical antifungal-resistance markers apart; the two-allele test against a Step 0 Starship's host assembly | planned, later |

### 33.6 Decided exclusions

No HGT / phylogenetic-incongruence criterion (FunARTS does not implement it; in Pezizomycotina, and especially in Starship-bearing genomes, incongruence
indicates mobility rather than resistance; it would add RAxML, MAFFT, trimAl, ASTRAL and RANGER-DTL for a signal with no fungal validation), and no
domain-of-unknown-function mode (FunARTS's 369 MB of models producing candidates with no resistance evidence of any kind): T692 records both as decided.

### 33.7 The `self_resistance` annotator: the two-allele duplicated-core-gene test (T692)

`bgc_annotate/self_resistance.py`; default, no switch (`--annotators` / `tools.bgc_annotate` can leave it out); tools verified by the pre-flight **of a genome input**: `busco_lineages` (pyhmmer
at HMMER 3.4's version, the manifest and the datasets of T691 and T701) and `taxdump` (the NCBI taxonomy that chooses the dataset); a Step 0 input verifies neither (§33.9). **No helper environment, adapter or Snakemake rule of its
own** (T691 chose pyhmmer in the root environment, where the `bgc_annotate` rule runs): the card's `workflow/envs/self_resistance.yaml` and `workflow/scripts/adapters/self_resistance.py`
are not made, and a test says so.

**What it claims.** R2 of T689: a gene of a consolidated BGC that matches a conserved single-copy BUSCO marker of the sample's lineage at or above that marker's own score cutoff,
**plus at least one further copy of the same marker outside every BGC of the same assembly** (the two-allele formulation of Jenkinson 2023, restated by FRIGG, §9.1). It is **not a
reimplementation of a wrapped tool's algorithm**: it is HMMER plus copy counting plus an interval test, so every row carries `method` `funsuite-heuristic:two-allele-core-duplication`.
A row **flags the cluster**: it sets no role, level, class or flag of the gene (both types are in `never_informs_level`, a test compares the genes' roles, levels, integrity, flags,
conflicts and summaries of a run with and without the rows), and the words of any view that shows one say "conserved single-copy marker", never "essential" (`busco_lineages.py`:
a BUSCO marker is a proxy for essentiality; experimental essentiality is the curated panel of T693, §33.8, which interprets a candidate and never strengthens it).

| Row | When | Level |
| :--- | :--- | :--- |
| `self_resistance_candidate` | the gene is in a BGC, matches a marker at or above its score cutoff, and the assembly holds at least `min_outside_copies` (1) further counted copy of the marker outside every BGC | E3 |
| `bgc_colocation` | the gene is in a BGC and matches a marker at or above its cutoff, and no counted copy lies outside every BGC (the genome count is in the row: 1 for a single-copy gene, more when every copy lies inside BGCs) | E4 |

**How BUSCO's own cutoffs are applied (read from the source, BUSCO 6.1.0, `src/busco/busco_tools/hmmer.py`, GitLab `ezlab/busco` at commit `2494e27634eb96a57178cedd60fbafd9f274b36a`, 2026-06-05;
the file at tag `6.1.0` and the head of the repository are the same bytes, sha256 `aaa518ae...`).** BUSCO (MIT) runs `hmmsearch --domtblout <out> --cpu 1 <marker>.hmm <proteins>` once per marker with
HMMER's own defaults (no `-E`, no `--cut_*`: E 10, domE 10, incE 0.01, incdomE 0.01) and reads, for each target, the full-sequence bit score (column 8), the protein length (`tlen`) and the
profile length (`qlen`). Then: (1) `parse_hmmer_output`: a target scoring **below** the marker's `scores_cutoff` is discarded, so a hit counts at or above it; (2) `_sort_matches`, for a dataset with a
`lengths_cutoff` file (odb12.2: a median and a *scaled MAD*, not a mean and a standard deviation), with `size = tlen`: `margin = min(25, 2 * smad)`, `lower = min(0.9 * median, median - margin, 0.8 * qlen)`,
`upper = 1.5 * median`; `lower <= size <= upper` is a *complete* match, `size > upper` a *very large* one, anything shorter a *fragmented* one; (3) `_remove_duplicates`: a gene that matches several markers is kept
for one, the marker of the best class (complete, very large, fragmented) and, within a class, the highest score; (4) `consolidate_busco_lists`: complete and very large matches are the copies BUSCO counts, a
fragmented match is listed apart and is no duplicate; (5) `_remove_low_scoring_matches`: a match scoring under 85 % of the best match of its marker is dropped. **The annotator applies (1) to (4) exactly
(`pyhmmer.hmmsearch` with HMMER's defaults over `DigitalSequenceBlock`s, the same full-sequence score, the same `tlen` / `qlen`, `count_fragmented_matches` False) and not (5)**, because (5) keeps a distant
paralog from being called a duplicate and a diverged second allele is what this test looks for: each copy's `score_fraction_of_top` is recorded so that T696 can measure what (5) would change. The
fragmented-match rule means a gene model split in two, outside a BGC, is not a second allele; the number of fragmented matches of the marker is recorded (`fragmented_matches`).

**The whole proteome.** BGC Annotate's scope is the genes of the BGCs (plus, with Step 0, every gene Step 0 kept), but the out-of-cluster allele is the point, so the annotator reads **every protein of the
assembly** from `consolidated/fungi_bgc_consolidated.gbk`, which BGC Mining writes beside its report as the complete assembly the consolidation read (the input's records and gene models cut to their
identity, `/translation` kept; `ConsolidatedSampleReport` has no copy of the input path to read back, and a layout-1 tree has no `input_record.json`). The reading follows the scope's rules (`runner._read_translations`):
a `/translation` as written, one derived from the sequence when the CDS has none, none for a pseudogene or for a translation with an internal stop; **the first CDS of a locus tag is the protein** (a BGC gene is
the CDS at its recorded coordinates), so alternative isoforms of one gene are never copies of each other. The proteome's size, its left-out proteins by reason and its source are in the tool run
(`command`, `inputs`) and in `metadata.annotator_summaries.self_resistance.proteome`. The search is one pass of `hmmsearch` of every profile of the dataset (1,019 for `fungi_odb12.2`, 1,811 to 2,557 for the phyla, 3,186 for Agaricales, 3,424 to 4,064 for the class sets)
over the proteome. **Measured** (pyhmmer 0.12.3, 3 CPUs, an Apple-silicon laptop, the Eurotiomycetes dataset of 3,424 profiles, 2026-11-04): chromosome 6 of Af293 (1,248 proteins, 9 BGCs) 16.2 s of search and
17.1 s in all, peak 1.7 GB; the whole Af293 genome (9,823 proteins in 8 sequences, 53 BGCs) 155.7 s of search, 158.4 s in all, peak 3.4 GB (reading the proteome 0.6 s; the profiles are 813 MB of text, 3.9 s to read);
a second run is served from the cache in 1.9 s, and a changed constant re-reads the kept hits in 1.9 s with no search (`proteome.tsv` 1.2 MB and `hmmsearch_hits.tsv` 0.3 MB are the kept files).

**The sample's lineage.** The sample's taxon is the consolidated report's (`tax_id`, else `organism` and `strain`), resolved by the pinned NCBI taxonomy (`taxon_relation.TaxonResolver.sample`, the resolver
`reference_homology` uses); `busco_lineages.select_lineage_for_taxid` walks its lineage from the taxon upwards and the first ancestor with an installed dataset decides (§33.9: a Pezizomycotina class, the order Agaricales, the phylum Basidiomycota or Ascomycota).
A fallback to the kingdom set `fungi_odb12.2` (`fallback_kingdom_set`, `fallback_outside_fungi`, `fallback_lineage_not_resolved`) is **never an error** and is **recorded**: in
`metadata.annotator_summaries.self_resistance.lineage` (`status`, `reason`, `fallback`, `rank`, `in_fungi`, `sample_taxon`) and in every row (`lineage_status`, `lineage_fallback`).

**A sample with no consolidated BGC** has no gene to test: nothing is read (not the dataset, the taxonomy or the GenBank, which such a sample may lack), the tool run is `done` with no row and the summary says `nothing_to_assess`.

**A Step 0 single-sequence input is not assessable (T689 D5 = A).** When `metadata.input_from_step` of the consolidated report is `gene_prediction` the second allele is not in the input: nothing is searched
(no dataset, taxonomy or proteome is read, and **the pre-flight does not verify the datasets or the taxonomy for such a run either**, §33.9), no row is written, the tool run is `not_requested` with the reason `not_assessable: single_sequence_input: the input is a single Gene Prediction (Step 0) sequence, so the
second allele of a conserved gene is not in it: the two-allele test is undefined for it, not negative ...`, and the annotator summary says `status: not_assessable`. **Undefined is not negative**: no view may word it as
"no self-resistance candidate". Card T698 plans the test against the host assembly.

**Decided exclusions (T692 items 7 and 8, T689 evidence 5).** No horizontal-gene-transfer or phylogenetic-incongruence criterion (FunARTS does not implement one; in Pezizomycotina, and especially in Starship-bearing
genomes, incongruence indicates mobility rather than resistance; it would add RAxML, MAFFT, trimAl, ASTRAL and RANGER-DTL to the dependency surface for a signal with no fungal validation) and no
domain-of-unknown-function mode (FunARTS's 369 MB of models that produce candidates with no resistance evidence of any kind). Copy-number thresholds alone are never used: duplication is background in fungi
(ARTS-DB 2.0: 85.3 duplicated core genes per fungal genome; lineage-specific expansions of CYP51, SDH, HMG-CoA reductase and the transporter families cross any threshold), so the rule is the two-allele condition
plus the recorded family.

**What a row records** (`data_dictionary.md` §8.J5): the marker (`busco_marker`, and `orthodb_group_description`, the description of its OrthoDB group, which names the group and does not describe each member: measured on Af293, marker `320901at147545` is called "Large ribosomal subunit protein uL2" and its profile matches the gamma-glutamylcyclotransferase GliK with an E-value of 7e-46, so a row's `feature_label` says `BUSCO marker <id> (OrthoDB group: <description>)`), the dataset, release, dated version and archive md5, the lineage status, the marker's score cutoff, the length
rule and the gene's length class, the genome-wide copy count and the numbers inside and outside BGCs, **every counted copy** (locus tag, protein id, scaffold, coordinates, strand, protein length, bit score, E-value,
`score_fraction_of_top`, length class, whether its sequence is identical to the row's gene, and for a copy outside every BGC its distance to the row's BGC when on the same scaffold: the tandem-duplicate and
boundary-overrun cases) and, for each BGC that lists the gene, the **distance in bp from the gene to the nearer boundary of the BGC's consensus span**, which boundary, how many of the BGC's genes lie between the gene and
it and whether the gene is in the BGC's core extent. ARTS identified undefined cluster boundaries as a principal false-positive source: the boundary distance is on every row so that T696 measurement 4 is computable
from the output alone. `q_start` / `q_end` are the span of the reported domains on the protein, `score` the full-sequence bit score (`score_kind` `bitscore`), `evalue` HMMER's.

**Cache.** One chunk (the rows are a function of the whole proteome): its raw files `proteome.tsv`, `hmmsearch_hits.tsv` (every hit at or above BUSCO's cutoff) and `search.json` are kept in
`raw/self_resistance/<chunk>/`. The cache key is the dataset (name, release, dated version, archive md5, content digest, the sha256 of its `scores_cutoff`), pyhmmer's version, HMMER's options, the cutoff rule and the sha256
of the consolidated GenBank; the **reading key** (T333) is the rule's constants, the sha256 of `lengths_cutoff`, the lineage choice and the BGCs (ids, spans, genes and coordinates, core extents) and the scope, so a new
constant or a re-consolidated BGC set re-reads the kept hits and runs no search (`SelfResistance.reread`). A scope that gains a gene is searched again (the cache is per protein).

**What it found on Af293 (a first look, not a calibration: T696 measures).** On the whole genome (the older consolidated tree of 2026-10-22, 53 BGCs): 3,498 hits of 3,489 proteins at or above BUSCO's cutoffs, **17 candidate genes
(15 markers) in 14 of the 53 BGCs and 128 co-location genes**; no fragmented match, no protein left out. The candidates are what the review predicted, a hypothesis generator with the background of paralogy: the ABC transporter marker
(10 copies, three of them in BGCs, seven outside), a beta-glucosidase, an exo-beta-1,3-glucanase, a Zn(2)-C6 transcription factor, kinase, acyl-CoA synthetase and ankyrin-repeat family members, and a beta-tubulin (AFUA_7G00250 of
BGC_047, three further copies) and AFUA_6G09700 of BGC_044 (the gliotoxin region of that older report: this is `gliK`, a gamma-glutamyl cyclotransferase, matching the BUSCO marker OrthoDB calls "Large ribosomal subunit protein uL2" at 142.7 bits against a cutoff of 130.4, with a 382-bit copy on chromosome 1: a family-level homology that the description does not show, and 44.7 kb from the BGC's edge); 22 of the 145 rows are within 1 kb of the BGC's boundary and 14 touch it
(distance 0), the case ARTS found a principal source of spurious hits. On chromosome 6 alone (the smallest input that shows both the candidate and the co-location) there are 3 candidates in 2 BGCs and 27 co-location genes, each
candidate's second allele on the same chromosome (65 kb to 1.3 Mb from the BGC). The tree's report predates the core extent, so `in_core_extent` is `null` in these rows ("not recorded", never False).

**Constants** (`TOOL_DEFAULTS["self_resistance"]`, a `FIXED_SECTIONS` entry: no flag, no config key; provisional until T696): `rule_version` `"1"`, `min_outside_copies` 1, `count_fragmented_matches` False. The score
cutoff and the length rule are BUSCO's own, from the dataset.

**Tests** (`tests/test_annotation_self_resistance.py`, 41 tests since T701 added the Step 0 pre-flight class and the kingdom fallback, about 2 s, with `tests/self_resistance_testkit.py`: a twenty-marker synthetic dataset whose profiles are real HMMER3 profiles pyhmmer builds, 90-residue
proteins, a fake taxonomy): BUSCO's length rule and assignment, the decision, the boundary context, the proteome rules, the search at and below the cutoff, the card's acceptance (one marker twice gives one E3 row with both
copies, the counts and the boundary distance and the gene's role is unchanged; the second copy removed gives an E4 co-location; a Step 0 input gives neither and the tool run says `not_assessable: single_sequence_input`),
the lineage choice and its fallbacks (a phylum match, the kingdom set for a fungus outside the installed clades, an unresolved taxon), the cache and the re-read, and (T701) a Step 0 run that verifies and opens no BUSCO dataset on the CLI, the web job and the Snakemake gate.

### 33.8 The curated target panel: interpretation, not detection (T693)

`resources/resistance/self_resistance_targets.yaml` (`curation_status: proposed`, version `1.0.0`), read by `bgc_annotate/self_resistance_panel.py` (pure: the table, its checks, the matching, the qualifiers and the sentence) and applied by `self_resistance` (§33.7). It exists because **no released model set covers the fungal self-resistance target families** (resistance review §9.4: the one component of FunARTS that could not be sourced) and because a candidate such as "duplicated BUSCO `315514at147545` inside BGC_047" is not readable by a mycologist. **Its purpose is interpretation**: BUSCO already detects most of these proteins. Four rules bind it (T689 D1 = A):

1. **It never creates a candidate.** A panel match on a gene that is not a `self_resistance_candidate` (a conserved single-copy gene with no second allele, or a protein that is no BUSCO marker at all) produces nothing, not even a qualifier on a `bgc_colocation` row: it is an ordinary gene of that family. A test builds exactly that; on Af293 the fumagillin cluster's MetAP-2 (`AFUA_8G00410`) belongs to a panel family and gets no row, because the class-level BUSCO dataset has no marker for it (the same miss the review records for FunARTS).
2. **It never changes a level.** The row stays E3, `self_resistance_candidate` stays in `never_informs_level`, and a test compares every gene's role, level, class, integrity, flags, conflicts and summary with and without the panel's qualifiers.
3. **It never says what THIS cluster's product does.** R3 (the target of this cluster's product) is not computable (T689 D1). A match says *a copy of family X lies in clusters whose products are documented inhibitors of X, in these species, on this evidence* and carries the constant sentence `PANEL_CLAIM`; `documented_words()` is the one wording a view may quote and a test refuses "mode of action", "target of this cluster" and "resistance gene of this cluster" in it.
4. **It runs no scan.** The assignment of a protein to a family reads rows the step run already holds.

**The entry** (one per target family; `docs/data_dictionary.md` §8.J5a names every field): `id`, `family` (the words of `target_family`), `enzyme`, `ec`, `interpro` (InterPro **family** entries, at least one) and `pfam` (a Pfam accession only where it is a family-type entry integrated in one of the listed InterPro entries), `cases`, `caveats`, `target_note`, and, for CYP51, `housekeeping`. A **case** is one documented configuration: `compound`, `species`, `gene`, `evidence_type` and `references`. A **reference** has a DOI **and** a PubMed id, the first author, year, title, journal, what it supports in its own terms and its `check` (below). **No entry without a reference, and none without a case.** The evidence type is recorded per case, never as a count:

| `evidence_type` | Meaning |
| :--- | :--- |
| `experimental_self_resistance` | the cluster's copy was shown to confer resistance or to be insensitive to the compound (a deletion, a heterologous or transgenic expression, a transformed host) |
| `inferred_from_cluster_content` | the reference reports the copy in the cluster and the compound's target and argues resistance from sequence, position or expression; the copy was not tested |
| `target_only` | the compound's target is documented and no cluster-encoded copy is (no case of version 1.0.0 has it; HDAC / depudecin is the example the panel declines, below) |

**The CYP51 cases are referenced, not copied.** The restricticin and lanomycin CYP51 copies are the `bgc_self_resistance` entries of `resources/p450/housekeeping.yaml` (T278), and T278's P450 annotator is unchanged (a test shows `p450.py` and the housekeeping table do not know the panel). A case names a `housekeeping_accession` and **no organism and no gene**: the loader reads them from that table, and refuses an accession the table does not hold with the role `bgc_self_resistance`, a case whose references do not include every PubMed id the table cites for the entry, and a case that names an organism of its own.

**The curation rule and its build-time check.** `build_self_resistance_targets.py` (a maintainer script, the pattern of `resources/p450/build_housekeeping.py` and `resources/virulence/check_virulence_families.py`) **refuses an entry whose cited reference does not support it**: every DOI must resolve in Crossref to the title and year the panel records; every PubMed id must resolve to a record of the same title and DOI (the year within one); every term of the reference's `check.must_mention` must be in its text, the PubMed title and abstract (`abstract`) or the PubMed Central article behind the id (`full_text`), so a case does not stay on the strength of a title; every InterPro accession must exist (its name and type are recorded) and every Pfam accession must be integrated in one of the family's InterPro entries; every EC number must be an active ENZYME entry; and every housekeeping case is read in UniProt again (the FUNCTION comment must say a self-resistant CYP51 that is part of the cluster of the case's compound, and a case typed `experimental_self_resistance` needs `ECO:0000269` on it, as `build_housekeeping.py` requires). With `--write` it records the outcome in `self_resistance_targets.verification.json` beside the panel (per reference the Crossref and PubMed title and year, the PubMed Central id, the text searched and each term found; the InterPro names and types; the EC accepted names; the UniProt evidence codes; the panel's sha256). The unit tests read that record, never the network: **an edit of the panel fails them until the script is run again**, and they run the script's logic against stubbed service answers (a missing term, a DOI that does not resolve, a PubMed id of another paper, a full text that cannot be read). Run from the repository root:

```bash
python src/funsuite_bgc_np/resources/resistance/build_self_resistance_targets.py --mailto you@example.org \
    --enzyme-dir third_party/enzyme --cache <scratch>/t693_cache --write
```

**How a protein is assigned to a family (decided here).** From the `domain` rows of `interproscan_ingest` of the **same step run** (`Annotator.reads_rows = ("interproscan_ingest",)`, optional: the runner hands the rows over when that annotator finished; `self_resistance` does not require it, so a list without InterProScan still runs): a row whose `qualifiers.interpro` is a listed InterPro entry, or a Pfam row whose accession is listed. The panel lists InterPro **family** entries (the integrated TIGRFAM / NCBIfam / PANTHER / PIRSF signatures behind them are family-level), so a match says "the protein belongs to InterPro family X", not "it carries a domain of X": a P450 domain alone (`PF00067`, `IPR001128`) is **not** CYP51, the panel names `IPR050529` (Lanosterol 14-alpha demethylase-like); the two FKS1 entries are the exception, glucan-synthase domains that only this family carries (a test pins the exception). Matching by Pfam alone was rejected: a Pfam domain is shared with unrelated families (PF00227 with the proteasome alpha subunits, PF00478 with GMP reductase) and a domain-only match would put a wrong family on a row a mycologist reads. A new scan was rejected too (the card). The status on a candidate row is told apart three ways: `matched`, `no_match` (InterProScan ran and the protein is in no listed family) and `not_read` (`interproscan_ingest` did not finish in the step run: **not a finding of no match**, with the reason).

**What a candidate row gains** (qualifiers only; `docs/data_dictionary.md` §8.J5): `target_panel_status`, `target_panel_version`, `target_panel_sha256`, `target_panel_rule_version`; when matched `target_family` (the first family in the panel's order; `target_family_matches` counts them), `target_family_id`, `target_enzyme`, `target_ec`, `documented_compounds`, `documented_species`, `evidence_type` (the strongest among its cases) and `evidence_types`, `documented_cases` (each with compound, species, gene, evidence type and references), `references` (DOI, PubMed id, first author, year), `match_basis` (the accession that matched and the signatures that carried it), `documented_words`, `target_panel_claim`, `target_note` and `caveats` where the entry has them, and `target_matches` (the same, one record per matched family). A `bgc_colocation` row gets none. The annotator's summary (`metadata.annotator_summaries.self_resistance.target_panel`) has the panel's version, sha256 and curation status, `status` (`applied` or `not_read`), the number of candidates, the number that gained a family and the count by family.

**The panel, version 1.0.0** (12 families, 14 cases; the review's "fifteen to twenty" is its own generous count and the panel does not assert one: every case below was read in its reference's text, the others are in `not_in_panel` with the reason):

| Family (`target_family`) | InterPro family entry | Compound (species) | Evidence |
| :--- | :--- | :--- | :--- |
| IMPDH | IPR005990 | mycophenolic acid (*Penicillium brevicompactum*, mpaF) | experimental (Hansen 2011, Regueira 2011); caveat: the pyranonigrin A cluster's IMPDH copy is not self-resistance (Tang 2018) |
| DHAD | IPR004404 | aspterric acid (*Aspergillus terreus*, astD) | experimental (Yan 2018) |
| FKS1 (beta-1,3-glucan synthase) | IPR026899, IPR003440 (PF14288, PF02364) | echinocandin / sporiofungin (*Pezicula radicicola*, prfks1a) | experimental (Yue 2018) |
| proteasome beta subunit | IPR023333 | fellutamide B (*Aspergillus nidulans*, inpE) | experimental (Yeh 2016); the family covers the beta subunits as a group |
| CYP51/ERG11 | IPR050529 | restricticin (*Aspergillus nomiae*; *A. sclerotiorum*), lanomycin (*Pyrenophora dematioidea*) | experimental for the first and the last (Liu 2021, UniProt `ECO:0000269`), inferred for *A. sclerotiorum* (Lu 2024; resistance by similarity) |
| RPL10 (ribosomal protein uL16) | IPR001197 | ligustrone A (*Penicillium paradoxum*, ligH) | inferred (Yee 2025: a predicted resistance gene; target engagement shown, the copy not tested) |
| ALS (acetolactate synthase) | IPR012846 | pterrespiramide A (*Aspergillus pseudoterreus*, ptsB) | experimental (Chan 2025: a yeast transformant expressing ptsB resists it) |
| MetAP2 | IPR002468 | fumagillin (*Aspergillus fumigatus*, AFUA_8G00410) | inferred (Lin 2013) |
| F1-ATPase beta subunit | IPR005722 | citreoviridin (*Aspergillus terreus*, ATEG_09616) | inferred (Lin 2016) |
| HMG-CoA reductase | IPR004554 | lovastatin (*Aspergillus terreus*, lvrA) | inferred (Jenkinson 2023, who cite an earlier paper for the resistance) |
| lysyl-tRNA synthetase | IPR002313 | cladosporin (*Cladosporium cladosporioides*) | inferred (Cochrane 2015) |
| cyclophilin | IPR024936 | cyclosporin A (*Tolypocladium inflatum*) | inferred (Bushley 2013; the cyclosporin-binding protein, not an essential enzyme the compound inhibits) |

**Not in the panel, and why** (`not_in_panel` in the file, with the reason for each): **beta-tubulin** (no documented fungal BGC encodes a resistant copy; the fungal case is a substitution at position 100 of the single beta-tubulin gene of *Rhizopus microsporus* against rhizoxin, with no duplication and no cluster, Schmitt 2008, so a duplicated beta-tubulin in a BGC, `AFUA_7G00250` on Af293, gets no target family), acetyl-CoA carboxylase (the documented copy is bacterial) and prolyl-tRNA synthetase (no fungal pair); **succinate dehydrogenase** (harzianopyridone and atpenin B are named in the review, but neither the PubMed abstract nor the accessible text of Bat-Erdene 2020 states a cluster-encoded subunit and Kong 2026 has no abstract: no reference text supports the case); **histone deacetylase** (depudecin: the six genes of the cluster the paper lists hold no HDAC, so the target is documented and a cluster copy is not, the `target_only` type); **squalene synthase** (squalestatin S1: the abstract does not mention a target copy); the ALS homologues of the harzianic acid and chlorflavonin clusters (named in Chan 2025, the primary papers not read); and the mechanisms that leave no duplicated target (detoxification by GliT, TRI101; export by CFP, SirA), which a TARGET panel does not describe.

**Cache and cost.** The panel changes the rows, not the search. The cache key (the BUSCO dataset, pyhmmer, the proteome) is **unchanged**; the **reading key** (T333) gains the panel's version and sha256, whether the InterProScan rows were read and a digest of the matched rows (the family and the evidence ids of the rows that assign a protein to a family, over the whole scope), so a new panel, a new InterProScan run that moves a match, or a run without InterProScan **re-reads the kept hits and runs no search** (`SelfResistance.reread`). A tree annotated before T693 is re-read once (its reading key gained the panel part): measured on the Af293 tree of T692, 2.0 s for 1,065 proteins and 145 rows, no search, no tool. An unrelated InterProScan change (a row that assigns no family) leaves the key alone and the chunk is reused.

**What T694 should lift into the BGC block (item 5 of the card, handed over).** The `predicted_target` of the BGC-level `resistance_candidates` block is T694's contract change (`consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`); T693 records everything it needs on the candidate rows and adds no field to the contract. T694 should: (a) lift, for each candidate gene with `target_panel_status` `matched`, `target_matches[*]` (`target_family`, `target_family_id`, `documented_compounds`, `documented_species`, `evidence_type` / `evidence_types`, `references`) and `documented_words`, **verbatim**; (b) leave `predicted_target` `null` for `no_match` and `not_read` and say which (the three are different statements, "not recorded" when an older report has no `target_panel_status`); (c) word the block as `PANEL_CLAIM` does, **a configuration documented elsewhere, never a mode of action of this cluster, never "the target"**; (d) carry the evidence type next to every family, because 7 of the 14 cases are only inferred; (e) not infer a family from the BUSCO marker or its OrthoDB description (the description names the group and does not describe each member, §33.7); (f) keep the candidate at E3 and set no role. The card's singular `documented_compound` / `documented_species` are lists on the row (`documented_compounds`, `documented_species`) because a family has several cases (CYP51: three).

**Live check** (2026-11-05, T692's Af293 tree of 53 BGCs, the real annotator re-reading its kept hits, 3 CPUs; the InterProScan rows are a **stand-in**: InterPro's own precomputed matches for the UniProt entries of the 145 genes T692 wrote a row for, 115 of 145 with a sequence identical to the tree's translation and none of the 17 candidates among the 29 that differ, not a run of InterProScan 6.0.3.0): 2.0 s, no search, `chunks_reread` 1; **0 of the 17 candidates gain a target family** (each says `no_match`), among them the beta-tubulin `AFUA_7G00250`, which the panel does not list by design. The panel finds nothing to interpret on Af293 and the card's positive case (a two-allele candidate in a panel family gains its family at the same level) is shown by the unit tests on the synthetic genome.

**Tests** (`tests/test_annotation_self_resistance_targets.py`, offline, 30 tests, about 2 s with the synthetic BUSCO dataset of `tests/self_resistance_testkit.py`): the panel's shape (a DOI, a PubMed id and an evidence type on every case; refusals of each broken edit), the CYP51 cases as references of the housekeeping table (and the refusals of a role, an accession or a PubMed id that does not hold), the agreement with the pack's bibliography, the check record (its sha256 is the panel's, every term found, every InterPro accession, EC number and housekeeping entry), the script's logic against stubbed answers, the matching, the wording, the card's acceptance (a two-allele candidate whose protein matches CYP51 gains `target_family: CYP51/ERG11` with the restricticin and lanomycin references and the same E3 row; a panel match without a second allele produces nothing; no gene's role, level, class, flags, conflicts or summary changes), `no_match` against `not_read`, and the cache.

### 33.9 The BUSCO datasets: eight, lean, and none for a Step 0 run (T701, decision 80)

The user's decision 80 of 2026-11-05 ("follow recommendation + basidiomycota + ascomycota + agaricales") changed T691's asset and T692's pre-flight in three ways.

**Eight datasets** (`resources/busco/lineages.yaml`, BUSCO odb12.2, the dated version 2026-05-13 of each; the marker count is `dataset.cfg`'s `number_of_BUSCOs`, equal to the number of profiles; archives measured by HEAD request on 2026-11-05 and checked by download):

| Dataset | Rank | NCBI taxid | Markers | Archive | Unpacked (every member) | Kept on disk |
|---|---|---|---|---|---|---|
| `fungi_odb12.2` | kingdom (**the fallback**) | 4751 | 1,019 | 995 MB | 1,215 MB | 202 MB |
| `ascomycota_odb12.2` | phylum | 4890 | 2,557 | 1,669 MB | 2,300 MB | 584 MB |
| `basidiomycota_odb12.2` | phylum | 5204 | 1,811 | 464 MB | 869 MB | 371 MB |
| `eurotiomycetes_odb12.2` | class | 147545 | 3,424 | 648 MB | 1,578 MB | 846 MB |
| `sordariomycetes_odb12.2` | class | 147550 | 3,876 | 946 MB | 1,932 MB | 894 MB |
| `dothideomycetes_odb12.2` | class | 147541 | 4,064 | 570 MB | 1,574 MB | 918 MB |
| `leotiomycetes_odb12.2` | class | 147548 | 3,933 | 403 MB | 1,463 MB | 955 MB |
| `agaricales_odb12.2` | order | 5338 | 3,186 | 362 MB | 1,135 MB | 705 MB |
| **total** | | | | **6.06 GB** | **12.07 GB** | **5.47 GB** |

(All 44 fungal odb12.2 datasets of the server are 17.9 GB of archives; these eight were chosen, the others are not installed.) The ascomycota set is no longer the fallback: it is the dataset of a sample in
Ascomycota with no class set of its own (Saccharomycetes, Pezizomycetes ...), a match of the sample's own lineage.

**The selection** (`busco_lineages.select_lineage`): the sample's NCBI lineage is walked from the taxon upwards and the first ancestor with an installed dataset decides, so the most specific wins:
a Pezizomycotina class set, else `agaricales_odb12.2` (an order, finer than its phylum), `basidiomycota_odb12.2` or `ascomycota_odb12.2`. `LineageChoice.status` is `lineage_match` for any of these (`rank` says which) and
otherwise one of three fallbacks, all to `fungi_odb12.2` with the reason recorded and never an error: `fallback_kingdom_set` (a fungus with no finer installed set on its lineage: Mucoromycota, Chytridiomycota ...),
`fallback_outside_fungi` (the lineage resolved and is not under Fungi, NCBI taxid 4751; `in_fungi` false) and `fallback_lineage_not_resolved` (no taxid, deleted or unknown). **No status or fallback reason names a phylum**,
so none can say "ascomycota" of a sample that is not in Ascomycota (T691's `fallback_class_has_no_set`, `fallback_outside_ascomycota` and `class_level` are gone; so is `in_ascomycota`).
Checked against the pinned taxdump of 2026-10-01 (`third_party/taxdump`, read-only): *A. fumigatus* Af293 (330879) Eurotiomycetes; *Fusarium graminearum* Sordariomycetes; *Botrytis cinerea* Leotiomycetes; *Zymoseptoria tritici*
Dothideomycetes; *Agaricus bisporus* and *Coprinopsis cinerea* Agaricales; *Puccinia graminis*, *Ustilago maydis* and *Cryptococcus neoformans* Basidiomycota; *Saccharomyces cerevisiae* and *Candida albicans*
Ascomycota (`lineage_match`, phylum); *Rhizopus delemar* and *Batrachochytrium dendrobatidis* `fungi_odb12.2` (`fallback_kingdom_set`); *Escherichia coli* `fungi_odb12.2` (`fallback_outside_fungi`).

**A lean install.** The data server serves no part of an archive, so each archive is still downloaded whole and checked whole (size, the server's md5 and the pinned sha256) before a member is read. Only the members the
package reads are then extracted, each as the archive holds it (`busco_lineages.is_kept`): `hmms/*.hmm`, `scores_cutoff`, `lengths_cutoff`, `dataset.cfg` and `links_to_ODB12.2.txt`. Left out: `prfl/` (the BUSCO
software's own profile format), `refseq_db.faa.gz`, `ancestral`, `ancestral_variants` and `info/`; nothing in this package opens them (a test keeps the list equal to what `self_resistance`'s tests build and read).
**Disk, measured:** the eight kept 5.47 GB against 12.07 GB unpacked whole (the five datasets of T691: 4.20 GB against 8.85 GB). The pins describe the kept files (`files`, `bytes`, `listing_sha256` and `content_sha256`) and
the whole archive (`archive_files`, `archive_bytes`, asserted at the unpacking); the pre-flight judges the kept files alone, so **a whole dataset of T691's installation passes the same checks and is kept as it is**.
The data are CC BY-ND 4.0: nothing is edited, recombined, repackaged or shipped (the package carries the pins only); keeping a subset of the unchanged members on the user's own disk is none of that
(`docs/third_party_licenses.md`). The cache key of `self_resistance` names the dataset's `content_sha256`, which now describes the kept files: a tree annotated under T692's pins is searched again once.

**A host that installed T691's five datasets** (whole, 8.85 GB): the pre-flight says the installation is not the pinned one (builder version, and three datasets missing) and names `funsuite setup --tools busco_lineages`;
setup downloads **the three new archives only, `fungi_odb12.2`, `basidiomycota_odb12.2` and `agaricales_odb12.2` (1.82 GB; 1.28 GB kept on disk)**, leaves the five as they are (it prints `present ... every file this package
reads at its pinned sha256`) and rewrites `manifest.json`. A dataset whose kept files differ from the pin (a pin that moved, a damaged file) is installed again, lean. The disk is then 8.85 + 1.28 GB; to take back the 4.65 GB of
members nothing reads, remove a whole dataset's directory and rerun setup (it downloads that archive again).

**No BUSCO check for a Step 0 run.** `Annotator.required_tools_for(input_from_step)` (default: `required_tools`) is asked by `annotator_tools(names, input_from_step)`, which `required_tools_for_step("bgc_annotate",
..., input_from_step=)` calls; `SelfResistance.required_tools_for("gene_prediction")` is `()`, because `describe()` records `not_assessable: single_sequence_input` before it opens a dataset or the taxonomy. The three paths
ask the one function: `funsuite bgc-annotate` with the consolidated report's `metadata.input_from_step` (`AnnotationScope.input_from_step`), a web job with whether it runs Gene Prediction, and the Snakemake `onstart` gate with
`gene_prediction.enabled`, which decides the input kind of the whole run (Snakemake cannot read a report that does not exist yet). Each says what it left out (`busco_lineages: not verified, the input is a Gene Prediction
(Step 0) single sequence ...`, in the terminal and in the job log); `taxdump` stays when another annotator needs it (`reference_homology`). A genome input still verifies both. The curated-Starship batch therefore
needs no BUSCO dataset (`docs/linux_host.md`); a plain `funsuite setup` installs them all the same, and a plain `funsuite setup --check-only` still audits them.

### 33.10 The resistance-candidate blocks, the contract and the exports (T694, policy P6, policies 1.37.0, board decisions 79 and 80)

T692 writes the rows of the resistance track and T693 interprets a candidate; T694 turns them into **one statement about the cluster** and puts the guarantee of the track in the data. The asymmetry with the virulence axis (§32.11) is deliberate: the resistance signal attaches to the **BGC**, not to the gene. Both blocks are separate from the virulence block, absent from a report written before the card (`null`: "not recorded", never inferred) and set no role, level, class, EC or flag.

**The central guarantee: no row of the track can produce `resistance_immunity`.** The role comes from P1's reference votes alone and only from a confirmed E1 reference whose own role is resistance (P6, §6.2). It is enforced as data and checked every time the resources load (`resistance_block.parse_rule`, data `policies.P6.candidate_block`): each of `bacterial_amr_model_hit` (R1, E5), `self_resistance_candidate` (R2, E3) and `bgc_colocation` (E4) must be (1) in `never_informs_level`, so it raises no level, (2) capped in `caps` no stronger than P6 declares for it, (3) named by **no class of the class map**, so it gives no class vote, and (4) never the feature type P1 reads for a reference vote. A policies file or class map that breaks one fails to load, naming the type. `tests/test_resistance_block.py` (`TestNoRowOfTheTrackCanGiveAResistanceRole`) proves the behaviour on the rows themselves at every hint from E1 to E5, with the qualifiers of an E1 reference, alone and beside a P450 domain or a characterized reference, and shows that the same harness does see the role a confirmed E1 reference gives; it then runs the data mutants with the loader's guard disarmed (a type out of `never_informs_level`, a class that names a candidate row, a cap raised) and the test fails loudly on each. `metadata.reconciliation.resistance.contract` states the guard and the cap of each type in the report.

**The gene's block** (`GeneAnnotation.self_resistance`, data dictionary §8.B4): `candidate` (`true` for an R2 row, `false` for a co-location, `null` for no R2 row), `busco_model`, `copies_total`, `copies_outside_bgc`, `nearest_boundary_distance`, `target_family` (T693's panel, only for a candidate whose panel `matched`), `target_panel_status`, `not_assessable_reason`, `bacterial_amr_profile` (R1) and `evidence_ids`. A block exists for a gene with an R2 row, for a gene of a BGC when the test is **not assessable** for the input, and for a gene with a bacterial AMR profile; an assessed gene with none of these has none. The block cites its rows in its own `evidence_ids` (none is in the gene's `evidence_ids`, which hold only the rows that decide a value), and the gene rows endpoint serves them (`annotation_rows.gene_evidence_rows`, §8.M), as it serves the virulence block's.

**The BGC's block** (`BgcAnnotationSummary.resistance_candidates`, data dictionary §8.E23-E25):

| State | Meaning | Block |
|---|---|---|
| `assessed`, with candidates | the annotator finished and these genes pass the two-allele test | `candidates[]`: the gene, the BUSCO model, the copy counts (`copies_total`, `copies_in_bgc`, `copies_outside_bgc`, the outside copies' locus tags), the distance in bp to the nearer boundary of THIS BGC and which boundary, how many genes lie between, whether the gene is in the core extent, the level (E3), `target_panel_status` and `predicted_target` |
| `assessed`, none | the annotator finished and no gene passes | `candidates: []`, `colocated_gene_count` counts the conserved single-copy genes with no second allele |
| `not_assessable` | the test is **undefined** for the input (T689 D5 = A: a Gene Prediction single sequence holds no second allele; card T698 plans the test against the host assembly) | `not_assessable_reason` (`single_sequence_input`) and `reason` (the annotator's own sentence), no candidate: **undefined is not negative** |
| `null` | not recorded: a report written before the card, or `self_resistance` did not run or failed | the BGC page's annotator states (T432) say which |

The state is read from the annotator's tool run (`resistance_block.run_state`): `done` is `assessed`, a `not_requested` run whose reason begins `not_assessable: <code>: <sentence>` is `not_assessable` (T692 writes exactly that), any other run is not recorded.

**`predicted_target`** (card item 5, T693 section 33.8 "what T694 should lift"): for a candidate whose panel status is `matched` it lifts `target_matches[*]` and the panel's constant claim **verbatim** (`families[*]`: the family, its id, enzyme and EC numbers, the documented compounds and species, the evidence type of the family and of every case, the references, the match basis and `documented_words`), with the panel's version, sha256 and rule version; it is `null` for `no_match` and `not_read`, which `target_panel_status` tells apart (`null` status: a row written before T693). It is worded as **a configuration documented elsewhere and never as this cluster's mode of action** (R3 is not computable), carries the evidence type beside every family (half of the panel's cases are only inferred, not tested), infers no family from the BUSCO marker or its OrthoDB description, and keeps the candidate at E3. A record the contract does not know (a new key in the panel's match) is a loud validation error, not a silent drop. No sentence the blocks write says "resistance gene", "resistant to", "confers resistance", "antifungal resistance" or "mechanism of action" (a test scans every string of every scenario for them, T695's list).

**Exports.** The BGC table gains `resistance_candidate_state` (`assessed` or `not_assessable`; empty: not recorded), `resistance_candidate_count` and `resistance_candidate_genes` (`;`-joined; empty when none or not assessable) after the cargo columns; the `gene_cluster` line of the annotated GFF3 writes the same three as attributes; the final output's `bgc_summary.tsv` has `resistance_candidate_state` and `resistance_candidates` (the locus tags) and the BGC `region` feature of the final GenBank/GFF3 the same two. The gene table, the annotated GFF3 and GenBank (`fs_self_resistance_candidate`, `fs_busco_model`, `fs_target_family`) and the final `genes.tsv` gain `self_resistance_candidate` (`true`, `false`, or `not_assessable`: never `false` for an undefined test), `busco_model` and `target_family`. One column beyond the card's list, `resistance_candidate_state`, because a count of nothing would otherwise read "not assessable" and "not recorded" as zero. The merge copies `metadata.reconciliation.resistance` (the state, the annotator's reasons, the counts, the panel readings and the contract as applied; no gene) into the dataset (`pipeline_runner.resistance_record`).

**Decision 80: antiSMASH's generic rows for a Resfams hit are capped at E5.** The `antismash_gene_function` row of the `resist` genefunctions tool and the `antismash_gene_kind` row `resistance` counted at E4 under P15 (T690's finding) and informed their gene's level; two `caps` rows (`genefunctions_tool: [resist]`, and `feature_ids: [resistance]` which `_apply_caps` gained for an exact id) hold them at E5 like the `bacterial_amr_model_hit` row, and the loader probes both with two stand-in rows so that taking the cap away fails to load. The rows are as the harvest wrote them. **Measured on the real Af293 antiSMASH 8.0.4 JSON of T690 (61 BGCs, 1,066 genes, the harvest served from its cache): the same tree reconciled with the base's caps and with this branch's differs in 2 genes (AFUA_4G00220 and AFUA_6G03470, the only two Resfams genes) and in one word each: the summary counts one support item fewer (4 to 3 and 11 to 10); role, level (both E3 by other evidence), class, EC number, flags, conflicts, evidence ids and the 61 BGC summaries are identical.** A gene whose only evidence is a Resfams hit goes from E4 to E5 (none on Af293).

**Measured on T692's kept Af293 run (53 BGCs, 1,066 genes; the real annotator re-reading its cached hits, no search, 2.1 s; the reconciliation and exports of this branch).** 145 genes have a block: 17 candidates and 128 co-locations; 14 of the 53 BGCs have a candidate (17 candidates in all, the lists of §33.7), the other 39 are `assessed`, none; with T693's InterPro stand-in all 17 are `no_match` and without InterProScan all 17 are `not_read` (no `predicted_target`: no candidate of Af293 is in a family of the panel); 0 genes with `resistance_immunity`. Against T692's own pre-card report: **0 of 1,066 genes and 0 of 53 BGC summaries differ in any field but the new blocks** (role, level, class and EC number identical for all 1,066); the gene table, the BGC table and the GFF3 are identical in every column and attribute the base wrote (1,066 and 53 rows, 8,416 GFF3 lines, 87,382 GenBank lines) and the curated compounds table is byte for byte the same. The same check on the merged head (T701 changed the dataset record in the cache key, so T692's kept hits are no longer served and the real search ran once on the lean eight-dataset install: 3 CPUs, 150.7 s, 3.1 GB peak, 3.3 GB resident) gave the same 17 candidates in 14 BGCs, the same 128 co-locations, the same 0 of 1,066 and 0 of 53 and the same identical exports.

**Tests** (`tests/test_resistance_block.py`, 75, about 5 s): the policy as data and its refusals (11 edits, the class map, the reference type), the contract at every hint and its mutants, the candidate, co-location, panel, not-assessable and R1 cases, the forbidden words, the track changing nothing of the function (assessed, not recorded, not assessable), the run summary, decision 80, the models' refusals, older summaries loading unchanged, the export names and cells, 11 mutants of the module, the real annotator on the synthetic BUSCO genome of T692 (blocks, exports in four formats, the rows endpoint, a Step 0 input, no InterProScan), and the trimmed real Af293 chromosome 6 with a stand-in of `self_resistance` (every pre-card field of every gene and BGC identical; the rows endpoint). `web/src/tests/dataIngestion.test.mjs` types the nine entities field for field in `bgc.ts` and documents them in the dictionary.

## Status level (T452)

BGC Annotate (`funsuite bgc-annotate`) ends with one status level, `complete`, `degraded` or `failed`, written to its report as `step_status` and printed where the step ends
(`✓ ... complete`, `⚠ ... degraded — <tool> answered N of M BGCs (<recorded reason>)`, `✗ ... failed`; also appended to the run's
`<step id>/step_status.log`). The tools it counts: one entry per annotator tool run (`done` answered, with how many proteins it found a row for; `failed` failed with the recorded reason; `not_requested`: an opt-in annotator such as CUPP, an annotator the run left out, a licensed tool that is not installed), reconciliation (`annotation_reconcile`, the step's one required tool: when it fails the step is `failed`) and the exports. A tool the run did not ask for (an opt-in tool left off, `--skip-<tool>`) is `not_requested`
and never degrades the step; the counts and reasons come only from what the step already records, and a report written before the field has no status
(the web says "not recorded", never `complete`). The exit code is unchanged: a degraded step is not a failure. BGC Annotate keeps its existing exit status 1 when an asked annotator failed (the cache lets a re-run search only the failed ones): its report says `degraded`, or `failed` when no annotator answered, and the command says it finished with errors. The rule, the REST labels and the
fields are in `docs/pipeline_five_steps.md` §5.1 and `docs/data_dictionary.md` §13.
