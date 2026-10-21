# T321 · CASSIS once per anchor gene: an anchor both icsbgc and SMIPS list, when antiSMASH's CASSIS did not delimit it

**Status:** done (t321-icsbgc-reuses-the-standalone-cassis-run, this commit; option A built on the three paths, unit/workflow tests, rule graph and dry runs verified; the live base-vs-branch cassis.pl measurement was cut short by the usage quota: see Outcome)

**Feature:** Step 1: one run per tool (follow-up of T260)

Step 1 · effort S–M · depends on: T260 · spec: decision 35 (`docs/remediation/README.md`), `docs/bgc_mining.md` "CASSIS once per anchor gene (T260, decision 35)"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the decision and section named above and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option A: when standalone CASSIS ran `cassis.pl` on the anchor in the same sample with the same cut-offs, icsbgc reads that
  run's `<anchor>_all_predictions.csv` instead of running `cassis.pl` again and records the skip (`skipped_anchors`, a reason such
  as `delimited_by_standalone_cassis`); `icsbgc_mining` waits for `cassis_mining` when both are listed (a new Snakemake edge).
  Steps 1 to 3 of the Task card apply.
- Since decision 41 (T316, on `main`) SMIPS is no BGC Mining tool and standalone CASSIS takes explicit anchors only
  (`cassis.anchors` / `cassis.anchors_file`, `funsuite bgc-mining --cassis-anchor`; `--anchors-from-smips` is left only on the
  standalone `funsuite cassis`, after a standalone `funsuite smips` run). The double run is therefore an anchor named to
  standalone CASSIS that icsbgc also lists, and step 3 names `A1O5_05364` as a standalone CASSIS anchor with `cassis` and
  `icsbgc` and no antiSMASH, instead of `--tools smips,cassis,icsbgc`.
- Card T369 (C231, decision 42) may change which prediction of that table icsbgc keeps (the one with the most genes, not the
  first row): this card reads the table with whichever rule is current when it runs.

## Why this card exists (found while running T260, 2026-10-20, base `t259-…` 2ce2d80)

T260 runs `cassis.pl` only for anchors antiSMASH's own CASSIS did not seed: both `cassis.pl` callers (`funsuite icsbgc` around its PF05141 anchors and the opt-in standalone `funsuite cassis`, whose default anchors are SMIPS's) skip an antiSMASH core gene of a `--cassis` run (`cassis.split_anchors_by_antismash`). Decision 35 says nothing of an anchor that **both** callers list and antiSMASH's CASSIS did not delimit: an ICS gene that SMIPS also calls an anchor (an ICS–NRPS fusion is SMIPS type `NRPS`/`NRPS-like`) goes through `cassis.pl` twice in one sample, once in `results/<sample>/icsbgc/boundaries/` and once in `results/<sample>/cassis/`, when

- antiSMASH is not part of the run, or runs a profile without CASSIS (`comprehensive`, `standard`, `minimal`), or
- antiSMASH does not call that gene a core gene (its `isocyanide-nrp` rule normally does for ICS–NRPS genes).

