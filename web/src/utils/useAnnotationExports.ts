import { useCallback, useEffect, useState } from 'react';
import { fetchAnnotationExports } from '../services/api';
import { EXPORTS_LOADING_VIEW, EXPORTS_NOT_SERVED_VIEW, exportsFailed, exportsFromResponse, type ExportsView } from './annotationExports';

/**
 * The listing of BGC Annotate's annotated exports for the sample the dataset was served for (T368, board decision 51): one
 * `GET /api/results/annotation-exports` through `services/api.ts`, worded by `utils/annotationExports.ts`.
 *
 * What it returns is always one view, never a stale one: `loading` until the answer is in, then the listing or the server's refusal in
 * its own words; a dataset opened from a file (`servedSampleId` null) has no sample to ask and says so. The view belongs to the sample and
 * the attempt it was fetched for, so another sample or `retry` shows `loading` at once and an answer that arrives late for an earlier
 * request is not shown. A request is cancelled when the sample changes or the component goes. `enabled` false asks nothing.
 */
export function useAnnotationExports(servedSampleId: string | null, enabled = true): { exports: ExportsView; retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ sample: string; attempt: number; view: ExportsView } | null>(null);

  useEffect(() => {
    if (!enabled || servedSampleId === null) return undefined;
    const controller = new AbortController();
    const settle = (view: ExportsView) => setAnswer({ sample: servedSampleId, attempt, view });
    fetchAnnotationExports(servedSampleId, controller.signal).then(
      (payload) => settle(exportsFromResponse(payload)),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        settle(exportsFailed(error instanceof Error ? error.message : String(error)));
      },
    );
    return () => controller.abort();
  }, [enabled, servedSampleId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  if (servedSampleId === null) return { exports: EXPORTS_NOT_SERVED_VIEW, retry };
  if (answer !== null && answer.sample === servedSampleId && answer.attempt === attempt) return { exports: answer.view, retry };
  return { exports: EXPORTS_LOADING_VIEW, retry };
}
