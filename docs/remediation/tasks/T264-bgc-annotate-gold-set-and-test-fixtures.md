# T264 · BGC Annotate: gold set and test fixtures

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort M · depends on: T263 · spec: `docs/bgc_annotate.md` (written by T262) §1, §5

**Order.** After T263; annotator cards use its `tiny` protein set; T282 uses the gold set.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Annotator parsers need real outputs on a small protein set, and the benchmark needs fungal genes with known function from official sources (the pack's F04: no invented accessions or labels). The repository indexes real upstream fixtures in `tests/fixtures/README.md` and keeps the `unit` tier free of assets and network (`pyproject.toml` markers).

## Task card

**T264 · Build the gold set and the tiny protein set from MIBiG and UniProt, with provenance** — M · spec `docs/bgc_annotate.md` (written by T262) §1, §5 —

Files: `tests/fixtures/annotation/` (new: `tiny.faa` ≤ 30 proteins, `gold/gold_expected.tsv`, `gold/leakage.tsv`, `README.md`, `make_gold_set.py`), `tests/fixtures/README.md`, `tests/test_annotation_fixtures.py`, `docs/bgc_annotate.md` (§ benchmark data).

Do:
0. Fetch the latest MIBiG release (record version and licence) and select fungal entries by compound, resolving accessions from the data, never from memory: gliotoxin, viriditoxin, lovastatin, compactin (ML-236B), paxilline, ustiloxin B, a trichothecene, aflatoxin or sterigmatocystin, fumigermin, xanthocillin, mycophenolic acid, aspterric acid, fellutamide B. Several matches → the entry with the most gene annotations, recorded.
1. `gold_expected.tsv`: MIBiG accession, compound, gene, protein accession, sequence key, expected role (MIBiG function → role per spec §4), `curation_status=auto`. Negative controls from UniProt REST (reviewed fungal CYP51, CYP61, β-tubulin, actin, primary HMG-CoA reductase, primary IMPDH, FAS subunits), query recorded.
2. `tiny.faa` covers the classes the annotators need (P450, Zn2Cys6 and C2H2 TFs, MFS, ABC-G, GST, S8 and S9 peptidases, DUF3328, Pyr4-family cyclase, NR-PKS, HR-PKS, NRPS, α/β-hydrolase, SDR, O-methyltransferase, FAD monooxygenase, multicopper oxidase, PLP enzyme, CYP51, actin). Respect each source's licence for what is committed (sequences and accessions only; ≤ 200 KB).
3. `leakage.tsv`: every gold accession; reference databases built in benchmark mode exclude them and their ≥ 95 % identity neighbours (T270, T274).
4. Ask the user to review `gold_expected.tsv`; it stays `auto` until then and T282 publishes no metric on `auto` labels.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_fixtures.py -q
```

Done when: the fixtures and gold set exist with full provenance, every `tiny.faa` key is in the gold table, and the review request is in the report.

Commit: `test(annotation): add the gold set and the tiny protein fixtures from MIBiG and UniProt`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
