# T274 · Annotation: transporters with TCDB

**Status:** done (t274-annotation-transporters-tcdb, <this commit>; TCDB as served on 2026-10-21 (no numbered release) pinned by size and sha256 of four downloads, built by the setup tool `tcdb` into a scratch asset dir with the real DIAMOND 2.2.8 (24,279 proteins, 23 s), the `tcdb` annotator and `funsuite tcdb` run live and offline on NC_007199.1 (26 rows on 19 of 177 genes; identical at 1/2/10 CPUs, cached re-run identical, the other twelve evidence tables and two TF tables byte-identical to the base's) and on the whole Af293 proteome (1,543 of 9,823); 68 unit + 2 integration tests (both run for real), the full unit suite (4,869 passed), ruff, snakefmt, `snakemake -n`, web tests/build and a render of the two changed pages pass; `funsuite setup --check-only --tools tcdb` passes against the scratch build. Not verified: `funsuite setup --tools tcdb` itself (the named-env step was not run), a live Snakemake job and a live web job with `tcdb`; decision cards T341 (renewing the pins when TCDB changes) and T342 (TCDB families on proteins with no transmembrane helix))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T264 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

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

Cluster transporters are mostly efflux pumps (DHA1 `2.A.1.2`, DHA2 `2.A.1.3`, ABC-G/PDR `3.A.1.205`, ABC-B `3.A.1.201`, ABC-C `3.A.1.208`); TCDB substrate labels rarely name fungal metabolites, so substrate transfer stays weak evidence.

## Task card

**T274 · Assign TC family and subfamily from TCDB with conservative thresholds** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/tcdb.py`, `setup_tools.py` (TCDB FASTA and substrate table, download date = version, terms recorded), `tool_assets.py`, adapter + `factory.py`, `cli.py`, `tests/test_annotation_tcdb.py`, `docs/third_party_licenses.md`.

Do:
0. DIAMOND `--more-sensitive --evalue 1e-5 --max-target-seqs 10 --max-hsps 1` (env of T270).
1. Family (`2.A.1`): identity ≥ 0.25, query coverage ≥ 0.60; subfamily: ≥ 0.40 and both coverages ≥ 0.70; substrate: ≥ 0.60 and ≥ 0.80 (config, tuned in T282). Family/subfamily E3, substrate E4.
2. Benchmark mode excludes the leakage set.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite tcdb "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: TC levels follow the thresholds, benchmark mode excludes the leakage set, and terms of use are recorded.

Commit: `feat(annotation): assign transporter classes from TCDB`

## Outcome

Built on `t273-annotation-peptidases-merops` (`9e6afcb`), 2026-10-21.

**Licence (first).** tcdb.org states one licence, in the footer of every page (home, download, FAQ, About, help, read
2026-10-21): "The text of this website is available for modification and reuse under the terms of the Creative Commons
Attribution-Sharealike 3.0 Unported License and the GNU Free Documentation License". The downloads carry no header of
their own; the TCDB 2021 update (Nucleic Acids Res. 49:D461, CC BY 4.0) calls TCDB "a freely accessible reference
resource" and gives tcdb.org as its data availability. Nothing forbids downloading and using the files, so nothing
stopped (decision 39): setup downloads them, the fixture keeps 91 records and 149 table and page lines with the
attribution, and the data are flagged for decision 13's review (`NOTICE`, `docs/third_party_licenses.md` §3.1 and §3.4,
spec §9 and §21.7). Whether the footer covers the data as well as the text is TCDB's to say.

**The snapshot.** TCDB has no numbered release. Four downloads are pinned by size and sha256 with their date,
2026-10-21, the version every run records (`pinned`): the FASTA `/public/tcdb` (static, `Last-Modified` 2025-08-04,
24,281 records), the family table `families.py`, the substrate table `getSubstrates.py` and the TC-System page
`browse.php`, the one source of the class and subclass names. The three tables are generated at each request, and the
substrate script writes its lines in another order each time (measured): the two tables are pinned on their sorted lines
and the page on the class and subclass names read from it, so only a change of what FunSuite reads breaks a pin, and setup
then fails saying so. The Internet Archive's captures show the family table changing every few weeks to months: decision
card T341 asks how the pins are to be renewed (as built: a card each time; a deposited snapshot; or the day's download).
The files hold a few quirks, each kept as written and recorded (spaces after 19 accessions, two repeated records, a TC
number of six components, six families without a name, a substrate id that is no TC number, `1.T wertwret`).

**What was built.** `src/funsuite_bgc_np/tcdb_db.py`: the pins and their digest forms, the parsers (FASTA headers, TC
number into class, subclass, family and subfamily as the TC-System page reads it, family and substrate tables, the
page's class and subclass names), the build (setup tool `tcdb`, `FUNSUITE_TCDB_DIR`, default `third_party/tcdb`:
`tcdb.faa` named `<TC number>|<accession>`, `tcdb.refs.tsv`, `tcdb.dmnd` with the DIAMOND of `funsuite-mibig-blast`, the
benchmark copy without the gold set's leakage proteins and their >= 95 % neighbours, `manifest.json` last), the
pre-flight and the search. `src/funsuite_bgc_np/bgc_annotate/tcdb.py`: the default annotator `tcdb` (500 proteins a
chunk, every CPU): the card's `diamond blastp --more-sensitive --evalue 1e-5 --max-target-seqs 10 --max-hsps 1`
(`TOOL_DEFAULTS["tcdb"]`, fixed section); from each protein's best hit, `transporter_tc` rows for the TC family
(identity >= 0.25, query coverage >= 0.60) and subfamily (identity >= 0.40, both coverages >= 0.70), E3, and one
`transporter_substrate` row per ChEBI substrate of the hit's system (identity >= 0.60, both coverages >= 0.80), E4
(`TOOL_DEFAULTS["bgc_annotate"]` `tcdb_*`, calibrated by T282); every row names class, subclass and family with TCDB's own
names; `upstream:diamond@<version>`; the summary; benchmark mode (`Tcdb.benchmark`, `funsuite tcdb --benchmark`, the
adapter's `config["benchmark"]`); the standalone `funsuite tcdb` (sample or `--fasta`, `--cpus`, `timeouts.tcdb`,
`--log-dir`). Annotator and feature types were already in the vocabulary: no contract change. Wiring:
`SetupStep("tcdb", helpers=("mibig_blast",))`, `KNOWN_TOOLS`, health and bootstrap; adapter `TcdbAdapter` in
`ToolAdapterFactory`; the default lists (both configs, `common.smk`, the Snakefile comment, the CLI help, the runner and
pipeline tests); the web job record `metadata.parameters.bgc_annotate.tcdb` and the `tcdb_*` thresholds; the launcher and
About texts.

**Measured** (spec §21.8). Setup: 14.9 MB downloaded and built in 23 s at 141 MB (17 s are the substrate script's), 24,279
proteins of 19,217 systems and 1,548 families, 58 MB installed. NC_007199.1 (177 BGC proteins, T273's tree, network and
database writes denied): 1.7 s, DIAMOND 1.0 s and 130 MB; 251 hits on 41 genes, 26 rows on 19 genes: MFS `2.A.1` on six
genes, GliA (the gliotoxin efflux pump) reaching subfamily `2.A.1.3` (DHA2) at 47.2 %, ABC-B `3.A.1.201` on an Mdr1
homologue at 43.9 %, a P-type ATPase, an aquaporin with water (the one substrate row), an APC permease, a ZIP, an RTA1-like
LTE, a fungal-rhodopsin 7DCP, and six rows on proteins with no transmembrane helix (two SDR reductases in `1.A.115`, a GRASP,
an FKBP, an acyl-CoA ligase, a P450 matching a TCDB fusion entry: decision card T342). The eleven defaults (the others
cached): 5.5 s, the other 12 evidence tables and 2 TF tables byte-identical to the base's run on a copy of the same tree.
Identical at 10, 2 and 1 CPUs; cached re-run 0.5 s, same bytes; DIAMOND run alone and `funsuite tcdb` give the same table.
Whole Af293 proteome: 1,543 of 9,823 proteins with a family in 3.1 s (DIAMOND 2.4 s, 198 MB), 563 with a subfamily, 127
with substrates; MFS 281 (DHA1 `2.A.1.2` 19, DHA2 `2.A.1.3` 10), ABC 55 (`3.A.1.205` 12, `3.A.1.201` 5, `3.A.1.208` 3, among
them FUM19's ABC-C as the best hit of AFUA_5G00340); identical at 2 CPUs.

**Benchmark mode.** None of the gold set's 167 leakage proteins is a TCDB protein (sequence key or accession), and the 166
leakage sequences searched against TCDB with the same options find no protein at >= 95 % (closest 69.1 %): the benchmark
copy holds every protein, and the manifest names the 167 as not found. A unit test with a leakage protein and a neighbour
in the fixture shows both left out with their reasons.

**Declared overlaps** (spec §7, measured on the 177 BGC genes): eggNOG-mapper's `KEGG_TC` is `-` for all 172 genes it
annotated (T271 turns the column into no row: a TC number is TCDB's alone); the 13 family rows on proteins with DeepTMHMM2
helices (6 to 14) sit on the transporter's own Pfam family (MFS_1 / Sugar_tr on the six MFS, ABC_tran + ABC_membrane on the
ABC-B, ...), and the 6 others are on proteins with no helix and no transporter domain (T342); two proteins with a
transporter domain get no row because their best hit misses the family's query coverage (a CDF at 38.7 % over 55.3 %, an
ABC-F at 27.8 % over 47.8 %).

**New cards.** T341 (decision: renewing the pins when TCDB changes) and T342 (decision: TCDB families on proteins with no
transmembrane helix: widen P7 to the family level, recommended, or cap classes 4, 8 and 9 in the annotator, or require
target coverage).

**Not verified.** `funsuite setup --tools tcdb` as a whole (it would create or check the named `funsuite-mibig-blast`
env; the build ran through `bootstrap_tcdb` into a scratch `FUNSUITE_TCDB_DIR`, with the real downloads, and `funsuite setup
--check-only --tools tcdb` passed against it); a live Snakemake job and a live web job of BGC Annotate with `tcdb` (unit
tests of the wiring, `snakemake -n`, a render of the two changed pages).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