Both runs use the same upstream cut-offs (icsbgc's are Fungal_ICSBGCs' `--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2`, which are also `cassis.pl`'s defaults), so the two runs repeat the same work, and the consolidation reads both: the icsbgc locus (first-row rule, `upstream:cassis@<commit>`) and the CASSIS tool's cluster (`cassis.pl`'s own most-abundant choice) as two evidence records.

Measured on the host samples (T260's Outcome): the only anchor both list is `A1O5_05364` of `GCF_000585535.1` (ICS–NRPS, an antiSMASH core gene), so with the default profile `full` it goes through CASSIS once (antiSMASH's). With antiSMASH left out, or with an older profile, it would go through `cassis.pl` twice if `smips,cassis,icsbgc` are all selected.

## Decision needed

- **A (recommended):** icsbgc reuses the standalone run: when standalone CASSIS ran `cassis.pl` on the anchor in the same sample with the same cut-offs, icsbgc reads that run's `<anchor>_all_predictions.csv` (its first-row rule unchanged) instead of running `cassis.pl` again, and records it (`skipped_anchors` reason e.g. `delimited_by_standalone_cassis`). Needs `icsbgc_mining` to wait for `cassis_mining` when both are listed (a new Snakemake edge) and `STEP_TOOL_ORDER` already runs `cassis` before `icsbgc`.
- **B:** standalone CASSIS leaves out the PF05141 anchors icsbgc delimits: needs the icsbgc anchor scan before standalone CASSIS (the reverse edge and order).
- **C:** accept the double run when antiSMASH's CASSIS is absent (document it only).

## Task card

Files: `src/funsuite_bgc_np/cassis.py`, `src/funsuite_bgc_np/icsbgc.py`, `src/funsuite_bgc_np/base.py` (`STEP_TOOL_ORDER`, only for B), `workflow/rules/bgc_mining.smk`, `workflow/rules/common.smk`, `src/funsuite_bgc_np/consolidation/parsers/{cassis,icsbgc}.py`, `tests/test_cassis.py`, `tests/test_icsbgc.py`, `tests/test_workflow_patterns.py`, `docs/bgc_mining.md`, `config/README.md`.

Do (after the decision):
1. Implement the chosen rule in the shared filter, so that no anchor gene goes through `cassis.pl` twice in one sample with any tool list and any antiSMASH profile; record each skip with its reason, as T260 does.
2. Show the new Snakemake edge with `snakemake -n --rulegraph` and keep CLI, Snakemake and the web runner consistent.
3. Measure on a sample where an ICS–NRPS anchor is listed by both (GCF_000585535.1's `A1O5_05364`, with `--tools smips,cassis,icsbgc` and no antiSMASH): `cassis.pl` runs base against branch and the consolidated loci.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
python -m pytest tests/test_cassis.py tests/test_icsbgc.py -q
```

Commit: `feat(cassis): run cassis.pl once for an anchor both icsbgc and SMIPS list`

## Outcome

Built option A (decision 42) on `origin/main` `b1bac33` (T309 included).

- **Rule** (`cassis.split_anchors_by_standalone_cassis`, applied in `run_cassis` after the antiSMASH filter, so an
  antiSMASH core gene keeps antiSMASH's borders): an ICS anchor the sample's standalone CASSIS run already gave to
  `cassis.pl` (manifest invocation, exit 0) on the same input and with the same cut-offs (CPU count aside) is not run
  again; it is recorded in `skipped_anchors` (reason `delimited_by_standalone_cassis`) of `icsbgc/boundaries/` and of
  `funsuite_icsbgc_run.json`, with a `standalone_cassis` record (run read, its manifest sha256, anchors reused, or why
  none were: other cut-offs). icsbgc reads that run's `<anchor>_all_predictions.csv` with the unchanged first-row rule
  and that run's gene table and `upstream:cassis@<commit>`; no `boundary_note` (no deviation). The consolidation's
  icsbgc notes get one sentence per such anchor (`parsers/cassis.skipped_anchor_note`).
- **Never a silent re-run** (`cassis.read_standalone_cassis_run`): a named standalone run that is missing, has no
  `cassis.pl` manifest, did not finish, was made on another input, or lost a recorded table stops icsbgc. Other
  cut-offs: icsbgc runs `cassis.pl` itself and records and logs why.
- **Paths**: `funsuite icsbgc --standalone-cassis-dir`; `discover_bgcs` (CLI `bgc-mining`, web job) names the
  directory the run's `cassis` tool returned (`STEP_TOOL_ORDER` runs it first; `mining.STANDALONE_CASSIS_READERS`; a
  caller cannot pass `standalone_cassis_dir`; a sample on which CASSIS had not run before icsbgc stops); Snakemake:
  `icsbgc_mining` input `cassis=get_standalone_cassis_input` (when `cassis` is listed and `icsbgc.skip_cassis` is
  false), turned into `--standalone-cassis-dir` by `run_mining_tool.py` and the icsbgc adapter. The web runner needed
  no change (it calls `discover_bgcs`).
- **Rule graph** (`snakemake -n --rulegraph --cores 4`, `origin/main` against the branch): the integration config with
  `cassis` added and `icsbgc.skip_cassis: false` gains `cassis_mining -> icsbgc_mining` (45 to 46 edges); the
  integration config (39) and the `skip_cassis: true` variant (45) are unchanged.
- **Live measurement** (GCF_000585535.1, `funsuite bgc-mining --tools cassis,icsbgc --cassis-anchor A1O5_05364
  --cpus 4 --skip-mibig-blast --skip-bigscape --skip-corefinder`, MEME 4.11.2 scratch build, `funsuite-cassis` perl,
  host shared with other agents' heavy jobs, load 19-26 on 10 cores): on `origin/main` standalone CASSIS ran
  `cassis.pl` on `A1O5_05364` (14:05:25-14:35:23 UTC, 1,798 s, exit 0, 72 prediction rows) and icsbgc then started
  `cassis.pl` on `A1O5_05364` again in `icsbgc/boundaries/` (14:35:26, the double run this card removes; its log holds
  the same command and cut-offs). That base run was then stopped, and the branch run was not made: the orchestrator
  asked to stop further runs (usage quota). The branch behaviour is pinned by unit tests instead
  (`test_icsbgc_reads_the_standalone_cassis_run_instead_of_running_cassis_pl_twice`: cassis.pl once per anchor, the
  icsbgc summary byte-identical to a run that delimited the anchor itself; a mutant without the filter fails 5 tests).
