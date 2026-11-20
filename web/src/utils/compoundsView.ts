/**
 * What the `Compounds` view of a genome draws (T807, `docs/redesign/proposal.md` §6.1 and §6.5; the one view of the redesign with no approved mock-up, so its layout is this module's and the page's own).
 *
 * The view is the whole-sample list of the structures of record: every compound of every cluster, drawn as a card, with the chemical-space scatter and the bioactivity radar beside it. It is NOT
 * a new computation. The compounds are the ones the genome dashboard's section Chemical Structures draws (`utils/chemicalStructuresDashboard.ts` `structureCards`, over the same clusters in the same order),
 * so a compound has the same name, the same drawing and the same mark (`utils/compoundMarks.ts`) here as there; each is joined, by its key, to the classes and the properties the Chemistry set of the
 * `Clusters` table already reads (`utils/clusterChemistry.ts`), and the filters are facets of the cluster the compound comes from, read the way the cluster table reads its own
 * (`utils/explorerFilters.ts`, `utils/curatedChemistry.ts`). Nothing is read from a record here: every fact has its one reader.
 *
 * THE MARK IS THE COMPOUND'S POSITION AMONG ALL THE COMPOUNDS OF THE SAMPLE, never among the ones a filter leaves: a compound keeps its colour and its shape when the list is filtered, and it is the
 * mark it has on the dashboard (`entry.index`).
 *
 * THE FILTERS are the address's (`utils/viewRoute.ts`: `class`, `basis`, `label`, `source` and `route`, WB-13), and a facet is offered only where it can change the list: a facet whose compounds all
 * have one value is not drawn, and an address that names it reads as `All` (an address typed or shared by hand hides no compound by a word nobody can see or undo). They select CLUSTERS, so a cluster with
 * several curated compounds keeps all of them; the scatter and the radar follow the same clusters, so one filter is one page.
 *
 * Pure: the readers are imported with their `.ts` names, so `compoundsView.test.mjs` runs it without a browser.
 */
import type { ConsolidatedBGC, ConsolidatedSampleReport } from '../types/bgc';
import { bioactivityScores } from './bioactivityScores.ts';
import type { BioactivityScore } from './bioactivityScores.ts';
import { structureCards } from './chemicalStructuresDashboard.ts';
import type { StructureCardView } from './chemicalStructuresDashboard.ts';
import { chemicalSpacePoints } from './chemicalSpace.ts';
import { chemistryRow } from './clusterChemistry.ts';
import type { ChemistryCompound } from './clusterChemistry.ts';
import { tableFacts } from './clusterTable.ts';
import { compoundKeys, compoundMarks } from './compoundMarks.ts';
import type { CompoundKind, CompoundMarkSpec } from './compoundMarks.ts';
import { PREDICTED_STRUCTURE_ROW } from './curatedClassification.ts';
import { BASIS_FACET_WORDS, LABEL_FACET_WORDS, SOURCE_FACET_WORDS, curatedFacets } from './curatedChemistry.ts';
import { NO_FILTER } from './explorerFilters.ts';
import { genomeClusters } from './genomeBgcPrediction.ts';
import type { GenomeCluster } from './genomeBgcPrediction.ts';
import { predictedStructure } from './predictedStructure.ts';
import { isPartialStructure } from './structureCompleteness.ts';
import type { StructureScopeView } from './structureCompleteness.ts';
import { GROUP_WORDS, STRUCTURE_ROUTES, routeGroupOf } from './structureRoute.ts';
import type { RouteGroupId } from './structureRoute.ts';
import { choiceOf } from './viewRoute.ts';
import type { ViewQuery } from './viewRoute.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;

/** The page's one heading. */
export const COMPOUNDS_TITLE = 'Compounds';

/**
 * The window in which the column of the scatter keeps its place beside the cards while they scroll: wide enough for two columns (1100 px, the app's own breakpoint) and tall enough to hold the column,
 * about 600 px, with the sticky header (about 110 px) above it. `index.css` spells the same query for `.compounds-space`, and a test keeps the two equal; with the radar below the scatter the
 * column is taller than any window, so the page marks it `data-sticky="false"`.
 */
