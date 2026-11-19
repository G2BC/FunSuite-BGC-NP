import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as views from '../utils/sampleViews.ts';
import { BGC_TAB_IDS } from '../utils/bgcRoute.ts';
import { clusterRoute, parseViewRoute, wholeSampleRoute } from '../utils/viewRoute.ts';
import { stepLabel } from '../utils/steps.ts';
import { viewMenuItems } from '../utils/viewMenu.ts';

// T795: `utils/sampleViews.ts` decides what an address of the results means for the sample it names (which place it shows, which it sends the person to instead and in what words),
// sends every address the app had before T795 to its new place by kind of sample (the table of `docs/redesign/proposal.md` §6.6), says which of today's pages draws a place, and
// words a place's title, heading and live line. It is checked over real records, cut down:
//   - SSB000756.1, a Starship of Gene Prediction with one cluster an f-BGM call made (`sequenceGenes.records.json`, T632's tree);
//   - SSB000029.1, a Starship no detector called a cluster on: its one BGC is the whole sequence (`wholeSequence.records.json`);
//   - six clusters of Af293 and one of SSB001884.1, each with the structure the tree holds (`structureGallery.records.json`): the genome, whose clusters have compounds.
// and against mutants: every rule of a copy of the module is changed, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');
const json = (name) => JSON.parse(read('tests', name));
const clone = (value) => JSON.parse(JSON.stringify(value));

const SEQUENCE = json('sequenceGenes.records.json'); // a Starship with one detected cluster, and a Gene Prediction record
const WHOLE_BGC = json('wholeSequence.records.json').whole;
const GALLERY = json('structureGallery.records.json');
const STARSHIP_CLUSTER = SEQUENCE.bgcs[0].consolidated_id;
const WHOLE_ID = WHOLE_BGC.consolidated_id;
const GENOME_IDS = GALLERY.af293.map((b) => b.consolidated_id);
const GENOME_CLUSTER = GENOME_IDS[0];

/** The four samples the checks use: each is a dataset (`metadata`, `bgcs`) as the server serves it. */
const STARSHIP = { metadata: clone(SEQUENCE.metadata), bgcs: SEQUENCE.bgcs };
const STARSHIP_WHOLE = { metadata: { input_from_step: 'gene_prediction' }, bgcs: [WHOLE_BGC] };
const GENOME = { metadata: { tools_detected: [] }, bgcs: GALLERY.af293 };
const GENOME_NO_STRUCTURE = { metadata: {}, bgcs: GALLERY.af293.map((b) => ({ consolidated_id: b.consolidated_id, consensus_class: b.consensus_class, scaffold: b.scaffold })) };
const GENOME_WITH_FAMILIES = { metadata: {}, bgcs: GALLERY.af293.map((b, i) => ({ ...b, gcf_id: i < 2 ? 'FAM_00001' : null })) };

const FACTS = {
  starship: views.sampleFacts(STARSHIP),
  whole: views.sampleFacts(STARSHIP_WHOLE),
  genome: views.sampleFacts(GENOME),
  bare: views.sampleFacts(GENOME_NO_STRUCTURE),
  families: views.sampleFacts(GENOME_WITH_FAMILIES),
};

const S = 'GCA_012959155.1';
const R = (view, query) => wholeSampleRoute(S, view, query);
const C = (cluster, view) => clusterRoute(S, cluster, view);

