# T275 · Annotation: localization and topology from the InterProScan run plus peroxisomal-signal rules

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T268 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T268.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.
- **Answer of 2026-10-19, later in the evening (decision 40).** Localization evidence comes from the genome-wide InterProScan run (SignalP 6 when installed, DeepTMHMM2 by default) and from **DeepLoc 2.1** (Fast model), which T293 installs from the user's licensed copy with a standalone `funsuite deeploc2` command: this card runs it on the BGC genes in Step 2 when it is installed (wired in the CLI, Snakemake and the web runner), reports "not installed" otherwise, and records its 10 localization and 4 membrane-type probabilities as `subcellular_location` / membrane-type hints (never a role, spec §5). Step 2 below ("TMbed or DTU standalones are later cards") no longer applies to DeepLoc 2.1.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Fungal SM steps happen in the ER, peroxisomes, vesicles and vacuoles. Decision 34 removes `secreted`/`membrane` read from input files. The genome-wide InterProScan run (T256) includes the licensed sequence-feature members (SignalP 6, DeepTMHMM, Phobius) by default (decision 32 as amended); TargetP 2 and DeepLoc are not InterProScan members and stay opt-in standalones.

## Task card

**T275 · Ingest signal peptides and TM topology from the InterProScan run; add PTS1/PTS2 rules** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/localization.py` (new), `src/funsuite_bgc_np/annotation_vocab.yaml`, `config/config.yaml`, `tests/test_annotation_localization.py`, `docs/bgc_annotate.md` (§ localization, rule citations).

Do:
0. Ingest SignalP/DeepTMHMM/Phobius rows from the T256 run when present (`source: interproscan6`); never run them again.
1. PTS1 = C-terminal tripeptide `[SAC][KRH][LM]$`; PTS2 = `[RK][LVI].{5}[HQ][LAF]` in the first 30 residues; `method: funsuite-heuristic:pts1` / `pts2`; level E4; cite the sources in the spec.
2. If no licensed member is installed, say so in the report; TMbed or DTU standalones are later cards (decision 15: opt-in).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_localization.py -q
```

Done when: localization rows come from the one InterProScan run and labelled rules, never from input files.

Commit: `feat(annotation): add localization and topology from InterProScan and peroxisomal-signal rules`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
