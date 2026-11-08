import React, { useState, useEffect } from 'react';
import { BgcDataProvider, useBgcData } from './context/BgcDataContext';
import { Navbar } from './components/layout/Navbar';
import { Footer } from './components/layout/Footer';
import { HomePage } from './pages/HomePage';
import { DashboardPage } from './pages/DashboardPage';
import { DiscoveryPage } from './pages/DiscoveryPage';
import { ExplorerPage } from './pages/ExplorerPage';
import { BgcAnnotatePage } from './pages/BgcAnnotatePage';
import { GenePredictionPage } from './pages/GenePredictionPage';
import { VisualizerPage } from './pages/VisualizerPage';
import { NetworkPage } from './pages/NetworkPage';
import { ProgressPage } from './pages/ProgressPage';
import { AboutPage } from './pages/AboutPage';
import { HelpPage } from './pages/HelpPage';
import { RulesPage } from './pages/RulesPage';
import { AlertCircle, Loader2 } from 'lucide-react';
import { ThemeProvider } from './context/ThemeContext';
import { BGC_ANNOTATE, BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, GENE_PREDICTION, stepOfRoute } from './utils/steps';
import { parseBgcRoute } from './utils/bgcRoute';
import { parseRulesRoute } from './utils/rulesRoute';

const AppContent: React.FC = () => {
  const [currentRoute, setCurrentRoute] = useState<string>(window.location.hash || '#/');
  const { isLoading, error, selectedBgcId } = useBgcData();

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

  // The skip link names the <main> landmark by id, but the app routes by `location.hash`: left to the browser, activating it
  // would make the hash "#main-content", no route matches it and renderRoute() would fall through to the launcher (T179).
  // So the click moves the keyboard focus to <main> and the hash (the route) stays as it is.
  const skipToMain = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    document.getElementById('main-content')?.focus();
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

    // Dataset visualizer views: Show loading/error states when fetching sample reports
    if (isLoading) {
      return (
        <div className="py-32 flex flex-col items-center justify-center gap-3 text-slate-600 dark:text-slate-400">
          <Loader2 className="w-8 h-8 text-cyan-600 dark:text-cyan-500 animate-spin" />
          <p className="text-sm font-medium">Loading Consolidated Fungal BGC Dataset...</p>
        </div>
      );
    }

    if (error) {
      return (
        <div className="py-24 max-w-lg mx-auto text-center space-y-3">
          <div className="w-12 h-12 rounded-2xl bg-rose-500/10 text-rose-700 dark:text-rose-400 flex items-center justify-center mx-auto border border-rose-500/20">
            <AlertCircle className="w-6 h-6" />
          </div>
          <h3 className="text-base font-bold text-slate-900 dark:text-white">Failed to Load Dataset</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 break-words [overflow-wrap:anywhere]">{error}</p>
          <button
            type="button"
            onClick={() => navigate('#/')}
            className="px-4 py-2 rounded-xl bg-white border border-slate-300 hover:bg-slate-100 text-xs font-semibold text-slate-800 dark:bg-dark-800 dark:border-slate-700 dark:hover:bg-dark-750 dark:text-slate-200 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            Reset to Landing Page
          </button>
        </div>
      );
    }

    // The step pages, by the step's id (utils/steps.ts, T253): the BGC Mining overview (also at #/dashboard), BGC Annotate's page
    // (T351: one row per cluster, each opening the BGC page on its BGC Annotate tab, T281's), then the Chemical Structure,
    // Chemical Classification and Bioactivity & Properties views of the discovery page. The old numbered routes are gone and fall
    // to the Home fallback below.
    const stepPage = stepOfRoute(currentRoute);
    // Opt-in Gene Prediction (T553): its page needs no BGC (a Starship may have none) and says why when the dataset holds no Gene Prediction record.
    if (stepPage === GENE_PREDICTION) {
      return <GenePredictionPage navigate={navigate} />;
    }
    if (stepPage === BGC_MINING) {
      return <DashboardPage navigate={navigate} />;
    }
    if (stepPage === BGC_ANNOTATE) {
      return <BgcAnnotatePage navigate={navigate} />;
    }
    if (stepPage === CHEMICAL_STRUCTURE || stepPage === CHEMICAL_CLASSIFICATION || stepPage === BIOACTIVITY_PROPERTIES) {
      return <DiscoveryPage navigate={navigate} stageFocus={stepPage} />;
    }

    // Match #/discovery (Unified Discovery Studio)
    if (currentRoute === '#/discovery' || currentRoute === '#/molecules') {
      return <DiscoveryPage navigate={navigate} stageFocus="all" />;
    }

    // Match #/bgcs/:id and #/bgcs/:id?tab=:tab (the tab the page opens on, utils/bgcRoute.ts, T351)
    const bgcPage = parseBgcRoute(currentRoute);
    if (bgcPage) {
      return <VisualizerPage bgcId={bgcPage.bgcId} tab={bgcPage.tab} navigate={navigate} />;
    }

    // Match #/visualizer
    if (currentRoute === '#/visualizer') {
      return <VisualizerPage bgcId={selectedBgcId || ''} navigate={navigate} />;
    }

    // Match #/bgcs
    if (currentRoute === '#/bgcs') {
      return <ExplorerPage navigate={navigate} />;
    }

    // Match #/gcf-network
    if (currentRoute === '#/gcf-network') {
      return <NetworkPage navigate={navigate} />;
    }

    // Fallback: Home Page
    return <HomePage navigate={navigate} />;
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 dark:bg-dark-950 dark:text-slate-100 selection:bg-cyan-500/30 selection:text-cyan-200 transition-colors duration-200">
      <a href="#main-content" onClick={skipToMain} className="skip-link">Skip to main content</a>
      <Navbar currentRoute={currentRoute} navigate={navigate} />
      <main id="main-content" tabIndex={-1} className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 pt-3 focus:outline-none">
        {renderRoute()}
      </main>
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
