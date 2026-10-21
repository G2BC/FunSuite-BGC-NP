# T292 · BGC-MAC/BGC-MAP: rename the names that say "annotation" to `bgc_mac_map`

**Status:** done (t292-bgc-mac-map-rename-the-names-that-say-annotation, <this commit>; amended on 2026-10-19 for the user's answer: `third_party/bgc_mac_map` only; verified: `pytest -m "not integration"` 3844 passed, ruff 0, snakefmt and `snakemake -n` green, `funsuite setup --check-only --tools bgc_mac_map` ready with `FUNSUITE_BGC_MAC_MAP_DIR` at the host's existing clone and, unset, not ready at `third_party/bgc_mac_map` naming `funsuite setup --tools bgc_mac_map`, the old directory as no longer read and the `mv` that keeps its files; not verified: a real `funsuite setup --tools bgc_mac_map` (not run, card protocol))

**Feature:** Five steps

Five steps, renumbering train · effort S–M · depends on: T262 (stacked after it; independent of the step renames) · spec: `docs/pipeline_five_steps.md` §7 Q5 (T249)

**Order.** Runs before T250 so that, when T265 adds the `bgc_annotate` step, no other FunSuite name says "annotation". Merges with the renumbering train or before it.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec section named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **39** "BGC MAC BGC MAP EvoCatalysis/BGC_annotation must be renamed, should not be called annotation." Every FunSuite name of the BGC-MAC/BGC-MAP integration that says `bgc_annotation` / `bgc-annotation` is renamed to `bgc_mac_map` / `bgc-mac-map`. The upstream repository keeps its own name: `https://github.com/EvoCatalysis/BGC_annotation` (URL, licence and citation text) is not FunSuite's to rename.
- **30** names by function; retired names are removed outright: no alias and no dedicated refusal message.
- Answer of 2026-10-19 (the user): third_party/bgc_mac_map only; the ~/.funsuite fallback is dropped. ("yes. third_party/bgc_mac_map is the correct.", to the point raised by the first run of this card: the per-user fallback only existed so that an old installation was found, which the rename ends.) `FUNSUITE_BGC_MAC_MAP_DIR` still overrides it; nothing under `~/.funsuite/` is read for this tool; the pre-flight names an existing `third_party/bgc_annotation`, `~/.funsuite/bgc_annotation` or `~/.funsuite/bgc_mac_map` as no longer read; nothing is moved, deleted or downloaded.

## Protocol

As the board's Protocol and every card of this feature: one fresh session, one branch, one commit, its own worktree off the branch of the card below it in the stack; status in this file only.

## Why this card exists (state on 2026-10-19, `origin/main` 11416da)

`git grep -i -E 'bgc[_-]annotation'` outside `docs/remediation` finds about 107 hits in 22 files. FunSuite's own names among them: `bgc_mac_map.bgc_annotation_root()` (14), `check_bgc_annotation_assets` (16, plus 14 dotted references in tests), `bootstrap_bgc_annotation` (9) and the CLI command `bootstrap-bgc-annotation` (5), the asset defaults `third_party/bgc_annotation` and `~/.funsuite/bgc_annotation` (`tool_assets.default_asset_root`, `FUNSUITE_BGC_MAC_MAP_DIR`), the test `test_bgc_annotation_root_keeps_both_defaults`, and the prose in `README.md`, `CLAUDE.md`, `docs/third_party_licenses.md`, `NOTICE`, `docs/step_02_structure_prediction.md`, `docs/step_03_chemical_classification.md`, `tests/fixtures/bgc_mac/README.md`. Upstream's name appears in `EvoCatalysis/BGC_annotation` (7), the clone URL, `pyproject.toml` L53 (a comment) and `workflow/envs/bgc_mac_map.yaml` L4 (a comment).

## Task card

**T292 · Rename BGC-MAC/BGC-MAP's `bgc_annotation` names to `bgc_mac_map`** — S–M

