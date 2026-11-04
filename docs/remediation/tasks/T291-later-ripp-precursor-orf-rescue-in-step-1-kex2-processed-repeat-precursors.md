# T291 · LATER: RiPP precursor ORF rescue in Step 1 (KEX2-processed repeat precursors)

**Status:** closed (board review of 2026-11-04, decision 77: its premise no longer holds: InterProScan runs in BGC Annotate (decision 41), Step 0 exists and a domain never makes a gene (decision 67))

**Feature:** Step 1: one run per tool

Step 1: one run per tool, later · effort M · depends on: T256 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** Later card; not on the default path. Opt-in (decision 15) unless the user decides otherwise.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Gene callers miss short KEX2-processed repeat precursors (dikaritin/ustiloxin-type) next to DUF3328 genes. Gene discovery is mining, so this is Step 1. A rescued ORF has no input locus tag: it needs an identifier rule the user approves.

## Task card

**T291 · Rescue repeat-precursor ORFs in DUF3328 loci before consolidation** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/orf_rescue.py`, `workflow/rules/bgc_mining.smk` (rule after InterProScan and the miners), config, `tests/test_orf_rescue.py`, `docs/bgc_mining.md`.

Do:
0. Scope: loci whose proteins carry PF11807 in the T256 run. Six-frame ORFs ≥ 40 aa with ≥ 2 KR/RR-flanked repeats, not overlapping a CDS on the same strand; `method: funsuite-heuristic:orf-rescue`.
1. Rescued ORFs go through the same InterProScan run configuration (a second call on the rescued ORFs only; state it). Identifier rule: ASK.
2. Step 2 keeps them ≤ E4 unless the locus has DUF3328 and the ORF a signal peptide.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: a planted precursor is recovered once, random DNA yields none, and the identifier rule is the user's.

Commit: `feat(mining): rescue RiPP repeat-precursor ORFs in DUF3328 loci`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
