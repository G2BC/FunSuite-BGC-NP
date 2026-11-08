import type { ConsolidatedBGC, MibigHit } from '../types/bgc';
import { curatedMatch, mibigAnalogue, mibigReleaseWords, CURATED_LABEL_WORDS, MIBIG_ANALOGUE_SOURCE_WORDS, type MibigAnalogueView } from './annotationRecord.ts';
import { funbgcsEntryOf, isFunbgcsAccession, mibigHitOf } from './funbgcs.ts';
import { mibigHitScore, mibigHitScoreLabel } from './mibigScore.ts';
import { mibigBgcSearch } from './toolStates.ts';

/**
 * What a BGC's MIBiG hit says, read in ONE place (T503, board decisions 56 and 61; data dictionary §5).
 *
 * The consolidation judges each MIBiG hit against the BGC's own genes (`consolidation/mibig_label.py`) and records `label_eligible`
 * (`true` | `false` | `"borderline"` | `null`) and `known_cluster` on it. A hit that may name the BGC is a **curated match**; a hit that
 * does not is **weak similarity**, kept as evidence and naming nothing (no class, no product, no compound); a BGC with no hit is **no
 * reference match** only when the report records that the MIBiG search ran. There is no novelty claim anywhere: "Absence of a match is
 * not evidence of novelty". It replaces the earlier rule that counted every BGC without a hit as a candidate for novelty and showed a rate
 * of them, whatever the hit would have been worth and whether the search had run.
 *
 * Every view that words a MIBiG hit reads it here: `knownCluster()` gives a view, `knownClusterHit()` the hit itself (a score filter, a
 * synteny figure); a component never reads `label_eligible`, `known_cluster`, `label_reason`, `label_failed` or the coverage counts
 * (`frontendGuidelines.test.mjs`). The words are mirrors checked against `consolidation/mibig_label.py` (`knownCluster.test.mjs`).
 *
 * TWO LEVELS (T524). `knownCluster()` is the verdict on the consolidation's top hit (the figure of the synteny tab is that hit's, so its
 * chip and its compound are the hit's). `bgcKnownCluster()` is what the BGC says: BGC Annotate also judges every ranked KnownClusterBlast
 * reference and the fungal entries of MIBiG 5.0rc1 and chooses an analogue (T480, `mibigAnalogue()` of `annotationRecord.ts`, the one reader
 * of `annotation.mibig_analogue`; this file never reads `.annotation`). When BGC Annotate names an analogue the BGC is a curated match, named
 * by that reference and said so (its source, KnownClusterBlast or the fungal-entry similarity, and its MIBiG release, 5.0rc1 being a
 * pre-release), whatever the top hit says; the top hit is then evidence beside it. Otherwise the BGC says what its top hit says, and the
 * source is KnownClusterBlast. The table cells, the network's drawer and the dashboard's count read the BGC's level.
 *
 * SINCE T598 the analogue can also be an entry of FunBGCs (`source` `funbgcs_entry`, `FBGC00189`): the same chooser, a collection of its own. The BGC is then
 * a curated match named by that entry, and every word that says which reference, which source and which release comes from the record: the source is "FunBGCs
 * entries (reference_homology)" and the release `FunBGCs 2026-10-02+654b43f`, never KnownClusterBlast or MIBiG (`NamedReference.sourceId`, `curatedMatchSources()`).
 */

export type KnownClusterStatus =
  | 'curated_match'
  | 'weak_similarity'
  | 'no_reference_match'
  | 'funbgcs_entry_only'
  | 'not_assessed'
  | 'not_recorded';

/** The three statuses the consolidation and BGC Annotate record (decision 56); the other three are the reader's own: what the dataset cannot say. */
export const RECORDED_STATUSES: readonly KnownClusterStatus[] = ['curated_match', 'weak_similarity', 'no_reference_match'];

/** The word of each status, on a chip and in a tile. */
export const KNOWN_CLUSTER_WORDS: Readonly<Record<KnownClusterStatus, string>> = {
  curated_match: 'Curated match',
  weak_similarity: 'Weak similarity',
  no_reference_match: 'No reference match',
  funbgcs_entry_only: 'FunBGCs entry only',
  not_assessed: 'Not assessed',
  not_recorded: 'Not recorded',
};

