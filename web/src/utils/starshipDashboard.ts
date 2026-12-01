/**
 * What the Starship dashboard draws, read from the dataset (T801; `docs/redesign/proposal.md` sections 6.4, 6.15 and 6.18, the functions `starship_page`, `gene_prediction`, `bgc_prediction` and
 * `gene_annotation` of `docs/redesign/tools/build_sections.py`): the head, the element map, the sections Gene Prediction, Gene Annotation and BGC Prediction, and the element record.
 *
 * This file reads the dataset through the readers the app already has (`utils/genePrediction.ts` for Gene Prediction's summary and its support list, `utils/annotationRecord.ts` through
 * `utils/dashboardGenes.ts` for the genes, `utils/goTerms.ts`, `utils/starshipComponents.ts`, `utils/toolStates.ts`, `utils/evidenceTier.ts`, `utils/starshipElement.ts`) and joins them into one
 * view model, `StarshipDashboardView`; `components/dashboard/starship/` draws the model and reads no record. The web computes no statistic: every figure is a count of records (the dashboards'
 * tallies, `utils/dashboardTallies.ts`) or a value the producer wrote, a value the dataset does not hold is `null` (and nothing is drawn for it, never a 0), and a block an older result lacks
 * (the gene support, the GO terms) is left out and the page draws what the result has. A Starship that is analysed without Gene Prediction is a genome (`utils/sampleKind.ts`) and has no page here.
 *
 * Pure: no rendering and no fetch (the final output's Starship summary arrives as `ElementView`), so `starshipDashboard.test.mjs` runs it without a browser over the real records of two
 * Starships and compares the numbers with the approved pages.
 */
import type { ConsolidatedBGC, ConsolidatedSampleReport, GenePredictionSummary } from '../types/bgc';
import { bgcAnnotateStates, classWordFor, hostContextLine } from './annotationRecord.ts';
import { bgcAnnotationView, elementPanels, hostLocalizationPanel } from './bgcAnnotationDashboard.ts';
import type { BgcAnnotationPanel, BgcAnnotationView, ClusterInput, HostLocalizationPanel } from './bgcAnnotationDashboard.ts';
import { bioactivitiesView } from './bioactivitiesDashboard.ts';
import type { BioactivitiesView } from './bioactivitiesDashboard.ts';
import { chemicalClassificationView } from './chemicalClassificationDashboard.ts';
import type { ChemicalClassificationView } from './chemicalClassificationDashboard.ts';
import { chemicalStructuresView } from './chemicalStructuresDashboard.ts';
import type { ChemicalStructuresView } from './chemicalStructuresDashboard.ts';
import { captainWords } from './captainOrientation.ts';
import { CLASS_COLORS, formatToolDisplayName } from './colorScales.ts';
import { basesCoveredOnce, tallyBy } from './dashboardTallies.ts';
import { geneAnnotationFigures, readDashboardGenes, roleWords } from './dashboardGenes.ts';
import type { DashboardGene, DashboardGenes, GeneAnnotationFigures } from './dashboardGenes.ts';
import { isAnnotatorTool } from './detectorTools.ts';
import { buildElementMap } from './elementMap.ts';
import type { ElementMap, MapComponent, MapGene } from './elementMap.ts';
import { tierCode } from './evidenceTier.ts';
import { genePredictionSummary, geneSupportView, miniprotSupportedGenes, starshipComponentsOfDataset, toolBars } from './genePrediction.ts';
import type { GeneSupportView, ToolBarsView } from './genePrediction.ts';
import { goSlimView } from './goTerms.ts';
import type { GoView } from './goTerms.ts';
import { MAP_NOMINAL_PX } from './flagLayout.ts';
import { recordedProximities } from './starshipMachinery.ts';
import type { ElementRecord } from './starshipElement.ts';
import { FAMILY_WORDS, STATE_ORDER, STATE_WORDS } from './starshipComponents.ts';
import { stepStatusOf, missingToolLines } from './stepStatus.ts';
import { stepTitle } from './steps.ts';
import type { StepId } from './steps.ts';
import { MINING_PRODUCERS, miningToolState } from './toolStates.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;

