import React, { useCallback, useEffect, useRef, useState } from 'react';
import { BgcDataProvider, useBgcData } from './context/BgcDataContext';
import { Navbar } from './components/layout/Navbar';
import { Footer } from './components/layout/Footer';
import { HomePage } from './pages/HomePage';
import { GenomeDashboardPage } from './pages/GenomeDashboardPage';
import { StarshipDashboardPage } from './pages/StarshipDashboardPage';
import { CompoundsPage } from './pages/CompoundsPage';
import { DiscoveryPage } from './pages/DiscoveryPage';
import { ExplorerPage } from './pages/ExplorerPage';
import { BgcAnnotatePage } from './pages/BgcAnnotatePage';
import { GenePredictionPage } from './pages/GenePredictionPage';
import { StarshipGenesPage } from './pages/StarshipGenesPage';
import { VisualizerPage } from './pages/VisualizerPage';
import { NetworkPage } from './pages/NetworkPage';
import { ProgressPage } from './pages/ProgressPage';
import { AboutPage } from './pages/AboutPage';
import { HelpPage } from './pages/HelpPage';
import { RulesPage } from './pages/RulesPage';
import { Loader2 } from 'lucide-react';
import { ThemeProvider } from './context/ThemeContext';
import { NoSamplePage } from './components/common/NoSamplePage';
import { RouteNotice } from './components/common/RouteNotice';
import { setLinkedCarry, setLinkedSample } from './utils/openBgc';
import { isStarship } from './utils/sampleKind';
import { replaceHash } from './utils/hashRoute';
import { parseRulesRoute } from './utils/rulesRoute';
import { pageOfWholeSampleView, TITLE_BRAND } from './utils/sampleViews';
import type { Place } from './utils/sampleViews';
import { useResultsPlace } from './utils/useResultsPlace';
import { TAB_OF_CLUSTER_VIEW, isClusterView, isWholeSampleView, parseViewRoute } from './utils/viewRoute';

/** The element the top heading of a results page is, which takes the keyboard focus when the page a link was on has gone (`useResultsPlace`'s caller, below). */
const PLACE_HEADING_ID = 'place-heading';

/** The title of the pages that name no sample: the title of the document at load for Home, else the page's name and the brand. */
const HOME_TITLE = typeof document !== 'undefined' ? document.title : TITLE_BRAND;
const STATIC_TITLES: Readonly<Record<string, string>> = {
  '#/progress': 'Executing Steps',
  '#/pipeline': 'About FunSuite-BGC-NP',
  '#/help': 'How to Use',
};

const documentTitleOf = (route: string): string => {
  if (route === '#/' || route === '' || route === '#/home' || route === '#/upload') return HOME_TITLE;
  const named = STATIC_TITLES[route];
  if (named !== undefined) return `${named} · ${TITLE_BRAND}`;
  if (parseRulesRoute(route) !== null) return `Features and rules · ${TITLE_BRAND}`;
  return HOME_TITLE;
};

const LoadingScreen: React.FC = () => (
  <div className="py-32 flex flex-col items-center justify-center gap-3 text-slate-600 dark:text-slate-400" role="status">
    <Loader2 className="w-8 h-8 text-cyan-600 dark:text-cyan-500 animate-spin" aria-hidden="true" />
    <p className="text-sm font-medium">Loading Consolidated Fungal BGC Dataset...</p>
  </div>
);

