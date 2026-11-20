import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as route from '../utils/viewRoute.ts';
import { BGC_TAB_IDS } from '../utils/bgcRoute.ts';

// T795: `utils/viewRoute.ts` is the ONE module that spells and reads the address of a place in the results, `#/s/<sample>/<cluster or all>/<view>?<query>`
// (`docs/redesign/proposal.md` §6.2 and §6.6). This file checks it four ways:
//   1. every name of §6.6 (the views of the whole sample, the views of a cluster) built and read back, for a plain sample and for the key of a sample of an opened
//      results folder, which holds a slash;
//   2. the encoding rule, with the names the proposal lists: a space, `?`, `#`, `%`, `&` and `/` in a name, a cluster id with dots, a malformed percent-encoding;
//   3. the routes that are not an address of a place, the incomplete ones, the ones with too many segments;
//   4. mutants: every rule of a copy of the module is changed, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

const SAMPLE = 'GCA_012959155.1';
const FOLDER_SAMPLE = 'ab5f1d891200/SSB002279.1';
const CLUSTER = 'BGC_003_NC_007199.1';

/** What is wrong with a copy of the module (the real one, or a mutant): a list of sentences, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const P = (r) => mod.parseViewRoute(r);
  const parsed = (sample, cluster, view, query = {}, extra = []) => ({ sample, cluster, view, query, extra });

  // 1. the names of the design
  check('the prefix', mod.SAMPLE_ROUTE_PREFIX, '#/s/');
  check('the reserved word', mod.ALL_CLUSTERS, 'all');
  check('the views of the whole sample', [...mod.WHOLE_SAMPLE_VIEWS], ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction']);
  check('the retired step views (T808): names an address is redirected from, no view', [...mod.RETIRED_STEP_VIEWS], ['bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties']);
  check('a retired step view is no whole-sample view and is told apart', [mod.isRetiredStepView('bgc-annotate'), mod.isRetiredStepView('bioactivity-properties'), mod.isRetiredStepView('dashboard'), mod.isRetiredStepView('synteny'), mod.isRetiredStepView(null), mod.isRetiredStepView('constructor')], [true, true, false, false, false, false]);
  check('the views of a cluster', [...mod.CLUSTER_VIEWS], ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'starship-machinery', 'synteny']);
  check('the dashboard is the default of the whole sample', mod.DEFAULT_WHOLE_SAMPLE_VIEW, 'dashboard');
  check('BGC Mining is the default of a cluster', mod.DEFAULT_CLUSTER_VIEW, 'bgc-mining');
  // the old tab ids and the views are one table, in the page's order
  check('every tab id has a view, in the page\'s order', BGC_TAB_IDS.map((tab) => mod.CLUSTER_VIEW_OF_TAB[tab]), [...mod.CLUSTER_VIEWS]);
  check('every view has its tab, and back', [...mod.CLUSTER_VIEWS].map((view) => mod.CLUSTER_VIEW_OF_TAB[mod.TAB_OF_CLUSTER_VIEW[view]]), [...mod.CLUSTER_VIEWS]);
  check('a whole-sample view', [mod.isWholeSampleView('dashboard'), mod.isWholeSampleView('bgc-annotate'), mod.isWholeSampleView('synteny'), mod.isWholeSampleView('toString'), mod.isWholeSampleView(null)], [true, false, false, false, false]);
  check('a cluster view', [mod.isClusterView('synteny'), mod.isClusterView('dashboard'), mod.isClusterView('constructor'), mod.isClusterView(undefined)], [true, false, false, false]);

  // every name built and read back, for a plain sample and for a folder's key
  for (const sample of [SAMPLE, FOLDER_SAMPLE]) {
    const encoded = encodeURIComponent(sample);
    for (const view of mod.WHOLE_SAMPLE_VIEWS) {
      const built = mod.wholeSampleRoute(sample, view);
      check(`${view} of the whole sample`, built, `#/s/${encoded}/all/${view}`);
      check(`${view} of the whole sample, read back`, P(built), parsed(sample, null, view));
    }
    for (const view of mod.CLUSTER_VIEWS) {
      const built = mod.clusterRoute(sample, CLUSTER, view);
      check(`${view} of ${CLUSTER}`, built, `#/s/${encoded}/${CLUSTER}/${view}`);
      check(`${view} of ${CLUSTER}, read back`, P(built), parsed(sample, CLUSTER, view));
    }
  }
  check('a sample key with a slash is one segment', mod.wholeSampleRoute(FOLDER_SAMPLE, 'dashboard'), '#/s/ab5f1d891200%2FSSB002279.1/all/dashboard');
  check('a cluster opens on BGC Mining by default', mod.clusterRoute(SAMPLE, CLUSTER), `#/s/${SAMPLE}/${CLUSTER}/bgc-mining`);
  check('a cluster id with dots, underscores and a version', P(mod.clusterRoute(SAMPLE, 'BGC_007_JAJEVL010000012.1', 'synteny')), parsed(SAMPLE, 'BGC_007_JAJEVL010000012.1', 'synteny'));
  check('a split part of a cluster', P(mod.clusterRoute(SAMPLE, 'BGC_007a_NC_007199.1', 'bgc-mining')), parsed(SAMPLE, 'BGC_007a_NC_007199.1', 'bgc-mining'));

  // the query: the sub-view, a filter, the gene shown
  check('a query', mod.wholeSampleRoute(SAMPLE, 'clusters', { columns: 'annotation' }), `#/s/${SAMPLE}/all/clusters?columns=annotation`);
  check('a query, read back', P(`#/s/${SAMPLE}/all/clusters?columns=chemistry`), parsed(SAMPLE, null, 'clusters', { columns: 'chemistry' }));
  check('the genes view with a gene', P(`#/s/${SAMPLE}/all/genes?gene=SSB000683.1_g00350`), parsed(SAMPLE, null, 'genes', { gene: 'SSB000683.1_g00350' }));
  check('a cluster view with a sub-view', mod.clusterRoute(SAMPLE, CLUSTER, 'chemical-structure', { show: 'curated' }), `#/s/${SAMPLE}/${CLUSTER}/chemical-structure?show=curated`);
  check('two pairs keep their order', mod.wholeSampleRoute(SAMPLE, 'clusters', { columns: 'annotation', page: '2' }), `#/s/${SAMPLE}/all/clusters?columns=annotation&page=2`);
  check('a value that is undefined or null is left out', mod.wholeSampleRoute(SAMPLE, 'clusters', { columns: undefined, page: null, tier: 'multi_evidence' }), `#/s/${SAMPLE}/all/clusters?tier=multi_evidence`);
  check('a query of nothing has no question mark', mod.wholeSampleRoute(SAMPLE, 'clusters', {}), `#/s/${SAMPLE}/all/clusters`);
  check('an empty value is kept', mod.wholeSampleRoute(SAMPLE, 'clusters', { search: '' }), `#/s/${SAMPLE}/all/clusters?search=`);
  check('a key twice: the last value wins', P(`#/s/${SAMPLE}/all/clusters?columns=annotation&columns=chemistry`).query, { columns: 'chemistry' });
  check('a key with no value', P(`#/s/${SAMPLE}/all/clusters?flag`).query, { flag: '' });
  check('an empty pair is nothing', P(`#/s/${SAMPLE}/all/clusters?&columns=annotation&&`).query, { columns: 'annotation' });
  check('an empty key is nothing', P(`#/s/${SAMPLE}/all/clusters?=x&columns=annotation`).query, { columns: 'annotation' });
  check('a plus is a plus, not a space (the module writes %20)', P(`#/s/${SAMPLE}/all/clusters?search=a+b`).query, { search: 'a+b' });

  // 2. the encoding rule: the names the proposal lists, a space, ?, #, %, & and /
  for (const name of ['SSB 1.1', 'a?b', 'a#b', '100%', 'a&b', 'a/b', 'a b?c#d%e&f/g', 'é ü', "it's", 'a=b', 'a+b']) {
    const built = mod.buildViewRoute({ sample: name, cluster: name, view: 'bgc-mining', query: { gene: name, columns: name } });
    check(`${JSON.stringify(name)}: the written address has no raw separator in a name`, built.replace(/^#\/s\//, '').split('?')[0].split('/').length, 3);
    check(`${JSON.stringify(name)}: read back`, P(built), parsed(name, name, 'bgc-mining', { gene: name, columns: name }));
    check(`${JSON.stringify(name)}: the address survives what the browser does to a fragment`, built, built.replace(/[ "<>`]/g, (c) => encodeURIComponent(c)));
  }
  check('a key of the query with a separator in it is encoded too', P(mod.wholeSampleRoute(SAMPLE, 'clusters', { 'a b&c=d': 'v' })).query, { 'a b&c=d': 'v' });
  check('a name is encoded once, not twice', mod.wholeSampleRoute('a b', 'dashboard'), '#/s/a%20b/all/dashboard');
  check('a % in a name is %25', mod.wholeSampleRoute('100%', 'dashboard'), '#/s/100%25/all/dashboard');
  check('decoded once: %2520 is %20, not a space', P('#/s/a%2520b/all/dashboard').sample, 'a%20b');
  check('the split is before the decoding: %2F is not a separator', P('#/s/a%2Fb/all/dashboard'), parsed('a/b', null, 'dashboard'));
  check('the split is before the decoding: %3F is not the query', P('#/s/a%3Fb/all/dashboard'), parsed('a?b', null, 'dashboard'));
  check('a malformed percent-encoding is kept as it is', P('#/s/100%/all/dashboard').sample, '100%');
  check('a malformed percent-encoding in the query is kept as it is', P(`#/s/${SAMPLE}/all/clusters?search=%zz`).query, { search: '%zz' });
  check('a raw space (an address typed by hand)', P('#/s/a b/all/dashboard').sample, 'a b');

  // 3. what is not an address of a place, and what is incomplete
  for (const other of ['#/', '', '#/bgcs/x', '#/dashboard', '#/progress', '#/rules', '#/s', '#s/x', '#/S/x', 'x#/s/x', '#/sample/x/all/dashboard']) {
    check(`${JSON.stringify(other)} is no address of a place`, P(other), null);
  }
  check('a sample alone', P(`#/s/${SAMPLE}`), parsed(SAMPLE, null, null));
  check('a sample and the whole sample', P(`#/s/${SAMPLE}/all`), parsed(SAMPLE, null, null));
  check('a sample and a cluster', P(`#/s/${SAMPLE}/${CLUSTER}`), parsed(SAMPLE, CLUSTER, null));
  check('a sample and a closing slash', P(`#/s/${SAMPLE}/`), parsed(SAMPLE, null, null));
  check('no sample at all', P('#/s/'), parsed('', null, null));
  check('no sample, a place', P('#/s//all/dashboard'), parsed('', null, 'dashboard'));
  check('an empty cluster segment is the whole sample', P(`#/s/${SAMPLE}//dashboard`), parsed(SAMPLE, null, 'dashboard'));
  check('a closing slash after the view', P(`#/s/${SAMPLE}/all/dashboard/`), parsed(SAMPLE, null, 'dashboard'));
  check('a view the app does not have is read as written', P(`#/s/${SAMPLE}/all/nonsense`), parsed(SAMPLE, null, 'nonsense'));
  check('a segment too many is not dropped', P(`#/s/${SAMPLE}/all/dashboard/extra/more`), parsed(SAMPLE, null, 'dashboard', {}, ['extra', 'more']));
  check('the word all is the whole sample, in any case it is written', [P(`#/s/${SAMPLE}/all/dashboard`).cluster, P(`#/s/${SAMPLE}/All/dashboard`).cluster], [null, 'All']);
  check('the query alone after a sample', P(`#/s/${SAMPLE}?columns=x`), parsed(SAMPLE, null, null, { columns: 'x' }));
  return found;
}

describe('The address of a place: #/s/<sample>/<cluster or all>/<view>?<query> (T795)', () => {
  it('holds every name of the design, the encoding rule and the routes that are no place', () => {
    assert.deepStrictEqual(findings(route), []);
  });

  it('is the only file that spells the address: no other source writes a string that begins #/s/', () => {
    const offenders = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.(ts|tsx)$/.test(entry.name) && !full.endsWith(path.join('utils', 'viewRoute.ts'))) {
          const code = fs.readFileSync(full, 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
          if (/['"`]#\/s\//.test(code)) offenders.push(path.relative(src, full));
        }
      }
    };
    walk(src);
    assert.deepStrictEqual(offenders, [], 'only utils/viewRoute.ts spells the address; the rest build it with buildViewRoute / wholeSampleRoute / clusterRoute');
  });

  it('keeps the views of a cluster in the order the view menu lists them (T797)', async () => {
    const { viewMenuItems } = await import('../utils/viewMenu.ts');
    const genome = { kind: 'genome', clusterIds: ['BGC_001_x'], wholeSequenceIds: [], hasCompounds: false, hasGcfNetwork: false, hasGenePrediction: false };
    assert.deepStrictEqual(viewMenuItems('BGC_001_x', genome).map((item) => item.view), [...route.CLUSTER_VIEWS]);
    assert.deepStrictEqual(viewMenuItems('BGC_001_x', genome).map((item) => route.TAB_OF_CLUSTER_VIEW[item.view]), [...BGC_TAB_IDS]);
  });
});

describe('The battery can fail: mutated copies of utils/viewRoute.ts disagree with it (T795)', () => {
  const source = read('utils', 'viewRoute.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-viewroute-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const name of ['bgcRoute.ts']) fs.copyFileSync(path.join(src, 'utils', name), path.join(dir, name));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/viewRoute.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the prefix is another', "export const SAMPLE_ROUTE_PREFIX = '#/s/';", "export const SAMPLE_ROUTE_PREFIX = '#/sample/';"],
    ['the whole sample is another word', "export const ALL_CLUSTERS = 'all';", "export const ALL_CLUSTERS = 'whole';"],
    ['a view of the whole sample is missing', "'gcf-network', 'gene-prediction'] as const;", "'gcf-network'] as const;"],
    ['a retired step view is missing', "'chemical-classification', 'bioactivity-properties'] as const;", "'chemical-classification'] as const;"],
    ['a retired step view is a whole-sample view', "typeof value === 'string' && (WHOLE_SAMPLE_VIEWS as readonly string[]).includes(value);", "typeof value === 'string' && ((WHOLE_SAMPLE_VIEWS as readonly string[]).includes(value) || (RETIRED_STEP_VIEWS as readonly string[]).includes(value));"],
    ['a view of a cluster is missing', "  'synteny',\n] as const;", "] as const;"],
    ['two tabs trade their views', "consensus: 'bgc-mining',\n  annotate: 'bgc-annotate',", "consensus: 'bgc-annotate',\n  annotate: 'bgc-mining',"],
    ['the sample is not encoded', '[parts.sample, parts.cluster ?? ALL_CLUSTERS, parts.view].map(encodeURIComponent)', '[parts.sample, parts.cluster ?? ALL_CLUSTERS, parts.view].map(encodeURIComponent).map((part, i) => (i === 0 ? parts.sample : part))'],
    ['the cluster is not encoded', '[parts.sample, parts.cluster ?? ALL_CLUSTERS, parts.view].map(encodeURIComponent)', '[parts.sample, parts.cluster ?? ALL_CLUSTERS, parts.view].map(encodeURIComponent).map((part, i) => (i === 1 ? (parts.cluster ?? ALL_CLUSTERS) : part))'],
    ['the whole sample has no word', "parts.cluster ?? ALL_CLUSTERS", "parts.cluster ?? ''"],
    ['a query value is not encoded', '`${encodeURIComponent(key)}=${encodeURIComponent(value)}`', '`${encodeURIComponent(key)}=${value}`'],
    ['a query key is not encoded', '`${encodeURIComponent(key)}=${encodeURIComponent(value)}`', '`${key}=${encodeURIComponent(value)}`'],
    ['an undefined value is written', "entry[1] !== undefined && entry[1] !== null", 'true'],
    ['a null value is written', "entry[1] !== undefined && entry[1] !== null", 'entry[1] !== undefined'],
    ['the query is written with a & in front', "pairs.length > 0 ? `?${pairs.join('&')}` : ''", "pairs.length > 0 ? `?${pairs.join(';')}` : ''"],
    ['an empty query still has its question mark', "pairs.length > 0 ? `?${pairs.join('&')}` : ''", "`?${pairs.join('&')}`"],
    ['the route is decoded before it is split', "const queryAt = rest.indexOf('?');", "const queryAt = decodeURIComponent(rest).indexOf('?');"],
    ['the path is split on the decoded text', "const segments = path.split('/');", "const segments = decodeRoutePart(path).split('/');"],
    ['a segment is decoded twice', "const decoded = segments.map(decodeRoutePart);", "const decoded = segments.map((part) => decodeRoutePart(decodeRoutePart(part)));"],
    ['a malformed encoding is an error', "  } catch {\n    return part;\n  }", "  } catch {\n    throw new Error('malformed');\n  }"],
    ['a closing slash is a segment', "if (segments.length > 1 && segments[segments.length - 1] === '') segments.pop();", ''],
    ['the whole sample is read as a cluster named all', "cluster: cluster === '' || cluster === ALL_CLUSTERS ? null : cluster,", "cluster: cluster === '' ? null : cluster,"],
    ['a missing view is an empty name', "view: view === '' ? null : view,", 'view,'],
    ['a segment too many is dropped', '    query,\n    extra,\n  };', '    query,\n    extra: [],\n  };'],
    ['a query key may be empty', "if (key === '') continue;", ''],
    ['a query key with no value is dropped', "query[key] = equals < 0 ? '' : decodeRoutePart(pair.slice(equals + 1));", "if (equals >= 0) query[key] = decodeRoutePart(pair.slice(equals + 1));"],
    ['a plus is a space', "query[key] = equals < 0 ? '' : decodeRoutePart(pair.slice(equals + 1));", "query[key] = equals < 0 ? '' : decodeRoutePart(pair.slice(equals + 1)).replace(/\\+/g, ' ');"],
    ['an address that is no place is a place', "if (!route.startsWith(SAMPLE_ROUTE_PREFIX)) return null;", ''],
    ['the first value wins in a repeated key', "query[key] = equals < 0 ? '' : decodeRoutePart(pair.slice(equals + 1));", "if (!(key in query)) query[key] = equals < 0 ? '' : decodeRoutePart(pair.slice(equals + 1));"],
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
