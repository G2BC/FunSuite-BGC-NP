# T214 · Web: the Step 2 structure viewer's status badge and subtitle cannot break a long recorded token, so a long `status` or `method` widens the page (found in T205)

**Status:** closed (board review of 2026-11-04, decision 77: both defects are gone, `StructureRouteBadge` wraps and T630 removed the subtitle; the optional scan extension is not wanted)

**Feature:** Structure viewer and Step 2 tab

Phase 4 · effort S · depends on: T203, T205 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, while T205 was verified)

T205 made the RiPP precursor viewer wrap its rows and break every recorded string anywhere, and checked it with a verification-only variant of the demo (`NC_007199.1r`, never shipped) whose RiPP records carry long unbroken tokens. The same kind of variant, made for the OTHER free-text fields of the Step 2 tab (an exploration, `NC_007199.1s`: `status`, `consensus_class`, `metadata.engine` / `tools_executed`, `method`, `raichu_details.cyclisation_type`, each a 90-character underscore string), shows two places that still widen a 320 px page, both in `components/structure/ChemicalStructureViewer.tsx` (the header T203 made `flex-wrap`):

| field | element | page at 320 px (clientWidth 314) |
|---|---|---|
| `status` (the badge: `max-w-full px-2.5 py-0.5 rounded-xl ...`, no `[overflow-wrap:anywhere]`) | the badge, 846 px wide, and the header row that holds it | 935 px |
| `method` (the subtitle `<p class="text-xs ... mt-0.5">`: "Structure assembled by RAIChU <version after `upstream:raichu@`>.") | the subtitle, 756 px | 845 px |

`consensus_class`, the engine and tools tokens (T203's `<wbr>` after an underscore) and `cyclisation_type` fit. Real reports carry short strings here (`status` is one of the producer's fixed phrases, `method` is `upstream:raichu@1.0.2`), so this is robustness, not a fault of the demo: its nine BGC pages fit 320 px.

## Task card

**T214 · Let the structure viewer's badge and subtitle break a long recorded token** — S · spec —

Files: `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce on the base: build the variant (copy a demo `NC_007199.1` report, rewrite `sample_id`, set a long underscore `status` on one Tier A record and a long `method` after `upstream:raichu@` on another; five JSONs, as T203/T205 did) and measure `documentElement.scrollWidth` against `clientWidth` at 320 px, mobile emulation on and off.
2. Give the badge and the subtitle `[overflow-wrap:anywhere]` (the badge keeps `max-w-full` and `rounded-xl`); do not clip anything.
3. Extend the T205 scan of `frontendGuidelines.test.mjs` (`wrapFindings`, which reads one file) to `ChemicalStructureViewer.tsx`, or add its twin, with a mutant per element. Run it first over the other components of the Step 2 tab (`BgcMapScorecard`, `AssemblyRibbon`, `CatalyticDomainTable`) and fix what it finds; do not enforce it over all of `web/src`: T205 measured it there at 126 flex rows and 533 text slots, nearly all fine, so an app-wide scan would be noise.
4. Measure after: 320, 360, 390, 768 and 1280 px, light and dark, `scrollWidth <= clientWidth`; the demo pages unchanged (bounding-rect A/B against the base, 0 moved).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8214 --no-browser   # RESULTS = a copy of the demo results plus the variant sample; open its Step 2 tabs at 320 px
```

Done when: no recorded string of the Step 2 tab's structure viewer widens a 320 px page, the frontend tests and build pass, and the render check was done.

Commit: `fix(web): the structure viewer's status badge and subtitle break a long recorded token instead of widening the page`
