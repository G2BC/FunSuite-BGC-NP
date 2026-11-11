// T782 (rule BA-42): the evidence drawer of a characterized gene lists the sources behind its name and symbol, and the gene table writes the name in italics with the entry it came from,
// RENDERED from the GeneAnnotation reconciliation wrote for real cut-down cases (`characterizedGene.records.json`: rows of the kept 368-Starship batch, tests/test_characterized_gene.py). Vite's own
// `ssrLoadModule` and `react-dom/server`, as `detectorSupportRender.test.mjs` does. A gene with no source has no table and no italic name (decision 73: nothing empty).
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

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'characterizedGene.records.json'), 'utf-8'));
const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');

describe("A characterized gene's name and the sources behind it are drawn from the records (T782)", () => {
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

  const gene = (name) => FIXTURE.genes[name];
  const table = (name) => render('components/annotation/CharacterizedReferences.tsx', 'CharacterizedReferences', { references: record.geneCharacterizedReferences(gene(name)), locusTag: gene(name).locus_tag });

  it('lists Swiss-Prot Fungi before FunBGCs for afumA with the release, identity, coverages and relation, the symbol in italics and what each gave', async () => {
    const html = await table('afumA');
    assert.match(html, /<table data-testid="annotation-characterized-references"/);
    assert.match(html, /<caption class="sr-only">Sources that record SSB002279\.1_g00160 as a characterized gene of the same species, each with its own gene symbol and product<\/caption>/);
    assert.strictEqual((html.match(/<th scope="col"/g) ?? []).length, 8);
    const rows = [...html.matchAll(/<tr><td[\s\S]*?<\/tr>/g)].map((m) => text(m[0]));
    assert.strictEqual(rows.length, 2);
    assert.match(rows[0], /^Swiss-Prot Fungi 2026_03 B0Y565 AFUMA_ASPFC afumA Squalene hopane cyclase afumA 98\.8 % 93\.8 % \/ 90\.5 % R2 gene symbol and product$/);
    assert.match(rows[1], /^FunBGCs 2026-10-02\+654b43f PROT003686 FBGC00466 afumA oxidosqualene cyclase AfumA 100\.0 % 100\.0 % \/ 100\.0 % R2$/);
    assert.strictEqual((html.match(/<i data-testid="characterized-symbol">afumA<\/i>/g) ?? []).length, 2);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('names the reference genome\'s locus tag beside the product as recorded for an HrmA cluster protein, which has no symbol', async () => {
    const html = await table('hrma_no_symbol');
    assert.match(text(html), /Subtelomeric hrmA-associated cluster protein AFUA_5G14930 Reference genome's locus tag: AFUA_5G14930/);
    assert.doesNotMatch(html, /data-testid="characterized-symbol"/);
  });

  it('draws nothing for a gene with no source, and says that the Starship MYB\'s source gave neither its name nor a symbol', async () => {
    assert.strictEqual(await table('pgab_r4'), '');
    const html = await table('starship_myb_n0');
    assert.match(text(html), /A4D9H4 HAC1_ASPFU Subtelomeric hrmA-associated cluster protein AFUA_5G14865/);
    assert.doesNotMatch(text(html), /(gene symbol|product)$/, 'the Starship MYB\'s source gave neither its name nor a symbol');
  });

  it('writes the gene name in italics in the drawer heading and the sources under the rule\'s id, and neither for a gene without them', async () => {
    const drawer = (name) =>
      render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
        gene: record.geneAnnotation(gene(name), { annotation: { tools_run: ['reference_homology'], locus_tags: [gene(name).locus_tag] } }).gene,
        symbol: record.geneSymbol(gene(name)),
        references: record.geneCharacterizedReferences(gene(name)),
        place: '100–1,300 (+, 1,201 bp)',
        productView: record.geneProduct(gene(name)),
        detectorSupport: null,
        evidence: record.GENE_EVIDENCE_LOADING_VIEW,
        states: record.bgcAnnotateStates({}, true),
        secretion: record.secretionRecord({}),
        onRetryEvidence: () => {},
        id: 'drawer-test',
        onClose: () => {},
      });
    const named = await drawer('afumA');
    assert.match(named, /<i data-testid="annotation-gene-symbol">afumA<\/i>/);
    assert.match(named, /data-testid="annotation-gene-characterized"/);
    assert.match(named, /href="[^"]*rule=BA-42"/);
    assert.match(text(named), /Characterized gene of the same species/);
    const plain = await drawer('pgab_r4');
    assert.doesNotMatch(plain, /annotation-gene-symbol|annotation-gene-characterized/);
  });
});
