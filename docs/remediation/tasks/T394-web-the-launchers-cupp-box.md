# T394 · Web: the launcher's opt-in CUPP box and its availability

**Status:** done (t394-launcher-box-for-cupp, this commit; node suite 1127 pass / 0 fail / 18 skipped (no local results), `tsc && vite build`, tests/test_server.py 165 passed, ruff 0; launcher rendered in headless Chrome 155 at 1280 / 390 / 320 px, light and dark, CUPP installed and not installed, unticked / focused / ticked, request bodies proved; base-vs-branch A/B of 185 element boxes: only the box added and everything below it moved by its height; not verified: a real job started with CUPP ticked (this host's BGC Annotate pre-flight is not ready, the Start request was answered by the check script), a screen reader, Firefox / Safari)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T339 (stacked below) · touches the web launcher (coordinate with the web role
card T371, which changes the gene table and role views)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §8 (the opt-in table) and
§24 item 5, and the PARAS box of `web/src/pages/HomePage.tsx` (T243), the model to follow.

## Why this card exists

Decision 38's opt-in pattern (decision 15) switches an opt-in annotator on "by an explicit CLI flag, a
`bgc_annotate.<tool>.enabled: true` key and a launcher checkbox". T339 (decision 42, option A) built the opt-in `cupp`
annotator on the three paths' back ends and stopped before the launcher's own box, because another card (T371) was
changing the web views at the same time and a launcher box needs its own render checks:

- done by T339: `funsuite bgc-annotate --cupp`; `bgc_annotate.cupp.enabled` in Snakemake; the server's
  `POST /api/pipeline/start` takes a JSON boolean `cupp` (anything else is refused with 400, `tests/test_server.py`), the web
  runner adds `cupp` to the job's annotators, pre-flights it with the other annotators' tools before BGC Mining and records
  `metadata.parameters.bgc_annotate.cupp` (`requested`, and when asked the version, library, record, archive sha256 and
  options); the BGC Annotate tab lists `cupp` among the annotators not run on a cluster when a job did not ask for it.
- not done: nothing in the launcher sends `cupp: true`, so a web user cannot ask for it yet (only an API client can).

## Task

1. `web/src/services/api.ts`: `cupp?: boolean` in the job options (with the comment the PARAS option has) and, in the
   availability record the launcher reads, `cupp: { ready: boolean; errors: string[] }`.
2. The server's availability endpoint (`pipeline_runner`'s function that returns PARAS's and CHAMOIS's readiness):
   `check_tool_health("cupp")` (the installation and this platform's binary; nothing runs but `cupp --version`).
3. `web/src/pages/HomePage.tsx`: a box in the BGC Annotate options, unticked by default, with the PARAS box's structure
   (`fieldset`/heading, `label htmlFor`, `aria-describedby` status, the ready / not ready / could not check texts), worded
   from §24: "Add CUPP groups for the CAZymes (CUPP 4.0.0, runs locally, sends nothing anywhere; about 40 s and 11 GB of
   memory)"; ticked and not ready, the start refuses with the pre-flight's first error, as PARAS does. Measure the
   launcher's options column at 390 and 320 px first: the parked backlog notes the boxes are already crowded there.
4. `frontendGuidelines.test.mjs`: extend the opt-in box checks (label, `type`, focus ring pair, dual-theme text classes,
   the box sends a boolean and only when ticked) to the new box; `npm --prefix web test` and `npm --prefix web run build`.
5. Render the launcher in headless Chrome, light and dark, 1280 and 390 px (and 320 px), ticked and unticked, ready and
   not ready, and report what moved.
6. Docs: README's web job paragraph and `docs/bgc_annotate.md` §24 item 5 ("the launcher has no box for it yet").

Commit: `feat(web): the launcher's opt-in CUPP box`

## Outcome

Done on `t394-launcher-box-for-cupp` (off `origin/main` 03395c26).

