// T535 item 4 (T437, board decision 56: "E1: 72 (29 with non-self donors)", the web's half): the run's E1 genes and how many stay E1 without the donors of the genome's own strain or species, on the
// dashboard's BGC Annotate card and the BGC Annotate page, and each cluster's levels without those donors in the page's table.
//
// The records. `donorIndependence.records.json` holds `metadata.reconciliation.donor_independence` and the cluster summary as the REAL reconciliation
// (`funsuite_bgc_np.bgc_annotate.reconcile.reconcile`) writes them on the hand-made rows of `tests/test_annotation_reconcile.py` (TestDonorIndependence): five cases, made by a script, not typed.
// The datasets they are put in are `annotateStates.scenarios.json`'s: real merged datasets of a tree written BEFORE T437, so `metadata.reconciliation` is absent and the clusters carry no
// `level_counts_independent`; that is the REAL "not recorded" case. A recorded run is DERIVED from it: the case's record is set as `metadata.reconciliation.donor_independence` (and a cluster's
// counts by editing its `level_counts_independent`), and every test says so.
//
// What it pins (board decision 73, data first): the line is the numbers, as words; what the second number is, and why a run could not assess it, are the tooltip (with the same words for a screen
// reader through `aria-describedby`), never a sentence of the page; a report written before T437 says "not recorded"; a cluster whose summary records no counts draws nothing in the table.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import * as record from '../utils/annotationRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const CASES = JSON.parse(fs.readFileSync(path.join(here, 'donorIndependence.records.json'), 'utf-8')).cases;
const scenarios = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.scenarios.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const metadataWith = (name) => ({ reconciliation: { donor_independence: clone(CASES[name].donor_independence) } });
// A report written before T731 item 2 records the E1 genes of the whole run only: the case's record with the two groups taken out (DERIVED, and said so where it is used)
const beforeTheSplit = (name) => {
  const metadata = metadataWith(name);
  delete metadata.reconciliation.donor_independence.e1.in_bgcs;
  delete metadata.reconciliation.donor_independence.e1.outside_bgcs;
  return metadata;
};
const SAME = 'without same-strain or same-species donors';

