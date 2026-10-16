# T244 · Web: the Step 2 tab still says "bypassed" for four routes

**Status:** todo (decision for the user)

**Feature:** Structure routing

Found by T231 (2026-10-16). After T231 the badge and the funnel say the route in plain words (Assembled, Partial, Homology analog, Class only, Needs review, Skipped), but the T188 and T203 sentences of the Step 2 tab keep the old verb for every route that runs no structure engine: "Step 2 did not predict a structure for this cluster", "Step 2 bypassed this cluster", "No structure: Step 2 bypassed this cluster.", "Not predicted: bypassed", "Not run: bypassed", "Step 2 assembled no monomers for this cluster: it was bypassed.", and the BGC-MAP card's "this bypassed cluster". A Class only cluster therefore reads "Class only" in the badge and "bypassed" below it.

Question for the user: reword those sentences by route (for example "Class only: Step 2 recorded the class and ran no structure engine"), or keep "bypassed" as the one word for "no engine ran" (D3 only fixes the words of the routes). Either way `isBypassed()` stays the one definition and the pins of `frontendGuidelines.test.mjs` T188 / T203 and `step2Record.test.mjs` change with the words. Also to settle: `RippPrecursorViewer.tsx` decides to show itself from the `status` text (`prediction.status?.includes('RiPP')`), the one place left that reads display text instead of the route.

Files: `web/src/utils/step2Record.ts`, `web/src/components/common/BypassedNotice.tsx`, `web/src/components/structure/{AssemblyRibbon,CatalyticDomainTable,BgcMapScorecard,RippPrecursorViewer}.tsx`, the two tests above.
