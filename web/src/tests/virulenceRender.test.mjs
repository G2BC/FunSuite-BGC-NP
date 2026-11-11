// T687: the virulence axis of a gene, the Starship position of a cluster and the host context of the run, RENDERED from real records (Vite's own `ssrLoadModule` and `react-dom/server`, as
// `outsideGenesRender.test.mjs` does), and what a person would read on the page. The records are T686's two live runs (`virulence.records.json`, cut as its `source` says); the cases no live run
// has (a supported gene, a tested-negative association, an effector candidate, an undeclared host) are DERIVED from them by editing the field the case is about and say so.
//
// What it pins (board decision 73, the user's decision 80 for this panel): the page shows the data and the declared host context as a VALUE; why a tool that needs a declared host was not
// requested is a tooltip (`title`, and the same words for a screen reader through `aria-describedby`) and the About page, never a sentence of the page; a gene with no claim writes nothing in the
// cell; a report written before T686 draws nothing new; a tested negative is shown as evidence against with its species and PubMed id.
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
const REAL = JSON.parse(fs.readFileSync(path.join(here, 'virulence.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

const SYN_A = 'planted_A_fumigatus_LoP_animal_A3QX02';
const SYN_NEGATIVE = 'planted_tested_negative_only_animal_A0A0D2XDM3';
const SYN_NONE = 'AFUA_6G00330';
const SYN_MANY = 'AFUA_6G03520';
const SSB_ID = 'BGC_001_SSB000003.1';
const SSB_CARGO = 'SSB000003.1_g00020';
const SSB_CANDIDATE = 'SSB000003.1_g00130';

const bgcOf = (sample, id) => clone(REAL.samples[sample].bgcs.find((b) => b.consolidated_id === id));
const geneRaw = (bgc, tag) => bgc.genes.find((g) => g.locus_tag === tag);
const patch = (bgc, tag, fields) => {
  geneRaw(bgc, tag).annotation.virulence = { ...geneRaw(bgc, tag).annotation.virulence, ...fields };
  return bgc;
};
const FORBIDDEN = ['horizontally transferred', 'acquired by horizontal transfer', 'effector cargo'];

describe('The virulence axis, the Starship position and the host context are drawn from the records, as data first (T687)', () => {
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
  const states = (sample) => record.bgcAnnotateStates(REAL.samples[sample].metadata, true);
  const table = (bgc, sample) =>
    render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', {
      bgc, states: states(sample), captain: captainWords({}), secretion: record.secretionRecord(REAL.samples[sample].metadata), servedSampleId: sample, selectedGene: null, onSelectGene: () => {},
    }, null);
  const drawer = async (sample, bgc, tag) => {
    const view = record.geneAnnotation(geneRaw(bgc, tag), bgc);
    assert.strictEqual(view.state, 'annotated');
    const evidence = record.geneEvidenceFromResponse(REAL.samples[sample].evidence_responses[bgc.consolidated_id], bgc.consolidated_id);
    return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene, symbol: null, references: [], place: '1–30 (+, 30 bp)', productView: record.geneProduct(geneRaw(bgc, tag)), evidence, states: states(sample), secretion: record.secretionRecord(REAL.samples[sample].metadata), onRetryEvidence: () => {}, id: 'drawer', onClose: () => {},
    }, null);
  };

  it('draws a Virulence column in the gene table of a cluster with a claim: the card\'s words, the level and the kind of evidence, and no effector chip for a candidate', async () => {
    const html = await table(bgcOf('SYN_AFUM', 'BGC_A'), 'SYN_AFUM');
    const t = text(html);
    assert.match(html, /<th scope="col" class="py-2 pr-3">Virulence<\/th>/);
    assert.match(t, /Virulence candidate/);
    assert.doesNotMatch(t, /prediction only/);
    assert.match(html, /data-testid="virulence-association" data-association="candidate"/);
    assert.match(t, /E2 Curated reference/);
    assert.doesNotMatch(html, /data-testid="effector-candidate"/);
    assert.doesNotMatch(t, /Tested, no virulence phenotype|No virulence evidence|Not assessed|Not requested/);
    assert.match(t, /Also tested negative \(evidence against\)/, 'the gene whose strongest claim is positive and that also has a tested negative says so in the cell');
    assert.deepStrictEqual(emptyComponents(html), []);
    for (const phrase of FORBIDDEN) assert.ok(!t.toLowerCase().includes(phrase));
  });

  it('writes nothing in the cell of a gene with no claim, and draws no column when no gene has one', async () => {
    const b = bgcOf('SYN_AFUM', 'BGC_B');
    const html = await table(b, 'SYN_AFUM');
    const row = html.split('data-testid="gene-role-row"').find((chunk) => chunk.includes(SYN_NONE));
    assert.ok(row, 'the gene with no claim is a row');
    assert.doesNotMatch(row, /virulence-cell|virulence-association|No virulence evidence/, 'a gene assessed with nothing has an empty cell');
    const quiet = bgcOf('SYN_AFUM', 'BGC_B');
    for (const gene of quiet.genes) if (gene.annotation?.virulence) gene.annotation.virulence.association = 'none';
    const quietHtml = await table(quiet, 'SYN_AFUM');
    assert.doesNotMatch(quietHtml, />Virulence<\/th>/, 'a column nothing fills is not drawn');
    assert.deepStrictEqual(emptyComponents(quietHtml), []);
    // a report written before T686 has no block at all
    const before = bgcOf('SYN_AFUM', 'BGC_B');
    for (const gene of before.genes) delete gene.annotation.virulence;
    assert.doesNotMatch(await table(before, 'SYN_AFUM'), />Virulence<\/th>|virulence-cell/);
  });

  it('draws the plant track\'s Effector candidate chip, and only there (derived: the real candidate with the producer\'s flag set)', async () => {
    for (const [track, drawn] of [['plant', true], ['both', true], ['animal', false], ['unknown', false]]) {
      const bgc = patch(bgcOf('SYN_AFUM', 'BGC_A'), SYN_A, { effector_candidate: true, host_track: track });
      const html = await table(bgc, 'SYN_AFUM');
      assert.strictEqual(/data-testid="effector-candidate"/.test(html), drawn, `host track ${track}`);
      if (drawn) assert.match(text(html), /Effector candidate/);
    }
  });

  it('draws a Starship position as a chip beside a claim, and not for a gene whose block is the position alone', async () => {
    const ssb = bgcOf('SSB000003.1', SSB_ID);
    const plain = await table(ssb, 'SSB000003.1');
    assert.doesNotMatch(plain, /starship-position-chip/, 'the position of the 23 genes of the element is not repeated in every row');
    const claimed = patch(bgcOf('SSB000003.1', SSB_ID), SSB_CANDIDATE, { cargo_element_id: 'SSB000003.1', cargo_element_family: 'Prometheus', evidence_kinds: ['curated_reference', 'cargo_position'] });
    const html = await table(claimed, 'SSB000003.1');
    assert.match(text(html), /Virulence candidate E4 Curated reference · Starship position Starship element SSB000003\.1 \(Prometheus\)/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('shows in the evidence drawer the block in full and the rows behind it, a tested negative as evidence against with its species and PubMed id', async () => {
    const bgc = bgcOf('SYN_AFUM', 'BGC_A');
    const html = await drawer('SYN_AFUM', bgc, SYN_NEGATIVE);
    const t = text(html);
    assert.match(html, /data-testid="annotation-gene-virulence"/);
    assert.match(t, /Virulence Virulence candidate/);
    assert.match(t, /Level on this axis E3 Curated reference/);
    assert.match(t, /Host track: Both plant and animal hosts/);
    assert.match(t, /Strongest reference: reduced virulence in Magnaporthe oryzae \(plant host\), PubMed 24098112/);
    assert.match(t, /A tested negative also exists \(evidence against\); its row is listed below\./);
    assert.match(t, /Recorded beside the role: it sets no role, protein class, reaction class, EC number or evidence level of this gene\./);
    const rows = html.slice(html.indexOf('data-testid="virulence-rows"'));
    assert.strictEqual((rows.match(/data-testid="virulence-row"/g) ?? []).length, 3, 'all three rows of the gene are listed');
    assert.strictEqual((rows.match(/data-against="true"/g) ?? []).length, 2, 'the two tested negatives are rows of evidence against');
    assert.match(rows, /Evidence against: tested, no virulence phenotype/);
    assert.match(rows, /unaffected pathogenicity in Fusarium oxysporum \(animal host\), PubMed 25865793/);
    assert.match(rows, /Supports a virulence phenotype/);
    assert.match(rows, /DIAMOND \(PHI-base plant-host partition\) 2\.2\.8/);
    assert.match(rows, /phibase_animal PHIbase_release_v4\.19/);
    assert.match(t, /Evidence rows behind the virulence statement \(3\)/);
    // the Virulence part of the drawer (its term and its rows) says nothing of why a tool was not requested; the producer's own sentence (the block's `summary`) is the only place the release gate is named
    const virulencePart = html.slice(html.indexOf('data-testid="annotation-gene-virulence"')).replace(/<span data-testid="virulence-summary"[^>]*>[^<]*<\/span>/, '');
    assert.doesNotMatch(text(virulencePart.slice(0, virulencePart.indexOf('data-testid="annotation-gene-flags"'))), /Not requested|host context undeclared|T688/, 'no sentence of why a tool did not run');
    assert.match(html, /data-testid="virulence-summary"[^>]*>Virulence axis: candidate at E3 \(host track both\): PHI-base reduced virulence \(E3\)\. Supported is withheld by the release gate/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('pages a gene of 31 rows, a gene with the position alone says its position and "No virulence evidence", and a gene with no block has no section', async () => {
    const many = await drawer('SYN_AFUM', bgcOf('SYN_AFUM', 'BGC_B'), SYN_MANY);
    assert.strictEqual((many.match(/data-testid="virulence-row"/g) ?? []).length, 25);
    assert.match(text(many), /Show 6 more of 6 not shown/);
    const ssb = bgcOf('SSB000003.1', SSB_ID);
    const cargo = text(await drawer('SSB000003.1', ssb, SSB_CARGO));
    assert.match(cargo, /Virulence No virulence evidence/);
    assert.match(cargo, /Starship element SSB000003\.1 \(Prometheus\)/);
    assert.match(cargo, /Sequence analysed: SSB000003\.1/);
    assert.match(cargo, /Lies within Starship element SSB000003\.1 \(Prometheus\)\./);
    assert.match(cargo, /Position only/);
    const noBlock = bgcOf('SYN_AFUM', 'BGC_A');
    delete geneRaw(noBlock, SYN_A).annotation.virulence;
    assert.doesNotMatch(await drawer('SYN_AFUM', noBlock, SYN_A), /annotation-gene-virulence|virulence-rows/);
    for (const html of [many, cargo]) for (const phrase of FORBIDDEN) assert.ok(!html.toLowerCase().includes(phrase));
  });

  it('shows the ids, not an empty section, while the rows are on their way, and the state once (by the first section that has ids)', async () => {
    const bgc = bgcOf('SYN_AFUM', 'BGC_A');
    const view = record.geneAnnotation(geneRaw(bgc, SYN_A), bgc);
    const html = await render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene, symbol: null, references: [], place: '1–30 (+, 30 bp)', productView: record.geneProduct(geneRaw(bgc, SYN_A)), evidence: record.GENE_EVIDENCE_LOADING_VIEW, states: states('SYN_AFUM'), secretion: record.secretionRecord(REAL.samples.SYN_AFUM.metadata), onRetryEvidence: () => {}, id: 'drawer', onClose: () => {},
    }, null);
    const section = html.slice(html.indexOf('data-testid="annotation-gene-virulence-evidence"'));
    assert.match(section, /930bd8aea39141b48dd3/);
    assert.match(section, /d95da8a9c21fa3a243fe/);
    assert.match(section, /data-testid="annotation-gene-virulence-evidence-state" data-state="loading"/, 'this gene has no other row, so this section owns the state');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('states the cluster\'s Starship position on its summary card, in one sentence with the containment word, and nothing for a cluster with no row', async () => {
    const card = (bgc) => render('components/annotation/BgcAnnotationCard.tsx', 'BgcAnnotationCard', { summary: record.bgcAnnotation(bgc).summary }, null);
    const ssb = bgcOf('SSB000003.1', SSB_ID);
    const html = await card(ssb);
    assert.match(html, /data-testid="bgc-starship-position"/);
    assert.match(text(html), /Starship position Lies within Starship element SSB000003\.1 \(Prometheus\), wholly within\./);
    ssb.annotation.starship_cargo = { ...ssb.annotation.starship_cargo, containment: 'partial', overlap_fraction: 0.5 };
    assert.match(text(await card(ssb)), /Lies within Starship element SSB000003\.1 \(Prometheus\), partly overlapping, 50 %\./);
    assert.doesNotMatch(await card(bgcOf('SYN_AFUM', 'BGC_A')), /bgc-annotation-starship/);
    const absent = bgcOf('SSB000003.1', SSB_ID);
    absent.annotation.starship_cargo = null;
    assert.doesNotMatch(await card(absent), /bgc-annotation-starship/);
    for (const phrase of FORBIDDEN) assert.ok(!html.toLowerCase().includes(phrase));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  const pageContext = (sample, edit = (report) => report) => {
    const report = edit({ ...clone(REAL.samples[sample]), taxonomy: [] });
    return { report, availableSamples: [], isLoading: false, servedSampleId: sample, setSelectedBgcId: () => {}, loadSampleById: () => {} };
  };
  const page = (sample, edit) => render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, pageContext(sample, edit));

  it('shows the declared host context as a value on the step page, with the tools that were not requested and the two tracks in its tooltip, never as a sentence', async () => {
    const html = await page('SYN_AFUM');
    const chip = html.match(/<span data-testid="host-context"[^>]*>[^<]*<\/span>/)?.[0];
    assert.ok(chip, 'the host context chip');
    assert.match(chip, /data-host="both"/);
    assert.match(chip, />Host context: Both plant and animal hosts</);
    const title = chip.match(/title="([^"]*)"/)?.[1].replace(/&#x27;/g, "'").replace(/&amp;/g, '&');
    assert.match(title, /virulence_families: Not requested — not in this run's annotator list/);
    assert.match(title, /No validated host-matched effector predictor exists for human or animal-pathogenic fungi/);
    assert.match(title, /no gene is supported: the calibration measurements are not recorded/);
    assert.match(chip, /aria-describedby="([^"]+)"/);
    const describedBy = chip.match(/aria-describedby="([^"]+)"/)[1];
    const description = html.match(new RegExp(`<span id="${describedBy}" class="sr-only">([^<]*)</span>`))?.[1];
    assert.ok(description && description.includes('Not requested'), 'a screen reader reads the same words through the description');
    const visible = text(html.replace(/ title="[^"]*"/g, ''));
    assert.match(visible, /Host context: Both plant and animal hosts/);
    assert.match(visible, /Virulence: 10 candidate genes/);
    // the page itself says nothing of a tool that was not requested, of an undeclared host or of the two tracks (the user's decision 80)
    const withoutDescription = text(html.replace(/ title="[^"]*"/g, '').replace(/<span id="[^"]*" class="sr-only">[^<]*<\/span>/g, ''));
    assert.doesNotMatch(withoutDescription, /Not requested|host context undeclared|No validated host-matched|release gate|T688/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('shows an undeclared host as the launcher\'s own words, and a report written before T686 draws nothing of the axis (derived: the host context edited)', async () => {
    const unknown = await page('SYN_AFUM', (report) => {
      report.metadata.reconciliation.virulence.host_context = 'unknown';
      return report;
    });
    assert.match(text(unknown.replace(/ title="[^"]*"/g, '')), /Host context: Not declared \(default\)/);
    const before = await page('SYN_AFUM', (report) => {
      delete report.metadata.reconciliation;
      return report;
    });
    assert.doesNotMatch(before, /data-testid="virulence-run"|host-context|Host context/);
    const none = await page('SYN_AFUM', (report) => {
      report.metadata.reconciliation.virulence.by_association = { supported: 0, candidate: 0, tested_negative: 0, none: 13, not_assessed: 0 };
      return report;
    });
    assert.match(none, /data-testid="host-context"/, 'the host context is a value of the run whether or not a gene has a claim');
    assert.doesNotMatch(none, /data-testid="virulence-counts"/, 'no claim, no count');
  });

  it('keeps a failed virulence annotator in the one short failure line of the tab (derived: PHI-base failed)', async () => {
    const failed = await page('SYN_AFUM', (report) => {
      const run = report.metadata.bgc_annotate.tool_runs.find((entry) => entry.annotator === 'phibase');
      run.status = 'failed';
      run.reason = 'DIAMOND exited with status 1';
      report.metadata.reconciliation.virulence.annotators.phibase = { state: 'failed', not_done: [{ tool: 'DIAMOND', status: 'failed', reason: 'DIAMOND exited with status 1' }] };
      return report;
    });
    assert.match(text(failed), /DIAMOND exited with status 1/);
  });

  it('lists the tools of the pack on the About page with their integration status and DOIs, and does not list a tool that is not built as built', async () => {
    const html = await render('pages/AboutPage.tsx', 'AboutPage', {}, null);
    const t = text(html);
    const rowOf = (name) => {
      const at = html.indexOf(name);
      assert.ok(at >= 0, `${name} is on the About page`);
      return html.slice(html.lastIndexOf('<tr', at), html.indexOf('</tr>', at));
    };
    const expected = [
      ['PHI-base 4.19 (annotator phibase)', 'wrapped', '10.1093/nar/gkae1084'],
      ['Virulence families (annotator virulence_families)', 'heuristic', null],
      ['TargetP 2.0 (tool id targetp)', 'wrapped', '10.26508/lsa.201900429'],
      ['EffectorP 3.0', 'wrapped', '10.1094/MPMI-08-21-0201-R'],
      ['FunVFPred', 'wrapped', '10.1016/j.isci.2026.117217'],
      ['Virulence axis (policy P19)', 'heuristic', null],
    ];
    for (const [name, status, doi] of expected) {
      const row = rowOf(name);
      assert.ok(new RegExp(`>${status}<`).test(row), `${name} is ${status}`);
      if (doi !== null) assert.ok(row.includes(`href="https://doi.org/${doi}"`), `${name} links ${doi}`);
      else assert.match(row, /FunSuite code; no upstream publication/);
    }
    // the vocabulary agrees: EffectorP (T682) and FunVFPred (T683) are built, the two others are annotators
    const vocab = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'annotation_vocab.yaml'), 'utf-8');
    const built = (annotator) => !new RegExp(`  ${annotator}:\\n    card: T\\d+\\n    default: true\\n    built: false`).test(vocab);
    assert.strictEqual(built('effector_predict'), true); // T682
    assert.strictEqual(built('funvfpred'), true); // T683
    assert.strictEqual(built('phibase'), true);
    assert.strictEqual(built('virulence_families'), true);
    assert.match(t, /Virulence: Two Host Tracks/);
    assert.match(t, /No validated host-matched effector predictor exists for human or animal-pathogenic fungi: on the animal track the evidence shown is curated-reference \(PHI-base\) and family evidence\./);
    assert.match(t, /the host context shown on the BGC Annotate page lists, as a tooltip, the tools that were not requested/);
    for (const phrase of FORBIDDEN) assert.ok(!t.toLowerCase().includes(phrase));
    assert.doesNotMatch(t, /\b[Cc]ards? T\d+/, 'the About page names no internal card');
    // docs/tools.md carries the same statuses (the project keeps the two in sync)
    const readme = fs.readFileSync(path.join(repoRoot, 'docs', 'tools.md'), 'utf-8');
    for (const [name, status] of [['PHI-base (annotator `phibase`', 'wrapped'], ['Virulence families (annotator `virulence_families`', 'heuristic'], ['TargetP 2.0 (tool id `targetp`)', 'licensed, optional'], ['EffectorP (annotator `effector_predict`', 'wrapped'], ['FunVFPred (annotator `funvfpred`', 'wrapped'], ['Virulence axis (policy P19', 'heuristic']]) {
      const line = readme.split('\n').find((l) => l.startsWith(`| ${name}`));
      assert.ok(line, `docs/tools.md lists ${name}`);
      assert.ok(line.includes(status), `docs/tools.md says ${name} is ${status}`);
    }
  });
});
