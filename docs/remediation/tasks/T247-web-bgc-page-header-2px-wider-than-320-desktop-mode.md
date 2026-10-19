# T247 · Web: the BGC page's cluster header is 2 px wider than a 320 px window in desktop emulation

**Status:** done (t247-web-bgc-page-header-fits-320, one commit on `t245-step2-draw-antismash-hint-through-the-backend` 56cadb2; web 951 pass + 18 skipped of 969 (base 949 + 18), build; headless Chrome base vs branch over all 116 BGC pages of the four samples at 320 and 390 px (mobile emulation on and off) and 1280 / 1024 / 768 px, light and dark, 1,624 states per build: base 10 states wider than the window (5 Rickiella pages x 2 themes at 320 px desktop, 2 px each), branch 0; 0 header or page elements moved at 1280 / 1024 / 768 and 390 px; a 90-character id and sample name variant fits at every width (base 25 to 538 px too wide). Not verified: other browsers, a real Tab sweep (no focusable element was added or moved apart from the header's own +4 px at 320 px). See Outcome.)

**Feature:** Web layout

Found by T245 while measuring the Step 2 tab. With desktop emulation (`mobile: false`, a classic 6 px scrollbar) at 320 px, the BGC page of `Rickiella_edulis` `BGC_030_RICKED_scaf_108` and `BGC_032_RICKED_scaf_142` lays out 316 px wide in a 314 px client width (`documentElement.scrollWidth` 316 > `clientWidth` 314), on the T244 base build and on the T245 branch alike, with the T244 report and with the T245 one (so the hint drawing is not the cause; `BGC_024_RICKED_scaf_70` fits). The elements that end at 316 px are the header row of the BGC page: the breadcrumb `BGC Explorer / BGC_030_RICKED_scaf_108` (`span.text-xs.font-mono`, the BGC id) and "Cluster 30 of 39 in Rickiella_edulis". With mobile emulation (`mobile: true`) the same pages fit.

To do: let the id break (`[overflow-wrap:anywhere]` and `min-w-0` on the breadcrumb row, T171's rule for recorded names) or wrap the row, measure the BGC pages of the four samples at 320 and 390 px in both emulations, and pin the classes in `frontendGuidelines.test.mjs`.

Files: `web/src/pages/VisualizerPage.tsx` (the header row), `web/src/tests/frontendGuidelines.test.mjs`.

## Outcome

**Cause.** The breadcrumb `BGC Explorer / <id>` was one nowrap flex row (`flex items-center gap-2`) inside a text block with no `min-w-0`, so the block's minimum width was "Explorer", the slash and the whole id (184 px for a 23-character monospace id). With the back button the text block ended at 316 px in a 314 px client width. Measured on the base (the T245 tip): not only BGC_030 and BGC_032 of Rickiella_edulis but BGC_030, 031, 032, 033 and 039 (every 23-character id; the 22-character GCF_000585535.1 ids and the demo's 19-character ids fit). At 320 px the base also broke "BGC Explorer" onto two lines beside the id. A 90-character id or uploaded sample name made the page 25 to 538 px too wide from 1024 px down.

**Fix** (`web/src/pages/VisualizerPage.tsx`, header row only): the breadcrumb row wraps (`flex flex-wrap items-center gap-x-2 gap-y-0`: the id drops under "BGC Explorer /" when the two do not fit one line, which happens at 320 px for every id), the id and the "Cluster N of M in <sample>" line take `[overflow-wrap:anywhere]` (T171's rule for recorded and uploaded names), the text block and its group (`flex min-w-0 items-center gap-3`) take `min-w-0`, and the Prev / Next switcher takes `shrink-0` (no `flex-wrap`): its two buttons hold fixed labels (219 px at 320 px), and without `shrink-0` a 90-character id squeezed "Prev BGC" and "Next BGC" onto two lines each at 640, 768 and 1024 px (measured by removing the class in the page). Nothing is clipped.

**Measured** (headless Chrome 155 via CDP, base build from `git archive 56cadb2` and branch build, each served by `funsuite view` over route-bearing scratch copies of the demo's NC_007199.1 and NC_007198.1 and of `results/Rickiella_edulis` and `results/GCF_000585535.1`, Step 2 rerun with `funsuite structure --skip-bgc-map` on the worktree's code; desktop states navigated by hash, mobile states reloaded per state; a reload-per-state check of the 78 light Rickiella desktop states at 320 and 390 px equals the hash-navigated sweep):

| Sample (pages) | Width | Emulation | Base wider / states | Branch wider / states |
| --- | --- | --- | --- | --- |
| NC_007199.1 (9), NC_007198.1 (1), GCF_000585535.1 (67) | 320, 390 | desktop and mobile | 0 / 154 per width and emulation | 0 / 154 per width and emulation |
| Rickiella_edulis (39) | 320 | desktop | 10 / 78 (2 px each) | 0 / 78 |
| Rickiella_edulis (39) | 320 | mobile | 0 / 78 | 0 / 78 |
| Rickiella_edulis (39) | 390 | desktop and mobile | 0 / 156 | 0 / 156 |
| all four (116) | 1280, 1024, 768 | desktop | 0 / 696 | 0 / 696 |
| 90-character variant, long-id page | 1280 / 1024 / 768 / 640 / 390 / 320 | desktop (mobile too at 390 and 320) | 0 / 2 / 2 / 2 / 2+2 / 2+2 | 0 everywhere |
| 90-character variant, the 8 other pages (long sample name) | same | same | 0 / 0 / 16 / 16 / 16+16 / 16+16 | 0 everywhere |

With mobile emulation the window never inflated (`innerWidth` equal to the device width in every state). At 1280, 1024 and 768 px the header row's boxes and every other element of the page are identical to the base (696 of 696 states); at 390 px too (464 of 464). At 320 px the header row is 4 px taller on every page (the id on its own line; the base's two-line "BGC Explorer" was 40 px, the branch's two lines are 24 + 20 px), everything above it is unchanged and everything below it moves rigidly by those 4 px (928 of 928 narrow states).

**Pinned** in `web/src/tests/frontendGuidelines.test.mjs` (T247): a scan of the header row with the TypeScript compiler that runs T205's scan (`textWrapFindings`, hoisted to module level and now skipping JSX attributes, so `onClick={...}` is no text) over the back button and its texts and adds the header's rules (the four classes above, a named row gap, the switcher's `shrink-0` without `flex-wrap` and with no recorded text, nothing clipped), with 14 in-test mutants: the base's header (10 findings: the nowrap breadcrumb row, the three unbreakable text slots, the two `min-w-0`, the two `[overflow-wrap:anywhere]`, the unnamed row gap and the switcher's missing `shrink-0`) and one mutant per rule.

