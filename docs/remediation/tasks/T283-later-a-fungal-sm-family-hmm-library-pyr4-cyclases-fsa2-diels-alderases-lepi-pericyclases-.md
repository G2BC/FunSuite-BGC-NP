# T283 · LATER: a fungal SM family HMM library (Pyr4 cyclases, Fsa2 Diels–Alderases, LepI pericyclases, MBL thioesterases, dirigent hydrolases, ICS and KEP rules)

**Status:** todo (later: opens only on the user's go)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), later · effort L · depends on: T268, T275 · spec: `docs/bgc_annotate.md` (written by T262) §8–9

**Order.** Later card; not on the default path. Opt-in (decision 15) unless the user decides otherwise.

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

Generic databases miss or label vaguely several fungal SM families. No tool ships these models, so a curated, versioned library is allowed (no algorithm is reimplemented: MAFFT + `hmmbuild` + `hmmsearch`).

## Task card

**T283 · Build and validate a provenance-tracked fungal SM family HMM library** — L · spec `docs/bgc_annotate.md` (written by T262) §8–9 —

Files: `src/funsuite_bgc_np/resources/hmm/fungal_sm/seeds.tsv` (accessions from UniProt/MIBiG with DOIs; no invented sequences), `src/funsuite_bgc_np/bgc_annotate/fsm_families.py`, an env with MAFFT and HMMER, `tests/test_annotation_fsm.py`, `docs/bgc_annotate.md` (§ SM families).

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. Seeds per family with citation and `curation_status`; library version `fsm-<semver>`, suffix `-unconfirmed` while any seed is `auto`.
1. Trusted cut-off by leave-one-out on seeds against a decoy set of reviewed fungal non-members; report recall and decoy false positives.
2. Rule families: ICS fusion typing by architecture (PF05141 alone, with NRPS, with TauD); KEX2-processed repeat precursor (signal peptide + ≥ 2 KR/RR-flanked repeats). Level E3 confirmed, E4 unconfirmed or rule-based.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: the library is built from cited seeds, its leave-one-out recall and decoy rate are reported, and unconfirmed families stay E4.

Commit: `feat(annotation): add a curated fungal SM family HMM library`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.

## Board review (2026-11-04)

Parked (the user's go). Partly covered since: `reference_homology` E1 transfer, `TS_Pyr4` / `PF25129` in the class map, the `dirigent_like_candidate` flag, PF05141 in icsbgc. Its KEP rule overlapped T291, closed on 2026-11-04.
