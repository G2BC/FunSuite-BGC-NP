// T628 (board decision 72): the Starship components section of the Gene Prediction page, RENDERED as `genePredictionPage.test.mjs` renders the page: the real components are loaded
// through Vite's own pipeline (`ssrLoadModule`), rendered to HTML with `react-dom/server` and read for what a person would see. The records are the three REAL components of the
// 62 kb Starship SSB000756.1 (`starshipComponents.records.json`) in the summary of the testkit (`genePrediction.summary.json`, tests only), plus DERIVED cases written here. Nothing is
// drawn empty (decision 52): a state with nothing to list is one sentence, never a table with no row. The one thing stood in for is the BgcDataContext.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const REAL = JSON.parse(fs.readFileSync(path.join(here, 'starshipComponents.records.json'), 'utf-8'));
const golden = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.summary.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

let vite;
let load;
const render = async (file, name, props, context) => {
  const mod = await load(file);
  globalThis.__bgcTestContext = context;
  return renderToStaticMarkup(React.createElement(mod[name], props));
};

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

const contextOf = (summary) => ({
  report: { sample_id: 'SSB000756.1', organism: 'Aspergillus fumigatus', taxonomy: [], bgcs: [], tools_detected: [], metadata: { gene_prediction: summary } },
  servedSampleId: 'SSB000756.1',
  availableSamples: [],
  isLoading: false,
  setSelectedBgcId: () => {},
  loadSampleById: () => {},
});
const page = (summary) => render('pages/GenePredictionPage.tsx', 'GenePredictionPage', { navigate: () => {} }, contextOf(summary));
const withComponents = (components, extra = {}) => ({ ...clone(golden.complete), starship_components: components, ...extra });
const section = async (components, error = null) => {
  const view = (await load('utils/starshipComponents.ts')).starshipComponentsView(components, error);
  return render('components/genePrediction/StarshipComponentsSection.tsx', 'StarshipComponentsSection', { view }, null);
};

