// T802: sections 4 to 7 of the Starship dashboard RENDERED, the way `starshipDashboardRender.test.mjs` renders the first three: the components are loaded through Vite's own pipeline, drawn to HTML with
// `react-dom/server` and read back for what a person sees and a screen reader hears. The data are the REAL served datasets of SSB002279.1 (one Terpene cluster with an S1 curated match, three curated
// compounds) and SSB000683.1 (no detected cluster), cut down by `tests/fixtures/web/starship_dashboard/make_cluster_records.py`; the virulence axis and the self-resistance track, which no Starship result
// records yet, are derived on the first. The panels must be the approved page f2's, in its order, with its numbers; a Starship with no cluster must draw none of the four sections; every drawing is an image,
// every chart has a name, nothing is empty.
import { describe, it, before, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { emptyDashboardParts, find, fullText, readableOf as readable, startHarness } from './dashboardHarness.mjs';
import { starshipDashboardView } from '../utils/starshipDashboard.ts';
import { finalFromResponse } from '../utils/finalOutputFiles.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const FILE = JSON.parse(fs.readFileSync(path.join(here, 'starshipDashboardClusters.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const readableOf = (html) => readable(html).replace(/\s+/g, ' ');
const LISTING = finalFromResponse({ dir: 'h_final_output', files: [{ name: 'SSB002279.1.json', role: 'json', size_bytes: 1200000 }] });
const SAMPLE = 'cdf4737cb48d/SSB002279.1';

let harness;
before(async () => {
  harness = await startHarness();
  (await harness.load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
});
after(async () => {
  await harness?.close();
});

const page = (record) => harness.render('components/dashboard/starship/StarshipDashboard.tsx', 'StarshipDashboard', { view: starshipDashboardView(record, null), sampleId: SAMPLE, files: LISTING });
const panelsOf = (html, sectionHeading) => {
  const all = find(html, (n) => n.tag === 'h2' || n.tag === 'h3').map((n) => [n.tag, fullText(n).trim()]);
  const start = all.findIndex(([tag, text]) => tag === 'h2' && text === sectionHeading);
  if (start < 0) return null;
  const rest = all.slice(start + 1);
  const end = rest.findIndex(([tag]) => tag === 'h2');
  return rest.slice(0, end < 0 ? rest.length : end).map(([, text]) => text);
};
const geneAnnotation = (record, locusTag) => [...record.bgcs.flatMap((b) => b.genes), ...record.genes_outside_bgcs].find((g) => g.locus_tag === locusTag).annotation;

describe('the dashboard of SSB002279.1 draws sections 4 to 7 as the approved page f2 does (T802)', () => {
  let html;
  before(async () => {
    html = await page(FILE.records.example);
  });

  it('draws nothing empty, no placeholder and no bar of no size', () => {
    assert.deepStrictEqual(emptyDashboardParts(html), []);
  });

  it('the seven sections are in the order of the analysis and the navigation has a chip for each', () => {
    const titles = find(html, (n) => n.tag === 'h2').map((n) => fullText(n).trim());
    assert.deepStrictEqual(titles.filter((t) => t !== 'Element record' && t !== '93,334 bp'), ['Gene Prediction', 'Gene Annotation', 'BGC Prediction', 'BGC Annotation', 'Chemical Structures', 'Chemical Classification', 'Bioactivities, Pharmacokinetics and ADMET']);
    assert.deepStrictEqual(find(html, (n) => n.tag === 'a' && /^#s-/.test(n.attrs.href ?? '')).map((n) => n.attrs.href), ['#s-gene-prediction', '#s-gene-annotation', '#s-bgc-prediction', '#s-bgc-annotation', '#s-chemical-structures', '#s-chemical-classification', '#s-bioactivities']);
  });

  it('the panels of sections 4 to 7 are the page\'s, in its order', () => {
    assert.deepStrictEqual(panelsOf(html, 'BGC Annotation'), ['Roles: the cluster against the rest of the element', 'Core enzymes', 'Catalytic integrity', 'Precursor and tailoring enzymes', 'CAZymes', 'P450', 'Regulator families', 'Curated reference match: BGC_001']);
    assert.deepStrictEqual(panelsOf(html, 'Chemical Structures'), ['Compounds of the structure of record', 'Closest characterized clusters']);
    assert.deepStrictEqual(panelsOf(html, 'Chemical Classification'), ['NP-Classifier', 'ClassyFire', 'Substituents', 'Alternative parents', 'CHAMOIS classes: BGC_001', 'Classes of the cluster']);
    assert.deepStrictEqual(panelsOf(html, 'Bioactivities, Pharmacokinetics and ADMET'), ['Against the approved drugs', 'Physicochemical properties', 'Toxicity calls', 'ADMET-AI: percentile among approved drugs', 'Deep-PK: the calls', 'Deep-PK: the measured values']);
  });

  it('the heading figures of the four sections are the page\'s numbers', () => {
    const text = readableOf(html);
    for (const figure of ['1 curated match', 'S1 label', '1 with a structure of record', '3 curated compounds', '1 core enzyme', 'Class only route', '3 structures classified', 'Terpenoids NP-Classifier pathway', '1 cluster with a CHAMOIS answer', '3 structures profiled', '73 Deep-PK endpoints each', '41 ADMET-AI endpoints each', '0.23 to 0.45 QED']) assert.ok(text.includes(figure), figure);
  });

  it('the cluster against the rest of the element: the curated gauges print 99.4% and 99.7% and the entries they are of, as text', () => {
    const text = readableOf(html);
    for (const part of ['Cluster genes (19)', 'Other genes (27)', 'MIBiG BGC0002173', 'FunBGCs FBGC00466', '99.4%', '99.7%', '4 of 4 reference genes matched', 'gene order agreement 1.00 over 4 pairs', 'same species: Aspergillus fumigatus A1163', 'Same cluster', 'IPR002100', 'Transcription factor, MADS-box', 'deleted from InterPro', 'PTHR24287', 'GT']) assert.ok(text.includes(part), part);
  });

  it('every structure is an image drawn through the one helper, named, not draggable and inverted in the dark theme; each card is a link to its cluster\'s Chemical Structure view', () => {
    const images = find(html, (n) => n.tag === 'img');
    assert.deepStrictEqual(images.map((n) => n.attrs.alt), ['Structure of 21-β-H-hopane-3beta, 22-diol', 'Structure of compound 3', 'Structure of fumihopaside A']);
    for (const image of images) {
      assert.ok(image.attrs.src.startsWith('data:image/svg+xml;charset=utf-8,'), 'the whole markup is one data URL');
      assert.strictEqual(image.attrs.draggable, 'false');
      assert.ok(image.attrs.class.includes('dark:invert') && image.attrs.class.includes('dark:hue-rotate-180'));
    }
    const cards = find(html, (n) => n.tag === 'a' && /\/chemical-structure$/.test(n.attrs.href ?? ''));
    assert.strictEqual(cards.length, 3);
    assert.match(cards[0].attrs.href, /^#\/s\/cdf4737cb48d%2FSSB002279\.1\/BGC_001_SSB002279\.1\/chemical-structure$/);
    assert.ok(readableOf(html).includes('C30H52O2 444.40 Da') && readableOf(html).includes('curated: mibig'));
  });

  it('the three compounds each have their own colour and shape, named beside the cards and in every chart of section 7', () => {
    const legend = find(html, (n) => n.tag === 'ul' && n.attrs['aria-label'] === 'What the colour of a card says')[0];
    assert.deepStrictEqual(find(html, (n) => n.tag === 'li' && n.attrs.title === undefined && fullText(legend ?? n).includes('compound 3')).length > 0, true);
    const marks = find(html, (n) => n.tag === 'i' && /dv-mk-(circle|square|diamond)/.test(n.attrs.class ?? ''));
    assert.ok(marks.length > 60, `${marks.length} marks`);
    for (const shape of ['dv-mk-circle', 'dv-mk-square', 'dv-mk-diamond']) assert.ok(marks.some((m) => m.attrs.class.includes(shape)), shape);
  });

  it('the radar and the strips are named by their values; the table of ADMET-AI and the table of calls are tables with captions, column heads and row heads', () => {
    const radar = find(html, (n) => n.attrs?.role === 'img' && (n.attrs['aria-label'] ?? '').startsWith('Percentile among approved drugs.'));
    assert.strictEqual(radar.length, 1);
    assert.match(radar[0].attrs['aria-label'], /21-β-H-hopane-3beta, 22-diol: Mass \d+, LogP \d+, H donors \d+, H acceptors \d+, TPSA \d+, QED \d+, Stereo centres \d+/);
    const strips = find(html, (n) => n.attrs?.role === 'img' && (n.attrs.class ?? '').includes('grid-cols-[minmax(0,10.5rem)_3.5rem_minmax(0,1fr)_3.5rem]'));
    assert.strictEqual(strips.length, 24, 'one strip for each regression endpoint');
    const captions = find(html, (n) => n.tag === 'caption' && /ADMET-AI endpoints|Deep-PK classification endpoints/.test(n.children.map((c) => c.text ?? '').join('')));
    assert.strictEqual(captions.length, 2, 'the two fingerprints are tables with a caption');
    assert.deepStrictEqual(find(html, (n) => n.tag === 'th' && !n.attrs.scope).map((n) => fullText(n)), [], 'every th has its scope');
    assert.ok(find(html, (n) => n.tag === 'th' && n.attrs.scope === 'colgroup').length >= 10 && find(html, (n) => n.tag === 'th' && n.attrs.scope === 'row').length >= 10);
    assert.ok(readableOf(html).includes('REST service, not reproducible. upstream:deep-pk@'));
  });

  it('every rule the four sections cite is a link to the rules page, by its id', () => {
    const ids = find(html, (n) => n.tag === 'a' && /^#\/rules\?rule=/.test(n.attrs.href ?? '')).map((n) => n.attrs.href.split('=')[1]);
    for (const id of ['BA-11', 'BA-9', 'BA-22', 'BA-27', 'BA-14', 'BA-31', 'CJ-1', 'CS-9', 'CC-10']) assert.ok(ids.includes(id), id);
    assert.ok(!readableOf(html).includes('VX-5') && !readableOf(html).includes('RS-2'), 'a Starship that records neither track draws neither panel');
  });

  it('the Deep-PK strips draw no dashed break for these values, and name no strip as logarithmic', () => {
    const text = readableOf(html);
    assert.ok(!text.includes('past the end of the scale') && !text.includes('logarithmic scale'));
  });

  it('every link has a name, every figure a name', () => {
    for (const a of find(html, (n) => n.tag === 'a')) assert.ok(fullText(a).trim() !== '' || (a.attrs['aria-label'] ?? '') !== '', `a link with no name: ${a.attrs.href}`);
    assert.ok(!/text-\[(?:9|10|11)px\]/.test(html));
  });
});

describe('a Starship with no detected cluster draws none of sections 4 to 7 (T802)', () => {
  it('SSB000683.1 has three sections and three chips', async () => {
    const html = await page(FILE.records.typical);
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const titles = find(html, (n) => n.tag === 'h2').map((n) => fullText(n).trim());
    for (const absent of ['BGC Annotation', 'Chemical Structures', 'Chemical Classification', 'Bioactivities, Pharmacokinetics and ADMET']) assert.ok(!titles.includes(absent), absent);
    assert.deepStrictEqual(find(html, (n) => n.tag === 'a' && /^#s-/.test(n.attrs.href ?? '')).length, 3);
    assert.strictEqual(find(html, (n) => n.tag === 'img').length, 0);
  });
});

describe('the virulence axis and the self-resistance summary are drawn only from records the run holds, and the second only while its gate is open (T802)', () => {
  const derived = (gate) => {
    const record = clone(FILE.records.example);
    const supported = geneAnnotation(record, 'SSB002279.1_g00010');
    supported.virulence = { association: 'supported', association_level: 'E3', evidence_kinds: ['family'], predicted_virulence_role: 'MEROPS family S08', host_track: 'plant', evidence_ids: [], summary: '', rule_version: '1', method: 'funsuite-heuristic:virulence-axis' };
    supported.secretion_class = 'classical';
    geneAnnotation(record, 'SSB002279.1_g00030').virulence = { association: 'candidate', association_level: null, evidence_kinds: ['classifier'], host_track: 'plant', evidence_ids: [], summary: '', rule_version: '1', method: 'funsuite-heuristic:virulence-axis' };
    record.metadata.reconciliation.virulence = { status: 'assessed', host_context: 'plant', by_association: { supported: 1, candidate: 1 }, effector_candidates: 0, release_gate: { open: true } };
    for (const tag of ['SSB002279.1_g00160', 'SSB002279.1_g00170']) {
      geneAnnotation(record, tag).self_resistance = { candidate: true, busco_model: '1at4890', copies_total: 2, copies_outside_bgc: 1, in_core_extent: true, target_panel_status: 'no_match', evidence_ids: [], summary: '', rule_version: '1', method: 'funsuite-heuristic:two-allele-core-duplication' };
    }
    record.metadata.reconciliation.resistance = { status: 'assessed', candidate_genes: 2, bgcs_with_candidates: 1, release_gate: gate };
    return record;
  };

  it('with the gate closed the virulence axis is drawn and the self-resistance panel is not', async () => {
    const html = await page(derived({ state: 'closed', surfaced_as_prioritisation: false, missing_measurements: [], awaiting: ['approval'] }));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const panels = panelsOf(html, 'BGC Annotation');
    assert.ok(panels.includes('Virulence axis') && !panels.includes('Self resistance'), panels.join(' | '));
    const text = readableOf(html);
    for (const part of ['With a virulence claim', 'Supported', 'MEROPS family S08', '1 candidates not charted']) assert.ok(text.includes(part), part);
    assert.ok(!text.includes('host context Plant host'), 'the virulence panel does not repeat the host context of the head');
    assert.ok(!text.includes('resistant to') && !text.includes('mechanism of action') && !text.includes('resistance gene'), 'the wording rules of the track');
  });

  it('with the gate open the self-resistance panel is a summary of counts: figures and bars, no gene listed', async () => {
    const html = await page(derived({ state: 'open', surfaced_as_prioritisation: true, missing_measurements: [], awaiting: [] }));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.ok(panelsOf(html, 'BGC Annotation').includes('Self resistance'));
    const text = readableOf(html);
    for (const part of ['2 candidate genes', '1 of 1 clusters', '2 inside a core extent', 'The candidate genes, by role', 'By the copies of their marker outside every cluster', 'RS-2'.replace('RS-2', 'Rule RS-2')]) assert.ok(text.includes(part), part);
    const panel = find(html, (n) => n.tag === 'section' && fullText(n).trim().startsWith('Self resistance'))[0];
    assert.ok(panel !== undefined && !fullText(panel).includes('SSB002279.1_g00160'), 'a dashboard lists no gene of the track: the cluster\'s views do');
  });
});

describe('an older result and an element whose genes have families draw what they have (T802)', () => {
  it('no family names: the families are shown by their id and nothing is empty', async () => {
    const old = clone(FILE.records.example);
    delete old.metadata.reconciliation.family_names;
    const html = await page(old);
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.ok(readableOf(html).includes('IPR002100') && !readableOf(html).includes('Transcription factor, MADS-box'));
  });

  it('a gene with a catalytic family and a binding module is drawn under both classes', async () => {
    const record = clone(FILE.records.example);
    const annotation = geneAnnotation(record, 'SSB002279.1_g00180');
    annotation.protein_class = 'carbohydrate_active_enzyme';
    annotation.subclass = 'GH55';
    annotation.cazy_families = ['GH55', 'CBM50'];
    const html = await page(record);
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const text = readableOf(html);
    for (const part of ['Glycoside hydrolases', 'Carbohydrate-binding modules', 'GH55', 'CBM50', 'a gene with two classes is under both']) assert.ok(text.includes(part), part);
  });

  it('with no detected cluster the families of the genes are drawn in Gene Annotation and the chip list has no fourth section', async () => {
    const record = clone(FILE.records.example);
    record.genes_outside_bgcs = [...record.genes_outside_bgcs, ...record.bgcs[0].genes];
    record.bgcs[0].whole_sequence = { method: 'funsuite-heuristic:whole-starship-bgc', rule_version: '1', reason: 'derived for the test', input_from_step: 'gene_prediction', detectors_asked: [], detector_predictions: 0, start: 1, end: 93334, gene_count: 46 };
    const html = await page(record);
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const annotation = panelsOf(html, 'Gene Annotation');
    for (const title of ['Catalytic integrity', 'Precursor and tailoring enzymes', 'CAZymes', 'P450']) assert.ok(annotation.includes(title), title);
    assert.strictEqual(panelsOf(html, 'BGC Annotation'), null);
  });
});
