# T131 · Two asset bases: `third_party/` for some tools, `~/.funsuite/` for others (found in T89; also `FUNSUITE_CASSIS_DIR`, found in T89)

Phase 4 · effort M · depends on: T89, T65 (CLAUDE.md), T103; after T130 only if that card runs first (same file `bigscape.py`; an undecided T130 does not block this one) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: needs the user's decision.** This card cannot run until the user has decided (see **Decision needed**). Whoever picks it up first checks that the decision is recorded in `docs/remediation/README.md` (Decisions list); if it is not, stop and hand the question back instead of choosing.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- `tool_assets.py:8-20` says each tool keeps the base it had before T89 ("Moving every tool to one base is a separate decision"): `THIRD_PARTY` (`third_party/` of the checkout, `:27-34`) or `HOME` (`~/.funsuite/`, `:28,37-39`), through `tool_asset_root(tool, default, relative)` (`:66-70` for the default).
- `third_party/`: antiSMASH databases (`mining.py:98`), MASPR (`maspr.py:164`), f-BGM (`fbgm.py:212`), CoreFinder (`corefinder.py:148`), Stachelhaus-NN (`step2_structure_predictor.py:483`), InterProScan (`cassis.py:661,668`), BGC-MAC/MAP (`bgc_mac_map.py:232`), the CASSIS and SMIPS clones (`cassis.py:515,532`, no override) and the starfish clone (`starfish.py:417`).
- `~/.funsuite/`: icsBGC (`icsbgc.py:188`), starfish HMMs (`starfish.py:266`), the CASSIS managed directory (`cassis.py:510`), BGC-MAC/MAP's fallback (`bgc_mac_map.py:235`). Hard-coded `~/.funsuite/` **outside** `tool_assets`: Pfam (`bigscape.py:193`), BiG-SCAPE references (`bigscape.py:285`), KnownClusterBlast (`mibig_blast.py:313`), the REST caches (`npclassifier.py:73`, `deeppk.py:114`, `classyfire.py:136`); the ESM caches use `~/.cache` (`maspr.py:176`, `bgc_mac_map.py:454`).
- **`FUNSUITE_CASSIS_DIR` is inert.** `cassis.cassis_assets_dir()` (`cassis.py:506-510`) resolves it (default `~/.funsuite/cassis`), "Nothing is read from it: the upstream clones live in `third_party/cassis` and `third_party/smips`" (its own docstring); `bootstrap_cassis` creates the directory and nothing reads it. The clones themselves have no override variable, unlike every other tool. T103 (drop the CASSIS/icsBGC container route) removes an image route only; it does not touch this.
- Cost of the split, seen in practice: worktrees do not share `third_party/` (each needs a symlink to reuse the installed assets, and the tests relocate the defaults by patching `tool_assets.third_party_dir` / `home_assets_dir`); a wheel install has no checkout to hold `third_party/`; the explanation "which tool keeps what where" exists only in CLAUDE.md's asset paragraph.

## Decision needed

- **Option A: one base, `~/.funsuite/`** (per user; overrides per tool stay). Worktrees and the main checkout share one installation; nothing lives in the checkout. Cost: a migration for every existing installation (`funsuite setup` reinstalls the moved tools, or a one-off move of `third_party/*` and `~/.funsuite/*`), large data (antiSMASH databases about 20 GB, InterProScan data about 1.9 GB, model caches) in the home directory, and edits to every accessor above, `setup_tools.py`, tests and CLAUDE.md; the pinned clones stop being visible in the checkout.
- **Option B: one base, `third_party/`** of the checkout. Everything is visible and disposable with the checkout. Cost: the migration in the other direction (icsBGC, starfish HMMs, Pfam, references, KnownClusterBlast, REST caches move in; caches per checkout instead of per user, so answers cached by ClassyFire/NPClassifier/Deep-PK are not shared across worktrees), and a package installed without a checkout has no place for it.
- **Option C (recommended): keep both bases and write the rule down, fix the exceptions.** The rule: pinned upstream code clones and their data live in `third_party/` (tied to the checkout's pinned commits); per-user caches and downloads that are not tied to a checkout live in `~/.funsuite/`; every path goes through `tool_asset_root` so `FUNSUITE_<TOOL>_DIR` overrides it. Then: route the hard-coded `~/.funsuite/` paths through `tool_assets` (behaviour unchanged), give the CASSIS/SMIPS/starfish clones override variables, and delete the inert `FUNSUITE_CASSIS_DIR` (with a message if it is set). Cost: S-M; no migration; the two bases remain but with an explicit table.

## Task card

**T131 · The asset base (after the decision)** — M · spec — · depends T89, T65, T103 (after T130 if it runs first)

Files: `src/funsuite_bgc_np/tool_assets.py`, every accessor named above (`mining.py`, `maspr.py`, `fbgm.py`, `corefinder.py`, `step2_structure_predictor.py`, `cassis.py`, `bgc_mac_map.py`, `icsbgc.py`, `starfish.py`, `bigscape.py`, `mibig_blast.py`, `npclassifier.py`, `deeppk.py`, `classyfire.py`), `src/funsuite_bgc_np/setup_tools.py`, `tests/test_tools.py`, `tests/conftest.py`, `CLAUDE.md` (the asset-root paragraph), `README.md`, `config/README.md`. Option A/B are over the file budget: do the base switch first (with a migration path) and the accessor tidy-up after.

Do (per the chosen option):
- **C:** put the rule in `tool_assets.py`'s docstring, CLAUDE.md and the README (a table: tool, base, variable, what it holds); route the hard-coded paths above through `tool_asset_root` keeping today's locations and variables; add override variables for the three clones (`FUNSUITE_CASSIS_CLONE_DIR`-style names decided in the card, following the existing `FUNSUITE_<TOOL>_DIR` pattern); remove `cassis_assets_dir()` and `FUNSUITE_CASSIS_DIR`, refusing a set `FUNSUITE_CASSIS_DIR` with a message that says it was removed and what replaces it; `funsuite setup --check-only` output unchanged for an existing installation.
- **A/B:** switch the base in `tool_assets`, keep `FUNSUITE_<TOOL>_DIR` overrides strict (T89), move the hard-coded paths through the helper, provide a migration (`funsuite setup` detects the old location and names the one command that moves it, never moving data silently), update the tests' relocation fixtures.
- In all cases nothing is downloaded at run time and every asset root still fails the pre-flight naming its variable (T89 contract).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_tools.py tests/test_setup.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
funsuite setup --check-only        # same verdict as before the change on this host
git grep -n -e 'Path.home() / ".funsuite"' -e 'expanduser("~' -- src      # A/B: none outside tool_assets; C: only through tool_asset_root
git grep -n FUNSUITE_CASSIS_DIR -- . ':!docs/remediation'
```

Done when: every asset path is resolved by `tool_assets`, the base rule is written where a reader looks for it, `FUNSUITE_CASSIS_DIR` no longer names a directory nothing reads, and `funsuite setup --check-only` is unchanged for an existing installation (or the migration is named).

Commit: `refactor(assets): resolve every asset path through tool_assets under the decided base`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
