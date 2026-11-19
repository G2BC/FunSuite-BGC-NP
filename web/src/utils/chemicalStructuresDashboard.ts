/**
 * Section 5 of a dashboard, Chemical Structures (T802; `docs/redesign/proposal.md` section 6.18, the function `chemical_structures` of `docs/redesign/tools/build_sections.py`): the structures of record
 * of the detected clusters, how the route decided what ran, what the A-domain predictors called, how well BGC-MAP matched, the closest characterised clusters and antiSMASH's own core structures.
 *
 * One view model, `chemicalStructuresView`. It reads each cluster through the readers the app already has (`structureOfRecord.ts` for the curated compounds and their drawings, `predictedStructure.ts`
 * for a predicted scaffold, `structureRoute.ts` for the route, the cores, the analog hits and the hints) and hands the components DATA. A panel the result has no records for is not in the list;
 * a cluster with no structure of record has no card; a result written before the join of Chemical Structure and BGC Annotate shows the predicted scaffold as it always did.
 *
 * What a dashboard does NOT claim: a structure is not an identification, a predicted structure is a core scaffold and not the final metabolite, an analog hit is a name and not a structure, and the two
 * numbers of the two sources of analog hits are not comparable (each source has its own list and its own bars). BGC-MAP's score is shown with its training-set caveat.
 *
 * Pure: no rendering, so `chemicalStructuresDashboard.test.mjs` runs it without a browser over the real records of the approved page.
 */
import type { ConsolidatedBGC, StructureRoute } from '../types/bgc';
import { CURATED_DRAWING_NOT_EMBEDDED, structureOfRecordView } from './structureOfRecord.ts';
import { coreDomainsPanel } from './bgcAnnotationDashboard.ts';
import type { ClusterInput, DomainsPanel } from './bgcAnnotationDashboard.ts';
import { predictedStructure } from './predictedStructure.ts';
import { ROUTE_WORDS, STRUCTURE_ROUTES, aDomainsOfRecord, analogHits, coreEvidence, hintDrawingName, hintSmiles, recordedRoute } from './structureRoute.ts';
import type { HintGroupView } from './structureRoute.ts';
import { tally, tallyBy } from './dashboardTallies.ts';
import type { CompoundKind } from './compoundMarks.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;

/** The scaffold of a cluster has no name of its own: it is named by its cluster. */
export const scaffoldName = (shortId: string): string => `${shortId} scaffold`;

/** The colour of each route in the donut (hex: a sector is outlined, and the route's words stand beside it). */
const ROUTE_TONES: Readonly<Record<StructureRoute, string>> = {
  A_ASSEMBLE: '#b45309',
  A_PARTIAL: '#f59e0b',
  B_HOMOLOGY: '#6366f1',
  B_CLASS: '#94a3b8',
  REVIEW: '#ec4899',
  SKIP: '#cbd5e1',
};

/** One structure of record as a card of the first panel. */
export interface StructureCardView {
  key: string;
  clusterId: string;
  shortId: string;
  kind: CompoundKind;
  name: string;
  /** PIKAChU's or RAIChU's drawing, as markup for `structureImageSrc`; `null` where there is none. */
  drawing: string | null;
  /** Why there is no drawing, in the record's words or the one fixed sentence; `null` with a drawing. */
  drawingNote: string | null;
  alt: string;
  /** The formula and the mass of a curated compound; the monomers and the mass of a predicted scaffold. */
  facts: string;
  /** `curated: mibig`, `predicted core scaffold, 2 alternatives`. */
  source: string;
}

export interface StructuresPanel {
  kind: 'structures';
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
  cards: StructureCardView[];
}

export interface RoutesPanel {
  kind: 'routes';
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
  parts: { key: string; word: string; count: number; tone: string }[];
  total: number;
}

export interface SubstratesPanel {
  kind: 'substrates';
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
  /** A table of every A domain with a call, for a few domains; bars for many. */
  table: { tools: { id: string; word: string }[]; rows: { key: string; cluster: string; locus: string; calls: Record<string, string> }[] } | null;
  bars: { predictors: { key: string; label: string; count: number }[]; substrates: { key: string; label: string; count: number }[] } | null;
}

export interface BgcMapPanel {
  kind: 'bgcmap';
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
  rows: { key: string; label: string; score: number }[];
}

export interface AnalogsPanel {
  kind: 'analogs';
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
  groups: { key: string; words: string; tone: string; rows: { key: string; cluster: string | null; accession: string; value: number; words: string }[] }[];
}

