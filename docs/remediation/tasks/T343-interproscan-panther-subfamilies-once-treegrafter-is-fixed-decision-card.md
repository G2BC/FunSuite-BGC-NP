# T343 · InterProScan: PANTHER subfamilies once TreeGrafter is fixed (decision card)

**Status:** done (t343-install-the-fixed-treegrafter-script-at-setup, <this commit>; option B built: `funsuite setup` replaces the release's `bin/treegrafter.py` with upstream's `3c7942b` file, sha256-pinned and recorded, the pre-flight of any PANTHER run refuses every other script, the script is in BGC Annotate's cache key and in every run record; verified live on a scratch copy of the real install (setup step 5.6 s, nothing else fetched) and by PANTHER alone on the four Af293 P450s, `-profile docker`: 4 of 4 placed, `results.panther` `assigned`; ruff 0, unit tier green; not verified: a full `funsuite setup` into `third_party/` (the user runs it), Podman/Apptainer routes, a whole BGC Annotate rerun (T344))

**Feature:** BGC Annotate (Step 2): the InterProScan run

BGC Annotate (Step 2) · effort S (option A, when the release exists) or S-M (option B) · depends on: T326 (stacked below) · decisions 32, 39, 41 · blocks: the subfamily part of T278 (P450 clades)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_mining.md` §2.1.2 (*PANTHER subfamilies*), `docs/bgc_annotate.md` §12 and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option B (the card recommended A): `bootstrap_interproscan` replaces the clone's `bin/treegrafter.py` with the file of
  upstream commit `3c7942bd927886987d52f1dec06bf46a03521366` (downloaded at setup, pinned by sha256
  `660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a`, Apache-2.0), the pre-flight refuses any other script, the
  run records it, and the script's sha256 enters BGC Annotate's cache key (`interproscan_ingest.describe`), so every tree runs
  InterProScan once more on every BGC protein. Changing a file of a pinned upstream release with an unreleased commit needed the
  user's go: this answer is it. Steps 1 (B), 2 and 3 of the Task apply; T344 then measures the P450 subfamilies.

## Why this card exists

Card T326 found why no InterProScan run gives a PANTHER subfamily: InterProScan 6.0.3.0's own `pipeline/bin/treegrafter.py`
(the same file, sha256 `bf30c68aa8782d427a827b73838452f896905136b0dd3f5db61e5bc988dbefe6`, in every release since 6.0.1) pads
each query to the summed length of every sequence of the family's reference alignment (`Tree_MSF/<family>.AN.fasta`) instead of
the alignment's width, so EPA-ng refuses every query and the `RUN_TREEGRAFTER` task still ends with exit status 0. Every one of
the 15,683 families of `panther-19.0` has at least two sequences, so no PANTHER match of any protein is ever placed, on any host.
Upstream fixed the script (commit `3c7942bd927886987d52f1dec06bf46a03521366` of ebi-pf-team/interproscan6, "Fix panther alignment
width", 2026-09-28, one file) on its branch `fix-panther-align`, pull request #360, which upstream holds for the PANTHER 20.0
release: no release carries it. T326 measured on the author's host that the fixed file, put in a scratch copy of the pipeline and
run on the same installed data and image (`-profile docker`, amd64 emulation), places all four Af293 P450s tried
(PTHR24287:SF5, PTHR46206:SF10, PTHR24305:SF162, PTHR46206:SF6).

Since T326 FunSuite says it plainly (the `interproscan` health note, `results.panther` of every run, BGC Annotate's
`panther_subfamilies` and a note) and T278 groups P450s by PANTHER family. This card decides how subfamilies come back.

## Decision needed

- **A. Wait for upstream (recommended while upstream is active).** When a release carries the fix (presumably with PANTHER 20.0),
  re-pin it as T255 did (release, commit, data archives with their md5, image digests), check that
  `interproscan.TREEGRAFTER_DEFECT_SHA256` no longer matches its script (the health note then goes away by itself) and that a run
  of the four P450s above gives `results.panther.status` `assigned`. Cost: a new release changes BGC Annotate's cache key, so every
  tree runs InterProScan once more on every BGC protein (about 59 min of tasks on Af293 chromosome 6's 177 BGC proteins on this
  host), and the PANTHER 20.0 data archive downloads at setup.
- **B. Install upstream's fixed script at setup.** `bootstrap_interproscan` replaces the clone's `bin/treegrafter.py` with the
  file of commit `3c7942b` (downloaded at setup, pinned by sha256 `660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a`,
  Apache-2.0 like the rest of the pipeline), the pre-flight refuses any other script, and the run records it. This changes a file
  of the pinned release with an unreleased upstream commit, which the board has not done before: it needs the user's go. Cost: the
  script's sha256 must enter BGC Annotate's cache key (`interproscan_ingest.describe`), so every tree runs InterProScan once more
  on every BGC protein (about 59 min of tasks on those 177 proteins here, PANTHER 6 min of them).
- Not an option: InterProScan's precalculated-match lookup (it would give subfamilies for known sequences) contacts EBI at run
  time, which the Mandatory Rule forbids (`--no-matches-api` stays).

## Task (after the decision)

1. A: re-pin when the release exists; B: the setup step, the pre-flight check, the cache-key entry and their tests.
2. Run PANTHER on the four Af293 P450s above with `-profile docker` and record `results.panther`.
3. Update `docs/bgc_mining.md` §2.1.2, `docs/bgc_annotate.md` §9 and §12, and tell T278 that subfamilies exist.

## Files

`src/funsuite_bgc_np/interproscan.py`, `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` (B: the cache key),
`tests/test_interproscan.py`, `tests/test_annotation_interproscan.py`, `docs/bgc_mining.md`, `docs/bgc_annotate.md`.

## Outcome

**Verified upstream first (2026-10-21).** `bin/treegrafter.py` of commit `3c7942bd927886987d52f1dec06bf46a03521366` of
ebi-pf-team/interproscan6, fetched from `raw.githubusercontent.com` at that commit: 4,815 bytes, sha256 `660ae901…` (the card's
pin). The GitHub API: the commit ("Fix panther alignment width", 2026-09-28, parent `4616785`) changes that one file (+25/-5);
the repository's licence is Apache-2.0 (`LICENSE`); the file has no header of its own. Its diff against the script the installed
6.0.3.0 ships (`third_party/interproscan-6.0.3.0/pipeline/bin/treegrafter.py`, sha256 `bf30c68a…`, read only) is exactly lines
45-49 (the sum over every line of `Tree_MSF/<family>.AN.fasta`) replaced by `get_alignment_width(fasta_path)` and that function
added. Pull request #360 is still open; its head (`67ba715`, 2026-10-05, 7 commits) carries the same `treegrafter.py` byte for
byte and also changes `modules/panther/main.nf` (an E-value tie-break when two PANTHER families or locations have the same
score), which is not part of the decision and was not taken. 6.0.3.0 runs the script as `treegrafter.py --threads N panther.json
${msf} > epang.tsv` in `RUN_TREEGRAFTER` (`modules/panther/main.nf`, container `interpro/panther:1.0`), by name from the
pipeline's own `bin/`, so the file to replace is `pipeline/bin/treegrafter.py` of the install, mode 755.

**What changed.**
- `interproscan.py`: the pins (`TREEGRAFTER_FIX_COMMIT`, `_URL`, `_PULL_REQUEST`, `_SHA256`, `_BYTES`, `_LICENSE`);
  `_install_treegrafter_fix` (called by `bootstrap_interproscan` right after the clone's commit check: downloads the file to
  `bin/.treegrafter.py.part`, refuses another size or sha256, keeps the release script's mode, moves it into place; keeps a
  script that is already the fix; refuses one that is neither, naming the clone to remove) and the `treegrafter_script` entry
  of `funsuite_install.json`; `treegrafter_script_problem` (the pre-flight message, naming `funsuite setup --tools interproscan`)
  checked by `_interproscan_files_problems` (setup's completeness, so an install made before T343 gets the file) and by
  `check_interproscan` in `interproscan_pipeline` when PANTHER is among the applications (SMIPS's five do not need it);
  `interproscan_install_problems` also wants the record entry; the health's TreeGrafter note (T326) is gone, the problem
  replaces it; `treegrafter_script_commit` and the run record's `tool_version.treegrafter_script_commit`;
  `is_interproscan_run_complete` reuses a `funsuite interproscan` run with PANTHER only when it used the install's script;
  `TREEGRAFTER_DEFECT` now ends by naming the setup step (card T343).
- `bgc_annotate/interproscan_ingest.py`: `describe()` puts `treegrafter_script` (`sha256`, `commit`) in the parameters, so in
  the cache key (`INGEST_VERSION` stays at T332's 4). Restacked on T346 (T332, T333): `parameters` is T333's tool-run cache
  key, and the script stays out of the reading key (`reading_parameters()`), since it changes the tool's output; the unit
  test asserts the reading key unchanged and no chunk re-read when only the script changes.
- `setup_tools.py` (comment), `bgc_annotate/p450.py` (docstring: subfamilies exist since T343; T344 measures them).
- Tests: `tests/interproscan_testkit.py` (stand-ins for the release's and the fixed script, never the upstream file; the fake
  install carries the fixed stand-in; `stand_in_treegrafter_pins`; the real pins kept in `PINNED_TREEGRAFTER`);
  `tests/test_interproscan.py` (an autouse fixture for the unit tests; the bootstrap fetches the fix first and records it;
  new: the pins as decided, the pre-flight's refusal of the release's, an edited and a missing script with and without
  PANTHER, setup on an install made before T343 (one file fetched, archives and images kept, a second pass keeps it),
  setup's refusal of a wrong download (size, sha256) and of a hand-edited script, the run record's commit, the standalone
  reuse rule; the integration test now asserts the install's script is the fix, `get_alignment_width` in it, executable, and
  the PANTHER pre-flight clean); `tests/test_annotation_interproscan.py` (the script in the cache key: a change runs every
  protein again, the manifest names the commit, the same script is served).
- Docs: `docs/bgc_mining.md` §2.1.2 (Record, Pre-flight, the PANTHER subfamilies section: the fix at setup, the pre-flight,
  the measurement), `docs/bgc_annotate.md` §9 (InterProScan, PANTHER-family and P450 rows), §12 (items 5-8: the cache key and
  what an existing tree pays) and §22 (subfamilies exist; T344), `docs/data_dictionary.md` §0d, `docs/third_party_licenses.md`
  (a row and a paragraph in §3.4.1), `NOTICE`, `README.md` (the `interproscan` setup bullet, the P450 rows), `CLAUDE.md` (the
  `FUNSUITE_INTERPROSCAN_DIR` entry).

**Live checks (the worktree's code; `FUNSUITE_INTERPROSCAN_DIR` = a scratch copy of the real install: `pipeline/` copied, `data/`
a link to the real data, `funsuite_install.json` and `licensed.conf` copied; nothing written into the main checkout).**
- Read-only first: the copy's install problems were the release's script, the missing record entry and the record's
  applications (it was set up before T329 removed TMbed); data and images complete, so setup could download nothing into the
  linked data.
- `funsuite setup --check-only --tools interproscan`: exit 1, `interproscan: NOT ready`, the TreeGrafter message first.
- The setup step (`setup_tools.bootstrap_tool("interproscan")`): `Replacing the release's bin/treegrafter.py ...`, the script's
  sha256 `bf30c68a…` to `660ae901…`, mode 755, the record's `treegrafter_script` written (commit, URL, pull request, licence,
  sha256, 4,815 bytes, the replaced sha256, the time), install problems `[]`, health ready (the Phobius note only), 5.6 s;
  a second pass: "already installed", 0.6 s. The clone's `HEAD` is still `f3dd58b` (`git status`: ` M bin/treegrafter.py`).
  The main checkout's script, record and data are unchanged.
