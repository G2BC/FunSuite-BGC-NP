# T618 · Draw the curated structures through PIKAChU and show MIBiG's per-compound evidence methods

**Status:** done (t618-curated-structure-drawings, this commit; join drawing and evidence copy unit-tested with a stand-in for PIKAChU's call plus one integration test with real PIKAChU, web helper/render/guideline tests and build green, live check on a copy of the T606 tree with the real join (6 PIKAChU drawings) in headless Chrome at 1280 and 390 px, light and dark; the join's rule version moved 3 to 4 so older joins are made again; full unit tier has one failure, the SO-terms file missing from the base)

**Feature:** web and producer · curated chemistry panel

## Task

1. In the producer (the curated join, T602), draw each distinct curated SMILES once with `structure_drawing.draw_smiles_svg` (PIKAChU, byte-reproducible), record the file relative to the results tree as T245 does for the antiSMASH hint, and let `merge_step_reports` embed it (`_svg_inside_tree`). In the web show it in `CuratedChemistryPanel` as an `<img>` through `structureImageSrc` (T246: never injected markup), with an `alt`, in the dark-theme inversion of the other drawings.
2. Show each compound's evidence methods (`CuratedMatchCompound.evidence`: method, details, references): they are in the BGC-level rows the server fetches (T350), so the card either asks the existing `annotation-context` endpoint or the join carries a compact copy like `bioactivities` (T604).

## Acceptance

A curated compound card shows its drawing and its evidence methods; wildcard or unparsable SMILES say why no drawing was made; contract change in `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` + `dataIngestion.test.mjs`.

## Outcome

- **Drawing.** `curated_join.draw_curated_structures` draws each distinct curated SMILES once with `structure_drawing.draw_smiles_svg` (PIKAChU's `svg_from_smiles`, as T245). The join runs in the root environment (`funsuite curated-join`, the web job's `run_curated_join`), which carries PIKAChU with the `structure` extra and RDKit, so no subprocess in `funsuite-raichu` was needed and nothing is drawn by hand. Files: `<report dir>/curated_structures/<16 hex of sha256(SMILES)>.svg`, recorded relative to the tree on `CuratedStructure.svg` / `svg_method` / `svg_error` (written beside the report, so layout 2 gets its own folder). A wildcard SMILES (T113) and one PIKAChU cannot parse or draw say why; PIKAChU missing is said for every structure.
- **Server.** `_embed_curated_svgs` adds `svg_content` (`_svg_inside_tree`, T248).
- **Web.** `CuratedDrawing` (an `<img>` through `structureImageSrc`, labelled scroll region, dark inversion, or the join's reason) and the evidence list in each compound card; the one reader is `utils/structureOfRecord.ts` (a sibling of `structureRoute.ts` under the T231 scan).
- **Evidence methods: a compact copy in the join, not the `annotation-context` endpoint.** The BGC-level rows are not in the dataset (T350); fetching them would need a request and a state per cluster just to list a few strings the join already holds when it reads the curated records (as T604 did for bioactivities). Cost: a few hundred bytes per compound. The join's rule version moved to 4, so a join made before is made again and `[]` always means none recorded.
- Contract: `models.py` -> `bgc.ts` -> `data_dictionary.md` §7.Z -> `dataIngestion.test.mjs` (`svg_content` is the one server-only field).