export interface HintsPanel {
  kind: 'hints';
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
  /** How many distinct structures the clusters have: the cards are the most shared of them. */
  total: number;
  cards: { key: string; polymer: string; drawing: string; alt: string; clusters: string[] }[];
}

export type ChemicalStructuresPanel = StructuresPanel | RoutesPanel | SubstratesPanel | BgcMapPanel | AnalogsPanel | DomainsPanel | HintsPanel;

export interface ChemicalStructuresView {
  figures: { value: string | number | null; label: string }[];
  panels: ChemicalStructuresPanel[];
  /** What each compound is, in the order of the cards: the marks of the cards and of section 7 are drawn from it. */
  kinds: CompoundKind[];
}

/** The most A domains the page lists in a table: more are charted. */
export const A_DOMAIN_TABLE_MAX = 14;
/** The analog hits of each source the panel draws, and the most hints. */
const ANALOGS_SHOWN = 4;
const HINTS_SHOWN = 10;

const TOOL_WORDS: Readonly<Record<string, string>> = { antiSMASH_NRPSPredictor: 'antiSMASH', 'Stachelhaus-NN': 'Stachelhaus-NN', MASPR: 'MASPR', PARAS: 'PARAS' };
const TOOL_ORDER = ['antiSMASH_NRPSPredictor', 'Stachelhaus-NN', 'MASPR', 'PARAS'];

/** The cards of one cluster: its curated compounds, then its predicted scaffold when that is its structure of record. */
export function structureCards(cluster: ClusterInput): StructureCardView[] {
  const cards: StructureCardView[] = [];
  const id = cluster.bgc.consolidated_id;
  const record = structureOfRecordView(cluster.bgc.structure_prediction);
  if (record !== null && (record.basis === 'curated' || record.basis === 'curated_analogue')) {
    for (const structure of record.structures) {
      const drawn = structure.drawing.state === 'drawn' ? structure.drawing.markup : null;
      cards.push({
        key: `${id}:${structure.key}`,
        clusterId: id,
        shortId: cluster.shortId,
        kind: 'curated',
        name: structure.name,
        drawing: drawn,
        drawingNote: drawn !== null ? null : structure.drawing.state === 'not_drawn' ? structure.drawing.reason : structure.drawing.state === 'not_embedded' ? CURATED_DRAWING_NOT_EMBEDDED(structure.drawing.file) : 'no drawing recorded',
        alt: `Structure of ${structure.name}`,
        facts: `${structure.formula ?? ''}${structure.mass !== null ? ` ${structure.mass.toFixed(2)} Da` : ''}`.trim(),
        source: `curated: ${structure.structureSource}`,
      });
    }
  }
  const predicted = predictedStructure(cluster.bgc);
  if (predicted !== null) {
    cards.push({
      key: `${id}:predicted`,
      clusterId: id,
      shortId: cluster.shortId,
      kind: 'predicted',
      name: scaffoldName(cluster.shortId),
      drawing: predicted.drawing,
      drawingNote: predicted.drawing === null ? 'no drawing recorded' : null,
      alt: `Predicted core scaffold of ${cluster.shortId}`,
      facts: `${predicted.monomers !== null ? plural(predicted.monomers, 'monomer', 'monomers') : ''}${predicted.mass !== null ? ` ${predicted.mass.toFixed(2)} Da` : ''}`.trim(),
      source: `predicted core scaffold${predicted.alternatives > 0 ? `, ${plural(predicted.alternatives, 'alternative', 'alternatives')}` : ''}`,
    });
  }
  return cards;
}

