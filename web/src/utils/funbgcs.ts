import type { ConsolidatedBGC, FunbgcsSimilarBgc, MibigHit } from '../types/bgc';

/**
 * FunBGCeX's "Similar BGC" is an entry of the FunBGCs database it ships, not a MIBiG hit (T134).
 *
 * Its ids are `FBGC#####` (a cluster) and `FPROT#####` (a protein); FunBGCeX's own report links
 * each one to `FUNBGCS_ENTRY_BASE_URL<id>.html`. Since T134 the entry has its own field
 * (`funbgcs_similar_bgc`) and `mibig_top_hit` only ever holds a MIBiG accession. A report written
 * before T134 stored the entry in `mibig_top_hit`: it is read as written (nothing is moved or
 * rewritten) and recognised by its accession, so no view calls it a MIBiG hit. Every view reads
 * the two through `mibigHitOf` / `funbgcsEntryOf`, never from the raw fields.
 */
export const FUNBGCS_ACCESSION_PATTERN = /^(?:FBGC|FPROT)\d+$/;

/** Where FunBGCeX's own HTML report links a FunBGCs entry (`http`, as upstream writes it). */
export const FUNBGCS_ENTRY_BASE_URL = 'http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/';

export const FUNBGCS_ENTRY_LABEL = 'FunBGCs entry';

export const isFunbgcsAccession = (accession?: string | null): boolean =>
  typeof accession === 'string' && FUNBGCS_ACCESSION_PATTERN.test(accession);

/** The entry's page on the FunBGCs site, or null for an id that is not a FunBGCs one (no link is built from it). */
export const funbgcsEntryUrl = (accession: string): string | null =>
  isFunbgcsAccession(accession) ? `${FUNBGCS_ENTRY_BASE_URL}${accession}.html` : null;

/**
 * The BGC's MIBiG hit: `mibig_top_hit`, except an entry that a report written before T134 stored
 * there (a FunBGCs accession), which is not a MIBiG hit.
 */
export const mibigHitOf = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): MibigHit | null => {
  const hit = bgc.mibig_top_hit ?? null;
  return hit !== null && isFunbgcsAccession(hit.accession) ? null : hit;
};

export interface FunbgcsEntryView {
  entry: FunbgcsSimilarBgc;
  /** True when the entry was read from `mibig_top_hit` of a report written before T134. */
  fromMibigField: boolean;
}

/** The BGC's FunBGCs entry (`funbgcs_similar_bgc`, or the FunBGCs-shaped `mibig_top_hit` of an old report), else null. */
export const funbgcsEntryOf = (
  bgc: Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc'>
): FunbgcsEntryView | null => {
  if (bgc.funbgcs_similar_bgc) return { entry: bgc.funbgcs_similar_bgc, fromMibigField: false };
  const legacy = bgc.mibig_top_hit ?? null;
  if (legacy !== null && isFunbgcsAccession(legacy.accession)) {
    return {
      entry: {
        accession: legacy.accession,
        description: legacy.description,
        similarity: legacy.similarity ?? null,
        method: legacy.method ?? null,
      },
      fromMibigField: true,
    };
  }
  return null;
};

/** One-line description of an entry for tooltips: `FBGC00058 (gliotoxin), FunBGCeX similarity score 80`. */
export const funbgcsEntryTitle = (entry: FunbgcsSimilarBgc): string => {
  const metabolite = entry.description ? ` (${entry.description})` : '';
  const score = typeof entry.similarity === 'number' ? `, FunBGCeX similarity score ${entry.similarity}` : '';
  return `${FUNBGCS_ENTRY_LABEL} ${entry.accession}${metabolite}${score}: FunBGCeX's own match in the FunBGCs database, not a MIBiG hit`;
};
