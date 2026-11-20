// T807: the `Compounds` view of a genome as DATA (`utils/compoundsView.ts`), over the REAL served dataset of GCA_012959155.1 (*Fusarium avenaceum* KA13: 81 clusters, 12 structures of record: six curated
// compounds of S2 analogues and six predicted core scaffolds), cut down by `tests/fixtures/web/genome_dashboard/make_genome_records.py` and kept gzipped in `genomeDashboard.records.json.gz` (the file
// the genome dashboard's tests read). The numbers are those of the approved page f1's Chemical Structures section, which draws the same twelve compounds; each value is checked against the RAW record
// (`bioactivity_properties.curated_compounds`, `chemical_classification.curated_compounds`), not against the readers the module joins. DERIVED by editing a record: an older report, a cluster whose structure
// of record is curated and whose benchmark prediction is partial, a facet with one value, an address that names a value the dataset does not have.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { chemicalStructuresView } from '../utils/chemicalStructuresDashboard.ts';
import { compoundKeys, compoundMarks } from '../utils/compoundMarks.ts';
import { genomeClusters } from '../utils/genomeBgcPrediction.ts';
import {
  CLEARED_COMPOUND_FILTERS,
  COMPOUNDS_STICKY_QUERY,
  COMPOUNDS_TITLE,
  COMPOUND_FACETS,
  FACET_WORDS,
  compoundEntries,
  compoundFacets,
  compoundsView,
  showingWords,
} from '../utils/compoundsView.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const RECORD = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8')).records.fusarium;
const clone = (value) => JSON.parse(JSON.stringify(value));
const KEY = 'GCA_012959155.1';
const SHORT = ['BGC_006', 'BGC_007a', 'BGC_030b', 'BGC_031', 'BGC_039', 'BGC_044', 'BGC_062', 'BGC_063', 'BGC_065', 'BGC_067a', 'BGC_068', 'BGC_072'];
const NAMES = ['cosmosporaside C', 'BGC_007a scaffold', 'gibberellin', 'BGC_031 scaffold', 'fosfonochlorin', 'BGC_044 scaffold', 'BGC_062 scaffold', 'aurofusarin', 'fungerin', 'BGC_067a scaffold', 'BGC_068 scaffold', 'oxyjavanicin'];
const VIEW = compoundsView(RECORD, {}, KEY);
const rawOf = (id) => RECORD.bgcs.find((b) => b.consolidated_id === id);
const rawCompound = (bgc, name) => ({
  profile: bgc.bioactivity_properties.curated_compounds.find((c) => c.name === name),
  classes: bgc.chemical_classification.curated_compounds.find((c) => c.name === name),
});

