/**
 * The GO terms of the genes of a report, counted by GO slim and tested for over-representation: the ONE reader of `metadata.reconciliation.go_terms` (T792, `docs/bgc_annotate.md` §6.4, data dictionary
 * §8.Q, rule BA-48).
 *
 * The dataset holds no GO term, and the evidence endpoint serves a row only where a gene's summary cites it, so a page cannot count terms; and the web computes no statistic. BGC Annotate's run writes the
 * block once, after reconciliation, from the stamped GO rows of eggNOG-mapper and InterProScan and the pinned Gene Ontology release: for each group of genes (the clusters of a consensus class of a genome, a
 * detected cluster of a Gene Prediction input) the GO terms over-represented against the genes that carry a term (Fisher's exact test, Benjamini and Hochberg within the group and the aspect), and the genes
 * by term of one GO slim, in the clusters and outside them. This file looks the block up and cuts it for a view, and nothing else (T125): it counts nothing, tests nothing, and makes no term up. A report
 * written before the card has no block (`not_recorded`); a run in which no GO source finished or the ontology could not be read has the block with `not_assessed` and its reason, never "no term".
 * The block informs nothing: no role, class or level of a gene reads it.
 *
 * The index is built once for a dataset's metadata object (a `WeakMap`). Pure: no rendering and no fetch; `goTerms.test.mjs` runs it without a browser.
 */
import type {
  GoGroupKind,
  GoGroupTest,
  GoInputKind,
  GoNamespace,
  GoReferenceSet,
  GoRowCounts,
  GoSlimCounts,
  GoSlimTerm,
  GoTermTest,
  GoTermsParameters,
  GoTermsRecord,
} from '../types/bgc';

/** The three aspects of the Gene Ontology, in the order a view lists them (the order of the record's slim). */
export const GO_NAMESPACES: readonly GoNamespace[] = ['biological_process', 'molecular_function', 'cellular_component'];

/** How a view names an aspect: the abbreviation and the name. */
export const GO_NAMESPACE_WORDS: Readonly<Record<GoNamespace, { short: string; long: string }>> = {
  biological_process: { short: 'BP', long: 'Biological process' },
  molecular_function: { short: 'MF', long: 'Molecular function' },
  cellular_component: { short: 'CC', long: 'Cellular component' },
};

/** What a dataset says of the GO terms of its genes. */
export type GoTermsView =
  /** The dataset carries no block: a report written before the card, or a dataset opened from a file written before it. Nothing is said of GO. */
  | { state: 'not_recorded' }
  /** The run did not count or test (no GO source finished; the ontology could not be read): the recorded reason, and no count. */
  | { state: 'not_assessed'; kind: GoInputKind; reason: string }
  /** The counts and the tests were made. `record.annotated_genes` may be 0 (the sources ran and found no term): that is a result, not a gap. */
  | { state: 'assessed'; record: GoTermsRecord };

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);
const count = (value: unknown): number | null => (typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : null);
const real = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);
const oneOf = <T extends string>(value: unknown, words: readonly T[]): T | null => words.find((word) => word === value) ?? null;
const KINDS: readonly GoInputKind[] = ['genome', 'starship'];
const REFERENCE_SETS: readonly GoReferenceSet[] = ['cluster_genes', 'element_genes'];
const GROUP_KINDS: readonly GoGroupKind[] = ['class', 'cluster'];

function termTestOf(raw: unknown): GoTermTest | null {
  if (!isObject(raw)) return null;
  const id = text(raw.id);
  const name = text(raw.name);
  const namespace = oneOf(raw.namespace, GO_NAMESPACES);
  const groupGenes = count(raw.group_genes);
  const groupSize = count(raw.group_size);
  const setGenes = count(raw.set_genes);
  const setSize = count(raw.set_size);
  const p = real(raw.p);
  const adjusted = real(raw.p_adjusted);
  if (id === null || name === null || namespace === null || groupGenes === null || groupSize === null || setGenes === null || setSize === null || p === null || adjusted === null) return null;
  return { id, name, namespace, group_genes: groupGenes, group_size: groupSize, set_genes: setGenes, set_size: setSize, p, p_adjusted: adjusted, lead: raw.lead === true };
}