// ---------------------------------------------------------------------------------------------------------------------
// The head
// ---------------------------------------------------------------------------------------------------------------------

/** One step that ended degraded or failed: a line with its tools that lack a result. A step that completed, or records no level, says nothing. */
export interface StepAlert {
  step: StepId;
  title: string;
  level: 'degraded' | 'failed';
  levelWord: string;
  /** `Host-genome models (NCBI): Failed`, one for each tool that lacks a result. */
  tools: string[];
}

/** The order the steps are checked in: the order of the analysis. */
const ALERT_STEPS: readonly StepId[] = ['gene-prediction', 'bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'];

/** One line for each step that ended degraded or failed (`utils/stepStatus.ts` is the one reader). */
export function stepAlerts(report: Pick<ConsolidatedSampleReport, 'metadata' | 'step_status'>): StepAlert[] {
  const out: StepAlert[] = [];
  for (const step of ALERT_STEPS) {
    const view = stepStatusOf(report, step);
    if (view.state !== 'recorded' || view.status.level === 'complete') continue;
    const tools = missingToolLines(view.status).map((line) => `${line.label}: ${line.word}${line.counts !== null ? `, ${line.counts}` : ''}`);
    out.push({ step, title: stepTitle(step), level: view.status.level, levelWord: view.word, tools });
  }
  return out;
}

export interface HeadView {
  /** The element's id: the sample's. */
  id: string;
  /** What Starbase records of the element, where it records it: family, navis, haplotype. */
  starbase: { label: string; value: string }[];
  organism: string | null;
  strain: string | null;
  /** `taxon:746128` as recorded, `NCBI:` before a bare number. */
  taxon: string | null;
  /** The last three ranks of the lineage and the whole lineage (the tooltip). */
  lineage: { short: string; full: string } | null;
  /** `6 Nov 2026`. */
  runDay: string | null;
  /**
   * The host context the run declared, with the tooltip that says why a tool aimed at one host was not requested and whether a release gate is closed (`hostContextLine`); `null` for a dataset that
   * records no virulence run: nothing is drawn, never "not declared". It is drawn for the undeclared default too.
   */
  hostContext: { hostContext: string; hostWords: string; titleLines: string[] } | null;
  alerts: StepAlert[];
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] as const;

/** `6 Nov 2026` of an ISO date-time (the day of the run, read from the text, never converted to the browser's zone); `null` for text that is not one. */
export function dayWords(iso: unknown): string | null {
  const match = typeof iso === 'string' ? /^(\d{4})-(\d{2})-(\d{2})/.exec(iso) : null;
  if (match === null) return null;
  const month = Number(match[2]);
  const day = Number(match[3]);
  return month >= 1 && month <= 12 && day >= 1 ? `${day} ${MONTHS[month - 1]} ${match[1]}` : null;
}

