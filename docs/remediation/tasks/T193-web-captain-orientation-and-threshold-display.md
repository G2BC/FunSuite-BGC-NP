# T193 · Web: show whether the candidate captain is on the same strand as the BGC, and the distance threshold that applied (user request after the demo, 2026-10-06)

Phase 5 · effort M · depends on: T192 (the `CaptainProximity` strand fields and `metadata.parameters.captain_max_distance_bp`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) and the frontend paragraphs of `CLAUDE.md` apply to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: the running frontend never shows mock data (verification data lives in tests and scratch copies only); anything marked *unverified* is measured, never guessed; any value not produced by a tool says what produced it.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-06, origin/main `5f18d65`; T192 adds the fields)

The user, after the demo: "Must show on the interface if the captain is oriented in the same strand direction of the BGC (more chance to be a real starship)", with the captain distance now limited by a configurable threshold (default 1000 bp).

After T192 each `bgc.mobilome.nearest_captain` (a `CaptainProximity`) also carries `captain_strand` (`1`/`-1`/`null`), `bgc_strand` (`1`/`-1`/`null`), `bgc_strand_basis` (`core_genes`, `all_genes`, `mixed`, `not_recorded`) and `strand_relation` (`same`, `opposite`, `undetermined`), and a BGC with no captain within the threshold has `nearest_captain: null`; the threshold is `metadata.parameters.captain_max_distance_bp` of the report. An older report has none of the new fields. Today the interface shows the captain's distance and side only, always under the badge "FunSuite heuristic: distance only", and an empty "no captain" state that does not say a threshold produced it.

Where a candidate captain is shown today (grep `nearest_captain` and `NearestCaptainCell` in `web/src`): `components/common/NearestCaptainCell.tsx` (the dashboard top-hits table and the BGC Explorer table column "Nearest candidate captain"), `components/inspector/MobilomeDeepDive.tsx` (the inspector's starfish Mobilome tab), and Track 2 of `components/visualizer/GenomicTrackCanvas.tsx` (captain markers and the `nearest` prop). `StarfishCaptain` markers already carry the captain's own strand.

## Task card

**T193 · Show the strand relation and the threshold wherever the nearest captain is shown** — M · spec —

Files (expected): `web/src/utils/captainOrientation.ts` (new, pure wording and tone: no React), `web/src/components/common/NearestCaptainCell.tsx`, a small shared presentational component for the orientation chip (new, in `components/common/`), `web/src/components/inspector/MobilomeDeepDive.tsx`, `web/src/components/visualizer/GenomicTrackCanvas.tsx` (the captain marker's accessible text / popover only), `web/src/tests/captainOrientation.test.mjs` (new), `web/src/tests/frontendGuidelines.test.mjs`, `docs/data_dictionary.md` (the "In the web ..." paragraph), `README.md`, `CLAUDE.md`.

Do:
1. **Pure wording first** (`utils/captainOrientation.ts`, tested with `node:test` and no browser): from a `CaptainProximity | null`, the report's `captain_max_distance_bp` (may be absent in an older report) and nothing else, return the texts and the tone of: `same` ("Same strand as the BGC", an arrow glyph pair that does not depend on colour), `opposite` ("Opposite strand to the BGC"), `undetermined` ("BGC strand not determinable" with the basis in words: mixed core-gene strands, or no recorded strand), and an older report without the field ("Orientation not recorded in this report", never read as undetermined or as same). State the captain's strand and the BGC's strand in words with the basis ("BGC strand taken from its core genes" / "from all its genes"). Add the cautious reading the user asked for as a heuristic line, never a verdict: "Same orientation is what cargo of a Starship would show; this is a FunSuite heuristic on one genome, not a Starship call." Do not write "Starship-linked", a probability, or "more likely" as a number. The empty state when `nearest_captain` is null and starfish ran: "No candidate captain within N bp of this BGC" with N from the report's parameter (`N` formatted as the app formats bp; if the parameter is absent, "No candidate captain within the run's distance threshold"), distinct from "starfish was not run" and from "starfish found no captain on this contig" only if the data can tell them apart (check what the report records; do not guess).
2. **One component** for the chip, used by every place: text always visible (never colour alone), `type="button"` where interactive, 12.33 px floor, both themes at 4.5:1 for text and 3:1 for the glyph and border (`AGENTS.md`; mind the T162 / T172 palettes in `CLAUDE.md`), no `opacity-*` to draw a state (T157). `same` may use the cyan family the page already uses for a positive cue; `opposite` and `undetermined` use neutral slate with a different glyph and text, so the three differ without colour.
3. **Wire it into the three places.** The table cell shows distance, side and the chip in one compact form that still fits at 390 and 320 px (`flex-wrap`, no `shrink-0` on a wrapping row, T171) and keeps its sort behaviour; the Mobilome tab shows the full wording (strands, basis, the heuristic line, the threshold); Track 2's captain marker names the relation in its `aria-label` / popover text (the marker is a `role="img"` today: keep it one tab stop per figure, T125). The badge "FunSuite heuristic: distance only" becomes "FunSuite heuristic: distance and strand" wherever the strand is shown, and stays a heuristic badge everywhere.
4. **Tests.** The pure wording and the empty state (including an older report with none of the new fields, a null `captain_strand`, mixed, not recorded, a threshold of 0 and of 1000) in `captainOrientation.test.mjs`; `frontendGuidelines.test.mjs` pins that every component that reads `nearest_captain` also reads the relation through the shared helper (a scan with a mutant that removes it fails), that "Starship-linked" appears nowhere, and that the three texts differ without colour. Run `npm --prefix web test` with `FUNSUITE_CONSOLIDATED_JSON` on a real report copy too (the base counts are 481 pass with it, 464 + 17 skip without: check them on the base).
5. **Render check** in headless Chrome (recipe: memory `headless-chrome-app-check.md`) on a scratch copy of a demo report that has captains (`~/funsuite-demo/results-full/NC_007199.1`; run T192's `funsuite consolidate` on the copy so the new fields exist; if no BGC of the demo has a captain within 1000 bp, make a verification-only variant with SYNTHETIC captains in scratch, as T178 and T184 did, say so in the report, and never bundle it): the three states and the empty state at 1280, 390 and 320 px, light and dark, `documentElement.scrollWidth <= clientWidth`, measured contrast of the chip, and a base-versus-branch bounding-rect comparison of the unaffected pages (0 moved). Serve on a port other than 8080 (the user's `funsuite serve` runs there: never touch it), stop every server and Chrome you start by PID.
6. **Docs:** `docs/data_dictionary.md` (the paragraph that says the badge is "distance only" and that lists where the captain is shown), `README.md`, `CLAUDE.md` (a sentence in the frontend paragraph naming the helper and the rule that wording is by what the producer recorded, T125).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
RESULTS=$(mktemp -d); cp -R ~/funsuite-demo/results-full/NC_007199.1 "$RESULTS"/    # then re-run T192's consolidate on the copy
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8193 --no-browser
# open http://127.0.0.1:8193/#/bgcs and a BGC page, Mobilome tab; 390 px and 320 px, light and dark
```

Done when: every place that shows the nearest captain shows its strand relation (or says the report does not record it), the empty state names the threshold, no wording claims a Starship call, the pure rules are covered by tests, the frontend tests and build pass, and the render check is done with its numbers (or says it was not).

Commit: `feat(web): show whether the candidate captain is on the BGC's strand and the distance threshold that applied`

## Reporting

End with: the `Verify` output (honest, including failures), the render numbers, the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`. Do not edit `AGENTS.md`.
