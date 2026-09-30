# Step 1: BGC Mining (Identification and Annotation)

## 1. Overview & Architecture

Step 1 is the foundational stage of **FunSuite-BGC-NP**. Its goal is to take raw fungal genomic assemblies (GenBank or FASTA + GFF3) and produce a high-confidence, comprehensive, non-redundant, and deeply annotated database of Biosynthetic Gene Clusters (BGCs).

Step 1 integrates two complementary pillars:
1. **BGC Identification**: Detecting candidate biosynthetic gene cluster loci across whole-genome assemblies using 8 diverse computational engines, cross-referencing against the MIBiG database, and clustering into BiG-SCAPE 2 Gene Cluster Families (GCFs).
2. **BGC Annotation & Consolidation**: Consolidating multi-tool predictions with the FunSuite interval consensus engine, optional classification of core vs. tailoring gene roles via post-consolidation CoreFinder transformer token classification, standardizing chemical classes, and serving results in the interactive FungiBGC-View visualizer.

```
   Raw Genomic Assembly (.gbff / .gbk OR .fasta + .gff3)
                          │
         ┌────────────────┴────────────────┐
         ▼                                 ▼
   [Identification: 7 Mining Tools]  [Pre-Consolidation Homology & Clustering]
   • antiSMASH 8                     • MIBiG DIAMOND search (KnownClusterBlast scoring)
   • f-BGM (Deep Learning)           • BiG-SCAPE 2 (GCF Family Clustering)
   • FunBGCeX (Curated DB)
   • SMIPS (Anchor Enzymes, upstream smips.pl on InterProScan output)
   • CASSIS (Promoter Motifs, upstream cassis.pl per anchor gene)
   • icsbgc (Isocyanide Synthases, upstream cassis.pl per PF05141 anchor)
   • starfish (candidate Starship captains, one genome; no element boundaries)
         │
         ▼
   [Annotation & Consolidation (FunSuite Consensus Merger)]
   • Reciprocal overlap interval clustering
   • Agreement tier classification (High / Medium / Low)
   • Distance to the nearest starfish candidate captain (no Starship linking)
   • Synthesis of consensus classes & full gene catalog
         │
         ▼
   [Optional Annotation: Post-Consolidation CoreFinder]
   • ESM-2 + RoBERTa token classification across consolidated BGCs (off by default)
   • Biosynthetic core vs. tailoring enzyme assignment
         │
         ▼
   [Outputs & Visualization]
   • fungi_bgc_consolidated.json / .tsv / .gff3 / .gbk
   • Regional cluster GenBank records (clusters/*.gbk)
   • Interactive FungiBGC-View Web Visualizer (funsuite view)
```

---

## 2. Tool Roster & Execution Roles

FunSuite strictly organizes Step 1 into **Identification (Candidate Detection)** and **Annotation & Consolidation**:

### 2.1 Initial BGC Mining Tools (Candidate Cluster Detection)
These 7 tools identify candidate biosynthetic gene clusters directly from whole-genome assemblies:

| Tool | Detection Method | Typical Signatures |
| --- | --- | --- |
| **antiSMASH 8** | Profile HMMs, rule-based heuristics & ClusterBlast | PKS, NRPS, Terpene, RiPP, Hybrid clusters |
| **f-BGM** | Upstream `f-bgm.py` (clone `1d5430b`, Figshare models md5-verified at setup): deep learning (f-DLC CNN & f-ESM2 transformer embeddings); `--cpus` (default: every available CPU, T100) feeds `--n_thread_hmmer` / `--n_thread_augustus` and torch's thread pools; only the newest `prediction_result/<unix time>/putative_BGC.csv` is read, with a strict header check (`method = upstream:f-bgm@<commit>` from `fbgm_manifest.json`) | Novel / atypical fungal BGCs beyond standard HMMs |
| **FunBGCeX** | Curated fungal BGC database & tailored HMMs | Characterized fungal secondary metabolite clusters |
| **SMIPS** | Upstream `smips.pl` on InterProScan 6 output: the wrapper writes the proteome, runs the InterProScan 6.0.2.2 Nextflow pipeline offline (`--applications PROSITE-patterns,SUPERFAMILY,Pfam,SMART,NCBIFAM --formats tsv --interpro 110.0 --skip-interpro-version-check --no-matches-api`, member tools in containers; or takes a TSV computed elsewhere) and then `perl third_party/smips/smips.pl proteins.fasta.tsv`; anchor genes and their types come only from the tables `smips.pl` writes (single-gene loci, `boundary_method = not_computed`; T35, T80). The former PyHMMER/Pfam substitute was removed | PKS, NRPS, DMATS and hybrid anchor genes (`PKS`, `NRPS`, `NRPS-PKS hybrid`, `DMATS`, `…-like`, `…-like*`, `KS-only`, `C-only`, `trans-AT`) |
| **CASSIS** | Upstream `cassis.pl` (MEME/FIMO promoter-motif islands around an anchor gene), run once per anchor gene (given IDs, an anchors file, or the anchors a SMIPS run of the sample lists: `--anchors-from-smips`) from `results/<sample>/cassis/` with MEME Suite 4.12.0 and the perl of `funsuite-cassis` (`FUNSUITE_CASSIS_ENV`); borders come only from its output, read by the consolidation parser into `cassis_boundaries` (T33); the former k-mer/substring heuristic was removed | Co-regulated promoter binding-site islands |
| **icsbgc** | PyHMMER `PF05141` anchor-gene scan (upstream Fungal_ICSBGCs step 1), then the upstream `cassis.pl` once per anchor with upstream's cut-offs (`--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2`, steps 2–3, T36) in `results/<sample>/icsbgc/boundaries/`; the borders are the first row of each `<anchor>_all_predictions.csv`, as upstream's `CassisToClusters.py` reads them (`boundary_method = upstream:cassis@<commit>`). `--skip-cassis`, an anchor absent from the `cassis.pl` annotation, an empty prediction or borders on two contigs leave a single-gene locus with `boundary_method = not_computed` and the reason in `boundary_note`; the former MEME/FIMO re-implementation and synteny heuristic were removed (T19) | PF05141 isocyanide synthase clusters (xanthocillin-type ICS BGCs) |
| **Starfish** | Upstream starfish toolkit (`egluckthaler::starfish` 1.1.0: the linux-64 package, or on macOS its recipe replayed on the same commit by `workflow/envs/starfish_toolkit_macos.yaml`), **single-genome scope** (T30): FunSuite formats the one genome (genomeID = sample name without non-alphanumerics, `_` separator, `mRNA` GFF3 of the gene models, ID maps in `input/`) and runs `starfish annotate → consolidate → sketch` plus the tutorial's captain-family `hmmsearch` from `results/<sample>/starfish/`, each with `check=True`; because `bin/starfish` drops its subcommands' exit status, every step must also print its `done` line and leave its outputs (the one exception: when MetaEuk predicts no YR-like gene at all, upstream `annotate` dies at its `hmmsearch` on the empty FASTA, which the wrapper records as `candidate_captains: 0` with a `warnings` entry, not as a failure). `funsuite_starfish_run.json` (written last) records `scope: single-genome`, every argv and the tool versions. `insert`/`flank`/`summarize` need other genomes and never run (§4.3). Run for real on Af293 in a linux/amd64 container (fixture `tests/fixtures/starfish/`). The toolkit lives in the helper env `workflow/envs/starfish_toolkit.yaml`, which `FUNSUITE_STARFISH_ENV` names for the CLI, the web runner and the `starfish_mining` rule (T79). The parser (T31) returns one candidate-captain record per `tyr` row of the `sketch` BED; consolidation copies them into the report's `starfish_captains` and gives each BGC its `nearest_captain` (§4.3, T77) | Candidate Starship captains (YR genes), their captain family and `sketch` neighbourhoods; **no element boundaries** |

#### Reading SMIPS output (`consolidation/parsers/smips.py`)

`smips.pl` (clone `cfbd7fc`) extends the name of its InterProScan TSV with two TAB-separated
files written by `Text::CSV` (a field that contains a space is double-quoted):

| file | layout (`smips.pl` lines) | what the parser takes |
| --- | --- | --- |
| `proteins.fasta.tsv.anchor_gene_domains.csv` | header `"# ID", Domain, Start, Stop, IPR, Type, Annotation` (511), one row per anchor-domain hit: the upstream label (`KS`, `AT`, `PP`, `A`, `C`, `TE`, `MT`, `KR`, `DH`, `ER`, `Cyc`, `xPKS`, `xNRPS`, `Prenyltransferase`), its class, the amino-acid positions and the InterPro accession and description of the hit (383-391) | `metadata.domain_instances` of the anchor; genes listed here but absent from the second file have no anchor type and yield no record |
| `proteins.fasta.tsv.anchor_genes.csv` | a `#` legend, the head `## Gene ID, Anchor gene type, Domain arrangement, Domains` (853) and one ragged row per anchor gene (911): ID, type, arrangement (`-` between distinct domains, `:` between overlapping ones, 876-905) and one `name=…, type=…, start=…, stop=…, ipr=A|B, annotation=x | y` cell per domain; overlapping or adjacent hits of one label are merged upstream (743-783) | one `RawBGC` per row: `raw_class` = the type verbatim, `domains` = the merged domains, `core_genes` = `all_genes` = the gene |
| `annotation.tsv` (written by the wrapper) | `gene, contig, start, stop, strand`, the CDS outer span of every protein sent to InterProScan, 1-based inclusive | the record's `scaffold`, `start`, `end` and `metadata.strand`; SMIPS itself knows only protein IDs and amino-acid positions |
| `<sample>_smips_runs.json` (written by the wrapper) | clone commit, perl and InterProScan versions, parameters, both commands with exit codes, result counts | `method = upstream:smips@<commit>`, `metadata.tool_version`, `metadata.citation` |

