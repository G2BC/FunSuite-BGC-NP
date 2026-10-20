# T276 · Annotation: transcription factors from the PI's domain list

**Status:** done (t276-annotation-transcription-factors, this commit; the PI's list validated against InterPro 110.0 / Pfam 38.2 with every issue in `docs/tf_list_validation.md` and the roles confirmed (decision 39); `transcription_factors` built and wired, 41 unit tests and 17 of 17 mutants caught, a real `funsuite bgc-annotate` with the five annotators on Af293 chromosome 6 (GliZ found, fresh and cached runs byte-identical, the four other annotators' tables unchanged), the known-regulator database built by the setup code into a scratch root (not into `third_party/`); not verified: a live Snakemake job and a live web job, the PI's review (card T331))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort L · depends on: T268 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T268.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.
- **Answer of 2026-10-19 (decision 39).** Step 1 below is answered in advance: the roles are confirmed as proposed (`curation_status: confirmed`); write every validation issue to `docs/tf_list_validation.md`. The list is in the superseded pack at `/Users/alexandre/Downloads/funsuite_annotation_cards/resources/tf/` (check its licence before committing it).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The PI's list (80 InterPro entries from Shelest 2017, 109 Pfam families from MycoCosm) is in the pack's `resources/tf/` as `tf_domains.tsv` with proposed roles `dbd` (86), `coregulator` (55), `conditional` (48; e.g. GNAT acetyltransferases, usually tailoring enzymes inside BGCs) and the source workbook `TFs_user_list_20260928.xlsx`. With one genome-wide InterProScan run (decision 32), TF family counts per genome come with no extra computation. G2BC's `funregulation` is a sister project.

## Task card

**T276 · Classify regulators with the PI's list, Zn2Cys6 subtypes and known regulators; count families per genome** — L · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/tf.py` (new), `src/funsuite_bgc_np/resources/tf/` (`tf_domains.tsv`, `README.md`, `known_regulators.tsv`, `te_domains.tsv`; the workbook is kept beside them and never read at run time), `setup_tools.py` (DIAMOND database of known regulators from UniProt REST by gene name + organism, accessions recorded), `config/config.yaml`, `tests/test_annotation_tf.py`, `docs/bgc_annotate.md` (§ TFs), `docs/tf_list_validation.md` (new).

Do:
0. Validate the list against InterPro 110.0 of the installed run: existence, obsolete or merged accessions mapped to successors, current names, entry type, Pfam clan; homologous-superfamily entries default to `conditional`. Write `docs/tf_list_validation.md`; never drop an entry silently.
1. ASK the user to confirm the roles (counts per role, every `conditional` entry, validation issues); write `tf_role` with `curation_status: confirmed`.
2. Rows: `tf_dbd_family`, `tf_candidate` (`tf` needs a `dbd` entry; a transposon-confusable DBD does not count with a `te_domains` family present; `tf_coregulator`; `conditional_only`), `tf_subtype` for Zn2Cys6 (cysteine spacing, fungal-specific domain PF04082/PF11951, DBD position), `tf_known_ortholog` (identity ≥ 0.40, coverages ≥ 0.60; E3, per spec §6).
3. Counts per list entry per genome, locus members and genome-wide, in the workbook's layout (rows = entries, columns = genomes).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_tf.py -q
```

Done when: the list is validated and its roles confirmed by the user, TF rows follow the spec, and the counts table matches the workbook's layout.

Commit: `feat(annotation): classify transcription factors with the PI's domain list and count families per genome`

## Outcome

**Built** (`src/funsuite_bgc_np/bgc_annotate/tf.py`, `src/funsuite_bgc_np/tf_known_regulators.py`, spec
`docs/bgc_annotate.md` §15): the default annotator `transcription_factors`, which reads `interproscan` like T268/T275
(`reads_bgc_mining_tools`, parse-time check, rule input, web `--annotators` only with InterProScan) and finds every
protein of the scope by its sequence key (it never assumes the run covers proteins outside the BGCs, the user's T316
decision of 2026-10-20). Rows: `tf_dbd_family` (one per family of the list, a Pfam family integrated in a listed
InterPro entry being one row naming both; E3 `dbd`, E4 otherwise), `tf_candidate` (`tf` / `tf_coregulator` /
`conditional_only`, a `te_confusable` DBD discounted beside a transposable-element family), `tf_subtype` (Zn(2)Cys(6):
cysteine spacing, fungal-specific domain, N/C-terminal, coiled coils), all `funsuite-heuristic:`; `tf_known_ortholog`
from DIAMOND (`upstream:diamond@2.2.8`, identity >= 0.40, coverages >= 0.60, E3, never E2). Counts per list entry,
BGC genes and every protein of the InterProScan run, in the workbook's layout, as derived tables
`bgc_annotate/tables/transcription_factors.family_counts.{bgc_genes,interproscan_run}.tsv` (a small runner extension:
`AnnotatorDescription.tables`, written on every run, swept when the annotator does not run).

**Resources** (`src/funsuite_bgc_np/resources/tf/`, README there; written by `build_tf_resources.py`, reproducible):