describe('The reader: the run\'s two numbers and each cluster\'s levels without the same-strain and same-species donors (T535)', () => {
  it('reads an assessed run: the E1 genes, those that stay E1 without the donors, and those it could not assess', () => {
    const one = record.donorIndependence(metadataWith('one_gene_rests_on_a_same_species_donor_alone'));
    assert.deepStrictEqual({ ...one, words: undefined }, { state: 'assessed', e1: 1, withoutDonors: 0, notAssessed: 0, lowered: 1, words: undefined, scope: 'clusters', outside: null });
    assert.strictEqual(one.words, 'E1: 1 · 0 without same-strain or same-species donors');
    const kept = record.donorIndependence(metadataWith('one_stays_one_falls'));
    assert.strictEqual(kept.words, 'E1: 2 · 1 without same-strain or same-species donors');
    const partial = record.donorIndependence(metadataWith('one_not_assessed'));
    assert.strictEqual(partial.words, 'E1: 2 · 0 without same-strain or same-species donors · 1 not assessed');
    assert.strictEqual(partial.notAssessed, 1);
  });

  it('reads the genes of the clusters, and the E1 genes outside every cluster apart, when the report records them (T731 item 2)', () => {
    // REAL: the reconciliation's own record of five E1 genes, two in a BGC and three outside every BGC (a Gene Prediction input annotates them too)
    const view = record.donorIndependence(metadataWith('step_zero_clusters_and_outside'));
    assert.strictEqual(view.state, 'assessed');
    assert.deepStrictEqual({ e1: view.e1, withoutDonors: view.withoutDonors, notAssessed: view.notAssessed, scope: view.scope, outside: view.outside }, { e1: 2, withoutDonors: 1, notAssessed: 0, scope: 'clusters', outside: { e1: 3, withoutDonors: 1, notAssessed: 1 } });
    assert.strictEqual(view.words, `E1: 2 · 1 ${SAME} · outside the clusters: E1 3 · 1 ${SAME} · 1 not assessed`);
    // the line is the clusters' (the lists of the pages are), never the run's 5, and its tooltip says whose genes they are
    assert.ok(!view.words.includes('E1: 5'));
    const line = record.donorIndependenceLine(view);
    assert.strictEqual(line.title, record.DONOR_INDEPENDENCE_TITLE_CLUSTERS);
    assert.match(line.title, /genes of the clusters/);
    assert.match(line.title, /outside every cluster/);
    // a genome input has no gene outside a cluster: the line says nothing of them, and a nought is not a finding
    for (const name of ['one_gene_rests_on_a_same_species_donor_alone', 'one_stays_one_falls', 'one_not_assessed']) {
      const genome = record.donorIndependence(metadataWith(name));
      assert.strictEqual(genome.outside, null, name);
      assert.ok(!genome.words.includes('outside'), name);
      assert.strictEqual(genome.scope, 'clusters', name);
      assert.deepStrictEqual(CASES[name].donor_independence.e1.outside_bgcs, { all_genes: 0, assessed_genes: 0, not_assessed_genes: 0, without_same_strain_or_species_donors: 0 }, `${name}: the report records zeros there`);
    }
    // a run that could assess no gene is the clusters' E1 too (never the run's)
    const none = record.donorIndependence(metadataWith('no_taxon_recorded'));
    assert.strictEqual(none.state, 'not_assessed');
    assert.deepStrictEqual({ e1: none.e1, scope: none.scope }, { e1: CASES.no_taxon_recorded.donor_independence.e1.in_bgcs.all_genes, scope: 'clusters' });
    assert.strictEqual(record.donorIndependenceLine(none).title, `${CASES.no_taxon_recorded.donor_independence.reason} ${record.DONOR_INDEPENDENCE_TITLE_CLUSTERS}`);
  });

  it('reads a report written before the split as the whole run, with the old tooltip (DERIVED: the same record with the two groups taken out)', () => {
    const older = record.donorIndependence(beforeTheSplit('step_zero_clusters_and_outside'));
    assert.strictEqual(older.state, 'assessed');
    assert.deepStrictEqual({ e1: older.e1, withoutDonors: older.withoutDonors, notAssessed: older.notAssessed, scope: older.scope, outside: older.outside }, { e1: 5, withoutDonors: 2, notAssessed: 1, scope: 'run', outside: null });
    assert.strictEqual(older.words, `E1: 5 · 2 ${SAME} · 1 not assessed`);
    assert.strictEqual(record.donorIndependenceLine(older).title, record.DONOR_INDEPENDENCE_TITLE);
    assert.match(record.DONOR_INDEPENDENCE_TITLE, /every annotated gene of the run, genes outside the clusters included/);
    // the numbers of every case before the split are the numbers of after it for a genome input
    for (const name of ['one_gene_rests_on_a_same_species_donor_alone', 'one_stays_one_falls', 'one_not_assessed']) {
      assert.strictEqual(record.donorIndependence(beforeTheSplit(name)).words, record.donorIndependence(metadataWith(name)).words, name);
    }
    const none = record.donorIndependence(beforeTheSplit('no_taxon_recorded'));
    assert.deepStrictEqual({ state: none.state, scope: none.scope }, { state: 'not_assessed', scope: 'run' });
    // a group that is there but not numbers is not read: the whole run's counts stand, said to be the whole run's
    const broken = metadataWith('step_zero_clusters_and_outside');
    broken.reconciliation.donor_independence.e1.in_bgcs.all_genes = null;
    const fallback = record.donorIndependence(broken);
    assert.deepStrictEqual({ e1: fallback.e1, scope: fallback.scope, outside: fallback.outside }, { e1: 5, scope: 'run', outside: null });
  });

  it('reads a run that could assess no gene with the reason the report records, and never as zero', () => {
    for (const name of ['no_taxon_recorded', 'reference_homology_did_not_run']) {
      const view = record.donorIndependence(metadataWith(name));
      assert.strictEqual(view.state, 'not_assessed', name);
      assert.strictEqual(view.reason, CASES[name].donor_independence.reason, `${name}: the report's words, unchanged`);
      assert.strictEqual(view.e1, CASES[name].donor_independence.e1.all_genes);
      const line = record.donorIndependenceLine(view);
      assert.match(line.words, /without same-strain or same-species donors: not assessed$/, name);
      assert.ok(line.title.startsWith(view.reason), `${name}: the reason is the tooltip's first words`);
    }
    assert.match(CASES.no_taxon_recorded.donor_independence.reason, /genome records no NCBI taxid/);
    assert.match(CASES.reference_homology_did_not_run.donor_independence.reason, /did not run/);
  });

  it('says "not recorded" for a report written before T437 and for a dataset with no reconciliation record', () => {
    for (const metadata of [scenarios.normal.metadata, {}, { reconciliation: {} }, { reconciliation: { donor_independence: 'x' } }, { reconciliation: { donor_independence: { assessed: true } } }, null, undefined, 3]) {
      assert.deepStrictEqual(record.donorIndependence(metadata), { state: 'not_recorded' });
    }
    assert.strictEqual(record.donorIndependenceLine({ state: 'not_recorded' }).words, 'E1 without same-strain or same-species donors: not recorded');
    // a block that is assessed but whose counts are not numbers is not a number of zero
    for (const make of [beforeTheSplit, metadataWith]) {
      const broken = make('one_stays_one_falls');
      const e1 = broken.reconciliation.donor_independence.e1;
      const group = e1.in_bgcs ?? e1;
      group.without_same_strain_or_species_donors = 'many';
      assert.strictEqual(record.donorIndependence(broken).state, 'not_assessed', make.name);
      e1.all_genes = null;
      group.all_genes = null;
      assert.deepStrictEqual(record.donorIndependence(broken), { state: 'not_recorded' }, make.name);
    }
  });

  it('reads a cluster\'s counts only when the summary records every level, never a copy of the cluster\'s own counts', () => {
    const bgc = (name) => ({ consolidated_id: 'B', genes: [], annotation: clone(CASES[name].bgc_summary) });
    const kept = record.bgcAnnotation(bgc('one_stays_one_falls'));
    assert.strictEqual(kept.state, 'annotated');
    assert.deepStrictEqual(
      kept.summary.levelsWithoutDonors.map((l) => [l.key, l.count]),
      Object.entries(CASES.one_stays_one_falls.bgc_summary.level_counts_independent),
    );
    assert.deepStrictEqual(kept.summary.levels.map((l) => [l.key, l.count]), Object.entries(CASES.one_stays_one_falls.bgc_summary.level_counts));
    // a gene that could not be assessed: the summary records null, and the view is null (not zeros)
    assert.strictEqual(record.bgcAnnotation(bgc('one_not_assessed')).summary.levelsWithoutDonors, null);
    // a partial record is not a count
    const partial = bgc('one_stays_one_falls');
    delete partial.annotation.level_counts_independent.E5;
    assert.strictEqual(record.bgcAnnotation(partial).summary.levelsWithoutDonors, null);
    partial.annotation.level_counts_independent = 'E1';
    assert.strictEqual(record.bgcAnnotation(partial).summary.levelsWithoutDonors, null);
    // a report written before T437 has no such field
    const old = bgc('one_stays_one_falls');
    delete old.annotation.level_counts_independent;
    assert.strictEqual(record.bgcAnnotation(old).summary.levelsWithoutDonors, null);
  });
});

