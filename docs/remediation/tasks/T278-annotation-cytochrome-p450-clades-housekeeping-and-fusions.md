# T278 · Annotation: cytochrome P450 clades, housekeeping and fusions

**Status:** done (t278-annotation-p450, <this commit>; the subfamily part waits on T343: InterProScan 6.0.3.0 assigns no PANTHER subfamily on any host, so every clade row is a PANTHER family and the subfamily path is tested on T326's real fixed-TreeGrafter matches, card T344 measures it once assigned. Verified: 4,930 unit tests pass (49 of the new file, 7 of 7 mutants caught), the MMseqs2 integration test with a scratch build of the new env, ruff 0, snakefmt, the Snakemake dry run, the web tests (997 pass, 0 fail) and build, a headless-Chrome render of the launcher and About page at 1280 and 390 px in both themes; live on NC_007199.1 (T274's tree, every other annotator cached): 6 P450s, 23 rows, every other table byte-identical to the base's, a re-run the same bytes, ids stable with one sequence added; both housekeeping routes on the gold controls with the real refhits and eggNOG-mapper. Not verified: `funsuite setup --tools mmseqs2` itself (the named env was not created, by the protocol), a web job end to end)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T268, T271 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T268 and T271.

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

"PF00067 hit" says little: P450s need an evolutionary grouping, a housekeeping flag (CYP51/ERG11, CYP61/ERG5) and a P450–reductase fusion flag. PANTHER subfamilies come from the extended InterProScan run (decision 32); P450Atlas is not available to the project; no CYP names and no reaction claims here (reactions only from characterized references, spec §6).

## Task card

**T278 · Group P450s by PANTHER and project clusters; flag housekeeping P450s and fusions** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/p450.py` (new), `workflow/envs/` (MMseqs2 in an existing or new env), `src/funsuite_bgc_np/resources/p450/housekeeping.yaml` (KEGG KO ids looked up by name, query recorded), `tests/test_annotation_p450.py`, `docs/bgc_annotate.md` (§ P450).

Do:
0. Candidates: PF00067 or IPR001128 from T268.
1. `cyp_clade` method `panther` (PANTHER family/subfamily from the run) and `project_group` (MMseqs2 at 40 % and 55 % identity, ≥ 80 % coverage; stable ids through a persisted representative table).
2. `cyp_housekeeping` from eggNOG KOs (T271) or an E1 reference (T270); `cyp_fusion` for PF00067 with PF00258, PF00667 or PF00175. Level E3. Structural recall (TM-align on predicted structures) is in the later card T287.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_p450.py -q
```

Done when: P450 candidates carry PANTHER and project groups, housekeeping and fusion flags, stable across a re-run with one sequence added.

Commit: `feat(annotation): add P450 clades, housekeeping and fusion flags`

## Outcome

Built on `t326-panther-treegrafter-subfamilies` (2026-10-21). The annotator `p450` (`src/funsuite_bgc_np/bgc_annotate/p450.py`,
spec `docs/bgc_annotate.md` §22) is default, reads `interproscan_ingest`'s run (`reads_runs`) and, through a new optional
runner hand-over (`Annotator.reads_rows`, `AnnotatorContext.rows`: the rows of named earlier annotators that finished in the
same step run, by sequence key), the rows of `reference_homology`, `eggnog_mapper`, `localization` and `catalytic_integrity`.

- **Candidates**: Pfam PF00067 or a signature InterPro integrates in IPR001128.
- **`cyp_clade`** (method `panther`): each PANTHER match as InterProScan wrote it, the subfamily (`model-ac` `PTHR<n>:SF<n>` of
  its own family) only when TreeGrafter assigned one, else the family with `subfamily_reason`; never inferred from a family.
  InterProScan 6.0.3.0 assigns none (T326; decision card T343), so every row is a family; the subfamily path is tested on the
  PANTHER matches of T326's real run with upstream's fixed `treegrafter.py`. Card **T344** (todo) measures it on a real run once
  T343 is carried out.
