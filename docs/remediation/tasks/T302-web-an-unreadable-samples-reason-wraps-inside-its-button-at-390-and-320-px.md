# T302 · Web: an unreadable sample's reason wraps inside its button at 390 and 320 px

**Status:** todo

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

(empty until the card is run)
