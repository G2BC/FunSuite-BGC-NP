import { OWN_STRAIN_BASIS_WORDS, SUPERCLUSTER_KIND_WORDS, type CuratedMatchView, type CuratedSourceView, type FunbgcsMatchView, type MibigEntryMatchView } from './annotationRecord.ts';
import { funbgcsEntryUrl, type FunbgcsEntryView } from './funbgcs.ts';
import { KNOWN_CLUSTER_WORDS, type HitBasis, type KnownClusterStatus, type KnownClusterView } from './knownCluster.ts';
import { POSITION_BASIS_WORDS, type CollinearityState } from './syntenyPairs.ts';
import type { CuratedPositionBasis } from '../types/bgc';

/**
 * The record block of the Synteny tab: what the SELECTED reference is, as data (the accession and its page, the compounds, the organism, the release
 * and status, the numbers of the match, the label), beside the figure. It joins views the readers already give (`knownCluster()`, `curatedMatch()`,
 * the FunBGCs and MIBiG-entry rows of `annotationRecord.ts`, `funbgcsEntryOf()`, `collinearityView()`) and reads no record field itself; every value
 * is the record's, nothing is computed here but a join and a count's wording. What a rule says is not on the page: a row that rests on a rule names it
 * by its id (`BM-11`, `BA-30` to `BA-33` of `docs/features_and_rules.md`), as a link to the rules page (`RuleLink`).
 */

/** The rules a row of the block rests on (their ids in `docs/features_and_rules.md`): the block draws each as a link to the rules page, never a sentence. */
export type SyntenyRule = 'BM-11' | 'BA-30' | 'BA-31' | 'BA-32' | 'BA-33';

/** A row of the block: a label, the recorded value, the rule it rests on (an id, never a sentence) and a tooltip. */
export interface SyntenyRecordRow {
  id: string;
  label: string;
  value: string;
  rule?: SyntenyRule;
  title?: string;
}

export interface SyntenyRecordView {
  source: 'mibig' | 'mibig_entry' | 'funbgcs';
  heading: string;
  accession: string;
  /** The reference's own page (MIBiG repository or FunBGCs site), with its accessible name; null for an id that has none. */
  link: { href: string; label: string } | null;
  status: { status: KnownClusterStatus; word: string; title: string } | null;
  rows: SyntenyRecordRow[];
  /** The gene places' basis, for the row that says where the reference genes are (the figure's frame). */
  placesBasis: CuratedPositionBasis | null;
}

/** What the figure drew of the reference: where its genes are, and the basis of those places. */
export interface SyntenyRecordFigure {
  places: string;
  basis: CuratedPositionBasis | null;
}

const bare = (accession: string): string => accession.split('.')[0] ?? accession;

/** The curated record's account of ONE database for this accession (the best record of the BGC: the others are not carried whole), or null. */
export function curatedSourceOf(curated: CuratedMatchView | null, source: 'mibig' | 'funbgcs', accession: string): CuratedSourceView | null {
  if (curated === null || curated.state !== 'matched') return null;
  return curated.best.sources.find((s) => s.source === source && bare(s.accession) === bare(accession)) ?? null;
}

const MIBIG_REPOSITORY = 'https://mibig.secondarymetabolites.org/repository/';

const present = (row: SyntenyRecordRow | null): row is SyntenyRecordRow => row !== null;
const mk = (id: string, label: string, value: string | null, extra: Pick<SyntenyRecordRow, 'rule' | 'title'> = {}): SyntenyRecordRow | null =>
  value === null || value === '' ? null : { id, label, value, ...extra };

const percentWords = (n: number | null): string | null => (n === null ? null : `${n} %`);

function organismRows(organism: string | null, source: CuratedSourceView | null): Array<SyntenyRecordRow | null> {
  const name = organism ?? source?.organism ?? null;
  return [mk('organism', 'Organism', name), mk('taxon-relation', 'Taxon relation', source?.relationWords ?? null)];
}

