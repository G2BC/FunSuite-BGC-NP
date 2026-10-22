import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ConsolidatedBGC } from '../types/bgc';
import { fetchBgcContextRows } from '../services/api';
import {
  CONTEXT_ROWS_LOADING_VIEW,
  CONTEXT_ROWS_NOT_SERVED_VIEW,
  contextRowsFailed,
  contextRowsFromResponse,
  inlineContextRows,
  type ContextRowsView,
} from './annotationRecord';

/**
 * A BGC's BGC-level evidence rows, asked of the server when the BGC Annotate tab shows the BGC (T350, decision 42): the dataset
 * holds BGC Annotate's summaries and not these rows (`BGC_ANNOTATION_NOT_IN_DATASET`), so this hook fetches
 * `GET /api/results/annotation-context` through `services/api.ts` and `utils/annotationRecord.ts` words the answer.
 *
 * What it returns is always one view, never a stale one: the rows the dataset itself carries (a dataset written before T350: no
 * request), else `loading` until the answer is in, then the rows, none, or the server's refusal in its own words; a dataset
 * opened from a file (`servedSampleId` null) has no sample to ask and says so. The view belongs to the BGC object, the sample and
 * the attempt it was fetched for, so another BGC, a reloaded dataset or `retry` shows `loading` at once and an answer that arrives
 * late for an earlier request is not shown. A request is cancelled when its BGC is left. A gene's rows are asked for the
 * same way by `useBgcGeneEvidenceRows` (T352, `/api/results/annotation-evidence`).
 */
export function useBgcContextRows(bgc: ConsolidatedBGC, servedSampleId: string | null): { rows: ContextRowsView; retry: () => void } {
  const inline = useMemo(() => inlineContextRows(bgc), [bgc]);
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ bgc: ConsolidatedBGC; sample: string; attempt: number; view: ContextRowsView } | null>(null);
  const bgcId = bgc.consolidated_id;

  useEffect(() => {
    if (inline !== null || servedSampleId === null) return undefined;
    const controller = new AbortController();
    const settle = (view: ContextRowsView) => setAnswer({ bgc, sample: servedSampleId, attempt, view });
    fetchBgcContextRows(servedSampleId, bgcId, controller.signal).then(
      (payload) => settle(contextRowsFromResponse(payload, bgcId)),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        settle(contextRowsFailed(error instanceof Error ? error.message : String(error)));
      },
    );
    return () => controller.abort();
  }, [inline, bgc, bgcId, servedSampleId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  if (inline !== null) return { rows: inline, retry };
  if (servedSampleId === null) return { rows: CONTEXT_ROWS_NOT_SERVED_VIEW, retry };
  if (answer !== null && answer.bgc === bgc && answer.sample === servedSampleId && answer.attempt === attempt) {
    return { rows: answer.view, retry };
  }
  return { rows: CONTEXT_ROWS_LOADING_VIEW, retry };
}
