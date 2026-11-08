/**
 * The curated chemistry of a cluster (T606, board decision 68 and decision 56's wording): what the curated match is, why, which compounds it gives the cluster, and
 * which chemistry (curated or predicted) the page shows first. The ONE place that joins the readers of the four steps:
 *
 *  - `annotationRecord.ts` `curatedMatch()` (BGC Annotate's S1 to S4 record, T600/T601: sources, metrics, reasons),
 *  - `structureOfRecord.ts` (the join of Chemical Structure and BGC Annotate, T602: the structure of record and the curated structures),
 *  - `curatedClassification.ts` (T603: each compound's classes) and `curatedProfile.ts` (T604: each compound's predicted properties and MIBiG's observations).
 *
 * **Each curated value is drawn in ONE place (T627, the choice of T606's follow-up).** The panel keeps the compound card's summary (structure, source, flags,
 * evidence, MIBiG's curated bioactivities as observations) and does NOT repeat what the two steps' own tabs hold in full: the compounds' classes (the Chemical Classification tab's
 * block, T603) and their predicted properties (the Bioactivity & Properties tab's block, T604). It says where they are and links to the tab (`classesOnTab`,
 * `propertiesOnTab`: only where that tab draws the block). The curated observations are the panel's alone: the Bioactivity & Properties tab's block counts them, compares them
 * with its predictions and links back (T604's `observationCount`). Each tab stays complete on its own: its block says everything about its step's answer.
 *
 * Nothing is computed or inferred (T125): every label, compound, structure, class, value, reference and reason is a producer's string, joined by the compound's `key`;
 * the sentences here only name the label. A label is similarity to a curated reference and a claim about what it may propagate, never an identification, and never a
 * novelty claim: a cluster with no qualifying match says so with decision 56's words ("absence is not evidence of novelty"). A report written before the cards gives
 * no view for the parts it lacks, and the tab renders as before.
 *
 * Pure (annotationRecord.ts and the readers are imported; no DOM): `curatedChemistry.test.mjs` runs it without a browser.
 */
import type { ConsolidatedBGC, CuratedMatchLabel } from '../types/bgc';
import { curatedMatch, type CuratedMatchView } from './annotationRecord.ts';
import { curatedClassificationView } from './curatedClassification.ts';
import { curatedProfileView } from './curatedProfile.ts';
import { STRUCTURE_SOURCE_NOTES, structureOfRecordView, type CuratedStructureView, type StructureOfRecordView } from './structureOfRecord.ts';

/** The headline of each label (decision 56 and the card): S1 a known compound, S2 an expected analogue. */
export const LABEL_HEADLINES: Readonly<Record<CuratedMatchLabel, string>> = {
  S1: 'Known compound (curated match)',
  S2: 'Expected analogue (curated match, not claimed identical)',
  S3: 'Related cluster, partial (name and class only, as an analog)',
  S4: 'No qualifying curated match',
};

/** A cluster the lookup judged and no entry qualified for: decision 56's words. */
export const NO_MATCH_WORDS = 'No qualifying curated match (absence is not evidence of novelty).';

/** The two chemistries the page can show for a cluster whose structure of record is curated. */
export const CURATED_TAB_LABEL = 'Curated compounds';
export const PREDICTED_TAB_LABEL = 'Predicted (superseded)';

/** What the curated pane says when a compound has no structure the record could draw (it is named only). */
export const NAMED_ONLY_WORDS = 'Named by the curated record without a structure:';

/** The headline of a match view, or `null` when the dataset says nothing of a curated match (a summary written before it: nothing is said). */
export function curatedHeadline(match: CuratedMatchView | null): { label: CuratedMatchLabel | 'none' | 'not_searched'; words: string } | null {
  if (!match || match.state === 'not_recorded') return null;
  if (match.state === 'not_searched') return { label: 'not_searched', words: match.note };
  if (match.state === 'no_record') return { label: 'none', words: NO_MATCH_WORDS };
  const entries = [match.best.mibig, match.best.funbgcs].filter((v): v is string => v !== null).join(' and ');
  return { label: match.label, words: `${LABEL_HEADLINES[match.label]}${entries ? `: ${entries}` : ''}` };
}

