# T297 · BGC-MAC/BGC-MAP: pin the upstream clone to its recorded commit

**Status:** done (t297-bgc-mac-map-pin-the-upstream-clone, <this commit>; `BGC_MAC_MAP_PINNED_SHA` = `d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361`, equal to upstream `main` by `git ls-remote` and to the host's clone on 2026-10-21; setup checks it out and says the commit it moved from, the pre-flight refuses another commit and moves nothing; verified: `pytest -m "not integration"` 5042 passed (whole suite), ruff 0, five new or changed unit tests on a local bare repository plus three source mutants each caught, and `funsuite setup --check-only --tools bgc_mac_map` run with the worktree's code: ready on the host's clone, not ready on a scratch clone at another commit; not verified: a real `funsuite setup` clone from GitHub, by protocol)

**Feature:** Reproducibility (found while running T292, 2026-10-19)

Effort S · depends on: T292 (stacked after it; the clone's directory and function names are T292's)

## Why this card exists (state on 2026-10-19, branch `t292-bgc-mac-map-rename-the-names-that-say-annotation`)

- `docs/third_party_licenses.md` §7.1 says "`funsuite setup` clones it at commit d611981", the same file's
  licence check lists `d611981` among "each pinned commit", and `tests/fixtures/bgc_mac/README.md` records the
  ground-truth CSVs against clone commit `d611981`.
- The code does not pin it: `bgc_mac_map.bootstrap_bgc_mac_map` runs `git clone UPSTREAM_REPO_URL <root>` with no
  checkout, and nothing in `check_bgc_mac_map_assets` compares the clone's commit with an expected one
  (`upstream_clone_commit` only records it in the driver's answer for provenance). Upstream's `HEAD` is
  `d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361` today (`git ls-remote`, 2026-10-19), so a fresh clone happens to equal
  the recorded commit; a later upstream push would change the code `funsuite setup` installs without notice.
- CLAUDE.md (Gotchas, Reproducibility): pin versions. The MASPR clone is pinned this way (`maspr.MASPR_PINNED_SHA`:
  `bootstrap_maspr` checks it out, the pre-flight refuses a clone at another commit), and so is NP-Classifier's.
  The host's existing clone (`third_party/` under the pre-T292 name) is at `d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361`.

## Task card

Files: `src/funsuite_bgc_np/bgc_mac_map.py` (a recorded commit constant, `bootstrap_bgc_mac_map`,
`check_bgc_mac_map_assets`), `tests/test_bgc_mac_map.py`, `README.md` (the setup bullet and the pre-flight table),
`docs/third_party_licenses.md` only if a sentence turns out to be wrong.

Do:
1. Read how the pinned clones of MASPR or NP-Classifier are cloned and verified (`maspr.py`, `npclassifier.py`) and
   follow the same pattern; do not invent a second one.
2. Record the full commit (`d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361`, verify it with `git ls-remote` and against the
   host's existing clone first). `funsuite setup` clones and checks out that commit; an existing clone at another
   commit is reported, never silently moved.
3. The pre-flight reports a clone whose `HEAD` is not the recorded commit as not ready, naming
   `funsuite setup --tools bgc_mac_map`; nothing downloads at run time.
4. Unit tests with a local bare repository (no network).

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_bgc_mac_map.py && ruff check src workflow tests
funsuite setup --check-only --tools bgc_mac_map   # with FUNSUITE_BGC_MAC_MAP_DIR at the host's clone: ready
```

Commit: `fix(bgc-mac-map): pin the upstream clone to its recorded commit`

## Outcome

Done on 2026-10-21, branch `t297-bgc-mac-map-pin-the-upstream-clone` off `origin/main` `5769ba7` (T292 is merged
there: `a8a7cf8` is an ancestor; the names are T292's, `third_party/bgc_mac_map`, `bootstrap_bgc_mac_map`,
`check_bgc_mac_map_assets`).

**The commit.** `git ls-remote https://github.com/EvoCatalysis/BGC_annotation.git` gives
`d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361` for `HEAD` and `refs/heads/main` (2026-10-21; no tags, no releases). The
host's clone, still `third_party/bgc_annotation` of the main checkout (the pre-T292 name, read only, through
`FUNSUITE_BGC_MAC_MAP_DIR`), is a shallow one-commit clone at the same commit ("latest code", 2025-12-19).

**What changed (the MASPR / NP-Classifier pattern, nothing new):**

- `src/funsuite_bgc_np/bgc_mac_map.py`: `BGC_MAC_MAP_PINNED_SHA`; `clone_commit(root)` (full `HEAD`, `None` when the
  directory has no `.git`, as `maspr.clone_commit`); `check_bgc_mac_map_assets` sets `assets.upstream_clone` false
  and names `funsuite setup --tools bgc_mac_map` for a clone at another commit ("is at commit X, not the pinned Y")
  and for a directory that is not a git checkout (move it aside; setup then clones); it runs no git command that
  writes and downloads nothing. `bootstrap_bgc_mac_map` clones when there is no `.git` (it used to clone when
  `experiment/predict_new.py` was missing), then, when `HEAD` is not the pin, says which commit the clone is at,
  fetches `origin` and checks out the pin detached (a failure raises with git's message and leaves the clone
  where it was); `experiment/predict_new.py` is checked after that, at the pin. Its messages go through `_say`
  (the reporter, else a printed line, as MASPR's), so the move is never silent. Upstream's `.gitignore` ignores
  `ckpt/` and `data/`, so a checkout leaves the downloaded checkpoints and the ESM-2 links alone (tested).
  `upstream_clone_commit` (the short commit the driver records for provenance) is unchanged.
- `tests/test_bgc_mac_map.py`: a `local_upstream` fixture (a local bare repository with the pinned commit and a
  later one on `main`, no network); new tests: the pin equals the commit `NOTICE`, the licence record and the
  fixture README name; the pre-flight refuses a clone at another commit, a non-checkout, names a
  `FUNSUITE_BGC_MAC_MAP_DIR` directory, and never calls git-writing code or a download (its `_git`,
  `run_installation`, `_download` raise if called) and leaves `HEAD` where it was; the bootstrap clones from a
  moved-on upstream and checks out the pin, is idempotent with no git call and no download, reports and moves an
  existing clone at another commit keeping its assets, refuses a clone whose script was deleted, and fails with
  git's message for a pin the repository does not hold and for a clone that cannot be made. Two existing tests
  now use a real checkout (the size gate and the download test).
- Docs: `README.md` (setup bullet, pre-flight table row), `docs/chemical_classification.md` and
  `docs/chemical_structure.md` (pre-flight sentences), `docs/bgc_mining.md` (gate table),
  `tests/fixtures/bgc_mac/README.md` (the CSVs' commit is the pin), `CLAUDE.md` (the `FUNSUITE_BGC_MAC_MAP_DIR`
  entry). `docs/third_party_licenses.md` §7.1 ("`funsuite setup` clones it at commit d611981") and `NOTICE`
  ("commit d611981") said what the code did not enforce; they now state what it does: unchanged.

**Verified.** `python -m pytest -m "not integration" -q`: 5042 passed, 80 deselected, 568 subtests (root env,
`PYTHONPATH=<worktree>/src`); after the last edit `tests/test_bgc_mac_map.py tests/test_tools.py
tests/test_workflow_patterns.py tests/test_host_environment.py` 436 passed; `ruff check src workflow tests` 0.
Three source mutants (no commit check in the pre-flight; checkout replaced; pin step skipped) each fail one or two
of the new tests. `funsuite setup --check-only --tools bgc_mac_map` (the worktree's code, asserted, from a scratch
directory) with `FUNSUITE_BGC_MAC_MAP_DIR` at the host's clone and `FUNSUITE_BGC_MAC_MAP_ENV` at
`funsuite-bgc-mac-map`: `bgc_mac_map: ready`, exit 0, the clone's `HEAD` unchanged; with the variable at a scratch
git repository holding the nine required files at another commit (checkpoints reached through symlinks): not
ready with the one "is at commit ..., not the pinned d6119811..." error, exit 1, `HEAD` unchanged.

**Not verified.** A real `funsuite setup --tools bgc_mac_map` (clone from GitHub, checkout, 1.2 GB of checkpoints):
by protocol nothing was installed; the clone and checkout logic ran against a local bare repository only. A
shallow clone at a commit later than the pin (none exists: upstream's `main` is the pin) would need the pin
fetched by `git fetch origin`, which a shallow clone may not bring; setup then fails with git's message, as
MASPR's and NP-Classifier's would.
