// T801: the Starship dashboard RENDERED (`components/dashboard/starship/*`, `components/dashboard/ElementMap.tsx`, `FilesMenu.tsx`), the way `dashboardParts.test.mjs` renders the parts: each component is loaded through
// Vite's own pipeline, drawn to HTML with `react-dom/server` and read back for what a person sees and a screen reader hears. The data are the REAL served datasets of SSB002279.1 (46 genes, one cluster) and
// SSB000683.1 (58 genes, no cluster) cut down by `tests/fixtures/web/starship_dashboard/make_records.py`. The panels must be the approved page's, in its order, with its numbers; an older result with none of
// the new blocks must draw the rest and no empty component; a part with nothing to say is not drawn at all.
import { describe, it, before, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { decode, emptyDashboardParts, find, fullText, readableOf as readable, startHarness } from './dashboardHarness.mjs';
import { starshipDashboardView } from '../utils/starshipDashboard.ts';
import { elementRows } from '../utils/starshipElement.ts';
import { finalFromResponse } from '../utils/finalOutputFiles.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const FILE = JSON.parse(fs.readFileSync(path.join(here, 'starshipDashboard.records.json'), 'utf-8'));
// the real virulence run of a Gene Prediction tree (SSB000003.1, host context `both`: T686's live run), for the head's host context (T813)
const VIRULENCE_RUN = JSON.parse(fs.readFileSync(path.join(here, 'virulence.records.json'), 'utf-8')).samples['SSB000003.1'].metadata.reconciliation.virulence;
const clone = (value) => JSON.parse(JSON.stringify(value));
/** What a person or a screen reader reads, one space between the parts. */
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
const viewOf = (record) => starshipDashboardView(record, elementRows(record.starship_summary_tsv)[0]?.record ?? null);
const LISTING = finalFromResponse({
  dir: 'h_final_output',
  files: [
    { name: 'SSB002279.1.json', role: 'json', size_bytes: 1200000 },
    { name: 'SSB002279.1.gbk', role: 'gbk', size_bytes: 400000 },
    { name: 'SSB002279.1.starship_summary.tsv', role: 'starship_summary', size_bytes: 3000 },
    { name: 'manifest.tsv', role: 'manifest', size_bytes: 900 },
  ],
});
const SAMPLE = 'cdf4737cb48d/SSB002279.1';

let harness;
before(async () => {
  harness = await startHarness();
  (await harness.load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
});
after(async () => {
  await harness?.close();
});

const page = (view, props = {}) => harness.render('components/dashboard/starship/StarshipDashboard.tsx', 'StarshipDashboard', { view, sampleId: SAMPLE, files: LISTING, ...props });
const titles = (html, tag) => find(html, (n) => n.tag === tag).map((n) => fullText(n).trim());
/** The headings of the panels (h3) of one section, in the order they are drawn. */
const panelsOf = (html, sectionHeading) => {
  const all = find(html, (n) => n.tag === 'h2' || n.tag === 'h3').map((n) => [n.tag, fullText(n).trim()]);
  const start = all.findIndex(([tag, text]) => tag === 'h2' && text === sectionHeading);
  const rest = all.slice(start + 1);
  const end = rest.findIndex(([tag]) => tag === 'h2');
  return rest.slice(0, end < 0 ? rest.length : end).map(([, text]) => text);
};

describe('the dashboard of SSB002279.1 (one cluster) has the panels of the approved page f2, in its order (T801)', () => {
  let html;
  before(async () => {
    html = await page(viewOf(FILE.records.example));
  });

  it('draws nothing empty, no placeholder and no bar of no size', () => {
    assert.deepStrictEqual(emptyDashboardParts(html), []);
  });

  it('the sections of these records are Gene Prediction, Gene Annotation, BGC Prediction and, since T802, BGC Annotation, with the chips of those four in the navigation (the records of this file hold no structure, class or profile of the cluster: sections 5 to 7 are the next file\'s)', () => {
    assert.deepStrictEqual(titles(html, 'h2').filter((t) => ['Gene Prediction', 'Gene Annotation', 'BGC Prediction', 'BGC Annotation', 'Chemical Structures', 'Element record'].includes(t)), ['Gene Prediction', 'Gene Annotation', 'BGC Prediction', 'BGC Annotation', 'Element record']);
    const nav = find(html, (n) => n.tag === 'nav' && n.attrs['aria-label'] === 'Sections of this dashboard')[0];
    assert.deepStrictEqual(findIn(nav, (n) => n.tag === 'a').length, 4);
  });

  it('the panels of each section are the page\'s, in order', () => {
    assert.deepStrictEqual(panelsOf(html, 'Gene Prediction'), ['Gene models, evidence and the final gene set', 'Starship machinery', 'How the kept gene models are supported']);
    assert.deepStrictEqual(panelsOf(html, 'Gene Annotation'), ['Role', 'Evidence level by role', 'Protein class', 'Localization', 'Where a product name comes from', 'Review flags', 'GO terms', 'Annotator coverage']);
    assert.deepStrictEqual(panelsOf(html, 'BGC Prediction'), ['What each detector called: BGC_001', 'The cluster']);
  });

  it('the heading figures of the three sections are the page\'s numbers', () => {
    const text = readableOf(html);
    for (const figure of ['46 genes kept', '54% of the element under a gene', '35 with an intact protein alignment', '8 weak gene models', '2 of 3 Starship machinery components intact']) assert.ok(text.includes(figure), figure);
    for (const figure of ['46 genes', '11 with an assigned role', '8 at level E1 or E2', '18 with a product name', '2 with an EC number', '5 regulation genes']) assert.ok(text.includes(figure), figure);
    assert.ok(text.includes('1 cluster detected'));
    assert.ok(!text.includes('transporters'), 'a figure no gene has a value for is not drawn');
  });

  it('every rule the page cites is a link to the rules page, by its id', () => {
    const ids = find(html, (n) => n.tag === 'a' && /^#\/rules\?rule=/.test(n.attrs.href ?? '')).map((n) => n.attrs.href.split('=')[1]);
    for (const id of ['GP-12', 'GP-18', 'BA-11', 'BA-5', 'BA-24', 'BA-29', 'BA-23']) assert.ok(ids.includes(id), id);
  });

  it('the head: the id as text (the page\'s heading is the app\'s), Starbase\'s fields, the organism, the taxon, the day and the one line of the degraded step', () => {
    const head = html.slice(0, html.indexOf('Sections of this dashboard'));
    const text = readableOf(head);
    for (const part of ['SSB002279.1', 'Family Prometheus', 'Navis navis06', 'Haplotype var41', 'Aspergillus fumigatus', 'CEA10-lr', 'taxon:746128', 'Eurotiales › Aspergillaceae › Aspergillus', 'Run of 6 Nov 2026', 'Gene Prediction: Degraded', 'Host-genome models (NCBI): Failed']) assert.ok(text.includes(part), part);
    assert.strictEqual(find(html, (n) => n.tag === 'h1').length, 0, 'the app owns the one h1 of a page');
    assert.strictEqual(find(html, (n) => n.attrs?.role === 'note').length, 1);
  });

  it('the element map: a labelled image for the genes, the captain, the Myb and the NLR as flags with their states in words, the cluster as a link to its own page', () => {
    const svgs = find(html, (n) => n.tag === 'svg' && (n.attrs['aria-label'] ?? '').startsWith('Genes of the element'));
    assert.deepStrictEqual(svgs.map((n) => n.attrs['aria-label']), ['Genes of the element, 0 to 93,334 bp']);
    assert.strictEqual(find(html, (n) => n.tag === 'polygon').length, 46);
    const flags = find(html, (n) => (n.tag === 'a' || n.tag === 'span') && (n.attrs.class ?? '').includes('dv-flag'));
    assert.deepStrictEqual(flags.map((n) => n.attrs.title), ['Captain prometheusFam, intact', 'NLR, intact', 'Myb, disrupted']);
    assert.ok(flags.every((n) => /^#\/s\/cdf4737cb48d%2FSSB002279\.1\/all\/genes\?gene=SSB002279\.1_g\d+$/.test(n.attrs.href)), 'a flag opens its gene in the Genes view');
    const bracket = find(html, (n) => n.tag === 'a' && (n.attrs['aria-label'] ?? '').startsWith('Cluster BGC_001'));
    assert.strictEqual(bracket.length, 1);
    assert.match(bracket[0].attrs.href, /^#\/s\/cdf4737cb48d%2FSSB002279\.1\/BGC_001_SSB002279\.1\//);
    assert.ok(readableOf(html).includes('Genes by role') && readableOf(html).includes('Unknown, conserved 27'));
  });

  it('the support figure is one image named by its figures, and its grid is a table whose every count is text', () => {
    const image = find(html, (n) => n.attrs?.role === 'img' && (n.attrs['aria-label'] ?? '').startsWith('46 kept genes, the weakest at the left'));
    assert.strictEqual(image.length, 1);
    assert.match(image[0].attrs['aria-label'], /8 weak, 36 not weak, 2 not assessed$/);
    const grid = find(html, (n) => n.tag === 'table' && fullText(n).includes('Kept genes by predictors agreeing'))[0];
    assert.ok(fullText(grid).includes('8 weak') === false);
    assert.strictEqual(findIn(grid, (n) => n.tag === 'th' && n.attrs.scope === 'col').length, 3);
    assert.ok(findIn(grid, (n) => n.tag === 'td' && (n.attrs.title ?? '').includes('1 predictor agreeing, intact protein alignments none: 8 genes, 8 of them weak')).length === 1);
  });

  it('the tools figure names every bar and prints every number; the evidence, the combination and the final gene set each stand behind a dashed rule, named (T815)', () => {
    const image = find(html, (n) => n.attrs?.role === 'img' && (n.attrs['aria-label'] ?? '').includes('geneML: 41 gene models proposed'));
    assert.strictEqual(image.length, 1);
    const label = decode(image[0].attrs['aria-label']);
    for (const part of [
      'MetaEuk: 68 predictions', 'miniprot: 79 candidate models', 'miniprot: an intact alignment supports 35 of the 46 kept genes', 'starfish (gene families): 3 family loci of the six Starship families',
      'Pfam domain scan: 31 domain loci', 'Relaxed rescue: 13 kept genes it adopted', 'Related-species projection: 2 projected models adopted', 'Family-domain choice: 2 kept genes it put in place',
      "Final gene set: 46 kept genes: 29 from TSEBRA's consensus",
    ]) assert.ok(label.includes(part), part);
    const groups = findIn(image[0], (n) => n.tag === 'div' && (n.attrs.class ?? '').includes('border-dashed'));
    assert.strictEqual(groups.length, 3, 'one rule before each of the three parts after the predictors');
    const text = readableOf(html);
    for (const part of ['Predictors', 'Evidence', 'Combination', 'Final gene set', 'final gene set', 'evidence models and loci']) assert.ok(text.includes(part), part);
  });

  it('the GO panel gives every term as text, and the cluster against the rest in its legend', () => {
    const text = readableOf(html);
    for (const part of ['GO:0006629', 'lipid metabolic process', 'Biological process: the 6 most frequent of 12', 'In the cluster', 'Elsewhere on the element', 'adjusted p below 0.05']) assert.ok(text.includes(part), part);
  });

  it('the element record lists the fields the file holds', () => {
    const record = find(html, (n) => n.tag === 'section' && (n.attrs['aria-labelledby'] ?? '') === 'element-record-heading')[0];
    assert.ok(record);
    assert.deepStrictEqual(findIn(record, (n) => n.tag === 'dt').map((n) => fullText(n)), ['StarshipID', 'Host assembly', 'Curation status', 'Evidence', 'Source dataset', 'Starbase release']);
  });

  it('every link has a name, every figure a name, and no text is set under 12.33 px', () => {
    for (const a of find(html, (n) => n.tag === 'a')) assert.ok(fullText(a).trim() !== '' || (a.attrs['aria-label'] ?? '') !== '', `a link with no name: ${a.attrs.href}`);
    assert.ok(!/text-\[(?:9|10|11)px\]|text-xs\/|text-\[0?\.[0-6]/.test(html));
  });
});

describe('the dashboard of SSB000683.1 (no detected cluster) has the panels of the approved page f3 (T801)', () => {
  let html;
  before(async () => {
    html = await page(viewOf(FILE.records.typical), { files: finalFromResponse({ dir: 'x', files: [] }) });
  });

  it('draws nothing empty, and no alert for a step that completed', () => {
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.strictEqual(find(html, (n) => n.attrs?.role === 'note').length, 0);
  });

  it('three sections, the third saying in one line that no detector called a cluster and which detectors ran', () => {
    assert.deepStrictEqual(panelsOf(html, 'Gene Prediction'), ['Gene models, evidence and the final gene set', 'Starship machinery', 'How the kept gene models are supported']);
    assert.deepStrictEqual(panelsOf(html, 'Gene Annotation'), ['Role', 'Evidence level by role', 'Protein class', 'Localization', 'Where a product name comes from', 'Review flags', 'GO terms', 'Annotator coverage']);
    assert.deepStrictEqual(panelsOf(html, 'BGC Prediction'), []);
    const text = readableOf(html);
    assert.ok(text.includes('0 clusters detected') && text.includes('No detector called a cluster on this element. Detectors that ran: antiSMASH, FunBGCeX, f-BGM, ICSBGC.'));
    assert.ok(text.includes('58 genes kept') && text.includes('61% of the element under a gene') && text.includes('5 of 7 Starship machinery components intact'));
    assert.ok(text.includes('58 genes') && text.includes('0 with an EC number') && text.includes('4 regulation genes'));
  });

  it('the map says "No cluster detected" and draws no bracket; its two captains are flagged', () => {
    const text = readableOf(html);
    assert.ok(text.includes('No cluster detected'));
    assert.strictEqual(find(html, (n) => n.tag === 'a' && (n.attrs['aria-label'] ?? '').startsWith('Cluster ')).length, 0);
    const flags = find(html, (n) => (n.attrs.class ?? '').includes('dv-flag')).map((n) => n.attrs.title);
    assert.strictEqual(flags.filter((t) => t.startsWith('Captain ')).length, 2);
    assert.strictEqual(flags.length, 7);
  });

  it('no Files menu where the listing holds no file', () => {
    assert.strictEqual(find(html, (n) => n.tag === 'button' && fullText(n).includes('Files')).length, 0);
  });
});

describe('a result written before the new blocks draws what it has (T801)', () => {
  it('no gene-support list, evidence counts, GO block or element summary: no support panel, no GO panel, no empty component, no record', async () => {
    const old = clone(FILE.records.example);
    delete old.metadata.gene_prediction.gene_support;
    for (const run of old.metadata.gene_prediction.predictors) delete run.evidence_models;
    delete old.metadata.reconciliation.go_terms;
    delete old.metadata.reconciliation.family_names;
    const html = await page(starshipDashboardView(old, null), { files: LISTING });
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.deepStrictEqual(panelsOf(html, 'Gene Prediction'), ['Gene models, evidence and the final gene set', 'Starship machinery']);
    assert.deepStrictEqual(panelsOf(html, 'Gene Annotation'), ['Role', 'Evidence level by role', 'Protein class', 'Localization', 'Where a product name comes from', 'Review flags', 'Annotator coverage']);
    const text = readableOf(html);
    assert.ok(text.includes('35 with an intact protein alignment'), "miniprot's own count");
    assert.ok(!text.includes('weak gene models'), 'null is never zero: the figure is not drawn');
    assert.ok(!text.includes('Element record'), 'the file is not read, so no record is drawn');
    assert.ok(!text.includes('Family Prometheus'));
  });

  it('a result with no gene summary draws the head, the map with its genes as outlines and the Gene Prediction section alone', async () => {
    const bare = clone(FILE.records.example);
    for (const bgc of bare.bgcs) {
      delete bgc.annotation;
      for (const gene of bgc.genes) delete gene.annotation;
    }
    for (const gene of bare.genes_outside_bgcs) delete gene.annotation;
    const html = await page(starshipDashboardView(bare, null));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
    assert.deepStrictEqual(titles(html, 'h2').filter((t) => ['Gene Prediction', 'Gene Annotation', 'BGC Prediction'].includes(t)), ['Gene Prediction', 'BGC Prediction']);
    assert.ok(!readableOf(html).includes('Genes by role'), 'no role is recorded, so the legend is not drawn');
  });
});

// T813 (the user's answer of 2026-11-20: "do the item 2 tooltip"): the host context of the run is a fact of the head, drawn for the undeclared default too, with the tools left out for want of a declared host
// as a tooltip. The two Starship records of this file hold no virulence run (no Starship result on disk of the version of T801 records one), so the real run of SSB000003.1 is put on SSB002279.1's metadata.
describe('the host context is a fact of the Starship\'s head, with its tooltip (T813)', () => {
  const hostOf = (html) => find(html, (n) => n.attrs?.['data-testid'] === 'host-context');
  const withRun = (patch = (run) => run) => {
    const record = clone(FILE.records.example);
    record.metadata.reconciliation.virulence = patch(clone(VIRULENCE_RUN));
    return record;
  };

  it('a result that records no virulence run draws none (the two records of this file), never "not declared"', async () => {
    for (const record of [FILE.records.example, FILE.records.typical]) {
      const html = await page(viewOf(record));
      assert.strictEqual(hostOf(html).length, 0);
      assert.ok(!/Not declared|Host context/.test(readableOf(html)));
    }
  });

  it('the real run (host context both): the value in the head, beside the day of the run, and the reason the report records for the family track', async () => {
    const html = await page(viewOf(withRun()));
    const [host, ...more] = hostOf(html);
    assert.strictEqual(more.length, 0);
    assert.strictEqual(host.attrs['data-host'], 'both');
    assert.strictEqual(fullText(host).replace(/\s+/g, ' ').trim(), 'Host context Both plant and animal hosts');
    const head = html.slice(0, html.indexOf('Sections of this dashboard'));
    const facts = find(head, (n) => n.tag === 'p' && fullText(n).includes('Run of '))[0];
    assert.match(fullText(facts).replace(/\s+/g, ' '), /Run of \d+ \w+ \d{4} Host context Both plant and animal hosts$/);
    const lines = decode(host.attrs.title).split('\n');
    const reason = VIRULENCE_RUN.not_run.find((entry) => entry.annotator === 'virulence_families').reasons[0];
    assert.ok(lines.includes(`virulence_families: Not requested — ${reason}`));
    assert.ok(lines.includes(VIRULENCE_RUN.release_gate.note), 'the closed release gate of the virulence axis, in the report\'s words');
    assert.match(lines.at(-1), /^Plant and animal hosts are different tracks\./);
    const description = find(html, (n) => n.attrs?.id === host.attrs['aria-describedby'])[0];
    assert.ok((description.attrs.class ?? '').split(' ').includes('sr-only'));
    assert.deepStrictEqual(emptyDashboardParts(html), []);
  });

  it('DERIVED: an undeclared host is "Not declared (default)", and EffectorP and FunVFPred say why they were not requested', async () => {
    const how = 'host context undeclared (funsuite bgc-annotate --host-context {plant,animal,both,unknown})';
    const html = await page(
      viewOf(
        withRun((run) => {
          run.host_context = 'unknown';
          run.not_run = ['effector_predict', 'funvfpred'].map((annotator) => ({ annotator, state: 'not_requested', reasons: [how] }));
          return run;
        }),
      ),
    );
    const [host] = hostOf(html);
    assert.strictEqual(fullText(host).replace(/\s+/g, ' ').trim(), 'Host context Not declared (default)');
    const lines = decode(host.attrs.title).split('\n');
    assert.ok(lines.includes(`effector_predict: Not requested — ${how}`) && lines.includes(`funvfpred: Not requested — ${how}`));
  });
});

describe('the Files menu (T801)', () => {
  const render = (props) => harness.render('components/dashboard/FilesMenu.tsx', 'FilesMenu', props);

  it('is a button that names the menu it opens; closed, it lists nothing', async () => {
    const html = await render({ sampleId: SAMPLE, view: LISTING });
    const button = find(html, (n) => n.tag === 'button')[0];
    assert.strictEqual(button.attrs['aria-expanded'], 'false');
    assert.ok(button.attrs['aria-controls']);
    assert.strictEqual(find(html, (n) => n.tag === 'a').length, 0);
  });

  it('open, lists a download link for each file the server listed, with its size, in the order of the final output', async () => {
    const html = await render({ sampleId: SAMPLE, view: LISTING, initiallyOpen: true });
    const links = find(html, (n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((n) => fullText(n)), ['Merged report (JSON) 1.1 MiB', 'Whole sequence (GenBank) 390.6 KiB', 'Starship summary (TSV) 2.9 KiB', 'Manifest (TSV) 900 bytes']);
    assert.ok(links.every((n) => n.attrs.download !== undefined && n.attrs.href.replace(/&amp;/g, '&').startsWith('/api/results/final-output?sample=cdf4737cb48d%2FSSB002279.1&file=')));
  });

  it('is drawn for no listing: loading, refused, a dataset opened from a file', async () => {
    assert.strictEqual(await render({ sampleId: SAMPLE, view: { state: 'loading', note: 'x' } }), '');
    assert.strictEqual(await render({ sampleId: SAMPLE, view: { state: 'error', note: 'x' } }), '');
    assert.strictEqual(await render({ sampleId: null, view: LISTING }), '');
  });
});
