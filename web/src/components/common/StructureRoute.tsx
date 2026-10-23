import React from 'react';
import { Info } from 'lucide-react';
import type { StructureRoute, TierAStructurePrediction } from '../../types/bgc';
import {
  MIXED_LOCUS_NOTE,
  ROUTE_NOT_RECORDED_NOTE,
  ROUTE_WORDS,
  decidingReason,
  recordedRoute,
  routeExplanation,
  routeLabel,
  routesNotRecordedNote,
  routingFailed,
} from '../../utils/structureRoute';

/**
 * The structure route of a Chemical Structure record, in the interface's plain words (T231; `utils/structureRoute.ts` is the one place that
 * reads the record). Colour is only a hint: the word is always written, and an older report's old word is drawn dashed, in the
 * neutral tone, so it is never read as one of the six.
 */

/** The tone of each route (a dual-theme badge: 4.5:1 text, the pair `frontendGuidelines.test.mjs` computes). */
export const ROUTE_TONES: Readonly<Record<StructureRoute | 'legacy' | 'failed', string>> = {
  A_ASSEMBLE:
    'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-300',
  A_PARTIAL: 'bg-teal-50 dark:bg-teal-950/60 border-teal-200 dark:border-teal-800 text-teal-800 dark:text-teal-300',
  B_HOMOLOGY: 'bg-indigo-50 dark:bg-indigo-950/60 border-indigo-200 dark:border-indigo-800 text-indigo-800 dark:text-indigo-300',
  B_CLASS: 'bg-purple-50 dark:bg-purple-950/60 border-purple-200 dark:border-purple-800 text-purple-800 dark:text-purple-300',
  REVIEW: 'bg-amber-50 dark:bg-amber-950/60 border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-300',
  SKIP: 'bg-slate-100 dark:bg-dark-800 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300',
  legacy: 'bg-slate-50 dark:bg-dark-900 border-dashed border-slate-400 dark:border-slate-500 text-slate-700 dark:text-slate-300',
  // the route could not be computed (T430): not an older report, a failure of the structure routing
  failed: 'bg-rose-50 dark:bg-rose-950/60 border-rose-700 dark:border-rose-400 text-rose-900 dark:text-rose-200',
};

export const routeTone = (route: StructureRoute | null): string => ROUTE_TONES[route ?? 'legacy'];

interface StructureRouteBadgeProps {
  prediction?: TierAStructurePrediction | null;
  /**
   * `chip` is the table cell's pill; `badge` is the Chemical Structure tab's header box (`rounded-xl`, wraps, T203). A record of a report
   * written before the routing shows the old two-way word in the chip, and in the badge the `status` text it was stored with
   * (what the tab always showed for it).
   */
  variant: 'chip' | 'badge';
}

export const StructureRouteBadge: React.FC<StructureRouteBadgeProps> = ({ prediction, variant }) => {
  const route = recordedRoute(prediction);
  const status = typeof prediction?.status === 'string' && prediction.status.trim() !== '' ? prediction.status.trim() : null;
  const failed = routingFailed(prediction);
  // a route that could not be computed says so in both variants (T430); the stored `status` is an older report's word
  const label = route !== null ? ROUTE_WORDS[route] : failed ? routeLabel(prediction) : ((variant === 'badge' ? status : null) ?? routeLabel(prediction));
  const reason = decidingReason(prediction)?.message;
  if (!label) return null;
  return (
    <span
      data-testid="structure-route-badge"
      title={reason ?? (route === null && !failed ? ROUTE_NOT_RECORDED_NOTE : undefined)}
      className={`border font-semibold ${failed ? ROUTE_TONES.failed : routeTone(route)} ${
        variant === 'chip'
          ? 'px-2 py-0.5 rounded-full text-caption'
          : 'max-w-full px-2.5 py-0.5 rounded-xl text-xs break-words [overflow-wrap:anywhere]'
      }`}
    >
      {label}
    </span>
  );
};

/**
 * The line under the route on the Chemical Structure tab: why the record has no structure (the design's short reason), the reason the Chemical Structure step
 * recorded for the route, as written, and, for a mixed locus or an older report, one fixed sentence. Nothing else is worded here.
 */
export const StructureRouteNote: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  const explanation = routeExplanation(prediction);
  const route = recordedRoute(prediction);
  if (!explanation) return null;
  const lines: React.ReactNode[] = [];
  if (explanation.noStructureWhy && route) {
    lines.push(
      <p key="why" className="break-words [overflow-wrap:anywhere]" data-testid="structure-route-why">
        <span className="font-semibold">{ROUTE_WORDS[route]}: </span>
        {explanation.noStructureWhy}.
      </p>,
    );
  }
  if (explanation.reason) {
    lines.push(
      <p key="reason" className="break-words [overflow-wrap:anywhere]" data-testid="structure-route-reason">
        <span className="font-semibold">Reason recorded by the Chemical Structure step: </span>
        {explanation.reason}
      </p>,
    );
  }
  if (explanation.mixed) {
    lines.push(
      <p key="mixed" data-testid="structure-route-mixed">
        {MIXED_LOCUS_NOTE}
      </p>,
    );
  }
  if (explanation.notRecordedNote) {
    lines.push(
      <p key="old" data-testid="structure-route-not-recorded">
        {explanation.notRecordedNote}
      </p>,
    );
  }
  if (lines.length === 0) return null;
  return <div className="mt-1 space-y-0.5 text-xs leading-relaxed text-slate-700 dark:text-slate-300">{lines}</div>;
};

/**
 * One line for a list or a funnel whose records include some written before the routing: how many carry no route. A note, not an
 * alert: nothing failed, the report is older (design 7.5).
 */
export const RouteNotRecordedNote: React.FC<{ unrouted: number }> = ({ unrouted }) =>
  unrouted > 0 ? (
    <p
      role="note"
      data-testid="route-not-recorded-note"
      className="flex items-start gap-2 text-xs leading-relaxed text-slate-700 dark:text-slate-300"
    >
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <span className="min-w-0 break-words">
        {routesNotRecordedNote(unrouted)}
      </span>
    </p>
  ) : null;
