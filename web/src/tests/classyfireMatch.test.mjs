// T462 (board decision 57): how a ClassyFire answer was matched to the structure asked about, read by ONE module (utils/classyfireMatch.ts) from REAL
// records. `classyfireMatch.records.json` holds `ChemicalClassification` records the real `funsuite chemical-classification` of this branch wrote on a copy of
// the Af293 tree of the audit: the stereo-free answers (the Fiehn mirror's real recorded bodies replayed through the real client), an exact answer (the
// live run: the Wishart origin held the exact entity), a structure no host holds, and a record written before the match was recorded.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  CLASSYFIRE_MATCHED_ON,
  EXACT_MATCH_TEXT,
  MATCH_NOT_RECORDED_TEXT,
  STEREO_FREE_CLASS_TEXT,
  classyfireMatch,
  showsStereoFreeClass,
} from '../utils/classyfireMatch.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'classyfireMatch.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

describe('The match of a ClassyFire answer is read from the record, never inferred (T462)', () => {
  it('a real stereo-free answer says the class is of the compound without stereochemistry and shows both keys', () => {
    for (const name of ['stereo_free', 'stereo_free_second']) {
      const view = classyfireMatch(records[name]);
      assert.strictEqual(view.state, 'stereo_free', name);
      assert.strictEqual(view.text, STEREO_FREE_CLASS_TEXT);
      const block = records[name].metadata.classyfire;
      assert.strictEqual(view.keys, `Asked for ${block.inchikey}; ClassyFire answered ${block.entity_inchikey}.`);
      assert.match(block.inchikey, /^[A-Z]{14}-(?!UHFFFAOYSA)[A-Z]{10}-N$/, 'a stereo key');
      assert.match(block.entity_inchikey, /^[A-Z]{14}-UHFFFAOYSA-N$/);
      assert.strictEqual(block.inchikey.slice(0, 14), block.entity_inchikey.slice(0, 14));
    }
  });

  it('a real exact answer is exact and is not flagged', () => {
    const view = classyfireMatch(records.exact);
    assert.strictEqual(view.state, 'exact');
    assert.strictEqual(view.text, EXACT_MATCH_TEXT);
    assert.match(view.keys, /^InChIKey VDMMFAOUINDEGC-UFBFGSQYSA-N\.$/);
    assert.ok(!view.text.includes('stereochemistry'));
  });

  it('a record with no ClassyFire answer has no match to say', () => {
    assert.deepStrictEqual(classyfireMatch(records.no_answer), { state: 'no_answer' });
    assert.deepStrictEqual(classyfireMatch(null), { state: 'no_answer' });
    assert.deepStrictEqual(classyfireMatch(undefined), { state: 'no_answer' });
    assert.deepStrictEqual(classyfireMatch({}), { state: 'no_answer' });
    assert.deepStrictEqual(classyfireMatch({ metadata: { classyfire: null } }), { state: 'no_answer' });
    assert.deepStrictEqual(classyfireMatch({ metadata: { classyfire: [] } }), { state: 'no_answer' });
  });

  it('a record written before T462 is "not recorded", and nothing is inferred from its keys or its host', () => {
    const older = records.before_t462;
    assert.ok(!('matched_on' in older.metadata.classyfire) || older.metadata.classyfire.matched_on === undefined);
    assert.deepStrictEqual(classyfireMatch(older), { state: 'not_recorded', text: MATCH_NOT_RECORDED_TEXT });
    // keys that differ in the stereo layer, but no matched_on: still not recorded, never stereo-free
    const keysOnly = clone(records.stereo_free);
    delete keysOnly.metadata.classyfire.matched_on;
    assert.strictEqual(classyfireMatch(keysOnly).state, 'not_recorded');
    // a value that is not one of the two is not repaired
    for (const value of ['nearly', '', 'STEREO_FREE_INCHIKEY', 3, null, true]) {
      const odd = clone(records.stereo_free);
      odd.metadata.classyfire.matched_on = value;
      assert.strictEqual(classyfireMatch(odd).state, 'not_recorded', String(value));
    }
  });

  it('the compact check is true only for a ClassyFire class of the compound without stereochemistry that the gallery actually prints', () => {
    assert.strictEqual(showsStereoFreeClass(records.stereo_free), false, 'NP-Classifier has a class: the gallery prints that one');
    const only = clone(records.stereo_free);
    only.npclassifier_class = null;
    assert.strictEqual(showsStereoFreeClass(only), true);
    only.classyfire_class = null;
    assert.strictEqual(showsStereoFreeClass(only), false, 'no ClassyFire class printed');
    const exact = clone(records.exact);
    exact.npclassifier_class = null;
    assert.strictEqual(showsStereoFreeClass(exact), false);
    const older = clone(records.before_t462);
    older.npclassifier_class = null;
    assert.strictEqual(showsStereoFreeClass(older), false);
    assert.strictEqual(showsStereoFreeClass(null), false);
  });

  it('keeps the labels of a stereo-free record exactly as ClassyFire returned them', () => {
    const rec = records.stereo_free;
    assert.strictEqual(rec.classyfire_kingdom, 'Organic compounds');
    assert.strictEqual(rec.classyfire_class, 'Carboxylic acids and derivatives');
    assert.strictEqual(rec.metadata.provenance.classyfire, 'upstream:classyfire@2.1');
    assert.strictEqual(rec.metadata.classyfire.response.reproducible, false);
    assert.match(rec.metadata.classyfire.response.response_sha256, /^[0-9a-f]{64}$/);
  });
});

