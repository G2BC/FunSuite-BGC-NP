// T629 (board decision 73, "focus on data"): the Starship Machinery tab of the BGC page, RENDERED the way `starshipComponentsRender.test.mjs` renders the Gene Prediction page: the real
// component is loaded through Vite's own pipeline (`ssrLoadModule`), rendered to HTML with `react-dom/server` and read for what a person would see. The records are the REAL ones of the
// 62 kb Starship SSB000756.1 (`starshipMachinery.records.json` with the three components of `starshipComponents.records.json`) and, for a genome, the real consolidation of NC_007199.1
// (`miningStates.scenarios.json`). The one thing stood in for is the BgcDataContext. Nothing is drawn empty (decision 52) and nothing explains: no sentence of method, no "not computed".
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { scenarios } from './miningScenarios.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const R = JSON.parse(fs.readFileSync(path.join(here, 'starshipMachinery.records.json'), 'utf-8'));
const COMPONENTS = JSON.parse(fs.readFileSync(path.join(here, 'starshipComponents.records.json'), 'utf-8'));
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

const starshipReport = (over = {}) => ({
  sample_id: R.sample_id,
  organism: R.organism,
  taxonomy: [],
  tools_detected: [],
  bgcs: [clone(R.bgc)],
  starfish_captains: clone(R.starfish_captains),
  starship_captain_candidates: clone(R.starship_captain_candidates),
  starship_components: clone(COMPONENTS),
  metadata: { input_from_step: 'gene_prediction', gene_prediction: clone(R.gene_prediction) },
  ...over,
});
const contextOf = (report) => ({ report, servedSampleId: null, availableSamples: [], isLoading: false, setSelectedBgcId: () => {}, loadSampleById: () => {} });
const tab = (report, bgc, onSelectGene) => render('components/inspector/StarshipMachineryTab.tsx', 'StarshipMachineryTab', { bgc, onSelectGene }, contextOf(report));
const rows = (html, testid) => (html.match(new RegExp(`data-testid="${testid}"`, 'g')) || []).length;
const textOf = (html) => fullText(parseHtml(html));

