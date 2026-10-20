# T260 · CASSIS once per anchor gene: cassis.pl only for anchors antiSMASH did not seed

**Status:** done (t260-cassis-once-per-anchor-gene, this commit; one filter for both cassis.pl callers, ICS anchors antiSMASH delimited take its kept CASSIS prediction, CLI/Snakemake/web wired; measured live on Af293 chr5 (icsbgc, antiSMASH `full` run here) and chr6 (standalone CASSIS, T258's `full` output): 1 and 5 cassis.pl runs saved, borders identical on chr5, no region or BGC lost; unit 4253 passed, web 994 passed; not verified: a Snakemake run and a web job end to end, whole-genome host samples under `full` (projected), a SMIPS run of chr5)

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

**Step 0.** T259 (`2ce2d80`) is the commit below this branch (`git merge-base --is-ancestor`, decision 39).

**What antiSMASH seeds (verified in its source, 8.0.4).** `get_anchor_gene_names` (`antismash/detection/cassis/__init__.py`)
takes every CDS whose gene function is `CORE`; only the rule-based detection sets it (`hmm_rule_parser/cluster_prediction.py`,
used by `hmm_detection`, detection stage `AREA_FORMATION`, before CASSIS's `AREA_REFINEMENT`), and the JSON writes it as
`gene_kind` `biosynthetic` (`CDSFeature.to_biopython`, `GeneFunction.__str__`). The CASSIS module is absent from a record's
`modules` when `--cassis` was not given (checked on the four older host runs and T258's `comprehensive` base). The rules:
`isocyanide` = `cds(TauD and DIT1_PvcA)` (its EXAMPLE is xanthocillin on `NC_007198.1`), `isocyanide-nrp` =
`DIT1_PvcA and minimum(2, [AMP-binding, PP-binding, Transferase])` (`cluster_rules/strict.txt`). `filter_subregions` keeps,
per anchor, every prediction no larger one contains (largest first), so at least one is kept per anchor with predictions.

**What changed.**
- `consolidation/parsers/antismash.py`: `read_antismash_cassis_anchors` (core genes of the records whose modules hold
  CASSIS, every prediction by anchor in antiSMASH's order with `in_antismash_region`; a directory without a readable
  JSON report raises), `AntismashCoreGene`, `AntismashCassisPrediction`, `AntismashCassisAnchors`, `antismash_report_files`.
- `cassis.py`: the one filter `split_anchors_by_antismash` (skip with reason `delimited_by_antismash_cassis`, whether or
  not antiSMASH predicted anything), `antismash_cassis_anchors`, `antismash_cassis_record`; `run_cassis(antismash_dir=,
  antismash_anchors=)` records `skipped_anchors` and `antismash_cassis` in `<sample>_cassis_runs.json`, runs no cassis.pl
  when every anchor is skipped (`runs: []`, no inputs written), and reuses a run only for the same skip set
  (`is_cassis_complete(skipped=)`); `antismash_dir` is a CASSIS option.
- `icsbgc.py`: `delimit_anchors_with_cassis(antismash_dir=)` reads the skips back and gives each skipped anchor
  `antismash_cassis_border` (the first prediction antiSMASH **kept in its region**, in its ranking; see below) with
  `boundary_method = upstream:antismash-cassis@<version>` and a `boundary_note` stating the deviation; a core gene
  antiSMASH predicted nothing for, or whose prediction is on another record or misses the anchor CDS, stays anchor-only
  with a note; the run options record the antiSMASH reports' sha256 (`antismash_cassis_reports`) so another antiSMASH
  output is never answered with old loci; the run manifest gains `antismash_cassis`, `skipped_anchors`,
  `loci_by_boundary_method`; module docstring records the deviation (and no longer says antiSMASH detects no ICS).
- `consolidation/parsers/{cassis,icsbgc}.py`: `SKIP_DELIMITED_BY_ANTISMASH`, `skipped_anchor_note` (one
  `tool_runs[...].notes` sentence per skipped anchor); the CASSIS parser detects a run that skipped every anchor and
  ignores a table an earlier run left for a skipped anchor; icsbgc's parser gives antiSMASH-delimited loci
  `BOUNDARY_RULE_ANTISMASH` and `MOTIF_SCORE_TYPE_ANTISMASH`.
- Paths: CLI `--antismash-dir` on `funsuite icsbgc` / `funsuite cassis`; `discover_bgcs` (`funsuite bgc-mining`, web job)
  names `<sample>/antismash` to `ANTISMASH_CASSIS_READERS` when antiSMASH is in the run and refuses a caller's own
  (`DISCOVER_BGCS_TOOL_ARGUMENTS`); Snakemake: `icsbgc_mining` and `cassis_mining` take the named input
  `antismash=get_antismash_cassis_input` (only when antiSMASH is in `tools.bgc_mining`), `run_mining_tool.py` turns it into
  `antismash_dir` and the adapters into `--antismash-dir`. `snakemake --rulegraph --cores 4`, base against branch: new
  edge `antismash_mining -> icsbgc_mining` (integration config, 37 to 38 edges) and, with `smips` and `cassis` listed,
  `antismash_mining -> cassis_mining` too (48 to 50). Web runner: the icsBGC card counts antiSMASH-delimited loci apart.
- `config/config.yaml`: `cassis.anchors_from_smips: true` (cassis stays out of the default tools); comments.
- Web text only: the launcher's icsBGC and CASSIS descriptions and the About page's icsbgc / CASSIS rows say an anchor
  antiSMASH's CASSIS delimited is not given to cassis.pl (the About row also no longer says antiSMASH detects no ICS).
- Docs: `docs/bgc_mining.md` (new section "CASSIS once per anchor gene (T260, decision 35)" with the measurement, roster
  rows, icsbgc parser table, CLI examples), `docs/data_dictionary.md` (icsbgc evidence metadata, ToolRun notes),
  `README.md`, `config/README.md`, `CLAUDE.md` (architecture paragraph).
- Tests: `tests/antismash_cassis_testkit.py` (antiSMASH reports in antiSMASH's layout; the real chromosome 6 report of
  T259's fixture with its ten real core genes as CDS features), 7 tests in `test_cassis.py` (real-report filter: 10 core
  genes, 11 predictions, the demo's 9 SMIPS anchors -> 2 run / 7 skipped, gene name and protein id matched; no antiSMASH /
  no CASSIS; unreadable outputs; run_cassis skip, manifest, reuse and stale tables; every anchor skipped; CLI;
  `discover_bgcs`), 6 in `test_icsbgc.py`, 3 in `test_workflow_patterns.py`. Nine mutants of the logic (filter off, any
  `gene_kind` as core, core genes outside CASSIS records, icsbgc ignoring antiSMASH borders, reuse ignoring the skip set,
  stale tables read, kept flag ignored, last prediction taken, start not 1-based) are each caught.

**Policy choice made here (not in the decision text): which antiSMASH prediction an ICS locus takes.** The card says
"antiSMASH's CASSIS borders". antiSMASH ranks its predictions by abundance but uses, for its region, only the ones it
keeps (`filter_subregions`); its *best* one can be dropped. Measured on chromosome 5: for `AFUA_5G02660` the best is the
two genes `AFUA_5G02660`-`AFUA_5G02670` (696,501-700,845), dropped; the kept one is `AFUA_5G02610`-`AFUA_5G02670`
(685,654-700,845), exactly the locus Fungal_ICSBGCs' `cassis.pl` rule gives. The locus therefore takes the first kept
prediction (else the first). Taking the best would have shrunk the xanthocillin locus from 8 genes to 2.

**Measured (2026-10-20, host shared with T256's InterProScan job, so times are indicative).** Details in
`docs/bgc_mining.md`.
- Chromosome 5 (`NC_007198.1`), new antiSMASH 8.0.4 `full` run here (`FUNSUITE_MEME_DIR` = T257's scratch MEME 4.11.2,
  4 CPUs, 3,037 s, 9 core genes, CASSIS predictions for all): icsbgc base 1 cassis.pl run (1,032 s at 2 CPUs), branch 0
  (1.6 s); borders identical (685,654-700,845, 8 genes), method `upstream:cassis@aacb854` -> `upstream:antismash-cassis@8.0.4`,
  motif `+0_-3` -> `+00_-03`, score 0.36 -> 0.86 (different quantities, both recorded with their type), predictions 83 ->
  2. `funsuite bgc-mining --tools antismash,icsbgc` (antiSMASH reused) gives the same summary byte for byte.
  Consolidated: 9 BGCs both sides, same spans, genes, tiers; only `BGC_004`'s icsbgc evidence and the notes change.
- Chromosome 6 (`NC_007199.1`), standalone CASSIS on the demo's 6 SMIPS anchors with T258's `full` antiSMASH: base 6 runs
  (57 min 23 s at 3 CPUs, T257's real runs composed into one directory), branch 1 run (`AFUA_6G07240`, 11 min 8 s at 2
  CPUs, outputs byte-identical to base's), 5 skipped. Consolidated with T258's antiSMASH/f-BGM/FunBGCeX/icsbgc: 9 BGCs both
  sides, same spans and genes; CASSIS raw predictions 8 -> 1 (it leaves BGC_003/006/007/008, whose `cassis_boundaries`
  become `null`); BGC_007 High -> Medium (tiers 1/6/2 -> 0/7/2); `cassis_boundary_evidence` 19 -> 12, so `AFUA_6G09660`
  now has antiSMASH's borders only (T258's disagreement with cassis.pl disappears because cassis.pl no longer runs on it).
- Other host samples (older antiSMASH runs without CASSIS; projection from their core genes): `cassis.pl` runs for icsbgc
  4 -> 2 and for standalone CASSIS on SMIPS anchors 48 -> 8 across GCF_000219625.1, GCF_000585535.1, Rickiella_edulis.
- Decision 39: no region and no BGC is lost; the differences are the tier of BGC_007 (chr6) and the CASSIS evidence.

**Verify.** `ruff check src workflow tests`: all checks passed. `python -m pytest -m "not integration" -q`: 4253 passed,
64 deselected (base 4237 + 16 new). `python -m pytest tests/test_cassis.py tests/test_icsbgc.py -q`: 213 passed, 8 skipped
(integration tests skipping by design). `uvx snakefmt==2.0.3 --check workflow Snakefile`: 8 files unchanged.
`snakemake -n --configfile .tests/integration/config/config.yaml`: 13 jobs. `npm --prefix web test`: 1012 tests, 994
passed, 18 skipped, 0 failed; `npm --prefix web run build`: built. Headless Chrome 155 (`funsuite view` on port 8260): the
launcher with a staged genome and the About page at 1280 and 390 px, light and dark: the new sentences render at
12.33 / 13.33 px in the cards' existing slate-600/700 (light) and slate-400/300 (dark) classes, no sideways scroll.

**Not verified.** A Snakemake run and a web job end to end (they call the same `funsuite` commands / `discover_bgcs`; the
DAG was shown with `--rulegraph`, the rule script's named input in a unit test); `full`-profile runs of the whole-genome
host samples (hours each: projected from their core genes); a SMIPS run of chromosome 5 (InterProScan was busy with T256).

**Follow-ups.** New card **T321** (decision needed): an anchor both icsbgc and standalone CASSIS list that antiSMASH's
CASSIS did not delimit (an ICS–NRPS gene SMIPS also lists, with antiSMASH absent or without CASSIS) still goes through
cassis.pl twice; on the host samples the only such anchor (`A1O5_05364`) is an antiSMASH core gene, so it is covered under
`full`. For **T318** (web shows the CASSIS evidence): under the default profile an antiSMASH core gene now has antiSMASH's
predictions only; cassis.pl evidence remains for non-core anchors.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
