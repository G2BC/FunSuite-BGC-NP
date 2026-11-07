# T752 · Step 0: the prose says "Gene Prediction"

**Status:** done (t752-step-0-prose-says-gene-prediction, this commit; `tests/test_step_words.py` 49 passed (the new scan, its mutant and its samples); unit tier 13,095 passed / 2 failed (the two Ctrl-C tests of `test_starbase_batch.py`, the known load flake, both pass alone) / 231 deselected; ruff 0; snakefmt clean; both `snakemake -n` dry runs exit 0; `npm --prefix web test` 3,297 tests, 3,279 pass, 0 fail, 18 skipped; `npm run build` ok. Unverified: no browser render (no UI word changed: `web/src` changed in comments and tests only); the 9 kept lines of hash-pinned resources wait for the next version bump of each file)

**Feature:** Five steps

Five steps, phase 1 · effort L (a sweep) · depends on: T300 (its follow-up (b)) · the user, 2026-11-07, board decision 84: "Yes" to T300's follow-up (the prose that says "Step 0" says "Gene Prediction", the step's function, as decision 30 / T251 name every other step)

## Why

T300 named the five steps by their function in every sentence of `src/`, `workflow/` and `tests/` and left "Step 0" on purpose
(its "Left on purpose" item (b): Gene Prediction was never renumbered and the user's decisions name it "Step 0"). The user has
now asked for the same words: "a Gene Prediction input", "Gene Prediction's output", "with Gene Prediction". A reader of a log line,
a help text, an error message, a docstring or a doc meets the step by what it does, not by a number that the registry holds.

## What changed

One pass per sentence, by a reviewed script (never a blind global replace): `Step 0` / `step 0` became `Gene Prediction`, and the
redundant forms collapsed (`Gene Prediction (Step 0)`, `Step 0 (Gene Prediction)`, `Step 0 · Gene Prediction`, `Step 0, Gene
Prediction`, `Step 0 (Gene Prediction, opt-in)` -> `Gene Prediction (opt-in ...)`), so no sentence reads "a Gene Prediction (Gene
Prediction) input"; the lines that wrapped across two lines and the `\(Step 0\)` of a regex literal in a test were fixed by hand; a
sentence that also named another step by its old number now names it by function ("BGC Mining's own pieces", "the edge Gene
Prediction -> BGC Mining").

* **Package** (`src/`, 88 files, 676 lines; about 1,575 lines in 230 files in all): comments, docstrings, `--help` texts, error messages, log lines and the sentences the
  code WRITES into reports. Those moved from here on: `metadata.bigscape.reason` (`etl.BIGSCAPE_STEP_0_REASON`: "BiG-SCAPE is not run
  on a Gene Prediction input: BGC Mining always skips it when it reads Gene Prediction's output"), the whole-sequence BGC's `reason`
  and `rule`, the f-BGM evidence-only rule, the BGC Annotate scope and self-resistance reasons, the starship-cargo `why_not`
  sentences, the final report's gene-coverage `summary`, the starfish notes and the `coord_source` of a Gene Prediction gene model. A
  report already on disk keeps its words and loads unchanged (nothing reads these sentences back; the web shows a recorded sentence as
  recorded), and the repository's recorded web fixtures that a test keeps equal to what the code writes were updated with it.
* **Workflow** (`workflow/` without `envs/`, 18 files, 116 lines): rule comments, adapter and strategy docstrings, `factory.py`,
  the `run_*.py` help and log lines.
* **Tests** (75 files, 285 lines of prose, plus the scan's 184 new lines in `tests/test_step_words.py`): docstrings, comments and the messages they assert (the same rewrite on both sides of every
  assertion; test and fixture names unchanged).
* **Web** (`web/src`: 28 files, 77 lines; one non-test file, `utils/steps.ts`): comments only. There was no UI prose to change: the
  rendered words come from `utils/steps.ts` (`stepBadge`, `stepLabel`) and `frontendGuidelines.test.mjs` already forbids `Step <digit>`
  outside it. The mutants of `frontendGuidelines.test.mjs` that plant a typed step number (`Not run with Step 0: ...`) and one that
  planted `(Step 0)` were kept as mutants (the regexes that guard the launcher's note and the readers were re-worded to the new sentence).
* **Docs** (9 files, 267 lines) and **README, CLAUDE.md, NOTICE, config, scripts, `.github`, `.tests`** (11 files, 153 lines), plus a `CHANGELOG.md` entry.
  CLAUDE.md changed in the words themselves, plus the sentence about `tests/test_step_words.py`.

## The scan

`tests/test_step_words.py` (T300) gains `test_no_prose_names_gene_prediction_by_its_number`: it fails "Step 0" (also "step 0",
"Steps 0", "STEP 0", not followed by `/5`) in `src/`, `workflow/`, `tests/`, `config/`, `README.md`, `CLAUDE.md`, `AGENTS.md`,
`NOTICE`, `docs/`, `scripts/`, `.github/`, `.tests/` and `web/src/`, with its allow-list and a planted mutant (a "Step 0" in a
module, a doc and the web source is found; the registry, the table row and the badge are not), the sample lines the pattern sees and
leaves, and a stale-entry check for the allow-list.

## Kept on purpose (each in the scan's allow-list)

1. **The number where the steps show theirs.** `src/funsuite_bgc_np/pipeline_steps.py` (the one place a number lives) and
   `tests/test_pipeline_steps.py` (it asserts the numbers); the terminal's `Step 0/5` heading wherever it is quoted (44); the
   web's badge as a quoted label (`"badge": "Step 0"`, `'Step 0'`; the rendered heading `Step 0: Gene Prediction` of
   `genePredictionPage.test.mjs`); `docs/gene_prediction.md`'s title `# Step 0 — Gene Prediction` (a guide's title is the only place
   it states its number, T254); the README's table row and its file-tree line, and `scripts/starbase_batch/README.md`'s table row, because their
   neighbours read `Step 1 — BGC Mining` ... `Step 5 — ...`.
2. **Identifiers**: `step0`, `from_step_0`, `STEP_0_KIND`, `BIGSCAPE_STEP_0_REASON`, `skipped_with_step_0`, `class Step0`, test, file and
   fixture names, `FUNSUITE_STEP0_STARSHIPS`, `FunSuite-Step0-Max-BP`, `TestBigscapeNeverRunsWithStep0` in `.github/workflows/ci.yml`: not prose,
   and a rename would move pytest ids, the data contract and the CI deselect list.
3. **The user's verbatim words** (26 lines): "when execute step 0, always skip big-scape", "if execute step 0, all predicted proteins must
   be annotated in step 2, including corefinder", "For Starships that run step 0, ...", "step 1 run starfish for this task and step 0
   should do the same", "use the latest version always, step 0 and 1" (quoted in code, docs, tests and `workflow/containers/starfish.def`).
   The steps 0-3 of the upstream `cassis.pl` (`cassis.py`, `test_cassis.py`, the README) and "card step 0-2" of one test comment are other numberings.
4. **Resource files whose bytes are hashed into a version**: `annotation_policies.yaml`, `annotation_class_map.yaml`,
   `naming/starship_component_names.yaml` (all in `reconciliation_version`), `gene_prediction/pfam_*_families.tsv` and the HEADER strings of
   `build_pfam_lists.py` that write them (their sha256 is recorded in the Gene Prediction report) and `resistance/calibration_panel.yaml`
   (`panel_sha256` of the calibration records). A prose edit there moves a version for every run: change those 9 lines with the
   next real version bump of each file (the same rule CLAUDE.md gives the rule-env comments).
5. **History**: `docs/remediation/` (task cards), `docs/pipeline_five_steps.md` (the renaming record) and the `CHANGELOG.md` entries
   already written (the entry of this card is new), and `workflow/envs/*` (a comment-only edit renames the Snakemake environment, T450).

## Verify

```bash
python -m pytest tests/test_step_words.py -q -p no:cacheprovider
python -m pytest -m "not integration" -q -p no:cacheprovider && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
snakemake -n --configfile .tests/integration/config/config.yaml .tests/integration/config/gene_prediction.yaml
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
git grep -n -P '\b[Ss]teps? 0\b(?!/)' -- . ':!docs/remediation'   # only the kept cases above remain
```

Commit: `docs(five-steps)(T752): the prose says Gene Prediction, not Step 0`

## Outcome

See the Status line. Counts of what remains (the scan's own classification): 44 `Step 0/5` headings, 8 quoted badge labels, 26 lines of the
user's verbatim words, 10 table rows / titles / other numberings, 17 lines of `pipeline_steps.py` and `test_pipeline_steps.py`, 9 lines of hash-pinned
resources; 693 lines of history and rule-env comments are outside the scan.