describe('The words and the vocabulary are the producer\'s (T462)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const guide = fs.readFileSync(path.join(repoRoot, 'docs', 'chemical_classification.md'), 'utf-8');

  it('spells matched_on as models.py does', () => {
    assert.match(models, /CLASSYFIRE_MATCHED_ON: tuple\[str, \.\.\.\] = \("exact_inchikey", "stereo_free_inchikey"\)/);
    assert.deepStrictEqual([...CLASSYFIRE_MATCHED_ON], ['exact_inchikey', 'stereo_free_inchikey']);
  });

  it('says the one sentence of models.py (CLASSYFIRE_STEREO_FREE_TEXT, which the step status quotes) and the guide says it too', () => {
    const match = models.match(/CLASSYFIRE_STEREO_FREE_TEXT = \(\s*"([^"]+)"\s*\)/);
    assert.ok(match, 'models.py defines CLASSYFIRE_STEREO_FREE_TEXT');
    assert.strictEqual(STEREO_FREE_CLASS_TEXT, match[1]);
    assert.ok(guide.includes(STEREO_FREE_CLASS_TEXT), 'docs/chemical_classification.md must say the sentence');
  });
});

describe('Mutants of the reader are noticed (T462)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'classyfirematch-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.copyFileSync(path.join(utils, 'classyfireMatch.ts'), path.join(dir, 'classyfireMatch.ts'));
  const source = fs.readFileSync(path.join(utils, 'classyfireMatch.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/classyfireMatch.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const checks = (m) => {
    const wrong = [];
    if (m.classyfireMatch(records.stereo_free).state !== 'stereo_free') wrong.push('a stereo-free answer is read');
    if (m.classyfireMatch(records.exact).state !== 'exact') wrong.push('an exact answer is read');
    if (m.classyfireMatch(records.no_answer).state !== 'no_answer') wrong.push('no answer is no match');
    if (m.classyfireMatch(records.before_t462).state !== 'not_recorded') wrong.push('an older record is not recorded');
    if (m.classyfireMatch(records.stereo_free).keys !== `Asked for ${records.stereo_free.metadata.classyfire.inchikey}; ClassyFire answered ${records.stereo_free.metadata.classyfire.entity_inchikey}.`) wrong.push('both keys are said');
    const keysOnly = clone(records.stereo_free);
    delete keysOnly.metadata.classyfire.matched_on;
    if (m.classyfireMatch(keysOnly).state !== 'not_recorded') wrong.push('stereo-free is never inferred from the keys');
    const odd = clone(records.stereo_free);
    odd.metadata.classyfire.matched_on = 'nearly';
    if (m.classyfireMatch(odd).state !== 'not_recorded') wrong.push('an unknown value is not repaired');
    const only = clone(records.stereo_free);
    only.npclassifier_class = null;
    if (m.showsStereoFreeClass(only) !== true) wrong.push('the gallery says it when ClassyFire\'s class is the one printed');
    if (m.showsStereoFreeClass(records.stereo_free) !== false) wrong.push('the gallery says nothing when NP-Classifier\'s class is the one printed');
    const exact = clone(records.exact);
    exact.npclassifier_class = null;
    if (m.showsStereoFreeClass(exact) !== false) wrong.push('an exact answer is not flagged');
    return wrong;
  };

  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'classyfireMatch.ts')).href)), []);
  });

  const MUTANTS = [
    ['a missing matched_on is read as exact', 'if (matched === undefined) return { state: \'not_recorded\', text: MATCH_NOT_RECORDED_TEXT };', "if (matched === undefined) return { state: 'exact', text: EXACT_MATCH_TEXT, keys: null };"],
    ['a missing matched_on is guessed from the keys', 'if (matched === undefined) return { state: \'not_recorded\', text: MATCH_NOT_RECORDED_TEXT };', "if (matched === undefined) return key(block.inchikey) !== key(block.entity_inchikey) ? { state: 'stereo_free', text: STEREO_FREE_CLASS_TEXT, keys: null } : { state: 'not_recorded', text: MATCH_NOT_RECORDED_TEXT };"],
    ['every answer is flagged', "return matched === 'stereo_free_inchikey' ?", "return matched !== 'xx' ?"],
    ['no answer is read as not recorded', "if (!isObject(block)) return { state: 'no_answer' };", "if (!isObject(block)) return { state: 'not_recorded', text: MATCH_NOT_RECORDED_TEXT };"],
    ['the answered key is left out', "if (asked !== null && answered !== null) return asked === answered ? `InChIKey ${asked}.` : `Asked for ${asked}; ClassyFire answered ${answered}.`;", 'if (asked !== null && answered !== null) return `Asked for ${asked}.`;'],
    ['the gallery flags a class that is NP-Classifier\'s', 'if (!classification || classification.npclassifier_class || !classification.classyfire_class) return false;', 'if (!classification || !classification.classyfire_class) return false;'],
    ['the gallery flags an exact answer', "return classyfireMatch(classification).state === 'stereo_free';", "return classyfireMatch(classification).state !== 'no_answer';"],
    ['the sentence is another', "export const STEREO_FREE_CLASS_TEXT = \"ClassyFire's class of the compound without stereochemistry (the service has no entry for this stereoisomer)\";", 'export const STEREO_FREE_CLASS_TEXT = "ClassyFire\'s class";'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      const wrong = checks(mutant);
      // the sentence mutant is noticed by the producer comparison in the describe above, so it is checked against models.py here
      if (name === 'the sentence is another') {
        const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
        assert.ok(!models.includes(`"${mutant.STEREO_FREE_CLASS_TEXT}"`), 'models.py does not hold the mutated sentence');
        return;
      }
      assert.ok(wrong.length > 0, `no check noticed: ${name}`);
    });
  }
});
