# T546 · Step 0 skeleton: step registry, `funsuite gene-prediction` command and the single-sequence input guard

**Status:** done (branch `t546-step0-skeleton-and-input-guard`, 2026-10-29; the registry entry, `funsuite gene-prediction`, the input guard, `TOOL_DEFAULTS["gene_prediction"]` and `docs/gene_prediction.md` are built and tested with synthetic inputs (unit tier 8,112 passed, ruff 0, `snakemake -n` and snakefmt clean, web tests 2,034 passed with 0 failed and 18 skipped, web build); NOT verified: a run past the guard, because no strategy exists until T549/T550, and a web render, because the web stage is T553)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29, lane Core, position 1

Python · effort M · depends on: T542 (decided) · spec `docs/gene_prediction.md` §1–§3 (this card commits the pack's draft)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Decided inputs

- U1–U3 of the pack (the user, 2026-10-29): opt-in Step 0; one small sequence per file; the limit of 1.5 × the largest
  Starship, i.e. 1,192,580 bp (SSB002339.1, 795,053 bp, Starbase 0.4.0-pre).
- T542 D1, D4, D5 and D6 as decided.

## Why this card exists

Every other Step 0 card needs three things first: the step in the registry, its command, and a guard that enforces the
user's two rules. The rules are exactly one sequence per file, and a configurable size limit that is 1.5 × the largest
Starship for now (1,192,580 bp). Whole genomes and multi-sequence files are never accepted.

## Task

1. **Step registry** (`pipeline_steps.py`):
   - add `GENE_PREDICTION = "gene_prediction"` and `PipelineStep(GENE_PREDICTION, "gene-prediction", 0, "Gene Prediction", ())`;
   - `step_position` prints `Step {number}/{highest number}`, so the five headings stay "N/5" and Step 0 reads "Step 0/5";
   - BGC Mining's `after` stays `()`, because the Step 0 → Step 1 edge exists only when Step 0 runs (T552);
   - update the module docstring and `docs/pipeline_five_steps.md` §1 (a Step 0 row citing the new board decision).
2. **Guard** (`gene_prediction/input_guard.py`, pure): `check_single_sequence_input(path, max_sequence_bp) -> GuardResult`.
   - It reads GenBank and FASTA with Biopython and counts the records.
   - It enforces spec §2: exactly one record; `1 ≤ length ≤ max_sequence_bp`; the IUPAC DNA alphabet; no gene models when
     Step 0 is asked (T542 D3); one candidate sequence file per sample folder.
   - Each refusal names the file, the measured value, the limit and the option that changes it.
   - It returns the uppercased sequence, its sha256, the record id and the organism fields as read
     (`extract_taxonomic_metadata`).
3. **Defaults** (`defaults.py`):
   - `TOOL_DEFAULTS["gene_prediction"] = {"policy_version": "1.0.0", "max_sequence_bp": 1192580, ...}`;
   - a comment gives the derivation (ceil(1.5 × 795,053), SSB002339.1, Starbase 0.4.0-pre, the user's rule of 2026-10-29).
4. **CLI** (`cli.py`):
   - `funsuite gene-prediction (<sample_dir> | --assembly FILE) --output-dir DIR [--max-sequence-bp N] [--strategy NAME] [--cpus N] [--timeout-min M] [--log-dir DIR] [--check-input]`;
   - with no strategy installed yet it runs the guard, then fails naming T549/T550;
   - `--check-input` runs the guard alone and exits 0 or 1;
   - add the `--log-dir` declaration through `cli._add_log_dir_option`, which a test enforces.
5. **Spec:** commit `docs/gene_prediction.md` from the pack's draft. Fill §1–§3 and leave the other sections marked with the
   card that fills them.

## Files

`src/funsuite_bgc_np/pipeline_steps.py` · `src/funsuite_bgc_np/gene_prediction/__init__.py` · `src/funsuite_bgc_np/gene_prediction/input_guard.py` ·
`src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/cli.py` · `docs/gene_prediction.md` · `docs/pipeline_five_steps.md` ·
`tests/test_pipeline_steps.py` · `tests/test_gene_prediction_input_guard.py`

## Verify

```bash
python -m pytest tests/test_pipeline_steps.py tests/test_gene_prediction_input_guard.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
funsuite gene-prediction --assembly tests/fixtures/gene_prediction/synthetic_single.gbk --output-dir /tmp/gp --check-input
```

## Acceptance

- These guard cases behave as stated (synthetic fixtures only; no download):
  - a single 81,849-bp record passes;
  - a 2-record FASTA is refused, with its count named;
  - a 1,192,581-bp record is refused at the default and passes with `--max-sequence-bp 1200000` (the value is reported);
  - an annotated GenBank is refused (T542 D3);
  - a folder with two FASTA files is refused;
  - IUPAC codes pass;
  - a protein FASTA is refused.
- The five existing step headings are unchanged, and `step_heading("gene_prediction")` is "Step 0/5 — Gene Prediction".

Commit: `feat(gene-prediction): Step 0 registry entry, command and single-sequence input guard (T546)`

## Outcome

Built on 2026-10-29 from `origin/main` `01402637`.

**What each task item did**

1. **Registry.** `pipeline_steps.py` gains `GENE_PREDICTION` and `PipelineStep("gene_prediction", "gene-prediction", 0, "Gene Prediction", ())` as the first entry of `STEPS`.
   - `step_position` counts to `LAST_STEP_NUMBER` (the highest number, 5): `step_heading("gene_prediction")` is "Step 0/5 — Gene Prediction", and the five existing headings, positions and badges are byte-identical (pinned in `tests/test_pipeline_steps.py`).
   - BGC Mining's `after` stays `()`.
   - Knock-on, decided here because Step 0 is in `STEPS` and several readers mean "the five": new `ANALYSIS_STEPS` and `ANALYSIS_STEP_IDS` (the steps numbered 1 or more). `server/job_manager.PIPELINE_STAGES` and the `/api/pipeline/start` message (`server/app.py`) read `ANALYSIS_STEPS`, so a web job still has five stages and the web's `readStages` is not given a sixth it would refuse. T553 switches them to `STEPS`.
   - `web/src/tests/steps.test.mjs` compared `steps.ts` with every `PipelineStep(...)` row of `pipeline_steps.py`, and failed with the sixth row (checked). It now compares with the rows numbered 1 or more and pins the Python definition `ANALYSIS_STEPS = tuple(step for step in STEPS if step.number >= 1)`. `steps.ts` is unchanged.
   - `setup_tools.required_tools_for_step("gene_prediction")` is `[]` (no predictor yet) instead of a `ValueError`.
   - `docs/pipeline_five_steps.md` §1 has the Step 0 row and the amendment (cites board decision 65).
2. **Guard.** `gene_prediction/input_guard.py`, `check_single_sequence_input(path, max_sequence_bp) -> GuardResult` (pure, §2.1 of the spec has the table of codes).
   - A refusal is data (`GuardRefusal`: code, file, measured, limit, option or "no option changes this rule", message). Independent rules after the record count are all listed.
   - Records are counted lazily with Biopython, so a whole genome costs a count, not its memory.
   - It returns the uppercased sequence, its sha256, the sha256 of the file's bytes, the record id, the length, the N and ambiguity-code count, and the organism fields as `extract_taxonomic_metadata` reads them.
3. **Defaults.** `TOOL_DEFAULTS["gene_prediction"] = {"policy_version": "1.0.0", "max_sequence_bp": 1192580}` with the derivation. It is in `FIXED_SECTIONS` until T552 adds the config key (a non-fixed section needs one, and the Snakemake config tests enforce it). The default strategy name is `gene_prediction.DEFAULT_STRATEGY = "combined"`, not a table key: the workflow test that scans rules for repeated defaults refuses a `strategy` key in the table.
4. **CLI.** `funsuite gene-prediction (<sample_dir> | --assembly FILE) --output-dir DIR [--max-sequence-bp N] [--strategy NAME] [--cpus N] [--timeout-min M] [--log-dir DIR] [--check-input]`.
   - `--check-input` runs the guard alone and exits 0 or 1; it needs no `--output-dir`.
   - A run checks the input and then fails (exit 1) naming T549, T550 and T559.
   - A refused input exits 1 with each reason on stderr.
   - A usage error exits 2.
   - `--timeout-min` has no per-command key (like `bgc-mining`): `TOOL_TIMEOUTS_MIN` gets the predictors' keys with T549/T550.
   - The command is registered in `tests/test_cpus.py` and `tests/test_log_directory.py`.
5. **Spec.** `docs/gene_prediction.md` is the pack's draft, with §1–§3 rewritten to what exists and §4–§8 each marked with the cards that build them. README, CLAUDE.md and `tests/fixtures/README.md` are updated.

**Guard cases** (`tests/test_gene_prediction_input_guard.py`, 51 tests, all synthetic; the 81,849 bp and 1,192,581 bp records are generated in the test): a single 81,849 bp record passes; a two-record FASTA is refused with "2 records"; 1,192,581 bp is refused at the default and passes with `--max-sequence-bp 1200000` (the value is reported), and 1,192,580 passes (inclusive); an annotated GenBank is refused; a folder with two FASTA files is refused (the first is not picked); IUPAC codes and lowercase pass and are uppercased; a protein FASTA is refused. More: GFF3 beside the FASTA (both input modes), no file, an unknown extension, an empty file, a header with no sequence, a CONTIG-only GenBank, a 14-record genome, RNA, all-N, several reasons at once, the organism fields, the committed fixtures equal the generator's output, the guard writes nothing.

**Not done / for later cards**
- `results/<sample>/gene_prediction/` must be added to the directories BGC Mining's tool-prediction scan skips (`base.py`, "never hold a mining tool's predictions") and to `step_reports` when T547/T551 write it; nothing writes it yet.
- The Snakemake config key `gene_prediction.max_sequence_bp`, `gene_prediction.strategy` and `FIXED_SECTIONS` removal are T552; `test_rules_forward_the_config_without_a_fallback` refuses a rule that repeats a table key by name, so T552 will meet it for `max_sequence_bp`.

Commands: `funsuite gene-prediction --assembly tests/fixtures/gene_prediction/synthetic_single.gbk --output-dir /tmp/gp --check-input`; `python -m pytest tests/test_pipeline_steps.py tests/test_gene_prediction_input_guard.py -q`.
