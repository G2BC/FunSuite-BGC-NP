# T772a · A rules page in the app, and `RuleLink`

**Status:** done (t772a-rules-page-in-the-app, this commit, off origin/main 6f857f15; unit tier 13,579 passed and 2 failed (the two Ctrl-C tests of `test_starbase_batch.py`, which pass alone), ruff 0, `npm test` 3,516 passed and 0 failed (18 skipped, as on the base), `npm run build` ok; the page checked in headless Chrome on a scratch `funsuite view` (port 8097, stopped) at 1280, 390 and 320 px, light and dark; no Snakemake dry run: no workflow file or config key changed; nothing run with the real tools)

**Feature:** Web (rules page) + Server (documentation endpoint)

Web + server · effort M · depends on: nothing (T772b, after this card, replaces long rule text across the app with links to this page) · the user's review of 2026-11-08 (sample SSB001884.1) and his answer to the follow-up question

## The user's answer (2026-11-08)

Business rules are referenced on the pages by their documentation id, never with long text. **"A rules page in the app"**: the server serves `docs/features_and_rules.md` of its own version, and the app shows it at `#/rules`, scrolled to the rule; it works offline and always matches the code that made the results.

## What this card builds

1. **Server.** `GET /api/docs/features-and-rules` (`server/rules_document.py`, `FunSuiteServerHandler._handle_rules_document`): the text of `docs/features_and_rules.md` of the checkout the server runs from, `text/markdown; charset=utf-8`, with `X-FunSuite-Version`, `X-FunSuite-Commit` and `X-FunSuite-Dirty` read from `provenance`. No parameter: the path is built from the package's own location, the file must be a regular file whose real path (links followed) is inside that checkout's `docs/`, the read is capped at 2 MiB, and an installation without the docs answers `404` with one sentence. The Host guard applies; no CORS header.
2. **The page** `#/rules` (`#/rules?rule=<ID>`, `#/rules?section=<slug>`): `pages/RulesPage.tsx`, `utils/useRulesDocument.ts`, `services/api.ts` `fetchRulesDocument`, the address in `utils/rulesRoute.ts`, the reader `utils/markdownDocument.ts` (pure; a tree of plain objects) and `components/rules/RulesDocumentView.tsx` (React elements only, no HTML sink). Every rule paragraph has an anchor `rule-<ID>`, every heading `rules-doc-<slug>`; the target is scrolled below the sticky header, focused and marked (`aria-current="location"`, a 4 px bar at 3:1 in both themes); an unknown id or section gets one line; in-document links and mentions of a defined rule id are links; a link is kept only for an `http(s)` address, a heading or a rule (a file of the repository, `javascript:` and an unknown anchor keep their words); each table is in a named, focusable scroll region.
3. **`RuleLink`** (`components/common/RuleLink.tsx`): `<RuleLink id="CS-15" />` is "Rule CS-15", a link to `#/rules?rule=CS-15`. A test fails a `RuleLink` id anywhere in `web/src` that the document does not define (and a dynamic id, and a typed `#/rules?rule=` address that names no rule). The About and How to Use pages carry one line each linking the page; the strip has no tab for it; no other page's text changed.
4. **Docs.** `docs/web_app.md` (the page and the endpoint), `docs/features_and_rules.md` (rule WB-5 and the page in section 6.3), `CLAUDE.md`, `CHANGELOG.md`, `README.md` (one phrase).

## Tests

`tests/test_server_rules_document.py` (16: the answer and its headers, a request that names no file, a missing or link-to-nowhere or outside-link document, the cap, non-UTF-8, the Host guard, the default checkout's docs); `web/src/tests/rulesDocument.test.mjs` (the reader over the real document and over hostile input, the address, the page's own sentences, the `RuleLink` scan, 24 mutants); `web/src/tests/rulesPageRender.test.mjs` (the page rendered over the real document and a hostile one); the T772a block of `frontendGuidelines.test.mjs` (the wiring, 23 mutants); `openBgc.test.mjs` (`pageLinkProps`).

## Outcome

- **Measured in headless Chrome** (scratch server of this branch, `#/rules` and `#/rules?rule=CS-15`, 1280 / 390 / 320 px, light and dark; screenshots read): no sideways page scroll at any width (`scrollWidth` = `clientWidth`; at 390 and 320 px `innerWidth` stays the device width); the 16 tables and the diagram each scroll in their own labelled region; `?rule=CS-15` puts the rule 8 px under the sticky header (header bottom 147 px at 1280, 108 px at 390 and 320), gives it the keyboard focus, `aria-current="location"` on it alone; an unknown id prints one line and marks nothing; a click on a contents link and on a rule mention scrolls the same way; Tab walks the contents links with the ring (`:focus-visible`); no console error or warning.
- **Not a tab:** the strip has no entry for the page (it is already full): About and How to Use carry one link each, which lands the window at the top (`pageLinkProps` in `utils/openBgc.ts`, the one place that scrolls the window); a rule target scrolls to itself.
- **Reader limits (by design):** no raw HTML, images, block quotes, setext headings or reference links (the document uses none; any of them would show as text); a link to another file of the repository loses its link and keeps its words, because the server serves no other file.
- **The document is long** (about 33,000 px at 1280 px, 70,000 px at 390 px): it is a reference with its own contents list at the top and an address for every rule; no side navigation was added.
- **For T772b:** `<RuleLink id="CS-15" />` is all a page needs; `rulesDocument.test.mjs` fails an id the document lacks and an id that is not a string written in the source.
