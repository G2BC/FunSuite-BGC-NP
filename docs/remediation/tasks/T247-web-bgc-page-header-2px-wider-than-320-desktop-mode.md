# T247 · Web: the BGC page's cluster header is 2 px wider than a 320 px window in desktop emulation

**Status:** todo (found by T245, 2026-10-19; pre-existing, not started)

**Feature:** Web layout

Found by T245 while measuring the Step 2 tab. With desktop emulation (`mobile: false`, a classic 6 px scrollbar) at 320 px, the BGC page of `Rickiella_edulis` `BGC_030_RICKED_scaf_108` and `BGC_032_RICKED_scaf_142` lays out 316 px wide in a 314 px client width (`documentElement.scrollWidth` 316 > `clientWidth` 314), on the T244 base build and on the T245 branch alike, with the T244 report and with the T245 one (so the hint drawing is not the cause; `BGC_024_RICKED_scaf_70` fits). The elements that end at 316 px are the header row of the BGC page: the breadcrumb `BGC Explorer / BGC_030_RICKED_scaf_108` (`span.text-xs.font-mono`, the BGC id) and "Cluster 30 of 39 in Rickiella_edulis". With mobile emulation (`mobile: true`) the same pages fit.

To do: let the id break (`[overflow-wrap:anywhere]` and `min-w-0` on the breadcrumb row, T171's rule for recorded names) or wrap the row, measure the BGC pages of the four samples at 320 and 390 px in both emulations, and pin the classes in `frontendGuidelines.test.mjs`.

Files: `web/src/pages/VisualizerPage.tsx` (the header row), `web/src/tests/frontendGuidelines.test.mjs`.
