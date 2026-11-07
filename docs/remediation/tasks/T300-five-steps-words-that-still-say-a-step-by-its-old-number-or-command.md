# T300 · Five steps: the words that still say a step by its old number or command

**Status:** done (t300-five-steps-words, this commit; `tests/test_step_words.py` scan + mutant green; unit tier 12,938 collected, all green (run in three pieces because a Ctrl-C test of `test_starbase_batch.py` killed the first run at 80 %; its 2 Ctrl-C flakes under load pass alone), ruff 0, snakefmt and `snakemake -n` clean, `npm --prefix web test` 3,177 pass / 0 fail; `Step 0` prose, test identifiers and the rule-env comments left on purpose, listed below)

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T251 (its branch) · spec: `docs/pipeline_five_steps.md` §2 ("Prose is not free"), §3.1, §3.3

**Order.** After T251. It can run with T252 or T253, or after them; it must be merged with the renumbering train
(T250-T254, T265, T266), so `main` never shows a "Step 2" that means the structure step next to a Step 2 that is
BGC Annotate.

## Why this card exists (state on 2026-10-19, branch `t251-five-steps-code-rules-and-cli-named-by-function`)

T251 renamed the code, rules and commands and made `src/funsuite_bgc_np/pipeline_steps.py` the one place a step number
lives: the terminal now says `Step 3/5 — Chemical Structure`, `Step 4/5 — Chemical Classification`. The orchestrator
told T251 to rewrite prose only where it names a renamed identifier, so the sentences that name a step by its **old
number** stayed, and in the same terminal output a run now prints both (measured on a copy of the demo sample,
`funsuite chemical-classification ... --skip-bgc-mac --skip-npclassifier --skip-classyfire`):

```
[INFO] [Chemical Classification] Executing Step 3 Chemical Classification for sample: NC_007199.1
Step 4/5 — Chemical Classification
      • Step 3 Complete: 9 BGC(s) processed. (5 RAIChU synthesized structure(s) parsed)
✓ Step 4/5 complete — Chemical Classification
```

The spec gives the class (d) prose of the web to T253 and of `docs/` to T254; it names no card for the prose of the
Python package, the workflow and the rule-env comments. This card is that card.

## Scope (counts with `git grep -c -P '\b(Step|STEP|Steps) [1-4]'` on T251's branch)

1. **Python package** (`src/`, 42 files, 521 lines): log and progress lines, error messages, `--help` texts,
   docstrings and comments, for example `cli.py` (29 lines: "Step 2 Complete", "Step 4 aborted", "the BGC-MAP runs of
   Step 2", "Step 1, Tool: identify BGCs with antiSMASH."), `server/pipeline_runner.py` (97 lines: the web job log's
   "▶ STEP 2: CHEMICAL STRUCTURE PREDICTION & RIPP", "Pipeline aborted after Step 2.", "see the Step 2 log", the
   enrichment labels "Step 2 predictions" ...), the step modules' "Executing Step 3 ..." / "Saved Step 3 ..." lines,
   `npclassifier.py`'s "expected a Step 2 (predictions), Step 1 (bgcs) or Step 3 (classifications) report".
   A sentence that is about the step names it by its function (`step_title()` where the code builds it); a sentence
   that is about the stage order keeps a number only through `pipeline_steps` (`step_position()`).