const AppContent: React.FC = () => {
  const [currentRoute, setCurrentRoute] = useState<string>(window.location.hash || '#/');
  const data = useBgcData();
  // The line that says what an address asked for when another place was shown (T795): kept with the address it belongs to, so it goes with the next change of place.
  const [notice, setNotice] = useState<{ route: string; text: string } | null>(null);

  useEffect(() => {
    const handleHashChange = () => {
      setCurrentRoute(window.location.hash || '#/');
    };
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  const navigate = (route: string) => {
    window.location.hash = route;
    setCurrentRoute(route);
  };

  // Replaces the address in the browser's history (Back does not return to the one that was wrong) and in the app, with the line to say when there is one.
  // `replaceHash` tells every reader of the address, the filters of the cluster table in `BgcDataContext` among them (`history.replaceState` fires no `hashchange` of its own).
  const replaceRoute = useCallback((to: string, text: string | null) => {
    setNotice(text === null ? null : { route: to, text });
    replaceHash(to);
    setCurrentRoute(to);
  }, []);

  // The place of the results the address names (T795): the sample is read from it, loaded when the app does not hold it, and the address is decided (shown, or replaced).
  const place = useResultsPlace(currentRoute, data, replaceRoute);

  // Every link a page builds to a cluster is built for the sample the page shows: the address's, else the one the app holds (the Home page's links back to the results).
  setLinkedSample(place.stage === 'none' ? data.servedSampleId : place.asked !== '' ? place.asked : data.servedSampleId);
  // ... and carries to a cluster what the page's address chose that names nothing of one cluster: the full track and the colour of its genes (T799)
  setLinkedCarry(parseViewRoute(currentRoute)?.query ?? {});

  // The page title follows the place; the top heading and the live line say it (T795).
  const words = place.stage === 'show' ? place.words : null;
  useEffect(() => {
    if (words !== null) document.title = words.title;
    else if (place.stage === 'failed') document.title = `No results at this address · ${TITLE_BRAND}`;
    else if (place.stage === 'loading' || place.stage === 'redirecting') document.title = `Loading results · ${TITLE_BRAND}`;
    else document.title = documentTitleOf(currentRoute);
  }, [words?.title, place.stage, currentRoute]);

  const [announcement, setAnnouncement] = useState<string>('');
  useEffect(() => {
    if (words !== null) setAnnouncement(`Now showing ${words.live}`);
  }, [words?.live]);

  // After a link inside the page, when the page that held the focus has gone, the focus moves to the top heading; a control of the bars keeps it, so Prev or Next can be pressed
  // again. The first place shown after a load leaves the focus alone.
  const lastPlaceKey = useRef<string | null>(null);
  const placeKey = place.stage === 'show' ? `${place.asked}\u0000${place.place.cluster ?? ''}\u0000${place.place.view}` : null;
  useEffect(() => {
    if (placeKey === null) return;
    const previous = lastPlaceKey.current;
    lastPlaceKey.current = placeKey;
    if (previous === null || previous === placeKey) return;
    const active = document.activeElement;
    if (active === null || active === document.body || !active.isConnected) document.getElementById(PLACE_HEADING_ID)?.focus({ preventScroll: true });
  }, [placeKey]);

  // The skip link names the <main> landmark by id, but the app routes by `location.hash`: left to the browser, activating it
  // would make the hash "#main-content", no route matches it and renderRoute() would fall through to the launcher (T179).
  // So the click moves the keyboard focus to <main> and the hash (the route) stays as it is.
  const skipToMain = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    document.getElementById('main-content')?.focus();
  };

  // The page of today's app that draws a place (utils/sampleViews.ts: TEMPORARY, until the dashboards and the lists exist and the whole-sample step pages retire).
  const renderPlace = (shown: Place) => {
    if (shown.cluster !== null && isClusterView(shown.view)) {
      return <VisualizerPage bgcId={shown.cluster} tab={TAB_OF_CLUSTER_VIEW[shown.view]} navigate={navigate} headingId={PLACE_HEADING_ID} />;
    }
    if (!isWholeSampleView(shown.view)) return null;
    const page = pageOfWholeSampleView(shown.view, shown.query);
    switch (page.page) {
      case 'dashboard':
        // a Starship opens on its own dashboard (T801) and a genome on its (T804)
        return isStarship(data.report) ? <StarshipDashboardPage /> : <GenomeDashboardPage />;
      case 'explorer':
        return <ExplorerPage navigate={navigate} headingId={PLACE_HEADING_ID} />;
      case 'bgc-annotate':
        return <BgcAnnotatePage navigate={navigate} />;
      case 'starship-genes':
        return <StarshipGenesPage headingId={PLACE_HEADING_ID} />;
      case 'compounds':
        return <CompoundsPage headingId={PLACE_HEADING_ID} />;
      case 'discovery':
        return <DiscoveryPage navigate={navigate} stageFocus={page.focus} />;
      case 'network':
        return <NetworkPage navigate={navigate} />;
      case 'gene-prediction':
        return <GenePredictionPage navigate={navigate} />;
    }
  };

  // Route matching
  const renderRoute = () => {
    // Top-level workflow and static routes: Never blocked or unmounted by dataset loading
    if (currentRoute === '#/progress') {
      return <ProgressPage navigate={navigate} />;
    }

    if (currentRoute === '#/' || currentRoute === '' || currentRoute === '#/home' || currentRoute === '#/upload') {
      return <HomePage navigate={navigate} />;
    }

    if (currentRoute === '#/pipeline') {
      return <AboutPage navigate={navigate} />;
    }

    if (currentRoute === '#/help') {
      return <HelpPage />;
    }

    // The features and rules document of the version the server runs, at #/rules and #/rules?rule=<ID> (utils/rulesRoute.ts, T772a); it needs no dataset.
    if (parseRulesRoute(currentRoute) !== null) {
      return <RulesPage route={currentRoute} />;
    }

    // A place of the results, `#/s/<sample>/<cluster or all>/<view>`, or an address the app had before T795, which is sent to its place by kind of sample (utils/sampleViews.ts).
    switch (place.stage) {
      case 'loading':
      case 'redirecting':
        return <LoadingScreen />;
      case 'failed':
        return <NoSamplePage asked={place.asked} reason={place.reason} />;
      case 'show':
        return (
          <>
            {notice !== null && notice.route === currentRoute && <RouteNotice text={notice.text} />}
            {renderPlace(place.place)}
          </>
        );
      case 'none':
        break;
    }

    // Fallback: Home Page
    return <HomePage navigate={navigate} />;
  };

  // A page of the results is a DATA page: its column is wide (`--page-max` of `index.css`, about 1,600 px, T798); Home, Progress, About, How to Use and the rules are prose, and keep the narrow column.
  const dataPage = place.stage !== 'none';
  // The page of a cluster draws its own visible top heading, the cluster's id (`ClusterHeading`), a Starship's `Genes` view its own, `Genes` (T803), a genome's `Clusters` view its own, `Clusters` (T806),
  // and its `Compounds` view its own, `Compounds` (T807); every other place has the app's, which a screen reader lands on and a script can focus.
  const placeDrawsItsHeading =
    place.stage === 'show' &&
    ((place.place.cluster !== null && isClusterView(place.place.view)) || (place.place.cluster === null && (place.place.view === 'genes' || place.place.view === 'clusters' || place.place.view === 'compounds')));

  return (
    <div
      data-page-width={dataPage ? 'data' : 'prose'}
      className="min-h-screen flex flex-col bg-slate-50 text-slate-900 dark:bg-dark-950 dark:text-slate-100 selection:bg-cyan-500/30 selection:text-cyan-200 transition-colors duration-200"
    >
      <a href="#main-content" onClick={skipToMain} className="skip-link">Skip to main content</a>
      <Navbar currentRoute={currentRoute} />
      <main id="main-content" tabIndex={-1} className="flex-1 max-w-[var(--page-max)] w-full mx-auto px-4 sm:px-6 lg:px-8 pt-3 focus:outline-none">
        {words !== null && !placeDrawsItsHeading && (
          <h1 id={PLACE_HEADING_ID} tabIndex={-1} className="sr-only">
            {words.heading}
          </h1>
        )}
        {renderRoute()}
      </main>
      <p role="status" aria-live="polite" className="sr-only" data-testid="place-announcement">
        {announcement}
      </p>
      <Footer />
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <BgcDataProvider>
        <AppContent />
      </BgcDataProvider>
    </ThemeProvider>
  );
};

export default App;
