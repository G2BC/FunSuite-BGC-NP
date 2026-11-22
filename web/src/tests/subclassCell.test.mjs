// T828 item 1 (the user's "correct them", 2026-11-21): the class cell of a gene table names the subclass of a gene. T827 named the families of the BGC Annotate card, the Clusters Annotation set and the
// evidence drawer from `metadata.reconciliation.family_names` (`utils/familyNames.ts`); the class cell of the cluster's gene table (`components/annotation/GeneRoleTable.tsx`) and of the Starship's Genes table
// (`components/genes/StarshipGenesTable.tsx`) still printed the raw id (`IPR053175`, `S08`, `2.A.1.1`). Both now draw `GeneSubclass` (`components/annotation/FamilyNames.tsx`): the NAME where the record gives
// one, with the id in the tooltip and in text for a screen reader; a subfamily with no name of its own is its id and "in <the family's name>"; an id the record has no entry for is the id alone. RENDERED
// (Vite's own `ssrLoadModule` and `react-dom/server`, the harness of `newDataRender.test.mjs` and `starshipGenesRender.test.mjs`) from REAL records:
//   - `newData.records.json`: the served dataset of the replay of the current code on the kept *Fusarium avenaceum* genome (three of its clusters) for the cluster's table;
//   - `starshipDashboard.records.json` `example`: the served dataset of the Starship SSB002279.1 (one cluster, 27 genes outside it) for the Starship's table.
// The cases no real gene has (an id with no entry, an entry marked deleted, a subfamily whose parent is unnamed) are DERIVED by editing the family record, and say so.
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
import { familyName } from '../utils/familyNames.ts';
import { routeWithQuery } from '../utils/viewRoute.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const clone = (value) => JSON.parse(JSON.stringify(value));
const FUSARIUM = JSON.parse(fs.readFileSync(path.join(here, 'newData.records.json'), 'utf-8')).samples.fusarium;
const STARSHIP = JSON.parse(fs.readFileSync(path.join(here, 'starshipDashboard.records.json'), 'utf-8')).records.example;

const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const find = (html, predicate) => everyNode(parseHtml(html)).filter(predicate);
const cells = (html) => find(html, (n) => n.attrs?.['data-testid'] === 'gene-subclass');
const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
const allGenes = (report) => report.bgcs.flatMap((bgc) => bgc.genes.filter((gene) => gene.annotation).map((gene) => ({ bgc, gene })));

