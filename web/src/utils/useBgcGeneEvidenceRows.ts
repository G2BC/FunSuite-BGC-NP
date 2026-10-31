import { useCallback, useEffect, useState } from 'react';
import type { ConsolidatedBGC } from '../types/bgc';
import { fetchBgcGeneEvidenceRows } from '../services/api';
import {
  GENE_EVIDENCE_LOADING_VIEW,
  GENE_EVIDENCE_NOT_SERVED_VIEW,
  geneEvidenceFailed,
  geneEvidenceFromResponse,
  type GeneEvidenceRowsView,
} from './annotationRecord';

/** What the rows are asked for: a BGC, or the genes no BGC lists (T614, `OUTSIDE_BGCS_ID`): only the key is read, and the object's identity says which request an answer belongs to. */
type BgcEvidenceScope = Pick<ConsolidatedBGC, 'consolidated_id'>;

/**
 * The evidence rows behind the summaries of a BGC's genes, asked of the server when a gene's evidence is opened (T352, decision 42):
 * the dataset holds the summaries and their evidence ids, not the rows (`bgc_annotate/evidence/<annotator>.tsv`), so this hook fetches
 * `GET /api/results/annotation-evidence` through `services/api.ts` and `utils/annotationRecord.ts` words the answer. It is the sibling
 * of `useBgcContextRows` (T350) and answers the same way.
 *
 * One request answers for every gene of the BGC, so it is made when the first gene is opened (`wanted`) and the answer is kept while
 * the BGC, the sample and the attempt stay the same: opening another gene of the cluster asks nothing, and closing the drawer in the
 * middle of a request cancels it. What it returns is always one view, never a stale one: `loading` until the answer is in, then the
 * rows or the server's refusal in its own words; a dataset opened from a file (`servedSampleId` null) has no sample to ask and says so.
 * The view belongs to the BGC object, the sample and the attempt it was fetched for, so another BGC, a reloaded dataset or `retry`
 * shows `loading` at once and an answer that arrives late for an earlier request is not shown.
 */
export function useBgcGeneEvidenceRows(
  bgc: BgcEvidenceScope,
  servedSampleId: string | null,
  wanted: boolean,
): { rows: GeneEvidenceRowsView; retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ bgc: BgcEvidenceScope; sample: string; attempt: number; view: GeneEvidenceRowsView } | null>(null);
  const bgcId = bgc.consolidated_id;
  const answered = answer !== null && answer.bgc === bgc && answer.sample === servedSampleId && answer.attempt === attempt;
  const needed = wanted && servedSampleId !== null && !answered;

  useEffect(() => {
    if (!needed || servedSampleId === null) return undefined;
    const controller = new AbortController();
    const settle = (view: GeneEvidenceRowsView) => setAnswer({ bgc, sample: servedSampleId, attempt, view });
    fetchBgcGeneEvidenceRows(servedSampleId, bgcId, controller.signal).then(
      (payload) => settle(geneEvidenceFromResponse(payload, bgcId)),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        settle(geneEvidenceFailed(error instanceof Error ? error.message : String(error)));
      },
    );
    return () => controller.abort();
  }, [needed, bgc, bgcId, servedSampleId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  if (servedSampleId === null) return { rows: GENE_EVIDENCE_NOT_SERVED_VIEW, retry };
  if (answered) return { rows: answer.view, retry };
  return { rows: GENE_EVIDENCE_LOADING_VIEW, retry };
}