function releaseRow(releaseWords: string, source: CuratedSourceView | null): SyntenyRecordRow | null {
  const status = source !== null && source.entryStatus !== 'not_in_table' ? source.entryStatus.replace(/_/g, ' ') : null;
  return mk('release', 'Release', status === null ? releaseWords : `${releaseWords} · ${status}`);
}

function labelRow(source: CuratedSourceView | null): SyntenyRecordRow | null {
  return source === null ? null : mk('curated-label', 'Curated label', `${source.label} ${source.labelWord.toLowerCase()}${source.decides ? '' : ' (does not decide)'}`, { rule: 'BA-31' });
}

/** The curated record's account of this database (T769 moved it here from the BGC Annotate card): the mean identity, the backbone matched, the missing genes with their roles, and a gene order the match's own collinearity does not give. */
function accountRows(source: CuratedSourceView | null, hasCollinearity: boolean): SyntenyRecordRow[] {
  if (source === null) return [];
  const listed = source.missing.slice(0, 6).map((gene) => `${gene.name ?? gene.reference} [${gene.role}]`).join('; ');
  const more = source.missing.length > 6 ? `; ${source.missing.length - 6} more` : '';
  return [
    // the facts that change how the label was reached, only for a source they are recorded for (rules BA-32 and BA-33)
    source.labelBasis === 'own_strain_near_identical' ? mk('label-basis', 'Label basis', OWN_STRAIN_BASIS_WORDS, { rule: 'BA-32' }) : null,
    source.superclusterKind !== null ? mk('supercluster', 'Supercluster', SUPERCLUSTER_KIND_WORDS[source.superclusterKind], { rule: 'BA-33' }) : null,
    mk('mean-identity', 'Mean identity', source.meanIdentity),
    mk('backbone', 'Backbone', source.backboneWords),
    source.missingWords === null ? null : mk('missing-genes', 'Missing genes', listed === '' ? source.missingWords : `${source.missingWords} (${listed}${more})`),
    hasCollinearity || !source.orderMeasured ? null : mk('gene-order', 'Gene order', source.orderWords),
  ].filter(present);
}

function placesRow(figure: SyntenyRecordFigure): SyntenyRecordRow | null {
  return mk('places', 'Gene places', figure.places, { title: figure.basis !== null ? POSITION_BASIS_WORDS[figure.basis].means : undefined });
}

function collinearityRow(state: CollinearityState | null): SyntenyRecordRow | null {
  return state === null || state.state === 'not_recorded'
    ? null
    : mk('collinearity', 'Collinearity', state.view.summary, { rule: 'BA-30', title: state.view.methodWords ?? undefined });
}

function geneMatchRow(matched: number | null, total: number | null, oneToOne: number | null): SyntenyRecordRow | null {
  const share = matched !== null && total !== null ? `${matched} of ${total} genes of the entry` : null;
  const similarity = oneToOne !== null ? `${percentWords(oneToOne)} one-to-one` : null;
  return mk('genes-matched', 'Genes matched', share !== null && similarity !== null ? `${share} (${similarity})` : (share ?? similarity));
}

/** A reference's status as the chip draws it: the rule's word, and the recorded sentence as its tooltip. */
function entryStatus(mayName: boolean | null, title: string): NonNullable<SyntenyRecordView['status']> {
  const status: KnownClusterStatus = mayName === true ? 'curated_match' : mayName === false ? 'weak_similarity' : 'not_assessed';
  return { status, word: KNOWN_CLUSTER_WORDS[status], title };
}

export interface MibigHitRecordInput {
  accession: string;
  known: KnownClusterView;
  /** The release of the hit when the curated record has no account of it: the report's own (`MIBiG 5.0rc1 (pre-release)`). */
  releaseWords: string;
  /** KnownClusterBlast's own similarity with the label of the producer that wrote it; drawn only for a hit that may name the BGC. */
  similarity: { value: number; label: string } | null;
  curated: CuratedMatchView | null;
  /** BGC Annotate's analogue for the BGC is this reference. */
  isAnalogue: boolean;
  collinearityState: CollinearityState | null;
  figure: SyntenyRecordFigure;
}