Files: `src/funsuite_bgc_np/bgc_mac_map.py`, `tool_assets.py`, `setup_tools.py`, `cli.py`, `step2_structure_predictor.py`, `step3_chemical_classifier.py` (only their calls of the renamed functions), `workflow/scripts/adapters/bgc_mac_map.py`, the tests that name them (`tests/test_bgc_mac_map.py`, `test_tools.py`, `test_step2.py`, `test_step3.py`, `test_pipeline_runner.py`, `test_log_directory.py`), `README.md`, `CLAUDE.md`, `docs/third_party_licenses.md`, `NOTICE` (only FunSuite's own path names), the two step guides, `tests/fixtures/bgc_mac/README.md`. A mechanical sweep: more than ten files is expected.

Do:
1. Re-run the inventory on the base of your branch (`git grep -n -i -E 'bgc[_-]annotation'`; on macOS use `-P` for word boundaries) and classify each hit: FunSuite name (rename) or upstream's name (keep).
2. Rename: `bgc_annotation_root` → `bgc_mac_map_root`, `check_bgc_annotation_assets` → `check_bgc_mac_map_assets`, `bootstrap_bgc_annotation` → `bootstrap_bgc_mac_map`, CLI `bootstrap-bgc-annotation` → `bootstrap-bgc-mac-map` (the old name is removed, no alias, decision 30; its existing aliases `bootstrap-bgc-mac` and `bootstrap-bgc-map` stay, they do not say annotation), default asset roots `third_party/bgc_annotation` → `third_party/bgc_mac_map` and `~/.funsuite/bgc_annotation` → `~/.funsuite/bgc_mac_map` (built in `tool_assets.default_asset_root` only; `FUNSUITE_BGC_MAC_MAP_DIR` unchanged), the test names, and every prose mention of those names.
3. Existing installations: the clone under the old directory is not read any more. `funsuite setup --tools bgc_mac_map` installs into the new directory (the clone is pinned and checksummed as today; nothing is moved or deleted for the user, and nothing downloads at run time); the pre-flight's message for a missing clone names `funsuite setup --tools bgc_mac_map` and, when the old directory exists, says it is no longer read. Check what `SetupStep` key BGC-MAC/BGC-MAP uses today and keep it.
4. Do NOT edit `workflow/envs/bgc_mac_map.yaml` or any `workflow/envs/*.post-deploy.sh` (its comment names upstream, which stays; a comment-only edit renames the Snakemake env and forces every host to rerun setup, CLAUDE.md "Setup & preflight").
5. Keep upstream's name wherever it names upstream (URL, citation, licence text, `pyproject.toml` comment).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
git grep -n -i -E 'bgc[_-]annotation' -- . ':!docs/remediation'   # only upstream's name is left
funsuite setup --check-only --tools bgc_mac_map   # with FUNSUITE_BGC_MAC_MAP_DIR pointing at the host's existing clone: ready
```

Done when: no FunSuite name says `bgc_annotation`, upstream's name is untouched, the pre-flight and setup use the new default directory, and the gates are green.

Commit: `refactor(bgc-mac-map): rename the FunSuite names that say bgc_annotation to bgc_mac_map`

## Outcome

Run 2026-10-19 on `t292-bgc-mac-map-rename-the-names-that-say-annotation`, off `docs-board-decision-40-licensed-tools`
`277cf88` (T293 ran in parallel off the same base); the one commit was amended the same day for the user's answer
(Decided, last bullet). This is the state of the amended commit.

**Renamed** (no alias, decision 30): `bgc_annotation_root` → `bgc_mac_map_root`, `check_bgc_annotation_assets` →
`check_bgc_mac_map_assets`, `bootstrap_bgc_annotation` → `bootstrap_bgc_mac_map` (module, CLI, `setup_tools`,
Steps 2 and 3, tests), the CLI command `bootstrap-bgc-annotation` → `bootstrap-bgc-mac-map` (aliases
`bootstrap-bgc-mac` / `bootstrap-bgc-map` kept; the old name now stops at argparse's own `invalid choice`). One more
FunSuite name said it and is removed outright: the `--tools` / `check_tool_health` alias `bgc_annotation`
(`KNOWN_TOOLS`, `check_tool_health`, `bootstrap_tool`, `_expand_setup_name`); `funsuite setup --tools bgc_annotation`
now stops with the generic "Unknown tool name(s)". The `SetupStep` key stays `bgc_mac_map`.

**The clone's directory** (the user's answer): `bgc_mac_map_root()` is `tool_asset_root("bgc_mac_map")`, that is
`FUNSUITE_BGC_MAC_MAP_DIR` when set, else `third_party/bgc_mac_map`, like every other upstream clone (decision 23).
The `~/.funsuite` fallback is gone: nothing under `~/.funsuite/` is read for this tool, and `funsuite setup` clones into
`third_party/bgc_mac_map`. `test_bgc_mac_map_root_is_third_party_only` replaces `..._keeps_both_defaults`.

**Existing installations** (card step 3): nothing is moved, deleted or downloaded. `bgc_mac_map.retired_default_roots()`
lists the earlier default directories that exist, `third_party/` first: `third_party/bgc_annotation`,
`~/.funsuite/bgc_annotation` (the two defaults before T292) and `~/.funsuite/bgc_mac_map` (the fallback this card first
kept), built with `default_asset_root`, so no base is spelled outside `tool_assets`. When `FUNSUITE_BGC_MAC_MAP_DIR` is
unset, the missing-clone error appends that they are "no longer read", that `funsuite setup --tools bgc_mac_map`
installs the clone in `third_party/bgc_mac_map`, and, while that directory is free, the `mv` of the first one listed
that keeps its files. Every BGC-MAC/BGC-MAP message that told the user to run setup names `funsuite setup --tools
bgc_mac_map`. Tests: `test_an_earlier_default_clone_directory_is_named_by_the_preflight` (each of the three
directories, with and without a free target, with the variable set) and
`test_every_earlier_default_clone_directory_is_named_and_the_checkout_one_is_moved`.

**Docs:** `README.md` (setup bullet, the two bases, the asset table, the pre-flight table, the bootstrap example),
`CLAUDE.md` (the two bases and the asset-root list), the `tool_assets` and `bgc_mac_map` docstrings, the Step 2 and
Step 3 guides, `tests/fixtures/bgc_mac/README.md` (the historical command reads `cd <clone>/experiment`), and
`docs/pipeline_five_steps.md` (§3.3, which still said the names were kept, and one sentence of §7 Q5 recording the
answer). `docs/third_party_licenses.md` names no FunSuite path for this clone (only upstream's name): unchanged.

**Inventory after the change** (`git grep -n -i -E 'bgc[_-]annotation' -- . ':!docs/remediation'`: 39 hits, from 120):
upstream's name 27 (the URL, `EvoCatalysis/BGC_annotation` in `NOTICE` 2, `docs/third_party_licenses.md` 11,
`pyproject.toml` 1, `bgc_mac_map.py` 8, the fixture README 1, `test_bgc_mac_map.py` 1, `workflow/envs/bgc_mac_map.yaml`
1, the adapter 1, `docs/pipeline_five_steps.md` §3.3 1); the decision record that names the old names in order to
rename them, `docs/pipeline_five_steps.md` line 6 and §7 Q5 (10); `bgc_mac_map.RETIRED_CLONE_DIR_NAME` (1), the old
directory name the pre-flight needs to say it is no longer read, and its hand-written oracle in `tests/test_tools.py`
(1). `workflow/envs/bgc_mac_map.yaml` and the post-deploy scripts are untouched.

**Verified** (amended commit): `ruff check src workflow tests` 0; `python -m pytest -m "not integration" -q` 3844
passed, 64 deselected; `uvx snakefmt==2.0.3 --check workflow Snakefile` 7 files unchanged; `snakemake -n --configfile
.tests/integration/config/config.yaml` 12 jobs. Live, the worktree's code with
`FUNSUITE_BGC_MAC_MAP_ENV=~/miniforge3/envs/funsuite-bgc-mac-map`: `funsuite setup --check-only --tools bgc_mac_map`
with `FUNSUITE_BGC_MAC_MAP_DIR` at the host's clone (`third_party/bgc_annotation`, 1.2 GB, commit `d611981`) is ready
(exit 0); unset, with `third_party_dir()` pointed at the main checkout's `third_party/`, it is not ready (exit 1) at
`third_party/bgc_mac_map`, naming `third_party/bgc_annotation` as no longer read and `mv third_party/bgc_annotation
third_party/bgc_mac_map` as the move that keeps its files; and an APFS copy of the clone at
`<scratch>/third_party/bgc_mac_map` is ready with the variable unset. `bootstrap-bgc-annotation` is an argparse
`invalid choice`; `bootstrap-bgc-mac` resolves to `bootstrap-bgc-mac-map`. Nothing was created under the host's
`third_party/` or `~/.funsuite/`.

**Not verified:** a real `funsuite setup --tools bgc_mac_map` (the protocol forbids it here). It would clone into
`third_party/bgc_mac_map` and download about 1.27 GB from Zenodo (`MAC_default.ckpt` 80.8 MB, `MAP_default.ckpt`
1.19 GB; the git clone is about 10 MB); the 2.6 GB ESM-2 files are in the torch hub cache already and are only linked.
On this host `mv third_party/bgc_annotation third_party/bgc_mac_map` downloads nothing (the clone's `data/` links are
absolute).

**Found, not done:** the clone is not pinned (`bootstrap_bgc_mac_map` clones upstream's HEAD; the licence notes say
"clones it at commit d611981"): card T297.