/** `KNOWN_CLUSTER_NOTE` of `mibig_label.py`: said wherever a BGC has no match or only a weak one. */
export const KNOWN_CLUSTER_NOTE =
  'Absence of a match is not evidence of novelty: the reference sets hold only the clusters curated so far, and KnownClusterBlast compares gene content, not chemistry.';

/** What the report records of the MIBiG search: it ran (`metadata.mibig_blast.status` `completed`), was skipped, or is not recorded. Built by `toolStates.mibigSearchContext`. */
export interface MibigSearchContext {
  search: 'completed' | 'skipped' | 'unrecorded';
  /** The reason the report gives for a skipped search; null otherwise. */
  reason: string | null;
  /** The MIBiG release of the report's hits (`data_version`), else null. */
  release: string | null;
}

/** The checks a hit can fail (`label_failed`) in a sentence: `CHECK_WORDS` of `mibig_label.py`. */
export const CHECK_WORDS: Readonly<Record<string, string>> = {
  reference_below_min_genes: 'the reference cluster has too few genes',
  core_gene_not_hit: 'no core gene of the BGC is among the paired genes',
  query_coverage_below_min: "the paired genes are too small a share of the BGC's genes",
  one_to_one_similarity_below_floor: "too small a share of the reference's genes is matched one-to-one",
};
/** `CHECK_WORDS_CORE` of `mibig_label.py`: the check whose words depend on the basis the floor was read on. */
export const CHECK_WORDS_CORE: Readonly<Record<string, string>> = {
  query_coverage_below_min: "the paired genes are too small a share of the genes of the BGC's core extent",
};

/** `check_words()` of `mibig_label.py`: a failed check in a sentence, by the basis the hit records (absent: all the BGC's genes). */
const checkWords = (check: string, basis: string | undefined): string => (basis === 'core' ? CHECK_WORDS_CORE[check] : undefined) ?? CHECK_WORDS[check] ?? check;

const mibigName = (release: string | null): string => (release ? `MIBiG ${release}` : 'MIBiG (release not recorded)');

/** `known_cluster_wording()` of `mibig_label.py` (decision 56): never a claim that a BGC is novel. */
export function knownClusterWording(status: 'curated_match' | 'weak_similarity' | 'no_reference_match', release: string | null): string {
  const mibig = mibigName(release);
  if (status === 'no_reference_match') return `No qualifying match in ${mibig} or FunBGCs. ${KNOWN_CLUSTER_NOTE}`;
  if (status === 'weak_similarity') {
    return (
      `The best ${mibig} hit is weak similarity: it does not meet the rule that lets a hit name this BGC (reference size, matched core gene, ` +
      `query coverage, one-to-one similarity), so it is kept as evidence and names nothing. ${KNOWN_CLUSTER_NOTE}`
    );
  }
  return `A ${mibig} reference matches this BGC's genes (one-to-one, with a core gene and enough of the genes of the BGC's core extent).`;
}

/** What a hit's verdict is: it may name the BGC, may not, could not be assessed, or the report records none. */
type Verdict = 'allows' | 'refuses' | 'unassessed' | 'unrecorded';

function verdictOf(hit: MibigHit): Verdict {
  if (hit.label_eligible === true || hit.label_eligible === 'borderline') return 'allows';
  if (hit.label_eligible === false) return 'refuses';
  if (hit.label_eligible === null && hit.label_reason === 'not_assessable') return 'unassessed';
  return 'unrecorded';
}

/** The producer's reason as a sentence of the page: first letter capital, one full stop at the end (the reason itself is recorded as a clause). */
const sentence = (text: string): string => {
  const trimmed = text.trim();
  const capital = trimmed.charAt(0).toUpperCase() + trimmed.slice(1);
  return /[.!?]$/.test(capital) ? capital : `${capital}.`;
};

const count = (n: number | null | undefined): number | null => (typeof n === 'number' && Number.isFinite(n) ? n : null);

