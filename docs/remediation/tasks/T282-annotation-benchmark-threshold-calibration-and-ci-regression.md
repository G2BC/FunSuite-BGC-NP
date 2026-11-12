# T282 · Annotation: benchmark, threshold calibration and CI regression

**Status:** todo (since the board review of 2026-11-04, decision 77, the gold-set and reporting part of card T441, which holds the held-out benchmark and the calibration of every provisional number; its transporter part is done by T538)

**Decision made (2026-10-21, decision 42):** T264's gold-label review is answered (G1–G4, T264's Decided section), so this card is unblocked; T348 (decided A) first confirms the class map with the PI. The answers are not yet applied to `gold/gold_expected.tsv` (every label is still `curation_status=auto`, on which step 5 publishes no metric). Decided cards that wait for this card's measurements: T330 (the PTS1 / PTS2 extensions), T337 (a faster DIAMOND mode for eggNOG-mapper), T340 (calibrate the MEROPS unit-coverage floor, set to 0.5).

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 3 · effort L · depends on: T279, T264 (gold labels reviewed) · spec: `docs/bgc_annotate.md` (written by T262) §5, §6

**Order.** Last card of the default path.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The step must show what it adds over antiSMASH alone and calibrate its thresholds on fungal data. The gold set (T264) and benchmark-mode reference databases (T270, T274) exist for this.

## Task card

**T282 · Measure the step against antiSMASH alone, tune thresholds on the gold set, and lock CI** — L · spec `docs/bgc_annotate.md` (written by T262) §5, §6 —

Files: `src/funsuite_bgc_np/bgc_annotate/benchmark.py` (new), `src/funsuite_bgc_np/cli.py` (`funsuite bgc-annotate benchmark`), `docs/bgc_annotate_benchmark/<YYYY-MM-DD>.md`, threshold values in `config/config.yaml` (with provenance comments), `tests/test_annotation_benchmark.py`, `.github/workflows/ci.yml` (tiny-subset metrics).

Do:
0. Benchmark mode with leakage-free reference databases.
1. Metrics per role and per protein class: precision, recall, F1; per-level precision (calibration); abstention (E5 share); conflict rate.
2. Baselines: reconciliation fed only the antiSMASH harvest, the default tool list, the full list; runtime and resources of each.
3. Expectations table (each row human-verified before use): gliotoxin, viriditoxin (degraded hydrolase flagged dirigent-like), lovastatin, compactin, paxilline (Pyr4-family cyclase), ustiloxin B (DUF3328 motifs competent), a trichothecene, aflatoxin/sterigmatocystin, mycophenolic acid (IMPDH copy), aspterric acid (DHAD copy), fellutamide B (proteasome subunit), fumigermin (captain proximity only, decision 36), xanthocillin (ICS), CYP51 and actin controls.
4. Tune: reference E1 identity, TC levels, TF ortholog identity; record old and new values and the metric.
5. No metric is published on `auto` gold labels.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite bgc-annotate benchmark --gold tests/fixtures/annotation/gold
```

Done when: the benchmark report exists with the antiSMASH-only baseline, thresholds are calibrated with provenance, and CI fails on a regression.

Commit: `test(annotation): benchmark the functional annotation step and lock regressions in CI`

## Cases handed in by other cards

- **T784 (the user, 2026-11-12, option A).** Three transcription-factor calls that rest on one CDD `cd14686` (bZIP) hit alone, which
  rpsbproc called `SPECIFIC`, on the kept 368-Starship batch: `SSB000430.1_g00420` (an ankyrin-repeat protein, PANTHER PTHR46680; the
  hit at residues 31-66, E 1.1e-3, bit score 34.8; P17's class-prefix veto then removes its EC:2.3.2.-), and `SSB002313.1_g00600` /
  `SSB002320.1_g00590` (one 151-residue disordered protein with a coiled coil at 25-52; the hit at 22-54, E 7.5e-3). The benchmark may
  propose a floor for a TF call that rests on CDD alone if it measures one; until then CDD's own threshold decides.

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.

## Board review (2026-11-04)

Kept as T441's gold-set part. Still open: `bgc_annotate/benchmark.py`, the report, the antiSMASH-only baseline, the CI lock; all 167 labels of `tests/fixtures/annotation/gold/gold_expected.tsv` are `auto`, so no metric may be reported before the PI's review (T348) and decision 42's G1-G4. Stale: the thresholds are `TOOL_DEFAULTS` constants, not config keys, and the repository's calibration pattern is a maintainer script under `tests/benchmark/` writing a JSON record a unit test keeps equal to the defaults (`resources/tcdb/floor_calibration.json`, T538), cheaper than the card's CLI. T337's option B (eggNOG sensitivity) is void: decision 69.
