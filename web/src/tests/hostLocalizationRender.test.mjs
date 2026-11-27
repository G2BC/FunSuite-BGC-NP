// T831: where a secreted protein would go once it is INSIDE A PLANT CELL (the LOCALIZER annotator `host_localization`), RENDERED (Vite's own `ssrLoadModule` and `react-dom/server`, as
// `virulenceRender.test.mjs` does), and what a person would read on the page.
//
// THE RECORDS ARE BUILT BY HAND from the data contract (`hostLocalization.records.mjs` says so and why): no kept results tree carries this field yet, because LOCALIZER runs only under a
// declared plant host and the kept runs declared none. Every value is what the producer writes (`bgc_annotate/host_localization_block.py`), and the evidence rows below are the shape
// `bgc_annotate/host_localization.py` `call_row` writes.
//
// What it pins: every label says whose cell it is about (a PLANT compartment), so no reader takes a call here for the fungal cell's localization, which the same table draws from its own
// fields (T481); a gene LOCALIZER called a compartment for is a cell, one it was asked about and called nothing for and one it was not asked about are the drawer's (a result and a refusal,
// told apart); a gene or a cluster with no block draws nothing at all; the nucleus is drawn with its motifs and NO probability, never 0; and the dashboards' panel is counts only.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import * as record from '../utils/annotationRecord.ts';
import * as dashboard from '../utils/bgcAnnotationDashboard.ts';
import { captainWords } from '../utils/captainOrientation.ts';
import { ASKED_NONE_CALLED, CHLOROPLAST_AND_NUCLEUS, CLUSTER_BLOCK, MITOCHONDRION, NOT_ASKED, clusterOf } from './hostLocalization.records.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webRoot, '..');

/** A row of the kind `host_localization.py` `call_row` writes, for the gene's evidence section. */
const callRow = (locusTag, evidenceId, compartment, probability, window) => ({
  bgc_id: null,
  locus_tag: locusTag,
  protein_id: null,
  bgc_ids: ['BGC_001'],
  evidence_id: evidenceId,
  seq_key: 'f'.repeat(64),
  annotator: 'host_localization',
  tool: 'LOCALIZER',
  tool_version: '1.0.5',
  db_name: 'LOCALIZER transit-peptide models',
  db_version: '1.0.5 (commit f9ed4cb606)',
  method: 'upstream:localizer@1.0.5',
  feature_type: 'host_localization_prediction',
  feature_id: compartment,
  feature_label: `${compartment === 'nucleus' ? 'nuclear localization signal' : `${compartment === 'chloroplast' ? 'chloroplast' : 'mitochondrial'} transit peptide`} (in the plant cell)`,
  q_start: window?.[0] ?? null,
  q_end: window?.[1] ?? null,
  score: probability,
  score_kind: probability === null ? null : 'probability',
  evalue: null,
  identity: null,
  q_coverage: null,
  t_coverage: null,
  evidence_class: 'ml_prediction',
  level_hint: 'E4',
  qualifiers: { polarity: 'positive', track: 'plant', compartment, compartment_of: 'plant cell' },
});

const EVIDENCE_RESPONSE = {
  sample: 'PLANT',
  bgc_id: 'BGC_001',
  count: 2,
  gene_rows: {
    G1: {
      '504bb19065153caa6610': callRow('G1', '504bb19065153caa6610', 'chloroplast', 0.877, [62, 130]),
      '3ddbf4ede65aff2e11bc': callRow('G1', '3ddbf4ede65aff2e11bc', 'nucleus', null, null),
    },
  },
  tables: [],
};