/** The numbers the verdict rested on, as recorded (a field the record does not hold is null; nothing is computed here). */
export interface HitBasis {
  /** `core` (the genes of the BGC's core extent) or `envelope`; null in a hit written before T503. */
  basis: 'core' | 'envelope' | null;
  referenceGenes: number | null;
  referenceMatched: number | null;
  /** The genes of the BGC the floor was read over, and how many of them the hit paired (on the recorded basis). */
  genesJudged: number | null;
  genesPaired: number | null;
  /** Both counts, as recorded: the envelope's and the core extent's. */
  envelope: { paired: number | null; genes: number | null };
  core: { paired: number | null; genes: number | null };
  oneToOne: number | null;
  /** Whether a core gene of the BGC was among the paired genes (`core_gene_hit`); null when the record does not say. */
  coreGene: boolean | null;
}

export interface KnownClusterView {
  status: KnownClusterStatus;
  word: string;
  /** The sentence of the status: `known_cluster_wording` for a recorded status, the reader's own for the others. */
  wording: string;
  /** The MIBiG hit recorded for the BGC: the name it gives is the BGC's only when `mayName`. Null for a BGC without a MIBiG hit. */
  hit: MibigHit | null;
  /** True only for a hit the rule lets name the BGC (a curated match). */
  mayName: boolean;
  /** The hit's accession, always (it is evidence); the compound's name only for a hit that may name the BGC. */
  accession: string | null;
  compound: string | null;
  /** The one-to-one similarity when recorded, else the legacy score (`mibigHitScore`) with its label: the number a bar draws. */
  score: { value: number; label: string } | null;
  /** The checks a hit failed, as sentences (`CHECK_WORDS`), and the reason the rule recorded; empty for a hit that may name the BGC. */
  failed: string[];
  reason: string | null;
  detail: string | null;
  /** Why a BGC with no hit cannot be told "no reference match": the search was skipped, or the report records none. Null otherwise. */
  cause: string | null;
  basis: HitBasis | null;
}

function hitBasis(hit: MibigHit): HitBasis {
  const basis = hit.query_coverage_basis === 'core' || hit.query_coverage_basis === 'envelope' ? hit.query_coverage_basis : null;
  const envelope = { paired: count(hit.query_genes_hit), genes: count(hit.query_genes_in_bgc) };
  const core = { paired: count(hit.query_genes_hit_in_core), genes: count(hit.query_genes_in_core) };
  // A hit written by T479 judged the floor over all the genes of the BGC and records no basis: that is the envelope's pair.
  const judged = basis === 'core' ? core : envelope;
  return {
    basis: basis ?? (envelope.genes !== null ? 'envelope' : null),
    referenceGenes: count(hit.ref_genes_total),
    referenceMatched: count(hit.ref_genes_matched),
    genesJudged: judged.genes,
    genesPaired: judged.paired,
    envelope,
    core,
    oneToOne: count(hit.similarity_one_to_one),
    coreGene: typeof hit.core_gene_hit === 'boolean' ? hit.core_gene_hit : null,
  };
}

const failedWords = (hit: MibigHit): string[] => (hit.label_failed ?? []).map((check) => checkWords(check, hit.query_coverage_basis));

/** `label_refusal()` of `mibig_label.py`: the rule's reason and each failed check in its words (nothing for a hit that may name the BGC). */
function reasonOf(hit: MibigHit): string | null {
  if (hit.label_eligible !== false) return null;
  const reason = hit.label_reason ?? 'weak_small_reference';
  const checks = (hit.label_failed ?? []).map((check) => `${checkWords(check, hit.query_coverage_basis)} (${check})`).join('; ');
  return checks ? `${reason}: ${checks}` : reason;
}

/** The BGC's MIBiG hit (a FunBGCs entry that a report written before T134 stored in `mibig_top_hit` is not one), or null. */
export const knownClusterHit = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): MibigHit | null => mibigHitOf(bgc);

/**
 * What the dataset says of a BGC against the MIBiG reference clusters. With a hit: its recorded `known_cluster` (else the one its
 * `label_eligible` gives); a hit that records neither is `not_recorded` (a report written before T479: nothing is inferred) and one the
 * rule could not assess is `not_assessed` with the reason it recorded. Without a hit: `no_reference_match` only when the report records
 * that the MIBiG search ran, `funbgcs_entry_only` when FunBGCeX names a FunBGCs entry (a database this rule does not judge), and
 * `not_assessed` when the search was skipped or the report does not record it.
 */
