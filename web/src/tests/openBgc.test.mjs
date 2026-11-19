import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as open from '../utils/openBgc.ts';
import { BGC_TAB_IDS } from '../utils/bgcRoute.ts';
import { CLUSTER_VIEW_OF_TAB, clusterRoute, wholeSampleRoute } from '../utils/viewRoute.ts';

// T456, T795: `utils/openBgc.ts` is the one place a link to a BGC's page navigates and scrolls (the address is `#/s/<sample>/<cluster>/<view>` since T795). Before it, BGC Annotate's table scrolled the
// window to the top (T351) and the Explorer, the Dashboard, the step pages and the GCF network did not, so the same click opened a BGC
// page at a different place depending on the page it came from. This file checks it four ways:
//   1. `bgcLanding`, the rule, against a hand-written table and a property over every route the app has;
//   2. `openBgc`, `bgcOpener` and `bgcLinkProps` with fake pages: what is called, in which order, and with which route;
//   3. the callers: every page that links to a BGC hands its tables the helper (the source scan is in frontendGuidelines.test.mjs);
//   4. mutants: every rule of a copy of the module is changed, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

const BGC = 'BGC_003_NC_007199.1';
const OTHER = 'BGC_004_NC_007199.1';
const SAMPLE = 'ab5f1d891200/SSB002279.1'; // the key of a sample of an opened results folder: it holds a slash
const OTHER_SAMPLE = 'GCF_000002655.1';

/** The addresses of a cluster's page: the view is the tab's (`undefined`: none named, BGC Mining's). */
const at = (id, tab) => clusterRoute(SAMPLE, id, tab === undefined ? undefined : CLUSTER_VIEW_OF_TAB[tab]);
const bgcRoute = (id, tab) => (tab === undefined ? clusterRoute(SAMPLE, id) : at(id, tab));

/** The routes of every page the app has that is not a cluster's page: the pages without a sample, the places of the whole sample, and the old addresses. */
const NON_BGC_ROUTES = [
  '#/', '', '#/home', '#/upload', '#/progress', '#/pipeline', '#/help', '#/rules', '#/dashboard', '#/bgc-annotate', '#/chemical-structure',
  '#/chemical-classification', '#/bioactivity-properties', '#/gene-prediction', '#/discovery', '#/molecules', '#/bgcs', '#/gcf-network',
  '#/visualizer', '#/bgcs/BGC_003_NC_007199.1', ...['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction', 'bgc-annotate'].map((view) => wholeSampleRoute(SAMPLE, view)),
];

/** Runs `fn(window)` with a fake browser window whose hash is `hash`: it records every `scrollTo` and lets `location.hash` be assigned. */
function withWindow(hash, fn) {
  const saved = globalThis.window;
  const scrolls = [];
  globalThis.window = { location: { hash }, scrollTo: (...args) => scrolls.push(args) };
  try {
    return fn(globalThis.window, scrolls);
  } finally {
    if (saved === undefined) delete globalThis.window;
    else globalThis.window = saved;
  }
}