`score` stays `null` (SMIPS reports none) and `metadata.boundary_method` is `not_computed`:
SMIPS predicts anchor genes, and the cluster around them is CASSIS's job. The wrapper also
writes `<sample>_smips_anchors.txt`, the anchors of the types the upstream `smips2cassis.pl`
hands to `cassis.pl`, which `funsuite cassis --anchors-from-smips` (`funsuite mine
--cassis-anchors-from-smips`, `cassis.anchors_from_smips`, the web launcher's "anchors SMIPS lists
in this run") reads for the same sample. A directory with the tables
but no `annotation.tsv`, or an anchor missing from it, aborts consolidation instead of
guessing a position. Verified against real `smips.pl` runs in `tests/fixtures/smips` (README
there): *A. fumigatus* chromosome 6 (gliP, pyr2, fmqA, fmqC, fsqF, …) and a synthetic table
covering every other anchor type.

#### Reading icsbgc output (`consolidation/parsers/icsbgc.py`)

`funsuite icsbgc` (upstream Fungal_ICSBGCs steps 1–3, T36) writes one row per locus to
`<sample>_ics_summary.json` / `.tsv` (1-based inclusive coordinates; list columns are JSON arrays,
comma-joined in the TSV) next to the locus GenBank/FASTA/GFF3 files, and keeps the `cassis.pl`
working directory in `boundaries/`:

| column / file | origin | what the parser takes |
| --- | --- | --- |
| `anchor_locus_tag`, `anchor_score`, `anchor_evalue`, `anchor_method` | the pyhmmer `PF05141` scan (`upstream:pyhmmer-PF05141@<version>`) | `core_genes` (plus `co_anchor_locus_tags`, anchors merged into the same locus), `score`, `metadata.anchor_method` |
| `boundary_start_gene`, `boundary_end_gene`, `boundary_motif`, `boundary_motif_score`, `cassis_predictions`, `boundary_method` | the first row of `boundaries/<anchor>/CLUSTER/<anchor>_all_predictions.csv`, exactly as upstream's `CassisToClusters.py` reads it (`A+B` promoter names reduced to the outer gene), with coordinates from the gene table `cassis.pl` read (`boundaries/annotation.tsv`) | `start` / `end` of the record, `method = boundary_method = upstream:cassis@<clone commit>`, `metadata.boundary_*` and `metadata.boundary_rule` |
| `gene_locus_tags`, `gene_count` | the CDS features of the input inside that span | `all_genes` |
| `boundary_note` | why a locus was not delimited (`--skip-cassis`, anchor absent from the `cassis.pl` annotation, no prediction, borders on two contigs) | `metadata.boundary_note`; the record is then the anchor CDS alone, `boundary_method = not_computed`, and `method` is the anchor scan's label |
| `boundaries/<sample>_cassis_runs.json` | the T32 wrapper's manifest (clone commit, perl and MEME versions, the exact command per anchor) | the clone commit of `boundary_method` |
| `funsuite_icsbgc_run.json` | the icsbgc run manifest (T71), written last: `options` (`skip_cassis`, `evalue_threshold`, `cassis_parameters`), the summary names, loci per `boundary_method` | nothing (reuse only): `funsuite icsbgc`, `funsuite mine` and the web job reuse an output only when these options match the requested ones, so a rerun in the other mode never returns the previous mode's loci |

`boundaries/` is deliberately not named `cassis`: consolidation matches tool directories by name
one level below `results/<sample>/<tool>/`, and the CASSIS parser would otherwise ingest the same
runs a second time as a standalone `CASSIS` evidence (whose borders are `cassis.pl`'s own
"most abundant" choice, not the first-row rule of Fungal_ICSBGCs).

#### Reading antiSMASH 8 output (`consolidation/parsers/antismash.py`)

antiSMASH writes two files per run that FunSuite reads, and they use Biopython coordinate
conventions throughout — **0-based inclusive start, exclusive end**:

| antiSMASH field | Where | FunSuite 1-based inclusive value |
| --- | --- | --- |
| `records[].areas[].start` / `.end` | run JSON | `start + 1` .. `end` |
| `Orig. start` / `Orig. end` | region GenBank `##antiSMASH-Data##` structured comment | `Orig. start + 1` .. `Orig. end` |

Two consequences of how antiSMASH 8 actually serialises its results:

- **Gene membership is not in the JSON.** `gather_record_areas`
  (`antismash/common/serialiser.py`) emits each protocluster as
  `category/start/end/core_start/core_end/product/tool` only. Core genes, cluster genes and
  `sec_met_domain` hits come from the per-region GenBank file
  (`<record id>.region<NNN>.gbk`), where each CDS carries `gene_kind` and `sec_met_domain`
  qualifiers. `gene_kind="biosynthetic"` is the core (rule-defining) gene marker.
- **`Orig. start` / `Orig. end` live in the structured comment.** Biopython parses the
  `##antiSMASH-Data-START##` block into `annotations['structured_comment']['antiSMASH-Data']`,
  never into `annotations['comment']`. A region record with no such block is a whole record
  and spans `1..len(record)`.

`tests/fixtures/antismash/` holds a real, trimmed antiSMASH 8.0.4 run (the *Aspergillus
fumigatus* Af293 gliotoxin locus) that pins both conventions; see its `README.md` for the
exact command and what was trimmed.

### 2.2 Pre-Consolidation Homology & Syntenic Clustering
Before candidate BGCs are merged into consensus clusters, two global analyses run across all candidate BGCs:
1. **MIBiG DIAMOND search (antiSMASH KnownClusterBlast scoring)**:
   - Searches the proteins of every candidate BGC that has no MIBiG hit (antiSMASH regions keep antiSMASH's own KnownClusterBlast hit) against antiSMASH's KnownClusterBlast MIBiG database, with the real DIAMOND blastp and antiSMASH's options. FunBGCeX BGCs are searched like any other (T134): the "Similar BGC" FunBGCeX writes is an entry of the FunBGCs database (`FBGC#####`, `FPROT#####`), not a MIBiG hit, so the parser keeps it in its own field (`funbgcs_similar_bgc`, [`docs/data_dictionary.md` §5.A](data_dictionary.md#a-sub-entity-funbgcssimilarbgc-consolidatedbgcfunbgcs_similar_bgc)) and `mibig_top_hit` only ever holds a MIBiG accession. Before T134 the parser stored the entry as `mibig_top_hit` and the search skipped those BGCs (43 of the 57 FunBGCeX BGCs of Af293).
   - Ranks the reference clusters with antiSMASH 8.0.4's KnownClusterBlast scoring, ported line by line (Blin et al., *Nucleic Acids Research*, 2025, 53(W1): W32–W38, DOI [10.1093/nar/gkaf334](https://doi.org/10.1093/nar/gkaf334)); every hit carries `method: upstream:antismash-kcb-algorithm@8.0.4`. See [§5](#5-mibig-knownclusterblast-scoring).
   - `--evalue` (default 1e-5, antiSMASH's value), `--cpus` and `--mibig-dir` on `funsuite mibig-blast` are forwarded to DIAMOND and to the database lookup. The search inside consolidation takes the same E-value from `--mibig-evalue` on `funsuite consolidate` / `funsuite mine`, and the `bgc_consolidation` rule passes `mibig_blast.evalue`, the key of the `mibig_blast` rule (T62; it was fixed at 1e-5 before). It takes the same database from `--mibig-dir` on `funsuite consolidate` / `funsuite mine`, and the rule passes `mibig_blast.database_dir` as its `mibig_db_dir` param (T98; before, only the `FUNSUITE_MIBIG_DIR` exported by `onstart` reached it, which a cluster executor may not pass on).
   - Standalone: `funsuite mibig-blast <sample results> --output-dir <dir>` (Snakemake `mibig_blast`: `mibig_blast.evalue` / `mibig_blast.database_dir` in `config/config.yaml`) parses the tools' predictions and locates the genome exactly as consolidation does (every tool directory under the sample is read, a leftover one of an earlier run included, unless `--only DIR[,DIR...]` names the directories to read, T148: the meaning it has on `funsuite consolidate` (T146, §4.4) and `funsuite bigscape` (T133); a directory that is missing or outside the sample is an error naming it, before the pre-flight and any work; the names are recorded as `search.only` of the summary; the `mibig_blast` rule passes the mining directories it declares, `get_primary_mining_dirs`), runs the search and writes only `<sample>_mibig_blast.tsv` and `<sample>_mibig_blast.json` into `<dir>` (default `<sample results>/mibig_blast`), also when no BGC needed a search. It runs no consensus merge and writes no `consolidated/` set, the declared output of `funsuite consolidate` and `bgc_consolidation` (T73). A MIBiG error (database, `diamond`, the search, an unknown reference cluster) fails the command and the rule with a non-zero exit, and fails consolidation too (§6); `--skip-mibig-blast` / `consolidation.skip_mibig_blast` consolidates without the search.
   - Inside consolidation (T98): the summary goes to the consolidation's own output, `consolidated/<sample>_mibig_blast.tsv` / `.json`, never to `<sample results>/mibig_blast/`, which belongs to `funsuite mibig-blast` and the `mibig_blast` rule (before T98 consolidation rewrote the rule's files there, and created the directory when that rule was not run). Consolidation only reads that directory: every summary JSON records the search that made it (`search`: `method`, `evalue`, `database_dir`, `data_version`, the SHA-256 of `proteins.dmnd` and `clusters.txt`, `query_proteins` and `queries_sha256`, the SHA-256 of every query id and translation plus each BGC's core genes), and when `<sample results>/mibig_blast/<sample>_mibig_blast.json` records the same search (equal `method`, `evalue`, `data_version`, both database hashes and `queries_sha256`; the directory path and thread count are not compared), consolidation takes its rankings and does not run DIAMOND again (`reused_from` names that file). Any other summary there (another E-value, database or set of predictions, or one written before T98 without `search`) is reported with the reason (`Not reusing the MIBiG search of …: its search differs in evalue`) and consolidation searches itself. The directories the queries were read from (`search.only`, written by `funsuite mibig-blast --only`, T148) are provenance and not part of the key: the rankings are a function of the queries, so a summary made from other directories that gave the same queries is reused, and one made from the same directories that gave others is not; when the queries differ, the reason names the recorded scope (`its search differs in queries_sha256 (it searched the predictions of --only antismash)`). A summary without `search.only` (written before T148, or by a run without `--only`) is therefore reused exactly when its queries, database and E-value match, as before T148. Both commands search the same candidates (the predictions that carry a span, T108; `mibig_blast_sample` used to search every prediction it read), so with `--only` on both, the rule's directories and consolidation's (those plus `corefinder/`, `mibig_blast/` and `bigscape/`, which are never read as predictions), the two searches are the same and consolidation reuses the rule's summary even with a leftover directory on disk. In Snakemake `bgc_consolidation` depends on the `mibig_blast` output when that rule is active, so the search runs once per sample; rerunning either rule leaves the other's files untouched.
   - What a search covered (T109): every summary's `search` record also holds `diagnostics`, written by the run that made the ranking and never recomputed: the BGCs seen, skipped (a MIBiG hit was already set, with their ids), without query proteins and searched, the query proteins and those dropped (no translation, shorter than 10 aa, repeated name), the DIAMOND rows and what each filter removed, the references with a row and the rule that dropped each unranked one, the thresholds in force, and one row per BGC. Its `outcome` says where the search ended (`nothing_queried`, `diamond_returned_no_rows`, `all_rows_filtered`, `all_references_dropped`, `ranked`), so "0 hits" is never ambiguous; see [§5.1](#51-reading-a-search-that-found-nothing-t109). The run log prints the same numbers (`MIBiG search: N BGC(s) ranked, M searched (P protein(s)), K skipped because a parser had already set a MIBiG hit; DIAMOND returned …`), and it prints them also when no BGC was ranked. `diagnostics` is an output, not part of the reuse key: a summary written before T109 is still reused, and the reusing summary then says `diamond.status: not_recorded` instead of inventing counts.
2. **BiG-SCAPE 2 (Gene Cluster Family Clustering)**:
   - Runs the upstream BiG-SCAPE 2.0.3 (Navarro-Muñoz et al. 2020, *Nat. Chem. Biol.* 16: 60–68) as `python -m big_scape cluster -i consolidated/predicted_bgcs -o consolidated/bigscape -p Pfam-A.hmm --label funsuite_candidates --classify <classify> --gcf-cutoffs <cutoff> --include-gbk '*' --force-gbk --no-trees`, where `<cutoff>` and `<classify>` come from `--bigscape-cutoff` / `--bigscape-classify` on `funsuite consolidate` / `funsuite mine` (defaults 0.3 and `category`), or from `bigscape.cutoff` / `bigscape.classify` in `config/config.yaml`, which the `bgc_consolidation` rule passes as it does to `bigscape_clustering` (T62; the run was fixed at 0.3 and `category` before, and `metadata.bigscape.cutoff` records the value run); FunSuite computes no distance and no family. BiG-SCAPE lives only in `workflow/envs/bigscape.yaml` (conda env `funsuite-bigscape`, `bigscape=2.0.3` with Python ≥ 3.11 and `sqlalchemy=2.0.2`), never in the root environment: the command runs with that env's interpreter, named by `FUNSUITE_BIGSCAPE_ENV` (stored by `funsuite setup`), or with the running interpreter inside that env. The pre-flight refuses a `big_scape` missing from that interpreter or not at version 2. SQLAlchemy is pinned to 2.0.2, the version BiG-SCAPE 2.0.3's own `environment.yml` declares; the bioconda package relaxes it to `>=2.0.2`, which resolves 2.1, and under 2.1 every run fails at start in `DB.init_run` with `sqlalchemy.exc.ObjectNotExecutableError` (it executes a compiled `insert(...)`). A `funsuite-bigscape` built from the spec before the pin is rebuilt by `funsuite setup --tools bigscape` (T94); the pre-flight does not check the SQLAlchemy version. `-p` is the pressed `Pfam-A.hmm` of the antiSMASH databases (`third_party/antismash/databases/pfam/<version>/`) unless `FUNSUITE_PFAM_PATH` names another.
   - **Where it runs** (T105): both the staging and the run belong to the consolidation's own output, `consolidated/predicted_bgcs/` and `consolidated/bigscape/`, never `<sample results>/bigscape/`, the output of `funsuite bigscape` and the `bigscape_clustering` rule, nor `<sample results>/predicted_bgcs/`. Before T105 consolidation staged into `<sample results>/predicted_bgcs/` and added its `funsuite_candidates` run to the rule's directory (its `bigscape.db`, `output_files/`, `funsuite_runs/`), and created that directory when the rule was not run. The rule's runs (label `funsuite`, the whole sample directory as input) can never be the consolidation's run, so consolidation does not read that directory; it reuses only a finished run of its own in `consolidated/bigscape/` whose manifest records the same run (see *Cache*). `metadata.bigscape.output_dir` names `consolidated/bigscape/`. A `funsuite_candidates_*` run an older consolidation left in `<sample results>/bigscape/` is neither reused nor removed.
   - **Staging**: each candidate becomes `consolidated/predicted_bgcs/<tool>_<scaffold>_<original id>.gbk` (the scaffold is in the name because antiSMASH numbers regions per record, so `region001` exists on every scaffold with a region). Every staged CDS carries the `/translation` BiG-SCAPE's Pfam scan reads: the one the assembly (or the candidate's own GenBank, e.g. an antiSMASH region) declares, else the protein derived from the sequence by `derive_cds_translation` (exons in transcript order, `/codon_start` and `/transl_table` honoured, never truncated at an internal stop). A slice of the assembly keeps each CDS's exon structure (Biopython record slicing re-bases every exon) and leaves out a CDS that crosses the candidate's boundary rather than clipping it. CDS flagged `/pseudo`, without a derivable protein or crossing the boundary are left out, logged per record (`<record>: N CDS left out of the BiG-SCAPE input: <locus_tag>: <reason>; …`) and counted in `metadata.bigscape.cds_skipped`. `/gene_kind` is kept where the source declares it and never added: BiG-SCAPE reads `gene_kind="biosynthetic"` as a core gene. A slice of the assembly keeps its record's date. Stale `.gbk` files are removed before staging, and two candidates with the same name are an error.
   - **Binning caveat (upstream behaviour)**: under `--classify category`/`class`, a non-antiSMASH record (read with `--force-gbk`: a full-length region with product `other` and no category) sits in upstream's `Categoryless` bin with no antiSMASH region, so it is compared only with other non-antiSMASH records and is usually culled as a singleton. Only `--mix` compares every record with every other; the web and consolidation paths do not use it.
   - **Output read**: one run and one cutoff only, `output_files/<label>_<YYYY-MM-DD_HH-MM-SS>_c<cutoff>/<bin>/<bin>_clustering_c<cutoff>.tsv` (`GBK` → `Family`) and `<bin>_c<cutoff>.network` (edges with `distance < cutoff`: `distance`, `jaccard`, `adjacency`, `dss`). Several runs share one output directory's `<dir>/<dir name>.db` (`consolidated/bigscape/bigscape.db` for the consolidation, `<sample results>/bigscape/bigscape.db` for the rule), where the same record has one family per run, cutoff and bin, so nothing is read by globbing. Records culled as singletons have no `gcf_id`.
   - **Pfam and reference set** (T99): `-p` is the `Pfam-A.hmm` that `funsuite bigscape --pfam-path`, else `FUNSUITE_PFAM_PATH`, else `PFAM_PATH` names; that file is used alone, never replaced by another copy. Only when none is set does FunSuite search `~/.funsuite/pfam/Pfam-A.hmm`, then the antiSMASH databases' `pfam/<version>/Pfam-A.hmm` (newest first), which `funsuite setup` downloads and presses. `--reference-dir` (optional) is the directory `FUNSUITE_BIGSCAPE_MIBIG` (or `run_bigscape(mibig_ref_dir=...)`) names, which must hold `*.gbk` files; unset, `~/.funsuite/bigscape/mibig` and then `<FUNSUITE_BIGSCAPE_ENV>/share/bigscape/mibig` are used when they hold `*.gbk`, and otherwise BiG-SCAPE runs without references. A named file or directory that is missing (or a reference directory without `*.gbk`) fails the `bigscape` pre-flight, `funsuite setup` / `bootstrap-bigscape` and every run with a message naming the flag or variable and the default it would otherwise have used; before T99 the next candidate was used silently (another Pfam release, or no references at all). `--pfam-path` is exported as `FUNSUITE_PFAM_PATH` before the pre-flight, so the gate checks that file (present and pressed), not the installed default. BiG-SCAPE 2.0.3 documents `--reference-dir` as *user defined, non-MIBiG* antiSMASH-processed reference BGCs (its own MIBiG set comes from `--mibig-version`, which FunSuite does not pass); the variable keeps its historical name.
   - **Cache**: a run is reused only when `<output dir>/funsuite_runs/<key>.json` matches the label, cutoff, classify mode, mix/singleton flags, Pfam and reference paths, BiG-SCAPE version, the fixed `PYTHONHASHSEED` (T111, below) and the SHA-256 of every input `.gbk`, and `<output dir>/<dir name>.db` records that run as finished (`run.end_time`). The staged records are written byte-identically for the same candidates and assembly, so a consolidation rerun on unchanged predictions reuses its run (`metadata.bigscape.reused: true`). A run made before T111 (without the seed) has another key and is not reused. BiG-SCAPE's families are not run-to-run reproducible (below), which is why reuse rests on this record and never on comparing outputs.
   - **Reproducibility of a run (T111)**: BiG-SCAPE 2.0.3 has no seed option and, given the same files, it did not give the same result twice. Measured on this host (macOS arm64; the `funsuite-bigscape` env resolves scikit-learn 1.9.1, numpy 2.4.6, pyhmmer 0.12.3, none pinned by `workflow/envs/bigscape.yaml`) on the real staged candidates of *A. fumigatus* Af293 (FunBGCeX 57 + antiSMASH 44 + icsbgc 4 = 105 records, 2011 compared pairs, `--classify category`, one run writing cutoffs 0.3 and 0.7), five fresh output directories per row, compared canonically (a pair as its two GenBank names, distances to 6 decimals, families as sets of names, so family numbers are not compared):

     | Variant (5 runs each) | Wall time | Distinct distance sets | Pairs whose distance changed | Edges at 0.7, per run | Distinct edge sets at 0.7 | Distinct family partitions at 0.7 |
     | --- | --- | --- | --- | --- | --- | --- |
     | random hash seed (T111's base), 10 cores | 16 s | 5 | 135 | 41, 41, 42, 41, 43 | 5 | 5 (13 or 15 families) |
     | random hash seed, 4 cores | 22 s | 5 | 141 | 41, 42, 43, 41, 41 | 5 | 5 |
     | random hash seed, `--cores 1` | 60 s | 5 | 138 | 43, 41, 41, 41, 43 | 5 | 5 |
     | `PYTHONHASHSEED=0`, 10 cores (what FunSuite runs) | 16 s | 1 | 0 | 41 in every run | 1 | 5 (13 or 14 families) |
     | `PYTHONHASHSEED=0`, 4 cores | 23 s | 1 | 0 | 41 in every run | 1 | 5 |
     | `PYTHONHASHSEED=0`, `--cores 1` | 59 s | 1 | 0 | 41 in every run | 1 | 5 |
     | `PYTHONHASHSEED=0`, the same files listed in another order (5 orders), 10 cores / 1 core | 16 s / 59 s | 2 | 1 | 41 in every run | 1 | 5 |
     | *(option checked)* `--alignment-mode global`, random seed, 10 cores | 18 s | 1 | 0 | 4 (and 0 at 0.3) | 1 | 1 |
     | *(option checked)* `--extend-strategy greedy`, random seed, 10 cores | 18 s | 5 | 91 | 33, 34, 33, 33, 33 | 3 | 5 |
     | *(experiment, not applied)* `PYTHONHASHSEED=0` and numpy's RNG seeded before upstream's own `__main__` runs, 10 cores (3 runs at 1 core) | 18 s (66 s) | 1 | 0 | 41 in every run | 1 | 1 |

     At the default cutoff 0.3 the four GCFs and four edges were the same in every run of every row except `--alignment-mode global` (no edge at 0.3); only the `FAM_` numbers (which record is a family's centre) and the edge order changed, and with the seed fixed the edge order never did and the numbers did in 1 of 5 runs at 10 cores and at 1 core. The second input, the 40 slices of 60 kb of T100 (780 pairs), gave the same picture with a smaller effect: with a random seed 3 to 4 pairs changed at 10 and at 1 core (none near a cutoff, so no edge or family did) and the edge order changed; with `PYTHONHASHSEED=0` five runs at each of 10 and 1 core were identical (9 s and 36 s). T100's "two 1-core runs were identical" was chance: with a random seed a run at one core is no more reproducible than one at ten.
     - **Why the distances move** (read in the installed 2.0.3, `big_scape/`): the records are numbered by iterating a `set` of `GBK` objects whose hash is the hash of a string (`file_input/load_files.py:231-247`, called at `:397`; `genbank/gbk.py:846-847`), and `load_many` / `get_missing_gbks` / `save_all` keep that order (`genbank/gbk.py:371`, `data/partial_task.py:100-127`, `file_input/load_files.py:422-431`), so the record ids and the order of `combinations(self.source_records, 2)` (`comparison/binning.py:149`), which fixes which record of a pair is `a` and which is `b`, follow Python's per-process string-hash seed. In the default `glocal` mode the comparable region is found by a longest common subsequence of the two domain lists (`difflib.SequenceMatcher(None, a_domains, b_domains)`, `comparison/lcs.py:41`, with tie-breaks by position and by the middle of the shorter record, `:196`) and then extended, and the distance that results is not symmetric in `a` and `b` (measured, not derived from those lines): of 2009 pairs seen in both orientations in the 15 random-seed runs, 151 got different distances, and for every one of the 151 the value was a function of the orientation alone (a pair went from 0.857 to 0.665 with Jaccard 0.5 → 1.0). `--alignment-mode global`, which has no LCS, removes the differences, but it is another computation (0 edges at 0.3 instead of 4), so it is not a fix. The worker processes add float-accumulation noise of the last bits (sets of `HSP`, hashed by `hash(self.domain)`, `hmm/hsp.py:126-127`; summed in `distances/dss.py:161-171`; with `--alignment-mode global` 21 pairs differed only in the last bits); macOS starts the workers with Python's default `spawn` (upstream sends them whole records there, `comparison/workflow.py:144-149`, pool at `:180`), so each draws its own seed unless the variable is set.
     - **Why the families move**: `network/families.py:149-155` calls scikit-learn's `AffinityPropagation` without a `random_state`, whose default is `None` in the installed 1.9.1 (`sklearn/cluster/_affinity_propagation.py:475`); it adds noise drawn from numpy's global generator to break ties (`sklearn/cluster/_affinity_propagation.py:76-78`, `:531`) and nothing in `big_scape` seeds that generator (`random` is used only for temporary table names, `network/network.py:474`, `comparison/binning.py:42`, `genbank/gbk.py:55,110`). With the hash seed fixed the 41 edges at 0.7 were one and the same set in all 33 runs, yet their 13 or 14 families changed from run to run at every core count; seeding numpy's generator in the process (the experiment in the last row) made families and FAM numbers identical in 5 of 5 runs. The `get_random_edge` with `LIMIT 1` (`network/network.py:310-383`) is not a cause: nothing calls it in 2.0.3 (components are found with `DBAdjList` and `dfs`, `network/network.py:127-217`, `network/DBAdjList.py:37-48`). The domain hits (`hsp`) and their alignments were identical in all 78 runs (58 on Af293, 20 on the slices), so `hmmsearch` / `hmmalign` are not a source here; on Linux the scan takes the other branch (`hmm/hmmsearch.py:41`: `hmmsearch_multiprocess` feeds hits in worker-completion order to an order-dependent overlap filter, `hmm/hmmer.py:335`, `:575`, `genbank/cds.py:54-118`), which was **not measured** on this host.
     - **What FunSuite does**: every BiG-SCAPE process gets `PYTHONHASHSEED=0` (`bigscape.BIGSCAPE_HASH_SEED`; the caller's value is replaced, so a shell that exports another one changes nothing), recorded as `environment` in the manifest and part of the cache key. It costs no time and leaves `--cores` alone (all cores by default, decision 17): with it the distances and the edges of a run were identical at 1, 4 and 10 cores. `--cores 1` is not needed for reproducibility and costs about four times the wall time here (59 s against 16 s; 36 s against 9 s on T100's input). Nothing else is done: no option of 2.0.3 seeds the families, and FunSuite does not patch BiG-SCAPE, wrap its entry point to seed numpy, or drop or average edges (card T135 records that choice).
     - **What still varies, and what to say about it**: (1) the families of a network that is not trivial (the 41-edge network at 0.7 above; not the four distance-0.00 pairs at 0.3, each one locus called by both FunBGCeX and icsbgc) and, always, the `FAM_0000n` numbers, which are labels of one run and mean nothing between two runs, so a comparison renames a family by its sorted members; (2) with the same files listed by the file system in another order (BiG-SCAPE lists them with `glob`, unsorted, and a set keeps the insertion order of colliding elements), 1 pair of 2011 changed here and no edge; on one file system a rerun lists the same files in the same order, which is why the same staged directory reproduces. The web GCF network (T64) draws the one run recorded in `metadata.bigscape` (its edges and cutoff) and computes nothing, so it always agrees with its own report; before T111 two consolidations of one sample could draw different edges near the cutoff, now they draw the same edges and may group them into different families.
   - **Provenance and failure**: consolidation writes `metadata.bigscape` (`status`, `method: upstream:big-scape@<version>`, `run_label`, `cutoff`, `classify`, `mix`, `records_staged`, `cds_skipped`, `records_in_gcfs`, `gcf_count`, `edges` with `source_bgc`/`target_bgc` = the consolidated BGC holding each end, `reused`, `output_dir`) and the web job links the run's cutoff directory. A non-zero exit, a run without its output directory or an unfinished run raises and fails `funsuite consolidate`, `funsuite mine`, the `bgc_consolidation` rule and the web job (see §6, *Failure behaviour*); `--skip-bigscape` consolidates without GCFs.
   - Standalone: `funsuite bigscape <dir with .gbk files> [--only <dir>[,<dir>...]] --output-dir <dir> --cutoff 0.3 --classify {category,class,legacy} --label <label>` (Snakemake `bigscape_clustering`: `bigscape.cutoff` / `bigscape.classify` in `config/config.yaml`).
   - **Input scope of `funsuite bigscape <dir>` and the `bigscape_clustering` rule** (T108; before, every `.gbk` under the directory): the command selects the files (`bigscape.select_bigscape_inputs`), copies them to `<output dir>/funsuite_input/` keeping their path relative to `<dir>` (`stage_sample_inputs`) and gives BiG-SCAPE that directory only, so what it reads is what is listed. BiG-SCAPE cannot skip a directory (`--include-gbk` / `--exclude-gbk` filter file names only), which is why the files are copied. Every `.gbk` below `<dir>` is selected except (1) files below a directory of another step or of consolidation, matched by name at any depth: `consolidated/`, `predicted_bgcs/`, `bigscape/`, `mibig_blast/`, `corefinder/`, `logs/`, `structures/`, `classification/`, `bioactivity/` (`base.NON_MINING_RESULT_DIRS`, the same names `extract_predictions` skips), or below the output directory, (2) antiSMASH's combined GenBank, the annotated input with every record and region, in a directory of its `<record>.region<NNN>.gbk` files (recognised by what it is, T147, below), (3) files outside the directories `--only` names (below) and (4) a file whose bytes equal those of a file already selected (below). The second was checked in the installed 2.0.3, not assumed: `big_scape/genbank/gbk.py` (`GBK.parse_as5up`, `:682-689`) fails a file with more than one `region` feature with `GBK file contains more than one region`, which stops the whole run, and antiSMASH writes one `region` feature per region into that file; on the real antiSMASH 8 output of NC_007199.1 (six regions) the old `--include-gbk '*'` run over the sample failed for that reason, while BiG-SCAPE's own default `--include-gbk cluster,region` selects the region files only (it matches file names, `load_files.py` `is_included`, `:287-300`). The set is therefore the same before and after the sample was consolidated (fresh run and rerun read the same files and the same cache key) and never includes the rules' own outputs. The command reports how many files were selected and left out; the run's manifest (`funsuite_runs/<key>.json`, `input_files`) lists the selected files and their SHA-256 are in the cache key. Consolidation's own run is unaffected: it gives `run_bigscape` its staged `consolidated/predicted_bgcs/`, every file of which is read.
   - **The rule reads the directories it declares (`--only`, T133).** The `bigscape_clustering` rule declares the output directories of the active mining tools (`get_primary_mining_dirs`: those of `tools.step1`, `antismash` when none is listed), and its script (`workflow/scripts/run_bigscape.py`) now passes exactly those to the command: `funsuite bigscape results/<sample> --only antismash,funbgcex`, each name a directory below `<dir>` (a path relative to it, or an absolute path below it; a directory that is missing or outside `<dir>` is an error naming it, never skipped). A mining tool that left `tools.step1` but whose directory an earlier run left under `results/<sample>/` is therefore not read as a current result; the command counts the files it left out (`left out: N in directories the run does not declare (--only)`) and they are not in the manifest. Without `--only` (a directory or sample given alone, the CLI's default) every directory is read as before, and with every mining directory of a sample named the selection is the same as without it. Measured with the real tools (2026-09-30, Af293 `GCF_000002655.1`: real antiSMASH region files, FunBGCeX and icsBGC outputs from an earlier run, `tools.step1: [antismash, funbgcex, bigscape, consolidate]`, so `icsbgc/` is a leftover; real BiG-SCAPE 2.0.3, Snakemake `bigscape_clustering` from a scratch `-d`): the code before the change read 162 GenBank files (44 antiSMASH, 114 FunBGCeX, 4 icsBGC), the change 101 (44 and 57), the four icsBGC files of the leftover directory among those not read; with `icsbgc` declared (`--only antismash,funbgcex,icsbgc`) BiG-SCAPE's database held 105 records whose content hashes equal those of the run before the change. Consolidation had the same gap on that sample (the leftover `icsbgc/` gave 4 `icsbgc` candidates in its report); T146 closes it the same way for the `bgc_consolidation` rule, see §4.4.
   - **Each distinct GenBank file is read once (T133).** FunBGCeX 1.0.1 writes every BGC GenBank twice, byte-identical (`all_clusters/<organism>_BGCs/` and `results/<stem>_results/BGCs/`). BiG-SCAPE 2.0.3 drops such a duplicate itself (`load_files.py` `remove_duplicate_gbk`, which compares `GBK.hash`, the SHA-256 of the file's text, read in the installed package), so the clustering was never doubled; but both copies were staged, hashed into the cache key and listed as inputs (20 of the 26 files of a real NC_007199.1 run, 114 of 162 on Af293). Decision: `select_bigscape_inputs` now leaves out a file whose bytes equal those of a file already selected (the first in sorted path order is kept: `all_clusters/`, the one BiG-SCAPE kept too), reports the count (`N byte-identical copy(ies) of a selected file`, `BigscapeSelection.duplicates`) and never names a tool directory, so it covers any tool that repeats a file. The result is the same records in BiG-SCAPE's database (checked: identical set of content hashes, real NC_007199.1 and Af293 runs), and the manifest lists each record once (16 files instead of 26 on NC_007199.1, 101 instead of 162 on Af293). A rerun of a sample whose earlier `funsuite_runs/` manifest listed the twins has another cache key and runs BiG-SCAPE again once. Only a byte-identical file is dropped: BiG-SCAPE's own comparison reads the text with universal newlines, so a copy that differs only in its line endings stays in the manifest and BiG-SCAPE drops it.
   - **antiSMASH's combined GenBank is recognised by what it is, not by its name (T147).** antiSMASH writes the combined file as `<input file stem>.gbk` (`main.py`, `canonical_base_filename`; `--output-basename` changes it) from the unextracted records and one `<record id>.region<NNN>.gbk` per region (`common/secmet/features/region/structures.py`, `write_to_genbank`, read in 8.0.4). For a single-record input named after its record (NC_007199.1) the two names of T108 meet (`NC_007199.1.gbk` beside `NC_007199.1.region001.gbk`); for a multi-record input they do not: the real antiSMASH 8.0.4 output of Af293 (`GCF_000002655.1.gbff`, 8 records) is `GCF_000002655.1.gbk` (56 MB, 8 `LOCUS`, 44 `region` features) beside 44 files `NC_0071xx.1.regionNNN.gbk`, so the T108 rule left the combined file in and the `bigscape_clustering` rule failed (`GBK file contains more than one region`, then `InvalidGBKError`; measured with `python -m big_scape cluster` without `--quiet`, and through Snakemake with the code before T147: 102 files, exit 1). The condition is not only "more than one `region`": BiG-SCAPE reads the **first record** of a file only (`gbk.py` `GBK.parse`, `:511-518`, warning `GBK contains multiple sequence records! Only the first will be considered`), so a combined file whose first record has no region stops the run too (`GBK file does not contain an antiSMASH region feature`, `:722-726`; measured on a copy of the real file with the first record's regions removed) and one whose first record has exactly one region parses without error and is read as a second copy of that region (measured on copies of the real file; on a whole chromosome BiG-SCAPE's 500 kb length limit then drops the record, on a contig under 500 kb it stays). A count of `region` features would miss the last two. The rule therefore uses what antiSMASH itself writes: in a directory that holds region files (`<record>.region<NNN>.gbk`), a `.gbk` that is not one of them is left out when (a) it is `<record>.gbk` beside `<record>.region<NNN>.gbk` (the T108 rule, by name), or (b) its header carries the `##antiSMASH-Data-START##` comment block and that block has no `Orig. start` (`bigscape._is_antismash_annotated_input`, which reads the header of the first record up to `FEATURES`, never the 56 MB body). `Orig. start`, `Orig. end` and `NOTE :: This is a single region extracted from a larger record!` are added by antiSMASH to the region extracts only (`common/secmet/features/region/helpers.py`, `_build_annotations`; the combined file's block holds `Version` and `Run date` only, both measured in the real files), the same key `consolidation/parsers/antismash.py` reads for a region's span. The condition names no file: the combined file is left out whatever it is called, however many records and regions it holds. A directory without region files is not touched (`--no-region-gbks`, or another tool's directory): a file with several regions there is BiG-SCAPE's to refuse, and so is a file that antiSMASH did not write. Measured with the real tools (2026-09-30, Af293, antiSMASH 8.0.4 `--annotation-profile minimal`, real BiG-SCAPE 2.0.3, `--cores 2`): the selection of `--only antismash,funbgcex` is 101 files (44 region files, 57 FunBGCeX BGC files, each once) with `GCF_000002655.1.gbk` reported as left out; the Snakemake `bigscape_clustering` rule finishes (manifest 101 files, the combined file not listed); at the rule's cutoff 0.3 BiG-SCAPE finds 0 families (all 101 records singletons; 1777 distance rows), at 0.7 it finds 11 families holding 37 records; `bgc_consolidation` on the same tree is unchanged (44 antiSMASH and 57 FunBGCeX predictions, 54 consensus BGCs, same coordinates and tools as before the change; it never reads the combined file).

### 2.3 Post-Consolidation Annotation (CoreFinder - Optional)
- **CoreFinder** (ESM-2 + RoBERTa protein language model) is **not** a de novo cluster mining tool; it is an **optional post-consolidation token classifier**.
- It is **not executed by default**. To run CoreFinder post-consolidation across consolidated consensus BGCs, pass `--run-corefinder` (or include `corefinder` in `--tools`), or check the CoreFinder box in the web UI.
- When enabled, it classifies each gene across consolidated BGCs as a *core biosynthetic enzyme*, *tailoring enzyme*, *transporter*, or *regulator*.
- **Upstream, unmodified**: FunSuite runs BGC-Finder's own `main.py annotate` (Kang et al. 2025, bioRxiv [10.1101/2025.04.29.651206](https://doi.org/10.1101/2025.04.29.651206) v2) once per cluster GenBank through `python -m funsuite_bgc_np.corefinder_driver`, with the interpreter of the pinned `funsuite-corefinder` environment (`workflow/envs/corefinder.yaml`: `transformers==4.41.2`, the upstream freeze; `funsuite corefinder` refuses transformers ≥ 5). `funsuite setup` stores its prefix as `FUNSUITE_COREFINDER_ENV`, through which the consolidation of `funsuite mine` / `mine-consolidate` and the web runner run the driver from the root environment (T86); without the variable the running environment must carry CoreFinder. The driver loads the published classifier (`KangHuggingface/BGC-Finder`, commit `3fd913a`) and the ESM-2 embedder (`facebook/esm2_t33_650M_UR50D`, commit `08e4846`, prefetched by `funsuite setup` into `third_party/corefinder/huggingface/` and used with `HF_HUB_OFFLINE=1`) with `output_loading_info=True` and aborts on any missing, mismatched or unexpected weight (only ESM-2's unused masked-LM head `lm_head.*` is tolerated), so the executed network equals the published checkpoint. The checkout is never patched: the pooler-free embedder (`add_pooling_layer=False`) and the pinned revision are injected as run-time kwargs.
- **Input cap**: the classifier has `max_position_embeddings = 128` with relative position embeddings, and a cluster is one sequence of a CLS row plus one row per CDS, so an input with more than 127 CDS (or a CDS without `/locus_tag` or `/translation`) is rejected before the run. Nothing is truncated or split.
- **Output contract and provenance**: upstream writes `<input>_annotations.pkl` with `product` ∈ {Alkaloid, NRP, Other, Polyketide, RiPP, Saccharide, Terpene} and one of `biosynthetic`, `biosynthetic-additional`, `other`, `regulatory`, `transport` per CDS (labels only, no confidence). Any other content aborts the run instead of being defaulted. The run's `<sample>_corefinder_summary.json` records `method: upstream:bgc-finder@<source commit>` plus the model and ESM-2 revisions, and its `run` record (T105): `method`, `model_revision`, `model_dir`, `esm_revision`, `max_cds_per_input` and `inputs`, the name and SHA-256 of every GenBank file BGC-Finder read. Consolidation copies the label into the CoreFinder `ToolEvidence.method` and writes `metadata.corefinder = {status: completed | skipped | failed, ...}` into `fungi_bgc_consolidated.json`. Missing packages or assets fail the pre-flight (run `funsuite setup`); a failure of the upstream run is recorded as `failed` with its message and the consolidated output is written without CoreFinder evidence.
- **Where it runs and reuse** (T105): inside consolidation, CoreFinder reads `consolidated/clusters/*.gbk` and writes into `consolidated/corefinder/`, never into `<sample results>/corefinder/`, the output of `funsuite corefinder` and the `corefinder_annotation` rule, which annotates the sample's antiSMASH regions (or a genome GenBank). Before T105 consolidation wrote its run there and reused any completed run it found there (a `manifest.tsv` and a summary sufficed), whatever GenBank files that run had read. A completed run is now reused only when its summary's `run` record equals the run about to be made (same cluster files by name and SHA-256, same BGC-Finder commit, classifier revision and directory, ESM-2 revision): consolidation's own earlier run in `consolidated/corefinder/` first, then a run in `<sample results>/corefinder/`, which is only read. Any other completed run there is reported with the reason (`Not reusing the CoreFinder run in …: its run differs in inputs (it read 3 GenBank file(s), 0 of them identical to the 7 read here)`, or `it records no run (written before T105)`) and consolidation runs CoreFinder itself. `metadata.corefinder` names the run integrated in `output_dir` and, when it was reused, in `reused_from`. `funsuite corefinder` reuses a completed run in its own output directory under the same rule. `funsuite corefinder <sample results>` annotates the antiSMASH regions also when the sample was consolidated; before T105 it re-ran the whole consolidation (BiG-SCAPE, MIBiG, CoreFinder) into `consolidated/` in that case, so a rerun of the `corefinder_annotation` rule rewrote the `bgc_consolidation` output. CoreFinder over the consolidated clusters is `funsuite consolidate <sample results> --run-corefinder`.
- **The rule's output in consolidation is gene roles, never candidate BGCs** (T108): `<sample results>/corefinder/`, made by the `corefinder_annotation` rule or `funsuite corefinder`, holds one summary record per antiSMASH region with the role of each of its genes and no coordinates, so its records are annotations, not predictions (`RawBGC.has_span` is false for them). Consolidation's `extract_predictions` therefore does not read that directory (`corefinder` is one of `base.NON_MINING_RESULT_DIRS`); `extract_corefinder_annotations` reads it once and hands the records to the merger as `annotations`, which sets the role of a gene a consolidated BGC already holds (core, tailoring, transport, regulatory) and adds no BGC, no tier and no tool evidence to `tool_predictions`. The records never reach the MIBiG search or the BiG-SCAPE staging, and `metadata.total_raw_predictions` counts candidates only: a sample consolidated with and without the rule's `corefinder/` gives the same BGCs, spans, classes, tiers and tool evidence, and only the gene roles differ (before T108 the six regions of NC_007199.1 became six empty `CoreFinder_NC_007199.1_NC_007199.1_region00N.gbk` records staged for BiG-SCAPE, and their genes were MIBiG query proteins). This is the only way CoreFinder's roles reach the report in the Snakemake route: `run_consolidation.py` passes only `skip_corefinder` and `consolidate_sample` defaults to `run_corefinder=False`, so consolidation runs no CoreFinder there; `funsuite consolidate --run-corefinder` integrates its own run instead (`integrate_corefinder_results`, above). `CoreFinder` is listed in `tools_detected` when its gene roles reached a BGC, and not otherwise. A stale run is never read: the summary's `run.inputs` (name and SHA-256 of every antiSMASH region file it read) must equal the region files `<sample results>/antismash/` holds now (`corefinder.corefinder_annotation_problem`; no CoreFinder asset is needed for it); a run made from other files, whose inputs are gone, or that records no run (written before T105) is reported (`Not reading the CoreFinder annotation in …: its run differs in inputs (…)`) and skipped. Re-run `funsuite corefinder <sample results>` to refresh it. A prediction of a candidate tool without a span is not a candidate either: it is reported (`… prediction(s) carry no span and are not candidate BGCs`) and only its gene roles are used.

---

## 3. Supported Input Formats & Metadata Extraction

FunSuite accepts any of the following input formats in `data/genomes/<sample>/` or passed via `--assembly`:
1. **Annotated GenBank assembly** (`.gbff`, `.gbk`, `.genbank`)
2. **FASTA sequence + GFF3 annotation** (`.fasta` / `.fa` / `.fna` + `.gff3` / `.gff`)

### 3.1 Taxonomic Metadata
The report header fields `organism`, `strain`, `taxonomy` and `tax_id` are resolved field by field, in this order, and propagated to every BGC:
1. **Explicit sample metadata**: the optional sample-sheet columns `organism`, `strain`, `taxonomy` (`;`-separated lineage) and `tax_id` (`taxon:NNN` or a bare integer) in `config/samples.tsv` (Snakemake), or the flags `--organism`, `--strain`, `--taxonomy`, `--tax-id` of `funsuite mine` / `funsuite mine-consolidate` (CLI).
2. **Structured GenBank fields**: the `ORGANISM` header (name and lineage) and the `source` feature's `/organism`, `/strain` and `/db_xref="taxon:..."` of an annotated GenBank assembly.
3. Otherwise `null` (`[]` for the lineage).

Nothing is guessed from free text: FASTA description lines (`[organism=...]`), GFF3 pragmas (`##species`) and NCBI `*assembly_report.txt` files are not read. A FASTA+GFF3 sample therefore needs the sample-sheet columns or the CLI flags to carry organism metadata.

### 3.2 Comprehensive Gene Annotations (14 Categories)
When parsing GenBank CDS features or synthesizing them from FASTA + GFF3, FunSuite captures:
1. **Locus Tag & Gene Name**: Unique identifier and standard gene symbol.
2. **Functional Product**: Descriptive protein function.
3. **Biological Role**: `core` (biosynthetic), `biosynthetic-additional`, `transport`, `regulatory`, or `other`.
4. **KEGG Orthology**: Direct KEGG identifiers (e.g. `KEGG:K00940`), linked to [KEGG Entry](https://www.genome.jp/entry/).
5. **Orthology (EggNOG + BUSCO)**:
   - **EggNOG ID**: (e.g. `EggNog:S7ZUW9`), linked to [UniProt](https://www.uniprot.org/uniprotkb?query=).
   - **BUSCO OrthoDB ID**: (e.g. `BUSCO:EOG092C4PYA`), linked to [OrthoDB](https://www.orthodb.org/?query=).
6. **Gene Ontology (AmiGO 2)**: Terms categorized into `GO_component`, `GO_function`, and `GO_process`.
7. **Secretory Pathway (SignalP)**: Cleavage site and signal peptide prediction (`SECRETED:Y(start-end); signal peptide`).
8. **TransMembrane Topology**: Helices and orientation (`TransMembrane:topology;`).
9. **Enzyme Commission (EC)**: Active EC numbers (e.g. `2.7.4.6`), linked to ExPASy ENZYME.
10. **PFAM**: Protein family domains (e.g. `PF00334`), linked to InterPro/Pfam.
11. **InterPro**: Comprehensive domain signatures (e.g. `IPR001564`), linked to InterPro.
12. **COG**: NCBI Clusters of Orthologous Groups.
13. **CAZyme**: Carbohydrate-Active Enzymes classification.
14. **Protease (MEROPS)**: Peptidase / protease family IDs.

---

## 4. Consolidation Mechanics (FunSuite Consensus Merger)

Candidate BGC predictions from heterogeneous tools have varying boundaries and naming schemes. FunSuite's own consensus merger (`consolidation/consolidator.py::sweep_consensus_windows`, driven by `consolidation/merger.py::ConsensusMerger`) harmonizes them using coordinate-space interval sweeping. No upstream consolidation tool is wrapped or run: the merge is FunSuite-internal code, and every `ConsolidatedBGC` it writes carries `method: funsuite-heuristic:consensus-sweep` (see `docs/data_dictionary.md` §0) so consumers never mistake the consensus boundaries for a third-party tool's output. In the web app the stage is reported as `consensus` ("FunSuite Consensus Merger").

### 4.1 Reciprocal Overlap & Clustering
- Candidate predictions on the same scaffold with base-pair overlap ($\ge 1\text{ bp}$) are clustered into a single consensus locus.
- The consensus boundaries are defined by the maximal spanning coordinate interval $[\min(\text{start}), \max(\text{end})]$.
- If a CASSIS evidence record is part of the cluster, its span (the start of the first and the end of the last gene of the cluster `cassis.pl` reported, read from `CLUSTER/<first>_to_<last>/` and the wrapper's `annotation.tsv`; T33) is recorded in `cassis_boundaries`; `null` otherwise. `cassis.pl` runs only for the anchor genes given to `funsuite cassis`, so most clusters carry `null`.

### 4.1.1 Scaffold names: one spelling per assembly record (T107)

The merger groups candidates by the exact scaffold string, so every tool's name for a record must reach it as the same string. Tools spell one record differently: antiSMASH and icsBGC write the record id (`NC_007199.1`, the GenBank `VERSION` line), while FunBGCeX writes the LOCUS name (`NC_007199`; upstream `SeqHandling.py` takes `record.name`), which NCBI files leave unversioned. `consolidate` therefore resolves every name against the assembly's **record ids**, never against the keys of the loaded record dictionary (`load_or_synthesize_genome_records` also keys each versioned record under its unversioned name so that lookups such as a GFF3 `seqid` work; that alias is not a scaffold name):

- `known_scaffolds` is `assembly_record_ids(records)` (`{rec.id for rec in records.values()}`). `standardize_scaffold_name` returns a name equal to a record id as is, else the one record whose id without the version equals the name's, so `NC_007199` becomes `NC_007199.1` for every parser. Ids without a dot (`scaffold_1`) are unchanged.
- `ConsolidationEngine.extract_predictions` applies that rule to every raw BGC's `scaffold` and every starfish captain's `contig` after the parsers ran, so no parser, present or future, can leave a second spelling of one record behind. Consequences: one locus found by FunBGCeX and antiSMASH is one BGC, the nearest-captain lookup (§4.3, which only counts captains on the BGC's own contig) works for FunBGCeX rows, and `consolidated_id`, the staged BiG-SCAPE record names and the TSV/GFF3/GenBank exports carry the versioned name for FunBGCeX rows too.
- Ambiguity is never resolved by guessing. When several records share a name without their version (`NC_007199.1` and `NC_007199.2`), the unversioned name gets no lookup alias, a warning names the candidates, and the tool's name is kept, so its BGCs stay apart from both records.
- The unversioned alias stays a lookup key only where a name given without the version must still find a record: the loaded record dictionary, the GenBank export and the cluster export. Reports written before T107 hold FunBGCeX rows under the unversioned name; they still load (`scaffold` is a free string) and Steps 2 and 3 still find the antiSMASH region of such a record (`locate_antismash_region` compares the record id without its version). Consolidating again writes the record id.

### 4.2 Agreement Tiers
Each consensus cluster is assigned an agreement tier based on multi-tool consensus:
- **High Tier**: Supported by $\ge 3$ distinct tools (highest confidence).
- **Medium Tier**: Supported by exactly $2$ distinct tools.
- **Low Tier**: Detected by only $1$ tool (singleton / tool-specific candidate).

### 4.3 Mobilome: starfish candidate captains (single genome)

starfish delimits a Starship by aligning its flanks against the same site left empty in *another* genome; `starfish insert` skips the captain's own genome (`main/insert:1455-1458`, clone `37a0544`). FunSuite analyses one genome per sample, so it has candidate captains and no elements (decision 7, `docs/remediation/README.md`). Consolidation (T77) does three things with a starfish run:

- **Report.** Every candidate captain goes into `ConsolidatedSampleReport.starfish_captains`, as `StarfishParser.parse_candidate_captains()` read it (T31). The upstream values keep `method: upstream:starfish@<version>`, and every record has `boundaries: null`, `boundary_method: not_computed` and `scope: single-genome`.
- **Proximity.** Each consensus BGC gets `mobilome.nearest_captain` from `nearest_captain_proximity` (`consolidation/consolidator.py`), labelled `funsuite-heuristic:captain-proximity`.
  - Only captains on the BGC's own contig count, and there is no distance cutoff.
  - `distance_bp` is `0` on overlap, and otherwise the gap between the 1-based inclusive intervals (`max(starts) - min(ends) - 1`), so adjacent intervals give `0`.
  - `bgc_side` is `overlaps`, `3prime` or `5prime`, relative to the captain's strand. The starfish README describes "a 'captain' gene with zero or more 'cargo' genes downstream of its 3' end", so `3prime` is where cargo would lie *if* an element existed.
  - It is a distance and nothing more. No "linked" verdict is made, because the element's extent is unknown: `starfish insert` accepts elements from 15 kb to 800 kb by default (`--length 15000-800000`).
- **No element fields.** `is_starship_linked` is always `false`, `element_id`, `captain_gene` and `tir_boundaries` are always `null`, and `distance_to_bgc` is always `-1`, even when a captain lies inside a BGC. The report has no element list, the consolidated GenBank has no `mobile_element` feature, and the consolidation has no element-linking code or distance setting (all removed in T90). The TSV and GFF3 exports keep the `is_starship_linked` column and attribute, always `False`.

Outputs of the removed heuristic engine (`starfish_elements.tsv`, `starfish_summary.json`) are not read. Element files of `summarize`, `insert` or `flank` in a starfish directory without a single-genome manifest stop the consolidation with "multi-genome starfish element calls are outside FunSuite's single-genome scope".

### 4.4 Consolidation under Snakemake: the configured strategy (T96)

The `bgc_consolidation` rule does not call the consolidation itself: like Steps 2-4 it runs a strategy that `workflow/scripts/run_consolidation.py` obtains from `StrategyFactory.get_mining_strategy`, named by `consolidation.strategy` in `config/config.yaml` (`consensus`, the only registered value; any other name, or a `null`, stops the workflow when it is parsed, naming the key and the choices). `ConsensusMiningStrategy` runs `funsuite consolidate results/<sample> --output-dir results/<sample>/consolidated` with `--cpus` from the rule's `threads`, `--timeout-min` from `timeouts.consolidation`, and each of the following only when the config sets it: `consolidation.min_overlap_bp` / `min_overlap_fraction` / `skip_bigscape` / `skip_mibig_blast` / `skip_corefinder`, `bigscape.cutoff` / `classify`, `mibig_blast.evalue` / `database_dir`, and the sample sheet's `organism` / `strain` / `taxonomy` / `tax_id` (`--organism` ... `--tax-id`). What is not set is not passed, so the command's own defaults (`src/funsuite_bgc_np/defaults.py`) apply. The report is therefore the one `funsuite consolidate` writes; the same run on the Af293 gliotoxin-region sample (antiSMASH region + FunBGCeX, real DIAMOND and BiG-SCAPE) gave the same JSON, TSV, GFF3 and GenBank as the in-process call the rule made before, apart from `created_at` and the run's own paths (BiG-SCAPE 2.0.3 numbers its families differently from one run to the next). `funsuite consolidate`, `funsuite mine` and the web runner are unchanged: they call `consolidate_sample` directly and never import a strategy. The rule script is also a command, which takes the same path with `--strategy`:

```bash
python workflow/scripts/run_consolidation.py results/NC_007199.1 --strategy consensus \
  --assembly data/genomes/NC_007199.1/NC_007199.1.gbk --threads 4 --skip-bigscape
```

**The rule consolidates the directories it declares (`funsuite consolidate --only`, T146).** `bgc_consolidation` declares the output directories of the active Step 1 tools (`get_sample_mining_dirs`: the mining tools of `tools.step1`, `antismash` when none is listed, plus `corefinder/`, `mibig_blast/` and `bigscape/` when those are active), and `run_consolidation.py` now passes the names of exactly those directories below `results/<sample>/` to the command: `funsuite consolidate results/<sample> --only antismash,funbgcex,bigscape ...`. `--only DIR[,DIR...]` has the meaning it has on `funsuite bigscape` (T133): each entry is a directory name below the sample (or a path relative to it, or an absolute path below it), only those directories and, as without `--only`, their immediate subdirectories are searched for tool outputs (`ConsolidationEngine.extract_predictions(only=)`), and a directory that is missing or lies outside the sample is an error naming it (`consolidate --only: 'fbgm' is not a directory under ...`), raised before the reporter, any pre-flight or anything written. `funsuite bigscape`, `funsuite consolidate` and, since T148, `funsuite mibig-blast` share one reading of the option (`base.declared_directories`, and `adapters/base.py: declared_subdirectories` / `only_options` in the workflow). A tool that is no longer in `tools.step1` but whose directory an earlier run left under the sample is therefore not read as a current result, and it no longer reaches the MIBiG search, the staged BiG-SCAPE records or the merge. The directories of other steps and of consolidation itself (`base.NON_MINING_RESULT_DIRS`: `corefinder/`, `mibig_blast/`, `bigscape/`, `consolidated/`, `predicted_bgcs/`, ...) stay excluded from the predictions whether named or not (T108), which is why the rule can name every directory it declares; `<sample>/corefinder/` is still read as gene roles by `extract_corefinder_annotations`, independent of `--only`, and only while its run record matches the current antiSMASH regions. The report records the scope: `metadata.only` lists the names as given (`["antismash", "funbgcex", "bigscape"]`), and `tools_detected` the tools whose predictions were read; without `--only` the key is absent, as in every report written before T146, which load unchanged.

Without `--only` every tool directory present is read, as before: `funsuite consolidate <dir>` by hand, `funsuite mine` and the web runner (`discover_bgcs` passes no `only`). That is deliberate and a decision for the maintainer, not a side effect of this card: interactive use is often incremental (mine with antiSMASH, later with FunBGCeX, then consolidate both), so restricting `mine` and the web runner to the tools of the invocation would change what a consolidation contains. Whoever wants that can pass `--only` by hand; making it the default for `mine` is a separate change to propose, not made here.

Measured with the real tools (2026-09-30, Af293 `GCF_000002655.1`, real antiSMASH region files, real FunBGCeX output and the real icsBGC output of an earlier run left in `icsbgc/`; `tools.step1: [antismash, funbgcex, bigscape, consolidate]`, so `icsbgc/` is a leftover; the Snakemake `bgc_consolidation` rule from a scratch `-d`, `--cores 2`, MIBiG search skipped, real BiG-SCAPE 2.0.3; `bigscape_clustering` runs first): the code before the change logged `Parsed 44 prediction(s) from antiSMASH_8`, `Parsed 57 ... FunBGCeX`, `Parsed 4 ... icsbgc`, staged 105 records for BiG-SCAPE, reported `tools_detected: [FunBGCeX, antiSMASH_8, icsbgc]`, and BiG-SCAPE placed 8 of them in 4 GCFs, three consolidated BGCs carrying an `icsbgc` evidence; with the change the log has no `icsbgc` line, 101 records were staged, the command line was `--only antismash,funbgcex,bigscape` and `tools_detected` is `[FunBGCeX, antiSMASH_8]`. The same sample without the `icsbgc/` directory gave, on both versions, 101 records, no GCF, and TSV, GFF3 and GenBank files whose SHA-256 equal those of the changed code's run on the sample that has the leftover; the JSON of the three runs differs only in `created_at`, `metadata.only` and the BiG-SCAPE record's `output_dir` and `run_label` (6 leaf values of the whole report).

**The `mibig_blast` rule searches the directories it declares too (`funsuite mibig-blast --only`, T148).** The third command that reads the tools' predictions, `funsuite mibig-blast` (`ConsolidationEngine.mibig_blast_sample`, the `mibig_blast` rule, which declares `get_primary_mining_dirs`: the mining tools of `tools.step1`), called `extract_predictions` without `only`, so a leftover `icsbgc/` was searched against MIBiG as a current result and its ranking written into `results/<sample>/mibig_blast/`; and since T146 consolidation leaves that directory out, so the rule's summary no longer recorded the search consolidation asks for (`queries_sha256` differed) and consolidation searched again. `funsuite mibig-blast <dir> --only DIR[,DIR...]` has the meaning it has on `funsuite consolidate` (one reading of it, `base.declared_directories`; the CLI checks it through `_only_argument`, label `mibig-blast --only`, before the reporter and the pre-flight; `mibig_blast_sample` checks it before the genome is loaded); `run_mibig_blast.py` passes `declared_subdirectories(sample, smk.input)` through the adapter's `only` key (`only_options`), and its standalone form takes `--only`. Without `--only`, `funsuite mibig-blast <dir>` reads every tool directory present, as before. The summary records the scope as `search.only` (names relative to the sample; absent without `--only` and in every older summary, which stay reusable: the reuse key is the queries, not the directories, §2.2). `mibig_blast_sample` also searches only the predictions that carry a span, as consolidation does (T108): a record without one contributed its core genes to `queries_sha256` although it had no query protein, which would have kept the two summaries from matching.

Measured with the real tools (2026-09-30, the same Af293 `GCF_000002655.1` sample as above: 44 real antiSMASH regions, real FunBGCeX output and a leftover `icsbgc/` with 4 loci; `tools.step1: [antismash, funbgcex, mibig_blast, consolidate]`; the Snakemake `mibig_blast` then `bgc_consolidation` from a scratch `-d`, `--cores 2`, real DIAMOND 2.1 and the KnownClusterBlast 4.0 database, BiG-SCAPE skipped): the code before the change, in the rule, logged `Parsed 44 ... antiSMASH_8`, `Parsed 57 ... FunBGCeX`, `Parsed 4 ... icsbgc` and searched 105 BGCs (1362 proteins); consolidation (T146, `--only antismash,funbgcex,mibig_blast`) then logged `Not reusing the MIBiG search of …: its search differs in queries_sha256` and ran DIAMOND again for 101 BGCs (1358 proteins). With the change the rule's command is `funsuite mibig-blast results/<sample> --output-dir … --only antismash,funbgcex`, its log has no `icsbgc` line, it searches 101 BGCs (1358 proteins, `search.only: [antismash, funbgcex]`) and consolidation logs `Reused the MIBiG search of …: same 1358 query proteins, KnownClusterBlast database 4.0 and E-value 1e-05; DIAMOND not run again` (`reused_from` set). The same sample without `icsbgc/` gives the same 101 / 1358 and the same reuse; the consolidated TSV, GFF3 and `consolidated/<sample>_mibig_blast.tsv` of the three runs (stale before, stale after, clean after) have equal SHA-256 and the `bgcs` rankings of the consolidated summaries are equal. A rule summary from which `search.only` was removed is reused as well. By hand, on the stale sample, `funsuite mibig-blast` without `--only` still reads the `icsbgc` candidates (105 searched), `--only antismash,funbgcex` searches 101, and `--only antismash,fbgm` is a usage error naming `fbgm` that creates no log directory.

---

## 5. MIBiG KnownClusterBlast Scoring

`src/funsuite_bgc_np/mibig_blast.py` runs the real DIAMOND and reimplements only antiSMASH's KnownClusterBlast **scoring**, line by line from antiSMASH 8.0.4 (`antismash/modules/clusterblast/core.py` and `data_structures.py`; the module docstring cites the line ranges). Every hit it writes carries `method: upstream:antismash-kcb-algorithm@8.0.4`: it names the upstream algorithm, not an antiSMASH run, whose hits read from antiSMASH's JSON carry `upstream:antiSMASH@<version>`. Both carry the same fields ([`docs/data_dictionary.md` §5](data_dictionary.md#5-sub-entity-mibighit)).

**Database.** The KnownClusterBlast directory (`proteins.dmnd`, `clusters.txt`) that `download-antismash-databases` installs. An explicit directory is used alone and never replaced by a default: `--mibig-dir`, else `FUNSUITE_MIBIG_DIR` (which the Snakemake `onstart` block sets from the `mibig_blast.database_dir` workflow key, so the pre-flight gate checks that directory; the `mibig_blast` rule also receives it as `--mibig-dir`, and `bgc_consolidation` as its `mibig_db_dir` param, `funsuite consolidate --mibig-dir`). A directory without the database fails the pre-flight, naming it. Without an explicit directory, `~/.funsuite/mibig` and then the antiSMASH database root that `funsuite setup` fills (`third_party/antismash/databases`, or `FUNSUITE_ANTISMASH_DIR`) are searched. Nothing is downloaded. That root lies outside every environment, so the `funsuite-mibig-blast` environment, which has no antiSMASH, finds it too. Each location may be the version directory itself or an antiSMASH `--databases` root, in which case the newest `knownclusterblast/<X.Y>` is used, as antiSMASH does. The version is recorded in every hit as `data_version`. DIAMOND comes from the `funsuite-mibig-blast` environment (`workflow/envs/mibig_blast.yaml`), named by `FUNSUITE_MIBIG_BLAST_ENV` wherever FunSuite runs; the root environment carries no DIAMOND.

**Search.** `diamond blastp --compress 0 --max-target-seqs 10000 --evalue 1e-05 --outfmt 6 --ignore-warnings`, with `--threads` from `--cpus`. A missing `diamond` is an error; there is no NCBI blastp fallback, since another aligner would find other hits.

**Scoring.** `clusters.txt` columns are `accession, description, cluster_label, type, tags, proteins`: `tags` lists the reference locus tags that DIAMOND subjects name, `proteins` the protein ids. Subject ids read `ACCESSION|cN|start-end|strand|locus_tag|annotation|name`, with an optional `linearised<start>-<end>` field that shifts the later fields by one (`no_locus_tag` takes the name instead). Then, per candidate BGC:

1. Of several DIAMOND rows for one query/subject pair, only the first is kept; it counts if its identity, rounded to an integer, is above 45 and its alignment covers more than 40 % of the query.
2. Per reference cluster, each query gene hitting a reference gene listed in `tags` is a hit; `blast_score` sums the rounded bit scores of the scored pairs, `core_gene_hits` counts the hits on the tool's own core genes, and
   $$\text{similarity} = \left\lfloor 100 \times \frac{N_{\text{reference genes hit}}}{N_{\text{tags}}} \right\rfloor$$
3. `synteny_score` walks the scored pairs in order: two consecutive pairs whose query and reference positions both step by the same distance (< 2) add 1, and 1 more if either is a core gene; each query and each reference gene is scored once. Query positions count only the query genes with a hit.
4. $$\text{score} = \text{hits} + \text{core\_bonus} + \text{core\_gene\_hits} + \text{synteny\_score}, \qquad \text{core\_bonus} = 3 \text{ if core\_gene\_hits} > 0$$
5. A reference is kept only with more than one hit on two different reference genes, unless it holds a single protein. References are ranked by `(score, blast_score)`, highest first; ties keep the order in which DIAMOND first reported them.

*Example* (the gliotoxin region of *A. fumigatus* Af293, `tests/fixtures/mibig/`): BGC0002162.3 is hit by 2 query genes, one of them core, adjacent in both clusters: `score` = 2 + 3 + 1 + 2 = 8 and `similarity` = ⌊100 × 2/2⌋ = 100. BGC0001609.4 has 7 hits but no core gene and no synteny: `score` = 7, so it ranks third, behind BGC0002272.2 (8).

**Verification.** On the same DIAMOND hits the scores equal antiSMASH's. `tests/test_mibig_blast.py` compares the gliotoxin region with antiSMASH 8.0.4's own recorded ranking (all 10 references, every score part and every scored pair) and runs antiSMASH's own functions on that region and on synthetic edge cases. Run end to end on all 44 antiSMASH regions of Af293 (GCF_000002655.1), with real DIAMOND 2.2.6 and KnownClusterBlast 4.0, it reproduced antiSMASH's ranking for every region. The one input that can differ from an antiSMASH run is the core-gene list of a non-antiSMASH tool, which is that tool's own call.

### 5.1 Reading a search that found nothing (T109)

`search.diagnostics` in `<sample>_mibig_blast.json` (the block is produced by `mibig_blast.mibig_search_diagnostics`; the scoring functions only count while they rank, they do not change the ranking):

| Field | Meaning |
| :--- | :--- |
| `outcome` | Where the search ended: `nothing_queried` (no protein was sent to DIAMOND), `diamond_returned_no_rows`, `all_rows_filtered` (rows, but none passes the identity/coverage thresholds), `all_references_dropped` (rows passed, but no reference passed the hit-count and subject rules), `ranked`, or `not_recorded` (the search was reused from a summary written before T109) |
| `thresholds` | The values in force: `evalue`, `max_target_seqs`, `min_perc_identity_exclusive` (45), `min_seq_coverage_exclusive` (40.0), `min_query_hits_multi_gene_reference` (2), `min_query_protein_length` (10) and `reference_hits_kept_per_bgc` (10), read from the constants the code uses |
| `bgcs` | `seen`; `skipped_parser_hit` (`count`, `ids`: a BGC whose tool already set a MIBiG `mibig_top_hit`, i.e. antiSMASH's own KnownClusterBlast hit, is not searched; a FunBGCeX BGC is never one, T134); `no_query_proteins` (`count`, `ids`); `searched`; `ranked` (BGCs that received a ranking) |
| `query_proteins` | `queried` (proteins sent to DIAMOND) and `dropped_no_translation`, `dropped_too_short`, `dropped_duplicate_name` (counted over every source tried for a BGC) |
| `diamond` | `status` (`ran`, `nothing_queried`, `not_recorded`) and, when `ran`: `raw_rows`; `queries_with_raw_rows`; `duplicate_rows` (a repeated query/subject pair: only the first row counts, before filtering); `removed_by_identity`, `removed_by_coverage`, `removed_by_both`; `rows_kept`; `queries_with_rows_kept`; `references_with_rows`; the references dropped by rule (`references_dropped_no_scored_pairing`, `references_dropped_single_query_hit`, `references_dropped_subject_rule`); `references_ranked`. Rows add up: `raw_rows` = `duplicate_rows` + the three `removed_by_*` + `rows_kept`, and `references_with_rows` = the three `references_dropped_*` + `references_ranked` |
| `per_bgc` | One row per BGC: `bgc_key`, `tool`, `scaffold`, `start`, `end`, `status` (`searched`, `skipped_parser_hit`, `no_query_proteins`), `parser_hit_accession`, `protein_source` (`region_gbk`, `assembly`, `gene_annotations`), `query_proteins`, the three `dropped_*` counts and its own `diamond` counts (`null` for a BGC that was not searched) |

Query proteins are all the CDS of each raw, pre-merge BGC: from the region's own GenBank file (antiSMASH), else the CDS of the assembly that overlap the span, else the BGC's `gene_annotations`; a CDS without `/translation` is translated to the first stop; proteins shorter than 10 aa are dropped.

**Is "0 MIBiG hits" on Af293 expected? It was, under the rules of T109, and the number hid a gap that T134 closed.** Measured on 2026-09-30 on *A. fumigatus* Af293 (`GCF_000002655.1`), real DIAMOND 2.2.6, KnownClusterBlast 4.0, E-value 1e-5, tools run for real: antiSMASH 8.0.4 (`--annotation-profile minimal`, which does not run KnownClusterBlast, so its 44 regions carry no hit of their own), FunBGCeX 1.0.1 (57 BGCs) and icsbgc `--skip-cassis` (4 anchors).

| Sample | BGCs seen | Skipped (parser hit) | Searched | Proteins | DIAMOND rows | Removed: identity / coverage / both | Rows kept | References with a row | Dropped: single query hit | Ranked |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| FunBGCeX + icsbgc (the T62 sample) | 61 | 43 | 18 | 51 | 4 318 | 1 060 / 2 / 3 246 | 10 | 10 | 10 | **0** |
| antiSMASH + FunBGCeX + icsbgc | 105 | 43 | 62 | 952 | 59 969 | 31 189 / 96 / 27 983 | 701 | 412 | 290 | 122 (25 BGCs) |
| **After T134:** FunBGCeX + icsbgc | 61 | **0** | 61 | 461 | 55 164 | | 631 | 350 | | **119 (27 BGCs)** |
| **After T134:** antiSMASH + FunBGCeX + icsbgc | 105 | **0** | 105 | 1 362 | 110 815 | 59 587 / 171 / 49 735 | 1 322 | 752 | 511 | **241 (52 BGCs)** |

- **What was queried in the 0-hit sample.** 14 FunBGCeX BGCs (1 to 8 proteins each, 47 in all, read from the assembly) and 4 icsbgc anchors (one protein each). The other 43 FunBGCeX BGCs were not searched: FunBGCeX had already set a "Similar BGC" on them.
- **What DIAMOND returned.** 4 318 rows for 30 of the 51 proteins (two BGCs account for 4 128 of them: 2 290 rows for 8 proteins and 1 838 for 5, none of which passes the thresholds). DIAMOND itself answered; nothing was lost before the filters.
- **Which filter removed them.** Identity > 45 % removed almost everything (4 306 of 4 318 rows fail it, 3 246 of them coverage too); 10 rows from 2 proteins passed. Those 10 rows hit 10 different multi-protein references, each with one query protein, so all 10 were dropped by "a reference needs more than one query hit" (`references_dropped_single_query_hit`). With BGCs of 1 to 8 proteins, most of them without a close MIBiG homologue, two proteins of one BGC matching the same reference above 45 % identity and 40 % coverage is rare.
- **It is what antiSMASH's algorithm gives.** The same raw rows were scored with antiSMASH 8.0.4's own `parse_all_clusters` and `score_clusterblast_output` (run in the `funsuite-antismash` environment, the harness of `tests/test_mibig_blast.py`): 0 ranked BGCs for the FunBGCeX rows and for the icsbgc rows, and 25 of the 44 antiSMASH regions, with identical scores in every part. FunSuite's TSV and JSON `bgcs` are identical to those of the code before T109 on both samples. No defect in the search or its filters.
- **The gap (closed by T134, decision 25).** The 43 skipped FunBGCeX BGCs carried `FBGC#####` (41) or `FPROT#####` (2) accessions: FunBGCeX's "Similar BGC" is an entry of the FunBGCs database (its HTML report links every one to `staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/<id>.html`), not of MIBiG, yet the parser stored it as `mibig_top_hit` and the search treated it as "already has a MIBiG hit". Searched anyway (a scratch run that cleared those hits), 27 of the 43 received a MIBiG ranking, for example BGC11 (fumigaclavine C, BGC0000811.3, similarity 100), BGC16 (hexadehydroastechrome, BGC0000372.5, 100) and BGC48 (pyripyropene A, BGC0000129.3, 100).
- **After T134** (the same real FunBGCeX + icsbgc inputs, real DIAMOND, `funsuite mibig-blast`): the parser writes the entry into `funbgcs_similar_bgc` and leaves `mibig_top_hit` empty, so all 61 BGCs are searched (461 proteins, 55 164 DIAMOND rows, 631 kept), `bgcs.skipped_parser_hit.count` is 0 and **27 BGCs are ranked** (119 references), the 27 of the scratch run; with antiSMASH's 44 regions in the sample the 25 regions of before are still ranked and the total is 52 BGCs (241 references). After a consolidation of the FunBGCeX + icsbgc sample (57 BGCs), 27 BGCs hold a MIBiG `mibig_top_hit`, 30 hold none, and all 43 FunBGCs entries are in `funbgcs_similar_bgc` with the accession, metabolite, score and `method` FunBGCeX wrote (27 BGCs have both a MIBiG hit and a FunBGCs entry, 16 only the entry). The web app and Step 3 read them as such (dictionary §5.A): the dashboard's novelty count is `30 with no MIBiG hit` instead of 14, because a FunBGCs entry is no longer a MIBiG hit, and each entry is shown beside the MIBiG hit. A report written before T134 still loads: its FunBGCs-shaped `mibig_top_hit` is read as the FunBGCs entry it is (not rewritten); consolidating the sample again gives the new layout.

---

## 6. Output Files Specification

All Step 1 consolidated outputs are saved in `results/<sample>/consolidated/`:

| File | Format | Purpose |
| --- | --- | --- |
| `fungi_bgc_consolidated.json` | JSON | Validated Pydantic database with full cluster and gene models |
| `fungi_bgc_consolidated.tsv` | TSV | Tabular summary: cluster IDs, classes, tiers, GCFs, MIBiG hit (`top_mibig_hit`), FunBGCeX's FunBGCs entry (`funbgcs_similar_bgc`, T134), mobilome |
| `fungi_bgc_consolidated.gff3` | GFF3 | Standard GFF3 tracks with `gene_cluster` parents and enriched `CDS` children |
| `fungi_bgc_consolidated.gbk` | GenBank | Full genomic assembly augmented with `region` and `cand_cluster` features |
| `<sample>_mibig_blast.tsv` / `.json` | TSV / JSON | The MIBiG search behind the consolidated hits (§2.2, T98): top hit per BGC (TSV) and every ranking with the `search` record (with its `diagnostics`, §5.1) and `reused_from` (JSON). Absent with `--skip-mibig-blast` |
| `clusters/<sample>_BGCxxx.gbk` | GenBank | Regional GenBank record per consensus BGC, the CoreFinder input: every CDS carries a genuine `/translation` (declared upstream or derived from the sequence with exon order and `/codon_start` honoured); CDS without one are dropped and listed in `COMMENT`. Written only when CoreFinder runs inside the consolidation (`--run-corefinder`). The DEFINITION names the BGC (`Consolidated BGC <id> on <scaffold>:<start>-<end> (<class>, <tier> tier)`), which is how Step 3 accepts a file as that BGC's region (T108). `clusters/` and `clusters_excluded/` are consolidation's own: an export removes the `*.gbk` files an earlier one left directly in them (ids are renumbered on every run), so they hold exactly the last export; nothing else in them or outside them is touched |
| `clusters_excluded/<sample>_BGCxxx.gbk` | GenBank | BGCs that cannot feed CoreFinder/BiG-SCAPE: scaffold sequence missing (all-`N` `/note="synthetic placeholder: …"` record, CDS `/pseudo`) or no translatable CDS. Inspection only |

**Failure behaviour.** A consolidation error (MIBiG search, BiG-SCAPE, a tool-output parser) fails the run; it never ends as a warning.

- `funsuite consolidate` and the `bgc_consolidation` rule raise it directly.
- `funsuite mine` (`discover_bgcs(consolidate=True)`) reports it, still consolidates any other genome of the call, then raises one `RuntimeError` naming every failed sample and its message.
- The web job ends `failed` with that message and never starts Step 2. It carries into Steps 2–4 only `results/<sample>/consolidated/fungi_bgc_consolidated.json` written by its own Step 1: when that file is missing or unchanged after consolidation, the job fails instead of loading an older run's dataset for the same sample or another sample's. Older files stay on disk untouched.

---

## 7. Interactive FungiBGC-View Visualizer

Launch the web visualizer directly from the CLI:

```bash
# Launch visualizer for a specific sample
funsuite view results/GCA_014839625.1

# Or specify custom port
funsuite view results/GCA_014839625.1 --port 9000
```

### Dashboard Features:
1. **Header Banner & Taxonomy Badge**: Displays sample accession, organism, strain, and taxonomic hierarchy.
2. **Multi-Track Synteny Canvas**:
   - **Track 1**: Query BGC consensus genes colored by role (biosynthetic, tailoring, transport, regulator) with fitted locus tags.
   - **Track 2**: Top MIBiG reference cluster showing synteny ribbons between homologous genes with identity percentages. FunBGCeX's own "Similar BGC" (an entry of the FunBGCs database, T134) is a separate card under it, linked to its FunBGCs page and labelled "not a MIBiG hit"; the dashboard's, the explorer's and the network's novelty count is "no MIBiG hit" (`web/src/utils/novelty.ts`), so a BGC with only a FunBGCs entry counts as a novel candidate and shows the entry beside that label.
3. **Consolidated Gene Table**:
   - Columns: Locus Tag, Role, Coordinates, Product, **KEGG**, **Orthology (EggNOG + BUSCO)**, **GO Terms**, **PFAM**, **InterPro**, **Features & Topology** (Secreted signal peptides, TransMembrane helices, EC, CAZy, COG).
   - Interactive external links to KEGG, UniProt, OrthoDB, AmiGO 2, and InterPro.
4. **BiG-SCAPE GCF Network Graph** (`#/gcf-network`):
   - The Gene Cluster Families of the consolidation's BiG-SCAPE run (`gcf_id`), one halo per family, in orbit or grid layout; singletons (`gcf_id: null`) are not drawn.
   - Edges are the run's own distances (`metadata.bigscape.edges`, data dictionary §1.A-B): record pairs collapsed to one edge per pair of consolidated BGCs, keeping the smallest distance; a dashed edge joins BGCs of two different families. Nothing is drawn where BiG-SCAPE recorded no pair, and the page says so (T64).
   - The caption reads the run's `cutoff` with BiG-SCAPE's `distance < cutoff` rule, and shows no cutoff when the run recorded none.
5. **Detailed Gene Inspector Card**: Deep breakdown of domain architectures, EC reactions, signal peptides, transmembrane topology, and pathway memberships for any selected gene.

---

## 8. CLI Reference

Every CPU-bound command takes `--cpus N` (`--threads` for `funsuite starfish`), and its default is every available CPU (T100: `os.sched_getaffinity` and cgroup quotas honoured); the value reaches the tool's own parallelism option (antiSMASH `--cpus`, f-BGM `--n_thread_hmmer`/`--n_thread_augustus`, `cassis.pl --num-cpus`, InterProScan `--max-workers`, starfish `-T`/`--cpu`, DIAMOND `--threads`, BiG-SCAPE `--cores`) or the OpenMP/BLAS pools of the torch-based tools (f-BGM, CoreFinder). FunBGCeX runs one genome per process (`-w 1`, T74) and takes no count. The examples below cap the count explicitly; leave `--cpus` out to use the whole machine. See `config/README.md`, "Threads", for the per-tool table and the memory advice.

```bash
# Run an explicit set of mining tools on a genome folder (CoreFinder is optional, off by default).
# `--tools all` includes `starfish`, which needs the egluckthaler::starfish toolkit env (FUNSUITE_STARFISH_ENV, T79), `smips`, which needs
# InterProScan 6 (installed by `funsuite setup`, needs a container engine; or --smips-interproscan-tsv), and `cassis`, which needs
# anchor genes (--cassis-anchor) and MEME 4.12.0 (FUNSUITE_MEME_DIR); a missing piece fails after pre-flight.
# `icsbgc` delimits its PF05141 anchors with cassis.pl too (same MEME location, --cassis-meme-bin-dir);
# --icsbgc-skip-cassis runs its anchor scan alone; --icsbgc-evalue is its PF05141 threshold (default 1e-4, as
# `funsuite icsbgc --evalue`; T104).
funsuite mine data/genomes/GCA_014839625.1 --tools antismash,fbgm,funbgcex,icsbgc

# icsbgc alone: PF05141 anchor scan, then the upstream cassis.pl around every anchor (funsuite-icsbgc env,
# FUNSUITE_MEME_DIR or --meme-bin-dir pointing at the funsuite-meme bin/); --skip-cassis for the scan alone.
funsuite icsbgc data/genomes/NC_007198.1 --output-dir results --cpus 8

# CASSIS alone: the upstream cassis.pl around one or more anchor genes (locus tags of the annotation), 2 CPUs.
# Runs from any funsuite env: the perl of funsuite-cassis through FUNSUITE_CASSIS_ENV and MEME 4.12.0 through
# FUNSUITE_MEME_DIR (or --meme-bin-dir), both stored by `funsuite setup`.
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchor AFUA_6G09660 --cpus 2

# SMIPS alone: InterProScan 6 on the proteome, then the upstream smips.pl (perl 5.22, Nextflow 26.04.3 and
# Java 17 of funsuite-smips through FUNSUITE_SMIPS_ENV; plus Docker, Podman, Apptainer or SingularityCE on the
# host). The install that
# `funsuite setup` made in third_party/interproscan-6.0.2.2/ is found without a flag; --interproscan (or
# FUNSUITE_INTERPROSCAN_DIR) names another install made by `funsuite setup`. --cpus is --max-workers.
funsuite smips data/genomes/NC_007199.1 --output-dir results --cpus 8
# ... or smips.pl on an InterProScan TSV computed elsewhere for the same proteins (no InterProScan needed)
funsuite smips data/genomes/NC_007199.1 --output-dir results --interproscan-tsv tests/fixtures/smips/NC_007199.1_interproscan.tsv
# SMIPS anchors -> CASSIS: the wrapper lists the anchor genes smips2cassis.pl would forward
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchors-from-smips --cpus 8
# ... or both in one run, from the root env (the two perl stacks cannot share an env): smips runs first
funsuite mine data/genomes/NC_007199.1 --tools smips,cassis --cassis-anchors-from-smips --cpus 8

# starfish alone: candidate Starship captains, their family hmmsearch and sketch neighbourhoods in one
# genome; no element boundaries. The egluckthaler::starfish 1.1.0 package lives in the helper env
# workflow/envs/starfish_toolkit.yaml (on macOS, where the package has no build, starfish_toolkit_macos.yaml
# replays its recipe on the same commit); FUNSUITE_STARFISH_ENV names it (prefix or bin/), and the wrapper
# puts its bin/ first on PATH for every chain command (T79).
funsuite setup --tools starfish     # creates the toolkit env and stores FUNSUITE_STARFISH_ENV
funsuite starfish data/genomes/GCF_000002655.1 --output-dir results --threads 8 --sketch-merge-bp 10000
jq '.toolkit, .scope, .element_finder, .candidate_captains' results/GCF_000002655.1/starfish/funsuite_starfish_run.json
# ... or inside `mine` (threads from --cpus)
funsuite mine data/genomes/GCF_000002655.1 --tools antismash,starfish --cpus 8 --starfish-sketch-merge-bp 10000
# ... or the Snakemake rule `starfish_mining` (the variable survives its adapter's PATH rebuild)
snakemake results/GCF_000002655.1/starfish --use-conda --cores 8 --configfile config/config.yaml

# Enable optional CoreFinder post-consolidation analysis
funsuite mine data/genomes/GCA_014839625.1 --tools antismash,funbgcex,icsbgc --run-corefinder
# or:
funsuite mine data/genomes/GCA_014839625.1 --tools antismash,funbgcex,corefinder

# Run specific mining tools
funsuite mine data/genomes/GCA_014839625.1 --tools antismash,fbgm,funbgcex

# Run antiSMASH on its own. This single-tool command runs the tool only: it does not
# consolidate, and therefore does not run MIBiG BLAST or BiG-SCAPE either. Use
# `funsuite mine` or `funsuite consolidate` for the consensus merge.
funsuite antismash data/genomes/GCA_014839625.1 \
  --output-dir results --cpus 8 --annotation-profile comprehensive

# MIBiG DIAMOND search (antiSMASH KnownClusterBlast scoring) on its own: writes only
# NC_007199.1_mibig_blast.tsv/.json into --output-dir (default <sample>/mibig_blast), no consolidated/
# set; --mibig-dir names the KnownClusterBlast database (used alone), default the antiSMASH databases
# `funsuite setup` downloaded. A MIBiG error exits non-zero.
funsuite mibig-blast results/NC_007199.1 --output-dir results/NC_007199.1/mibig_blast --cpus 4

# Search only the predictions of these tool directories of the sample (what the mibig_blast rule does with the
# directories it declares, T148): a leftover results/NC_007199.1/icsbgc/ of an earlier run is not searched. Without
# --only every tool directory present is read. A directory that does not exist is an error; the names are
# recorded in search.only of the summary
funsuite mibig-blast results/NC_007199.1 --only antismash,funbgcex --cpus 4

# Consolidation then reuses that summary when it records the same search (same database, E-value
# and predictions), writes its own under consolidated/ and never touches mibig_blast/ (T98)
funsuite consolidate results/NC_007199.1 --mibig-dir third_party/antismash/databases --skip-bigscape

# Re-run consolidation on existing mining tool outputs (CoreFinder off by default)
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff

# Re-run consolidation with optional CoreFinder
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff \
  --run-corefinder

# Fast re-consolidation (skipping re-BLAST, re-clustering, and CoreFinder)
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff \
  --skip-bigscape --skip-corefinder --skip-mibig-blast

# Read only these tool directories of the sample (what the bgc_consolidation rule does with the directories
# it declares, T146): a leftover results/GCA_014839625.1/icsbgc/ of an earlier run is not read. Without
# --only every tool directory present is read. A directory that does not exist is an error; the names are
# recorded in metadata.only of the report
funsuite consolidate results/GCA_014839625.1 --only antismash,funbgcex \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff

# Consolidation with 8 cores for its BiG-SCAPE run and DIAMOND search (default 4; `funsuite mine
# --cpus` and the web job's CPUs reach them too) and a 12 h limit for everything it runs (T88)
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff --cpus 8 --timeout-min 720

# Time limits (T88): every command that runs an external program takes --timeout-min (minutes; defaults
# in src/funsuite_bgc_np/defaults.py, the `timeouts:` section of config/config.yaml for Snakemake).
# Past it the program and every process it started are killed and the command fails naming the limit.
funsuite antismash data/genomes/GCA_014839625.1 --output-dir results --cpus 8 --timeout-min 4320

# Launch interactive web platform & discovery studio
funsuite server
# or specify results directory and port:
funsuite server results/GCA_014839625.1 --port 8000
```

In the web launcher, SMIPS and CASSIS (T70) are selectable when the server's own pre-flight passes
(`GET /api/tools/availability`: `check_tool_health("cassis")`; for SMIPS both routes, the server's
InterProScan and `smips.pl` alone for an uploaded TSV), and start only with their inputs: SMIPS on the
server's InterProScan or on an InterProScan TSV uploaded for the staged genome
(`POST /api/upload/interproscan-tsv?sample=<staged sample>`, stored in `<upload dir>/.launcher_inputs/`,
never in the genome folder), CASSIS on the anchors SMIPS lists in the same run or on typed anchor IDs.
The job's Step 1 pre-flight matches the CLI: `smips` on a TSV is verified by `prepare_smips` without
InterProScan, and CASSIS without an anchor source fails before any tool runs. icsBGC (selected by
default) has an explicit **Anchor scan only (no cassis.pl)** toggle (T71), off by default and sent as
the JSON boolean `icsbgc_skip_cassis`: with it the job verifies only the PF05141 assets
(`prepare_icsbgc(skip_cassis=True)`, as `funsuite mine --icsbgc-skip-cassis`) and every locus keeps
`boundary_method = not_computed`; without it `check_tool_health("icsbgc")`, which requires the CASSIS
stack, gates the job, and the launcher blocks the start when `GET /api/tools/availability` reports that
mode not ready (`icsbgc.delimit_ready` / `icsbgc.anchor_scan_ready`). The icsBGC progress card counts
the loci of `<sample>_ics_summary.json` per `boundary_method`, and the Tool Consensus Matrix labels each
evidence `Delimited` (with its `boundary_method`) or `Not computed` (the anchor gene alone).
`POST /api/pipeline/start` refuses any field that names a tool location or a server path
(`smips_interproscan`, `interproscan_tsv`, `cassis_anchors_file`, `cassis_meme_bin_dir`,
`icsbgc_meme_bin_dir`, ...): InterProScan, MEME and the perl environments come only from the server's
installation. Its `input_folder` must be a genome that `POST /api/upload` staged
and its `sample_name` a plain name (T61; the README's web-platform **Security** notes list every guard).

---

## 9. Mandatory Setup & Runtime Verification

In strict accordance with project rules:
- **All downloads and configurations occur during `funsuite setup`**.
- At runtime, FunSuite performs strictly **pre-flight verification** without initiating background downloads.
- If any required model weights, database files, or binary executables are missing, FunSuite fails upfront with actionable diagnostics instructing the user to run `funsuite setup`.

The gate is `check_tool_health` (`src/funsuite_bgc_np/setup_tools.py`), shared by `funsuite setup --check-only`, every CLI command, the web runner (before each step) and the Snakemake `onstart` pre-flight. A tool reports `ready` only with its real binaries, packages and weights present:

| Tool / step name | Ready only when |
|---|---|
| `starfish` | `starfish`, `metaeuk`, `hmmsearch` and `bedtools` (what `starfish annotate` checks for, `main/annotate:85`; all from the `egluckthaler::starfish` 1.1.0 package on linux-64, or from its recipe replayed on macOS) in the helper env named by `FUNSUITE_STARFISH_ENV` (`workflow/envs/starfish_toolkit.yaml`, `starfish_toolkit_macos.yaml` on macOS; all four must be there, `PATH` is not searched and a missing one names the variable), else on `PATH` + `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa` + `biopython`. `cnef` (only `flank`) and `blastn` (only `insert`/`extend`) are not checked: those commands are out of the single-genome scope |
| `cassis` | `perl` loading every module `cassis.pl` / `cassis_meme.pl` import (`workflow/envs/cassis.yaml` + `cassis.post-deploy.sh`; the perl of the env `FUNSUITE_CASSIS_ENV` names when set, strictly, else the one on `PATH`) + the clone with both scripts + `meme` and `fimo` (MEME Suite 4.12.0, `workflow/envs/meme.yaml`, on `PATH` or in `FUNSUITE_MEME_DIR`) + `biopython` |
| `smips` | `perl` < 5.24 loading every module `smips.pl` imports and compiling it (`perl -c`; `workflow/envs/smips.yaml` + `smips.post-deploy.sh`; with `nextflow`, from the env `FUNSUITE_SMIPS_ENV` names when set, strictly, else from `PATH`) + the clone `third_party/smips/smips.pl` + `biopython` + InterProScan 6 (T80): the install (`--interproscan` / `smips.interproscan`, then `FUNSUITE_INTERPROSCAN_DIR`, then `third_party/interproscan-6.0.2.2/`) at pipeline release **6.0.2.2**, every data directory the pipeline would otherwise download for the requested member databases (`data/interpro/110.0/databases.json`, then `<db>/<version>/` of PROSITE-patterns, SUPERFAMILY, Pfam, SMART, NCBIFAM), every member-tool image present in the container engine `funsuite setup` used, and `nextflow` >= 25.10.4 whose launcher accepts the Java on the host (Nextflow 26.04.3 + openjdk 17 in `workflow/envs/smips.yaml`). A member database outside the installed set is refused. Without a container engine `funsuite setup` downloads nothing and reports it. `funsuite smips --interproscan-tsv <file>` (or `smips.interproscan_tsv`) needs no InterProScan, Nextflow or container engine: its pre-flight verifies perl, the clone and the TSV instead |
| `icsbgc` | setup assets (`PF05141.hmm`, `pfam_biosynthetic.txt` downloaded at a pinned commit and sha256-checked, T65) + packages (`pyhmmer`, `biopython`, `pandas`, `numpy`) + the CASSIS stack of the `cassis` row (`workflow/envs/icsbgc.yaml` + `icsbgc.post-deploy.sh`; `meme`/`fimo` via `FUNSUITE_MEME_DIR` / `--meme-bin-dir`), because `cassis.pl` delimits every anchor (T36); `hmmpress` is reported, not required. `funsuite icsbgc --skip-cassis` (`icsbgc.skip_cassis: true`, honoured by the `onstart` gate) needs only the assets and packages and leaves `boundary_method = not_computed` |
| `funbgcex` | `diamond`, `hmmscan`, `hmmfetch`, `hmmpress` in the `bin/` of the env `FUNSUITE_FUNBGCEX_ENV` names (`funsuite-funbgcex`, `workflow/envs/funbgcex.yaml`; strictly, else on `PATH`) + probed in that env's interpreter: `funbgcex` exactly 1.0.1 with every requirement it declares met, `biopython`, `pandas`, `natsort`, `tensorflow`, the funsuite package (its launcher) and the wheel's `funbgcex/data` files (T86) |
| `corefinder` | probed in the interpreter of the env `FUNSUITE_COREFINDER_ENV` names (`funsuite-corefinder`, `workflow/envs/corefinder.yaml`; else the running one): `torch`, `transformers` < 5, `huggingface_hub`, `tqdm`, `biopython`, `pandas`, `setuptools<81` and the funsuite package (its driver) (T86) + the clone `third_party/corefinder/source/main.py`, the classifier checkpoint and the ESM-2 snapshot |
| `mibig_blast` | `diamond` binary + `proteins.dmnd` / `clusters.txt` (`blastp` is reported, not sufficient) |
| `stachelhaus_nn` | the Stachelhaus-NN A-domain reference table `funsuite setup` downloads, `third_party/stachelhaus_nn/adomain_context_training_data.tsv` (or `FUNSUITE_STACHELHAUS_NN_DIR`), with the pinned sha256 (MASPR's table at `bf975f7`, 2293 rows) and 21 fields per row; no packages or weights |
| `maspr` | upstream clone `third_party/maspr/` (or `FUNSUITE_MASPR_DIR`) at the pinned commit, `maspr_model.pt`, the platform `aden_predict` binary, ESM-2 650M in the torch hub cache, and the `funsuite-maspr` helper env (`FUNSUITE_MASPR_ENV`) whose packages are probed there (T37) |
| `raichu` | `raichu`, `pikachu-chem`, `timeout-decorator` packages |
| `bgc_mac_map` | BGC-MAC / BGC-MAP checkpoints, ESM-2 650M weights, packages |
| `structure` (Step 2) | `stachelhaus_nn` + `raichu` + `bgc_mac_map` (ensemble engine); `step2.engine: maspr` gates `maspr` alone |
| `classify` (Step 3) | `bgc_mac_map` |
| `bioactivity` (Step 4) | `pikachu-chem` package |
| `consolidate` | `biopython`, `pydantic` packages |

- **Containerized rules (T81, T103).** With `use_container: true` and an image in `containers:` for `starfish` (the only tool with a container route since T103: `cassis` and `icsbgc` always run from their conda envs, and a `containers.cassis` / `containers.icsbgc` entry stops the workflow at parse time), the Snakemake `onstart` gate splits starfish's row in two. The host part is checked with `check_tool_health("starfish", host_only=True)`: the assets (the starfish HMMs) and the packages of the environment Snakemake runs in. The image part is checked by `check_image_health`, which runs the local `.sif` once as Snakemake runs the job (`apptainer exec --home <workdir> <--apptainer-args> <image> sh -c <probe>`, or `singularity`), with the environment the job inherits: `starfish`, `metaeuk`, `hmmsearch` and `bedtools` in `$FUNSUITE_STARFISH_ENV/bin` (the image must export it, as `starfish.def` does). Nothing is pulled or built. A `docker://` entry or a missing `.sif` stops the workflow when it is parsed (dry runs too); no `apptainer`/`singularity` on the host, an image that does not start or lacks a program, and `use_container: true` without `--use-apptainer` stop it in `onstart`. The host's own toolkit is never checked in place of the image. The image built from `workflow/containers/starfish.def` is unverified pending a Linux host with Apptainer (README, "Container for starfish").
- `funsuite setup` (installation) runs in the root env, which holds no third-party tool: neither antiSMASH, DIAMOND, BiG-SCAPE, f-BGM, FunBGCeX and CoreFinder, nor the `cassis.pl` / `smips.pl` Perl modules and MEME 4.12.0. It follows the dependency graph `SETUP_STEPS` (`src/funsuite_bgc_np/setup_tools.py`): it creates the tool environments first (`funsuite-antismash`, `funsuite-mibig-blast`, `funsuite-bigscape`, `funsuite-fbgm`, `funsuite-funbgcex`, `funsuite-corefinder`, `funsuite-meme`, `funsuite-cassis`, `funsuite-icsbgc`, `funsuite-smips`, ... with their post-deploy scripts, the variables that locate them such as `FUNSUITE_ANTISMASH_ENV`, `FUNSUITE_FUNBGCEX_ENV`, `FUNSUITE_COREFINDER_ENV`, `FUNSUITE_CASSIS_ENV`, `FUNSUITE_SMIPS_ENV` and `FUNSUITE_MEME_DIR` stored in them), installs the assets in dependency order (`cassis`, which clones CASSIS, before `icsbgc`, which requires it; `antismash` before the tools that read its Pfam-A.hmm), pre-builds Snakemake's rule environments and checks every tool inside the environment it runs in. On Apple silicon `funsuite-meme`, `funsuite-smips`, `funsuite-antismash` and `funsuite-starfish-toolkit` (and the rule environments of `antismash.yaml` and `smips.yaml`) are built for osx-64 and run under Rosetta 2, because a pinned package (MEME 4.12.0, perl < 5.24, antiSMASH's `nrpys`, the starfish package's pins) has no working osx-arm64 build. An environment built from an earlier version of its spec, or for the wrong platform, is rebuilt. A failed tool blocks only the tools that require it; setup ends with a summary and exits 1 when anything is not ready (README, “What `funsuite setup` does”).
- Unknown names in the `tools:` lists of `config/config.yaml` abort the pre-flight.
- Python packages come from the base `funsuite-bgc-np` package plus the extras declared in `pyproject.toml`: `ml` (f-BGM, BGC-MAC/MAP; only in `workflow/envs/fbgm.yaml` and `workflow/envs/bgc_mac_map.yaml`, never in the root environment), `bgcmac` (BGC-MAC/MAP, only in `workflow/envs/bgc_mac_map.yaml`, T85), `corefinder` (CoreFinder, pinned to the upstream transformers 4.41.2 freeze and installed only by `workflow/envs/corefinder.yaml`), `structure` (RAIChU / PIKAChU) and `web` (f-BGM plots). Each `workflow/envs/<tool>.yaml` installs `-e ../..` with the extra its rule needs, so `funsuite <tool>` resolves inside the rule's env (README, “Optional dependency groups”).
- A Step 1 tool module that fails to import is recorded as `tool_unavailable` (`funsuite_bgc_np.mining.TOOL_UNAVAILABLE`); `funsuite mine --tools all` and the web runner refuse to run a silently shorter list, and an explicit request for that tool fails with the recorded import error.
- `mining.discover_bgcs` (`funsuite mine`, the web runner) hands one set of options to every Step 1 tool; each tool picks the ones it names (`BaseTool.run_options`: the `_ICSBGC_KWARG_MAP` / `_CASSIS_KWARG_MAP` / `_SMIPS_KWARG_MAP` keys, `STARFISH_RUN_OPTIONS`, and the parameters of `run_antismash`, `run_fbgm` and `run_funbgcex`) and the consolidation the ones `consolidate_sample` names (`CONSOLIDATE_SAMPLE_OPTIONS`, T97). A key that none of them takes, or one `discover_bgcs` sets itself (`log_file`, `assembly_path`, ...), is a `TypeError` raised before any tool runs, naming the key and the closest valid option (T104). Every tool's set includes `timeout_min` (the icsbgc, CASSIS, SMIPS and starfish maps dropped it before T104). The consolidation switches are resolved once: `run_<stage>` or `skip_<stage>` for `mibig_blast`, `bigscape` and `corefinder`, or both when they agree (contradicting values are a `ValueError`), so `consolidate_sample` receives each keyword once. Before T104, `funsuite mine` with consolidation failed with `consolidate_sample() got multiple values for keyword argument 'skip_corefinder'` (it passed both CoreFinder spellings and the T97 filter forwarded the second again).

```bash
conda activate funsuite-bgc-np     # right after `funsuite setup` use: conda deactivate && conda activate funsuite-bgc-np
funsuite setup --check-only        # per-tool ready / NOT ready with the missing items listed
```