export function knownCluster(
  bgc: Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search'>,
  context: MibigSearchContext
): KnownClusterView {
  const hit = knownClusterHit(bgc);
  if (hit !== null) {
    const verdict = verdictOf(hit);
    const recorded = hit.known_cluster === 'curated_match' || hit.known_cluster === 'weak_similarity' ? hit.known_cluster : null;
    const status: KnownClusterStatus =
      recorded ?? (verdict === 'allows' ? 'curated_match' : verdict === 'refuses' ? 'weak_similarity' : verdict === 'unassessed' ? 'not_assessed' : 'not_recorded');
    const mayName = status === 'curated_match';
    const oneToOne = count(hit.similarity_one_to_one);
    const legacy = mibigHitScore(hit);
    const detail =
      status === 'not_assessed'
        ? (hit.label_detail ?? null)
        : status === 'not_recorded'
          ? 'The report records no verdict for this hit (it was written before the label rule): nothing is inferred.'
          : null;
    const wording =
      status === 'curated_match' || status === 'weak_similarity'
        ? knownClusterWording(status, context.release ?? (hit.data_version ?? null))
        : status === 'not_assessed'
          ? `The rule could not assess this hit${detail ? `: ${detail}` : ''}. Nothing is inferred; the hit names nothing.`
          : `${detail ?? ''} The hit is shown as evidence only.`.trim();
    return {
      status,
      word: KNOWN_CLUSTER_WORDS[status],
      wording,
      hit,
      mayName,
      accession: hit.accession,
      compound: mayName ? (hit.compound || hit.description || null) : null,
      score: oneToOne !== null ? { value: oneToOne, label: 'One-to-one similarity' } : legacy !== null ? { value: legacy, label: mibigHitScoreLabel(hit) } : null,
      failed: failedWords(hit),
      reason: reasonOf(hit),
      detail,
      cause: null,
      basis: hitBasis(hit),
    };
  }
  const none: Omit<KnownClusterView, 'status' | 'word' | 'wording'> = {
    hit: null,
    mayName: false,
    accession: null,
    compound: null,
    score: null,
    failed: [],
    reason: null,
    basis: null,
    detail: null,
    cause: null,
  };
  const funbgcs = funbgcsEntryOf(bgc);
  if (context.search === 'completed') {
    // T444: the search ran, but this BGC had no protein to send to DIAMOND: "no hit" is then no answer, and it is not told "no reference match".
    const searched = mibigBgcSearch(bgc);
    if (searched.state === 'not_searched') {
      return {
        ...none,
        cause: 'Not searched: no protein to send',
        status: 'not_assessed',
        word: KNOWN_CLUSTER_WORDS.not_assessed,
        wording: `The MIBiG search did not cover this BGC. ${sentence(searched.reason)} A BGC with no hit is not a BGC with no match.`,
      };
    }
  }
  if (context.search === 'skipped') {
    return {
      ...none,
      cause: 'MIBiG search skipped',
      status: 'not_assessed',
      word: KNOWN_CLUSTER_WORDS.not_assessed,
      wording: `The MIBiG search was skipped: ${context.reason ?? 'the report records no reason'}. A BGC with no hit is not a BGC with no match.`,
    };
  }
  if (context.search === 'unrecorded') {
    return {
      ...none,
      cause: 'no MIBiG search recorded',
      status: 'not_assessed',
      word: KNOWN_CLUSTER_WORDS.not_assessed,
      wording: context.reason ?? 'The report records no MIBiG search, so a BGC with no hit is not known to have been searched.',
    };
  }
  if (funbgcs !== null) {
    return {
      ...none,
      status: 'funbgcs_entry_only',
      word: KNOWN_CLUSTER_WORDS.funbgcs_entry_only,
      wording:
        'No MIBiG hit, and FunBGCeX names a FunBGCs entry (funbgcs_similar_bgc), which this rule does not judge: no known_cluster status is given.',
    };
  }
  return { ...none, status: 'no_reference_match', word: KNOWN_CLUSTER_WORDS.no_reference_match, wording: knownClusterWording('no_reference_match', context.release) };
}