function groupTestOf(raw: unknown): GoGroupTest | null {
  if (!isObject(raw)) return null;
  const group = text(raw.group);
  const kind = oneOf(raw.group_kind, GROUP_KINDS);
  const clusters = count(raw.clusters);
  const genes = count(raw.genes);
  const annotated = count(raw.annotated);
  const tested = count(raw.terms_tested);
  const significant = count(raw.significant);
  if (group === null || kind === null || clusters === null || genes === null || annotated === null || tested === null || significant === null) return null;
  const list = (value: unknown): GoTermTest[] => (Array.isArray(value) ? value.flatMap((item) => termTestOf(item) ?? []) : []);
  return { group, group_kind: kind, clusters, genes, annotated, terms_tested: tested, significant, terms: list(raw.terms), lowest: list(raw.lowest) };
}

function slimTermOf(raw: unknown): GoSlimTerm | null {
  if (!isObject(raw)) return null;
  const id = text(raw.id);
  const name = text(raw.name);
  const namespace = oneOf(raw.namespace, GO_NAMESPACES);
  const cluster = count(raw.cluster);
  const rest = count(raw.rest);
  return id === null || name === null || namespace === null || cluster === null || rest === null ? null : { id, name, namespace, cluster, rest };
}

function slimOf(raw: unknown): GoSlimCounts | null {
  if (!isObject(raw)) return null;
  const subset = text(raw.subset);
  return subset === null ? null : { subset, terms: Array.isArray(raw.terms) ? raw.terms.flatMap((item) => slimTermOf(item) ?? []) : [] };
}

function rowsOf(raw: unknown): GoRowCounts | null {
  if (!isObject(raw) || !isObject(raw.read)) return null;
  const notCurrent = count(raw.not_current);
  const tagged = count(raw.tagged);
  const used = count(raw.used);
  if (notCurrent === null || tagged === null || used === null) return null;
  const read: Record<string, number> = {};
  for (const [annotator, rows] of Object.entries(raw.read)) {
    const n = count(rows);
    if (n !== null) read[annotator] = n;
  }
  return { read, not_current: notCurrent, tagged, used };
}

function parametersOf(raw: unknown): GoTermsParameters | null {
  if (!isObject(raw)) return null;
  const alpha = real(raw.alpha);
  const minGenes = count(raw.min_genes);
  const subset = text(raw.slim_subset);
  const lowest = count(raw.lowest_listed);
  if (alpha === null || minGenes === null || subset === null || lowest === null) return null;
  return {
    alpha,
    min_genes: minGenes,
    slim_subset: subset,
    lowest_listed: lowest,
    test: 'hypergeometric_upper_tail',
    correction: 'benjamini_hochberg_within_group_and_namespace',
  };
}

function viewOf(raw: unknown): GoTermsView {
  if (!isObject(raw)) return { state: 'not_recorded' };
  // `reference_set` is destructured: the word is also a key of another record (BiG-SCAPE's, read in utils/bigscapeNetwork.ts), and this one belongs to the GO block alone
  const { reference_set: referenceSetWord } = raw;
  const kind = oneOf(raw.kind, KINDS);
  const referenceSet = oneOf(referenceSetWord, REFERENCE_SETS);
  const parameters = parametersOf(raw.parameters);
  if (kind === null || referenceSet === null || parameters === null) return { state: 'not_recorded' };
  if (raw.status === 'not_assessed') {
    const reason = text(raw.reason);
    return reason === null ? { state: 'not_recorded' } : { state: 'not_assessed', kind, reason };
  }
  const rows = rowsOf(raw.rows);
  const genes = count(raw.genes);
  const annotated = count(raw.annotated_genes);
  const slim = slimOf(raw.slim);
  if (raw.status !== 'assessed' || rows === null || genes === null || annotated === null || slim === null) return { state: 'not_recorded' };
  return {
    state: 'assessed',
    record: {
      method: text(raw.method) ?? '',
      rule_version: text(raw.rule_version) ?? '',
      status: 'assessed',
      reason: null,
      kind,
      reference_set: referenceSet,
      go_release: text(raw.go_release),
      go_data_version: text(raw.go_data_version),
      ontology_sha256: text(raw.ontology_sha256),
      sources: Array.isArray(raw.sources) ? raw.sources.flatMap((source) => text(source) ?? []) : [],
      rows,
      genes,
      annotated_genes: annotated,
      parameters,
      tests: Array.isArray(raw.tests) ? raw.tests.flatMap((item) => groupTestOf(item) ?? []) : [],
      slim,
    },
  };
}

