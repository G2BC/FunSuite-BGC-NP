// T783 (the user's decision of 2026-11-12, option A): Gene Prediction flags a gene model that one predictor proposed and no intact protein alignment supports (`single_source_model`, rule GP-18);
// the consolidation carries Gene Prediction's flags to every gene (`GeneFeature.gene_prediction_flags`) and the gene's evidence drawer names the flag in one line, nothing when there is none.
// The reader is `geneModelFlag` of `utils/sequenceGenes.ts` and the drawer is RENDERED (Vite's own `ssrLoadModule` and `react-dom/server`, as `detectorSupportRender.test.mjs` does).
//
// The records: the real merged dataset of the reference Starship SSB000756.1 (`sequenceGenes.records.json`, made before the flags existed) with `gene_prediction_flags` DERIVED onto its genes as the
// consolidation writes them (a flagged gene, a gene recorded with another flag only, a gene recorded with none, a gene it does not record); the flag words and the rule are the Python side's, read from
// the source files so the two cannot drift.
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
import { GENE_FLAG_WORDS } from '../utils/genePrediction.ts';
import { SINGLE_SOURCE_MODEL_FLAG, SINGLE_SOURCE_MODEL_WORD, geneDetectorSupport, geneModelFlag } from '../utils/sequenceGenes.ts';
import { R, clone } from './sequenceGenesFixtures.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webRoot, '..');
const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
const ruleModule = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'single_source_model.py'), 'utf-8');
const rulesDoc = fs.readFileSync(path.join(repoRoot, 'docs', 'features_and_rules.md'), 'utf-8');

describe('The reader of a gene\'s Gene Prediction flag (T783)', () => {
  it('names the flag only for a gene Gene Prediction flagged single_source_model', () => {
    assert.deepStrictEqual(geneModelFlag({ gene_prediction_flags: ['single_source_model'] }), { code: 'single_source_model', word: 'Single-source model' });
    assert.deepStrictEqual(geneModelFlag({ gene_prediction_flags: ['boundary_partial', 'single_source_model'] }), { code: 'single_source_model', word: 'Single-source model' });
    assert.strictEqual(SINGLE_SOURCE_MODEL_FLAG, 'single_source_model');
    assert.strictEqual(SINGLE_SOURCE_MODEL_WORD, 'Single-source model');
  });

  it('draws nothing for a gene recorded without it, for the rescue\'s single_source and for a gene whose flags are not recorded (decision 73)', () => {
    assert.strictEqual(geneModelFlag({ gene_prediction_flags: [] }), null);
    assert.strictEqual(geneModelFlag({ gene_prediction_flags: ['single_source', 'lesion_in_intron'] }), null, 'single_source is the rescue\'s flag, another word');
    assert.strictEqual(geneModelFlag({ gene_prediction_flags: null }), null);
    assert.strictEqual(geneModelFlag({}), null);
    assert.strictEqual(geneModelFlag({ gene_prediction_flags: 'single_source_model' }), null, 'a string is no list');
  });

  it('is a word of the flag vocabulary Python writes, and has its words on the Gene Prediction page', () => {
    const literal = models.match(/GenePredictionGeneFlag = Literal\[([\s\S]*?)\]/);
    assert.ok(literal);
    const words = [...literal[1].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    assert.ok(words.includes(SINGLE_SOURCE_MODEL_FLAG) && words.includes('single_source'));
    assert.deepStrictEqual(Object.keys(GENE_FLAG_WORDS).sort(), [...words].sort());
    assert.match(ruleModule, /SINGLE_SOURCE_MODEL_FLAG = "single_source_model"/);
    assert.match(ruleModule, /intact == 0 and agreeing == 1/, 'the rule the flag follows');
  });

  it('is the rule GP-18 of the rules page', () => {
    assert.match(rulesDoc, /^\*\*GP-18 A single-source model is flagged, never dropped\./m);
  });
});

describe('The gene\'s evidence drawer names a single-source model in one line and nothing when there is none (T783)', () => {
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
  const drawer = (gene) => {
    const view = record.geneAnnotation(gene, bgc);
    assert.strictEqual(view.state, 'annotated');
    return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
      gene: view.gene,
      symbol: null,
      references: [],
      place: '19,996–20,978 (+, 983 bp)',
      productView: record.geneProduct(gene),
      detectorSupport: geneDetectorSupport(gene),
      modelFlag: geneModelFlag(gene),
      evidence: record.GENE_EVIDENCE_LOADING_VIEW,
      states: record.bgcAnnotateStates(R.metadata, true),
      secretion: record.secretionRecord(R.metadata),
      onRetryEvidence: () => {},
      id: 'drawer-test',
      onClose: () => {},
    });
  };
  const withFlags = (flags) => {
    const gene = clone(g90);
    if (flags === undefined) delete gene.gene_prediction_flags;
    else gene.gene_prediction_flags = flags;
    return gene;
  };

  it('names the flag of a flagged gene (DERIVED onto the real g00090): the term with its rule link, the words, the code for a screen reader and as the tooltip, before Role', async () => {
    const html = await drawer(withFlags(['single_source_model']));
    assert.match(html, /data-testid="annotation-gene-model-flag"/);
    assert.match(html, /<span class="font-semibold" title="single_source_model">Single-source model<\/span><span class="sr-only"> \(single_source_model\)<\/span>/);
    assert.match(html, /href="#\/rules\?rule=GP-18"/, 'the rule is a link, never a sentence');
    assert.match(text(html), /BGC Mining detectors learned ?: f-BGM Gene model Rule GP-18 Single-source model Role/, 'the line sits in the drawer\'s list, after the detectors and before Role');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('is one line: no explanation of the rule is drawn', async () => {
    const html = await drawer(withFlags(['single_source_model']));
    const line = html.slice(html.indexOf('data-testid="annotation-gene-model-flag"'), html.indexOf('data-testid="annotation-gene-model-flag"') + 900);
    const words = text(line);
    assert.doesNotMatch(words, /predictor|alignment|supports|proposed|because|means/i);
  });

  it('draws nothing for a gene recorded with no flag, with another flag, or with no record of its flags', async () => {
    for (const flags of [[], ['possible_truncation_at_lesion'], ['single_source'], null, undefined]) {
      const html = await drawer(withFlags(flags));
      assert.doesNotMatch(html, /annotation-gene-model-flag|Single-source model|Gene model/, JSON.stringify(flags));
      assert.deepStrictEqual(emptyComponents(html), []);
    }
  });

  it('keeps the detector line and draws both when both apply', async () => {
    const html = await drawer(withFlags(['single_source_model']));
    assert.match(html, /data-testid="annotation-gene-detectors"/);
    assert.ok(html.indexOf('annotation-gene-detectors') < html.indexOf('annotation-gene-model-flag'), 'the detectors, then the gene model');
  });
});
