# T280 · Annotation: exports and the reader Steps 3–5 use

**Status:** done (t280-annotation-exports-and-reader, <this commit>; exports (BGC table, GFF3, gene table, one GenBank per BGC) written by the runner from the report alone, every row with the input locus_tag/protein_id and the BGC id; the consolidation's TSV/GFF3/GenBank byte-identical to the base without a summary (NC_007199.1); GenBank slices round-trip through Biopython and clinker 0.0.32 reads all nine (through uvx: clinker is installed nowhere on this host, so the integration test skips without it); one reader, `load_annotation_features`, never waiting or guessing, called by no step: an edge to Steps 4 and 5 is card T349 (decision), the dataset size card T350; no web change, no headless render)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 3 · effort M · depends on: T279 · spec: `docs/bgc_annotate.md` (written by T262) §2

**Order.** After T279; before T281.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Consolidation already exports JSON, TSV, GFF3 and GenBank (`consolidation/etl.py`, `genome_io.export_consolidated_genbank`). Decision 31 puts the annotation summary into the consolidated report; the exports must carry it so clinker, BiG-SCAPE and users see it, and Steps 3–5 read it through one function, never the evidence tables.

## Task card

**T280 · Add the annotation to the consolidated exports and give Steps 3–5 one reader** — M · spec `docs/bgc_annotate.md` (written by T262) §2 —

Files: `src/funsuite_bgc_np/consolidation/etl.py` (TSV columns and GFF3 attributes: role, class, level, integrity), `src/funsuite_bgc_np/consolidation/genome_io.py` (GenBank CDS qualifiers `/fs_role`, `/fs_class`, `/fs_level`, `/fs_integrity`, `/note`; matched by `/locus_tag`, never by position; existing qualifiers unchanged), `src/funsuite_bgc_np/bgc_annotate/export.py` (new: `annotation/tf_family_counts.tsv`, per-BGC tables, `load_annotation_features()`), `docs/data_dictionary.md`, `tests/test_annotation_export.py`.

Do:
0. Every exported row carries the input `locus_tag`/`protein_id` (and BGC id) unchanged.
1. GenBank round-trip with Biopython; a clinker smoke run behind the integration tier.
2. `load_annotation_features()` is the only supported reader for Steps 3–5; document its columns.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_export.py -q
```

Done when: the exports carry the annotation with the input identifiers, the GenBank round-trips, and Steps 3–5 have one documented reader.

Commit: `feat(annotation): export the functional annotation and add the reader for Steps 3 to 5`

## Outcome

Built on `t279-annotation-reconciliation` (`3d71922`, 2026-10-21). Spec `docs/bgc_annotate.md` §2.1 and §2.5, data
dictionary §8.K (new) and §8.I (`metadata.exports`).

- **Exports** (`src/funsuite_bgc_np/bgc_annotate/export.py`, `write_annotation_exports`), written by the runner last in
  every run (from the cache too) into `bgc_annotate/exports/`, staged beside it and moved into place whole, recorded in
  the report's `metadata.exports`; removed when the run has no summary; an export that fails is a step warning,
  `status: failed`, and `funsuite bgc-annotate` exits 1. Made from `bgc_annotate.json` and the BGC Mining report only:
  - `fungi_bgc_annotated.tsv`: the consolidation's BGC table (its 22 columns, CRLF as `csv` writes them) with
    `BGC_ANNOTATION_EXPORT_FIELDS` appended (counts per role and per level, both fractions, tailoring profile, TF and
    TC families, method);
  - `fungi_bgc_annotated.gff3`: the consolidation's GFF3 line for line with `protein_id`, `fs_role`, `fs_class`,
    `fs_subclass`, `fs_level`, `fs_integrity`, `fs_method` and `Note` (the template summary) on each gene's `CDS` line,
    percent-escaped; the `gene_cluster` lines unchanged;
  - `fungi_bgc_annotated_genes.tsv`: the gene table, `sample_id`, `bgc_id`, `locus_tag`, `protein_id` first, then the
    summary (`ANNOTATION_FEATURE_COLUMNS`, the reader's fields);
  - `clusters/<consolidated_id>.gbk`: one GenBank per BGC cut from `consolidated/fungi_bgc_consolidated.gbk` over the
    span **widened to the BGC's genes** (a cut keeps only the features wholly inside it, and 4 of the 9 BGCs of
    NC_007199.1 have an edge gene that overlaps the span in part), the `/fs_*` qualifiers and one more `/note` on each
    gene's CDS, matched by `/locus_tag` (a CDS of the same tag with another `/protein_id` is left alone), every other
    qualifier the consolidation's.
  - `tf_family_counts.tsv` of the card's file list is T276's `tables/transcription_factors.family_counts.*.tsv`, written
    since T276: not duplicated.
- **What is kept, and not** (the size question): the summaries' `context_rows` (1.24 MB of the 2.2 MB report) are in no
  export (they are `evidence/<annotator>.bgc.tsv`; the gene table names each gene's rows by `evidence_ids`); **no
  whole-genome GenBank** is exported (a third copy of the genome: 9.4 MB here, 67 to 105 MB for the three whole genomes
  on the host); the GFF3 carries the summaries at genome coordinates and the per-BGC GenBanks are what clinker and
  BiG-SCAPE read.
- **The consolidation's writers are shared and unchanged without a summary.** `_export_tsv` / `_export_gff3` became
  module functions (`etl.write_consolidated_tsv`, `write_consolidated_gff3`, the methods call them) that add the
  summaries only when the report carries one; `genome_io.export_consolidated_genbank` likewise
  (`annotate_cds_features`). BGC Annotate never writes `consolidated/` (Chemical Structure reads it beside it).
- **The reader** `load_annotation_features(sample_dir) -> AnnotationFeatures` (typed `AnnotationFeature` rows, the gene
  table's columns, and `AnnotationBgcFeature` per BGC without its evidence rows; `gene()`, `for_bgc()`, `bgc()`):
  `available`; `not_available` (no report: BGC Annotate may still be running beside Chemical Structure, or was not run;
  a pre-five-step tree has none); `no_summary`; `stale` (a report of another BGC Mining result: sample, BGC ids or a
  BGC's genes differ); each with its reason and no row, never waiting; an unreadable report raises
  `AnnotationReportError` (a `ReportInputError`). **No step calls it**: Chemical Structure must not (decision 30), and
  Chemical Classification and Bioactivity & Properties have no edge to BGC Annotate in Snakemake or a web job, so a call
  there would read the report or not depending on scheduling. Adding the edge would change decision 30 ("Steps 4 and 5
  keep their inputs"), so it was not added: card **T349** (decision). `tests/test_annotation_export.py` pins that none of
  the three steps' modules reads BGC Annotate's outputs and that no rule after it takes its report.
- **Tests.** `tests/test_annotation_export.py` (27 unit tests + 1 integration): the consolidation's exports without a
  summary, the four exports (prefix equality with the consolidation's files, the values and their absence, escaping,
  input identity, a gene of two BGCs, an isoform, an edge gene, a minus-strand two-exon gene, a note kept on a shared
  gene, Biopython round trip, re-run bytes), the reader's four statuses and errors, the runner and the command (exports
  recorded, removed without a summary, a failed export exits 1), Steps 3-5 and the dictionary; 8 mutants (isoform,
  unwidened span, shared note list, integrity written when not run, TSV columns always, stale read as available,
  exports kept without summary, not_available read as available) each killed. The shared-note mutant is a bug the
  first version had: a feature cut with `record[start:end]` shares its qualifier lists with the record, so appending a
  note wrote it again into the next BGC cut from the same record. `web/src/tests/dataIngestion.test.mjs` gained a T280
  test (the names, the reader's columns in §8.K, the BGC columns appended after the captain ones).
- **Measured** (this host, NC_007199.1, T279's tree cloned, the twelve default annotators from their caches, the
  worktree's code through T278's env wrapper, no network):
  - `funsuite bgc-annotate`: 5.9 s / 0.39 GB (branch, 3 warm runs) against 5.7-6.0 s / 0.36-0.38 GB (base, 3 runs);
    the genes, BGCs, reconciliation version and status byte-identical to T279's report, the tool runs equal but for
    wall times; the report +757 bytes (`metadata.exports`); evidence, tables and `consolidated/` unchanged; a re-run
    wrote the exports byte for byte again.
  - Exports: 9 BGCs, 177 gene rows, 177 of 177 CDS annotated in 9 GenBank files; BGC table 4.7 KB (the consolidation's
    2.4 KB), GFF3 113 KB (34 KB), gene table 131 KB, GenBank files 1.87 MB; 0.2 s. With the annotation removed, the TSV
    prefix, every GFF3 line and every CDS's qualifiers equal the consolidation's.
  - Base against branch, the consolidation's writers on the tree's report (no summary): TSV, GFF3 and the whole-genome
    GenBank byte-identical (2,391, 34,339 and 9,878,854 bytes), and equal to the tree's own files.
  - clinker 0.0.32 (`uvx`): all nine exported GenBanks parsed and 36 pairs aligned in 13 s; the same warning count as on
    the consolidation's `clusters/` slices.
  - The reader on the known clusters: `available`, 177 rows, 16 ms; fumiquinazoline FmqA `scaffold_biosynthesis`, FmqC
    (AFUA_6G12050) `tailoring`, FmqB/FmqD `tailoring`, FmqE `transport` E1; gliotoxin GliZ `regulation` E1, GliP
    `scaffold_biosynthesis`, GliC E1 `tailoring`, GliA `transport` E1, GliK/GliT `unknown_conserved`; fumisoquin and
    pyripyropene as spec §23.10 says.
  - The web dataset (`load_merged_dataset`, unchanged code): 327,019 bytes / 2 ms without the report, 1,782,018 bytes /
    20 ms with it (`context_rows` 1,241,607, the gene blocks 202,159); `GET /api/results` from `funsuite view`: 547,407
    bytes in 9-20 ms against 2,817,654 bytes in 44-69 ms; Node `JSON.parse` 0.4 against 2.0 ms. By proportion a whole
    genome (39 to 67 BGCs on the host) would carry about 9 MB of context rows: card **T350** (decision, before T281).
    The web's real-data ingestion tests on the merged dataset: 59 of 61 pass; the 2 that fail fail on the base too (the
    tree has no Chemical Structure report; its consolidation tiers predate a T125 rule), as T279 found.
- **Not verified:** a headless render of the web (no web source changed); BiG-SCAPE on the exported GenBanks (the
  slices carry the consolidation's `region` feature, not antiSMASH's region records, as `clusters/` does); a whole genome.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