describe('The class cell of the gene tables names the subclass of a gene (T828 item 1)', () => {
  let vite;
  let load;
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
    (await load('utils/openBgc.ts')).setLinkedSample(STARSHIP.sample_id);
  });
  after(async () => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute('#/');
    await vite?.close();
  });

  const render = async (file, name, props, context = null) => {
    const mod = await load(file);
    globalThis.__bgcTestContext = context;
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };

  /** The cluster's gene table over a report's cluster. */
  const clusterTable = (report, bgc) =>
    render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', {
      bgc,
      states: record.bgcAnnotateStates(report.metadata, true),
      captain: captainWords(report),
      secretion: record.secretionRecord(report.metadata),
      metadata: report.metadata,
      servedSampleId: null,
      selectedGene: null,
      onSelectGene: () => {},
    });

  /** The Starship's Genes page over a report. */
  const starshipPage = async (report) => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute(routeWithQuery(`#/s/${encodeURIComponent(report.sample_id)}/all/genes`, {}));
    const context = { report: { ...report, taxonomy: report.taxonomy ?? [] }, availableSamples: [], isLoading: false, servedSampleId: report.sample_id, setSelectedBgcId: () => {}, loadSampleById: () => {} };
    return render('pages/StarshipGenesPage.tsx', 'StarshipGenesPage', { headingId: 'place-heading' }, context);
  };

  /** The subclasses (id) of the genes of a cluster that has them, in the order of the table. */
  const subclassesOf = (bgc) => bgc.genes.filter((gene) => gene.annotation?.subclass).map((gene) => gene.annotation.subclass);
  /** What a person reads in the cell of an id (`fullText` leaves the screen-reader text out): the record's name, else the id and the family it is part of, else the id. */
  const expectedWords = (metadata, id) => {
    const view = familyName(metadata, id);
    const note = view.note === null ? '' : ` (${view.note})`;
    if (view.name !== null) return `${view.name}${note}`;
    if (view.parent !== null && view.parent.name !== null) return `${id} in ${view.parent.name}${note}`;
    return `${id}${note}`;
  };

  describe('the cluster\'s gene table', () => {
    // a cluster of the replay that holds named families (a regulator, an MFS transporter) and a subfamily with no name of its own
    const bgcs = FUSARIUM.bgcs.filter((bgc) => subclassesOf(bgc).length > 0);

    it('draws one subclass line for each gene that has a subclass, with the family named by the record and the id in its tooltip and in text for a screen reader', async () => {
      assert.ok(bgcs.length >= 2, 'the fixture holds clusters with subclasses');
      let named = 0;
      for (const bgc of bgcs) {
        const html = await clusterTable(FUSARIUM, bgc);
        const ids = subclassesOf(bgc);
        const drawn = cells(html);
        assert.strictEqual(drawn.length, ids.length, `${bgc.consolidated_id}: one line for each gene with a subclass`);
        drawn.forEach((cell, i) => {
          const id = ids[i];
          const view = familyName(FUSARIUM.metadata, id);
          const words = fullText(cell).replace(/\s+/g, ' ').trim();
          assert.strictEqual(words, expectedWords(FUSARIUM.metadata, id), `${bgc.consolidated_id} ${id}`);
          if (view.name !== null) {
            named += 1;
            assert.notStrictEqual(words, id, 'a named family is not written as its raw id');
            assert.ok(find(parseHtml(html), (n) => n.attrs?.title === id).length > 0 || html.includes(`title="${id}"`), `${id} is the tooltip of its name`);
            assert.ok(html.includes(`<span class="sr-only"> (${id})</span>`), `${id} is in text for a screen reader`);
          }
        });
        assert.deepStrictEqual(emptyComponents(html), []);
      }
      assert.ok(named >= 2, 'the replay holds named families (a regulator and a transporter)');
    });

    it('writes a subfamily with no name of its own as its id and "in" the name of its family, and an id the record has no entry for as the id alone (DERIVED: the record edited)', async () => {
      const bgc = bgcs.find((b) => subclassesOf(b).some((id) => familyName(FUSARIUM.metadata, id).name === null && familyName(FUSARIUM.metadata, id).parent?.name));
      assert.ok(bgc, 'the replay holds a subfamily that is named through its family');
      const id = subclassesOf(bgc).find((i) => familyName(FUSARIUM.metadata, i).name === null && familyName(FUSARIUM.metadata, i).parent?.name);
      const html = await clusterTable(FUSARIUM, bgc);
      const parent = familyName(FUSARIUM.metadata, id).parent;
      assert.ok(text(html).includes(`${id} in ${parent.name}`), `${id} is written in its family ${parent.name}`);
      assert.ok(html.includes(`<span class="font-mono">${id}</span>`), 'the id is monospace');
      // DERIVED: the same cluster read with a dataset that records no family names (a report written before them) writes every subclass as its id alone
      const old = clone(FUSARIUM);
      delete old.metadata.reconciliation.family_names;
      const plain = await clusterTable(old, bgc);
      cells(plain).forEach((cell, i) => assert.strictEqual(fullText(cell).trim(), subclassesOf(bgc)[i]));
      assert.ok(!plain.includes('data-testid="family-name"'), 'nothing is made up for an id with no entry');
    });

    it('says a family the package marks deleted from InterPro (DERIVED: one entry marked deleted)', async () => {
      const bgc = bgcs.find((b) => subclassesOf(b).some((id) => familyName(FUSARIUM.metadata, id, 'tf_family').kind === 'tf_family'));
      assert.ok(bgc, 'the replay holds a regulator family');
      const id = subclassesOf(bgc).find((i) => familyName(FUSARIUM.metadata, i, 'tf_family').kind === 'tf_family');
      const edited = clone(FUSARIUM);
      edited.metadata.reconciliation.family_names.families.find((f) => f.kind === 'tf_family' && f.id === id).status = 'deleted';
      const t = text(await clusterTable(edited, bgc));
      assert.ok(t.includes('(deleted from InterPro)'), 'the note stays visible beside the name');
    });
  });

  describe('the Starship\'s Genes table', () => {
    it('draws the same line for the genes of the cluster and the genes outside it, from the same reader', async () => {
      const html = await starshipPage(STARSHIP);
      const outside = STARSHIP.genes_outside_bgcs.filter((gene) => gene.annotation?.subclass);
      const inside = STARSHIP.bgcs.flatMap((b) => b.genes).filter((gene) => gene.annotation?.subclass);
      assert.ok(outside.length >= 1 && inside.length >= 1, 'the record has genes with a subclass in and outside the cluster');
      const drawn = cells(html);
      assert.strictEqual(drawn.length, new Set([...outside, ...inside].map((g) => g.locus_tag)).size, 'one line for each gene with a subclass, each gene once');
      const expected = new Set([...outside, ...inside].map((g) => expectedWords(STARSHIP.metadata, g.annotation.subclass)));
      for (const cell of drawn) assert.ok(expected.has(fullText(cell).replace(/\s+/g, ' ').trim()), fullText(cell));
      // the MADS-box regulator (IPR002100) is its name, the P450 subfamily its id in its family, never the raw id alone
      assert.ok(text(html).includes('Transcription factor, MADS-box'), 'a named regulator family');
      assert.ok(html.includes('<span class="sr-only"> (IPR002100)</span>'), 'its id, for a screen reader');
      assert.ok(text(html).includes('PTHR24287:SF17 in P450, PUTATIVE (EUROFUNG)-RELATED'), 'a subfamily in its family');
      assert.deepStrictEqual(emptyComponents(html), []);
    });
  });
});
