import React from 'react';
import { Activity, ArrowLeft, ChevronRight, Dna, Sun, Moon } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { useTheme } from '../../context/ThemeContext';
import { getPipelineStatus } from '../../services/api';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { useBarTightness } from '../../utils/useBarTightness';
import { backLink, backLinkName, buildTrail, sampleGroups, sampleStepName, clusterStepName } from '../../utils/contextBar';
import { recallPlace } from '../../utils/lastPlace';
import { bgcLinkProps, pageLinkProps } from '../../utils/openBgc';
import { sampleDisplayFields } from '../../utils/sampleKey';
import { sampleKind } from '../../utils/sampleKind';
import { parseLegacyRoute, sampleFacts } from '../../utils/sampleViews';
import { currentItemIndex, viewMenuItems, viewMenuLabel } from '../../utils/viewMenu';
import { TAB_OF_CLUSTER_VIEW, carriedQuery, parseViewRoute, wholeSampleRoute } from '../../utils/viewRoute';
import { ClusterPicker } from './ClusterPicker';
import { Stepper } from './Picker';
import type { StepLink } from './Picker';
import { SamplePicker } from './SamplePicker';
import { ViewMenu } from './ViewMenu';

interface NavbarProps {
  currentRoute: string;
}

/** The mark of the wordmark: the original FunSuite-BGC-NP logo, a gradient tile with a slowly turning DNA helix (still for a user who asked for less motion). */
const BrandMark: React.FC = () => (
  <span
    className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-cyan-400/40 bg-gradient-to-tr from-cyan-600 via-indigo-600 to-purple-600 shadow-md shadow-cyan-500/20 transition-transform group-hover:scale-105 motion-reduce:transition-none motion-reduce:group-hover:scale-100"
    aria-hidden="true"
  >
    <Dna className="h-5 w-5 text-white animate-spin-slow motion-reduce:animate-none" aria-hidden="true" />
  </span>
);

/** The level separator of the path: decorative, the controls and their names say the levels. */
const Crumb: React.FC = () => <ChevronRight className="h-3 w-3 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />;

const BAR_LINK_CLASS =
  'inline-flex min-h-7 items-center rounded-md px-2 py-1 text-xs font-medium whitespace-nowrap no-underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