function substratesPanel(clusters: readonly ClusterInput[]): SubstratesPanel | null {
  // every A domain of the record, on a core's gene or not (T805: the mock-up's 45 A domains of 19 clusters; the cores' own domains were 42 of 18)
  const domains = clusters.flatMap((cluster) => aDomainsOfRecord(cluster.bgc.structure_prediction).map((domain) => ({ cluster: cluster.shortId, locus: domain.locusTag ?? '', domain })));
  if (domains.length === 0) return null;
  if (domains.length <= A_DOMAIN_TABLE_MAX) {
    const tools = TOOL_ORDER.filter((tool) => domains.some((entry) => entry.domain.calls.some((call) => call.tool === tool)));
    return {
      kind: 'substrates',
      key: 'substrates',
      title: 'A-domain substrates',
      unit: 'the substrate each predictor called',
      rule: null,
      span: 4,
      table: {
        tools: tools.map((tool) => ({ id: tool, word: TOOL_WORDS[tool] ?? tool })),
        rows: domains.map((entry, i) => ({ key: `${entry.cluster}:${entry.domain.domainId ?? i}`, cluster: entry.cluster, locus: entry.locus.slice(-6), calls: Object.fromEntries(entry.domain.calls.map((call) => [call.tool, call.substrate])) })),
      },
      bars: null,
    };
  }
  const predictors = tally(domains.flatMap((entry) => (entry.domain.calls.length === 0 ? [] : [new Set(entry.domain.calls.map((call) => call.tool)).size])));
  const substrates = tally(domains.flatMap((entry) => (entry.domain.headline === null ? [] : [entry.domain.headline])));
  return {
    kind: 'substrates',
    key: 'substrates',
    title: 'A-domain substrates',
    unit: `${n0(domains.length)} A domains of ${plural(new Set(domains.map((entry) => entry.cluster)).size, 'cluster', 'clusters')}; then the 10 most frequent of ${n0(substrates.length)} substrates`,
    rule: null,
    span: 4,
    table: null,
    bars: {
      predictors: [...predictors].sort((a, b) => a[0] - b[0]).map(([n, count]) => ({ key: String(n), label: `${n} predictor${n === 1 ? '' : 's'}`, count })),
      substrates: substrates.slice(0, 10).map(([name, count]) => ({ key: name, label: name, count })),
    },
  };
}

const ANALOG_SOURCES: readonly { key: string; words: string; tone: string }[] = [
  { key: 'mibig_knownclusterblast', words: 'MIBiG, KnownClusterBlast similarity (%)', tone: '#6366f1' },
  { key: 'funbgcex_similar_bgc', words: 'FunBGCs, FunBGCeX score', tone: '#0e7490' },
];

function analogsPanel(clusters: readonly ClusterInput[]): AnalogsPanel | null {
  const scored = clusters.flatMap((cluster) => {
    const hits = analogHits(cluster.bgc.structure_prediction);
    return hits !== null && hits.state === 'hits' ? hits.hits.filter((hit) => hit.similarityValue !== null && hit.accession !== null).map((hit) => ({ cluster: cluster.shortId, hit })) : [];
  });
  const groups = ANALOG_SOURCES.map((source) => ({
    key: source.key,
    words: source.words,
    tone: source.tone,
    rows: scored
      .filter((entry) => entry.hit.sourceKey === source.key)
      .sort((a, b) => (b.hit.similarityValue as number) - (a.hit.similarityValue as number))
      .slice(0, ANALOGS_SHOWN)
      .map((entry, i) => ({ key: `${entry.cluster}:${entry.hit.accession}:${i}`, cluster: clusters.length > 1 ? entry.cluster : null, accession: entry.hit.accession as string, value: entry.hit.similarityValue as number, words: `${entry.hit.name ?? entry.hit.accession}: ${entry.hit.similarity}` })),
  })).filter((group) => group.rows.length > 0);
  if (groups.length === 0) return null;
  return {
    kind: 'analogs',
    key: 'analogs',
    title: 'Closest characterized clusters',
    unit: `a name, not a structure; ${groups.length > 1 ? (clusters.length > 1 ? 'the 4 highest of each source, whose two numbers are not comparable' : 'the numbers of the two sources are not comparable') : 'the similarity as the tool gives it'}`,
    rule: 'CS-9',
    span: 4,
    groups,
  };
}

function hintsPanel(clusters: readonly ClusterInput[]): HintsPanel | null {
  const bySmiles = new Map<string, { group: HintGroupView; markup: string; clusters: string[] }>();
  for (const cluster of clusters) {
    const view = hintSmiles(cluster.bgc.structure_prediction);
    if (view === null || view.state !== 'hints') continue;
    for (const group of view.groups) {
      if (group.drawing.state !== 'drawn') continue;
      const known = bySmiles.get(group.smiles) ?? { group, markup: group.drawing.markup, clusters: [] };
      if (!known.clusters.includes(cluster.shortId)) known.clusters.push(cluster.shortId);
      bySmiles.set(group.smiles, known);
    }
  }
  if (bySmiles.size === 0) return null;
  const shown = [...bySmiles.values()].sort((a, b) => b.clusters.length - a.clusters.length).slice(0, HINTS_SHOWN);
  return {
    kind: 'hints',
    key: 'hints',
    title: "antiSMASH's core structures",
    unit: `assuming collinear assembly: not a prediction; a wildcard atom is drawn as *${bySmiles.size > shown.length ? `; the ${shown.length} most shared of ${bySmiles.size}` : ''}`,
    rule: 'CS-9',
    span: 12,
    total: bySmiles.size,
    cards: shown.map((entry, i) => ({ key: `${entry.group.smiles}:${i}`, polymer: entry.group.polymer ?? '', drawing: entry.markup, alt: hintDrawingName(entry.group), clusters: entry.clusters })),
  };
}