- PANTHER alone on AFUA_6G08460, AFUA_6G09730, AFUA_6G09760, AFUA_6G13940 (`run_interproscan_on_proteins`, `-profile docker`,
  `--cpus 2`, Docker Desktop 29.7.2, amd64 emulation, beside another agent's InterProScan run on the same VM): exit 0, 380 s
  wall (`SEARCH_PANTHER` 329 s, `RUN_TREEGRAFTER` 1.3 s against T326's 0.7 s with the release's script); `results.panther`
  `{"ran": true, "matches": 4, "sequences": 4, "placed_by_treegrafter": 4, "with_subfamily": 4, "distinct_subfamilies": 4,
  "status": "assigned", "known_cause": null}`, `tool_version.treegrafter_script_commit` `3c7942b…`; the JSON's matches:
  AFUA_6G08460 `PTHR24287:SF5` (AN49), AFUA_6G13940 `PTHR46206:SF10` (AN52), AFUA_6G09760 `PTHR24305:SF162` (AN157),
  AFUA_6G09730 `PTHR46206:SF6` (AN7), each with its `graftPoint`: T326's scratch result, now from the installed script.
- The integration test `test_the_install_runs_upstreams_fixed_treegrafter_script` passes on the scratch install and fails on
  the main checkout's (still the release's script, "run 'funsuite setup --tools interproscan'"), as the pre-flight does until
  the user reruns setup.

