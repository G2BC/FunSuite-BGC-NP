// T606: the curated-chemistry panel and the Explorer's curated facets, RENDERED (Vite's `ssrLoadModule` and `react-dom/server`, as `resultStates.test.mjs` does) over the real,
// cut-down records of `curatedChemistry.records.json` (see `curatedChemistry.test.mjs`) and records derived from them (S2, a retired-entry structure, an entry with no gene
// order). Only the BgcDataContext is stood in for. Nothing is clicked (a server render runs no event): the switch's second pane is reached through the address (`?show=predicted`, T799), which `setRenderedRoute` sets for the render.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { clusterRoute } from '../utils/viewRoute.ts';

// the sample the links of this file are built for
const SAMPLE = 'NC_007199.1';
const PLACE = '#/s/NC_007199.1/BGC_007a_NC_007199.1/chemical-structure';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'curatedChemistry.records.json'), 'utf-8')).records;
const drawing = JSON.parse(fs.readFileSync(path.join(here, 'curatedDrawing.record.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const bgc = (name) => clone(records[name]);
const GLIOTOXIN = 'BGC_007a_NC_007199.1';
const FUMISOQUIN = 'BGC_003_NC_007199.1';
const FUMIQUINAZOLINES = 'BGC_008_NC_007199.1';
const TERPENE_S3 = 'BGC_007b_NC_007199.1';
const NO_MATCH = 'BGC_001_NC_007199.1';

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
  // the links a component builds are built for the sample the page shows (T795, `utils/openBgc.ts`)
  (await load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
  // the place the components are rendered at (the address's query is what a view reads, T799): the Chemical Structure view of the gliotoxin cluster
  (await load('utils/hashRoute.ts')).setRenderedRoute(PLACE);
});
after(async () => {
  await vite?.close();
});

const render = async (file, name, props, context) => {
  const mod = await load(file);
  globalThis.__bgcTestContext = context;
  return renderToStaticMarkup(React.createElement(mod[name], props));
};
const tab = (b) => render('components/structure/ChemicalStructureTab.tsx', 'ChemicalStructureTab', { bgc: b, selectedDomainId: null, onSelectDomain: () => {} }, null);
// the pane shown is the address's `show` (T799): `mode` 'predicted' renders the panel at `...?show=predicted`
const panel = async (b, mode) => {
  const { curatedChemistryView } = await load('utils/curatedChemistry.ts');
  const { structureOfRecordView } = await load('utils/structureOfRecord.ts');
  const { setRenderedRoute } = await load('utils/hashRoute.ts');
  setRenderedRoute(mode === 'predicted' ? `${PLACE}?show=predicted` : PLACE);
  try {
    return await render('components/structure/CuratedChemistryPanel.tsx', 'CuratedChemistryPanel', { view: curatedChemistryView(b), record: structureOfRecordView(b.structure_prediction), predicted: React.createElement('div', { 'data-testid': 'stand-in-predicted' }, 'predicted pane') }, null);
  } finally {
    setRenderedRoute(PLACE);
  }
};
const textOf = (html) => fullText(parseHtml(html));
const count = (html, needle) => html.split(needle).length - 1;
const clean = (html) => {
  assert.deepStrictEqual(emptyComponents(html), []);
  assert.doesNotMatch(html, /undefined|NaN|\[object|null</);
};

describe('the curated-chemistry panel on the Chemical Structure tab (T606)', () => {
  it('S1 from two databases: one heading for the structure of record with the entries, the compound card and the switch, the curated pane first (T769: no match block here)', async () => {
    const html = await tab(bgc(GLIOTOXIN));
    const text = textOf(html);
    assert.match(html, /data-testid="curated-chemistry-panel"/);
    assert.match(text, /Structure of record: Curated compound set of the same cluster \(S1\)/);
    assert.match(html, /data-testid="curated-entries"[^>]*>BGC0003307 · FBGC00058</);
    // T769 (board review of 2026-11-08): the curated match is the BGC Annotate and synteny tabs'; its accounts, label headline and the notes of the rule are not drawn on this tab again
    assert.doesNotMatch(html, /data-testid="curated-match-source"|data-testid="curated-match-block"|data-testid="curated-headline"/);
    assert.doesNotMatch(text, /Known compound \(curated match\)|matched one-to-one|Kendall tau|MIBiG 5\.0rc1 \(pre-release\)|Curated match|Curated chemistry/);
    assert.doesNotMatch(text, /not the chemistry of this cluster|kept as a benchmark|not sent to an external service|The best curated match is/);
    assert.strictEqual(count(html, 'data-testid="structure-of-record"'), 1, 'the structure of record is said once');
    assert.strictEqual(count(html, 'data-testid="curated-compound-card"'), 1);
    assert.match(text, /gliotoxin \(C13H14N2O4S2\)/);
    assert.match(text, /SMILES: CN1C\(=O\)/);
    assert.match(text, /Source: curated:mibig:BGC0003307/);
    assert.doesNotMatch(text, /the structure of the compound in its active MIBiG entry/);
    assert.match(text, /The sources differ in stereochemistry only/);
    assert.match(text, /Curated bioactivities \(observed \(curated\)\)/);
    assert.match(html, /aria-current="true"[^>]*>Curated compounds \(1\)/);
    assert.match(html, /\?show=predicted"[^>]*>Predicted \(superseded\)/);
    assert.doesNotMatch(html, /data-testid="predicted-chemistry"/, 'the predicted chemistry waits behind its switch');
    assert.ok(html.indexOf('structure-of-record') < html.indexOf('curated-compound-card'), 'the basis is said first, then the compounds');
    clean(html);
  });

  it('a name-resolved structure carries its short flag, and a FunBGCs-only match names its entry', async () => {
    const html = await tab(bgc(FUMISOQUIN));
    const text = textOf(html);
    assert.match(html, /data-structure-source="pubchem_name"/);
    assert.match(html, /data-testid="curated-source-warning"/);
    assert.match(text, /Resolved from the compound name through PubChem\./);
    assert.match(html, /data-testid="curated-entries"[^>]*>FBGC00189</);
    assert.doesNotMatch(text, /not read from a curated structure file|check it against the literature/);
    assert.doesNotMatch(text, /Curated bioactivities/, 'MIBiG records none for it: nothing is listed');
    clean(html);
  });

  it('a compound set of three has three cards and names no headline compound', async () => {
    const html = await tab(bgc(FUMIQUINAZOLINES));
    assert.strictEqual(count(html, 'data-testid="curated-compound-card"'), 3);
    assert.match(html, /Curated compounds \(3\)/);
    clean(html);
  });

  it('an S2 record is an expected analogue, and says the compound is not claimed identical', async () => {
    const b = bgc(GLIOTOXIN);
    b.annotation.curated_match.label = 'S2';
    b.annotation.curated_match.best.label = 'S2';
    b.structure_prediction.structure_of_record.basis = 'curated_analogue';
    const text = textOf(await tab(b));
    assert.match(text, /Structure of record: Curated analogue from an orthologous cluster \(S2\): the reference compound, not claimed identical/);
    assert.doesNotMatch(text, /Expected analogue \(curated match|Known compound \(curated match\)|Curated compound set of the same cluster/);
  });

  it('a structure from a retired entry says it corroborates only', async () => {
    const b = bgc(GLIOTOXIN);
    b.structure_prediction.curated_structures[0].structure_source = 'mibig_retired';
    const html = await tab(b);
    assert.match(textOf(html), /From a retired MIBiG entry: corroboration only\./);
    assert.doesNotMatch(textOf(html), /not a deciding structure/);
    assert.match(html, /data-structure-source="mibig_retired"/);
  });

  it('no account of a database (organism, matched genes, backbone, missing genes, gene order) is drawn on the tab (T769): the synteny tab holds the reference', async () => {
    const b = bgc(FUMISOQUIN);
    b.annotation.curated_match.best.source_records[0].collinearity = { kendall_tau_abs: null, reason: 'this FunBGCs entry has no GenBank record: gene order only (proteins_csv_order)' };
    const text = textOf(await tab(b));
    assert.doesNotMatch(text, /Order: |Organism: |Backbone: |Missing reference genes|Why not a better label|no gene order judged/);
  });

  it('S3 and a lookup with no record draw nothing curated on this tab (the curated match is the BGC Annotate tab\'s, T769), no switch, and the predicted chemistry stays on the page', async () => {
    const s3 = await tab(bgc(TERPENE_S3));
    assert.doesNotMatch(textOf(s3), /Related cluster, partial|Curated match|Structure of record/);
    assert.doesNotMatch(s3, /data-testid="curated-chemistry-panel"/);
    assert.doesNotMatch(s3, /curated-chemistry-switch/);
    assert.doesNotMatch(s3, /data-testid="curated-compound-card"/);
    assert.doesNotMatch(s3, /data-testid="predicted-chemistry"/, 'with no curated structure of record the predicted chemistry is the tab itself, not a pane');
    assert.match(textOf(s3), /Predicted 2D Chemical Structure/);
    clean(s3);
    const none = await tab(bgc(NO_MATCH));
    assert.doesNotMatch(textOf(none), /No qualifying curated match|absence is not evidence of novelty/);
    assert.doesNotMatch(none, /data-testid="curated-chemistry-panel"|curated-chemistry-switch|curated-compound-card/);
    assert.doesNotMatch(none, /data-testid="predicted-chemistry"/, 'with no curated chemistry the predicted chemistry is the tab itself, not a pane');
    assert.match(textOf(none), /Predicted 2D Chemical Structure/);
    clean(none);
  });

  it('draws nothing of it for a report written before the cards, exactly as before', async () => {
    const b = bgc(GLIOTOXIN);
    delete b.structure_prediction.structure_of_record;
    delete b.structure_prediction.curated_structures;
    delete b.annotation.curated_match;
    delete b.annotation.curated_match_lookup;
    const html = await tab(b);
    assert.doesNotMatch(html, /curated-chemistry-panel|curated-chemistry-switch/);
    assert.doesNotMatch(html, /Curated chemistry|Structure of record/);
  });
});

describe('each curated class and property is drawn in one place (T627)', () => {
  const classesBlock = async (b) => {
    const { classificationTableView } = await load('utils/curatedClassification.ts');
    return render('components/classification/CompoundClassesTable.tsx', 'CompoundClassesTable', { view: classificationTableView(b.chemical_classification) }, null);
  };
  const profilesBlock = async (b) => {
    const { profileTableView } = await load('utils/curatedProfile.ts');
    return render('components/bioactivity/CompoundPropertiesTable.tsx', 'CompoundPropertiesTable', { view: profileTableView(b.bioactivity_properties), bgcId: b.consolidated_id }, null);
  };

  it('the panel holds the structure, source, flags, evidence and curated observations, and links to the tabs for the classes and the predicted properties', async () => {
    const html = await tab(bgc(GLIOTOXIN));
    const text = textOf(html);
    assert.match(text, /Curated bioactivities \(observed \(curated\)\)/);
    assert.match(text, /antifungal/);
    for (const repeated of [/Classified:/, /Predicted properties:/, /MIBiG class:/, /Class set:/, /Dipeptides/, /Amino acids and Peptides/, /Molecular weight/, /logP/, /contradicts a curated observation|Compared \d+ pair|Not compared/]) {
      assert.doesNotMatch(text, repeated, `the panel does not repeat ${repeated}`);
    }
    // T629 (board decision 73): the pointers to the other tabs were help text and are gone; each block is still on its own tab
    assert.doesNotMatch(html, /curated-elsewhere|tab=classification|tab=bioactivity/);
    clean(html);
  });

  it('no link is drawn to another tab, whatever the steps recorded', async () => {
    const b = bgc(GLIOTOXIN);
    delete b.chemical_classification.curated_compounds;
    let html = await tab(b);
    assert.doesNotMatch(html, /tab=classification|tab=bioactivity|curated-elsewhere/);
    delete b.bioactivity_properties.curated_compounds;
    html = await tab(b);
    assert.doesNotMatch(html, /data-testid="curated-elsewhere"/);
    clean(html);
  });

  it('the classes are the Classification tab\'s table alone, the predicted properties the Bioactivity & Properties tab\'s, and the observations are counted there and listed on the panel', async () => {
    const b = bgc(GLIOTOXIN);
    const classes = textOf(await classesBlock(b));
    assert.match(classes, /Dipeptides/);
    assert.match(classes, /Curated compounds/);
    assert.doesNotMatch(classes, /Classes of the 1 curated compound/, 'T770: no sentence repeats the table');
    const profilesHtml = await profilesBlock(b);
    const profiles = textOf(profilesHtml);
    assert.match(profiles, /LogP/);
    assert.match(profiles, /-0\.30/);
    assert.match(profiles, /Curated bioactivities/);
    assert.match(profilesHtml, /aria-label="5 curated bioactivities of [^"]*, listed on the Step 3: Chemical Structure tab"/);
    assert.doesNotMatch(profiles, /Compared with|antifungal|cytotoxic|antioxidant/, 'the observations are counted, not listed twice');
    assert.match(profilesHtml, new RegExp(`<a href="${clusterRoute(SAMPLE, GLIOTOXIN, 'chemical-structure').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"`));
    const panelText = textOf(await tab(b));
    assert.doesNotMatch(panelText, /logP -0\.30|Dipeptides/);
    clean(profilesHtml);
  });

  it('a compound MIBiG records no bioactivity for says nothing of it on the Bioactivity & Properties tab (T770)', async () => {
    const html = await profilesBlock(bgc(FUMISOQUIN));
    const text = textOf(html);
    assert.doesNotMatch(text, /MIBiG records no bioactivity|Compared with 0|Curated bioactivities/);
    assert.doesNotMatch(html, /tab=structure/, 'no link to a list that holds nothing');
    clean(html);
  });
});

describe('the switch between curated and predicted chemistry (T606)', () => {
  it('shows the curated compounds first and the predicted chemistry, kept for review, behind "Predicted (superseded)"', async () => {
    const first = await panel(bgc(GLIOTOXIN));
    assert.match(first, /data-testid="curated-compound-card"/);
    assert.doesNotMatch(first, /stand-in-predicted/);
    const second = await panel(bgc(GLIOTOXIN), 'predicted');
    assert.match(second, /stand-in-predicted/);
    assert.doesNotMatch(second, /data-testid="curated-compound-card"/);
    assert.match(second, /<a href="#\/s\/NC_007199\.1\/BGC_007a_NC_007199\.1\/chemical-structure\?show=predicted" aria-current="true"[^>]*>Predicted \(superseded\)/);
    assert.match(second, /<a href="#\/s\/NC_007199\.1\/BGC_007a_NC_007199\.1\/chemical-structure"[^>]*>Curated compounds \(1\)/, 'the other option links to the plain address of the place: the default is left out');
    assert.match(textOf(second), /Structure of record: Curated compound set of the same cluster \(S1\)/, 'the one heading stays above both panes');
    assert.doesNotMatch(textOf(second), /not the chemistry of this cluster|kept as a benchmark/, 'T769: the superseded sentence is not drawn, the switch says "superseded"');
    clean(second);
  });

  it('a record with no curated view renders the predicted chemistry alone', async () => {
    const html = await panel({ consolidated_id: 'B', genes: [] });
    assert.strictEqual(html, '<div data-testid="stand-in-predicted">predicted pane</div>');
  });
});

describe('the Explorer facets (T606)', () => {
  const filters = (bgcs, extra = {}) =>
    render('components/explorer/FacetedFilters.tsx', 'FacetedFilters', {}, {
      report: { sample_id: 'S', bgcs },
      searchQuery: '', setSearchQuery: () => {},
      scaffoldFilter: 'All', setScaffoldFilter: () => {},
      classFilter: 'All', setClassFilter: () => {},
      tierFilter: 'All', setTierFilter: () => {},
      curatedLabelFilter: 'All', setCuratedLabelFilter: () => {},
      curatedSourceFilter: 'All', setCuratedSourceFilter: () => {},
      structureBasisFilter: 'All', setStructureBasisFilter: () => {},
      routeFilter: 'All', setRouteFilter: () => {},
      minSimilarity: 0, setMinSimilarity: () => {},
      resetFilters: () => {},
      filteredBgcs: bgcs,
      ...extra,
    });

  it('draws three labelled selects with the values the dataset has', async () => {
    const html = await filters(Object.keys(records).map(bgc));
    assert.strictEqual((html.match(/data-testid="curated-facet"/g) ?? []).length, 3, 'one select for each facet');
    for (const label of ['Filter by curated match label', 'Filter by curated match source', 'Filter by structure basis']) assert.match(html, new RegExp(`aria-label="${label}"`));
    const text = textOf(html);
    for (const words of ['S1 known compound', 'S3 related, partial', 'No qualifying match', 'FunBGCs', 'Both agree', 'Curated compound set \\(S1\\)']) assert.match(text, new RegExp(words));
    assert.doesNotMatch(text, /Not recorded/);
  });

  it('draws no facet for a dataset that records nothing curated, and marks the filter active when one is set', async () => {
    const bare = Object.keys(records).map(bgc).map((b) => ({ consolidated_id: b.consolidated_id, scaffold: 's', consensus_class: 'NRPS', consensus_tier: 'High', genes: [] }));
    assert.doesNotMatch(await filters(bare), /curated-facet/);
    assert.match(await filters(Object.keys(records).map(bgc), { curatedLabelFilter: 'S1' }), /Reset Filters/);
  });
});

describe('the drawing and the evidence methods of a curated compound (T618)', () => {
  const withDrawing = (extra = {}) => {
    const b = bgc(GLIOTOXIN);
    Object.assign(b.structure_prediction.curated_structures[0], { svg: 'chemical_structure/curated_structures/x.svg', svg_method: drawing.svg_method, svg_content: drawing.svg }, extra);
    return b;
  };

  it('a drawn structure is ONE image of the real PIKAChU drawing, named, in a labelled region, inverted in the dark theme, above its SMILES text', async () => {
    const html = await tab(withDrawing());
    assert.strictEqual(count(html, 'data-testid="curated-drawing-image"'), 1);
    const img = /<img[^>]*data-testid="curated-drawing-image"[^>]*>/.exec(html)[0];
    assert.match(img, /src="data:image\/svg\+xml;charset=utf-8,%3Csvg/);
    assert.match(img, /alt="Structure of gliotoxin drawn from its curated SMILES CN1C\(=O\)/);
    assert.match(img, /draggable="false"/);
    assert.match(img, /dark:filter dark:invert dark:hue-rotate-180/);
    assert.match(html, /role="region" aria-label="Drawing of gliotoxin" tabindex="0"/);
    // T769: who drew it is the image's tooltip, not a caption line under every drawing
    assert.match(img, /title="Drawn by PIKAChU \(upstream:pikachu-chem@[\d.]+\)"/);
    assert.doesNotMatch(textOf(html), /Drawn by PIKAChU|FunSuite draws nothing itself/);
    assert.doesNotMatch(html, /<figcaption/);
    assert.ok(html.indexOf('curated-drawing"') < html.indexOf('SMILES:'), 'the drawing is above the SMILES text');
    assert.match(textOf(html), /SMILES: CN1C\(=O\)/, 'the SMILES stays as text');
    assert.doesNotMatch(html, /<g id="unlabeled"|<line x1=/, 'the SVG is never injected as markup');
    assert.doesNotMatch(html, /dangerouslySetInnerHTML|<script/);
    clean(html);
  });

  it('a structure with no drawing says why in the join\'s words and draws no frame', async () => {
    const html = await tab(withDrawing({ svg: null, svg_content: null, svg_method: null, svg_error: 'the SMILES has a wildcard atom, so it is a fragment and not a compound (T113): it is listed as text and nothing is drawn' }));
    assert.doesNotMatch(html, /curated-drawing-image|data-testid="curated-drawing"/);
    assert.match(textOf(html), /No drawing: the SMILES has a wildcard atom, so it is a fragment and not a compound \(T113\)/);
    clean(html);
  });

  it('a recorded file the server did not find is named in one short line, and a join from before the drawings says nothing (T769)', async () => {
    assert.match(textOf(await tab(withDrawing({ svg_content: null }))), /No drawing: the server did not find chemical_structure\/curated_structures\/x\.svg in this results tree\./);
    const older = textOf(await tab(bgc(GLIOTOXIN)));
    assert.doesNotMatch(older, /No drawing|run funsuite curated-join again|the join was made before/);
    assert.match(older, /SMILES: CN1C\(=O\)/, 'the structure is still the SMILES text');
  });

  it('each evidence method is listed with its details and linked references, and a compound with none draws no evidence block (T769)', async () => {
    const b = withDrawing({ evidence: [{ method: 'NMR', details: '1H and 13C of the isolated compound', references: ['doi:10.1016/j.x', 'pubmed:20225828'] }, { method: 'X-ray crystallography', details: null, references: [] }] });
    const html = await tab(b);
    const text = textOf(html);
    assert.match(html, /data-testid="curated-evidence"/);
    assert.match(text, /Evidence for the structure:/);
    assert.match(text, /NMR: 1H and 13C of the isolated compound \( doi:10\.1016\/j\.x , pubmed:20225828 \)/);
    assert.match(text, /X-ray crystallography/);
    assert.doesNotMatch(text, /no reference recorded/);
    assert.match(html, /href="https:\/\/doi\.org\/10\.1016\/j\.x"/);
    const none = await tab(withDrawing());
    assert.doesNotMatch(textOf(none), /No evidence method is recorded|Evidence for the structure/);
    assert.doesNotMatch(none, /data-testid="curated-evidence"/);
    clean(html);
  });
});

describe('the curated benchmark blocks and the Explorer\'s Structure cell say Core scaffold where the predicted structure is one (T730 part 1, T454)', () => {
  // The real BGC_008 and BGC_007a records are from before T454 (no `structure_scope`); `scoped` derives what a run since T454 writes: the producer carries the Step 2 record's scope into the
  // benchmark of each step (`curated_classification` / `curated_bioactivity`, `PredictedBenchmark.structure_scope`), so the derived field is the producer's own. The older record is the real one.
  const SCAFFOLD = 'no tailoring reaction is modelled, so it is not the final metabolite';
  const scoped = (name) => {
    const b = bgc(name);
    b.structure_prediction.structure_scope = 'core_scaffold';
    b.chemical_classification.predicted_benchmark.structure_scope = 'core_scaffold';
    b.bioactivity_properties.predicted_benchmark.structure_scope = 'core_scaffold';
    return b;
  };
  const chips = (html) => html.match(/<span data-testid="structure-scope-chip"[^>]*>/g) ?? [];
  const classesBlock = async (b) => {
    const { classificationTableView } = await load('utils/curatedClassification.ts');
    return render('components/classification/CompoundClassesTable.tsx', 'CompoundClassesTable', { view: classificationTableView(b.chemical_classification) }, null);
  };
  const profilesBlock = async (b) => {
    const { profileTableView } = await load('utils/curatedProfile.ts');
    return render('components/bioactivity/CompoundPropertiesTable.tsx', 'CompoundPropertiesTable', { view: profileTableView(b.bioactivity_properties), bgcId: b.consolidated_id }, null);
  };
  // the records are cut down to the step records: the span and the tool predictions the Explorer's row reads are filled in as `resultStates.test.mjs` does
  const grid = (list) => {
    const rows = list.map((b) => ({ scaffold: 'NC_007199.1', max_start: 1, max_end: 2000, tool_predictions: [], ...b }));
    return render('components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { bgcs: rows, onInspectBgc: () => {} }, {
      report: { sample_id: 'NC_007199.1', bgcs: rows, metadata: {}, tools_detected: [] },
      filteredBgcs: rows,
      availableSamples: [],
      isLoading: false,
    });
  };

  it('the benchmark of the classes says they are the classes of the core scaffold, beside its heading', async () => {
    for (const name of [FUMIQUINAZOLINES, GLIOTOXIN]) {
      const html = await classesBlock(scoped(name));
      const found = chips(html);
      assert.strictEqual(found.length, 1, `${name}: one chip, in the benchmark only`);
      assert.match(found[0], new RegExp(`title="These classes are of the predicted core scaffold: ${SCAFFOLD}\\.`));
      assert.ok(html.indexOf('data-testid="curated-benchmark"') < html.indexOf('structure-scope-chip'), 'the chip is inside the benchmark block');
      assert.match(textOf(html), /Benchmark of the structure engine\s*Core scaffold/);
      assert.match(textOf(html), /NP-Classifier on the predicted structure:/, 'what the block showed before is unchanged');
      clean(html);
    }
  });

  it('the benchmark of the properties says they are the properties of the core scaffold', async () => {
    const html = await profilesBlock(scoped(FUMIQUINAZOLINES));
    const found = chips(html);
    assert.strictEqual(found.length, 1);
    assert.match(found[0], new RegExp(`title="These properties are of the predicted core scaffold: ${SCAFFOLD}\\.`));
    assert.match(textOf(html), /Benchmark of the structure engine\s*Core scaffold/);
    assert.match(textOf(html), /Local properties of the predicted structure: /);
    clean(html);
  });

  it('a report written before T454 (the real records) draws no chip and no sentence about its absence', async () => {
    for (const name of [FUMIQUINAZOLINES, GLIOTOXIN]) {
      const classes = await classesBlock(bgc(name));
      const profiles = await profilesBlock(bgc(name));
      assert.strictEqual(chips(classes).length + chips(profiles).length, 0, name);
      assert.doesNotMatch(classes + profiles, /core scaffold|Core scaffold|structure-scope|[^a-z]scope[^=]/i);
      assert.match(textOf(classes), /Benchmark of the structure engine/, 'the benchmark itself is still drawn');
      clean(classes);
      clean(profiles);
    }
  });

  it('a cluster whose prediction is not superseded has no benchmark and so no chip', async () => {
    const b = scoped(GLIOTOXIN);
    delete b.chemical_classification.predicted_benchmark;
    delete b.bioactivity_properties.predicted_benchmark;
    assert.strictEqual(chips(await classesBlock(b)).length + chips(await profilesBlock(b)).length, 0);
  });

  it('the Explorer has no Structure column, so it draws no Core scaffold chip beside a model (T772b)', async () => {
    const html = await grid([scoped(FUMIQUINAZOLINES), scoped(GLIOTOXIN)]);
    assert.strictEqual(chips(html).length, 0);
    assert.doesNotMatch(html, /2D Model|Partial model/);
    clean(html);
  });
});