/** What is wrong with a copy of the module (the real one, or a mutant): a list of sentences, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  // the links of the page are built for the sample it shows (App.tsx tells the module)
  mod.setLinkedSample(SAMPLE);
  check('the linked sample', mod.getLinkedSample(), SAMPLE);

  // 1. the rule, from a hand-written table: [route being left, cluster opened, tab named, landing]
  const TABLE = [
    // from any page that is not a cluster's page: the top, whatever view is named
    [wholeSampleRoute(SAMPLE, 'clusters'), BGC, undefined, 'top'],
    [wholeSampleRoute(SAMPLE, 'clusters'), BGC, 'annotate', 'top'],
    [wholeSampleRoute(SAMPLE, 'dashboard'), BGC, undefined, 'top'],
    [wholeSampleRoute(SAMPLE, 'bgc-annotate'), BGC, 'annotate', 'top'],
    [wholeSampleRoute(SAMPLE, 'chemical-structure'), BGC, undefined, 'top'],
    [wholeSampleRoute(SAMPLE, 'gcf-network'), BGC, undefined, 'top'],
    // the old address of the visualizer is no cluster's page: the redirect replaces it before anything is shown
    ['#/visualizer', BGC, undefined, 'top'],
    ['#/visualizer', BGC, 'structure', 'top'],
    ['#/bgcs', BGC, undefined, 'top'],
    ['#/', BGC, undefined, 'top'],
    ['', BGC, undefined, 'top'],
    // from a cluster's page to another cluster: where the window is (Prev / Next BGC, the track's keys)
    [bgcRoute(BGC), OTHER, undefined, 'stay'],
    [bgcRoute(BGC, 'structure'), OTHER, undefined, 'stay'],
    [bgcRoute(BGC), OTHER, null, 'stay'],
    // ... and when the link names the view the person is on (Prev / Next keep it): the same page with other data
    [bgcRoute(BGC, 'structure'), OTHER, 'structure', 'stay'],
    [bgcRoute(BGC), OTHER, 'consensus', 'stay'],
    // ... even when the link names another view: the person is on a cluster's page and moves to a sibling
    [bgcRoute(BGC, 'annotate'), OTHER, 'structure', 'stay'],
    // from a cluster's page to another view of the same cluster: the old view's offset means nothing on the new one
    [bgcRoute(BGC), BGC, 'structure', 'top'],
    [bgcRoute(BGC, 'bioactivity'), BGC, 'structure', 'top'],
    [bgcRoute(BGC, 'annotate'), BGC, 'consensus', 'top'],
    [bgcRoute(BGC, 'synteny'), BGC, 'mobilome', 'top'],
    // to the view the person is on: nothing changes
    [bgcRoute(BGC, 'annotate'), BGC, 'annotate', 'stay'],
    [bgcRoute(BGC), BGC, 'consensus', 'stay'],
    // from a cluster's page to the same cluster with no view named: nothing changes
    [bgcRoute(BGC), BGC, undefined, 'stay'],
    [bgcRoute(BGC, 'structure'), BGC, undefined, 'stay'],
    [bgcRoute(BGC), BGC, null, 'stay'],
    // an id that holds a dot and an underscore is read as a whole, as the route reads it
    [clusterRoute(SAMPLE, 'BGC_001_NC_007199.1', 'bgc-mining'), 'BGC_001_NC_007199.1', 'annotate', 'top'],
    [clusterRoute(SAMPLE, 'BGC_001_NC_007199.1', 'bgc-mining'), 'BGC_001_NC_007199.2', undefined, 'stay'],
    // one id that begins with another is another cluster
    [clusterRoute(SAMPLE, 'BGC_0010', 'bgc-mining'), 'BGC_001', 'structure', 'stay'],
    [clusterRoute(SAMPLE, 'BGC_001', 'bgc-mining'), 'BGC_0010', 'structure', 'stay'],
    // an id with a slash or a space of its own is one segment of the address
    [clusterRoute(SAMPLE, 'BGC 1/x', 'bgc-mining'), 'BGC 1/x', 'annotate', 'top'],
    [clusterRoute(SAMPLE, 'BGC 1/x', 'bgc-mining'), 'BGC 1', undefined, 'stay'],
    // a cluster page with no view named (an address written by hand) is on BGC Mining's view
    [`#/s/${encodeURIComponent(SAMPLE)}/${BGC}`, BGC, 'consensus', 'stay'],
    [`#/s/${encodeURIComponent(SAMPLE)}/${BGC}`, BGC, 'structure', 'top'],
  ];
  for (const [from, id, tab, expected] of TABLE) check(`landing from ${JSON.stringify(from)} to ${id} on ${tab}`, mod.bgcLanding(from, id, tab), expected);
  // a property over every page: no page but a cluster's page ever keeps the window, and a cluster's page keeps it only for another cluster, a link
  // that names no view or the view it shows
  for (const from of NON_BGC_ROUTES) {
    for (const tab of [undefined, null, ...BGC_TAB_IDS]) check(`landing from ${JSON.stringify(from)} on ${tab}`, mod.bgcLanding(from, BGC, tab), 'top');
  }
  for (const fromTab of [undefined, ...BGC_TAB_IDS]) {
    const from = bgcRoute(BGC, fromTab);
    check(`landing from ${from} to another cluster`, mod.bgcLanding(from, OTHER, undefined), 'stay');
    for (const tab of BGC_TAB_IDS) {
      check(`landing from ${from} to ${tab} of the same cluster`, mod.bgcLanding(from, BGC, tab), CLUSTER_VIEW_OF_TAB[tab] === CLUSTER_VIEW_OF_TAB[fromTab ?? 'consensus'] ? 'stay' : 'top');
      check(`landing from ${from} to ${tab} of another cluster`, mod.bgcLanding(from, OTHER, tab), 'stay');
    }
    check(`landing from ${from} to the same cluster with no view`, mod.bgcLanding(from, BGC, undefined), 'stay');
  }

  // 2. what the helper calls, and in which order. A fake page records every call; the route being left is read before navigate changes it.
  const run = (fromRoute, id, tab) => {
    const calls = [];
    let route = fromRoute;
    const deps = {
      navigate: (r) => { calls.push(['navigate', r]); route = r; },
      selectBgc: (i) => calls.push(['select', i]),
      currentRoute: () => { calls.push(['read']); return route; },
      scrollToTop: () => calls.push(['scroll']),
    };
    mod.openBgc(deps, id, tab);
    return calls;
  };
  check('a link from the Explorer', run(wholeSampleRoute(SAMPLE, 'clusters'), BGC), [['read'], ['select', BGC], ['navigate', bgcRoute(BGC)], ['scroll']]);
  check('a link from BGC Annotate names its view', run(wholeSampleRoute(SAMPLE, 'bgc-annotate'), BGC, 'annotate'), [['read'], ['select', BGC], ['navigate', bgcRoute(BGC, 'annotate')], ['scroll']]);
  check('Prev / Next BGC keeps the view and does not scroll', run(bgcRoute(BGC, 'structure'), OTHER, 'structure'), [['read'], ['select', OTHER], ['navigate', bgcRoute(OTHER, 'structure')]]);
  check('a view of the same cluster scrolls', run(bgcRoute(BGC), BGC, 'structure'), [['read'], ['select', BGC], ['navigate', bgcRoute(BGC, 'structure')], ['scroll']]);
  check('the address is built for the sample the page shows', bgcRoute(BGC), `#/s/ab5f1d891200%2FSSB002279.1/${BGC}/bgc-mining`);
  {
    // a caller may name its own sample
    const calls = [];
    mod.openBgc({ navigate: (r) => calls.push(r), selectBgc: () => {}, currentRoute: () => '#/', scrollToTop: () => {}, sample: OTHER_SAMPLE }, BGC, 'synteny');
    check('a caller\'s own sample wins over the linked one', calls, [clusterRoute(OTHER_SAMPLE, BGC, 'synteny')]);
  }
  // the browser path: the route being left is the window's hash, read BEFORE navigate changes it, and the scroll is to the top, at once
  withWindow(wholeSampleRoute(SAMPLE, 'clusters'), (win, scrolls) => {
    const navigated = [];
    const selected = [];
    const opener = mod.bgcOpener((r) => { navigated.push(r); win.location.hash = r; }, (i) => selected.push(i));
    opener(BGC, 'annotate');
    check('the opener navigates with the view', navigated, [bgcRoute(BGC, 'annotate')]);
    check('the opener selects the cluster', selected, [BGC]);
    check('from the Explorer the window goes to the top, at once', scrolls, [[{ top: 0, left: 0, behavior: 'instant' }]]);
    scrolls.length = 0;
    opener(OTHER, 'annotate');
    check('from a cluster\'s page to another cluster the window stays (the hash was read before navigate changed it)', scrolls, []);
    check('the opener navigates to the other cluster in the same view', navigated.at(-1), bgcRoute(OTHER, 'annotate'));
    win.location.hash = '';
    opener(BGC);
    check('an empty hash is the home page: the window goes to the top', scrolls.length, 1);
    scrolls.length = 0;
    win.location.hash = bgcRoute(BGC, 'bioactivity');
    mod.bgcLinkProps(BGC, 'structure').onClick({ button: 0, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false, defaultPrevented: false });
    check('a real link from a view of the same cluster goes to the top through the window\'s hash', scrolls.length, 1);
  });

  // 3. a real <a href>: its address, and a click that lands the window by the same rule
  const link = (from, id, tab) => {
    const calls = [];
    const props = mod.bgcLinkProps(id, tab, { currentRoute: () => from, scrollToTop: () => calls.push('scroll') });
    return { props, calls };
  };
  const click = (over = {}) => ({ button: 0, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false, defaultPrevented: false, ...over });
  {
    const { props, calls } = link(bgcRoute(BGC, 'bioactivity'), BGC, 'structure');
    check('the link has its address', props.href, bgcRoute(BGC, 'structure'));
    props.onClick(click());
    check('a plain click lands at the top', calls, ['scroll']);
    for (const modifier of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }, { button: 2 }, { defaultPrevented: true }]) {
      props.onClick(click(modifier));
    }
    check('a click that opens elsewhere, or was handled, moves nothing', calls, ['scroll']);
    const sibling = link(bgcRoute(BGC), OTHER, 'structure');
    sibling.props.onClick(click());
    check('a link to another cluster from a cluster\'s page keeps the window', sibling.calls, []);
    check('a link to another cluster keeps the view in its address', sibling.props.href, bgcRoute(OTHER, 'structure'));
    const fromExplorer = link(wholeSampleRoute(SAMPLE, 'clusters'), BGC, undefined);
    check('a link with no view opens BGC Mining\'s', fromExplorer.props.href, bgcRoute(BGC));
    fromExplorer.props.onClick(click());
    check('a link from the Explorer lands at the top', fromExplorer.calls, ['scroll']);
    const same = link(bgcRoute(BGC, 'annotate'), BGC, 'annotate');
    same.props.onClick(click());
    check('a link to the view the person is on moves nothing', same.calls, []);
  }
  // 4. a tab of the navigation strip (T734, the user's decision of 2026-11-07): the top, from every page, even the page of the cluster itself
  const strip = (fromRoute, id) => {
    const calls = [];
    mod.openBgc(
      { navigate: (r) => calls.push(['navigate', r]), selectBgc: (i) => calls.push(['select', i]), currentRoute: () => fromRoute, scrollToTop: () => calls.push(['scroll']) },
      id,
      undefined,
      'strip',
    );
    return calls;
  };
  check('the strip\'s BGC Visualizer tab from the Dashboard', strip(wholeSampleRoute(SAMPLE, 'dashboard'), BGC), [['select', BGC], ['navigate', bgcRoute(BGC)], ['scroll']]);
  check('the strip\'s BGC Visualizer tab on the cluster\'s own page still lands at the top', strip(bgcRoute(BGC), BGC), [['select', BGC], ['navigate', bgcRoute(BGC)], ['scroll']]);
  check('the strip\'s BGC Visualizer tab from the old visualizer route', strip('#/visualizer', BGC), [['select', BGC], ['navigate', bgcRoute(BGC)], ['scroll']]);
  check('a link of the same click keeps the rule', run(bgcRoute(BGC), BGC), [['read'], ['select', BGC], ['navigate', bgcRoute(BGC)]]);
  // the strip's tabs are real links (T794): a page by `pageLinkProps`, the BGC Visualizer tab by `bgcLinkProps(..., { from: 'strip' })`
  const stripLink = (fromRoute, id) => {
    const calls = [];
    const props = mod.bgcLinkProps(id, undefined, { from: 'strip', currentRoute: () => fromRoute, scrollToTop: () => calls.push('scroll') });
    props.onClick(click());
    return { href: props.href, calls };
  };
  for (const from of [wholeSampleRoute(SAMPLE, 'dashboard'), bgcRoute(BGC), bgcRoute(BGC, 'structure'), '#/visualizer', wholeSampleRoute(SAMPLE, 'clusters')]) {
    const { href, calls } = stripLink(from, BGC);
    check(`the strip's BGC Visualizer link from ${from} has the cluster's address`, href, bgcRoute(BGC));
    check(`the strip's BGC Visualizer link from ${from} lands at the top, even on the cluster's own page`, calls, ['scroll']);
  }
  for (const route of NON_BGC_ROUTES) {
    const calls = [];
    const props = mod.pageLinkProps(route, { scrollToTop: () => calls.push('scroll') });
    check(`a tab of the strip, ${JSON.stringify(route)}, has its address`, props.href, route);
    props.onClick(click());
    check(`a plain click on the tab ${JSON.stringify(route)} lands at the top`, calls, ['scroll']);
  }
  {
    const calls = [];
    const props = mod.bgcLinkProps(BGC, undefined, { from: 'strip', currentRoute: () => wholeSampleRoute(SAMPLE, 'dashboard'), scrollToTop: () => calls.push('scroll') });
    for (const modifier of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }, { button: 2 }, { defaultPrevented: true }]) props.onClick(click(modifier));
    check('a strip link opened in a new tab, or already handled, moves nothing', calls, []);
  }
  // the pointer click of a whole row or card (T794): the row opens the cluster, a click on the link or the button inside it is that control's own
  const hitting = (matches) => ({ target: { closest: (selector) => (matches ? { selector } : null) } });
  check('a click on a link or button inside a row is the control\'s own', mod.clickedControl(hitting(true)), true);
  check('a click on the row\'s own cell or padding is the row\'s', mod.clickedControl(hitting(false)), false);
  check('a click with no element target is the row\'s', mod.clickedControl({ target: null }), false);
  check('a target without closest (a text node, an object) is the row\'s', mod.clickedControl({ target: {} }), false);
  {
    const asked = [];
    mod.clickedControl({ target: { closest: (selector) => { asked.push(selector); return null; } } });
    check('the controls a row\'s own click gives way to', asked, ['a, button, input, select, textarea, summary']);
  }
  // 5. a real <a href> to a page that is not a cluster's (the About and How to Use pages' link to the rules page, T772a): its address, and the top on a plain click
  {
    const calls = [];
    const props = mod.pageLinkProps('#/rules', { scrollToTop: () => calls.push('scroll') });
    check('a page link has its address', props.href, '#/rules');
    props.onClick(click());
    check('a plain click on a page link lands at the top', calls, ['scroll']);
    for (const modifier of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }, { button: 2 }, { defaultPrevented: true }]) props.onClick(click(modifier));
    check('a page link that opens elsewhere, or was handled, moves nothing', calls, ['scroll']);
  }
  withWindow('#/help', (win, scrolls) => {
    mod.pageLinkProps('#/rules').onClick(click());
    check('a page link lands the window at the top, at once', scrolls, [[{ top: 0, left: 0, behavior: 'instant' }]]);
  });
  // 6. a link to a view of the whole sample (T795): the address of the sample the page shows, the top on a plain click
  {
    const calls = [];
    const props = mod.viewLinkProps('clusters', { columns: 'annotation' }, { scrollToTop: () => calls.push('scroll') });
    check('a link to a view of the whole sample has its address', props.href, wholeSampleRoute(SAMPLE, 'clusters', { columns: 'annotation' }));
    props.onClick(click());
    check('a plain click on it lands at the top', calls, ['scroll']);
    props.onClick(click({ ctrlKey: true }));
    check('a click that opens elsewhere moves nothing', calls, ['scroll']);
    check('a link with no query has none', mod.viewLinkProps('dashboard').href, wholeSampleRoute(SAMPLE, 'dashboard'));
    check('a caller\'s own sample', mod.viewLinkProps('dashboard', undefined, { sample: OTHER_SAMPLE }).href, wholeSampleRoute(OTHER_SAMPLE, 'dashboard'));
  }
  // 7. a page that shows no sample builds links that name none (the app then says the address names no sample, never another sample's cluster)
  mod.setLinkedSample(null);
  check('with no sample linked a cluster link names none', mod.bgcLinkProps(BGC).href, `#/s//${BGC}/bgc-mining`);
  check('with no sample linked a view link names none', mod.viewLinkProps('dashboard').href, '#/s//all/dashboard');
  mod.setLinkedSample(SAMPLE);
  check('a plain click', mod.isPlainLeftClick(click()), true);
  check('a middle click', mod.isPlainLeftClick(click({ button: 1 })), false);
  check('a click with a modifier', mod.isPlainLeftClick(click({ metaKey: true })), false);
  return found;
}

describe('A link to a cluster lands at one place (T456, T795)', () => {
  it('holds every check of the rule, the helper and the link', () => {
    assert.deepStrictEqual(findings(open), []);
  });

  it('is the call every page that links to a cluster makes, and no page builds a cluster\'s address or scrolls the window itself', () => {
    // T794: every control that only goes to another place is a real link; what is left of the opener is the pointer click of a whole row or card,
    // and the track's Left / Right keys
    const pages = [
      ['pages', 'ExplorerPage.tsx'],
      ['pages', 'DashboardPage.tsx'],
      ['pages', 'DiscoveryPage.tsx'],
      ['pages', 'VisualizerPage.tsx'],
    ];
    for (const parts of pages) assert.match(read(...parts), /bgcOpener\(navigate, setSelectedBgcId\)/, `${parts.join('/')} opens a BGC through bgcOpener (a row's pointer click, the track's keys)`);
    // the header: every button of the bar and every item of the view menu is a link, by pageLinkProps (T797: a click on a view lands at the top, even on the cluster's own page, as the
    // strip's tabs did; the BGC Visualizer tab is gone with the strip)
    const navbar = read('components', 'layout', 'Navbar.tsx');
    assert.doesNotMatch(navbar, /pageOpener|goTo\(|\bnavigate\(|from: 'strip'/);
    const menu = read('components', 'layout', 'ViewMenu.tsx');
    assert.match(menu, /<a\s+\{\.\.\.pageLinkProps\(hrefOf\(item\)\)\}/);
    assert.match(menu, /<a \{\.\.\.pageLinkProps\(hrefOf\(item\)\)\}/);
    assert.doesNotMatch(menu, /bgcLinkProps|\bnavigate\(|window\.location/);
    assert.match(read('components', 'bioactivity', 'CompoundPropertiesTable.tsx'), /\{\.\.\.bgcLinkProps\(bgcId, 'structure'\)\}/);
    // the handler is a plain call, so it can sit above the early returns of a page (error #310, T83)
    for (const page of ['ExplorerPage', 'DashboardPage', 'DiscoveryPage']) {
      assert.match(read('pages', `${page}.tsx`), /const handleInspectBgc = bgcOpener\(navigate, setSelectedBgcId\);/, page);
    }
    // the app tells the module which sample a page shows, before the page is drawn (App.tsx), and a link names no other
    const app = read('App.tsx');
    assert.match(app, /setLinkedSample\(place\.stage === 'none' \? data\.servedSampleId : place\.asked !== '' \? place\.asked : data\.servedSampleId\);/);
    assert.ok(app.indexOf('setLinkedSample(') < app.indexOf('return (\n    <div\n      data-page-width='), 'before anything is drawn');
  });
});

describe('The battery can fail: mutated copies of utils/openBgc.ts disagree with it (T456, T795)', () => {
  const source = read('utils', 'openBgc.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-openbgc-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const name of ['bgcRoute.ts', 'viewRoute.ts', 'steps.ts']) fs.copyFileSync(path.join(src, 'utils', name), path.join(dir, name));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/openBgc.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['every link lands at the top', "return CLUSTER_VIEW_OF_TAB[tab] === (from.view ?? DEFAULT_CLUSTER_VIEW) ? 'stay' : 'top';", "return 'top';"],
    ['no link lands at the top', "if (from === null || from.cluster === null) return 'top';", "if (from === null || from.cluster === null) return 'stay';"],
    ['the whole sample is a cluster\'s page', "if (from === null || from.cluster === null) return 'top';", "if (from === null) return 'top';"],
    ['an old address is a cluster\'s page', "if (from === null || from.cluster === null) return 'top';", "if (from === null && !fromRoute.startsWith('#/')) return 'top';"],
    ['a sibling cluster lands at the top (Prev / Next jumps)', "if (from.cluster !== bgcId) return 'stay';", ''],
    ['a view of the same cluster keeps the window', "return CLUSTER_VIEW_OF_TAB[tab] === (from.view ?? DEFAULT_CLUSTER_VIEW) ? 'stay' : 'top';", "return 'stay';"],
    ['the view the person is on lands at the top', "return CLUSTER_VIEW_OF_TAB[tab] === (from.view ?? DEFAULT_CLUSTER_VIEW) ? 'stay' : 'top';", "return CLUSTER_VIEW_OF_TAB[tab] === (from.view ?? DEFAULT_CLUSTER_VIEW) ? 'top' : 'top';"],
    ['an address with no view is on another view than BGC Mining', "(from.view ?? DEFAULT_CLUSTER_VIEW)", "(from.view ?? 'synteny')"],
    ['the same cluster with no view named lands at the top', "if (tab === undefined || tab === null) return 'stay';", "if (tab === undefined || tab === null) return 'top';"],
    ['a view of null is a named view', "if (tab === undefined || tab === null) return 'stay';", "if (tab === undefined) return 'stay';"],
    ['the cluster is compared by prefix', 'if (from.cluster !== bgcId) return', 'if (!from.cluster.startsWith(bgcId)) return'],
    ['the scroll comes before the route is read', "const landing: BgcLanding = from === 'strip' ? 'top' : bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab);\n  deps.selectBgc(bgcId);\n  deps.navigate(clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry));", "deps.selectBgc(bgcId);\n  deps.navigate(clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry));\n  const landing: BgcLanding = from === 'strip' ? 'top' : bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab);"],
    ['the cluster is not selected', '  deps.selectBgc(bgcId);\n', ''],
    ['the route loses its view', 'deps.navigate(clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry));', 'deps.navigate(clusterRoute(sampleOf(deps.sample), bgcId));'],
    ['the route names another sample', 'deps.navigate(clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry));', "deps.navigate(clusterRoute('', bgcId, viewOf(tab)));"],
    ['a caller\'s sample is ignored', 'const sampleOf = (override: string | null | undefined): string => override ?? linkedSample ?? \'\';', 'const sampleOf = (override: string | null | undefined): string => linkedSample ?? override ?? \'\';'],
    ['a page with no sample links to a made-up one', "linkedSample ?? ''", "linkedSample ?? 'sample'"],
    ['the linked sample is not set', 'linkedSample = sample;', ''],
    ['the view of no tab is another than BGC Mining\'s', "(tab === null || tab === undefined ? DEFAULT_CLUSTER_VIEW : CLUSTER_VIEW_OF_TAB[tab])", "(tab === null || tab === undefined ? 'synteny' : CLUSTER_VIEW_OF_TAB[tab])"],
    ['the window is not scrolled', "if (landing === 'top') (deps.scrollToTop ?? browserScrollToTop)();\n}", "if (landing === 'top') (deps.scrollToTop ?? (() => {}))();\n}"],
    ['the window is scrolled whatever the landing', "if (landing === 'top') (deps.scrollToTop ?? browserScrollToTop)();\n}", '(deps.scrollToTop ?? browserScrollToTop)();\n}'],
    ['the scroll animates', "behavior: 'instant'", "behavior: 'smooth'"],
    ['the scroll goes to another offset', 'top: 0, left: 0', 'top: 1, left: 0'],
    ['the empty hash is not the home page', "window.location.hash || '#/'", "window.location.hash || '#/s/ab5f1d891200%2FSSB002279.1/BGC_003_NC_007199.1/bgc-mining'"],
    ['the strip\'s BGC tab follows the link rule', "from === 'strip' ? 'top' : bgcLanding(", "from === 'strip' ? bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab) : bgcLanding("],
    ['the strip is the link rule only off the cluster page', "const landing: BgcLanding = from === 'strip' ? 'top' :", "const landing: BgcLanding = from === 'strip' && (deps.currentRoute ?? browserRoute)() !== clusterRoute(sampleOf(deps.sample), bgcId) ? 'top' :"],
    ['a link from nowhere is a strip click', "from: OpenedFrom = 'link'", "from: OpenedFrom = 'strip'"],
    ['a strip link follows the link rule', "const landing: BgcLanding = deps.from === 'strip' ? 'top' : bgcLanding(", "const landing: BgcLanding = bgcLanding("],
    ['a strip link never lands at the top', "const landing: BgcLanding = deps.from === 'strip' ? 'top' : bgcLanding(", "const landing: BgcLanding = deps.from === 'strip' ? 'stay' : bgcLanding("],
    ['a page link does not land the window', "if (isPlainLeftClick(event)) (deps.scrollToTop ?? browserScrollToTop)();", "if (isPlainLeftClick(event)) (deps.scrollToTop ?? (() => {}))();"],
    ['a page link lands the window on a modified click too', "if (isPlainLeftClick(event)) (deps.scrollToTop ?? browserScrollToTop)();", "(deps.scrollToTop ?? browserScrollToTop)();"],
    ['a page link has another address', 'href: route,', "href: '#/',"],
    ['a view link has another address', 'return pageLinkProps(wholeSampleRoute(sampleOf(deps.sample), view, query), deps);', "return pageLinkProps(wholeSampleRoute(sampleOf(deps.sample), view), deps);"],
    ['a view link is a cluster\'s', 'return pageLinkProps(wholeSampleRoute(sampleOf(deps.sample), view, query), deps);', "return pageLinkProps(clusterRoute(sampleOf(deps.sample), 'all', 'dashboard'), deps);"],
    ['a click inside a control is the row\'s', "target.closest('a, button, input, select, textarea, summary') !== null", "false"],
    ['a click on the row itself is the control\'s', "target.closest('a, button, input, select, textarea, summary') !== null", "true"],
    ['a link inside a row is not a control', "target.closest('a, button, input, select, textarea, summary')", "target.closest('button, input, select, textarea, summary')"],
    ['a button inside a row is not a control', "target.closest('a, button, input, select, textarea, summary')", "target.closest('a, input, select, textarea, summary')"],
    ['the opener drops the view', 'return (bgcId, tab) => openBgc({ navigate, selectBgc }, bgcId, tab);', 'return (bgcId) => openBgc({ navigate, selectBgc }, bgcId);'],
    ['the link has another address', 'href: clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry),', 'href: clusterRoute(sampleOf(deps.sample), bgcId),'],
    ['the link names no sample', 'href: clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry),', 'href: clusterRoute(\'\', bgcId, viewOf(tab)),'],
    ['a modified click lands the window', '      if (!isPlainLeftClick(event)) return;\n', ''],
    ['a middle click is plain', 'event.button === 0', 'event.button >= 0'],
    ['a click with Ctrl is plain', ' && !event.ctrlKey', ''],
    ['a click with Cmd is plain', ' && !event.metaKey', ''],
    ['a click already handled is plain', '!event.defaultPrevented && ', ''],
    ['the link never lands the window', "if (landing === 'top') (deps.scrollToTop ?? browserScrollToTop)();\n    },", "},"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
