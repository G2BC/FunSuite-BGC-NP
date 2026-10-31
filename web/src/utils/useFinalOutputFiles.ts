import { useCallback, useEffect, useState } from 'react';
import { fetchFinalOutputFiles } from '../services/api';
import { FINAL_LOADING_VIEW, FINAL_NOT_SERVED_VIEW, finalFailed, finalFromResponse, type FinalView } from './finalOutputFiles';

/**
 * The listing of the sample's final output (T621): one `GET /api/results/final-output` through `services/api.ts`, worded by
 * `utils/finalOutputFiles.ts`. The shape of `useGenePredictionFiles`: always one view, never a stale one, belonging to the sample and the attempt it was
 * fetched for, cancelled when the sample changes or the component goes; a dataset opened from a file has no sample to ask and says so.
 */
export function useFinalOutputFiles(servedSampleId: string | null): { files: FinalView; retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ sample: string; attempt: number; view: FinalView } | null>(null);

  useEffect(() => {
    if (servedSampleId === null) return undefined;
    const controller = new AbortController();
    const settle = (view: FinalView) => setAnswer({ sample: servedSampleId, attempt, view });
    fetchFinalOutputFiles(servedSampleId, controller.signal).then(
      (payload) => settle(finalFromResponse(payload)),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        settle(finalFailed(error instanceof Error ? error.message : String(error)));
      },
    );
    return () => controller.abort();
  }, [servedSampleId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  if (servedSampleId === null) return { files: FINAL_NOT_SERVED_VIEW, retry };
  if (answer !== null && answer.sample === servedSampleId && answer.attempt === attempt) return { files: answer.view, retry };
  return { files: FINAL_LOADING_VIEW, retry };
}
