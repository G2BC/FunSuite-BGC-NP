# T287 · LATER: structural neighbours with Foldseek (ProstT5) and ESMFold, and P450 structural recall

**Status:** todo (later: starts after T776, T778, T779 and T780 have merged, the user's decision of 2026-11-11; a read-only batch study before any build, weak-model genes searched and flagged; D4 decided: a structure hit gives a role only through the three mechanisms below, applied after the study's calibration)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), later · effort L · depends on: T265, T278 · spec: `docs/bgc_annotate.md` (written by T262) §8–9

**Order.** Later card; not on the default path. Opt-in (decision 15) unless the user decides otherwise.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Decided (the user, 2026-11-11)

The user handed over a plan written outside the repository ("A11": structure-based rescue of the unknown proteins of Starships, ProstT5 3Di
strings searched with Foldseek through Baktfold). Its Phase 0 (read-only) found that A11 is this card, and the user answered:

- **D1: yes.** A11 is T287. Its assessment phases (pilot, full search, calibration of thresholds against a truth set and reversed-sequence
  decoys) run first as a **read-only study over a kept batch of results**; split (a) and split (b) below are built only if that calibration passes
  (precision of at least 0.90 at superfamily level, decoy rate under 1 %) and the user approves the thresholds.
- **D2: yes.** The two cheaper fixes Phase 0 found are their own cards: T776 (transposable-element signatures the TE class misses) and T777
  (Starship-cargo families with no class). The user then asked for a naming plan, card T778 (no gene with a protein-signature match is named
  "hypothetical protein").
- **D3: search and flag.** Genes with weak gene models are searched like the others and keep a flag on every row and in every count.
- **D5: a feature for the future, not for now.** Nothing is installed or run for this card until the user opens it. When it opens, the plan's
  installation steps (`conda install`, `baktfold install`) are replaced by this repository's rule: a pinned `workflow/envs/<tool>.yaml`, a
  `TOOL_ENVS` entry, `funsuite setup --tools <tool>` fetching the database and the ProstT5 weights with pinned sizes and sha256, a
  `FUNSUITE_<TOOL>_DIR`, a pre-flight, and runs that make no request (the DeepLoc / ESM pattern).
- **When it starts** (the user, 2026-11-11: "starts after the current cards"): after T776, T778, T779 and T780 have merged, so the dark
  pool is measured again on the code that ships before the pilot runs. T778 and T780 give names only; T779 gives `regulation` to genes that
  carry an unintegrated CDD or PANTHER TF signature, some of which have no InterPro entry and so sit in the dark pool today; T776 moves genes
  that carry a named TE signature, which are not in the dark pool. The pool can shrink only by part of T779's genes (72 for the four
  signatures, about 24 more for the mined families), so by fewer than a hundred of its 12,801.

## Phase 0 (2026-11-11): what the data says

Measured on the kept EBC batch (`~/funsuite-batch/starbase-curated-ebc-v0.2/`, FunSuite-BGC-NP v0.2.0, all 368 curated Starships completed):

- 25,294 genes; 20,847 (82.4 %) have the role `unknown` (7,121, level E5) or `unknown_conserved` (13,726, mostly E3).
- The unknowns are not one pool. **Dark** (no informative InterPro entry; at most MobiDB-lite, COILS, a DUF or an unannotated eggNOG group):
  12,801. **Named family with no role-giving class** (kinases, NLR, ankyrin / TPR, F-box, phosphotransferases, spore killer, HrmA): 5,939
  (card T777). **TE signatures the TE class misses** (keyword upper bound): 1,300 (card T776). Named only by an eggNOG group: 807.
  Only the dark pool is this card's target.
- Dark pool: median 142 aa, 30.6 % under 100 aa (where Foldseek is least precise), 38.8 % of all unknowns carry a MobiDB-lite region (the
  disorder fraction comes from rows that exist: no new predictor). MMseqs2 `easy-cluster` at 0.9 identity and 0.8 coverage: 7,426 clusters
  (1,076 on three or more Starships, 74 on ten or more); 4,997 representatives of at least 100 aa; 1.30 M residues in all.
