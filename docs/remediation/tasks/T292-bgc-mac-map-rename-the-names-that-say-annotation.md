# T292 · BGC-MAC/BGC-MAP: rename the names that say "annotation" to `bgc_mac_map`

**Status:** todo (decided 2026-10-19, decision 39: only the new step is called annotate; the orchestrator chose `bgc_mac_map`, the name of the tool's env and variables)

**Feature:** Five steps

Five steps, renumbering train · effort S–M · depends on: T262 (stacked after it; independent of the step renames) · spec: `docs/pipeline_five_steps.md` §7 Q5 (T249)

**Order.** Runs before T250 so that, when T265 adds the `bgc_annotate` step, no other FunSuite name says "annotation". Merges with the renumbering train or before it.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec section named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **39** "BGC MAC BGC MAP EvoCatalysis/BGC_annotation must be renamed, should not be called annotation." Every FunSuite name of the BGC-MAC/BGC-MAP integration that says `bgc_annotation` / `bgc-annotation` is renamed to `bgc_mac_map` / `bgc-mac-map`. The upstream repository keeps its own name: `https://github.com/EvoCatalysis/BGC_annotation` (URL, licence and citation text) is not FunSuite's to rename.
- **30** names by function; retired names are removed outright: no alias and no dedicated refusal message.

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

(empty until the card is run)
