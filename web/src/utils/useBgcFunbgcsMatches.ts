import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ConsolidatedBGC } from '../types/bgc';
import { fetchBgcContextRows } from '../services/api';
import {
  FUNBGCS_ROWS_LOADING_VIEW,
  FUNBGCS_ROWS_NOT_SERVED_VIEW,
  MIBIG_ENTRY_ROWS_LOADING_VIEW,
  MIBIG_ENTRY_ROWS_NOT_SERVED_VIEW,
  funbgcsMatchesFromResponse,
  funbgcsNotAnnotated,
  funbgcsRowsFailed,
  inlineFunbgcsMatches,
  inlineMibigEntryMatches,
  mibigEntryMatchesFromResponse,
  mibigEntryNotAnnotated,
  mibigEntryRowsFailed,
  type FunbgcsMatchesView,
  type MibigEntryMatchesView,
} from './annotationRecord';

/**
 * A BGC's matches to the entries of FunBGCs, asked of the server when the Synteny tab shows the BGC (T599): they are `funbgcs_entry_similarity` rows of
 * BGC Annotate (T598), BGC-level rows, so, like the rows of the BGC Annotate tab, they are not in the dataset (`BGC_ANNOTATION_NOT_IN_DATASET`, T350)
 * and come from `GET /api/results/annotation-context` through `services/api.ts`; `utils/annotationRecord.ts` words the answer
 * (`funbgcsMatchesFromResponse`). This hook is `useBgcContextRows`'s twin and answers the same way: always one view, never a stale one.
 *
 * A cluster with no BGC Annotate summary, or one of a run that ran no annotator, has no rows to ask for: no request is made (`not_annotated`). The rows
 * a dataset itself carries (written before T350) are read as they stand; a dataset opened from a file (`servedSampleId` null) has no sample to ask and
 * says so. The view belongs to the BGC object, the sample and the attempt it was fetched for, so another BGC, a reloaded dataset or `retry` shows
 * `loading` at once and an answer that arrives late for an earlier request is not shown. A request is cancelled when its BGC is left.
 *
 * T615: the same request also serves the BGC's fungal MIBiG 5.0rc1 entries (`mibig_entry_similarity` rows, the second curated source of the Synteny tab); `mibigEntries` is their
 * view, in the same state as `matches` for every state but the rows themselves.
 */
export function useBgcFunbgcsMatches(
  bgc: ConsolidatedBGC,
  servedSampleId: string | null,
): { matches: FunbgcsMatchesView; mibigEntries: MibigEntryMatchesView; retry: () => void } {
  const settled = useMemo(() => funbgcsNotAnnotated(bgc) ?? inlineFunbgcsMatches(bgc), [bgc]);
  const settledEntries = useMemo(() => mibigEntryNotAnnotated(bgc) ?? inlineMibigEntryMatches(bgc), [bgc]);
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{
    bgc: ConsolidatedBGC;
    sample: string;
    attempt: number;
    view: FunbgcsMatchesView;
    entries: MibigEntryMatchesView;
  } | null>(null);
  const bgcId = bgc.consolidated_id;

  useEffect(() => {
    if (settled !== null || servedSampleId === null) return undefined;
    const controller = new AbortController();
    const settle = (view: FunbgcsMatchesView, entries: MibigEntryMatchesView) => setAnswer({ bgc, sample: servedSampleId, attempt, view, entries });
    fetchBgcContextRows(servedSampleId, bgcId, controller.signal).then(
      (payload) => settle(funbgcsMatchesFromResponse(payload, bgcId, bgc), mibigEntryMatchesFromResponse(payload, bgcId, bgc)),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const reason = error instanceof Error ? error.message : String(error);
        settle(funbgcsRowsFailed(reason), mibigEntryRowsFailed(reason));
      },
    );
    return () => controller.abort();
  }, [settled, bgc, bgcId, servedSampleId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  if (settled !== null) return { matches: settled, mibigEntries: settledEntries ?? MIBIG_ENTRY_ROWS_LOADING_VIEW, retry };
  if (servedSampleId === null) return { matches: FUNBGCS_ROWS_NOT_SERVED_VIEW, mibigEntries: MIBIG_ENTRY_ROWS_NOT_SERVED_VIEW, retry };
  if (answer !== null && answer.bgc === bgc && answer.sample === servedSampleId && answer.attempt === attempt) {
    return { matches: answer.view, mibigEntries: answer.entries, retry };
  }
  return { matches: FUNBGCS_ROWS_LOADING_VIEW, mibigEntries: MIBIG_ENTRY_ROWS_LOADING_VIEW, retry };
}
