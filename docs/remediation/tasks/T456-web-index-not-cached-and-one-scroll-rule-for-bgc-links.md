# T456 · The web: `index.html` is never served from a stale cache, and a link to a BGC lands at one place

**Status:** done (t456-web-index-cache-and-bgc-link-scroll, this commit; unit tests, web tests, build and a headless-Chrome A/B against the base at 1280 and 390 px, light and dark; the keyboard focus after a landing and a Ctrl-click on the profile link were not probed live, the latter only by a fake-window unit test; the strip's other routes keep the offset: T734, a decision)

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

**1. `index.html` is never kept (`server/app.py`).** Vite emits `index.html` (1.4 KB) under a fixed name, pointing at `assets/index-<hash>.js` and `.css` and `favicon.svg`. The stdlib handler sent it with `Last-Modified`
and no `Cache-Control`, so a browser reused it heuristically (10 % of the file's age). `FunSuiteServerHandler.send_head` now sets `INDEX_CACHE_CONTROL = "no-store"` for every `index.html` it is about to send (the root, `/index.html`
with or without a query, the SPA fallback, a directory index; GET and HEAD) and `end_headers` writes it for that response only. Hashed assets, `favicon.svg`, JSON, errors and 404s carry no new header. **Why `no-store`, not `no-cache`:**
the stdlib validates by modification time alone (no `ETag`), so a revalidation answers 304 for an `index.html` replaced by a copy with an older date (an `rsync -a` of a `dist/`), which is the stale page again; the file is 1.4 KB on the
loopback. **Measured in headless Chrome 157 with its cache on**, `index.html` dated 2026-10-01, three visits: the base server received ONE request (visits 2 and 3 `fromDiskCache: true`, no `Cache-Control`), this branch three
(`Cache-Control: no-store`). No CORS header; the Host guard still refuses `Host: evil.example` on `/` and `HEAD /index.html`; a foreign `Origin` on a POST is still 403. `tests/test_server_index_cache.py` (13 tests, 0.4 s, the
shipped `FunSuiteHTTPServer`, one kept HTTP/1.1 connection for the one-response-only rule; 5 mutants all caught).

**2. A link to a BGC lands at one place (`web/src/utils/openBgc.ts`).** Read first (T629 and T630 had rewritten the pages): five pages link to `#/bgcs/<id>` through a handler of their own (`ExplorerPage`, `DashboardPage`, `DiscoveryPage`,
`NetworkPage`, `BgcAnnotatePage`; only the last scrolled), plus Prev / Next BGC and the track's Left / Right keys in `VisualizerPage`, the navigation strip's BGC Visualizer tab (a template `#/bgcs/${selectedBgcId}`) and one real `<a href>`
(`CuratedCompoundProfiles`, Bioactivity tab to Chemical Structure tab). The card names four link sources; the GCF network's drawer is a fifth. **The rule, decided (`bgcLanding`, pure):** from any page that is not a BGC page, and from a
BGC page to a TAB of the same cluster, the window lands at the top whatever tab the route names (a tab is where the page opens, not a place inside it, and the old page's offset means nothing on a different page or tab); from a BGC page
to ANOTHER cluster (Prev / Next BGC, the keys, which keep the tab the person is on) it stays where it is, because the person reads the same layout with other data and a jump would take the track out of view at every key press (the card's
"unless the route names a tab whose content the person was reading" is this case: a route with no tab, opened from a BGC page); to the same cluster with no tab named nothing changes. Only a click comes through the helper, so the browser's
Back and Forward keep restoring the offset. `openBgc(deps, id, tab?)` reads the route being left before `navigate` changes it, selects the cluster, navigates and scrolls (`window.scrollTo({ top: 0, left: 0, behavior: 'instant' })`);
`bgcOpener(navigate, setSelectedBgcId)` is a plain call (no hook: it sits above the early returns, error #310); `bgcLinkProps(id, tab)` is the `href` and `onClick` of a real link (a modified click or a middle click moves nothing).
`bgcRoute` and `window.scrollTo` now have one caller each. `Navbar`'s active-tab test reads the route with `parseBgcRoute` instead of `startsWith('#/bgcs/')`.

**Tests.** `openBgc.test.mjs` (26 tests: a hand-written table of 24 route cases, a property over the 17 routes of the other pages and every tab, a fake page for the call order, the browser path with a fake window, the callers, and 24 mutants of the
module, all caught). `frontendGuidelines.test.mjs` (T456 block, 9 tests): a TypeScript-compiler scan of every source of the app that fails a use of `bgcRoute` or `BGC_ROUTE_PREFIX`, a string or template beginning with `#/bgcs/`, or a scroll of the
window (`window.scrollTo`, `scroll`, `scrollBy`, a bare `scrollTo`, `document.documentElement.scrollTop`, ...) outside the helper, passing `parseBgcRoute`, an element's own scroll (`scroller.scrollTo({ left })`, a log's `scrollTop`) and the
Explorer's route; a wiring check of every page; 12 real-source mutants and 3 of the helper (the old hand-written handler put back in each page, a `window.scrollTo` in BGC Annotate's, the old Navbar template, a typed anchor, an inline handler; in the helper, a second scroll, a typed address and a smooth scroll). The T351 and T604 pins that spelled the old `navigate(bgcRoute(...))` / `window.scrollTo` text were updated to the helper's.

**Render check** (headless Chrome 157, a real 9-BGC NC_007199.1 tree made of the real records of `miningStates` `full`, `annotateStates` `normal` and `chemicalStructure` `paras`, with the real `curatedChemistry` BGC_008 profile for the
link; the branch served beside a `git archive`-equivalent worktree of the base 6ea856a0; real mouse clicks on each link after scrolling it to the middle of a 600 px (1280) or 700 px (390) window; both servers' dist built by `vite build`):

| page, link | base: window after the click, 1280 / 390 px | branch |
| --- | --- | --- |
| Explorer, last row | 1,050 / 1,469 px | 0 / 0 |
| Dashboard, last top hit | 875 / 1,541 px | 0 / 0 |
| Chemical Structure (Discovery), gallery card | 459 / 782 px | 0 / 0 |
| GCF Network, node then drawer button | 616 / 934 px | 0 / 0 |
| BGC Annotate, last row | 0 / 0 | 0 / 0 |
| navigation strip, BGC Visualizer tab (from the Explorer) | 958 / 1,473 px | 0 / 0 |
| Bioactivity tab, link to the Chemical Structure tab | 879 / 1,615 px | 0 / 0 (Structure tab opens) |
| Prev / Next BGC button, and the track's Right key | unchanged (117 / 346 px, then 203 / 426) | unchanged, same clusters reached |

Identical in light and dark (the theme changes no geometry). The screenshot of the Explorer's last row at 390 px dark shows the base inside the Step 1 tab's table and the branch at the page's head.

**Gates.** `ruff check src workflow tests` 0 findings. `python -m pytest -m "not integration" -q -p no:cacheprovider`: 10,144 passed up to `tests/test_starbase_batch.py` (run with `-x`), then the remaining 34 files 2,332 passed and 2 failed, the Ctrl-C tests of
`test_starbase_batch.py` that fail under parallel load (the known flake; the whole file passes alone, 43 of 43). `-k "server and cache"` 19 passed. `npm --prefix web test` 2,944 tests, 2,926 pass, 0 fail, 18 skipped (as on the base); `npm --prefix web run build` clean.
No workflow file changed. T734 (todo) holds what this card left: the navigation strip's other tabs keep the scroll offset.
