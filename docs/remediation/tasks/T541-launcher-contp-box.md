# T541 · The web launcher gets a ConTP box (a web job can leave the default-on ConTP annotator out)

**Status:** done (t209-t208-t541-web-track-touch-names-contp-box, this commit; rendered in headless Chrome 157 at 1280, 390 and 320 px in both themes with ConTP ready (availability answer patched) and not ready (the server's own answer), the request body read with the launch intercepted; NO real job was run, so `metadata.parameters.bgc_annotate.contp.requested` is not re-measured here, the server's unit tests already pin it)

**Feature:** web launcher (`web/src/pages/HomePage.tsx`) · BGC Annotate's `contp` annotator (T540) · split off from T540

Web · effort S · depends on: T540 · spec `docs/bgc_annotate.md` §30 · data dictionary §1.C (`metadata.parameters.bgc_annotate.contp`)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` (the T497 HIT-EC box and the T405/T408 launcher checkbox rules), the spec section
it names and the files under **Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main
checkout; set this file's `**Status:**` line.

## Why this card exists

T540 made ConTP 1.0.0 a default annotator of BGC Annotate (the user's answers of 2026-10-29, board decision 64 (b)). The CLI has `--no-contp`,
Snakemake has `bgc_annotate.contp.enabled: false`, and the server takes a web job's JSON boolean `contp` (default `true`) and reports ConTP's
availability, but the launcher has no box for it. So a web job always asks for ConTP. On a server where `funsuite setup --tools contp` was not run, or
whose user does not accept ConTP's non-commercial licence, the job fails its pre-flight and the page offers no way out but the command line.

## Task

1. Add a "Vote for transporters with ConTP" box to the BGC Annotate options of `HomePage.tsx`, ticked by default, exactly as T497 built the HIT-EC
   box (`hitec` state, the availability message naming the pre-flight's first error and the box to untick, `contp: false` sent only when unticked).
   Say in the box's help line that ConTP is under a non-commercial licence, in the words of `NOTICE`.
2. Keep the T405/T408 rules (`w-4 h-4 shrink-0` on the checkbox, `min-h-6 py-0.5` on the label row) and the focus ring pair; extend
   `frontendGuidelines.test.mjs` the way T497 did for HIT-EC (the box, its default, the payload key, the availability message), with mutants.
3. Docs: README's launcher paragraph and the spec §30 sentence that says a web job has no box.

## Verify

```bash
npm --prefix web test
npm --prefix web run build
```

Render the launcher at 1280, 390 and 320 px in both themes with the server reporting ConTP ready and not ready (headless Chrome, see the
host notes), and send one job with the box unticked: its `metadata.parameters.bgc_annotate.contp.requested` must be `false`.

## Files

`web/src/pages/HomePage.tsx`, `web/src/services/api.ts` (only if the payload type needs it), `web/src/tests/frontendGuidelines.test.mjs`, `README.md`,
`docs/bgc_annotate.md` §30.

## Outcome

The launcher's BGC Annotate options have a *Vote for transporters with ConTP* box (`HomePage.tsx`, after the HIT-EC box, the same pattern: `contp` state ticked by default, a `contp-status` line with the licence in the words
of `NOTICE`, what a ticked box does (one vote that sets no level and creates no role) and what an unticked one leaves out, and the server's readiness from `availability.contp`; a ticked box that cannot run blocks the launch naming
`funsuite setup --tools contp` and the box to untick; `contp: false` is sent only when unticked; the Defaults button and a replaced genome tick it again). The box keeps T405/T408's `w-4 h-4 shrink-0` and `min-h-6 py-0.5` and the
focus ring pair. Measured: box 16 x 16 px, checked, label row 24 px at 1280 px, min text 12.33 px, no sideways page scroll, 0 console errors in the 12 renders; ticked and not ready: the blocker is shown and Start is disabled;
unticked: no blocker and the request carries `contp: false`; ticked again: no `contp` key; the home page's own height is the base's (the box is part of the staged launcher, not of the home page). Docs: README, `docs/bgc_annotate.md`
§30, `docs/data_dictionary.md` §1.C, CLAUDE.md. Not run: a real web job with the box unticked.

## Board review (2026-11-04)

The server and the types are ready (`contp` defaults to true); the launcher has no box. T630 made the home page fit one screen: check `homePage.test.mjs`'s height test with the new box. The batch sends `contp: true`, so it is not affected.