describe('the compounds of the genome are the twelve of the dashboard\'s Chemical Structures section, in its order, with its names, drawings and marks (T807)', () => {
  it('lists twelve compounds of twelve clusters, six curated and six predicted, in the order of the clusters', () => {
    assert.deepStrictEqual(VIEW.all.map((e) => e.shortId), SHORT);
    assert.deepStrictEqual(VIEW.all.map((e) => e.name), NAMES);
    assert.deepStrictEqual(VIEW.all.map((e) => e.kind), ['curated', 'predicted', 'curated', 'predicted', 'curated', 'predicted', 'predicted', 'curated', 'curated', 'predicted', 'predicted', 'curated']);
    assert.deepStrictEqual(VIEW.all.map((e) => e.index), [...Array(12).keys()], 'the index is the position among every compound of the sample');
    assert.strictEqual(new Set(VIEW.all.map((e) => e.key)).size, 12, 'a key is unique over the sample');
  });

  it('is the dashboard\'s list: the same cards (key, name, drawing, facts, source) and the same marks', () => {
    const dash = chemicalStructuresView({ clusters: genomeClusters(RECORD), kind: 'genome' });
    const cards = dash.panels.find((p) => p.kind === 'structures').cards;
    assert.deepStrictEqual(VIEW.all.map((e) => [e.key, e.name, e.drawing, e.drawingNote, e.facts, e.source]), cards.map((c) => [c.key, c.name, c.drawing, c.drawingNote, c.facts, c.source]));
    assert.deepStrictEqual(VIEW.kinds, dash.kinds);
    assert.deepStrictEqual(VIEW.marks, compoundMarks(dash.kinds));
    // twelve compounds are more than the six that each have their own colour: the colour says the kind and the shape which
    assert.ok(VIEW.marks.every((m) => m.mode === 'kind'));
    assert.deepStrictEqual(VIEW.marks.map((m) => m.shape), ['circle', 'circle', 'square', 'square', 'diamond', 'diamond', 'triangle', 'triangle', 'triangle-down', 'triangle-down', 'cross', 'cross'], 'the nth of a kind has the nth shape');
    assert.strictEqual(VIEW.legend, true);
    assert.deepStrictEqual(compoundKeys(VIEW.kinds).map((k) => [k.kind, k.count]), [['curated', 6], ['predicted', 6]]);
  });

  it('keeps a compound\'s mark whatever the filter leaves: the mark is decided by its place among all twelve', () => {
    const only = compoundsView(RECORD, { basis: 'predicted' }, KEY);
    assert.deepStrictEqual(only.shown.map((e) => e.name), ['BGC_007a scaffold', 'BGC_031 scaffold', 'BGC_044 scaffold', 'BGC_062 scaffold', 'BGC_067a scaffold', 'BGC_068 scaffold']);
    assert.deepStrictEqual(only.shown.map((e) => only.marks[e.index]), only.shown.map((e) => VIEW.marks[VIEW.all.findIndex((x) => x.key === e.key)]));
    assert.deepStrictEqual(only.shown.map((e) => e.index), [1, 3, 5, 6, 9, 10]);
  });

  it('says what the page is: a title, the sample, the organism and strain, and the numbers of compounds and clusters', () => {
    assert.strictEqual(COMPOUNDS_TITLE, 'Compounds');
    assert.deepStrictEqual(VIEW.head, { sample: KEY, organism: 'Fusarium avenaceum', strain: 'KA13', figures: ['12 compounds', '6 curated compounds', '6 predicted scaffolds', '12 clusters'] });
    assert.strictEqual(VIEW.showing, 'Showing 12 of 12 compounds');
    assert.strictEqual(showingWords(1, 1), 'Showing 1 of 1 compound');
    assert.strictEqual(showingWords(0, 12), 'Showing 0 of 12 compounds');
  });
});

describe('each compound has the classes and the properties the records give it, and a value no record holds is absent, never zero (T807)', () => {
  it('a curated compound has its own NP-Classifier and ClassyFire answers and its own properties', () => {
    for (const entry of VIEW.all.filter((e) => e.kind === 'curated')) {
      const bgc = rawOf(entry.clusterId);
      const { profile, classes } = rawCompound(bgc, entry.name);
      assert.deepStrictEqual(entry.npclassifier, [classes.npclassifier_pathway, classes.npclassifier_superclass, classes.npclassifier_class].filter((x) => x), entry.name);
      assert.deepStrictEqual(entry.classyfire, [classes.classyfire_superclass, classes.classyfire_class, classes.classyfire_subclass].filter((x) => x), entry.name);
      assert.strictEqual(entry.qed, profile.qed, entry.name);
      assert.strictEqual(entry.logp, profile.logp, entry.name);
      assert.strictEqual(entry.tpsa, profile.tpsa, entry.name);
      assert.strictEqual(entry.lipinski, profile.lipinski_violations, entry.name);
      assert.strictEqual(entry.scope, null, 'a curated compound is not a core scaffold');
      assert.strictEqual(entry.partial, false);
      assert.strictEqual(entry.topBioactivity, null);
    }
  });

  it('a predicted scaffold has the cluster\'s own answers and properties, is a core scaffold, and a partial one has no value it was never given', () => {
    for (const entry of VIEW.all.filter((e) => e.kind === 'predicted')) {
      const bgc = rawOf(entry.clusterId);
      assert.strictEqual(entry.qed, bgc.bioactivity_properties.qed ?? null, entry.name);
      assert.strictEqual(entry.logp, bgc.bioactivity_properties.logp ?? null, entry.name);
      assert.strictEqual(entry.tpsa, bgc.bioactivity_properties.tpsa ?? null, entry.name);
      assert.strictEqual(entry.basis, 'Predicted structure');
      // a scaffold the record gives a scope for is a core scaffold; the partial one (a wildcard atom) is given none, and none is made up
      assert.strictEqual(entry.scope === null ? 'none' : entry.scope.scope, bgc.structure_prediction.structure_scope ?? 'none', entry.name);
    }
    const partial = VIEW.all.find((e) => e.shortId === 'BGC_067a');
    assert.strictEqual(partial.partial, true, 'a wildcard atom is kept, drawn and said');
    assert.deepStrictEqual([partial.qed, partial.logp, partial.tpsa, partial.lipinski], [null, null, null, null], 'null is never zero');
    assert.deepStrictEqual(VIEW.all.filter((e) => e.partial).map((e) => e.shortId), ['BGC_067a']);
  });

  it('the basis of the structure of record is the Chemistry set\'s word, and the route the cluster\'s', () => {
    assert.deepStrictEqual([...new Set(VIEW.all.filter((e) => e.kind === 'curated').map((e) => e.basis))], ['Curated analogue (S2)']);
    assert.deepStrictEqual(VIEW.all.map((e) => e.routeWord), ['Needs review', 'Assembled', 'Class only', 'Assembled', 'Class only', 'Assembled', 'Assembled', 'Homology analog', 'Needs review', 'Assembled', 'Assembled', 'Homology analog']);
    assert.deepStrictEqual(
      VIEW.all.map((e) => e.classWord),
      VIEW.all.map((e) => rawOf(e.clusterId).consensus_class),
    );
  });
});