/** A reference as MIBiG writes it (`doi:10.1016/j.x`, `pubmed:20225828`): a link only where the form is certain, else the text as recorded. */
export function referenceLink(reference: string): { text: string; href: string | null } {
  const doi = /^doi:(10\.\d{4,9}\/\S+)$/i.exec(reference);
  if (doi) return { text: reference, href: `https://doi.org/${doi[1].split('/').map(encodeURIComponent).join('/')}` };
  const pubmed = /^pubmed:(\d{1,9})$/i.exec(reference);
  if (pubmed) return { text: reference, href: `https://pubmed.ncbi.nlm.nih.gov/${pubmed[1]}/` };
  return { text: reference, href: null };
}

export interface CuratedCompoundCard {
  structure: CuratedStructureView;
  /** The one short note of a source a reader must be warned about (a retired entry, a name resolved through PubChem); null for an active MIBiG structure (T769). */
  sourceNote: string | null;
  /** The entries that name the compound besides the one its structure comes from (`curated:mibig:BGC0002173` is named by `mibig:BGC0002173`: nothing to add). */
  alsoNamedBy: string[];
  /** The observations to list (MIBiG's curated bioactivities, the panel's alone): the bioactivity step's where it has the compound, else the join's own. */
  observations: Array<{ name: string; state: string; references: string[] }>;
}

export interface CuratedChemistryView {
  match: CuratedMatchView | null;
  headline: ReturnType<typeof curatedHeadline>;
  structureOfRecord: StructureOfRecordView | null;
  /** The cards of the curated compounds that have a structure; empty when the structure of record is not curated. */
  compounds: CuratedCompoundCard[];
  /** The compounds the record names with no structure. */
  namedOnly: string[];
  /** The cluster's id, for the links to the other tabs. */
  bgcId: string;
  /** The classification step's per-compound block is drawn on the Chemical Classification tab, and the bioactivity step's on the Bioactivity & Properties tab (T627: they are not repeated here). */
  classesOnTab: boolean;
  propertiesOnTab: boolean;
  /** The page shows a switch between the curated and the predicted chemistry exactly when there is curated chemistry to show. */
  hasCurated: boolean;
  /** The structure of record is curated (S1) or a curated analogue (S2): the panel's heading is drawn for it, with or without a compound that has a structure (T769). */
  curatedBasis: boolean;
  /** The entries of the best curated match, as recorded (`BGC0002173`, `FBGC00466`): the one line that names the reference of the structure of record (T769). */
  entries: string[];
}

const observationState = (observed: boolean | null): string => (observed === true ? 'observed' : observed === false ? 'tested, not observed' : 'not stated');

