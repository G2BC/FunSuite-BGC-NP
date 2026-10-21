# T367 · Config: an unknown key inside a section (`chemical_structure.engin`) stops the workflow when it is parsed

**Status:** done (t367-unknown-config-sub-keys-are-refused, <this commit>; every section's keys checked at parse from `CONFIG_SECTION_KEYS`, kept equal to the readers by a test that measures them and kills 16 of 16 mutants; unit tier 5051 passed (base 5038), ruff 0, snakefmt clean, both shipped configs plan the same 13 jobs as the base, a real `snakemake -n` with one misspelt key per section stops at parse for all 24 sections; not verified: a real (non-dry) run, which the parse check precedes; new card T378 for `dirs:`, which nothing reads)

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

Done on 2026-10-21 on `t367-unknown-config-sub-keys-are-refused` (base `origin/docs-board-decision-42` `47e1fee`, which is
`origin/main` `5769ba7` plus the board's decision 42).

**What the workflow refuses now.** `_check_config_keys` (`workflow/rules/common.smk`) checks the top level (T250) and every
section of `CONFIG_SECTION_KEYS`, one entry per section path: `dirs`, `containers`, `tools`, `timeouts`, the 14 sections of a
rule, the three nested ones (`chemical_structure.paras`, `chemical_classification.chamois`, `bioactivity_properties.admet_ai`)
and `npclassifier`, `classyfire`, `deeppk` (24 entries). Each unknown key gets T250's generic line, one per section, every
section is checked before the workflow stops, and a last line names each unknown key by its path:

```text
Unknown key(s) in the 'chemical_structure' config section: engin. Known keys: engine, maspr_env, maspr_k, maspr_flank, paras, threads, mem_mb, time_min.
Remove or rename them (chemical_structure.engin): the workflow would not read them (config/README.md).
```

A section that is not a mapping (`antismash: full`, `tools: [antismash]`) is refused too, naming the keys it takes (before,
`tools: [...]` listed its items as unknown keys, and a scalar section crashed in a rule file); an empty (null) section is
skipped by the check, as before. The removed-key checks run first and keep their own messages (`containers.cassis` /
`containers.icsbgc` already ran first; `RETIRED_CHEMICAL_STRUCTURE_KEYS` and `RETIRED_NPCLASSIFIER_KEYS` moved above the key
check). The separate unknown-key checks of `consolidation:` (`_check_consolidation_keys`, removed), `bgc_annotate:`,
`chemical_structure.paras` and `timeouts:` were folded into the one check; their other checks (strategy, PARAS model, positive
minutes, captain distance) are unchanged. The tuples they used keep their names (`CONSOLIDATION_CONFIG_KEYS`,
`BGC_ANNOTATE_CONFIG_KEYS`, `CHEMICAL_STRUCTURE_PARAS_KEYS`, `TIMEOUT_CONFIG_KEYS`) and are the table's entries;
`RULE_CONFIG_KEYS` (`threads`, `mem_mb`, `time_min`) is shared by every rule's section, and `CONTAINERIZED_TOOLS` moved below
`BGC_MINING_ANNOTATION_TOOLS` so that the test harnesses that run common.smk from there see it. The consolidation and
`bgc_annotate` messages changed wording ("Known keys: ..." in place of "The ... rule reads only ..."); the pinned test strings
still hold.

**Where the known keys come from (step 1).** From the readers, never from the shipped config. What changed against the
shipped keys: `threads` in every rule's section (read by `rule_cpus`, set by neither shipped config), `cassis.max_frequency`
(read by the CASSIS adapter's `elif`), and the opt-in `enabled` switches. Not config keys, now refused: `antismash_dir`
(`run_mining_tool.py` sets it from the rule's antiSMASH input; before, a user's `icsbgc.antismash_dir` reached
`--antismash-dir` when antiSMASH was not in `tools.bgc_mining`), `timeout_min` (set from `timeouts:`), the standalone
adapters' `output_name` / `workdir_name` / `jobs` (no rule hands them a section) and the code constants of
`TOOL_DEFAULTS["bgc_annotate"]` (`FIXED_SECTIONS`). `dirs:` keeps its four documented keys although nothing reads them
(card T378).

**Kept equal to the readers (step 3).** `tests/test_config_step_keys.py::TestEverySectionKnowsItsKeys` measures what is read
in each section and compares it with its entry, both ways: regular expressions over the rule files and the Snakefile
(`config.get("s", {}).get("k"`, `(config.get("s") or {}).get("k"`, `config["s"]["k"]`, `rule_cpus("s")`, one alias and the
MEME loop of `onstart`; any other `config.get(` / `config[` there fails the test, so a read in a new form is never missed), and
recording sections (a `dict` that notes every `get`, `[]` and `in`) handed to every reader a rule hands a whole section to (the
seven mining adapters, the three structure strategies, the classification and bioactivity strategies, found by their
`<param>=config.get("<section>", {})` in the rules: a new hand-off fails the test until it is measured), to the gate's helpers
(`chemical_structure_paras_from_config`, `chemical_classification_options_from_config`,
`bioactivity_properties_options_from_config`, `rest_settings_from_config`), to `ClassyFireConfig` / `DeepPKConfig.from_mapping`
and to the checks of common.smk, once with every key set (switches on) and once without each key (which reaches the CASSIS
`max_frequency` branch). The same class checks that every `TOOL_DEFAULTS` key of a configurable section is known, that every
key either shipped config sets is known, and that the starfish, ClassyFire and Deep-PK adapters' own key lists equal their
entries. Mutation check (a scratch script, not committed): 16 of 16 mutants killed (an extra or a missing key in
an entry, a nested or a REST key missing, a new read in an adapter, a strategy, `from_mapping`, a gate helper, a rule, the
Snakefile or a common.smk check, a read in an unknown form, a new hand-off, the check skipping nested sections or the paths
line, a removed-key check moved after the key check).

**Measured (step 4).** A real `snakemake -n --configfile <integration config with one misspelt key>` (Snakemake 9.27.0) for
each of the 24 sections: exit 1 at parse with that section's line, 0 jobs planned, all 24 (`antismash.annotation_profil`,
`chemical_structure.engin`, `chemical_structure.paras.enable`, `tools.bgc_minin`, `timeouts.antismas`, `dirs.genome`,
`containers.starfis`, ...). `chemical_structure.maspr_startup_timeout` still gets its "Removed key(s)" message. The two shipped
configs (`.tests/integration/config/config.yaml`, and `config/config.yaml` with the integration sample sheet) plan the same 13
jobs as the base, the dry-run output identical once the date, the workflow id and the order of Snakemake's
"Input files updated by another job" set are normalised. The unit test tier adds one real dry run with a misspelt key in every
section at once.

**Not changed, noticed.** An empty section (`antismash:` with nothing under it) still stops a real parse with an
`AttributeError` in the rule file that reads `config.get("antismash", {}).get("mem_mb", ...)` (a null value is not the `{}`
default); `tools:` empty does the same in common.smk. Pre-existing, the same on the base; not carded.

**Docs.** `config/README.md` (the T250 section, now T250/T367, with the message, the nested sections, the keys that are not
config keys and the removed keys; the list of what a dry run fails on), `config/config.yaml` (header comment; the `dirs:`
comment names T378), `README.md` (the config example's comment), `CLAUDE.md` ("Setup & preflight", the parse-time checks),
`docs/pipeline_five_steps.md` (§7 Q3, an "Extended 2026-10-21" line), and the docstrings of the ClassyFire, Deep-PK,
ADMET-AI and CHAMOIS option readers that said unknown keys are ignored.

**New card.** T378 (`dirs:` is documented but nothing reads it: retire it, read it, or keep it as documentation; a decision for
the user, recommendation A, retire).