describe('the filters are facets of the cluster a compound comes from, offered where they can change the list (T807)', () => {
  it('offers the class, the basis, the route and the curated match\'s label and source, each with the compounds that have the value', () => {
    assert.deepStrictEqual(VIEW.facets.map((f) => f.name), ['class', 'basis', 'route', 'label', 'source']);
    const by = (name) => VIEW.facets.find((f) => f.name === name);
    assert.deepStrictEqual(by('class').options.map((o) => [o.value, o.count]), [['Alkaloid', 2], ['NRPS', 6], ['Other', 1], ['PKS', 2], ['Terpene', 1]]);
    assert.deepStrictEqual(by('basis').options.map((o) => [o.value, o.words, o.count]), [['curated_analogue', 'Curated analogue (S2)', 6], ['predicted', 'Predicted structure', 6]]);
    assert.deepStrictEqual(by('route').options.map((o) => [o.value, o.words, o.count]), [['A_ASSEMBLE', 'Assembled', 6], ['B_HOMOLOGY', 'Homology analog', 2], ['B_CLASS', 'Class only', 2], ['REVIEW', 'Needs review', 2]]);
    // the labels of the clusters' curated matches, counted from the raw records: the six S2 analogues of the curated compounds, four S3 and two S4 of the predicted scaffolds
    const labelOf = (e) => rawOf(e.clusterId).annotation.curated_match.label;
    assert.deepStrictEqual(by('label').options.map((o) => [o.value, o.count]), ['S2', 'S3', 'S4'].map((v) => [v, VIEW.all.filter((e) => labelOf(e) === v).length]));
    assert.deepStrictEqual(by('label').options.map((o) => [o.value, o.words, o.count]), [['S2', 'S2 expected analogue', 6], ['S3', 'S3 related, partial', 4], ['S4', 'S4 weak', 2]]);
    assert.deepStrictEqual(by('source').options.map((o) => [o.value, o.words, o.count]), [['mibig', 'MIBiG', 1], ['funbgcs', 'FunBGCs', 7], ['both', 'Both agree', 4]]);
    assert.ok(VIEW.facets.every((f) => f.value === 'All'));
    assert.strictEqual(VIEW.filtered, false);
    assert.deepStrictEqual(VIEW.facets.map((f) => [f.ariaLabel, f.allWords]), [
      ['Filter compounds by biosynthetic class', 'All Biosynthetic Classes'],
      ['Filter compounds by structure basis', 'All structure bases'],
      ['Filter compounds by structure route', 'All structure routes'],
      ['Filter compounds by curated match label', 'All curated labels'],
      ['Filter compounds by curated match source', 'All curated sources'],
    ]);
  });

  it('a facet counts the compounds of the sample, whatever the other filters say, and the options add up to the sample', () => {
    const narrowed = compoundsView(RECORD, { class: 'NRPS' }, KEY);
    for (const facet of narrowed.facets) assert.strictEqual(facet.options.reduce((n, o) => n + o.count, 0), 12, facet.name);
    assert.deepStrictEqual(narrowed.facets.find((f) => f.name === 'route').options.map((o) => o.count), [6, 2, 2, 2]);
  });

  it('a filter selects clusters: the compounds of the clusters that pass, the plots and the radar following the same clusters', () => {
    const route = compoundsView(RECORD, { route: 'B_CLASS' }, KEY);
    assert.deepStrictEqual(route.shown.map((e) => e.name), ['gibberellin', 'fosfonochlorin']);
    assert.strictEqual(route.showing, 'Showing 2 of 12 compounds');
    assert.strictEqual(route.filtered, true);
    assert.deepStrictEqual(route.clusters.map((b) => b.consolidated_id), route.shown.map((e) => e.clusterId));
    assert.strictEqual(route.scatter, true, 'both have a molecular weight and a QED');
    const two = compoundsView(RECORD, { class: 'NRPS', basis: 'predicted', route: 'A_ASSEMBLE' }, KEY);
    assert.deepStrictEqual(two.shown.map((e) => e.shortId), ['BGC_007a', 'BGC_031', 'BGC_044', 'BGC_062', 'BGC_067a', 'BGC_068'], 'the facets are an AND');
    const none = compoundsView(RECORD, { class: 'Alkaloid', basis: 'predicted' }, KEY);
    assert.deepStrictEqual(none.shown, []);
    assert.strictEqual(none.scatter, false, 'nothing shown, nothing plotted');
    assert.strictEqual(none.radar, false);
    assert.strictEqual(none.showing, 'Showing 0 of 12 compounds');
  });

  it('plots a compound only when it has both a molecular weight and a QED: the partial scaffold is not a point, and no filter changes that', () => {
    assert.strictEqual(VIEW.scatter, true);
    const partialOnly = compoundsView(RECORD, { class: 'NRPS', route: 'A_ASSEMBLE' }, KEY);
    assert.strictEqual(partialOnly.scatter, true);
    const lone = clone(RECORD);
    lone.bgcs = lone.bgcs.filter((b) => b.consolidated_id.startsWith('BGC_067a'));
    const alone = compoundsView(lone, {}, KEY);
    assert.deepStrictEqual(alone.shown.map((e) => e.shortId), ['BGC_067a']);
    assert.strictEqual(alone.scatter, false, 'a list of one partial scaffold has no point to plot');
  });

  it('reads an address as the dataset allows: a value the dataset does not have is All and hides nothing', () => {
    const typed = compoundsView(RECORD, { class: 'Polyketide', basis: 'curated', route: 'SKIP', label: 'S1', source: 'none' }, KEY);
    assert.strictEqual(typed.shown.length, 12);
    assert.strictEqual(typed.filtered, false);
    assert.ok(typed.facets.every((f) => f.value === 'All'));
    // a value with another case is another value
    assert.strictEqual(compoundsView(RECORD, { class: 'nrps' }, KEY).shown.length, 12);
    // a value it has filters
    assert.deepStrictEqual(compoundsView(RECORD, { label: 'S4' }, KEY).shown.map((e) => e.shortId), ['BGC_007a', 'BGC_067a']);
    assert.deepStrictEqual(compoundsView(RECORD, { source: 'mibig' }, KEY).shown.length, 1);
  });

  it('draws a facet only where it can change the list: the six curated compounds share one label, so an address that names it filters nothing', () => {
    const curatedOnly = clone(RECORD);
    curatedOnly.bgcs = curatedOnly.bgcs.filter((b) => (b.structure_prediction?.curated_structures ?? []).length > 0);
    const view = compoundsView(curatedOnly, { label: 'S2', basis: 'curated_analogue' }, KEY);
    assert.strictEqual(view.all.length, 6);
    assert.deepStrictEqual(view.facets.map((f) => f.name), ['class', 'route', 'source'], 'one label and one basis are no facet');
    assert.strictEqual(view.shown.length, 6);
    assert.strictEqual(view.filtered, false);
  });

  it('filters by the curated match\'s source and label', () => {
    assert.deepStrictEqual(compoundsView(RECORD, { label: 'S3' }, KEY).shown.map((e) => e.shortId), ['BGC_031', 'BGC_044', 'BGC_062', 'BGC_068']);
    const both = compoundsView(RECORD, { source: 'both' }, KEY);
    assert.strictEqual(both.shown.length, 4);
    assert.strictEqual(both.filtered, true);
  });

  it('clears every facet with one patch', () => {
    assert.deepStrictEqual(Object.keys(CLEARED_COMPOUND_FILTERS), [...COMPOUND_FACETS]);
    assert.ok(Object.values(CLEARED_COMPOUND_FILTERS).every((v) => v === null));
    assert.deepStrictEqual(Object.keys(FACET_WORDS), [...COMPOUND_FACETS]);
  });
});

