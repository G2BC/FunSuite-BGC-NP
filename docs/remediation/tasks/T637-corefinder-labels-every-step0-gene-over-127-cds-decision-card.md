# T637 · CoreFinder labels every Step 0 gene, also on a sequence of more than 127 CDS (decision card; revisits T614 decision 3)

**Status:** todo (decision needed: D1–D4 below; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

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

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
