# T456 · The web: `index.html` is never served from a stale cache, and a link to a BGC lands at one place

**Status:** todo (written in the board review of 2026-11-04, decision 77; the plan's uncarded T456)

**Feature:** Web server and routing

Python + web · effort S · depends on: none

## Why

1. After the update of 2026-10-22 a browser kept the old page and failed with "Cannot read properties of undefined (reading 'interproscan_ready')".
   `FunSuiteServerHandler.do_GET` (`server/app.py`, the "Static assets fallback for SPA" block) serves `index.html` through the stdlib's
   `SimpleHTTPRequestHandler` with no `Cache-Control`, so a browser may reuse it heuristically while the hashed assets it names have changed.
2. A route to a BGC lands in two ways (the plan's finding of 2026-10-28; check it first, T629 and T630 rewrote those pages since): BGC Annotate's
   table (T351) scrolls the window to the top, while the Explorer, Dashboard and Discovery links keep the scroll position, so a BGC page can open
   far down.

## Task

1. Send `Cache-Control: no-cache` for `index.html` (and the SPA fallback that serves it); keep the hashed assets cacheable. A unit test with a
   `FunSuiteHTTPServer` (every test server is built with this class, `CLAUDE.md`).
2. One helper for "open a BGC" (scroll to the top, unless the route names a tab whose content the person was reading: decide and write the rule),
   used by every link to `#/bgcs/<id>`; a scan in `frontendGuidelines.test.mjs` fails a second way.

## Verify

`python -m pytest -m "not integration" -q -k "server and cache"` · `npm --prefix web test` · `npm --prefix web run build`; a render check of the four
link sources at 1280 and 390 px (say if not done).

## Outcome

*Written by the session that runs this card.*
