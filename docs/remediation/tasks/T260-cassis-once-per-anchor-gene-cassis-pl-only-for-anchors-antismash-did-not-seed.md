# T260 · CASSIS once per anchor gene: cassis.pl only for anchors antiSMASH did not seed

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 2 · effort M · depends on: T259 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** After T259.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **Answers (2026-10-19):** ICSBGC anchors that antiSMASH already delimited take antiSMASH's CASSIS borders (a recorded deviation); **standalone CASSIS stays opt-in** (upstream quotes about 40 min per anchor on 2 CPUs).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

After T258 three routes could run CASSIS on the same gene: antiSMASH `--cassis` (anchors = every antiSMASH CORE gene), ICSBGC (default tool; `cassis.pl` on every PF05141 anchor, T36) and standalone CASSIS (opt-in; `cassis.pl` on listed or SMIPS anchors). antiSMASH's own rules anchor some isocyanide genes (`isocyanide`: `cds(TauD and DIT1_PvcA)`; `isocyanide-nrp`: `DIT1_PvcA` with NRPS domains), so ICS–TauD fusions and ICS–NRPS genes would be delimited twice. Decision 35: each anchor gene goes through CASSIS once; `cassis.pl` runs only for anchors antiSMASH did not seed. Upstream's runtime note: about 40 min per anchor with 2 CPUs (`config/config.yaml`, `cassis:`).

## Task card

**T260 · Skip in cassis.pl every anchor that is an antiSMASH core gene; opt-in standalone CASSIS takes SMIPS anchors** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/cassis.py` (anchor filter shared by both callers), `src/funsuite_bgc_np/icsbgc.py` (`delimit_anchors_with_cassis` uses the filter; an ICS anchor antiSMASH delimited takes the antiSMASH CASSIS borders, labelled with that method), `workflow/rules/bgc_mining.smk` (`icsbgc_mining` and `cassis_mining` take the antiSMASH output as input), `config/config.yaml` (`cassis.anchors_from_smips: true` when `cassis` is enabled; `cassis` stays out of the default `tools.bgc_mining`), `src/funsuite_bgc_np/consolidation/parsers/{cassis,icsbgc}.py` (skipped anchors recorded), `tests/test_cassis.py`, `tests/test_icsbgc.py`, `docs/bgc_mining.md`.

Do:
0. Check T259 merged.
1. Anchor filter: read the antiSMASH JSON of the sample; an anchor whose locus tag is an antiSMASH CORE gene is skipped by `cassis.pl` with reason `delimited_by_antismash_cassis` (recorded per anchor in `<sample>_cassis_runs.json` and in the consolidated report), whether or not antiSMASH's CASSIS found a prediction (a second run would be a second CASSIS run).
2. ICSBGC fidelity: Fungal_ICSBGCs delimits with `cassis.pl`; for skipped ICS anchors the locus takes antiSMASH's CASSIS borders and says so in `boundary_method`/`method`; record this deviation in `docs/bgc_mining.md` and in the ICSBGC doc block.
3. Standalone CASSIS stays opt-in (decision 35 as amended). When enabled, its anchors are the SMIPS anchors minus antiSMASH CORE genes; explicit `cassis.anchors` are still accepted and filtered the same way. With it disabled, SMIPS-only anchors stay single-gene loci with `boundary_method: not_computed`, as today.
4. Measure on the four host samples, with standalone CASSIS enabled and disabled: anchors per route, anchors skipped, total CASSIS wall time base against branch; loci of the consolidated report base against branch with every difference explained.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_cassis.py tests/test_icsbgc.py -q
```

Done when: no anchor gene goes through CASSIS twice in one sample, skipped anchors are recorded with their reason, opt-in standalone CASSIS runs on SMIPS anchors minus antiSMASH core genes, and the consolidated loci differences are listed and explained.

Commit: `feat(cassis): run CASSIS once per anchor gene across antiSMASH, ICSBGC and standalone CASSIS`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
