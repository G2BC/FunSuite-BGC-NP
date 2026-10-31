# T620 · Results tree, the rest of T612: writers in layout 2, one copy and `z_work`, `h_final_output`, Starship elements

**Status:** todo, decided (split from T612 on 2026-10-31; D-O1 to D-O5 of T612 decided, board decision 70)

**Feature:** every step · CLI, Snakemake, web job · exports · Step 0 -> Step 2 Starship evidence

Python + Snakemake + web · effort L · depends on: T612 lane (a) (done: `results_layout.py`, the resolver, the manifest, `funsuite results migrate`)

T612's text is the specification; this card is its parts (a, rest), (b), (c), (d). What is done and what remains:

## Done in T612 (lane a, read side)
Layout 2 folder names, `ResultsLayout.locate`, `results_manifest.json` (layout_version 2), the legacy map, `funsuite results migrate|manifest`, every reader (CLI, server, `extract_sample_name`) through the resolver. Both layouts load.

## Remaining
1. **(a) Writers.** Every writer (CLI steps, `funsuite bgc-mining`'s tools, the Snakemake rules and their `workflow/scripts` adapters, the web job) writes layout 2: step folders from `results_layout.FOLDERS`, BGC Mining's tools under `c_step1_bgc_mining/tools/`, `bgc_mining.*` names, `a_input/` with `input_record.json`, `i_logs/`. About 1,170 spellings in `src/` and about 160 in the rules: replace each with the resolver, then drop layout 1 as a write target. `step_reports.py` stays the one place of names. A step with nothing to do leaves no folder; the manifest says why. The manifest is written at the end of every run.
2. **(b) One copy and `z_work/`.** One copy of each file (the second consolidated GBK, the InterProScan TSV copy, FunBGCeX's second cluster folder, the duplicate hint SVG, the per-step report copies; `fungi_bgc_consolidated_with_structures.json` once its readers use the resolver); tools stage in `z_work/<step>/<tool>/staging/` and remove it; antiSMASH's skip-zip (check the exact option in the pinned 8.0.4's `--help`); `bigscape.db`, `*_full.network`, the `bgc_annotate` caches and `raw/`, MetaEuk and miniprot intermediates to `z_work/` (kept by default, `--clean-work` empties it, never exported or zipped); the test that no two non-empty files of `a_`-`i_` share a sha256.
3. **(c) `h_final_output/`.** `<sample>.gbk` (antiSMASH feature keys, D-O3), `<sample>.gff3` (GFF3 1.26, passes `gt gff3validator` via `FUNSUITE_MINIMAP2_ENV`'s GenomeTools), `<sample>.json` (the merged report + Step 0 + `input_record` + manifest, with `resources/schema/final_report.schema.json`), `bgc_summary.tsv` (with the curated label and compounds), `compounds.tsv` (curated and predicted), `genes.tsv`, `genome_summary.tsv` (one wide row, D-O4), README.txt, manifest.tsv; `funsuite export`; web downloads from the manifest allow-list; per-BGC GBK cut on request (D-O5).
4. **(d) Starship elements.** The Starbase comment parsed into `input_record.starbase`; family evidence per gene (Pfam scan + starfish HMM, `split_across_frames`); captain candidates with `source: step0_family_domain | starfish`; the `starship_machinery` role at E3 (E2 when both agree) with the K01673 contradiction (D-O5, provisional coverage floor 0.5 in `TOOL_DEFAULTS`); `mobile_element`, `repeat_region` and `misc_feature` in the GBK, the SO features in the GFF3, a `starship` block in the JSON, `<sample>.starship_summary.tsv`.

Acceptance: T612's, items 1 to 5.
