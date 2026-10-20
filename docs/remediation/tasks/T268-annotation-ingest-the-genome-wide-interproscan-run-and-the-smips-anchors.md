# T268 · Annotation: ingest the genome-wide InterProScan run and the SMIPS anchors

**Status:** done (t268-annotation-ingest-interproscan-and-smips, <this commit>; verified: 48 new unit tests on a trimmed real InterProScan 6.0.3.0 run, the unit suite, ruff, snakefmt, `snakemake -n`, the web tests and build, and a real `funsuite bgc-annotate` with `antismash_harvest` + `interproscan_ingest` on T267's NC_007199.1 tree with T256's measured genome-wide run (in the product's record layout) and a real SMIPS run on it: 58,722 rows on 167 of 177 genes, byte-identical re-ingest from the cache, and byte-identical tables from T256's two real 37-protein runs with and without the deep-learning members; not verified: a whole-genome run's ~4 GB JSON (not run here, extrapolated), a web job end to end, Phobius and InterPro-N rows (synthetic tests only); new cards T325 (decision) and T326)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T256 · spec: `docs/bgc_annotate.md` (written by T262) §3, §4, §7

**Order.** After T265 and T256.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

T256 writes one genome-wide InterProScan 6 run per sample with the extended application set (JSON and TSV, GO terms and pathways) and SMIPS anchor tables from it. Step 2 never runs InterProScan (decision 32); it ingests that run for every locus-member protein.

## Task card

**T268 · Ingest InterProScan matches, InterPro integration, architecture, GO and pathways, and SMIPS anchors** — M · spec `docs/bgc_annotate.md` (written by T262) §3, §4, §7 —

Files: `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` (new), `src/funsuite_bgc_np/annotation_vocab.yaml`, `config/config.yaml`, `tests/test_annotation_interproscan.py`, a real output fixture of ≤ 5 proteins, `docs/bgc_annotate.md` (§ domains).

Do:
0. Rows: one `domain` per signature match (`feature_id` = member accession; qualifiers member database, InterPro accession and description); one `domain_architecture` per protein (ordered non-overlapping Pfam/NCBIfam matches); `go_term`; `pathway`; SMIPS anchor type per gene. Licensed sequence-feature members, if installed, are left to T275.
1. A locus member without results is a Step 1 defect: stop and name it; never run InterProScan here.
2. Duplicated sequences at two locus tags: one set of rows per sequence key, reported at both locus tags (test).
3. Levels: E3; matches only from ML-based members E4.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_interproscan.py -q
```

Done when: every locus-member protein carries its InterProScan rows from the one Step 1 run, a missing result stops the step, and re-ingest adds nothing.

Commit: `feat(annotation): ingest the genome-wide InterProScan run and SMIPS anchors as Step 2 evidence`

## Outcome

**What was done** (branch `t268-annotation-ingest-interproscan-and-smips`, off T267 `c696fb7`).

- **The annotator** `interproscan_ingest` (`src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py`, default, runs no tool,
  `reads_bgc_mining_tools = ("interproscan",)`): it checks the run's record (`interproscan_run_problems`, the JSON's size
  against `results.json_bytes`, the JSON's release keys against the record), streams `interproscan.json` once
  (`interproscan.RunJsonStream`, new: the standard library's decoder over a read buffer, one result at a time, sha256 and
  byte count on the way), finds each protein of the scope by its sequence key, and writes `domain` (one per location of
  every member match), `domain_architecture` (one per protein, ordered non-overlapping Pfam then NCBIfam,
  `funsuite-heuristic:domain-architecture`, overlap read on discontinuous fragments), `go_term` (InterPro2GO; PANTHER's
  own terms when TreeGrafter gave a subfamily) and `pathway` rows, plus SMIPS's anchor type (`miner_core_call`,
  `SMIPS:<type>`, through `consolidation.parsers.smips`). Spec §12 lists every qualifier.
- **Card steps.** Step 0: the rows as listed; the "licensed sequence-feature members" are left to T275, read as every
  localization/topology member (SignalP 6, DeepTMHMM2, TMbed, Phobius, DeepTMHMM): spec §4.1 and §8 give their facts to
  the `localization` annotator (`signal_peptide`, `tm_topology`, `ml_prediction`), the vocabulary allows one evidence class
  per (feature type, annotator) so a `domain` row of theirs would be labelled `sequence_model_match`, and §5 rule 1 keeps
  localization from raising a gene's level, which a `domain` row would do; DeepTMHMM2 stopped being licensed with decision
  40, after the card was written. They are counted per member in the summary, with the record's members and reasons, so a
  run with and without the deep-learning members (T316 open) give the same rows and no localization row is invented.
  Step 1: a protein of the scope the run lacks fails the annotator, naming its genes (and the isoform case), and
  `funsuite bgc-annotate` exits 1. Step 2: rows depend only on the sequence; the runner reports them at every locus tag
  (test with a duplicated gene and with two run identifiers of one sequence). Step 3: E3 for every domain/family model,
  E4 for an ML-based domain member (only InterPro-N, which FunSuite does not run: the deep-learning members are all
  localization ones); **COILS, MobiDB-lite and AntiFam are E5**, not the card's E3, because spec §5 makes E3 "a domain or
  family assignment" and E5 the rows that never inform a role (a coiled coil, a disordered region, a "likely spurious ORF"
  flag): open to the user's review. `go_term`, `pathway`, `domain_architecture` and SMIPS's call are E3.
- **TSV or JSON.** The JSON, streamed: it has the bit score and E-value separately, model bounds (`t_coverage`), fragments,
  sites, entry types and pathway names the TSV lacks; `json.load` of the 384 MB JSON of NC_007199.1 takes 1.6 GB of
  resident memory (a genome-wide JSON is about 4 GB, T256), the stream 164 MB.
- **Wiring.** `bgc_annotate/__init__.py` registers it; `common.smk` (`BGC_ANNOTATE_ANNOTATORS`, `..._DEFAULT_ANNOTATORS`,
  `..._READS_BGC_MINING`: the parse-time refusal without `interproscan` and the rule's input `results/{sample}/interproscan`),
  `config/config.yaml` and the integration config list it; a web job runs it when InterProScan is among its BGC Mining
  tools (`annotators_for_bgc_mining`, no code change); CLI help. No `setup_tools` step, no env and no pre-flight tool: it
  reads BGC Mining's files only (as `antismash_harvest`). The vocabulary needed no change (its five feature types already
  name `interproscan_ingest`): no contract change.
- **Fixture** `tests/fixtures/annotation/interproscan_ingest/` (README, `trim_interproscan_run.py`, reproducible bytes): T256's
  37-protein product run of every member + SignalP 6 and its SMIPS run, trimmed to five proteins; the PROSITE and SMART
  matches are left out (licences, as T121 / decision 20) and so are SignalP 6's predictions (decision 40); records
  recomputed for the trimmed files, absolute paths replaced. `docs/third_party_licenses.md` records it (CATH and GO
  attribution added).
- **Docs.** Spec §12 (new), §7 (the three overlaps measured), §9; data dictionary §0d, §1.C, §8; README; `config/README.md`;
  `docs/bgc_mining.md` 2.1.2; `docs/pipeline_five_steps.md`; `CLAUDE.md`; `tests/fixtures/README.md`.

**Measured** (T268 scratch; nothing of the main checkout written):

- *The run.* T256's measured run of NC_007199.1 (`$SCRATCH/T256/full`, 1,248 proteins, all 21 members, 384 MB JSON) was made
  by its measurement script, not by `run_interproscan`: `--outprefix proteins`, `proteins.faa`, `-with-trace`, no record. A
  scratch script wrote the product layout from it (`results/NC_007199.1/interproscan/`: InterProScan's files as APFS clones,
  byte-identical; `proteins.fasta` written by `write_smips_proteins` and equal to the measurement's `proteins.faa`; the record
  built with the product's own functions, with the measurement's command, exit status and seconds), which
  `interproscan_run_problems` and `is_interproscan_run_complete` accept. Real `funsuite smips --interproscan-run` on it: 10
  anchors (DMATS 2, NRPS 4, NRPS-like* 2, PKS 1, trans-AT 1), 7 s.
- *The ingest* (T267's tree: 9 BGCs, 177 genes; `funsuite bgc-annotate --annotators=antismash_harvest,interproscan_ingest
  --cpus 2`): 177 of 177 proteins in the run; 58,722 rows on 167 genes: `domain` 1,979 (CATH-Gene3D 248, MobiDB-lite 303,
  Pfam 241, PIRSR 233, SUPERFAMILY 195, PANTHER 149, PRINTS 118, CATH-FunFam 106, CDD 93, SMART 80, PROSITE profiles 73,
  PROSITE patterns 53, COILS 46, NCBIFAM 26, PIRSF 8, SFLD 6, HAMAP 1), `domain_architecture` 139, `go_term` 285, `pathway`
  56,309 (96 %: Reactome events of 16 species, card T325), `miner_core_call` 10 (every SMIPS anchor lies in a consolidated
  BGC); 560 DeepTMHMM2, 243 TMbed and 21 SignalP 6 locations left to T275; 3 genes matched only those, 7 nothing. 5.4 s
  for both annotators, 630-670 MB resident (the rows; the stream alone 164 MB); TSV 27 MB. The second run read both
  caches (0 chunks run) and wrote the same bytes; a fresh run after deleting `bgc_annotate/` wrote the same table again.
- *With and without the deep-learning members.* T256's two real product runs of the 37-protein glio slice (every member;
  the Snakemake rule's `--skip-deep-learning`), each in a scratch tree with one BGC of the 37 genes: byte-identical
  evidence tables (11,840 rows on 34 genes, 2 SMIPS anchors); the summaries say `skip_deep_learning` false/true and list
  DeepTMHMM2 (60 locations), TMbed (27) and SignalP 6 (5) as run or "deep-learning member left out".
- *Spec §7.* TIGRFAM: the 14 (gene, accession) pairs of antiSMASH's `--tigrfam` are all NCBIFAM matches of the same gene
  with overlapping coordinates (the same `TIGRnnnnn` ids); NCBIFAM 20.0 adds 3 TIGR and 4 NF hits. Pfam: 182 pairs shared
  (all overlapping), 6 only in antiSMASH's Pfam 35.0, 33 only in InterProScan's Pfam 38.2. GO: 187 shared, 5 only Pfam2GO,
  98 only InterPro2GO.

**Findings, not done here.** (1) The run assigned **no PANTHER subfamily**: TreeGrafter's three tasks exited 0 with an
empty `epang.tsv` (EPA-ng: alignment widths 431 vs 85,769), in both T256 runs examined, so T278's P450 grouping by
subfamily has nothing to read on this host: card **T326**. (2) InterPro's pathway cross-references put Reactome events of
16 species on fungal genes and dominate the rows: decision card **T325** (recommendation: MetaCyc + fungal Reactome
events). (3) For T275: TMbed is a member of the run (T275's card calls it a later card) and predicts the same facts;
spec §4.1's `signal_peptide`/`tm_topology` sources do not name it. (4) The runner's cache chunk is written with
`indent=1` (46 MB here against 27 MB of TSV).

**Not verified.** A whole genome's ~4 GB JSON (not run here: the stream's memory does not grow with the file, the rows grow
with the scope); a web job end to end (the runner's choice of annotators is unit-tested); Phobius, InterPro-N and a
PANTHER subfamily with its GO terms (synthetic matches in the tests only: no real run has them).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
