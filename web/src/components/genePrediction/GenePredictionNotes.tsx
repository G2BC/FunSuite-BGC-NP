import React from 'react';
import { Info } from 'lucide-react';
import type { GenePredictionJobRecord } from '../../services/api';
import { NETWORK_NOTE } from '../../utils/genePrediction';
import { requestLines } from '../../utils/genePredictionLauncher';
import { GENE_PREDICTION, stepTitle } from '../../utils/steps';

/**
 * The note on the progress page's Gene Prediction stage (T553): what the job asked of the step (its strategy, how the host genome's models are had and the
 * size limit, from the job record) and, when the models come from NCBI, the note on the network. Nothing is shown for a job that did not ask for the
 * step (its stage says "not requested" instead).
 */
export const GenePredictionRequestNote: React.FC<{ request: GenePredictionJobRecord | null }> = ({ request }) => {
  if (request === null) return null;
  const lines = requestLines(request);
  return (
    <div
      role="note"
      data-testid="gene-prediction-request-note"
      className="mb-3.5 p-3.5 rounded-xl border border-cyan-700 dark:border-cyan-500 bg-cyan-50/70 dark:bg-cyan-950/20 text-xs text-slate-800 dark:text-slate-200 space-y-1.5"
    >
      <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
        <Info className="w-3.5 h-3.5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <span>{stepTitle(GENE_PREDICTION)} was requested for this job</span>
      </div>
      <ul className="list-disc pl-5 space-y-0.5 [overflow-wrap:anywhere]">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      {request.host_models === 'ncbi' && <p className="text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{NETWORK_NOTE}</p>}
    </div>
  );
};
