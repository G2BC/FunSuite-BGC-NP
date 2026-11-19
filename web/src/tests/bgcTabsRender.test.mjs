// T770 (the user's web review of 2026-11-08): the Step 4 (Chemical Classification) and Step 5 (Bioactivity & Properties) tabs of a BGC, RENDERED (Vite's `ssrLoadModule` and
// `react-dom/server`, as `resultStates.test.mjs` does) over the real, cut-down records of `bgcTabs.records.json` (see its `_source`): SSB001884.1, a Starship with a curated structure
// of record, and two BGCs of the whole genome Af293. A record is derived only where no real tree holds the case (a curated bioactivity, a stereo-free class, a failed Deep-PK), and
// the test says so. What a person reads is checked as text; the markup only where a wrong element would be an accessibility fault.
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

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'bgcTabs.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const ssb = () => clone(records.ssb001884);
const af = (id) => clone(records.af293[id]);
const AF015 = 'BGC_015_NC_007196.1';
const AF045 = 'BGC_045_NC_007199.1';

let vite;
let load;
before(async () => {
  vite = await createServer({
    root: webRoot,
    configFile: false,
    plugins: [],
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

const render = async (file, name, props) => renderToStaticMarkup(React.createElement((await load(file))[name], props));
const classification = (bgc) => render('components/classification/ClassificationTab.tsx', 'ClassificationTab', { bgc });
const bioactivity = (bgc) => render('components/bioactivity/BioactivityTab.tsx', 'BioactivityTab', { bgc });
const textOf = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');
const count = (text, needle) => text.split(needle).length - 1;
const clean = (html) => {
  assert.deepStrictEqual(emptyComponents(html), []);
  assert.doesNotMatch(html, /undefined|NaN|\[object|null</);
};
/** The rows of the table that sits in the section with this test id (the rows of its body). */
const bodyRows = (html, testid) => {
  const section = html.slice(html.indexOf(`data-testid="${testid}"`));
  const body = section.slice(section.indexOf('<tbody'), section.indexOf('</tbody>'));
  return body.split('<tr').length - 1;
};

describe('the Step 4 tab: one table of the compounds, the cluster\'s classes once, CHAMOIS at 0.9 (the user\'s review of 2026-11-08)', () => {
  it('SSB001884.1: three rows, each class said once for each compound, no set-level list above them', async () => {
    const html = await classification(ssb());
    const text = textOf(html);
    assert.strictEqual(bodyRows(html, 'compound-classes'), 3);
    for (const compound of ['21-β-H-hopane-3beta, 22-diol', 'compound 3', 'fumihopaside A']) assert.ok(text.includes(compound), compound);
    // the class of all three compounds is printed in each of their rows, and nowhere else (the review: "redundant info, hard to understand")
    assert.strictEqual(count(text, 'Terpenoids / Triterpenoids / Hopane and Moretane triterpenoids'), 3);
    assert.strictEqual(count(text, 'Lipids and lipid-like molecules / Prenol lipids'), 3);
    assert.doesNotMatch(text, /Classes of the \d+ curated|NP-Classifier pathway:|NP-Classifier class:|ClassyFire class:|NP-Classifier: Terpenoids/);
    assert.doesNotMatch(text, /curated:mibig:BGC0002173/, 'the origin of the structure is the Step 3 panel\'s (a tooltip here)');
    assert.match(text, /Chemical classes Curated compounds Compound NP-Classifier ClassyFire/);
    clean(html);
  });

  it('the cluster\'s own classes are one short block, each once, with KnownClusterBlast\'s as evidence', async () => {
    const html = await classification(ssb());
    const text = textOf(html);
    assert.match(text, /MIBiG Biosynthetic Class \(curated donor entry\) terpene:Unknown; saccharide \(BGC0002173\)/);
    assert.match(text, /KnownClusterBlast class of the top hit \(evidence\) terpene\+saccharide/);
    assert.match(text, /Rule-based class Terpene/);
    assert.strictEqual(count(text, 'terpene+saccharide'), 1);
    assert.match(html, /data-testid="cluster-classes"/);
  });

  it('CHAMOIS: only the classes at probability >= 0.9, in a table, with the method as a tooltip and no paragraph', async () => {
    const real = ssb();
    assert.strictEqual(real.chemical_classification.chamois.probability_threshold, 0.5, 'the real record is from before the floor and holds 16 classes');
    assert.strictEqual(real.chemical_classification.chamois.classes.length, 16);
    const html = await classification(real);
    const text = textOf(html);
    assert.match(text, /CHAMOIS ChemOnt classes, probability ≥ 0\.9/);
    assert.strictEqual(bodyRows(html, 'chamois-classes'), 3);
    assert.match(text, /Hydrocarbon derivatives CHEMONTID:0004150 0\.993 Organic oxygen compounds CHEMONTID:0004603 0\.971 Organooxygen compounds CHEMONTID:0000323 0\.958/);
    assert.doesNotMatch(text, /Organoheterocyclic|Carbonyl compounds|0\.5812|Region read|Information content|Larralde/);
    assert.match(html, /<h4 id="chamois-heading" title="upstream:chamois@0\.2\.2; region SSB001884\.1\.region001\.gbk \(SSB001884\.1\); 17 genes; Larralde/);
    clean(html);
  });

  it('a CHAMOIS run with no class at the floor is one short line, and a report written under the floor shows the same classes', async () => {
    const none = ssb();
    none.chemical_classification.chamois.classes = none.chemical_classification.chamois.classes.filter((c) => c.probability < 0.9);
    const html = await classification(none);
    assert.match(html, /data-testid="chamois-none"/);
    assert.match(textOf(html), /No ChemOnt class at this probability\./);
    assert.strictEqual(bodyRows(html, 'compound-classes'), 3, 'the rest of the tab is as it was');
    const fresh = ssb();
    fresh.chemical_classification.chamois.probability_threshold = 0.9;
    fresh.chemical_classification.chamois.classes = fresh.chemical_classification.chamois.classes.filter((c) => c.probability >= 0.9);
    assert.strictEqual(await classification(fresh), await classification(ssb()), 'old and new reports draw the same tab');
  });

  it('Af293 (a whole genome): one row for the predicted structure, ClassyFire\'s failure is the tab\'s one line, CHAMOIS has its 7 classes at 0.9 (the report holds 28)', async () => {
    const b = af(AF015);
    assert.strictEqual(b.chemical_classification.chamois.classes.length, 28);
    const html = await classification(b);
    const text = textOf(html);
    assert.strictEqual(bodyRows(html, 'compound-classes'), 1);
    assert.match(text, /Predicted structure Alkaloids; Amino acids and Peptides \/ Peptide alkaloids \/ Other indole diketopiperazine alkaloids/);
    assert.match(html, /data-tool="classyfire" data-state="failed"/);
    assert.match(text, /ClassyFire\s+Failed/);
    assert.strictEqual(bodyRows(html, 'chamois-classes'), 7);
    assert.match(text, /MIBiG Biosynthetic Class \(KnownClusterBlast\) NRPS:Type I Rule-based class NRP/);
    assert.doesNotMatch(text, /KnownClusterBlast class of the top hit/, 'the MIBiG class of this cluster IS KnownClusterBlast\'s: not said twice');
    clean(html);
  });

  it('a class of the compound without stereochemistry carries a dagger and one footnote; derived from the Af293 record, which has a ClassyFire label to mark', async () => {
    const b = af(AF045);
    b.chemical_classification.classyfire_superclass = 'Organic acids and derivatives';
    b.chemical_classification.classyfire_class = 'Carboxylic acids and derivatives';
    b.chemical_classification.metadata.classyfire = { inchikey: 'AAAAAAAAAAAAAA-BBBBBBBBBB-N', entity_inchikey: 'AAAAAAAAAAAAAA-UHFFFAOYSA-N', matched_on: 'stereo_free_inchikey' };
    const html = await classification(b);
    assert.strictEqual(count(html, '<sup '), 1);
    assert.match(textOf(html), /† ClassyFire's class of the compound without stereochemistry \(the service has no entry for this stereoisomer\)/);
    assert.match(html, /title="ClassyFire&#x27;s class of the compound without stereochemistry \(the service has no entry for this stereoisomer\)\. Asked for AAAAAAAAAAAAAA-BBBBBBBBBB-N; ClassyFire answered AAAAAAAAAAAAAA-UHFFFAOYSA-N\."/);
    b.chemical_classification.metadata.classyfire.matched_on = 'exact_inchikey';
    assert.doesNotMatch(await classification(b), /<sup |without stereochemistry/, 'an exact answer says nothing');
  });

  it('the superseded prediction is behind a disclosure labelled as the benchmark (derived: no real tree holds a classified one)', async () => {
    const b = ssb();
    b.chemical_classification.predicted_benchmark = { smiles: 'CC', npclassifier_pathway: 'Amino acids and Peptides', npclassifier_class: 'Cyclic peptides', structure_scope: 'core_scaffold', note: 'Benchmark only: the prediction of Chemical Structure.', method: 'funsuite-heuristic:x' };
    const html = await classification(b);
    assert.match(html, /<details data-testid="curated-benchmark"[^>]*><summary[^>]*>Benchmark of the structure engine<\/summary>/);
    assert.doesNotMatch(html, /<details[^>]*\bopen\b/, 'closed until opened');
    assert.match(textOf(html), /Benchmark of the structure engine Core scaffold Benchmark only: the prediction of Chemical Structure\. NP-Classifier on the predicted structure: Amino acids and Peptides \/ Cyclic peptides\./);
    assert.strictEqual(count(html, 'data-testid="structure-scope-chip"'), 1);
  });

  it('a compound whose tool FAILED is one line under the table; a cluster with nothing says one line', async () => {
    const b = ssb();
    b.chemical_classification.curated_compounds[1].classyfire_superclass = null;
    b.chemical_classification.curated_compounds[1].classyfire_class = null;
    b.chemical_classification.curated_compounds[1].classyfire_subclass = null;
    b.chemical_classification.curated_compounds[1].metadata.classyfire_error = 'HTTP 500 from ClassyFire';
    const text = textOf(await classification(b));
    assert.match(text, /compound 3 ?: ClassyFire failed\. HTTP 500 from ClassyFire/);
    const bare = { consolidated_id: 'B', chemical_classification: { bgc_id: 'B', metadata: {} } };
    assert.strictEqual(textOf(await classification(bare)), 'No Chemical Classification result for this cluster.');
  });
});

describe('the Step 5 tab: one table of the properties, then every Deep-PK endpoint grouped (the user\'s answer "All 73, grouped")', () => {
  it('SSB001884.1: the local properties of the three compounds in one compact table', async () => {
    const html = await bioactivity(ssb());
    const text = textOf(html);
    assert.strictEqual(bodyRows(html, 'compound-properties'), 3);
    assert.match(text, /Properties Curated compounds Compound MW \(Da\) LogP TPSA \(Å²\) HBD HBA QED Lipinski violations/);
    assert.match(text, /21-β-H-hopane-3beta, 22-diol 444\.74 7\.22 40\.5 2 2 0\.45 1 compound 3 488\.75 6\.53 77\.8 3 3 0\.42 1 fumihopaside A 652\.87 3\.08 177\.1 7 9 0\.23 2/);
    assert.doesNotMatch(text, /RotB|Ideal:|Desirable|Drug-Likeness|Rule of 5/, 'no column nobody fills, no rating typed in the browser');
    clean(html);
  });

  it('Deep-PK: all 73 endpoints in six open sections, one column for each compound, with the REST line and nothing else said', async () => {
    const html = await bioactivity(ssb());
    const text = textOf(html);
    assert.match(text, /Deep-PK \(73 endpoints\)/);
    assert.strictEqual(count(html, 'data-testid="deeppk-rest-line"'), 1);
    assert.match(text, /Predictions of a REST service, not reproducible/);
    for (const [category, rows] of [['Absorption', 8], ['Distribution', 5], ['Metabolism', 13], ['Excretion', 3], ['Toxicity', 35], ['General Properties', 9]]) {
      assert.match(html, new RegExp(`<details open="" data-testid="deeppk-section-${category}"`), `${category} is open`);
      assert.strictEqual(bodyRows(html.slice(html.indexOf(`data-testid="deeppk-section-${category}"`)), `deeppk-section-${category}`), rows, category);
      assert.match(text, new RegExp(`${category} \\(${rows}\\)`));
    }
    assert.strictEqual(count(html, '<table '), 7, 'the properties and the six Deep-PK sections');
    // every value in the service's own words: a word, its probability and the confidence words; a number and the reading the service gives it
    assert.match(text, /Human Intestinal Absorption Absorbed 0\.984 High Confidence Absorbed 0\.967 High Confidence Absorbed 0\.856 High Confidence/);
    assert.match(text, /Caco-2 \(logPaap\) -4\.81 -5\.39 -5\.92/);
    assert.match(text, /Madin-Darby Canine Kidney -4\.46 Proper Value: > 2 x 10-6cm\/s/);
    assert.doesNotMatch(text, /Job |Structure sent|Retrieved|admet_|Provenance/, 'the job, the SMILES and the date are not the page\'s text');
    // where the structure went, and the method and date, are the tooltip of the line and its screen-reader text
    assert.match(html, /<p data-testid="deeppk-rest-line" title="Deep-PK is an external service: the predicted structures \(SMILES\) are sent to the Deep-PK server at the University of Queensland[^"]*upstream:deep-pk@2026-11-05; retrieved 2026-11-05\./);
    clean(html);
  });

  it('nothing is said of what MIBiG does not record, or of a comparison no rule made', async () => {
    const text = textOf(await bioactivity(ssb()));
    assert.doesNotMatch(text, /MIBiG records no bioactivity|Not compared|no rule maps|this is not agreement|Compared with/);
    assert.doesNotMatch(text, /Curated bioactivities/);
  });

  it('where MIBiG records bioactivities they are counted and linked to the Step 3 tab; where a rule compared something it says so (derived: no real record holds either)', async () => {
    const b = ssb();
    b.bioactivity_properties.curated_compounds[2].curated_bioactivities = [{ name: 'antifungal', observed: true, references: ['doi:10.1/x'] }, { name: 'cytotoxic', observed: false, references: [] }];
    b.bioactivity_properties.curated_compounds[2].contradicts_curated = false;
    b.bioactivity_properties.curated_compounds[2].activity_comparison = { rules: 1, compared: 1, reason: null, method: 'funsuite-heuristic:curated-activity-contradiction' };
    const html = await bioactivity(b);
    const text = textOf(html);
    assert.match(text, /Curated bioactivities/);
    assert.match(html, /<th scope="col" title="observed \(curated\)"/);
    assert.match(html, new RegExp(`<a href="${clusterRoute(SAMPLE, 'BGC_001_SSB001884.1', 'chemical-structure').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}" aria-label="2 curated bioactivities of fumihopaside A, listed on the Step 3: Chemical Structure tab"`));
    assert.doesNotMatch(text, /antifungal|cytotoxic/, 'the observations are listed on the Step 3 tab, once');
    assert.match(text, /fumihopaside A ?: Compared 1 pair of curated observation and predicted endpoint: none contradicts\./);
    assert.strictEqual(count(text, 'Compared'), 1, 'only the compound a rule compared');
    clean(html);
  });

  it('a compound Deep-PK was asked about and did not answer is one line; the others keep their column', async () => {
    const b = ssb();
    b.bioactivity_properties.curated_compounds[1].deeppk = null;
    b.bioactivity_properties.curated_compounds[1].metadata.deeppk_error = 'HTTP 500 from Deep-PK';
    const html = await bioactivity(b);
    const text = textOf(html);
    assert.match(text, /compound 3 ?: Deep-PK gave no answer\. HTTP 500 from Deep-PK/);
    assert.match(text, /Deep-PK \(73 endpoints\)/);
    assert.match(text, /Endpoint 21-β-H-hopane-3beta, 22-diol fumihopaside A/, 'two columns remain');
    for (const c of b.bioactivity_properties.curated_compounds) c.metadata.deeppk_requested = false;
    b.bioactivity_properties.curated_compounds[1].metadata.deeppk_error = undefined;
    assert.doesNotMatch(textOf(await bioactivity(b)), /gave no answer/, 'Deep-PK not asked says nothing');
  });

  it('Af293 (a whole genome): the predicted structure is one row and one Deep-PK column', async () => {
    const b = af(AF045);
    const html = await bioactivity(b);
    const text = textOf(html);
    assert.strictEqual(bodyRows(html, 'compound-properties'), 1);
    assert.match(text, /Properties Compound MW \(Da\) LogP TPSA \(Å²\) HBD HBA QED Lipinski violations Predicted structure 399\.45 -0\.28 132\.2 5 4 0\.48 0/);
    assert.match(text, /Deep-PK \(73 endpoints\)/);
    assert.match(text, /Endpoint Predicted structure Caco-2/);
    assert.doesNotMatch(text, /Curated compounds/);
    b.bioactivity_properties.structure_scope = 'core_scaffold';
    assert.strictEqual(count(await bioactivity(b), 'data-testid="structure-scope-chip"'), 2, 'the properties and the Deep-PK predictions are of the core scaffold');
    clean(html);
  });

  it('a cluster with no structure and no value says one line, and a failed tool its one line', async () => {
    const bare = { consolidated_id: 'B', bioactivity_properties: { bgc_id: 'B', metadata: {} } };
    assert.strictEqual(textOf(await bioactivity(bare)), 'No Bioactivity & Properties result for this cluster.');
    const b = af(AF045);
    b.bioactivity_properties.molecular_weight = null;
    b.bioactivity_properties.metadata.molecular_weight_error = 'PIKAChU could not parse the SMILES';
    const text = textOf(await bioactivity(b));
    assert.match(text, /PIKAChU \(molecular weight\)\s+Failed\s+PIKAChU could not parse the SMILES/);
    assert.doesNotMatch(text, /MW \(Da\)/, 'no column for what no tool computed');
  });
});

describe('both tabs keep the rules of the page: tables are labelled, scroll inside their own region and have text for a dash (WCAG 2.2)', () => {
  it('every table has a caption, column headers and a labelled, focusable scroll region; no table is empty', async () => {
    for (const html of [await classification(ssb()), await bioactivity(ssb()), await classification(af(AF015)), await bioactivity(af(AF015))]) {
      const root = parseHtml(html);
      const tables = [];
      const regions = [];
      const walk = (n) => {
        if (n.tag === 'table') tables.push(n);
        if (n.attrs?.role === 'region') regions.push(n);
        (n.children ?? []).forEach(walk);
      };
      walk(root);
      assert.ok(tables.length >= 2);
      for (const table of tables) {
        assert.ok(table.children.some((c) => c.tag === 'caption'), 'a caption');
        const heads = [];
        const find = (n) => {
          if (n.tag === 'th') heads.push(n);
          (n.children ?? []).forEach(find);
        };
        find(table);
        assert.ok(heads.length > 0 && heads.every((h) => h.attrs.scope === 'col' || h.attrs.scope === 'row'), 'every th has a scope');
      }
      for (const region of regions) {
        assert.ok(region.attrs['aria-label'] && region.attrs.tabindex === '0', 'a named tab stop');
        assert.match(region.attrs.class, /overflow-x-auto/);
        assert.match(region.attrs.class, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
      }
      assert.strictEqual(regions.length, tables.length, 'each table is in its own region');
      assert.doesNotMatch(html, /<button /, 'the tabs are text and tables');
    }
  });
});
