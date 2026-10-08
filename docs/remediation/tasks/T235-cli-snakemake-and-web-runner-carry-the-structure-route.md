# T235 · CLI, Snakemake and the web runner carry the structure route: summary, `structure_routes.tsv`, job parameters

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 2b · effort M · depends on: T230 · spec: `docs/step_02_structure_routing.md` §7.1, §7.6

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D1**: phase 2 carries the route into Steps 3 and 4, the exports, and the CLI, Snakemake and the web runner (this card is the second half of it, split from T230 for its file count). The web job takes no threshold (decision 21, T126): the routing's two parameters are constants of `TOOL_DEFAULTS` that the job records as `metadata.parameters`, never retyped.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. A new output of a Snakemake rule is declared in the rule, and the rule scripts keep their dual mode (Snakemake `script:` and standalone CLI).
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Three execution paths sit on the one CLI contract (`CLAUDE.md`): `funsuite structure` directly, Snakemake (`workflow/rules/step_02_structure_prediction.smk` declares `step2_predictions.json` and `stachelhaus_nn_predictions.tsv`, nothing for a route) and the web runner (`server/pipeline_runner.py`, which runs Step 2 as a `funsuite structure` subprocess in `funsuite-raichu`, T87, and whose job card `tractability` counts "Tier A" and "bypassed", `server/job_manager.py:39`). After T233 the CLI's summary line still says "N routed to Tier A, M bypassed" (`cli.py:3031`), the web runner embeds an SVG for any prediction that is not `Bypassed` (`pipeline_runner.py:325`), and the web job's `metadata.parameters` knows nothing of the routing's `min_at_modules` and `assembly_cap` (`job_parameters`, `pipeline_runner.py:815`).

## Task card

**T235 · The CLI summary, a `structure_routes.tsv`, the Snakemake output, the web runner's card and the job parameters carry the route** — M · spec §7.1, §7.6 —

Files (about 11; mechanical wiring that cannot be split further): `src/funsuite_bgc_np/step2_structure_predictor.py` (write `structures/structure_routes.tsv`: one row per core and one per locus), `src/funsuite_bgc_np/cli.py` (the summary line says the six counts), `workflow/rules/step_02_structure_prediction.smk` (declare the TSV), `workflow/scripts/strategies/structure_strategies.py` (`:85`: the docstring still says "every Tier A BGC"), `src/funsuite_bgc_np/server/pipeline_runner.py` (the SVG embed rule, the Step 2 summary, `job_parameters` gets a `step2.routing` section copied from `TOOL_DEFAULTS`), `src/funsuite_bgc_np/server/job_manager.py` (the card), `docs/data_dictionary.md` (§1.C and the TSV), `README.md` and `config/README.md` (the Step 2 outputs and the summary), `tests/test_pipeline_runner.py`, `tests/test_workflow_patterns.py`.

Do:
0. Check T230 merged and re-verify references.
1. `structure_routes.tsv`: columns `bgc_id`, `scope` (`locus` or `core`), `locus_tag`, `canonical_class`, `structure_route`, `route_reasons` (codes joined by `;`), `mixed_locus`, `module_counts`, `contig_edge`; written beside `stachelhaus_nn_predictions.tsv` on every run. Tabular fixtures are `git add -f` (the ignore list covers `*.tsv`).
2. CLI: the summary prints the count of each route; the old "routed to Tier A / bypassed" wording goes.
3. Snakemake: the rule declares the TSV as an output and `snakemake -n` passes; the strategies' docstrings (`structure_strategies.py:85`) stop speaking of Tier A.
4. Web runner: the SVG embed rule asks the route (an `A_ASSEMBLE` record with a drawing), the tool card counts routes, and `job_parameters` records `step2.routing = {min_at_modules, assembly_cap}` from `TOOL_DEFAULTS` (a test keeps the record equal to the table); the web job still takes no threshold.
5. Docs: README and `config/README.md` say what the outputs and the summary are.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_pipeline_runner.py tests/test_workflow_patterns.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml        # targets before --configfile
funsuite structure "$COPY/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)" && column -t -s$'\t' "$COPY/NC_007199.1/structures/structure_routes.tsv" | cut -c1-200
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8235 --no-browser    # a web job on the demo FASTA stops after Step 2 here; GET /api/health
```

Done when: the three execution paths report the same routes for the demo, the TSV is written by each, `snakemake -n` and `snakefmt` pass, the web job's parameters record the routing constants, and the gates pass. A full Snakemake or web run is reported if it was done and named as unverified if it was not.

Commit: `feat(step2): carry the structure route into the CLI summary, structure_routes.tsv, Snakemake and the web runner`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
