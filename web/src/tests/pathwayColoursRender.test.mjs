// T773 (the user's agreement of 2026-11-10): the chemical-space scatter RENDERED. A point is coloured by the NP-Classifier pathway its record holds, the page's legend lists exactly the
// colours the plot draws (no `.slice(0, 4)`, no key no point has), and the legend of the figure's export is the same list. The component is loaded through Vite's `ssrLoadModule` and
// rendered with `react-dom/server`, as the other render tests do; two things are stood in for: the BgcDataContext (the scatter does not read it, the loader does) and the ExportButton,
// which only records the `legend` prop it is given (the button draws nothing of the figure; the exporter reads that prop).
//
// The records: the real, cut-down records of `bgcTabs.records.json` (SSB001884.1: three curated compounds of Terpenoids; A. fumigatus Af293 BGC_015_NC_007196.1: the two pathways
// "Alkaloids; Amino acids and Peptides"; BGC_045_NC_007199.1: "Amino acids and Peptides"), and clusters DERIVED from one of them by changing the pathway, the consensus class or the
// BGC-MAP score (a pathway NP-Classifier did not answer, a name the table does not know, a record with no consensus class, a point with and without a score).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { parseHtml, fullText } from './htmlReader.mjs';
import { NO_PATHWAY, NP_CLASSIFIER_PATHWAYS, SEVERAL_PATHWAYS } from '../utils/pathwayColours.ts';
import { clusterRoute } from '../utils/viewRoute.ts';

// the sample the links of this file are built for
const SAMPLE = 'NC_007199.1';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const clone = (value) => JSON.parse(JSON.stringify(value));
const records = JSON.parse(fs.readFileSync(path.join(here, 'bgcTabs.records.json'), 'utf-8'));

