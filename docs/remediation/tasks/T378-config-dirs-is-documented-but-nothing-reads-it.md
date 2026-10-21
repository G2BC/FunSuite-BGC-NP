# T378 · Config: `dirs:` is documented but nothing reads it (read it or retire it)

**Status:** done (t378-retire-the-dirs-config-section, <this commit>; option A: `dirs:` left both shipped configs, `CONFIG_TOP_LEVEL_KEYS` and `CONFIG_SECTION_KEYS`, and a config that sets it stops at parse with a removed-key message naming `--directory` (and `--conda-prefix`), checked before the unknown-key check; no reader of `dirs` found (T367's measurement plus a new scan of `workflow/`, both Snakefiles and `src/`); the integration dry run plans the same 13 jobs as the base, identical after normalising dates, ids, the config MD5 and set order; real dry runs of the old integration config and the old `config/config.yaml` show the refusal; `tests/test_config_step_keys.py` 34 passed, `pytest -m "not integration"` 5192 passed, 83 deselected, 0 failed; not verified: a real (non-dry) run under `--directory`, by design of the card)

**Feature:** Five steps (follow-up of T367)

Workflow · effort S (option A) to M (option B) · depends on: T367 (`CONFIG_SECTION_KEYS`) · spec: decision 42 (SUBKEYS: a
setting the workflow does not read must not be accepted silently), `config/README.md` "Steps are named by their function;
unknown keys stop the workflow"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, the skill
`.claude/skills/snakemake-workflow-best-practices`, decision 42 and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 43)

- Option A, retire it (the recommendation). `dirs:` leaves `config/config.yaml`, `.tests/integration/config/config.yaml`, `config/README.md` and every doc that describes it. T367's key table drops the section, so a config that sets it is refused at parse with a message that names Snakemake's `--directory` (which relocates a whole run).

## Why this card exists (found by T367, 2026-10-21)

`config/config.yaml` documents a `dirs:` section ("General directory layout": `genomes: data/genomes`, `results: results`,
`logs: logs`, `tmp: tmp`) and `.tests/integration/config/config.yaml` sets it to `.tests/integration/{data/genomes,results,logs,tmp}`.
No rule, rule script, adapter, strategy, `onstart` gate or helper reads it: T367 measured every reader of every section
(`tests/test_config_step_keys.py::TestEverySectionKnowsItsKeys::test_each_entry_is_exactly_what_its_readers_read`, which
asserts that nothing reads `dirs:`). The paths are written into the code instead: `results/{sample}/...` and
`logs/{sample}/...` in every rule of `workflow/rules/*.smk`, `GENOMES_DIR = "data/genomes"` in `common.smk`,
`shell("mkdir -p results logs tmp")` in the `onstart` block, `Path("results") / sample` in `run_mining_tool.py` (CoreFinder).

So `dirs.results: /scratch/run1` is accepted and ignored: the run writes to `results/` of the working directory. That is the
failure decision 42 removed for a misspelt key (T367 refuses `dirs.result`), left for a correctly spelt one. The integration
config's own `dirs.results: .tests/integration/results` is ignored the same way.

T367 kept the four keys accepted (`CONFIG_SECTION_KEYS["dirs"]`, with a comment naming this card), because a documented
config key must not start failing without a decision.

## Decision needed from the user

- **A. Retire `dirs:`** (recommended). Remove it from both shipped configs, from `CONFIG_TOP_LEVEL_KEYS` and from
  `CONFIG_SECTION_KEYS`. A config that still has it then stops at parse. Either with T250's generic line (no alias, no
  message of its own, as decision 30 did for the numbered keys) or with a removed-key message of its own, like
  `REMOVED_CONTAINER_KEYS`, saying that Snakemake's `--directory` moves `results/`, `logs/` and `tmp/` and `samples:`
  locates the genomes. Snakemake's `--directory` already relocates the run, so nothing is lost.
- **B. Read it.** Make every rule path, `GENOMES_DIR`, the `onstart` `mkdir`, the rule scripts and the T250/T145 sample
  discovery follow `dirs.*`. That means about 60 `results/` and `logs/` path literals in the rule files, `common.smk` and the Snakefile, and every test
  that pins a path (`tests/test_workflow_patterns.py`). The web runner and the CLI keep their own layout (`results/<sample>/`,
  `docs/data_dictionary.md` §0b), so a results tree written elsewhere must still be one `funsuite view` can read.
- **C. Keep it as documentation** and say in `config/config.yaml` and `config/README.md` that the workflow does not read it.

## Task card (after the decision)

Files: `config/config.yaml`, `.tests/integration/config/config.yaml`, `workflow/rules/common.smk` (`CONFIG_TOP_LEVEL_KEYS`,
`CONFIG_SECTION_KEYS`), `tests/test_config_step_keys.py`, `config/README.md`, `README.md` (if it names `dirs`), and for B
every rule file, `workflow/Snakefile` and `workflow/scripts/run_mining_tool.py`.

