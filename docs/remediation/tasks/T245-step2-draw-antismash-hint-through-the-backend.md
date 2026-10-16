# T245 · Step 2: draw antiSMASH's core structure (`hint_smiles`) through the backend, so the tab can show it as a picture

**Status:** todo (proposed by T236, 2026-10-16; not started; the design needs the user's go)

**Feature:** Structure routing

Found by T236. The Step 2 tab shows antiSMASH's `hint_smiles` as text (the block titled "antiSMASH's core structure, assuming collinear assembly: not a prediction"), because the browser draws no molecule: the structure canvas shows RAIChU's pre-rendered SVG (`raichu_product_svg_content`), a hint has no drawing in the report, and the web has no chemistry toolkit (`CLAUDE.md`: no new chemistry code in the browser, no new dependency without a proposal). A reader of a Homology analog or Class only cluster, whose only structure-like object is the hint, would see more at a glance with a drawing, and a wildcard fragment would show its unassigned module as an open bond.

Proposal, for the user to decide:

1. Step 2 draws each distinct hint once, with a drawing tool that env already carries (PIKAChU or RAIChU's own drawing in `funsuite-raichu`; that env has no RDKit, and a drawing is never reimplemented: the card must name the call it wraps and cite its documentation), writes the SVG beside the report (`structures/hints/<bgc>_hint_<n>.svg`, a path relative to the results tree) and records it on the hint (`HintSmiles.svg`, `null` when the drawing failed, with the reason in `step2_warnings` stage `routing-evidence`).
2. The web embeds it through `merge_step_reports` for a hint only, the way it embeds RAIChU's SVG (`utils/structureSvg.ts` `withoutAtomLinks`), in `HintSmilesBlock` and never on the structure canvas. The drawing is labelled with the same title ("not a prediction"), a fragment keeps its flag, and the dark theme inverts it as the structure canvas does.
3. The three-place contract changes together (`consolidation/models.py` `HintSmiles`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` §7.T, `dataIngestion.test.mjs`), an older report has no `svg` and keeps the text, and `frontendGuidelines.test.mjs` keeps its scan that the hint block never imports the structure viewer.

Decision for the user: draw the hints at all (they can be a wildcard fragment, 25 of the 33 on the author's four samples), and whether a drawing of an assumption beside a prediction risks being read as one.

Files: `src/funsuite_bgc_np/step2_structure_predictor.py`, `routing_evidence.py`, `consolidation/models.py`, `src/funsuite_bgc_np/server/` (`merge_step_reports`), `web/src/components/structure/HintSmilesBlock.tsx`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `docs/step_02_structure_prediction.md`, the tests above.