let vite;
let load;
before(async () => {
  const stub = {
    name: 'scatter-stubs',
    enforce: 'pre',
    resolveId(source) {
      if (/\/context\/BgcDataContext$/.test(source)) return '\0bgc-context-stub';
      if (/\/common\/ExportButton$/.test(source)) return '\0export-button-stub';
      return null;
    },
    load(id) {
      if (id === '\0bgc-context-stub') {
        return `export const useBgcData = () => globalThis.__bgcTestContext;
export const EMPTY_REPORT = {};
export const BgcDataProvider = ({ children }) => children;`;
      }
      if (id === '\0export-button-stub') return 'export const ExportButton = (props) => { globalThis.__exportLegend = props.legend; return null; };';
      return null;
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
  // the links a component builds are built for the sample the page shows (T795, `utils/openBgc.ts`)
  (await load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
});
after(async () => {
  await vite?.close();
});

/** The scatter over some clusters: its HTML and the legend the export button was given. */
async function scatter(bgcs) {
  const mod = await load('components/discovery/ChemicalSpaceScatter.tsx');
  globalThis.__bgcTestContext = null;
  globalThis.__exportLegend = undefined;
  // React warns that a layout effect does nothing on a server: the scatter measures its box in one, and the static render has no box (the canvas is its minimum), which is not what is read here
  const error = console.error;
  console.error = (...args) => (/useLayoutEffect does nothing on the server/.test(String(args[0])) ? undefined : error(...args));
  let html;
  try {
    html = renderToStaticMarkup(React.createElement(mod.ChemicalSpaceScatter, { bgcs }));
  } finally {
    console.error = error;
  }
  return { html, exportLegend: globalThis.__exportLegend, tree: parseHtml(html) };
}

const find = (node, pred, out = []) => {
  if (pred(node)) out.push(node);
  for (const child of node.children ?? []) find(child, pred, out);
  return out;
};
// T794: a point is a link in the SVG (an `<a href>`, named as the point is) with its circle inside it; the test reads the circle's drawing and the link's name and address as one
const pointsOf = (tree) =>
  find(tree, (n) => n.tag === 'a' && /\bsvg-own-focus-ring\b/.test(n.attrs.class ?? '')).map((link) => {
    const circle = find(link, (n) => n.tag === 'circle')[0];
    return { ...circle, attrs: { ...circle.attrs, 'aria-label': link.attrs['aria-label'], href: link.attrs.href } };
  });
const legendOf = (tree) => {
  const list = find(tree, (n) => n.attrs?.['data-testid'] === 'scatter-legend')[0];
  if (!list) return null;
  return find(list, (n) => n.tag === 'li').map((li) => {
    const swatch = find(li, (n) => n.tag === 'span' && /background-color/.test(n.attrs.style ?? ''))[0];
    return { label: fullText(li).trim(), colour: /background-color:\s*(#[0-9a-fA-F]{6})/.exec(swatch.attrs.style)[1].toLowerCase() };
  });
};

// ---- the clusters --------------------------------------------------------------------------------------------------------------------
const ssb = {
  consolidated_id: 'BGC_001_SSB001884.1',
  consensus_class: 'Terpene',
  chemical_classification: clone(records.ssb001884.chemical_classification),
  bioactivity_properties: clone(records.ssb001884.bioactivity_properties),
};
const af = (id, consensus = 'NRPS') => ({
  consolidated_id: id,
  consensus_class: consensus,
  chemical_classification: clone(records.af293[id].chemical_classification),
  bioactivity_properties: clone(records.af293[id].bioactivity_properties),
});
const af015 = af('BGC_015_NC_007196.1'); // "Alkaloids; Amino acids and Peptides"
const af045 = af('BGC_045_NC_007199.1'); // "Amino acids and Peptides"
/** A cluster derived from Af293 BGC_045 with its own id, pathway, consensus class and BGC-MAP score (a derived record, said in the test that uses it). */
const derived = (id, pathway, consensus = 'NRPS', mapScore = null) => {
  const bgc = af('BGC_045_NC_007199.1', consensus);
  bgc.consolidated_id = id;
  bgc.chemical_classification.npclassifier_pathway = pathway;
  if (mapScore !== null) bgc.structure_prediction = { bgc_map_match_score: mapScore };
  return bgc;
};
const colourOf = (name) => NP_CLASSIFIER_PATHWAYS.find((p) => p.name === name).colour;

describe('the scatter\'s points are coloured by the NP-Classifier pathway of their record, and its legend names what is drawn (T773)', () => {
  it('real records: three curated compounds of Terpenoids, a cluster with two pathways and one with one: three legend entries, each the colour of its points', async () => {
    const { tree, exportLegend } = await scatter([af015, ssb, af045]);
    const points = pointsOf(tree);
    assert.strictEqual(points.length, 5, 'three compounds of SSB001884.1 and one point for each Af293 cluster');
    // every point is a real link to its cluster's page (T794): it opens in a new tab, shows its address, and the circle inside is decoration
    assert.deepStrictEqual(points.map((p) => p.attrs.href).sort(), ['BGC_001_SSB001884.1', 'BGC_001_SSB001884.1', 'BGC_001_SSB001884.1', 'BGC_015_NC_007196.1', 'BGC_045_NC_007199.1'].map((id) => clusterRoute(SAMPLE, id, 'bgc-mining')).sort());
    assert.ok(points.every((p) => p.attrs['aria-hidden'] === 'true' && p.attrs.role === undefined), 'the circle is no button: the link holds the name');
    const legend = legendOf(tree);
    assert.deepStrictEqual(legend, [
      { label: 'Amino acids and Peptides', colour: colourOf('Amino acids and Peptides') },
      { label: 'Terpenoids', colour: colourOf('Terpenoids') },
      { label: 'Several pathways', colour: SEVERAL_PATHWAYS.colour },
    ]);
    // the fills of the points are the colours of the legend and no others
    assert.deepStrictEqual([...new Set(points.map((p) => p.attrs.fill))].sort(), legend.map((e) => e.colour).sort());
    const byBgc = (id) => points.filter((p) => p.attrs['aria-label'].startsWith(`BGC ${id}`));
    assert.deepStrictEqual(byBgc('BGC_001_SSB001884.1').map((p) => p.attrs.fill), Array(3).fill(colourOf('Terpenoids')));
    assert.deepStrictEqual(byBgc('BGC_015_NC_007196.1').map((p) => p.attrs.fill), [SEVERAL_PATHWAYS.colour]);
    assert.deepStrictEqual(byBgc('BGC_045_NC_007199.1').map((p) => p.attrs.fill), [colourOf('Amino acids and Peptides')]);
    // the figure's export lists the same entries, in the same order and colours (the exporter reads this prop)
    assert.deepStrictEqual(exportLegend.map((e) => ({ label: e.label, colour: e.color })), legend);
    assert.ok(exportLegend.every((e) => e.shape === 'circle'));
  });

  it('a pathway no point has is not listed: the legend of this plot has no Polyketides, no Alkaloids and no "Other"', async () => {
    const { tree, html } = await scatter([af045]);
    assert.deepStrictEqual(legendOf(tree).map((e) => e.label), ['Amino acids and Peptides']);
    assert.doesNotMatch(html, /Polyketides|Alkaloids|Terpenoids|No NP-Classifier pathway|\bOther\b/);
  });

  it('the accessible name of a point gives its pathway(s) and its consensus class as separate phrases, the consensus class never in the pathway\'s place', async () => {
    const { tree } = await scatter([af015, ssb, af045]);
    const names = pointsOf(tree).map((p) => p.attrs['aria-label']);
    assert.ok(names.some((n) => /^BGC BGC_001_SSB001884\.1, compound fumihopaside A: MW 652\.9 Da, QED \d\.\d\d, Pathway: Terpenoids, Class: Terpene$/.test(n)), names.join('\n'));
    assert.ok(names.some((n) => /^BGC BGC_015_NC_007196\.1: MW 257\.3 Da, QED 0\.74, Pathways: Alkaloids; Amino acids and Peptides, Class: NRPS$/.test(n)), names.join('\n'));
    assert.ok(names.some((n) => /^BGC BGC_045_NC_007199\.1: .*, Pathway: Amino acids and Peptides, Class: NRPS$/.test(n)), names.join('\n'));
  });

  it('DERIVED records: a pathway NP-Classifier did not answer is neutral and listed last as "No NP-Classifier pathway"; an unknown name is printed as recorded, neutral, before it; a record with no consensus class draws no Class phrase', async () => {
    // derived from Af293 BGC_045 by changing its pathway and consensus class
    const bgcs = [derived('BGC_901_X', null, 'NRPS'), derived('BGC_902_X', 'Quinones', 'NRPS'), derived('BGC_903_X', 'Polyketides', ''), af045];
    const { tree, html, exportLegend } = await scatter(bgcs);
    const legend = legendOf(tree);
    assert.deepStrictEqual(legend, [
      { label: 'Polyketides', colour: colourOf('Polyketides') },
      { label: 'Amino acids and Peptides', colour: colourOf('Amino acids and Peptides') },
      { label: 'Quinones', colour: NO_PATHWAY.colour },
      { label: 'No NP-Classifier pathway', colour: NO_PATHWAY.colour },
    ]);
    assert.deepStrictEqual(exportLegend.map((e) => e.label), legend.map((e) => e.label));
    const named = (id) => pointsOf(tree).find((p) => p.attrs['aria-label'].startsWith(`BGC ${id}`)).attrs;
    assert.strictEqual(named('BGC_901_X').fill, NO_PATHWAY.colour);
    assert.match(named('BGC_901_X')['aria-label'], /, Pathway: none recorded, Class: NRPS$/, 'the consensus class is not the pathway');
    assert.strictEqual(named('BGC_902_X').fill, NO_PATHWAY.colour);
    assert.match(named('BGC_902_X')['aria-label'], /, Pathway: Quinones, Class: NRPS$/);
    assert.strictEqual(named('BGC_903_X').fill, colourOf('Polyketides'));
    assert.match(named('BGC_903_X')['aria-label'], /, Pathway: Polyketides$/, 'no consensus class, no Class phrase and no made-up word');
    assert.doesNotMatch(html, /\bOther\b/);
  });

  it('a point with a BGC-MAP score is an opaque fill with a white outline and one without is hollow with an outline in its own colour, so the colour drawn is the colour tested', async () => {
    const { tree } = await scatter([derived('BGC_904_X', 'Terpenoids', 'Terpene', 0.4), derived('BGC_905_X', 'Terpenoids', 'Terpene')]);
    const [scored, hollow] = ['BGC_904_X', 'BGC_905_X'].map((id) => pointsOf(tree).find((p) => p.attrs['aria-label'].startsWith(`BGC ${id}`)).attrs);
    assert.deepStrictEqual([scored.fill, scored['fill-opacity'], scored.stroke], [colourOf('Terpenoids'), '1', '#ffffff']);
    assert.deepStrictEqual([hollow.fill, hollow['fill-opacity'], hollow.stroke], [colourOf('Terpenoids'), '0.15', colourOf('Terpenoids')]);
    assert.ok(Number(scored.r) > Number(hollow.r), 'a scored point is sized by its score, a hollow one is the base size');
  });

  it('all nine keys are listed when all nine are drawn (the legend is not cut to four), each once, in the table\'s order, the neutral entry last', async () => {
    const pathways = [...NP_CLASSIFIER_PATHWAYS.map((p) => p.name), 'Alkaloids; Terpenoids', null].reverse();
    const bgcs = pathways.map((pathway, i) => derived(`BGC_9${i}_X`, pathway));
    const { tree, exportLegend } = await scatter(bgcs);
    const legend = legendOf(tree);
    assert.deepStrictEqual(legend.map((e) => e.label), [...NP_CLASSIFIER_PATHWAYS.map((p) => p.name), 'Several pathways', 'No NP-Classifier pathway']);
    assert.strictEqual(new Set(legend.map((e) => e.colour)).size, 9, 'nine distinct colours');
    assert.deepStrictEqual(exportLegend.map((e) => e.label), legend.map((e) => e.label));
    assert.strictEqual(pointsOf(tree).length, 9);
  });

  it('the hover card is not in the static page, and the legend is a labelled list whose swatches are decoration', async () => {
    const { tree, html } = await scatter([af015]);
    assert.ok(!html.includes('data-testid="scatter-popover"'), 'the card shows on hover or focus only');
    const list = find(tree, (n) => n.attrs?.['data-testid'] === 'scatter-legend')[0];
    assert.strictEqual(list.tag, 'ul');
    assert.strictEqual(list.attrs['aria-label'], 'NP-Classifier pathway of the points');
    assert.ok(find(list, (n) => n.tag === 'span' && /background-color/.test(n.attrs.style ?? '')).every((s) => s.attrs['aria-hidden'] === 'true'));
  });
});
