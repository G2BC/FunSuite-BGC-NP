import { useEffect, useState } from 'react';
import { fetchFinalOutputText } from '../services/api';
import { geneCoverageOf, type GeneCoverageView } from './geneCoverage';
import type { FinalView } from './finalOutputFiles';

/**
 * The gene coverage of the sample's final output (T638, T640): the final JSON, asked for once the final output's listing names it, read by `utils/geneCoverage.ts`. `null` for
 * everything that is not a record: a dataset opened from a file, a final output that was never written, a file that cannot be read, a JSON that records none. Belongs to the
 * sample and file it was fetched for and is cancelled when either changes (the shape of `useStarshipElement`). It asks nothing while `wanted` is false (a genome).
 */
export function useGeneCoverage(servedSampleId: string | null, files: FinalView, wanted: boolean): GeneCoverageView | null {
  const name = wanted && files.state === 'listed' ? (files.files.find((file) => file.role === 'json')?.name ?? null) : null;
  const [answer, setAnswer] = useState<{ sample: string; name: string; view: GeneCoverageView | null } | null>(null);

  useEffect(() => {
    if (servedSampleId === null || name === null) return undefined;
    const controller = new AbortController();
    fetchFinalOutputText(servedSampleId, name, controller.signal).then(
      (text) => setAnswer({ sample: servedSampleId, name, view: geneCoverageOf(text) }),
      () => {
        if (!controller.signal.aborted) setAnswer({ sample: servedSampleId, name, view: null });
      },
    );
    return () => controller.abort();
  }, [servedSampleId, name]);

  return servedSampleId !== null && name !== null && answer !== null && answer.sample === servedSampleId && answer.name === name ? answer.view : null;
}
