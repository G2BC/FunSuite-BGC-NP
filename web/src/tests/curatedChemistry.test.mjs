/**
 * The curated chemistry of a cluster in the web (T606): `utils/curatedChemistry.ts` joins the readers of BGC Annotate's curated match (T600/T601), the structure of record (T602),
 * the curated classification (T603) and the curated profile (T604), words the label (decision 56) and gives the Explorer's three facets. Checked against REAL records
 * (`curatedChemistry.records.json`: six clusters of the NC_007199.1 tree of Af293 chromosome 6 whose join, curated classification and curated profile were run with no search and no
 * tool; cut down: no genes, cores, domains or drawings), against records DERIVED from them (an S2 record, a retired-entry structure, a lookup that did not happen, a report written
 * before the cards), against the producer's words and against mutants of the module.
 */
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  BASIS_FACET_WORDS,
  LABEL_FACET_WORDS,
  LABEL_HEADLINES,
  NO_MATCH_WORDS,
  curatedChemistryView,
  curatedFacetOptions,
  curatedFacets,
  curatedHeadline,
  passesCuratedFacets,
  referenceLink,
} from '../utils/curatedChemistry.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const records = JSON.parse(fs.readFileSync(path.join(here, 'curatedChemistry.records.json'), 'utf-8')).records;
const clone = (value) => JSON.parse(JSON.stringify(value));
const bgc = (name) => clone(records[name]);
const GLIOTOXIN = 'BGC_007a_NC_007199.1';
const FUMISOQUIN = 'BGC_003_NC_007199.1';
const FUMIQUINAZOLINES = 'BGC_008_NC_007199.1';
const TERPENE_S3 = 'BGC_007b_NC_007199.1';
const NO_MATCH = 'BGC_001_NC_007199.1';

/** An S2 record made from the real S1 one: the label, the claim and the basis the producer gives an orthologous cluster. */
function asS2(b) {
  const best = b.annotation.curated_match.best;
  b.annotation.curated_match.label = 'S2';
  best.label = 'S2';
  best.label_name = 'orthologous_cluster';
  for (const s of best.source_records) s.label = 'S2';
  b.structure_prediction.structure_of_record.basis = 'curated_analogue';
  b.structure_prediction.structure_of_record.label = 'S2';
  return b;
}