export const COMPOUNDS_STICKY_QUERY = '(min-width: 1100px) and (min-height: 760px)';

/** One compound of the sample, as a card: what the dashboard's card holds, with its classes and properties from the Chemistry set's reader. */
export interface CompoundEntry {
  /** Unique over the sample: the dashboard card's key (`<cluster id>:<compound key>`, or `<cluster id>:predicted`). */
  key: string;
  /** The position among every compound of the sample, which decides its mark; a filter never changes it. */
  index: number;
  kind: CompoundKind;
  name: string;
  clusterId: string;
  shortId: string;
  classWord: string;
  /** The pipeline's drawing, as markup for `structureImageSrc`, or `null` and the reason in `drawingNote`. */
  drawing: string | null;
  drawingNote: string | null;
  alt: string;
  /** The formula and mass of a curated compound; the monomers and mass of a predicted scaffold. */
  facts: string;
  /** `curated: mibig`, `predicted core scaffold, 2 alternatives`. */
  source: string;
  /** The basis of the structure of record in the Chemistry set's words (`Curated analogue (S2)`); `null` where the dataset records none. */
  basis: string | null;
  /** What a predicted structure is OF (the Core scaffold chip); `null` for a curated compound and for a record that has none. */
  scope: StructureScopeView | null;
  /** A predicted structure with a wildcard atom: kept, drawn, never scored (CS-8). */
  partial: boolean;
  npclassifier: string[];
  classyfire: string[];
  stereoFree: boolean;
  qed: number | null;
  logp: number | null;
  tpsa: number | null;
  lipinski: number | null;
  /** The cluster's top predicted bioactivity, for the compound that is the cluster's own prediction; `null` otherwise. */
  topBioactivity: BioactivityScore | null;
  /** The structure route of the cluster in the interface's words (`Class only`, `Assembled`); an older report's old word. */
  routeWord: string;
  bgc: ConsolidatedBGC;
}

/** The key the Chemistry set's reader gives a compound of the dashboard card `card`. */
function chemistryKeyOf(card: StructureCardView): string {
  return card.kind === 'predicted' ? PREDICTED_STRUCTURE_ROW : card.key.slice(card.clusterId.length + 1);
}

/** The compounds of the clusters, in the dashboard's order. The clusters are the detected ones, as the dashboard reads them (`genomeClusters`). */
export function compoundEntries(clusters: readonly GenomeCluster[]): CompoundEntry[] {
  const entries: CompoundEntry[] = [];
  for (const cluster of clusters) {
    const cards = structureCards(cluster);
    if (cards.length === 0) continue;
    const row = chemistryRow(cluster.bgc);
    const chemistry = new Map<string, ChemistryCompound>(row.compounds.map((compound) => [compound.key, compound] as const));
    const partial = isPartialStructure(cluster.bgc.structure_prediction);
    for (const card of cards) {
      const chem = chemistry.get(chemistryKeyOf(card));
      entries.push({
        key: card.key,
        index: entries.length,
        kind: card.kind,
        name: card.name,
        clusterId: card.clusterId,
        shortId: card.shortId,
        classWord: cluster.classWord,
        drawing: card.drawing,
        drawingNote: card.drawingNote,
        alt: card.alt,
        facts: card.facts,
        source: card.source,
        basis: row.basis,
        scope: card.kind === 'predicted' ? (predictedStructure(cluster.bgc)?.scope ?? chem?.scope ?? null) : null,
        partial: card.kind === 'predicted' && partial,
        npclassifier: chem?.npclassifier ?? [],
        classyfire: chem?.classyfire ?? [],
        stereoFree: chem?.stereoFree ?? false,
        qed: chem?.qed ?? null,
        logp: chem?.logp ?? null,
        tpsa: chem?.tpsa ?? null,
        lipinski: chem?.lipinski ?? null,
        topBioactivity: card.kind === 'predicted' ? row.topBioactivity : null,
        routeWord: row.routeWord ?? GROUP_WORDS[routeGroupOf(cluster.bgc)],
        bgc: cluster.bgc,
      });
    }
  }
  return entries;
}

