# T267 · Annotation: harvest every antiSMASH annotation of the Step 1 run (no tool runs)

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T258 · spec: `docs/bgc_annotate.md` (written by T262) §3, §4, §7

**Order.** After T265 and T258 (the 13-toggle run).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The 13-toggle antiSMASH run (T258) writes per-CDS and per-region results that consolidation and Step 3 read only in part: consolidation reads regions, protoclusters and gene kinds; Step 3's T227 harvest (`routing_evidence.py`) reads core-enzyme evidence (rules, domain architecture, aSModule, KS subtype, active-site checks). The rest — smCOG and trees, gene functions (halogenases, MITE, Resfams), full-genome Pfam and TIGRFam hits, Pfam2GO, RRE, RiPP precursors, TFBS, TTA, KnownClusterBlast/ClusterCompare/ClusterBlast, NRPS/PKS and terpene predictions, CASSIS motifs — reaches no report.

## Task card

**T267 · Turn every antiSMASH module output into Step 2 evidence; nothing unmapped is dropped** — M · spec `docs/bgc_annotate.md` (written by T262) §3, §4, §7 —

Files: `src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py` (new; reuses `consolidation/parsers/antismash.py` and `routing_evidence.py` readers — no third antiSMASH parser), `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (module and CDS-qualifier keys → feature types; from the pack's `resources/antismash/antismash_module_map.yaml`, checked against a real JSON), `src/funsuite_bgc_np/annotation_vocab.yaml` (feature types), `config/config.yaml` (`tools.bgc_annotate`), `tests/test_annotation_antismash_harvest.py`, a trimmed real JSON fixture (≤ 200 KB), `docs/bgc_annotate.md` (§ harvest).

Do:
0. List the JSON's top-level keys, `records[].modules` names and CDS qualifier names on a real 13-toggle output before mapping (never print the file).
1. Every module key and qualifier maps to a feature type or to `antismash_other` (raw path, snippet ≤ 2 KB, warning); coverage report per run.
2. Levels per spec §5: domain-level calls E3; bacterial-trained predictions (A-domain and AT specificity, KR stereochemistry, T2PKS, RRE, Resfams, smCOG) E4; TFBS and TTA E5 and never a role (spec §6).
3. Scope: locus-member genes by default; genome-wide results for other genes are counted, not ingested.
4. Re-harvest of an unchanged JSON adds nothing.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_antismash_harvest.py -q
```

Done when: every antiSMASH module output of the fixture is mapped or reported as `antismash_other` (coverage 100 %), the levels follow the spec, and the real-data counts per feature type are in the Outcome.

Commit: `feat(annotation): harvest every antiSMASH module output as Step 2 evidence`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
