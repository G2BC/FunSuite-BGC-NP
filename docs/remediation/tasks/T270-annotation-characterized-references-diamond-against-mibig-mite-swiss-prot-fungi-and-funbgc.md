# T270 · Annotation: characterized references — DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs

**Status:** done (t270-annotation-characterized-references, <this commit>; the four sources included, FunBGCs under its repositories' MIT licence with decision card T336 for the user to confirm; setup built and verified into a scratch asset root, the annotator and `funsuite refhits` run live on NC_007199.1 with real DIAMOND, benchmark databases checked against the leakage proteins; not run: `funsuite setup --tools refhits` into the main checkout, a live Snakemake job, a live web job, the Swiss-Prot archive URL of 2026_03, which UniProt has not published yet)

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

Built on `t277-annotation-catalytic-integrity` (9bd0bf0), 2026-10-20.

**Licences, checked from each source (the card's stop).** MIBiG 4.0: CC BY 4.0 (T264's pins). MITE 1.32: **CC0 1.0**
(Zenodo record 23469341's metadata, the `LICENSE` and README of `mite-standard/mite_data`). Swiss-Prot: CC BY 4.0.
**FunBGCs: MIT**, the `LICENSE` of `ydmatsd/funbgcex` (whose `funbgcex/data/proteins.csv` is the FunBGCs protein table
FunBGCeX itself searches, also shipped in the MIT PyPI package) and of the data repository `ydmatsd/funbgcex-data`; the
FunBGCs site and its Zenodo deposit (10.5281/zenodo.8126803, `other-open`) state no licence of their own. An explicit
licence from the curator covers the file used, so FunBGCs is included; decision card **T336** asks the user to confirm
(option B, removing it, is described there). Recorded in spec §9, `docs/third_party_licenses.md` and `NOTICE`.

**What was built.** `src/funsuite_bgc_np/refhits_db.py` (setup tool `refhits`, `FUNSUITE_REFHITS_DIR`, default
`third_party/refhits`): the four sources pinned by size and sha256 (MIBiG's three Zenodo files; MITE's release zip;
Swiss-Prot 2026_03's fungal division; FunBGCs' `proteins.csv` and `LICENSE` at commit `654b43f`), parsed into one DIAMOND
database each (`<db>.faa`, `<db>.refs.tsv` with every reference's metadata, `<db>.dmnd`) and a benchmark copy without the
gold set's leakage proteins (`resources/refhits/leakage.tsv`, a test keeps it equal to the fixture) and their >= 95 %
neighbours (`benchmark_excluded.tsv`), staged and moved in only when all is built, the downloads deleted, `manifest.json`;
the pre-flight checks DIAMOND, the manifest's pins, builder version, leakage sha256 and every file's size. Swiss-Prot's
division file moves at the next UniProt release, so a pin mismatch falls back to streaming the release's
`previous_releases` archive (first member only), accepted only if the database it gives has the pinned sha256 of the
division-built one. `src/funsuite_bgc_np/bgc_annotate/refhits.py`: the default annotator `reference_homology` (DIAMOND
`blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`, every flag
verified on 2.2.8; 500 proteins a chunk with every CPU; DIAMOND's tables kept in `raw/`), one `ref_hit` row per hit with
the reference's database, name, function, EC, MIBiG accession and category, MITE reactions, `taxon_is_fungal` and
`experimental`; level hints E1 candidate / E3 / E4 from `TOOL_DEFAULTS["bgc_annotate"]` (0.50 and 0.80; 0.30);
`ReferenceHomology.benchmark` for T282. Standalone `funsuite refhits` (sample or `--fasta`, `--benchmark`), adapter
`refhits` in `ToolAdapterFactory`, `timeouts.refhits`. Wired as the T267-T277 annotators: registration, default lists
(`common.smk`, both configs, Snakefile comment), CLI help, web job record and thresholds, launcher and About texts. No
contract change: `ref_hit` was in the vocabulary since T263.

**Decisions taken here.** (1) `experimental`: MIBiG, a gene function recorded with evidence (all four methods of the
pinned schema are experiments; 25 gold genes have functions with an empty evidence list: not experimental); MITE, an
evidence code other than "Inference from genomic data and chemical structure"; Swiss-Prot, `ECO:0000269` on FUNCTION, an
EC number or a catalytic activity; FunBGCs, never (no per-protein evidence), so FunBGCs hits are at most E3. (2) MIBiG
keeps the active entries only (the protein FASTA also holds 199 pending entries). (3) A benchmark neighbour is a
reference DIAMOND aligns to a leakage sequence at >= 95 % identity with the search's own options and every target. (4)
The leakage list is package data (setup reads no test fixture). (5) Card step 5: the consolidation's MIBiG search is
antiSMASH's KnownClusterBlast scoring of whole BGCs (BGC context, §7), not a protein-level annotation, so its retirement is
not proposed (spec §17.8).

**Measured** (spec §17.9): setup downloads 195 MB and builds 85,402 reference proteins in 102 s at 0.71 GB (260 MB
installed); all 167 leakage proteins found, the benchmark databases leave out 161 + 7 + 147 + 147 references, and the 166
leakage sequences have 0 hits at >= 95 % against them (467 against the full ones). The archive route, run on the current
release's full `uniprot_sprot.dat.gz`, gives the division's database exactly. On NC_007199.1 (T277's tree, 177 BGC
proteins): 4,185 rows on 118 genes, 104 with an experimental reference, 45 with an E1 candidate; gliotoxin (gliZ...gliT),
fumisoquin (fsqA-G), fumiquinazoline (fmqA-D to MIBiG BGC0000355) and pyripyropene (pyr1-9) find themselves at identity
1.0 or close. `funsuite refhits` 11.4 s at 0.51 GB; seven default annotators 15.5 s; cached re-run 4.7 s with the same
bytes; a fresh run at 2 CPUs the same bytes; the other six annotators' tables byte-identical to T277's.

**Not verified.** `funsuite setup --tools refhits` into the main checkout (the user runs it), a live Snakemake job and a
live web job of the step (unit tests of the wiring, `snakemake -n`), and the 2026_03 archive URL itself (not published
until UniProt's next release; the route was run on the same release's full file).

**New card.** T336 (decision: keep FunBGCs under its repositories' MIT licence, or take it out).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
