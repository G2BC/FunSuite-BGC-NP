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
