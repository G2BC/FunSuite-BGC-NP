import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as route from '../utils/bgcRoute.ts';

// T351, T795: `utils/bgcRoute.ts` READS the old address of a BGC's page and of one of its tabs (`#/bgcs/<id>?tab=<tab>`), which `utils/sampleViews.ts` sends to the new address
// (`#/s/<sample>/<cluster>/<view>`, `utils/viewRoute.ts`); nothing builds the old shape any more. It also holds the ids of the page's tabs. This file checks it three ways:
//   1. against the page that uses it: the tab ids are the ones `VisualizerPage` lists, in its order, and the page and `App.tsx`
//      read the route through this module only;
//   2. against hand-written cases: every route form, the ids that hold a dot, an underscore, a space or a `?`, a tab the page does
//      not have, the routes that are not a BGC page's;
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

/** The ids of the tabs `VisualizerPage` builds, in its order. */
function visualizerTabIds() {
  const page = read('pages', 'VisualizerPage.tsx');
  const start = page.indexOf('const tabs: TabItem[] = [');
  assert.ok(start >= 0, 'VisualizerPage builds its tabs in a `const tabs: TabItem[]`');
  const block = page.slice(start, page.indexOf('\n  ];', start));
  return [...block.matchAll(/\n {6}id: '(\w+)',/g)].map((m) => m[1]);
}

