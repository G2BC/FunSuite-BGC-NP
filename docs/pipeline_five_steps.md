# Five steps: inventory, names and migration plan

Spec of the five-step renumbering (card T249, decision 30 of `docs/remediation/README.md`). Written 2026-10-19 on
`docs-board-five-steps-and-bgc-annotate-cards` (`c492334`, which is `main` `11416da` plus the board import). **Status:
approved by the user on 2026-10-19** (decision 39: the decided names, §7 Q2–Q4 as recommended, Q5 changed).
T292 (rename BGC-MAC/BGC-MAP's `bgc_annotation` names) runs first, then T250–T254 execute this file.

## 1. What is decided

| Step | Number (badges, stage order, docs titles only) | Id, kebab-case (CLI, web) | Id, snake_case (config, modules, rules, directories, files) | Display title |
|---|---|---|---|---|
| Gene prediction (new, opt-in; T546, board decision 65) | Step 0 | `gene-prediction` | `gene_prediction` | Gene Prediction |
| Mining | Step 1 | `bgc-mining` | `bgc_mining` | BGC Mining |
| Annotation (new) | Step 2 | `bgc-annotate` | `bgc_annotate` | BGC Annotate |
| Structure (was Step 2) | Step 3 | `chemical-structure` | `chemical_structure` | Chemical Structure |
| Classification (was Step 3) | Step 4 | `chemical-classification` | `chemical_classification` | Chemical Classification |
| Bioactivity (was Step 4) | Step 5 | `bioactivity-properties` | `bioactivity_properties` | Bioactivity & Properties |

- A step number appears only in a UI badge ("Step 3"), in the order of the stages and in a docs title. Everything else
  is named by the step's function.
- The numeric names are **removed outright**: `tools.stepN`, `timeouts.stepN`, top-level `stepN:`, the flat
  `step2_engine` / `step3_method` / `step4_model`, the CLI aliases `step1`–`step4`, the deprecated `annotate`, and
  the old step command names. There is no alias and no message that names an old key.
- `consolidate`, `mine-consolidate` and the per-tool commands (`funsuite antismash`, `smips`, `maspr`, `paras`,
  `bgc-mac`, …) keep their names (the user, 2026-10-19).
- Steps 2 and 3 both start after Step 1 and run in parallel. **Step 4 waits for both** (T602, the user's decision of 2026-10-31, "join after both": §5.2) and Step 5 for Step 4.
- **Step 0 (T546, amends decision 30; board decision 65, the user's answers of 2026-10-29).** Gene Prediction is an
  opt-in step before BGC Mining, on exactly one small genomic sequence per file (`docs/gene_prediction.md`).
  - It does not renumber the five: its number is 0, so the five headings stay "Step N/5" and its own reads "Step 0/5 —
    Gene Prediction" (`pipeline_steps.step_position` counts to the highest number, not to the number of entries).
  - `pipeline_steps.STEPS` holds all six; `ANALYSIS_STEPS` is the five every run makes. BGC Mining's `after` stays `()`: the
    edge Step 0 → Step 1 exists only in a run that asks for Step 0.
  - The web job's stages are the five until the web gets Step 0's box and stage (T553).
  - Under Snakemake and on the command line the edge exists since T552: `gene_prediction.enabled: true` runs the rule `gene_prediction` before every mining
    rule, and `funsuite bgc-mining --from-gene-prediction` / `funsuite consolidate --from-gene-prediction` read Step 0's GenBank by name and refuse a stale
    one (`docs/gene_prediction.md` §3.1). Off (the default), the plan is what it was.
- Results trees, reports and web jobs written before the renumbering need not load. A reader that meets one stops with a
  message saying it predates the five-step layout and must be re-run (§4).

## 2. Inventory (current tree, `c492334`)

Command (the card's regular expression, run with PCRE: see the note below):

```bash
git grep -n -P '[Ss]tep[ _-]?0?[1-5]\b|step_0[1-5]|step[1-5]_' -- . ':!docs/remediation'
```

| Count | Card (`f1f9320`) | `f1f9320`, PCRE | Now (`c492334`), PCRE |
|---|---|---|---|
| Files | 110 | 184 | 189 |
| Matching lines | — | 3,588 | 3,870 |
| Tokens | 1,739 | 4,770 | 5,134 |

**Why the card's numbers differ.** The card's figures cannot be reproduced with its own expression. The expression needs
`\b` to mean a word boundary. With `git grep -E` on macOS it does not, and the same command finds 98 files and 1,380
tokens on `f1f9320` (101 files and 1,488 tokens now). With `-P` (PCRE, a real word boundary) it finds the numbers
above. Main grew by 5 files and 364 tokens between `f1f9320` and now (T243–T248, the PARAS and hint-drawing work).

**What the card's expression misses.** It needs a lower-case `step` followed by `_`, a word boundary or `step_0`, so
it skips three kinds of names that T251–T253 must rename too:

- CamelCase names (`Step2StructurePredictor`, `Step2StructureReport`, `step2Record`, `Step2RoutingPanel`, …): 535
  tokens;
- upper-case constants (`STEP1_TOOLS`, `STEP2_PREDICTIONS_JSON`, `STEP2_PARAS_CARD`, …): 213 tokens in 22 files;
- step numbers held as plain integers (`"step": 2`, `STAGE_TIMED_STEPS = frozenset({2, 3, 4})`,
  `required_tools_for_step(2, …)`, `STEP_TOOL_ORDER[1]`, `stepFocus={2}`, `current_step`, `step_durations`): 99 lines
  in `src/`, `web/src/` and `workflow/`.

With the first two kinds added, the inventory holds **5,881 tokens in 189 files**.

**Classes.**

- (a) An orchestration number: a UI badge, a docs heading, a stage title or a `--help` title ("Step 2: …").
- (b) A code or config name: an identifier, a config key, a module, rule, file or test name, a docs path.
- (c) A persisted name: a results file or directory, a JSON field or value written to a report, a run-log directory.
- (d) Prose: a comment, docstring, docs sentence, UI sentence or test name read as a sentence.

The split between (a) and (d) is by line shape (a markdown heading, or a line with `stageName`, `badge`, `title`,
`label` or `help=`). It is approximate. Classes (b) and (c) are listed name by name in §3, so their counts are not
needed to run the migration.

| Area | Files | (a) | (b) | (c) | (d) | Tokens |
|---|---|---|---|---|---|---|
| `src/funsuite_bgc_np/` (package, without `server/`) | 41 | 23 | 230 | 73 | 486 | 812 |
| `src/funsuite_bgc_np/server/` | 4 | 28 | 193 | 6 | 147 | 374 |
| `workflow/Snakefile`, `workflow/rules/` | 6 | 0 | 121 | 9 | 70 | 200 |
| `workflow/scripts/` | 24 | 1 | 34 | 0 | 101 | 136 |
| `config/`, `.tests/` | 3 | 11 | 33 | 2 | 105 | 151 |
| `tests/` (pytest) | 41 | 0 | 973 | 263 | 766 | 2,002 |
| `web/src/` (sources) | 46 | 34 | 81 | 10 | 268 | 393 |
| `web/src/tests/` | 7 | 10 | 143 | 19 | 246 | 418 |
| `docs/` (outside `remediation/`) | 10 | 45 | 187 | 134 | 582 | 948 |
| `README.md`, `CLAUDE.md`, `AGENTS.md`, `.claude/` | 7 | 44 | 77 | 48 | 278 | 447 |
| **All** | **189** | **196** | **2,072** | **564** | **3,049** | **5,881** |

The counts come from a one-off classifier that applies these rules to every token; it is not committed. Rerun the grep
above for raw counts.

**Prose is not free.** Today "Step 2" means the structure step. After the renumbering "Step 2" is BGC Annotate. Every
class (d) sentence that names a step by number has to be rewritten, by T253 in the web and by T254 in the docs. Each
rewrite maps an **old number to the step's name** (or its new number) in **one pass**: never a chain of substitutions
(2 → 3, then 3 → 4, …), which would shift a sentence twice.

## 3. Rename table

The **owner** column says which card makes each change: T250 config, T251 code, rules and CLI, T252 persisted names,
T253 web (sources, tests and the job record the web reads), T254 docs.

### 3.1 Rule for identifiers not listed by name

For code identifiers of class (b) that §3.2–§3.9 do not list (local variables, helpers, test functions, test
classes), apply this substitution to the step part of the name (T251 in Python and Snakemake, T253 in TypeScript):

| Old fragment | snake_case | UPPER_CASE | CamelCase | lowerCamel | kebab |
|---|---|---|---|---|---|
| `step1`, `step_1`, `Step1`, `STEP1` | `bgc_mining` | `BGC_MINING` | `BgcMining` | `bgcMining` | `bgc-mining` |
| `step2`, `step_2`, `Step2`, `STEP2` | `chemical_structure` | `CHEMICAL_STRUCTURE` | `ChemicalStructure` | `chemicalStructure` | `chemical-structure` |
| `step3`, `step_3`, `Step3`, `STEP3` | `chemical_classification` | `CHEMICAL_CLASSIFICATION` | `ChemicalClassification` | `chemicalClassification` | `chemical-classification` |
| `step4`, `step_4`, `Step4`, `STEP4` | `bioactivity_properties` | `BIOACTIVITY_PROPERTIES` | `BioactivityProperties` | `bioactivityProperties` | `bioactivity-properties` |

Drop a word the substitution repeats (`Step3ChemicalClassifier` → `ChemicalClassifier`, not
`ChemicalClassificationChemicalClassifier`). Examples: `test_step2_runs_with_the_jobs_cpus` →
`test_chemical_structure_runs_with_the_jobs_cpus`; `TestOnstartStep3Flags` → `TestOnstartChemicalClassificationFlags`;
`step1_gate` → `bgc_mining_gate`; `STEP1_EXTENSION_GROUPS` → `BGC_MINING_EXTENSION_GROUPS`. A name with no step number
keeps its name unless a table below lists it.

### 3.2 Config keys (T250)

Both `config/config.yaml` and `.tests/integration/config/config.yaml`, and every reader of them (`workflow/Snakefile`,
`workflow/rules/*.smk`, `workflow/scripts/**`, `setup_tools.py`, `config/README.md`).

| Old | New | Notes |
|---|---|---|
| `tools.step1` | `tools.bgc_mining` | Entries unchanged (`antismash`, …, `consolidate`). |
| — | `tools.bgc_annotate` | New: BGC Annotate's annotators (T265; `["antismash_harvest"]` since T267, `["antismash_harvest", "interproscan_ingest"]` since T268, `["antismash_harvest", "interproscan_ingest", "context_ingest"]` since T269, `[..., "localization"]` since T275, `[..., "transcription_factors"]` since T276, `[..., "catalytic_integrity"]` since T277, `["antismash_harvest", "interproscan_ingest", "context_ingest", "reference_homology", ...]` since T270, `[..., "reference_homology", "eggnog_mapper", ...]` since T271, `[..., "eggnog_mapper", "dbcan", ...]` since T272, `[..., "eggnog_mapper", "kofamscan", "dbcan", ...]` since T492, `[..., "dbcan", "merops", ...]` since T273, `[..., "merops", "tcdb", ...]` since T274, `[..., "catalytic_integrity", "p450"]` since T278, `[..., "p450", "ec_predictor_hitec"]` since T471 (HIT-EC 2.0.0, the ML voter of the EC consensus; default-on, `bgc_annotate.hitec.enabled: false` leaves it out), reconciliation T279; since T316 `interproscan_ingest` runs InterProScan 6 and SMIPS on the BGC proteins, decision 41, and `interproscan` / `smips` left `tools.bgc_mining`). The step runs on every sample whatever it holds. |
| `tools.step2: ["structure"]` | `tools.chemical_structure: ["chemical_structure"]` | Entry value: open question 2. The legacy entry `maspr` is removed. |
| `tools.step3: ["classify"]` | `tools.chemical_classification: ["chemical_classification"]` | Entry value: open question 2. |
| `tools.step4: ["bioactivity"]` | `tools.bioactivity_properties: ["bioactivity_properties"]` | Entry value: open question 2. The legacy entry `predict` is removed. |
| `timeouts.step2` | `timeouts.chemical_structure` | Same value (1440). |
| `timeouts.step3` | `timeouts.chemical_classification` | Same value. |
| `timeouts.step4` | `timeouts.bioactivity_properties` | Same value. |
| — | `timeouts.bgc_annotate` | New (T265). |
| top-level `step2:` | top-level `chemical_structure:` | Every sub-key unchanged (`engine`, `maspr_env`, `maspr_k`, `maspr_flank`, `paras.enabled`, `paras.model`, `mem_mb`, `time_min`, `threads`, …). |
| top-level `step3:` | top-level `chemical_classification:` | Sub-keys unchanged (`method`, `chamois.enabled`, `mem_mb`, `time_min`, `threads`). |
| top-level `step4:` | top-level `bioactivity_properties:` | Sub-keys unchanged (`model`, `admet_ai.enabled`, `mem_mb`, `time_min`, `threads`). |
| — | top-level `bgc_annotate:` | New (T265): `strategy` (`ensemble`), `mem_mb`, `time_min`, `threads`. |
| flat `step2_engine` | removed | Read today as an override of `step2.engine` (`workflow/Snakefile` L188, `step_02_structure_prediction.smk` L25). |
| flat `step3_method` | removed | Same, `step_03_chemical_classification.smk` L25. |
| flat `step4_model` | removed | Same, `step_04_bioactivity_and_properties.smk` L23. |
| error texts `"step2.engine"`, `"step3.method"`, `"step4.model"`, `"tools.step1."`, `step2.paras…` (`workflow/scripts/factory.py` L229–254, `common.smk`, strategies) | `chemical_structure.engine`, `chemical_classification.method`, `bioactivity_properties.model`, `tools.bgc_mining.`, `chemical_structure.paras…` | |
| `rule_cpus("step2" \| "step3" \| "step4")`, `rule_timeout_min(smk, "stepN")`, `run_step_command(…, timeout_key="stepN")` | the new section names | T250 with T251. |
| `defaults.TOOL_TIMEOUTS_MIN["step2" \| "step3" \| "step4"]` (`defaults.py` L98–100) | `["chemical_structure" \| "chemical_classification" \| "bioactivity_properties"]` (+ `bgc_annotate`) | |
| `_check_step2_retired_keys` (`common.smk` L449–462; refuses the `step2:` keys retired by T190) | `_check_chemical_structure_retired_keys`, reading `chemical_structure:` | The T190 refusals stay; only the section is renamed. |

### 3.3 CLI commands (T251)

| Current name and aliases (`src/funsuite_bgc_np/cli.py`) | New name | What happens to the old names |
|---|---|---|
| `mine`, alias `step1` (L695) | `bgc-mining` | Removed. |
| — | `bgc-annotate` | New (T265). |
| `structure`, aliases `predict-structure`, `step2` (L1494) | `chemical-structure` | Removed. |
| `classify`, aliases `classify-chemical`, `step3` (L1748) | `chemical-classification` | Removed. |
| `bioactivity`, aliases `predict`, `predict-bioactivity`, `step4` (L1821) | `bioactivity-properties` | Removed. |
| `annotate` (deprecated alias of Step 1 consolidation, default output `results/annotations`; L1889, dispatch L3537) | — | Removed. Its name is no longer free for reuse: `bgc-annotate` is the annotation step. |
| `mine-consolidate`, alias `consolidate` (L1352) | unchanged | Kept (the user, 2026-10-19). |
| `view` (`serve`, `server`), `setup`, every `bootstrap-*`, every per-tool command (`antismash`, `fbgm`, `funbgcex`, `icsbgc`, `cassis`, `smips`, `starfish`, `corefinder`, `bigscape`, `mibig-blast`, `maspr`, `paras`, `npclassifier`, `classyfire`, `chamois`, `bgc-mac`, `bgc-map`, `admet-ai`, `deeppk`, `ripp`, …) | unchanged | Kept. |

`bootstrap-bgc-mac-map` (aliases `bootstrap-bgc-mac`, `bootstrap-bgc-map`), `bgc_mac_map.bgc_mac_map_root()` and
`FUNSUITE_BGC_MAC_MAP_DIR`'s default `third_party/bgc_mac_map` (the only one: the `~/.funsuite` fallback was dropped by
the user's answer of 2026-10-19) are BGC-MAC/BGC-MAP's per-tool names and are kept. Until T292 they were named after its upstream repository, `EvoCatalysis/BGC_annotation`;
T292 renamed them (open question 5), and only that repository's own name is left.

argparse rejects an unknown subcommand by itself (`invalid choice`), so a removed name stops with argparse's own
message and nothing runs. The `--help` titles of the step commands drop the number: `help="BGC Mining: …"`,
`"Chemical Structure: …"`, and so on (class (a) text outside a UI badge).

Every caller of the old names changes with the CLI: `workflow/scripts/strategies/*.py` (they build `funsuite structure`,
`classify`, `bioactivity` command lines), `server/pipeline_runner.py` (`step2_command` builds
`funsuite structure`), `tests/`, `README.md`, `config/README.md`, `docs/`, `CLAUDE.md`.

### 3.4 Python modules, classes, functions and constants (T251)

| Old | New |
|---|---|
| — | `src/funsuite_bgc_np/pipeline_steps.py` (new): the one Python catalogue of the five steps (snake id, kebab id, number, display title, the steps it waits for). `reporting`, `base`, `setup_tools`, `cli` help titles and `server/job_manager` read it, so no other module spells a step's number or title (recommended; T253 serves it to the web) |
| `src/funsuite_bgc_np/step2_structure_predictor.py` | `src/funsuite_bgc_np/chemical_structure.py` |
| `src/funsuite_bgc_np/step3_chemical_classifier.py` | `src/funsuite_bgc_np/chemical_classification.py` |
| `src/funsuite_bgc_np/step4_bioactivity_properties.py` | `src/funsuite_bgc_np/bioactivity_properties.py` |
| `Step2StructurePredictor` | `ChemicalStructurePredictor` |
| `Step3ChemicalClassifier` | `ChemicalClassifier` |
| `Step4BioactivityPropertiesPredictor` | `BioactivityPropertiesPredictor` |
| `Step3Input`, `Step4Input`, `read_step4_input` | `ChemicalClassificationInput`, `BioactivityPropertiesInput`, `read_bioactivity_properties_input` |
| `step2_warning()` (`step2_structure_predictor.py` L368) | `chemical_structure_warning()` |
| `consolidation/models.py`: `Step2StructureReport`, `Step3ClassificationReport`, `Step4BioactivityReport` | `ChemicalStructureReport`, `ChemicalClassificationReport`, `BioactivityPropertiesReport` (T251 renames the classes; their fields are §3.6) |
| — | `BgcAnnotateReport` (new, T263) |
| `step_reports.py`: `STEP1_REPORT`, `STEP1_WITH_STRUCTURES_REPORT`, `STEP2_REPORT`, `STEP3_REPORT` | `BGC_MINING_REPORT`, `BGC_MINING_WITH_STRUCTURES_REPORT`, `CHEMICAL_STRUCTURE_REPORT`, `CHEMICAL_CLASSIFICATION_REPORT` (values: §3.6) |
| `server/pipeline_runner.py`: `STEP2_PREDICTIONS_JSON`, `STEP2_STACHELHAUS_TSV`, `STEP2_ROUTES_TSV`, `STEP2_SVG_DIR`, `STEP2_TOOL_CARDS`, `STEP2_PARAS_CARD`, `STEP2_PARAS_MODEL`, `STEP2_ENGINE`, `STEP2_SKIPPED`, `STEP3_CLASSIFICATION_JSON`, `STEP3_CLASSIFICATION_TSV`, `STEP4_BIOACTIVITY_JSON`, `STEP4_BIOACTIVITY_TSV` | the §3.1 rule (`CHEMICAL_STRUCTURE_JSON`, …, `BIOACTIVITY_PROPERTIES_TSV`); values: §3.6 |
| `step2_command`, `_step2_env`, `_report_step2_status`, `run_step2`, `_write_step2`, … | the §3.1 rule |
| `setup_tools.py`: `required_tools_for_step(step: int, …)` (L323) | `required_tools_for_step(step: str, …)` taking a snake_case step id (`"chemical_structure"`, …) |
| `setup_tools.py`: `step2_python()`, `step2_paras_from_config`, `step3_options_from_config`, `step4_options_from_config` | `chemical_structure_python()`, `chemical_structure_paras_from_config`, `chemical_classification_options_from_config`, `bioactivity_properties_options_from_config` |
| `base.py`: `STEP_TOOL_ORDER: dict[int, …]` (L93), the `step: int` of a registered tool, `resolve_tools_for_step(step)` | keyed by the snake_case step id (`STEP_TOOL_ORDER["bgc_mining"]`, …) |
| `mining.py`: `register_step1_tools`, `step1_option_names`, `check_step1_options` | `register_bgc_mining_tools`, `bgc_mining_option_names`, `check_bgc_mining_options` |
| `server/app.py`: `step1_rejection_message`, `is_allowed_step1_file`, `_check_step1_upload`, `STEP1_EXTENSION_GROUPS`, `STEP1_ALLOWED_EXTENSIONS` | the §3.1 rule (`bgc_mining_rejection_message`, `is_allowed_bgc_mining_file`, …); the web copy (`HomePage.tsx`) changes with it in T253, and `frontendGuidelines.test.mjs` keeps comparing the two |
| `reporting.py`: `STEP_DIR_NAMES` keyed `1`–`4`, `PipelineReporter.start_step(step: int, …)` / `complete_step(step: int)` | keyed by the snake_case step id (values: §3.6) |
| `reporting.py`: `STEPS` titles (`"BGC Mining (Identification and Annotation)"`, `"Chemical Structure Prediction"`, …) and the terminal lines `Step {step}/4 — …` (L426, L447, L499) | the catalogue's display titles; the terminal keeps the number as stage order: `Step 3/5 — Chemical Structure`. Step 1's title drops "and Annotation", which is Step 2's name now (also the `mine` help, L698, and `PIPELINE_STEPS`' "BGC Mining & Mobilome") |
| Loggers `funsuite.step2`, `funsuite.step3`, `funsuite.step4`, `funsuite.step4.deeppk`; labels `"Step 2"` … of `configure_step_logger` | `funsuite.chemical_structure`, `funsuite.chemical_classification`, `funsuite.bioactivity_properties`, `funsuite.bioactivity_properties.deeppk`; labels are the display titles |
| `TimeLimit.start("step2", tool="Step 2 (funsuite structure with …)")` (`pipeline_runner.py` L1882) | `TimeLimit.start("chemical_structure", tool="Chemical Structure (funsuite chemical-structure with …)")` |
| `ProteinInput(kind="step2")` (BGC-MAC/MAP driver request, `step2_structure_predictor.py` L2219; not persisted) | `kind="chemical_structure"` |

### 3.5 Snakemake: rule files, rules and workflow scripts (T251)

| Old | New |
|---|---|
| `workflow/rules/step_01_bgc_mining.smk` | `workflow/rules/bgc_mining.smk`. Its rules keep their names (`antismash_mining`, …, `bgc_consolidation`): none holds a number. Step 1 has no single rule, so there is no rule named `bgc_mining`. |
| — | `workflow/rules/bgc_annotate.smk`, rule `bgc_annotate` (new, T265) |
| `workflow/rules/step_02_structure_prediction.smk`, rule `step2_structure_prediction` | `workflow/rules/chemical_structure.smk`, rule `chemical_structure` |
| `workflow/rules/step_03_chemical_classification.smk`, rule `step3_chemical_classification` | `workflow/rules/chemical_classification.smk`, rule `chemical_classification` |
| `workflow/rules/step_04_bioactivity_and_properties.smk`, rule `step4_bioactivity_and_properties` | `workflow/rules/bioactivity_properties.smk`, rule `bioactivity_properties` |
| `workflow/Snakefile` `include:` lines (L17–20) | the new file names |
| `STEP1_TOOLS` … `STEP4_TOOLS`, `step1_gate` … `step4_gate`, `step2_engine` (Snakefile L25–28, L110–292) | the §3.1 rule (`BGC_MINING_TOOLS`, `chemical_structure_gate`, …) |
| `onstart` gate keys `{"step1": …, "step3": …, "step4": …}` passed to `preflight_check_tools` (Snakefile L268–271) | `{"bgc_mining": …, "chemical_classification": …, "bioactivity_properties": …}` (+ `bgc_annotate`, T265) |
| `params: step2_config=…` (`step_02_structure_prediction.smk` L32; read by `run_structure_prediction.py` L46–56) | `params: chemical_structure_config=…` |
| `workflow/scripts/run_structure_prediction.py`, `run_chemical_classification.py`, `run_bioactivity_prediction.py`, `strategies/*_strategies.py`, `adapters/*` | File names unchanged (no number). Their contents follow §3.1–§3.3. |
| Rule logs `logs/{sample}/structure_prediction.log`, `chemical_classification.log`, `bioactivity_prediction.log` | Unchanged (no number). |
| Tests `tests/test_step2.py`, `test_step2_assembly_alternatives.py`, `test_step2_iterative_pks.py`, `test_step2_paras.py`, `test_step2_route_engines.py`, `test_step3.py`, `test_step4.py` | `tests/test_chemical_structure.py`, `test_chemical_structure_assembly_alternatives.py`, `test_chemical_structure_iterative_pks.py`, `test_chemical_structure_paras.py`, `test_chemical_structure_route_engines.py`, `test_chemical_classification.py`, `test_bioactivity_properties.py` |

### 3.6 Persisted names: results tree, report fields, log directories (T252)

| Old | New |
|---|---|
| `results/{sample}/consolidated/` (`fungi_bgc_consolidated.json`, `.tsv`, `.gff3`, `.gbk`) | Unchanged: the consolidation output of BGC Mining. |
| — | `results/{sample}/bgc_annotate/` (new; T262 and T263 name its files) |
| — | `results/{sample}/merged/fungi_bgc_merged.json` (new, T368, board decision 51): BGC Mining's report with the results of every step that has run merged in; `consolidated/` is never rewritten |
| `results/{sample}/structures/` | `results/{sample}/chemical_structure/` |
| `structures/step2_predictions.json` | `chemical_structure/chemical_structure.json` |
| `structures/stachelhaus_nn_predictions.tsv`, `structures/structure_routes.tsv`, `structures/raichu/`, `structures/hints/`, `structures/fungi_bgc_consolidated_with_structures.json` | the same names under `chemical_structure/` |
| `results/{sample}/classification/` | `results/{sample}/chemical_classification/` |
| `classification/step3_classification.json` | `chemical_classification/chemical_classification.json` |
| `classification/chemical_classification.tsv` and every other file of that directory | the same names under `chemical_classification/` |
| `results/{sample}/bioactivity/` | `results/{sample}/bioactivity_properties/` |
| `bioactivity/step4_bioactivity.json` | `bioactivity_properties/bioactivity_properties.json` |
| `bioactivity/bioactivity_predictions.tsv` | `bioactivity_properties/bioactivity_predictions.tsv` |
| Run-log directories `logs/run-*/step_01_bgc_mining/`, `step_02_structure_prediction/`, `step_03_chemical_classification/`, `step_04_bioactivity_and_properties/` (`reporting.STEP_DIR_NAMES`, and the `step_{step:02d}_…` f-string of `reporting.py` L438) | `logs/run-*/bgc_mining/`, `bgc_annotate/`, `chemical_structure/`, `chemical_classification/`, `bioactivity_properties/` |
| Paths recorded inside reports: `raichu_product_svg`, `raichu_pathway_svg`, `HintSmiles.svg` (`structures/hints/<bgc>_hint_<n>.svg`), the server's fallback `structures/raichu/<bgc>_raichu_*.svg` (`_svg_inside_tree`) | the same paths under `chemical_structure/` |
| `metadata.step2_warnings` (prediction record and report) | `metadata.chemical_structure_warnings` |
| `metadata.step2_warnings_by_stage` (report) | `metadata.chemical_structure_warnings_by_stage` |
| `ADomainFeature.metadata.paras_domain.step2_start` / `step2_end` (T243, `step2_structure_predictor.py` L2363) | `chemical_structure_start` / `chemical_structure_end` |
| `substrate_source` values `step2-domain-call`, `step2-first-drawable-call` (`SUBSTRATE_SOURCE_*`, L2641–2645) | `chemical-structure-domain-call`, `chemical-structure-first-drawable-call` |
| `ADomainFeature.metadata.source` default `Step1_Domain` (`chemical_structure.py`, the value of a BGC Mining domain record that names no `source`; also the producer in the domain's `metadata.sequence_note`) | `BgcMining_Domain` (`chemical_structure.DEFAULT_DOMAIN_SOURCE`; T301, decision 42: the CamelCase column of §3.1, not `bgc_mining_domain`; reports written from T301 on, nothing reads the value back) |
| `metadata.parameters` (`JobParameters`) keys `step1`, `step2` (with `step2.routing`, `step2.paras`), `step3`, `step4` (`pipeline_runner.job_parameters` L1016–1039, `describe_job_parameters` L1062) | `bgc_mining`, `chemical_structure` (`chemical_structure.routing`, `chemical_structure.paras`), `chemical_classification`, `bioactivity_properties`, plus `bgc_annotate` (T266) |
| Test fixture `tests/fixtures/routing/NC_007199.1/step2_prediction_before_T227.json` | `chemical_structure_before_T227.json` (moved with its readers; T252 drops it instead if the tests that read it only checked that an old report loads, which decision 30 no longer asks) |

Every one of these changes in the data-contract places together: `consolidation/models.py` → `web/src/types/bgc.ts`
→ `docs/data_dictionary.md` → `web/src/tests/dataIngestion.test.mjs` (T252 for the Python side and the dictionary
fields; T253 for `bgc.ts` and the web tests when they move in the same train).

**Done by T252.** Every row above, with `src/funsuite_bgc_np/step_reports.py` the one place of the directories and report
names (the web runner's `CHEMICAL_STRUCTURE_JSON` ... are its names; the Snakemake rules spell the same paths and
`tests/test_report_names.py` keeps them equal), `bgc.ts`'s field names and `JobParameters` keys (the type name
`Step2Warning` and the web's readers stay T253's, but for `utils/step2Problems.ts`, which reads the renamed field), and
the pre-T227 fixture dropped (three tests that only loaded it deleted, two kept without it). **Left out of the table by T252 and renamed by T301 (decision 42):** the default `source` value `Step1_Domain` that
`chemical_structure.py` writes into an A/AT domain's `metadata.source` when the BGC Mining domain record names none
is `BgcMining_Domain` (the row above), in the reports written from T301 on.

### 3.7 Web job record and stage catalogue (T253)

The job record lives in memory only (`server/job_manager.py` has no file store), and the web is its only reader
(`web/src/services/api.ts`, `utils/progressCards.ts`, `pages/ProgressPage.tsx`). It changes with the web, in T253.
It must also hold two stages running at once (§5).

| Old (`server/job_manager.py`, `web/src/services/api.ts`) | New |
|---|---|
| `PIPELINE_STEPS` (L77; four entries `{"step": n, "title", "badge", "alsoRuns"}`) | `PIPELINE_STAGES`, five entries `{"id": "<kebab id>", "order": n, "badge": "Step n", "title": "<display title>", "after": [<kebab ids>], "alsoRuns": [...]}`; the one catalogue the web reads (T253's title) |
| `ToolState.step: int`, `stageName: "Step 2: Structure Prediction"` (L13–70) | `ToolState.stage: str` (kebab id); the stage's title and badge come from the catalogue, so a card stores no `stageName` |
| `STAGE_TIMED_STEPS = frozenset({2, 3, 4})` (L96) | `STAGE_TIMED_STAGES = frozenset({"bgc-annotate", "chemical-structure", "chemical-classification", "bioactivity-properties"})` |
| `Job.current_step: int`, `set_current_step(job_id, step, progress)` | `Job.running_stages: list[str]` (kebab ids; two at once while Steps 2 and 3 run), `set_stage_running(job_id, stage)` / `set_stage_done(job_id, stage)` |
| `Job.step_started: dict[int, float]`, `Job.step_durations: dict[int, str]` | `Job.stage_started: dict[str, float]`, `Job.stage_durations: dict[str, str]` |
| `GET /api/pipeline/tools` → `{"tools", "steps"}`; `GET /api/pipeline/status` → `current_step`, `step_durations` | `{"tools", "stages"}`; `running_stages`, `stage_durations` |
| `utils/progressCards.ts`: `currentStep`, `tool.step > ctx.currentStep` → "Waiting for an earlier stage" | a card waits while a stage of its `after` list has not finished |

**Done by T253.** Every row above. `server/job_manager.py` builds `PIPELINE_STAGES` from `pipeline_steps.STEPS` (the badge from
the new `pipeline_steps.step_badge`, the kebab ids from `stage_of`); `GET /api/pipeline/tools` also sends `pipeline_layout`, and a job sends
it in `Job.to_dict()` (decision 39: a record without it is refused by the web with one message, `This job predates the five-step layout;
re-run the pipeline on this sample.`, from `web/src/utils/steps.ts`). The table names no `finished` list: a stage has finished when it has
a time in `stage_durations` and is not in `running_stages`; `fail_job` and `cancel_job` close the time of the stages that were running and
leave them in `running_stages` (where the job stopped), and once a job is no longer running `set_stage_running` / `set_stage_done` change
nothing (its worker may still finish a step). `GET /api/pipeline/logs` sends `running_stages` where it sent `current_step`. A stage with no card and
nothing in `alsoRuns` is shown as not run by a web job, never as waiting or finished; BGC Annotate was such a stage until T266 gave it a
card (`bgc_annotate`, "Annotation runner") and a web runner (§5). The runner's stage banners and the job texts that named a step by its old number (the card snippets "see the Step 1 log", the
completion lines "All 4 pipeline steps ...", the merge labels "Step 3 classifications") now say the step heading or title; T300 renamed the
rest of the server's prose.

### 3.8 Web sources (T253)

| Old | New |
|---|---|
| Routes `#/step1` (alias of `#/dashboard`), `#/step2` + `#/structures`, `#/step3` + `#/classification`, `#/step4` + `#/bioactivity` (`App.tsx` L90–107) | `#/bgc-mining` (`#/dashboard` stays), `#/bgc-annotate` (new, T351: one row per cluster, each opening the BGC page on its BGC Annotate tab, T281's, at `#/bgcs/<id>?tab=annotate`), `#/chemical-structure`, `#/chemical-classification`, `#/bioactivity-properties`; the old routes are removed and fall to `renderRoute()`'s Home fallback (T179's rule, unchanged) |
| Navbar items `id: 'step1'` … `'step4'`, labels "Step 1: BGC Mining", "Step 2: Chemical Structures", "Step 3: Chemotaxonomy", "Step 4: Bioactivity" (`Navbar.tsx` L56–89) | ids are the kebab step ids; labels are badge + display title from the catalogue ("Step 3" + "Chemical Structure", …) |
| `DiscoveryPage` `stepFocus?: 2 \| 3 \| 4 \| 'all'`, `activeStep` | `stageFocus?: 'chemical-structure' \| 'chemical-classification' \| 'bioactivity-properties' \| 'all'` |
| `web/src/utils/step2Record.ts`, `web/src/utils/step2Problems.ts` | `web/src/utils/chemicalStructureRecord.ts`, `web/src/utils/chemicalStructureProblems.ts` |
| `web/src/components/common/Step2Problems.tsx` (`Step2ProblemsNotice`), `web/src/components/structure/Step2RoutingPanel.tsx` | `ChemicalStructureProblems.tsx` (`ChemicalStructureProblemsNotice`), `ChemicalStructureRoutingPanel.tsx` |
| `web/src/tests/step2Record.test.mjs` | `web/src/tests/chemicalStructureRecord.test.mjs` |
| `types/bgc.ts`: `Step2Warning`, `step2_warnings`, `JobParameters.step1`–`step4`, `Step2StructureReport` mentions | `ChemicalStructureWarning`, `chemical_structure_warnings`, the §3.6 keys |
| `Step2Problem`, `STEP2_STAGE_LABELS`, `Step1ToolDef`, `step1RejectionMessage`, `isAllowedStep1…` | the §3.1 rule |
| `data-testid="step2-routing-panel"`, `"step2-problems-notice"` | `chemical-structure-routing-panel`, `chemical-structure-problems-notice` |
| Test readers of `docs/step_02_structure_prediction.md` (`frontendGuidelines.test.mjs` L8907, L9312; `tests/test_paras.py` L245; `tests/test_step2_iterative_pks.py` L192) | the new docs path (§3.9); they move in T254 if T254 merges after T253, else with T253 |

**Done by T253.** Every row above, and one catalogue: `web/src/utils/steps.ts` (`STEPS`, `stepBadge`, `stepTitle`, `stepLabel`,
`STEP_ROUTES`, `readStages`, `predatesFiveSteps`, `stageColumns`) is the only file of `web/src` that spells a step number
(`frontendGuidelines.test.mjs` fails a `Step <digit>`, `Steps <digit>`, `step<digit>` or a `Step {...}` printed at run time anywhere
else, comments included: the Discovery funnel's stages printed `Step {st.step}` with the old numbers), and
`steps.test.mjs` keeps it equal to `pipeline_steps.py` and to the catalogue `job_manager.py` sends. The navigation lists the steps that
have a page (the four of T253, and since T351 BGC Annotate's too; its tab on the BGC page is T281's); the step tabs carry no icon and every tab of the strip takes `px-2` (T303, decision 42: the longer labels had made the strip 1,318 px wide, so it scrolled at 1366 and 1440 px; it was 1,174 px with four step tabs), the BGC page's three step tabs are `stepLabel(...)` ("Step 3: Chemical Structure" ...), and the
progress page draws the server's five stages in columns by `after`, BGC Annotate and Chemical Structure in one group under "Both start
after BGC Mining and run side by side.". The sentences of the web that named a step by its old number name it by its title in one pass
("Step 2 did not predict a structure for this cluster." is "The Chemical Structure step did not predict a structure for this cluster.",
"No Step 2 record" is "No Chemical Structure record"); the guide's §2.3 quotes them, so its sentences moved with them. The six web texts that
named a removed command name `funsuite bgc-mining`, `chemical-classification --chamois` and `bioactivity-properties --deeppk`. Not renamed:
the `docs/step_0N_...` paths in comments and test readers (T254 moves the files), and the BGC page's tab ids (`structure`,
`classification`, `bioactivity`), which hold no number.

**Done by T351.** BGC Annotate has its page: `STEP_ROUTES` gives it `#/bgc-annotate` (`stepsWithPages()` now lists all five, so the strip
gains the fifth tab from the catalogue: `dashboardItems` in `Navbar.tsx` is unchanged), `App.tsx` routes it to `BgcAnnotatePage`, and the page
lists one row per BGC of the dataset with BGC Annotate's summary of it (genes per role and per evidence level, the integrity and unknown
shares, the TF and TC families, the annotators that ran), read through `annotationRecord.ts` (`annotationOverview`), with the not-computed
states in the words of the BGC page's tab: no cluster has a summary (`ANNOTATION_NONE_IN_DATASET`), or the run ran no annotator
(`ANNOTATION_NO_ANNOTATOR_ANY`, every gene Unknown at E5: the absence of an annotation, not a finding); a cluster with none among clusters that
have one says so in its own row. A row opens the BGC page on its BGC Annotate tab, which needed an address for a tab: **`#/bgcs/<id>?tab=<tab>`**
(`web/src/utils/bgcRoute.ts`: `<tab>` is one of `annotate`, `structure`, `classification`, `bioactivity`, `genes`, `mobilome`, `consensus`,
`synteny`; a tab the page does not have is ignored; the query is read only when the route ENDS with `?tab=<letters>`, so every older
`#/bgcs/<id>` is unchanged; the tab in the route is where the page opens, and Prev / Next BGC go to `#/bgcs/<id>` and keep the tab the person is on).
The hash routing stays hand-rolled, T179's skip link keeps the hash and the Home fallback for an unknown hash is unchanged. **The strip scrolls
(user's decision of 2026-10-22, board decision 50):** with five step tabs it is about 1,321 px wide in its 1,214 px box, so it scrolls sideways at
every desktop width, and the other icons and the gaps and padding stay as T303 left them. T180's `revealFocused` and `scroll-m-1.5` keep every
tab reachable on a keyboard focus, and the tab of the current page (`aria-current`) is now scrolled into the strip when its page loads
(`Navbar.tsx` `useLayoutEffect` over `utils/focusScroll.ts` `revealInStrip`: the strip's own `scrollLeft` only, the page never moves).

### 3.9 Docs (T254)

| Old path | New path |
|---|---|
| `docs/step_01_bgc_mining.md` | `docs/bgc_mining.md` |
| — | `docs/bgc_annotate.md` (T262) |
| `docs/step_02_structure_prediction.md` | `docs/chemical_structure.md` |
| `docs/step_02_structure_routing.md` | `docs/chemical_structure_routing.md` |
| `docs/step_02_structure_routing_impact.md` | `docs/chemical_structure_routing_impact.md` |
| `docs/step_02_structure_routing_mapping.md` | `docs/chemical_structure_routing_mapping.md` |
| `docs/step_03_chemical_classification.md` | `docs/chemical_classification.md` |
| `docs/step_04_bioactivity_and_properties.md` | `docs/bioactivity_properties.md` |

- Each old path keeps a one-line stub naming the new path (decision 30), so the ~240 historical task cards still resolve.
- Docs titles carry the number: `# Step 3 — Chemical Structure`.
- Anchors that hold a class name change with it, for example `#d-top-level-entity-step2structurereport` in
  `docs/data_dictionary.md`.
- `README.md`, `CLAUDE.md`, `AGENTS.md`, `config/README.md`, `docs/data_management_plan.md` and
  `.claude/skills/snakemake-workflow-best-practices/SKILL.md` are rewritten for five steps.
- `docs/remediation/` is not edited (historical).

**Done by T254.** The seven files moved with `git mv`, and each old path holds a one-line stub that links its new file.
Each guide's title is `# Step N — <title>` (the routing documents and `bgc_annotate.md` add `: <subject>`), from
`pipeline_steps.step_badge` and `step_title`. Every reader names the new path: the pytest and web tests that quote a
guide, `routing_mapping.MAPPING_SOURCE` (so the `routing.mapping_source` a Chemical Structure report records, data
dictionary §7.R), the code comments and every link of the docs. `tests/test_docs_layout.py` pins this table, the stubs,
the titles, that no test, module, page, rule or config names an old file, and that every link of the docs to a
`.md` file resolves. The headings that named a step by number name it by function now (among them the four section
titles of the data dictionary, `## 7. Chemical Structure Entities` ...); the two links that used one of their anchors
follow them, and every anchor link of the docs was checked against its target's headings.
`README.md`, `CLAUDE.md`, `AGENTS.md` (the Strategy rule now says Steps 1–5), `config/README.md`, the guides, the data
dictionary, the DMP, the skill and the comments of `config/config.yaml`, `environment.yml` and `pyproject.toml`
name each step by its function. Each sentence was rewritten in one pass from the old number to the name, and
lines written in the new numbering by T249–T253 were checked one by one. Left as they are, on purpose:

- the comments of `workflow/envs/npclassifier.yaml` and `paras.yaml` that cite an old docs path (a comment-only
  edit of a rule env renames the env Snakemake builds; `tests/test_docs_layout.py` lists the two);
- literal quotes of what the code printed before T300 (`Step 2 Complete: ...`, `Step 3 Complete`, `Step 4 Complete`,
  the warning `... the Step 2 tab shows it as text`): T300 rewrote those strings and their quotes in the guides (they
  read `Chemical Structure complete: ...`, `Chemical Classification complete: ...`, `Bioactivity & Properties
  complete: ...`) and the package, the workflow and the tests name each step by its title; `tests/test_step_words.py`
  fails a new capital `Step 1` to `Step 5` there (the registry `pipeline_steps.py` and `Step N/5` headings excepted) and
  a retired command (`funsuite mine`, `structure`, `classify`, `bioactivity`, `step1`-`step4`, `predict*`, `annotate`);
- the interface labels of earlier measurements (`Step 3: Chemotaxonomy`, T180), the quotes of the external design
  draft in the routing errata (E1, E4, E16, now annotated with the five-step numbers), and `docs/bgc_annotate.md`'s
  own step numbers (written for the five steps and approved as written, decision 39).

## 4. Legacy policy

- **Config.** The numeric keys are removed with no alias and no message that names them. `timeouts:` already refuses
  an unknown key, so an old `timeouts.stepN` stops the run. An old `tools.stepN` or top-level `stepN:` would be
  silently ignored, and the defaults would run in their place (open question 3).
- **CLI.** A removed command is an argparse `invalid choice`: nothing runs.
- **Results trees.** A tree written before the renumbering is not read. Every reader of a step report (`funsuite
  chemical-classification` reading the structure report, `bioactivity-properties`, `step_reports.py`, the server's
  `load_merged_dataset` / `merge_step_reports`, `funsuite view`) checks for the old layout. When the new file is
  missing and an old one is there (`structures/step2_predictions.json`, `classification/step3_classification.json`,
  `bioactivity/step4_bioactivity.json`), it stops with one message: "This results tree predates the five-step layout
  (`<old file>` found, `<new file>` missing); re-run the pipeline on this sample." Nothing is converted or renamed on
  disk (T252).
  **Implemented by T252** (`step_reports.pre_five_step_problem` / `require_five_step_layout`, the one place the old
  report names are spelled; the old file is only looked for, never opened): the message is
  `<sample dir>: this results tree predates the five-step layout (<old file> found, <new file> missing); re-run the
  pipeline on this sample.` A reader asks only about the reports it reads, so a tree re-run step by step is read as soon
  as the steps it needs have their new reports: `funsuite chemical-classification` the structure report (exit status
  2), `funsuite bioactivity-properties` the classification and structure reports (exit status 2; for an explicit file
  argument the tree around the file is checked as well), and the server every report: `GET /api/results` answers
  409, the ZIP download 409, and `GET /api/samples` lists the sample as unreadable with the sentence alone ("This
  results tree predates the five-step layout; re-run the pipeline on this sample.": the row names the sample, and the
  web's row of sample buttons could not hold the paths at 390 px). A tree that holds
  both names (re-run in place) is read from the new ones. `base.NON_MINING_RESULT_DIRS` keeps the three old directory
  names so that a re-run of BGC Mining on such a tree never reads them as a mining tool's output.
- **Snakemake on an old tree.** Every rule input and output and `rule all` name the new paths only, so Snakemake sees
  the new reports missing and re-runs Chemical Structure, Chemical Classification and Bioactivity & Properties (BGC
  Mining's `consolidated/fungi_bgc_consolidated.json` keeps its name and is not re-run for the rename); the old files
  stay on disk, unread. Measured with `snakemake -n` on a copy of a pre-renumbering tree (T252's Outcome).
- **Reports.** A report that has `step2_warnings`, `step2_start` or `step2-…` values is an old report. It is not read
  field by field: the layout check above catches it first. The models keep their defaults for fields a report lacks
  (they serve partial records and synthetic tests); T252 removed the fixture and the tests that only checked that a
  pre-T227/T228/T229/T234 report loads (§3.6's last row).
- **Web jobs.** Jobs live in memory, so a server restart clears them. A page that holds an old job id (sessionStorage)
  gets the server's "unknown job" answer, as today. An old tree opened in `funsuite view` gets the layout message.
- **Tests.** Tests that only checked that a pre-T228 or pre-T227 report still loads stop being required (decision 30).
  T252 deletes or rewrites them. It never keeps a reader alive just for them.

## 5. DAG and execution order

| Step | Reads | Writes | Starts after |
|---|---|---|---|
| 1 `bgc_mining` | genome | `consolidated/fungi_bgc_consolidated.json` and the tool directories | — |
| 2 `bgc_annotate` | the consolidated report and Step 1's tool outputs (T267–T269) | `bgc_annotate/…` | Step 1 |
| 3 `chemical_structure` | `consolidated/fungi_bgc_consolidated.json` (as today) | `chemical_structure/chemical_structure.json`, `.tsv`, `raichu/`, `hints/` | Step 1 |
| join (T602) | `chemical_structure/chemical_structure.json` + `bgc_annotate/bgc_annotate.json` | `chemical_structure/structure_of_record.json`, `curated_vs_predicted.tsv` | Steps 2 and 3 |
| 4 `chemical_classification` | `chemical_structure/chemical_structure.json` + `consolidated/…` + the join (T602) | `chemical_classification/…` | Steps 2 and 3, through the join |
| 5 `bioactivity_properties` | `chemical_structure/chemical_structure.json` + `chemical_classification/chemical_classification.json` (as today) | `bioactivity_properties/…` | Step 4 |

- **Snakemake.** No rule edge is added between `bgc_annotate` and `chemical_structure`: they are independent in the
  DAG. The one rule with an edge from both is `curated_join` (T602, §5.2), and `chemical_classification` takes its output as an input: the **new edge of card T349 is deliberate**. `rule all` adds the `bgc_annotate` target for every sample (T265), whatever `tools.bgc_annotate` lists.
- **Web runner** (`server/pipeline_runner.py`). After Step 1 it starts `bgc-annotate` and `chemical-structure`
  together. `chemical-structure` is already a subprocess (`funsuite chemical-structure` in `funsuite-raichu`, T87).
  Steps 4 and 5 wait for Steps 2 and 3 (T602, §5.2: the join), so the job finishes when Step 5 has. (T266 built them to wait for Step 3 only and the job to finish when Steps 2 and 5 both had.) The merge of the
  reports (`merge_step_reports`) runs once, after both. A failure in either branch fails the job and stops the other
  branch's processes (T266). Since T763 a BGC Annotate that exits 1 with a report this job wrote whose level is `degraded` (an
  annotator or the exports failed) is not a failure of the job: the join and Steps 4 and 5 run on the report, the stage is
  `degraded`, its card `completed` with the failed annotators named, and the job carries a warning saying so; any other end (another
  exit status, no report or an earlier one, a level `failed` or not recorded) still fails it.
  **Done by T266.** BGC Annotate runs as `funsuite bgc-annotate` (no `--annotators`: the defaults) with the server's own
  interpreter, in a thread of its own (`_AnnotateBranch`), while the worker runs Steps 3 to 5 (`_run_chemical_steps`);
  both stages are in `running_stages` at once. The two share one `reporting.ProcessStop`: a failure in either terminates
  the other's subprocess group at once (`CommandStopped`); Steps 4 and 5 run in the server's process and cannot be
  stopped midway, so a BGC Annotate failure during one of them fails the job when it ends, and Step 5 does not start. The
  job fails with the reason of the branch that failed first, once both have ended. The annotators' tools are verified
  before Step 1 too. Each branch gets the job's whole `--cpus` (open question 4).
  **A cancel stops the running subprocesses (T305, decision 42, option A).** The switch is the job's own (`Job.stop`,
  `server/job_manager.py`), and `JobManager.cancel_job` throws it with the reason `the job was cancelled`
  (`CANCELLED_REASON`): the Step 2 and Step 3 subprocesses that run are terminated at once, each with every tool it
  started, their cards that were running turn `stopped` ("Stopped: the job was cancelled"), no step starts after them,
  and nothing is merged; the job stays `cancelled` (the worker reads the reason and does not take it for a failure).
  Step 1 (whose tools the server's process starts one after another, outside the switch) and Steps 4 and 5 (in the
  server's process) still end first. The cancel is answered at once
  (the groups are terminated in a thread of their own). A `funsuite` command stops its own tools when it is terminated,
  whatever thread started them (`reporting.stop_commands_on_sigterm`, held by `cli.main`: BGC Annotate runs its
  annotators' tools in a thread pool, which a SIGTERM to the command used to leave running in sessions of their own);
  it gives them `TERMINATE_GRACE_S` (10 s) and is given `FUNSUITE_COMMAND_GRACE_S` (30 s). Before T305 a cancel let
  the running steps finish. **InterProScan's Docker containers do not outlive a cancel or a time limit (T381, measured on
  Docker Desktop with the web's own `ProcessStop` and with `--timeout-min`):** the SIGTERM reaches Nextflow's whole process
  group, each task's `.command.run` wrapper runs `docker stop` and, on exit, `docker rm`, and the group has ended, containers
  included, within about 4 s (up to four containers at once), well inside the 10 s before the SIGKILL. A SIGKILL of that
  group (never sent while it ends in time) is the one thing that leaves a container behind: the containers are started
  without `--rm`, and a running one finishes its task and stays `Exited`.
- **One constraint for T262 and T280, and what T368 made of it.** BGC Annotate must not rewrite `consolidated/fungi_bgc_consolidated.json`, which
  Step 3 reads while Step 2 runs. Its summary block (decision 31) is written in its own report and reaches the
  dataset through the merge that already exists (`merge_step_reports` / `load_merged_dataset`). Otherwise
  Snakemake sees one file written by two rules, and a web job races on it. **The merged dataset (T368, board decision 51 of
  2026-10-22).** The merge is also written to disk, after every step has ended, as `merged/fungi_bgc_merged.json`: by a web job at
  its end (it used to rewrite `consolidated/fungi_bgc_consolidated.json` in place), by `funsuite merge-reports results/<sample>`
  for a CLI tree and by the Snakemake rule `merged_dataset`, the last rule of a sample, which waits for the report of every step
  the run makes (BGC Annotate's always) and runs that command. The three give the same file for the same reports; `consolidated/`
  stays as BGC Mining wrote it on every path. It cannot be the file written back: with the default rerun triggers a real dry run
  after rewriting it planned `bgc_annotate`, `chemical_structure`, `chemical_classification`, `bioactivity_properties` and the
  merge ("updated input files"), and after rewriting the merged dataset nothing. The annotated TSV, GFF3 and GenBank are
  BGC Annotate's own exports (`bgc_annotate/exports/`, T280): the web offers them as downloads and the results ZIP holds them.
- **Cores** (open question 4). Each rule takes every core Snakemake was given (decision 17, `rule_cpus` in
  `common.smk`). So under `--cores N` Snakemake runs `bgc_annotate` and `chemical_structure` of one sample one after the
  other. They overlap only with a `threads:` override or on a cluster.

### 5.1 Status levels: `complete`, `degraded`, `failed` (T452)

Each step ends with one word for itself. It is written by the step in its own report (`step_status`, `docs/data_dictionary.md` §13), printed
where the step ends (`PipelineReporter.complete_step`: `⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs (...)`,
also appended to `<run>/<step id>/step_status.log`), carried by a web job's stage record (`stage_status`) and shown in the web (the Progress stage
card and the page of each step). Audit C19: ClassyFire classified 0 of 4 SMILES on the Af293 run and the step still ended with its usual success
line.

| Status | Meaning |
| --- | --- |
| `complete` | Every asked tool returned a result for every eligible item. |
| `degraded` | The output was made, but at least one item lacks a result from an asked tool. |
| `failed` | No output was made, or a required tool failed. |

- **An item is eligible** when the tool was asked about it. A structure withheld on purpose (a partial structure, or a route that holds no
  structure: `metadata.withheld`) and a record with no predicted SMILES are not eligible. A tool the run did not ask for (an opt-in tool left off,
  `--skip-<tool>`) is `not_requested` and never degrades the step.
- **Nothing is inferred.** The counts and reasons come from what the step already records (`metadata.<tool>_error`, `metadata.withheld`, the structure
  warnings, BGC Annotate's tool runs, the consolidation's records of the MIBiG search, BiG-SCAPE and CoreFinder). A report written before T452 has
  no status and the web says "not recorded".
- **The rule** (`consolidation/models.py` `level_for_tools`): `failed` when a required tool failed (asked, eligible items, none answered: Chemical
  Structure's structure routing, BGC Annotate's reconciliation) or when not one asked tool answered anything; `degraded` when otherwise some asked tool
  lacks a result for some eligible item; `complete` otherwise, a step with nothing eligible included (a genome with no BGC is a result). ClassyFire
  answering none of four SMILES is `degraded` while NP-Classifier answered: the report holds the NP-Classifier and rule classes.
- **Exit codes are unchanged** and a degraded step is not a failure: Chemical Classification, Bioactivity & Properties, Chemical Structure and BGC
  Mining exit 0 when degraded, as before. BGC Annotate keeps its exit 1 when an asked annotator failed (its report says `degraded` and the command says it
  finished with errors; the cache lets a re-run search only the failed annotators, and Snakemake must not go on from a partly annotated report:
  a rule that succeeded would not run again). A web job goes on from it (T763): each job runs every step again, so nothing is left un-retried. A step that
  stops writes no report, so its `failed` is the end-of-step line (`✗ Step 4/5 failed — Chemical Classification: <reason>`), the step's log and the web
  job's stage record.
- **REST services** (ClassyFire; Deep-PK) are labelled non-reproducible in the report and the web, with the SHA-256 of the response as received
  (`RestResponse`). NP-Classifier is local (T191) and is not one.
- **A `caveat` says what a counted answer is (T462, board decision 57).** A tool entry may carry a sentence about answers it counted as answered; it
  never changes the level and is appended to the step's summary. ClassyFire's is the one use today: when the service answered the entity of the
  structure without its stereochemistry for a stereo InChIKey (`matched_on` `stereo_free_inchikey`, `docs/chemical_classification.md` §2.4), the answer
  counts as answered, keeps its `RestResponse`, and the step says how many BGCs have such a class.

- **Step 0, Gene Prediction (T547).** The opt-in step has the same status levels with a unit of one run of a tool
  (`step_status.gene_prediction_status`, `docs/gene_prediction.md` §7, `docs/data_dictionary.md` §14): `failed` when a tool the strategy
  marks `required` failed, when every predictor failed or when no predictor was asked to run; `degraded` when a strategy member failed and
  the strategy still ran; `complete` otherwise. A member the user opted out of at setup (ANNEVO) is `not_requested`, never a failure, and
  zero kept genes is a complete result flagged `no_gene_predicted`. The line reads `✓ Step 0/5 complete — Gene Prediction: ...`, and the
  status reaches the dataset as `metadata.step_status.gene_prediction`.

### 5.2 The join of Steps 2 and 3: the structure of record (T602, the user's decision of 2026-10-31)

Board decision 68 (D-C1, D-C2) makes the curated compound set the structure of record of a reliable curated match, with the prediction kept for benchmarking. The curated match is decided in BGC Annotate (T598 to T601) and the prediction is made by Chemical Structure, which run side by side and never read each other (decision 30). The user chose to **keep both unchanged and join after both** (answer "Join after both", 2026-10-31):

- **Chemical Structure keeps predicting in parallel, unchanged**; it still never reads BGC Annotate, and its report is never rewritten (acceptance 3 of T602: byte for byte).
- **`funsuite curated-join <sample>`** runs when both have ended and writes `chemical_structure/structure_of_record.json` (the `basis` of each BGC: `curated` for S1, `curated_analogue` for S2 per D-C2, else `predicted` or `none`; the curated structures with `structure_origin`; `superseded_by_curated`; the curated module substrates) and the benchmark `curated_vs_predicted.tsv` (`docs/chemical_structure.md` §4.14, `docs/data_dictionary.md` §7.Y to §7.Z2). It is its **own command** (and its own Snakemake rule) rather than the first thing Step 4 does: Step 4 would then need RDKit and BGC Annotate's report in the environment of its rule (`bgc_mac_map.yaml`), the join has no tool and one reader of two JSON reports, and a separate rule keeps the edge visible in the DAG. Steps 4 and 5 still make the join themselves (`curated_join.ensure_join`) when both reports exist and the join is missing or was made from other reports, so a tree run by hand, step by step, is joined too (that fallback runs in the root environment and makes no curated re-assembly, recording `not_requested`). **The join does run one tool since T617 (the user's decision of 2026-10-31, "In the curated join"):** where a BGC's curated A-domain architecture matched, it starts one subprocess of `funsuite-raichu` (`FUNSUITE_RAICHU_ENV`, pre-flighted, only when a BGC is due) that re-assembles the structure with MIBiG's substrates as a ranked alternative (`docs/chemical_structure.md` §4.14); `--skip-reassembly` leaves it out. The web job and the Snakemake gate already verify RAIChU's environment for Chemical Structure, so a missing one fails upfront there too.
- **Chemical Classification and Bioactivity & Properties run on the structure of record**, so they wait for BGC Annotate: `pipeline_steps.STEPS` gives Step 4 `after` Steps 2 and 3 (`web/src/utils/steps.ts` the same), the rule `chemical_classification` takes the join as an input, and the web runner waits for the BGC Annotate thread after Chemical Structure's subprocess, runs the join in the server's process and only then starts Step 4. The T266 and T305 semantics are unchanged: a failure in either branch stops the other's subprocess (a BGC Annotate failure while the branch waits fails the job with its reason and Step 4 never starts), a cancel terminates both subprocesses and nothing after them starts.
- **No predicted scaffold of a curated BGC is sent to an external service; a curated compound may be.** For a `curated` or `curated_analogue` BGC, ClassyFire and Deep-PK skip the predicted scaffold (`metadata.withheld`, the reports' counts); NP-Classifier classifies it locally for the benchmark only (`predicted_benchmark`, never the BGC's class). Chemical Classification classifies each curated compound (NP-Classifier, ClassyFire: a known, published compound, so it may be sent; T603, `docs/chemical_classification.md` §2.4f); Bioactivity & Properties profiles each curated compound (PIKAChU, ADMET-AI, Deep-PK for the unique SMILES, once) and lists MIBiG's curated bioactivities beside the predictions as `observed (curated)` (T604, `docs/bioactivity_properties.md` §2.4).
- A tree written before T602, or one BGC Annotate never ran on, has no join: every step behaves as before. A join made from other reports than the ones in the tree is `stale` and is never read by the merge (a warning), and is made again by Steps 4 and 5.

## 6. Merge train

T250 → T251 → T252 → T253 → T254 is one stacked chain. It is merged to `main` **together with T265 and T266** (the BGC
Annotate skeleton and its web stage), so `main` never shows five steps without a Step 2.

- Each card branches off the previous card's branch.
- T265 and T266 branch off T254's branch, or rebase onto it.
- The PRs are merged in that order on one day.
- T243, T244 and T245 (Step 2 structure files) are already on `main` (PRs #207–#211, 2026-10-19), so T251 renames
  files that no open card touches. A card opened later on the old names rebases after the train.
- Between merges the chain is green on its own branches: each card's Verify block passes on its branch.
  `main` only sees the whole train.

## 7. Open questions (answered by the user on 2026-10-19, decision 39)

1. **`consolidate`, `mine-consolidate` and the per-tool commands.** Answered by the user on 2026-10-19: they keep their
   names (§3.3).
2. **The entries of the step tool lists.** `tools.step2: ["structure"]`, `step3: ["classify"]` and
   `step4: ["bioactivity"]` hold the old step command names, plus the legacy entries `maspr` (Step 2) and `predict`
   (Step 4) that the Snakefile accepts (L63, L78). *Recommendation:* each list's entry is the step's snake_case id
   (`tools.chemical_structure: ["chemical_structure"]`, …), and `maspr` and `predict` are removed with the other old
   names. This keeps the decided rule: the removed command names are not kept anywhere.
   **Decided 2026-10-19:** as recommended.
3. **A removed config key must not be silently ignored.**
   - `timeouts:` already refuses an unknown key at parse time (`common.smk` L590–600, `TIMEOUT_CONFIG_KEYS`). Once T250
     renames the keys, an old `timeouts.step2` stops the run with that generic message.
   - `tools:` and the top-level sections accept any key. After T250 an old `tools.step2:` or `step2:` would simply be
     ignored, and the new keys' defaults would run instead (BGC Annotate's default tools included). That is the card's
     own warning ("must never run the annotation step silently").
   - *Recommendation:* T250 gives `tools:` and the top-level keys the same check as `timeouts:`. An unknown key stops
     the run with one generic message: "Unknown key(s) in …: `<key>`. Known keys: …". This is neither an alias nor a
     message dedicated to the old key, so it fits decision 30, and it also catches typos.
   **Decided 2026-10-19:** as recommended.
   **Extended 2026-10-21 (decision 42, T367):** the keys inside every section are checked the same way, nested sections
   included (`chemical_structure.engin` stops the run with the generic line, naming `chemical_structure.engin` and the
   keys the section takes); a removed key keeps its own message. `config/README.md` describes the check.
4. **Parallel Steps 2 and 3 and the cores.**
   - Snakemake: decision 17 gives each rule every core, so "parallel" means independent in the DAG.
     *Recommendation:* keep decision 17, and document in `config/README.md` that a `threads:` override lets the two
     overlap.
   - Web runner: running both at once with the job's cores each oversubscribes the CPU, and puts the memory of both on
     the host at once (BGC-MAP and BGC-MAC are already the heaviest stages here).
     *Recommendation:* start both at once, as decided, each with the job's cores, and have T266 measure the overlap's
     peak memory on a real sample before the train merges. Bring the number to the user if it exceeds the host.
     *Measured by T266 (2026-10-19, web jobs on this 10-core, 32 GB Mac, `--cpus 8`):* with no annotator built, BGC
     Annotate's process tree peaks at 90-107 MiB and lives under a second, so the two subprocess trees were alive together
     for one 0.1 s sample per job (whole job tree 223-385 MiB then). Chemical Structure alone peaked at 11.0 GiB on the full
     NC_007199.1 chromosome (6 BGCs, BGC-MAP's ESM-2 on the one Assembled BGC), the whole job tree at 11.2 GiB: even fully
     overlapped the two stay near 11.4 GiB, under the host. The number to measure again is each annotator's own peak
     (T270-T275), added to Chemical Structure's.
   **Decided 2026-10-19:** as recommended (decision 17 holds; documented).
5. **`bgc_annotation` is already taken by BGC-MAC/BGC-MAP.** The command `bootstrap-bgc-annotation`, the helper
   `bgc_annotation_root()` and the asset directory `third_party/bgc_annotation` belong to the upstream clone of
   `EvoCatalysis/BGC_annotation`, not to the new step. *Recommendation:* keep them (they are per-tool names, kept by the
   user's answer). T262, T263 and T265 never use `bgc_annotation` (with an "-ion") for the step: its names are
   `bgc_annotate` / `bgc-annotate` only. T254's docs say in one line which is which.
   **Decided 2026-10-19, changed by the user:** "BGC MAC BGC MAP EvoCatalysis/BGC_annotation must be renamed, should
   not be called annotation." Card T292 renames FunSuite's names (`bgc_annotation_root` → `bgc_mac_map_root`,
   `check_bgc_annotation_assets` → `check_bgc_mac_map_assets`, `bootstrap-bgc-annotation` → `bootstrap-bgc-mac-map`,
   `third_party/bgc_annotation` and `~/.funsuite/bgc_annotation` → `.../bgc_mac_map`) before T250; only the upstream
   repository's own name, `EvoCatalysis/BGC_annotation`, stays. The user added the same day: the default is
   `third_party/bgc_mac_map` only, the `~/.funsuite` fallback is dropped. After T292 no FunSuite name but the new step says
   annotat(e|ion).