describe('the Gene Prediction page draws the Starship components of the real records (T628)', () => {
  it('draws the section after the rejections and before the host models, with the counts, the captain calls and the table', async () => {
    const html = await page(withComponents(REAL));
    assert.deepStrictEqual(emptyComponents(html), []);
    const text = fullText(parseHtml(html));
    const at = (needle) => {
      const i = text.indexOf(needle);
      assert.ok(i >= 0, `the page says: ${needle}`);
      return i;
    };
    assert.ok(at('Candidate models the gate rejected') < at('Starship components') && at('Starship components') < at('Host-genome gene models'), 'between the rejections and the host models');
    for (const expected of [
      '3 components.',
      'tyrosine recombinase (YR, Starship captain): 1 intact, 1 disrupted',
      'Myb DNA-binding: 1 intact',
      'No locus recorded for: DUF3723; ferric reductase (FRE); NLR (NACHT, HET); patatin-like phospholipase (PLP).',
      'SSB000756.1_g00010',
      'SSB000756.1_g00210',
      'captain family prometheusFam',
      'bit score 589.2, E-value 4.2e-181',
      'locus 622–3,185 (+ strand)',
      'gene 35,536–36,466',
      'locus 59,759–61,069 (- strand)',
      'PF11917.14',
      '56% of clade1',
      'floor 50%',
    ]) {
      assert.ok(text.includes(expected), `the page says: ${expected}`);
    }
    // T630 (board decision 73): no intro, no legend of the four states and no note on the names
    // T772b: the captain calls are a column of the table, not a list repeating it, and the rule that none is chosen is a link
    assert.ok(html.includes('href="#/rules?rule=GP-12"'), 'the rule of the six families is a link');
    for (const removed of ['What the states mean', "the gene's product name never carries it", 'Starship components of one sequence', 'Starfish captain calls', 'none of them is chosen as the captain']) {
      assert.ok(!text.includes(removed), `the page no longer says: ${removed}`);
    }
    assert.ok(!html.includes('starship-components-legend') && !html.includes('starship-components-name-note'));
    // a lesion line: its call id, signal, site, place and how many alignments flagged it (the text nodes are joined by spaces by the reader)
    const squeezed = text.replace(/\s+([,:)])/g, '$1').replace(/\(\s+/g, '(');
    assert.ok(squeezed.includes('LC027: in-frame stop at 36,086–36,088, inside the intron 36,048–36,197 (flagged by 12 protein alignments)'), 'the lesion line');
    // the producer's sentences, character for character
    for (const component of REAL) for (const reason of component.state_reasons) assert.ok(text.includes(reason), `the reason is verbatim: ${reason.slice(0, 60)}`);
    assert.ok(!/candidate captain|primary captain/i.test(text.slice(text.indexOf('Starship components'), text.indexOf('Host-genome gene models'))), 'no captain is a candidate or the primary one');
  });

  it('has one real table with a caption, six scoped column headers, scoped row headers, and a labelled focusable scroll region that fits a narrow screen by scrolling', async () => {
    const html = await page(withComponents(REAL));
    const tables = [...html.matchAll(/<table[^>]*data-testid="starship-components-table"[\s\S]*?<\/table>/g)].map((m) => m[0]);
    assert.strictEqual(tables.length, 1);
    const table = tables[0];
    assert.strictEqual((table.match(/<caption/g) ?? []).length, 1);
    assert.strictEqual((table.match(/<th scope="col"/g) ?? []).length, 6);
    assert.strictEqual((table.match(/<th scope="row"/g) ?? []).length, 3);
    assert.ok(!/<th(?=[\s>])(?![^>]*scope=)/.test(table), 'every <th> declares a scope');
    assert.ok(/<div role="region" aria-label="Starship components of the sequence: family, gene, profiles, domain coverage, captain call and state \(scrolls on a narrow screen\)" tabindex="0" class="[^"]*overflow-x-auto[^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/.test(html));
    assert.ok(!/<button(?![^>]*type=)/.test(html), 'every button has a type');
    // the disrupted gene's four lesions keep the report's words behind a native disclosure with a focus ring
    const disclosures = [...html.matchAll(/<details[\s\S]*?<\/details>/g)].map((m) => m[0]);
    assert.strictEqual(disclosures.length, 1);
    assert.ok(/<summary class="[^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/.test(disclosures[0]));
    assert.ok(fullText(parseHtml(disclosures[0])).includes('called lesion LC027: an in-frame stop at 36086-36088, inside the intron 36048-36197'));
  });

  it('says a state in a word, with a dark-theme pair for each tone: never colour alone', async () => {
    const html = await page(withComponents(REAL));
    const chips = [...html.matchAll(/<span data-testid="starship-component-state" data-state="(\w+)" class="([^"]*)"[^>]*>([\s\S]*?)<\/span>\s*<\/span>/g)];
    assert.ok(chips.length >= 3, 'a chip per row (T630: no legend line has one any more)');
    for (const [, state, classes, inner] of chips) {
      assert.ok(/dark:bg-/.test(classes) && /dark:text-/.test(classes) && /dark:border-/.test(classes), `the ${state} chip has its dark pair`);
      assert.ok(/<svg[^>]*aria-hidden="true"/.test(inner), 'its icon is decorative');
      assert.ok(fullText(parseHtml(inner)).trim().length > 0, 'its word is text');
    }
    const words = new Set(chips.map(([, , , inner]) => fullText(parseHtml(inner)).trim()));
    for (const word of ['Intact', 'Disrupted']) assert.ok(words.has(word), word);
    // the states of the real records only; the truncated and the remnant row are the next test's (DERIVED)
  });

  it('draws a remnant, a truncated gene, a captain with no family hit, a run with no lesion calls and the five other families (DERIVED)', async () => {
    const base = clone(REAL[2]);
    const derived = [
      { ...base, component_id: 'SC101', family: 'tyr', locus_tag: null, gene_start: null, gene_end: null, domain_coverage: null, coverage_profile: null, state: 'remnant', captain_call: 'called', captain_family: null, captain_bitscore: null, captain_evalue: null, state_reasons: ['family domain hits and no kept gene'], lesions_assessed: false },
      { ...base, component_id: 'SC102', family: 'fre', state: 'truncated', domain_coverage: 0.3, state_reasons: ['covers 30% of the family profile'], lesions_assessed: false },
      { ...base, component_id: 'SC103', family: 'duf3723' },
      { ...base, component_id: 'SC104', family: 'nlr' },
      { ...base, component_id: 'SC105', family: 'plp' },
    ];
    const html = await page(withComponents(derived));
    assert.deepStrictEqual(emptyComponents(html), []);
    const text = fullText(parseHtml(html));
    for (const expected of [
      '5 components.',
      'No gene model (remnant)',
      'Remnant (no gene model)',
      'No gene, so no protein to measure.',
      'captain family no family hit',
      '30% of Myb_DNA-binding',
      'This run made no lesion calls (the protein evidence did not answer), so no gene is called disrupted.',
      'DUF3723: 1 intact',
      'NLR (NACHT, HET): 1 intact',
      'patatin-like phospholipase (PLP): 1 intact',
      'ferric reductase (FRE): 1 truncated',
      'No locus recorded for: Myb DNA-binding.',
    ]) {
      assert.ok(text.includes(expected), `the page says: ${expected}`);
    }
    assert.strictEqual((html.match(/data-testid="starship-component-row"/g) ?? []).length, 5);
    // the remnant is dashed, so a greyscale picture still tells it from the others; the truncated and the remnant row have their words
    assert.ok(/data-state="remnant" class="[^"]*border-dashed/.test(html));
    for (const word of ['Truncated', 'Remnant (no gene model)']) assert.ok(text.includes(word), word);
    assert.ok(!html.includes('data-testid="starship-component-lesions"'), 'no lesion list for components that record none');
    const rows = [...html.matchAll(/<tr data-testid="starship-component-row" data-family="(\w+)">/g)].map((m) => m[1]);
    assert.deepStrictEqual(rows, ['tyr', 'fre', 'duf3723', 'nlr', 'plp']);
  });

  it('draws nothing for a report that records no component and one line for a list the step could not read (T630)', async () => {
    const none = await page(withComponents([]));
    const notRecorded = await page(withComponents(null));
    const errored = await page(withComponents(null, { starship_components_error: 'starfish did not answer: its toolkit is not installed' }));
    for (const html of [none, notRecorded]) {
      // board decision 73: what the record does not hold is not announced; no heading, no sentence, no table
      assert.deepStrictEqual(emptyComponents(html), []);
      assert.ok(!html.includes('starship-components') && !html.includes('starship-captain-calls'), 'nothing is drawn for what is not there');
      assert.ok(!fullText(parseHtml(html)).includes('Starship components'), 'no heading for a section with nothing in it');
    }
    // a failure keeps its one line: the error the step recorded, as written
    assert.deepStrictEqual(emptyComponents(errored), []);
    assert.ok(errored.includes('data-testid="starship-components-not-recorded"'));
    assert.ok(fullText(parseHtml(errored)).includes('This report records no Starship components. Reason recorded: starfish did not answer: its toolkit is not installed'));
    assert.ok(!errored.includes('starship-components-table') && !errored.includes('starship-captain-calls'));
    // the section as a component still says what its view says
    for (const [components, id, sentence] of [
      [[], 'starship-components-none', "starfish and the Pfam scan looked for the six families' loci on this sequence and found none: no component is recorded."],
      [null, 'starship-components-not-recorded', 'This report records no Starship components: it was written before FunSuite recorded them, or starfish and the Pfam scan gave no answer for this sequence.'],
    ]) {
      const alone = await section(components);
      assert.ok(alone.includes(`data-testid="${id}"`) && fullText(parseHtml(alone)).includes(sentence), id);
    }
  });

  it('draws the section alone as a view the reader made, with no table for a YR locus that is only a Pfam domain, and a note of the entries it could not read', async () => {
    const pfam = clone(REAL[0]);
    Object.assign(pfam, { captain_call: 'not_called', captain_family: null, captain_bitscore: null, captain_evalue: null });
    const html = await section([pfam, { component_id: 'SC9' }]);
    assert.deepStrictEqual(emptyComponents(html), []);
    const text = fullText(parseHtml(html));
    assert.ok(!html.includes('starship-captain-calls'), 'T772b: no list of the captain calls, and no sentence that there is none');
    assert.ok(text.includes('1 entry of the list does not follow the contract and is not shown.'));
    assert.ok(/<p role="alert"[^>]*>\s*1 entry of the list/.test(html));
    assert.ok(text.includes('Not a captain call: a Pfam captain-family domain only (starfish called none here)'));
  });

  it('leaves the page of a dataset with no Gene Prediction record exactly as it was: no section, no heading', async () => {
    const html = await render(
      'pages/GenePredictionPage.tsx',
      'GenePredictionPage',
      { navigate: () => {} },
      { ...contextOf(golden.complete), report: { sample_id: 'S', organism: 'x', taxonomy: [], bgcs: [], tools_detected: [], metadata: {} } },
    );
    assert.ok(html.includes('data-testid="step-zero-absent"'));
    assert.ok(!html.includes('Starship components') && !html.includes('starship-components'));
  });
});
