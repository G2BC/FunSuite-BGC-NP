/**
 * The predicted core scaffold of a cluster, for a dashboard's structure cards (T802; the function `predicted_structure` of `docs/redesign/tools/snapshot_viz_data.py`). The ONE place a dashboard reads
 * what the Chemical Structure step predicted: RAIChU's drawing (`raichu_product_svg_content`, which the server embeds), the number of monomers it assembled, the number of ranked alternatives,
 * the mass the Bioactivity & Properties step computed for it and BGC-MAP's match score. A predicted structure is a core scaffold, never the final metabolite (the scope chip says so, rule CS-4),
 * and BGC-MAP's score carries its training-set caveat wherever it is drawn (`components/common/BgcMapCaveat.tsx`; the section that draws the score draws the caveat).
 *
 * It exists only where the predicted structure is the structure of record: the join of Chemical Structure and BGC Annotate (T602) says `predicted` (or, for a result written before the join, a
 * SMILES the step recorded and no basis, which is the structure the earlier pages showed). A cluster whose structure of record is curated has no predicted scaffold here: its prediction is a
 * benchmark, kept apart and never drawn as the cluster's structure.
 *
 * Pure: no rendering; `predictedStructure.test.mjs` runs it over real and derived records.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { structureOfRecordView } from './structureOfRecord.ts';
import { bgcStructureScope, type StructureScopeView } from './structureCompleteness.ts';

export interface PredictedStructure {
  /** RAIChU's drawing of the scaffold, as markup for `structureImageSrc`; `null` where the report holds none. */
  drawing: string | null;
  smiles: string;
  /** How many monomers RAIChU assembled; `null` where the record lists none. */
  monomers: number | null;
  /** The ranked alternatives of the scaffold (T234); `0` where none. */
  alternatives: number;
  /** The mass of the scaffold as the Bioactivity & Properties step computed it; `null` where it computed none (a record withheld it, or the step has no record). */
  mass: number | null;
  /** BGC-MAP's match score as the record gives it, `null` where it gave none. */
  bgcMapScore: number | null;
  /** What the structure is OF: the core scaffold. `null` where the record holds none. */
  scope: StructureScopeView | null;
}

/** RAIChU's own file begins with an XML declaration and a doctype (`<?xml ...?>`, `<!DOCTYPE svg ...>`) before the `<svg` element: a drawing is any markup whose root is an `svg` element. */
const SVG_DOCUMENT = /^\s*(?:<\?xml[^>]*\?>\s*)?(?:<!--[\s\S]*?-->\s*)*(?:<!DOCTYPE[^>]*>\s*)?(?:<!--[\s\S]*?-->\s*)*<svg[\s>]/;

const finite = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/** The predicted scaffold of a cluster when it is its structure of record, else `null`. */
export function predictedStructure(bgc: Pick<ConsolidatedBGC, 'structure_prediction' | 'bioactivity_properties' | 'chemical_classification'> | null | undefined): PredictedStructure | null {
  const prediction = bgc?.structure_prediction;
  if (!prediction) return null;
  const smiles = typeof prediction.predicted_structure_smiles === 'string' ? prediction.predicted_structure_smiles.trim() : '';
  if (smiles === '') return null;
  const basis = structureOfRecordView(prediction)?.basis ?? null;
  if (basis !== null && basis !== 'predicted') return null;
  const monomers = prediction.predicted_monomer_sequence;
  const drawing = typeof prediction.raichu_product_svg_content === 'string' && SVG_DOCUMENT.test(prediction.raichu_product_svg_content) ? prediction.raichu_product_svg_content : null;
  return {
    drawing,
    smiles,
    monomers: Array.isArray(monomers) && monomers.length > 0 ? monomers.length : null,
    alternatives: Array.isArray(prediction.structure_alternatives) ? prediction.structure_alternatives.length : 0,
    mass: finite(bgc?.bioactivity_properties?.molecular_weight),
    bgcMapScore: finite(prediction.bgc_map_match_score),
    scope: bgcStructureScope(bgc as ConsolidatedBGC, 'structure'),
  };
}