- **`cyp_project_group`** (new feature type, vocabulary 1.2.0, `sequence_similarity`, level hint E5): MMseqs2 18-8cc5c
  (`workflow/envs/mmseqs2.yaml`, helper env `funsuite-mmseqs2`, `FUNSUITE_MMSEQS2_ENV`, setup tool `mmseqs2`; MIT) groups a
  sample's P450s at 40 % and 55 % identity with 80 % coverage of both (`easy-cluster --cluster-reassign 1`, `easy-search
  --alignment-mode 3`), ids kept stable by the representative table `bgc_annotate/cache/p450/project_groups.json` (a recorded
  protein keeps its group, a new one joins the representative it matches or opens the next group). The card wrote project
  groups as a method of `cyp_clade`; they became a feature type of their own because the vocabulary binds `cyp_clade` to
  `sequence_model_match` and spec §5 makes "the P450 clade" an E2 path: a within-sample identity grouping is neither (the
  contract change is in the vocabulary, spec §4.1 and data dictionary §8.J; no field of `models.py` or `bgc.ts` names
  feature types).
- **`cyp_housekeeping`**: CYP51 and CYP61 from `resources/p450/housekeeping.yaml` (written by `build_housekeeping.py`: KEGG
  orthologs looked up by name, K05917 and K09831, every query and answer kept; the 21 + 6 reviewed fungal Swiss-Prot entries of
  each EC, pinned by version; restricticin's Rstn2, lanomycin's ORF1 and ResB curated as BGC self-resistance copies of CYP51,
  PubMed 33857369 and 39105744, checked against their FUNCTION comments); a class from eggNOG's KEGG ortholog or an experimental
  reference at P1's 0.70 identity with both coverages >= 0.80; status `housekeeping`, `bgc_self_resistance` (a self-resistance
  copy closer than every primary enzyme) or `undetermined` (equally close); a `secondary_metabolism` row from a MIBiG, MITE or
  FunBGCs reference at the same thresholds (the SM side of the split, its clusters named); a gene with both keeps both.
- **`cyp_fusion`**: PF00067 with PF00258, PF00667 or PF00175 (P450 BM3, PMID 3086309; P450foxy, PMID 8830036).
- `tables/p450.candidates.tsv` (one line per P450 with the integrity labels of T277's heme-thiolate rule and DeepTMHMM2's helices
  of T275), the summary, three tool runs, the cache, the wiring (registry, default list, `common.smk` lists and `READS_RUNS`,
  both configs, the CLI help, the web job's record `metadata.parameters.bgc_annotate.p450` and thresholds, the launcher and
  About texts), the setup step, the pre-flight and the docs.

**Measured** (spec §22.11; this host, 10 CPUs, a copy of T274's NC_007199.1 tree): 6 P450s (GliC, GliF, Pyr3, Pyr9,
AFUA_6G08460, AFUA_6G09760), 6 PANTHER family rows (PTHR24287, PTHR24303, PTHR24305, PTHR46206 x3), 6 singleton groups at both
levels, no housekeeping class (CYP51A/B and ERG5 lie on chromosomes 4, 7 and 1), 5 `secondary_metabolism` rows (MIBiG BGC0000129
for Pyr3/Pyr9, BGC0002162 for AFUA_6G09760, FunBGCs for GliC/GliF), no fusion; 23 rows; the known P450s at identity 0.992-1.0
to their characterized Swiss-Prot entries (gliC, gliF, pyr3, pyr9) and AFUA_6G09760 at 0.755 to *A. fischeri*'s sesterfisheric
acid synthase. The twelve default annotators 8.9 s (base, eleven: 8.4 s), MMseqs2 3.8 s and 0.95 GB; the next run 5.6 s (rows
made again from the grown table, no MMseqs2, the same bytes), the third 5.5 s from the cache; every other evidence and derived
table and `bgc_annotate/interproscan/` byte-identical to the base's. One sequence added (Pyr9 left out, then back): the five
earlier P450s keep their ids and their 19 rows byte for byte; Pyr9 opens group 0006. Gold controls through the real tools
(`funsuite refhits --fasta` full and benchmark, `funsuite eggnog --fasta`, 85 s): cyp51B and cyp51A K05917, erg5 K09831, GliC
K21294; cyp51B `CYP51 housekeeping` by both routes and in benchmark mode by *A. flavus* cyp51B (0.845); erg5 `CYP61` by KEGG
alone (its Swiss-Prot entry has no experimental evidence); cyp51A `housekeeping` by its own entry, but without it *A. flavus*
cyp51C and Rstn2 are both at 78.6 % (`undetermined`) and FunBGCs' Rstn2 gives it a `secondary_metabolism` row too.

**For the user.** (1) Confirm `cyp_project_group` as its own feature type (the alternative, project groups as `cyp_clade`
rows, would label them model matches and put them on the E2 path). (2) `funsuite setup --tools mmseqs2` creates the new env
before the next default run (the pre-flight stops a run without it). (3) The housekeeping file commits six KEGG ortholog ids
with their definitions: the same question T279 carries for its KO list (KEGG's terms), flagged in `NOTICE` and
`docs/third_party_licenses.md`. (4) A characterized Swiss-Prot P450 of a secondary-metabolite pathway is not on the SM side
unless MIBiG, MITE or FunBGCs holds it (no FUNCTION text is parsed); the candidate table points at it. New cards: **T344** (P450
subfamilies on a real run once T343 is done) and **T345** (found while measuring: `localization`'s cache key holds the
InterProScan JSON's sha256, so a one-gene scope change ran DeepLoc 2.1 again on all 177 proteins, 335 s).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