/** What is wrong with a copy of the module (the real one, or a mutant): a list of sentences, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const facts = {
    starship: mod.sampleFacts(STARSHIP),
    whole: mod.sampleFacts(STARSHIP_WHOLE),
    genome: mod.sampleFacts(GENOME),
    bare: mod.sampleFacts(GENOME_NO_STRUCTURE),
    families: mod.sampleFacts(GENOME_WITH_FAMILIES),
  };

  // 1. the facts of a sample, from the records
  check('a Starship with a detected cluster', facts.starship, { kind: 'starship', clusterIds: [STARSHIP_CLUSTER], wholeSequenceIds: [], hasCompounds: false, hasGcfNetwork: false, hasGenePrediction: true });
  check('a Starship whose one BGC is the whole sequence', facts.whole, { kind: 'starship', clusterIds: [WHOLE_ID], wholeSequenceIds: [WHOLE_ID], hasCompounds: false, hasGcfNetwork: false, hasGenePrediction: false });
  check('a genome with compounds', facts.genome, { kind: 'genome', clusterIds: GENOME_IDS, wholeSequenceIds: [], hasCompounds: true, hasGcfNetwork: false, hasGenePrediction: false });
  check('a genome with no structure', facts.bare.hasCompounds, false);
  check('a genome with two clusters in a family', [facts.families.hasGcfNetwork, facts.genome.hasGcfNetwork], [true, false]);
  check('no report at all is a genome with nothing', mod.sampleFacts(null), { kind: 'genome', clusterIds: [], wholeSequenceIds: [], hasCompounds: false, hasGcfNetwork: false, hasGenePrediction: false });
  check('a report with no bgcs', mod.sampleFacts({ metadata: {} }).clusterIds, []);
  check('an empty family id is no family', mod.sampleFacts({ metadata: {}, bgcs: [{ consolidated_id: 'BGC_001_x', gcf_id: '' }, { consolidated_id: 'BGC_002_x', gcf_id: null }] }).hasGcfNetwork, false);

  // 2. an address of a place: shown, completed, or replaced by the dashboard with a line
  const decide = (sampleFacts, route) => {
    const d = mod.decideRoute(parseViewRoute(route), sampleFacts);
    return d.type === 'show' ? ['show', mod.placeRoute(S, d.place)] : ['redirect', d.to, d.notice === null ? null : d.notice.replace(/"[^"]*"/g, '"…"')];
  };
  const shown = (route) => ['show', route];
  // T797: a place is shown only when the sample offers the view (`utils/viewMenu.ts`, `proposal.md` §6.1): the menu and the address never disagree
  const WHOLE_VIEWS = ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'];
  const STEPS_AFTER_MINING = ['bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'];
  const OFFERED = {
    genome: ['dashboard', 'clusters', 'compounds', ...STEPS_AFTER_MINING],
    bare: ['dashboard', 'clusters', ...STEPS_AFTER_MINING],
    families: ['dashboard', 'clusters', 'compounds', 'gcf-network', ...STEPS_AFTER_MINING],
    starship: ['dashboard', 'genes', 'gene-prediction', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'],
    whole: ['dashboard', 'genes'],
  };
  for (const [name, offered] of Object.entries(OFFERED)) {
    for (const view of WHOLE_VIEWS) {
      const decided = decide(facts[name], R(view));
      if (offered.includes(view)) check(`${view} of ${name} is shown`, decided, shown(R(view)));
      else {
        const sentence = typeof decided[2] === 'string' && /^The address asked for the view "…", which .+\. This is the (genome|Starship)'s dashboard\.$/.test(decided[2]);
        check(`${view} of ${name} is sent to the dashboard with a line that says why`, [decided[0], decided[1], sentence], ['redirect', R('dashboard'), true]);
      }
    }
  }
  check('genes of a genome is sent to the dashboard with a line', decide(facts.genome, R('genes')), ['redirect', R('dashboard'), 'The address asked for the view "…", which only a Starship has. This is the genome\'s dashboard.']);
  check('clusters of a Starship is sent to the dashboard with a line', decide(facts.starship, R('clusters')), ['redirect', R('dashboard'), 'The address asked for the view "…", which only a genome has. This is the Starship\'s dashboard.']);
  check('compounds of a genome with none', decide(facts.bare, R('compounds')), ['redirect', R('dashboard'), 'The address asked for the view "…", which this genome has nothing to show for: no cluster holds a compound. This is the genome\'s dashboard.']);
  check('the GCF network of a genome with no family', decide(facts.genome, R('gcf-network')), ['redirect', R('dashboard'), 'The address asked for the view "…", which this genome has nothing to show for: it reports no gene cluster family. This is the genome\'s dashboard.']);
  check('Gene Prediction of a sample with no record', decide(facts.whole, R('gene-prediction')), ['redirect', R('dashboard'), 'The address asked for the view "…", which needs a Gene Prediction record, and this Starship has none. This is the Starship\'s dashboard.']);
  check('a query is kept', decide(facts.genome, R('clusters', { columns: 'annotation' })), shown(R('clusters', { columns: 'annotation' })));
  for (const view of ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'starship-machinery', 'synteny']) {
    check(`${view} of a cluster of a genome`, decide(facts.genome, C(GENOME_CLUSTER, view)), shown(C(GENOME_CLUSTER, view)));
    // a Starship's machinery is on its dashboard, not a view of its cluster (T797: the same rule as the menu's)
    check(`${view} of a cluster of a Starship`, decide(facts.starship, C(STARSHIP_CLUSTER, view)), view === 'starship-machinery'
      ? ['redirect', R('dashboard'), 'The address asked for the view "…" of a cluster, which a Starship\'s cluster does not have: the machinery belongs to the element and is on its dashboard. This is the Starship\'s dashboard.']
      : shown(C(STARSHIP_CLUSTER, view)));
  }
  check('the whole sequence of a Starship opens at its new address (its page exists until the dashboards do)', decide(facts.whole, C(WHOLE_ID, 'bgc-mining')), shown(C(WHOLE_ID, 'bgc-mining')));
  check('a sample alone opens on the dashboard, with no line', decide(facts.genome, `#/s/${S}`), ['redirect', R('dashboard'), null]);
  check('the whole sample with no view opens on the dashboard, with no line', decide(facts.starship, `#/s/${S}/all`), ['redirect', R('dashboard'), null]);
  check('a cluster with no view opens on BGC Mining, with no line', decide(facts.genome, `#/s/${S}/${GENOME_CLUSTER}`), ['redirect', C(GENOME_CLUSTER, 'bgc-mining'), null]);
  check('an unknown cluster is the dashboard with a line that names it', mod.decideRoute(parseViewRoute(C('BGC_999_x', 'bgc-mining')), facts.genome).notice, 'The address asked for the cluster "BGC_999_x", which this genome does not hold. This is its dashboard.');
  check('an unknown cluster, for a Starship', decide(facts.starship, C('BGC_999_x', 'synteny')), ['redirect', R('dashboard'), 'The address asked for the cluster "…", which this Starship does not hold. This is its dashboard.']);
  check('an unknown view of the whole sample is the dashboard with a line that names it', mod.decideRoute(parseViewRoute(R('nonsense')), facts.genome).notice, 'The address asked for the view "nonsense", which the whole genome does not have. This is its dashboard.');
  check('an unknown view of the whole Starship', decide(facts.starship, R('nonsense')), ['redirect', R('dashboard'), 'The address asked for the view "…", which the whole Starship does not have. This is its dashboard.']);
  check('a cluster view asked of the whole sample', decide(facts.genome, R('synteny')), ['redirect', R('dashboard'), 'The address asked for the view "…", which the whole genome does not have. This is its dashboard.']);
  check('a whole-sample view asked of a cluster', decide(facts.genome, C(GENOME_CLUSTER, 'dashboard')), ['redirect', R('dashboard'), 'The address asked for the view "…" of a cluster, which a cluster does not have. This is the dashboard.']);
  check('more segments than a place has', decide(facts.genome, `${R('dashboard')}/extra`), ['redirect', R('dashboard'), 'The address names more than a place of this genome has ("…" after the view). This is its dashboard.']);
  check('the redirect names the sample of the address', mod.decideRoute(parseViewRoute(`#/s/ab%2Fc/all`), facts.genome).to, wholeSampleRoute('ab/c', 'dashboard'));

  // 3. the addresses of the app before T795, by kind: the table of the proposal
  const legacy = (route) => mod.parseLegacyRoute(route);
  const L = (sampleFacts, route, last = null) => {
    const parsedLegacy = legacy(route);
    if (parsedLegacy === null) return null;
    const r = mod.legacyRedirect(parsedLegacy, S, sampleFacts, last);
    return [r.to, r.notice === null ? null : r.notice.replace(/"[^"]*"/g, '"…"')];
  };
  const NO = null;
  const TABLE = [
    // [old address, genome with compounds, genome with no structure, Starship]
    ['#/bgc-mining', [R('dashboard'), NO], [R('dashboard'), NO], [R('dashboard'), NO]],
    ['#/dashboard', [R('dashboard'), NO], [R('dashboard'), NO], [R('dashboard'), NO]],
    ['#/bgcs', [R('clusters'), NO], [R('clusters'), NO], [R('dashboard'), NO]],
    ['#/bgc-annotate', [R('clusters', { columns: 'annotation' }), NO], [R('clusters', { columns: 'annotation' }), NO], [R('genes'), NO]],
    ['#/chemical-classification', [R('clusters', { columns: 'chemistry' }), NO], [R('clusters', { columns: 'chemistry' }), NO], [R('dashboard'), NO]],
    ['#/bioactivity-properties', [R('clusters', { columns: 'chemistry' }), NO], [R('clusters', { columns: 'chemistry' }), NO], [R('dashboard'), NO]],
    ['#/chemical-structure', [R('compounds'), NO], [R('clusters', { columns: 'chemistry' }), NO], [R('dashboard'), NO]],
    ['#/discovery', [R('compounds'), NO], [R('clusters', { columns: 'chemistry' }), NO], [R('dashboard'), NO]],
    ['#/molecules', [R('compounds'), NO], [R('clusters', { columns: 'chemistry' }), NO], [R('dashboard'), NO]],
  ];
  for (const [route, withCompounds, without, starship] of TABLE) {
    check(`${route} of a genome that has compounds`, L(facts.genome, route), withCompounds);
    check(`${route} of a genome that has none`, L(facts.bare, route), without);
    check(`${route} of a Starship`, L(facts.starship, route), starship);
  }
  check('#/gene-prediction of a genome with no record of it', L(facts.genome, '#/gene-prediction'), [R('dashboard'), 'This genome has no Gene Prediction view: the step did not run. This is its dashboard.']);
  check('#/gene-prediction of a Starship', L(facts.starship, '#/gene-prediction'), [R('gene-prediction'), NO]);
  check('#/gene-prediction of a Starship with no record of it', L(facts.whole, '#/gene-prediction'), [R('dashboard'), 'This Starship has no Gene Prediction view: the step did not run. This is its dashboard.']);
  check('#/gcf-network of a genome with families', L(facts.families, '#/gcf-network'), [R('gcf-network'), NO]);
  check('#/gcf-network of a genome with none', L(facts.genome, '#/gcf-network'), [R('dashboard'), 'This genome has no gene cluster family network. This is its dashboard.']);
  const starshipWithFamilies = mod.sampleFacts({ metadata: { input_from_step: 'gene_prediction' }, bgcs: [{ consolidated_id: 'BGC_001_x', gcf_id: 'FAM_1' }] });
  check('#/gcf-network of a Starship, even one whose record holds a family', L(starshipWithFamilies, '#/gcf-network'), [R('dashboard'), 'This Starship has no gene cluster family network. This is its dashboard.']);
  check('#/gcf-network of a Starship', L(facts.starship, '#/gcf-network'), [R('dashboard'), 'This Starship has no gene cluster family network. This is its dashboard.']);
  // a cluster's page
  check('#/bgcs/<id> of a genome', L(facts.genome, `#/bgcs/${GENOME_CLUSTER}`), [C(GENOME_CLUSTER, 'bgc-mining'), NO]);
  check('#/bgcs/<id> of a genome is the cluster even if its id were a whole sequence (a genome has none)', L({ ...facts.genome, wholeSequenceIds: [GENOME_CLUSTER] }, `#/bgcs/${GENOME_CLUSTER}`), [C(GENOME_CLUSTER, 'bgc-mining'), NO]);
  check('#/bgcs/<id> of a Starship', L(facts.starship, `#/bgcs/${STARSHIP_CLUSTER}`), [C(STARSHIP_CLUSTER, 'bgc-mining'), NO]);
  check('#/bgcs/<id> of a Starship is the dashboard when the id is the whole sequence', L(facts.whole, `#/bgcs/${WHOLE_ID}`), [R('dashboard'), 'The old address named the whole sequence, which no detector called a cluster. This is the Starship\'s dashboard.']);
  check('#/bgcs/<id> of a cluster the sample does not hold', L(facts.genome, '#/bgcs/BGC_999_x'), [R('dashboard'), 'The old address named the cluster "…", which this genome does not hold. This is its dashboard.']);
  const TAB_VIEWS = { consensus: 'bgc-mining', annotate: 'bgc-annotate', genes: 'bgc-annotate', structure: 'chemical-structure', classification: 'chemical-classification', bioactivity: 'bioactivity-properties', mobilome: 'starship-machinery', synteny: 'synteny' };
  for (const [tab, view] of Object.entries(TAB_VIEWS)) {
    check(`#/bgcs/<id>?tab=${tab} of a genome`, L(facts.genome, `#/bgcs/${GENOME_CLUSTER}?tab=${tab}`), [C(GENOME_CLUSTER, view), NO]);
    check(`#/bgcs/<id>?tab=${tab} of a Starship`, L(facts.starship, `#/bgcs/${STARSHIP_CLUSTER}?tab=${tab}`), tab === 'mobilome' ? [R('dashboard'), NO] : [C(STARSHIP_CLUSTER, view), NO]);
  }
  check('a tab the page does not have opens BGC Mining', L(facts.genome, `#/bgcs/${GENOME_CLUSTER}?tab=settings`), [C(GENOME_CLUSTER, 'bgc-mining'), NO]);
  check('an id read once from its encoding', L({ ...facts.genome, clusterIds: ['BGC_001 x'] }, '#/bgcs/BGC_001%20x'), [C('BGC_001 x', 'bgc-mining'), NO]);
  check('#/visualizer returns to the cluster the tab last showed', L(facts.genome, '#/visualizer', GENOME_IDS[2]), [C(GENOME_IDS[2], 'bgc-mining'), NO]);
  check('#/visualizer with no cluster remembered is the dashboard', L(facts.genome, '#/visualizer', null), [R('dashboard'), NO]);
  check('#/visualizer with a remembered cluster the sample does not hold is the dashboard', L(facts.genome, '#/visualizer', 'BGC_999_x'), [R('dashboard'), NO]);
  // what is no old address
  for (const other of ['#/', '', '#/home', '#/upload', '#/progress', '#/pipeline', '#/help', '#/rules', '#/rules?rule=CS-4', '#/s/x/all/dashboard', '#/nonsense', '#/bgc-mining/', '#/visualizer/x', '#/step2', '#/bgcs?tab=annotate']) {
    check(`${JSON.stringify(other)} is no old address of the results`, legacy(other), null);
  }
  for (const tab of BGC_TAB_IDS) check(`the old address of the ${tab} tab is read`, legacy(`#/bgcs/x?tab=${tab}`), { page: 'bgc', bgcId: 'x', tab });

  // 4. which of today's pages draws a place (TEMPORARY, until the dashboards and the lists exist)
  const page = (view, query = {}) => mod.pageOfWholeSampleView(view, query);
  check('dashboard', page('dashboard'), { page: 'dashboard' });
  check('clusters', page('clusters'), { page: 'explorer' });
  // T806: the one table of the genome's clusters draws every set of columns (the address's `columns` is the table's own)
  check('clusters, columns annotation', page('clusters', { columns: 'annotation' }), { page: 'explorer' });
  check('clusters, columns chemistry', page('clusters', { columns: 'chemistry' }), { page: 'explorer' });
  check('clusters, another columns value', page('clusters', { columns: 'overview' }), { page: 'explorer' });
  check('genes', page('genes'), { page: 'starship-genes' });
  check('compounds', page('compounds'), { page: 'compounds' });
  check('gcf-network', page('gcf-network'), { page: 'network' });
  check('gene-prediction', page('gene-prediction'), { page: 'gene-prediction' });
  check('bgc-annotate', page('bgc-annotate'), { page: 'bgc-annotate' });
  for (const step of ['chemical-structure', 'chemical-classification', 'bioactivity-properties']) check(step, page(step), { page: 'discovery', focus: step });

  // 5. words
  const words = (place, sample, kind, organism = 'Aspergillus fumigatus', strain = 'Af293') => mod.placeWords(place, sample, kind, organism, strain);
  const dash = { cluster: null, view: 'dashboard', query: {} };
  check('a genome dashboard', words(dash, S, 'genome'), { title: `Whole genome · Dashboard · ${S} · FunSuite-BGC-NP`, heading: 'Aspergillus fumigatus Af293', live: `Whole genome, Dashboard, ${S}` });
  check('a Starship dashboard names the element', words(dash, 'ab5f1d891200/SSB002279.1', 'starship', 'Aspergillus', 'x'), { title: 'Whole Starship · Dashboard · SSB002279.1 · FunSuite-BGC-NP', heading: 'SSB002279.1', live: 'Whole Starship, Dashboard, SSB002279.1' });
  check('a genome dashboard with no organism says the sample', words(dash, S, 'genome', '', '').heading, S);
  check('a genome dashboard with an organism and no strain', words(dash, S, 'genome', 'Aspergillus fumigatus', '').heading, 'Aspergillus fumigatus');
  check('a cluster view', words({ cluster: GENOME_CLUSTER, view: 'chemical-structure', query: {} }, S, 'genome'), { title: `${GENOME_CLUSTER} · Step 3: Chemical Structure · ${S} · FunSuite-BGC-NP`, heading: GENOME_CLUSTER, live: `${GENOME_CLUSTER}, Step 3: Chemical Structure, ${S}` });
  check('a view of the whole sample elsewhere is named by its view', words({ cluster: null, view: 'clusters', query: {} }, S, 'genome').heading, 'Clusters');
  check('Gene Prediction of a Starship', words({ cluster: null, view: 'gene-prediction', query: {} }, S, 'starship').title, `Whole Starship · ${stepLabel('gene-prediction')} · ${S} · FunSuite-BGC-NP`);
  check('synteny', mod.viewName('synteny'), 'MIBiG & FunBGCs Synteny');
  check('a view the app has no name for is printed as it is', mod.viewName('nonsense'), 'nonsense');
  check('the scope word of a cluster, a genome and a Starship', [mod.scopeWords('BGC_001', 'genome'), mod.scopeWords(null, 'genome'), mod.scopeWords(null, 'starship')], ['BGC_001', 'Whole genome', 'Whole Starship']);

  // 6. the sample an address names: ready, loading or failed
  const avail = (state) => mod.sampleAvailability({ asked: S, served: null, loading: false, attempted: null, error: null, ...state });
  check('the sample is held', avail({ served: S }), { state: 'ready' });
  check('the sample is held and a request for it is in flight', avail({ served: S, loading: true }), { state: 'ready' });
  check('no request made yet', avail({}), { state: 'loading' });
  check('a request in flight', avail({ attempted: S, loading: true }), { state: 'loading' });
  check('a request for another sample is no request for this one', avail({ attempted: 'other' }), { state: 'loading' });
  check('another sample is held, none asked for yet', avail({ served: 'other' }), { state: 'loading' });
  check('the server gave none and said why', avail({ attempted: S, error: 'No consolidated results exist for sample "x".' }), { state: 'failed', reason: 'No consolidated results exist for sample "x".' });
  check('the server gave none and said nothing', avail({ attempted: S, served: 'other' }), { state: 'failed', reason: 'The server returned no results for this sample.' });
  check('the address names no sample', avail({ asked: '' }), { state: 'failed', reason: 'The address names no sample.' });
  return found;
}

describe('What an address of the results means for the sample it names (T795)', () => {
  it('holds every check: the facts, the decision about an address, the table of old addresses by kind, the pages and the words', () => {
    assert.deepStrictEqual(findings(views), []);
  });

  it('is the table of the proposal: every old address of §6.6 has a row, and each opens a place of the sample for both kinds', () => {
    const proposal = fs.readFileSync(path.resolve(src, '..', '..', 'docs', 'redesign', 'proposal.md'), 'utf-8');
    const table = proposal.slice(proposal.indexOf('| Old address | Opens for a genome | Opens for a Starship |'), proposal.indexOf('### 6.7'));
    assert.ok(table.includes('`#/gcf-network`'), 'the table of §6.6 is found');
    // every old route the proposal names that is not a page without a sample is read by parseLegacyRoute
    const names = [...table.matchAll(/`(#\/[a-z-]+(?:\/<id>)?(?:\?tab=<tab>)?)`/g)].map((m) => m[1]);
    const readable = names.filter((name) => !['#/', '#/home', '#/upload', '#/progress', '#/pipeline', '#/help'].includes(name) && !name.startsWith('#/rules') && !name.startsWith('#/s/'));
    assert.ok(readable.length >= 10, `the table names ${readable.length} old routes`);
    for (const name of readable) {
      const concrete = name.replace('<id>', GENOME_CLUSTER).replace('<tab>', 'annotate');
      assert.notStrictEqual(views.parseLegacyRoute(concrete), null, `${name} is an old address the app reads`);
    }
  });

  it('every redirect lands on a place the sample offers: the decision about it is "show" (no redirect loops)', () => {
    const everyOldAddress = ['#/bgc-mining', '#/dashboard', '#/bgcs', '#/bgc-annotate', '#/chemical-classification', '#/bioactivity-properties', '#/chemical-structure', '#/discovery', '#/molecules', '#/gene-prediction', '#/gcf-network', '#/visualizer'];
    for (const [name, facts] of Object.entries(FACTS)) {
      const cluster = facts.clusterIds[0];
      for (const route of [...everyOldAddress, `#/bgcs/${cluster}`, ...BGC_TAB_IDS.map((tab) => `#/bgcs/${cluster}?tab=${tab}`)]) {
        const legacy = views.parseLegacyRoute(route);
        const moved = views.legacyRedirect(legacy, S, facts, cluster);
        const decision = views.decideRoute(parseViewRoute(moved.to), facts);
        assert.strictEqual(decision.type, 'show', `${route} of ${name} goes to ${moved.to}, which is itself replaced`);
        assert.strictEqual(views.placeRoute(S, decision.place), moved.to);
      }
    }
  });

  it('every item of the view menu is a place that is shown: the menu and the address never disagree (T797)', () => {
    for (const [name, facts] of Object.entries(FACTS)) {
      for (const item of viewMenuItems(null, facts)) assert.strictEqual(views.decideRoute(parseViewRoute(R(item.view)), facts).type, 'show', `${item.view} of ${name}`);
      for (const cluster of facts.clusterIds.slice(0, 1)) {
        for (const item of viewMenuItems(cluster, facts)) assert.strictEqual(views.decideRoute(parseViewRoute(C(cluster, item.view)), facts).type, 'show', `${item.view} of a cluster of ${name}`);
      }
    }
  });
});

describe('The battery can fail: mutated copies of utils/sampleViews.ts disagree with it (T795)', () => {
  const source = read('utils', 'sampleViews.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-sampleviews-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // the module's siblings: the readers it joins, with their own imports
  for (const name of fs.readdirSync(path.join(src, 'utils'))) if (name.endsWith('.ts')) fs.copyFileSync(path.join(src, 'utils', name), path.join(dir, name));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/sampleViews.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a Starship is a genome', 'kind: sampleKind(report),', "kind: 'genome',"],
    ['the whole sequence is a detection', 'wholeSequenceIds: bgcs.filter((bgc) => wholeSequenceView(bgc) !== null)', 'wholeSequenceIds: bgcs.filter((bgc) => wholeSequenceView(bgc) === null)'],
    ['a genome never has compounds', 'hasCompounds: structureCount(bgcs) > 0,', 'hasCompounds: false,'],
    ['a genome always has compounds', 'hasCompounds: structureCount(bgcs) > 0,', 'hasCompounds: true,'],
    ['a family needs no id', "hasGcfNetwork: bgcs.some((bgc) => typeof bgc.gcf_id === 'string' && bgc.gcf_id !== ''),", 'hasGcfNetwork: bgcs.length > 0,'],
    ['an empty family id is a family', "typeof bgc.gcf_id === 'string' && bgc.gcf_id !== ''", "typeof bgc.gcf_id === 'string'"],
    ['an address that names more than a place is shown', 'if (route.extra.length > 0) {', 'if (false) {'],
    ['a view the sample does not offer is shown', 'if (problem !== null) return redirect(', 'if (false) return redirect('],
    ['a view of a cluster the Starship does not offer is shown', 'if (clusterProblem !== null) {', 'if (false) {'],
    ['an unknown cluster is shown', 'if (!facts.clusterIds.includes(route.cluster)) {', 'if (false) {'],
    ['an unknown view of the whole sample is shown', 'if (!isWholeSampleView(route.view)) {', 'if (false) {'],
    ['an unknown view of a cluster is shown', 'if (!isClusterView(route.view)) {', 'if (false) {'],
    ['a sample alone says something', "if (route.view === null) return redirect(sample, DASHBOARD, null);", "if (route.view === null) return redirect(sample, DASHBOARD, 'x');"],
    ['a cluster with no view opens the dashboard', "if (route.view === null) return redirect(sample, { cluster: route.cluster, view: DEFAULT_CLUSTER_VIEW, query: {} }, null);", "if (route.view === null) return redirect(sample, DASHBOARD, null);"],
    ['the dashboard is not the fallback', "const DASHBOARD: Place = { cluster: null, view: 'dashboard', query: {} };", "const DASHBOARD: Place = { cluster: null, view: 'clusters', query: {} };"],
    ['the query is dropped', "return { type: 'show', place: { cluster: null, view: route.view, query: route.query } };", "return { type: 'show', place: { cluster: null, view: route.view, query: {} } };"],
    ['the step pages are read by their step ids', 'if (step !== null) return { page: LEGACY_STEP_PAGES[step] };', 'if (step !== null) return null;'],
    ['#/discovery is not read', "if (route === '#/discovery' || route === '#/molecules') return { page: 'discovery' };", ''],
    ['an id is not decoded', 'return { page: \'bgc\', bgcId: decodeRoutePart(bgc.bgcId), tab: bgc.tab };', "return { page: 'bgc', bgcId: bgc.bgcId, tab: bgc.tab };"],
    ['a Starship\'s #/bgcs is the Explorer', "hereTo(sample, whole(starship ? 'dashboard' : 'clusters'), null)", "hereTo(sample, whole('clusters'), null)"],
    ['a genome\'s #/bgcs is the dashboard', "hereTo(sample, whole(starship ? 'dashboard' : 'clusters'), null)", "hereTo(sample, whole('dashboard'), null)"],
    ['a Starship\'s BGC Annotate page is the dashboard', "starship ? whole('genes') : whole('clusters', { columns: 'annotation' })", "starship ? whole('dashboard') : whole('clusters', { columns: 'annotation' })"],
    ['a genome\'s BGC Annotate page has no columns', "whole('clusters', { columns: 'annotation' }), null);", "whole('clusters'), null);"],
    ['chemistry is annotation', "whole('clusters', { columns: 'chemistry' }), null);", "whole('clusters', { columns: 'annotation' }), null);"],
    ['a genome with compounds opens its table', "facts.hasCompounds ? whole('compounds') : whole('clusters', { columns: 'chemistry' })", "whole('clusters', { columns: 'chemistry' })"],
    ['a genome with none opens compounds', "facts.hasCompounds ? whole('compounds') : whole('clusters', { columns: 'chemistry' })", "whole('compounds')"],
    ['a Starship opens compounds', "if (starship) return hereTo(sample, whole('dashboard'), null);\n      return hereTo(sample, facts.hasCompounds", "return hereTo(sample, facts.hasCompounds"],
    ['Gene Prediction is always there', 'return facts.hasGenePrediction\n        ?', 'return true\n        ?'],
    ['the Gene Prediction line is dropped', "`This ${kindWord(facts.kind)} has no Gene Prediction view: the step did not run. This is its dashboard.`", 'null'],
    ['a Starship has a GCF network', 'return !starship && facts.hasGcfNetwork', 'return facts.hasGcfNetwork'],
    ['a genome without families has the GCF network', 'return !starship && facts.hasGcfNetwork', 'return !starship'],
    ['an unknown cluster is opened', 'if (!facts.clusterIds.includes(legacy.bgcId)) {', 'if (false) {'],
    ['the whole sequence of a Starship is opened', 'if (starship && facts.wholeSequenceIds.includes(legacy.bgcId)) {', 'if (false) {'],
    ['the whole sequence of a genome is the dashboard', 'if (starship && facts.wholeSequenceIds.includes(legacy.bgcId)) {', 'if (facts.wholeSequenceIds.includes(legacy.bgcId)) {'],
    ['a Starship\'s machinery is a view of its cluster', "if (starship && legacy.tab === 'mobilome') return hereTo(sample, whole('dashboard'), null);", ''],
    ['a genome\'s machinery is the dashboard', "if (starship && legacy.tab === 'mobilome')", "if (legacy.tab === 'mobilome')"],
    ['a tab names no view', 'const view = legacy.tab === null ? DEFAULT_CLUSTER_VIEW : CLUSTER_VIEW_OF_TAB[legacy.tab];', 'const view = DEFAULT_CLUSTER_VIEW;'],
    ['#/visualizer opens any cluster', 'return lastCluster !== null && facts.clusterIds.includes(lastCluster)', 'return lastCluster !== null'],
    ['#/visualizer forgets the cluster', 'return lastCluster !== null && facts.clusterIds.includes(lastCluster)', 'return false'],
    ['the cluster table is a page of the BGC Annotate step', "case 'clusters':\n      // the one table of the genome's clusters, whatever set of columns the address's `columns` names (T806: the set is the table's own, `utils/clusterTable.ts`)\n      return { page: 'explorer' };", "case 'clusters':\n      return { page: 'bgc-annotate' };"],
    ['the cluster table is the chemistry pages', "case 'clusters':\n      // the one table of the genome's clusters, whatever set of columns the address's `columns` names (T806: the set is the table's own, `utils/clusterTable.ts`)\n      return { page: 'explorer' };", "case 'clusters':\n      return { page: 'discovery', focus: 'all' };"],
    ['the genes view is BGC Annotate\'s page', "case 'genes':\n      return { page: 'starship-genes' };", "case 'genes':\n      return { page: 'bgc-annotate' };"],
    ['compounds is the step page', "case 'compounds':\n      // a genome's list of compounds, the whole-sample half of the Chemical Structure, Chemical Classification and Bioactivity & Properties pages (T807)\n      return { page: 'compounds' };", "case 'compounds':\n      return { page: 'discovery', focus: 'chemical-structure' };"],
    ['the title is another order', 'const title = `${scope} · ${view} · ${name} · ${TITLE_BRAND}`;', 'const title = `${view} · ${scope} · ${name} · ${TITLE_BRAND}`;'],
    ['the title has no brand', 'const title = `${scope} · ${view} · ${name} · ${TITLE_BRAND}`;', 'const title = `${scope} · ${view} · ${name}`;'],
    ['the sample key of a folder is shown', 'const name = sampleNameOfKey(sample);', 'const name = sample;'],
    ['a cluster\'s heading is the view', 'if (place.cluster !== null) heading = place.cluster;', 'if (false) heading = place.cluster;'],
    ['a Starship\'s dashboard heading is the organism', "heading = kind === 'starship' ? name :", "heading = kind === 'starship' ? organism :"],
    ['a genome\'s dashboard heading is the sample', "[organism, strain].filter((part) => part !== '').join(' ') || name", 'name'],
    ['a Starship is a genome in the scope word', "kind === 'starship' ? 'Whole Starship' : 'Whole genome'", "'Whole genome'"],
    ['a held sample is not ready', 'if (held.served === held.asked) return { state: \'ready\' };', ''],
    ['a failure is a load', "if (held.attempted !== held.asked || held.loading) return { state: 'loading' };", "return { state: 'loading' };"],
    ['a request in flight is a failure', "if (held.attempted !== held.asked || held.loading) return { state: 'loading' };", "if (held.attempted !== held.asked) return { state: 'loading' };"],
    ['no sample is loading', "if (held.asked === '') return { state: 'failed', reason: 'The address names no sample.' };", ''],
    ['a failure without a reason is silent', 'return { state: \'failed\', reason: held.error ?? NO_REASON_FROM_SERVER };', "return { state: 'failed', reason: held.error ?? '' };"],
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