describe('the curated chemistry is read from real records (T606)', () => {
  it('S1 from two databases: the headline, both sources, the compound with its structure source and its observations', () => {
    const view = curatedChemistryView(bgc(GLIOTOXIN));
    assert.strictEqual(view.headline.label, 'S1');
    assert.strictEqual(view.headline.words, 'Known compound (curated match): BGC0003307 and FBGC00058');
    assert.strictEqual(view.match.state, 'matched');
    assert.deepStrictEqual(view.match.best.sources.map((s) => s.source), ['mibig', 'funbgcs']);
    assert.strictEqual(view.hasCurated, true);
    const [card] = view.compounds;
    assert.strictEqual(card.structure.name, 'gliotoxin');
    assert.strictEqual(card.structure.formula, 'C13H14N2O4S2');
    assert.strictEqual(card.structure.stereoDiscrepancy, true);
    // T769: an active MIBiG structure carries no note; the entries beside the one it comes from are listed, and the entries of the match are the panel's one reference line
    assert.strictEqual(card.sourceNote, null);
    assert.deepStrictEqual(card.alsoNamedBy, card.structure.sources.filter((source) => card.structure.origin !== `curated:${source}`));
    assert.deepStrictEqual(view.entries, ['BGC0003307', 'FBGC00058']);
    assert.strictEqual(view.curatedBasis, true);
    assert.deepStrictEqual([view.classesOnTab, view.propertiesOnTab, view.bgcId], [true, true, GLIOTOXIN], 'the classification and property steps answered: the panel links to their tabs and repeats none of their values (T627)');
    assert.ok(!('classes' in card) && !('profile' in card) && !('classSet' in view), 'the cards carry no class or predicted property (they are the tabs\' own)');
    assert.ok(card.observations.length >= 3);
    assert.ok(card.observations.every((o) => ['observed', 'tested, not observed', 'not stated'].includes(o.state)));
    assert.deepStrictEqual(view.namedOnly, []);
  });

  it('a compound only FunBGCs names has a name-resolved structure, flagged, from FunBGCs alone', () => {
    const view = curatedChemistryView(bgc(FUMISOQUIN));
    assert.strictEqual(view.match.best.labelSource, 'funbgcs');
    const [card] = view.compounds;
    assert.strictEqual(card.structure.structureSource, 'pubchem_name');
    assert.strictEqual(card.sourceNote, 'Resolved from the compound name through PubChem.');
    assert.deepStrictEqual(card.observations, [], 'MIBiG records no bioactivity: none is listed, none invented');
  });

  it('a compound set of several compounds has one card each, none a headline, in the record order', () => {
    const view = curatedChemistryView(bgc(FUMIQUINAZOLINES));
    assert.deepStrictEqual(view.compounds.map((c) => c.structure.name), ['fumiquinazoline A', 'fumiquinazoline C', 'fumiquinazoline D']);
    assert.ok(view.compounds.every((c) => c.observations.length > 0 || c.structure.name !== ''));
  });

  it('S3 and a lookup with no record say what they are, and S3 gives no curated pane', () => {
    const s3 = curatedChemistryView(bgc(TERPENE_S3));
    assert.strictEqual(s3.headline.label, 'S3');
    assert.match(s3.headline.words, /^Related cluster, partial \(name and class only, as an analog\)/);
    assert.strictEqual(s3.hasCurated, false);
    assert.deepStrictEqual(s3.compounds, []);
    const none = curatedChemistryView(bgc(NO_MATCH));
    assert.strictEqual(none.headline.words, NO_MATCH_WORDS);
    assert.strictEqual(NO_MATCH_WORDS, 'No qualifying curated match (absence is not evidence of novelty).');
    assert.doesNotMatch(none.headline.words, /novel cluster|is novel/i);
  });

  it('an S2 record is an expected analogue, not claimed identical', () => {
    const view = curatedChemistryView(asS2(bgc(GLIOTOXIN)));
    assert.strictEqual(view.headline.label, 'S2');
    assert.match(view.headline.words, /^Expected analogue \(curated match, not claimed identical\)/);
    assert.strictEqual(view.structureOfRecord.basis, 'curated_analogue');
    assert.strictEqual(view.hasCurated, true);
  });

  it('a structure from a retired entry is flagged as corroboration only', () => {
    const b = bgc(GLIOTOXIN);
    b.structure_prediction.curated_structures[0].structure_source = 'mibig_retired';
    const [card] = curatedChemistryView(b).compounds;
    assert.strictEqual(card.sourceNote, 'From a retired MIBiG entry: corroboration only.');
  });

  it('a conflict between two sources is said, and a structure the record names without one is listed apart', () => {
    const b = bgc(FUMIQUINAZOLINES);
    b.structure_prediction.curated_structures[0].structure_conflict = true;
    b.structure_prediction.curated_structures.pop();
    const view = curatedChemistryView(b);
    assert.strictEqual(view.compounds[0].structure.conflict, true);
    assert.deepStrictEqual(view.namedOnly, ['fumiquinazoline D']);
  });

  it('says nothing for a report written before the cards, and gives not-searched its recorded reason', () => {
    const old = bgc(GLIOTOXIN);
    delete old.structure_prediction.structure_of_record;
    delete old.structure_prediction.curated_structures;
    delete old.annotation.curated_match;
    delete old.annotation.curated_match_lookup;
    assert.strictEqual(curatedChemistryView(old), null);
    assert.strictEqual(curatedChemistryView(null), null);
    const skipped = bgc(NO_MATCH);
    skipped.annotation.curated_match_lookup = { state: 'not_searched', reason: 'the curated tables are not installed' };
    const view = curatedChemistryView(skipped);
    assert.strictEqual(view.headline.label, 'not_searched');
    assert.match(view.headline.words, /the curated tables are not installed/);
  });
});