const NOT_RECORDED: GoTermsView = { state: 'not_recorded' };
const views = new WeakMap<Record<string, unknown>, GoTermsView>();

/**
 * What the dataset (`report.metadata`) says of the GO terms of its genes. A dataset with no block, a block that does not read as the contract says and a report written before the card are all
 * `not_recorded`; a block the run could not make is `not_assessed` with its recorded reason.
 */
export function goTerms(metadata: unknown): GoTermsView {
  if (!isObject(metadata)) return NOT_RECORDED;
  const known = views.get(metadata);
  if (known !== undefined) return known;
  // `go_terms` is destructured: the word is also the name of a field a gene no longer has (a GeneFeature list of the input file, removed from the contract), and this is the report's own block
  const { go_terms: block } = isObject(metadata.reconciliation) ? metadata.reconciliation : { go_terms: undefined };
  const view = viewOf(block);
  views.set(metadata, view);
  return view;
}

/**
 * The lead terms of a group's test, in the recorded order (the order of the p-value): of the terms below alpha, the first of each line of descent (`lead`), at most `limit` of them. The record marks
 * the lead; this only takes the first ones.
 */
export function leadTerms(test: GoGroupTest, limit: number): GoTermTest[] {
  return test.terms.filter((term) => term.lead).slice(0, Math.max(0, limit));
}

/** The groups of a record that have at least one term below alpha (a group with none has no column on a dashboard), in the recorded order. */
export function groupsWithSignificantTerms(record: GoTermsRecord): GoGroupTest[] {
  return record.tests.filter((test) => test.significant > 0);
}

/**
 * The terms of the GO slim in one aspect, in the recorded order (most genes first), the first `limit` of them (all when `limit` is left out), and how many the aspect has in all. A term no annotated gene
 * carries is not in the record.
 */
export function slimTerms(record: GoTermsRecord, namespace: GoNamespace, limit?: number): { shown: GoSlimTerm[]; total: number } {
  const all = (record.slim?.terms ?? []).filter((term) => term.namespace === namespace);
  return { shown: limit === undefined ? all : all.slice(0, Math.max(0, limit)), total: all.length };
}

/** Whether the slim separates the genes of a detected cluster from the others (some term has a gene in a cluster); a Gene Prediction input with no detected cluster is not split: every gene is `rest`. */
export function slimIsSplit(record: GoTermsRecord): boolean {
  return (record.slim?.terms ?? []).some((term) => term.cluster > 0);
}

// ---------------------------------------------------------------------------------------------------------------------
// The Starship dashboard's panel (T801)
// ---------------------------------------------------------------------------------------------------------------------

const n0 = (n: number): string => n.toLocaleString('en-US');

/** How the unit line names the pipeline's test of the terms (the record's `test` is `hypergeometric_upper_tail`, the one-sided Fisher exact test): words only, the web computes no statistic. */
const TEST_WORDS = 'Fisher\'s exact test';

export interface GoSlimRow {
  id: string;
  name: string;
  /** The genes of the term in the cluster and outside it (only `rest` when the slim is not split). */
  cluster: number;
  rest: number;
}

export interface GoSlimBlock {
  namespace: string;
  words: string;
  rows: GoSlimRow[];
  /** `the 6 most frequent of 12` when the aspect has more terms than the rows. */
  of: number | null;
}

export interface GoView {
  blocks: GoSlimBlock[];
  /** The slim separates the genes of a cluster from the others. */
  split: boolean;
  /** `genes by term of the yeast GO slim (SGD); 19 of 46 genes carry a term (eggNOG-mapper, InterProScan); against the rest ...`. */
  unit: string;
}