**The cache (asked by the orchestrator).** The script changes the output, so it is in the key: `interproscan_ingest`'s key
changes on every tree, and the next BGC Annotate run (CLI, Snakemake or web) runs InterProScan and `smips.pl` once more on
every BGC protein, with every member (a chunk is one run of all the members; there is no PANTHER-only rerun, and T333's reading
key does not help, since the tool output changes). Read from T316's measurement: about 59 min of tasks on Af293 chromosome 6's
177 BGC proteins on this host (PANTHER 6 min of it). Not re-measured here: a whole rerun was not made (another agent's
InterProScan run held the Docker VM); the unit test shows every protein searched again and the same script served after.
`localization` reruns DeepLoc only for a protein whose own localization rows changed (T345), which PANTHER does not touch;
`p450`, `transcription_factors` and `catalytic_integrity` re-read the new run. `funsuite interproscan` reruns a genome run made
with the release's script when PANTHER is among its members.

**For the user.** Until `funsuite setup --tools interproscan` runs on the main checkout, every run with PANTHER (the default
BGC Annotate run, `funsuite interproscan`) fails its pre-flight, naming that command; the step fetches the one 5 kB file and
rewrites the record (here the record also drops TMbed, which T329 left out). T344 can then measure the P450 subfamilies.

**Follow-ups noticed, not done.** Pull request #360's other change (`modules/panther/main.nf`: the E-value tie-break) is not
installed; when upstream releases the fix, re-pin as option A described and drop `_install_treegrafter_fix` (the pre-flight then
checks the release's own script).
