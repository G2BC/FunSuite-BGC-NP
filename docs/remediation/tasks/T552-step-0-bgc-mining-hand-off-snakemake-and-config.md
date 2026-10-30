# T552 · Hand-off to BGC Mining, the Snakemake rule, config keys and the pre-flight

**Status:** done (branch `t552-step0-bgc-mining-hand-off`, stacked on `t551-step0-intact-gate-locus-tags-outputs`, this commit; verified: 42 hand-off tests and 89 Snakemake/config tests (both new files), 17 mutants of the hand-off, the rule, the checks and the script all killed, the full unit tier (8,831 passed, 0 failed), ruff 0, snakefmt, `snakemake -n` for the default integration config (the same 14 jobs as before), the shipped config and the Step 0 variant (15 jobs); real runs on the user's Starship SSB000004.1 (19,953 bp): `funsuite gene-prediction` (geneML, 7 genes) then `funsuite bgc-mining --from-gene-prediction` with antiSMASH, FunBGCeX, icsbgc and starfish, and Snakemake `gene_prediction` -> antiSMASH + FunBGCeX -> `bgc_consolidation`; unverified: the web (T553), `combined` (T559), f-BGM, CASSIS and the CoreFinder/BiG-SCAPE/MIBiG searches on a Step 0 folder, a sheet of several samples)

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

Stacked on T551 (`t551-step0-intact-gate-locus-tags-outputs`, 6707be43); `origin/main` (414ce2c3, the T551 merge) merged after the feature commit. New: `gene_prediction/hand_off.py`, `workflow/rules/gene_prediction.smk`,
`workflow/scripts/run_gene_prediction.py`, `.tests/integration/config/gene_prediction.yaml` (+ `samples_gene_prediction.tsv`), `tests/test_workflow_config.py`, `tests/test_bgc_mining_from_gene_prediction.py`.
Changed: `cli.py` (`--sample-id`; `bgc-mining --from-gene-prediction`; `consolidate --from-gene-prediction [--sample-input]`), `mining.py`, `consolidation/etl.py`, `base.py`, `defaults.py`,
`workflow/Snakefile`, `workflow/rules/common.smk`, `bgc_mining.smk`, `run_consolidation.py`, the two strategies, `config/config.yaml`, the docs and CI.

- **What BGC Mining reads, and how (a finding that changed the card).** The card says the mining input function returns Step 0's *GenBank*. A real run showed that antiSMASH's wrapper refuses a file
  ("The antiSMASH input must be a folder"), and the other tools take a genome folder too. So the rule's output is the **directory** `results/<sample>/gene_prediction/` (Snakemake `directory()`), the mining
  rules read it, and the consolidation is given the GenBank itself by name (`--from-gene-prediction`). The hand-off refuses a folder that holds another GenBank or FASTA file beside `<sample>.gbk` (a tool would pick by
  name). `base.extract_sample_name` reads the folder `gene_prediction/` like a tool's directory (its sample is the directory above), or antiSMASH wrote `gene_prediction/antismash`.
- **The hand-off** (`resolve_hand_off`, one place for the CLI, the library and the consolidation) refuses, before any tool and without making anything, a missing report, an unreadable one, one of another sample, a failed step,
  a missing or edited GenBank (its sha256 against `metadata.outputs.genbank` of the report), a stray sequence file and a sample input that changed (sha256 against `input.file_sha256`) or that Step 0's guard no longer accepts;
  every message names the cause and `funsuite gene-prediction <input> --output-dir ...`. The consolidated report records `metadata.input_from_step`, `gene_prediction_report_sha256`, `original_input_sha256` and
  `original_input_checked` (whether this run could compare the input: `consolidate` without `--sample-input` cannot, and says so). A Step 0 that kept no gene is not refused: BGC Mining warns.
- **`funsuite gene-prediction --sample-id`.** The outputs are named after the sheet's `sample_id`, which need not be the input's name; a value the step would change (`a b`) is a usage error.
- **`combined` (decided with the orchestrator).** The config ships the decided default `strategy: combined`. With `enabled: true` the workflow stops when it is parsed: `'gene_prediction.strategy' is 'combined', the decided
  default of Step 0, which is not built yet: card T559 builds it ... Set gene_prediction.strategy to one of the strategies that can run now (geneml, tiberius, ...)`. Never one predictor in its place. With `enabled: false` it is
  accepted; an unknown name is refused either way. `GENE_PREDICTION_STRATEGIES` / `GENE_PREDICTION_PENDING_STRATEGIES` of `common.smk` are kept equal to the factory and `STRATEGY_TOOLS` by a test, so T559 changes one tuple.
- **Config.** The keys are `enabled`, `strategy`, `max_sequence_bp`, `threads`, `mem_mb`, `time_min` (`CONFIG_SECTION_KEYS`, measured by `test_config_step_keys.py`: a key nothing reads is not listed). `offline`,
  `host_assembly_column` and `host_models_column` of the card come with T564, which reads them. `gene_prediction` stays in `FIXED_SECTIONS` (its policy is constants of the code) with one exception, `max_sequence_bp`
  (`defaults.SETTABLE_KEYS_OF_FIXED_SECTIONS`), which the key-equality test reads. T546's note: the rule reads `max_sequence_bp` **without a fallback** (`test_rules_forward_the_config_without_a_fallback` now scans
  `gene_prediction.smk` too), so the table stays the one default. `mem_mb` below 16000 stops the parse; a `format: fasta` sheet row stops it unless Step 0 is enabled (T542 D5).