export function headView(report: ConsolidatedSampleReport, element: ElementRecord | null): HeadView {
  const organism = (report.organism ?? '').trim();
  const strain = (report.strain ?? '').trim();
  const taxId = report.tax_id !== undefined && report.tax_id !== null ? String(report.tax_id).trim() : '';
  const lineage = (report.taxonomy ?? []).filter((rank) => typeof rank === 'string' && rank.trim() !== '');
  const hostContext = hostContextLine(report.metadata);
  return {
    id: report.sample_id,
    starbase: (element?.head ?? []).map(({ label, value }) => ({ label, value })),
    organism: organism === '' ? null : organism,
    strain: strain === '' ? null : strain,
    taxon: taxId === '' ? null : taxId.includes(':') ? taxId : `NCBI:${taxId}`,
    lineage: lineage.length === 0 ? null : { short: lineage.slice(-3).join(' › '), full: lineage.join(' › ') },
    runDay: dayWords(report.created_at),
    hostContext: hostContext.state === 'recorded' ? { hostContext: hostContext.hostContext, hostWords: hostContext.hostWords, titleLines: hostContext.titleLines } : null,
    alerts: stepAlerts(report),
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The element map
// ---------------------------------------------------------------------------------------------------------------------

export interface MapLegendEntry {
  role: string;
  words: string;
  genes: number;
}

export interface MapFigure {
  map: ElementMap;
  /** The roles of the genes drawn, the commonest first. */
  legend: MapLegendEntry[];
  /** `46 genes`, `1 captain`, `3 Starship components`, `1 cluster detected` or `No cluster detected`: the facts beside the length. */
  facts: string[];
  length: number;
}

/** `BGC_003` of `BGC_003_Redu_c0002`: the counter and its part letter, which name a cluster within one sample. */
export function shortClusterId(clusterId: string): string {
  const match = /^(BGC_\d+[a-z]?)/.exec(clusterId);
  return match === null ? clusterId : match[1];
}

/** The components of the dataset as the map places them (the numeric span and the captain call come from the reader of the components). */
function mapComponents(report: Pick<ConsolidatedSampleReport, 'metadata' | 'starship_components'>): MapComponent[] {
  const view = starshipComponentsOfDataset(report);
  if (view.state !== 'rows') return [];
  return view.rows.map((row) => ({
    family: row.family,
    state: row.state,
    stateWord: row.stateWord,
    locusTag: row.gene,
    start: row.locusStart,
    end: row.locusEnd,
    captainCall: row.captain?.call ?? null,
    captainFamily: row.captain?.family ?? null,
  }));
}

const classWordOf = (bgc: ConsolidatedBGC): string => (typeof bgc.consensus_class === 'string' && bgc.consensus_class !== '' ? bgc.consensus_class : 'Other');

export function mapFigure(report: ConsolidatedSampleReport, genes: DashboardGenes, summary: GenePredictionSummary | null): MapFigure | null {
  const length = summary?.input_length_bp ?? null;
  if (length === null || genes.state !== 'genes') return null;
  const words = captainWords(report);
  const components = mapComponents(report);
  const clusters = report.bgcs ?? [];
  const mapGenes: MapGene[] = genes.genes.map((gene) => ({
    locusTag: gene.locusTag,
    start: gene.start,
    end: gene.end,
    strand: gene.strand,
    role: gene.role,
    roleWord: gene.role === null ? '' : roleWords(gene.role),
    productName: gene.productName,
  }));
  const map = buildElementMap({
    length,
    genes: mapGenes,
    components,
    clusters: clusters.map((bgc) => ({ id: bgc.consolidated_id, classWord: classWordOf(bgc), shortId: shortClusterId(bgc.consolidated_id), start: bgc.max_start, end: bgc.max_end })),
    captainWord: words.Singular,
    nominalPx: MAP_NOMINAL_PX,
  });
  const captains = report.starfish_captains ?? [];
  const facts = [plural(genes.genes.length, 'gene', 'genes')];
  if (captains.length > 0) facts.push(plural(captains.length, words.singular, words.plural));
  if (components.length > 0) facts.push(plural(components.length, 'Starship component', 'Starship components'));
  if (clusters.length > 0) facts.push(`${plural(clusters.length, 'cluster', 'clusters')} detected`);
  else if (detectorsThatRan(report).length > 0) facts.push('No cluster detected');
  const legend = tallyBy(
    genes.genes.filter((gene) => gene.role !== null),
    (gene) => gene.role,
  ).map(([role, n]): MapLegendEntry => ({ role, words: roleWords(role), genes: n }));
  return { map, legend, facts, length };
}

// ---------------------------------------------------------------------------------------------------------------------
// Section 1, Gene Prediction
// ---------------------------------------------------------------------------------------------------------------------

/** The six families by state: one row for each family of starfish, its loci counted by the state of their gene. */
export interface MachineryRow {
  family: string;
  words: string;
  /** The loci of the family by state, in the order of the states: a state with none is absent. */
  states: { state: string; word: string; loci: number }[];
  loci: number;
}

export interface MachineryView {
  /** The states some locus has, in the order of the rule. */
  states: { state: string; word: string }[];
  rows: MachineryRow[];
  intact: number;
  total: number;
}

/** Starfish's six families as a checklist by state; `null` when the dataset records no component. */
export function machineryView(report: Pick<ConsolidatedSampleReport, 'metadata' | 'starship_components'>): MachineryView | null {
  const components = mapComponents(report);
  if (components.length === 0) return null;
  const known = Object.keys(FAMILY_WORDS);
  const families = [...known, ...components.map((c) => c.family).filter((family, i, all) => !known.includes(family) && all.indexOf(family) === i)];
  const states = STATE_ORDER.filter((state) => components.some((c) => c.state === state));
  return {
    states: states.map((state) => ({ state, word: STATE_WORDS[state].split(' (')[0] })),
    rows: families.map((family): MachineryRow => {
      const members = components.filter((c) => c.family === family);
      return {
        family,
        words: (FAMILY_WORDS as Record<string, string>)[family] ?? family,
        states: states.flatMap((state) => {
          const loci = members.filter((c) => c.state === state).length;
          return loci > 0 ? [{ state, word: STATE_WORDS[state].split(' (')[0], loci }] : [];
        }),
        loci: members.length,
      };
    }),
    intact: components.filter((c) => c.state === 'intact').length,
    total: components.length,
  };
}

export interface GenePredictionFigures {
  genesKept: number;
  /** The share of the element under a gene, a base under two genes counted once; `null` when the length or the genes are not recorded. */
  underGene: number | null;
  withAlignment: number | null;
  weak: number | null;
  /** `2 of 3`. */
  machinery: string | null;
}

export interface GenePredictionView {
  summary: GenePredictionSummary;
  figures: GenePredictionFigures;
  bars: ToolBarsView | null;
  machinery: MachineryView | null;
  support: GeneSupportView;
}

/** The share of `length` that lies under a gene (every base once); 0 to 1. */
export function codingShare(spans: readonly { start: number; end: number }[], length: number): number | null {
  return length > 0 && spans.length > 0 ? basesCoveredOnce(spans) / length : null;
}

export function genePredictionView(report: ConsolidatedSampleReport, genes: DashboardGenes): GenePredictionView | null {
  const summary = genePredictionSummary(report);
  if (summary === null) return null;
  const support = geneSupportView(summary);
  const machinery = machineryView(report);
  const spans = genes.state === 'genes' ? genes.genes : support.state === 'recorded' ? support.genes.map((gene) => ({ start: gene.start, end: gene.end })) : [];
  return {
    summary,
    figures: {
      genesKept: summary.gene_count,
      underGene: codingShare(spans, summary.input_length_bp),
      withAlignment: support.state === 'recorded' ? support.genes.filter((gene) => (gene.alignmentsIntact ?? 0) > 0).length : miniprotSupportedGenes(summary),
      weak: support.state === 'recorded' ? support.weak : null,
      machinery: machinery === null ? null : `${machinery.intact} of ${machinery.total}`,
    },
    bars: toolBars(summary),
    machinery,
    support,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// Section 2, Gene Annotation
// ---------------------------------------------------------------------------------------------------------------------

export interface CoverageRow {
  annotator: string;
  tool: string;
  searched: number;
  withRows: number;
  /** 0 to 1. */
  share: number;
  version: string | null;
}

/**
 * The share of the proteins each annotator gave at least one evidence row, the annotator that reached the most proteins first. An annotator with several tools counts the tool that gave rows to
 * the most; one that searched nothing, did not run or failed has no row (a failure is the step's line).
 */
export function annotatorCoverage(metadata: unknown): CoverageRow[] {
  const states = bgcAnnotateStates(metadata);
  if (states.state !== 'recorded') return [];
  const rows: CoverageRow[] = [];
  for (const annotator of states.annotators) {
    let best: CoverageRow | null = null;
    for (const tool of annotator.tools) {
      if (tool.status !== 'done' || tool.searched === null || tool.searched === 0 || tool.withRows === null) continue;
      if (best === null || tool.withRows > best.withRows) best = { annotator: annotator.annotator, tool: tool.tool, searched: tool.searched, withRows: tool.withRows, share: tool.withRows / tool.searched, version: tool.version };
    }
    if (best !== null) rows.push(best);
  }
  return rows.sort((a, b) => b.withRows - a.withRows);
}

export type { GoView } from './goTerms.ts';
export type { ToolBarKind, ToolBarsView } from './genePrediction.ts';
export { TOOL_BAR_SECTION_WORDS } from './genePrediction.ts';

export interface GeneAnnotationView {
  genes: readonly DashboardGene[];
  figures: GeneAnnotationFigures;
  go: GoView | null;
  coverage: CoverageRow[];
  /**
   * Where LOCALIZER predicts the element's secreted proteins would go inside a PLANT cell (T831), beside the fungal cell's localization panel. `null` when no gene carries a block: the run
   * declared no plant host (the annotator is gated), it did not run, or the result was written before the card.
   */
  hostLocalization: HostLocalizationPanel | null;
}

/** The Gene Annotation section: `null` where the dataset holds no gene or none that BGC Annotate summarised. */
export function geneAnnotationView(report: ConsolidatedSampleReport, genes: DashboardGenes): GeneAnnotationView | null {
  if (genes.state !== 'genes' || !genes.genes.some((gene) => gene.summarised)) return null;
  return { genes: genes.genes, figures: geneAnnotationFigures(genes.genes), go: goSlimView(report.metadata), coverage: annotatorCoverage(report.metadata), hostLocalization: hostLocalizationPanel(genes.genes) };
}

// ---------------------------------------------------------------------------------------------------------------------
// Section 3, BGC Prediction
// ---------------------------------------------------------------------------------------------------------------------

export interface SpanRowView {
  key: string;
  label: string;
  start: number;
  end: number;
  /** `class` rows take the class colour, `core` the ink, a detector its own colour. */
  tone: 'class' | 'core' | 'detector';
  detector: string | null;
  note: string;
}

export interface ClusterView {
  id: string;
  shortId: string;
  classWord: string;
  tier: string | null;
  genes: number;
  coreGenes: number | null;
  /** `prometheusFam, 15,431 bp`, one for each captain of the contig the record gives a distance for. */
  captains: string[];
  /** The axis the spans are drawn on: the cluster and the predictions, 3 kb beyond each end. */
  low: number;
  high: number;
  spans: SpanRowView[];
}

export interface BgcPredictionView {
  clusters: ClusterView[];
  /** The one line a Starship with no detected cluster says: the detectors that ran, `null` when none is recorded. */
  noneLine: string | null;
  /** A BGC Mining detector ran and called no cluster (the tool runs say so: `miningToolState`): "0 clusters detected" is said only then. */
  noneRecorded: boolean;
}

/** The BGC detectors of the report that ran (their labels, in the order of `MINING_PRODUCERS`): a detector that answered, even with nothing. */
const detectorsThatRan = (report: ConsolidatedSampleReport): string[] =>
  MINING_PRODUCERS.filter((tool) => tool !== 'starfish')
    .map((tool) => miningToolState(report, tool))
    .filter((state) => state.kind === 'ran' || state.kind === 'ran_empty')
    .map((state) => state.label);

/** How far the axis of a cluster's spans reaches past its ends, in bp. */
const SPAN_MARGIN_BP = 3000;

function clusterView(bgc: ConsolidatedBGC): ClusterView {
  const called = (bgc.tool_predictions ?? []).filter((p) => !isAnnotatorTool(p.tool_name) && typeof p.start === 'number' && p.start > 0 && typeof p.end === 'number');
  const spans: SpanRowView[] = [{ key: 'cluster', label: 'Cluster', start: bgc.max_start, end: bgc.max_end, tone: 'class', detector: null, note: `${((bgc.max_end - bgc.max_start + 1) / 1000).toFixed(1)} kb` }];
  const core = bgc.core;
  if (core && typeof core.start === 'number' && typeof core.end === 'number') {
    spans.push({ key: 'core', label: 'Core extent', start: core.start, end: core.end, tone: 'core', detector: null, note: `${plural(core.gene_count, 'gene', 'genes')}` });
  }
  called.forEach((p, i) => {
    const name = formatToolDisplayName(p.tool_name);
    spans.push({ key: `${name}:${i}`, label: name, start: p.start, end: p.end, tone: 'detector', detector: name, note: `${p.raw_class ?? ''}${typeof p.score === 'number' ? ` ${p.score.toFixed(2)}` : ''}`.trim() });
  });
  return {
    id: bgc.consolidated_id,
    shortId: shortClusterId(bgc.consolidated_id),
    classWord: classWordOf(bgc),
    tier: tierCode(bgc) || null,
    genes: (bgc.genes ?? []).length,
    coreGenes: core ? core.gene_count : null,
    captains: [...recordedProximities(bgc).values()].map((p) => `${p.proximity.captain_family ?? 'no family hit'}, ${p.distance}`),
    low: Math.max(0, Math.min(bgc.max_start, ...called.map((p) => p.start)) - SPAN_MARGIN_BP),
    high: Math.max(bgc.max_end, ...called.map((p) => p.end)) + SPAN_MARGIN_BP,
    spans,
  };
}

/** The class colour of a cluster's own bar. */
export const classColour = (classWord: string): string => CLASS_COLORS[classWord] ?? CLASS_COLORS.Other ?? '#64748b';

export function bgcPredictionView(report: ConsolidatedSampleReport): BgcPredictionView {
  const clusters = (report.bgcs ?? []).map(clusterView);
  const ran = detectorsThatRan(report);
  const noneRecorded = clusters.length === 0 && ran.length > 0;
  return { clusters, noneRecorded, noneLine: noneRecorded ? `No detector called a cluster on this element. Detectors that ran: ${ran.join(', ')}.` : null };
}

// ---------------------------------------------------------------------------------------------------------------------
// The whole page
// ---------------------------------------------------------------------------------------------------------------------

export interface StarshipDashboardView {
  head: HeadView;
  map: MapFigure | null;
  genePrediction: GenePredictionView | null;
  geneAnnotation: GeneAnnotationView | null;
  bgcPrediction: BgcPredictionView;
  /** Section 4 (T802): `null` for an element with no detected cluster. */
  bgcAnnotation: BgcAnnotationView | null;
  /** Sections 5 to 7 (T802): `null` for an element with no detected cluster. */
  chemicalStructures: ChemicalStructuresView | null;
  chemicalClassification: ChemicalClassificationView | null;
  bioactivities: BioactivitiesView | null;
  /** The integrity-check and gene-family panels of an element with no detected cluster, drawn in Gene Annotation (an element with a cluster draws them in section 4); empty for one with a cluster. */
  geneFamilies: BgcAnnotationPanel[];
  elementRecord: ElementRecord['rows'];
}

/** The whole Starship dashboard of the dataset, with the element record the final output's Starship summary gave (`null` while it is not listed or not read). */
export function starshipDashboardView(report: ConsolidatedSampleReport, element: ElementRecord | null): StarshipDashboardView {
  const genes = readDashboardGenes(report);
  const summary = genePredictionSummary(report);
  const clusters: ClusterInput[] = (report.bgcs ?? []).map((bgc) => ({ bgc, shortId: shortClusterId(bgc.consolidated_id), classWord: classWordOf(bgc) }));
  const dashboardGenes = genes.state === 'genes' ? genes.genes : [];
  return {
    head: headView(report, element),
    map: mapFigure(report, genes, summary),
    genePrediction: genePredictionView(report, genes),
    geneAnnotation: geneAnnotationView(report, genes),
    bgcPrediction: bgcPredictionView(report),
    bgcAnnotation: bgcAnnotationView({ metadata: report.metadata, clusters, genes: dashboardGenes }),
    chemicalStructures: chemicalStructuresView({ clusters }),
    chemicalClassification: chemicalClassificationView({ clusters }),
    bioactivities: bioactivitiesView({ clusters }),
    geneFamilies: clusters.length === 0 && genes.state === 'genes' && genes.genes.some((gene) => gene.summarised) ? elementPanels(report.metadata, dashboardGenes, null) : [],
    elementRecord: element?.rows ?? [],
  };
}

