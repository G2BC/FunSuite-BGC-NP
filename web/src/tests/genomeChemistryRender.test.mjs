// T805: sections 5 to 7 of the genome dashboard RENDERED (`components/dashboard/genome/GenomeChemicalClassificationSection.tsx`, `sections/{ChemicalStructures,Bioactivities}Section.tsx`, `charts/ClusterMatrix.tsx`), the way
// `genomeDashboardRender.test.mjs` renders the first four: each component is loaded through Vite's own pipeline, drawn to HTML with `react-dom/server` and read back for what a person sees and a screen reader hears.
// The data are the REAL served dataset of GCA_012959155.1 cut down by `tests/fixtures/web/genome_dashboard/make_genome_records.py`. The three sections must be the approved page's (f1), in its order and with its numbers;
// every compound is named by its mark and its name; a genome with no structure says so in one line for each section; no component is empty.
import { describe, it, before, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { emptyDashboardParts, find, fullText, readableOf as readable, startHarness } from './dashboardHarness.mjs';
import { genomeDashboardView } from '../utils/genomeDashboard.ts';
import { finalFromResponse } from '../utils/finalOutputFiles.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const RECORD = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8')).records.fusarium;
const clone = (value) => JSON.parse(JSON.stringify(value));
const readableOf = (html) => readable(html).replace(/\s+/g, ' ');
const findIn = (node, test) => {
  const found = [];
  const walk = (n) => {
    if (n.tag !== '#text' && test(n)) found.push(n);
    (n.children ?? []).forEach(walk);
  };
  walk(node);
  return found;
};
const LISTING = finalFromResponse({ dir: 'h_final_output', files: [{ name: 'GCA_012959155.1.json', role: 'json', size_bytes: 16895547 }] });
const SAMPLE = 'GCA_012959155.1';

