# T235 · CLI, Snakemake and the web runner carry the structure route: summary, `structure_routes.tsv`, job parameters

**Status:** done (t235-cli-snakemake-and-web-runner-carry-the-structure-route, on t230 602700c; unit tier 3488 passed (base 3469), ruff 0, snakefmt and `snakemake -n` clean, web 761 pass + 18 skip and build ok, 18/18 mutants killed. REAL DATA on the 116 BGCs (Step 2 in `funsuite-raichu`): the CLI summary states 1 / 20 / 18 / 27 / 10 / 40 in plain words, `structure_routes.tsv` has 116 `locus` and 99 `core` rows, the web job's own command, a real web job (NC_007199.1, scratch port 8235) and a real Snakemake run of the Step 2 rule write the same table byte for byte, and every earlier Step 2 output is identical to the base (`jq -S`; the SVG differs by matplotlib's timestamp and clip ids). NOT verified: Steps 3 and 4 were not re-run (untouched code), a full Snakemake run of every step, the pages (no UI change), BGC-MAP's peak memory in the web job. CORRECTION of the card's expectation: Snakemake does NOT re-run Step 2 on existing results (measured; decision card T241))

**Feature:** Structure routing

Structure routing phase 2b · effort M · depends on: T230 · spec: `docs/step_02_structure_routing.md` §7.1, §7.6

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 7 of 9 and depends on T230: start its worktree from the branch of T230 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D1**: phase 2 carries the route into Steps 3 and 4, the exports, and the CLI, Snakemake and the web runner (this card is the second half of it, split from T230 for its file count). The web job takes no threshold (decision 21, T126): the routing's two parameters are constants of `TOOL_DEFAULTS` that the job records as `metadata.parameters`, never retyped.

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 8 (`min_at_modules` = 2 and `assembly_cap` = 8 are `TOOL_DEFAULTS` constants with no CLI option and are recorded in the job's `metadata.parameters`, built from the table and never retyped; the web job takes no threshold) and item 10 (the phase split is confirmed: the route is carried by the CLI, Snakemake and the web runner after the backend cards).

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
# real data (the harness below): the CLI path, then the web path
fs "$WT" structure "$S/branch/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)" && column -t -s$'\t' "$S/branch/NC_007199.1/structures/structure_routes.tsv" | cut -c1-200
fr "$WT" view "$S/branch" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8235 --no-browser &    # a web job on the demo FASTA stops after Step 2 here; GET /api/health; stop it with kill
```

Done when: the three execution paths report the same routes for the demo, the TSV is written by each, `snakemake -n` and `snakefmt` pass, the web job's parameters record the routing constants, and the gates pass. A full Snakemake or web run is reported if it was done and named as unverified if it was not.

Commit: `feat(step2): carry the structure route into the CLI summary, structure_routes.tsv, Snakemake and the web runner`

## Real-data A/B this card must run (approved on 2026-10-08)

The four samples are the 116 BGCs of the author's host: the demo `NC_007199.1` (9) and `NC_007198.1` (1) under `~/funsuite-demo/results-full/`, `Rickiella_edulis` (39) and `GCF_000585535.1` (67) under `results/` of the main checkout. They are read only through copies; the expected figures are those of `docs/step_02_structure_routing_impact.md`.

### The harness

```bash
# Real-data harness. A scratch directory, read-only copies: never the main checkout, never ~/funsuite-demo itself.
# Step 2 runs in the funsuite-raichu env (T87). WT = this card's worktree. The base is the tip of the card this one depends on:
# `git archive HEAD` run in $WT BEFORE the card's commit (HEAD is then the base; use HEAD~1 after the commit).
WT=/path/to/your/worktree; PY="$HOME/miniforge3/envs/funsuite-raichu/bin/python"
S=$(mktemp -d) && cd "$S" && mkdir branch base
for d in branch base; do
  for s in NC_007199.1 NC_007198.1; do rsync -a "$HOME/funsuite-demo/results-full/$s" "$d/"; done
  for s in Rickiella_edulis GCF_000585535.1; do rsync -a --exclude cassis --exclude icsbgc "/Users/alexandre/Documents/work/dev/FunSuite-BGC-NP/results/$s" "$d/"; done
done                                          # cassis/ (14 GB) and icsbgc/ (1.3 GB) are left out; copy them if a run asks for them
git -C "$WT" archive HEAD --prefix=src-base/ | tar -x -C "$S"
fs() { PYTHONPATH="$1/src" "$HOME/miniforge3/envs/funsuite-raichu/bin/funsuite" "${@:2}"; }     # fs "$WT" structure ...   |   fs "$S/src-base" structure ...
norm() { jq -S "del(.created_at) | $2" "$1" | sed "s#$3#<ROOT>#g"; }                          # norm FILE JQ_FILTER ROOT: drops the run time, rewrites the copy's root
PYTHONPATH="$WT/src" "$PY" -c 'import funsuite_bgc_np; print(funsuite_bgc_np.__file__)'       # must print a path under $WT, else the main checkout's code would run
```

```bash
# Same harness as above, plus the root env for Steps 3 and 4 (it holds the funsuite package, ClassyFire's RDKit and the web server):
fr() { PYTHONPATH="$1/src" "$HOME/miniforge3/envs/funsuite-bgc-np/bin/funsuite" "${@:2}"; }    # fr "$WT" classify ...
export FUNSUITE_ADMET_AI_ENV="$HOME/miniforge3/envs/funsuite-admet-ai"                            # Step 4's ADMET-AI (T86); Step 3 needs the tool envs it runs: pass --skip-* for the rest
```

### What the data must show (the approved appendix, section 2)

- The three execution paths (CLI, Snakemake, web job) report the same routes for the demo NC_007199.1: 1 `A_ASSEMBLE` (BGC_008), 3 `A_PARTIAL` (BGC_002, 003, 006), 4 `B_CLASS` (BGC_001, 004, 007, 009) and 1 `REVIEW` (BGC_005). `structure_routes.tsv` has one `locus` row per BGC (9 for the demo) and one `core` row per core, with the same routes as the JSON.
- The web job's `metadata.parameters` carries `step2.routing = {min_at_modules: 2, assembly_cap: 8}` equal to `TOOL_DEFAULTS` (a test keeps them equal). A full Snakemake or web run is reported if it was done and named as unverified if it was not.

## Outcome

**What changed.** `structure_routing.py` (pure): `ROUTE_WORDS` and `NO_STRUCTURE_WHY` (the interface's words, decision D3), `route_count_words`, `no_structure_words`, `ROUTES_TSV_NAME` / `ROUTES_TSV_COLUMNS` and `routes_table(predictions)`. `step2_structure_predictor.py`: `export_routes_tsv`, called by `process_sample` (the one place that writes the Step 2 outputs) beside `step2_predictions.json`, and `metadata.routes_tsv`. `cli.py`: the `funsuite structure` summary (the six counts in plain words, how many BGCs carry a structure and why the others carry none; the "routed to Tier A / bypassed" sentence and the route codes are gone from the text) and the help texts. `workflow/rules/step_02_structure_prediction.smk` declares `routes_tsv`; `run_structure_prediction.py` refuses a rule that declares it elsewhere; the strategies pass nothing new. `server/pipeline_runner.py`: `step2.routing` in `job_parameters` (a copy of `TOOL_DEFAULTS["structure_routing"]`), the first Step 2 card in plain words with the table as its artifact, `STEP2_ROUTES_TSV`; `server/job_manager.py`: the card is named "Structure routing (FunSuite rule)" (its id stays `tractability`). `web/src/types/bgc.ts` (`JobRoutingParameters`, types only), `data_dictionary.md` (1.C `step2.routing`, 7.D `metadata.routes_tsv`, new 7.E2), `dataIngestion.test.mjs`, README, `config/README.md`, the Step 2 guide (4.12), the design (1.3, 7.6, 8), the impact appendix (15), CLAUDE.md, the DMP. Tests: new `tests/test_structure_routes_tsv.py` (13), `test_step2.py` (process_sample writes the table beside the report), `test_pipeline_runner.py` (card, constants, stand-in report with routes), `test_workflow_patterns.py` (rule, script, strategies), `test_server.py` (ZIP).

**Real data.** See the impact appendix, section 15. The summary of the four samples sums to 1 / 20 / 18 / 27 / 10 / 40; the table has 215 rows (116 `locus`, 99 `core`; 6 mixed loci); the web command (`step2_command` + `_step2_env`, a shim interpreter running the branch's code in `funsuite-raichu`), a real web job on `data/genomes/NC_007199.1` (antiSMASH + FunBGCeX, no BiG-SCAPE or MIBiG search, stopped after Step 2 as the memory recipe says; its `metadata.parameters.step2.routing` is `{min_at_modules: 2, assembly_cap: 8}` and its ZIP holds the table) and a real Snakemake run of the Step 2 rule on `Rickiella_edulis` write the table byte for byte as the CLI does.

**Where the card and the approved design disagreed, or the card was wrong** (design followed):
1. The card puts the table "beside `stachelhaus_nn_predictions.tsv`"; it is written beside `step2_predictions.json` (the design, 7.6, and the brief). They are the same folder unless `--output-tsv` moves the other one, which moves only that one.
2. The card's `structure_strategies.py:85` docstring "every Tier A BGC" was already fixed by T233; nothing to change there. The card's "SVG embed rule asks the route" was also done in T233 (`_embed_svgs`); only its docstring was reworded.
3. `job_parameters` records `step2.routing = {min_at_modules, assembly_cap}` only; the mapping digests are the Step 2 report's `routing` (the card does not ask for them, and the server process and the Step 2 subprocess could be different installs).
4. **The card's expectation that a user with existing results sees the rule re-run once is wrong** (measured with Snakemake 9.27): `rule all` asks for `step2_predictions.json`, Snakemake judges a job by the outputs asked for, and the `code` trigger does not read a `script:` file, so a tree from before T235 is up to date and nothing re-runs. The table is written when Step 2 runs for a sample, or when it is asked for by name (`snakemake results/<sample>/structures/structure_routes.tsv`, reason `Missing output files`). `config/README.md` says so; whether `rule all` should ask for it is decision card T241.
5. The table's `route_reasons` column holds every code of the record (repeats included), so it does not depend on card T240 (which reason Steps 3 and 4 carry); the first code is not always the deciding one.
6. The TSV uses the same writer as the other TSVs of the suite (`csv.writer`, tab, CRLF line ends, `N/A` for no value). Booleans are `true` / `false`; the module counts are `antismash:<n>;funbgcex:<n>`; a `locus` row has `N/A` in every protein column.
7. The summary's reason for `Needs review` is "reasons in structure_routes.tsv", not a list: the REVIEW routes on this host are a lone tailoring prenyltransferase and a bacterial-type profile, which "evidence missing, tools disagree or a gate failed" (the design's meaning) would misdescribe.

**Found, not done.** The web job always runs BGC-MAP on an assembled locus (the launcher has no switch): on the demo it cost about 3 minutes with 4 threads in the real web job here; the peak was not measured. The web pages still say "Tier A" / "Bypassed" (T231, T236); the Python words live in `structure_routing.ROUTE_WORDS`, which T231 should mirror in TypeScript rather than retype.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