describe('the Explorer facets (T606)', () => {
  const all = Object.keys(records).map(bgc);
  it('read the label, the source and the structure basis as recorded', () => {
    assert.deepStrictEqual(curatedFacets(bgc(GLIOTOXIN)), { label: 'S1', source: 'both', basis: 'curated' });
    assert.deepStrictEqual(curatedFacets(bgc(FUMISOQUIN)), { label: 'S1', source: 'funbgcs', basis: 'curated' });
    assert.deepStrictEqual(curatedFacets(bgc(NO_MATCH)), { label: 'none', source: 'none', basis: 'none' });
    const old = bgc(GLIOTOXIN);
    delete old.annotation.curated_match_lookup;
    delete old.structure_prediction.structure_of_record;
    assert.deepStrictEqual(curatedFacets(old), { label: 'not_recorded', source: 'not_recorded', basis: 'not_recorded' });
  });

  it('filter: each facet alone and together, and All passes everything', () => {
    const ids = (l, s, b) => all.filter((x) => passesCuratedFacets(x, l, s, b)).map((x) => x.consolidated_id);
    assert.strictEqual(ids('All', 'All', 'All').length, 6);
    assert.deepStrictEqual(ids('S1', 'All', 'All'), [FUMISOQUIN, GLIOTOXIN, FUMIQUINAZOLINES, 'BGC_009_NC_007199.1']);
    assert.deepStrictEqual(ids('S1', 'funbgcs', 'All'), [FUMISOQUIN]);
    assert.deepStrictEqual(ids('All', 'All', 'none'), [NO_MATCH, TERPENE_S3]);
    assert.deepStrictEqual(ids('S3', 'All', 'curated'), []);
  });

  it('offer only the values some cluster has, and no facet that nothing records', () => {
    const options = curatedFacetOptions(all);
    assert.deepStrictEqual(options.labels, ['S1', 'S3', 'none']);
    assert.deepStrictEqual(options.sources, ['mibig', 'funbgcs', 'both', 'none']);
    assert.deepStrictEqual(options.bases, ['curated', 'none']);
    const bare = [{ consolidated_id: 'B', annotation: null, structure_prediction: null }];
    assert.deepStrictEqual(curatedFacetOptions(bare), { labels: [], sources: [], bases: [] });
    assert.ok(Object.keys(LABEL_FACET_WORDS).every((k) => k in LABEL_FACET_WORDS) && 'curated_analogue' in BASIS_FACET_WORDS);
  });
});

describe('references and words (T606)', () => {
  it('links a DOI and a PubMed id and prints anything else as recorded', () => {
    assert.deepStrictEqual(referenceLink('doi:10.1016/j.femsle.2005.05.046'), { text: 'doi:10.1016/j.femsle.2005.05.046', href: 'https://doi.org/10.1016/j.femsle.2005.05.046' });
    assert.deepStrictEqual(referenceLink('pubmed:20225828'), { text: 'pubmed:20225828', href: 'https://pubmed.ncbi.nlm.nih.gov/20225828/' });
    assert.strictEqual(referenceLink('javascript:alert(1)').href, null);
    assert.strictEqual(referenceLink('doi:10.1/x"onmouseover=').href, null);
    assert.strictEqual(referenceLink('pubmed:abc').href, null);
  });

  it('the headlines are decision 56 and the card\'s words', () => {
    assert.strictEqual(LABEL_HEADLINES.S1, 'Known compound (curated match)');
    assert.match(LABEL_HEADLINES.S2, /^Expected analogue/);
    assert.strictEqual(curatedHeadline(null), null);
    assert.strictEqual(curatedHeadline({ state: 'not_recorded', note: 'x' }), null);
  });
});

