import { useCallback, useEffect, useState } from 'react';
import { fetchGenePredictionFiles } from '../services/api';
import { FILES_LOADING_VIEW, FILES_NOT_SERVED_VIEW, filesFailed, filesFromResponse, type FilesView } from './genePredictionFiles';

/**
 * The listing of Gene Prediction's files for the sample the dataset was served for (T553): one `GET /api/results/gene-prediction-files` through
 * `services/api.ts`, worded by `utils/genePredictionFiles.ts`. The shape of `useAnnotationExports`: always one view, never a stale one (`loading`
 * until the answer is in, then the listing or the server's refusal in its own words; a dataset opened from a file has no sample to ask and says so),
 * belonging to the sample and the attempt it was fetched for, cancelled when the sample changes or the component goes. `enabled` false asks nothing
 * (a dataset with no Gene Prediction record has no files to list).
 */
export function useGenePredictionFiles(servedSampleId: string | null, enabled = true): { files: FilesView; retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ sample: string; attempt: number; view: FilesView } | null>(null);

  useEffect(() => {
    if (!enabled || servedSampleId === null) return undefined;
    const controller = new AbortController();
    const settle = (view: FilesView) => setAnswer({ sample: servedSampleId, attempt, view });
    fetchGenePredictionFiles(servedSampleId, controller.signal).then(
      (payload) => settle(filesFromResponse(payload)),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        settle(filesFailed(error instanceof Error ? error.message : String(error)));
      },
    );
    return () => controller.abort();
  }, [enabled, servedSampleId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  if (servedSampleId === null) return { files: FILES_NOT_SERVED_VIEW, retry };
  if (answer !== null && answer.sample === servedSampleId && answer.attempt === attempt) return { files: answer.view, retry };
  return { files: FILES_LOADING_VIEW, retry };
}
