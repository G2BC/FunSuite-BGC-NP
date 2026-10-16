# T239 · Web: the BGC page says when a module of the structure took the first drawable call and not the tool's top call

**Status:** todo

**Feature:** Structure routing

Structure routing follow-up of T238 · effort S · depends on: T238 · decision D19 (`docs/step_02_structure_routing.md` §2.2)

## Why this card exists

T238 (decision D19) made the headline structure use, for an A domain whose top call RAIChU cannot draw, the first call it can. It records the choice in the record (`raichu_details.modules[].substrate_source` `step2-first-drawable-call` with `top_call`, `selection_method`, `selection_reason`; `metadata.first_drawable_calls`), but no component reads those fields. On the demo BGC_008 the Step 2 tab therefore shows a whole structure, the ribbon module #2 as `Ala` (with no percentage: T238 stopped it printing antiSMASH's 100 % beside Stachelhaus-NN's call), and the domain table row for the same domain as `4clBza`, 100 %, antiSMASH. Each statement is true and nothing on the page says why they differ. The user chose this rule knowingly because it lets a FunSuite heuristic override a tool's top call, so the page should say so where the two meet.

## Task card

Files: `web/src/utils/` (a pure reader of `metadata.first_drawable_calls`, types in `web/src/types/bgc.ts` already: `FirstDrawableCall`), `web/src/components/structure/AssemblyRibbon.tsx`, `web/src/components/structure/CatalyticDomainTable.tsx` or `ChemicalStructureViewer.tsx`, `web/src/pages/VisualizerPage.tsx`, `web/src/tests/frontendGuidelines.test.mjs` (the T175 wiring scan lists the ribbon's props), a new test file for the reader.

Do:
1. A pure reader that validates `metadata.first_drawable_calls` (a malformed entry is dropped, as `bypassReason.ts` does) and returns it by `domain_id`.
2. On a ribbon module whose domain is in it, one line in the module's words from the record: the call drawn and the top call set aside with its tool (`text-caption`, `text-slate-600 dark:text-slate-400`), and the same in the module's accessible name. On the domain table, a note under the row of that domain, or one sentence above the table, in the record's own `selection_reason`.
3. Tests with mutants (the reader, the wiring, the dual-theme classes, the 12.33 px floor) and a rendered check of BGC_008 of the demo in light and dark at 1280, 390 and 320 px (no sideways page scroll; the ribbon scrolls inside its own region).

Done when: the BGC_008 page says, beside the module and the table row, that module 2 was drawn with Stachelhaus-NN's `Ala` because antiSMASH's `4clBza` is a substrate RAIChU cannot draw, with the words taken from the record; a record without `first_drawable_calls` renders exactly as before; the frontend tests and the build pass.

Commit: `feat(web): say on the BGC page when a module took the first drawable call`
