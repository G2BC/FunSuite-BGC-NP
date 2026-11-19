import { describe, it, after, beforeEach } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as hashRoute from '../utils/hashRoute.ts';

// T799: `utils/hashRoute.ts` makes the address an external store and replaces it without a history entry. The browser is a stand-in with the three things the module touches: the
// `location.hash`, `history.replaceState` (which, like the real one, changes the address and fires no `hashchange`) and the events. Four ways: the store, the replace, the
// server render (no window), and mutants of the module.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

class HashChangeEventStandIn extends Event {
  constructor(type, init = {}) {
    super(type);
    this.oldURL = init.oldURL;
    this.newURL = init.newURL;
  }
}

/** A window that holds an address, a count of history entries and the listeners. */
function installWindow(hash) {
  const target = new EventTarget();
  const base = 'http://127.0.0.1:8799/';
  const state = { hash, entries: 1, replaced: 0, pushed: 0 };
  const win = {
    addEventListener: (type, listener) => target.addEventListener(type, listener),
    removeEventListener: (type, listener) => target.removeEventListener(type, listener),
    dispatchEvent: (event) => target.dispatchEvent(event),
    location: {
      get hash() {
        return state.hash;
      },
      set hash(value) {
        state.hash = value;
        state.entries += 1;
      },
      get href() {
        return `${base}${state.hash}`;
      },
    },
    history: {
      state: null,
      replaceState: (_state, _title, url) => {
        state.hash = String(url);
        state.replaced += 1;
      },
      pushState: (_state, _title, url) => {
        state.hash = String(url);
        state.pushed += 1;
        state.entries += 1;
      },
    },
  };
  globalThis.window = win;
  globalThis.HashChangeEvent = HashChangeEventStandIn;
  return state;
}

const uninstall = () => {
  delete globalThis.window;
  delete globalThis.HashChangeEvent;
};

/** What is wrong with a copy of the module (the real one, or a mutant). */
async function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  // no window: the server render of the tests sees the route it was given, Home first
  uninstall();
  check('no window: Home', mod.currentHash(), '#/');
  mod.setRenderedRoute('#/s/x/all/clusters?page=2');
  check('no window: the route given', mod.currentHash(), '#/s/x/all/clusters?page=2');
  check('no window: subscribing is harmless', typeof mod.subscribeToHash(() => undefined), 'function');
  mod.replaceHash('#/s/x/all/dashboard');
  check('no window: replacing changes nothing', mod.currentHash(), '#/s/x/all/clusters?page=2');
  mod.setRenderedRoute('#/');

  // a window
  const state = installWindow('#/s/x/all/clusters');
  check('the address is the browser\'s hash', mod.currentHash(), '#/s/x/all/clusters');
  state.hash = '';
  check('an empty hash is Home', mod.currentHash(), '#/');
  state.hash = '#/s/x/all/clusters';

  let heard = 0;
  const stop = mod.subscribeToHash(() => {
    heard += 1;
  });
  mod.replaceHash('#/s/x/all/clusters?class=PKS');
  check('replace: the address is the new one', state.hash, '#/s/x/all/clusters?class=PKS');
  check('replace: no entry in the history', [state.entries, state.replaced, state.pushed], [1, 1, 0]);
  check('replace: a listener hears it (replaceState fires no hashchange of its own)', heard, 1);
  mod.replaceHash('#/s/x/all/clusters?class=PKS');
  check('replace with the address already shown: nothing is done and nothing is heard', [state.replaced, heard], [1, 1]);
  let event = null;
  const catcher = (e) => {
    event = e;
  };
  window.addEventListener('hashchange', catcher);
  mod.replaceHash('#/s/x/all/clusters?class=NRPS');
  check('the event is a hashchange with both addresses', [event?.type, event?.oldURL, event?.newURL], ['hashchange', 'http://127.0.0.1:8799/#/s/x/all/clusters?class=PKS', 'http://127.0.0.1:8799/#/s/x/all/clusters?class=NRPS']);
  window.removeEventListener('hashchange', catcher);
  stop();
  mod.replaceHash('#/s/x/all/clusters?class=RiPP');
  check('a listener that stopped hears nothing', heard, 2);
  // the real events of the browser (a link, Back, Forward) reach a subscriber
  let linked = 0;
  const unsubscribe = mod.subscribeToHash(() => {
    linked += 1;
  });
  window.dispatchEvent(new HashChangeEventStandIn('hashchange'));
  check('a hashchange of the browser is heard', linked, 1);
  unsubscribe();
  uninstall();
  return found;
}

describe('The address is an external store and a replace adds no history entry (T799)', () => {
  beforeEach(uninstall);
  after(uninstall);

  it('reads the hash, replaces it without an entry, tells the listeners, and reads the route it was given when there is no window', async () => {
    assert.deepStrictEqual(await findings(hashRoute), []);
  });

  it('is the only file that changes the browser\'s history (T795 kept `App.tsx` as the replacer; the replace is this module\'s now)', () => {
    const offenders = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.(ts|tsx)$/.test(entry.name)) {
          const code = fs.readFileSync(full, 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
          if (/history\.(?:replaceState|pushState)/.test(code) && !full.endsWith(path.join('utils', 'hashRoute.ts'))) offenders.push(path.relative(src, full));
        }
      }
    };
    walk(src);
    assert.deepStrictEqual(offenders, []);
  });
});

describe('The battery can fail: mutated copies of utils/hashRoute.ts disagree with it (T799)', () => {
  const source = read('utils', 'hashRoute.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-hashroute-'));
  after(() => {
    uninstall();
    fs.rmSync(dir, { recursive: true, force: true });
  });
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/hashRoute.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['an empty hash is not Home', "window.location.hash || '#/'", 'window.location.hash'],
    ['the render with no window sees the browser', "typeof window === 'undefined' ? renderedRoute :", "typeof window === 'undefined' ? '#/' :"],
    ['the render route is never set', 'renderedRoute = route;', ''],
    ['a replace is a push', 'window.history.replaceState(window.history.state, \'\', route);', 'window.history.pushState(window.history.state, \'\', route);'],
    ['a replace does not tell the listeners', 'window.dispatchEvent(new HashChangeEvent(\'hashchange\', { oldURL, newURL: window.location.href }));', ''],
    ['a replace with no change still happens', "if (typeof window === 'undefined' || window.location.hash === route) return;", "if (typeof window === 'undefined') return;"],
    ['a replace with no window is an error', "if (typeof window === 'undefined' || window.location.hash === route) return;", 'if (window.location.hash === route) return;'],
    ['the event is another one', "new HashChangeEvent('hashchange'", "new HashChangeEvent('popstate'"],
    ['the old address is lost', 'const oldURL = window.location.href;', "const oldURL = '';"],
    ['a subscriber is never removed', "return () => window.removeEventListener('hashchange', listener);", 'return () => undefined;'],
    ['a subscriber listens to the wrong event', "window.addEventListener('hashchange', listener);", "window.addEventListener('popstate', listener);"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = await findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