/** The reference that names a BGC, and who said so: the consolidation's top hit, or BGC Annotate's analogue (T524). */
export interface NamedReference {
  via: 'consolidation' | 'bgc_annotate';
  /** The source that said so, as the record names it (`knownclusterblast`, `reference_homology`, `funbgcs_entry`; the consolidation's top hit is KnownClusterBlast's). A source the helper does not know is printed as recorded. */
  sourceId: string;
  accession: string;
  /** The compound or product name the reference gives; null where the record has none. Given only to a reference that may name the BGC. */
  name: string | null;
  /** The source in the cell's short words, and in the note's long ones: `KnownClusterBlast`, or BGC Annotate's similarity to the fungal MIBiG entries. */
  sourceShort: string;
  sourceLong: string;
  /** `MIBiG 5.0rc1 (pre-release)` or `MIBiG 4.0`: the release the source records, never a default. */
  releaseWords: string;
  /** The share of the reference's genes a one-to-one matching pairs, when recorded: the number a bar draws. */
  oneToOne: number | null;
  /** The entry is of the same strain or species as the genome (T437); null when not recorded. */
  sameStrainOrSpecies: boolean | null;
  /** The sentence of the naming. */
  words: string;
  /** The database the reference is an entry of, as the cell prints it before the accession: a FunBGCs entry (`FBGC...`, or a naming source that is FunBGCs') or a MIBiG one. */
  database: 'MIBiG' | 'FunBGCs';
  /** The reference in the one form the cell prints it, as the FunBGCs entry line does: `MIBiG BGC0002173`, `FunBGCs FBGC00466`. */
  referenceWords: string;
  /** What the cell keeps for the line's tooltip and screen-reader text: the accession, the label or source, the release and, where recorded, that the entry is of the genome's own strain or species. */
  detailWords: string;
}

export interface BgcKnownClusterView {
  /** What the BGC says: BGC Annotate's analogue makes it a curated match, otherwise the top hit's status. */
  status: KnownClusterStatus;
  word: string;
  wording: string;
  /** The verdict on the consolidation's top hit, unchanged (`knownCluster()`). */
  hit: KnownClusterView;
  /** BGC Annotate's analogue, or null when the dataset holds no BGC Annotate summary of the BGC. */
  analogue: MibigAnalogueView | null;
  /** The reference that names the BGC (only for a curated match). */
  named: NamedReference | null;
  /** The consolidation's top hit when BGC Annotate named another reference: evidence beside the analogue, with its own status. Null otherwise. */
  otherHit: { accession: string; word: string; mayName: boolean } | null;
}

const bareAccession = (accession: string): string => accession.split('.')[0];

/** The database, the one-line form and the detail of a naming (T772b): `MIBiG BGC0002173`; the label, the release and the same-strain note go to the tooltip. */
function referenceForms(sourceId: string, accession: string, sourceShort: string, releaseWords: string, sameStrainOrSpecies: boolean | null): Pick<NamedReference, 'database' | 'referenceWords' | 'detailWords'> {
  const database = sourceId === 'funbgcs_entry' || isFunbgcsAccession(accession) ? 'FunBGCs' : 'MIBiG';
  return {
    database,
    referenceWords: `${database} ${accession}`,
    detailWords: `${accession} · ${sourceShort} · ${releaseWords}${sameStrainOrSpecies === true ? ' · same strain or species as the genome' : ''}`,
  };
}

/**
 * What a BGC says against the MIBiG reference clusters, joining the consolidation's top hit (`knownCluster()`) and BGC Annotate's analogue
 * (T524). A chosen analogue makes the BGC a curated match named by it (its source and release in `named`); the top hit, when it is another
 * reference, stays as evidence in `otherHit`. An analogue that is `none_eligible` or `not_assessed` changes no status: its sentence is added to
 * the wording, so a BGC whose top hit is weak or absent is not told it has no match while BGC Annotate says it judged references. No
 * novelty claim: absence of a match is never evidence of novelty.
 */