let harness;
before(async () => {
  harness = await startHarness();
  (await harness.load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
});
after(async () => {
  await harness?.close();
});

const page = (view) => harness.render('components/dashboard/genome/GenomeDashboard.tsx', 'GenomeDashboard', { view, sampleId: SAMPLE, files: LISTING });
/** The HTML of one section: from its heading to the next section's. */
const sectionOf = (html, id) => {
  const from = html.indexOf(`id="s-${id}"`);
  assert.ok(from >= 0, `section ${id} is drawn`);
  const rest = html.slice(from + 10);
  const next = rest.search(/<section id="s-/);
  return html.slice(from, next < 0 ? html.length : from + 10 + next);
};
const panelsOf = (html) => find(html, (n) => n.tag === 'h3').map((n) => fullText(n).trim());

describe('sections 5 to 7 of the genome dashboard have the panels of the approved page f1, in its order (T805)', () => {
  let html;
  before(async () => {
    html = await page(genomeDashboardView(RECORD));
  });

  it('draws nothing empty, no placeholder and no bar of no size (a value of 0 has no bar, only its number)', () => {
    assert.deepStrictEqual(emptyDashboardParts(html), []);
  });

  it('the panels of each section are the page\'s, in order', () => {
    assert.deepStrictEqual(panelsOf(sectionOf(html, 'chemical-structures')), [
      'Structures of record',
      'Structure route',
      'A-domain substrates',
      'BGC-MAP match score',
      'Closest characterized clusters',
      'Domain architecture of the cores',
      "antiSMASH's core structures",
    ]);
    assert.deepStrictEqual(panelsOf(sectionOf(html, 'chemical-classification')), [
      'NP-Classifier',
      'ClassyFire',
      'Substituents',
      'Alternative parents',
      'Rule-based class',
      'Class of the cluster against the rule-based class',
      'CHAMOIS classes of each cluster',
    ]);
    assert.deepStrictEqual(panelsOf(sectionOf(html, 'bioactivities')), [
      'Physicochemical properties',
      'Against the approved drugs',
      'ADMET-AI: percentile among approved drugs',
      'Deep-PK: the calls',
      'Toxicity calls',
      'Deep-PK: the measured values',
    ]);
  });

  it('the heading figures are the page\'s numbers', () => {
    const text = readableOf(html);
    for (const figure of ['12 with a structure of record', '6 curated compounds', '6 predicted scaffolds', '98 core enzymes', '25 antiSMASH core structures']) assert.ok(text.includes(figure), figure);
    for (const figure of ['11 structures classified', '4 NP-Classifier pathways', '70 clusters with a CHAMOIS answer', '70 with a rule-based class']) assert.ok(text.includes(figure), figure);
    for (const figure of ['11 structures profiled', '73 Deep-PK endpoints each', '41 ADMET-AI endpoints each', '0.04 to 0.87 QED']) assert.ok(text.includes(figure), figure);
  });

  it('the navigation lists the six sections, and the rules the panels cite are links to the rules page', () => {
    const nav = find(html, (n) => n.tag === 'nav' && n.attrs['aria-label'] === 'Sections of this dashboard')[0];
    assert.deepStrictEqual(findIn(nav, (n) => n.tag === 'a').map((n) => fullText(n).trim()).slice(3), ['5 Chemical Structures', '6 Chemical Classification', '7 Bioactivities, Pharmacokinetics and ADMET']);
    const ids = find(html, (n) => n.tag === 'a' && /^#\/rules\?rule=/.test(n.attrs.href ?? '')).map((n) => n.attrs.href.split('=')[1]);
    for (const id of ['CJ-1', 'CS-5', 'CS-12', 'CS-9', 'CC-10']) assert.ok(ids.includes(id), id);
  });

  it('the twelve structures are twelve images with a name, a mark and a link to their cluster, and the legend says what the colour means', () => {
    const section = sectionOf(html, 'chemical-structures');
    const list = find(section, (n) => n.tag === 'ul' && n.attrs['aria-label'] === 'Structures of record')[0];
    const cards = findIn(list, (n) => n.tag === 'li');
    assert.strictEqual(cards.length, 12);
    const images = findIn(list, (n) => n.tag === 'img');
    assert.strictEqual(images.length, 12, 'every card has a drawing');
    assert.ok(images.every((n) => /^data:image\/svg\+xml;charset=utf-8,/.test(n.attrs.src) && (n.attrs.alt ?? '') !== '' && n.attrs.draggable === 'false'), 'a drawing is an <img> with a name, never markup');
    assert.ok(images.some((n) => (n.attrs.alt ?? '').startsWith('Predicted core scaffold of BGC_007a')), 'a predicted scaffold is named by its cluster');
    const links = findIn(list, (n) => n.tag === 'a');
    assert.ok(links.every((n) => /^#\/s\/GCA_012959155\.1\/BGC_\d+[a-z]?_[^/]+\/chemical-structure$/.test(n.attrs.href)), 'a card opens its cluster\'s Chemical Structure view');
    assert.ok(fullText(cards[0]).includes('cosmosporaside C') && fullText(cards[1]).includes('BGC_007a scaffold'));
    const legend = find(section, (n) => n.tag === 'ul' && n.attrs['aria-label'] === 'What the colour of a card says')[0];
    assert.ok(fullText(legend).includes('Curated compound 6') && fullText(legend).includes('Predicted core scaffold 6'));
    assert.strictEqual(find(html, (n) => n.tag === 'svg' && (n.attrs.viewBox ?? '').includes('<?xml')).length, 0);
  });

  it('the A domains and BGC-MAP are charts with names, BGC-MAP with its training-set caveat; the structure of the 45 domains is bars, not a table', () => {
    const section = sectionOf(html, 'chemical-structures');
    const text = readableOf(section);
    assert.ok(text.includes('45 A domains of 19 clusters; then the 10 most frequent of 22 substrates'));
    assert.ok(text.includes('BGC-MAP is trained on MIBiG 4.0'), 'the caveat is said where the score is drawn');
    assert.strictEqual(find(section, (n) => n.tag === 'table' && fullText(n).includes('A domain')).length, 0);
  });

  it('the domain architecture of the cores is twelve rows of domains, each a labelled image naming its class, gene and domains', () => {
    const section = sectionOf(html, 'chemical-structures');
    const strips = find(section, (n) => n.attrs?.role === 'img' && /^NRPS_MODULAR |^PKS_NRPS_FUSED /.test(n.attrs['aria-label'] ?? ''));
    assert.strictEqual(strips.length, 12);
    assert.ok(strips.every((n) => / - /.test(n.attrs['aria-label'])), 'the domains are named in order');
    assert.ok(readableOf(section).includes('the 12 core enzymes with the most domains, of 54 with two or more'));
  });

  it('the CHAMOIS table is a table of 14 rows and 70 columns, each column a link named by its cluster, every filled cell holding its number for a screen reader', () => {
    const section = sectionOf(html, 'chemical-classification');
    const table = find(section, (n) => n.tag === 'table' && findIn(n, (c) => c.tag === 'a').length === 70)[0];
    assert.ok(table !== undefined, 'the table of CHAMOIS classes');
    const heads = findIn(table, (n) => n.tag === 'th' && n.attrs.scope === 'col');
    assert.strictEqual(heads.length, 71, '70 clusters and the count');
    const rows = findIn(table, (n) => n.tag === 'th' && n.attrs.scope === 'row').map((n) => fullText(n).trim());
    assert.strictEqual(rows.length, 14);
    assert.deepStrictEqual(rows.slice(0, 3), ['Hydrocarbon derivatives', 'Organic oxygen compounds', 'Organooxygen compounds']);
    const links = findIn(table, (n) => n.tag === 'a');
    assert.strictEqual(links.length, 70);
    assert.ok(links.every((n) => /^#\/s\/GCA_012959155\.1\/BGC_\d+[a-z]?_[^/]+\/chemical-classification$/.test(n.attrs.href) && /^BGC_\d+[a-z]?, [A-Za-z -]+$/.test(n.attrs['aria-label'])));
    const first = findIn(table, (n) => n.tag === 'tr' && fullText(n).includes('Hydrocarbon derivatives'))[0];
    const counted = findIn(first, (n) => n.tag === 'td').pop();
    assert.strictEqual(fullText(counted).trim(), '67');
    const filled = findIn(first, (n) => n.tag === 'td' && (n.attrs.title ?? '') !== '');
    assert.strictEqual(filled.length, 67);
    assert.ok(filled.every((n) => /^BGC_\d+[a-z]?, Hydrocarbon derivatives: [01]\.\d\d$/.test(n.attrs.title)));
    const key = find(section, (n) => n.tag === 'ul' && (n.attrs['aria-label'] ?? '').startsWith('Key of the bands'))[0];
    assert.deepStrictEqual(findIn(key, (n) => n.tag === 'li').map((n) => fullText(n).trim()), ['NRPS', 'Terpene', 'PKS', 'Hybrid PKS-NRPS', 'Isocyanide', 'Alkaloid', 'Other']);
  });

  it('the CHAMOIS table of a genome of twelve clusters names each column by its id, upright, and draws no band', async () => {
    const small = clone(RECORD);
    small.bgcs = small.bgcs.slice(0, 12);
    const view = genomeDashboardView(small);
    const smallHtml = await page(view);
    assert.deepStrictEqual(emptyDashboardParts(smallHtml), []);
    const table = find(sectionOf(smallHtml, 'chemical-classification'), (n) => n.tag === 'table' && findIn(n, (c) => c.tag === 'a' && (c.attrs.class ?? '').includes('dv-upright')).length > 0)[0];
    const links = findIn(table, (n) => n.tag === 'a');
    assert.ok(links.length > 0 && links.every((n) => /^BGC_\d+[a-z]?$/.test(fullText(n).trim()) && (n.attrs.class ?? '').includes('dv-upright')));
    assert.strictEqual(find(sectionOf(smallHtml, 'chemical-classification'), (n) => n.tag === 'ul' && (n.attrs['aria-label'] ?? '').startsWith('Key of the bands')).length, 0);
  });

  it('every table of the three sections names its compound or cluster by its mark and its name, and has a caption, a scope for each head and a region that scrolls inside itself', () => {
    for (const id of ['chemical-structures', 'chemical-classification', 'bioactivities']) {
      const section = sectionOf(html, id);
      for (const table of find(section, (n) => n.tag === 'table')) {
        assert.ok(findIn(table, (n) => n.tag === 'caption').length === 1, `a caption in ${id}`);
        assert.ok(findIn(table, (n) => n.tag === 'th').every((n) => ['col', 'row', 'colgroup'].includes(n.attrs.scope)), `every th has a scope in ${id}`);
      }
      for (const region of find(section, (n) => n.attrs?.role === 'region')) assert.ok((region.attrs['aria-label'] ?? '') !== '' && region.attrs.tabindex === '0', 'a scroller is a named, focusable region');
    }
    const bio = sectionOf(html, 'bioactivities');
    const matrix = find(bio, (n) => n.tag === 'table' && fullText(n).includes('cosmosporaside C') && fullText(n).includes('Violations'))[0];
    const names = findIn(matrix, (n) => n.tag === 'th' && n.attrs.scope === 'row');
    assert.strictEqual(names.length, 11);
    assert.ok(names.every((n) => findIn(n, (c) => (c.attrs?.class ?? '').split(' ').includes('dv-mk')).length === 1), 'a mark beside each name');
    assert.ok(fullText(names[1]).includes('BGC_007a scaffold'));
  });

  it('the legend of the matrix says what the colour means; Deep-PK is a REST service and the page says it was not reproducible', () => {
    const text = readableOf(sectionOf(html, 'bioactivities'));
    assert.ok(text.includes('Curated compound 6') && text.includes('Predicted core scaffold 5'));
    assert.ok(text.includes('REST service, not reproducible.'));
    assert.ok(text.includes('of the 28 toxicity endpoints with a call (Deep-PK)'));
  });

  it('the toxicity calls and the measured values are charts of the full width: three columns of bars, two columns of strips, each strip one image with a name', () => {
    const bio = sectionOf(html, 'bioactivities');
    const tox = find(bio, (n) => n.attrs?.role === 'group' && n.attrs['aria-label'] === 'Toxicity endpoints called toxic and safe')[0];
    assert.ok(JSON.stringify(tox).includes('columns:3_22rem') || (tox.children[0].attrs.class ?? '').includes('columns:3_22rem'), 'the bars of many compounds lie in columns');
    const strips = find(bio, (n) => n.attrs?.role === 'img' && /: .*\d/.test(n.attrs['aria-label'] ?? '') && (n.attrs.class ?? '').includes('grid'));
    assert.strictEqual(strips.length, 24);
    assert.ok(strips.every((n) => n.attrs['aria-label'].includes('cosmosporaside C') && n.attrs['aria-label'].includes('BGC_068 scaffold')), 'a strip names its eleven compounds and their values');
    assert.ok(/Caco-2|Madin-Darby/.test(strips.map((n) => n.attrs['aria-label']).join(' ')));
  });
});

describe('a genome with clusters and no structure, class or profile says so in one line for each of the three sections (T805)', () => {
  it('no structure of record, no core, no hint, no class and no profile: the sections and their lines, nothing empty', async () => {
    const bare = clone(RECORD);
    for (const b of bare.bgcs) {
      b.structure_prediction = {};
      b.chemical_classification = null;
      b.bioactivity_properties = null;
    }
    const html = await page(genomeDashboardView(bare));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const text = (id) => readableOf(sectionOf(html, id));
    assert.ok(text('chemical-structures').includes('No structure, core enzyme or structure hint is recorded for this sample.'));
    assert.ok(text('chemical-classification').includes('No class is recorded for this sample.'));
    assert.ok(text('bioactivities').includes('No cluster of this sample has a structure, so no property, pharmacokinetic or toxicity prediction was asked for.'));
    for (const id of ['chemical-structures', 'chemical-classification', 'bioactivities']) assert.strictEqual(find(sectionOf(html, id), (n) => n.tag === 'h3').length, 0, `no panel in ${id}`);
  });

  it('a genome with no cluster has no section 5 to 7 and no chip for them', async () => {
    const none = clone(RECORD);
    none.bgcs = [];
    const html = await page(genomeDashboardView(none));
    assert.ok(!html.includes('id="s-chemical-structures"') && !html.includes('id="s-chemical-classification"') && !html.includes('id="s-bioactivities"'));
  });

  it('a result written before the join of Chemical Structure and BGC Annotate shows the predicted scaffolds it always showed, and no curated compound', async () => {
    const older = clone(RECORD);
    for (const b of older.bgcs) {
      delete b.structure_prediction.structure_of_record;
      delete b.structure_prediction.curated_structures;
      delete b.chemical_classification.curated_compounds;
      delete b.bioactivity_properties.curated_compounds;
    }
    const html = await page(genomeDashboardView(older));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.ok(readableOf(sectionOf(html, 'chemical-structures')).includes('6 predicted scaffolds'));
  });
});
