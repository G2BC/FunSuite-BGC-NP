# T170 · Web: a keyboard-focused element is left under the sticky header (WCAG 2.2 SC 2.4.11 Focus Not Obscured), found by the T154 render check

Phase 4 · effort S · depends on: T154 (the header is 110 px high below 768 px and static in a window under 500 px high; `Navbar.tsx`, `index.css`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T154 done)

The header is `sticky top-0` (from T154 only while the window is more than 500 px high). The browser scrolls a focused element into view "nearest", so pressing Shift+Tab up a page leaves the element at the very top edge of the viewport, under the header. WCAG 2.2 SC 2.4.11 (AA) says a focused component must not be entirely hidden by author-created content. Measured in headless Chrome 154 (mobile emulation, 390 x 844, a scratch copy of `~/funsuite-demo/results-full/NC_007199.1`; focus put on the last control of the page, then 60 real Shift+Tab key presses; "obscured" = the element's top is above the header's bottom and it is not in the header):

| Page | Base (`16cafcc`, header 199 px) | T154 (header 110 px) |
|---|---|---|
| `#/bgcs/BGC_003_NC_007199.1` | 16 of 60 stops | 14 of 60 |
| `#/step4` | 7 of 60 | 5 of 60 |
| `#/bgcs` (the explorer) | 19 of 60 | 11 of 60 |

For example `Export` at y = 94..124 under a 110 px header, `Inspect BGC_004` at y = 90..120. `index.css` sets no `scroll-padding-top` and no component sets `scroll-mt-*`.

## Task card

**T170 · The sticky header never covers the control that has the keyboard focus** — S · spec —

Files: `web/src/index.css` (or `web/src/components/layout/Navbar.tsx`), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce on the base build with the probe above (a real `Input.dispatchKeyEvent` Tab with `modifiers: 8`).
2. Give the page a `scroll-padding-top` that is the header's height plus a small gap. The header's height is 110 px below 768 px, 155 to 211 px from 768 px (a running job adds 22 px at 1024 px and 34 px at 768 px) and 125 px at 320 px with a classic scrollbar and a running job: either one CSS variable written by a `ResizeObserver` on the `<header>` (`html { scroll-padding-top: calc(var(--header-height, 0px) + 0.5rem) }`, 0 while the header is `static`), or fixed values per breakpoint that cover the tallest case. Check that the skip link (`#main-content`) and the hash routes still land correctly.
3. Re-run the probe on the three pages above at 390 and 320 px (mobile on and off), at 768 and at 1280 px: 0 obscured stops; bounding rects of every element at scroll 0 unchanged against the base build (the padding only changes where a scroll stops).
4. A source test: `index.css` declares the `scroll-padding-top`, and no component hides it.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8170 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the probe reports 0 obscured stops on the three pages at the widths above, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): scroll padding keeps a focused control out from under the sticky header`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
