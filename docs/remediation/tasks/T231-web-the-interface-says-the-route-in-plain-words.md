# T231 · Web: the interface says the structure route in plain words, and the five hard-coded `=== 'Tier A'` comparisons read the route

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 3a · effort M · depends on: T235 · spec: `docs/step_02_structure_routing.md` §1.4, §3.1, §3.3, §7.3

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D3**: the interface says plain words (Assembled, Partial, Homology analog, Class only, Needs review, Skipped), **not** "Tier"; `tractability_tier` is a derived alias kept one release (Tier A = assembled or partial; Bypassed = the rest); **fix the stale Help entry "Tractability Tier B & C"** (`HelpPage.tsx:212`). D1: phase 3 is the web UI, a separate card merged separately.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. `AGENTS.md`'s frontend rules apply to every line: dual-theme parity, contrast (4.5:1 text, 3:1 components), the focus-ring pair, `type="button"`, `<th scope>`, labelled controls, text at 12.33 px or more, truthful empty states and no mock data in the running app; `web/src/tests/frontendGuidelines.test.mjs` is extended for what the card adds, and the pages fit 390 and 320 px with no sideways page scroll.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The pages decide "has a structure" by comparing a string: `tractability_tier === 'Tier A'` in `TractabilityFunnel.tsx:21`, `BgcDataGrid.tsx:121`, `ChemicalStructureViewer.tsx:82`, `DiscoveryPage.tsx:129` and `VisualizerPage.tsx:144`, and `isBypassed()` (`web/src/utils/bypassReason.ts:114`) reads `'Bypassed'`. After T233 the alias widens (Tier A includes `A_PARTIAL`, which has no structure), so each of those places would show a "structure" that does not exist. The Help page's glossary also defines "Tractability Tier B & C" (badge "Iterative / Non-Modular", `HelpPage.tsx:212`), a tier no code ever produced, which collides with the reference card's "Tier B" (design section 1.4). The funnel names its stage `tier_a` (`TractabilityFunnel.tsx:50`). The Step 1 consensus tier (`High` / `Medium` / `Low`) is a different thing and keeps its name.

## Task card

**T231 · The interface words the route; the pages read `structure_route`, with the alias only for older reports** — M · spec §1.4, §3.1, §3.3, §7.3 —

Files (10): `web/src/types/bgc.ts`, `web/src/utils/structureRoute.ts` (new: the six words, the one-line reasons, the fallback from the alias), `web/src/utils/bypassReason.ts`, `web/src/components/discovery/TractabilityFunnel.tsx`, `web/src/components/explorer/BgcDataGrid.tsx`, `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/pages/DiscoveryPage.tsx`, `web/src/pages/VisualizerPage.tsx`, `web/src/pages/HelpPage.tsx`, `web/src/tests/frontendGuidelines.test.mjs` (with a new `web/src/tests/structureRoute.test.mjs`).

Do:
0. Check T235 merged; re-verify the line numbers above.
1. `utils/structureRoute.ts`: one pure helper per question the pages ask (`hasStructure(prediction)`: the route is `A_ASSEMBLE` and a SMILES exists; `routeWord(route)`; `routeReason(prediction)`: the first recorded reason verbatim, no reason invented). A report without `structure_route` (written before T228) is read through the alias for the old two words, and nothing is inferred beyond that.
2. Replace the five comparisons and `isBypassed()` with the helper. The funnel's stages are named by the six words (counts from `route_counts` of the report, else counted from the records); the stage id `tier_a` goes.
3. The Help glossary: remove "Tractability Tier B & C"; add one entry for the six routes in plain words, each with its meaning from design section 3.1, in the dual-theme badge classes the file already uses.
4. No UI string says "Tier" for a route; the Step 1 consensus tier keeps its words. `frontendGuidelines.test.mjs` fails any `=== 'Tier A'` / `=== 'Bypassed'` comparison outside `structureRoute.ts`, any "Tier B" or "Tier C" text, and the old `DOCUMENTED_BYPASS_REASONS` pins that T233 left; it runs over mutated sources to prove the scan fails.
5. Truthful states: an older report shows the old words and a one-line note that it predates the routing; a dataset with no BGC shows `NoBgcNotice` as before.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8231 --no-browser   # RESULTS = a copy of the demo results with T233's Step 2 report, plus a copy with the old report
# open #/discovery (the funnel), #/bgcs (the grid), #/bgcs/BGC_008_NC_007199.1 (Assembled), BGC_003 (Partial), BGC_007 (Class only), BGC_005 (Needs review), #/help
# render at 1280, 390 and 320 px, light and dark, headless Chrome (CDP); text contrast and no sideways scroll measured, not assumed
```

Done when: no page compares the alias, the funnel and the grid say the six words, Help has no Tier B or C, an older report still renders with its old words, the frontend tests and build pass and the render check was done (or the report says it was not).

Commit: `feat(web): say the structure route in plain words and read it instead of the Tier A alias`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Say plainly what was rendered and what was not.