describe('mutants of the module are caught (T606)', () => {
  const utils = path.join(here, '..', 'utils');
  const source = fs.readFileSync(path.join(utils, 'curatedChemistry.ts'), 'utf-8');
  const retired = () => {
    const b = bgc(GLIOTOXIN);
    b.structure_prediction.curated_structures[0].structure_source = 'mibig_retired';
    return b;
  };
  const noClassification = () => {
    const b = bgc(GLIOTOXIN);
    delete b.chemical_classification.curated_compounds;
    return b;
  };
  const noProfile = () => {
    const b = bgc(GLIOTOXIN);
    delete b.bioactivity_properties.curated_compounds;
    return b;
  };
  const oldReport = () => {
    const old = bgc(GLIOTOXIN);
    delete old.annotation.curated_match_lookup;
    return old;
  };
  const MUTANTS = [
    ['S1 is worded as the analogue', "S1: 'Known compound (curated match)'", "S1: 'Expected analogue'", (m) => assert.match(m.curatedChemistryView(bgc(GLIOTOXIN)).headline.words, /^Known compound/)],
    ["no match loses decision 56's caveat", "export const NO_MATCH_WORDS = 'No qualifying curated match (absence is not evidence of novelty).';", "export const NO_MATCH_WORDS = 'A novel cluster.';", (m) => assert.match(m.curatedChemistryView(bgc(NO_MATCH)).headline.words, /absence is not evidence of novelty/)],
    ['every compound is listed as named only', 'namedOnly: curated && sor ? sor.compoundNames.filter((name) => !shown.has(name)) : [],', 'namedOnly: sor ? sor.compoundNames : [],', (m) => assert.deepStrictEqual(m.curatedChemistryView(bgc(GLIOTOXIN)).namedOnly, [])],
    ['the retired structure is not flagged', 'sourceNote: STRUCTURE_SOURCE_NOTES[structure.structureSource] ?? null,', 'sourceNote: null,', (m) => assert.strictEqual(m.curatedChemistryView(retired()).compounds[0].sourceNote, 'From a retired MIBiG entry: corroboration only.')],
    ['a compound is also named by its own origin', 'alsoNamedBy: structure.sources.filter((source) => structure.origin !== `curated:${source}`),', 'alsoNamedBy: structure.sources,', (m) => assert.ok(!m.curatedChemistryView(bgc(GLIOTOXIN)).compounds[0].alsoNamedBy.includes(m.curatedChemistryView(bgc(GLIOTOXIN)).compounds[0].structure.origin.replace('curated:', '')))],
    ['the reference line names no entry', "entries: match !== null && match.state === 'matched' ? [match.best.mibig, match.best.funbgcs].filter((entry): entry is string => entry !== null) : [],", 'entries: [],', (m) => assert.deepStrictEqual(m.curatedChemistryView(bgc(GLIOTOXIN)).entries, ['BGC0003307', 'FBGC00058'])],
    ['a predicted structure of record is drawn as curated', 'curatedBasis: curated,', 'curatedBasis: true,', (m) => assert.strictEqual(m.curatedChemistryView(bgc(TERPENE_S3)).curatedBasis, false)],
    ['the facet filter passes everything', "return (label === 'All' || facets.label === label) && (source === 'All' || facets.source === source) && (basis === 'All' || facets.basis === basis);", 'return true;', (m) => assert.strictEqual(m.passesCuratedFacets(bgc(GLIOTOXIN), 'S3', 'All', 'All'), false)],
    ['an unrecorded report is faceted as a no-match', "if (!match || match.state === 'not_recorded') return {", 'if (!match) return {', (m) => assert.strictEqual(m.curatedFacets(oldReport()).label, 'not_recorded')],
    ['a facet nothing records is offered', "return present.length === 1 && present[0] === 'not_recorded' ? [] : present;", 'return present;', (m) => assert.deepStrictEqual(m.curatedFacetOptions([{ consolidated_id: 'B' }]).labels, [])],
    ['an unsafe link is built', 'const doi = /^doi:(10\\.\\d{4,9}\\/\\S+)$/i.exec(reference);', 'const doi = /^doi:(.+)$/i.exec(reference);', (m) => assert.strictEqual(m.referenceLink('doi:10.1/x"onmouseover=').href, null)],
    ['the panel claims the classification tab holds a block it does not draw', 'classesOnTab: classification !== null,', 'classesOnTab: true,', (m) => assert.strictEqual(m.curatedChemistryView(noClassification()).classesOnTab, false)],
    ['the panel claims the bioactivity tab holds a block it does not draw', 'propertiesOnTab: profile !== null,', 'propertiesOnTab: true,', (m) => assert.strictEqual(m.curatedChemistryView(noProfile()).propertiesOnTab, false)],
  ];
  MUTANTS.forEach(([name, from, to, check], index) => {
    it(name, async () => {
      assert.ok(source.includes(from), `the mutation site exists: ${from}`);
      // the mutant sits beside the real module so that its imports resolve; it is removed whatever happens
      const file = path.join(utils, `curatedChemistry.mutant${index}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      try {
        const mutated = await import(pathToFileURL(file).href);
        assert.doesNotThrow(() => check({ curatedChemistryView, curatedFacets, curatedFacetOptions, passesCuratedFacets, referenceLink }), 'the real module passes');
        assert.throws(() => check(mutated), 'the mutant is caught');
      } finally {
        fs.rmSync(file, { force: true });
      }
    });
  });
});
