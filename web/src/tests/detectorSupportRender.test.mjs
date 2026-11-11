// T467 (board decision 84, option B): the evidence drawer of a gene names the BGC Mining detectors that put the gene in its cluster, by type, RENDERED from real records (Vite's own
// `ssrLoadModule` and `react-dom/server`, as `virulenceRender.test.mjs` does). The records are REAL: the reference Starship SSB000756.1 (`sequenceGenes.records.json`: g00090 is the one
// gene an f-BGM call put in BGC_001) for the drawer's own gene, and the NC_007199.1 consolidation of `bigscapeReference.records.json` for a gene two antiSMASH types and a gene FunBGCeX
// put in a cluster (the drawer takes the detector view next to the gene's summary, so the two records are composed in the test and not joined). A gene with no recorded support, and a gene
// no detector predicted, are the real record's fields removed or emptied, and said so where used.
//
// What it pins (decision 73): a line only where there is something to name; no empty section; the codes as recorded in font-mono with the Help glossary entry as the tooltip and for a screen reader.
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
import { detectorTypeGlossary } from '../utils/evidenceTier.ts';
import { geneDetectorSupport } from '../utils/sequenceGenes.ts';
import { R, clone } from './sequenceGenesFixtures.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const GENOME = JSON.parse(fs.readFileSync(path.join(here, 'bigscapeReference.records.json'), 'utf-8'));

/** The genes of the NC_007199.1 consolidation by the types its `detector_support` records. */
const genomeGene = (types) => {
  for (const bgc of GENOME.bgcs) {
    const gene = bgc.genes.find((g) => JSON.stringify(g.detector_support?.support_types) === JSON.stringify(types));
    if (gene) return gene;
  }
  throw new Error(`no gene of ${JSON.stringify(types)}`);
};

describe('The gene\'s evidence drawer names the BGC Mining detectors behind it, by type, and nothing when there is none (T467)', () => {
  let vite;
  let load;
  const render = async (file, name, props) => {
    const mod = await load(file);
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  before(async () => {
    vite = await createServer({
      root: webRoot,
      configFile: false,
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

  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');
  const bgc = R.bgcs[0];
  const g90 = bgc.genes.find((g) => g.locus_tag === 'SSB000756.1_g00090');
  const drawer = (detectorSupport) => {
    const view = record.geneAnnotation(g90, bgc);
    assert.strictEqual(view.state, 'annotated');
    return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene,
      symbol: null,
      references: [],
      place: '19,996–20,978 (+, 983 bp)',
      productView: record.geneProduct(g90),
      detectorSupport,
      evidence: record.GENE_EVIDENCE_LOADING_VIEW,
      states: record.bgcAnnotateStates(R.metadata, true),
      secretion: record.secretionRecord(R.metadata),
      onRetryEvidence: () => {},
      id: 'drawer-test',
      onClose: () => {},
    });
  };

  it('names the one detector of the real gene g00090 of the Starship: learned, f-BGM, with the Help glossary entry as its tooltip and for a screen reader', async () => {
    const html = await drawer(geneDetectorSupport(g90));
    assert.match(html, /data-testid="annotation-gene-detectors"/);
    assert.match(html, /<ul aria-label="BGC Mining detectors that put SSB000756\.1_g00090 in its cluster, by type" class="list-none flex flex-wrap gap-x-4 gap-y-1">/);
    assert.match(html, /<span class="font-mono font-semibold" title="Detector type: f-BGM \(a learned model\)\.">learned<\/span><span class="text-slate-700 dark:text-slate-300">: f-BGM<\/span><span class="sr-only"> \(Detector type: f-BGM \(a learned model\)\.\)<\/span>/);
    assert.match(text(html), /BGC Mining detectors learned ?: f-BGM Role/, 'the line sits in the drawer\'s list, before Role');
    assert.strictEqual(detectorTypeGlossary('learned'), 'Detector type: f-BGM (a learned model).');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('names both types of a real NC_007199.1 gene antiSMASH and its CASSIS windows put in the cluster, in the glossary\'s order, and FunBGCeX\'s curated_homology for another', async () => {
    const two = geneDetectorSupport(genomeGene(['rule_hmm', 'promoter']));
    const html = await drawer(two);
    const items = [...html.matchAll(/<li><span class="font-mono font-semibold" title="[^"]*">([a-z_]+)<\/span>(?:<span class="text-slate-700 dark:text-slate-300">: ([^<]*)<\/span>)?/g)].map((m) => [m[1], m[2]]);
    assert.deepStrictEqual(items, [['rule_hmm', 'antiSMASH'], ['promoter', 'antiSMASH']]);
    assert.match(html, /Detector type: CASSIS \(shared promoter motifs; counted with antiSMASH for a tier\)\./);
    const funbgcex = await drawer(geneDetectorSupport(genomeGene(['curated_homology'])));
    assert.match(text(funbgcex), /BGC Mining detectors curated_homology ?: FunBGCeX Role/);
  });

  it('draws nothing for a gene whose support the report does not record, and for a gene no detector predicted: no section, no empty list (decision 73)', async () => {
    const absent = clone(g90);
    delete absent.detector_support;
    assert.strictEqual(geneDetectorSupport(absent), null);
    const none = clone(g90);
    none.detector_support = { method: 'funsuite-heuristic:gene-detector-support', support_types: [], tier_types: [], detectors: [], in_core: false, core_basis: [] };
    assert.strictEqual(geneDetectorSupport(none), null);
    for (const detectorSupport of [geneDetectorSupport(absent), geneDetectorSupport(none)]) {
      const html = await drawer(detectorSupport);
      assert.doesNotMatch(html, /annotation-gene-detectors|BGC Mining detectors/);
      assert.deepStrictEqual(emptyComponents(html), []);
    }
  });

  it('lists a detector the support rule does not classify by its name alone, and a type this build does not know as recorded, without a tooltip (DERIVED from the real record)', async () => {
    const edited = clone(g90);
    edited.detector_support.support_types = ['learned', 'future_type'];
    edited.detector_support.detectors.push({ tool_name: 'future_tool', detector_type: 'future_type', prediction_ids: ['X'], membership: ['listed'] }, { tool_name: 'icsbgc', detector_type: null, prediction_ids: ['Y'], membership: ['span'] });
    const html = await drawer(geneDetectorSupport(edited));
    assert.match(html, /<span class="font-mono font-semibold">future_type<\/span><span class="text-slate-700 dark:text-slate-300">: future_tool<\/span><\/li>/);
    assert.match(html, /<li><span class="text-slate-700 dark:text-slate-300">ICSBGC<\/span><\/li>/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});
