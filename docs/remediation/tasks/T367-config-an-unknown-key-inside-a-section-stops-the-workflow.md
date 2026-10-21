# T367 · Config: an unknown key inside a section (`chemical_structure.engin`) stops the workflow when it is parsed

**Status:** todo

**Feature:** Five steps (follow-up of T250)

Workflow · effort S–M · depends on: none (`origin/main`) · spec: decision 39 (T249's §7 Q3), decision 42 (SUBKEYS, option A), `config/README.md` "Steps are named by their function; unknown keys stop the workflow (T250)"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, the skill `.claude/skills/snakemake-workflow-best-practices`, the decisions named above and the files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked: "Unknown keys inside a step's config section. Top-level and tools: keys are refused at
parse time; a typo inside a section (chemical_structure.engin) is still ignored." The user chose **A, "Refuse them too"** (no
note).

T250 (decision 39, Q3) made `workflow/rules/common.smk` refuse an unknown top-level key (`CONFIG_TOP_LEVEL_KEYS`) and an
unknown key of `tools:` (`TOOLS_CONFIG_KEYS`) when the workflow is parsed, a dry run included (`_unknown_keys`,
`_check_config_keys`), and left the sections' own keys unchecked on purpose (T250's Outcome: "Q3 asks for 'the top-level keys'
to be checked (spec §7); the sub-keys of the step sections are not checked, as before").

On `origin/main` (`5769ba7`) the keys of these sections are checked: `tools:`, `timeouts:` (`TIMEOUT_CONFIG_KEYS`,
`_check_timeouts`), `consolidation:` (`CONSOLIDATION_CONFIG_KEYS`, `_check_consolidation_keys`), `bgc_annotate:`
(`BGC_ANNOTATE_CONFIG_KEYS`, `_check_bgc_annotate`) and `chemical_structure.paras` (`CHEMICAL_STRUCTURE_PARAS_KEYS`,
`_check_chemical_structure_paras`). Three checks refuse retired keys with a message of their own
(`RETIRED_CHEMICAL_STRUCTURE_KEYS`, `RETIRED_NPCLASSIFIER_KEYS`, `REMOVED_CONTAINER_KEYS`). Every other section is read as
`config.get(<section>, {}).get(<key>, <default>)`, so a misspelt key (`chemical_structure.engin`,
`antismash.annotation_profle`, `bigscape.cutof`) runs the default in its place without a word: the failure T250 removed for
the top level.

The sections whose keys nothing checks today (keys of `config/config.yaml`): `dirs`, `containers`, `antismash`, `fbgm`,
`funbgcex`, `icsbgc`, `cassis`, `starfish`, `corefinder`, `mibig_blast`, `bigscape`, `chemical_structure` (its own keys;
`paras` is checked), `chemical_classification` (and its `chamois`), `bioactivity_properties` (and its `admet_ai`),
`npclassifier` (its retired keys only), `classyfire` and `deeppk`.

## Task card

Files: `workflow/rules/common.smk` (a tuple of known keys per section beside `CONFIG_TOP_LEVEL_KEYS`, and one check that
reuses `_unknown_keys`), `tests/test_config_step_keys.py` (each tuple equal to what the workflow reads; a misspelt key of each
section refused), `config/README.md` (the T250 section and the paragraph that lists what a dry run fails on), `README.md` (the
config example's comment), `CLAUDE.md` ("Setup & preflight": the parse-time checks), `docs/pipeline_five_steps.md` (§7 Q3, if
it says the sections' keys are not checked).

Do:
1. For every section that is a mapping, take its known keys from what reads it, not from the shipped config:
   `workflow/Snakefile` (the targets and the `onstart` gate), `workflow/rules/*.smk` (`params:`, `resources:`, `threads:`; for
   example `rule_cpus(section)` reads an optional `<section>.threads` that the shipped config leaves out), the rule scripts under
   `workflow/scripts/` (adapters, strategies, `run_*.py`) and the helpers the gate calls
   (`chemical_structure_paras_from_config`, `chemical_classification_options_from_config`,
   `bioactivity_properties_options_from_config`, `rest_settings_from_config`). A nested section
   (`chemical_classification.chamois`, `bioactivity_properties.admet_ai`) gets its own tuple, as `chemical_structure.paras`
   has.
2. Refuse an unknown key with T250's generic line ("Unknown key(s) in the '<section>' config section: ... Known keys: ..."):
   no alias and no message naming an old key. A retired key keeps its own message (its check runs first, so
   `chemical_structure.maspr_startup_timeout` and the `npclassifier:` REST keys still say what replaced them).
3. Keep the tuples equal to the readers with a test, as `test_every_section_the_workflow_reads_is_a_known_top_level_key` does
   for the top level, so a key added to a reader without its tuple (or the reverse) fails the unit tier.
4. A real dry run of the integration config with one misspelt key per section stops at parse with that section's line; the
   shipped configs (`config/config.yaml`, `.tests/integration/config/config.yaml`) still parse and plan the same jobs as the
   base.

Verify:

```bash
python -m pytest tests/test_config_step_keys.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
```

Commit: `feat(workflow): refuse an unknown key inside a config section`

## Outcome

(empty until the card is run)