/** The GO slims the pipeline can count by, in the words of a unit line. */
const SLIM_WORDS: Readonly<Record<string, string>> = { goslim_yeast: 'the yeast GO slim (SGD)', goslim_generic: 'the generic GO slim' };
const GO_SOURCE_WORDS: Readonly<Record<string, string>> = { eggnog_mapper: 'eggNOG-mapper', interproscan_ingest: 'InterProScan' };
/** How many terms of one aspect the panel lists. */
export const GO_TERMS_SHOWN = 6;

/**
 * The panel of a Starship dashboard that counts the genes by term of a GO slim, in the cluster and outside it (T801, the function `go_item` of `docs/redesign/tools/build_sections.py`): at most
 * `GO_TERMS_SHOWN` terms of each aspect, the unit line with the number of genes that carry a term and the result of the test of the cluster against the rest of the element. `null` for a result that
 * carries no block, one the run could not make, one in which no gene carries a term and a block that is not a Starship's (a genome's terms are tested by class of cluster, a chart of its own).
 */
export function goSlimView(metadata: unknown): GoView | null {
  const view = goTerms(metadata);
  if (view.state !== 'assessed') return null;
  const record = view.record;
  if (record.annotated_genes === null || record.annotated_genes === 0 || record.genes === null || record.kind !== 'starship') return null;
  const split = slimIsSplit(record);
  const blocks: GoSlimBlock[] = GO_NAMESPACES.flatMap((namespace) => {
    const { shown, total } = slimTerms(record, namespace, GO_TERMS_SHOWN);
    return shown.length === 0 ? [] : [{ namespace, words: GO_NAMESPACE_WORDS[namespace].long, rows: shown.map((term) => ({ id: term.id, name: term.name, cluster: term.cluster, rest: term.rest })), of: total > shown.length ? total : null }];
  });
  if (blocks.length === 0) return null;
  const test = record.tests[0];
  const tested =
    test !== undefined && test.terms_tested > 0
      ? `; against the rest of the element, ${test.significant === 0 ? 'none' : n0(test.significant)} of the ${n0(test.terms_tested)} terms tested is over-represented in the cluster (${TEST_WORDS}, adjusted p below ${record.parameters.alpha})`
      : '';
  const sources = record.sources.map((source) => GO_SOURCE_WORDS[source] ?? source);
  return {
    blocks,
    split,
    unit: `genes by term of ${SLIM_WORDS[record.parameters.slim_subset] ?? record.parameters.slim_subset}; ${n0(record.annotated_genes)} of ${n0(record.genes)} genes carry a term${sources.length > 0 ? ` (${sources.join(', ')})` : ''}${tested}`,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The genome dashboard's panel (T804)
// ---------------------------------------------------------------------------------------------------------------------

/** The steps of the adjusted p-value a circle is shaded by, the strongest first: `step` 4 is the darkest on a light card. */
export const GO_P_STEPS: readonly { below: number; step: 1 | 2 | 3 | 4; words: string }[] = [
  { below: 1e-5, step: 4, words: 'below 0.00001' },
  { below: 1e-3, step: 3, words: 'below 0.001' },
  { below: 1e-2, step: 2, words: 'below 0.01' },
  { below: Number.POSITIVE_INFINITY, step: 1, words: 'below 0.05' },
];

/** How many lead terms of each class the table lists. */
export const GO_LEAD_TERMS_SHOWN = 4;

/** The circle's size in px: from 8 up to 24, the area growing with the number of genes (the largest circle of the table is the one with the most genes). */
export const goCircleSize = (genes: number, most: number): number => Math.round(8 + 16 * Math.sqrt(most > 0 ? genes / most : 0));

/** The step of an adjusted p-value (the first step whose limit it is under). */
export const goPStep = (pAdjusted: number): 1 | 2 | 3 | 4 => GO_P_STEPS.find((step) => pAdjusted < step.below)?.step ?? 1;

export interface GoEnrichmentCell {
  /** The genes of the class that carry the term, printed beside the circle. */
  genes: number;
  /** The circle's size in px, and its shade (1 to 4: the adjusted p-value). */
  size: number;
  step: 1 | 2 | 3 | 4;
  /** `22 of 300 genes of the class carry the term, 29 of 963 of all clusters; adjusted p 1.2e-9`, the record's counts. */
  title: string;
}

export interface GoEnrichmentRow {
  id: string;
  name: string;
  /** `BP`, `MF`, `CC` and the aspect in full. */
  short: string;
  long: string;
  /** One cell for each group of the table, in the order of the groups; `null` where the term is not over-represented in the group. */
  cells: (GoEnrichmentCell | null)[];
}

export interface GoEnrichmentGroup {
  /** The consensus class of the clusters of the group, as recorded. */
  group: string;
  /** The genes of the group that carry a term, and its clusters. */
  annotated: number;
  clusters: number;
}

export interface GoEnrichmentView {
  groups: GoEnrichmentGroup[];
  rows: GoEnrichmentRow[];
  /** The genes of the result and those that carry a term, the sources of the terms (`eggNOG-mapper`, `InterProScan`) and the adjusted p-value the test was cut at: what the panel's unit line says. */
  genes: number;
  annotated: number;
  sources: string[];
  alpha: number;
}

const p2 = (p: number): string => String(Number(p.toPrecision(2)));

/**
 * The terms over-represented among the genes of the clusters of each class of a GENOME, against the genes of all clusters (the function `go_item` of `docs/redesign/tools/build_sections.py`): a column for each
 * class that has at least one term below alpha, the largest class first (ties in the recorded order); a row for each of the four most significant lead terms of each class (one for each line of descent), a term that
 * two classes share once. The cells are the record's counts; the test is the pipeline's. `null` for a result that carries no block, one the run could not make, one in which no gene carries a term, a block that is a
 * Starship's and a genome in which no class has a term below alpha.
 */
export function goEnrichmentView(metadata: unknown): GoEnrichmentView | null {
  const view = goTerms(metadata);
  if (view.state !== 'assessed') return null;
  const record = view.record;
  if (record.kind !== 'genome' || record.annotated_genes === null || record.annotated_genes === 0 || record.genes === null || record.genes === 0) return null;
  const tests = groupsWithSignificantTerms(record)
    .map((test, index) => ({ test, index }))
    .sort((a, b) => b.test.clusters - a.test.clusters || a.index - b.index)
    .map(({ test }) => test);
  if (tests.length === 0) return null;
  const chosen: GoTermTest[] = [];
  for (const test of tests) {
    const taken = new Set(chosen.map((term) => term.id));
    chosen.push(...leadTerms(test, GO_LEAD_TERMS_SHOWN).filter((term) => !taken.has(term.id)));
  }
  const byGroup = tests.map((test) => new Map(test.terms.map((term) => [term.id, term] as const)));
  const most = Math.max(1, ...tests.flatMap((_, g) => chosen.flatMap((term) => byGroup[g].get(term.id)?.group_genes ?? [])));
  const rows = chosen.map((term): GoEnrichmentRow => {
    const words = GO_NAMESPACE_WORDS[term.namespace];
    return {
      id: term.id,
      name: term.name,
      short: words.short,
      long: words.long,
      cells: byGroup.map((terms, g) => {
        const hit = terms.get(term.id);
        if (hit === undefined) return null;
        return {
          genes: hit.group_genes,
          size: goCircleSize(hit.group_genes, most),
          step: goPStep(hit.p_adjusted),
          title: `${n0(hit.group_genes)} of ${n0(hit.group_size)} genes of ${tests[g].group} carry the term, ${n0(hit.set_genes)} of ${n0(hit.set_size)} of all clusters; adjusted p ${p2(hit.p_adjusted)}`,
        };
      }),
    };
  });
  return {
    groups: tests.map((test) => ({ group: test.group, annotated: test.annotated, clusters: test.clusters })),
    rows,
    genes: record.genes,
    annotated: record.annotated_genes,
    sources: record.sources.map((source) => GO_SOURCE_WORDS[source] ?? source),
    alpha: record.parameters.alpha,
  };
}
