import React from 'react';
import { AlertCircle, CheckCircle2, MinusCircle, type LucideIcon } from 'lucide-react';
import type { JobState, ToolTelemetry } from '../../services/api';
import type { StageInfo } from '../../utils/steps';
import {
  completionLines,
  NO_RESULT_CARDS,
  RESULTS_INTRO,
  stepAccount,
  stepSentences,
  type ResultLine,
} from '../../utils/completionSummary';

/**
 * What a finished job produced, for the completion dialog and the banner of the Progress page (T304): the steps the job record
 * shows as finished, and one line per tool card that carries a result, in the card's own words (`utils/completionSummary.ts`).
 * Nothing here claims a result: a card that produced nothing says so in a word of its status, with the reason it gives.
 */

// The tone of a line is a word AND an icon: the icons are decorative (`aria-hidden`), the words carry the state.
const ICONS: Record<ResultLine['tone'], { Icon: LucideIcon; className: string }> = {
  produced: { Icon: CheckCircle2, className: 'text-emerald-700 dark:text-emerald-400' },
  problem: { Icon: AlertCircle, className: 'text-rose-700 dark:text-rose-400' },
  none: { Icon: MinusCircle, className: 'text-slate-600 dark:text-slate-400' },
};

export const CompletionResults: React.FC<{
  stages: readonly StageInfo[];
  job: Pick<JobState, 'status' | 'running_stages' | 'stage_durations'> | null;
  tools: readonly ToolTelemetry[];
}> = ({ stages, job, tools }) => {
  const sentences = stepSentences(stepAccount(stages, job, tools));
  const lines = completionLines(stages, tools);
  return (
    <div className="space-y-2">
      {sentences.map((sentence) => (
        <p key={sentence} className="leading-relaxed [overflow-wrap:anywhere]">
          {sentence}
        </p>
      ))}
      <p className="leading-relaxed font-semibold">{RESULTS_INTRO}</p>
      {lines.length === 0 ? (
        <p className="leading-relaxed">{NO_RESULT_CARDS}</p>
      ) : (
        <ul className="space-y-1.5" data-testid="completion-results">
          {lines.map((line) => {
            const { Icon, className } = ICONS[line.tone];
            return (
              <li key={line.cardId} className="flex items-start gap-2">
                <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${className}`} aria-hidden="true" />
                <span
                  className={`min-w-0 leading-relaxed [overflow-wrap:anywhere] ${
                    line.tone === 'problem' ? 'text-rose-800 dark:text-rose-300 font-semibold' : ''
                  }`}
                >
                  <span className="font-bold text-slate-900 dark:text-white">{line.stageTitle}</span>
                  {' · '}
                  {line.cardName}: {line.words}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};