/** Checks of a copy of the module (the real one, or a mutant): the list of what is wrong, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  // 1. the tab ids are the page's, in its order
  check('the tab ids', [...mod.BGC_TAB_IDS], visualizerTabIds());
  check('the prefix', mod.BGC_ROUTE_PREFIX, '#/bgcs/');
  // 2. nothing builds the old shape any more (T795)
  check('no builder of the old address is left', typeof mod.bgcRoute, 'undefined');
  // 3. reading one
  const P = (r) => mod.parseBgcRoute(r);
  check('the bare route', P('#/bgcs/BGC_003_NC_007199.1'), { bgcId: 'BGC_003_NC_007199.1', tab: null });
  check('the route of the BGC Annotate tab', P('#/bgcs/BGC_003_NC_007199.1?tab=annotate'), { bgcId: 'BGC_003_NC_007199.1', tab: 'annotate' });
  for (const tab of mod.BGC_TAB_IDS) check(`the ${tab} tab`, P(`#/bgcs/x?tab=${tab}`), { bgcId: 'x', tab });
  check('a tab the page does not have', P('#/bgcs/BGC_001?tab=settings'), { bgcId: 'BGC_001', tab: null });
  check('an upper-case tab', P('#/bgcs/BGC_001?tab=Annotate'), { bgcId: 'BGC_001?tab=Annotate', tab: null });
  check('an empty tab', P('#/bgcs/BGC_001?tab='), { bgcId: 'BGC_001?tab=', tab: null });
  check('another query key', P('#/bgcs/BGC_001?view=annotate'), { bgcId: 'BGC_001?view=annotate', tab: null });
  check('the tab is not the end of the route', P('#/bgcs/BGC_001?tab=annotate&x=1'), { bgcId: 'BGC_001?tab=annotate&x=1', tab: null });
  check('an id with a ? of its own, as before', P('#/bgcs/BGC_001_a?b'), { bgcId: 'BGC_001_a?b', tab: null });
  check('an id with a ? of its own and a tab', P('#/bgcs/BGC_001_a?b?tab=annotate'), { bgcId: 'BGC_001_a?b', tab: 'annotate' });
  // T629: the tabs of the page are the five steps in order, then Starship Machinery and the synteny; the id of the tab that was merged into Step 2 still opens it
  check('the tabs, in the page\'s order', [...mod.BGC_TAB_IDS], ['consensus', 'annotate', 'structure', 'classification', 'bioactivity', 'mobilome', 'synteny']);
  check('the old genes address opens BGC Annotate\'s tab', P('#/bgcs/BGC_001?tab=genes'), { bgcId: 'BGC_001', tab: 'annotate' });
  check('the old genes address of an id with a ? of its own', P('#/bgcs/BGC_001_a?b?tab=genes'), { bgcId: 'BGC_001_a?b', tab: 'annotate' });
  check('the old mobilome and consensus addresses are tabs still', [P('#/bgcs/x?tab=mobilome').tab, P('#/bgcs/x?tab=consensus').tab], ['mobilome', 'consensus']);
  check('the aliases', { ...mod.BGC_TAB_ALIASES }, { genes: 'annotate' });
  check('tabOfRoute reads an id, an alias and nothing else', ['consensus', 'genes', 'Genes', 'settings', '', 'toString', '__proto__'].map((v) => mod.tabOfRoute(v)), ['consensus', 'annotate', null, null, null, null, null]);
  check('an id with a space, trimmed as before', P('#/bgcs/ BGC_001 '), { bgcId: 'BGC_001', tab: null });
  check('an id with a space and a tab', P('#/bgcs/ BGC_001 ?tab=annotate'), { bgcId: 'BGC_001', tab: 'annotate' });
  check('no id at all', P('#/bgcs/'), { bgcId: '', tab: null });
  check('no id and a tab', P('#/bgcs/?tab=annotate'), { bgcId: '', tab: 'annotate' });
  for (const other of ['#/bgcs', '#/bgc-annotate', '#/', '', '#/visualizer', '#/gcf-network', '#/bgcs?tab=annotate', '#bgcs/x', '#/BGCS/x']) {
    check(`${JSON.stringify(other)} is no BGC page`, P(other), null);
  }
  // 4. an old address of every tab, for ids of the shapes consolidation writes, is read
  for (const id of ['BGC_001_NC_007199.1', 'BGC_012_scaffold_5', 'BGC_007_JAJEVL010000012.1', 'a.b-c_d']) {
    check(`${id} with no tab`, P(`#/bgcs/${id}`), { bgcId: id, tab: null });
    for (const tab of mod.BGC_TAB_IDS) check(`${id} on ${tab}`, P(`#/bgcs/${id}?tab=${tab}`), { bgcId: id, tab });
  }
  // 5. the guard
  // 6. the address decides the selection (T739): a cluster of the dataset that is not the selected one, and nothing else
  const IDS = ['BGC_001_NC_007199.1', 'BGC_004_NC_007199.1', 'BGC_009_NC_007199.1'];
  const S = (route, ids, selected) => mod.selectionForRoute(route, ids, selected);
  check('a reload on BGC_004 while the loader selected BGC_001', S('BGC_004_NC_007199.1', IDS, 'BGC_001_NC_007199.1'), 'BGC_004_NC_007199.1');
  check('a reload before any cluster is selected', S('BGC_009_NC_007199.1', IDS, null), 'BGC_009_NC_007199.1');
  check('a reload before any cluster is selected (undefined)', S('BGC_009_NC_007199.1', IDS, undefined), 'BGC_009_NC_007199.1');
  check('the selected cluster needs no change', S('BGC_004_NC_007199.1', IDS, 'BGC_004_NC_007199.1'), null);
  check('a cluster the dataset does not hold decides nothing', S('BGC_077_NC_007199.1', IDS, 'BGC_001_NC_007199.1'), null);
  check('a dataset not loaded yet decides nothing', S('BGC_004_NC_007199.1', [], null), null);
  check('a route with no cluster decides nothing', [S('', IDS, 'BGC_001_NC_007199.1'), S(null, IDS, 'BGC_001_NC_007199.1'), S(undefined, IDS, null)], [null, null, null]);
  check('an id is matched whole, not by prefix or case', [S('BGC_004', IDS, null), S('bgc_004_nc_007199.1', IDS, null), S('BGC_004_NC_007199.1 ', IDS, null)], [null, null, null]);
  check('isBgcTabId', ['annotate', 'synteny', 'Annotate', '', 'bgc-annotate', null, undefined, 3, 'genes'].map((v) => mod.isBgcTabId(v)), [true, true, false, false, false, false, false, false, false]);
  return found;
}

describe('The old address of a BGC page and of its tab is still read: #/bgcs/<id>?tab=<tab> (T351, T795)', () => {
  it('holds on the real module: the page\'s tab ids, every route form, the ids and the routes that are not a BGC page\'s', () => {
    assert.deepStrictEqual(findings(route), []);
  });

  it('is read by the redirect alone: App.tsx never reads the old shape, and the pages build no address of it', () => {
    const app = read('App.tsx');
    const page = read('pages', 'VisualizerPage.tsx');
    const annotatePage = read('pages', 'BgcAnnotatePage.tsx');
    assert.doesNotMatch(app, /parseBgcRoute|bgcRoute/, 'App.tsx asks utils/sampleViews.ts (useResultsPlace) what an old address means');
    assert.match(read('utils', 'sampleViews.ts'), /const bgc = parseBgcRoute\(route\);\s*if \(bgc !== null\) return \{ page: 'bgc', bgcId: decodeRoutePart\(bgc\.bgcId\), tab: bgc\.tab \};/);
    // T456: the address is built in ONE place, `utils/openBgc.ts`, which every link goes through (openBgc.test.mjs pins the callers); Prev / Next keep the view (T795)
    assert.match(page, /if \(prevBgc\) openBgc\(prevBgc\.consolidated_id, shownTab\);/);
    assert.match(page, /if \(nextBgc\) openBgc\(nextBgc\.consolidated_id, shownTab\);/);
    // T794: BGC Annotate's table is a table of real links, each `bgcLinkProps(id, 'annotate')`: the page builds no address and calls no opener
    assert.doesNotMatch(annotatePage, /bgcOpener|openBgc|navigate\(/);
    assert.match(read('components', 'annotation', 'BgcAnnotateTable.tsx'), /\{\.\.\.bgcLinkProps\(row\.bgcId, 'annotate'\)\}/);
    assert.match(read('utils', 'openBgc.ts'), /deps\.navigate\(clusterRoute\(sampleOf\(deps\.sample\), bgcId, viewOf\(tab\)\)\);/);
  });

  it('selects the cluster the address names when the route changes AND when the dataset arrives, never from the selection itself (T739)', () => {
    const page = read('pages', 'VisualizerPage.tsx');
    // after a reload the page renders before the dataset arrives and the loader then selects bgcs[0]: the effect also depends on the dataset
    assert.match(page, /useEffect\(\(\) => \{\s*const wanted = selectionForRoute\(bgcId, \(report\.bgcs \|\| \[\]\)\.map\(\(b\) => b\.consolidated_id\), selectedBgc\?\.consolidated_id\);\s*if \(wanted !== null\) setSelectedBgcId\(wanted\);\s*\}, \[bgcId, report\.bgcs\]\);/);
    assert.match(page, /import \{ selectionForRoute \} from '..\/utils\/bgcRoute';/);
    // not on the selection: a select that does not navigate (the GCF network) must not be undone by the page on screen
    const effect = page.slice(page.indexOf('const wanted = selectionForRoute('), page.indexOf('[bgcId, report.bgcs]') + 24);
    assert.doesNotMatch(effect, /\[[^\]]*selectedBgc/, 'the selection is not a dependency of the effect');
  });

  it('draws the view the address names (T795): the page keeps no tab state of its own and every tab is a link to its view\'s address', () => {
    const page = read('pages', 'VisualizerPage.tsx');
    assert.match(page, /tab: routeTab = null, navigate \}\) => \{/);
    assert.match(page, /const shownTab: TabId = routeTab \?\? 'consensus';/, 'the page opens on Step 1, the first of the five steps in their order (T629)');
    assert.doesNotMatch(page, /useState<TabId \| null>|setActiveTab|activeTab/, 'no tab state: a click changes the address, and a reload, Back and Forward restore the view');
    assert.match(page, /<nav\s+ref=\{viewStripRef\}\s+aria-label="Views of this cluster"/);
    assert.match(page, /\{\.\.\.bgcLinkProps\(currentBgc\.consolidated_id, tab\.id\)\}\s+aria-current=\{isActive \? 'page' : undefined\}/);
    assert.doesNotMatch(page, /role="tablist"|role="tab"/);
    // the view the address names is brought into the strip when it changes, by the strip's own scroll (a reload at 390 px opened on a view that was out of sight)
    assert.match(page, /useLayoutEffect\(\(\) => \{\s*const strip = viewStripRef\.current;\s*const current = strip\?\.querySelector<HTMLElement>\('\[aria-current="page"\]'\);\s*if \(strip && current\) revealInStrip\(strip, current\);\s*\}, \[shownTab, currentBgc\?\.consolidated_id\]\);/);
  });
});

describe('The battery can fail: mutated copies of utils/bgcRoute.ts disagree with it (T351)', () => {
  const source = fs.readFileSync(path.join(src, 'utils', 'bgcRoute.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-bgcroute-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/bgcRoute.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['two tabs swap places', "['consensus', 'annotate',", "['annotate', 'consensus',"],
    ['a tab is left out', "'mobilome', 'synteny'] as const", "'mobilome'] as const"],
    ['a tab the page has not is accepted', "'mobilome', 'synteny'] as const", "'mobilome', 'synteny', 'settings'] as const"],
    ['the merged tab\'s address opens another tab', "{ genes: 'annotate' }", "{ genes: 'consensus' }"],
    ['the merged tab\'s address is lost', "{ genes: 'annotate' }", '{}'],
    ['an alias is read from the prototype', 'Object.prototype.hasOwnProperty.call(BGC_TAB_ALIASES, value) ? BGC_TAB_ALIASES[value] : null', 'BGC_TAB_ALIASES[value] ?? null'],
    ['the prefix changes', "export const BGC_ROUTE_PREFIX = '#/bgcs/';", "export const BGC_ROUTE_PREFIX = '#/bgc/';"],
    ['the tab key changes', "const query = /^(.*)\\?tab=([a-z]+)$/.exec(rest);", "const query = /^(.*)\\?view=([a-z]+)$/.exec(rest);"],
    ['a builder of the old address comes back', "/** What a BGC page's route names", "export const bgcRoute = (bgcId: string): string => `${BGC_ROUTE_PREFIX}${bgcId}`;\n\n/** What a BGC page's route names"],
    ['the id is no longer trimmed', "return { bgcId: rest.trim(), tab: null };", "return { bgcId: rest, tab: null };"],
    ['the id of a tab route is no longer trimmed', "return { bgcId: query[1].trim(), tab: tabOfRoute(query[2]) };", "return { bgcId: query[1], tab: tabOfRoute(query[2]) };"],
    ['an unknown tab is kept', 'tab: tabOfRoute(query[2])', 'tab: query[2] as BgcTabId'],
    ['the query is read anywhere in the route', '/^(.*)\\?tab=([a-z]+)$/', '/^(.*?)\\?tab=([a-z]+)/'],
    ['a tab in capitals is read', '/^(.*)\\?tab=([a-z]+)$/', '/^(.*)\\?tab=([a-zA-Z]+)$/i'],
    ['the first ? starts the query', '/^(.*)\\?tab=([a-z]+)$/', '/^([^?]*)\\?tab=([a-z]+)$/'],
    ['the routes of other pages are BGC pages', "if (!route.startsWith(BGC_ROUTE_PREFIX)) return null;", "if (!route.startsWith('#/')) return null;"],
    ['the bare #/bgcs is a BGC page', "if (!route.startsWith(BGC_ROUTE_PREFIX)) return null;", "if (!route.startsWith(BGC_ROUTE_PREFIX.slice(0, -1))) return null;"],
    ['a cluster the dataset lacks is selected', "if (!routeBgcId || !clusterIds.includes(routeBgcId)) return null;", "if (!routeBgcId) return null;"],
    ['the selected cluster is selected again', 'return routeBgcId === selectedId ? null : routeBgcId;', 'return routeBgcId;'],
    ['the first cluster is selected', 'return routeBgcId === selectedId ? null : routeBgcId;', 'return routeBgcId === selectedId ? null : clusterIds[0];'],
    ['the selection wins over the address', 'return routeBgcId === selectedId ? null : routeBgcId;', 'return selectedId ? null : routeBgcId;'],
    ['every string is a tab id', "return typeof value === 'string' && (BGC_TAB_IDS as readonly string[]).includes(value);", "return typeof value === 'string';"],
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
