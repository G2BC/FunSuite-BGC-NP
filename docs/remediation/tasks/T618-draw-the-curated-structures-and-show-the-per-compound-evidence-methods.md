# T618 · Draw the curated structures through PIKAChU and show MIBiG's per-compound evidence methods

**Status:** todo (split from T606, which shows a curated SMILES as text)

**Feature:** web and producer · curated chemistry panel

## Task

1. In the producer (the curated join, T602), draw each distinct curated SMILES once with `structure_drawing.draw_smiles_svg` (PIKAChU, byte-reproducible), record the file relative to the results tree as T245 does for the antiSMASH hint, and let `merge_step_reports` embed it (`_svg_inside_tree`). In the web show it in `CuratedChemistryPanel` as an `<img>` through `structureImageSrc` (T246: never injected markup), with an `alt`, in the dark-theme inversion of the other drawings.
2. Show each compound's evidence methods (`CuratedMatchCompound.evidence`: method, details, references): they are in the BGC-level rows the server fetches (T350), so the card either asks the existing `annotation-context` endpoint or the join carries a compact copy like `bioactivities` (T604).

## Acceptance

A curated compound card shows its drawing and its evidence methods; wildcard or unparsable SMILES say why no drawing was made; contract change in `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` + `dataIngestion.test.mjs`.