- `tf_domains.tsv`: the PI's 189 accessions (checked equal to the workbook, kept beside it), roles confirmed as proposed
  (86 `dbd`, 55 `coregulator`, 48 `conditional`), validation columns. Issues (all in `docs/tf_list_validation.md`): 6
  InterPro entries no longer in InterPro, each resolved from InterPro's own history (the API's 410 answers, and the
  release files of InterPro 34.0/35.0/56.0/57.0 for the two the API has no record of): IPR000005, IPR001808,
  IPR007087, IPR008895 deleted; IPR004022 merged into IPR018501 (57.0); IPR012294 deleted in 35.0, its only signature
  SSF55945 integrated nowhere, so matched through it; 14 homologous superfamilies (7 kept non-`conditional`, flagged); 53
  names that differ from the release; one family with mixed roles (IPR007087's C2H2 family: PF12874 is `conditional`).
- Sources and licences: Shelest 2017 is CC BY (Europe PMC, PMC5415576) and 79 of the 80 InterPro entries are its
  Table 1; **IPR012340 is not, and its source is not verified** (Table S9 could not be fetched); the MycoCosm names are
  Pfam's own descriptions (Pfam CC0; the MycoCosm page needs a login and was not reached). InterPro's copyright
  statement is reproduced with the copied names (README, `NOTICE`).
- `te_domains.tsv`: 147 Pfam 38.2 families of a recorded query (transposon / integrase / reverse transcriptase, less
  telomerase, host Ty1 regulators, conjugative-transposon accessories, a nucleoporin motif), `proposed`.
- `known_regulators.tsv`: the pack's 13 seed names (its card B02, lines 19-24; the pack has no `known_regulators.tsv` or
  `te_domains.tsv`) turned into UniProtKB entries by a recorded rule (reviewed, Fungi, exact gene name, FUNCTION with
  experimental evidence ECO:0000269 that describes a regulator; citation = those PubMed ids): 59 kept, pinned by
  accession, entry and sequence version (UniSave) and sequence key; 34 left out with the reason. **LovE could not be
  sourced** (no experimental evidence in UniProt); the esterase Q6UEG5 also named aflJ is excluded. No sequence is
  committed: `funsuite setup --tools tf_known_regulators` (new `SetupStep`, helper `mibig_blast`, `KNOWN_TOOLS`, asset
  root `FUNSUITE_TF_KNOWN_REGULATORS_DIR`, default `third_party/tf_known_regulators`) downloads them, refuses a wrong
  sequence key and builds the DIAMOND database; the pre-flight verifies DIAMOND, the manifest and the pinned keys.

**Decisions taken here.** The TF annotator reads InterProScan's matches only (spec §7 makes it the domain source;
antiSMASH's Pfam is confirmation and its TFBS bacterial, P15). The known-ortholog thresholds are `TOOL_DEFAULTS
["bgc_annotate"]`, a `FIXED_SECTIONS` constant (spec §5 rule 4: calibrated by T282, no option), recorded in the web job's
`metadata.parameters.bgc_annotate.thresholds`. DIAMOND `--very-sensitive --max-target-seqs 0` (DIAMOND's wiki; `-k 0`
measured to report every target). A discounted `te_confusable` DBD counts as `conditional`. No contract change: the four
feature types were in the vocabulary since T263.

**Measured** (spec §15.8; T275's tree of Af293 chromosome 6, 9 BGCs, 177 genes, the genome-wide run of T256, five
annotators, 8 CPUs): 39 rows on 13 genes; 11 `tf`, 2 `conditional_only`; 8 Zn(2)Cys(6) subtypes (4 with PF04082, 1
non-canonical spacing); **GliZ found** (AFUA_6G09630 = Q4WMK0, identity 1.0), DIAMOND's 7 other hits under the
thresholds; counts 8 entries among the BGC genes, 46 among the run's 1,248 genes. 6.8 s for the step (1.3 s reading the
384 MB JSON, 0.05 s DIAMOND), 0.77 GB maximum resident memory. Fresh and cached runs wrote the same bytes (evidence,
both count tables, DIAMOND's table); the other four annotators' tables are byte-identical to T275's.
`funsuite setup --check-only --tools tf_known_regulators` reports it ready with the scratch database.

**Fixture.** `tests/fixtures/annotation/transcription_factors/`: the real run trimmed to twelve proteins (nine in the
tests' BGCs: GliZ, Zn(2)Cys(6) with and without the fungal-specific domain or canonical spacing, bZIP, PF11951 alone,
conditional only, no match, a real `te_confusable` Psq DBD beside a Tc5 transposase domain, the mixed-role C2H2 family;
three outside) and DIAMOND's real table for them (`trim_tf_run.py`, reproducible).

**Not verified.** A live Snakemake job of the `bgc_annotate` rule (`snakemake -n` only) and a live web job (unit tests
of the record and the annotator list). The database was built by the setup code into a scratch root, never into the
main checkout's `third_party/`: the user runs `funsuite setup --tools tf_known_regulators` once, and until then the
pre-flight of every default `funsuite bgc-annotate`, Snakemake run and web job stops at `tf_known_regulators`. A
built wheel carries the three TSVs (checked with `uv build`; hatch includes them although `.gitignore` lists `*.tsv`).

**New card.** T331 (decision for the PI: IPR012294's matching, IPR012340's source, the superfamilies kept as `dbd` /
`coregulator`, the TE families, LovE and the known-regulator set, and whether genome-wide counts are still wanted once
T316 limits InterProScan to the BGC proteins).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