// ---------------------------------------------------------------------------------------------------------------------
// The facets
// ---------------------------------------------------------------------------------------------------------------------

export const COMPOUND_FACETS = ['class', 'basis', 'route', 'label', 'source'] as const;
export type CompoundFacetName = (typeof COMPOUND_FACETS)[number];

/** The words of the controls: the accessible name and the option that lets everything through. */
export const FACET_WORDS: Readonly<Record<CompoundFacetName, { name: string; all: string }>> = {
  class: { name: 'Filter compounds by biosynthetic class', all: 'All Biosynthetic Classes' },
  basis: { name: 'Filter compounds by structure basis', all: 'All structure bases' },
  route: { name: 'Filter compounds by structure route', all: 'All structure routes' },
  label: { name: 'Filter compounds by curated match label', all: 'All curated labels' },
  source: { name: 'Filter compounds by curated match source', all: 'All curated sources' },
};

export interface FacetOption {
  value: string;
  words: string;
  /** The compounds of the sample whose cluster has this value, whatever the other filters say. */
  count: number;
}

export interface CompoundFacet {
  name: CompoundFacetName;
  ariaLabel: string;
  allWords: string;
  options: FacetOption[];
  /** `NO_FILTER`, or the value of an option. */
  value: string;
}

/** The value a cluster has for a facet, or `null` where it has none to say; and the words and the order of the values. */
function valueOf(name: CompoundFacetName, bgc: ConsolidatedBGC): string | null {
  switch (name) {
    case 'class':
      return typeof bgc.consensus_class === 'string' && bgc.consensus_class !== '' ? bgc.consensus_class : null;
    case 'basis':
      return curatedFacets(bgc).basis;
    case 'label':
      return curatedFacets(bgc).label;
    case 'source':
      return curatedFacets(bgc).source;
    case 'route':
      return routeGroupOf(bgc);
  }
}

const wordsOf = (name: CompoundFacetName, value: string): string => {
  switch (name) {
    case 'class':
      return value;
    case 'basis':
      return BASIS_FACET_WORDS[value as keyof typeof BASIS_FACET_WORDS] ?? value;
    case 'label':
      return LABEL_FACET_WORDS[value as keyof typeof LABEL_FACET_WORDS] ?? value;
    case 'source':
      return SOURCE_FACET_WORDS[value as keyof typeof SOURCE_FACET_WORDS] ?? value;
    case 'route':
      return GROUP_WORDS[value as RouteGroupId] ?? value;
  }
};

/** The order the values of a facet are listed in: the module's own tables for the curated ones and the route, the class words alphabetically. */
function orderOf(name: CompoundFacetName, values: readonly string[]): string[] {
  const unique = [...new Set(values)];
  const table: readonly string[] | null =
    name === 'basis' ? Object.keys(BASIS_FACET_WORDS) : name === 'label' ? Object.keys(LABEL_FACET_WORDS) : name === 'source' ? Object.keys(SOURCE_FACET_WORDS) : name === 'route' ? [...STRUCTURE_ROUTES, ...Object.keys(GROUP_WORDS)] : null;
  if (table === null) return unique.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  return [...new Set(table)].filter((value) => unique.includes(value));
}

/** The facets of the compounds and what the address chose in each: only a facet with two values or more can change the list, and the others are not drawn. */
export function compoundFacets(entries: readonly CompoundEntry[], query: ViewQuery): CompoundFacet[] {
  const facets: CompoundFacet[] = [];
  for (const name of COMPOUND_FACETS) {
    const values = entries.flatMap((entry) => {
      const value = valueOf(name, entry.bgc);
      return value === null ? [] : [value];
    });
    const options = orderOf(name, values).map((value) => ({ value, words: wordsOf(name, value), count: values.filter((other) => other === value).length }));
    if (options.length < 2) continue;
    const wanted = choiceOf(query, name);
    facets.push({ name, ariaLabel: FACET_WORDS[name].name, allWords: FACET_WORDS[name].all, options, value: wanted !== '' && options.some((option) => option.value === wanted) ? wanted : NO_FILTER });
  }
  return facets;
}

