# T83 · Web: retire the remaining "Starship-linked" consumers

Phase 4 · effort M · depends on: T78 · spec: C1.1, amended 2026-09-24 (single-genome scope, board decision 7); split from T78

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Scope: one genome (board decision 7, 2026-09-24)

FunSuite runs starfish on one genome with no comparison genomes. starfish delimits a Starship by finding the same site empty in another genome, so FunSuite never has an element. `bgc.mobilome.is_starship_linked` is always `false`, `element_id` and `tir_boundaries` are always `null`, `captain_gene` is always `null` and `distance_to_bgc` is always `-1`. The data the web can show is `report.starfish_captains` (candidate captains, from starfish) and `bgc.mobilome.nearest_captain` (distance and side, `funsuite-heuristic:captain-proximity`, T77).

## What T78 left (why this card exists)

T78 rebuilt the three mobilome views (`MobilomeDeepDive.tsx`, Track 2 of `GenomicTrackCanvas.tsx`, the dashboard panel in `MobilomeRadar.tsx`) and put the shared pieces in `components/inspector/MobilomeDeepDive.tsx`: `SINGLE_GENOME_NOT_COMPUTED` / `<ElementNotComputed what="…">` (the one element-level empty state), `CAPTAIN_LABEL`, `NO_FAMILY_HIT`, `starfishRunState()`, `STARFISH_RUN_STATE_TEXT` and `captainsOnContig()`. It also stopped every view from reading `element_id` and `tir_boundaries` (`web/src/tests/starfishScope.test.mjs`).

The consumers below still read `is_starship_linked` (always `false`) and still name a Starship link, a count of Starship-associated BGCs, or Starship cargo. None of them can ever show a positive value, so each renders a claim-shaped zero or a dead branch:

- `components/dashboard/KpiBanner.tsx`: the "Starship-Associated" tile, "0.0% mobilized / HGT cargo".
- `components/common/OrganismPanel.tsx`: the "Starship" counter (hidden at 0, dead code).
- `components/dashboard/TopHitsTable.tsx`: sorts Starship-linked BGCs first; "Starship Mobilome" column with `StarshipBadge`.
- `components/explorer/BgcDataGrid.tsx`: "Starship Mobilome" column with `StarshipBadge`.
- `components/common/StarshipBadge.tsx`: the linked branch is dead; the unlinked branch prints "None".
- `components/explorer/FacetedFilters.tsx` + `context/BgcDataContext.tsx`: the Linked / Non-Starship filter (`starshipFilter`).
- `components/network/GcfNetworkGraph.tsx`: Starship overlay toggle, the `starship` view mode ("GCF families harboring Starship transposons"), node halos, "Starship-Mobilized Cargo" legend, "Starship Cargo" detail row, "co-localized with Starship transposons" subtitle, "Starship Transposon Cargo" legend entry; `GcfNode.is_starship_linked` in `types/bgc.ts`.
- `pages/VisualizerPage.tsx`: the mobilome tab's `highlight: isStarshipLinked`.

## Task card

**T83 · Web: retire the remaining "Starship-linked" consumers**: M · spec C1.1 (amended) · depends T78

Files: `web/src/components/dashboard/KpiBanner.tsx`, `web/src/components/common/OrganismPanel.tsx`, `web/src/components/dashboard/TopHitsTable.tsx`, `web/src/components/explorer/BgcDataGrid.tsx`, `web/src/components/common/StarshipBadge.tsx`, `web/src/components/explorer/FacetedFilters.tsx`, `web/src/context/BgcDataContext.tsx`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/pages/VisualizerPage.tsx`, `web/src/types/bgc.ts`, `web/src/pages/HelpPage.tsx`, `web/src/tests/starfishScope.test.mjs`.

Do:

1. **KPI banner.** Replace the "Starship-Associated" tile with the number of candidate captains (`report.starfish_captains`, labelled with `CAPTAIN_LABEL`), or the matching `STARFISH_RUN_STATE_TEXT` when starfish did not run or found none. No percentage of BGCs, no "mobilized" or "HGT" wording.
2. **Tables.** In `TopHitsTable.tsx` and `BgcDataGrid.tsx`, drop the Starship-first sort and replace the "Starship Mobilome" column with "Nearest candidate captain": `nearest_captain.distance_bp` and side with the "FunSuite heuristic: distance only" badge, or an em dash with a `title` when it is `null`. Then delete `StarshipBadge.tsx`, or turn it into that cell.
3. **Explorer filter.** Remove `starshipFilter` (context, `FacetedFilters.tsx`, `resetFilters`). A filter on the heuristic (for example "has a candidate captain on its contig") is new behaviour: propose it, do not add it unasked.
4. **GCF network.** Remove the Starship overlay, the `starship` view mode, the halos, the Starship legend entries, the detail-panel row and the subtitle claim, and `GcfNode.is_starship_linked`. Where the page described mobilome context, show `<ElementNotComputed what="Starship elements in GCFs" />`.
5. **Visualizer tab.** Drop `highlight: isStarshipLinked`.
6. **Organism panel.** Remove the Starship counter.
7. **Help.** Update the KPI banner and Faceted Filters entries of `HelpPage.tsx` (T78 described the always-zero tile and the all-"Non-Starship" filter).

Also in `VisualizerPage.tsx` (found in T78, unrelated to starfish): the component returns early (`if (!currentBgc) return …`, line 69) before its `useState` calls (line 109). Reloading or deep-linking `#/bgcs/<id>` renders before the dataset arrives, then with it, so React throws error #310 (more hooks than the previous render) and the page goes blank; navigating from the dashboard works. Move the hooks above the early return.

Tests:

- `starfishScope.test.mjs`: no file under `web/src` outside `types/bgc.ts` and the tests reads `is_starship_linked`; no view says "Starship-linked", "Starship-Associated", "Starship Cargo", "mobilized" or "HGT"; every `nearest_captain` reader keeps the heuristic badge.
- `frontendGuidelines.test.mjs` passes (tables keep `th scope`).

Verify:

```bash
npm --prefix web test
npm --prefix web run build
funsuite view <results dir with the T77 Af293 report> --host 127.0.0.1 --port 8080 --no-browser
```

Then check by hand, in light and dark themes: the KPI banner, top hits, BGC Explorer (table and filters), the GCF network page, and a reload on `#/bgcs/<id>`. The frontend tests are source scans, so this manual check is the only proof of rendering. Say so if it was not done.

Done when: no view reads `is_starship_linked` or names a Starship link, and a reload on a visualizer URL renders.

Commit: `refactor(web): retire the Starship-linked consumers in the single-genome scope`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
