# T300 · Five steps: the words that still say a step by its old number or command

**Status:** todo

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
