# T378 · Config: `dirs:` is documented but nothing reads it (read it or retire it)

**Status:** todo (decided 2026-10-21, decision 43: option A, retire `dirs:`)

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

(empty until the card is run)
