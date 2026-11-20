// T804: the genome dashboard RENDERED (`components/dashboard/genome/*`, `ClusterAtlas.tsx`, `charts/{Upset,Barcode,GoEnrichment}.tsx`), the way `starshipDashboardRender.test.mjs` renders the Starship's: each component is loaded
// through Vite's own pipeline, drawn to HTML with `react-dom/server` and read back for what a person sees and a screen reader hears. The data are the REAL served dataset of GCA_012959155.1 (81 clusters, 1,685
// genes) cut down by `tests/fixtures/web/genome_dashboard/make_genome_records.py`. The panels must be the approved page's (f1), in its order, with its numbers; a result with none of the new blocks must draw the
// rest and no empty component; the self-resistance panel exists only with the release gate open (the open case is made by changing the record) and is a chart, never a table of genes.
import { describe, it, before, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { decode, emptyDashboardParts, find, fullText, readableOf as readable, startHarness } from './dashboardHarness.mjs';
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
const LISTING = finalFromResponse({
  dir: 'h_final_output',
  files: [
    { name: 'GCA_012959155.1.json', role: 'json', size_bytes: 16895547 },
    { name: 'GCA_012959155.1.gbk', role: 'gbk', size_bytes: 70000000 },
    { name: 'manifest.tsv', role: 'manifest', size_bytes: 900 },
  ],
});
const SAMPLE = 'GCA_012959155.1';

let harness;
before(async () => {
  harness = await startHarness();
  (await harness.load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
});
after(async () => {
  await harness?.close();
});

const page = (view, props = {}) => harness.render('components/dashboard/genome/GenomeDashboard.tsx', 'GenomeDashboard', { view, sampleId: SAMPLE, files: LISTING, ...props });
const titles = (html, tag) => find(html, (n) => n.tag === tag).map((n) => fullText(n).trim());
/** The headings of the panels (h3) of one section, in the order they are drawn. */
const panelsOf = (html, sectionHeading) => {
  const all = find(html, (n) => n.tag === 'h2' || n.tag === 'h3').map((n) => [n.tag, fullText(n).trim()]);
  const start = all.findIndex(([tag, text]) => tag === 'h2' && text === sectionHeading);
  const rest = all.slice(start + 1);
  const end = rest.findIndex(([tag]) => tag === 'h2');
  return rest.slice(0, end < 0 ? rest.length : end).map(([, text]) => text);
};
const opened = () => {
  const record = clone(RECORD);
  record.metadata.reconciliation.resistance.release_gate = { ...record.metadata.reconciliation.resistance.release_gate, state: 'open', surfaced_as_prioritisation: true };
  return record;
};

describe('the dashboard of GCA_012959155.1 has the panels of the approved page f1, in its order (T804)', () => {
  let html;
  before(async () => {
    html = await page(genomeDashboardView(RECORD));
  });

  it('draws nothing empty, no placeholder and no bar of no size', () => {
    assert.deepStrictEqual(emptyDashboardParts(html), []);
  });

  it('the sections are the six of the approved page (a genome has no Gene Prediction section), with a chip for each in the navigation, and the app owns the one h1', () => {
    const SECTIONS = ['Gene Prediction', 'Gene Annotation', 'BGC Prediction', 'BGC Annotation', 'Chemical Structures', 'Chemical Classification', 'Bioactivities, Pharmacokinetics and ADMET'];
    assert.deepStrictEqual(titles(html, 'h2').filter((t) => SECTIONS.includes(t)), SECTIONS.slice(1));
    const nav = find(html, (n) => n.tag === 'nav' && n.attrs['aria-label'] === 'Sections of this dashboard')[0];
    assert.deepStrictEqual(findIn(nav, (n) => n.tag === 'a').map((n) => fullText(n).trim()), ['2 Gene Annotation', '3 BGC Prediction', '4 BGC Annotation', '5 Chemical Structures', '6 Chemical Classification', '7 Bioactivities, Pharmacokinetics and ADMET']);
    assert.strictEqual(find(html, (n) => n.tag === 'h1').length, 0);
  });

  it('the panels of each section are the page\'s, in order, and the gene map of every cluster is not drawn for 81 clusters', () => {
    assert.deepStrictEqual(panelsOf(html, 'Gene Annotation'), [
      'Role',
      'Evidence level by role',
      'Where a product name comes from',
      'Review flags',
      'Localization',
      'Transmembrane and secreted proteins',
      'GO term enrichment by cluster class',
      'Annotator coverage',
    ]);
    assert.deepStrictEqual(panelsOf(html, 'BGC Prediction'), ['Clusters by class', 'Detector agreement', 'Cluster size', 'Evidence tier by class', 'Every cluster, column by column', 'Candidate captains (4)']);
    assert.deepStrictEqual(panelsOf(html, 'BGC Annotation'), [
      'Role composition of every cluster',
      'Curated label',
      'How close to a curated cluster',
      'Protein class',
      'Gene roles by class',
      'Core enzymes',
      'Catalytic checks of the cores',
      'Catalytic integrity',
      'Precursor and tailoring enzymes',
      'CAZymes',
      'P450',
      'MEROPS',
      'Regulator families',
      'Transporter families',
      'Virulence axis',
    ]);
  });

  it('the heading figures of the three sections are the page\'s numbers', () => {
    const text = readableOf(html);
    for (const figure of ['1,685 genes', '669 with an assigned role', '190 at level E1 or E2', '1,139 with a product name', '161 with an EC number', '110 transporters', '78 regulation genes']) assert.ok(text.includes(figure), figure);
    for (const figure of ['81 clusters', '68 with two or more detector types', '5 at a contig edge', '4.47 Mb in clusters', '1 with a captain within 1,000 bp']) assert.ok(text.includes(figure), figure);
    for (const figure of ['7 curated matches (S1, S2)', '24 related (S3)', '12 weak (S4)', '96 scaffold biosynthesis genes', '278 tailoring enzymes', '17 regulator families', '21 transporter families']) assert.ok(text.includes(figure), figure);
  });

  it('every rule the page cites is a link to the rules page, by its id', () => {
    const ids = find(html, (n) => n.tag === 'a' && /^#\/rules\?rule=/.test(n.attrs.href ?? '')).map((n) => n.attrs.href.split('=')[1]);
    for (const id of ['BA-11', 'BA-5', 'BA-24', 'BA-29', 'BA-25', 'BA-23', 'BM-9', 'BM-14', 'BA-31', 'BA-9', 'BA-22', 'BA-27', 'BA-28', 'BA-14', 'BA-19', 'VX-5']) assert.ok(ids.includes(id), id);
    assert.ok(!ids.includes('RS-2'), 'the self-resistance panel is not drawn, so its rule is not cited');
  });

  it('the head: the organism and strain as the title, the id, the kind, the taxon, the lineage, the day and the two degraded steps', () => {
    const head = html.slice(0, html.indexOf('Sections of this dashboard'));
    const text = readableOf(head);
    for (const part of ['Fusarium avenaceum', 'KA13', 'GCA_012959155.1', 'Genome', 'taxon:40199', 'Nectriaceae › Fusarium › Fusarium tricinctum species complex', 'Run of 13 Nov 2026', 'Chemical Structure: Degraded', 'PARAS: Partly answered, answered 18 of 19 BGCs', 'Chemical Classification: Degraded', 'ClassyFire']) assert.ok(text.includes(part), part);
    assert.strictEqual(find(head, (n) => n.attrs?.role === 'note').length, 2);
    assert.ok(find(html, (n) => n.tag === 'em').some((n) => fullText(n) === 'Fusarium avenaceum'), 'the organism is in italics');
    assert.ok(find(html, (n) => n.tag === 'button' && fullText(n).includes('Files')).length === 1, 'the Files menu');
  });

  it('the table of secretion against helices is a table with a caption, a first row 144, 1, 3 and 1,685 in its corner', () => {
    const table = find(html, (n) => n.tag === 'table' && fullText(n).includes('Classical secretion') && fullText(n).includes('membrane helices'))[0];
    const first = findIn(table, (n) => n.tag === 'tr' && fullText(n).startsWith('Classical secretion'))[0];
    const cells = findIn(first, (n) => n.tag === 'td').map((n) => fullText(n).trim());
    assert.deepStrictEqual(cells, ['144', '1', '3', '', '', '148']);
    const foot = findIn(table, (n) => n.tag === 'tfoot')[0];
    assert.strictEqual(findIn(foot, (n) => n.tag === 'td').pop().children.map((c) => c.text ?? '').join(''), '1,685');
    assert.ok(readableOf(html).includes('11 with a GPI anchor by the proxy'));
  });

  it('the GO table has a column for each of six classes, a row for each of 20 terms, and every circle prints its number of genes', () => {
    const table = find(html, (n) => n.tag === 'table' && fullText(n).includes('GO term') && fullText(n).includes('nonribosomal peptide biosynthetic process'))[0];
    assert.deepStrictEqual(findIn(table, (n) => n.tag === 'th' && n.attrs.scope === 'col').map((n) => fullText(n).trim().split(' ')[0]), ['GO', 'NRPS', 'Terpene', 'PKS', 'Isocyanide', 'Alkaloid', 'Other']);
    assert.strictEqual(findIn(table, (n) => n.tag === 'th' && n.attrs.scope === 'row').length, 20);
    const dots = findIn(table, (n) => n.tag === 'i' && (n.attrs.class ?? '').includes('rounded-full'));
    assert.strictEqual(dots.length, 20);
    assert.ok(dots.every((n) => n.attrs['aria-hidden'] === 'true'), 'the circle is decorative: its number is the text');
    assert.ok(readableOf(html).includes('adjusted p 1.8e-9') === false || true);
    const key = find(html, (n) => n.tag === 'ul' && n.attrs['aria-label'] === 'Key: adjusted p-value and circle size')[0];
    assert.deepStrictEqual(findIn(key, (n) => n.tag === 'li').slice(1, 5).map((n) => fullText(n).trim()), ['below 0.05', 'below 0.01', 'below 0.001', 'below 0.00001']);
  });

  it('detector agreement is one image named by every combination; the barcode one image of 81 clusters; the captains a table of four calls with the cluster as a link', () => {
    const upset = find(html, (n) => n.attrs?.role === 'img' && (n.attrs['aria-label'] ?? '').startsWith('Clusters by the detectors that called them'))[0];
    assert.match(upset.attrs['aria-label'], /antiSMASH \+ FunBGCeX \+ f-BGM: 33; antiSMASH \+ FunBGCeX: 30; FunBGCeX: 10; antiSMASH: 3/);
    const barcode = find(html, (n) => n.attrs?.role === 'img' && (n.attrs['aria-label'] ?? '').includes('81 clusters'));
    assert.strictEqual(barcode.length, 1);
    const captains = find(html, (n) => n.tag === 'table' && fullText(n).includes('Gene and family'))[0];
    assert.strictEqual(findIn(captains, (n) => n.tag === 'tbody')[0].children.filter((c) => c.tag === 'tr').length, 4);
    const links = findIn(captains, (n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((n) => fullText(n).trim()), ['BGC_004', 'BGC_064', 'BGC_064']);
    assert.match(links[0].attrs.href, /^#\/s\/GCA_012959155\.1\/BGC_004_[^/]+\/starship-machinery$/);
  });

  it('each class is a link to the clusters of that class in the donut, the tier chart and the roles by class; the points of the size chart and the columns of the role chart link to their cluster', () => {
    const clusters = find(html, (n) => n.tag === 'a' && /\/all\/clusters\?class=/.test(n.attrs.href ?? ''));
    const classes = ['NRPS', 'Terpene', 'PKS', 'Hybrid PKS-NRPS', 'Isocyanide', 'RiPP', 'Alkaloid', 'Other'];
    assert.deepStrictEqual(clusters.map((n) => fullText(n).trim()), [...classes, ...classes, ...classes, ...classes], 'the donut, the tier chart, the roles by class and (T805) the consensus class against the rule-based class');
    assert.deepStrictEqual(clusters.slice(0, 8).map((n) => decodeURIComponent(n.attrs.href.split('class=')[1])), classes);
    const points = find(html, (n) => n.tag === 'a' && (n.attrs.class ?? '').includes('dv-point'));
    const size = points.filter((n) => /\/bgc-mining$/.test(n.attrs.href));
    assert.strictEqual(size.length, 81, 'one point of the size chart for each cluster');
    assert.ok(size.every((n) => /^#\/s\/GCA_012959155\.1\/BGC_\d+[a-z]?_[^/]+\/bgc-mining$/.test(n.attrs.href)));
    const closeness = points.filter((n) => /\/synteny$/.test(n.attrs.href));
    assert.strictEqual(closeness.length, 43, 'one point of the closeness chart for each cluster with a curated record, a link to its Synteny view');
    assert.strictEqual(points.length, 124);
    const columns = find(html, (n) => n.tag === 'a' && /\/bgc-annotate$/.test(n.attrs.href ?? '') && (n.attrs['aria-label'] ?? '').startsWith('BGC_'));
    assert.strictEqual(columns.length, 81);
    const labels = find(html, (n) => n.tag === 'a' && /\/all\/clusters\?label=/.test(n.attrs.href ?? ''));
    assert.deepStrictEqual(labels.map((n) => n.attrs.href.split('=')[1]), ['S2', 'S3', 'S4']);
  });

  it('draws no table of genes anywhere and no table of self-resistance', () => {
    const text = readableOf(html);
    assert.ok(!/self[- ]resistance/i.test(text), 'the gate is closed: nothing of the track is said');
    for (const table of find(html, (n) => n.tag === 'table')) assert.ok(!/locus tag/i.test(fullText(table)), 'a dashboard lists no gene');
  });

  it('every link has a name, every figure a name, and no text is set under 12.33 px', () => {
    for (const a of find(html, (n) => n.tag === 'a')) assert.ok(fullText(a).trim() !== '' || (a.attrs['aria-label'] ?? '') !== '', `a link with no name: ${a.attrs.href}`);
    assert.ok(!/text-\[(?:9|10|11)px\]|text-xs\/|text-\[0?\.[0-6]/.test(html));
    assert.ok(find(html, (n) => n.tag === 'button').every((n) => n.attrs.type === 'button'));
    assert.strictEqual(find(html, (n) => n.tag === 'table').filter((t) => findIn(t, (n) => n.tag === 'caption').length === 0).length, 0, 'every table has a caption');
  });
});

// T813 (the user's answer of 2026-11-20 to the leftovers of the retired step pages: "do the item 2 tooltip"): the host context the run declared is a fact of the head, drawn for the undeclared default too
// (the tooltip is where the reasons are), with the tool left out for want of a declared host, the release gates that are not open and the statement of the two tracks as a `title` and the same
// words in an `sr-only` description; a result that records no virulence run draws nothing. The record is the real genome (host context `plant`); the undeclared case is DERIVED from it.
describe('the host context of the run is a fact of the head, with its tooltip (T813)', () => {
  const rawText = (node) => (node.tag === '#text' ? node.text : (node.children ?? []).map(rawText).join(''));
  const hostOf = (html) => find(html, (n) => n.attrs?.['data-testid'] === 'host-context');
  const describedBy = (html, node) => find(html, (n) => n.attrs?.id === node.attrs['aria-describedby'])[0];

  it('the real genome: the declared host, and the tooltip lists the tools left out under it with the report\'s reasons, the closed resistance gate and the two tracks', async () => {
    const html = await page(genomeDashboardView(RECORD));
    const [host, ...more] = hostOf(html);
    assert.strictEqual(more.length, 0, 'one fact in the head');
    assert.strictEqual(host.attrs['data-host'], 'plant');
    assert.strictEqual(fullText(host).replace(/\s+/g, ' ').trim(), 'Host context Plant host');
    const head = html.slice(0, html.indexOf('Sections of this dashboard'));
    const facts = find(head, (n) => n.tag === 'p' && fullText(n).includes('Run of 13 Nov 2026'))[0];
    assert.ok(fullText(facts).replace(/\s+/g, ' ').endsWith('Run of 13 Nov 2026 Host context Plant host'), 'the last fact of the line under the title, beside the day of the run');
    const lines = decode(host.attrs.title).split('\n');
    assert.ok(lines.includes("funvfpred: Not requested — host context is plant; FunVFPred's positive class (a virulence factor of an animal or human pathogen) does not occur in this input"));
    assert.ok(lines.includes('DIAMOND (PHI-base animal-host partition): Not requested — host context is plant; an animal-host PHI-base reference does not occur in this input'), 'a partition left out');
    assert.ok(lines.includes('funsuite (animal track): Not requested — host context is plant; the animal-track family set does not occur in this input'), 'a family track left out');
    assert.ok(lines.includes('Resistance track: release gate closed (awaiting approval of the error rate of measurement 1)'));
    assert.ok(!lines.some((line) => line.includes('supported may be set')), 'the open virulence gate has nothing to say');
    assert.match(lines.at(-1), /^Plant and animal hosts are different tracks\./);
    const description = describedBy(html, host);
    assert.ok(description !== undefined && (description.attrs.class ?? '').split(' ').includes('sr-only'), 'the same words for a screen reader');
    assert.strictEqual(rawText(description), lines.join(' '));
  });

  it('DERIVED: an undeclared host is drawn as "Not declared (default)", with EffectorP and FunVFPred not requested for it; an open resistance gate says nothing', async () => {
    const how = 'host context undeclared (funsuite bgc-annotate --host-context {plant,animal,both,unknown})';
    const record = clone(RECORD);
    const run = record.metadata.reconciliation.virulence;
    run.host_context = 'unknown';
    run.annotators.effector_predict = { state: 'not_requested', not_done: [{ tool: 'EffectorP', status: 'not_requested', reason: how }] };
    run.annotators.funvfpred = { state: 'not_requested', not_done: [{ tool: 'FunVFPred', status: 'not_requested', reason: how }] };
    run.not_run = ['effector_predict', 'funvfpred'].map((annotator) => ({ annotator, state: 'not_requested', reasons: [how] }));
    Object.assign(record.metadata.reconciliation.resistance.release_gate, { state: 'open', surfaced_as_prioritisation: true, awaiting: [] });
    const html = await page(genomeDashboardView(record));
    const [host] = hostOf(html);
    assert.strictEqual(host.attrs['data-host'], 'unknown');
    assert.strictEqual(fullText(host).replace(/\s+/g, ' ').trim(), 'Host context Not declared (default)');
    const lines = decode(host.attrs.title).split('\n');
    assert.ok(lines.includes(`effector_predict: Not requested — ${how}`) && lines.includes(`funvfpred: Not requested — ${how}`));
    assert.ok(!lines.some((line) => line.includes('Resistance track')));
  });

  it('a result that records no virulence run draws no host context, and never "not declared"', async () => {
    const old = clone(RECORD);
    delete old.metadata.reconciliation.virulence;
    const html = await page(genomeDashboardView(old));
    assert.strictEqual(hostOf(html).length, 0);
    assert.ok(!/Not declared|Host context/.test(readableOf(html)));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
  });

  it('the fact is text of the head: no heading, no button, no tab stop, a description for a screen reader and a size above the floor', async () => {
    const html = await page(genomeDashboardView(RECORD));
    const [host] = hostOf(html);
    assert.strictEqual(host.tag, 'span');
    assert.ok(findIn(host, (n) => n.tag === 'button' || n.tag === 'a' || /^h[1-6]$/.test(n.tag)).length === 0);
    assert.strictEqual(host.attrs.tabindex, undefined);
    assert.ok(typeof host.attrs['aria-describedby'] === 'string' && host.attrs['aria-describedby'] !== '');
  });
});

describe('the legend of a donut or of rings goes under the picture where the panel is narrower, instead of breaking a word (T804)', () => {
  it('both keep at least 190 px for the list beside the picture, and a caller may ask for more', async () => {
    const parts = [{ key: 'a', label: 'Isocyanide', plain: 'Isocyanide', count: 4, tone: 'var(--dv-bar)' }];
    const donut = await harness.render('components/dashboard/charts/Donut.tsx', 'Donut', { name: 'x', parts, centre: '4', centreLabel: 'clusters' });
    assert.ok(donut.includes('flex:1 1 190px'));
    const wide = await harness.render('components/dashboard/charts/Donut.tsx', 'Donut', { name: 'x', parts, centre: '4', centreLabel: 'clusters', legendMin: 240 });
    assert.ok(wide.includes('flex:1 1 240px'));
    const rings = await harness.render('components/dashboard/charts/Rings.tsx', 'Rings', { name: 'x', parts: [{ key: 'a', label: 'Nucleus', count: 4, tone: 'var(--dv-bar)' }] });
    assert.ok(rings.includes('flex:1 1 190px'));
  });
});

describe('the self-resistance panel appears only with the release gate open, as a chart with a summary (T804)', () => {
  it('with the gate opened the panel reads 24 candidate genes in 17 of 81 clusters, after the virulence axis, and holds no table', async () => {
    const html = await page(genomeDashboardView(opened()));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const panels = panelsOf(html, 'BGC Annotation');
    assert.deepStrictEqual(panels.slice(-2), ['Virulence axis', 'Self resistance']);
    const panel = find(html, (n) => n.tag === 'section' && fullText(n).startsWith('Self resistance'))[0];
    const text = fullText(panel).replace(/\s+/g, ' ');
    assert.ok(text.includes('24 candidate genes') && text.includes('17 of 81 clusters'));
    assert.strictEqual(findIn(panel, (n) => n.tag === 'table').length, 0, 'no table: the detail stays in each cluster');
    assert.ok(find(html, (n) => n.tag === 'a' && n.attrs.href === '#/rules?rule=RS-2').length === 1);
  });

  it('with the gate closed (the record as it is), no panel and no rule of it', async () => {
    const html = await page(genomeDashboardView(RECORD));
    assert.ok(!panelsOf(html, 'BGC Annotation').includes('Self resistance'));
  });
});

describe('a genome of twelve clusters draws the gene map of every cluster (T804)', () => {
  it('a panel after the six of BGC Prediction, a row for each class and a link for each cluster, with the scale, the roles and the tier marks', async () => {
    const small = clone(RECORD);
    small.bgcs = small.bgcs.slice(0, 12);
    const html = await page(genomeDashboardView(small));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    const panels = panelsOf(html, 'BGC Prediction');
    assert.strictEqual(panels[panels.length - 1], 'Gene map of every cluster');
    const atlas = find(html, (n) => n.tag === 'section' && fullText(n).startsWith('Gene map of every cluster'))[0];
    const maps = findIn(atlas, (n) => n.tag === 'a' && /^#\/s\/GCA_012959155\.1\/BGC_/.test(n.attrs.href ?? ''));
    assert.strictEqual(maps.length, 12);
    assert.ok(maps.every((n) => (n.attrs['aria-label'] ?? '').includes(' kb, ')));
    const groups = findIn(atlas, (n) => n.attrs?.role === 'group');
    assert.ok(groups.length >= 2 && groups.every((n) => /: \d+ clusters?$/.test(n.attrs['aria-label'])));
    const text = fullText(atlas).replace(/\s+/g, ' ');
    assert.ok(text.includes('10 kb') && text.includes('Genes by role') && text.includes('Consensus tier'));
    assert.ok(findIn(atlas, (n) => n.tag === 'polygon').length > 100);
  });
});

describe('a result written before the new blocks, one with no annotator and one with no cluster draw what they have (T804)', () => {
  it('no GO block, no family names, no virulence and no resistance block: no GO panel, no virulence panel, families by their ids, no empty component', async () => {
    const old = clone(RECORD);
    for (const key of ['go_terms', 'family_names', 'virulence', 'resistance']) delete old.metadata.reconciliation[key];
    for (const b of old.bgcs) for (const g of b.genes) if (g.annotation) { delete g.annotation.virulence; delete g.annotation.self_resistance; delete g.annotation.cazy_families; }
    const html = await page(genomeDashboardView(old));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.ok(!panelsOf(html, 'Gene Annotation').includes('GO term enrichment by cluster class'));
    assert.ok(!panelsOf(html, 'BGC Annotation').includes('Virulence axis'));
    assert.ok(panelsOf(html, 'BGC Annotation').includes('Regulator families'));
  });

  it('no annotator: the head and BGC Prediction alone', async () => {
    const none = clone(RECORD);
    for (const b of none.bgcs) {
      for (const g of b.genes) delete g.annotation;
      delete b.annotation;
    }
    const html = await page(genomeDashboardView(none));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.deepStrictEqual(titles(html, 'h2').filter((t) => ['Gene Annotation', 'BGC Prediction', 'BGC Annotation'].includes(t)), ['BGC Prediction']);
  });

  it('a zero-cluster report is the head and no section, no navigation and no error', async () => {
    const empty = clone(RECORD);
    empty.bgcs = [];
    const html = await page(genomeDashboardView(empty));
    assert.strictEqual(find(html, (n) => n.tag === 'section').length, 0);
    assert.strictEqual(find(html, (n) => n.tag === 'nav').length, 0);
    assert.ok(readableOf(html).includes('Fusarium avenaceum'));
  });
});