2. **Workflow** (`workflow/` without `envs/`, 20 files, 75 lines): Snakefile section comments ("# Step 2: Chemical
   Structure Prediction"), adapter and strategy docstrings, `factory.py` comments, `run_*.py` log lines.
3. **Tests** (32 files, 291 lines): test docstrings and messages; change only with the text they assert.
4. **Rule-env comments** (`workflow/envs/*.yaml`, 10 files, 18 lines naming an old rule such as
   `step2_structure_prediction` or an old command such as `funsuite structure`). **Do not edit them on their own:** a
   comment-only edit of a rule env renames the env Snakemake builds for every rule that uses it and forces every host to
   rerun `funsuite setup` (CLAUDE.md, "Setup & preflight"). Change each with the next real spec change of that env, and
   list which are left.
5. **Web instructions that name a removed command** (T253's area; take them here only if T253 merged without them):
   `web/src/utils/chamois.ts` ("run funsuite classify --chamois"), `utils/deeppk.ts` ("run funsuite bioactivity
   --deeppk"), `components/classification/ChamoisClassesCard.tsx`, `components/bioactivity/DeepPkProfileCard.tsx`,
   `pages/AboutPipelinePage.tsx` (the PARAS, CHAMOIS and Deep-PK notes and the `funsuite mine ...` thresholds example),
   `pages/HelpPage.tsx`, and the `frontendGuidelines.test.mjs` assertions that pin those texts (L1165, L1382, L4191).
   Since T251 these commands are argparse `invalid choice`s.

## Rule

One pass per sentence, from the old number to the step's name (or, for a stage-order number, its new number through
`pipeline_steps`), never a chain of substitutions (2 → 3, then 3 → 4). Persisted names stay as T252 leaves them
(`step2_predictions.json`, `metadata.step2_warnings`, `metadata.parameters.step1` ..., the `step_0N_*` run-log
directories).

## Verify

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
git grep -c -P '\b(Step|STEP|Steps) [1-4]' -- src workflow tests   # only stage-order numbers built by pipeline_steps remain
```

Commit: `docs(pipeline): name the steps by function in the package's, workflow's and tests' own words`

## Board review (2026-11-04)

Still present, and now misleading because 'Step 2' means BGC Annotate: `chemical_classification.py` ('Executing Step 3 ...'), `bioactivity_properties.py` ('Executing Step 4 ...'), `cli.py` ('Step 2 Complete' for Chemical Structure; help texts 'Step 2 predictions JSON'). Item 5 (web) is done. The three env comments (`chamois.yaml`, `classyfire.yaml`, `npclassifier.yaml`) change only with a real spec change (T450). Run it last, after the other cards merge.


## Outcome

**What changed (one pass per sentence, from the old number to the step's title, never a chain of substitutions).** 1. Package
(`src/`, 90 files, 550 lines): log lines and help texts now name the step with `step_title()` (`Executing Chemical Classification
for sample: ...`, `Saved Chemical Structure report to ...`, `Chemical Structure complete: 9 BGC(s) evaluated.`,
`Bioactivity & Properties aborted: ...`, the `BGC Mining, Tool: ...` / `BGC Mining: ...` help titles of the tool commands); the
other messages, docstrings and comments say the title (`a Chemical Structure report`, `the BGC Mining tools`), and a list of
numbers ("Steps 2-4", "Steps 3 and 4") became the list of titles. The `BGC Annotate (Step 2): ...` header of every
`bgc_annotate/` module and of `annotation_*` is now `BGC Annotate: ...`. One output text moved: the GenBank `/note` the
consolidation writes on a region (`BGC Mining Consensus <class> BGC (<tier> tier) supported by ...`, was `Step 1 Consensus ...`).
2. Workflow (`workflow/` without `envs/`, 19 files, 64 lines): rule comments, adapter and strategy docstrings, `factory.py`
comments and the `run_*.py` log lines, help texts and descriptions. 3. Tests (40 files, 277 lines): docstrings, comments and the
messages they assert (the `... complete:` and `Executing ...` lines; the two `"STEP 2" not in logs` guards now ask for
`step_heading("bgc_annotate")`). 4. Also `NOTICE` (three attributions), `docs/chemical_structure.md`, `docs/chemical_classification.md`,
`docs/bioactivity_properties.md`, `docs/results_layout.md` and `docs/pipeline_five_steps.md` (the quoted log lines), `CLAUDE.md` (one
sentence). 5. The `annotation_vocab.yaml` / `antismash_module_map.yaml` comments and three `source:` notes changed (text only, no
version or hash involved).

**The scan.** `tests/test_step_words.py` fails a capital `Step 1` to `Step 5` / `STEP N` in `src/`, `workflow/` and `tests/` and a
retired command (`funsuite mine|structure|classify|classify-chemical|bioactivity|predict*|annotate|step1-4`) in those, `config/`,
`README.md`, `CLAUDE.md` and `AGENTS.md`; the allow-list holds `pipeline_steps.py` (the one place a number lives),
`test_pipeline_steps.py`, a verbatim quote of the user's answer in `core_extent.py` and upstream's own "Step 3" in `icsbgc.py`; the
`Step N/5` heading, lower-case "step N" (upstream programs' and cards' steps), `workflow/envs/` and `tests/fixtures/` are out of
the scan; a planted `Step 2` in a temporary module is found (the mutant) and a stale allow-list entry fails.

**Left on purpose.** (a) `workflow/envs/*.yaml` and `*.post-deploy.sh` (a comment-only edit renames the Snakemake env; change them
with the next real spec change of each env, T450): numbers in `admet_ai.yaml:5`, `bgc_mac_map.yaml:4,12`, `classyfire.yaml:3`,
`npclassifier.yaml:10`, `raichu.yaml:3`, `starfish_toolkit.yaml:3`; retired commands in `admet_ai.yaml:6`, `antismash.yaml:4`,
`chamois.yaml:4`, `classyfire.yaml:4`, `fbgm.yaml:5`, `maspr.yaml:13`, `npclassifier.yaml:9`, `raichu.yaml:2`. (b) `Step 0`
(about 700 lines of `src/`, 120 of `workflow/`, 330 of `tests/`): Gene Prediction was never renumbered and the user's decisions
name it "Step 0"; replacing it by "Gene Prediction" is a separate sweep if wanted. (c) Test function names and a helper that carry a
number (`_run_steps_3_and_4`, `test_steps_2_to_4_...`): identifiers, not sentences; renaming them would move pytest ids. (d) Docs
that are history (task cards, `docs/pipeline_five_steps.md`'s renaming record, the routing errata) and `docs/bgc_annotate.md`'s own
numbers (approved as written, decision 39). (e) Web comments and tests that mention the old command (`web/src/tests/frontendGuidelines.test.mjs`
L10393, `index.css` comment): T253's area, a comment each.
