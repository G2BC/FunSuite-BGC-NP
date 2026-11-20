import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as tier from '../utils/evidenceTier.ts';

// T443 part (d): the evidence tier of a BGC is shown as the report recorded it, read by ONE module (`utils/evidenceTier.ts`). This file runs the reader over the
// REAL records of `evidenceTier.records.json` (the Af293 re-consolidation of this branch and the base's older-report record of the same BGCs, the real merger's
// output for an icsbgc anchor, a CASSIS window and a BGC with no gene record, and the whole-sequence BGC of a real Gene Prediction Starship) and over mutants of the module.

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'utils', 'evidenceTier.ts'), 'utf-8');
const records = JSON.parse(fs.readFileSync(path.join(here, 'evidenceTier.records.json'), 'utf-8'));
const VERSION = '1:m2:aanchor+promoter';

/** What is wrong with a copy of the module (the real one, or a mutant): empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const three = mod.tierView(records.multi_three_types);
  check('multi_evidence: kind, code, rank', [three.kind, three.code, three.rank], ['evidence', 'multi_evidence', 4]);
  check('multi_evidence: the types counted', three.types, ['rule_hmm', 'curated_homology', 'learned']);
  check('multi_evidence: the count words', three.countWords, '3 types');
  check('multi_evidence: the version', three.ruleVersion, VERSION);
  check('multi_evidence: the title names the types, where they were read and the version', [
    three.title.startsWith('multi_evidence: '), three.title.includes('Detector types counted: rule_hmm, curated_homology, learned.'),
    three.title.includes('Read from the genes of its core.'), three.title.endsWith(`Tier rule ${VERSION}.`),
  ], [true, true, true, true]);
  check('two types say "2 types"', mod.tierView(records.multi_two_types).countWords, '2 types');
  const single = mod.tierView(records.single);
  check('single_evidence', [single.kind, single.code, single.rank, single.countWords], ['evidence', 'single_evidence', 3, '1 type']);
  const anchor = mod.tierView(records.anchor_only);
  check('anchor_only', [anchor.kind, anchor.code, anchor.rank], ['evidence', 'anchor_only', 2]);
  check('a CASSIS window alone is anchor_only too', mod.tierCode(records.promoter_only), 'anchor_only');
  const scope = mod.tierView(records.predictions_scope);
  check('a basis read from the predictions says why it was not the core', scope.title.includes('the detectors of its predictions were read'), true);
  const whole = mod.tierView(records.whole_sequence);
  check('no_detector: kind, code, rank, no types, no count', [whole.kind, whole.code, whole.rank, whole.types, whole.countWords], ['evidence', 'no_detector', 1, [], null]);
  check('no_detector says it is no tier and never a detection', /not a tier/.test(whole.meaning) && /never a detection/.test(whole.meaning), true);
  // a report written before the evidence tier: the tool-count word as recorded, no version, no basis, never converted
  const older = mod.tierView(records.older_report_medium);
  check('an older report: Medium is shown as recorded', [older.kind, older.code, older.ruleVersion, older.types, older.countWords], ['legacy', 'Medium', null, [], null]);
  check('an older report says it is the tool-count tier', /tool-count tier of a report written before the evidence tier: Medium counted two or three tools/.test(older.meaning), true);
  check('Low and High rank with the nearest tiers', [mod.tierView(records.older_report_low).rank, mod.tierView({ consensus_tier: 'High' }).rank], [2, 4]);
  // nothing is invented for a BGC that records no tier or a word the build does not know
  check('no tier recorded', [mod.tierView({ consensus_tier: '' }).kind, mod.tierView({}).code, mod.tierSubtitle({ consensus_tier: '  ' })], ['unrecorded', '', 'tier not recorded']);
  const odd = mod.tierView({ consensus_tier: 'Gold' });
  check('an unknown word is shown as recorded and ranks last', [odd.kind, odd.code, odd.rank], ['other', 'Gold', 0]);
  check('a prototype-named word is not a tier', mod.tierView({ consensus_tier: 'constructor' }).kind, 'other');
  // the order a sort uses: more evidence first
  const ordered = [records.whole_sequence, records.single, records.multi_two_types, records.anchor_only].sort((a, b) => mod.tierView(b).rank - mod.tierView(a).rank).map(mod.tierCode);
  check('the sort order', ordered, ['multi_evidence', 'single_evidence', 'anchor_only', 'no_detector']);
  check('the track subtitle prints the word', mod.tierSubtitle(records.single), 'single_evidence');
  // the filter's options are the words some BGC records, in the producer's order, with their counts
  const facet = mod.tierFacet([records.single, records.multi_two_types, records.multi_three_types, records.anchor_only]);
  check('the facet lists the recorded words with counts', facet.map((o) => [o.value, o.count, o.label]), [
    ['multi_evidence', 2, 'multi_evidence (2)'], ['single_evidence', 1, 'single_evidence (1)'], ['anchor_only', 1, 'anchor_only (1)'],
  ]);
  check('a word no BGC records is not offered', mod.tierFacet([records.single]).map((o) => o.value), ['single_evidence']);
  check('an older report offers its tool-count words, labelled', mod.tierFacet([records.older_report_medium, records.older_report_low, records.older_report_low]).map((o) => o.label), [
    'Medium (tool count) (1)', 'Low (tool count) (2)',
  ]);
  check('the facet of no BGC is empty', mod.tierFacet([]), []);
  const glossary = mod.tierGlossary().map((row) => row.word);
  check('the glossary lists the four words and the three older ones', glossary, ['multi_evidence', 'single_evidence', 'anchor_only', 'no_detector', 'High', 'Medium', 'Low']);
  check('every detector type has its tool', Object.keys(mod.DETECTOR_TYPE_TOOLS), ['rule_hmm', 'curated_homology', 'learned', 'promoter', 'anchor']);
  return found;
}

describe('A BGC shows the tier the report recorded, in its own words, and an older report keeps its tool-count word (T443 d)', () => {
  it('reads the real records as the producer wrote them', () => {
    assert.deepStrictEqual(findings(tier), []);
  });

  it('is the only reader of the tier fields and holds no state', () => {
    assert.doesNotMatch(source, /\bfetch\b|localStorage|document\.|window\./);
    assert.match(source, /export function tierView\(bgc: TierSource\): TierView/);
  });

  it('keeps the producer\'s detector types in the same order as models.py', () => {
    const models = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const literal = models.match(/\nDetectorType = Literal\[([^\]]*)\]/)[1];
    assert.deepStrictEqual([...literal.matchAll(/"(\w+)"/g)].map((m) => m[1]), Object.keys(tier.DETECTOR_TYPE_TOOLS));
  });
});

describe('The battery can fail: mutated copies of utils/evidenceTier.ts disagree with it (T443 d)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-evidencetier-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/evidenceTier.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    // the module imports only types: a mutant needs no sibling file
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a legacy word is converted to an evidence tier', "kind: 'legacy', code, rank: word.rank", "kind: 'evidence', code, rank: word.rank"],
    ['an empty tier is given a word', "if (code === '') {", "if (code === 'never') {"],
    ['the word is not trimmed', "typeof value === 'string' ? value.trim() : ''", "typeof value === 'string' ? value : ''"],
    ['a prototype property is a tier', "Object.prototype.hasOwnProperty.call(TIER_WORDS, code)", "code in TIER_WORDS"],
    ['no_detector ranks above a tier', 'no_detector: {\n    rank: 1,', 'no_detector: {\n    rank: 9,'],
    ['multi_evidence ranks last', 'multi_evidence: {\n    rank: 4,', 'multi_evidence: {\n    rank: 0,'],
    ['the types are re-counted from the scope', 'const types = basis ? [...basis.types] : [];', 'const types = basis ? [...basis.types].slice(0, 1) : [];'],
    ['the count says tools', 'types.length} type${types.length === 1', 'types.length} tool${types.length === 1'],
    ['the rule version is left out of the title', 'if (ruleVersion !== null) parts.push', 'if (ruleVersion === 1) parts.push'],
    ['a scope other than the core is not said', "basis.scope === 'core' ? 'Read from the genes of its core.' : (basis.reason ?? `Read from its ${basis.scope}.`)", "'Read from the genes of its core.'"],
    ['the facet offers words nobody has', 'TIER_ORDER.filter((word) => counts.has(word))', 'TIER_ORDER.filter(() => true)'],
    ['the facet drops the count', '`${value}${legacy ? \' (tool count)\' : \'\'} (${count})`', '`${value}`'],
    ['the facet does not mark an older word', "legacy ? ' (tool count)' : ''", "''"],
    ['the glossary forgets the older words', '...Object.entries(LEGACY_TIER_WORDS).map', '...Object.entries({}).map'],
    ['the subtitle invents High', "return code === '' ? 'tier not recorded' : code;", "return code === '' ? 'High' : code;"],
    ['High ranks with the lowest', 'High: { rank: 4,', 'High: { rank: 1,'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
