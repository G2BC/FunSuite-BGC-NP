# T246 · Web: the structure drawings injected into the page are not sanitised (an SVG event attribute runs script)

**Status:** todo (found by T245, 2026-10-19; not started; the approach needs the user's go)

**Feature:** Web security

Found by T245. The BGC page injects three kinds of generated SVG with `dangerouslySetInnerHTML`: RAIChU's product drawing on the structure canvas (`ChemicalStructureViewer`), the same drawing in the molecule gallery (`MoleculeGallery`) and, since T245, PIKAChU's drawing of antiSMASH's core structure hint (`HintSmilesBlock`). All three come from files of the results tree that `merge_step_reports` reads (`raichu_product_svg_content`, `hint_smiles[].svg_content`), and the only processing is `utils/structureSvg.ts` `withoutAtomLinks`, which turns `<a>` into `<g>` and nothing else. `innerHTML` does not run a `<script>`, but it does run an event-handler attribute: checked in headless Chrome 155 on the app's origin (T245), `<svg><image href="nothing.png" onerror="window.__probe = 1"></image></svg>` set as `innerHTML` set `window.__probe`. So an SVG file placed in a results tree (a shared or downloaded tree, an edited report naming a file of its tree) runs script in the page of the unauthenticated local server, which can call its API.

What the producers write is safe (RAIChU's matplotlib SVG and PIKAChU's own writer carry no script and no event attribute), so this is about a tree that was not written by FunSuite. T245 limits what the server reads for a hint to a relative `.svg` path inside the sample's tree, which does not stop a crafted file there.

Proposal, for the user to decide: sanitise the markup before injection in one pure helper beside `withoutAtomLinks` (drop `<script>`, `<foreignObject>`, every `on*` attribute, `href` / `xlink:href` values that are not a same-document `#id`, and `<style>` that imports), with a `frontendGuidelines.test.mjs` scan that every injection site goes through it and a mutant battery; or render the drawings as `<img src="data:image/svg+xml,...">` (an image document runs no script, but loses the dark-theme inversion through the CSS filter on the inner `<svg>` and the page's fonts). No new dependency (DOMPurify) without a proposal.

Files: `web/src/utils/structureSvg.ts`, `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/components/discovery/MoleculeGallery.tsx`, `web/src/components/structure/HintSmilesBlock.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/structureSvg.test.mjs`, `docs/` (CLAUDE.md "Frontend stack", the server security note).
