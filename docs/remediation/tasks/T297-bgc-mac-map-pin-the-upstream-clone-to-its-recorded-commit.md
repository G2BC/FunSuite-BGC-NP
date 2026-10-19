# T297 · BGC-MAC/BGC-MAP: pin the upstream clone to its recorded commit

**Status:** todo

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

(empty until the card is run)
