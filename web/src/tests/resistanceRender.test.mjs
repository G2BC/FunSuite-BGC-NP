// T695: the resistance track of a cluster and of a gene, RENDERED from records (Vite's own `ssrLoadModule` and `react-dom/server`, as `virulenceRender.test.mjs` does), and what a person would read on the
// page. The records are T694's live runs on Aspergillus fumigatus Af293 and three cases no live run has, DERIVED by the producer's own code (`resistance.records.json`, cut as its `source` says).
//
// What it pins (board decision 73, the user's decision 80 for this panel): the page shows the CANDIDATES as data and the run's value (a count, `0` or `not assessable`); "No resistance candidate",
// "Not assessable — single-sequence input" and the standing sentence "Self-resistance candidates concern a cluster's own product ..." are a tooltip (a `title`, and the same words for a screen reader
// through `aria-describedby`) and the About page, never a sentence of the page; a cluster with no candidate, a test that is not assessable and a report written before T694 draw nothing on the
// cluster's card; a documented target family is a configuration documented elsewhere, with its reference as a link; no string says "resistance gene", "resistant to", "antifungal resistance",
// "confers resistance" or "mechanism of action".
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
import { captainWords } from '../utils/captainOrientation.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webRoot, '..');
const REAL = JSON.parse(fs.readFileSync(path.join(here, 'resistance.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

const R_REAL = 'af293_with_interpro';
const R_NOT_READ = 'af293_no_interpro';
const R_DERIVED = 'DERIVED_matched_and_amr';
const R_STEP0 = 'SSB000003.1_derived_not_assessable';
const WITH = 'BGC_040_NC_007199.1';
const NONE = 'BGC_006_NC_007194.1';
const COLOCATED = 'BGC_002_NC_007194.1';
const STEP0_BGC = 'BGC_001_SSB000003.1';
const CAND_A = 'AFUA_6G03470';
const CAND_B = 'AFUA_6G03570';
const COLOC = 'AFUA_6G03540';
const AMR = 'AFUA_6G03375';
const FORBIDDEN = ['resistant to', 'antifungal resistance', 'confers resistance', 'mechanism of action', 'resistance gene'];
const CLARIFICATION = "Self-resistance candidates concern a cluster's own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance.";

const bgcOf = (sample, id) => clone(REAL.samples[sample].bgcs.find((b) => b.consolidated_id === id));
const geneRaw = (bgc, tag) => bgc.genes.find((g) => g.locus_tag === tag);
const decode = (value) => value.replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"');

describe('The resistance track is drawn from the records, as data first (T695)', () => {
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
  /** The text a person reads: what is drawn, without a tooltip and without the screen-reader-only description. */
  const visible = (html) => text(html.replace(/ title="[^"]*"/g, '').replace(/<span id="[^"]*" class="sr-only">[^<]*<\/span>/g, ''));
  const states = (sample) => record.bgcAnnotateStates(REAL.samples[sample].metadata, true);
  const card = (bgc, resistanceSurfaced = true) => render('components/annotation/BgcAnnotationCard.tsx', 'BgcAnnotationCard', { summary: record.bgcAnnotation(bgc).summary, resistanceSurfaced }, null);
  const table = (bgc, sample) =>
    render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', {
      bgc, states: states(sample), captain: captainWords({}), secretion: record.secretionRecord(REAL.samples[sample].metadata), servedSampleId: sample, selectedGene: null, onSelectGene: () => {},
    }, null);
  const drawer = async (sample, bgc, tag, evidence) => {
    const view = record.geneAnnotation(geneRaw(bgc, tag), bgc);
    assert.strictEqual(view.state, 'annotated');
    const rows = evidence ?? record.geneEvidenceFromResponse(REAL.samples[sample].evidence_responses[bgc.consolidated_id], bgc.consolidated_id);
    return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene, symbol: null, references: [], place: '1–30 (+, 30 bp)', productView: record.geneProduct(geneRaw(bgc, tag)), evidence: rows, states: states(sample), secretion: record.secretionRecord(REAL.samples[sample].metadata), onRetryEvidence: () => {}, id: 'drawer', onClose: () => {},
    }, null);
  };
  const noForbidden = (...pieces) => {
    for (const piece of pieces) for (const phrase of FORBIDDEN) assert.ok(!piece.toLowerCase().includes(phrase), `"${phrase}" in "${piece.slice(0, 80)}"`);
  };

  it('lists the candidates of a cluster as data: the gene, its level, the marker, the copies, the distance; the heading\'s tooltip is the standing sentence, and no sentence of the page says what is not there', async () => {
    const html = await card(bgcOf(R_REAL, WITH));
    const t = text(html);
    assert.match(html, /data-testid="bgc-annotation-resistance"/);
    assert.strictEqual((html.match(/data-testid="resistance-candidate"/g) ?? []).length, 2);
    assert.match(t, /Resistance candidates AFUA_6G03470 E3 Duplicated conserved gene in this cluster \(self-resistance candidate\)/);
    assert.match(t, /BUSCO marker 276743at147545 \(eurotiomycetes_odb12\.2\)/);
    assert.match(t, /10 copies in the assembly: 3 in this cluster, 7 outside every BGC \(AFUA_1G12690, AFUA_3G03670/);
    assert.match(t, /25,172 bp from the nearer boundary \(start\); 9 genes between/);
    assert.match(t, /4 copies in the assembly: 1 in this cluster, 3 outside every BGC \(AFUA_1G05770, AFUA_6G08700, AFUA_7G06140\)/);
    assert.match(t, /5,600 bp from the nearer boundary \(end\); 2 genes between/);
    // the tooltip and its description for a screen reader: the standing sentence, nowhere else on the page
    const heading = html.match(/<h5 title="([^"]*)" aria-describedby="([^"]+)"[^>]*>Resistance candidates<\/h5>/);
    assert.ok(heading, 'the heading has a tooltip and a description');
    assert.strictEqual(decode(heading[1]), CLARIFICATION);
    assert.ok(html.includes(`<span id="${heading[2]}" class="sr-only">${CLARIFICATION.replace(/'/g, '&#x27;')}</span>`), 'a screen reader reads the same words');
    const page = visible(html);
    assert.doesNotMatch(page, /Self-resistance candidates concern|antifungal-susceptibility|No resistance candidate|Not assessable|not assessable/);
    // the panel found no family for these two: no target block, no word about a panel
    assert.doesNotMatch(html, /resistance-target/);
    assert.doesNotMatch(page, /panel|Documented target family/);
    assert.deepStrictEqual(emptyComponents(html), []);
    noForbidden(html);
  });

  it('draws a matched family as a configuration documented elsewhere: the compound, the species, the evidence in the record\'s words, the reference as a link; the record\'s own sentence is a tooltip (derived: the panel\'s match written into the real candidate)', async () => {
    const html = await card(bgcOf(R_DERIVED, WITH));
    const t = text(html);
    assert.match(t, /Documented target family: CYP51\/ERG11 \(sterol 14alpha-demethylase, EC 1\.14\.14\.154\)/);
    assert.match(t, /Configuration documented for restricticin in Aspergillus nomiae Evidence: resistance shown experimentally · Liu 2021, PubMed 33857369/);
    assert.match(t, /Configuration documented for lanomycin in Pyrenophora dematioidea Evidence: resistance shown experimentally/);
    assert.match(t, /Configuration documented for restricticin in Aspergillus sclerotiorum Evidence: inferred from the cluster's content, not tested · Lu 2024, PubMed 39105744/);
    assert.strictEqual((html.match(/data-testid="resistance-target-case"/g) ?? []).length, 3);
    // the references are links to the DOI and the PubMed record, opened in a new tab
    for (const href of ['https://doi.org/10.1021/jacs.1c01516', 'https://pubmed.ncbi.nlm.nih.gov/33857369/', 'https://doi.org/10.1021/acs.jafc.4c04244', 'https://pubmed.ncbi.nlm.nih.gov/39105744/']) {
      assert.ok(html.includes(`href="${href}" target="_blank" rel="noopener noreferrer"`), href);
    }
    // the record\'s own sentence is the block\'s tooltip and description, and the page itself never says that the cluster\'s product acts on the family
    const block = html.match(/<div data-testid="resistance-target" title="([^"]*)" aria-describedby="([^"]+)"/);
    assert.ok(block, 'the target block has a tooltip');
    const title = decode(block[1]);
    assert.match(title, /^A configuration documented elsewhere: a copy of CYP51\/ERG11 in the cluster of restricticin/);
    assert.match(title, /It does not say that the product of this cluster acts on CYP51\/ERG11\./);
    assert.match(title, /R3, the target of this cluster's product, is not computable/);
    const page = visible(html);
    assert.doesNotMatch(page, /It does not say|acts on|not computable/);
    // the second candidate, which the panel did not match, shows no target; the section lists both
    assert.strictEqual((html.match(/data-testid="resistance-target"/g) ?? []).length, 1);
    assert.strictEqual((html.match(/data-testid="resistance-candidate"/g) ?? []).length, 2);
    assert.deepStrictEqual(emptyComponents(html), []);
    noForbidden(html);
  });

  it('draws nothing on the card of a cluster assessed with no candidate, of a test that is not assessable and of a report written before T694', async () => {
    const none = await card(bgcOf(R_REAL, NONE));
    const colocated = await card(bgcOf(R_REAL, COLOCATED));
    const undefinedTest = await card(bgcOf(R_STEP0, STEP0_BGC));
    const beforeBgc = bgcOf(R_REAL, NONE);
    delete beforeBgc.annotation.resistance_candidates;
    const older = await card(beforeBgc);
    for (const html of [none, colocated, undefinedTest, older]) {
      assert.doesNotMatch(html, /bgc-annotation-resistance|resistance-candidate|Resistance candidates/);
      assert.doesNotMatch(visible(html), /No resistance candidate|Not assessable|not assessable|single-sequence/);
    }
    // the gene table of the not-assessable cluster has no Resistance column and no cell
    const step0Table = await table(bgcOf(R_STEP0, STEP0_BGC), R_STEP0);
    assert.doesNotMatch(step0Table, />Resistance<\/th>|resistance-cell/);
  });

  it('draws a Resistance column in the gene table of a cluster with a candidate: the card\'s words in the candidate\'s cell, nothing for a co-location, and no column for a cluster of co-locations alone', async () => {
    const html = await table(bgcOf(R_REAL, WITH), R_REAL);
    assert.match(html, /<th scope="col" class="py-2 pr-3">Resistance<\/th>/);
    const row = (tag) => html.split('data-testid="gene-role-row"').find((chunk) => chunk.includes(`>${tag}<`));
    assert.match(text(row(CAND_A)), /Duplicated conserved gene in this cluster \(self-resistance candidate\)/);
    assert.match(row(CAND_B), /resistance-chip-candidate/);
    assert.doesNotMatch(row(COLOC), /resistance-cell|self-resistance candidate/, 'a co-located single-copy gene is recorded and never a candidate: its cell is empty');
    assert.doesNotMatch(row(AMR), /resistance-cell/);
    assert.doesNotMatch(visible(html), /Conserved single-copy gene in this cluster/, 'the co-location is the drawer\'s');
    assert.deepStrictEqual(emptyComponents(html), []);
    for (const id of [COLOCATED, NONE]) assert.doesNotMatch(await table(bgcOf(R_REAL, id), R_REAL), />Resistance<\/th>|resistance-cell/, id);
    noForbidden(html);
  });

  it('words a bacterial AMR profile (derived) as the card says and never as a resistance gene; the matched gene\'s cell lists its configurations', async () => {
    const html = await table(bgcOf(R_DERIVED, WITH), R_DERIVED);
    const t = text(html);
    assert.match(t, /Matches bacterial AMR profile ABC_efflux \(Resfams; bacterial model set\)/);
    assert.match(html, /data-testid="resistance-chip-resemblance"/);
    assert.match(t, /Configuration documented for restricticin in Aspergillus nomiae/);
    assert.strictEqual((html.match(/data-testid="resistance-cell-target"/g) ?? []).length, 3);
    noForbidden(html);
  });

  it('shows in the evidence drawer the statement, the marker, the copies and the rows behind it; the OrthoDB description stays the group\'s', async () => {
    const bgc = bgcOf(R_REAL, WITH);
    const html = await drawer(R_REAL, bgc, CAND_A);
    const t = text(html);
    assert.match(html, /data-testid="annotation-gene-resistance"/);
    assert.match(t, /Resistance Duplicated conserved gene in this cluster \(self-resistance candidate\) E3/);
    assert.match(t, /BUSCO marker: 276743at147545 \(eurotiomycetes_odb12\.2\)/);
    assert.match(t, /Copies: 10 copies in the assembly, 7 outside every BGC/);
    assert.match(t, /Position: 25,172 bp from the nearer boundary \(start\); 9 genes between/);
    assert.match(t, /It flags the cluster and sets no role, level or class \(P6\)\./, 'the producer\'s own sentence');
    assert.match(t, /Evidence rows behind the resistance statement \(1\)/);
    const rows = html.slice(html.indexOf('data-testid="annotation-gene-resistance-evidence-rows"'));
    assert.match(text(rows), /BUSCO marker 276743at147545 \(OrthoDB group: /, 'the description is labelled as the group\'s');
    assert.match(rows, /self_resistance_candidate/);
    assert.deepStrictEqual(emptyComponents(html), []);
    // a co-located single-copy gene: its statement in the card's words, its row, no candidate chip
    const colocated = await drawer(R_REAL, bgc, COLOC);
    assert.match(text(colocated), /Resistance Conserved single-copy gene in this cluster/);
    assert.doesNotMatch(colocated, /resistance-chip-candidate/);
    assert.match(colocated, /bgc_colocation/);
    // a gene with a bacterial AMR profile (derived): the Resfams words, an E5 row
    const amr = await drawer(R_DERIVED, bgcOf(R_DERIVED, WITH), AMR);
    assert.match(text(amr), /Resistance Matches bacterial AMR profile ABC_efflux \(Resfams; bacterial model set\)/);
    assert.match(amr, /bacterial_amr_model_hit/);
    noForbidden(html, colocated, amr);
  });

  it('draws the target family in the drawer of a matched candidate (derived), and nothing resistance-related for a gene whose block is the run\'s state alone or absent', async () => {
    const matched = await drawer(R_DERIVED, bgcOf(R_DERIVED, WITH), CAND_A);
    assert.match(text(matched), /Documented target family: CYP51\/ERG11/);
    assert.match(text(matched), /Configuration documented for lanomycin in Pyrenophora dematioidea/);
    const step0 = bgcOf(R_STEP0, STEP0_BGC);
    const tag = step0.genes[0].locus_tag;
    const html = await drawer(R_STEP0, step0, tag);
    assert.doesNotMatch(html, /annotation-gene-resistance|Resistance|single-sequence/, 'the run\'s state is not a finding about a gene');
    const noBlock = bgcOf(R_REAL, WITH);
    assert.doesNotMatch(await drawer(R_REAL, noBlock, AMR), /annotation-gene-resistance/);
  });

  it('shows the ids, not an empty section, while the rows are on their way, and the state is drawn once', async () => {
    const bgc = bgcOf(R_DERIVED, WITH);
    // the AMR gene has no other evidence id of its own in this record, so the resistance section owns the state of the rows
    const view = record.geneAnnotation(geneRaw(bgc, AMR), bgc);
    const own = view.gene.evidenceIds.length === 0;
    const html = await drawer(R_DERIVED, bgc, AMR, record.GENE_EVIDENCE_LOADING_VIEW);
    const section = html.slice(html.indexOf('data-testid="annotation-gene-resistance-evidence"'));
    assert.match(section, /529e890707d20c260ec7/);
    assert.strictEqual(/data-testid="annotation-gene-resistance-evidence-state"/.test(section), own, 'the section draws the state only when no earlier section does');
    assert.strictEqual((html.match(/data-state="loading"/g) ?? []).length, 1, 'the state of the rows is drawn once');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  /** The release gate (T696) as the producer writes it into `metadata.reconciliation.resistance.release_gate`; the real records of T694 predate it, so the gate is DERIVED here. */
  const GATE = {
    open: { state: 'open', surfaced_as_prioritisation: true, requires: ['1', '2', '3'], recorded: ['1', '2', '3', '4', '5', '6'], missing_measurements: [], awaiting: [], error_rate_approved: true, no_role_effect: 'x' },
    closed: { state: 'closed', surfaced_as_prioritisation: false, requires: ['1', '2', '3'], recorded: ['1', '2', '3', '4', '5', '6'], missing_measurements: [], awaiting: ['approval of the error rate of measurement 1'], error_rate_approved: false, no_role_effect: 'x' },
  };
  const withGate = (report, gate) => {
    const resistance = report.metadata?.reconciliation?.resistance;
    if (resistance && GATE[gate]) resistance.release_gate = clone(GATE[gate]);
    return report;
  };
  const pageContext = (sample, edit = (report) => report, gate = 'open') => {
    const report = withGate(edit({ ...clone(REAL.samples[sample]), taxonomy: [] }), gate);
    return { report, availableSamples: [], isLoading: false, servedSampleId: sample, setSelectedBgcId: () => {}, loadSampleById: () => {} };
  };
  const page = (sample, edit, gate) => render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, pageContext(sample, edit, gate));

  it('shows the run\'s value on the step page, the candidate count, with the standing sentence and the empty clusters as a tooltip, and lists the candidates of each cluster in the overview table', async () => {
    const html = await page(R_REAL, (report) => {
      Object.assign(report.metadata.reconciliation.resistance, { bgcs_with_block: 53 });
      return report;
    });
    const chip = html.match(/<span data-testid="resistance-run-value"[^>]*>[^<]*<\/span>/)?.[0];
    assert.ok(chip, 'the run\'s value');
    assert.match(chip, /data-status="assessed"/);
    assert.match(chip, />Resistance candidates: 17 candidate genes in 14 clusters</);
    const title = decode(chip.match(/title="([^"]*)"/)[1]);
    assert.strictEqual(title, `No resistance candidate: 39 of 53 clusters\n${CLARIFICATION}`);
    const describedBy = chip.match(/aria-describedby="([^"]+)"/)[1];
    assert.ok(new RegExp(`<span id="${describedBy}" class="sr-only">No resistance candidate: 39 of 53 clusters Self-resistance candidates concern`).test(decode(html)), 'a screen reader reads the same words');
    const page_ = visible(html);
    assert.match(page_, /Resistance candidates: 17 candidate genes in 14 clusters/);
    assert.doesNotMatch(page_, /Self-resistance candidates concern|antifungal-susceptibility|No resistance candidate|Not assessable/);
    // the overview table: the column is drawn because a cluster has a candidate, and lists its genes
    assert.match(html, /<th scope="col" class="py-2 pr-3" title="Self-resistance candidates concern a cluster&#x27;s own product\./);
    assert.match(html, /data-testid="bgc-annotate-resistance">AFUA_6G03470, AFUA_6G03570</);
    assert.strictEqual((html.match(/data-testid="bgc-annotate-resistance"/g) ?? []).length, 3, 'a cell for each cluster of the table once the column is drawn');
    assert.strictEqual((html.match(/data-testid="bgc-annotate-resistance">[^<]+</g) ?? []).length, 1, 'the two clusters without a candidate list nothing');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('shows "not assessable" for a Gene Prediction single sequence, never 0, with the card\'s state and the recorded reason as the tooltip; no column, no sentence', async () => {
    const html = await page(R_STEP0);
    const chip = html.match(/<span data-testid="resistance-run-value"[^>]*>[^<]*<\/span>/)?.[0];
    assert.ok(chip);
    assert.match(chip, /data-status="not_assessable"/);
    assert.match(chip, />Resistance candidates: not assessable</);
    assert.doesNotMatch(chip, />[^<]*: 0</);
    const title = decode(chip.match(/title="([^"]*)"/)[1]);
    const lines = title.split('\n');
    assert.strictEqual(lines[0], 'Not assessable — single-sequence input');
    assert.match(lines[1], /^the input is a single Gene Prediction sequence, so the second allele of a conserved gene is not in it/);
    assert.strictEqual(lines[2], CLARIFICATION);
    const page_ = visible(html);
    assert.doesNotMatch(page_, /Not assessable|single-sequence|second allele/);
    assert.doesNotMatch(html, /bgc-annotate-resistance/);
    noForbidden(html);
  });

  it('draws nothing of the track on the page of a report written before T694, and keeps a failed annotator in the one short failure line (derived: self_resistance failed)', async () => {
    const before = await page(R_REAL, (report) => {
      delete report.metadata.reconciliation;
      for (const bgc of report.bgcs) delete bgc.annotation.resistance_candidates;
      return report;
    });
    assert.doesNotMatch(before, /resistance-run|Resistance candidates|bgc-annotate-resistance/);
    const failed = await page(R_REAL, (report) => {
      const run = report.metadata.bgc_annotate.tool_runs.find((entry) => entry.annotator === 'self_resistance');
      assert.ok(run, 'the record lists the annotator');
      run.status = 'failed';
      run.reason = 'pyhmmer raised an error on the BUSCO profiles';
      report.metadata.reconciliation.resistance = { ...report.metadata.reconciliation.resistance, status: 'not_recorded', annotator: { name: 'self_resistance', state: 'failed', reasons: [run.reason] } };
      for (const bgc of report.bgcs) delete bgc.annotation.resistance_candidates;
      return report;
    });
    assert.match(text(failed), /pyhmmer raised an error on the BUSCO profiles/);
    assert.doesNotMatch(failed, /data-testid="resistance-run"|resistance-run-value/, 'the value is not drawn for an annotator that did not finish: the failure line says why');
  });

  it('draws none of the cluster-level block while the release gate is closed or not recorded, and keeps the genes\' own evidence (T696)', async () => {
    const closedCard = await card(bgcOf(R_REAL, WITH), false);
    assert.doesNotMatch(closedCard, /bgc-annotation-resistance|resistance-candidate/);
    assert.deepStrictEqual(emptyComponents(closedCard), []);
    for (const gate of ['closed', 'none']) {
      const html = await page(R_REAL, (report) => report, gate);
      assert.doesNotMatch(html, /resistance-run|bgc-annotate-resistance/, `the step page's value and the overview column are not drawn (gate ${gate === 'none' ? 'not recorded' : gate})`);
      assert.deepStrictEqual(emptyComponents(html), []);
    }
    // the gene table's Resistance cell is an evidence row of the gene, not a cluster ranking: it is drawn whatever the gate says
    const bgc = bgcOf(R_REAL, WITH);
    const t = text(await table(bgc, R_REAL));
    assert.match(t, /Duplicated conserved gene in this cluster \(self-resistance candidate\)/);
    // and open, everything is drawn
    assert.match(await card(bgcOf(R_REAL, WITH), true), /bgc-annotation-resistance/);
    assert.match(await page(R_REAL, (report) => report, 'open'), /resistance-run-value/);
  });

  it('reads the gate in one place and treats a half-edited or absent record as closed (T696)', () => {
    const meta = (gate) => ({ reconciliation: { resistance: { status: 'assessed', release_gate: gate } } });
    assert.deepStrictEqual(record.resistanceGate(meta(GATE.open)), { state: 'open', surfaced: true, missing: [], awaiting: [] });
    assert.strictEqual(record.resistanceGate(meta(GATE.closed)).surfaced, false);
    assert.deepStrictEqual(record.resistanceGate(meta(GATE.closed)).awaiting, ['approval of the error rate of measurement 1']);
    assert.strictEqual(record.resistanceGate(meta({ ...GATE.open, surfaced_as_prioritisation: false })).surfaced, false);
    assert.strictEqual(record.resistanceGate(meta({ ...GATE.open, state: 'closed' })).surfaced, false);
    for (const absent of [undefined, null, {}, meta(undefined), meta('open'), meta({ state: 'maybe' }), { reconciliation: { virulence: {} } }]) {
      assert.deepStrictEqual(record.resistanceGate(absent), { state: 'not_recorded', surfaced: false, missing: [], awaiting: [] });
    }
    assert.strictEqual(record.resistanceRun(meta(GATE.closed)).surfaced, false);
    assert.strictEqual(record.resistanceRun(meta(GATE.open)).surfaced, true);
  });

  it('lists HMMER 3.4, the BUSCO datasets, the self-resistance rule and Resfams, and records that FunARTS is not integrated, on the About page; the card says what a candidate is not', async () => {
    const html = await render('pages/AboutPage.tsx', 'AboutPage', {}, null);
    const t = text(html);
    const rowOf = (name) => {
      const at = html.indexOf(name);
      assert.ok(at >= 0, `${name} is on the About page`);
      return html.slice(html.lastIndexOf('<tr', at), html.indexOf('</tr>', at));
    };
    const expected = [
      ['HMMER 3.4 (pyhmmer; annotator self_resistance)', 'wrapped', '10.1371/journal.pcbi.1002195'],
      ['BUSCO odb12.2 lineage datasets (setup tool busco_lineages)', 'heuristic', '10.1093/nar/gkae987'],
      ['Self-resistance candidates (annotator self_resistance, policy P6)', 'heuristic', '10.1093/jimb/kuad045'],
      ['Resfams (antiSMASH&#x27;s resistance models)', 'wrapped', '10.1038/ismej.2014.106'],
      ['FunARTS', 'not integrated', '10.1093/nar/gkad386'],
    ];
    for (const [name, status, doi] of expected) {
      const row = rowOf(name);
      assert.ok(new RegExp(`>${status}<`).test(row), `${name} is ${status}`);
      assert.ok(row.includes(`href="https://doi.org/${doi}"`), `${name} links ${doi}`);
    }
    // FunARTS: not integrated, with one sentence of reason
    const funarts = text(rowOf('FunARTS'));
    assert.match(funarts, /Not integrated: its known-resistance criterion is the bacterial Resfams set, which antiSMASH already runs, and as a runtime it pins antiSMASH 6\.1\.1 in a 6\.6 GB linux\/amd64-only image whose reference bundle has no published checksum\./);
    // the panel's review status and the provisional constants are on the page, and the standing sentence
    assert.match(t, /the panel of target families is proposed, for the PI to review/);
    assert.match(t, /the constants were measured on three Eurotiomycetes genomes with antiSMASH as the only detector and kept, the cluster-level candidates are shown only while the release gate is open/);
    assert.ok(t.includes(CLARIFICATION), 'the About page carries the standing sentence');
    assert.match(t, /Resistance: Self-Resistance Is Not Antifungal Susceptibility/);
    assert.match(t, /FunSuite does not annotate how a strain responds to antifungal drugs: it calls no CYP51A, FKS1 or other marker of a strain\./);
    assert.match(t, /a Gene Prediction single sequence whose clusters hold a copy of such a gene is not assessable, because the second copy would be in the host genome: the step page shows "not assessable" where a genome shows a count, because undefined is not negative\./);
    // T698: a single sequence with no copy is assessed, and the page says it shows 0 for it
    assert.match(t, /A genome with no candidate shows 0, and so does a single sequence whose clusters hold no copy of such a gene, since the test cannot fire on it whatever the host genome holds\./);
    // clinical resistance is a separate, unbuilt annotation: the page says FunSuite does not annotate it and never that it is coming
    assert.doesNotMatch(t, /clinical[^.]*(coming|planned|will be|soon|future)|(coming|planned|soon)[^.]*clinical/i);
    assert.doesNotMatch(t, /T697/);
    noForbidden(t);
    // docs/tools.md carries the same statuses and the same sentence about FunARTS (the project keeps the two in sync)
    const readme = fs.readFileSync(path.join(repoRoot, 'docs', 'tools.md'), 'utf-8');
    const lineOf = (prefix) => {
      const line = readme.split('\n').find((l) => l.startsWith(`| ${prefix}`));
      assert.ok(line, `docs/tools.md lists ${prefix}`);
      return line;
    };
    assert.ok(lineOf('HMMER 3.4 (via pyhmmer').includes('wrapped'));
    assert.ok(lineOf('Resfams (the 123 clinical antimicrobial-resistance profiles').includes('wrapped'));
    const readmeFunarts = lineOf('FunARTS (**not integrated**)');
    assert.ok(readmeFunarts.includes('not integrated') && readmeFunarts.includes('the bacterial Resfams set, which antiSMASH already runs') && readmeFunarts.includes('10.1093/nar/gkad386'));
    assert.ok(lineOf('BUSCO odb12.2 lineage datasets').includes('no tool runs'));
    assert.ok(lineOf('Self-resistance candidates (annotator `self_resistance`').includes('measured on three Eurotiomycetes genomes'));
  });
});