/** The cluster's structure of record is held (curated, a curated analogue or predicted): for the heading figure. */
function holdsStructure(bgc: ConsolidatedBGC): boolean {
  const record = structureOfRecordView(bgc.structure_prediction);
  if (record !== null) return record.basis === 'curated' || record.basis === 'curated_analogue' || (record.basis === 'predicted' && predictedStructure(bgc) !== null);
  return predictedStructure(bgc) !== null;
}

/**
 * Section 5 of a dashboard. `null` for an element with no detected cluster. The panels are in the order of the approved page: the structures of record, the structure route (for more than one
 * cluster), A-domain substrates, BGC-MAP, the closest characterized clusters, for a GENOME the domain architecture of the cores (a Starship draws it in section 4, beside the cores it counts)
 * and antiSMASH's core structures.
 */
export function chemicalStructuresView(input: { clusters: readonly ClusterInput[]; kind?: 'genome' | 'starship' }): ChemicalStructuresView | null {
  const { clusters, kind = 'starship' } = input;
  if (clusters.length === 0) return null;
  const cards = clusters.flatMap(structureCards);
  const curated = cards.filter((card) => card.kind === 'curated');
  const predicted = cards.filter((card) => card.kind === 'predicted');
  const routes = tallyBy(
    clusters.map((cluster) => recordedRoute(cluster.bgc.structure_prediction)),
    (route) => route,
  );
  const scores = clusters.flatMap((cluster) => {
    const p = predictedStructure(cluster.bgc);
    return p !== null && p.bgcMapScore !== null ? [{ key: cluster.shortId, label: cluster.shortId, score: p.bgcMapScore }] : [];
  });
  const cores = clusters.reduce((sum, cluster) => {
    const evidence = coreEvidence(cluster.bgc.structure_prediction);
    return sum + (evidence !== null && evidence.state === 'rows' ? evidence.rows.length : 0);
  }, 0);
  const hints = hintsPanel(clusters);
  const panels: (ChemicalStructuresPanel | null)[] = [
    cards.length === 0
      ? null
      : {
          kind: 'structures',
          key: 'structures',
          title: curated.length < cards.length ? 'Structures of record' : 'Compounds of the structure of record',
          unit: curated.length < cards.length ? "the pipeline's own drawings: PIKAChU's of a curated compound, RAIChU's of a predicted scaffold" : "the pipeline's own drawings (PIKAChU)",
          rule: 'CJ-1',
          span: cards.length > 3 ? 12 : 8,
          cards,
        },
    clusters.length > 1 && routes.length > 0
      ? {
          kind: 'routes',
          key: 'routes',
          title: 'Structure route',
          unit: 'clusters',
          rule: 'CS-5',
          span: 4,
          parts: STRUCTURE_ROUTES.filter((route) => routes.some(([name]) => name === route)).map((route) => ({ key: route, word: ROUTE_WORDS[route], count: routes.find(([name]) => name === route)?.[1] ?? 0, tone: ROUTE_TONES[route] })),
          total: routes.reduce((sum, [, n]) => sum + n, 0),
        }
      : null,
    substratesPanel(clusters),
    scores.length === 0 ? null : { kind: 'bgcmap', key: 'bgcmap', title: 'BGC-MAP match score', unit: 'predicted scaffolds', rule: 'CS-12', span: 4, rows: scores },
    analogsPanel(clusters),
    kind === 'genome' ? coreDomainsPanel(clusters, { key: 'domains', title: 'Domain architecture of the cores', span: 12 }) : null,
    hints,
  ];
  const firstRoute = recordedRoute(clusters[0].bgc.structure_prediction);
  return {
    figures: [
      { value: clusters.filter((cluster) => holdsStructure(cluster.bgc)).length || null, label: 'with a structure of record' },
      { value: curated.length || null, label: 'curated compounds' },
      { value: predicted.length || null, label: 'predicted scaffolds' },
      { value: cores || null, label: cores === 1 ? 'core enzyme' : 'core enzymes' },
      { value: hints === null ? null : hints.total || null, label: 'antiSMASH core structures' },
      { value: clusters.length === 1 && firstRoute !== null ? ROUTE_WORDS[firstRoute] : null, label: 'route' },
    ],
    panels: panels.filter((panel): panel is ChemicalStructuresPanel => panel !== null),
    kinds: cards.map((card) => card.kind),
  };
}
