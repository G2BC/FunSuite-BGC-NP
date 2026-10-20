# T276 · Annotation: transcription factors from the PI's domain list

**Status:** todo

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

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