describe('The pages draw the two numbers as data (T535, board decision 73)', () => {
  let vite;
  let load;
  const render = async (file, name, props, context) => {
    const mod = await load(file);
    globalThis.__bgcTestContext = context;
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');
  before(async () => {
    const stub = {
      name: 'bgc-context-stub',
      enforce: 'pre',
      resolveId(source) {
        if (/\/context\/BgcDataContext$/.test(source)) return '\0bgc-context-stub';
        return null;
      },
      load(id) {
        if (id !== '\0bgc-context-stub') return null;
        return `export const useBgcData = () => globalThis.__bgcTestContext;
export const EMPTY_REPORT = {};
export const BgcDataProvider = ({ children }) => children;`;
      },
    };
    vite = await createServer({
      root: webRoot,
      configFile: false,
      plugins: [stub],
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
  });
  after(async () => {
    await vite?.close();
  });

  // the real `normal` dataset, its metadata replaced by a recorded run (DERIVED) or left as the tree wrote it (REAL: before T437)
  const contextOf = (name, { donors = null, perCluster = null } = {}) => {
    const scenario = clone(scenarios[name]);
    const metadata = donors === null ? scenario.metadata : { ...scenario.metadata, ...metadataWith(donors) };
    if (perCluster !== null) scenario.bgcs.forEach((bgc, index) => (bgc.annotation.level_counts_independent = perCluster[index] ?? null));
    return {
      report: { sample_id: scenario.sample_id, organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: scenario.bgcs, tools_detected: [], metadata },
      availableSamples: [],
      isLoading: false,
      servedSampleId: name,
      setSelectedBgcId: () => {},
      loadSampleById: () => {},
    };
  };
  const card = (context) => render('components/dashboard/BgcAnnotateCard.tsx', 'BgcAnnotateCard', { onOpenStep: () => {} }, context);
  const page = (context) => render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, context);

  it('the dashboard card and the step page say the run\'s numbers in one line each, and the explanation is a tooltip', async () => {
    const context = contextOf('normal', { donors: 'one_stays_one_falls' });
    for (const [html, testId] of [[await card(context), 'dashboard-annotate-donors'], [await page(context), 'bgc-annotate-donors']]) {
      assert.match(html, new RegExp(`data-testid="${testId}" data-state="assessed"`));
      const line = parseHtml(html);
      assert.ok(text(html).includes('E1: 2 · 1 without same-strain or same-species donors'), testId);
      // the tooltip carries the definition, and the same words are there for a screen reader through aria-describedby
      const title = /title="([^"]*)" aria-describedby="([^"]*)"/.exec(html);
      assert.ok(title !== null && title[1].startsWith('A reference hit to a protein of the genome&#x27;s own strain or species counts'), testId);
      assert.ok(html.includes(`<span id="${title[2]}" class="sr-only">A reference hit to a protein of the genome`), `${testId}: the description for assistive technology`);
      assert.ok(line.children.length > 0);
      assert.deepStrictEqual(emptyComponents(html), [], testId);
    }
  });

  it('on a Gene Prediction input the line is the clusters\' genes, the genes outside every cluster follow, and the tooltip says whose they are (T731 item 2)', async () => {
    const context = contextOf('normal', { donors: 'step_zero_clusters_and_outside' });
    for (const [html, testId] of [[await card(context), 'dashboard-annotate-donors'], [await page(context), 'bgc-annotate-donors']]) {
      assert.match(html, new RegExp(`data-testid="${testId}" data-state="assessed"`));
      assert.ok(text(html).includes(`E1: 2 · 1 ${SAME} · outside the clusters: E1 3 · 1 ${SAME} · 1 not assessed`), testId);
      assert.ok(!text(html).includes('E1: 5'), `${testId}: not the run's five`);
      const title = /title="([^"]*)" aria-describedby="([^"]*)"/.exec(html);
      assert.ok(title !== null && title[1].includes('it counts the genes of the clusters'), `${testId}: the tooltip names the clusters' genes`);
      assert.ok(!title[1].includes('every annotated gene of the run'), testId);
      assert.deepStrictEqual(emptyComponents(html), [], testId);
    }
    // DERIVED: the same record as a report written before the split wrote it (no groups): the whole run's five, and the old tooltip
    const older = contextOf('normal');
    older.report.metadata = { ...older.report.metadata, ...beforeTheSplit('step_zero_clusters_and_outside') };
    const html = await page(older);
    assert.ok(text(html).includes(`E1: 5 · 2 ${SAME} · 1 not assessed`));
    assert.ok(!text(html).includes('outside the clusters'));
    assert.ok(/title="[^"]*it counts every annotated gene of the run, genes outside the clusters included\./.test(html));
  });

  it('says "not assessed" with the recorded reason as the tooltip when the run could assess no gene', async () => {
    const html = await page(contextOf('normal', { donors: 'no_taxon_recorded' }));
    assert.match(html, /data-testid="bgc-annotate-donors" data-state="not_assessed"/);
    assert.ok(text(html).includes('E1: 1 · without same-strain or same-species donors: not assessed'));
    assert.ok(html.includes(CASES.no_taxon_recorded.donor_independence.reason.replace(/'/g, '&#x27;')), 'the reason the report records, in the tooltip');
    // and not as a sentence of the page: the visible text does not hold the reason
    assert.ok(!text(html.replace(/ title="[^"]*"/g, '').replace(/<span id="[^"]*" class="sr-only">[^<]*<\/span>/g, '')).includes('genome records no NCBI taxid'));
  });

  it('says "not recorded" for a dataset of a tree written before T437 (REAL), on both', async () => {
    const context = contextOf('normal');
    assert.strictEqual(context.report.metadata.reconciliation, undefined, 'the real tree predates the record');
    for (const [html, testId] of [[await card(context), 'dashboard-annotate-donors'], [await page(context), 'bgc-annotate-donors']]) {
      assert.match(html, new RegExp(`data-testid="${testId}" data-state="not_recorded"`));
      assert.ok(text(html).includes('E1 without same-strain or same-species donors: not recorded'), testId);
    }
  });

  it('the table lists a cluster\'s levels without the donors under its own levels, and nothing for a cluster whose summary records none', async () => {
    // DERIVED: BGC_002 has 2 genes at E3, BGC_004 4 at E3 and BGC_005 3 at E3 (real); the edit gives BGC_004 one gene that falls to E5 and BGC_005 a gene that was not assessed (null)
    const counts = [null, { E1: 0, E2: 0, E3: 3, E4: 0, E5: 1 }, null];
    const html = await page(contextOf('normal', { donors: 'one_stays_one_falls', perCluster: counts }));
    const cells = [...html.matchAll(/<td[^>]*data-testid="bgc-annotate-levels"[^>]*>([\s\S]*?)<\/td>/g)].map((m) => m[1]);
    assert.strictEqual(cells.length, 3);
    assert.ok(!cells[0].includes('bgc-annotate-levels-without-donors') && !cells[2].includes('bgc-annotate-levels-without-donors'), 'no counts, nothing drawn');
    assert.ok(cells[1].includes('data-testid="bgc-annotate-levels-without-donors"'));
    const second = cells[1].slice(cells[1].indexOf('bgc-annotate-levels-without-donors'));
    assert.deepStrictEqual([...second.matchAll(/class="font-mono text-xs font-semibold[^"]*">(\d+)</g)].map((m) => Number(m[1])), [3, 1], 'E3 3 and E5 1, the levels that hold a gene');
    assert.ok(second.includes('without same-strain or same-species donors'));
    assert.ok(cells[1].indexOf('bgc-annotate-levels-without-donors') > cells[1].indexOf('<ul'), 'under the cluster\'s own levels');
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});

// The battery, as a function of a module, so that it runs over the module and over mutated copies of it (the pattern of `annotationRecord.test.mjs`).
const battery = (m) => {
  const failures = [];
  const check = (name, fn) => {
    try {
      if (fn() !== true) failures.push(name);
    } catch {
      failures.push(name);
    }
  };
  const bgc = (name) => ({ consolidated_id: 'B', genes: [], annotation: clone(CASES[name].bgc_summary) });
  check('an assessed run says both numbers', () => m.donorIndependence(metadataWith('one_stays_one_falls')).words === 'E1: 2 · 1 without same-strain or same-species donors');
  check('the genes it could not assess are counted apart', () => m.donorIndependence(metadataWith('one_not_assessed')).words === 'E1: 2 · 0 without same-strain or same-species donors · 1 not assessed');
  check('the genes of the clusters are the line\'s, when the report records the groups', () => m.donorIndependence(metadataWith('step_zero_clusters_and_outside')).e1 === 2);
  check('the genes outside every cluster are said apart', () => m.donorIndependence(metadataWith('step_zero_clusters_and_outside')).words === `E1: 2 · 1 ${SAME} · outside the clusters: E1 3 · 1 ${SAME} · 1 not assessed`);
  check('their numbers are their own', () => m.donorIndependence(metadataWith('step_zero_clusters_and_outside')).outside?.e1 === 3);
  check('a genome input says nothing of genes outside', () => !m.donorIndependence(metadataWith('one_stays_one_falls')).words.includes('outside'));
  check('a report before the split is read as the whole run', () => m.donorIndependence(beforeTheSplit('step_zero_clusters_and_outside')).words === `E1: 5 · 2 ${SAME} · 1 not assessed`);
  check('and says so in its tooltip', () => m.donorIndependenceLine(m.donorIndependence(beforeTheSplit('step_zero_clusters_and_outside'))).title === m.DONOR_INDEPENDENCE_TITLE);
  check('a report with the groups says so in its tooltip', () => m.donorIndependenceLine(m.donorIndependence(metadataWith('step_zero_clusters_and_outside'))).title === m.DONOR_INDEPENDENCE_TITLE_CLUSTERS);
  check('a run that assessed no gene is not zero', () => m.donorIndependence(metadataWith('no_taxon_recorded')).state === 'not_assessed');
  check('and keeps the reason the report records', () => m.donorIndependence(metadataWith('no_taxon_recorded')).reason === CASES.no_taxon_recorded.donor_independence.reason);
  check('a run without the search says so too', () => m.donorIndependence(metadataWith('reference_homology_did_not_run')).state === 'not_assessed');
  check('a tree written before T437 is not recorded', () => m.donorIndependence(scenarios.normal.metadata).state === 'not_recorded');
  check('a block with no E1 record is not recorded', () => m.donorIndependence({ reconciliation: { donor_independence: { assessed: true } } }).state === 'not_recorded');
  check('the line of a record that is not there says so', () => m.donorIndependenceLine({ state: 'not_recorded' }).words === 'E1 without same-strain or same-species donors: not recorded');
  check('the line of a run not assessed says so', () => m.donorIndependenceLine(m.donorIndependence(metadataWith('no_taxon_recorded'))).words.endsWith('not assessed'));
  check('the cluster\'s counts are the summary\'s', () => m.bgcAnnotation(bgc('one_stays_one_falls')).summary.levelsWithoutDonors.map((l) => l.count).join() === '1,0,1,0,0');
  check('a cluster with a gene not assessed has no counts', () => m.bgcAnnotation(bgc('one_not_assessed')).summary.levelsWithoutDonors === null);
  check('a partial record is not a count', () => {
    const partial = bgc('one_stays_one_falls');
    delete partial.annotation.level_counts_independent.E5;
    return m.bgcAnnotation(partial).summary.levelsWithoutDonors === null;
  });
  return failures;
};

describe('The battery can fail: mutated copies of utils/annotationRecord.ts disagree with it (T535)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'annotationRecord.ts'), 'utf-8');
  const sibling = (name) => pathToFileURL(path.join(here, '..', 'utils', name)).href;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-donors-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/annotationRecord.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    let code = source.replace(from, to);
    for (const name of ['steps', 'geneProduct', 'syntenyPairs', 'hostContext']) code = code.replace(`from './${name}.ts'`, `from '${sibling(`${name}.ts`)}'`);
    fs.writeFileSync(file, code);
    return import(pathToFileURL(file).href);
  };

  it('the module itself passes the battery', () => {
    assert.deepStrictEqual(battery(record), []);
  });

  const MUTANTS = [
    ['a run that assessed no gene reads as assessed', "if (record.assessed !== true || own.withoutDonors === null)", "if (own.withoutDonors === null)"],
    ['the genes that could not be assessed are not counted', 'if (own.notAssessed > 0) parts.push(', 'if (false) parts.push('],
    ['the first number is the second', 'const parts = [`E1: ${own.e1}`,', 'const parts = [`E1: ${own.withoutDonors}`,'],
    ['a block with no E1 record is read', "if (!isObject(record) || !isObject(record.e1)) return { state: 'not_recorded' };", "if (!isObject(record)) return { state: 'not_recorded' };"],
    ['the reason the report records is lost', "return { state: 'not_assessed', reason: text(record.reason), e1: own.e1, scope };", "return { state: 'not_assessed', reason: null, e1: own.e1, scope };"],
    ['the run\'s genes are the line\'s whatever the report records apart', 'const own = clusters ?? donorE1Counts(record.e1);', 'const own = donorE1Counts(record.e1);'],
    ['the genes outside every cluster are never said', 'if (others !== null && others.e1 > 0) {', 'if (false) {'],
    ['a nought outside is said', 'if (others !== null && others.e1 > 0) {', 'if (others !== null) {'],
    ['the outside genes are the clusters\'', 'outside = { e1: others.e1,', 'outside = { e1: own.e1,'],
    ['an older report is read as the clusters\'', "const scope = clusters === null ? 'run' : 'clusters';", "const scope = 'clusters';"],
    ['the tooltip does not tell the scopes apart', "const title = view.scope === 'clusters' ? DONOR_INDEPENDENCE_TITLE_CLUSTERS : DONOR_INDEPENDENCE_TITLE;", 'const title = DONOR_INDEPENDENCE_TITLE;'],
    ['an old tree is told "none"', "words: `E1 ${DONOR_INDEPENDENCE_WORDS}: not recorded`", "words: `E1 ${DONOR_INDEPENDENCE_WORDS}: none`"],
    ['a partial record is a count', 'EVIDENCE_LEVELS.every((level) => count(independentCounts[level]) !== null)', 'EVIDENCE_LEVELS.some((level) => count(independentCounts[level]) !== null)'],
    ['a cluster with no counts shows its own', "? EVIDENCE_LEVELS.map((level) => ({ key: level, word: LEVEL_NAMES[level], count: count(independentCounts[level]) ?? 0 }))\n      : null;", "? EVIDENCE_LEVELS.map((level) => ({ key: level, word: LEVEL_NAMES[level], count: count(independentCounts[level]) ?? 0 }))\n      : levels;"],
    ['the counts are the cluster\'s own', 'count: count(independentCounts[level]) ?? 0 }))\n      : null;', 'count: count(levelCounts[level]) ?? 0 }))\n      : null;'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = battery(mutant).length > 0;
      } catch {
        noticed = true;
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