/** Does the cluster pass every facet that is on? */
const passes = (bgc: ConsolidatedBGC, facets: readonly CompoundFacet[]): boolean => facets.every((facet) => facet.value === NO_FILTER || valueOf(facet.name, bgc) === facet.value);

// ---------------------------------------------------------------------------------------------------------------------
// The view
// ---------------------------------------------------------------------------------------------------------------------

export interface CompoundsHead {
  /** The sample's name, organism and strain, as the heading of the cluster table says them. */
  sample: string;
  organism: string;
  strain: string;
  /** `12 compounds`, then `6 curated compounds` and `6 predicted scaffolds` (a kind with none is left out), then `12 clusters`. */
  figures: string[];
}

export interface CompoundsView {
  head: CompoundsHead;
  /** Every compound of the sample, in the dashboard's order. */
  all: CompoundEntry[];
  /** The compounds of the clusters that pass the filters. */
  shown: CompoundEntry[];
  facets: CompoundFacet[];
  /** A filter is on. */
  filtered: boolean;
  /** `Showing 7 of 12 compounds`. */
  showing: string;
  /** The marks of the compounds, by `entry.index`: those of the dashboard's cards. */
  marks: CompoundMarkSpec[];
  /** What each compound is, in the order of `all` (the legend says it when the colour alone would not). */
  kinds: CompoundKind[];
  /** The legend of the kinds is drawn (more compounds than there are colours). */
  legend: boolean;
  /** The clusters the shown compounds come from, in order: what the scatter and the radar are drawn from. */
  clusters: ConsolidatedBGC[];
  /** The scatter has a point to draw for them (a compound with both a molecular weight and a QED). */
  scatter: boolean;
  /** Some cluster has the five bioactivity scores the radar averages. */
  radar: boolean;
}

export const showingWords = (shown: number, total: number): string => `Showing ${n0(shown)} of ${plural(total, 'compound', 'compounds')}`;

/** The `Compounds` view of a genome's dataset under the address's query. `sampleKey` is the key of the sample the page was served for (`null` for a file opened by hand). */
export function compoundsView(report: Pick<ConsolidatedSampleReport, 'bgcs' | 'sample_id' | 'metadata' | 'organism' | 'species' | 'strain'>, query: ViewQuery, sampleKey: string | null): CompoundsView {
  const clusters = genomeClusters(report);
  const all = compoundEntries(clusters);
  const facets = compoundFacets(all, query);
  const shown = all.filter((entry) => passes(entry.bgc, facets));
  const kinds = all.map((entry) => entry.kind);
  const shownClusters = [...new Map(shown.map((entry) => [entry.clusterId, entry.bgc] as const)).values()];
  const facts = tableFacts(report, sampleKey);
  const curated = all.filter((entry) => entry.kind === 'curated').length;
  const predicted = all.length - curated;
  return {
    head: {
      sample: facts.sample,
      organism: facts.organism,
      strain: facts.strain,
      figures: [
        plural(all.length, 'compound', 'compounds'),
        ...(curated > 0 ? [plural(curated, 'curated compound', 'curated compounds')] : []),
        ...(predicted > 0 ? [plural(predicted, 'predicted scaffold', 'predicted scaffolds')] : []),
        plural(new Set(all.map((entry) => entry.clusterId)).size, 'cluster', 'clusters'),
      ],
    },
    all,
    shown,
    facets,
    filtered: facets.some((facet) => facet.value !== NO_FILTER),
    showing: showingWords(shown.length, all.length),
    marks: compoundMarks(kinds),
    kinds,
    legend: compoundKeys(kinds).length > 0,
    clusters: shownClusters,
    scatter: chemicalSpacePoints(shownClusters).length > 0,
    radar: shownClusters.some((bgc) => bioactivityScores(bgc.bioactivity_properties) !== null),
  };
}

/** The patch that clears every filter of the view: the five names of the facets. */
export const CLEARED_COMPOUND_FILTERS: Readonly<Record<CompoundFacetName, null>> = { class: null, basis: null, route: null, label: null, source: null };
