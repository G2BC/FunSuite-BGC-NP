# T179 · Web: the "Skip to main content" link turns the hash route into `#main-content`, so the app shows the Home page instead of skipping to the content, found by T170's render check

Phase 4 · effort S · depends on: T170 (its skip-link check found it; the same on the base build) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, T170 done)

`App.tsx` renders `<a href="#main-content" className="skip-link">Skip to main content</a>` before the header, and the app routes by `window.location.hash` (`hashchange` sets `currentRoute`). Activating the skip link (Tab to it from the top of any page, press Enter) sets the hash to `#main-content`, which no route matches, so `renderRoute()` falls through to its last line and returns `<HomePage />`: the person who asked to skip the navigation is taken to the launcher. Measured in headless Chrome 154 (a scratch copy of `~/funsuite-demo/results-full/NC_007199.1`, 1280 x 900, light, a real `Input.dispatchKeyEvent` Tab then Enter on `#/bgcs`): after Enter `location.hash` is `#main-content`, `document.activeElement` is `main#main-content` and the first heading of `<main>` is the launcher's `FunSuite-BGC-NP`, the same on the base build and on T170's (`<main>` itself is focusable, `tabIndex={-1}`, so the skip link's target works; it is the route that changes). A user who reloads on `#main-content` also lands on Home.

WCAG 2.2 SC 2.4.1 Bypass Blocks (A) is met by the link existing and reaching `main`, not by replacing the page.

## Task card

**T179 · The skip link moves the focus to `<main>` and keeps the route** — S · spec —

Files: `web/src/App.tsx` (the skip link), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce on the base build: Tab (real key event) to the skip link on `#/bgcs`, Enter; the hash must stay `#/bgcs` and the focus must be on `main#main-content` after the fix.
2. Give the skip link an `onClick` that calls `preventDefault()` and `document.getElementById('main-content')?.focus()` (the page scrolls to `main` by itself, below the header by T170's `scroll-padding-top`), so the hash is not touched; keep `href="#main-content"` for the no-script case and the visible-on-focus style. Alternatively let `renderRoute()` ignore an unknown hash by keeping the previous route, but then a typo in the URL stops showing Home: prefer the click handler.
3. A source test: the skip link's `href` target is a route-less id (`main-content`), the click handler prevents the default and focuses that id, and `renderRoute()`'s fallback is untouched.
4. Render check: Enter on the skip link on `#/bgcs`, `#/step4`, `#/help` and a BGC page at 1280 and 390 px: `location.hash` unchanged, `document.activeElement.id === 'main-content'`, `main`'s top just below the header, no console error.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8179 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the render check reads as in item 4 and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): the skip link focuses the main region and keeps the current route`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
