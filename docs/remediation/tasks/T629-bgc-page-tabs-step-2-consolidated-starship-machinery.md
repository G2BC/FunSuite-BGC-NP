# T629 · The BGC page: tabs in step order, Step 2 holds the gene table, a Starship Machinery tab, data before text

**Status:** todo

**Feature:** web · BGC page (`pages/VisualizerPage.tsx`, `components/annotation/`, `components/inspector/`) · board decision 73

The user's review of the web interface on 2026-11-01 (real tree `results/SSB000756.1`): "Clean the web pages: There's to much informative text polluting the pages. Focus on data." This card is the BGC page; T630 is every other page and the home page.

## Decided (the user, 2026-11-01; board decision 73)

- **Text:** data first. A tool that **failed** keeps one short line (the tool and a short reason); "not requested", "not installed", method sentences, explanations and help paragraphs leave the page (a tooltip, the About or How to Use page keeps what is worth keeping). This narrows decision 52 to failures.
- **Tabs, in this order and with these names:** `Step 1: BGC Mining` (today's "Tool Consensus Matrix"), `Step 2: BGC Annotate`, `Step 3: Chemical Structure`, `Step 4: Chemical Classification`, `Step 5: Bioactivity & Properties`, `Starship Machinery` (today's "starfish Mobilome Deep-Dive"), `MIBiG & FunBGCs Synteny` (today's "MIBiG Synteny"). "Gene & Domain Features" goes: its content moves into Step 2.
- **Step 2 gene table columns:** Gene; **Product** (from "Gene & Domain Features": `geneProduct`); **Role + Level** in one cell, no legend; **Protein class + Integrity** in one cell, integrity shown **whenever assessed** (competent, degraded, truncated; nothing for not assessed / not applicable); **Localization + Secretion** in one cell; no **Flags** column (the flags stay in the gene's evidence drawer).
- **Remove from Step 2:** the curated match / curated analogue sentences when nothing matched (e.g. "BGC Annotate judged the entries of MIBiG and FunBGCs against this cluster's genes and none paired two of them ... This is not a novelty claim." and the "Curated analogue" paragraph); a real match stays as data. The "Annotators that did not run, or ran without all their tools" box (e.g. "Not requested · localization / Phobius ..."). The sentence "Open a gene's evidence to see the summary reconciliation wrote, its flags and conflicts, and the annotators that searched it."
- **Starship Machinery:** all Starship data, as data: for a Starship sequence the element (length, Starbase accession, StarshipID, family, navis, haplotype as recorded; the DR/TIR placed by T621), every starfish captain (family, bit score, E-value, profile coverage, state, span, distance and orientation to this BGC), the T628 components (family, gene, state, coverage, lesion calls) and the Pfam captain-family genes; for a whole genome the captains with distance and orientation (T192/T193). No "not computed" or method paragraphs.

## Task

1. **Tabs.** `VisualizerPage` builds the seven tabs above in that order; `utils/bgcRoute.ts` `BGC_TAB_IDS` follows (keep the old ids `genes` and `mobilome`, `consensus` working as addresses: `?tab=genes` opens Step 2, `?tab=mobilome` opens Starship Machinery, `?tab=consensus` opens Step 1; `bgcRoute.test.mjs` updated). The BGC page opens on `Step 1: BGC Mining` when the route names no tab. The step labels come from `utils/steps.ts` (`stepLabel`), never retyped.
2. **Step 2 holds the gene table.** `GeneRoleTable` gains Product and the merged cells and drops Flags; what "Gene & Domain Features" showed that Step 2 lacks (coordinates and strand, the gene panel's product details, localization and secretion details, InterPro/Pfam domains if it lists them) moves into the gene's row or its evidence drawer; `GeneFeatureTable` is deleted when nothing reads it. The one gene selection (T193, the track's) still opens the gene on Step 2.
3. **Step 2's summary card:** counts and families as data (roles, levels, integrity, TF and TC families, annotators that ran), no level definitions or role legends in the card, the curated blocks only when a match exists; the removed texts of the Decided list are gone.
4. **Starship Machinery tab** as decided, from the existing readers (`utils/captainOrientation.ts`, `utils/starshipComponents.ts`, the final output's starship block if the dataset carries it; nothing computed in the browser). A tree without Step 0 shows the genome view; a cluster with no captain data shows one line.
5. **Text cleanup on every tab of the BGC page** under the decided rule: Step 1 (tool consensus), Step 3, Step 4, Step 5, Synteny, the track's legend/notes. A failed tool keeps one line; "Not requested (opt-in)" lines, method sentences and explanations go.
6. **Tests.** The many pins of `frontendGuidelines.test.mjs`, `resultStates.test.mjs`, `annotateStates.test.mjs` and others that assert removed sentences are updated to the new rule (a failed tool still says it failed: keep that check), not deleted wholesale; new pins for the tab order, the merged cells and the Starship tab; render tests on real cut-down records (SSB000756.1 for a Starship sequence, NC_007199.1 for a genome). AGENTS.md frontend rules apply.

## Acceptance

Headless Chrome at 1440, 1280, 390 and 320 px, light and dark, on a copy of `results/SSB000756.1` and of a genome tree: the seven tabs in order; Step 2 shows the gene table with Product and the merged cells and none of the removed texts; Starship Machinery shows the captains, their states and the components; no page scrolls sideways; a failed tool is still named in one line.

Verify: `npm --prefix web test`; `npm --prefix web run build`; `python -m pytest -m "not integration" -q` if Python changes; `ruff check src workflow tests`.