const hitGenesRows = (basis: HitBasis | null): SyntenyRecordRow[] => {
  if (basis === null) return [];
  const rows: Array<SyntenyRecordRow | null> = [];
  rows.push(
    basis.referenceMatched !== null && basis.referenceGenes !== null
      ? mk(
          'genes-matched',
          'Genes matched',
          `${basis.referenceMatched} of ${basis.referenceGenes} genes of the reference${basis.oneToOne !== null ? ` (${percentWords(basis.oneToOne)} one-to-one)` : ''}`,
        )
      : null,
  );
  if (basis.genesJudged !== null && basis.genesPaired !== null) {
    const inAll = basis.envelope.genes !== null && basis.envelope.paired !== null ? `${basis.envelope.paired} of ${basis.envelope.genes} in the BGC` : null;
    const value =
      basis.basis === 'core'
        ? `${basis.genesPaired} of ${basis.genesJudged} in the core extent${inAll !== null ? ` · ${inAll}` : ''}`
        : `${basis.genesPaired} of ${basis.genesJudged} in the BGC`;
    rows.push(mk('bgc-genes-paired', 'BGC genes paired', value, { rule: 'BM-11' }));
  }
  if (basis.coreGene !== null) rows.push(mk('core-gene', 'Core gene', basis.coreGene ? 'paired' : 'not paired'));
  return rows.filter(present);
};

/** The record of a KnownClusterBlast hit (source `mibig`): the compound only when the hit may name the BGC, the similarity likewise (a weak hit is shown by its accession as evidence). */
export function mibigHitRecord(input: MibigHitRecordInput): SyntenyRecordView {
  const { known, accession, curated } = input;
  const source = curatedSourceOf(curated, 'mibig', accession);
  const rows = [
    known.mayName ? mk('compounds', 'Compounds', known.compound) : null,
    ...organismRows(null, source),
    releaseRow(source?.databaseWords ?? input.releaseWords, source),
    ...hitGenesRows(known.basis),
    ...accountRows(source, input.collinearityState?.state === 'recorded'),
    known.mayName && input.similarity !== null ? mk('similarity', input.similarity.label, `${input.similarity.value} %`) : null,
    known.failed.length > 0 ? mk('checks-not-met', 'Checks not met', known.failed.join('; '), { rule: 'BM-11' }) : null,
    placesRow(input.figure),
    collinearityRow(input.collinearityState),
    labelRow(source),
    input.isAnalogue ? mk('analogue', 'BGC Annotate', 'analogue for this cluster') : null,
  ].filter(present);
  return {
    source: 'mibig',
    heading: 'MIBiG record',
    accession,
    link: { href: `${MIBIG_REPOSITORY}${accession}`, label: `MIBiG ${accession}, page of the MIBiG repository (opens in a new tab)` },
    status: { status: known.status, word: known.word, title: known.wording },
    rows,
    placesBasis: input.figure.basis,
  };
}

export interface MibigEntryRecordInput {
  match: MibigEntryMatchView;
  curated: CuratedMatchView | null;
  collinearityState: CollinearityState | null;
  figure: SyntenyRecordFigure;
}

