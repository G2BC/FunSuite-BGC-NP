import { useEffect, useState } from 'react';
import { fetchFinalOutputText } from '../services/api';
import { elementRows, type ElementView } from './starshipElement';
import type { FinalView } from './finalOutputFiles';

/**
 * The Starship element rows of the sample (T629): the final output's `starship_summary` file, asked for once its listing names it. Always a list, never a
 * stale one (it belongs to the sample and file it was fetched for), cancelled when the sample changes or the tab goes; a dataset opened from a file, a final
 * output that was never written and a file that cannot be read give `[]`, and the tab draws no element block for it (the data it draws comes from the dataset).
 */
export function useStarshipElement(servedSampleId: string | null, files: FinalView): ElementView[] {
  const name = files.state === 'listed' ? (files.files.find((file) => file.role === 'starship_summary')?.name ?? null) : null;
  const [answer, setAnswer] = useState<{ sample: string; name: string; rows: ElementView[] } | null>(null);

  useEffect(() => {
    if (servedSampleId === null || name === null) return undefined;
    const controller = new AbortController();
    fetchFinalOutputText(servedSampleId, name, controller.signal).then(
      (text) => setAnswer({ sample: servedSampleId, name, rows: elementRows(text) }),
      () => {
        if (!controller.signal.aborted) setAnswer({ sample: servedSampleId, name, rows: [] });
      },
    );
    return () => controller.abort();
  }, [servedSampleId, name]);

  return servedSampleId !== null && name !== null && answer !== null && answer.sample === servedSampleId && answer.name === name ? answer.rows : [];
}
