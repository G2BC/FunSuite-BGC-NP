import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as place from '../utils/lastPlace.ts';
import { clusterRoute, wholeSampleRoute } from '../utils/viewRoute.ts';

// T795: `utils/lastPlace.ts` keeps the address of the last place of the results this browser tab showed, in the tab's session storage, for the Home page's way back and for the old
// addresses (which name no sample). The storage is passed in, so nothing here needs a browser. Checked by hand-written cases and by mutants of a copy of the module.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

const memory = () => {
  const store = new Map();
  return { store, getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => void store.set(k, String(v)), removeItem: (k) => void store.delete(k) };
};
const refusing = () => ({
  getItem: () => { throw new Error('denied'); },
  setItem: () => { throw new Error('denied'); },
  removeItem: () => { throw new Error('denied'); },
});

function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  check('the key', mod.LAST_PLACE_KEY, 'funsuite_last_results_route');
  const KEY = 'ab5f1d891200/SSB002279.1';
  const cluster = clusterRoute(KEY, 'BGC_001_SSB002279.1', 'synteny');
  {
    const storage = memory();
    check('nothing remembered', mod.recallPlace(storage), null);
    mod.rememberPlace(storage, cluster);
    check('a cluster\'s place is kept as written', storage.store.get('funsuite_last_results_route'), cluster);
    check('and recalled by what it names', mod.recallPlace(storage), { sample: KEY, cluster: 'BGC_001_SSB002279.1', view: 'synteny', query: {}, extra: [] });
    mod.rememberPlace(storage, wholeSampleRoute('GCF_000002655.1', 'clusters', { columns: 'annotation' }));
    check('the last one wins', mod.recallPlace(storage), { sample: 'GCF_000002655.1', cluster: null, view: 'clusters', query: { columns: 'annotation' }, extra: [] });
    for (const other of ['#/', '#/progress', '#/bgcs/BGC_001', '', '#/rules?rule=BA-1']) mod.rememberPlace(storage, other);
    check('an address that is no place of the results leaves what was kept', mod.recallPlace(storage)?.sample, 'GCF_000002655.1');
    mod.forgetPlace(storage);
    check('forgotten', mod.recallPlace(storage), null);
  }
  {
    const storage = memory();
    storage.store.set('funsuite_last_results_route', '#/s/');
    check('a kept address that names no sample is no place', mod.recallPlace(storage), null);
    storage.store.set('funsuite_last_results_route', '#/dashboard');
    check('a kept address of the old shape is no place', mod.recallPlace(storage), null);
  }
  {
    const storage = refusing();
    let threw = false;
    try {
      mod.rememberPlace(storage, cluster);
      check('a storage that refuses is no place', mod.recallPlace(storage), null);
      mod.forgetPlace(storage);
    } catch {
      threw = true;
    }
    check('a storage that refuses (a private window, a full quota) is never an error', threw, false);
  }
  return found;
}

describe('The last place of the results this tab showed is remembered, never inferred (T795)', () => {
  it('holds on the real module', () => {
    assert.deepStrictEqual(findings(place), []);
  });

  it('is written by the hook that shows a place, and read by it for an old address and by the sample the address names', () => {
    const hook = read('utils', 'useResultsPlace.ts');
    assert.match(hook, /const recalled = legacy !== null \? recallPlace\(sessionStorage\) : null;/);
    assert.match(hook, /useEffect\(\(\) => \{\s*if \(shown\) rememberPlace\(sessionStorage, route\);\s*\}, \[shown, route\]\);/);
    // an address of a place that names its own sample is not given the remembered one: the provider does not restore it either
    assert.match(read('context', 'BgcDataContext.tsx'), /if \(savedSample && !window\.location\.hash\.startsWith\(SAMPLE_ROUTE_PREFIX\)\) \{/);
  });
});

describe('The battery can fail: mutated copies of utils/lastPlace.ts disagree with it (T795)', () => {
  const source = read('utils', 'lastPlace.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-lastplace-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const name of ['viewRoute.ts', 'bgcRoute.ts', 'steps.ts']) fs.copyFileSync(path.join(src, 'utils', name), path.join(dir, name));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/lastPlace.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the key changes', "export const LAST_PLACE_KEY = 'funsuite_last_results_route';", "export const LAST_PLACE_KEY = 'funsuite_active_sample';"],
    ['an address that is no place is kept', "if (!address.startsWith(SAMPLE_ROUTE_PREFIX)) return;", ''],
    ['a place is kept under another value', 'storage.setItem(LAST_PLACE_KEY, address);', "storage.setItem(LAST_PLACE_KEY, address.toLowerCase());"],
    ['a refusing storage is an error on write', "  } catch {\n    // nothing is remembered: the next page has no \"last place\"\n  }", "  } catch (error) {\n    throw error;\n  }"],
    ['a refusing storage is an error on read', "  } catch {\n    return null;\n  }", "  } catch (error) {\n    throw error;\n  }"],
    ['a kept address that names no sample is a place', "return route !== null && route.sample !== '' ? route : null;", 'return route;'],
    ['nothing kept is a place', 'if (kept === null) return null;', ''],
    ['forgetting forgets nothing', 'storage.removeItem(LAST_PLACE_KEY);', ''],
    ['a refusing storage is an error on forget', "  } catch {\n    // nothing to forget\n  }", "  } catch (error) {\n    throw error;\n  }"],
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
