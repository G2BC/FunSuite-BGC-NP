# T637 · CoreFinder labels every Step 0 gene, also on a sequence of more than 127 CDS (decision card; revisits T614 decision 3)

**Status:** done (t637-corefinder-windows; unit tier (10,963 passed), ruff 0 and the web gates (2,574 passed, build ok) green; live check of the 2-window path through the real CoreFinder on a copy of SSB000756.1 with a forced cap of 18; not run live: a real Starship of more than 127 CDS (integration, the user's, SSB002167.1); the web wording "ran in N windows" is the web card's)

**Feature:** BGC Mining · CoreFinder (`consolidation/etl.py` `run_and_integrate_corefinder(sequence_scope=True)`, `corefinder.py`)

T614 decision 3 (the user, 2026-10-31) reads: "Over 127 genes: skip CoreFinder and say why... Nothing is split into windows." The user's requirement of 2026-11-01 replaces it for Step 0 inputs: "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2" (the user, 2026-11-01). BGC-Finder scores at most 127 CDS per input (`max_position_embeddings` 128 including the CLS row; `corefinder.MAX_CDS_PER_INPUT = 127`, `corefinder.py:134`, refused at line 598). So a sequence over the cap can only be covered by several inputs. Cutting the input into windows prepares input. It does not reimplement the classifier (AGENTS.md constraint 1), but it is a FunSuite rule and must be labelled `funsuite-heuristic:<name>` with its constants in `TOOL_DEFAULTS` (constraint 3).

## Evidence

- Curated Starships of Starbase 0.4.0-pre: 368. Gene density in three Step 0 runs: 0.347 (SSB000029.1), 0.565 (SSB000034.1) and 0.562 (SSB000756.1) genes/kb. At that density, 30–74 curated Starships exceed 127 CDS. 14 are over 500 kb. The largest is SSB000637.1 (697,938 bp), about 240–395 genes.
- `etl.py` docstring (lines 1676-1684): a sequence over the cap "is skipped with the reason recorded and never split into windows".
- BGC-Finder labels a CDS from its context in the input (a transformer over the CDS rows), so a gene at a window edge sees one-sided context.

## Decision

**D1 · How a sequence of more than 127 CDS is covered.**

- **A (recommended): overlapping windows.** Windows of consecutive CDS of at most `window_cds` CDS, starting every `stride_cds` CDS. The last window is aligned to the sequence end. Each gene takes its label from the window in which it is most central (the largest distance, in CDS, to the nearer window edge), with ties going to the earlier window. Every interior gene is then labelled with context on both sides. Rule `funsuite-heuristic:corefinder-windows`, version 1.
- **B: consecutive, non-overlapping windows** of near-equal size (`ceil(n / 127)` windows). Each gene is labelled once, at about half the cost of A, but genes at window edges have one-sided context.
- **C: keep T614 decision 3** (skip and say why). This contradicts the requirement of 2026-11-01.

**D2 · The window constants (only with D1 = A).**

- **A (recommended):** `window_cds` = 127 (the classifier's maximum) and `stride_cds` = 64 (half a window), both constants in `TOOL_DEFAULTS["corefinder"]`.
- **B:** other values the user names.

**D3 · The product class of a windowed sequence.**

- **A (recommended):** each window's product class is recorded as evidence of that window (its CDS span), and no class is derived for the whole sequence. Whether a window's class may name a BGC's class follows the decision of T642.
- **B:** a majority vote of the windows gives one sequence class. This is a new heuristic, not recommended.

**D4 · Sequences of at most 127 CDS.**

- **A (recommended):** unchanged, one input with the whole sequence (today's behaviour and reports).
- **B:** windows for every sequence (uniform, but changes every existing Step 0 report).

## Task (after the decision)

1. `export_sequence_genbanks` (or a sibling) writes the windows of an over-cap sequence as separate CoreFinder inputs (`consolidated/sequences/<record id>__w<k>.gbk`, every CDS with `/locus_tag` and `/translation`), each at most `window_cds` CDS.
2. The integration assigns each gene its label by the D1 rule and records, per sequence in `metadata.corefinder.sequences[]`: `windows` (count, each window's first/last locus tag and span), `window_cds`, `stride_cds`, `method`, and per gene the window that labelled it. `genes_labelled` equals `cds_count` for a sequence that ran.
3. The reuse rule (a kept run is reused only when its inputs are the same) covers windowed inputs.
4. The skip reason for over-cap sequences is removed for Step 0 inputs. Genome inputs (cluster scope) are unchanged: an over-cap cluster is still refused, as upstream does.
5. `docs/bgc_mining.md` §2.3, `docs/data_dictionary.md`, and the web's CoreFinder note (`OutsideGenesSection` `CorefinderSequenceNote`, `utils/annotationRecord.ts`) say "ran in N windows".
6. Tests (unit tier, the existing BGC-Finder stand-in `tests/corefinder_testkit.py`): synthetic sequences of 127, 128, 300 and 1,000 CDS give the expected window plans; every gene is labelled exactly once; the central-window rule and the tie-break; 127 CDS still makes one input.
7. Measurement (integration; recorded in the Outcome, not a gate): on one curated Starship of 100–127 CDS, compare the whole-sequence labels with the labels from windows of 64 CDS (stride 32), and report the agreement. This shows how much edge context changes a label.

## Files

`src/funsuite_bgc_np/consolidation/etl.py`, `src/funsuite_bgc_np/consolidation/genome_io.py`, `src/funsuite_bgc_np/corefinder.py`, `src/funsuite_bgc_np/defaults.py`, `tests/test_step0_every_protein.py` (or a new test module), `docs/bgc_mining.md`, `docs/data_dictionary.md`, `web/src/utils/annotationRecord.ts`.

## Acceptance

A synthetic 300-CDS Step 0 sequence: CoreFinder runs in the planned windows, `genes_labelled` = 300, and each gene's window is recorded. A live run on a copy of a curated Starship of more than 127 CDS (for example SSB002167.1, 299,009 bp; integration, run by the user) labels every gene. SSB000756.1 (35 CDS) is unchanged.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Decided

The user, 2026-11-01:

- **D1 = B, "Non-overlapping windows"** (the user chose this over the recommended overlapping windows): a Step 0 sequence of `n` > 127 CDS is cut into `ceil(n / 127)` windows of consecutive CDS in coordinate order, sizes as equal as possible (differing by at most one CDS), each gene labelled once by its window.
- **D2:** the cap stays the classifier's 127 (`MAX_CDS_PER_INPUT`); the rule constants (`window_cds_max` 127, the sizing rule) are in `TOOL_DEFAULTS["corefinder"]` (a `FIXED_SECTIONS` constant) with the rule `funsuite-heuristic:corefinder-windows`, version 1.
- **D3 (taken as recommended; the user was told each window's class is evidence of that window only):** each window's product class is recorded as evidence of that window (its CDS span) and no class is derived for the whole sequence. T642's rule decides whether a window class may name a BGC's class: only with a `biosynthetic` gene of the BGC, and when the windows holding those genes agree.
- **D4:** a sequence of 127 CDS or fewer is unchanged (one input, the whole sequence; existing reports and the `sequence` scope unchanged).

## Outcome

(Implemented 2026-11-01 on `t637-corefinder-windows`, second commit after T642's.)

**What was built.**

- `consolidation/corefinder_windows.py` (new): the rule `funsuite-heuristic:corefinder-windows` version 1. `plan_window_sizes(n, cap)` gives `[n]` when `n <= cap` (one input, the whole sequence, D4) and otherwise `ceil(n / cap)` sizes as equal as possible, largest first (128 -> 64 + 64; 129 -> 65 + 64; 255 -> 3 x 85; 300 -> 3 x 100; 1,000 -> 8 x 125); `SequenceWindow` (the plan of one window); `window_file_stem` (`<stem>__w<k>`).
- `defaults.py`: `TOOL_DEFAULTS["corefinder"] = {"window_cds_max": 127}`, a `FIXED_SECTIONS` constant (D2); a test keeps it equal to `corefinder.MAX_CDS_PER_INPUT`.
- `consolidation/genome_io.py`: `export_sequence_genbanks(..., window_cds_max=None)` writes a sequence of more than the cap as `consolidated/sequences/<record id>__w<k>.gbk` (in layout 2 the same folder under `c_step1_bgc_mining/`): the slice of the record over the window's span with only the window's own CDS (a CDS of a neighbouring window that is nested in the span is dropped), every CDS with `/locus_tag` and `/translation`; `SequenceExportResult.windows` holds the plans. A sequence that fits is exactly the file it was.
- `consolidation/etl.py`: the over-cap skip of `run_and_integrate_corefinder(sequence_scope=True)` is removed (a cluster-scope run still refuses a cluster of more than 127 CDS, as upstream does; the new test pins it); each window file is one CoreFinder input, so the run record's input list (name and sha256) makes the reuse rule cover windows with no new code (tested: same plan reuses, another cap runs again). `integrate_corefinder_sequence_results` reads the summary per input: each gene is labelled by the window that holds it and records `GeneFeature.annotations.corefinder_window`; a BGC a detector called gets one `CoreFinder` entry for the window(s) holding its `biosynthetic` genes (else the windows holding any of its genes) with `scope` `window`, `windows`, `window_count`, the window(s)' span and `raw_class` (several classes joined by `, `); T642's gate is applied per window (only with a `biosynthetic` gene of the BGC, and the windows holding those genes must agree on the class, else `class_kept_as_evidence` says which windows said which class); the whole-sequence BGC stays evidence only. `COREFINDER_WINDOW_SCOPE = "window"` and `COREFINDER_INPUT_SCOPES` (`models.py`) are read by the structure routing (a window entry casts no G6 vote, like a whole-sequence one), the consolidated GenBank (`/scope="window"` on the `cand_cluster`) and BGC Annotate's `context_ingest` (one `corefinder_product_class` row per class, scope `window`).
- `consolidation/models.py`: `CorefinderWindow` (new) and the fields `windows`, `window_cds_max`, `window_rule`, `window_rule_version` of `CorefinderSequenceRun` (all optional: a report written before loads unchanged; for a windowed sequence `raw_class` / `mapped_class` are `null`, D3). `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§1.N, new §1.O, the gene `annotations`, the `ToolEvidence` metadata) and `web/src/tests/dataIngestion.test.mjs` (the `CorefinderWindow` entity) are in step.
- Messages and docs: the two `--run-corefinder` help texts and the two `--skip-corefinder` refusals of `cli.py`, a comment of `pipeline_runner.py` and of `step_status.py`, `corefinder.py`'s module docstring, `docs/bgc_mining.md` §2.3, `docs/gene_prediction.md`, `CLAUDE.md` (the T614 paragraph: "never split" is gone).

**Record shape** (`metadata.corefinder.sequences[]`, one windowed sequence): `{sequence_id, cds_count, cap: 127, status: "ran", raw_class: null, mapped_class: null, core_genes, tailoring_genes, genes_labelled, genes_labelled_in_bgcs, genes_labelled_outside_bgcs, method, window_cds_max, window_rule: "funsuite-heuristic:corefinder-windows", window_rule_version: "1", windows: [{index, input, first_locus_tag, last_locus_tag, start, end, cds_count, locus_tags, raw_class, mapped_class, core_genes, tailoring_genes}, ...]}`. A sequence of 127 CDS or fewer has none of the last five keys (`windows` is null) and its `raw_class` / `mapped_class`. `genes_labelled` equals `cds_count` for a sequence that ran (a test pins it for 10 genes in 3 windows).

**Tests** (all unit tier, tiny records, well under a second each; the BGC-Finder stand-in `tests/corefinder_testkit.py` gained `products`, an answer per input file): `tests/test_step0_every_protein.py`, `TestALongSequenceIsReadInWindows` (the plans of 1, 127, 128, 129, 254, 255, 300 and 1,000 CDS, every plan for 1-399 CDS covers every CDS once within the cap and as equal as possible, the cap is the classifier's, the export of 10 CDS in windows of 4, a nested CDS stays in its own window, 127 CDS is one input, 128 CDS are 64 + 64, labels by the window's own input with the window recorded per gene and in `windows`, reuse of a windowed run, another plan is another run, a cluster scope still refuses more than 127 CDS), `TestACorefinderClassOfAWindowNamesABgcsClassOnlyWithItsBiosyntheticGenes` (six BGCs on a 10-CDS sequence in windows of 4, 3 and 3: no biosynthetic gene keeps the class; the class of the window holding the biosynthetic gene; windows whose classes differ name none; windows that agree name it; a BGC no detector called keeps both windows' classes as evidence only; a window entry casts no vote), and, end to end with BGC Annotate, one class row per window and the `window` scope in the GenBank. The three tests of the old over-the-cap skip are replaced by the window tests above; the two that read a skipped sequence in BGC Annotate's `context_ingest` and in the step status now use the one case still skipped, a record with no CDS that carries a translation (`skip_every_sequence`).

**Gates.** `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH=src:workflow/scripts`): 10,963 passed, 219 deselected, 800 subtests passed, 0 failed (8 min 27 s); `ruff check src workflow tests`: 0 findings; `npm --prefix web ci && npm --prefix web test`: 2,574 passed, 18 skipped, 0 failed; `npm --prefix web run build`: built. No workflow file changed, so no `snakefmt` or `snakemake -n`. No page was rendered in a browser (no view changed: the types and the data dictionary only).

**Live check** (`scratch/t637/livew/SSB000756.1`, a copy of the reference tree; the window cap forced to 18 in a scratch script, never in the shipped code; the real CoreFinder (BGC-Finder `873bd128`, ESM-2 650M, classifier) through `funsuite consolidate --from-gene-prediction --skip-mibig-blast --cpus 4`, about 4 minutes for the two windows; the consolidation's own driver subprocess imports `funsuite_bgc_np.corefinder_driver` from the main checkout, which this card does not touch): the 35 CDS became windows of 18 and 17 CDS. **All 35 gene labels equal the whole-sequence run's (35 of 35: 33 `other`, 2 `biosynthetic-additional`, the same two genes `g00100` and `g00280`)**, so for this sequence the edge context changed no label. The product class did change: the whole-sequence run said `Terpene`, each window `RiPP`, which is why no class is derived for a windowed sequence. `genes_labelled` 35 = `cds_count` 35, `corefinder_window` recorded on every gene, the BGC `BGC_001` (one gene, labelled `other` in window 1) kept `Other` with its CoreFinder entry `scope` `window`, `windows [1]`, span 502-34,215 and `class_kept_as_evidence` (T642). One sequence of 35 CDS is one data point, not a calibration.

**Not done.** (1) A real Starship of more than 127 CDS (acceptance: SSB002167.1, 299,009 bp; an integration run, the user's: a 127-CDS window takes ESM-2 650M a few minutes on this CPU). (2) The web's wording ("ran in N windows" on the BGC Annotate step page's CoreFinder note, `utils/annotationRecord.ts` `corefinderSequenceView`, and the `window` scope word of `utils/boundaryProvenance.ts`) is the web card's; the types are updated. (3) `funsuite export`'s `corefinder_scope` column (T636's `final_genes.py`) reads the run-level scope: to print `window` it reads `GeneFeature.annotations.corefinder_window` (present exactly for a gene a window labelled).
