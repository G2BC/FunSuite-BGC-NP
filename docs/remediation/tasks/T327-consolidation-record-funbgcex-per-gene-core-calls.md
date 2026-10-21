# T327 · Consolidation: record FunBGCeX's per-gene core calls, not its class label, as core genes

**Status:** done (t327-funbgcex-per-gene-core-calls, <this commit>; consolidation's FunBGCeX parser records the proteins FunBGCeX's `<genome>_analysis.csv` calls core inside each BGC's span as `core_genes`, classes in `core_labels`, label kept in `raw_class`; `context_ingest` writes them as `miner_core_call` rows (E3, `RiPP PP` E4); P10 unchanged, decision card T354; verified: unit suite 5049 passed, 8 mutants killed, parser on 4 real genomes (110 BGCs, 0 notes), consolidation and BGC Annotate A/B on NC_007199.1 (only FunBGCeX-derived fields change, no role or level change); not verified: Snakemake and web runs)

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort S · depends on: T269 (stacked below) · decisions 34, 38 · helps: T279 (P10 core calls)

**Order.** Before T279.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §4.1 and §13, and the
files listed under **Files**.

## Why this card exists

T269 measured which miners the consolidated report records a per-gene core call for (spec §4.1 `miner_core_call`, §13
item 2). `consolidation/parsers/funbgcex.py` reads `allBGCs.csv` and writes `core_genes = [raw_class]`: the BGC's
"Core enzymes" class label (`NRPS, chimeric TS`), never a gene. The merger then finds no gene of that name, so the report
holds no FunBGCeX core gene at all (Af293 chromosome 6, T269's tree: 10 FunBGCeX predictions, 0 core genes on the 177
genes of the BGCs), and the `FunBGCeX` `ToolEvidence.metadata.core_genes` names a class, not a gene. FunBGCeX does name its
core proteins: its per-protein `results/<genome>_results/CSVs/<genome>_analysis.csv` has a `core` column, which Chemical
Structure's routing evidence already reads (`routing_evidence.FUNBGCEX_ANALYSIS_PATTERN`, `funbgcex_analysis_files`).
BGC Annotate's `context_ingest` reads the consolidated report only (card T269), so FunBGCeX's core calls never reach Step 2.

## Task

1. Read FunBGCeX 1.0.1's writer of `<genome>_analysis.csv` (the installed `funbgcex` package) for the meaning of `core`
   and how its protein ids map to the input's locus tags (FunBGCeX scaffolds lack the `.1` version: memory
   `host-tooling-state.md`); never guess the column.
2. In the FunBGCeX parser, put the locus tags FunBGCeX calls core in `core_genes` (with their labels in the metadata), and
   keep the class label where it belongs (`raw_class`); a protein that maps to no gene is a `run_notes` sentence.
3. Add a `FunBGCeX` reader to `bgc_annotate/context_ingest.py` (`CORE_CALL_READERS`, level hint from spec §5: FunBGCeX's
   core detection is profile-HMM based, E3, to be confirmed against its source) and drop it from
   `CORE_CALLS_READ_ELSEWHERE`.
4. Tests on a trimmed real `_analysis.csv` (the T269 tree's `funbgcex/` output); docs: `docs/bgc_mining.md`, spec §13 item 2
   and §4.1, data dictionary §6.

Files: `src/funsuite_bgc_np/consolidation/parsers/funbgcex.py`, `src/funsuite_bgc_np/bgc_annotate/context_ingest.py`,
`tests/test_consolidation.py` or a new test, `docs/bgc_annotate.md`, `docs/bgc_mining.md`.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`; a real `funsuite consolidate` A/B on
T269's tree (only `core_genes` / `origins` of FunBGCeX change; BGCs, spans, tiers unchanged).

Commit: `fix(consolidation): record FunBGCeX's per-gene core calls as core genes`

## Outcome

Done on `t327-funbgcex-per-gene-core-calls` (off `origin/main` `5769ba7`), 2026-10-21.

**What FunBGCeX writes (read in the installed funbgcex 1.0.1, `funsuite-funbgcex`).** `BGCeXtractor.py` writes the per-protein
table `df` to `results/<genome>_results/CSVs/<genome>_analysis.csv` when `--csv` is given (the wrapper always passes it). One
row per CDS of the input that has a `/translation` (`SeqHandling.CDS_extractor`): `locus_tag` is the CDS's own `/locus_tag`
(`SeqHandling.AddLocusTag` names a CDS without one `PROTEIN<six digits>`), `scaffold` the LOCUS name (no `.1`), `start`
0-based, `end` exclusive; `core` is the comma-joined classes FunBGCeX gave the protein, `none` otherwise. A class comes from a
hmmscan against FunBGCeX's own core-enzyme profiles (`data/hmm/core/core.hmm`) and its domain rules (`BGfinder.Core_extractor`,
`CoreAnnotation.Annotation`); `RiPP PP` from a Keras signal-peptide model and a repeat search (`BGfinder.RiPPppFinder`).
`allBGCs.csv`'s `Core enzymes` is the list of the `core` classes of the CDSs of the BGC's GenBank slice
(`BGfinder.DefineBoundary`, `seq_record[start_pos:end_pos]`: the CDSs wholly inside the span), so it is the BGC's class label.

**Changes.**
- `consolidation/parsers/funbgcex.py`: `core_genes` are the locus tags of the analysis file's proteins with a class on the BGC's
  scaffold and wholly inside its span, in the file's order (upstream's rule); `metadata.core_labels` maps each to its classes;
  `raw_class` keeps `Core enzymes`. The found classes are checked against `Core enzymes`. Run notes: no analysis file, an
  unreadable one or unkept rows, a class mismatch, a core protein named `PROTEIN<six digits>` (no `/locus_tag`). The one
  reader of the analysis file (`read_funbgcex_table` and its row/table types) moved here from `routing_evidence.py`, which
  imports it (behaviour unchanged; `EvidenceProblem` moved to `parsers/base.py`).
