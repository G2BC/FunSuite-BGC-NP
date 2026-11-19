import type { ConsolidatedBGC, DetectorType, EvidenceTier } from '../types/bgc';

/**
 * The evidence tier of a BGC (T443 part d, board decisions 56 and 77), said as the producer recorded it.
 *
 * `evidenceTier.ts` is the ONE reader of `consensus_tier`, `tier_rule_version` and `tier_basis` (`frontendGuidelines.test.mjs` fails a read elsewhere):
 * the Explorer's and the dashboard's badge, the tier filter, the dashboard's sort, the GCF drawer, the track's export subtitle and the Help glossary take
 * what they show from here. The words are codes and are shown as they are (decision 56). A report written before the tier was read from detector types
 * holds a tool-count word (`High`, `Medium`, `Low`) and no `tier_rule_version`: it is shown as recorded and said to be the tool-count tier, never
 * converted and never given a tier it did not have. Nothing is computed in the browser from the genes or the tools.
 */

/** What each tier word means, in the producer's order (`consolidation/evidence_tier.py` `TIER_MEANINGS`; `dataIngestion.test.mjs` keeps the order equal). */
export const TIER_WORDS: Record<EvidenceTier, { rank: number; meaning: string }> = {
  multi_evidence: {
    rank: 4,
    meaning: "The genes of the BGC's core are supported by two or more detector types (CASSIS counted with antiSMASH, which seeds it).",
  },
  single_evidence: { rank: 3, meaning: "The genes of the BGC's core are supported by one detector type." },
  anchor_only: {
    rank: 2,
    meaning: 'Every detector type behind the BGC is an anchor gene (icsbgc) or a CASSIS window: no tool predicted a cluster around it.',
  },
  no_detector: {
    rank: 1,
    meaning: 'No detector type is recorded for the BGC: no BGC Mining tool predicted it. This is not a tier, and it is never a detection.',
  },
};

/** The tool-count words of a report written before the evidence tier, in rank order, with what they counted. */
export const LEGACY_TIER_WORDS: Record<string, { rank: number; counted: string }> = {
  High: { rank: 4, counted: 'four or more tools' },
  Medium: { rank: 3, counted: 'two or three tools' },
  Low: { rank: 2, counted: 'one tool' },
};

/** The detector types behind a tier and the tool that gives each (`consolidation/detector_support.py`; `DetectorType` of `types/bgc.ts`). */
export const DETECTOR_TYPE_TOOLS: Record<DetectorType, string> = {
  rule_hmm: 'antiSMASH (profile-HMM rules)',
  curated_homology: 'FunBGCeX (homology to curated fungal clusters)',
  learned: 'f-BGM (a learned model)',
  promoter: 'CASSIS (shared promoter motifs; counted with antiSMASH for a tier)',
  anchor: 'icsbgc (one anchor gene)',
};

/** The Help glossary entry of a detector type, and the title of the code wherever the code is shown (T467): `Detector type: antiSMASH (profile-HMM rules).` */
export const detectorTypeGlossary = (type: DetectorType): string => `Detector type: ${DETECTOR_TYPE_TOOLS[type]}.`;

const TIER_ORDER: readonly string[] = ['multi_evidence', 'single_evidence', 'anchor_only', 'no_detector', 'High', 'Medium', 'Low'];

export interface TierView {
  /** `evidence`: a word of the detector-type rule; `legacy`: a tool-count word of an older report; `other`: a word this build does not know, shown as recorded; `unrecorded`: the BGC records no tier. */
  kind: 'evidence' | 'legacy' | 'other' | 'unrecorded';
  /** The word as recorded (`''` when none), the text the badge, the filter and the table print. */
  code: string;
  /** Orders tiers for a sort: a higher number is more evidence. Legacy words sort with the nearest evidence tier; an unknown word sorts last. */
  rank: number;
  /** One sentence on what the word means. */
  meaning: string;
  /** The detector types the tier counted (as a tier counts them), as recorded; `[]` for a legacy or unrecorded tier. */
  types: DetectorType[];
  /** `2 types` for an evidence tier that recorded its basis, else `null` (a legacy badge keeps its tool count). */
  countWords: string | null;
  /** The version of the tier rule (`1:m2:aanchor+promoter`), or `null` when not recorded. */
  ruleVersion: string | null;
  /** The text of the badge's tooltip: the word, what it means, the types it counted, where they were read and the rule version. */
  title: string;
}

type TierSource = Pick<ConsolidatedBGC, 'consensus_tier' | 'tier_rule_version' | 'tier_basis'>;

function cleanWord(value: unknown): string {
  return typeof value === 'string' ? value.trim() : '';
}

