# T273 · Annotation: peptidases with MEROPS

**Status:** done (t273-annotation-peptidases-merops, <this commit>; MEROPS 12.5's `meropsscan.lib` + `family.sql` pinned (size, sha256), built by the setup tool `merops` into a scratch asset dir with the real DIAMOND 2.2.8, the `merops` annotator and `funsuite merops` run live and offline on NC_007199.1 (5 rows on 5 of 177 genes, deterministic at 1/2/10 CPUs, cached re-run identical, the other evidence tables byte-identical to T272's) and on the whole Af293 proteome; 50 unit + 2 integration tests (both run for real), the full unit suite, ruff, snakefmt, `snakemake -n`, web tests/build and a render of the two changed pages pass. Not verified: `funsuite setup --tools merops` itself (the named-env step was not run), a live Snakemake job and a live web job with `merops`; decision card T340 (weak partial hits))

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

Peptidases matter for RiPP maturation (KEX2-type S8, prolyl oligopeptidases S9), ETP dipeptidases and proteasome-subunit resistance. Decision 34 removes the MEROPS notes read from input files. MEROPS 12.5 (September 2023) is the newest release known; curation has slowed.

## Task card

**T273 · Search MEROPS with DIAMOND for peptidase families** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/merops.py`, `setup_tools.py` (`merops_scan.lib` from the official download area, sha256), `tool_assets.py`, adapter + `factory.py`, `cli.py`, `tests/test_annotation_merops.py` (header parser on real lines), `docs/third_party_licenses.md`.

Do:
0. Reuse the DIAMOND env of T270. `diamond blastp --sensitive --evalue 1e-5 --max-target-seqs 5 --max-hsps 1`.
1. Best hit → `peptidase_family` (MEROPS family, clan, inhibitor flag, second best). Level E3; active sites are T277's.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite merops "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: MEROPS families are assigned offline from the setup-installed library and the header parser is tested on real lines.

Commit: `feat(annotation): assign peptidase families from MEROPS`

## Outcome

Built on `t272-annotation-cazymes-run-dbcan` (`b4b79bd`), 2026-10-21.

**The release.** The MEROPS site names Release 12.5 (8 September 2023, "a data update"; its note says the sequence, code
and family tables were not updated); nothing newer exists. `current_release/` holds two scan libraries: `merops_scan.lib`
(2019-05-17, 5,009 units), the file the card names and the download page still links, and `meropsscan.lib` (2023-01-19,
5,098 units: 101 new, 12 dropped, 192 headers changed). 5,096 of `meropsscan.lib`'s units are in the current
`pepunit.lib` (2023-02-22, 1,227,939 units) with the same sequence, the 101 new ones among them; so the newer library is
pinned (decision 37), with MEROPS's family table `database_files/family.sql` (2022-01-12) for each family's clan. Both are
pinned by size and sha256; `current_release` moves, so a new MEROPS release makes setup fail saying so (an upgrade is a
card). The library is Windows-1252 (one en dash) with CRLF line ends; one header holds `690--727`, one name brackets of
its own, one family code is an unsequenced peptidase's (`S9G`, not in the family table).

**What was built.** `src/funsuite_bgc_np/merops_db.py`: the header parser (`parse_header`, on the layout
`>MERNUM - name (organism) [MEROPS id]#subfamily#{peptidase|inhibitor unit: ranges}~source acc~`), the family-table parser
(the SQL statements name their columns), the catalytic type from the family's letter (MEROPS glossary), the build (setup
tool `merops`, `FUNSUITE_MEROPS_DIR`, default `third_party/merops`: `merops.faa`, `merops.refs.tsv`, `merops.dmnd` with
the DIAMOND of `funsuite-mibig-blast`, `manifest.json` last, nothing landing until all is built), the pre-flight and the
search. `src/funsuite_bgc_np/bgc_annotate/merops.py`: the default annotator `merops` (500 proteins a chunk, every CPU):
the card's `diamond blastp --sensitive --evalue 1e-5 --max-target-seqs 5 --max-hsps 1` (`TOOL_DEFAULTS["merops"]`, a
`FIXED_SECTIONS` constant), one `peptidase_family` row per protein from its best hit (bit score, E-value, MERNUM),
`feature_id` the family, the clan, subclan, catalytic type, inhibitor flag, unit hit, second-best target and every family
among the targets in its qualifiers, `upstream:diamond@<version>`, E3; the summary; the standalone `funsuite merops`
(sample or `--fasta`, `--cpus`, `timeouts.merops`, `--log-dir`). Both feature type and annotator were already in the
vocabulary: no contract change. Wiring: `SetupStep("merops", helpers=("mibig_blast",))`, `KNOWN_TOOLS`, health and
bootstrap; adapter `MeropsAdapter` in `ToolAdapterFactory`; the default lists (both configs, `common.smk`, the Snakefile
comment, the CLI help, the runner and pipeline tests); the web job record `metadata.parameters.bgc_annotate.merops`; the
launcher and About texts.