export function bgcKnownCluster(
  bgc: Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search' | 'annotation'>,
  context: MibigSearchContext
): BgcKnownClusterView {
  const view = bgcKnownClusterBeforeTheLabel(bgc, context);
  // T600: where BGC Annotate looked for curated matches (`curated_match_lookup` searched), the status FOLLOWS ITS LABEL: S1 and S2 are a curated match, S3 and S4 weak similarity, a cluster
  // with no record no reference match (never a novelty claim). The consolidation's top hit and the T480/T598 analogue stay beside it as evidence, unchanged.
  const curated = curatedMatch(bgc);
  if ((curated?.state === 'matched' || curated?.state === 'no_record') && curated.knownCluster !== null) {
    const status: KnownClusterStatus = curated.knownCluster;
    if (curated.state === 'no_record') {
      return { ...view, status, word: KNOWN_CLUSTER_WORDS[status], wording: `${curated.note}`, named: null, otherHit: view.otherHit };
    }
    const best = curated.best;
    const named: NamedReference | null =
      status === 'curated_match'
        ? {
            via: 'bgc_annotate',
            sourceId: best.deciderSource === 'funbgcs' ? 'funbgcs_entry' : 'reference_homology',
            accession: best.mibig ?? best.funbgcs ?? best.recordId,
            name: best.compounds.length > 0 ? best.compounds.map((c) => c.name).join(', ') : null,
            sourceShort: `${best.label} ${CURATED_LABEL_WORDS[best.label].name.replace(/_/g, ' ')}`,
            sourceLong: `BGC Annotate's curated match: ${best.label} ${CURATED_LABEL_WORDS[best.label].name.replace(/_/g, ' ')}`,
            releaseWords: best.releaseWords,
            oneToOne: best.coverage === null ? null : Math.round(best.coverage * 100),
            sameStrainOrSpecies: best.sameStrainOrSpecies,
            words: curated.note,
            ...referenceForms(
              best.deciderSource === 'funbgcs' ? 'funbgcs_entry' : 'reference_homology',
              best.mibig ?? best.funbgcs ?? best.recordId,
              `${best.label} ${CURATED_LABEL_WORDS[best.label].name.replace(/_/g, ' ')}`,
              best.releaseWords,
              best.sameStrainOrSpecies,
            ),
          }
        : null;
    // the consolidation's top hit stays beside the name only where it is another reference (T772b: the same accession is the named one, said once)
    const otherHit =
      named !== null && view.hit.hit !== null && view.hit.accession !== null && bareAccession(view.hit.accession) !== bareAccession(named.accession)
        ? { accession: view.hit.accession, word: view.hit.word, mayName: view.hit.mayName }
        : named !== null
          ? null
          : view.otherHit;
    return { ...view, status, word: KNOWN_CLUSTER_WORDS[status], wording: curated.note, named, otherHit };
  }
  return view;
}