describe('the Starship Machinery tab of a Gene Prediction sequence draws the real records as data (T629)', () => {
  it('draws the element, every captain with its state and coverage, the components and the captain-family genes, in that order', async () => {
    const html = await tab(starshipReport(), starshipReport().bgcs[0]);
    assert.deepStrictEqual(emptyComponents(html), []);
    const text = textOf(html);
    const at = (needle) => {
      const i = text.indexOf(needle);
      assert.ok(i >= 0, `the tab says: ${needle}`);
      return i;
    };
    assert.ok(at('Starship element') < at('Captains') && at('Captains') < at('Components') && at('Components') < at('Captain-family genes (Pfam)'), 'the four sections in order');
    for (const expected of ['Length', '62,273 bp', 'SSB000756.1_g00010', 'SSB000756.1_g00210', 'prometheusFam', '566.2', '3.9e-174', '280.3', '2.6e-87', 'Intact', 'Disrupted', '100%', '56%', 'tyrosine recombinase (YR, Starship captain)', 'DUF3435 (PF11917.14)']) {
      at(expected);
    }
    assert.strictEqual(rows(html, 'starship-captain-row'), 2);
    assert.strictEqual(rows(html, 'starship-component-row'), 3);
    assert.strictEqual(rows(html, 'starship-family-gene-row'), 2);
    assert.strictEqual(rows(html, 'starship-component-lesion'), 4, 'the four lesions called inside the intron of the disrupted captain');
    assert.ok(!html.includes('data-testid="starship-machinery-line"'), 'a tab with rows says no line');
  });

  it('says none of the sentences the tab used to carry: no method, no "not computed", no threshold paragraph, no state explanation', async () => {
    const text = textOf(await tab(starshipReport(), starshipReport().bgcs[0]));
    for (const gone of [/Not computed/i, /not requested/i, /not installed/i, /starfish delimits/i, /FunSuite measures the gap/i, /Captain family: best/i, /Starship element context/i, /none of them is chosen/i, /no candidate captain within/i]) {
      assert.doesNotMatch(text, gone);
    }
  });

  it('has real tables: a caption, `th scope="col"` and a labelled, focusable scroll region for each', async () => {
    const html = await tab(starshipReport(), starshipReport().bgcs[0]);
    assert.strictEqual((html.match(/<table/g) || []).length, 3);
    assert.strictEqual((html.match(/<caption class="sr-only">/g) || []).length, 3);
    assert.ok(!/<th(?=[\s>])(?![^>]*scope="col")/.test(html), 'every header cell declares its scope');
    assert.strictEqual((html.match(/role="region" aria-label="[^"]+\(scrolls sideways on a narrow screen\)" tabindex="0"/g) || []).length, 3);
    assert.ok(/focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/.test(html));
  });

  it('draws the distance, side and orientation of BOTH captains although neither is the nearest one within the threshold (T632, board decision 74)', async () => {
    const report = starshipReport();
    assert.strictEqual(report.bgcs[0].mobilome.nearest_captain, null);
    const html = await tab(report, report.bgcs[0]);
    assert.deepStrictEqual(emptyComponents(html), []);
    assert.strictEqual(rows(html, 'starship-captain-row'), 2);
    assert.strictEqual(rows(html, 'captain-proximity'), 2, 'one record for each captain');
    assert.strictEqual(rows(html, 'captain-is-nearest'), 0, 'none is the nearest within the threshold, and none is said to be');
    const text = textOf(html);
    for (const expected of ['To this BGC', '16,810 bp, 3′ of captain', '14,602 bp, 5′ of captain', 'Oriented like first gene', 'FunSuite heuristic: distance and orientation', 'First gene', 'SSB000756.1_g00090'])
      assert.ok(text.includes(expected), `the tab says: ${expected}`);
    assert.strictEqual((text.match(/Oriented like first gene/g) || []).length, 2);
  });

  it('says captain, never candidate captain, on a Starship sequence, and candidate captain on a genome (T634, board decision 74)', async () => {
    const sequence = starshipReport();
    sequence.bgcs[0].mobilome.nearest_captain = clone(sequence.bgcs[0].mobilome.captains[1]);
    const html = await tab(sequence, sequence.bgcs[0]);
    assert.ok(/aria-label="Captains on SSB000756\.1 \(scrolls sideways on a narrow screen\)"/.test(html), 'the scroll region is named for the captains');
    assert.ok(html.includes('Captain (starfish Gene Finder) records on SSB000756.1'), 'the table caption');
    assert.ok(textOf(html).includes('Nearest captain within the threshold'));
    assert.doesNotMatch(html, /candidate captain/i, 'nowhere on a Starship sequence');
    const genome = scenarios.full;
    const bgc7 = genome.bgcs.find((b) => b.consolidated_id === 'BGC_007_NC_007199.1');
    const genomeHtml = await tab(genome, bgc7);
    assert.ok(/aria-label="Candidate captains on NC_007199\.1 /.test(genomeHtml));
    assert.ok(genomeHtml.includes('Candidate captain (starfish Gene Finder) records on NC_007199.1'));
    assert.ok(textOf(genomeHtml).includes('Nearest candidate captain within the threshold'));
    // the same Starship records as a genome (no record of the input) say candidate captain again: the words follow the input alone
    const asGenome = starshipReport({ metadata: { gene_prediction: clone(R.gene_prediction) } });
    asGenome.bgcs[0].mobilome.nearest_captain = clone(asGenome.bgcs[0].mobilome.captains[1]);
    assert.ok(textOf(await tab(asGenome, asGenome.bgcs[0])).includes('Nearest candidate captain within the threshold'));
  });

  it('draws a report written before T632 with the nearest captain\'s record only', async () => {
    const report = starshipReport();
    report.bgcs[0] = { ...clone(R.bgc_before_t632), mobilome: { nearest_captain: clone(R.bgc.mobilome.captains[1]) } };
    const html = await tab(report, report.bgcs[0]);
    assert.strictEqual(rows(html, 'captain-proximity'), 1);
    assert.strictEqual(rows(html, 'captain-is-nearest'), 1);
    assert.ok(textOf(html).includes('14,602 bp, 5′ of captain') && !textOf(html).includes('16,810 bp'));
  });

  it('draws no "To this BGC" column when the report records no distance for any captain, and no state, coverage or score column the record holds nothing for', async () => {
    const report = starshipReport({ starship_components: [] });
    report.bgcs[0] = clone(R.bgc_before_t632);
    report.starfish_captains = report.starfish_captains.map((c) => ({ ...c, family_bitscore: null, family_evalue: null }));
    const html = await tab(report, report.bgcs[0]);
    const heads = [...html.matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1]);
    const captainHeads = heads.slice(0, 3);
    assert.deepStrictEqual(captainHeads, ['Gene', 'Span', 'Family']);
    assert.ok(!heads.includes('To this BGC') && !heads.includes('State') && !heads.includes('Bit score') && !heads.includes('Profile coverage'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws the captain rows with no section for a record that holds no component and no captain-family gene', async () => {
    const report = starshipReport({ starship_components: [], starship_captain_candidates: [] });
    const html = await tab(report, report.bgcs[0]);
    assert.strictEqual(rows(html, 'starship-captain-row'), 2);
    assert.ok(!html.includes('starship-components-heading') && !html.includes('starship-family-genes-heading'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('is one line for a sequence with no captain, component or family gene; the line is the producer\'s state and nothing else', async () => {
    const report = starshipReport({ starfish_captains: [], starship_captain_candidates: [], starship_components: [] });
    const html = await tab(report, report.bgcs[0]);
    assert.ok(html.includes('data-testid="starship-machinery-line"'));
    assert.ok(!/<table/.test(html));
    assert.match(textOf(html), /Length\s+62,273 bp/);
    assert.match(textOf(html), /No Starship machinery recorded for this cluster\./);
  });
});

describe('the Starship Machinery tab of a genome draws the captains with their distance and orientation, and no element (T629)', () => {
  const genome = scenarios.full;
  const bgcOf = (n) => genome.bgcs.find((b) => b.consolidated_id === `BGC_00${n}_NC_007199.1`);

  it('marks the nearest captain with its distance, side, orientation chip and first gene, and no other row (a report written before T632)', async () => {
    const html = await tab(genome, bgcOf(7));
    assert.deepStrictEqual(emptyComponents(html), []);
    assert.strictEqual(rows(html, 'starship-captain-row'), 3);
    assert.strictEqual(rows(html, 'captain-proximity'), 1);
    assert.strictEqual(rows(html, 'captain-is-nearest'), 1);
    const text = textOf(html);
    for (const expected of ['AFUA_6G09300', 'AFUA_6G10150', 'tyr1', 'galacticaFam', 'prometheusFam', '92,071 bp', '3′ of captain', 'Oriented against first gene', 'First gene', 'AFUA_6G09500', 'FunSuite heuristic: distance and orientation']) {
      assert.ok(text.includes(expected), `the tab says: ${expected}`);
    }
    assert.ok(!html.includes('starship-element-heading') && !html.includes('starship-components-heading') && !html.includes('starship-family-genes-heading'), 'a genome has no element, component or captain-family gene');
    assert.ok(!/<th[^>]*>State<\/th>|Profile coverage/.test(html), 'a genome has no YR component to give a state or a coverage');
  });

  it('draws every captain of a genome contig with its distance once the report records them (T632), the nearest one marked', async () => {
    const bgc = { ...clone(bgcOf(7)), mobilome: { ...clone(bgcOf(7).mobilome), captains: clone(R.nc_007199_captains.BGC_007_NC_007199_1 ?? R.nc_007199_captains['BGC_007_NC_007199.1']) } };
    const html = await tab(genome, bgc);
    assert.deepStrictEqual(emptyComponents(html), []);
    assert.strictEqual(rows(html, 'captain-proximity'), 3);
    assert.strictEqual(rows(html, 'captain-is-nearest'), 1);
    for (const expected of ['92,071 bp, 3′ of captain', '101,891 bp, 5′ of captain', 'AFUA_6G09520']) assert.ok(textOf(html).includes(expected), `the tab says: ${expected}`);
  });

  it('opens the first gene of the BGC through the page\'s one gene selection, from a button named for the gene', async () => {
    const html = await tab(genome, bgcOf(7), () => {});
    assert.match(html, /<button type="button"[^>]*title="Open this gene on the BGC Annotate tab"[^>]*>AFUA_6G09500<\/button>/);
    const without = await tab(genome, bgcOf(7));
    assert.ok(!/title="Open this gene on the BGC Annotate tab"/.test(without), 'with no handler the gene is text');
  });

  it('draws the captains of a BGC with no nearest captain with no distance column', async () => {
    const html = await tab(genome, bgcOf(1));
    assert.strictEqual(rows(html, 'starship-captain-row'), 3);
    assert.strictEqual(rows(html, 'captain-proximity'), 0);
    assert.ok(!html.includes('To this BGC'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says one line for a genome whose report holds no captain, and keeps the line of a starfish that was asked for and left no output', async () => {
    const minimal = await tab(scenarios.minimal, scenarios.minimal.bgcs[0]);
    assert.strictEqual(textOf(minimal).trim(), 'No Starship machinery recorded for this cluster.');
    const failed = await tab(scenarios.webjob_notfound, scenarios.webjob_notfound.bgcs[0]);
    assert.strictEqual(textOf(failed).trim(), 'starfish was asked for, and the report holds no output of it.');
    for (const html of [minimal, failed]) assert.deepStrictEqual(emptyComponents(html), []);
  });
});
