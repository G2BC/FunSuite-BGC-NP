import { useEffect, useMemo, useState } from 'react';
import type { ConsolidatedSampleReport } from '../types/bgc';
import { recallPlace, rememberPlace } from './lastPlace';
import { sampleDisplayFields } from './sampleKey';
import { decideRoute, legacyRedirect, parseLegacyRoute, placeWords, sampleAvailability, sampleFacts } from './sampleViews';
import type { Place, PlaceDecision, PlaceWords } from './sampleViews';
import { parseViewRoute } from './viewRoute';

/**
 * The place of the results the address names, as `App.tsx` needs it (T795): the sample is read from the address, loaded when the app does not hold it, and the address is
 * decided by `utils/sampleViews.ts` (shown, or replaced by another with one line that says why). Every decision is a pure function there; this hook only joins them to the
 * loader, to the browser's history and to the tab's session storage.
 */
export type ResultsPlace =
  /** The route is not a place of the results (Home, Progress, About, How to Use, the rules). */
  | { stage: 'none' }
  /** The sample the address names is being asked for. */
  | { stage: 'loading'; asked: string }
  /** The address names no sample, or one the server could not give; `reason` is the server's sentence, or says the address named none. */
  | { stage: 'failed'; asked: string; reason: string }
  /** The address is being replaced by the place it means (an old address, an incomplete one, one the sample does not have). */
  | { stage: 'redirecting'; asked: string }
  /** The place to draw, with the words it says of itself. */
  | { stage: 'show'; asked: string; place: Place; words: PlaceWords };

/** What the hook reads of the data context. */
export interface ResultsData {
  report: ConsolidatedSampleReport;
  servedSampleId: string | null;
  isLoading: boolean;
  error: string | null;
  loadSampleById: (id: string) => Promise<void>;
}

const NONE: ResultsPlace = { stage: 'none' };

/**
 * `route` is the address now (`window.location.hash`); `replaceRoute(to, notice)` replaces it in the browser's history and in the app's state, with the line to say when there is one.
 * A route that is no place of the results gives `{ stage: 'none' }` and asks for nothing.
 */
export function useResultsPlace(route: string, data: ResultsData, replaceRoute: (to: string, notice: string | null) => void): ResultsPlace {
  const { report, servedSampleId, isLoading, error, loadSampleById } = data;
  const view = useMemo(() => parseViewRoute(route), [route]);
  const legacy = useMemo(() => (view === null ? parseLegacyRoute(route) : null), [route, view]);
  // an old address names no sample: it goes to the sample this tab was last looking at, else the one the app holds, else the one a started job or the last load stored for the tab
  const recalled = legacy !== null ? recallPlace(sessionStorage) : null;
  const stored = legacy !== null ? sessionStorage.getItem('funsuite_active_sample') : null;
  const asked = view !== null ? view.sample : legacy !== null ? recalled?.sample || servedSampleId || stored || '' : null;
  const lastCluster = recalled !== null && recalled.sample === asked ? recalled.cluster : null;

  // The sample is asked for once for each address that names it. A request that failed is not made again until the address names another sample (or the route leaves the
  // results), so a failure is a state of the page and not a loop; a sample that was loaded clears the mark, so coming back to it after another was loaded asks again.
  const [attempted, setAttempted] = useState<string | null>(null);
  useEffect(() => {
    if (asked === null || asked === '') {
      if (attempted !== null) setAttempted(null);
      return;
    }
    if (asked === servedSampleId) {
      if (attempted !== null) setAttempted(null);
      return;
    }
    if (attempted === asked) return;
    setAttempted(asked);
    void loadSampleById(asked);
  }, [asked, servedSampleId, attempted, loadSampleById]);

  const availability = asked === null ? null : sampleAvailability({ asked, served: servedSampleId, loading: isLoading, attempted, error });
  const ready = availability !== null && availability.state === 'ready';

  const facts = useMemo(() => (ready ? sampleFacts(report) : null), [ready, report]);
  const decision: PlaceDecision | null = useMemo(() => {
    if (facts === null || asked === null) return null;
    if (view !== null) return decideRoute(view, facts);
    if (legacy !== null) {
      const moved = legacyRedirect(legacy, asked, facts, lastCluster);
      return { type: 'redirect', place: moved.place, to: moved.to, notice: moved.notice };
    }
    return null;
  }, [facts, asked, view, legacy, lastCluster]);

  const redirectTo = decision !== null && decision.type === 'redirect' ? decision.to : null;
  const redirectNotice = decision !== null && decision.type === 'redirect' ? decision.notice : null;
  useEffect(() => {
    if (redirectTo !== null) replaceRoute(redirectTo, redirectNotice);
  }, [redirectTo, redirectNotice, replaceRoute]);

  const shown = decision !== null && decision.type === 'show';
  useEffect(() => {
    if (shown) rememberPlace(sessionStorage, route);
  }, [shown, route]);

  if (asked === null || availability === null) return NONE;
  if (availability.state === 'loading') return { stage: 'loading', asked };
  if (availability.state === 'failed') return { stage: 'failed', asked, reason: availability.reason };
  if (decision === null) return NONE;
  if (decision.type === 'redirect') return { stage: 'redirecting', asked };
  const { organism, strain } = sampleDisplayFields(report);
  return { stage: 'show', asked, place: decision.place, words: placeWords(decision.place, asked, facts?.kind ?? 'genome', organism, strain) };
}
