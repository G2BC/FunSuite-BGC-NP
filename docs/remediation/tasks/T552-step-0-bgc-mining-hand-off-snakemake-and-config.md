# T552 · Hand-off to BGC Mining, the Snakemake rule, config keys and the pre-flight

**Status:** todo (waits for T542)

**Feature:** Step 0 · Gene Prediction · lane Core, position 4

Python + Snakemake · effort L · depends on: T542 (decided), T549, T551 · spec `docs/gene_prediction.md` §3; `pipeline_five_steps.md` §5

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Step 0 only helps if BGC Mining reads its output, and only when the run asked for Step 0. Today
`resolve_sample_genome_sources` takes the first matching file of a folder, and can fall back to an antiSMASH directory. Step
0's GenBank must therefore be passed explicitly, never found by a search, and a stale Step 0 output must be refused.

## Task

1. **CLI.**
   - `funsuite bgc-mining --from-gene-prediction` reads `results/<sample>/gene_prediction/<sample>.gbk`. It checks that the
     report's input sha256 equals the sample's input file, otherwise it refuses, naming `funsuite gene-prediction`.
   - BGC Mining records `metadata.input_from_step = "gene_prediction"`, the Step 0 report's sha256 and the original input's
     sha256.
   - Without the flag nothing changes.
2. **Config** (`config/config.yaml`):

   ```yaml
   gene_prediction:
     enabled: false
     strategy: combined
     offline: false
     host_assembly_column: host_assembly
     host_models_column: host_models
     max_sequence_bp: 1192580
     mem_mb: ...
     time_min: ...
   ```

   - Add `timeouts.gene_prediction`.
   - The parse-time checks of `common.smk` refuse unknown keys.
   - A sample sheet row with `format: fasta` is refused unless `gene_prediction.enabled` is true (T542 D5).
   - The rule needs outbound access to NCBI unless `offline: true` (T564, the board-rule exception of 2026-10-29).
   - `mem_mb` is at least 16000: the members run one after the other, and Vipsania peaked at 13.9 GB in benchmark v1
     (T543 decided).
3. **Rule** `gene_prediction` in `workflow/rules/gene_prediction.smk`, with declarative directives and `conda:
   "funsuite-bgc-np"`, like `bgc_annotate`.
   - It runs `funsuite gene-prediction` through a dual-mode script `workflow/scripts/run_gene_prediction.py`, which starts
     the helper envs.
   - Output: the annotated GenBank and the report.
   - `bgc_mining`'s input function returns Step 0's GenBank when enabled. `rule all` is unchanged otherwise.
4. **Pre-flight:**
   - the `onstart:` gate verifies `required_tools_for_step("gene_prediction", strategy=…)` only when enabled;
   - the CLI's `ensure_tool_ready` runs per command;
   - a missing predictor fails upfront, naming `funsuite setup --tools <tool>`.
5. **Integration config:** `.tests/integration/config/config.yaml` gets a Step 0 variant. `snakemake -n` must plan
   `gene_prediction` → `bgc_mining` for it, and plan exactly as before for the default config.

## Files

`src/funsuite_bgc_np/cli.py` · `src/funsuite_bgc_np/mining.py` · `config/config.yaml` · `workflow/Snakefile` · `workflow/rules/common.smk` ·
`workflow/rules/gene_prediction.smk` · `workflow/scripts/run_gene_prediction.py` · `.tests/integration/config/config.yaml` ·
`tests/test_workflow_config.py` · `tests/test_bgc_mining_from_gene_prediction.py`

## Verify

```bash
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
python -m pytest tests/test_workflow_config.py tests/test_bgc_mining_from_gene_prediction.py -q
```

## Acceptance

- The dry run with Step 0 enabled plans `gene_prediction` before `bgc_mining`.
- The default dry run plans exactly the jobs it planned before this card (diff of the job list).
- A stale Step 0 output is refused (test).
- A `format: fasta` row without Step 0 is refused at parse time (test).

Commit: `feat(gene-prediction): BGC Mining hand-off, Snakemake rule, config and pre-flight (T552)`

## Outcome

*Written by the session that runs this card.*