- **The pre-flight.** The `onstart` gate verifies `required_tools_for_step("gene_prediction", strategy=...)` only when enabled and adds no key to the gate otherwise (a run without Step 0 hands `preflight_check_tools` what it
  did). A real run without `FUNSUITE_GENEML_ENV` stopped before any job: `Tool 'geneml' failed pre-flight verification: geneML helper environment not configured: 'funsuite setup --tools geneml' creates ...`.
- **The DAG.** Without Step 0 the plan is the same 14 jobs, inputs and outputs as before the card (diff of the normalised `snakemake -n`). With it: `gene_prediction` -> every mining rule -> `bgc_consolidation` (which declares
  Step 0's directory and the sample's input as *named* inputs, both empty without Step 0, so its job and its provenance are unchanged; `run_consolidation.py` keeps them out of `--only`). Step 0 alone can be asked for
  (`tools.bgc_mining: []`): its directory is a target.
- **Real runs** (scratch `-d`, the user's SSB000004.1 copied, the original untouched): Step 0 with geneML kept 7 genes (`SSB000004.1_g00010` ... `g00070`); `funsuite bgc-mining --from-gene-prediction --tools funbgcex,antismash`
  and then `--tools icsbgc,starfish --icsbgc-skip-cassis` read them (antiSMASH's JSON holds the 7 locus tags; starfish read 7 gene models; the Starship has no BGC, so 0 predictions and 0 consolidated BGCs), and the
  consolidated report records the four `metadata` keys, the report's sha256 equal to the file's. Snakemake: `gene_prediction` (16 s) -> antiSMASH + FunBGCeX -> `bgc_consolidation` with `--from-gene-prediction
  --sample-input data/genomes/SSB000004.1`, exit 0, in 10 s of mining. The adapters drop `PYTHONPATH` and build `PATH` from `CONDA_PREFIX`, so the worktree's code ran through a shim prefix (host memory). Refusals
  tried by hand: no Step 0 for a sample, an input changed after Step 0 (both exit 1, nothing made). Not run: f-BGM, CASSIS, CoreFinder, MIBiG search, BiG-SCAPE, later steps.
- **Left for others.** Three stale comments in `workflow/scripts/factory.py` (lines 163, 229, 290: "no rule runs it until T552", "in the config with T552") and `CLAUDE.md`, which does not mention Step 0 yet, were not touched
  (hot spots of T555-T557 / the orchestrator's file). A Snakemake run of several samples was planned and not run.
