# T302 · Web: an unreadable sample's reason wraps inside its button at 390 and 320 px

**Status:** done (t302-unreadable-sample-reason-fits-its-button, this commit; measured in headless Chrome 155 base vs branch at 1280 / 390 / 320 px, light and dark, mobile emulation on and off: 40 of 40 states of the four lists overflowed on the base, 0 of 50 on the branch, 0 of 771 boxes moved at 1280 px; `npm --prefix web test` 1128 pass, 0 fail, 18 skipped, `npm --prefix web run build` clean; the keyboard focus ring and the dark-theme contrast were not re-measured, no class of either changed)

**Feature:** Five steps (found while running T252; the defect is older, T116)

Web · effort S · depends on: nothing (T253 may take it, it touches the same pages) · spec: CLAUDE.md "Pages must fit 390 and
320 px with no sideways page scroll (T124)", T171's rule for recorded text (`[overflow-wrap:anywhere]`)

## Why this card exists (measured on 2026-10-19, branch `t252-five-steps-persisted-names-by-function`)

`GET /api/samples` lists a sample whose consolidated JSON cannot be read with `unreadable: true` and the reason in
`error` (T116), and five pages print it inside the sample's button: `DashboardPage.tsx`, `DiscoveryPage.tsx`,
`ExplorerPage.tsx`, `GcfNetworkGraph.tsx` (`(unreadable: {s.error})`) and, in markup of its own that was not measured,
`HomePage.tsx`. The first four's button is
`inline-flex` and the reason's `<span>` is `break-words` (`overflow-wrap: break-word`), which does not lower a flex
item's min-content width, so a reason that holds a long unbroken token sets the button's width. The server's reason for
an unreadable file is Python's `OSError` text, which holds the absolute path of the file:

| Probe (headless Chrome 155, `#/dashboard`, no dataset loaded) | 390 px | 320 px |
| --- | --- | --- |
| a sample whose `consolidated/fungi_bgc_consolidated.json` is `chmod 000` (`PermissionError: [Errno 13] Permission denied: '/private/tmp/.../consolidated/fungi_bgc_consolidated.json'`) | page 569 px wide; the button spans x = -185 to 569 | page 534 px wide; x = -220 to 534 |

T252 met the same thing with its first wording of the pre-five-step message (which named the tree's absolute path) and
gave the sample list the sentence alone (`step_reports.pre_five_step_problem(..., detail=False)`); that row now fits
(x = 16 to 368 at 390 px, 16 to 298 at 320 px), but any other reason with a path still widens the page.

## Task card

Files: the five pages above, `web/src/tests/frontendGuidelines.test.mjs` (pin the classes).

Do: give the reason's `<span>` `[overflow-wrap:anywhere]` and `min-w-0`, and the button `max-w-full` (T171, T205
rules for recorded text); keep the 1280 px layout unchanged (compare the bounding rectangles with the base). Measure with
a sample whose consolidated JSON is unreadable (`chmod 000`) at 1280, 390 and 320 px, light and dark.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web): an unreadable sample's reason breaks inside its button`

## Outcome

The card's prescription (`[overflow-wrap:anywhere]` + `min-w-0` on the reason, `max-w-full` on the button) fixes the page width but, measured, leaves
two defects of its own, so the repair is a little larger. Files: `DashboardPage.tsx`, `DiscoveryPage.tsx`, `ExplorerPage.tsx`,
`components/network/GcfNetworkGraph.tsx` (the same edit in each), `web/src/tests/frontendGuidelines.test.mjs` (one new block, after T247's). `HomePage.tsx` is
unchanged: its "Completed Runs" row (a `w-full` button, a `min-w-0` holder, `break-words`) was measured and already fits.

**What was wrong (base, a results root with a `chmod 000` sample, one with an 89-character name, a JSON array, a truncated JSON).** The reason of an unreadable
file is Python's `OSError` text, which holds the file's absolute path (190 to 250 characters, no break opportunity), and the reason's `break-words` does not lower
a flex item's minimum width. 40 of the 40 states of `#/dashboard`, `#/discovery`, `#/bgcs` and `#/gcf-network` (10 configurations each) were wider than the window,
at 1280 px as well: `scrollWidth` 1598 (client 1274) at 1280, 1153 at 390, 1156 at 390 mobile, 1118 at 320, 1121 at 320 mobile; 72 of the 200 buttons measured
were partly outside the viewport (the long-name button ran from x = -769 to 1153 at 390 px).

**The repair.**
- The button is `max-w-full`; the reason is `min-w-0 [overflow-wrap:anywhere]` (T171 / T205).
- The id and the organism are `max-w-full break-words`, deliberately NOT `min-w-0` / anywhere: the card's own prescription, applied to them too, let the long
  reason's shrink squeeze a short id (`perm_denied`) to one character a line (seen in the first render, measured). `break-words` keeps the whole word as its
  minimum width, so an id breaks only when it alone is wider than the row (`max-w-full`). This is the one place the T171 "a name takes `[overflow-wrap:anywhere]`"
  rule is not applied, and why.
- In one nowrap row the reason's column was 140 px wide at 320 px (about ten lines for a path), so an UNREADABLE sample's button is `flex-wrap`
  (`${s.unreadable ? ' flex-wrap' : ''}`: a readable sample's button is not wrapped) and the reason and its arrow are one group (`inline-flex max-w-full`) that
  drops under the id when it does not fit beside it: the reason gets the button's whole width and the arrow stays at its right.

**Measured, base vs branch (headless Chrome 155, ports 8302 / 8312 / 8322 / 8332, scratch results, never 8080).**
- Long reasons: base 40 of 50 states over (Home fits: 0 of 10), branch 0 of 50; 200 of 200 buttons inside the viewport and every line of every reason inside its
  button (the base: 128 of 200).
- Short reasons plus a readable sample, 1280 px: 0 of 771 leaf boxes and buttons moved (light and dark, four pages and Home). At 390 and 320 px only an unreadable
  sample's button changes (its reason now has a line of its own) and what sits below it; the readable sample's button (size and the offsets of its id, organism and
  arrow) is identical in 50 of 50 states.
- Not re-measured: the focus ring and the contrast (no colour, ring or border class changed; the unreadable reason keeps `text-rose-800 dark:text-rose-300`).

**Pinned** by `frontendGuidelines.test.mjs` (T302): a TypeScript-compiler scan of the sample button of each list (the four lists and Home's own rules), 16 mutants per list
plus a base-shaped markup, and 4 for Home (the base-shaped markup fails four rules at once; the wrap made unconditional, conditional on another flag or missing; the reason `break-words` or
`truncate`; the group lost or without `max-w-full`; the id given `min-w-0` / anywhere or without `max-w-full`; an organism without `max-w-full`; `overflow-hidden`
on the button; Home's `w-full`, `min-w-0` holder or `break-words` removed, or `truncate` added to its reason). The block fails on the base sources.

Not done, left alone: the five lists are four copies of one button (and Home's own); one shared component would hold the rule once, but the T116 scan reads each page's
source and the card named the pages, so it is a proposal, not part of this card. Home's long reason sits in a `max-h-32` scroller of the launcher (a 391 px
button at 320 px is reached by scrolling the list): unchanged, T408 is working in that file.
