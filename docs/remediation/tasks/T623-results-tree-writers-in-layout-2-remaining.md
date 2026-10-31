# T623 · Results tree, what T622 left: writers in layout 2 (BGC Mining, Step 0, Snakemake), the last `z_work/` moves, antiSMASH domain lines, schema and web link

**Status:** todo, decided (split from T622 on 2026-10-31; T612's D-O1 to D-O5 and board decision 70 apply)

**Feature:** BGC Mining / Step 0 / Snakemake writers · `z_work/` · GFF3 · final JSON schema

Python + Snakemake + web · effort L · depends on: T622 (see its Outcome)

## Remaining (T622's items 1, 2, 4, 5 untouched; item 3 half done)
1. **Writers in layout 2** (T622 item 1, verbatim, in its order (a)-(d), each a green commit with CLI, Snakemake and web working, never a mixed tree): (a) `ResultsLayout.version` of an empty tree is 2; `consolidation/etl.py` (`target_out = sample_dir / "consolidated"`, line ~781, plus the five `fungi_bgc_consolidated.*` names) and the BGC Mining tools (`mining.py`, `fbgm.py`, `funbgcex.py`, `cassis.py`, `icsbgc.py`, `starfish.py`, `corefinder.py`, `mibig_blast.py`, `bigscape.py`) write `c_step1_bgc_mining/tools/<tool>/` through `tool_dir`, readers (`base.NON_MINING_RESULT_DIRS`, `extract_predictions`, declared directories, `server/pipeline_runner.py` lines ~2499 and ~3199, `chemical_structure.py` ~2462) scan both; (b) Step 0 (`gene_prediction/hand_off.py`, `cli._gene_prediction_command`, `GENE_PREDICTION_DIR`), `a_input/` with `input_record.json`, `i_logs/` (`reporting.resolve_log_root`); (c) the web runner's constants and the ~160 spellings in `workflow/rules/*.smk` (`snakefmt`, `snakemake -n` for both configs); (d) `results_layout.write_manifest` at the end of every run (a manifest must not turn a layout-1 tree into layout 2 by itself: `ResultsLayout.version` reads it). Verify on SSB000082.1 (<= 4 CPUs) via CLI, Snakemake and a web job: the same layout-2 tree.
2. **Other `z_work/` moves** (T622 item 2): BGC Annotate `cache/` and `raw/`, `bigscape.db`, `*_full.network`, MetaEuk and miniprot intermediates, FunBGCeX's `all_clusters/` against `<stem>_results/BGCs/`, InterProScan's assembled run against its single raw chunk (`assemble_run` copies it), `fungi_bgc_consolidated_with_structures.json` once readers use the resolver; a test with `find_duplicates(tree) == []` on a real small tree.
3. **GFF3**: antiSMASH `aSDomain` / `PFAM_domain` as `protein_match` lines (InterProScan's are done); SO type names (`protein_match`, `direct_repeat`, `inverted_repeat`, `repeat_region`) checked against a pinned SO release file.
4. **Web and schema**: link to the per-BGC GenBank (`?bgc=`) on the BGC page; JSON schema over the step blocks with a validating test (`jsonschema` is not a declared dependency).
5. **Chromosome-sized check** of `funsuite export` on a copy of `results/NC_007199.1` (needs the user's permission).