Verify:

```bash
python -m pytest tests/test_config_step_keys.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
```

Commit (A): `feat(workflow): retire the dirs config section nothing read`

## Outcome

Option A, as decided (decision 43), on `t379-full-profile-drops-bacteria-only-options` (T379, which also edited
`config/config.yaml` and `config/README.md`).

- **Readers, checked before removing.** Nothing reads `dirs`: T367's measurement
  (`test_each_entry_is_exactly_what_its_readers_read`) and a new scan (`TestTheDirsSectionIsRemoved.test_nothing_reads_it`:
  `.get("dirs"` / `["dirs"]` in `workflow/**/*.smk|py`, `workflow/Snakefile`, the root `Snakefile` and
  `src/funsuite_bgc_np/**/*.py`, which holds the web runner and the CLI) find none. The paths stay where they were written:
  `results/{sample}/...`, `logs/{sample}/...` in the rules, `GENOMES_DIR`, the `onstart` `mkdir -p results logs tmp`.
- **`workflow/rules/common.smk`.** `dirs` left `CONFIG_TOP_LEVEL_KEYS` and `CONFIG_SECTION_KEYS`. New
  `RETIRED_TOP_LEVEL_KEYS` + `_check_retired_top_level_keys()`, called after the other removed-key checks and before
  `_check_config_keys()`, refuses a top-level `dirs` whatever it holds (a mapping, `{}`, null, a string), naming the keys it
  sets (`dirs (dirs.genomes, dirs.logs, dirs.results, dirs.tmp)`), with one message: nothing ever read it, where a run
  writes, `--directory <dir> (-d)` to run elsewhere (relative config paths then read from `<dir>`), and
  `--conda-prefix <project>/.snakemake/conda` with `--use-conda`, because Snakemake 9.27's `Env._get_hash` hashes the real
  path of the conda prefix, so a run in another directory would otherwise build every rule environment again instead of
  using what `funsuite setup` built (phase 3) under the project's `.snakemake/conda`. Without its own check the generic
  line would refuse it too (`Unknown key(s) at the top level of the config: dirs.`), which a test pins.
- **Configs.** `config/config.yaml` loses the section; its comment now says where a run writes and names
  `snakemake --directory`. `.tests/integration/config/config.yaml` loses its section (its `samples:` and the sheet's
  relative path are read from the project root, where the dry run starts).
- **Docs.** `config/README.md`: the key-check paragraph and the removed-key list, and a new section "Where a run writes:
  the directory Snakemake runs in (`dirs:` removed, T378)" with the message, what `--directory` moves and reads, the
  `--conda-prefix` need and an example. `README.md`: a "Where a run writes" note under "Canonical Workflow Execution", and
  the dry-run note now lists an unknown or removed config key among the parse-time refusals.
- **`--directory`, measured on Snakemake 9.27.0** (dry runs from the worktree into a scratch directory): with a sheet of
  absolute paths it plans the same 13 jobs and makes `.snakemake/` in `<dir>`; a sheet's relative `path` is refused as
  `does not exist (read from <dir>)`; with no `--configfile` the workflow's own `configfile: "config/config.yaml"` is looked
  up in `<dir>` and fails; `--configfile` and `--snakefile` are made absolute at the invocation directory
  (`ConfigSettings._get_configfiles`, `SnakemakeApi` before `WorkdirHandler.change_to()`).
- **Tests** (`tests/test_config_step_keys.py`): `NOT_MEASURED` drops `dirs`; the shipped configs must not hold it; the
  misspelt-key dry run's last line starts at `containers.starfis`; new `TestTheDirsSectionIsRemoved` (no known key, a
  removed-key entry, no reader with a scan that sees one, the refusal for five values, its message before the unknown keys,
  `config/README.md` quoting the message's start and end) and a real dry run of the integration config with its old
  section back (refused, naming `--directory`, no job) and without it (every step planned). Four mutants (the check's call
  dropped, `dirs` back in the top-level keys, a `config.get("dirs", {})` reader in `common.smk`, `dirs:` back in
  `config/config.yaml`) each fail the file (8, 3, 2 and 2 tests).

Verify: `python -m pytest tests/test_config_step_keys.py -q` 34 passed, 121 subtests; `pytest -m "not integration"` 5192 passed, 83 deselected, 0 failed; `ruff check src workflow
tests` all checks passed; `uvx snakefmt==2.0.3 --check workflow Snakefile` 8 files unchanged; `snakemake -n --configfile
.tests/integration/config/config.yaml` rc 0, 13 jobs, identical to the base's plan after normalisation; the base's
integration config and `config/config.yaml` (with `dirs:`) stop that dry run with the new message.