describe('what the view does when the dataset has less (T807)', () => {
  it('a cluster with no structure has no compound, and a genome with none has none: the page is not offered (T797), the view is empty', () => {
    const bare = clone(RECORD);
    for (const b of bare.bgcs) {
      b.structure_prediction = null;
      b.bioactivity_properties = null;
    }
    const view = compoundsView(bare, {}, KEY);
    assert.deepStrictEqual(view.all, []);
    assert.deepStrictEqual(view.shown, []);
    assert.deepStrictEqual(view.facets, []);
    assert.deepStrictEqual(view.head.figures, ['0 compounds', '0 clusters']);
    assert.strictEqual(view.legend, false);
    assert.strictEqual(view.scatter, false);
  });

  it('a report written before the join of Chemical Structure and BGC Annotate has predicted scaffolds with no basis, and nothing is invented for them', () => {
    const old = clone(RECORD);
    for (const b of old.bgcs) {
      if (b.structure_prediction) delete b.structure_prediction.structure_of_record;
    }
    const view = compoundsView(old, {}, KEY);
    assert.ok(view.all.length > 0);
    assert.ok(view.all.every((e) => e.kind === 'predicted' || e.kind === 'curated'));
    const facet = view.facets.find((f) => f.name === 'basis');
    assert.strictEqual(facet, undefined, 'a basis nothing recorded is not a facet');
  });

  it('keeps the chemical-space column sticky only in the window the stylesheet names', () => {
    const css = fs.readFileSync(path.join(here, '..', 'index.css'), 'utf-8');
    const query = COMPOUNDS_STICKY_QUERY.match(/^\(min-width: (\d+)px\) and \(min-height: (\d+)px\)$/);
    assert.ok(query, 'the query is the pair of a width and a height');
    assert.ok(css.includes(`@media (min-width: ${query[1]}px) and (min-height: ${query[2]}px) {\n  .compounds-space[data-sticky='true'] {\n    position: sticky;\n    top: calc(var(--header-height, 0px) + 0.5rem);`), 'the stylesheet\'s window is the reader\'s');
    assert.strictEqual(Number(query[1]), 1100, 'two columns start where the dashboard\'s panels do');
  });
});

describe('compoundEntries over a cluster list is the whole list the view filters (T807)', () => {
  it('takes the detected clusters in order and nothing else', () => {
    const entries = compoundEntries(genomeClusters(RECORD));
    assert.deepStrictEqual(entries.map((e) => e.name), NAMES);
    assert.deepStrictEqual(compoundEntries([]), []);
  });

  it('offers a facet only with two values: the same list restricted to the six scaffolds of NRPS clusters, which share one class, one basis and one route, has no class, basis or route facet', () => {
    const entries = compoundEntries(genomeClusters(RECORD)).filter((e) => e.classWord === 'NRPS');
    assert.strictEqual(entries.length, 6);
    assert.deepStrictEqual(compoundFacets(entries, {}).map((f) => f.name).filter((name) => ['class', 'basis', 'route'].includes(name)), []);
  });
});
