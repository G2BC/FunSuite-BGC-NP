# T394 · Web: the launcher's opt-in CUPP box and its availability

**Status:** todo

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