- **Server** (`server/pipeline_runner.py`): `launcher_tool_availability()` adds `cupp: {ready, errors}` from
  `check_tool_health("cupp")`, the job pre-flight's own check (`cupp.check_cupp_health`: the installation, every file at its
  pinned size, this platform's binary answering `cupp --version`, the only thing it runs). `GET /api/tools/availability`
  passes it through unchanged (it is cached 30 s like the others). The request side was T339's (`cupp` JSON boolean, 400
  otherwise); nothing in `app.py` changed.
- **Web**: `services/api.ts` (`cupp?: boolean` in the job options, `cupp` in `LauncherToolAvailability`),
  `utils/availabilityReasons.ts` (the first-sentence shortening when the server banner explains the server, like the other
  tools), `pages/HomePage.tsx`: a `section` after BGC Annotate's InterProScan/SMIPS status and before Chemical Structure's
  PARAS option (pipeline order), the PARAS box's structure (`h4`, `label htmlFor`, `aria-describedby` status with
  `role="status"`, `shrink-0` on the checkbox, ring pair, `accent-cyan-700 dark:accent-cyan-500`), unticked by default and
  unticked again by *Defaults* and by *Replace Input Genome*, sent as `cupp: true` only when ticked, ticked and not ready
  blocks *Start Pipeline* with the pre-flight's first error and `funsuite setup --tools cupp`. The readiness is the server's
  record only: the browser infers nothing about the platform (a test scans for `navigator.platform`).
- **Tests**: `frontendGuidelines.test.mjs` has a new block (`CUPP is opt-in in the launcher ...`, 29 mutants: the default, the
  checkbox, ring, accent, `shrink-0`, label size and words, status colour pairs and 12.33 px floor, the four states, both
  resets, the boolean sent only when ticked, no location, the blocker, the shortening, the server's own check, the placement
  between the two sections); the CHAMOIS reset-order regex lets `setCupp(false)` follow PARAS's, and the first-sentence
  fixture carries `cupp`. `tests/test_server.py`: the availability record carries `cupp`, built from `check_tool_health("cupp")`.
- **Docs**: README's web job paragraphs and `docs/bgc_annotate.md` section 24 item 5 and the opt-in table (the "no box yet"
  sentences are gone).
- **Rendered** (scratch `$SCRATCH/T394`, port 8394, the worktree's code; the real server's records: CUPP installed =
  `FUNSUITE_CUPP_DIR` at T339's scratch installation, ready; not installed = the host's absent `third_party/cupp`, not ready
  with `CUPP is not installed (...). Run 'funsuite setup --tools cupp'`): no sideways scroll at 1280 / 390 / 320 px
  (`scrollWidth == clientWidth` in all 12 states), the checkbox stays 16 x 16 px at every width, its label is 24 px tall at
  1280 and taller when it wraps, every status paragraph is 12.33 px, status text contrast 7.3:1 (ready, light) to 13.2:1
  (dark) and 6.0:1 for the rose "not ready" line on slate-50 (min over the dark canvas's two gradient stops), the keyboard
  ring is cyan-700 / cyan-400, the checked accent cyan-700 / cyan-500. Request bodies (availability stubbed so only CUPP could
  block, `Start` answered by the script): unticked sends no `cupp` key (also when CUPP is not installed: an unticked box
  never blocks), ticked sends `"cupp": true`, ticked and not installed disables Start, names CUPP and sends nothing; a failed
  availability request says "Could not check ..." and does not block. A/B against the base build on the same server state
  (185 elements outside the box, 6 theme/width states): 142 identical, 38 moved down by exactly the box's height plus the
  12 px gap (156.8 px at 1280 px with the not-ready line, 372.3 px at 390 px, 426.1 px at 320 px; same x, width, height),
  5 containers grew by the same amount, 0 other change.
- **The launcher checkbox squeeze (parked backlog item 4) is real and pre-dates this card**: the CHAMOIS and Deep-PK
  checkboxes are 13 x 16 px at 390 and 320 px (a long label squeezes a flex item with no `shrink-0`); the PARAS and CUPP
  boxes keep 16 px. Left as it was (card T405).
- Not done, on purpose: the launcher's STEP_OVERVIEW text and the About page's BGC Annotate card do not mention the opt-in
  CUPP (both are long strings other cards of the stack edit and a test pins one of them: a merge-conflict magnet, and the box
  carries its own words).