describe('Where a secreted protein would go inside a PLANT cell is drawn from the records, as data first (T831)', () => {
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

  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
  const states = record.bgcAnnotateStates({}, true);
  const table = (cluster) =>
    render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', {
      bgc: cluster, states, captain: captainWords({}), secretion: record.secretionRecord({}), metadata: {}, servedSampleId: 'PLANT', selectedGene: null, onSelectGene: () => {},
    }, null);
  const drawer = async (cluster, tag, evidence = record.GENE_EVIDENCE_LOADING_VIEW) => {
    const gene = cluster.genes.find((g) => g.locus_tag === tag);
    const view = record.geneAnnotation(gene, cluster);
    assert.strictEqual(view.state, 'annotated');
    return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene, symbol: null, references: [], place: '1–300 (+, 300 bp)', productView: record.geneProduct(gene), detectorSupport: null, modelFlag: null,
      evidence, states, secretion: record.secretionRecord({}), metadata: {}, onRetryEvidence: () => {}, id: 'drawer', onClose: () => {},
    }, null);
  };
  const card = (cluster) => {
    const found = record.bgcAnnotation(cluster);
    assert.strictEqual(found.state, 'annotated');
    return render('components/annotation/BgcAnnotationCard.tsx', 'BgcAnnotationCard', { summary: found.summary, resistanceSurfaced: false, metadata: {} }, null);
  };

  it('draws an "In the plant cell" column with the compartments LOCALIZER called, its probability and its window', async () => {
    const html = await table(clusterOf());
    const t = text(html);
    assert.match(html, /<th scope="col" class="py-2 pr-3" title="Where LOCALIZER predicts a secreted protein would go once it is inside a plant cell[^"]*">In the plant cell<\/th>/);
    assert.match(html, /data-testid="host-localization-chip" data-compartment="chloroplast"/);
    assert.match(html, /data-testid="host-localization-chip" data-compartment="nucleus"/);
    assert.match(html, /data-testid="host-localization-chip" data-compartment="mitochondrion"/);
    assert.match(t, /Plant chloroplast probability 0\.877 · transit peptide 62–130/);
    assert.match(t, /Plant nucleus motif KRKR/, 'the nucleus names its motif');
    assert.match(t, /Plant mitochondrion probability 0\.712 · transit peptide 24–61/);
    // the nucleus has no probability and no window: nothing is written for it, and never a zero
    assert.doesNotMatch(t, /Plant nucleus probability/);
    assert.doesNotMatch(t, /probability 0 /);
    // the cell says nothing of the fungal cell, and nothing of a gene with no call
    assert.doesNotMatch(t, /No plant-cell compartment called|Not assessed: no signal peptide/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('writes nothing in the cell of a gene it called nothing for, and draws no column when it called nothing for any gene', async () => {
    const cluster = clusterOf();
    const html = await table(cluster);
    for (const [tag, drawn] of [['G1', true], ['G2', false], ['G3', false], ['G4', true]]) {
      const row = html.split('data-testid="gene-role-row"').find((chunk) => chunk.includes(`>${tag}<`));
      assert.ok(row, `${tag} is a row`);
      assert.strictEqual(/host-localization-cell/.test(row), drawn, `${tag}: a call is a cell, a result with none and a refusal are the drawer's`);
    }
    // a cluster whose proteins were all asked about and none called: a result, and no column
    const quiet = clusterOf(CLUSTER_BLOCK, [['G2', ASKED_NONE_CALLED], ['G3', NOT_ASKED]]);
    const quietHtml = await table(quiet);
    assert.doesNotMatch(quietHtml, />In the plant cell<\/th>|host-localization-cell/);
    assert.deepStrictEqual(emptyComponents(quietHtml), []);
    // a run the host gate stopped, and a result written before the card: no block, so nothing at all
    const before = clusterOf(null, [['G1', null], ['G2', null]]);
    const beforeHtml = await table(before);
    assert.doesNotMatch(beforeHtml, />In the plant cell<\/th>|host-localization-cell|plant cell/);
    assert.deepStrictEqual(emptyComponents(beforeHtml), []);
  });

  it('shows in the evidence drawer the compartments with both windows, the cut site and its source, and the rows behind them', async () => {
    const cluster = clusterOf();
    const html = await drawer(cluster, 'G1', record.geneEvidenceFromResponse(EVIDENCE_RESPONSE, 'BGC_001'));
    const t = text(html);
    assert.match(html, /data-testid="annotation-gene-host-localization"/);
    assert.match(t, /In the plant cell Plant chloroplast/);
    assert.match(t, /probability 0\.877 · transit peptide 62–130 · 42–110 in the mature sequence/, 'the window in the protein and LOCALIZER\'s own, apart');
    assert.match(t, /Plant nucleus motif KRKR/);
    assert.match(t, /Signal peptide: Mature sequence cut after residue 20 \(SignalP 6 \(fast\)\)/);
    // the producer's own sentence, which says what the prediction is not
    assert.match(t, /This is where LOCALIZER predicts the protein would go inside a plant cell, not where it goes in the fungus\./);
    const rows = html.slice(html.indexOf('data-testid="annotation-gene-host-localization-evidence"'));
    assert.match(t, /Evidence rows behind the plant-cell prediction \(2\)/);
    assert.match(rows, /LOCALIZER 1\.0\.5/);
    assert.match(rows, /chloroplast transit peptide \(in the plant cell\)/);
    assert.match(rows, /nuclear localization signal \(in the plant cell\)/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('tells a result from a refusal in the drawer, and draws no section for a gene with no block', async () => {
    const cluster = clusterOf();
    const asked = text(await drawer(cluster, 'G2'));
    assert.match(asked, /In the plant cell No plant-cell compartment called/);
    assert.match(asked, /LOCALIZER found no transit peptide and no nuclear localization signal for this protein in the plant cell/);
    assert.doesNotMatch(asked, /Not assessed/);
    const refused = text(await drawer(cluster, 'G3'));
    assert.match(refused, /In the plant cell Not assessed: no signal peptide is recorded for this protein/);
    assert.match(refused, /LOCALIZER was not asked about this protein/);
    assert.doesNotMatch(refused, /No plant-cell compartment called/);
    // a gene whose summary carries no block: no term, no rows section
    const before = clusterOf(CLUSTER_BLOCK, [['G1', null]]);
    const html = await drawer(before, 'G1');
    assert.doesNotMatch(html, /annotation-gene-host-localization|plant cell/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('shows the ids while the rows are on their way, never an empty section', async () => {
    const html = await drawer(clusterOf(), 'G1');
    const section = html.slice(html.indexOf('data-testid="annotation-gene-host-localization-evidence"'));
    assert.match(section, /504bb19065153caa6610/);
    assert.match(section, /3ddbf4ede65aff2e11bc/);
    assert.match(section, /data-testid="annotation-gene-host-localization-evidence-state" data-state="loading"/, 'this gene has no other row, so this section owns the state');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('states the cluster\'s genes per compartment on its summary card, the sentence as a tooltip, and nothing for a cluster with no call', async () => {
    const html = await card(clusterOf());
    const t = text(html);
    assert.match(html, /data-testid="bgc-annotation-host-localization"/);
    assert.match(t, /Inside the plant cell/);
    assert.match(t, /Plant chloroplast 1 Plant mitochondrion 1 Plant nucleus 1/);
    assert.match(t, /G1 Plant chloroplast, Plant nucleus Plant chloroplast 0\.877/);
    assert.match(t, /G4 Plant mitochondrion Plant mitochondrion 0\.712/);
    // the producer's sentence and the standing clarification are the heading's TOOLTIP (and the same words for a screen reader), never a paragraph of the page
    assert.match(html, /<h5\s+title="Of 3 secreted protein\(s\) of this cluster asked about[^"]*Predicted for the protein inside a plant cell, not in the fungus that secretes it\."/);
    assert.match(html, /<span id="[^"]*" class="sr-only">Of 3 secreted protein\(s\) of this cluster asked about[^<]*Predicted for the protein inside a plant cell, not in the fungus that secretes it\.<\/span>/);
    assert.doesNotMatch(t, /Predicted for the protein inside a plant cell/, 'the clarification is the tooltip, never a sentence a reader of the page must step over (board decision 73)');
    assert.deepStrictEqual(emptyComponents(html), []);
    // a cluster asked about with none called, and one with no block at all: nothing here
    const quiet = clusterOf({ ...CLUSTER_BLOCK, by_compartment: {}, genes: [] }, [['G2', ASKED_NONE_CALLED]]);
    assert.doesNotMatch(await card(quiet), /bgc-annotation-host-localization/);
    assert.doesNotMatch(await card(clusterOf(null, [['G1', null]])), /bgc-annotation-host-localization/);
  });

  it('draws the dashboards\' panel as counts with the rule of the plant cell, and names no gene', async () => {
    const genes = [
      { locusTag: 'G1', hostLocalization: { status: 'assessed', compartments: ['chloroplast', 'nucleus'] } },
      { locusTag: 'G4', hostLocalization: { status: 'assessed', compartments: ['mitochondrion'] } },
      { locusTag: 'G2', hostLocalization: { status: 'assessed', compartments: [] } },
      { locusTag: 'G3', hostLocalization: { status: 'not_assessed', compartments: [] } },
    ];
    const panel = dashboard.hostLocalizationPanel(genes);
    const html = await render('components/dashboard/sections/BgcAnnotationSection.tsx', 'BgcAnnotationBody', { panel }, null);
    const t = text(html);
    assert.match(t, /2 of 3 secreted proteins asked about were called/);
    assert.match(t, /Genes by the compartment of the plant cell/);
    assert.match(t, /Plant chloroplast/);
    assert.match(t, /Called a compartment/);
    assert.match(t, /Not asked about/);
    for (const tag of ['G1', 'G2', 'G3', 'G4']) assert.ok(!t.includes(tag), `the panel names no gene (${tag})`);
    assert.doesNotMatch(html, /<table[^>]*>[\s\S]*G1/);
    assert.deepStrictEqual(emptyComponents(html), []);
    // the panel cites the rule of the plant-cell prediction as a link to the rules page, never a sentence of its own
    const item = await load('components/dashboard/sections/BgcAnnotationSection.tsx');
    const rendered = renderToStaticMarkup(React.createElement('div', null, item.bgcAnnotationItem(panel).rule));
    assert.match(rendered, /href="#\/rules\?rule=BA-54"/);
    const rules = fs.readFileSync(path.join(repoRoot, 'docs', 'features_and_rules.md'), 'utf-8');
    assert.match(rules, /\*\*BA-54 Where a secreted protein would go inside the host plant cell\.\*\*/);
  });

  it('lists LOCALIZER on the About page, wrapped, with its version, its DOI and what it predicts', async () => {
    const html = await render('pages/AboutPage.tsx', 'AboutPage', {}, null);
    const at = html.indexOf('LOCALIZER');
    assert.ok(at >= 0, 'LOCALIZER is on the About page');
    const row = html.slice(html.lastIndexOf('<tr', at), html.indexOf('</tr>', at));
    assert.match(row, />wrapped</);
    assert.ok(row.includes('href="https://doi.org/10.1038/srep44598"'), 'the row links the paper');
    assert.match(row, /1\.0\.5 \(commit f9ed4cb6\) with WEKA 3\.6\.12/);
    assert.match(text(row), /inside a plant cell/);
    assert.match(text(row), /plant host track only/);
    assert.match(text(row), /re-implements nothing/);
    // the version, the commit and WEKA's version are the producer's
    const localizer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'localizer.py'), 'utf-8');
    assert.match(localizer, /LOCALIZER_VERSION = "1\.0\.5"/);
    assert.match(localizer, /LOCALIZER_COMMIT = "f9ed4cb6[0-9a-f]*"/);
    assert.match(localizer, /WEKA_VERSION = "3\.6\.12"/);
    assert.match(localizer, /LOCALIZER_PAPER_DOI = "10\.1038\/srep44598"/);
    // docs/tools.md carries the same status (the project keeps the two in sync)
    const tools = fs.readFileSync(path.join(repoRoot, 'docs', 'tools.md'), 'utf-8');
    const line = tools.split('\n').find((l) => l.startsWith('| LOCALIZER (annotator `host_localization`'));
    assert.ok(line && line.includes('wrapped'), 'docs/tools.md lists LOCALIZER as wrapped');
  });
});