**Measured** (spec §20.8). Setup: 2.1 MB downloaded and built in 1.6 s, 5,098 units of 365 families (683 inhibitor
units), 5.0 MB. NC_007199.1 (177 BGC proteins, T272's tree, network and database writes denied): 1.0 s, DIAMOND 79 MB; 24
hits on 5 genes, 5 rows: M19 on the gliotoxin dipeptidase GliJ (97.4 % to MEROPS's own GliJ), S10, M03, M20, and a weak S09
match on the alpha/beta-hydrolase AFUA_6G09520 (7.3 % of the protein, 22.9 % of the unit). Catalytic types: metallo 3,
serine 2; no inhibitor unit, no S8 among the BGC genes. Ten default annotators (the others cached): 6.7 s, the other 11
evidence tables and 2 TF tables byte-identical to T272's. Identical at 10, 2 and 1 CPUs; cached re-run 0.5 s, same bytes.
Whole Af293 proteome: 302 of 9,823 proteins in 1.1 s, 70 families of 34 clans (serine 119, metallo 84, cysteine 60,
threonine 19, aspartic 9, glutamic 3, mixed 1, 7 inhibitor units; S08 5 with the kexin AFUA_4G12970, S09 47, S10 11).

**Declared overlaps** (spec §7, measured on the 177 BGC genes): the four full-length MEROPS families each have the Pfam
peptidase family of the same MEROPS family on the gene (and three an eggNOG EC 3.4 number); the weak S09 has no peptidase
domain anywhere; InterProScan's only other peptidase-named Pfam match (PF01828 at E 0.046 on an ankyrin-repeat protein)
has no MEROPS hit even at E 10. T277's S8/S9 rules (PF00082, PF00326) meet no BGC protein here; MEROPS family + T277
`competent` is E2, reconciliation's (T279).

**Licence.** "The MEROPS database is is [sic] provided under the terms of the GNU Library General Public License" (the
site's *Availability* page, its "Terms of use"; no version; the title is LGPL 2.0's, the link serves LGPL 3.0); EMBL-EBI's
terms add no restriction. It permits download, use and redistribution under its terms, so nothing stopped: setup downloads
the files, the fixture keeps 37 units and 13 family statements with the notice and the LGPL 2.0 text (`COPYING.LIB`), and
the data are flagged for decision 13's review (`NOTICE`, `docs/third_party_licenses.md` §3.1 and §3.4, spec §9 and §20.7).
No decision card was needed for the licence.

**New card.** T340 (decision): one of the five rows on NC_007199.1, and 33 of 302 genome-wide, cover less than half of
their MEROPS unit; keep them as built (A), hint them E4 below a unit-coverage floor (B, recommended) or drop them (C).

**Not verified.** `funsuite setup --tools merops` as a whole (it would create or check the named `funsuite-mibig-blast`
env; the build itself ran through `bootstrap_merops` into a scratch `FUNSUITE_MEROPS_DIR`, and `funsuite setup
--check-only --tools merops` passed against it); a live Snakemake job and a live web job of BGC Annotate with `merops`
(unit tests of the wiring, `snakemake -n`, a render of the two changed pages). No benchmark copy (spec §5 rule 5): none of
the 167 leakage proteins is a MEROPS unit by accession or sequence; the ≥ 95 % neighbour search was not run (T282's).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
