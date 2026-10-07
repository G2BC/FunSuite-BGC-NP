# T224 · Web: the PNG export of one sheet has two variants in its header band, whichever the window (found in T202)

**Status:** todo

**Feature:** Figure export

Phase 4 · effort S · depends on: T202 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in this file (`**Status:**` under the title; never in `docs/remediation/README.md`).

## Why this card exists (state on 2026-10-07, after T202)

`exportPng` (`web/src/utils/exportUtils.ts`) rasterises the sheet's SVG text through an `<img>` and a 4x canvas. The SVG is byte for byte the same from every window since T202, but the PNG of one SVG is not always the same file. Measured (headless Chrome 154, web fonts blocked, the genomic track of `BGC_003` at 1280 px, the demo variant `NC_007199.1c`): on the T200 base, 28 exports in three Chrome processes gave 2 PNGs per distinct SVG (one SVG, two PNGs: 5,309 pixels of 16,630,272 differ, the largest channel difference 125 of 255; the scatter 1,417 pixels, the network 2,958), all of them in the header band, rows 165 to 248 of the 4x image, that is the sheet's title text at y 41 to 62; six PNG exports in ONE page are identical, four loads in a freshly started Chrome are identical, a Chrome started earlier produced the other variant for the same SVG, and the 28 captures of the same state in T202's final matrix (the same three Chromes, run in parallel) were all one file, and a later run of 32 exports of the final code gave the other variant for 3 of them (all the network's, the same 2,958 pixels, largest difference 85, rows 165 to 248), so there are exactly two variants per figure, which one a load gets is intermittent, and it is not a function of the window, the theme or the pixel ratio. Only the header text varies (the figure below it is the same pixels), which points at the rasterisation of the title and subtitle glyphs in the SVG-as-image (the sheet's own `font-family: Inter, ui-sans-serif, system-ui...`, which resolves to a system font when Inter is not loaded) and not at the figure. Not investigated: whether a page with the web fonts loaded is reproducible, and whether the cause is the font fallback, the glyph cache or the load of the machine.

## Task card

**T224 · Find out why the same sheet rasterises its header differently and make the PNG reproducible, or say it cannot be** — S · spec —

Files: `web/src/utils/exportUtils.ts` (`exportPng`, `HEADER_FONTS`, the sheet's `style` element), `web/src/tests/exportSheet.test.mjs`.

Do:
1. Reproduce on the base: export the same sheet to PNG in several fresh Chrome processes, with the web fonts loaded and blocked, and diff the pixels (the header band only, per process).
2. Find the cause (font fallback of `Inter`, text anti-aliasing mode of an SVG image, image decode timing) and, if the sheet's own markup can remove it (an explicit font stack that resolves to the same face, `text-rendering`, drawing the header to the canvas with `fillText` instead of through the SVG image), do that and measure the PNG across processes.
3. If it cannot be controlled from the page, write that here with the measurement and leave the PNG as it is.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8224 --no-browser   # RESULTS = a copy of the demo results; Export > PNG on #/bgcs/<id>
```

Done when: the PNG of one sheet is the same file in every Chrome process the check was run in, or this card says why it cannot be.

Commit: `fix(web): the PNG export rasterises the sheet's header the same way in every browser process`
