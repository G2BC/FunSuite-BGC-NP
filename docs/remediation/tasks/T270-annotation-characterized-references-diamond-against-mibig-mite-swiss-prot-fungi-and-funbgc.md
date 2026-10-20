# T270 · Annotation: characterized references — DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort L · depends on: T265, T264 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T265 and T264 (fixtures); independent of the other annotator cards.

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

Reaction-level claims need a characterized reference (spec §5, E1 path). The repository already runs DIAMOND for the MIBiG KnownClusterBlast scoring in the `mibig_blast` env (`workflow/envs/mibig_blast.yaml`), which this card reuses. antiSMASH's own MITE labels (identity ≥ 60 %, region genes) are harvested by T267; this card searches all locus members with sensitive settings and reaction metadata (declared overlap, spec §7).

## Task card

**T270 · Search locus proteins against characterized-reference databases; the only E1 path** — L · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/refhits.py` (new), `setup_tools.py` (a `SetupStep("refhits")` that downloads MIBiG proteins + metadata, MITE, reviewed Swiss-Prot Fungi with function, EC and `ECO:0000269` flags, and FunBGCs only if its licence allows local use; builds DIAMOND databases; pinned sha256), `tool_assets.py` (`FUNSUITE_REFHITS_DIR`), `workflow/scripts/adapters/refhits.py` + `factory.py`, `src/funsuite_bgc_np/cli.py`, `tests/test_annotation_refhits.py`, `docs/third_party_licenses.md`, `CLAUDE.md`/`README.md` rows.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. One DIAMOND database per source (clean provenance); derived subsets are not separate databases.
1. `diamond blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50` (verify every flag and output field on the pinned version).
2. Rows `ref_hit` with reference database, name, function, EC, MIBiG accession and category, MITE reaction, `taxon_is_fungal`, `experimental`.
3. E1 candidate when experimental, identity ≥ 0.50 and both coverages ≥ 0.80 (config, tuned in T282); E3 at identity ≥ 0.30; else E4. E1 is final only after reconciliation (T279) and integrity (T277).
4. Benchmark mode builds `<db>_benchmark` without the leakage accessions and their ≥ 95 % neighbours.
5. If a legacy MIBiG BLAST overlaps at protein level, propose its retirement (ASK).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite refhits "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: locus proteins are searched against the four sources offline, rows carry the reference metadata, benchmark databases exclude the leakage set, and licences are recorded.

Commit: `feat(annotation): search characterized references with DIAMOND for the E1 path`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