/** The tier of one BGC as the report recorded it. */
export function tierView(bgc: TierSource): TierView {
  const code = cleanWord(bgc.consensus_tier);
  const ruleVersion = cleanWord(bgc.tier_rule_version) || null;
  if (code === '') {
    return { kind: 'unrecorded', code, rank: 0, meaning: 'The report records no tier for this BGC.', types: [], countWords: null, ruleVersion, title: 'The report records no tier for this BGC.' };
  }
  if (Object.prototype.hasOwnProperty.call(TIER_WORDS, code)) {
    const word = TIER_WORDS[code as EvidenceTier];
    const basis = bgc.tier_basis ?? null;
    const types = basis ? [...basis.types] : [];
    const parts = [`${code}: ${word.meaning}`];
    if (basis !== null) {
      if (types.length > 0) parts.push(`Detector types counted: ${types.join(', ')}.`);
      parts.push(basis.scope === 'core' ? 'Read from the genes of its core.' : (basis.reason ?? `Read from its ${basis.scope}.`));
    }
    if (ruleVersion !== null) parts.push(`Tier rule ${ruleVersion}.`);
    const countWords = basis !== null && types.length > 0 ? `${types.length} type${types.length === 1 ? '' : 's'}` : null;
    return { kind: 'evidence', code, rank: word.rank, meaning: word.meaning, types, countWords, ruleVersion, title: parts.join(' ') };
  }
  if (Object.prototype.hasOwnProperty.call(LEGACY_TIER_WORDS, code)) {
    const word = LEGACY_TIER_WORDS[code];
    const meaning = `The tool-count tier of a report written before the evidence tier: ${code} counted ${word.counted}. It is not comparable with the evidence tiers.`;
    return { kind: 'legacy', code, rank: word.rank, meaning, types: [], countWords: null, ruleVersion, title: `${code}: ${meaning}` };
  }
  return { kind: 'other', code, rank: 0, meaning: `The report records the tier word "${code}".`, types: [], countWords: null, ruleVersion, title: `The report records the tier word "${code}".` };
}

/** The word of a BGC's tier as recorded (`''` when none): what the filter compares and the GCF drawer prints. */
export function tierCode(bgc: TierSource): string {
  return tierView(bgc).code;
}

/** A sort key for the tier (higher is more evidence). */
export function tierRank(bgc: TierSource): number {
  return tierView(bgc).rank;
}

/** The tier codes of the detector-type rule, the strongest first: what a chart that stacks the tiers lists, in the producer's order. */
export const EVIDENCE_TIER_CODES: readonly string[] = Object.keys(TIER_WORDS);

/** Whether the code says the genes of the core are supported by two or more detector types (the strongest tier of the rule). A word of an older report, an unknown word and no word are not. */
export const hasTwoDetectorTypes = (code: string | null | undefined): boolean => code === 'multi_evidence';

/** The shape that stands for an evidence tier beside its code, so the tier never rests on colour: a filled circle, a ring, a dashed ring. */
export type TierMarkKind = 'filled' | 'ring' | 'dashed';

/** The tier codes that have a mark, strongest first: a tool-count word of an older report is not comparable and has none, and `no_detector` is no tier. */
export const MARKED_TIER_CODES: readonly string[] = ['multi_evidence', 'single_evidence', 'anchor_only'];

/** The mark of a tier code, or `null` for a word that has none. */
export function tierMarkOf(code: string | null | undefined): TierMarkKind | null {
  switch (code) {
    case 'multi_evidence':
      return 'filled';
    case 'single_evidence':
      return 'ring';
    case 'anchor_only':
      return 'dashed';
    default:
      return null;
  }
}

/** The words after "Consensus:" in the track's export subtitle. */
export function tierSubtitle(bgc: TierSource): string {
  const code = tierCode(bgc);
  return code === '' ? 'tier not recorded' : code;
}

export interface TierFacetOption {
  value: string;
  label: string;
  count: number;
}

/**
 * The options of the Explorer's tier filter: the tier words some BGC records, evidence tiers first in the producer's order, then tool-count words of an
 * older report, then any other word, each with how many BGCs have it. A word no BGC records is not offered (a facet with nothing behind it is not drawn).
 */
export function tierFacet(bgcs: ReadonlyArray<TierSource>): TierFacetOption[] {
  const counts = new Map<string, number>();
  for (const bgc of bgcs) {
    const code = tierCode(bgc);
    if (code !== '') counts.set(code, (counts.get(code) ?? 0) + 1);
  }
  const known = TIER_ORDER.filter((word) => counts.has(word));
  const other = [...counts.keys()].filter((word) => !TIER_ORDER.includes(word)).sort();
  return [...known, ...other].map((value) => {
    const count = counts.get(value) ?? 0;
    const legacy = Object.prototype.hasOwnProperty.call(LEGACY_TIER_WORDS, value);
    return { value, count, label: `${value}${legacy ? ' (tool count)' : ''} (${count})` };
  });
}

/** The Help page's glossary row for the tiers: the words in the producer's order, then what an older report holds. */
export function tierGlossary(): Array<{ word: string; meaning: string }> {
  return [
    ...(Object.keys(TIER_WORDS) as EvidenceTier[]).map((word) => ({ word, meaning: TIER_WORDS[word].meaning })),
    ...Object.entries(LEGACY_TIER_WORDS).map(([word, entry]) => ({ word, meaning: `Older reports only: the tool-count tier, ${entry.counted}.` })),
  ];
}