/** The curated chemistry of one cluster, or `null` when the dataset records neither a curated match nor a structure of record for it. */
export function curatedChemistryView(bgc: ConsolidatedBGC | null | undefined): CuratedChemistryView | null {
  if (!bgc) return null;
  const match = curatedMatch(bgc);
  const headline = curatedHeadline(match);
  const sor = structureOfRecordView(bgc.structure_prediction);
  if (!headline && !sor) return null;
  const curated = sor !== null && (sor.basis === 'curated' || sor.basis === 'curated_analogue');
  const classification = curatedClassificationView(bgc.chemical_classification);
  const profile = curatedProfileView(bgc.bioactivity_properties);
  const structures = curated ? sor.structures : [];
  const compounds = structures.map((structure): CuratedCompoundCard => {
    const profileOf = profile?.compounds.find((c) => c.key === structure.key) ?? null;
    return {
      structure,
      sourceNote: STRUCTURE_SOURCE_NOTES[structure.structureSource] ?? null,
      alsoNamedBy: structure.sources.filter((source) => structure.origin !== `curated:${source}`),
      observations: profileOf ? profileOf.observations : structure.bioactivities.map((b) => ({ name: b.name, state: observationState(b.observed), references: b.references })),
    };
  });
  const shown = new Set(structures.map((s) => s.name));
  return {
    match,
    headline,
    structureOfRecord: sor,
    compounds,
    namedOnly: curated && sor ? sor.compoundNames.filter((name) => !shown.has(name)) : [],
    bgcId: bgc.consolidated_id,
    classesOnTab: classification !== null,
    propertiesOnTab: profile !== null,
    hasCurated: compounds.length > 0,
    curatedBasis: curated,
    entries: match !== null && match.state === 'matched' ? [match.best.mibig, match.best.funbgcs].filter((entry): entry is string => entry !== null) : [],
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The Explorer's facets (T606): the curated label, the source that gave it and the basis of the structure of record
// ---------------------------------------------------------------------------------------------------------------------

export type CuratedLabelFacet = CuratedMatchLabel | 'none' | 'not_searched' | 'not_recorded';
export type CuratedSourceFacet = 'mibig' | 'funbgcs' | 'both' | 'none' | 'not_recorded';
export type StructureBasisFacet = 'curated' | 'curated_analogue' | 'predicted' | 'none' | 'not_recorded';

export interface CuratedFacets {
  label: CuratedLabelFacet;
  source: CuratedSourceFacet;
  basis: StructureBasisFacet;
}

export const LABEL_FACET_WORDS: Readonly<Record<CuratedLabelFacet, string>> = {
  S1: 'S1 known compound',
  S2: 'S2 expected analogue',
  S3: 'S3 related, partial',
  S4: 'S4 weak',
  none: 'No qualifying match',
  not_searched: 'Not searched',
  not_recorded: 'Not recorded',
};
export const SOURCE_FACET_WORDS: Readonly<Record<CuratedSourceFacet, string>> = {
  mibig: 'MIBiG',
  funbgcs: 'FunBGCs',
  both: 'Both agree',
  none: 'No deciding entry',
  not_recorded: 'Not recorded',
};
export const BASIS_FACET_WORDS: Readonly<Record<StructureBasisFacet, string>> = {
  curated: 'Curated compound set (S1)',
  curated_analogue: 'Curated analogue (S2)',
  predicted: 'Predicted structure',
  none: 'No structure',
  not_recorded: 'Not recorded',
};

/** The three facet values of a cluster, each `not_recorded` where the dataset records nothing (never inferred). */
export function curatedFacets(bgc: ConsolidatedBGC): CuratedFacets {
  const match = curatedMatch(bgc);
  const basis = structureOfRecordView(bgc.structure_prediction)?.basis ?? 'not_recorded';
  if (!match || match.state === 'not_recorded') return { label: 'not_recorded', source: 'not_recorded', basis };
  if (match.state === 'not_searched') return { label: 'not_searched', source: 'not_recorded', basis };
  if (match.state === 'no_record') return { label: 'none', source: 'none', basis };
  return { label: match.label, source: match.best.labelSource, basis };
}

/** True when a cluster passes the three facets (`'All'` passes everything). */
export function passesCuratedFacets(bgc: ConsolidatedBGC, label: string, source: string, basis: string): boolean {
  if (label === 'All' && source === 'All' && basis === 'All') return true;
  const facets = curatedFacets(bgc);
  return (label === 'All' || facets.label === label) && (source === 'All' || facets.source === source) && (basis === 'All' || facets.basis === basis);
}

/** The values a facet offers: those some cluster has, except `not_recorded` alone (a facet nothing recorded is not drawn: T431). */
export function curatedFacetOptions(bgcs: ConsolidatedBGC[]): { labels: CuratedLabelFacet[]; sources: CuratedSourceFacet[]; bases: StructureBasisFacet[] } {
  const all = bgcs.map(curatedFacets);
  const pick = <T extends string>(values: T[], order: readonly T[]): T[] => {
    const present = order.filter((v) => values.includes(v));
    return present.length === 1 && present[0] === 'not_recorded' ? [] : present;
  };
  return {
    labels: pick(all.map((f) => f.label), Object.keys(LABEL_FACET_WORDS) as CuratedLabelFacet[]),
    sources: pick(all.map((f) => f.source), Object.keys(SOURCE_FACET_WORDS) as CuratedSourceFacet[]),
    bases: pick(all.map((f) => f.basis), Object.keys(BASIS_FACET_WORDS) as StructureBasisFacet[]),
  };
}