export const Navbar: React.FC<NavbarProps> = ({ currentRoute }) => {
  const { report, servedSampleId, availableSamples, resultsFolders } = useBgcData();
  // The place the address names: the context bar and the view menu are built from it (T795, T796, T797).
  const place = parseViewRoute(currentRoute);
  const { theme, toggleTheme } = useTheme();
  const [isJobExecuting, setIsJobExecuting] = React.useState<boolean>(false);
  const headerRef = React.useRef<HTMLElement>(null);
  const barRef = React.useRef<HTMLDivElement>(null);
  const trailRef = React.useRef<HTMLElement>(null);
  // Every control of the bar and of the view menu that opens a page is a real link (T794) and a plain click on it opens its page at the top (T734, `utils/openBgc.ts`: the one
  // place the window is scrolled); the theme switch and the two pickers' buttons are the controls that stay buttons.

  // The header's height (it changes with the width, the wrapped rows and the running-job item) is the page's `scroll-padding-top` (index.css) while the header is sticky: a control
  // that takes the keyboard focus is scrolled to just below it, never under it (T170).
  useHeightVariable(headerRef, '--header-height');
  // The wordmark gives way when the path of the bar is squeezed (T796): a measurement of the bar, written as its `data-tight` attribute.
  useBarTightness(barRef, trailRef);

  React.useEffect(() => {
    let isMounted = true;
    const checkStatus = async () => {
      try {
        const res = await getPipelineStatus();
        if (isMounted) {
          setIsJobExecuting(res.job?.status === 'running');
        }
      } catch {
        if (isMounted) setIsJobExecuting(false);
      }
    };
    checkStatus();
    const timer = setInterval(checkStatus, 2500);
    return () => {
      isMounted = false;
      clearInterval(timer);
    };
  }, []);

  // ---- the context bar: one control for each level of the place the address names (T796, `utils/contextBar.ts`) -------------------------------------------------------------
  const groups = React.useMemo(() => sampleGroups(availableSamples, resultsFolders), [availableSamples, resultsFolders]);
  const askedSample = place !== null ? place.sample : '';
  const held = askedSample !== '' && servedSampleId === askedSample;
  const trail = React.useMemo(() => {
    if (place === null) return null;
    return buildTrail({
      place: { sample: place.sample, cluster: place.cluster, view: place.view },
      groups,
      held: held ? { kind: sampleKind(report), bgcs: report.bgcs ?? [], ...sampleDisplayFields(report) } : null,
    });
  }, [place?.sample, place?.cluster, place?.view, groups, held, report]);
  // A page that names no sample (Home, About, How to Use, the rules, Progress) has the bar alone and, when results were open in this browser tab, one link back to them (`proposal.md` §6.9).
  const back = place === null && parseLegacyRoute(currentRoute) === null ? backLink(recallPlace(sessionStorage)) : null;

  const stepOf = (link: StepLink['link'], name: string): StepLink => ({ link, name });
  const isPipelineActive = currentRoute === '#/pipeline';
  const isHelpActive = currentRoute === '#/help';

  // ---- the view menu: the views the sample offers at the scope the address names (T797, `utils/viewMenu.ts`) ------------------------------------------------------------------
  // Nothing is drawn until the dataset of the sample the address names is held: its kind and its facts decide what is offered, and a page that names no sample has the bar alone
  // (`proposal.md` §6.9).
  const facts = React.useMemo(() => (held ? sampleFacts(report) : null), [held, report]);
  const menu = React.useMemo(() => {
    if (place === null || facts === null) return null;
    const items = viewMenuItems(place.cluster, facts);
    return { items, label: viewMenuLabel(place.cluster, facts.kind), current: currentItemIndex(items, place.view) };
  }, [place?.cluster, place?.view, facts]);

  return (
    <header
      ref={headerRef}
      className="sticky top-0 z-40 w-full border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-dark-900 max-[1099px]:relative [@media(max-height:500px)]:relative"
    >
      {/* THE CONTEXT BAR: the wordmark, the sample, the scope, the cluster, the running job and the application's own pages (T796). It is the first row of the header on every page. */}
      <div className="border-b border-slate-200 dark:border-slate-800">
        <div ref={barRef} className="ctx-bar relative mx-auto max-w-[var(--page-max)] px-4 sm:px-6 lg:px-8">
          <a
            {...pageLinkProps('#/')}
            className="ctx-brand group flex shrink-0 items-center gap-2 rounded-md p-1 text-sm font-semibold whitespace-nowrap text-slate-900 no-underline dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            aria-label="FunSuite-BGC-NP: Home, start a job or open results"
          >
            <BrandMark />
            <span className="ctx-wordmark bg-gradient-to-r from-slate-900 via-indigo-950 to-cyan-700 bg-clip-text text-base font-extrabold tracking-tight text-transparent dark:from-white dark:via-slate-100 dark:to-cyan-300">FunSuite-BGC-NP</span>
          </a>

          {(trail !== null || back !== null) && <span className="ctx-sep h-6 w-px shrink-0 bg-slate-300 dark:bg-slate-700" aria-hidden="true" />}

          {trail !== null && (
            <nav ref={trailRef} className="ctx-trail" aria-label={trail.showClusterPicker || trail.unofferedCurrent !== null ? 'Sample and cluster' : 'Sample and scope'}>
              <SamplePicker current={trail.sample} groups={groups} />
              {trail.sampleSteps !== null && (
                <Stepper
                  previous={stepOf(
                    trail.sampleSteps.previous === null ? null : pageLinkProps(wholeSampleRoute(trail.sampleSteps.previous.key, 'dashboard')),
                    sampleStepName('previous', trail.sampleSteps.previous),
                  )}
                  next={stepOf(
                    trail.sampleSteps.next === null ? null : pageLinkProps(wholeSampleRoute(trail.sampleSteps.next.key, 'dashboard')),
                    sampleStepName('next', trail.sampleSteps.next),
                  )}
                />
              )}
              {trail.scope !== null && (
                <>
                  <Crumb />
                  {trail.scope.link !== null ? (
                    <a
                      {...pageLinkProps(trail.scope.link)}
                      className={`${BAR_LINK_CLASS} text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white`}
                    >
                      {trail.scope.words}
                    </a>
                  ) : (
                    <span aria-current="true" className="inline-flex min-h-7 items-center whitespace-nowrap px-2 py-1 text-xs font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]">
                      {trail.scope.words}
                    </span>
                  )}
                </>
              )}
              {trail.scope !== null && trail.showClusterPicker && (
                <>
                  <Crumb />
                  <ClusterPicker sample={trail.sample.key} entries={trail.clusters} current={trail.current} view={trail.view} />
                  {trail.clusterSteps !== null && trail.current !== null && (
                    <Stepper
                      previous={stepOf(
                        trail.clusterSteps.previous === null ? null : bgcLinkProps(trail.clusterSteps.previous.id, TAB_OF_CLUSTER_VIEW[trail.view], { sample: trail.sample.key }),
                        clusterStepName('previous', trail.clusterSteps.previous),
                      )}
                      next={stepOf(
                        trail.clusterSteps.next === null ? null : bgcLinkProps(trail.clusterSteps.next.id, TAB_OF_CLUSTER_VIEW[trail.view], { sample: trail.sample.key }),
                        clusterStepName('next', trail.clusterSteps.next),
                      )}
                    />
                  )}
                </>
              )}
              {trail.unofferedCurrent !== null && (
                <>
                  <Crumb />
                  <span aria-current="true" className="inline-flex min-h-7 min-w-0 items-center px-2 py-1 font-mono text-xs font-bold text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
                    {trail.unofferedCurrent}
                  </span>
                </>
              )}
            </nav>
          )}

          {back !== null && (
            <a
              {...pageLinkProps(back.href)}
              aria-label={backLinkName(back)}
              className="ctx-back inline-flex min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-xs font-semibold text-cyan-700 no-underline dark:text-cyan-400 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              <ArrowLeft className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span className="min-w-0 truncate">
                Back to {back.cluster !== null && <><span className="font-mono">{back.cluster}</span> · </>}
                {back.view}
                <span className="font-normal text-slate-600 dark:text-slate-400"> in <span className="font-mono">{back.sample}</span></span>
              </span>
            </a>
          )}

          <span className="ctx-spacer min-w-0 flex-1" aria-hidden="true" />

          {isJobExecuting && (
            <a
              {...pageLinkProps('#/progress')}
              className="ctx-job inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-cyan-700 bg-cyan-100 px-2.5 text-xs font-bold whitespace-nowrap text-cyan-900 no-underline running-halo hover:bg-cyan-200 dark:border-cyan-400 dark:bg-cyan-950/80 dark:text-cyan-300 dark:hover:bg-cyan-900/80 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              title="Pipeline is currently executing — click to view live telemetry"
              aria-label="Executing Steps: the pipeline is running, open the live progress"
            >
              <Activity className="h-3.5 w-3.5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
              <span className="ctx-job-label">Executing Steps</span>
            </a>
          )}

          <nav aria-label="Application" className="flex shrink-0 items-center gap-1">
            {/* From 1280 to 1535 px the page says "About" alone; from 1536 px, and always for a screen reader, it is the whole name (`proposal.md` decision 2). */}
            <a
              {...pageLinkProps('#/pipeline')}
              className={`${BAR_LINK_CLASS} ${
                isPipelineActive
                  ? 'font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white'
              }`}
              aria-label="About FunSuite-BGC-NP"
              aria-current={isPipelineActive ? 'page' : undefined}
            >
              <span className="2xl:hidden">About</span>
              <span className="hidden 2xl:inline">About FunSuite-BGC-NP</span>
            </a>
            <a
              {...pageLinkProps('#/help')}
              className={`${BAR_LINK_CLASS} ${
                isHelpActive
                  ? 'font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white'
              }`}
              aria-current={isHelpActive ? 'page' : undefined}
            >
              How to Use
            </a>
            <button
              type="button"
              onClick={toggleTheme}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-slate-500 bg-white text-slate-700 cursor-pointer hover:bg-slate-100 hover:text-amber-700 dark:border-slate-400 dark:bg-dark-900 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-amber-400 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              aria-label={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4 text-amber-700 dark:text-amber-400" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
              )}
            </button>
          </nav>
        </div>
      </div>

      {/* THE VIEW MENU: the views of the place, links, with what does not fit in More (T797). It replaces the strip of today's pages and the cluster page's own tab strip. */}
      {menu !== null && place !== null && (
        <div className="mx-auto max-w-[var(--page-max)] px-4 sm:px-6 lg:px-8">
          <ViewMenu sample={place.sample} cluster={place.cluster} label={menu.label} items={menu.items} current={menu.current} carried={carriedQuery(place.query)} />
        </div>
      )}
    </header>
  );
};