/** The record of a fungal MIBiG 5.0rc1 entry BGC Annotate matched (source `mibig_entry`). */
export function mibigEntryRecord(input: MibigEntryRecordInput): SyntenyRecordView {
  const { match, curated } = input;
  const source = curatedSourceOf(curated, 'mibig', match.accession);
  const rows = [
    mk('compounds', 'Compounds', match.compounds),
    ...organismRows(match.organism, source),
    releaseRow(match.releaseWords, source),
    geneMatchRow(match.matchedGenes, match.referenceGenes, match.oneToOne),
    ...accountRows(source, input.collinearityState?.state === 'recorded'),
    placesRow(input.figure),
    collinearityRow(input.collinearityState),
    labelRow(source),
    match.isAnalogue ? mk('analogue', 'BGC Annotate', 'analogue for this cluster') : null,
  ].filter(present);
  return {
    source: 'mibig_entry',
    heading: 'MIBiG entry record',
    accession: match.accession,
    link: { href: `${MIBIG_REPOSITORY}${match.accession}`, label: `MIBiG entry ${match.accession}, page of the MIBiG repository (opens in a new tab)` },
    status: entryStatus(match.mayName, match.eligibilityWords),
    rows,
    placesBasis: input.figure.basis,
  };
}

export interface FunbgcsRecordInput {
  match: FunbgcsMatchView;
  curated: CuratedMatchView | null;
  /** FunBGCeX's own similar BGC of the cluster (`funbgcsEntryOf`): its score is a row when this entry is its call. */
  funbgcex: FunbgcsEntryView | null;
  collinearityState: CollinearityState | null;
  figure: SyntenyRecordFigure;
}

const funbgcexScore = (entry: FunbgcsEntryView | null, accession: string): string | null =>
  entry !== null && entry.entry.accession === accession && typeof entry.entry.similarity === 'number' ? String(entry.entry.similarity) : null;

/** FunBGCeX's score with the method that wrote it (`upstream:funbgcex@1.0.1`) as its tooltip. */
const funbgcexRow = (entry: FunbgcsEntryView | null, score: string | null): SyntenyRecordRow | null =>
  mk('funbgcex-score', 'FunBGCeX similarity score', score, { title: entry?.entry.method ?? undefined });

/** The record of a FunBGCs entry BGC Annotate matched (source `funbgcs`), with FunBGCeX's own score where this entry is its call. */
export function funbgcsRecord(input: FunbgcsRecordInput): SyntenyRecordView {
  const { match, curated } = input;
  const source = curatedSourceOf(curated, 'funbgcs', match.accession);
  const url = funbgcsEntryUrl(match.accession);
  const rows = [
    mk('compounds', 'Compounds', match.metabolite),
    ...organismRows(match.organism, source),
    releaseRow(match.releaseWords, source),
    geneMatchRow(match.matchedGenes, match.referenceGenes, match.oneToOne),
    ...accountRows(source, input.collinearityState?.state === 'recorded'),
    placesRow(input.figure),
    collinearityRow(input.collinearityState),
    funbgcexRow(input.funbgcex, funbgcexScore(input.funbgcex, match.accession)),
    labelRow(source),
    match.isAnalogue ? mk('analogue', 'BGC Annotate', 'analogue for this cluster') : null,
  ].filter(present);
  return {
    source: 'funbgcs',
    heading: 'FunBGCs record',
    accession: match.accession,
    link: url === null ? null : { href: url, label: `FunBGCs entry ${match.accession}, page of the FunBGCs database (opens in a new tab)` },
    status: entryStatus(match.mayName, match.eligibilityWords),
    rows,
    placesBasis: input.figure.basis,
  };
}

/** FunBGCeX's own similar BGC where BGC Annotate holds no row for it (so there is no figure): the entry, its compound and FunBGCeX's score, nothing else. */
export function funbgcexRecord(view: FunbgcsEntryView): SyntenyRecordView {
  const url = funbgcsEntryUrl(view.entry.accession);
  const rows = [
    mk('compounds', 'Compounds', view.entry.description || null),
    funbgcexRow(view, typeof view.entry.similarity === 'number' ? String(view.entry.similarity) : null),
  ].filter(present);
  return {
    source: 'funbgcs',
    heading: 'FunBGCs record',
    accession: view.entry.accession,
    link: url === null ? null : { href: url, label: `FunBGCs entry ${view.entry.accession}, page of the FunBGCs database (opens in a new tab)` },
    status: null,
    rows,
    placesBasis: null,
  };
}