- `bgc_annotate/context_ingest.py`: a FunBGCeX reader in `CORE_CALL_READERS` (`FunBGCeX:<class>` rows, E3, `RiPP PP` E4,
  `core_call_level`), dropped from `CORE_CALLS_READ_ELSEWHERE`; a FunBGCeX prediction with no `core_labels` (a report written
  before T327, or a run without the analysis file) gives no row, `funbgcex_core_calls_not_recorded` in the summary and a
  warning; `INGEST_VERSION` 2.
- **P10 (reconciliation) is not changed.** Spec §6.2 P10 names antiSMASH's and SMIPS's calls; T279's extension to icsbgc
  (rule-based) and f-BGM (ML) is still under review (T348 choice 7). FunBGCeX's rows inform the level and anchor their BGC
  like every `miner_core_call` (P4, P13 as written) but cast no P10 vote: card **T354** (decision; options measured,
  recommendation: profile-HMM classes rule-based, `RiPP PP` an ML vote).
- Fixtures: `tests/fixtures/funbgcex/` gains the trimmed real analysis file (81 of 1,248 proteins) and its trim script; the
  `context_ingest` fixture report is made again with this code (its README says what changed: no SMIPS predictions since
  decision 41, one BiG-SCAPE family on BGC_007, none on BGC_008, FunBGCeX's core calls).
- Docs: `docs/bgc_mining.md` §2.1, `docs/bgc_annotate.md` §4.1, §6.2 P10, §9, §13 (items 1, 2, 4 and a new 8),
  `docs/data_dictionary.md` §1.D and §6, `README.md` (FunBGCeX outputs), `CLAUDE.md` (context ingest), the fixture READMEs.
  No typed field changed (`ToolEvidence.metadata` is free-form), so `models.py`, `bgc.ts` and `dataIngestion.test.mjs` are
  unchanged.

**Measured (A. fumigatus Af293 chromosome 6).** The parser on four real FunBGCeX runs of the host (NC_007199.1,
GCF_000219625.1, GCF_000585535.1, Rickiella edulis; read only): 110 BGCs, 126 core genes, every BGC's classes equal to its
`Core enzymes`, no note. Consolidation A/B (`5769ba7` vs this branch, `funsuite consolidate --run-corefinder
--captain-max-distance-bp 100000` on clones of T328's seed tree, CoreFinder and BiG-SCAPE reused, `PYTHONHASHSEED=0`): the JSON
reports differ in 113 paths, every one a FunBGCeX core call or what follows from it: the ten predictions' `core_genes` /
`core_labels`; 14 genes with a FunBGCeX `core_enzyme` origin (7 role flips of an end gene's `cluster_member`, 7 new); four
genes only FunBGCeX calls core (`AFUA_6G00690` RiPP PP, `AFUA_6G06710`, `AFUA_6G07240`, `AFUA_6G13980`) now `is_core` /
`biosynthetic`; the MIBiG search now scores FunBGCeX's core genes, so its `BGC7`-`BGC10` hits get core bonuses and `BGC8`'s first
hit becomes `BGC0002162.3` (sesterfisherol; was `BGC0001609.4`, gliovirin). BGCs, spans, classes, tiers, families,
`mibig_top_hit` and tool-run notes are unchanged. Exports: TSV `core_genes` of 4 BGCs, GFF3 `function` / `is_core` of the 4 genes,
GenBank `/core_gene` + `/gene_kind` on them and `/tool_evidence` + FunBGCeX on 7 core genes, the MIBiG search TSV's 4 FunBGCeX
rows; cluster GenBanks, BiG-SCAPE staging and CoreFinder byte-identical. BGC Annotate A/B (T279's tree, twelve default
annotators, all but `context_ingest` from the cache, 6 s): +14 `miner_core_call` gene rows (13 E3, 1 E4), BGC_007's
`mibig_hit` row names FunBGCeX's `BGC8` among the predictions that ranked it first; reconciliation: no role, class or level
changes, 14 genes one support item more, `AFUA_6G00690` and `AFUA_6G06710` lose `membership_support_weak` (73 to 71).

**Tests.** `tests/test_consolidation.py::TestFunBGCeXCoreGenesAreGenes` (9, on the real fixture: the 14 core genes and their
classes, the classes equal to every row's `Core enzymes`, no analysis file, a protein crossing the span, one on another
scaffold, a changed class, a `PROTEIN` id, an unreadable file, the merger's `is_core` and `core_enzyme` origins), the T166
FunBGCeX tests now on a tool directory with the analysis file, and `tests/test_annotation_context.py` (FunBGCeX rows E3 /
E4 with their method and sources, a pre-T327 report, a call without a method; the MIBiG `tool_predictions_ranked_first` and
level-hint tests read per miner and class). Eight mutants of the two modules (overlap for "wholly inside", the label back in
`core_genes`, no `Core enzymes` check, no scaffold match, no note without the file, `RiPP PP` at E3, the reader not
registered, no pre-T327 note) each fail a test. `python -m pytest -m "not integration" -q`: 5049 passed, 80 deselected;
`ruff check src workflow tests`: 0; `npm --prefix web test`: 1068 passed, 18 skipped, 0 failed (web untouched).

**Not verified.** No Snakemake or web run (the three paths share this consolidation code). A `mibig_blast` rule summary
written before this change records the old core genes in its `queries_sha256`, so consolidation runs its own MIBiG search
once instead of reusing it (about a minute here). A real input whose CDSs lack `/locus_tag` (the `PROTEIN` note is
unit-tested only).
