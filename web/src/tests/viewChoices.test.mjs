import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as route from '../utils/viewRoute.ts';
import { BGC_TAB_IDS } from '../utils/bgcRoute.ts';
import { COLOUR_MODE_WORDS } from '../utils/geneColour.ts';

// T799: what a person chooses INSIDE a view is part of the address (`docs/redesign/proposal.md` §6.2 and §6.6), written and read by `utils/viewRoute.ts` alone. This file runs the
// choices of that module four ways:
//   1. every name: its values, its default (left out of the address), the value a name does not allow, the numbers;
//   2. `patchQuery` and `routeWithQuery`: what a link with a choice is built from (the other names kept, the default removed, the order fixed, an unknown name kept);
//   3. `carriedQuery`: what a link to another cluster or another view of the cluster keeps (the full track and the colour, nothing else);
//   4. mutants: every rule of a copy of the module is changed and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

const SAMPLE = 'GCA_012959155.1';
const CLUSTER = 'BGC_030b_JABCRA010000002.1';
const place = (query = '') => `#/s/${SAMPLE}/${CLUSTER}/synteny${query}`;

/** What is wrong with a copy of the module (the real one, or a mutant): a list of sentences, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };

  // 1. the names, in the order an address writes them, with their words and their defaults
  check('the names, in the order the address writes them', [...mod.CHOICE_NAMES], ['columns', 'show', 'ref', 'entry', 'genes', 'gene', 'track', 'colour', 'layout', 'q', 'scaffold', 'class', 'tier', 'label', 'source', 'basis', 'route', 'score', 'page']);
  check('the sets of columns', [...mod.COLUMN_SETS], ['overview', 'annotation', 'chemistry']);
  check('the panes of the chemistry', [...mod.SHOW_MODES], ['curated', 'predicted']);
  check('the references of the synteny figure', [...mod.REFERENCE_SOURCES], ['mibig', 'mibig_entry', 'funbgcs']);
  check('the tables of genes', [...mod.GENE_TABLES], ['all', 'outside']);
  check('the tracks', [...mod.TRACK_MODES], ['strip', 'full']);
  check('the colours', [...mod.COLOUR_MODES], ['role', 'mining']);
  check('the layouts of the network', [...mod.NETWORK_LAYOUTS], ['orbits', 'grid']);
  const defaults = Object.fromEntries(mod.CHOICE_NAMES.map((name) => [name, mod.choiceOf({}, name)]));
  check('the default of each name', defaults, {
    columns: 'overview', show: 'curated', ref: '', entry: '', genes: 'all', gene: '', track: 'strip', colour: 'role', layout: 'orbits', q: '', scaffold: '', class: '', tier: '', label: '', source: '', basis: '', route: '', score: '0', page: '1',
  });
  check('a name is known', [mod.isChoiceName('show'), mod.isChoiceName('page'), mod.isChoiceName('toString'), mod.isChoiceName('constructor'), mod.isChoiceName('sample')], [true, true, false, false, false]);

  // a value an enumeration allows is read; any other is the default, never an error
  check('a pane the name allows', mod.choiceOf({ show: 'predicted' }, 'show'), 'predicted');
  check('a pane the name does not allow is the default', mod.choiceOf({ show: 'both' }, 'show'), 'curated');
  check('a pane in the wrong case is the default (an address is exact)', mod.choiceOf({ show: 'Predicted' }, 'show'), 'curated');
  check('a prototype key is no value', mod.choiceOf(Object.create({ show: 'predicted' }), 'show'), 'curated');
  check('the full track', mod.choiceOf({ track: 'full' }, 'track'), 'full');
  check('a track that is not one', mod.choiceOf({ track: 'wide' }, 'track'), 'strip');
  check('a colour', mod.choiceOf({ colour: 'mining' }, 'colour'), 'mining');
  check('a reference', ['mibig', 'mibig_entry', 'funbgcs', 'other'].map((value) => mod.choiceOf({ ref: value }, 'ref')), ['mibig', 'mibig_entry', 'funbgcs', '']);
  check('the genes outside', mod.choiceOf({ genes: 'outside' }, 'genes'), 'outside');
  check('the grid layout', mod.choiceOf({ layout: 'grid' }, 'layout'), 'grid');
  check('a set of columns', ['annotation', 'chemistry', 'overview', 'x'].map((value) => mod.choiceOf({ columns: value }, 'columns')), ['annotation', 'chemistry', 'overview', 'overview']);
  // free text is read as written; an empty one is none
  check('words searched', mod.choiceOf({ q: 'terpene synthase' }, 'q'), 'terpene synthase');
  check('an empty word is none', mod.choiceOf({ q: '' }, 'q'), '');
  check('a structure route is a word of the dataset, kept as written (T807: the Compounds view filters by it; T812: so does the cluster table)', mod.choiceOf({ route: 'B_CLASS' }, 'route'), 'B_CLASS');
  check('the route of the cluster table is the address\'s, in the place the table is', mod.routeWithQuery(`#/s/${SAMPLE}/all/clusters?columns=chemistry&page=2`, { route: 'A_ASSEMBLE', page: null }), `#/s/${SAMPLE}/all/clusters?columns=chemistry&route=A_ASSEMBLE`);
  check('the route is read back from that address', mod.parseViewRoute(`#/s/${SAMPLE}/all/clusters?columns=chemistry&route=A_ASSEMBLE`).query, { columns: 'chemistry', route: 'A_ASSEMBLE' });
  check('no route is no pair in the address', mod.routeWithQuery(`#/s/${SAMPLE}/all/clusters?route=A_ASSEMBLE`, { route: null }), `#/s/${SAMPLE}/all/clusters`);
  check('an empty route is none', mod.choiceOf({ route: '' }, 'route'), '');
  check('the route is written after the basis and before the score', Object.keys(mod.patchQuery({ score: 5, route: 'REVIEW', basis: 'predicted' }, {})), ['basis', 'route', 'score']);
  check('a locus tag', mod.choiceOf({ gene: 'HG530_001313' }, 'gene'), 'HG530_001313');
  check('a facet value is read as written, the dataset decides whether it exists', mod.choiceOf({ class: 'Nonsense' }, 'class'), 'Nonsense');
  // numbers: whole, in their range
  check('a page', [1, 2, 37].map((n) => mod.choiceNumber({ page: String(n) }, 'page')), [1, 2, 37]);
  check('a page that is not a whole number is the first', ['abc', '2.5', '-4', '0', '', ' 3', '1e3'].map((value) => mod.choiceNumber({ page: value }, 'page')), [1, 1, 1, 1, 1, 1, 1]);
  check('a page past the range is the first', mod.choiceNumber({ page: '1000001' }, 'page'), 1);
  check('a score', [0, 5, 100].map((n) => mod.choiceNumber({ score: String(n) }, 'score')), [0, 5, 100]);
  check('a score out of 0 to 100 is none', [101, 1000].map((n) => mod.choiceNumber({ score: String(n) }, 'score')), [0, 0]);
  check('a score that is not a number is none', ['abc', '-5', '12.5'].map((value) => mod.choiceNumber({ score: value }, 'score')), [0, 0, 0]);

  // 2. patchQuery: the names kept, the default removed, the order fixed, an unknown name kept
  check('a patch adds a name', mod.patchQuery({}, { show: 'predicted' }), { show: 'predicted' });
  check('a patch of the default removes the name', mod.patchQuery({ show: 'predicted' }, { show: 'curated' }), {});
  check('a patch of null removes the name', mod.patchQuery({ show: 'predicted', gene: 'x' }, { show: null }), { gene: 'x' });
  check('a patch of undefined removes the name', mod.patchQuery({ show: 'predicted' }, { show: undefined }), {});
  check('a name the patch does not name is kept', mod.patchQuery({ show: 'predicted', gene: 'x' }, { gene: null }), { show: 'predicted' });
  check('a value the name does not allow is not written', mod.patchQuery({}, { show: 'nonsense' }), {});
  check('a number is written as a number', mod.patchQuery({}, { page: 3, score: 40 }), { score: '40', page: '3' });
  check('page 1 and score 0 are the defaults', mod.patchQuery({ page: '4', score: '40' }, { page: 1, score: 0 }), {});
  check('an empty word removes the name', mod.patchQuery({ q: 'abc' }, { q: '' }), {});
  check('a bad number is not written', mod.patchQuery({}, { page: -1, score: 120 }), {});
  check('the names are written in the order of the module', Object.keys(mod.patchQuery({ page: '2', class: 'PKS', show: 'predicted', q: 'a' }, { gene: 'g', track: 'full' })), ['show', 'gene', 'track', 'q', 'class', 'page']);
  check('a name this module does not know is kept, after the others', Object.keys(mod.patchQuery({ later: '1', show: 'predicted' }, { gene: 'g' })), ['show', 'gene', 'later']);
  check('an invalid value of a known name already in the query is dropped', mod.patchQuery({ show: 'zzz', track: 'full' }, { gene: 'g' }), { gene: 'g', track: 'full' });
  check('the prototype is not read as a name', mod.patchQuery({}, Object.create({ show: 'predicted' })), {});

  // routeWithQuery: a route in, a route out
  check('a choice is added to the address of a place', mod.routeWithQuery(place(), { show: 'predicted' }), place('?show=predicted'));
  check('the default is left out: no question mark', mod.routeWithQuery(place('?show=predicted'), { show: 'curated' }), place());
  check('the other names stay', mod.routeWithQuery(place('?track=full&gene=g1'), { show: 'predicted' }), place('?show=predicted&gene=g1&track=full'));
  check('a name goes with a null', mod.routeWithQuery(place('?track=full&gene=g1'), { gene: null }), place('?track=full'));
  check('a value is encoded once', mod.routeWithQuery(place(), { gene: 'a b&c/d?e#f' }), place('?gene=a%20b%26c%2Fd%3Fe%23f'));
  check('and read back', mod.parseViewRoute(mod.routeWithQuery(place(), { gene: 'a b&c/d?e#f' })).query, { gene: 'a b&c/d?e#f' });
  check('the sample and the cluster keep their encoding', mod.routeWithQuery('#/s/ab5f1d891200%2FSSB002279.1/all/genes', { genes: 'outside' }), '#/s/ab5f1d891200%2FSSB002279.1/all/genes?genes=outside');
  check('a sample with a space', mod.routeWithQuery('#/s/a%20b/all/clusters', { page: 2 }), '#/s/a%20b/all/clusters?page=2');
  check('a route that is no place is returned as it is', ['#/', '#/progress', '#/rules?rule=BA-1', '#/bgcs/x?tab=synteny', ''].map((r) => mod.routeWithQuery(r, { show: 'predicted' })), ['#/', '#/progress', '#/rules?rule=BA-1', '#/bgcs/x?tab=synteny', '']);
  check('a place that names no view is returned as it is', mod.routeWithQuery(`#/s/${SAMPLE}`, { show: 'predicted' }), `#/s/${SAMPLE}`);
  check('the same patch twice is the same address', mod.routeWithQuery(mod.routeWithQuery(place(), { show: 'predicted' }), { show: 'predicted' }), place('?show=predicted'));

  // 3. what a link to another cluster or view keeps
  check('the carried names', [...mod.CARRIED_CHOICES], ['track', 'colour']);
  check('the full track and the colour are carried', mod.carriedQuery({ track: 'full', colour: 'mining', gene: 'g', show: 'predicted', ref: 'funbgcs', entry: 'FBGC1', genes: 'outside', q: 'x', page: '3', class: 'PKS' }), { track: 'full', colour: 'mining' });
  check('a default is not carried', mod.carriedQuery({ track: 'strip', colour: 'role' }), {});
  check('a value the name does not allow is not carried', mod.carriedQuery({ track: 'wide' }), {});
  check('nothing to carry', mod.carriedQuery({}), {});
  check('a carried query makes a plain address', mod.clusterRoute(SAMPLE, CLUSTER, 'synteny', mod.carriedQuery({ track: 'full', gene: 'g' })), place('?track=full'));

  // the names the two tables of the app share are the ones this module has
  check('the tab ids of the cluster page are still the views in order', BGC_TAB_IDS.map((tab) => mod.CLUSTER_VIEW_OF_TAB[tab]), [...mod.CLUSTER_VIEWS]);
  return found;
}

describe('The choices inside a view are part of the address: names, defaults, values, the carried ones (T799)', () => {
  it('holds every name, its default and its values, the patches and the carried choices', () => {
    assert.deepStrictEqual(findings(route), []);
  });

  it('keeps the colour modes of the gene colouring and the address equal', () => {
    assert.deepStrictEqual([...route.COLOUR_MODES], Object.keys(COLOUR_MODE_WORDS));
  });

  it('is the only file that spells a name of the query as an address: no other source writes `?show=`, `?track=` or any other `?name=` of the module in a string', () => {
    const offenders = [];
    const names = route.CHOICE_NAMES.join('|');
    const spelled = new RegExp(`[?&](?:${names})=`);
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.(ts|tsx)$/.test(entry.name) && !full.endsWith(path.join('utils', 'viewRoute.ts'))) {
          const code = fs.readFileSync(full, 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
          if (/['"`][^'"`\n]*#\/s\/[^'"`\n]*['"`]/.test(code) && spelled.test(code)) offenders.push(path.relative(src, full));
          else if (/['"`]\?(?:show|ref|entry|genes|gene|track|colour|layout|columns)=/.test(code)) offenders.push(path.relative(src, full));
        }
      }
    };
    walk(src);
    assert.deepStrictEqual(offenders, [], 'the names of the query are written by patchQuery / routeWithQuery / buildViewRoute, never typed into a string');
  });
});

describe('The battery can fail: mutated copies of the choices of utils/viewRoute.ts disagree with it (T799)', () => {
  const source = read('utils', 'viewRoute.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-viewchoices-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.copyFileSync(path.join(src, 'utils', 'bgcRoute.ts'), path.join(dir, 'bgcRoute.ts'));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/viewRoute.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the full track is another word', "export const TRACK_MODES = ['strip', 'full'] as const;", "export const TRACK_MODES = ['strip', 'wide'] as const;"],
    ['the strip is not the default track', "track: { kind: { type: 'one-of', values: TRACK_MODES }, default: 'strip' },", "track: { kind: { type: 'one-of', values: TRACK_MODES }, default: 'full' },"],
    ['the curated pane is not the default', "show: { kind: { type: 'one-of', values: SHOW_MODES }, default: 'curated' },", "show: { kind: { type: 'one-of', values: SHOW_MODES }, default: 'predicted' },"],
    ['a reference has a default', "ref: { kind: { type: 'one-of', values: REFERENCE_SOURCES }, default: '' },", "ref: { kind: { type: 'one-of', values: REFERENCE_SOURCES }, default: 'mibig' },"],
    ['the first page is page 0', "page: { kind: { type: 'integer', min: 1, max: 1_000_000 }, default: '1' },", "page: { kind: { type: 'integer', min: 0, max: 1_000_000 }, default: '1' },"],
    ['a score may pass 100', "score: { kind: { type: 'integer', min: 0, max: 100 }, default: '0' },", "score: { kind: { type: 'integer', min: 0, max: 1000 }, default: '0' },"],
    ['the names change order', "  columns: { kind: { type: 'one-of', values: COLUMN_SETS }, default: 'overview' },\n  show:", "  show: { kind: { type: 'one-of', values: SHOW_MODES }, default: 'curated' },\n  columns: { kind: { type: 'one-of', values: COLUMN_SETS }, default: 'overview' },\n  showB:"],
    ['a set of columns is missing', "export const COLUMN_SETS = ['overview', 'annotation', 'chemistry'] as const;", "export const COLUMN_SETS = ['overview', 'annotation'] as const;"],
    ['a gene table is missing', "export const GENE_TABLES = ['all', 'outside'] as const;", "export const GENE_TABLES = ['all'] as const;"],
    ['a value the name does not allow is read', "return spec.kind.values.includes(word) ? word : null;", 'return word;'],
    ['a number may have a fraction', "if (!/^[0-9]+$/.test(word)) return null;", "if (!/^[0-9.]+$/.test(word)) return null;"],
    ['a number may be outside its range', "return number >= spec.kind.min && number <= spec.kind.max ? String(number) : null;", 'return String(number);'],
    ['the default of a query is read from the prototype', "const kept = Object.prototype.hasOwnProperty.call(query, name) ? normalised(name, query[name]) : null;", 'const kept = normalised(name, query[name]);'],
    ['a patch writes the default', "if (value !== null && value !== CHOICE_SPECS[name].default) next[name] = value;", 'if (value !== null) next[name] = value;'],
    ['a patch drops the names it does not name', "normalised(name, Object.prototype.hasOwnProperty.call(query, name) ? query[name] : null);\n    if", "null;\n    if"],
    ['a patch keeps a null', "Object.prototype.hasOwnProperty.call(patch, name) ? normalised(name, patch[name])", "Object.prototype.hasOwnProperty.call(patch, name) ? (patch[name] === null ? 'x' : normalised(name, patch[name]))"],
    ['the names this module does not know are lost', "if (!isChoiceName(key)) next[key] = value;", ''],
    ['a route with no view is rebuilt', "if (parsed === null || parsed.view === null) return route;", 'if (parsed === null) return route;'],
    ['a route that is no place is rebuilt', "if (parsed === null || parsed.view === null) return route;", 'if (parsed.view === null) return route;'],
    ['the gene is carried', "export const CARRIED_CHOICES = ['track', 'colour'] as const satisfies readonly ChoiceName[];", "export const CARRIED_CHOICES = ['track', 'colour', 'gene'] as const satisfies readonly ChoiceName[];"],
    ['the colour is not carried', "export const CARRIED_CHOICES = ['track', 'colour'] as const satisfies readonly ChoiceName[];", "export const CARRIED_CHOICES = ['track'] as const satisfies readonly ChoiceName[];"],
    ['the carried query keeps the defaults', "return patchQuery({}, Object.fromEntries(CARRIED_CHOICES.map((name) => [name, Object.prototype.hasOwnProperty.call(query, name) ? query[name] : null])));", 'return query;'],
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