- **Gene models.** 40.8 % of dark genes have no intact protein alignment and at most one predictor agreeing (12.7 % of named-family genes);
  2,662 dark clusters (2,697 genes) lie on one Starship with only such models. This is reported first and flagged on every row (D3).
- A truth set for calibration is ample: 3,365 distinct proteins with a role, plus the 5,939 named-family genes (confident InterPro families,
  not structure targets themselves).
- The plan's own names do not exist here: no A01 / I01 / A03, no tiers T1–T5 (levels E1–E5), no `config/pipeline/step_map.yaml`, no
  `tests/pipeline/test_step_overlap.py`, no second reconciliation pass (one reconciliation reads every row; only ESMFold on candidates, item 0
  below, would need a second pass). The plan's TE protein library, RIP index and disorder predictor are dropped: the TE class (T776), Gene
  Prediction's support fields and InterProScan's MobiDB-lite rows already give them. Its parallel set of final classes is dropped: flags.
- Within the pipeline a sample is one Starship, so cross-Starship clustering saves compute only in the batch study; the annotator itself runs
  per sample and caches by sequence key.

## D4, may a structure hit ever give a role? (decided 2026-11-11)

Today it cannot: P2 caps a `structure_hit` row at E4 and lets it set a class only where no sequence class exists, and a role comes only from a
class at E3 or better (`role_giving_max_level`). Three ways a structure hit could give one, each with a precedent in the code:
(A) a **calibrated level**, the P19 / T688 pattern: a stratum (label level, bits, coverage, length, model support) whose measured precision has
a Wilson lower bound of at least 0.90 at the level of the class is recorded in a calibration file and counts at E3, everything else stays E4;
(B) **corroboration**, the P17 / T522 pattern: E3 only when an independent line agrees (HIT-EC's EC class within the class's EC prefix, or the
gene's place in a BGC core extent for a tailoring class); (C) a **signed list of fold-diagnostic classes**, the T605 syntenic-vote pattern: a
role vote of kind `structural`, at E3 at most and below every sequence vote, for classes whose fold predicts function (terpene cyclase folds,
P450, the lipocalin-like Diels–Alderase and the pericyclase folds of T283). The recommendation given to the user (2026-11-11): none in the first
build; after the study, (C) restricted to the strata (A) calibrates, if the study finds dark genes in BGC core extents with such labels.

**The user's answer (2026-11-11): "the 3 mechanisms are good."** So a structure hit gives a role only through (A), (B) or (C), never in any
other way, and none of them is built before the study: until its calibration has passed and the user has approved the thresholds (D1), a
`structure_hit` row stays at E4, gives a class and a name only, and P2 is unchanged. Which strata (A) admits, which independent lines (B) counts
and which classes (C) lists, and how the three combine, are put to the user with the calibration's numbers.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Structure search places DUFs, Diels–Alderases and divergent proteins that sequence methods miss; fold similarity is family evidence only. GPU-bound; this Mac has none (HPC only).

## Task card

**T287 · Add ProstT5/Foldseek search for all proteins and ESMFold for reconciliation candidates** — L · spec `docs/bgc_annotate.md` (written by T262) §8–9 —

Files: `workflow/envs/structure_search.yaml`, `src/funsuite_bgc_np/bgc_annotate/structure_search.py`, setup (Foldseek databases, ProstT5 weights), adapters + factory, `tests/test_annotation_structure_search.py`.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. ProstT5 databases hold 3Di only: E-value, probability and bits, no TM-scores. ESMFold only on the candidate list reconciliation writes; P450 recall by TM-align to 3EL3, 7WEX, 7TLO (TM ≥ 0.6) only on those candidates.
1. Level E4; a second reconciliation pass reads them.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: structure rows are E4, ESMFold runs only on candidates, and runtime per sample on HPC is recorded.

Commit: `feat(annotation): add structural neighbours with Foldseek and ESMFold`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
