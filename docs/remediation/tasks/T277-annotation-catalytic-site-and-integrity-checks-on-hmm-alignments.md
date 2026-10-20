# T277 · Annotation: catalytic-site and integrity checks on HMM alignments

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T268 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T268.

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

Homology and EC predictors can keep assigning the original function to enzymes whose catalytic residues are destroyed (the card pack cites a 2026 active-site-disruption benchmark, EnzymARC on bioRxiv, for DIAMOND and CLEAN; *unverified*: read the preprint before quoting it in the spec). Integrity separates a family label from a working enzyme and flags non-catalytic partners (e.g. the viriditoxin dirigent-like α/β-hydrolase VdtD lacks its catalytic serine). antiSMASH `--asf` already checks NRPS/PKS active sites (harvested by T267); this card does not duplicate them.

## Task card

**T277 · Check essential residues on Pfam/HMM alignments and label integrity** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/catalytic.py` (new; pyhmmer), `src/funsuite_bgc_np/resources/catalytic_rules.yaml` (new), `setup_tools.py` (Pfam-A HMMs of the release in the InterProScan run, Pfam 38.2 today; reuse an installed copy through `tool_asset_root` if one exists), `tests/test_annotation_catalytic.py`, `docs/bgc_annotate.md` (§ integrity).

Do:
0. Rules with family, model, essential and supporting positions, citation, status draft|active. Positions come from aligning the literature reference to the model; a rule is active only after a test shows the reference passes and a point-mutated copy fails.
1. Initial rules: P450 (PF00067) heme Cys; α/β-hydrolases (PF00561, PF07859, PF12697) Ser-His-Asp; SDR (PF00106, PF13561) YxxxK; FAD monooxygenase (PF01494) GxGxxG; BVMO (PF00743); class I terpene synthase DDxxD and NSE/DTE; DUF3328 (PF11807) HxxHC; ABC NBD (PF00005) Walker A/B; Zn2Cys6 (PF00172) six Cys; S8/S9 triads; PLP Schiff-base Lys.
2. `integrity_status`: competent | degraded | truncated_model (< 70 % model coverage) | not_assessed | not_applicable; `degraded` is not "nonfunctional". Level E3.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_catalytic.py -q
```

Done when: every active rule passes on its reference and fails on a mutated copy, integrity labels follow the spec, and no NRPS/PKS check duplicates antiSMASH.

Commit: `feat(annotation): check catalytic residues and label enzyme integrity`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