function bgcKnownClusterBeforeTheLabel(
  bgc: Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search' | 'annotation'>,
  context: MibigSearchContext
): BgcKnownClusterView {
  const hit = knownCluster(bgc, context);
  const analogue = mibigAnalogue(bgc);
  if (analogue?.state === 'chosen') {
    const chosen = analogue.analogue;
    const other =
      hit.hit !== null && hit.accession !== null && bareAccession(hit.accession) !== bareAccession(chosen.accession)
        ? { accession: hit.accession, word: hit.word, mayName: hit.mayName }
        : null;
    const aside =
      other === null
        ? ''
        : ` The consolidation's top KnownClusterBlast hit, ${other.accession}, is ${other.word.toLowerCase()}${other.mayName ? '' : ': it may not name this BGC and is kept as evidence'}.`;
    return {
      status: 'curated_match',
      word: KNOWN_CLUSTER_WORDS.curated_match,
      wording: `${analogue.note}${aside}`,
      hit,
      analogue,
      named: {
        via: 'bgc_annotate',
        sourceId: chosen.source,
        accession: chosen.accession,
        name: chosen.name,
        sourceShort: chosen.sourceShort,
        sourceLong: chosen.sourceLong,
        releaseWords: chosen.releaseWords,
        oneToOne: chosen.oneToOne,
        sameStrainOrSpecies: chosen.sameStrainOrSpecies,
        words: analogue.note,
        ...referenceForms(chosen.source, chosen.accession, chosen.sourceShort, chosen.releaseWords, chosen.sameStrainOrSpecies),
      },
      otherHit: other,
    };
  }
  const named: NamedReference | null =
    hit.status === 'curated_match' && hit.accession !== null
      ? {
          via: 'consolidation',
          sourceId: 'knownclusterblast',
          accession: hit.accession,
          name: hit.compound,
          sourceShort: MIBIG_ANALOGUE_SOURCE_WORDS.knownclusterblast.short,
          sourceLong: MIBIG_ANALOGUE_SOURCE_WORDS.knownclusterblast.long,
          releaseWords: mibigReleaseWords(hit.hit?.data_version ?? context.release ?? null, null),
          oneToOne: hit.basis?.oneToOne ?? null,
          sameStrainOrSpecies: null,
          words: hit.wording,
          ...referenceForms(
            'knownclusterblast',
            hit.accession,
            MIBIG_ANALOGUE_SOURCE_WORDS.knownclusterblast.short,
            mibigReleaseWords(hit.hit?.data_version ?? context.release ?? null, null),
            null,
          ),
        }
      : null;
  const bgcAside = analogue !== null && (analogue.state === 'none_eligible' || analogue.state === 'not_assessed') ? ` ${analogue.note}` : '';
  return { status: hit.status, word: hit.word, wording: `${hit.wording}${bgcAside}`, hit, analogue, named, otherHit: null };
}

/** How many BGCs of a dataset have each status (the BGC's level, T524), in the order the tile words them. */
export function knownClusterCounts(
  bgcs: readonly Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search' | 'annotation'>[],
  context: MibigSearchContext
): Record<KnownClusterStatus, number> {
  const counts: Record<KnownClusterStatus, number> = {
    curated_match: 0,
    weak_similarity: 0,
    no_reference_match: 0,
    funbgcs_entry_only: 0,
    not_assessed: 0,
    not_recorded: 0,
  };
  for (const bgc of bgcs) counts[bgcKnownCluster(bgc, context).status] += 1;
  return counts;
}

/**
 * How many curated matches each source named (T598): the BGCs whose status is `curated_match`, by the source of the reference that names them
 * (`NamedReference.sourceId`). A source no BGC is named by is absent. The dashboard's tile says how many are named by an entry of FunBGCs.
 */
export function curatedMatchSources(
  bgcs: readonly Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search' | 'annotation'>[],
  context: MibigSearchContext
): Record<string, number | undefined> {
  const bySource: Record<string, number | undefined> = {};
  for (const bgc of bgcs) {
    const known = bgcKnownCluster(bgc, context);
    if (known.status === 'curated_match' && known.named !== null) bySource[known.named.sourceId] = (bySource[known.named.sourceId] ?? 0) + 1;
  }
  return bySource;
}

/**
 * What the verdict rested on, in one sentence, as recorded (nothing is computed): the reference genes matched one-to-one, the genes of the
 * BGC the floor was read over and how many of them the hit paired (with the envelope's count beside the core's), and whether a core gene was
 * among them. Null when the record holds none of it.
 */
export function coverageWords(basis: HitBasis | null): string | null {
  if (basis === null) return null;
  const parts: string[] = [];
  if (basis.referenceMatched !== null && basis.referenceGenes !== null) {
    parts.push(`${basis.referenceMatched} of the reference's ${basis.referenceGenes} genes matched one-to-one`);
  }
  if (basis.genesJudged !== null && basis.genesPaired !== null) {
    const over = basis.basis === 'core' ? "genes of the BGC's core extent" : 'genes of the BGC';
    const other =
      basis.basis === 'core' && basis.envelope.genes !== null && basis.envelope.paired !== null
        ? ` (over all ${basis.envelope.genes} genes of the BGC: ${basis.envelope.paired})`
        : '';
    parts.push(`${basis.genesPaired} of the ${basis.genesJudged} ${over} paired${other}`);
  }
  if (basis.coreGene !== null) parts.push(basis.coreGene ? 'a core gene was among the paired genes' : 'no core gene was among the paired genes');
  return parts.length > 0 ? `${parts.join('; ')}.` : null;
}
